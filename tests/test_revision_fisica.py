"""Regresiones de la revisión de la física de ``core/physics.py``.

1. Convenio «area» y anchuras por dispersión con Voigt: el área de una línea
   normalizada en pico sale del perfil activo (con Voigt no es ∝ Γ).
2. El convenio «area» se aplica también al Hamiltoniano y a la relajación.
3. La relajación de Blume–Tjon respeta el perfil Voigt (convolución exacta).
4. Los paneles devuelven el valor exacto, no el redondeado que se ve.
"""
from __future__ import annotations

import numpy as np
import pytest
from scipy.signal import fftconvolve

from core import physics as P

V = np.linspace(-80, 80, 800001)
DV = V[1] - V[0]


def _area(a):
    return float(np.sum(a) * DV)


# ── 1. Área de la línea según el perfil ─────────────────────────────────────
@pytest.mark.parametrize("profile,sigma", [("Lorentziana", 0.05), ("Voigt", 0.1), ("Voigt", 0.25)])
def test_area_de_linea_y_convenio_area(profile, sigma):
    with P.line_profile(profile, sigma):
        for g in (0.2, 0.6):
            assert P.profile_area(g) == pytest.approx(_area(P.lorentzian(V, 0.0, g)), rel=3e-3)
        w = P._area_to_depth_weights(np.array([1.0, 1.0]), np.array([0.2, 0.6]))
        a1 = w[0] * _area(P.lorentzian(V, 0.0, 0.2))
        a2 = w[1] * _area(P.lorentzian(V, 0.0, 0.6))
    assert a2 / a1 == pytest.approx(1.0, abs=2e-3)


@pytest.mark.parametrize("profile", ["Lorentziana", "Voigt"])
def test_dispersion_conserva_el_area(profile):
    with P.line_profile(profile, 0.2):
        a0 = P.sextet_absorption(V, 0, 0, 33, 0.25, 1, 1, 0.05, 3, 2, 1)
        ad = P.sextet_absorption(V, 0, 0, 33, 0.25, 1, 1, 0.05, 3, 2, 1,
                                 width_model="dispersion", sigma_bhf=1.0)
    assert _area(ad) / _area(a0) == pytest.approx(1.0, abs=2e-3)


# ── 2. Convenio «area» en todos los tratamientos ────────────────────────────
def _sextet(kind, g2):
    if kind == "blume":
        return P.relaxation_blume_tjon_two_state_absorption(
            V, 0, 0, 33, 0.2, g2, 1, 0.05, 3, 2, 1, -3.0)
    return P.sextet_absorption(V, 0, 0, 33, 0.2, g2, 1, 0.05, 3, 2, 1, treatment=kind)


@pytest.mark.parametrize("kind", ["1st_order", "hamiltonian", "kundig_powder", "blume"])
@pytest.mark.parametrize("profile", ["Lorentziana", "Voigt"])
def test_convenio_area_fija_el_area_total(kind, profile):
    """Con «area», las intensidades son áreas: ensanchar las líneas 2 y 5 no
    cambia el área total. Con «depth», sí (es el convenio de profundidades)."""
    with P.line_profile(profile, 0.15):
        with P.intensity_convention("area"):
            assert _area(_sextet(kind, 3.0)) == pytest.approx(_area(_sextet(kind, 1.0)), rel=3e-3)
        with P.intensity_convention("depth"):
            assert _area(_sextet(kind, 3.0)) > 1.2 * _area(_sextet(kind, 1.0))


# ── 3. Relajación con Voigt ─────────────────────────────────────────────────
def test_relajacion_lenta_con_voigt_es_el_sextete_estatico():
    v = np.linspace(-10, 10, 4001)
    with P.line_profile("Voigt", 0.2):
        s = P.sextet_absorption(v, 0.1, 0, 33, 0.25, 1, 1, 0.05, 3, 2, 1)
        r = P.relaxation_blume_tjon_two_state_absorption(
            v, 0.1, 0, 33, 0.25, 1, 1, 0.05, 3, 2, 1, -3.0)
    assert np.max(np.abs(r - s)) < 1e-9


@pytest.mark.parametrize("log_nu", [7.5, 8.5, 9.5, 14.0])
def test_relajacion_voigt_es_la_convolucion_con_la_gaussiana(log_nu):
    v = np.linspace(-60, 60, 240001)
    dv = v[1] - v[0]
    with P.line_profile("Voigt", 0.2):
        r = P.relaxation_blume_tjon_two_state_absorption(
            v, 0.1, 0, 33, 0.25, 1, 1, 0.05, 3, 2, 1, log_nu)
        a_v = float(P.profile_area(0.25))
    lor = P.relaxation_blume_tjon_two_state_absorption(
        v, 0.1, 0, 33, 0.25, 1, 1, 0.05, 3, 2, 1, log_nu)
    x = np.arange(-int(2.0 / dv), int(2.0 / dv) + 1) * dv
    g = np.exp(-0.5 * (x / 0.2) ** 2)
    ctrl = fftconvolve(lor, g / g.sum(), mode="same") * a_v / float(P.profile_area(0.25))
    m = np.abs(v) < 15
    assert np.max(np.abs(r - ctrl)[m]) < 1e-9


def test_relajacion_lorentz_sin_cambios():
    v = np.linspace(-10, 10, 2001)
    r = P.relaxation_blume_tjon_two_state_absorption(v, 0.1, 0, 33, 0.25, 1, 1, 0.05, 3, 2, 1, 8.5)
    s = P.sextet_absorption(v, 0.1, 0, 33, 0.25, 1, 1, 0.05, 3, 2, 1)
    assert r.max() > s.max()          # intermedio: colapsa, más profundo que el estático
    assert np.all(r >= 0)


# ── 4. Paneles con el valor exacto ──────────────────────────────────────────
def test_panel_devuelve_el_valor_exacto(qapp):
    from gui.controls import ParamControl
    c = ParamControl("x", 1.0, 0.0, 2.0, decimals=4)
    c.set_value(0.9996316668438991)
    assert c.value() == 0.9996316668438991          # se ve 0.9996, vale el exacto
    c.spin.setValue(0.9990)                          # lo escribe el usuario
    assert c.value() == pytest.approx(0.9990, abs=1e-12)
