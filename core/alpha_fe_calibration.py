"""Calibración guiada con un α-Fe: comprobar el sextete, Vmax nominal y pasos.

Por dentro es un ajuste de sextete normal; esto solo decide, de forma que se
pueda enseñar, lo que un usuario con experiencia haría a mano:

1. :func:`check_alpha_fe` busca los seis mínimos y comprueba que son el patrón
   de un α-Fe: tres parejas con el mismo centro y separaciones en la razón del
   patrón de líneas activo. Si no lo son, lo dice y por qué.
2. La Vmax nominal sale de comparar esas separaciones con las de un sextete a
   33.0 T (el campo de referencia de la calibración): el eje de velocidad es
   lineal en Vmax, también con onda senoidal, así que basta un factor.
3. :data:`STEPS` dice qué se fija en cada ajuste. Vmax y B escalan igual el
   espectro, así que B se queda en 33.0 T siempre; ΔEQ es 0 en el α-Fe (red
   cúbica). Primero, intensidades 3:2:1 y anchuras iguales; luego se liberan;
   al final se ajusta Vmax.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from core.component_detection import detect_minima
from core.constants import BHF_DEFAULT_T, fe57_sextet_positions

#: Tolerancia de las razones de separación (2-5)/(1-6) y (3-4)/(1-6).
RATIO_TOL = 0.04
#: Tolerancia del centro de las tres parejas: la mayor de esta cifra (mm/s) y
#: media anchura de línea.
CENTER_TOL = 0.06


@dataclass
class AlphaFeCheck:
    """Lo que se vio al buscar el sextete del α-Fe (todo en el eje actual)."""
    ok: bool
    reason: str = ""                     # clave si no vale: few_lines / pattern / center
    lines: list[float] = field(default_factory=list)       # 6 posiciones (mm/s)
    widths: list[float] = field(default_factory=list)      # FWHM de cada línea
    depths: list[float] = field(default_factory=list)
    separations: list[float] = field(default_factory=list)  # 1-6, 2-5, 3-4
    expected: list[float] = field(default_factory=list)     # las mismas a 33.0 T
    ratio_errors: list[float] = field(default_factory=list)  # (2-5)/(1-6), (3-4)/(1-6)
    centers: list[float] = field(default_factory=list)      # centro de cada pareja
    scale: float = float("nan")          # Vmax nominal / Vmax actual
    vmax: float = float("nan")           # Vmax con la que se midió el eje
    vmax_nominal: float = float("nan")
    delta: float = float("nan")          # δ estimado (respecto a la fuente)
    gamma: float = float("nan")          # Γ estimada (mm/s)
    baseline: float = float("nan")

    @property
    def center_spread(self) -> float:
        return float(np.ptp(self.centers)) if self.centers else float("nan")


def expected_separations(bhf_t: float = BHF_DEFAULT_T) -> np.ndarray:
    """Separaciones 1-6, 2-5 y 3-4 (mm/s) del patrón activo a ``bhf_t``."""
    pos = np.sort(np.asarray(fe57_sextet_positions(bhf_t), dtype=float))
    return np.array([pos[5] - pos[0], pos[4] - pos[1], pos[3] - pos[2]])


def _refine_minimum(v: np.ndarray, y: np.ndarray, peak: dict) -> float:
    """Posición del mínimo por debajo del canal: parábola sobre los puntos a
    menos de media anchura (la detección da el canal más cercano, y en la
    Vmax nominal eso pesa un ~0.4 %)."""
    x0 = float(peak["pos"])
    half = max(0.5 * float(peak.get("width") or 0.0), 0.0)
    near = np.abs(v - x0) <= max(half, 2.5 * float(np.median(np.abs(np.diff(v)))))
    if np.count_nonzero(near) < 5:
        return x0
    a, b, _c = np.polyfit(v[near] - x0, y[near], 2)
    if a <= 0:
        return x0
    x = x0 - b / (2 * a)
    return float(x) if abs(x - x0) <= max(half, 1e-9) else x0


def check_alpha_fe(v, y, vmax: float, *, bhf_t: float = BHF_DEFAULT_T) -> AlphaFeCheck:
    """Busca el sextete de un α-Fe en ``(v, y)`` (eje medido con ``vmax``).

    Toma los seis mínimos más hondos. Vale si las razones de separación de
    las tres parejas son las del patrón (±:data:`RATIO_TOL`) y las tres tienen
    el mismo centro. Da la Vmax nominal (la que pondría las líneas donde las
    pone un campo de ``bhf_t``) y los valores de partida del ajuste.
    """
    v = np.asarray(v, dtype=float)
    y = np.asarray(y, dtype=float)
    peaks, baseline, _slope = detect_minima(v, y)
    out = AlphaFeCheck(ok=False, vmax=float(vmax), baseline=float(baseline))
    if len(peaks) < 6:
        out.reason = "few_lines"
        out.lines = [float(p["pos"]) for p in peaks]
        return out
    six = sorted(sorted(peaks, key=lambda p: p["smooth_depth"], reverse=True)[:6],
                 key=lambda p: p["pos"])
    pos = np.array([_refine_minimum(v, y, p) for p in six], dtype=float)
    out.lines = pos.tolist()
    out.widths = [float(p["width"]) for p in six]
    out.depths = [float(p["depth"]) for p in six]
    sep = np.array([pos[5] - pos[0], pos[4] - pos[1], pos[3] - pos[2]])
    exp = expected_separations(bhf_t)
    out.separations, out.expected = sep.tolist(), exp.tolist()
    out.centers = [float((pos[5] + pos[0]) / 2), float((pos[4] + pos[1]) / 2),
                   float((pos[3] + pos[2]) / 2)]
    ratios = sep[1:] / sep[0]
    out.ratio_errors = (np.abs(ratios / (exp[1:] / exp[0]) - 1.0)).tolist()
    gamma = float(np.median(out.widths)) if out.widths else 0.0
    # Factor de escala por mínimos cuadrados sobre las tres separaciones.
    k = float(np.dot(sep, exp) / np.dot(sep, sep)) if np.all(sep > 0) else float("nan")
    out.scale = k
    out.vmax_nominal = float(vmax) * k
    out.delta = float(np.mean(out.centers)) * k
    out.gamma = gamma * k
    if not np.all(sep > 0) or max(out.ratio_errors) > RATIO_TOL:
        out.reason = "pattern"
        return out
    if out.center_spread > max(CENTER_TOL, 0.5 * gamma):
        out.reason = "center"
        return out
    out.ok = True
    return out


@dataclass(frozen=True)
class CalibrationStep:
    """Qué se fija (con su valor) y qué se ajusta en un paso."""
    key: str
    fixed: dict                 # parámetro del sextete → valor fijo (None = el actual)
    free: tuple[str, ...]
    fit_vmax: bool


#: Los tres ajustes, en orden. B y ΔEQ quedan fijos en todos: B escala igual
#: que Vmax (no se pueden ajustar a la vez) y en el α-Fe ΔEQ = 0.
STEPS = (
    CalibrationStep(
        "first",
        fixed={"bhf": BHF_DEFAULT_T, "quad": 0.0, "int1": 3.0, "int2": 2.0,
               "gamma2": 1.0, "gamma3": 1.0},
        free=("delta", "gamma1", "depth"), fit_vmax=False),
    CalibrationStep(
        "relax",
        fixed={"bhf": BHF_DEFAULT_T, "quad": 0.0},
        free=("delta", "gamma1", "gamma2", "gamma3", "depth", "int1", "int2"),
        fit_vmax=False),
    CalibrationStep(
        "vmax",
        fixed={"bhf": BHF_DEFAULT_T, "quad": 0.0},
        free=("delta", "gamma1", "gamma2", "gamma3", "depth", "int1", "int2"),
        fit_vmax=True),
)


def step(key: str) -> CalibrationStep:
    return next(s for s in STEPS if s.key == key)


def starting_values(check: AlphaFeCheck) -> dict:
    """Valores de partida del sextete (con la Vmax nominal ya puesta)."""
    depth = float(np.mean(check.depths)) * 2.0 if check.depths else 0.1
    return {"delta": float(check.delta), "gamma1": max(0.1, float(check.gamma)),
            "depth": max(1e-3, depth)}
