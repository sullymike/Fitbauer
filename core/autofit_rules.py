"""Reglas del autoajuste: tipos de componente permitidos y regiones físicas.

*Autoajustar desde mínimos* y *Autoajustar el residuo* proponen singletes,
dobletes y sextetes y eligen por BIC (:mod:`core.component_detection`). Estas
reglas, opcionales, limitan lo que pueden proponer:

- **Tipos permitidos** (casillas): una propuesta con un tipo no permitido no se
  evalúa. Además, dobletes simétricos y sextetes con las tres anchuras iguales
  si se pide (la propuesta aplicada al panel deja entonces fijos Γ₂ e I₂/I₁, o
  Γ₂ y Γ₃).
- **Regiones físicas** (δ, ΔE_Q, B por estado de oxidación, editables): una
  componente ajustada que no cae en ninguna región de su tipo se **avisa y
  penaliza** (modo ``warn``: suma :data:`REGION_PENALTY` al BIC de la propuesta)
  o se **descarta** (modo ``strict``). Nada bloquea el ajuste manual.

Por defecto (:func:`AutofitRules.default`) todo está permitido y las regiones
están apagadas: el autoajuste se comporta exactamente como antes.

Las regiones van por isótopo; solo el ⁵⁷Fe trae valores por defecto. Son
orientativas, a temperatura ambiente y con δ respecto al α-Fe, tomadas de las
recopilaciones habituales (Greenwood y Gibb, *Mössbauer Spectroscopy*, 1971;
Gütlich, Bill y Trautwein, *Mössbauer Spectroscopy and Transition Metal
Chemistry*, 2011; Dyar et al., *Annu. Rev. Earth Planet. Sci.* 34, 2006), y
anchas a propósito: sirven para descartar lo imposible, no para identificar
fases. Quien las use debe revisarlas y ajustarlas a su sistema. El δ medido a
otra temperatura se compara corregido por el Doppler de segundo orden
(:func:`core.phase_id.temperature_shift`).
"""

from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field

#: Tipos que propone la detección (los demás no salen del autoajuste).
DETECTION_KINDS = ("Singlete", "Doblete", "Sextete")
REGION_MODES = ("off", "warn", "strict")
#: Lo que se suma al BIC de una propuesta por cada componente fuera de región
#: (modo ``warn``): más que el umbral de evidencia fuerte (ΔBIC = 6), así que
#: una propuesta física gana salvo que la otra sea claramente mejor.
REGION_PENALTY = 10.0
#: Temperatura de las regiones por defecto (K).
REGION_T_REF = 293.0


@dataclass
class Region:
    """Una región física: tipos a los que se aplica y rangos (None = sin límite).

    ``quad`` es ΔE_Q de un doblete o el desplazamiento cuadrupolar 2ε de un
    sextete (el ΔEQ del panel en el convenio del programa); ``bhf`` solo se
    mira en sextetes. δ respecto al α-Fe a :data:`REGION_T_REF`.
    """
    key: str
    label: str
    kinds: tuple[str, ...]
    delta: tuple[float, float]
    quad: tuple[float, float] | None = None
    bhf: tuple[float, float] | None = None

    def display_label(self) -> str:
        """La etiqueta traducida si es una región por defecto sin renombrar."""
        from mossbauer_i18n import tr
        default = next((r for regs in DEFAULT_REGIONS.values() for r in regs
                        if r.key == self.key), None)
        if default is not None and default.label == self.label:
            return tr(f"autofit_rules.region_{self.key}", default=self.label)
        return self.label

    def contains(self, kind: str, delta: float, quad: float | None,
                 bhf: float | None) -> bool:
        if kind not in self.kinds:
            return False
        if not self.delta[0] <= delta <= self.delta[1]:
            return False
        if self.quad is not None and quad is not None and kind != "Singlete":
            if not self.quad[0] <= abs(quad) <= self.quad[1]:
                return False
        if self.bhf is not None and bhf is not None and kind == "Sextete":
            if not self.bhf[0] <= bhf <= self.bhf[1]:
                return False
        return True

    def to_dict(self) -> dict:
        d = asdict(self)
        d["kinds"] = list(self.kinds)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Region":
        def pair(x):
            return None if x is None else (float(x[0]), float(x[1]))
        return cls(key=str(d["key"]), label=str(d.get("label", d["key"])),
                   kinds=tuple(k for k in d.get("kinds", ()) if k in DETECTION_KINDS),
                   delta=pair(d["delta"]), quad=pair(d.get("quad")), bhf=pair(d.get("bhf")))


#: Regiones por defecto del ⁵⁷Fe (δ vs α-Fe, mm/s; |ΔE_Q| mm/s; B en T).
FE57_REGIONS: tuple[Region, ...] = (
    # Techo de Fe³⁺ en 0.65 (no 0.60): sin él, un doblete con δ ≈ 0.62–0.69
    # (mezclas, Fe³⁺ a baja T sin corregir) no caía en ninguna región.
    Region("fe3_hs", "Fe³⁺ alto espín", DETECTION_KINDS, (0.10, 0.65), (0.0, 2.0), (0.0, 56.0)),
    # B de Fe²⁺: suele ser < 35 T (FeF₂ ≈ 34 T a 4 K); 40 deja margen.
    Region("fe2_hs", "Fe²⁺ alto espín", DETECTION_KINDS, (0.70, 1.50), (0.0, 3.8), (0.0, 40.0)),
    Region("fe25", "Fe²·⁵⁺ (valencia mixta)", DETECTION_KINDS, (0.45, 0.85), (0.0, 1.5), (38.0, 50.0)),
    # Hasta −0.30: el nitroprusiato sódico (referencia habitual) da δ ≈ −0.26.
    Region("fe_ls", "Fe²⁺/Fe³⁺ bajo espín", ("Singlete", "Doblete"), (-0.30, 0.55), (0.0, 3.0)),
    # Fe-Co ricas en Co o a baja T pasan algo de 37 T.
    Region("fe0", "Fe metálico y aleaciones", DETECTION_KINDS, (-0.25, 0.40), (0.0, 0.6), (0.0, 39.0)),
    # Con sextete: SrFeO₃ / CaFeO₃ ordenan (≈ 30–33 T a 4 K) con δ < 0.10.
    Region("fe_high", "Fe⁴⁺ – Fe⁶⁺", DETECTION_KINDS, (-0.95, 0.10), (0.0, 1.5), (0.0, 35.0)),
)

DEFAULT_REGIONS: dict[str, tuple[Region, ...]] = {"Fe57": FE57_REGIONS}


@dataclass
class AutofitRules:
    """Reglas que respeta el autoajuste (ver el docstring del módulo)."""
    allowed_kinds: tuple[str, ...] = DETECTION_KINDS
    symmetric_doublets: bool = False
    equal_sextet_widths: bool = False
    region_mode: str = "off"
    #: Regiones por isótopo; un isótopo sin entrada usa las de por defecto.
    regions: dict[str, list[Region]] = field(default_factory=dict)

    @classmethod
    def default(cls) -> "AutofitRules":
        return cls()

    @property
    def is_default(self) -> bool:
        """Sin ninguna regla: el autoajuste de siempre."""
        return (set(self.allowed_kinds) == set(DETECTION_KINDS)
                and not self.symmetric_doublets and not self.equal_sextet_widths
                and self.region_mode == "off")

    def allows(self, kind: str) -> bool:
        return kind in self.allowed_kinds

    def regions_for(self, isotope: str = "Fe57") -> list[Region]:
        if isotope in self.regions:
            return list(self.regions[isotope])
        return list(DEFAULT_REGIONS.get(isotope, ()))

    def to_dict(self) -> dict:
        return {"allowed_kinds": list(self.allowed_kinds),
                "symmetric_doublets": self.symmetric_doublets,
                "equal_sextet_widths": self.equal_sextet_widths,
                "region_mode": self.region_mode,
                "regions": {iso: [r.to_dict() for r in regs]
                            for iso, regs in self.regions.items()}}

    @classmethod
    def from_dict(cls, d: dict | None) -> "AutofitRules":
        if not isinstance(d, dict):
            return cls.default()
        kinds = tuple(k for k in d.get("allowed_kinds", DETECTION_KINDS)
                      if k in DETECTION_KINDS) or DETECTION_KINDS
        mode = d.get("region_mode", "off")
        regions = {}
        for iso, regs in (d.get("regions") or {}).items():
            try:
                regions[str(iso)] = [Region.from_dict(r) for r in regs]
            except (KeyError, TypeError, ValueError, IndexError):
                continue
        return cls(allowed_kinds=kinds,
                   symmetric_doublets=bool(d.get("symmetric_doublets", False)),
                   equal_sextet_widths=bool(d.get("equal_sextet_widths", False)),
                   region_mode=mode if mode in REGION_MODES else "off",
                   regions=regions)

    def copy(self) -> "AutofitRules":
        return copy.deepcopy(self)


@dataclass
class RegionCheck:
    """Dónde cae una componente: las regiones que la admiten (vacío = ninguna)."""
    idx: int
    kind: str
    delta_alpha_fe: float
    quad: float | None
    bhf: float | None
    regions: list[str]

    @property
    def inside(self) -> bool:
        return bool(self.regions)


def check_components(components, values: dict, rules: AutofitRules, *,
                     isotope: str = "Fe57", delta_offset: float = 0.0,
                     temperature: float | None = None) -> list[RegionCheck]:
    """Comprueba cada componente ``(idx, tipo, …)`` con los valores ``sN_*``.

    ``delta_offset`` es el δ del α-Fe en la escala del panel (δ(α-Fe) de la
    calibración): δ vs α-Fe = δ del panel − ``delta_offset``. Con
    ``temperature`` (K), el δ se lleva a :data:`REGION_T_REF` restando el
    Doppler de segundo orden. Un isótopo sin regiones no comprueba nada.
    """
    regs = rules.regions_for(isotope)
    if not regs:
        return []
    shift = 0.0
    if temperature is not None:
        from core.phase_id import temperature_shift
        shift = temperature_shift(REGION_T_REF, float(temperature))
    out: list[RegionCheck] = []
    for comp in components:
        idx, kind = int(comp[0]), str(comp[1])
        p = f"s{idx}_"
        if p + "delta" not in values:
            continue
        delta = float(values[p + "delta"]) - delta_offset - shift
        quad = values.get(p + "quad")
        quad = None if quad is None or kind == "Singlete" else float(quad)
        bhf = float(values[p + "bhf"]) if kind == "Sextete" and p + "bhf" in values else None
        names = [r.display_label() for r in regs if r.contains(kind, delta, quad, bhf)]
        out.append(RegionCheck(idx, kind, delta, quad, bhf, names))
    return out


#: Clave en ``settings.json``.
SETTINGS_KEY = "autofit_rules"


def load_rules() -> AutofitRules:
    from core import data_io
    return AutofitRules.from_dict(data_io.load_settings().get(SETTINGS_KEY))


def save_rules(rules: AutofitRules) -> None:
    from core import data_io
    data_io.update_settings(**{SETTINGS_KEY: rules.to_dict()})
