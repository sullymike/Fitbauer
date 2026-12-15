"""Isótopos Mössbauer: datos nucleares en un solo sitio.

Ver ``docs/otros_isotopos.md``. Están registrados el ⁵⁷Fe y el ¹¹⁹Sn, los
dos con transición 1/2 → 3/2; el isótopo ACTIVO (``core.constants.isotope``)
fija el patrón del sextete, la energía del γ y la masa para todo el núcleo.
Los isótopos con espines mayores (¹⁵¹Eu, ¹²¹Sb) requieren un Hamiltoniano
general.

Datos nucleares: ENSDF (evaluación de 2008 para A = 119, de 1998 para A = 57),
leídos de la base LiveChart del OIEA (nds.iaea.org/relnsd) el 2026-12-15;
masas atómicas de la misma base.

No importa nada del resto de Fitbauer (``core.constants`` depende de este
módulo, no al revés).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

#: Carga elemental (J/eV), CODATA exacta.
ELEMENTARY_CHARGE = 1.602176634e-19
#: ħ en eV·s y c en mm/s (CODATA exactas o recomendadas).
HBAR_EV_S = 6.582119569e-16
C_MM_S = 299_792_458_000.0


def natural_width_mm_s(e_gamma_ev: float, half_life_s: float) -> float:
    """Anchura natural FWHM (mm/s) de la línea: Γ = ħ·ln2/T½, en velocidad c·Γ/Eγ."""
    import math
    return C_MM_S * HBAR_EV_S * math.log(2.0) / float(half_life_s) / float(e_gamma_ev)


@dataclass(frozen=True)
class Isotope:
    """Datos nucleares de un isótopo Mössbauer.

    Momentos en magnetones nucleares; ``spin_*`` como fracción (0.5, 1.5…).
    ``natural_width`` es la anchura natural FWHM de la línea, en mm/s.
    ``calibration_field_t`` es el campo del absorbente de referencia con el que
    se calibra la velocidad (α-Fe a 33.0 T para el ⁵⁷Fe) y
    ``delta_reference`` la referencia del desplazamiento isomérico.
    """

    key: str
    label: str
    e_gamma_ev: float
    spin_ground: float
    spin_excited: float
    mu_ground: float
    mu_excited: float
    natural_width: float
    calibration_field_t: float
    delta_reference: str
    multipolarity: str = "M1"
    #: Masa atómica (u): Doppler de 2.º orden.
    mass_u: float = 0.0
    #: Semivida del nivel excitado (s) y su momento cuadrupolar (barn).
    half_life_s: float = 0.0
    quadrupole_excited_b: float = 0.0

    @property
    def e_gamma_j(self) -> float:
        """Energía del γ (J)."""
        return self.e_gamma_ev * ELEMENTARY_CHARGE

    @property
    def g_ground(self) -> float:
        """Factor g del fundamental, μ/I."""
        return self.mu_ground / self.spin_ground

    @property
    def g_excited(self) -> float:
        """Factor g del excitado, μ/I."""
        return self.mu_excited / self.spin_excited

    @property
    def mu_ratio(self) -> float:
        """Razón de momentos dipolares μ_e/μ_g."""
        return self.mu_excited / self.mu_ground

    @property
    def g_ratio(self) -> float:
        """Razón de factores g, g_e/g_g (la «gfr» de NORMOS; −0.571 en ⁵⁷Fe)."""
        return self.g_excited / self.g_ground

    @property
    def spin_structure(self) -> tuple[float, float]:
        """(I_fundamental, I_excitado)."""
        return (self.spin_ground, self.spin_excited)

    def sextet_pattern(self, bhf_t: float) -> np.ndarray:
        """Seis líneas Zeeman de primer orden (mm/s) a ``bhf_t``, por velocidad creciente.

        Con sus propios datos nucleares. El ⁵⁷Fe NO usa esto en el núcleo: su
        patrón es el convenio de calibración (``core.constants.SEXTET_PATTERNS``).
        """
        if self.spin_structure != (0.5, 1.5):
            raise NotImplementedError(f"{self.label}: solo transiciones 1/2 → 3/2")
        al = zeeman_lines_half_to_three_halves(
            e_gamma_kev=self.e_gamma_ev / 1e3, mu_ground=self.mu_ground,
            g_ratio=self.g_ratio, bhf_t=bhf_t)
        return np.sort(al)


def zeeman_lines_half_to_three_halves(
    *, e_gamma_kev: float, mu_ground: float, g_ratio: float, bhf_t: float,
    mu_n_kev_t: float = 3.152452e-11, c_mm_s: float = 2.99792458e11,
) -> np.ndarray:
    """Seis líneas Zeeman de primer orden (mm/s) de una transición 1/2 → 3/2.

    Desdoblamiento con el momento del fundamental (``mu_ground``, en μN) y la
    razón de factores g (``g_ratio`` = g_e/g_g), líneas 1..6 por velocidad
    creciente (para g_e/g_g < 0, como el ⁵⁷Fe y el ¹¹⁹Sn):

        BF  = μN·c/Eγ                   (mm/s por magnetón nuclear y Tesla)
        g₁₂ = μ_g,  g₃₂ = g₁₂·(g_e/g_g)·I_e/I_g = μ_e
        AL  = (±g₃₂ ∓ g₁₂)·BF, (±g₃₂/3 ∓ g₁₂)·BF

    ``mu_n_kev_t`` y ``c_mm_s`` por defecto son los de NORMOS-SITE: el patrón
    ``"normos"`` del ⁵⁷Fe sale de aquí con sus constantes.
    """
    sex, sg = 1.5, 0.5       # espines excitado y fundamental
    bf = mu_n_kev_t * c_mm_s / e_gamma_kev
    g12 = mu_ground
    g32 = g12 * g_ratio * sex / sg
    al = np.array([
        (g32 - g12), (g32 / 3.0 - g12), (-g32 / 3.0 - g12),
        (g32 / 3.0 + g12), (-g32 / 3.0 + g12), (-g32 + g12),
    ]) * bf
    return al * bhf_t


#: ⁵⁷Fe: transición M1 de 14.4125 keV entre el fundamental I = 1/2 y el
#: excitado I = 3/2. Momentos de referencia (documentación); la calibración NO
#: sale de ellos, sino del patrón de velocidad de α-Fe a 33.0 T
#: (``core.constants.SEXTET_PATTERNS``). Anchura natural 0.097 mm/s.
FE57 = Isotope(
    key="Fe57",
    label="⁵⁷Fe",
    e_gamma_ev=14.4125e3,
    spin_ground=0.5,
    spin_excited=1.5,
    mu_ground=0.09044,
    mu_excited=-0.1549,
    natural_width=0.097,
    calibration_field_t=33.0,
    delta_reference="α-Fe",
    mass_u=56.935392,
    half_life_s=98.3e-9,
    quadrupole_excited_b=0.16,
)

#: ¹¹⁹Sn: transición M1 de 23.871 keV, fundamental I = 1/2 (μ = −1.0459 μN) y
#: excitado I = 3/2 (μ = +0.633 μN, Q = −0.132 b, T½ = 18.03 ns). Con μ_g < 0
#: el orden de los subniveles se invierte respecto al Fe, pero el sextete,
#: ordenado por velocidad, conserva intensidades 3:2:1:1:2:3 y el signo del
#: cuadrupolo de cada línea: el núcleo lo trata con el mismo código.
#: δ respecto al SnO₂ (decisión del autor, 2026-12-15), que da el CERO con
#: mucha precisión pero no la ESCALA: su doblete (~0.5 mm/s) no está resuelto y
#: se conoce a un ~10 %, así que la Vmax viene de otra parte (a mano). La
#: calibración de velocidad NO puede ser la del α-Fe (otra fuente: hay que
#: calibrar con ella montada); ``calibration_field_t`` es solo la escala del
#: patrón interno, igual que en el Fe.
SN119 = Isotope(
    key="Sn119",
    label="¹¹⁹Sn",
    e_gamma_ev=23.871e3,
    spin_ground=0.5,
    spin_excited=1.5,
    mu_ground=-1.0459,
    mu_excited=0.633,
    natural_width=round(natural_width_mm_s(23.871e3, 18.03e-9), 4),
    calibration_field_t=33.0,
    delta_reference="SnO₂",
    mass_u=118.903311,
    half_life_s=18.03e-9,
    quadrupole_excited_b=-0.132,
)

#: Constantes con las que NORMOS-SITE calcula el patrón del ⁵⁷Fe (no son las
#: de ``FE57``: el objetivo del patrón ``"normos"`` es coincidir con SITE).
FE57_NORMOS_SITE = {"e_gamma_kev": 14.4, "mu_ground": 0.090604, "g_ratio": -0.5714}

#: Isótopos registrados, por clave.
ISOTOPES: dict[str, Isotope] = {FE57.key: FE57, SN119.key: SN119}

#: Isótopo por defecto: todo lo guardado sin isótopo es de ⁵⁷Fe.
DEFAULT_ISOTOPE = FE57.key


def get_isotope(key: str | None = None) -> Isotope:
    """Isótopo registrado por su clave (``None`` → el de por defecto)."""
    k = DEFAULT_ISOTOPE if key in (None, "") else str(key)
    try:
        return ISOTOPES[k]
    except KeyError:
        raise ValueError(f"isótopo desconocido: {key!r} (opciones: {sorted(ISOTOPES)})") from None
