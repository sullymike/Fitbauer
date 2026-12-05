"""Máscaras de ajuste: canales excluidos, estadísticos y sesión."""

import numpy as np
import pytest

from core.fit_engine import Component, FitState, fit_discrete, model_from_values
from core.fit_mask import (describe_ranges, excluded_channels, lines_inside, mask_warnings,
                           normalize_ranges, remove_range_at)
from core.session import ModelState


def test_rangos_normalizados_y_unidos():
    assert normalize_ranges([(2, 1), (1.5, 3), (-5, -4), (0, 0), ("x", 1)]) == [
        (-5.0, -4.0), (1.0, 3.0)]
    assert remove_range_at([(1, 2), (3, 4)], 3.5) == [(1.0, 2.0)]
    assert describe_ranges([(1, 2)]) == "1.00 … 2.00 mm/s"
    v = np.linspace(-1, 1, 5)
    assert excluded_channels(v, [(-0.1, 0.6)]).tolist() == [False, False, True, True, False]
    assert lines_inside([(0, 1)], [-1, 0.5, 2]) == [0.5]


def test_avisos():
    v = np.linspace(-10, 10, 200)
    keys = [k for k, _ in mask_warnings(v, [(-10, 0)], [3.0, -5.0])]
    assert keys == ["mask.warn_fraction", "mask.warn_lines"]
    assert [k for k, _ in mask_warnings(v, [(-10, 9.95)])] == ["mask.warn_too_few"]
    assert mask_warnings(v, []) == []


def _synthetic():
    """Singlete en 0.3 mm/s + una «impureza» ancha en −6 mm/s que el modelo
    (solo el singlete) no tiene."""
    v = np.linspace(-8, 8, 256)
    comp = [Component(idx=1, enabled=True, kind="Singlete")]
    true = {"baseline": 1.0, "slope": 0.0, "s1_delta": 0.3, "s1_gamma1": 0.30,
            "s1_depth": 0.05}
    y = model_from_values(v, true, comp, [])
    y = y - 0.03 * np.exp(-0.5 * ((v + 6.0) / 0.6) ** 2)
    rng = np.random.default_rng(1)
    sigma = np.full_like(v, 0.002)
    y = y + rng.normal(0, 0.002, v.size)
    start = dict(true, s1_delta=0.25, s1_depth=0.04)
    fixed = {k: False for k in start}
    bounds = {"s1_delta": (-2, 2), "s1_gamma1": (0.1, 1), "s1_depth": (0, 0.2),
              "baseline": (0.9, 1.1), "slope": (-0.1, 0.1)}
    return FitState(velocity=v, y_data=y, sigma_data=sigma, values=start, fixed=fixed,
                    bounds=bounds, components=comp, fit_strategy="local")


def test_mascara_quita_canales_y_lo_dice():
    plain = fit_discrete(_synthetic())
    st = _synthetic()
    st.fit_mask = [(-8.5, -3.5)]
    masked = fit_discrete(st)
    n_ex = int(excluded_channels(st.velocity, st.fit_mask).sum())
    assert masked.stats["n_masked"] == n_ex
    assert masked.stats["dof"] == st.velocity.size - n_ex - len(masked.free_keys)
    # Sin la impureza el ajuste casa con el ruido; con todos los canales, no.
    assert masked.stats["red_chi2"] < 1.5 < plain.stats["red_chi2"]
    assert masked.stats["red_chi2_all"] > 1.5
    assert "n_masked" not in plain.stats


def test_mascara_que_deja_muy_poco_no_ajusta():
    st = _synthetic()
    st.fit_mask = [(-8.5, 7.99)]
    with pytest.raises(ValueError):
        fit_discrete(st)


def test_mascara_en_el_model_state():
    ms = ModelState.defaults()
    assert "fit_mask" not in ms.to_model_state_dict()
    ms.apply_template({"fit_mask": [[2, 1], [5, 6]]})
    assert ms.fit_mask == [(1.0, 2.0), (5.0, 6.0)]
    assert ms.to_model_state_dict()["fit_mask"] == [[1.0, 2.0], [5.0, 6.0]]


def test_replicas_de_bootstrap_y_perfil_llevan_la_mascara():
    from core.fit_engine import _replica_state
    st = _synthetic()
    st.fit_mask = [(-8.5, -3.5)]
    sub = _replica_state(st, st.values, st.y_data, st.sigma_data)
    assert sub.fit_mask == [(-8.5, -3.5)]
