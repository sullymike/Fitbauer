"""Identificación/sugerencia de fases por comparación con la base de datos de referencia.

Función pura (sin GUI): dado un conjunto de parámetros hiperfinos (δ, ΔEQ, B_hf)
de una componente —ya sea estimada de los mínimos antes de ajustar, o ajustada
después—, compara contra la base de datos de referencia
(``data_sample/reference/mossbauer_reference.json``) y devuelve las fases más
compatibles, ordenadas por una distancia normalizada.

**Condiciones de medida.** Si se conoce la temperatura de la medida y la de la
referencia, su δ se lleva a la temperatura de la medida con el desplazamiento
Doppler de segundo orden (modelo de Debye, :func:`second_order_doppler`); si se
conoce el medio y el de la entrada (solo la biblioteca propia lo guarda) y no
coinciden, se penaliza. Ambas cosas quedan en el resultado (``delta_shift``,
``medium_mismatch``) para enseñarlas: nada se corrige a escondidas.

Convenciones (idénticas a las de Fitbauer):
- δ (isomer shift) referido a α-Fe a temperatura ambiente.
- Para sextetes se compara δ, |ΔEQ| (desplazamiento cuadrupolar, signo ambiguo)
  y B_hf. Para dobletes, δ y ΔEQ. Para singletes, sólo δ.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from core.constants import APP_ROOT

#: Ruta por defecto de la base de datos de referencia.
DEFAULT_DB_PATH = APP_ROOT / "data_sample" / "reference" / "mossbauer_reference.json"
#: Fases de otros isótopos: mismos campos más ``isotope``, con δ respecto a la
#: referencia de cada uno (SnO₂ en ¹¹⁹Sn).
ISOTOPE_DB_PATHS = (DEFAULT_DB_PATH.with_name("mossbauer_reference_sn119.json"),)

#: Umbral de campo hiperfino para considerar una componente "magnética" (sextete).
MAGNETIC_BHF_MIN_T = 5.0

# Tolerancias por defecto (escala de "1 sigma" para normalizar cada dimensión).
TOL_DELTA = 0.10   # mm/s
TOL_QUAD = 0.20    # mm/s
TOL_BHF = 2.0      # T
TOL_TEMP = 150.0   # K (sólo desempate suave)
#: Temperatura de Debye (Mössbauer) por defecto para el Doppler de 2º orden:
#: típica de compuestos de Fe (400–500 K); el resultado depende poco de ella.
DEBYE_THETA_K = 450.0
#: Penalización (en unidades de distancia) cuando el medio no coincide.
MEDIUM_PENALTY = 0.5

# k_B/(M c) del ⁵⁷Fe en mm/s por K (valor histórico; ver _kb_over_mc).
_KB_OVER_MC = 1.380649e-23 / (56.935 * 1.66053907e-27 * 2.99792458e8) * 1e3


def _kb_over_mc() -> float:
    """k_B/(M c) en mm/s por K con la masa del isótopo activo.

    El ⁵⁷Fe conserva el valor de siempre (masa 56.935 u; con la masa exacta
    cambiaría en 7·10⁻⁶ relativo, muy por debajo de lo que resuelve el δ).
    """
    from core.constants import active_isotope
    from core.isotopes import FE57
    iso = active_isotope()
    if iso.key == FE57.key:
        return _KB_OVER_MC
    return 1.380649e-23 / (iso.mass_u * 1.66053907e-27 * 2.99792458e8) * 1e3


def second_order_doppler(temperature_k: float, theta_k: float = DEBYE_THETA_K) -> float:
    """Desplazamiento Doppler de 2º orden δ_SOD(T) (mm/s), modelo de Debye.

    δ_SOD = −(9/16)·k θ/(Mc) − (9/2)·k T/(Mc)·(T/θ)³·∫₀^{θ/T} x³/(eˣ−1) dx.
    A alta temperatura tiende a −(3/2)·k T/(Mc) ≈ −7.3·10⁻⁴ mm/s por K.
    """
    import numpy as np
    t = max(float(temperature_k), 1e-6)
    th = float(theta_k)
    y = th / t
    x = np.linspace(1e-9, y, 2001)
    integrand = x ** 3 / np.expm1(x)
    integral = float(np.trapezoid(integrand, x)) if hasattr(np, "trapezoid") \
        else float(np.trapz(integrand, x))
    return -_kb_over_mc() * (9.0 / 16.0 * th + 4.5 * t * (t / th) ** 3 * integral)


def temperature_shift(t_ref: float | None, t_meas: float | None,
                      theta_k: float = DEBYE_THETA_K) -> float:
    """Cuánto cambia δ de ``t_ref`` a ``t_meas`` por el Doppler de 2º orden
    (0 si falta alguna temperatura)."""
    if t_ref is None or t_meas is None:
        return 0.0
    return second_order_doppler(t_meas, theta_k) - second_order_doppler(t_ref, theta_k)


@dataclass(frozen=True)
class PhaseMatch:
    """Una fase candidata con su grado de compatibilidad."""
    sample: str
    klass: str
    oxidation_state: str
    temperature_k: float | None
    delta: float | None
    quad: float | None
    bhf: float | None
    site: int | None
    site_total: int | None
    reference: str
    reference_url: str
    distance: float          # 0 = idéntico; menor es mejor
    score: float             # 1/(1+distance) ∈ (0, 1]; mayor es mejor
    #: ``"reference"`` (base del programa) o ``"user"`` (biblioteca propia,
    #: :mod:`core.compound_library`); de esta, su compuesto, entrada, color y
    #: condiciones de medida.
    source: str = "reference"
    compound_id: str | None = None
    entry_id: str | None = None
    color: str | None = None
    conditions: str = ""
    #: δ sumado a la referencia por el Doppler de 2º orden (T ref → T medida).
    delta_shift: float = 0.0
    #: El medio de la entrada no es el de la medida (penalizado).
    medium_mismatch: bool = False
    site_label: str = ""

    @property
    def score_pct(self) -> float:
        return 100.0 * self.score


@lru_cache(maxsize=4)
def load_reference_db(path: str | None = None) -> tuple[dict, ...]:
    """Carga (y cachea) la base de datos de referencia como tupla de dicts."""
    paths = (Path(path),) if path else (DEFAULT_DB_PATH, *ISOTOPE_DB_PATHS)
    return tuple(e for p in paths if p.exists()
                 for e in json.loads(p.read_text(encoding="utf-8")))


def _infer_kind(delta: float | None, quad: float | None, bhf: float | None) -> str:
    """Deduce el tipo de componente a partir de los parámetros disponibles."""
    if bhf is not None and bhf > MAGNETIC_BHF_MIN_T:
        return "Sextete"
    if quad is not None and abs(quad) > 1e-6:
        return "Doblete"
    return "Singlete"


def _ref_is_magnetic(entry: dict) -> bool:
    b = entry.get("Bhf_T")
    return b is not None and float(b) > MAGNETIC_BHF_MIN_T


def suggest_phases(
    delta: float,
    quad: float | None = None,
    bhf: float | None = None,
    *,
    kind: str | None = None,
    temperature: float | None = None,
    medium: str = "",
    theta_k: float = DEBYE_THETA_K,
    tol_delta: float = TOL_DELTA,
    tol_quad: float = TOL_QUAD,
    tol_bhf: float = TOL_BHF,
    top_n: int = 6,
    db: tuple[dict, ...] | None = None,
) -> list[PhaseMatch]:
    """Devuelve hasta ``top_n`` fases de referencia compatibles, mejor primero.

    Parameters
    ----------
    delta, quad, bhf:
        Parámetros de la componente (mm/s, mm/s, T). ``quad``/``bhf`` opcionales.
    kind:
        ``"Sextete"`` / ``"Doblete"`` / ``"Singlete"``. Si es ``None`` se infiere.
    temperature:
        Temperatura de medida (K). Si se conoce (y la de la referencia), el δ
        de la referencia se corrige por el Doppler de 2º orden y la diferencia
        de temperaturas desempata suavemente.
    medium:
        Medio de la medida (códigos de :mod:`core.compound_library`); una
        entrada con otro medio se penaliza (:data:`MEDIUM_PENALTY`). Las de la
        base del programa son sólidos.
    tol_*:
        Escala de normalización por dimensión (mm/s y T).
    """
    entries = db if db is not None else load_reference_db()
    # Solo las del isótopo activo (sin marca, ⁵⁷Fe: toda la base del programa).
    from core.constants import active_isotope_name
    from core.isotopes import DEFAULT_ISOTOPE
    active = active_isotope_name()
    entries = [e for e in entries if (e.get("isotope") or DEFAULT_ISOTOPE) == active]
    if not entries:
        return []
    if kind is None:
        kind = _infer_kind(delta, quad, bhf)
    magnetic = kind == "Sextete"

    matches: list[PhaseMatch] = []
    for e in entries:
        ref_mag = _ref_is_magnetic(e)
        # Gating de régimen: una componente magnética sólo casa con refs magnéticas.
        if magnetic != ref_mag:
            continue

        terms: list[float] = []
        rd = e.get("IS_mm_s")
        rt = e.get("T_K")
        shift = temperature_shift(None if rt is None else float(rt), temperature, theta_k)
        if rd is not None and delta is not None:
            terms.append(((delta - (float(rd) + shift)) / tol_delta) ** 2)
        else:
            continue  # sin δ no hay comparación útil

        if kind in ("Sextete", "Doblete") and quad is not None:
            rq = e.get("QS_mm_s")
            if rq is not None:
                # Signo de ΔEQ ambiguo en sextetes; comparar magnitudes.
                a, b = (abs(quad), abs(float(rq))) if magnetic else (quad, float(rq))
                w = 0.5 if magnetic else 1.0  # en sextetes el quad pesa menos
                terms.append(w * ((a - b) / tol_quad) ** 2)

        if magnetic and bhf is not None:
            rb = e.get("Bhf_T")
            if rb is not None:
                terms.append(((bhf - float(rb)) / tol_bhf) ** 2)

        if not terms:
            continue
        distance = (sum(terms) / len(terms)) ** 0.5

        # Desempate suave por temperatura (ΔEQ y B también cambian con T).
        if temperature is not None and rt is not None:
            distance += 0.15 * abs(temperature - float(rt)) / TOL_TEMP
        ref_medium = str(e.get("medium") or ("solid" if e.get("source") != "user" else ""))
        mismatch = bool(medium and ref_medium and medium != ref_medium)
        if mismatch:
            distance += MEDIUM_PENALTY

        matches.append(PhaseMatch(
            sample=e.get("sample", "?"),
            klass=e.get("class", ""),
            oxidation_state=str(e.get("oxidation_state", "")),
            temperature_k=(float(rt) if rt is not None else None),
            delta=(float(rd) if rd is not None else None),
            quad=(float(e["QS_mm_s"]) if e.get("QS_mm_s") is not None else None),
            bhf=(float(e["Bhf_T"]) if e.get("Bhf_T") is not None else None),
            site=e.get("site"),
            site_total=e.get("site_total"),
            reference=e.get("reference", ""),
            reference_url=e.get("reference_url", ""),
            distance=distance,
            score=1.0 / (1.0 + distance),
            source=str(e.get("source") or "reference"),
            compound_id=e.get("compound_id"),
            entry_id=e.get("entry_id"),
            color=e.get("color"),
            conditions=str(e.get("conditions") or ""),
            delta_shift=shift,
            medium_mismatch=mismatch,
            site_label=str(e.get("site_label") or ""),
        ))

    matches.sort(key=lambda m: m.distance)
    # Deduplicar por (fase, sitio) conservando el mejor, manteniendo orden.
    # (Cada entrada de la biblioteca propia cuenta aparte: son condiciones
    # de medida distintas.)
    seen: set[tuple] = set()
    unique: list[PhaseMatch] = []
    for m in matches:
        key = (m.sample, m.site, m.entry_id)
        if key in seen:
            continue
        seen.add(key)
        unique.append(m)
        if len(unique) >= top_n:
            break
    return unique
