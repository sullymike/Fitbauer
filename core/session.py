#!/usr/bin/env python3
"""Capa de ajuste/sesión headless, sin dependencia de ninguna GUI.

Extrae la orquestación que históricamente vivía en la app Tk
(``MossbauerFe33GUI`` / ``MossbauerApp``) y que usaban el CLI de ajuste por
fichero (``mossbauer_fit_cli.py``) y los tests por lotes. Toda la numérica sigue
delegada en ``core.fit_engine`` y ``core.folding``; aquí solo está el plumbing
``model_state`` ↔ ``FitState`` ↔ ``session_payload``.

Referencia de equivalencia: la interfaz Qt (``mossbauer_qt.py``,
``_build_state`` / ``_session_payload`` / ``_fold_counts_for_center``), que ya
construye exactamente el mismo ``FitState`` sin Tk.
"""
from __future__ import annotations

import re

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from core.constants import NATURAL_WIDTH
from core.fit_engine import Component, FitState, fit_discrete, restrict_to_own_axis
from core.folding import (
    EDGE_TRIM_DEFAULT,
    canonical_fold_mode,
    channel_velocity_axis,
    is_pair_averaged,
    geometry_effect_amplitude,
    fold_and_normalize,
)
from core.spectrum_import import ImportHints
from mossbauer_i18n import tr
from core.params import (
    ACTIVE_PARAM_ORDER as _ACTIVE_PARAM_ORDER,
    COMPONENT_KINDS as _COMPONENT_KINDS,
    component_fit_bounds,
    COMPONENT_SOFT_BOUNDS as _SOFT_BOUNDS,
    GLOBAL_FIT_BOUNDS as _GLOBAL_BOUNDS,
    INTENSITY_MODES as _INTENSITY_MODES_TUPLE,
    PARAM_ORDER as _PARAM_ORDER,
    QUAD_TREATMENTS as _QUAD_TREATMENTS_TUPLE,
    BHF_DEFAULT_T,
    component_defaults as _component_defaults,
    relevant_params as _relevant_params,
)

# Recorte MÍNIMO de borde del espectro doblado. 0 = se conservan todos los
# canales (como NORMOS) y el recorte real lo decide `core.folding` de forma
# adaptativa, solo si el extremo es un canal muerto. Fuente única con la GUI Qt
# (``mossbauer_qt._edge_trim``).
_EDGE_TRIM = EDGE_TRIM_DEFAULT
MAX_COMPONENTS_DEFAULT = 3

_KINDS = set(_COMPONENT_KINDS)
_INTENSITY_MODES = set(_INTENSITY_MODES_TUPLE)
_QUAD_TREATMENTS = set(_QUAD_TREATMENTS_TUPLE)


def clean_user_bounds(raw) -> dict[str, tuple[float | None, float | None]]:
    """Normaliza las cotas propias de una sesión o plantilla.

    Acepta ``{"s1_gamma1": [mín, máx]}`` con ``None``/``null`` en el lado no
    dado; descarta entradas sin ningún lado o mal formadas y ordena mín ≤ máx.
    """
    out: dict[str, tuple[float | None, float | None]] = {}
    if not isinstance(raw, dict):
        return out
    for key, val in raw.items():
        if not isinstance(val, (list, tuple)) or len(val) != 2:
            continue
        try:
            lo = None if val[0] is None else float(val[0])
            hi = None if val[1] is None else float(val[1])
        except (TypeError, ValueError):
            continue
        if lo is None and hi is None:
            continue
        if lo is not None and hi is not None and lo > hi:
            lo, hi = hi, lo
        out[str(key)] = (lo, hi)
    return out


#: Color «#rrggbb» de una componente.
_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


@dataclass
class ModelState:
    """Estado del modelo de ajuste sin Tk: dicts planos en vez de ``tk.Variable``."""

    vars: dict[str, float]
    fixed: dict[str, bool]
    sextet_enabled: dict[int, bool]
    component_kind: dict[int, str]
    intensity_mode: dict[int, str]
    quad_treatment: dict[int, str]
    constraints: list = field(default_factory=list)
    #: Color elegido a mano por componente (``{idx: "#rrggbb"}``); solo se
    #: guardan los elegidos, el resto usa la paleta del estilo de gráfico.
    component_color: dict = field(default_factory=dict)
    #: Rangos de velocidad (mm/s) que el ajuste no usa (core.fit_mask).
    fit_mask: list = field(default_factory=list)
    line_profile: str = "Lorentziana"
    likelihood: str = "gauss"
    robust_loss: str = "linear"
    absorber_model: str = "thin"
    # Convenio de razones de intensidad entre líneas: "depth" (histórico) o
    # "area" (físico / D13-D23 de NORMOS). Ver core.physics.
    intensity_convention: str = "depth"
    # Relajación polarizada: "blume" (físico) o "normos". Ver core.physics.
    relax_convention: str = "blume"
    # Patrón de posiciones del sexteto: "normos" (defecto desde v5.2.5) o
    # "legacy" (el histórico de Fitbauer; "alpha_fe" es su alias).
    sextet_pattern: str = "normos"
    # Isótopo Mössbauer (core.isotopes): "Fe57" (defecto) o "Sn119".
    isotope: str = "Fe57"
    drive_form: str = "triangular"      # "triangular" (aceleración cte) / "sine"
    # Plegado de las cuentas por canal (core.folding.FOLD_MODES) y sentido del
    # eje de velocidad (equipos que barren de + a −).
    fold_mode: str = "fold"
    reverse_velocity: bool = False
    propagate_calib: bool = False
    global_opt: bool = False
    fit_velocity: bool = False
    fit_center: bool = False
    fit_sigma: bool = False
    multistart_n: int = 8
    channel_sub: int = 1
    # "Líneas sueltas": amplía los límites de delta de los componentes a
    # ±(vmax+2) mm/s para usar singletes como líneas Lorentzianas libres en
    # cualquier posición del espectro (banco NORMOS §6.5). Off por defecto:
    # los límites físicos de δ de ⁵⁷Fe son los correctos para ajustes normales.
    wide_delta: bool = False
    # Escalado global automático (DE) si el multistart acaba con χ²red alto.
    # Activo por defecto en la capa de sesión: el banco NORMOS §6.10 midió
    # ~40 % de fallos del multistart local en multisitio solapado y una
    # recuperación del 100 % con la pasada DE.
    auto_global: bool = True
    #: Cotas BLANDAS (``COMPONENT_SOFT_BOUNDS``: profundidad 0–0.30, que se
    #: suelta hasta la dura si un parámetro acaba pegado). ``False`` = el
    #: ajuste usa directamente las cotas duras.
    soft_bounds: bool = True
    #: "explore" (multiarranque, por defecto) o "local" (un único ajuste).
    fit_strategy: str = "explore"
    #: Paso máximo por iteración en local (fracción del rango; 0 = sin límite).
    max_step_frac: float = 0.0
    n_components: int = 1
    #: Cotas de ajuste propias por parámetro de componente:
    #: ``{"s2_gamma1": [mín|None, máx|None]}``. Sustituyen a las generales
    #: (``COMPONENT_FIT_BOUNDS``) solo en el lado dado; vacío = las generales.
    user_bounds: dict = field(default_factory=dict)
    #: Cotas generales por nombre de parámetro (``{"delta": (-5, 3)}``) que
    #: sustituyen a ``COMPONENT_FIT_BOUNDS`` en todas las componentes. La GUI
    #: las rellena con lo cambiado en Vista › Límites de parámetros; vacío =
    #: las del código. No se guardan en la sesión: son configuración.
    general_bounds: dict = field(default_factory=dict)

    @classmethod
    def defaults(cls, n_components: int = MAX_COMPONENTS_DEFAULT) -> "ModelState":
        vars_: dict[str, float] = {
            "vmax": 12.0, "center": 256.0, "baseline": 1.0, "slope": 0.0,
            "voigt_sigma": 0.05, "sat_scale": 1.0,
            # curv/src_fwhm: fijos a su valor neutro (curvatura nula; anchura
            # de fuente natural de 57Fe) salvo que el usuario los libere.
            "curv": 0.0, "src_fwhm": NATURAL_WIDTH,
            # Fracción resonante de la fuente (FSO de NORMOS): neutra y fija.
            "src_frac": 1.0,
            # Fondo cúbico/cuártico (BKG(4)/BKG(5) de NORMOS): neutro y fijo.
            "curv3": 0.0, "curv4": 0.0,
            # Asimetría de línea (AKS de NORMOS-SITE): neutra y fija.
            "line_asym": 0.0,
        }
        fixed: dict[str, bool] = {
            "vmax": True, "center": True, "baseline": False, "slope": False,
            "voigt_sigma": False, "sat_scale": True,
            "curv": True, "src_fwhm": True, "src_frac": True,
            "curv3": True, "curv4": True,
            "line_asym": True,
        }
        se: dict[int, bool] = {}
        ck: dict[int, str] = {}
        im: dict[int, str] = {}
        qt: dict[int, str] = {}
        for idx in range(1, n_components + 1):
            for name, val in _component_defaults(idx).items():
                vars_[f"s{idx}_{name}"] = val
                fixed[f"s{idx}_{name}"] = False
            fixed[f"s{idx}_int3"] = True  # int3 es referencia NORMOS, siempre fija
            se[idx] = (idx == 1)
            ck[idx] = "Sextete"
            im[idx] = "free"
            qt[idx] = "1st_order"
        return cls(vars=vars_, fixed=fixed, sextet_enabled=se,
                   component_kind=ck, intensity_mode=im, quad_treatment=qt,
                   n_components=1)

    def set_isotope(self, key: str | None, *, keep: tuple = ()) -> None:
        """Cambia el isótopo. Los valores que seguían en el defecto del anterior
        (anchura de la fuente, B y Γ de las componentes…) pasan al del nuevo;
        los demás, y los de ``keep``, no se tocan."""
        from core.constants import canonical_isotope
        from core.params import isotope_default_changes
        new = canonical_isotope(key)
        for cat, pattern in (("component", r"s\d+_(\w+)"), ("calibration", r"(\w+)")):
            changes = isotope_default_changes(cat, self.isotope, new)
            for name, value in self.vars.items():
                m = re.fullmatch(pattern, name)
                if m and name not in keep and m[1] in changes:
                    old, default = changes[m[1]]
                    if abs(float(value) - old) < 1e-9:
                        self.vars[name] = default
        self.isotope = new

    def apply_template(self, state: dict) -> None:
        """Vuelca un ``model_state`` de plantilla sobre el estado actual.

        Espejo de ``apply_template_model_state``: ignora ``center`` (cada espectro
        detecta el suyo) y valida los enums de tipo/modo/cuadrupolo.
        """
        def _per_component(value) -> dict:
            # Sesiones antiguas guardaban estos mapas como listas
            # ([v1, v2, v3], índice 0 = componente 1) en vez de dicts.
            if isinstance(value, (list, tuple)):
                return {i + 1: v for i, v in enumerate(value)}
            return dict(value) if isinstance(value, dict) else {}

        tvars = dict(state.get("vars", {}))
        tvars.pop("center", None)
        for k, v in tvars.items():
            self.vars[k] = float(v)
        for k, v in state.get("fixed", {}).items():
            self.fixed[k] = bool(v)
        for k, v in _per_component(state.get("sextet_enabled", {})).items():
            self.sextet_enabled[int(k)] = bool(v)
        for k, v in _per_component(state.get("component_kind", {})).items():
            if v in _KINDS:
                self.component_kind[int(k)] = v
        for k, v in _per_component(state.get("intensity_mode", {})).items():
            if v in _INTENSITY_MODES:
                self.intensity_mode[int(k)] = v
        for k, v in _per_component(state.get("quad_treatment", {})).items():
            if v in _QUAD_TREATMENTS:
                self.quad_treatment[int(k)] = v
        for k, v in _per_component(state.get("component_color", {})).items():
            if isinstance(v, str) and _HEX_COLOR.fullmatch(v):
                self.component_color[int(k)] = v.lower()
        for flag in ("fit_velocity", "fit_center", "fit_sigma",
                     "propagate_calib", "global_opt", "wide_delta",
                     "auto_global", "soft_bounds"):
            if flag in state:
                setattr(self, flag, bool(state[flag]))
        if "multistart_n" in state:
            self.multistart_n = max(0, min(10, int(state["multistart_n"])))
        if state.get("fit_strategy") in ("explore", "local"):
            self.fit_strategy = str(state["fit_strategy"])
        if state.get("max_step_frac") is not None:
            self.max_step_frac = max(0.0, min(1.0, float(state["max_step_frac"])))
        if "channel_sub" in state:
            self.channel_sub = max(1, min(8, int(state["channel_sub"])))
        for skey in ("line_profile", "likelihood", "robust_loss", "absorber_model",
                     "intensity_convention", "relax_convention", "sextet_pattern",
                     "drive_form"):
            if skey in state:
                setattr(self, skey, str(state[skey]))
        if "isotope" in state:
            self.set_isotope(state["isotope"], keep=tuple(state.get("vars", {})))
        if "fold_mode" in state:
            self.fold_mode = canonical_fold_mode(state["fold_mode"])
        if "reverse_velocity" in state:
            self.reverse_velocity = bool(state["reverse_velocity"])
        if "constraints" in state:
            self.constraints = list(state["constraints"])
        if "fit_mask" in state:
            from core.fit_mask import normalize_ranges
            self.fit_mask = normalize_ranges(state.get("fit_mask"))
        if "n_components" in state:
            self.n_components = int(state["n_components"])
        if "bounds_user" in state:
            self.user_bounds = clean_user_bounds(state["bounds_user"])
        # int3 sigue siendo referencia fija aunque la plantilla diga otra cosa.
        for idx in self.sextet_enabled:
            key = f"s{idx}_int3"
            if key in self.vars:
                self.fixed[key] = True

    def build_fit_state(self, *, velocity, y_data, sigma_data,
                        counts, norm_factor) -> FitState:
        """Construye el ``FitState`` (espejo Tk-free de ``_build_fit_state``)."""
        values = dict(self.vars)
        fixed = {k: bool(self.fixed.get(k, False)) for k in values}
        # vmax/center se ajustan por separado (fit_velocity/fit_center), nunca como libres.
        fixed["vmax"] = True
        fixed["center"] = True
        components: list[Component] = []
        for idx in sorted(self.sextet_enabled):
            kind = self.component_kind.get(idx, "Sextete")
            imode = self.intensity_mode.get(idx, "free")
            qtreat = self.quad_treatment.get(idx, "1st_order")
            relevant = _relevant_params(kind, imode, qtreat)
            for name in _PARAM_ORDER:
                key = f"s{idx}_{name}"
                if key in values and name not in relevant:
                    fixed[key] = True
            components.append(Component(
                idx=idx, enabled=bool(self.sextet_enabled.get(idx, False)),
                kind=kind, intensity_mode=imode, quad_treatment=qtreat))
        bounds = dict(_GLOBAL_BOUNDS)
        soft_bounds: dict[str, tuple[float, float]] = {}
        for idx in self.sextet_enabled:
            for name, rng in component_fit_bounds(self.isotope).items():
                bounds[f"s{idx}_{name}"] = rng
            for name, rng in _SOFT_BOUNDS.items():
                soft_bounds[f"s{idx}_{name}"] = rng
        if self.absorber_model == "transmission":
            # En transmisión "depth" es profundidad ÓPTICA (τ puede superar 1):
            # se relaja el límite superior solo en este modo.
            for idx in self.sextet_enabled:
                bounds[f"s{idx}_depth"] = (0.0, 5.0)
                soft_bounds.pop(f"s{idx}_depth", None)
        if self.wide_delta:
            vmax_abs = abs(float(self.vars.get("vmax", 12.0)))
            for idx in self.sextet_enabled:
                bounds[f"s{idx}_delta"] = (-(vmax_abs + 2.0), vmax_abs + 2.0)
                # ΔEQ acompaña a δ: un doblete con líneas dentro de ±vmax
                # puede tener |ΔEQ| hasta ~2·vmax (banco NORMOS-2, caso
                # K5_dob_q5: SITE admite ΔEQ=5 y la cota clásica ±4 degeneraba
                # el ajuste).
                bounds[f"s{idx}_quad"] = (-2.0 * (vmax_abs + 2.0),
                                          2.0 * (vmax_abs + 2.0))
        for name, (g_lo, g_hi) in (self.general_bounds or {}).items():
            # Globales (vmax, baseline…): misma clave, sin prefijo de componente.
            if name in _GLOBAL_BOUNDS:
                lo, hi = bounds[name]
                bounds[name] = (lo if g_lo is None else float(g_lo),
                                hi if g_hi is None else float(g_hi))
        for idx in self.sextet_enabled:
            for name, (g_lo, g_hi) in (self.general_bounds or {}).items():
                key = f"s{idx}_{name}"
                if key not in bounds:
                    continue
                lo, hi = bounds[key]
                bounds[key] = (lo if g_lo is None else float(g_lo),
                               hi if g_hi is None else float(g_hi))
                # La cota blanda se queda: estos límites son de cada ordenador
                # (Límites de parámetros…) y cambian solo la dura. Si la dura
                # queda dentro de la blanda, el motor ya no la usa (fit_discrete
                # recorta la blanda a la dura). Antes se quitaba y la misma
                # sesión ajustaba distinto en la ventana y en el CLI.
        # Cotas propias del usuario (por componente y parámetro): sustituyen
        # a las generales en el lado dado y son duras (sin cota blanda).
        for key, (u_lo, u_hi) in clean_user_bounds(self.user_bounds).items():
            if key not in values:
                continue
            lo, hi = bounds.get(key, (-np.inf, np.inf))
            bounds[key] = (lo if u_lo is None else float(u_lo),
                           hi if u_hi is None else float(u_hi))
            soft_bounds.pop(key, None)
        # Límites del centro de doblado según el nº de canales real (N/2 ± el
        # margen ajustable; en seno, la fase ~N/4 con su propio rango). Sin
        # esto, fit_center caía al default (250, 263) del motor, válido solo
        # para 512 canales.
        if counts is not None:
            n = int(np.asarray(counts).size)
            if n > 0:
                from core.folding import fold_center_window
                bounds["center"] = fold_center_window(n, drive_form=self.drive_form)
        if not self.soft_bounds:
            soft_bounds = {}
        return FitState(
            velocity=velocity, y_data=y_data, sigma_data=sigma_data,
            values=values, fixed=fixed, bounds=bounds, soft_bounds=soft_bounds,
            components=components, constraints=list(self.constraints),
            likelihood=self.likelihood, robust_loss=self.robust_loss,
            line_profile=self.line_profile,
            voigt_sigma=float(values.get("voigt_sigma", 0.05)),
            propagate_calib=self.propagate_calib, global_opt=self.global_opt,
            fit_velocity=self.fit_velocity, fit_center=self.fit_center,
            fit_sigma=self.fit_sigma, absorber_model=self.absorber_model,
            intensity_convention=self.intensity_convention,
            relax_convention=self.relax_convention,
            sextet_pattern=self.sextet_pattern,
            isotope=self.isotope,
            drive_form=self.drive_form,
            fold_mode=canonical_fold_mode(self.fold_mode),
            reverse_velocity=bool(self.reverse_velocity),
            multistart_n=self.multistart_n,
            channel_sub=max(1, int(self.channel_sub)),
            auto_global=bool(self.auto_global),
            fit_strategy=self.fit_strategy,
            max_step_frac=float(self.max_step_frac),
            counts=counts, norm_factor=norm_factor,
            fit_mask=list(self.fit_mask))

    def active_param_keys(self) -> list[str]:
        """Claves de modelo de los componentes activos (más baseline/slope)."""
        keys = ["baseline", "slope"]
        for idx in sorted(self.sextet_enabled):
            if not self.sextet_enabled.get(idx):
                continue
            kind = self.component_kind.get(idx, "Sextete")
            imode = self.intensity_mode.get(idx, "free")
            qtreat = self.quad_treatment.get(idx, "1st_order")
            relevant = _relevant_params(kind, imode, qtreat)
            for name in _ACTIVE_PARAM_ORDER:
                key = f"s{idx}_{name}"
                if key in self.vars and name in relevant:
                    keys.append(key)
        return keys

    def to_model_state_dict(self) -> dict:
        """Bloque ``model_state`` del session_payload (mismo formato que la GUI)."""
        return {
            "vars": dict(self.vars),
            "fixed": dict(self.fixed),
            "sextet_enabled": {str(k): bool(v) for k, v in self.sextet_enabled.items()},
            "component_kind": {str(k): v for k, v in self.component_kind.items()},
            "intensity_mode": {str(k): v for k, v in self.intensity_mode.items()},
            "quad_treatment": {str(k): v for k, v in self.quad_treatment.items()},
            **({"component_color": {str(k): v for k, v in self.component_color.items()}}
               if self.component_color else {}),
            "fit_velocity": self.fit_velocity,
            "fit_center": self.fit_center,
            "fit_sigma": self.fit_sigma,
            "fit_mode": "discrete",
            "line_profile": self.line_profile,
            "likelihood": self.likelihood,
            "robust_loss": self.robust_loss,
            "propagate_calib": self.propagate_calib,
            "global_opt": self.global_opt,
            "absorber_model": self.absorber_model,
            "intensity_convention": self.intensity_convention,
            "relax_convention": self.relax_convention,
            "sextet_pattern": self.sextet_pattern,
            "drive_form": self.drive_form,
            "fold_mode": self.fold_mode,
            "reverse_velocity": bool(self.reverse_velocity),
            "multistart_n": self.multistart_n,
            "channel_sub": self.channel_sub,
            "wide_delta": self.wide_delta,
            "auto_global": self.auto_global,
            "soft_bounds": bool(self.soft_bounds),
            "fit_strategy": self.fit_strategy,
            "max_step_frac": float(self.max_step_frac),
            "n_components": self.n_components,
            "constraints": list(self.constraints),
            "bounds_user": {k: [lo, hi] for k, (lo, hi)
                            in clean_user_bounds(self.user_bounds).items()},
            # Solo si hay: las sesiones sin máscara no cambian.
            **({"fit_mask": [[lo, hi] for lo, hi in self.fit_mask]}
               if self.fit_mask else {}),
            # Solo si no es el ⁵⁷Fe: las sesiones de Fe no cambian.
            **({"isotope": self.isotope} if self.isotope != "Fe57" else {}),
        }


@dataclass
class LoadedSpectrum:
    path: Path
    counts: np.ndarray
    center: float
    folded: np.ndarray
    y_data: np.ndarray
    sigma: np.ndarray
    norm_factor: float
    #: Eje de velocidad propio del fichero (mm/s, ordenado), o ``None`` si son
    #: cuentas por canal y el eje sale de Vmax, plegado y forma de onda. Con
    #: eje propio, ``counts``/``folded`` son las intensidades medidas en ese
    #: orden: no hay canales que doblar ni centro que ajustar.
    velocity: np.ndarray | None = None
    #: Con eje propio: ¿son cuentas (Poisson posible) o transmisión/absorción
    #: (pesos con la σ de la columna)? Sin eje propio siempre son cuentas.
    is_counts: bool = True


class HeadlessSession:
    """Orquestador de ajuste sin GUI: cargar → doblar → ajustar → sesión.

    Reemplaza el uso de ``MossbauerApp`` como motor headless en el CLI y los
    tests por lotes.
    """

    def __init__(self, model: ModelState | None = None):
        self.model = model if model is not None else ModelState.defaults()
        self.spectrum: LoadedSpectrum | None = None
        # Diagnóstico del efecto geométrico del último espectro cargado: se
        # calcula al pedirlo (``geometry_effect``), no al cargar, porque el
        # ajuste no lo usa y cuesta más que un ajuste local sencillo.
        self._geometry: dict | None = {"amplitude": 0.0, "relative": 0.0}
        self._geometry_src: tuple | None = None
        self.calibration_info: dict | None = None
        # Equipo opcional (core.instruments): correcciones de lectura, forma
        # de onda/plegado y calibración vigente en la fecha de cada medida.
        self.instrument = None
        self.instrument_library = None
        self.calibration_warning: str | None = None
        self.last_fit_free_keys: list[str] = []
        self.last_fit_cov = None
        self.last_fit_param_errors: dict[str, float] = {}
        self.last_fit_stats: dict[str, float] = {}
        self.last_fit_correlations: dict = {}

    def load_ws5(self, path, *, vmax: float | None = None,
                 hints: ImportHints | None = None) -> None:
        """Carga un espectro: cuentas por canal (se doblan o no según
        ``model.fold_mode``) o un fichero con su propio eje de velocidad (se usa
        tal cual, ver :meth:`load_velocity_data`).

        Lee cualquier fichero de texto con :mod:`core.spectrum_import`
        (cabecera y pie incluidos; ``hints`` corrige lo deducido).
        """
        from core.spectrum_loading import (
            Acquisition, open_spectrum, prepare_spectrum)
        path = Path(path)
        if hints is None and self.instrument is not None:
            hints = self.instrument.import_hints
        with_instrument = vmax is None and self.instrument is not None
        opened = open_spectrum(
            path, hints,
            library=self.instrument_library if with_instrument else None,
            instrument=self.instrument.name if with_instrument else None)
        if opened.has_velocity_axis:
            imp = opened.imported
            if imp.is_counts:
                self.load_velocity_data(imp.x, imp.y, sigma=imp.sigma, path=path)
            else:
                t, s = imp.transmission()
                self.load_velocity_data(imp.x, t, sigma=s, is_counts=False, path=path)
            from core.spectrum_loading import embedded_calibration_info
            self.calibration_info = embedded_calibration_info(
                path, opened.file_vmax, None, None)
            return
        acquisition = Acquisition(self.model.drive_form,
                                  canonical_fold_mode(self.model.fold_mode),
                                  bool(self.model.reverse_velocity))
        prep = prepare_spectrum(opened.imported.y, acquisition, None,
                                path=path,
                                edge_trim=_EDGE_TRIM)
        stashed = getattr(self, "_vmax_before_own_axis", None)
        self._vmax_before_own_axis = None
        if (stashed is not None and vmax is None
                and self.spectrum is not None and self.spectrum.velocity is not None):
            # Venía de un fichero con eje propio: su Vmax no es una calibración.
            # Vuelve la de antes también con equipo; si el equipo tiene una
            # calibración aplicable, la sustituye después (y si no, avisa).
            self.model.vars["vmax"], self.calibration_info = stashed
        self.spectrum = LoadedSpectrum(
            path=path, counts=prep.counts, center=prep.center,
            folded=prep.folded, y_data=prep.y, sigma=prep.sigma, norm_factor=prep.norm)
        self._set_geometry_source(prep.counts, prep.center)
        self.model.vars["center"] = prep.center
        if vmax is not None:
            self.model.vars["vmax"] = float(vmax)
        elif with_instrument:
            self._assign_instrument_calibration(opened)

    # ── Equipo ────────────────────────────────────────────────────────────
    def use_instrument(self, name: str, library=None) -> None:
        """Trabaja con un equipo de la biblioteca (opcional).

        Aplica su isótopo, forma de onda, plegado y sentido al modelo (lo que se fije
        después, p. ej. por línea de comandos, manda) y, al cargar cada
        espectro, sus correcciones de lectura y la calibración vigente en la
        fecha de medida.
        """
        from core.instruments import InstrumentLibrary
        lib = library if library is not None else InstrumentLibrary()
        profile = lib.get(name)
        if profile is None:
            known = ", ".join(lib.names()) or "—"
            raise KeyError(f"instrument '{name}' not found in {lib.root} (known: {known})")
        self.instrument = profile
        self.instrument_library = lib
        self.model.drive_form = profile.drive_form
        self.model.fold_mode = profile.fold_mode
        self.model.reverse_velocity = bool(profile.reverse_velocity)
        self.model.set_isotope(profile.isotope)

    def recognize_instrument(self, path, library=None) -> str:
        """Usa el único equipo que reconoce ``path`` (sus criterios de nombre y
        cabecera); devuelve su nombre. ``KeyError`` si ninguno o varios."""
        from core.instruments import InstrumentLibrary
        lib = library if library is not None else InstrumentLibrary()
        found = [p.name for p in lib.recognize(path)]
        if len(found) != 1:
            detail = ("no instrument recognizes it" if not found
                      else "several instruments recognize it: " + ", ".join(found))
            raise KeyError(f"{Path(path).name}: {detail} (library {lib.root})")
        self.use_instrument(found[0], lib)
        return found[0]

    def instrument_calibration(self, path, imported):
        """:class:`~core.instruments.CalibrationChoice` del equipo para un fichero
        (según la regla del equipo: por fecha de medida o la más reciente)."""
        return self.instrument_library.choose_calibration(
            self.instrument.name, imported, path)

    def _assign_instrument_calibration(self, opened) -> None:
        """Calibración del equipo para el fichero abierto (``OpenedSpectrum``):
        su Vmax en el patrón del modelo, o un aviso si no hay ninguna."""
        from core.spectrum_loading import calibration_vmax, missing_calibration_reason
        choice, path, name = opened.choice, opened.path, self.instrument.name
        if opened.calibration is None:
            # Se mantiene la Vmax que hubiera (plantilla o fichero anterior).
            reason = missing_calibration_reason(choice)
            if reason == "none":
                self.calibration_warning = f"{path.name}: '{name}' has no calibrations"
            elif reason == "no_date":
                self.calibration_warning = (
                    f"{path.name}: no measurement date; no calibration of '{name}' assigned")
            else:
                self.calibration_warning = (
                    f"{path.name}: '{name}' has no calibration on or before "
                    f"{choice.date.isoformat()}")
            return
        vmax = calibration_vmax(opened.calibration, self.model.sextet_pattern,
                                self.model.isotope)
        if vmax is None:
            # --isotope distinto del del equipo: su calibración no vale.
            self.calibration_warning = (
                f"{path.name}: '{name}' is calibrated for {self.instrument.isotope}, "
                f"not {self.model.isotope}; no calibration assigned")
            return
        self.calibration_warning = None
        self.calibration_info = opened.calibration
        self.model.vars["vmax"] = vmax

    def load_counts(self, counts, *, vmax: float | None = None,
                    name: str = "counts") -> None:
        """Carga cuentas por canal ya leídas (sin fichero): mismo plegado,
        normalización, σ y eje que :meth:`load_ws5`, según ``model.fold_mode``,
        ``drive_form`` y ``reverse_velocity``. No asigna equipo ni calibración:
        la Vmax es la del modelo o ``vmax``. Lo usa el modo servidor del CLI.
        """
        from core.spectrum_loading import Acquisition, prepare_spectrum
        arr = np.asarray(counts, dtype=float)
        if arr.ndim != 1 or arr.size < 8 or not np.all(np.isfinite(arr)):
            raise ValueError(f"{name}: hacen falta cuentas por canal finitas (≥ 8 canales)")
        acquisition = Acquisition(self.model.drive_form,
                                  canonical_fold_mode(self.model.fold_mode),
                                  bool(self.model.reverse_velocity))
        prep = prepare_spectrum(arr, acquisition, None, path=None, edge_trim=_EDGE_TRIM)
        self.spectrum = LoadedSpectrum(
            path=Path(name), counts=prep.counts, center=prep.center,
            folded=prep.folded, y_data=prep.y, sigma=prep.sigma, norm_factor=prep.norm)
        self._set_geometry_source(prep.counts, prep.center)
        self.calibration_info = None
        self.calibration_warning = None
        self.model.vars["center"] = prep.center
        if vmax is not None:
            self.model.vars["vmax"] = float(vmax)

    def load_velocity_data(self, velocity, y, *, sigma=None, is_counts: bool = True,
                           path=None, name: str = "velocity") -> None:
        """Carga un espectro con eje de velocidad propio (mm/s), como la GUI.

        No se dobla ni se calibra: el eje es el dado (ordenado de menor a
        mayor; puede no ser uniforme, p. ej. un drive seno ya doblado). Con
        cuentas, la base es el percentil 90 y σ = √cuentas si no se da; con
        transmisión (``is_counts=False``) hace falta ``sigma``. Vmax, el centro
        y su ajuste no intervienen (``fit_velocity``/``fit_center`` se ignoran).
        """
        v = np.asarray(velocity, dtype=float).ravel()
        yy = np.asarray(y, dtype=float).ravel()
        label = Path(path).name if path is not None else name
        if v.size != yy.size or v.size < 8:
            raise ValueError(f"{label}: velocidad e intensidad con el mismo nº de puntos (≥ 8)")
        if not (np.all(np.isfinite(v)) and np.all(np.isfinite(yy))):
            raise ValueError(f"{label}: velocidades e intensidades deben ser finitas")
        if sigma is not None:
            sg = np.abs(np.asarray(sigma, dtype=float).ravel())
            if sg.size != v.size or not np.all(np.isfinite(sg)) or np.any(sg <= 0):
                raise ValueError(f"{label}: σ debe ser finita y > 0 en cada punto")
        elif is_counts:
            if np.any(yy <= 0):
                raise ValueError(f"{label}: cuentas ≤ 0 sin σ")
            sg = np.sqrt(yy)
        else:
            raise ValueError(f"{label}: una transmisión necesita su σ")
        order = np.argsort(v, kind="stable")
        v, yy, sg = v[order], yy[order], sg[order]
        norm = (float(np.percentile(yy, 90)) or 1.0) if is_counts else 1.0
        # La Vmax de un eje propio describe solo este fichero: se guarda la
        # calibración que había para devolverla al cargar después cuentas por
        # canal (como ``calibration_after_load`` en la ventana).
        if self.spectrum is None or self.spectrum.velocity is None:
            self._vmax_before_own_axis = (float(self.model.vars.get("vmax", 12.0)),
                                          self.calibration_info)
        self.spectrum = LoadedSpectrum(
            path=Path(path) if path is not None else Path(name), counts=yy, center=0.0,
            folded=yy, y_data=yy / norm, sigma=sg / norm, norm_factor=norm, velocity=v,
            is_counts=bool(is_counts))
        # El efecto geométrico es de las cuentas por canal: aquí no aplica.
        self.geometry_effect = {"amplitude": 0.0, "relative": 0.0}
        self.calibration_info = None
        self.calibration_warning = None
        self.model.vars["vmax"] = float(np.max(np.abs(v)))
        self.model.vars["center"] = 0.0

    def _set_geometry_source(self, counts, center) -> None:
        self._geometry, self._geometry_src = None, (counts, float(center))

    @property
    def geometry_effect(self) -> dict:
        """Efecto geométrico del último espectro cargado (se calcula al pedirlo)."""
        if self._geometry is None:
            self._geometry = self._geometry_diagnostics(*self._geometry_src)
        return self._geometry

    @geometry_effect.setter
    def geometry_effect(self, value: dict) -> None:
        self._geometry, self._geometry_src = dict(value), None

    @staticmethod
    def _geometry_diagnostics(counts: np.ndarray, center: float) -> dict:
        """Efecto geométrico del espectro sin doblar (diagnóstico, no corrección).

        Mismo diagnóstico que NORMOS, que lo imprime en su ``.RES``
        como "Geometry effect" y "Geometry effect/Background". Mide la
        modulación de la tasa de cuentas con la POSICIÓN del transductor: es
        antisimétrica respecto al punto de doblado, así que el propio doblado
        la cancela y NO afecta al ajuste. Una amplitud relativa alta (≳1 %)
        delata un problema de geometría del espectrómetro.
        """
        amp = geometry_effect_amplitude(counts, center)
        base = float(np.median(counts)) if counts.size else 0.0
        return {"amplitude": float(amp),
                "relative": float(amp / base) if base else 0.0}

    def apply_template_model_state(self, state: dict) -> None:
        self.model.apply_template(state)

    def set_vmax(self, vmax: float) -> None:
        self.model.vars["vmax"] = float(vmax)

    def _velocity(self) -> np.ndarray:
        """Eje de velocidad con el mismo recorte de borde que el folding (espejo Qt)."""
        sp = self._require_spectrum()
        if sp.velocity is not None:
            return sp.velocity
        vmax = float(self.model.vars.get("vmax", 12.0))
        # Al doblar, el recorte de bordes se deduce del nº de puntos (es
        # adaptativo); sin doblar, eje por canal.
        return channel_velocity_axis(
            sp.counts.size, vmax, sp.y_data.size, center=sp.center,
            fold_mode=self.model.fold_mode, drive_form=self.model.drive_form,
            reverse=self.model.reverse_velocity)

    def build_fit_state(self) -> FitState:
        sp = self._require_spectrum()
        own_axis = sp.velocity is not None
        state = self.model.build_fit_state(
            velocity=self._velocity(), y_data=sp.y_data, sigma_data=sp.sigma,
            counts=None if own_axis else sp.counts, norm_factor=sp.norm_factor)
        if own_axis:
            # Eje propio del fichero: sin Vmax, centro, plegado ni forma de onda;
            # sin cuentas, pesos con la σ del fichero (como la ventana).
            restrict_to_own_axis(state, is_counts=sp.is_counts)
        return state

    def run_fit(self) -> dict:
        """Ejecuta el ajuste discreto y devuelve {values, errors, stats, free_keys}."""
        state = self.build_fit_state()
        start_values = dict(state.values)
        result = fit_discrete(state)
        for k, v in result.values.items():
            if k in self.model.vars:
                self.model.vars[k] = float(v)
        # Con fit_center, re-dobla el espectro con el centro ajustado para que
        # y_data/σ/norm de la sesión queden coherentes con el resultado (espejo
        # del comportamiento de la GUI; en seno no se dobla y el centro es fase).
        sp = self.spectrum
        new_center = float(self.model.vars.get("center", 0.0))
        if (self.model.fit_center and sp is not None and sp.velocity is None
                and abs(new_center - float(sp.center)) > 1e-9):
            if not is_pair_averaged(self.model.fold_mode, self.model.drive_form):
                # Sin doblar (seno o dos ramas): basta actualizar el centro
                # para que _velocity() construya el eje con el ajustado.
                self.spectrum = LoadedSpectrum(
                    path=sp.path, counts=sp.counts, center=new_center,
                    folded=sp.folded, y_data=sp.y_data, sigma=sp.sigma,
                    norm_factor=sp.norm_factor)
            else:
                folded, sigma, y, norm = fold_and_normalize(sp.counts, new_center, _EDGE_TRIM)
                self.spectrum = LoadedSpectrum(
                    path=sp.path, counts=sp.counts, center=new_center,
                    folded=folded, y_data=y, sigma=sigma, norm_factor=norm)
        self.last_fit_free_keys = list(result.free_keys)
        self.last_fit_cov = result.cov
        self.last_fit_param_errors = dict(result.errors)
        stats = dict(result.stats)
        stats["likelihood"] = self.model.likelihood
        stats["robust_loss"] = self.model.robust_loss
        stats["n_starts"] = float(result.n_starts)
        stats["bound_releases"] = float(len(result.bound_releases))
        self.last_fit_stats = stats
        self.last_fit_correlations = dict(result.correlations)
        active = self.model.active_param_keys()
        values_out = {k: float(self.model.vars[k]) for k in active}
        # Globales de calibración ajustados: antes eran invisibles en la salida
        # (active_param_keys no los incluye) aunque sí iban a la sesión.
        # En un solo barrido el centro no interviene (el motor no lo ajusta).
        single = (self.model.drive_form != "sine"
                  and canonical_fold_mode(self.model.fold_mode) == "single_sweep")
        for flag, key in (("fit_center", "center"), ("fit_velocity", "vmax"),
                          ("fit_sigma", "voigt_sigma")):
            if key == "center" and single:
                continue
            if key in ("center", "vmax") and self.spectrum.velocity is not None:
                continue
            if getattr(self.model, flag, False) and key in self.model.vars:
                values_out[key] = float(self.model.vars[key])
        # Globales opcionales de modelo (saturación/transmisión/curvatura):
        # se reportan cuando participaron en el ajuste.
        for key in ("sat_scale", "curv", "src_fwhm", "src_frac", "curv3",
                    "curv4", "line_asym"):
            if key in self.model.vars and not self.model.fixed.get(key, True):
                values_out[key] = float(self.model.vars[key])
        # Mismo diagnóstico que la ventana de la GUI (core.fit_diagnostics).
        from core.fit_diagnostics import diagnose_discrete, verdict
        checks = diagnose_discrete(
            result, start_values=start_values,
            kinds={c.idx: c.kind for c in state.components if c.enabled})
        # Área de cada componente (mm/s y %) con su error, propagado con la
        # covarianza: el área depende de profundidad, anchura e intensidades,
        # y sin la covarianza fuera no se puede calcular su σ.
        from core.batch_fit import component_areas
        try:
            areas = component_areas(self.model, dict(result.values), state.velocity,
                                    list(result.free_keys), result.cov)
        except Exception:                                   # noqa: BLE001
            areas = {}
        return {
            "values": values_out,
            "errors": dict(result.errors),
            "areas": {str(i): a for i, a in areas.items()},
            "stats": stats,
            "free_keys": list(result.free_keys),
            "bound_releases": list(result.bound_releases),
            "best_start": dict(result.best_start),
            "verdict": verdict(checks),
            "diagnostics": [
                {"check": c.key, "status": c.status, "title": c.title, "value": c.value,
                 "threshold": c.threshold, "meaning": c.meaning, "action": c.action}
                for c in checks],
        }

    def session_payload(self) -> dict:
        """Sesión completa, mismo esquema que la GUI (más ``last_fit``)."""
        sp = self.spectrum
        return {
            "version": 1,
            "program": "core.session",
            "file_path": str(sp.path) if sp else None,
            "file_name": sp.path.name if sp else None,
            "counts": sp.counts.tolist() if sp is not None else None,
            **({"velocity": sp.velocity.tolist(),
                "sigma": (sp.sigma * sp.norm_factor).tolist(),
                "y_kind": "counts" if sp.is_counts else "transmission"}
               if sp is not None and sp.velocity is not None else {}),
            "calibration": self.calibration_info,
            "geometry_effect": dict(self.geometry_effect),
            "state_and_parameters_text": "",
            "model_state": self.model.to_model_state_dict(),
            "last_fit": {
                "free_keys": list(self.last_fit_free_keys),
                "covariance": self.last_fit_cov.tolist() if self.last_fit_cov is not None else None,
                "parameter_errors": dict(self.last_fit_param_errors),
                "fit_statistics": dict(self.last_fit_stats),
                "correlations": dict(self.last_fit_correlations),
                "info_text": "",
            },
        }

    def batch_fit_sequential(self, files, metadata_list=None,
                             progress_cb=None) -> list[dict]:
        """Ajusta una serie de espectros con warm-start: las filas de
        :meth:`fit_series` (se conserva por compatibilidad)."""
        rows, _entries = self.fit_series(files, metadata_list, progress_cb=progress_cb)
        return rows

    def series_reading(self):
        """Cómo se leen los ficheros (para reabrir la serie en la GUI)."""
        from core.batch_fit import SeriesReading
        inst = self.instrument
        return SeriesReading(
            import_hints=inst.import_hints.to_dict() if inst is not None else None,
            instrument=inst.name if inst is not None else None,
            drive_form=self.model.drive_form, fold_mode=self.model.fold_mode,
            reverse=bool(self.model.reverse_velocity),
            vmax=float(self.model.vars.get("vmax", 12.0)), edge_trim=int(_EDGE_TRIM),
            sextet_pattern=str(self.model.sextet_pattern),
            isotope=str(self.model.isotope))

    def fit_series(self, files, metadata_list=None, *, chain: str = "previous",
                   stop_on_bad: bool = False, progress_cb=None) -> tuple[list[dict], list[dict]]:
        """Ajusta una serie con el mismo camino que la ventana de la serie
        (``core.batch_fit``): cada fichero parte del anterior aceptado
        (``chain="previous"``) o de la plantilla (``"template"``), con el
        diagnóstico de fiabilidad, los avisos de cambio a lo largo de la serie
        y las áreas relativas. La plantilla es el modelo de la sesión.

        Devuelve ``(filas, entradas)``: las filas, una por fichero (``file``,
        ``metadata``, ``status``, ``values``, ``errors``, ``stats``,
        ``verdict``, ``diagnostics``, ``areas``…); las entradas, para
        ``series_to_dict`` (la serie que se reabre en la GUI). Un fallo no
        detiene la serie salvo ``stop_on_bad`` (también si el diagnóstico es ✗):
        los que quedan, ``pending``.
        """
        import copy
        from core.batch_fit import fit_series_spectrum, previous_result, series_start
        files = [Path(f) for f in files]
        if metadata_list is None:
            metadata_list = [None] * len(files)
        template = copy.deepcopy(self.model)
        self.last_series_template = template
        entries = [{"path": f, "metadata": m, "note": "", "status": "pending",
                    "model": None, "result": None, "calibration": None}
                   for f, m in zip(files, metadata_list)]
        rows: list[dict] = []
        stopped = False
        for i, e in enumerate(entries):
            file_path = e["path"]
            row = {"file": file_path.name, "metadata": e["metadata"],
                   "status": "failed", "values": {}, "errors": {}, "stats": {}}
            if stopped:
                row["status"] = "pending"
                rows.append(row)
                continue
            if progress_cb is not None:
                try:
                    progress_cb(i + 1, len(files), file_path.name)
                except Exception:
                    pass
            try:
                self.calibration_info = None if self.instrument else self.calibration_info
                self.load_ws5(file_path)
                if self.instrument is not None:
                    info = self.calibration_info or {}
                    row["calibration"] = e["calibration"] = {
                        "measured": info.get("measurement_date") or "",
                        "date": info.get("calibration_date", ""),
                        "vmax": float(self.model.vars.get("vmax", 0.0)),
                    }
                    if self.calibration_warning:
                        row["warning"] = self.calibration_warning
                start, origin, j = series_start(i, template, entries, chain)
                sp = self._require_spectrum()
                own_axis = sp.velocity is not None
                # Con eje propio no hay cuentas por canal ni centro que pasar, y
                # la Vmax (la del eje) no se ajusta: igual que el individual.
                result, fitted = fit_series_spectrum(
                    start, velocity=self._velocity(), y_data=sp.y_data,
                    sigma_data=sp.sigma, counts=None if own_axis else sp.counts,
                    norm_factor=sp.norm_factor,
                    center=None if own_axis else sp.center,
                    vmax=float(self.model.vars.get("vmax", 12.0)),
                    is_counts=sp.is_counts,
                    previous=previous_result(i, entries))
                e.update(model=fitted, result=result, status="ok",
                         start_from={"origin": origin, "j": j})
                row.update({k: result[k] for k in ("values", "errors", "stats", "free_keys",
                                                   "verdict", "diagnostics", "areas",
                                                   "area_errors")})
                row["status"] = "ok"
                if stop_on_bad and result["verdict"] == "fail":
                    stopped = True
            except Exception as exc:
                row["error"] = e["error"] = f"{type(exc).__name__}: {exc}"
                e["status"] = "failed"
                stopped = stopped or stop_on_bad
            rows.append(row)
        return rows, entries

    def _require_spectrum(self) -> LoadedSpectrum:
        if self.spectrum is None:
            raise RuntimeError("No hay espectro cargado: llama a load_ws5() primero.")
        return self.spectrum
