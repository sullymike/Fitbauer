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


# ── Ajuste de distribución ────────────────────────────────────────────────
def _dist_spectrum():
    import mossbauer_distribution as md
    v = np.linspace(-10, 10, 300)
    centers = md.parameter_grid(25, 40, 16)
    K = md.build_hyperfine_distribution_kernel(v, centers, gamma=0.25)
    w = np.exp(-0.5 * ((centers - 33) / 2.5) ** 2) * 0.02
    y = 1.0 - K @ w - 0.02 * np.exp(-0.5 * ((v - 1.5) / 0.3) ** 2)   # impureza
    rng = np.random.default_rng(3)
    sigma = np.full_like(v, 0.002)
    return v, y + rng.normal(0, 0.002, v.size), sigma


@pytest.mark.parametrize("reg_mode", ["tikhonov", "tv"])
def test_distribucion_con_mascara_igual_que_sin_esos_canales(reg_mode):
    import mossbauer_distribution as md
    v, y, sigma = _dist_spectrum()
    keep = ~excluded_channels(v, [(0.5, 2.5)])
    fn = md.fit_hyperfine_distribution
    kw = dict(gamma=0.25, fit_slope=False, pmin=25, pmax=40, nbins=16, alpha=1.0,
              reg_mode=reg_mode)
    masked = fn(v, y, sigma=sigma, fit_mask=keep, **kw)
    subset = fn(v[keep], y[keep], sigma=sigma[keep], **kw)
    assert masked.fitted_curve.size == v.size            # curva completa
    assert np.allclose(masked.weights, subset.weights, rtol=1e-5, atol=1e-9)
    assert np.allclose(masked.fitted_curve[keep], subset.fitted_curve, atol=1e-8)
    g = md.distribution_goodness(masked.residuals, md.apply_fit_mask(sigma, keep, v.size),
                                 masked.effective_dof)
    g_sub = md.distribution_goodness(subset.residuals, sigma[keep], subset.effective_dof)
    assert g["n_masked"] == (~keep).sum() and g["n_points"] == keep.sum()
    assert g["chi2"] == pytest.approx(g_sub["chi2"], rel=1e-6)


def test_distribucion_mascara_sin_sigma_avisa():
    import mossbauer_distribution as md
    v, y, _ = _dist_spectrum()
    keep = ~excluded_channels(v, [(0.5, 2.5)])
    with pytest.raises(ValueError):
        md.fit_hyperfine_distribution(v, y, sigma=None, fit_mask=keep, pmin=25, pmax=40,
                                      nbins=16)


@pytest.mark.parametrize("shape_fn", ["fit_vbf_hyperfine_distribution",
                                      "fit_binomial_hyperfine_distribution"])
def test_formas_parametricas_con_mascara(shape_fn):
    import mossbauer_distribution as md
    v, y, sigma = _dist_spectrum()
    keep = ~excluded_channels(v, [(0.5, 2.5)])
    fn = getattr(md, shape_fn)
    kw = dict(gamma=0.25, fit_slope=False)
    if shape_fn == "fit_vbf_hyperfine_distribution":
        kw.update(pmin=25, pmax=40, nbins=16, n_components=1)
    masked = fn(v, y, sigma=sigma, fit_mask=keep, **kw)
    subset = fn(v[keep], y[keep], sigma=sigma[keep], **kw)
    assert masked.fitted_curve.size == v.size
    assert np.allclose(masked.fitted_curve[keep], subset.fitted_curve, atol=2e-5)


def test_distribucion_2d_con_mascara():
    import mossbauer_distribution as md
    v, y, sigma = _dist_spectrum()
    keep = ~excluded_channels(v, [(0.5, 2.5)])
    kw = dict(gamma=0.25, fit_slope=False, bmin=28, bmax=38, nbins_bhf=6,
              qmin=-0.2, qmax=0.2, nbins_quad=3, compute_effective_dof=False)
    masked = md.fit_bhf_quad_distribution(v, y, sigma=sigma, fit_mask=keep, **kw)
    subset = md.fit_bhf_quad_distribution(v[keep], y[keep], sigma=sigma[keep], **kw)
    assert masked.fitted_curve.size == v.size
    assert np.allclose(masked.fitted_curve[keep], subset.fitted_curve, atol=1e-7)


def test_deteccion_ignora_la_zona_enmascarada():
    from core.component_detection import detect_minima, drop_masked_peaks, evaluate_detection
    st = _synthetic()
    peaks, _b, _s = detect_minima(st.velocity, st.y_data)
    assert any(p["pos"] < -4 for p in peaks)          # la impureza se ve
    assert all(p["pos"] > -4 for p in drop_masked_peaks(peaks, [(-8.5, -3.5)]))
    st.fit_mask = [(-8.5, -3.5)]
    rep = evaluate_detection(st, max_fits=3, residual_rounds=1)
    assert rep is not None
    deltas = [v for k, v in (rep.final.values or rep.final.params).items()
              if k.endswith("_delta")]
    assert deltas and all(d > -3.5 for d in deltas)


def test_promedio_por_canal_vectorizado_igual_que_el_bucle():
    """El promedio por canal en una sola evaluación da exactamente lo mismo
    que evaluar cada punto de Gauss-Legendre por separado."""
    v = np.linspace(-10, 10, 200)
    comps = [Component(idx=1, enabled=True, kind="Sextete"),
             Component(idx=2, enabled=True, kind="Doblete")]
    vals = {"baseline": 1.0, "slope": 0.001, "s1_delta": 0.1, "s1_bhf": 33.0, "s1_quad": 0.02,
            "s1_gamma1": 0.3, "s1_depth": 0.05, "s1_int1": 3, "s1_int2": 2, "s1_int3": 1,
            "s1_gamma2": 1, "s1_gamma3": 1, "s2_delta": 0.4, "s2_quad": 0.8,
            "s2_gamma1": 0.3, "s2_depth": 0.03, "sat_scale": 0.05}
    dv = float(np.median(np.diff(v)))
    x, w = np.polynomial.legendre.leggauss(8)
    for absm in ("thin", "thickness"):
        ref = sum(0.5 * wk * model_from_values(v + 0.5 * dv * xk, vals, comps,
                                                absorber_model=absm)
                  for xk, wk in zip(x, w))
        got = model_from_values(v, vals, comps, absorber_model=absm, channel_sub=8)
        assert np.allclose(got, ref, rtol=0, atol=1e-14)


def test_parada_por_estancamiento_es_aviso_y_no_fallo(monkeypatch):
    """Si el χ² deja de mejorar, el optimizador para, lo dice en stats y el
    diagnóstico da un aviso propio; la convergencia cuenta como lograda."""
    import core.fit_engine as fe
    from core.fit_diagnostics import check_stall
    if not fe._lsq_has_callback():
        pytest.skip("SciPy sin callback en least_squares")
    import numpy as np
    monkeypatch.setattr(fe, "STALL_ITERATIONS", 1)
    monkeypatch.setattr(fe, "STALL_DCHI2", 1e30)        # para siempre en la 2.ª iteración
    rosen = lambda x: np.array([10.0 * (x[1] - x[0] ** 2), 1.0 - x[0]])
    res = fe._least_squares(rosen, np.array([-1.9, 2.0]), max_nfev=500)
    assert res.stalled and res.success
    assert check_stall({"stalled": 1.0}).status == "warn"
    assert check_stall({}) is None
