"""Estado ligero compartido por la GUI Qt.

Este módulo empieza a separar el estado serializable de la aplicación de los
widgets. ``FileState`` sigue siendo el estado runtime mutable usado por la GUI;
las clases ``*State`` inferiores son snapshots más formales para guardar/cargar
sesiones y para ir reduciendo progresivamente el acoplamiento widget→lógica.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from core.constants import NATURAL_WIDTH, canonical_isotope
from core.folding import canonical_fold_mode
from core.param_overrides import effective_distribution_specs as _eff_dist_specs, effective_fit_init_specs as _eff_fi_specs
_DSPEC = _eff_dist_specs()
_FI = _eff_fi_specs()


def _value_or(value, default):
    """Default solo si el valor es None: 0 es válido (``or`` lo pisaba)."""
    return default if value is None else value


# Convenios de compatibilidad con NORMOS; el primero de cada tupla es el
# defecto (el de Fitbauer).
SEXTET_PATTERN_CHOICES = ("normos", "legacy")
INTENSITY_CONVENTION_CHOICES = ("depth", "area")
RELAX_CONVENTION_CHOICES = ("blume", "normos")


def _choice(value, choices: tuple[str, ...]) -> str:
    """El valor si es una de las opciones; si no (ausente o corrupto), el defecto."""
    return str(value) if value in choices else choices[0]


def _session_sextet_pattern(value) -> str:
    """Patrón de una SESIÓN guardada.

    Las sesiones sin patrón son anteriores a que existiera la opción (v5.1.2)
    y las que dicen ``"alpha_fe"`` son hasta la v5.2.4: las dos se hicieron con
    el patrón histórico, y con él se reproducen exactamente.
    """
    if value in (None, "", "alpha_fe"):
        return "legacy"
    return _choice(value, SEXTET_PATTERN_CHOICES)


#: Versión de los convenios en las preferencias. Hasta la v5.2.4 se guardaba
#: siempre el patrón por defecto de entonces («alpha_fe»); al subir se toma
#: el defecto nuevo en vez de arrastrarlo.
CONVENTIONS_VERSION = 2


@dataclass
class FileState:
    """Estado runtime del espectro cargado en la GUI."""

    path: Path | None = None
    counts: np.ndarray | None = None
    folded: np.ndarray | None = None
    sigma: np.ndarray | None = None
    norm_factor: float = 1.0
    center: float | None = None
    velocity: np.ndarray | None = None
    y_data: np.ndarray | None = None
    # Tipo de intensidad leído (core.spectrum_import.Y_KINDS): sin cuentas no
    # hay verosimilitud de Poisson.
    y_kind: str = "counts"
    # Correcciones de lectura (ImportHints.to_dict) y equipo con que se abrió:
    # la sesión las guarda para volver a leer el fichero igual.
    import_hints: dict | None = None
    instrument: str | None = None
    # Lo leído del fichero (core.spectrum_import.ImportedSpectrum), para no
    # volver a leerlo al aplicar una calibración o tomarlo como calibración.
    # Solo en ejecución: la sesión no lo guarda.
    imported: object | None = None


@dataclass
class ComparisonSpectrum:
    """Espectro cargado solo para comparación visual (sin ajuste)."""
    path: Path
    velocity: np.ndarray
    y_data: np.ndarray
    label: str


@dataclass
class RuntimeResultState:
    """Resultados runtime no serializables de la ventana.

    Agrupa el último ajuste discreto, el último ajuste de distribución y la
    fuente de incertidumbres mostrada en informes/paneles. No forma parte del
    payload interno de sesión (deshacer, historial, serie); el fichero de
    sesión guardado sí lo lleva aparte (``fit_results``, ``gui/result_io.py``).
    """

    fit_result: Any | None = None
    distribution_result: Any | None = None
    gui_result: Any | None = None
    active_mode: str | None = None
    error_source: str = "covarianza (1σ)"
    # Canales que usó el ajuste de distribución (bool) o None = todos. El
    # informe los necesita: la máscara de la ventana puede cambiar después.
    distribution_mask: Any | None = None

    def clear(self) -> None:
        self.fit_result = None
        self.distribution_result = None
        self.distribution_mask = None
        self.gui_result = None
        self.active_mode = None
        self.error_source = "covarianza (1σ)"

    def clear_fit(self) -> None:
        """Alias explícito para borrar salidas de ajuste runtime."""
        self.clear()

    def set_discrete_fit(
        self,
        result: Any,
        *,
        error_source: str = "covarianza (1σ)",
        gui_result: Any | None = None,
    ) -> None:
        self.fit_result = result
        self.distribution_result = None
        self.gui_result = gui_result
        self.active_mode = "discrete"
        self.error_source = error_source

    def set_distribution_fit(self, result: Any, *, gui_result: Any | None = None,
                             mask_keep: Any | None = None) -> None:
        self.distribution_result = result
        self.distribution_mask = None if mask_keep is None else mask_keep.copy()
        self.gui_result = gui_result
        self.active_mode = "distribution"

    def set_error_source(self, error_source: str) -> None:
        self.error_source = str(error_source)

    def update_discrete_errors(self, errors: dict[str, Any]) -> None:
        if self.fit_result is not None:
            self.fit_result.errors.update(errors)

    def replace_discrete_fit(
        self,
        result: Any,
        *,
        errors: dict[str, Any] | None = None,
        error_source: str | None = None,
    ) -> None:
        self.fit_result = result
        self.distribution_result = None
        self.active_mode = "discrete"
        if errors:
            self.fit_result.errors.update(errors)
        if error_source is not None:
            self.set_error_source(error_source)


@dataclass(frozen=True)
class CalibrationViewState:
    """Snapshot del panel de calibración independiente de widgets."""

    vmax: float
    center: float
    baseline: float
    slope: float
    voigt_sigma: float
    sat_scale: float
    curv: float = 0.0
    curv3: float = 0.0
    curv4: float = 0.0
    src_fwhm: float = NATURAL_WIDTH
    line_profile: str = "Lorentziana"
    absorber_model: str = "thin"
    drive_form: str = "triangular"
    fold_mode: str = "fold"
    reverse_velocity: bool = False
    fit_velocity: bool = False
    fit_center: bool = False
    fit_sigma: bool = False
    fixed: dict[str, bool] = field(default_factory=dict)

    def value(self, name: str, default: float = 0.0) -> float:
        return float(getattr(self, name, default))

    def is_fixed(self, name: str) -> bool:
        return bool(self.fixed.get(name, False))

    def values_dict(self) -> dict[str, float]:
        return {
            "vmax": self.vmax,
            "center": self.center,
            "baseline": self.baseline,
            "slope": self.slope,
            "voigt_sigma": self.voigt_sigma,
            "sat_scale": self.sat_scale,
            "curv": self.curv,
            "curv3": self.curv3,
            "curv4": self.curv4,
            "src_fwhm": self.src_fwhm,
        }


@dataclass(frozen=True)
class ComponentViewState:
    """Snapshot de una componente de la GUI independiente de sus widgets.

    ``values`` y ``fixed`` usan nombres canónicos sin prefijo (``delta``,
    ``gamma1``...). Los métodos ``prefixed_*`` devuelven el formato plano
    histórico usado por ``core.session.ModelState``.
    """

    idx: int
    enabled: bool
    kind: str
    intensity_mode: str
    quad_treatment: str
    values: dict[str, float] = field(default_factory=dict)
    fixed: dict[str, bool] = field(default_factory=dict)
    #: Cotas de ajuste propias ``{nombre: (mín|None, máx|None)}`` (solo las puestas).
    limits: dict[str, tuple] = field(default_factory=dict)

    def value(self, name: str, default: float = 0.0) -> float:
        return float(self.values.get(name, default))

    def is_fixed(self, name: str) -> bool:
        return bool(self.fixed.get(name, False))

    def prefixed_values(self) -> dict[str, float]:
        prefix = f"s{self.idx}_"
        return {prefix + k: float(v) for k, v in self.values.items()}

    def prefixed_fixed(self) -> dict[str, bool]:
        prefix = f"s{self.idx}_"
        return {prefix + k: bool(v) for k, v in self.fixed.items()}

    def prefixed_limits(self) -> dict[str, list]:
        prefix = f"s{self.idx}_"
        return {prefix + k: [lo, hi] for k, (lo, hi) in self.limits.items()}


@dataclass(frozen=True)
class SpectrumState:
    """Snapshot serializable del espectro de entrada.

    De momento conserva el formato histórico de sesión: ruta, nombre y cuentas
    embebidas opcionales. Los arrays calculados (folded/sigma/velocity/y_data)
    se reconstruyen al cargar para no duplicar estado derivado.
    """

    path: Path | None = None
    file_name: str | None = None
    counts: tuple[float, ...] | None = None
    import_hints: dict | None = None
    instrument: str | None = None
    # Espectro con eje de velocidad propio (sin cuentas por canal): velocidad,
    # intensidad medida, su σ (en la escala de la intensidad) y el tipo. Se
    # guardan para reabrir la sesión sin el fichero original sin doblarlos.
    velocity: tuple[float, ...] | None = None
    intensity: tuple[float, ...] | None = None
    sigma: tuple[float, ...] | None = None
    y_kind: str = "counts"

    @classmethod
    def from_file_state(cls, file: FileState) -> "SpectrumState":
        own_axis = (file.counts is None and file.velocity is not None
                    and file.folded is not None)
        def _tuple(a):
            return tuple(float(x) for x in np.asarray(a, dtype=float).ravel())
        sigma = None
        if own_axis and file.sigma is not None:
            sigma = _tuple(np.asarray(file.sigma, dtype=float) * float(file.norm_factor or 1.0))
        return cls(
            path=file.path,
            file_name=file.path.name if file.path else None,
            counts=_tuple(file.counts) if file.counts is not None else None,
            import_hints=dict(file.import_hints) if file.import_hints else None,
            instrument=file.instrument,
            velocity=_tuple(file.velocity) if own_axis else None,
            intensity=_tuple(file.folded) if own_axis else None,
            sigma=sigma,
            y_kind=str(file.y_kind or "counts"),
        )

    def to_session_fragment(self) -> dict[str, Any]:
        out = {
            "file_path": str(self.path) if self.path else None,
            "file_name": self.file_name,
            "counts": list(self.counts) if self.counts is not None else None,
        }
        if self.velocity is not None and self.intensity is not None:
            out["velocity"] = list(self.velocity)
            out["intensity"] = list(self.intensity)
            if self.sigma is not None:
                out["sigma"] = list(self.sigma)
            out["y_kind"] = self.y_kind
        if self.import_hints:
            out["import_hints"] = dict(self.import_hints)
        if self.instrument:
            out["instrument"] = self.instrument
        return out


@dataclass(frozen=True)
class CalibrationState:
    """Snapshot de la calibración activa de la GUI."""

    info: dict[str, Any] | None = None

    def to_session_fragment(self) -> dict[str, Any] | None:
        return dict(self.info) if isinstance(self.info, dict) else None


@dataclass(frozen=True)
class FitOptionsState:
    """Opciones globales de ajuste que no pertenecen a un componente."""

    line_profile: str = "Lorentziana"
    likelihood: str = "gauss"
    robust_loss: str = "linear"
    absorber_model: str = "thin"
    drive_form: str = "triangular"
    fold_mode: str = "fold"
    reverse_velocity: bool = False
    propagate_calib: bool = False
    global_opt: bool = False
    fit_velocity: bool = False
    fit_center: bool = False
    fit_sigma: bool = False
    multistart_n: int = 8
    channel_sub: int = 1
    wide_delta: bool = False
    auto_global: bool = True
    soft_bounds: bool = True
    fit_strategy: str = "local"
    max_step_frac: float = 0.0
    # Convenios de compatibilidad con NORMOS (ver core.constants.sextet_pattern
    # y core.physics.intensity_convention / relaxation_convention).
    sextet_pattern: str = "normos"
    intensity_convention: str = "depth"
    relax_convention: str = "blume"
    isotope: str = "Fe57"

    @classmethod
    def from_model_state(cls, state: dict[str, Any]) -> "FitOptionsState":
        return cls(
            line_profile=str(state.get("line_profile", "Lorentziana")),
            likelihood=str(state.get("likelihood", "gauss")),
            robust_loss=str(state.get("robust_loss", "linear")),
            absorber_model=str(state.get("absorber_model", "thin")),
            drive_form=str(state.get("drive_form", "triangular")),
            fold_mode=canonical_fold_mode(state.get("fold_mode")),
            reverse_velocity=bool(state.get("reverse_velocity", False)),
            propagate_calib=bool(state.get("propagate_calib", False)),
            global_opt=bool(state.get("global_opt", False)),
            fit_velocity=bool(state.get("fit_velocity", False)),
            fit_center=bool(state.get("fit_center", False)),
            fit_sigma=bool(state.get("fit_sigma", False)),
            multistart_n=max(0, min(int(_FI["multistart_n_max"].default),
                                    int(_value_or(state.get("multistart_n"), 8)))),
            channel_sub=max(1, min(8, int(_value_or(state.get("channel_sub"), 1)))),
            wide_delta=bool(state.get("wide_delta", False)),
            auto_global=bool(state.get("auto_global", True)),
            soft_bounds=bool(state.get("soft_bounds", True)),
            fit_strategy=("explore" if state.get("fit_strategy") == "explore" else "local"),
            max_step_frac=max(0.0, min(1.0, float(_value_or(state.get("max_step_frac"), 0.0)))),
            sextet_pattern=_session_sextet_pattern(state.get("sextet_pattern")),
            intensity_convention=_choice(state.get("intensity_convention"),
                                         INTENSITY_CONVENTION_CHOICES),
            relax_convention=_choice(state.get("relax_convention"), RELAX_CONVENTION_CHOICES),
            isotope=canonical_isotope(state.get("isotope")),
        )

    def apply_to_model_state(self, model_state) -> None:
        """Aplica estas opciones a un ``core.session.ModelState``."""
        model_state.line_profile = self.line_profile
        model_state.likelihood = self.likelihood
        model_state.robust_loss = self.robust_loss
        model_state.absorber_model = self.absorber_model
        model_state.drive_form = self.drive_form
        model_state.fold_mode = self.fold_mode
        model_state.reverse_velocity = bool(self.reverse_velocity)
        model_state.propagate_calib = bool(self.propagate_calib)
        model_state.global_opt = bool(self.global_opt)
        model_state.fit_velocity = bool(self.fit_velocity)
        model_state.fit_center = bool(self.fit_center)
        model_state.fit_sigma = bool(self.fit_sigma)
        model_state.multistart_n = self.multistart_n
        model_state.channel_sub = max(1, int(self.channel_sub))
        model_state.wide_delta = bool(self.wide_delta)
        model_state.auto_global = bool(self.auto_global)
        model_state.soft_bounds = bool(self.soft_bounds)
        model_state.fit_strategy = self.fit_strategy
        model_state.max_step_frac = float(self.max_step_frac)
        model_state.sextet_pattern = self.sextet_pattern
        model_state.intensity_convention = self.intensity_convention
        model_state.relax_convention = self.relax_convention
        model_state.isotope = self.isotope

    def to_model_state_fragment(self) -> dict[str, Any]:
        return {
            "line_profile": self.line_profile,
            "likelihood": self.likelihood,
            "robust_loss": self.robust_loss,
            "absorber_model": self.absorber_model,
            "drive_form": self.drive_form,
            "fold_mode": self.fold_mode,
            "reverse_velocity": bool(self.reverse_velocity),
            "propagate_calib": bool(self.propagate_calib),
            "global_opt": bool(self.global_opt),
            "fit_velocity": bool(self.fit_velocity),
            "fit_center": bool(self.fit_center),
            "fit_sigma": bool(self.fit_sigma),
            "multistart_n": self.multistart_n,
            "channel_sub": self.channel_sub,
            "wide_delta": bool(self.wide_delta),
            "auto_global": bool(self.auto_global),
            "soft_bounds": bool(self.soft_bounds),
            "fit_strategy": self.fit_strategy,
            "max_step_frac": float(self.max_step_frac),
            "sextet_pattern": self.sextet_pattern,
            "intensity_convention": self.intensity_convention,
            "relax_convention": self.relax_convention,
            **({"isotope": self.isotope} if self.isotope != "Fe57" else {}),
        }


@dataclass(frozen=True)
class DistributionViewState:
    """Snapshot del panel de distribución P(BHF) / P(ΔEQ)."""

    use_sharp: bool = False
    shape: str = "Histograma"
    reg_mode: str = "tikhonov"
    fixed_distribution_path: Path | None = None
    variable: str = "BHF"  # "BHF" / "ΔEQ" / "IS" / "BHF-ΔEQ" / "IS-ΔEQ" / "BHF-IS"
    delta:     float = _DSPEC["delta"].default
    quad:      float = _DSPEC["quad"].default
    fixed_bhf: float = _DSPEC["fixed_bhf"].default
    #: Opción avanzada: distribuir ΔEQ en sextetes con campo ``fixed_bhf``.
    #: Desmarcada (lo normal), el kernel de P(ΔEQ) son dobletes (B = 0).
    field_enabled: bool = False
    gamma:     float = _DSPEC["gamma"].default
    bmin:      float = _DSPEC["bmin"].default
    bmax:      float = _DSPEC["bmax"].default
    nbins:     int   = int(_DSPEC["nbins"].default)
    log_alpha: float = _DSPEC["log_alpha"].default
    # Correlación δ(H)/ΔEQ(H) (mm/s·T⁻¹) y nº de gaussianas del VBF (opt-in).
    delta_slope: float = 0.0
    quad_slope:  float = 0.0
    #: Razón de áreas de las líneas 2-5/3-4 del kernel magnético (NORMOS D23;
    #: 2 = polvo isótropo). Fija por defecto.
    d23: float = 2.0
    kernel_treatment: str = "1st_order"
    kernel_eta: float = 0.0
    source_bhf: float = 33.0
    source_theta: float = 0.0
    absorber_theta: float = 0.0
    vbf_n_components: int = 2
    # Límites de anchura σ de las gaussianas de VBF/Gaussiana, comunes a todas
    # (unidades del eje X; los *_y, del eje Y de las formas 2D). 0 = automático.
    vbf_sigma_min:   float = _DSPEC["vbf_sigma_min"].default
    vbf_sigma_max:   float = _DSPEC["vbf_sigma_max"].default
    vbf_sigma_min_y: float = _DSPEC["vbf_sigma_min_y"].default
    vbf_sigma_max_y: float = _DSPEC["vbf_sigma_max_y"].default
    # Binomial de vecinos (NORMOS DISTRI=3): concentración en %, nº de vecinos,
    # valor sin vecinos y cambio por vecino (unidades de la variable).
    binom_conc: float = 10.0
    binom_neighbors: int = 12
    binom_start: float = 33.0
    binom_step: float = -2.5
    # Czjzek: σ (mm/s) y ΔEQ₀ del entorno ordenado (forma extendida).
    czjzek_sigma: float = 0.3
    czjzek_delta0: float = 0.8
    # Malla del eje Y de la distribución 2D (antes no se persistían).
    qmin:        float = _DSPEC["qmin"].default
    qmax:        float = _DSPEC["qmax"].default
    qbins:       int   = int(_DSPEC["qbins"].default)
    log_alpha_q: float = _DSPEC["log_alpha_q"].default
    #: Bloques de distribución adicionales (Histograma/Gaussiana/VBF 1D): dicts
    #: con delta, gamma, pmin, pmax, nbins, n_components, fix_delta, fix_gamma.
    blocks: list = field(default_factory=list)
    #: Barrido del δ de arranque antes de refinar (si δ es libre).
    delta_scan: bool = True
    fixed: dict[str, bool] = field(default_factory=dict)

    @property
    def alpha(self) -> float:
        return 10.0 ** float(self.log_alpha)

    @property
    def kernel_bhf(self) -> float:
        """Campo de las columnas del kernel cuando BHF no es la variable distribuida.

        P(IS) usa siempre B = 0 (como NORMOS-DIST METHOD=8); P(ΔEQ) y
        P(IS, ΔEQ) también, salvo la opción avanzada ``field_enabled``.
        """
        if self.field_enabled and self.variable in ("ΔEQ", "IS-ΔEQ"):
            return float(self.fixed_bhf)
        return 0.0

    def is_fixed(self, name: str) -> bool:
        return bool(self.fixed.get(name, False))

    @classmethod
    def from_model_state(cls, state: dict[str, Any]) -> "DistributionViewState":
        fixed_path = state.get("fixed_distribution_path")
        d = cls()  # defaults por si la sesión es antigua y no trae estos campos

        def _num(key: str, default: float) -> float:
            try:
                return float(state.get(key, default))
            except (TypeError, ValueError):
                return default

        return cls(
            use_sharp=bool(state.get("dist_use_sharp", False)),
            shape=str(state.get("dist_shape", "Histograma")),
            reg_mode=str(state.get("dist_reg_mode", "tikhonov")),
            fixed_distribution_path=Path(fixed_path) if fixed_path else None,
            variable=str(state.get("dist_variable", "BHF")),
            delta=_num("dist_delta", d.delta),
            quad=_num("dist_quad", d.quad),
            fixed_bhf=_num("dist_fixed_bhf", d.fixed_bhf),
            field_enabled=cls.field_enabled_from_state(state),
            gamma=_num("dist_gamma", d.gamma),
            bmin=_num("dist_bmin", d.bmin),
            bmax=_num("dist_bmax", d.bmax),
            nbins=int(_num("dist_nbins", d.nbins)),
            log_alpha=_num("dist_log_alpha", d.log_alpha),
            delta_slope=_num("dist_delta_slope", d.delta_slope),
            quad_slope=_num("dist_quad_slope", d.quad_slope),
            d23=_num("dist_d23", d.d23),
            kernel_treatment=str(state.get("dist_kernel_treatment",
                                           d.kernel_treatment)),
            kernel_eta=_num("dist_kernel_eta", d.kernel_eta),
            source_bhf=_num("dist_source_bhf", d.source_bhf),
            source_theta=_num("dist_source_theta", d.source_theta),
            absorber_theta=_num("dist_absorber_theta", d.absorber_theta),
            vbf_n_components=int(_num("dist_vbf_n_components", d.vbf_n_components)),
            vbf_sigma_min=_num("dist_vbf_sigma_min", d.vbf_sigma_min),
            vbf_sigma_max=_num("dist_vbf_sigma_max", d.vbf_sigma_max),
            vbf_sigma_min_y=_num("dist_vbf_sigma_min_y", d.vbf_sigma_min_y),
            vbf_sigma_max_y=_num("dist_vbf_sigma_max_y", d.vbf_sigma_max_y),
            binom_conc=_num("dist_binom_conc", d.binom_conc),
            binom_neighbors=int(_num("dist_binom_neighbors", d.binom_neighbors)),
            binom_start=_num("dist_binom_start", d.binom_start),
            binom_step=_num("dist_binom_step", d.binom_step),
            czjzek_sigma=_num("dist_czjzek_sigma", d.czjzek_sigma),
            czjzek_delta0=_num("dist_czjzek_delta0", d.czjzek_delta0),
            qmin=_num("dist_qmin", d.qmin),
            qmax=_num("dist_qmax", d.qmax),
            qbins=int(_num("dist_qbins", d.qbins)),
            log_alpha_q=_num("dist_log_alpha_q", d.log_alpha_q),
            blocks=[dict(b) for b in (state.get("dist_blocks") or []) if isinstance(b, dict)],
            delta_scan=bool(state.get("dist_delta_scan", True)),
            # D23 no existía: en sesiones antiguas queda fija (como era).
            fixed={"d23": True, **dict(state.get("dist_fixed") or {})},
        )

    @staticmethod
    def field_enabled_from_state(state: dict[str, Any]) -> bool:
        """``dist_field_enabled`` de la sesión, con la regla de las antiguas.

        Antes de esta opción P(ΔEQ) usaba siempre sextetes al «BHF fijo»
        guardado: si la sesión no trae la clave, se activa cuando ese campo era
        > 0 para reproducir el ajuste tal y como se hizo.
        """
        if "dist_field_enabled" in state:
            return bool(state["dist_field_enabled"])
        try:
            bhf = float(state.get("dist_fixed_bhf", 0.0))
        except (TypeError, ValueError):
            bhf = 0.0
        return state.get("dist_variable") in ("ΔEQ", "IS-ΔEQ") and bhf > 0.0

    def to_model_state_fragment(self) -> dict[str, Any]:
        return {
            "dist_use_sharp": bool(self.use_sharp),
            "dist_shape": self.shape,
            "dist_reg_mode": self.reg_mode,
            "fixed_distribution_path": (
                str(self.fixed_distribution_path)
                if self.fixed_distribution_path is not None else None
            ),
            "dist_variable": self.variable,
            # Ajustes numéricos del panel (antes no se persistían: al recargar
            # volvían a sus valores por defecto).
            "dist_delta": float(self.delta),
            "dist_quad": float(self.quad),
            "dist_fixed_bhf": float(self.fixed_bhf),
            "dist_field_enabled": bool(self.field_enabled),
            "dist_gamma": float(self.gamma),
            "dist_bmin": float(self.bmin),
            "dist_bmax": float(self.bmax),
            "dist_nbins": int(self.nbins),
            "dist_log_alpha": float(self.log_alpha),
            "dist_delta_slope": float(self.delta_slope),
            "dist_quad_slope": float(self.quad_slope),
            "dist_d23": float(self.d23),
            "dist_kernel_treatment": str(self.kernel_treatment),
            "dist_kernel_eta": float(self.kernel_eta),
            "dist_source_bhf": float(self.source_bhf),
            "dist_source_theta": float(self.source_theta),
            "dist_absorber_theta": float(self.absorber_theta),
            "dist_vbf_n_components": int(self.vbf_n_components),
            "dist_vbf_sigma_min": float(self.vbf_sigma_min),
            "dist_vbf_sigma_max": float(self.vbf_sigma_max),
            "dist_vbf_sigma_min_y": float(self.vbf_sigma_min_y),
            "dist_vbf_sigma_max_y": float(self.vbf_sigma_max_y),
            "dist_binom_conc": float(self.binom_conc),
            "dist_binom_neighbors": int(self.binom_neighbors),
            "dist_binom_start": float(self.binom_start),
            "dist_binom_step": float(self.binom_step),
            "dist_czjzek_sigma": float(self.czjzek_sigma),
            "dist_czjzek_delta0": float(self.czjzek_delta0),
            "dist_qmin": float(self.qmin),
            "dist_qmax": float(self.qmax),
            "dist_qbins": int(self.qbins),
            "dist_log_alpha_q": float(self.log_alpha_q),
            "dist_blocks": [dict(b) for b in self.blocks],
            "dist_delta_scan": bool(self.delta_scan),
            "dist_fixed": dict(self.fixed),
        }


@dataclass(frozen=True)
class PlotViewState:
    """Opciones de visualización que forman parte de la sesión."""

    show_residual: bool = True
    show_legend: bool = True
    show_component_fill: bool = True

    @classmethod
    def from_model_state(cls, state: dict[str, Any]) -> "PlotViewState":
        return cls(
            show_residual=bool(state.get("show_residual", True)),
            show_legend=bool(state.get("show_legend", True)),
            show_component_fill=bool(state.get("show_component_fill", True)),
        )

    def to_model_state_fragment(self) -> dict[str, Any]:
        return {
            "show_residual": bool(self.show_residual),
            "show_legend": bool(self.show_legend),
            "show_component_fill": bool(self.show_component_fill),
        }


@dataclass(frozen=True)
class UiActionState:
    """Snapshot runtime de acciones/controles globales de la ventana."""

    n_components: int = 1
    plot: PlotViewState = field(default_factory=PlotViewState)

    @property
    def show_residual(self) -> bool:
        return self.plot.show_residual

    @property
    def show_legend(self) -> bool:
        return self.plot.show_legend

    @property
    def show_component_fill(self) -> bool:
        return self.plot.show_component_fill

    def to_model_state_fragment(self) -> dict[str, Any]:
        return {
            "n_components": int(self.n_components),
            **self.plot.to_model_state_fragment(),
        }


@dataclass(frozen=True)
class UiPreferencesState:
    """Preferencias de interfaz persistidas en ``settings.json``.

    No son estado científico de la sesión: tema, estilo de plot, recientes,
    layout y preferencias visuales globales.
    """

    plot_style: str = "modern"
    color_theme: str = "blue"
    show_residual: bool = True
    recent_files: tuple[str, ...] = ()
    layout_preset: str = "Estándar"
    custom_layouts: dict[str, dict[str, Any]] = field(default_factory=dict)
    ui_language: str | None = None
    qt_style: str | None = None
    custom_shortcuts: dict[str, str] = field(default_factory=dict)
    multistart_n: int = 8
    channel_sub: int = 1
    wide_delta: bool = False
    auto_global: bool = True
    # Modo compacto: los ParamControl pierden el slider y ocupan una fila en
    # vez de dos, para que quepan varios componentes a la vez.
    compact_params: bool = False
    # δ de los paneles de componente respecto al α-Fe de la calibración.
    delta_vs_alpha: bool = False
    ask_instrument_on_open: bool = True
    # Profundidad de los paneles de componente vista como área absoluta.
    depth_as_area: bool = False
    # Casillas mín/máx de las cotas de ajuste por componente.
    show_fit_limits: bool = False
    # Modo guiado (panel lateral con los pasos del ajuste).
    guided_mode: bool = False
    # Barra de herramientas bajo los menús (Vista › Barra de herramientas).
    show_toolbar: bool = True
    # Convenios NORMOS: preferencia por defecto para análisis nuevos (la
    # sesión guarda los suyos).
    sextet_pattern: str = "normos"
    intensity_convention: str = "depth"
    relax_convention: str = "blume"

    @classmethod
    def from_settings_dict(cls, data: dict[str, Any]) -> "UiPreferencesState":
        recent = data.get("recent_files")
        custom = data.get("custom_layouts")
        cs = data.get("custom_shortcuts")
        return cls(
            plot_style=str(data.get("plot_style", "modern")),
            color_theme=str(data.get("color_theme", "blue")),
            show_residual=bool(data.get("show_residual", True)),
            recent_files=tuple(str(p) for p in recent) if isinstance(recent, list) else (),
            layout_preset=str(data.get("layout_preset", "Estándar") or "Estándar"),
            custom_layouts={
                str(k): dict(v) for k, v in (custom or {}).items()
                if isinstance(v, dict)
            } if isinstance(custom, dict) else {},
            ui_language=(str(data.get("ui_language")) if data.get("ui_language") else None),
            qt_style=(str(data.get("qt_style")) if data.get("qt_style") else None),
            custom_shortcuts={
                str(k): str(v) for k, v in cs.items() if isinstance(v, str)
            } if isinstance(cs, dict) else {},
            multistart_n=int(_value_or(data.get("multistart_n"), 8)),
            channel_sub=max(1, min(8, int(_value_or(data.get("channel_sub"), 1)))),
            wide_delta=bool(data.get("wide_delta", False)),
            auto_global=bool(data.get("auto_global", True)),
            compact_params=bool(data.get("compact_params", False)),
            delta_vs_alpha=bool(data.get("delta_vs_alpha", False)),
            ask_instrument_on_open=bool(data.get("ask_instrument_on_open", True)),
            depth_as_area=bool(data.get("depth_as_area", False)),
            show_fit_limits=bool(data.get("show_fit_limits", False)),
            guided_mode=bool(data.get("guided_mode", False)),
            show_toolbar=bool(data.get("show_toolbar", True)),
            sextet_pattern=(
                _choice(data.get("sextet_pattern"), SEXTET_PATTERN_CHOICES)
                if int(_value_or(data.get("conventions_version"), 1)) >= CONVENTIONS_VERSION
                else SEXTET_PATTERN_CHOICES[0]),
            intensity_convention=_choice(data.get("intensity_convention"),
                                         INTENSITY_CONVENTION_CHOICES),
            relax_convention=_choice(data.get("relax_convention"), RELAX_CONVENTION_CHOICES),
        )

    def to_settings_dict(self, *, base: dict[str, Any] | None = None) -> dict[str, Any]:
        out = dict(base or {})
        out.update({
            "plot_style": self.plot_style,
            "color_theme": self.color_theme,
            "show_residual": bool(self.show_residual),
            "recent_files": list(self.recent_files),
            "layout_preset": self.layout_preset,
            "custom_layouts": dict(self.custom_layouts),
            "multistart_n": self.multistart_n,
            "channel_sub": self.channel_sub,
            "wide_delta": bool(self.wide_delta),
            "auto_global": bool(self.auto_global),
            "compact_params": bool(self.compact_params),
            "delta_vs_alpha": bool(self.delta_vs_alpha),
            "ask_instrument_on_open": bool(self.ask_instrument_on_open),
            "depth_as_area": bool(self.depth_as_area),
            "show_fit_limits": bool(self.show_fit_limits),
            "guided_mode": bool(self.guided_mode),
            "show_toolbar": bool(self.show_toolbar),
            "sextet_pattern": self.sextet_pattern,
            "intensity_convention": self.intensity_convention,
            "relax_convention": self.relax_convention,
            "conventions_version": CONVENTIONS_VERSION,
        })
        if self.ui_language:
            out["ui_language"] = self.ui_language
        if self.qt_style:
            out["qt_style"] = self.qt_style
        if self.custom_shortcuts:
            out["custom_shortcuts"] = dict(self.custom_shortcuts)
        return out


@dataclass(frozen=True)
class ProjectState:
    """Snapshot serializable de alto nivel de una sesión GUI.

    Es una envoltura formal alrededor del payload histórico. La intención es que
    nuevas piezas de la GUI construyan/consuman ``ProjectState`` en vez de leer
    directamente todos los widgets. El método ``to_session_payload`` mantiene la
    compatibilidad exacta con los JSON existentes.
    """

    spectrum: SpectrumState = field(default_factory=SpectrumState)
    calibration: CalibrationState = field(default_factory=CalibrationState)
    model_state: dict[str, Any] = field(default_factory=dict)
    fit_options: FitOptionsState = field(default_factory=FitOptionsState)
    distribution: DistributionViewState = field(default_factory=DistributionViewState)
    plot: PlotViewState = field(default_factory=PlotViewState)
    version: int = 1
    program: str = "mossbauer_qt.py"

    def to_session_payload(self) -> dict[str, Any]:
        model_state = dict(self.model_state)
        model_state.update(self.fit_options.to_model_state_fragment())
        model_state.update(self.distribution.to_model_state_fragment())
        model_state.update(self.plot.to_model_state_fragment())
        payload = {
            "version": int(self.version),
            "program": self.program,
            **self.spectrum.to_session_fragment(),
            "calibration": self.calibration.to_session_fragment(),
            "model_state": model_state,
        }
        return payload

    @classmethod
    def from_session_payload(cls, payload: dict[str, Any]) -> "ProjectState":
        file_path = payload.get("file_path")
        counts = payload.get("counts")
        # Eje propio: la GUI guarda «intensity»; el CLI (core.session), las
        # intensidades en «counts» junto a «velocity».
        velocity = payload.get("velocity")
        intensity = payload.get("intensity")
        if (velocity is not None and intensity is None and counts is not None
                and len(counts) == len(velocity)):
            intensity, counts = counts, None
        own_axis = (velocity is not None and intensity is not None
                    and len(velocity) == len(intensity))
        sigma = payload.get("sigma") if own_axis else None
        if sigma is not None and len(sigma) != len(velocity):
            sigma = None
        return cls(
            version=int(payload.get("version", 1)),
            program=str(payload.get("program", "mossbauer_qt.py")),
            spectrum=SpectrumState(
                path=Path(file_path) if file_path else None,
                file_name=payload.get("file_name"),
                counts=tuple(float(x) for x in counts) if counts is not None else None,
                import_hints=(dict(payload["import_hints"])
                              if isinstance(payload.get("import_hints"), dict) else None),
                instrument=payload.get("instrument") or None,
                velocity=tuple(float(x) for x in velocity) if own_axis else None,
                intensity=tuple(float(x) for x in intensity) if own_axis else None,
                sigma=tuple(float(x) for x in sigma) if sigma is not None else None,
                y_kind=str(payload.get("y_kind") or "counts"),
            ),
            calibration=CalibrationState(
                payload.get("calibration") if isinstance(payload.get("calibration"), dict) else None
            ),
            model_state=dict(payload.get("model_state") or {}),
            fit_options=FitOptionsState.from_model_state(
                dict(payload.get("model_state") or {})
            ),
            distribution=DistributionViewState.from_model_state(
                dict(payload.get("model_state") or {})
            ),
            plot=PlotViewState.from_model_state(dict(payload.get("model_state") or {})),
        )
