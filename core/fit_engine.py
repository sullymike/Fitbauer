"""Motor de ajuste discreto, puro (sin dependencias de GUI).

API basada en un :class:`FitState` plano (diccionarios y arrays). El mismo
motor puede ser invocado desde la GUI Qt o un script CLI.

Cobertura actual: ajuste discreto (sextetes / doblete / singlete) con
multistart determinista, pérdida robusta (linear / soft_l1 / huber),
verosimilitud Gauss o Poisson IRLS, ajuste opcional de vmax / folding
center / σ Voigt, y modelo de absorbente fino (lineal) o grueso
(saturación) vía ``sat_scale``.

El modo de distribución P(BHF) sigue en ``mossbauer_distribution.py``;
este motor lo deja fuera por ahora.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Callable
import functools
import time

from mossbauer_i18n import tr

from contextlib import nullcontext

import numpy as np
from scipy.optimize import least_squares, differential_evolution

from core.physics import (
    LINE_PROFILE_KIND as _DEFAULT_PROFILE,  # noqa: F401 (sólo doc)
    component_absorption,
    intensity_convention,
    relaxation_convention,
    line_asymmetry,
    sextet_absorption,
    total_model,
)
from core.constants import SEXTET_PARAM_NAMES, isotope, sextet_pattern, uses_model_isotope
from core.folding import (
    canonical_fold_mode,
    channel_widths,
    fold_integer_or_half,
    is_pair_averaged,
    sine_velocity_axis,
    symmetry_center_to_c0,
    triangular_velocity_axis,
)
from core.profile_likelihood import asymmetric_intervals
from core.residual_diagnostics import residual_diagnostics


# ── Tipos públicos ────────────────────────────────────────────────────────


@dataclass
class Component:
    """Configuración de una componente del modelo discreto."""
    idx: int
    enabled: bool = False
    kind: str = "Sextete"            # "Sextete" / "Doblete" / "Singlete" / "Relajacion" / "BlumeTjon" / "NeelSize"
    intensity_mode: str = "free"     # "free" / "texture"
    quad_treatment: str = "1st_order"
    # "1st_order" / "kundig_fixed" / "kundig_powder"


@dataclass
class FitState:
    """Estado completo necesario para evaluar el modelo y lanzar un ajuste.

    Todos los campos son tipos planos (numpy / dict / list) sin referencias
    a Tk u otras dependencias de UI.
    """
    velocity: np.ndarray
    y_data: np.ndarray
    sigma_data: np.ndarray | None       # ruido (Poisson normalizado o constante)
    values: dict[str, float]            # todos los parámetros (sN_*, baseline, slope, vmax, voigt_sigma, sat_scale)
    fixed: dict[str, bool]
    bounds: dict[str, tuple[float, float]]
    components: list[Component]
    constraints: list[dict] = field(default_factory=list)
    # Cotas blandas por parámetro, dentro de ``bounds``: el ajuste trabaja en
    # ellas y suelta hasta la dura la que quede pegada al final. Ver
    # params.COMPONENT_SOFT_BOUNDS.
    soft_bounds: dict[str, tuple[float, float]] = field(default_factory=dict)
    # opciones
    likelihood: str = "gauss"           # "gauss" / "poisson"
    robust_loss: str = "linear"         # "linear" / "soft_l1" / "huber"
    line_profile: str = "Lorentziana"   # "Lorentziana" / "Voigt"
    voigt_sigma: float = 0.05
    propagate_calib: bool = False
    sigma_vmax: float | None = None     # σ_calib si propagate_calib=True
    global_opt: bool = False            # pre-pasada DE
    fit_velocity: bool = False
    fit_center: bool = False
    fit_sigma: bool = False
    absorber_model: str = "thin"        # "thin" / "thickness" / "transmission"
    # σ ABSOLUTA: la incertidumbre por canal es la estadística de conteo, que se
    # conoce. Con True (defecto) la covarianza NO se reescala por χ²red, igual
    # que NORMOS. Con False se
    # reescala (convenio ``absolute_sigma=False`` de scipy), que es lo que hay
    # que hacer cuando las σ solo son correctas salvo un factor global.
    absolute_sigma: bool = True
    # Convenio de las razones int1/int2 entre líneas de una componente:
    # "depth" (histórico) o "area" (físico / NORMOS D13-D23). Ver
    # core.physics.INTENSITY_CONVENTION.
    intensity_convention: str = "depth"
    # Relajación polarizada: "blume" (físico) o "normos" (como NORMOS-SITE).
    # Ver core.physics.RELAX_CONVENTION.
    relax_convention: str = "blume"
    # Patrón de posiciones del sexteto ("normos" / "legacy"). None = no
    # tocar el convenio global (rutas que construyen el estado a mano).
    sextet_pattern: str | None = None
    # Isótopo Mössbauer (core.isotopes). None = no tocar el global.
    isotope: str | None = None
    drive_form: str = "triangular"      # "triangular" / "sine" (eje v = vmax·sin)
    # Plegado de las cuentas por canal (ver core.folding.FOLD_MODES) y sentido
    # del eje. Sin doblar, cada punto es un canal (σ = √cuentas, no √(c/2)).
    fold_mode: str = "fold"
    reverse_velocity: bool = False
    multistart_n: int = 8               # nº de réplicas perturbadas (+1 base)
    channel_sub: int = 1                # integración del modelo sobre el canal (1 = centro)
    # Escalado global automático (banco NORMOS §6.10): si tras el multistart el
    # mejor χ²red sigue siendo > umbral, se hace una pasada DE + refinado local.
    # El multistart local fallaba ~40 % con sextetos solapados y arranques
    # ±15 %; la pre-pasada DE recuperó el 100 % de los casos probados.
    auto_global: bool = False
    auto_global_chi2: float = 10.0
    # Estrategia: "explore" = multiarranque (+ DE opcional/automática), lo de
    # siempre; "local" = un único mínimos cuadrados desde los valores
    # actuales, sin perturbaciones ni búsqueda global.
    fit_strategy: str = "explore"
    # Paso máximo por iteración en modo local, en fracción del rango de cotas
    # de cada parámetro (0 = sin límite: TRF elige su región de confianza).
    max_step_frac: float = 0.0
    # Re-folding del centro (portado del Tk): cuentas crudas sin doblar y
    # normalización de referencia. Si se proporcionan y fit_center=True, el
    # residuo vuelve a doblar las cuentas en el centro de prueba en cada
    # iteración (recalculando y y σ), igual que la GUI Tk. Sin ellas, fit_center
    # no afecta al modelo (datos ya doblados).
    counts: np.ndarray | None = None
    norm_factor: float | None = None
    # Máscara: rangos de velocidad (mm/s) que el ajuste no usa. Los canales
    # se deciden al empezar, con el eje de partida (ver core.fit_mask).
    fit_mask: list = field(default_factory=list)


def restrict_to_own_axis(state: "FitState", *, is_counts: bool = True) -> "FitState":
    """Deja ``state`` listo para un espectro con eje de velocidad propio.

    Fuente única para la ventana, la serie y la sesión sin ventana. El eje del
    fichero ya es la velocidad de cada punto, así que:

    - no hay Vmax ni centro que ajustar (ni cuentas por canal que volver a
      doblar);
    - cada punto es una medida, no el promedio de dos canales: ``single_sweep``
      (si no, la σ de Poisson se dividía por dos);
    - la forma de onda no interviene: con ``sine`` el residuo construía otro eje
      con ``sine_velocity_axis`` en vez de usar el del fichero;
    - sin cuentas (transmisión, absorción) no hay Poisson: pesos con la σ del
      fichero.

    Modifica ``state`` y lo devuelve.
    """
    state.fit_velocity = False
    state.fit_center = False
    state.counts = None
    state.fold_mode = "single_sweep"
    state.drive_form = "triangular"
    state.reverse_velocity = False
    if not is_counts:
        state.likelihood = "gauss"
        state.norm_factor = None
    return state


def fit_kept_channels(state: "FitState") -> np.ndarray | None:
    """Canales que usa el ajuste, o ``None`` si no hay máscara."""
    from core.fit_mask import kept_channels, normalize_ranges
    if not normalize_ranges(getattr(state, "fit_mask", None)):
        return None
    keep = kept_channels(state.velocity, state.fit_mask)
    return None if bool(keep.all()) else keep


@dataclass
class FitResult:
    values: dict[str, float]
    errors: dict[str, float]
    free_keys: list[str]
    cov: np.ndarray | None
    stats: dict[str, float]
    correlations: dict[str, object]
    n_starts: int
    success: bool
    #: Cotas con que se ajustó cada parámetro (las generales o las propias).
    bounds: dict[str, tuple[float, float]] = field(default_factory=dict)
    #: Un registro por arranque: ``{"label": "base"|"perturbed"|"global"|
    #: "auto_global"|"local", "n": nº, "cost": χ²/2, "x": [...]}``.
    starts: list[dict] = field(default_factory=list)
    #: Arranque del que sale la solución (``{"label", "n"}``), o vacío.
    best_start: dict = field(default_factory=dict)
    #: Parámetros que acabaron en su cota BLANDA y se reajustaron desde esa
    #: solución con la cota dura (paso 5c). No es un punto de partida nuevo:
    #: no cuenta en ``n_starts`` ni va en ``starts``.
    bound_releases: list[str] = field(default_factory=list)


def parameters_at_bounds(result: "FitResult", rel_tol: float = 1e-4
                         ) -> list[tuple[str, float, str, float]]:
    """Parámetros libres que acabaron pegados a una cota del ajuste.

    Devuelve ``(clave, valor, "min"|"max", cota)``. En una cota el error por
    covarianza no tiene sentido (el óptimo no es un mínimo libre) y suele
    indicar que la cota, el modelo o el punto de partida no son adecuados.
    """
    out: list[tuple[str, float, str, float]] = []
    for key in result.free_keys:
        if key not in result.bounds or key not in result.values:
            continue
        lo, hi = (float(b) for b in result.bounds[key])
        v = float(result.values[key])
        span = hi - lo if np.isfinite(hi - lo) and hi > lo else max(1.0, abs(v))
        tol = rel_tol * span
        if np.isfinite(lo) and v <= lo + tol:
            out.append((key, v, "min", lo))
        elif np.isfinite(hi) and v >= hi - tol:
            out.append((key, v, "max", hi))
    return out


# ── Utilidades puras ──────────────────────────────────────────────────────


def apply_constraints(values: dict[str, float], constraints: list[dict]) -> dict[str, float]:
    """``target = factor·source + offset`` aplicado in-place sobre una copia."""
    out = dict(values)
    for c in constraints:
        try:
            t = c["target"]
            s = c["source"]
            factor = float(c.get("factor", 1.0))
            offset = float(c.get("offset", 0.0))
        except (KeyError, TypeError, ValueError):
            continue
        if s in out and t in out:
            out[t] = factor * out[s] + offset
    return out


def texture_to_intensities(t: float) -> tuple[float, float, float]:
    """Textura → (i1, i2, i3) del sextete con eje aleatorio (portado del Tk).

    Con ``t = sin²θ`` (θ entre B y k_γ): W₁,₆:W₂,₅:W₃,₄ = 3 : 4t/(2−t) : 1.
    t=2/3 ⇒ 3:2:1 (polvo aleatorio); t=1 ⇒ 3:4:1; t=0 ⇒ 3:0:1.
    """
    t = max(0.0, min(1.0, float(t)))
    denom = max(2.0 - t, 1e-9)
    return 3.0, 4.0 * t / denom, 1.0


def _apply_texture(values: dict[str, float], components: list[Component]) -> dict[str, float]:
    """Deriva i1,i2,i3 desde ``s{idx}_texture`` para sextetes en modo textura."""
    out = values
    for comp in components:
        if comp.intensity_mode != "texture" or comp.kind != "Sextete":
            continue
        tkey = f"s{comp.idx}_texture"
        if tkey not in out:
            continue
        i1, i2, i3 = texture_to_intensities(out[tkey])
        if out is values:
            out = dict(values)
        out[f"s{comp.idx}_int1"] = i1
        out[f"s{comp.idx}_int2"] = i2
        out[f"s{comp.idx}_int3"] = i3
    return out


def resolve_values(
    values: dict[str, float], components: list[Component],
    constraints: list[dict] | None = None,
    bounds: dict[str, tuple[float, float]] | None = None,
) -> dict[str, float]:
    """Resolución completa de parámetros (equivalente al Tk).

    1. Deriva intensidades de los sextetes en modo textura.
    2. Aplica las restricciones lineales ``target = factor·source + offset`` de
       forma encadenada (itera hasta 6 veces), recortando cada destino a sus
       límites si se dan en ``bounds``.
    3. Re-aplica la textura por si una restricción tocó ``s{idx}_texture``.
    """
    out = _apply_texture(values, components)
    if out is values:
        out = dict(values)
    cons = list(constraints or [])
    if cons:
        for _ in range(6):  # permite cadenas cortas de dependencias
            changed = False
            for c in cons:
                try:
                    t = str(c["target"]); s = str(c["source"])
                    factor = float(c.get("factor", 1.0))
                    offset = float(c.get("offset", 0.0))
                except (KeyError, TypeError, ValueError):
                    continue
                if s not in out or t not in out:
                    continue
                old = out[t]
                new = factor * out[s] + offset
                if bounds and t in bounds:
                    lo, hi = bounds[t]
                    new = max(lo, min(hi, new))
                out[t] = new
                changed = changed or abs(new - old) > 1e-12
            if not changed:
                break
        out = _apply_texture(out, components)
    return out


def _refold_at_center(
    counts: np.ndarray, center: float, fallback_norm: float,
    n_points: int | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Re-pliega las cuentas crudas en ``center`` y devuelve (y, σ) normalizados.

    Réplica del ``data_for_center`` de la GUI Tk: dobla al estilo Normos, normaliza
    por el percentil 90 (cae a ``fallback_norm`` si es 0) y estima σ Poisson del
    promedio de dos canales (Var ≈ g·folded/2, g = :func:`core.folding.fold_noise_factor`
    por el suavizado de la interpolación), con un suelo para evitar pesos
    infinitos. Si ``n_points`` es menor que el espectro doblado en un número par
    de canales, recorta bordes simétricamente (mismo criterio que
    ``fold_and_normalize`` con ``edge_trim``) para casar con la malla del modelo.
    """
    folded, _pairs = fold_integer_or_half(counts, center)
    if n_points is not None and folded.size > n_points:
        k, rem = divmod(folded.size - n_points, 2)
        if rem == 0 and k > 0:
            folded = folded[k:-k]
    if folded.size:
        norm = float(np.percentile(folded, 90))
    else:
        norm = fallback_norm
    if not norm:
        norm = fallback_norm or 1.0
    y = folded / norm
    from core.folding import fold_noise_factor
    var = fold_noise_factor(center) * folded / 2.0     # interpolar suaviza el ruido
    sig = np.sqrt(np.maximum(var, 1.0)) / max(norm, 1e-12)
    return y, np.maximum(sig, 1e-9)


def _build_components_list(values: dict[str, float], components: list[Component]) -> list[tuple]:
    """Construye la lista que ``total_model`` espera."""
    out = []
    for comp in components:
        if not comp.enabled:
            continue
        p = f"s{comp.idx}_"
        params = np.array(
            [values.get(p + name, 0.0) for name in SEXTET_PARAM_NAMES], dtype=float
        )
        if comp.kind == "Relajacion":
            extras = {
                "blocked_fraction": float(values.get(f"s{comp.idx}_relax_fraction", 1.0)),
                "log10_nu": float(values.get(f"s{comp.idx}_relax_log_nu", 5.0)),
            }
            out.append((comp.kind, params, extras))
        elif comp.kind == "BlumeTjon":
            extras = {
                "log10_nu": float(values.get(f"s{comp.idx}_relax_log_nu", 5.0)),
                "polarization": float(
                    values.get(f"s{comp.idx}_relax_polarization", 0.0)),
                "bext": float(values.get(f"s{comp.idx}_relax_bext", 0.0)),
            }
            out.append((comp.kind, params, extras))
        elif comp.kind == "NeelSize":
            extras = {
                "temperature_k": float(values.get(f"s{comp.idx}_neel_temp_k", 300.0)),
                "log10_keff": float(values.get(f"s{comp.idx}_neel_log10_keff", 4.0)),
                "mean_d_nm": float(values.get(f"s{comp.idx}_neel_mean_d_nm", 8.0)),
                "sigma_lognormal": float(values.get(f"s{comp.idx}_neel_sigma", 0.25)),
                "log10_tau0": float(values.get(f"s{comp.idx}_neel_log10_tau0", -9.0)),
                "n_bins": int(round(float(values.get(f"s{comp.idx}_neel_bins", 20.0)))),
            }
            out.append((comp.kind, params, extras))
        elif comp.kind == "Sextete" and comp.quad_treatment != "1st_order":
            beta_deg = float(values.get(f"s{comp.idx}_beta", 0.0))
            extras = {
                "treatment": comp.quad_treatment,
                "beta": float(np.deg2rad(beta_deg)),
                "n_quad": 20,
            }
            if comp.quad_treatment in ("hamiltonian", "hamiltonian_sc"):
                extras["eta"] = float(values.get(f"s{comp.idx}_eta", 0.0))
                extras["phi"] = float(np.deg2rad(
                    float(values.get(f"s{comp.idx}_phi", 0.0))))
            if comp.quad_treatment == "hamiltonian_sc":
                # Cristal único: dirección del haz γ en el marco del EFG
                # (BEX/GAX de NORMOS-SITE, en grados).
                extras["beam_theta"] = float(np.deg2rad(
                    float(values.get(f"s{comp.idx}_bex", 0.0))))
                extras["beam_phi"] = float(np.deg2rad(
                    float(values.get(f"s{comp.idx}_gax", 0.0))))
            out.append((comp.kind, params, extras))
        else:
            out.append((comp.kind, params))
    return out


#: Parada por estancamiento: si en las últimas ``STALL_ITERATIONS`` iteraciones
#: el χ² ha bajado menos de ``STALL_DCHI2`` en total, el optimizador para. Pasa
#: en modelos degenerados (una componente que se queda sin profundidad y deja
#: sus demás parámetros sin determinar): el optimizador avanzaba a pasos
#: minúsculos miles de iteraciones (OMBD 0.7, estrato U). Un Δχ² de 0,01 no
#: tiene sentido estadístico (1 es una desviación estándar en un parámetro).
#: El ajuste lo dice: ``stats["stalled"]`` y un aviso del diagnóstico.
STALL_ITERATIONS = 50
STALL_DCHI2 = 0.01


@functools.lru_cache(maxsize=1)
def _lsq_has_callback() -> bool:
    import inspect
    return "callback" in inspect.signature(least_squares).parameters


def _least_squares(fun, x0, **kwargs):
    """``scipy.optimize.least_squares`` con la parada por estancamiento.

    Con un SciPy sin ``callback`` (anterior a 1.16) se ajusta como siempre.
    El resultado lleva ``stalled`` (True si paró por estancamiento) y, en ese
    caso, ``success`` = True: el χ² ya no mejoraba."""
    hist: list[float] = []

    def _stall(intermediate_result):
        hist.append(2.0 * float(intermediate_result.cost))
        if (len(hist) > STALL_ITERATIONS
                and hist[-STALL_ITERATIONS - 1] - hist[-1] < STALL_DCHI2):
            raise StopIteration

    if _lsq_has_callback() and "callback" not in kwargs:
        kwargs["callback"] = _stall
    res = least_squares(fun, x0, **kwargs)
    res.stalled = bool(getattr(res, "status", None) == -2)
    if res.stalled:
        res.success = True
    return res


@functools.lru_cache(maxsize=16)
def _gauss_legendre(n: int) -> tuple[np.ndarray, np.ndarray]:
    """Nodos y pesos de Gauss-Legendre (se calculan una vez por orden)."""
    x, w = np.polynomial.legendre.leggauss(int(n))
    x.setflags(write=False)
    w.setflags(write=False)
    return x, w


def model_from_values(
    velocity: np.ndarray,
    values: dict[str, float],
    components: list[Component],
    constraints: list[dict] | None = None,
    absorber_model: str = "thin",
    bounds: dict[str, tuple[float, float]] | None = None,
    channel_sub: int = 1,
    drive_form: str = "triangular",
) -> np.ndarray:
    """Evalúa el modelo total dado un estado de parámetros plano.

    ``channel_sub`` > 1 integra el modelo sobre la anchura del canal con
    cuadratura Gauss-Legendre de ese orden (mejora banco NORMOS §6.6: evita
    el sesgo de Γ cuando el canal no es ≪ Γ). Con 1 (default) evalúa en el
    centro del canal (comportamiento histórico).
    """
    vals = resolve_values(values, components, constraints or [], bounds)
    comps = _build_components_list(vals, components)
    baseline = float(vals.get("baseline", 1.0))
    slope = float(vals.get("slope", 0.0))
    curv = float(vals.get("curv", 0.0) or 0.0)
    curv3 = float(vals.get("curv3", 0.0) or 0.0)
    curv4 = float(vals.get("curv4", 0.0) or 0.0)
    sat_scale: float | None = None
    transmission_src: float | None = None
    transmission_frac = 1.0
    if absorber_model == "thickness":
        s = vals.get("sat_scale")
        if s is not None:
            try:
                s = float(s)
                if np.isfinite(s) and s > 0:
                    sat_scale = s
            except (TypeError, ValueError):
                pass
    elif absorber_model == "transmission":
        transmission_src = max(0.0, float(vals.get("src_fwhm", 0.0) or 0.0))
        transmission_frac = float(vals.get("src_frac", 1.0) or 1.0)

    # La asimetría de línea (AKS de NORMOS) es un parámetro GLOBAL del modelo
    # que vive en una variable de módulo de core.physics: se fija aquí y se
    # restaura al salir para no contaminar otras rutas de evaluación.
    with line_asymmetry(float(vals.get("line_asym", 0.0) or 0.0)):
        n_sub = max(1, int(channel_sub))
        if n_sub == 1:
            return total_model(velocity, baseline, slope, comps,
                               sat_scale=sat_scale, curv=curv,
                               transmission_src=transmission_src,
                               curv3=curv3, curv4=curv4,
                               transmission_frac=transmission_frac)
        vel = np.asarray(velocity, dtype=float)
        # Anchura de cada canal (constante salvo con forma de onda senoidal).
        dv = channel_widths(vel, drive_form)
        x, w = _gauss_legendre(n_sub)
        kw = dict(sat_scale=sat_scale, curv=curv, transmission_src=transmission_src,
                  curv3=curv3, curv4=curv4, transmission_frac=transmission_frac)
        if transmission_src is None and vel.ndim == 1:
            # Modelo punto a punto (delgado o saturación): los n_sub ejes
            # desplazados se evalúan en UNA llamada (n_sub × menos sobrecarga
            # de Python por línea y componente) y se suman en el mismo orden
            # que el bucle, así que el resultado es idéntico.
            grid = vel[None, :] + (0.5 * dv) * x[:, None]
            rows = total_model(grid.ravel(), baseline, slope, comps, **kw
                               ).reshape(n_sub, vel.size)
            acc = np.zeros_like(vel)
            for k in range(n_sub):
                acc = acc + 0.5 * w[k] * rows[k]
            return acc
        # La integral de transmisión convoluciona a lo largo del eje: cada eje
        # desplazado por separado.
        acc = np.zeros_like(vel)
        for xk, wk in zip(x, w):
            acc = acc + 0.5 * wk * total_model(
                vel + 0.5 * dv * float(xk), baseline, slope, comps, **kw)
        return acc


# ── Construcción del residual ─────────────────────────────────────────────


def _make_residual(state: FitState, free_keys: list[str], *,
                   apply_mask: bool = True) -> Callable[[np.ndarray], np.ndarray]:
    """Crea la función residuo a minimizar.

    El vector ``x`` contiene primero los valores de ``free_keys``, después
    (opcionalmente) ``vmax``, ``center`` y ``voigt_sigma`` si están como
    parámetros libres globales.
    """
    base_values = dict(state.values)
    y = state.y_data
    sigma_data = state.sigma_data
    likelihood = state.likelihood
    profile = state.line_profile
    # Los flags solo activan un parámetro extra en x si la clave existe en
    # values: mismas condiciones que al construir x0 en fit_discrete (si no,
    # se desalinea el vector de parámetros).
    fit_velocity = state.fit_velocity and "vmax" in base_values
    fit_center = state.fit_center and "center" in base_values
    fit_sigma = (state.fit_sigma and profile == "Voigt"
                 and "voigt_sigma" in base_values)
    # Drive senoidal: el eje v = vmax·sin(2π(i−c0)/N) se reconstruye por iteración
    # (a partir de vmax/center de prueba); los datos y/σ NO cambian con c0/vmax
    # (a diferencia del re-fold triangular). c0 = center − N/4.
    is_sine = state.drive_form == "sine"
    pair_averaged = is_pair_averaged(state.fold_mode, state.drive_form)
    # Dos ramas sin doblar: el eje por canal depende del punto de plegado.
    two_branches = (not is_sine
                    and canonical_fold_mode(state.fold_mode) == "two_branches")
    n_channels = int(np.asarray(state.velocity).size)
    # Re-folding del centro (portado del Tk): sólo si tenemos las cuentas crudas
    # y en modo triangular (en seno el centro es la fase y no se dobla).
    counts = state.counts
    can_refold = fit_center and counts is not None and pair_averaged
    fallback_norm = float(state.norm_factor) if state.norm_factor else 1.0
    # Normalización para la σ Poisson correcta (0/None → escala relativa √m).
    norm_factor = float(state.norm_factor) if state.norm_factor else 0.0

    # Aplicamos el perfil globalmente (variable mutable en core.physics).
    from core import physics as _phys

    def residual(x: np.ndarray) -> np.ndarray:
        # 1. Reconstruir valores a partir de free_keys.
        vals = dict(base_values)
        for k, v in zip(free_keys, x[:len(free_keys)]):
            vals[k] = float(v)
        pos = len(free_keys)
        vmax = float(x[pos]) if fit_velocity else float(vals.get("vmax", 0.0))
        pos += 1 if fit_velocity else 0
        center = float(x[pos]) if fit_center else float(vals.get("center", 0.0))
        pos += 1 if fit_center else 0
        if fit_sigma:
            _phys.VOIGT_SIGMA = max(float(x[pos]), 1e-9)
            pos += 1
        # 2. Aplicar perfil de línea global.
        _phys.LINE_PROFILE_KIND = profile
        if profile == "Voigt" and not fit_sigma:
            _phys.VOIGT_SIGMA = max(float(state.voigt_sigma), 1e-9)
        # 3. Evaluar el modelo.
        if is_sine:
            # Eje senoidal por canal con el vmax/fase de prueba (no monótono).
            # El optimizador maneja |vmax|; se restaura el signo de la convención
            # de eje del estado (vmax negativo invierte el eje, como en triangular).
            _sign = -1.0 if float(base_values.get("vmax", 0.0)) < 0 else 1.0
            c0 = symmetry_center_to_c0(center, n_channels)
            v = sine_velocity_axis(n_channels, _sign * abs(vmax), c0)
            if state.reverse_velocity:
                v = -v
        elif two_branches and fit_center:
            _sign = -1.0 if float(base_values.get("vmax", 0.0)) < 0 else 1.0
            v = triangular_velocity_axis(n_channels, _sign * abs(vmax), center,
                                         state.reverse_velocity)
        elif velocity_scaler is not None:
            v = velocity_scaler(vmax)
        else:
            v = state.velocity
        m = model_from_values(v, vals, state.components, state.constraints,
                              absorber_model=state.absorber_model, bounds=state.bounds,
                              channel_sub=state.channel_sub, drive_form=state.drive_form)
        # 4. Datos: re-doblar las cuentas en el centro de prueba si procede; así
        #    el ajuste del centro es físicamente real (cambia y y σ por iteración).
        if can_refold:
            y_use, sig_fold = _refold_at_center(counts, center, fallback_norm, m.size)
            if y_use.size != m.size:   # malla incompatible → no re-doblar
                y_use, sig_fold = y, sigma_data
        else:
            y_use, sig_fold = y, sigma_data
        # 5. σ por canal.
        if likelihood == "poisson":
            # σ Poisson del modelo (IRLS). Con norm_factor usa la forma correcta
            # del Tk: σ = √(max(m·norm,1)/2)/norm (cuentas predichas, promedio de
            # dos canales). Sin él, cae a √m (escala relativa correcta, χ² no
            # normalizado), preservando el comportamiento previo del motor.
            if norm_factor:
                predicted_counts = np.maximum(np.abs(m) * norm_factor, 1.0)
                # El ÷2 corresponde al promedio de dos canales del doblado
                # triangular; en seno no se dobla (cada canal es una cuenta única).
                _pair_avg = 2.0 if pair_averaged else 1.0
                sig = np.maximum(np.sqrt(predicted_counts / _pair_avg) / norm_factor, 1e-9)
            else:
                sig = np.sqrt(np.maximum(np.abs(m), 1e-12))
        else:
            sig = sig_fold
        if sig is None:
            sig_use = np.ones_like(m)
        else:
            sig_use = np.asarray(sig, dtype=float)
        # σ(Vmax) de la calibración ya no entra en los pesos: se propaga a los
        # errores después del ajuste (ver _propagate_vmax_uncertainty).
        r = (m - y_use) / np.maximum(sig_use, 1e-12)
        return r if keep is None else r[keep]

    # Canales de la máscara: se deciden aquí, una vez, con el eje de partida.
    keep = fit_kept_channels(state) if apply_mask else None

    # Si fit_velocity está activo, la velocidad se reescala con x[pos_vmax].
    if fit_velocity:
        # ``state.velocity`` se asume ya construida con un vmax_ref; al cambiar
        # vmax, la velocidad reescala linealmente.
        v_ref = state.velocity.copy()
        vmax_ref = float(state.values.get("vmax", 0.0)) or float(np.max(np.abs(v_ref))) or 1.0

        def velocity_scaler(vmax: float) -> np.ndarray:
            if vmax == 0:
                return v_ref
            # El optimizador maneja |vmax| (límites positivos); el signo de la
            # convención de eje ya vive en v_ref, así que se escala por |vmax_ref|
            # para no invertir el eje cuando vmax_ref es negativo.
            return v_ref * (vmax / abs(vmax_ref))
    else:
        velocity_scaler = None

    return residual


# ── Ajuste discreto ───────────────────────────────────────────────────────


def _step_limited_least_squares(residual, x0, lo, hi, frac, ls_kwargs, progress_state,
                                max_outer: int = 300):
    """Mínimos cuadrados con paso máximo: región de confianza móvil.

    Cada pasada solo puede moverse dentro de ``x ± frac·rango`` (cortado por
    las cotas). Si el óptimo de la pasada queda dentro de esa caja, es un
    mínimo local de verdad y se termina; si toca el borde, se recentra la caja
    y se sigue. Así el ajuste avanza a pasos acotados en vez de saltar.
    """
    x = np.asarray(x0, dtype=float).copy()
    span = np.where(np.isfinite(hi - lo) & (hi > lo), hi - lo, np.maximum(np.abs(x), 1.0))
    step = np.maximum(float(frac) * span, 1e-12)
    res = None
    for k in range(max_outer):
        box_lo = np.maximum(lo, x - step)
        box_hi = np.minimum(hi, x + step)
        box_hi = np.where(box_hi <= box_lo, box_lo + 1e-12, box_hi)
        progress_state["detail"] = tr("progress.fit_step", k=k + 1,
                                      default="Paso {k}")
        res = _least_squares(residual, np.clip(x, box_lo, box_hi),
                            bounds=(box_lo, box_hi), max_nfev=2000, **ls_kwargs)
        tol = 1e-6 * step
        en_borde = (((res.x <= box_lo + tol) & (box_lo > lo))
                    | ((res.x >= box_hi - tol) & (box_hi < hi)))
        x = res.x
        if not np.any(en_borde):
            break
    return res


def fit_discrete(state: FitState, progress_cb: Callable[[object], None] | None = None) -> FitResult:
    """Ejecuta el ajuste discreto y devuelve los resultados.

    No tiene side effects sobre ``state``: la copia interna de valores se
    actualiza en el resultado pero ``state.values`` queda intacto. El perfil de
    línea global (``physics.LINE_PROFILE_KIND``/``VOIGT_SIGMA``) que el residual
    fija durante la optimización se restaura al salir: sin esto, un ajuste
    Voigt contaminaba cualquier evaluación posterior que dependiera del estado
    global (p. ej. distribuciones Binomial/Fija).
    """
    from core import physics as _phys
    # Un solo barrido sin doblar: el punto de plegado no interviene en el
    # modelo; ajustarlo dejaría un parámetro muerto (covarianza singular).
    if (state.fit_center and state.drive_form != "sine"
            and canonical_fold_mode(state.fold_mode) == "single_sweep"):
        state = replace(state, fit_center=False)
    prev_profile = (_phys.LINE_PROFILE_KIND, _phys.VOIGT_SIGMA)
    try:
        # El convenio de razones de intensidad ("depth"/"area") es del modelo,
        # no del optimizador: se fija para todo el ajuste y se restaura.
        pattern = getattr(state, "sextet_pattern", None)
        iso = getattr(state, "isotope", None)
        with intensity_convention(state.intensity_convention), \
                relaxation_convention(getattr(state, "relax_convention", "blume")), \
                (sextet_pattern(pattern) if pattern else nullcontext()), \
                (isotope(iso) if iso else nullcontext()):
            return _fit_discrete_impl(state, progress_cb)
    finally:
        _phys.LINE_PROFILE_KIND, _phys.VOIGT_SIGMA = prev_profile


def _fit_discrete_impl(state: FitState, progress_cb: Callable[[object], None] | None = None) -> FitResult:
    if progress_cb is None:
        progress_cb = lambda _msg: None

    # 1. Localizar parámetros activos.
    target_keys = {c["target"] for c in (state.constraints or []) if "target" in c}
    free_keys: list[str] = []
    for key in state.values:
        if key in ("vmax", "center", "voigt_sigma", "sat_scale"):
            continue
        # Solo claves de componente o globales del modelo (baseline/slope).
        if key.startswith("s") and "_" in key:
            try:
                comp_idx = int(key[1:].split("_", 1)[0])
            except ValueError:
                comp_idx = None  # clave global tipo "sigma_*": no es componente
            if comp_idx is not None:
                active = any(c.idx == comp_idx and c.enabled for c in state.components)
                if not active:
                    continue
        if key in target_keys:
            continue
        if state.fixed.get(key):
            continue
        free_keys.append(key)
    # sat_scale solo libre si modo grueso
    if state.absorber_model == "thickness" and "sat_scale" in state.values and not state.fixed.get("sat_scale"):
        free_keys.append("sat_scale")
    # src_fwhm (anchura de la fuente) solo participa en modo transmisión; en
    # otros modos se excluye aunque esté libre para no dejar un parámetro
    # muerto en el ajuste.
    if state.absorber_model != "transmission":
        for _k in ("src_fwhm", "src_frac"):
            if _k in free_keys:
                free_keys.remove(_k)

    # 2. x0 / bounds.
    x0 = [state.values[k] for k in free_keys]
    lo = [state.bounds.get(k, (-np.inf, np.inf))[0] for k in free_keys]
    hi = [state.bounds.get(k, (-np.inf, np.inf))[1] for k in free_keys]

    if state.fit_velocity and "vmax" in state.values:
        x0.append(abs(state.values["vmax"]))
        lo.append(state.bounds.get("vmax", (1.0, 15.0))[0])
        hi.append(state.bounds.get("vmax", (1.0, 15.0))[1])
    if state.fit_center and "center" in state.values:
        x0.append(state.values["center"])
        # Sin límites explícitos (estados hechos a mano): margen por defecto
        # alrededor del centro de partida, no un rango fijo de 512 canales.
        from core.folding import FOLD_CENTER_MARGIN
        c0 = float(state.values["center"])
        c_lo, c_hi = state.bounds.get("center", (c0 - FOLD_CENTER_MARGIN, c0 + FOLD_CENTER_MARGIN))
        lo.append(c_lo)
        hi.append(c_hi)
    if state.fit_sigma and state.line_profile == "Voigt" and "voigt_sigma" in state.values:
        x0.append(state.values["voigt_sigma"])
        lo.append(state.bounds.get("voigt_sigma", (0.0, 1.0))[0])
        hi.append(state.bounds.get("voigt_sigma", (0.0, 1.0))[1])

    x0_arr = np.clip(np.array(x0, dtype=float), lo, hi)
    lo_arr = np.array(lo, dtype=float)
    hi_arr = np.array(hi, dtype=float)

    if x0_arr.size == 0:
        return FitResult(bounds=dict(state.bounds), values=dict(state.values), errors={}, free_keys=free_keys,
                         cov=None, stats={}, correlations={}, n_starts=0, success=False)

    raw_residual = _make_residual(state, free_keys)
    keep = fit_kept_channels(state)
    n_used = int(np.asarray(state.y_data).size if keep is None else keep.sum())
    # Todos los parámetros que se optimizan: los del modelo y los globales
    # (Vmax, centro, σ de Voigt). Antes solo se contaban los del modelo y,
    # con σ de Voigt libre, 6 canales para 6 parámetros pasaban el control.
    n_opt = int(x0_arr.size)
    if n_used <= n_opt:
        raise ValueError(tr("mask.too_few_to_fit", kept=n_used, n=n_opt,
                            default="La máscara deja {kept} canales para {n} "
                                    "parámetros libres: no se puede ajustar."))

    progress_keys = list(free_keys)
    if state.fit_velocity and "vmax" in state.values:
        progress_keys.append("vmax")
    if state.fit_center and "center" in state.values:
        progress_keys.append("center")
    if state.fit_sigma and state.line_profile == "Voigt" and "voigt_sigma" in state.values:
        progress_keys.append("voigt_sigma")
    progress_state = {
        "phase": "",
        "detail": "",
        "eval": 0,
        "max_eval": None,
        "last": 0.0,
    }

    def _progress_params(x: np.ndarray, limit: int = 14) -> dict[str, float | str]:
        params: dict[str, float | str] = {}
        for k, v in zip(progress_keys[:limit], x[:limit]):
            params[k] = float(v)
        if len(progress_keys) > limit:
            params["…"] = f"+{len(progress_keys) - limit}"
        return params

    def residual(x: np.ndarray) -> np.ndarray:
        r = raw_residual(x)
        progress_state["eval"] = int(progress_state.get("eval", 0)) + 1
        now = time.monotonic()
        if (int(progress_state["eval"]) == 1
                or now - float(progress_state.get("last", 0.0)) >= 0.25):
            progress_state["last"] = now
            payload: dict[str, object] = {
                "phase": progress_state.get("phase") or tr("progress.fit_generic"),
                "detail": progress_state.get("detail") or "",
                "iteration": int(progress_state["eval"]),
                "rms": float(np.sqrt(np.mean(r ** 2))) if r.size else 0.0,
                "params": _progress_params(x),
                "free_keys": list(progress_keys),
                "free_values": x.tolist(),
                "render": bool(progress_state.get("render", True)),
            }
            if progress_state.get("max_eval") is not None:
                payload["max_iter"] = int(progress_state["max_eval"])  # type: ignore[arg-type]
            try:
                progress_cb(payload)
            except Exception:
                # Lo lanza el llamador (p. ej. «Cancelar» de la GUI): las
                # pasadas DE opcionales no deben tragárselo.
                progress_state["aborted"] = True
                raise
        return r

    # Cotas blandas: el ajuste trabaja dentro de ``soft_bounds`` (ampliadas
    # hasta el valor de partida); las duras se guardan para soltar al final
    # las que queden pegadas (paso 5c).
    hard_lo, hard_hi = lo_arr.copy(), hi_arr.copy()
    for i, key in enumerate(free_keys):
        if key in state.soft_bounds:
            s_lo, s_hi = state.soft_bounds[key]
            lo_arr[i] = min(max(hard_lo[i], s_lo), x0_arr[i])
            hi_arr[i] = max(min(hard_hi[i], s_hi), x0_arr[i])

    # 3. Multistart determinista.
    rng = np.random.default_rng(12345)
    span = hi_arr - lo_arr
    local = str(getattr(state, "fit_strategy", "explore")) == "local"
    candidates = [x0_arr]
    labels = ["local" if local else "base"]
    for _ in range(0 if local else max(0, state.multistart_n)):
        trial = x0_arr.copy()
        for i in range(trial.size):
            w = span[i] if np.isfinite(span[i]) and span[i] > 0 else 0.0
            trial[i] += rng.normal(0.0, 0.12 * w)
        candidates.append(np.clip(trial, lo_arr, hi_arr))
        labels.append("perturbed")

    # 4. Opcional: pre-pasada Differential Evolution.
    if state.global_opt and not local:
        progress_state["render"] = False
        progress_state.update({
            "phase": tr("progress.fit_global"),
            "detail": tr("progress.fit_global_detail"),
            "eval": 0,
            "max_eval": None,
            "last": 0.0,
        })
        progress_cb({"phase": tr("progress.fit_global"),
                     "detail": tr("progress.fit_global_detail"),
                     "params": _progress_params(x0_arr)})
        try:
            def _de_objective(x: np.ndarray) -> float:
                r = residual(x)
                return 0.5 * float(np.dot(r, r))

            de = differential_evolution(
                _de_objective,
                bounds=list(zip(lo_arr.tolist(), hi_arr.tolist())),
                seed=12345, maxiter=60, tol=1e-4, polish=False, init="sobol",
                updating="deferred",
            )
            candidates.insert(0, np.clip(de.x, lo_arr, hi_arr))
            labels.insert(0, "global")
        except Exception:
            if progress_state.get("aborted"):
                raise

    # 5. TRF desde cada candidato; nos quedamos con el de menor coste.
    ls_kwargs: dict = {}
    if state.robust_loss in ("soft_l1", "huber", "cauchy"):
        ls_kwargs["loss"] = state.robust_loss
        ls_kwargs["f_scale"] = 3.0  # umbral ~3σ (residuos ya normalizados por σ)
    # Cotas blandas (paso 5c, ahora en cada arranque): un arranque que acaba
    # pegado a una cota blanda se suelta hasta la dura y se refina desde ahí
    # ANTES de compararlo con los demás. Si solo se soltaba al ganador, un
    # arranque bueno pero frenado por la cota (doblete del 45 % parado en
    # 0.30) perdía contra otro en una cuenca equivocada que no la tocaba, y
    # la liberación no llegaba a aplicarse. Solo pueden estar pegados los
    # parámetros con cota blanda (finita y más estrecha que la dura).
    soft_hi = np.isfinite(hi_arr) & (hi_arr < hard_hi)
    soft_lo = np.isfinite(lo_arr) & (lo_arr > hard_lo)
    _span_b = np.where(np.isfinite(hi_arr - lo_arr), hi_arr - lo_arr, 0.0)
    tol_b = 1e-3 * np.maximum(_span_b, 1e-12)

    def _release_soft(res):
        """(resultado, claves liberadas): refina con la cota dura lo pegado."""
        stuck = ((soft_hi & (res.x >= np.where(soft_hi, hi_arr, 0.0) - tol_b))
                 | (soft_lo & (res.x <= np.where(soft_lo, lo_arr, 0.0) + tol_b)))
        if not np.any(stuck):
            return res, []
        lo_r = np.where(stuck, hard_lo, lo_arr)
        hi_r = np.where(stuck, hard_hi, hi_arr)
        try:
            res_rel = _least_squares(residual, res.x, bounds=(lo_r, hi_r),
                                    max_nfev=7000, **ls_kwargs)
        except Exception:
            if progress_state.get("aborted"):
                raise
            return res, []
        keys = [free_keys[i] for i in np.flatnonzero(stuck)]
        return (res_rel, keys) if res_rel.cost < res.cost else (res, keys)

    result = None
    bound_releases: list[str] = []
    n_starts = 0
    _stagnation = 0
    _stagnation_patience = 4
    _stagnation_rel_tol = 1e-6
    starts: list[dict] = []
    best_start: dict = {}
    step_frac = float(getattr(state, "max_step_frac", 0.0) or 0.0)
    for cand, label in zip(candidates, labels):
        n_starts += 1
        phase_key = {"perturbed": "progress.fit_start_perturbed",
                     "global": "progress.fit_start_global"}.get(label, "progress.fit_start")
        phase = tr(phase_key, i=n_starts, n=len(candidates))
        # La gráfica en vivo solo sigue el arranque del usuario; los
        # perturbados y la búsqueda global pasan por modelos absurdos.
        progress_state["render"] = label in ("base", "local")
        progress_state.update({
            "phase": phase,
            "detail": tr("progress.fit_start_detail"),
            "eval": 0,
            "max_eval": 7000,
            "last": 0.0,
        })
        progress_cb({
            "phase": phase,
            "detail": tr("progress.fit_start_detail"),
            "iteration": 0,
            "max_iter": 7000,
            "params": _progress_params(cand),
        })
        try:
            if label == "local" and step_frac > 0:
                res_i = _step_limited_least_squares(
                    residual, cand, lo_arr, hi_arr, step_frac, ls_kwargs,
                    progress_state)
            else:
                res_i = _least_squares(residual, cand, bounds=(lo_arr, hi_arr),
                                       max_nfev=7000, **ls_kwargs)
        except Exception:
            if progress_state.get("aborted"):
                raise
            _stagnation += 1
            continue
        res_i, released_i = _release_soft(res_i)
        starts.append({"label": label, "n": n_starts, "cost": float(res_i.cost),
                       "x": [float(v) for v in res_i.x]})
        _prev_cost = result.cost if result is not None else float("inf")
        if result is None or res_i.cost < result.cost:
            result = res_i
            bound_releases = released_i
            best_start = {"label": label, "n": n_starts}
            # Fuera del arranque del usuario se dibuja solo el mejor hasta ahora.
            progress_cb({"phase": phase, "best_free_values": result.x.tolist(),
                         "free_keys": list(progress_keys)})
        if _prev_cost == float("inf"):
            rel_improvement = float("inf")
        else:
            rel_improvement = (_prev_cost - res_i.cost) / max(_prev_cost, 1e-30)
        if rel_improvement > _stagnation_rel_tol:
            _stagnation = 0
        else:
            _stagnation += 1
        # El corte por estancamiento solo procede si el mejor ajuste ya es
        # razonable: abandonar candidatos con χ²red aún malo era una de las
        # causas de la fragilidad multisitio detectada por el banco NORMOS.
        _dof = max(1, n_used - n_opt)
        _best_red = 2.0 * float(result.cost) / _dof if result is not None else float("inf")
        if (_stagnation >= _stagnation_patience and n_starts >= 2
                and _best_red < 2.0):
            break

    # 5b. Escalado global automático (banco NORMOS §6.10): si el multistart
    # local terminó claramente mal, una pasada DE + refinado local. No corre
    # si global_opt ya hizo la pre-pasada, ni cuando el ajuste es aceptable.
    if state.auto_global and not state.global_opt and not local and result is not None:
        _dof = max(1, n_used - n_opt)
        if 2.0 * float(result.cost) / _dof > float(state.auto_global_chi2):
            progress_state["render"] = False
            progress_state.update({"phase": tr("progress.auto_global"),
                                   "detail": tr("progress.auto_global_detail"),
                                   "eval": 0, "max_eval": None, "last": 0.0})
            try:
                def _de_objective_auto(x: np.ndarray) -> float:
                    r = residual(x)
                    return 0.5 * float(np.dot(r, r))

                de = differential_evolution(
                    _de_objective_auto,
                    bounds=list(zip(lo_arr.tolist(), hi_arr.tolist())),
                    seed=12345, maxiter=60, tol=1e-4, polish=False,
                    init="sobol", updating="deferred")
                res_de = _least_squares(residual, np.clip(de.x, lo_arr, hi_arr),
                                       bounds=(lo_arr, hi_arr), max_nfev=7000,
                                       **ls_kwargs)
                res_de, released_de = _release_soft(res_de)
                n_starts += 1
                starts.append({"label": "auto_global", "n": n_starts,
                               "cost": float(res_de.cost), "x": [float(v) for v in res_de.x]})
                if res_de.cost < result.cost:
                    result = res_de
                    bound_releases = released_de
                    best_start = {"label": "auto_global", "n": n_starts}
            except Exception:
                if progress_state.get("aborted"):
                    raise

    if result is None:
        return FitResult(bounds=dict(state.bounds), values=dict(state.values), errors={}, free_keys=free_keys,
                         cov=None, stats={}, correlations={}, n_starts=n_starts, success=False)

    # 5c (liberar las cotas blandas pegadas) se hace ya en cada arranque:
    # ver _release_soft. Si en ``bound_releases`` hay claves, el arranque
    # ganador se reajustó con la cota dura (no cuenta como otro arranque).

    # 6. Covarianza aproximada.
    cov = None
    errors: dict[str, float] = {}
    correlations: dict[str, object] = {}
    stats_extra: dict[str, float] = {}
    n_obs = n_used
    n_par = len(result.x)
    if n_obs > n_par and result.jac.size:
        try:
            _, sv, vt = np.linalg.svd(result.jac, full_matrices=False)
            threshold = np.finfo(float).eps * max(result.jac.shape) * sv[0]
            sv = sv[sv > threshold]
            vt = vt[:sv.size]
            cov_all = (vt.T / (sv ** 2)) @ vt
            # Reescalado por χ²red SOLO si las σ no son absolutas. Con σ de
            # conteo (el caso normal) reescalar hacia abajo daría barras por
            # debajo del límite de Poisson, que no tiene sentido físico: no se
            # puede conocer un parámetro mejor de lo que permiten las cuentas.
            if not _sigma_es_absoluta(state):
                cov_all *= 2.0 * result.cost / max(1, n_obs - n_par)
            cov = cov_all[:len(free_keys), :len(free_keys)]
            # Errores también para los globales ajustados (vmax/center/σ), que
            # van al final del vector x: antes se calculaban y se descartaban.
            for key, err in zip(progress_keys,
                                np.sqrt(np.maximum(np.diag(cov_all), 0.0))):
                errors[key] = float(err)
            # Con vmax/centro/σ Voigt libres también: vmax se correlaciona con
            # los campos y quedaba fuera del resumen.
            keys_all = list(progress_keys)
            correlations = (_correlation_summary(cov_all, keys_all)
                            if len(keys_all) == cov_all.shape[0]
                            else _correlation_summary(cov, free_keys))
        except Exception:
            cov = None
            errors = {}
    if errors and result.jac.size:
        _propagate_vmax_uncertainty(state, free_keys, progress_keys, result, errors, stats_extra)
    _propagate_constraint_errors(errors, state.constraints)

    # 7. Aplica los valores finales (sin tocar state).
    values_final = dict(state.values)
    for k, v in zip(free_keys, result.x[:len(free_keys)]):
        values_final[k] = float(v)
    values_final = resolve_values(values_final, state.components,
                                   state.constraints or [], state.bounds)
    pos = len(free_keys)
    if state.fit_velocity and "vmax" in state.values:
        # El optimizador trabaja con |vmax|; se restaura el signo de la
        # convención de eje original (vmax negativo = eje invertido).
        _vmax_sign = -1.0 if float(state.values.get("vmax", 0.0)) < 0 else 1.0
        values_final["vmax"] = _vmax_sign * float(result.x[pos]); pos += 1
    if state.fit_center and "center" in state.values:
        values_final["center"] = float(result.x[pos]); pos += 1
    if (state.fit_sigma and state.line_profile == "Voigt"
            and "voigt_sigma" in state.values):
        values_final["voigt_sigma"] = float(result.x[pos])

    # 8. Estadísticos básicos.
    final_residual = residual(result.x)
    rss = float(np.sum(final_residual ** 2))
    # Sin grados de libertad no hay χ² reducido (antes se forzaba dof = 1).
    dof = n_obs - n_par
    red_chi2 = rss / dof if dof > 0 else float("nan")
    aic = n_obs * np.log(max(rss / n_obs, 1e-300)) + 2 * n_par
    bic = n_obs * np.log(max(rss / n_obs, 1e-300)) + n_par * np.log(n_obs)
    stats = {
        "chi2": rss,
        "red_chi2": red_chi2,
        "dof": float(dof),
        "n_params": float(n_par),
        "aic": float(aic),
        "bic": float(bic),
        "rss": rss,
    }
    if getattr(result, "stalled", False):
        stats["stalled"] = 1.0
    stats.update(stats_extra)
    # Diagnóstico del residuo (lag-1, rachas) sobre los canales de datos en
    # orden de velocidad: en modo seno el orden de canal no es el de v.
    data_resid = np.asarray(final_residual[:n_obs], dtype=float)
    v_axis = np.asarray(state.velocity, dtype=float)
    if keep is not None:
        v_axis = v_axis[keep]
        # Para que la máscara no esconda un mal modelo: χ²ᵣ con todos los canales.
        full = _make_residual(state, free_keys, apply_mask=False)(result.x)
        n_all = int(full.size)
        stats["n_masked"] = float(n_all - n_obs)
        stats["n_channels"] = float(n_all)
        stats["red_chi2_all"] = (float(np.sum(full ** 2)) / (n_all - n_par)
                                 if n_all > n_par else float("nan"))
    if v_axis.size == data_resid.size:
        data_resid = data_resid[np.argsort(v_axis, kind="stable")]
    stats.update(residual_diagnostics(data_resid))

    return FitResult(bounds=dict(state.bounds), starts=starts, best_start=best_start,
                     bound_releases=bound_releases, values=values_final, errors=errors, free_keys=free_keys,
                     cov=cov, stats=stats, correlations=correlations,
                     n_starts=n_starts, success=result.success)


def _sigma_es_absoluta(state: FitState) -> bool:
    """¿La σ por canal del residual está en unidades físicas absolutas?

    Lo está cuando hay ``sigma_data`` (Poisson normalizada del doblado) o
    cuando el modo Poisson dispone de ``norm_factor`` para convertir a cuentas.
    En el modo Poisson SIN ``norm_factor`` el residual usa √m, que es correcto
    salvo un factor global, así que ahí sí hay que reescalar por χ²red.
    """
    if not getattr(state, "absolute_sigma", True):
        return False
    if state.likelihood == "poisson":
        return bool(state.norm_factor)
    return state.sigma_data is not None


def _propagate_constraint_errors(errors: dict[str, float],
                                 constraints: list[dict] | None) -> None:
    """Da error a los parámetros LIGADOS: ``σ_target = |factor|·σ_source``.

    Para ``target = factor·source + offset`` la propagación exacta es esa: el
    desplazamiento constante no aporta incertidumbre. Sin esto, un parámetro
    ligado se reportaba sin error (``None``) aunque su valor esté perfectamente
    determinado por el de la fuente.

    NORMOS, en una ligadura multiplicativa pura (``CONST=0``, el caso más común:
    "el área de este sitio es el doble que la del otro"), da error CERO.

    Se itera para admitir cadenas cortas de dependencias, igual que
    :func:`resolve_values`.
    """
    cons = [c for c in (constraints or []) if "target" in c and "source" in c]
    if not cons:
        return
    for _ in range(6):
        changed = False
        for c in cons:
            target, source = str(c["target"]), str(c["source"])
            if source not in errors or target in errors:
                continue
            try:
                factor = float(c.get("factor", 1.0))
            except (TypeError, ValueError):
                continue
            errors[target] = abs(factor) * float(errors[source])
            changed = True
        if not changed:
            break


def _correlation_summary(cov: np.ndarray, free_keys: list[str]) -> dict[str, object]:
    """Resumen: correlación máxima y parejas con |r| ≥ 0.95."""
    if cov is None or cov.size == 0:
        return {}
    d = np.sqrt(np.maximum(np.diag(cov), 0.0))
    safe = np.where(d > 0, d, 1.0)
    corr = cov / np.outer(safe, safe)
    np.fill_diagonal(corr, 0.0)
    if corr.size == 0:
        return {}
    idx = np.unravel_index(np.argmax(np.abs(corr)), corr.shape)
    max_pair = (free_keys[int(idx[0])], free_keys[int(idx[1])]) if idx[0] != idx[1] else ()
    n_k = min(len(free_keys), corr.shape[0])
    matrix = np.array(corr[:n_k, :n_k], dtype=float)
    np.fill_diagonal(matrix, 1.0)
    pairs = []
    for i in range(min(len(free_keys), corr.shape[0])):
        for j in range(i + 1, min(len(free_keys), corr.shape[0])):
            pairs.append({"param1": free_keys[i], "param2": free_keys[j],
                          "corr": float(corr[i, j])})
    # Todas las parejas, de mayor a menor |r|: el panel de estado y el
    # informe enseñan las relevantes, no solo las de |r| ≥ 0.95.
    pairs.sort(key=lambda p: -abs(p["corr"]))
    high_pairs = [p for p in pairs if abs(p["corr"]) >= 0.95]
    return {
        "max_abs_corr": float(np.max(np.abs(corr))),
        "max_pair": list(max_pair),
        "high_pairs": high_pairs,
        "pairs": pairs,
        # Matriz completa (diagonal 1) en el orden de ``keys``: la tabla de
        # colores del panel de estado y la figura del informe.
        "keys": list(free_keys[:n_k]),
        "matrix": matrix.tolist(),
    }


# ── Análisis de errores (portado del Tk, puro y testeable) ─────────────────


@dataclass
class BootstrapResult:
    """Resultado del bootstrap Monte Carlo de errores."""
    base: FitResult
    std: dict[str, float]                 # σ(MC) por parámetro libre
    samples: dict[str, list[float]]       # réplicas aceptadas por parámetro
    n_ok: int                             # nº de réplicas que convergieron
    n_rep: int                            # nº de réplicas solicitadas


def _propagate_vmax_uncertainty(state: FitState, free_keys: list[str],
                                progress_keys: list[str], result, errors: dict,
                                stats_extra: dict) -> None:
    """Suma en cuadratura a ``errors`` la incertidumbre σ(Vmax) de la calibración.

    Solo con la Vmax FIJA (si se ajusta, su error ya sale del propio ajuste).
    La sensibilidad de cada parámetro a la Vmax sale de linealizar en el
    óptimo: ∂p/∂Vmax = −(JᵀJ)⁻¹ Jᵀ ∂r/∂Vmax, con ∂r/∂Vmax por diferencias
    centradas (el eje se escala con la Vmax; en seno y dos ramas el residuo
    reconstruye el eje desde ``values["vmax"]``). Antes la opción solo actuaba
    con la Vmax libre, y cambiando los pesos del ajuste.
    """
    if not (state.propagate_calib and state.sigma_vmax is not None):
        return
    s_v = float(state.sigma_vmax)
    vmax = float(state.values.get("vmax", 0.0) or 0.0)
    if not (np.isfinite(s_v) and s_v > 0 and vmax != 0 and "vmax" in state.values):
        return
    if state.fit_velocity:
        return
    try:
        x = np.asarray(result.x, dtype=float)
        h = 1e-4 * abs(vmax)

        def r_at(scale: float) -> np.ndarray:
            st = replace(state, values=dict(state.values, vmax=vmax * scale),
                         velocity=np.asarray(state.velocity, dtype=float) * scale)
            return _make_residual(st, free_keys)(x)
        dr = (r_at(1.0 + h / abs(vmax)) - r_at(1.0 - h / abs(vmax))) / (2.0 * h)
        J = np.asarray(result.jac, dtype=float)
        sens = -np.linalg.lstsq(J, dr, rcond=None)[0]
    except Exception:                                   # noqa: BLE001
        return
    for key, d in zip(progress_keys, sens):
        if key in errors and np.isfinite(errors[key]) and np.isfinite(d):
            errors[key] = float(np.hypot(errors[key], d * s_v))
    stats_extra["sigma_vmax_propagated"] = s_v


def model_for_state(state: FitState, values: dict[str, float],
                    velocity: np.ndarray | None = None) -> np.ndarray:
    """El modelo de ``state`` con ``values``, evaluado como en el ajuste.

    Fija lo mismo que :func:`fit_discrete` durante la optimización: perfil de
    línea (y σ de Voigt, la ajustada si viene en ``values``), convenios de
    intensidad y relajación, patrón, isótopo, cotas e integración por canal.
    Sin esto, el bootstrap generaba sus réplicas con el perfil global que
    hubiera fuera del ajuste (p. ej. Lorentz para un ajuste Voigt).
    """
    from core.physics import line_profile
    v = state.velocity if velocity is None else velocity
    pattern = getattr(state, "sextet_pattern", None)
    iso = getattr(state, "isotope", None)
    sigma = float(values.get("voigt_sigma", state.voigt_sigma))
    with line_profile(state.line_profile, sigma), \
            intensity_convention(state.intensity_convention), \
            relaxation_convention(getattr(state, "relax_convention", "blume")), \
            (sextet_pattern(pattern) if pattern else nullcontext()), \
            (isotope(iso) if iso else nullcontext()):
        return model_from_values(v, values, state.components, state.constraints,
                                 absorber_model=state.absorber_model,
                                 bounds=state.bounds, channel_sub=state.channel_sub,
                                 drive_form=state.drive_form)


def _chi2_all_fixed(state: FitState) -> float:
    """χ² de ``state`` con todos sus parámetros fijos, sin optimizar.

    Mismo residuo (máscara, pesos, convenios, perfil) que :func:`fit_discrete`.
    Los globales de calibración no se ajustan: ``_replica_state`` no los libera.
    """
    from core import physics as _phys
    prev_profile = (_phys.LINE_PROFILE_KIND, _phys.VOIGT_SIGMA)
    st = replace(state, fit_velocity=False, fit_center=False, fit_sigma=False)
    pattern = getattr(st, "sextet_pattern", None)
    iso = getattr(st, "isotope", None)
    try:
        with intensity_convention(st.intensity_convention), \
                relaxation_convention(getattr(st, "relax_convention", "blume")), \
                (sextet_pattern(pattern) if pattern else nullcontext()), \
                (isotope(iso) if iso else nullcontext()):
            r = _make_residual(st, [])(np.array([], dtype=float))
        return float(np.sum(np.asarray(r, dtype=float) ** 2))
    finally:
        _phys.LINE_PROFILE_KIND, _phys.VOIGT_SIGMA = prev_profile


def _replica_state(
    state: FitState, values: dict[str, float], y_data: np.ndarray,
    sigma_data: np.ndarray | None, *,
    extra_fixed: dict[str, bool] | None = None, multistart_n: int = 1,
) -> FitState:
    """Sub-estado para una réplica (bootstrap) o un punto de perfil.

    Conserva el modelo y las opciones relevantes (componentes, restricciones,
    verosimilitud, pérdida robusta, perfil de línea, σ-Voigt y modelo de
    absorbente) pero NO re-ajusta la calibración (vmax/center/σ) y reduce el
    multiarranque. Copiar ``absorber_model`` corrige un descuido de la GUI Qt,
    que dejaba las réplicas en modo fino aunque el ajuste fuese de absorbente
    grueso.
    """
    fixed = dict(state.fixed)
    if extra_fixed:
        fixed.update(extra_fixed)
    return FitState(
        velocity=state.velocity, y_data=y_data, sigma_data=sigma_data,
        values=dict(values), fixed=fixed, bounds=dict(state.bounds),
        soft_bounds=dict(state.soft_bounds),
        components=state.components, constraints=state.constraints,
        likelihood=state.likelihood, robust_loss=state.robust_loss,
        line_profile=state.line_profile,
        # σ-Voigt del ajuste base si se refinó (con fit_sigma, values trae la
        # ajustada); si no, la del estado. Evita réplicas generadas con una σ
        # y re-ajustadas con otra.
        voigt_sigma=float(values.get("voigt_sigma", state.voigt_sigma)),
        absorber_model=state.absorber_model, multistart_n=multistart_n,
        norm_factor=state.norm_factor, drive_form=state.drive_form,
        fold_mode=state.fold_mode, reverse_velocity=state.reverse_velocity,
        # Misma integración por canal: sin ella, el perfil y las réplicas se
        # evaluaban con el centro del canal aunque el ajuste base no.
        channel_sub=int(getattr(state, "channel_sub", 1) or 1),
        # Los convenios son del MODELO: sin copiarlos, las réplicas se
        # ajustaban con los de por defecto aunque el ajuste base no.
        intensity_convention=state.intensity_convention,
        relax_convention=getattr(state, "relax_convention", "blume"),
        sextet_pattern=getattr(state, "sextet_pattern", None),
        isotope=getattr(state, "isotope", None),
        # Misma máscara que el ajuste base (mismo eje → mismos canales).
        fit_mask=list(getattr(state, "fit_mask", []) or []),
    )


@uses_model_isotope
def bootstrap_errors(
    state: FitState, *, n_rep: int = 30, seed: int = 24680,
    base: FitResult | None = None,
    progress_cb: Callable[[str, int, int], None] | None = None,
) -> BootstrapResult:
    """Estima errores por remuestreo Monte Carlo (modo discreto).

    Ajusta el modelo base, genera ``n_rep`` espectros sintéticos a partir de él
    y re-ajusta cada uno; la desviación estándar (muestral, ddof=1) de los
    parámetros libres es la incertidumbre. En verosimilitud Poisson, si se
    dispone de ``norm_factor``, simula cuentas Poisson reales (mejora del Tk);
    en otro caso usa ruido gaussiano con la σ de los datos.
    """
    if progress_cb is None:
        progress_cb = lambda *_: None
    if base is None:
        base = fit_discrete(state)
    if not base.free_keys:
        return BootstrapResult(base=base, std={}, samples={}, n_ok=0, n_rep=n_rep)

    v = state.velocity
    model0 = model_for_state(state, base.values, v)
    sigma = state.sigma_data if state.sigma_data is not None else np.ones_like(model0) * 0.005
    rng = np.random.default_rng(seed)
    poisson = state.likelihood == "poisson" and state.norm_factor not in (None, 0)
    norm = float(state.norm_factor) if poisson else 1.0

    samples: dict[str, list[float]] = {k: [] for k in base.free_keys}
    for i in range(int(n_rep)):
        progress_cb(tr("progress.bootstrap_step", i=i + 1, n=n_rep), i + 1, n_rep)
        if poisson:
            # c_sim ~ Poisson(λ = model0·norm·k) / k, con k=2 por el promedio de
            # dos canales del doblado triangular; en seno no se dobla (k=1).
            _k = 2.0 if is_pair_averaged(state.fold_mode, state.drive_form) else 1.0
            lam = np.maximum(model0 * norm * _k, 0.0)
            y_sim = (rng.poisson(lam).astype(float) / _k) / norm
        else:
            y_sim = model0 + rng.normal(0.0, sigma)
        sub = _replica_state(state, base.values, y_sim, sigma, multistart_n=1)
        try:
            r = fit_discrete(sub)
        except Exception:
            continue
        if r.values:
            for k in base.free_keys:
                samples[k].append(float(r.values.get(k, float("nan"))))

    std = {
        k: (float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0)
        for k, vals in samples.items()
    }
    n_ok = len(samples[base.free_keys[0]]) if base.free_keys else 0
    return BootstrapResult(base=base, std=std, samples=samples, n_ok=n_ok, n_rep=int(n_rep))


@uses_model_isotope
def profile_likelihood(
    state: FitState, *, base: FitResult | None = None,
    points_per_side: int = 7, spans: tuple[float, ...] = (3.0, 5.0),
    progress_cb: Callable[[str, int, int], None] | None = None,
) -> dict[str, dict]:
    """Intervalos de confianza asimétricos por verosimilitud perfilada.

    Para cada parámetro libre del ajuste base: lo fija en una rejilla en torno
    al óptimo, re-ajusta el resto, calcula Δχ²(p) y localiza los cruces Δχ²=1
    (1σ) y Δχ²=4 (2σ). El escaneo es adaptativo (portado del Tk): empieza en
    ±``spans[0]``·σ y se amplía si Δχ²=1 no se cruza en un lado con margen
    frente al límite físico. Devuelve ``{clave: {best, scan_values, d_chi2,
    minus_1s, plus_1s, minus_2s, plus_2s}}``.
    """
    if progress_cb is None:
        progress_cb = lambda *_: None
    if base is None:
        base = fit_discrete(state)
    if not base.free_keys:
        return {}
    # Condicionar el perfil al dataset del óptimo. Con fit_center, el χ² del
    # ajuste base se calcula sobre los datos re-doblados en el centro ajustado
    # c*, mientras que los puntos del perfil (réplicas sin cuentas crudas)
    # usarían y(c_inicial): Δχ² compararía dos datasets distintos (podía salir
    # incluso negativo). Se re-dobla en c* y se recalcula el χ² mínimo sobre ese
    # mismo dataset con la calibración fijada (intervalos condicionales a c*).
    y_prof, sig_prof = state.y_data, state.sigma_data
    if (state.fit_center and state.counts is not None
            and is_pair_averaged(state.fold_mode, state.drive_form)
            and "center" in base.values):
        _fallback = float(state.norm_factor) if state.norm_factor else 1.0
        y_ref, sig_ref = _refold_at_center(
            np.asarray(state.counts, dtype=float),
            float(base.values["center"]), _fallback, state.y_data.size)
        if y_ref.size == state.y_data.size:
            y_prof, sig_prof = y_ref, sig_ref
    base_cond = fit_discrete(_replica_state(
        state, base.values, y_prof, sig_prof, multistart_n=2))
    chi2_min = float(base_cond.stats.get("chi2", 0.0))
    free_keys = list(base.free_keys)

    def _cost_with_fixed(key: str, val: float) -> float:
        sub = _replica_state(
            state, {**base.values, key: float(val)}, y_prof,
            sig_prof, extra_fixed={key: True}, multistart_n=2,
        )
        try:
            if not [k for k in free_keys if k != key]:
                # Era el único libre: no queda nada que ajustar, el coste es
                # el χ² del modelo fijado (antes salía ∞ en toda la rejilla).
                return _chi2_all_fixed(sub)
            r = fit_discrete(sub)
            return float(r.stats.get("chi2", float("inf")))
        except Exception:
            return float("inf")

    results: dict[str, dict] = {}
    n = len(free_keys)
    for i, key in enumerate(free_keys, 1):
        progress_cb(tr("progress.profile_lik_step", name=key, i=i, n=n), i, n)
        best = float(base.values[key])
        sigma_est = float(base.errors.get(key) or 0.0)
        if sigma_est <= 0:
            sigma_est = max(0.05 * (abs(best) + 1.0), 1e-6)
        lo_b, hi_b = state.bounds.get(key, (best - 5 * sigma_est, best + 5 * sigma_est))
        scan_vals = np.array([])
        d_chi2 = np.array([])
        for span in spans:
            left = np.linspace(max(lo_b, best - span * sigma_est), best, points_per_side)
            right = np.linspace(best, min(hi_b, best + span * sigma_est), points_per_side)
            grid = np.unique(np.concatenate([left, right]))
            costs = np.array([_cost_with_fixed(key, float(val)) for val in grid])
            d = costs - chi2_min
            scan_vals, d_chi2 = grid, d
            bracket_left = any(d[j] >= 1.0 for j, val in enumerate(grid) if val < best)
            bracket_right = any(d[j] >= 1.0 for j, val in enumerate(grid) if val > best)
            headroom_left = (best - lo_b) > span * sigma_est * 1.05
            headroom_right = (hi_b - best) > span * sigma_est * 1.05
            if (bracket_left or not headroom_left) and (bracket_right or not headroom_right):
                break
        intervals = asymmetric_intervals(scan_vals, d_chi2, best)
        results[key] = {
            "best": best,
            "scan_values": scan_vals.tolist(),
            "d_chi2": d_chi2.tolist(),
            **intervals,
        }
    return results
