"""Reconstrucción pura de curvas de modelo para visualización/análisis.

Las funciones de este módulo no dependen de Qt ni de la GUI. Reciben arrays,
resultados de ajuste y descripciones simples de componentes, y devuelven curvas
listas para que cualquier front-end las etiquete/dibuje.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

import numpy as np

from contextlib import nullcontext

from core.constants import SEXTET_PARAM_NAMES
from core.fit_engine import model_from_values
from core.physics import component_absorption, line_profile


@dataclass(frozen=True)
class ReconstructedCurve:
    """Curva reconstruida asociada a una componente o envolvente."""

    idx: int
    kind: str
    y: np.ndarray


@dataclass(frozen=True)
class DiscreteReconstruction:
    """Reconstrucción de un modelo discreto para visualización."""

    model: np.ndarray
    residual: np.ndarray
    model_v: np.ndarray | None
    model_dense: np.ndarray
    components: list[ReconstructedCurve]


def dense_velocity_grid(v: np.ndarray, *, factor: int = 6,
                        min_points: int = 1200, max_points: int = 6000) -> np.ndarray | None:
    """Rejilla densa para dibujar modelos suaves sin depender de la GUI."""
    arr = np.asarray(v, dtype=float)
    if arr.size < 2:
        return None
    n = int(np.clip(arr.size * factor, min_points, max_points))
    if n <= arr.size:
        return None
    return np.linspace(float(np.min(arr)), float(np.max(arr)), n)


def component_params_array(component: Any, values: Mapping[str, float] | None = None) -> np.ndarray:
    """Vector canónico de parámetros para una componente con ``idx``/``value``."""
    out = []
    for name in SEXTET_PARAM_NAMES:
        key = f"s{int(component.idx)}_{name}"
        if values is not None and key in values:
            out.append(float(values[key]))
        else:
            out.append(float(component.value(name)))
    return np.array(out, dtype=float)


#: Semiancho de la rejilla de integración de áreas (mm/s). Más allá, la cola
#: lorentziana de una línea de Γ = 1 mm/s centrada en ±11 aporta < 0.05 %.
AREA_GRID_HALF_WIDTH = 1000.0


def area_integration_grid(velocity: np.ndarray | None = None) -> np.ndarray:
    """Rejilla para integrar el área COMPLETA de una componente.

    Densa (paso 0.004 mm/s) en la zona de líneas, ±15 mm/s o el rango medido
    si es mayor, y colas geométricas hasta ±:data:`AREA_GRID_HALF_WIDTH`. No se
    recorta al rango medido: las colas lorentzianas que caen fuera también son
    área de la especie, y recortarlas sesga el reparto hacia las componentes
    estrechas y centrales (un sextete ancho medido a ±6 mm/s perdía la mitad).
    """
    core = 15.0
    if velocity is not None and np.asarray(velocity).size > 1:
        core = max(core, float(np.max(np.abs(np.asarray(velocity, dtype=float)))) + 2.0)
    dense = np.linspace(-core, core, int(2 * core / 0.004) + 1)
    tail = np.geomspace(core, AREA_GRID_HALF_WIDTH, 800)[1:]
    return np.concatenate([-tail[::-1], dense, tail])


def component_absorption_area(
    kind: str,
    params: np.ndarray,
    velocity: np.ndarray | None = None,
) -> float:
    """Área positiva de absorción de una componente, COMPLETA.

    Se integra la absorción de capa fina de la componente (con su forma de
    línea, anchuras, intensidades y tipo) en :func:`area_integration_grid`,
    no solo en el rango medido ``velocity`` (que solo amplía la zona densa).
    """
    grid = area_integration_grid(velocity)
    absorption = component_absorption(grid, kind, np.asarray(params, dtype=float))
    return float(np.trapezoid(np.maximum(absorption, 0.0), grid))


def component_area_percentages(
    components: list[Any],
    velocity: np.ndarray | None = None,
    values: Mapping[str, float] | None = None,
    *,
    constraints: list[dict] | None = None,
    line_profile_kind: str | None = None,
    voigt_sigma: float = 0.05,
) -> tuple[list[int], np.ndarray, np.ndarray]:
    """Áreas COMPLETAS y porcentajes de las componentes (cuantificación).

    Cada componente se evalúa como en el ajuste (:func:`model_from_values`):
    restricciones y textura resueltas (``resolve_values``), parámetros propios
    del tipo (fracción bloqueada y ν de la relajación, Néel, tratamiento del
    cuadrupolo…), perfil de línea y asimetría. Su absorción de capa fina se
    integra entera en :func:`area_integration_grid`.

    Antes se usaban solo los diez parámetros básicos (la relajación, cuya
    área cambia con la fracción bloqueada y ν, salía con los valores por
    defecto), el perfil que hubiera quedado en el estado global y el área
    recortada al rango medido.
    """
    active, area_arr = _component_areas(
        components, velocity, values, constraints=constraints,
        line_profile_kind=line_profile_kind, voigt_sigma=voigt_sigma)
    total = float(np.sum(area_arr))
    pct = 100.0 * area_arr / total if total > 0 else np.zeros_like(area_arr)
    return active, area_arr, pct


def component_area_per_depth(
    components: list[Any],
    velocity: np.ndarray | None = None,
    values: Mapping[str, float] | None = None,
    *,
    constraints: list[dict] | None = None,
    line_profile_kind: str | None = None,
    voigt_sigma: float = 0.05,
) -> dict[int, float]:
    """Área (mm/s, sobre la base normalizada) por unidad de profundidad.

    La absorción de todas las formas es proporcional a ``depth``, así que el
    área absoluta de una componente es ``depth · área_por_profundidad``, con
    el factor calculado igual que :func:`component_area_percentages` (resto de
    parámetros, ligaduras, perfil y asimetría) pero con profundidad 1. Sirve
    para VER la profundidad como área sin cambiar lo que se ajusta.
    """
    active, areas = _component_areas(
        components, velocity, values, constraints=constraints,
        line_profile_kind=line_profile_kind, voigt_sigma=voigt_sigma,
        unit_depth=True)
    return {int(i): float(a) for i, a in zip(active, areas)}


def _component_areas(
    components: list[Any],
    velocity: np.ndarray | None,
    values: Mapping[str, float] | None,
    *,
    constraints: list[dict] | None,
    line_profile_kind: str | None,
    voigt_sigma: float,
    unit_depth: bool = False,
) -> tuple[list[int], np.ndarray]:
    from core.fit_engine import Component, _build_components_list, resolve_values
    from core.physics import line_asymmetry

    vals: dict[str, float] = {}
    comps: list[Component] = []
    for component in components:
        idx = int(component.idx)
        if hasattr(component, "prefixed_values"):
            vals.update(component.prefixed_values())
        else:
            vals.update({f"s{idx}_{n}": float(component.value(n)) for n in SEXTET_PARAM_NAMES})
        comps.append(Component(
            idx=idx, enabled=True, kind=component.kind,
            intensity_mode=getattr(component, "intensity_mode", "free"),
            quad_treatment=getattr(component, "quad_treatment", "1st_order")))
    if values is not None:
        vals.update({k: float(v) for k, v in values.items() if isinstance(v, (int, float))})
    vals = resolve_values(vals, comps, constraints or [])
    if unit_depth:
        vals.update({f"s{c.idx}_depth": 1.0 for c in comps})
    grid = area_integration_grid(velocity)
    ctx = (line_profile(line_profile_kind, voigt_sigma)
           if line_profile_kind is not None else nullcontext())
    areas: list[float] = []
    with ctx, line_asymmetry(float(vals.get("line_asym", 0.0) or 0.0)):
        for entry in _build_components_list(vals, comps):
            kind, params = entry[0], entry[1]
            extras = entry[2] if len(entry) > 2 else None
            absorption = component_absorption(grid, kind, params, extras=extras)
            areas.append(max(0.0, float(np.trapezoid(np.maximum(absorption, 0.0), grid))))
    return [c.idx for c in comps], np.array(areas, dtype=float)


def reconstruct_discrete_model(
    velocity: np.ndarray,
    y_data: np.ndarray,
    values: Mapping[str, float],
    components: list[Any],
    constraints: list[dict] | None,
    *,
    absorber_model: str = "thin",
    line_profile_kind: str | None = None,
    voigt_sigma: float = 0.05,
    channel_sub: int = 1,
    bounds: Mapping[str, tuple[float, float]] | None = None,
    drive_form: str = "triangular",
) -> DiscreteReconstruction:
    """Reconstruye modelo, residuos y subcomponentes de un ajuste discreto.

    ``line_profile_kind`` / ``voigt_sigma`` fijan de forma determinista la forma
    de línea (Lorentziana/Voigt) durante la reconstrucción, para que la
    previsualización refleje el perfil y la σ actuales del panel. Si es ``None``
    se respeta el estado global vigente (retrocompatibilidad).

    ``channel_sub``/``drive_form``: integración por canal como en el ajuste
    (la curva densa de dibujo, que no son canales, va sin integrar). Para
    reconstruir exactamente lo ajustado, usa :func:`reconstruct_for_state`.
    """
    v = np.asarray(velocity, dtype=float)
    y = np.asarray(y_data, dtype=float)
    constraints = constraints or []
    ctx = (line_profile(line_profile_kind, voigt_sigma)
           if line_profile_kind is not None else nullcontext())
    kw = dict(absorber_model=absorber_model, bounds=dict(bounds) if bounds else None)
    with ctx:
        model = model_from_values(v, values, components, constraints,
                                  channel_sub=channel_sub, drive_form=drive_form, **kw)
        mv = dense_velocity_grid(v)
        if mv is not None:
            model_dense = model_from_values(mv, values, components, constraints, **kw)
        else:
            model_dense = model
        residual = y - model
        curves: list[ReconstructedCurve] = []
        enabled = [c for c in components if getattr(c, "enabled", False)]
        if len(enabled) >= 2:
            grid = mv if mv is not None else v
            for comp in enabled:
                only_this = model_from_values(grid, values, [comp], constraints, **kw)
                curves.append(ReconstructedCurve(int(comp.idx), str(comp.kind), only_this))
    return DiscreteReconstruction(
        model=model,
        residual=residual,
        model_v=mv,
        model_dense=model_dense,
        components=curves,
    )


def reconstruct_for_state(state: Any, y_data: np.ndarray | None = None,
                          values: Mapping[str, float] | None = None, *,
                          velocity: np.ndarray | None = None,
                          components: list[Any] | None = None,
                          constraints: list[dict] | None = None) -> DiscreteReconstruction:
    """Modelo, residuo y subcomponentes de ``state`` (un ``FitState``) evaluados
    COMO EN EL AJUSTE: perfil y σ de Voigt (la ajustada si viene en
    ``values``), integración por canal, convenios de intensidad y relajación,
    patrón, isótopo y cotas. Fuente única de la curva que se dibuja, exporta y
    resume: antes cada sitio pasaba una parte (la exportación ni el perfil) y
    el modelo exportado no era el ajustado.
    """
    from core.constants import isotope, sextet_pattern
    from core.physics import intensity_convention, relaxation_convention
    vals = dict(state.values if values is None else values)
    v = state.velocity if velocity is None else velocity
    y = state.y_data if y_data is None else y_data
    pattern = getattr(state, "sextet_pattern", None)
    iso = getattr(state, "isotope", None)
    with intensity_convention(getattr(state, "intensity_convention", "depth")), \
            relaxation_convention(getattr(state, "relax_convention", "blume")), \
            (sextet_pattern(pattern) if pattern else nullcontext()), \
            (isotope(iso) if iso else nullcontext()):
        return reconstruct_discrete_model(
            v, y, vals,
            state.components if components is None else components,
            state.constraints if constraints is None else constraints,
            absorber_model=state.absorber_model,
            line_profile_kind=state.line_profile,
            voigt_sigma=float(vals.get("voigt_sigma", state.voigt_sigma)),
            channel_sub=int(getattr(state, "channel_sub", 1) or 1),
            bounds=getattr(state, "bounds", None),
            drive_form=getattr(state, "drive_form", "triangular"))


def sharp_component_params(component: Mapping[str, Any], weight: float | None = None) -> np.ndarray:
    """Convierte una componente nítida de distribución al vector canónico.

    ``component`` usa el formato simple producido por la capa GUI/headless de
    distribución: ``gamma`` e intensidades relativas. Si ``weight`` se indica,
    sustituye la profundidad ajustada.

    En los tipos magnéticos de 6 líneas, las intensidades con claves
    ``int2_rel``/``int3_rel`` vienen en la convención relativa del engine de
    distribución (``int2_rel=1`` → I2=(2/3)·I1, líneas [I1, (2/3)·I1·r2,
    (1/3)·I1·r3]) y aquí se traducen a la convención core de
    ``component_absorption`` (líneas [I3·I1, I3·I2, I3]); copiarlas tal cual
    producía un patrón de líneas distinto del ajustado. Para Singlete/Doblete
    ambas convenciones coinciden y no hay traducción.
    """
    depth = float(component.get("depth", 0.0) if weight is None else weight)
    kind = str(component.get("kind", "Sextete"))
    magnetic = kind in ("Sextete", "Relajacion", "BlumeTjon", "NeelSize")
    int1 = float(component.get("int1", 1.0))
    if magnetic and ("int2_rel" in component or "int3_rel" in component):
        i2r = float(component.get("int2_rel", 1.0))
        i3r = max(float(component.get("int3_rel", 1.0)), 1e-6)
        int3 = int1 * i3r / 3.0
        int2 = 2.0 * i2r / i3r
        int1 = 3.0 / i3r
    else:
        int2 = float(component.get("int2", 1.0))
        int3 = float(component.get("int3", 1.0))
    values = {
        "delta": float(component.get("delta", 0.0)),
        "quad": float(component.get("quad", 0.0)),
        "bhf": float(component.get("bhf", 33.0)),
        "gamma1": float(component.get("gamma", component.get("gamma1", 0.18))),
        "gamma2": float(component.get("gamma2_rel", component.get("gamma2", 1.0))),
        "gamma3": float(component.get("gamma3_rel", component.get("gamma3", 1.0))),
        "depth": depth,
        "int1": int1,
        "int2": int2,
        "int3": int3,
    }
    return np.array([values[name] for name in SEXTET_PARAM_NAMES], dtype=float)


def reconstruct_distribution_curves(
    velocity: np.ndarray,
    fitted_curve: np.ndarray,
    baseline: float,
    slope: float,
    sharp_components: list[Mapping[str, Any]] | None,
    sharp_indices: list[int] | tuple[int, ...],
    sharp_weights: np.ndarray | None,
    *,
    distribution_kind: str,
) -> list[ReconstructedCurve]:
    """Reconstruye envolvente de distribución y componentes nítidas.

    Devuelve curvas en orden de dibujo: primero la envolvente de distribución
    (idx=0) si hay contribución nítida, después cada componente nítida.
    """
    if not sharp_components or sharp_weights is None or np.asarray(sharp_weights).size == 0:
        return []
    v = np.asarray(velocity, dtype=float)
    baseline_line = float(baseline) + float(slope) * v
    sharp_abs_sum = np.zeros_like(v, dtype=float)
    curves: list[ReconstructedCurve] = []
    for idx, component, weight in zip(sharp_indices, sharp_components, sharp_weights):
        params = sharp_component_params(component, float(weight))
        kind = str(component.get("kind", "Sextete"))
        sharp_abs = component_absorption(v, kind, params)
        sharp_abs_sum += sharp_abs
        curves.append(ReconstructedCurve(int(idx), kind, baseline_line - sharp_abs))
    if np.any(sharp_abs_sum > 0):
        curves.insert(
            0,
            ReconstructedCurve(0, distribution_kind, np.asarray(fitted_curve, dtype=float) + sharp_abs_sum),
        )
    return curves
