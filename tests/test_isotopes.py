"""Isótopos Mössbauer (core.isotopes): el ⁵⁷Fe da exactamente las constantes
de siempre, que es lo que garantiza que el núcleo no cambia."""
import numpy as np
import pytest

from core import constants
from core.isotopes import (FE57, FE57_NORMOS_SITE, ISOTOPES, get_isotope,
                           zeeman_lines_half_to_three_halves)


def test_fe57_da_las_constantes_de_siempre():
    assert constants.E_GAMMA == 14.4125e3 * 1.602176634e-19
    assert constants.G_GROUND == 0.09044 / 0.5
    assert constants.G_EXCITED == -0.1549 / 1.5
    assert constants.BHF_DEFAULT_T == 33.0
    assert constants.NATURAL_WIDTH == 0.097
    assert FE57.spin_structure == (0.5, 1.5)


def test_patron_normos_sale_de_la_formula_del_isotopo():
    pat = zeeman_lines_half_to_three_halves(**FE57_NORMOS_SITE, bhf_t=33.0)
    assert np.array_equal(pat, constants.SEXTET_PATTERNS["normos"])
    # Las posiciones documentadas en CLAUDE.md
    assert np.allclose(np.abs(pat[3:]), [0.8410, 3.0836, 5.3261], atol=1e-4)
    # Simétrico y escala con el campo
    assert np.allclose(pat, -pat[::-1])
    half = zeeman_lines_half_to_three_halves(**FE57_NORMOS_SITE, bhf_t=16.5)
    assert np.allclose(half, pat / 2)


def test_con_los_momentos_del_fe57_el_patron_es_casi_el_de_normos():
    """Con los datos nucleares de FE57 (no los de SITE) el patrón difiere un
    0,15-0,32 %: Eγ 14.4125 frente a 14.4 keV y μ_g 0.09044 frente a 0.090604.
    Misma fórmula; por eso la calibración usa el patrón, no los momentos."""
    pat = zeeman_lines_half_to_three_halves(
        e_gamma_kev=FE57.e_gamma_ev / 1e3, mu_ground=FE57.mu_ground,
        g_ratio=FE57.g_ratio, bhf_t=33.0)
    assert np.allclose(pat, constants.SEXTET_PATTERNS["normos"], rtol=4e-3)


def test_registro():
    assert get_isotope() is FE57 and get_isotope("Fe57") is FE57
    assert set(ISOTOPES) == {"Fe57"}
    with pytest.raises(ValueError):
        get_isotope("Sn119")
