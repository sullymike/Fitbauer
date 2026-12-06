"""Isótopos Mössbauer: datos nucleares en un solo sitio.

Primer paso para ampliar Fitbauer a otros isótopos (ver
``docs/otros_isotopos.md``). Por ahora solo está registrado el ⁵⁷Fe y el resto
del núcleo sigue siendo de ⁵⁷Fe; lo que cambia es que sus datos nucleares
(energía del γ, espines, momentos, anchura natural, campo de calibración) ya
no están repartidos por el código: ``core.constants`` los toma de aquí.

Siguiente paso previsto: un isótopo activo en la sesión (como el patrón del
sextete) y el ¹¹⁹Sn, que tiene la misma estructura de espines 1/2 → 3/2 y
solo necesita sus datos. Los isótopos con espines mayores (¹⁵¹Eu, ¹²¹Sb)
requieren un Hamiltoniano general.

No importa nada del resto de Fitbauer (``core.constants`` depende de este
módulo, no al revés).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

#: Carga elemental (J/eV), CODATA exacta.
ELEMENTARY_CHARGE = 1.602176634e-19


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
)

#: Constantes con las que NORMOS-SITE calcula el patrón del ⁵⁷Fe (no son las
#: de ``FE57``: el objetivo del patrón ``"normos"`` es coincidir con SITE).
FE57_NORMOS_SITE = {"e_gamma_kev": 14.4, "mu_ground": 0.090604, "g_ratio": -0.5714}

#: Isótopos registrados, por clave.
ISOTOPES: dict[str, Isotope] = {FE57.key: FE57}

#: Isótopo por defecto (el único que el núcleo trata hoy).
DEFAULT_ISOTOPE = FE57.key


def get_isotope(key: str | None = None) -> Isotope:
    """Isótopo registrado por su clave (``None`` → el de por defecto)."""
    k = DEFAULT_ISOTOPE if key in (None, "") else str(key)
    try:
        return ISOTOPES[k]
    except KeyError:
        raise ValueError(f"isótopo desconocido: {key!r} (opciones: {sorted(ISOTOPES)})") from None
