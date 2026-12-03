"""Refinado global de la distribución en el motor (``refine_distribution_globals``)."""
import numpy as np
import pytest

from mossbauer_distribution import outer_values, outer_x0_bounds, refine_distribution_globals


class _Fit:
    def __init__(self, residuals):
        self.residuals = np.asarray(residuals, dtype=float)
        self.bhf_centers = np.linspace(0.0, 1.0, 5)
        self.probability = np.ones(5) / 5


def test_refina_globales_y_nitidos_en_unidades_fisicas():
    """Un «ajuste interno» cuyo residuo se anula en δ = 0.3, Γ = 0.25 y Γ del
    nítido = 0.4: el bucle los encuentra, Γ va en log y lo no libre se
    conserva."""
    t = np.linspace(-1, 1, 40)
    calls = {"final": 0}

    def run_fit(vals, final):
        calls["final"] += bool(final)
        g = vals["sharp"][0]["gamma"]
        return _Fit(np.concatenate([(vals["delta"] - 0.3) * t,
                                    (np.log(vals["gamma"]) - np.log(0.25)) * t ** 2,
                                    (g - 0.4) * np.ones(3)]))

    base = {"delta": 0.0, "quad": 0.7, "gamma": 0.36, "delta_slope": 0.0,
            "quad_slope": 0.0, "sharp": [{"delta": 0.0, "gamma": 0.3, "bhf": 33.0}]}
    specs = [("dist_delta", "lin", -2.0, 2.0), ("dist_gamma", "loggamma", 0.06, 2.0),
             ("sharp:0:gamma1", "loggamma", 0.06, 2.0)]
    phases = []
    res = refine_distribution_globals(run_fit, specs, base,
                                      progress=lambda info: phases.append(info["phase"]))
    assert abs(res.values["delta"] - 0.3) < 1e-6
    assert abs(res.values["gamma"] - 0.25) < 1e-6
    assert abs(res.values["sharp"][0]["gamma"] - 0.4) < 1e-6
    assert res.values["quad"] == 0.7 and base["sharp"][0]["gamma"] == 0.3
    assert res.opt["jac"].shape == (83, 3) and calls["final"] == 1
    assert {"refine", "final", "correlations"} <= set(phases)
    x0, lo, hi = outer_x0_bounds(specs, base)
    assert np.isclose(x0[1], np.log(0.36)) and np.isclose(lo[1], np.log(0.06))
    assert outer_values(specs, x0, base)["gamma"] == 0.36


def test_sin_parametros_libres_un_solo_ajuste():
    seen = []
    res = refine_distribution_globals(lambda v, f: seen.append(f) or _Fit([0.0]), [],
                                      {"delta": 0.1, "quad": 0, "gamma": 0.3,
                                       "delta_slope": 0, "quad_slope": 0, "sharp": None})
    assert seen == [True] and res.x is None and res.values["delta"] == 0.1


def test_presupuesto_agotado_se_queda_el_mejor_punto():
    res = refine_distribution_globals(
        lambda v, f: _Fit([v["delta"] - 1.5, 0.0]),
        [("dist_delta", "lin", -2.0, 2.0)],
        {"delta": 0.0, "quad": 0, "gamma": 0.3, "delta_slope": 0, "quad_slope": 0,
         "sharp": None}, max_evals=3)
    assert res.opt.get("exhausted") is True
    assert res.result is not None and -2.0 <= res.values["delta"] <= 2.0


def test_recupera_la_razon_d23_de_un_espectro_texturado():
    """Espectro sintético P(BHF) gaussiana con D23 = 3.2 (textura): con la
    razón fija en 2 (polvo) el ajuste se resiente; liberada, el refinado la
    recupera y el χ² baja."""
    from mossbauer_distribution import (build_hyperfine_distribution_kernel,
                                        fit_hyperfine_distribution)
    rng = np.random.default_rng(3)
    v = np.linspace(-10, 10, 400)
    centers = np.linspace(20, 40, 41)
    p = np.exp(-0.5 * ((centers - 31.0) / 2.0) ** 2)
    K = build_hyperfine_distribution_kernel(v, centers, gamma=0.3, int2_rel=1.6)
    counts = 1e6 * (1.0 - 0.02 * K @ (p / p.sum()))
    y_raw = rng.poisson(counts).astype(float)
    norm = float(np.percentile(y_raw, 90))
    y, sigma = y_raw / norm, np.sqrt(y_raw) / norm

    def run_fit(vals, final):
        return fit_hyperfine_distribution(
            v, y, pmin=20, pmax=40, nbins=41, alpha=1e-2, sigma=sigma,
            delta=vals["delta"], gamma=vals["gamma"], int2_rel=0.5 * vals["d23"])

    base = {"delta": 0.0, "quad": 0.0, "gamma": 0.3, "delta_slope": 0.0,
            "quad_slope": 0.0, "d23": 2.0, "sharp": None}
    fijo = run_fit(base, True)
    res = refine_distribution_globals(run_fit, [("dist_d23", "lin", 0.0, 4.0)], base)
    assert abs(res.values["d23"] - 3.2) < 0.1
    assert np.sum(res.result.residuals ** 2) < 0.8 * np.sum(fijo.residuals ** 2)


def test_areas_en_mm_s_de_la_distribucion_y_los_nitidos():
    """El área de una columna depende de la razón de líneas (D23 = 3.2 pesa
    1.2 veces la de polvo), la de un nítido es la del sextete de capa fina
    con su peso, y ``area_shares`` da los porcentajes."""
    from core.physics import component_absorption
    from core.reconstruction import area_integration_grid
    from mossbauer_distribution import (area_shares, kernel_column_area,
                                        sharp_component_areas)
    a1 = kernel_column_area(0.3)
    assert kernel_column_area(0.3, int2_rel=1.6) / a1 == pytest.approx(1.2, rel=1e-3)
    # int1 = 3: el convenio de los nítidos de la GUI (pesos 3:2:1 = 12 por
    # sextete, como component_absorption); la CLI usa int1 = 1 y su peso es
    # el de esa columna. El área sale de la columna del ajuste en los dos.
    comp = {"bhf": 33.0, "delta": 0.0, "quad": 0.0, "gamma": 0.14, "int1": 3.0}
    (area,) = sharp_component_areas([comp], [0.006])
    (area_cli,) = sharp_component_areas([{**comp, "int1": 1.0}], [0.018])
    assert area_cli == pytest.approx(area, rel=1e-9)
    grid = area_integration_grid()
    ref = component_absorption(grid, "Sextete", np.array(
        [0.0, 0.0, 33.0, 0.14, 1.0, 1.0, 0.006, 3.0, 2.0, 1.0]))
    assert area == pytest.approx(float(np.trapezoid(ref, grid)), rel=1e-3)
    rows = area_shares([("P", 0, 3.0), ("sharp 1", 1, 1.0)])
    assert [r[3] for r in rows] == [75.0, 25.0]


def test_eleccion_de_alpha_esquina_y_discrepancia():
    """``choose_alpha``: la esquina de la L salvo que la discrepancia la
    descarte, y dice qué decidió."""
    from mossbauer_distribution import choose_alpha
    alphas = np.logspace(-2, 8, 11)
    # L con esquina clara en α = 1e3 (índice 5): rugosidad cae y residuo sube.
    rough = np.array([1e3, 5e2, 2e2, 8e1, 3e1, 1e1, 9.0, 8.5, 8.2, 8.0, 7.9])
    resid = np.array([16.0, 16.0, 16.0, 16.01, 16.02, 16.05, 17.0, 19.0, 23.0, 30.0, 45.0])
    n = 256
    chi2r = resid ** 2 / n
    c = choose_alpha(alphas, resid, rough, chi2r, n)
    assert c["rule"] == "corner" and c["index"] == c["corner"]
    # Si la esquina empeora χ²ᵣ más de lo que permite el ruido → discrepancia.
    chi2r_bad = chi2r.copy()
    chi2r_bad[c["corner"]] = chi2r.min() + 1.0
    c2 = choose_alpha(alphas, resid, rough, chi2r_bad, n)
    assert c2["rule"] == "discrepancy_over" and c2["index"] < c["corner"]
    # Esquina en la rama sin regularizar, muy por debajo de la discrepancia.
    i = np.arange(11)
    rough_low = np.where(i == 0, 1e3, 10.0 * 0.99 ** i)
    resid_low = np.where(i == 0, 16.0, 16.0 * 1.05 ** i)
    chi2r_flat = np.full(11, 1.0); chi2r_flat[-2:] = 3.0
    c3 = choose_alpha(alphas, resid_low, rough_low, chi2r_flat, n)
    assert c3["corner"] == 1 and c3["rule"] == "discrepancy_under"
    assert c3["index"] == c3["discrepancy"] == 8


def test_integracion_por_canal_quita_el_ensanchamiento_de_p():
    """Datos integrados sobre el canal (barrido continuo) con líneas
    estrechas: con el kernel en el centro del canal P sale más ancha de lo que
    es; con ``channel_integration`` se recupera. Fuera del bloque, el kernel
    vuelve a ser el del centro."""
    import mossbauer_distribution as md
    v = np.linspace(-10, 10, 256)
    dv = v[1] - v[0]
    centers = np.arange(20.0, 45.0, 0.25)
    p = np.exp(-0.5 * ((centers - 33) / 0.3) ** 2)
    p /= p.sum()
    x, w = np.polynomial.legendre.leggauss(8)
    K = sum(0.5 * wk * md.build_hyperfine_distribution_kernel(v + 0.5 * dv * xk, centers, gamma=0.12)
            for xk, wk in zip(x, w))
    y = 1.0 - 0.05 * K @ p
    kw = dict(pmin=20, pmax=45, nbins=100, alpha=1e-2, gamma=0.12, sigma=np.full_like(y, 1e-5))
    centro = md.fit_hyperfine_distribution(v, y, **kw)
    with md.channel_integration(8):
        canal = md.fit_hyperfine_distribution(v, y, **kw)
    s_centro = md.distribution_moments(centro.bhf_centers, centro.probability)["std"]
    s_canal = md.distribution_moments(canal.bhf_centers, canal.probability)["std"]
    assert s_centro > 0.6 and abs(s_canal - 0.3) < 0.05
    assert md._CHANNEL_SUB == 1
    K1 = md.build_hyperfine_distribution_kernel(v, centers, gamma=0.12)
    assert np.abs(K1 - K).max() > 1e-3          # el del centro es otro


def _sintetico_gaussiana(depth=0.05, n=1e6, seed=5):
    import mossbauer_distribution as md
    rng = np.random.default_rng(seed)
    v = np.linspace(-10, 10, 256)
    centers = np.arange(5.0, 52.0, 1.0)
    p = np.exp(-0.5 * ((centers - 30.0) / 3.0) ** 2)
    K = md.build_hyperfine_distribution_kernel(v, centers, gamma=0.3)
    counts = n * (1.0 - depth * K @ (p / p.max()) / 3.0)
    raw = rng.poisson(counts).astype(float)
    return v, raw / n, np.sqrt(raw) / n


def test_maxent_invariante_de_escala():
    """La entropía se pesa con el nivel de P: la misma forma con tres veces
    más absorción da la misma P normalizada con el mismo α (antes la
    regularización dependía de la profundidad)."""
    import mossbauer_distribution as md
    res = []
    for depth in (0.03, 0.09):
        v, y, s = _sintetico_gaussiana(depth=depth, n=1e9)
        f = md.fit_hyperfine_distribution(v, y, pmin=4.5, pmax=51.5, nbins=47, gamma=0.3,
                                          sigma=s * 0 + 1e-4, alpha=1e4, reg_mode="maxent")
        res.append(np.asarray(f.probability))
    assert np.abs(res[0] - res[1]).max() < 0.05 * res[0].max()


def test_maxent_refinado_global_con_bucle_tikhonov():
    """Con máxima entropía el bucle externo se quedaba en el arranque (la P
    del L-BFGS-B es escalonada frente a δ y Γ); con Tikhonov en el bucle y
    la entropía en la P final recupera δ = 0 y Γ = 0.3."""
    import mossbauer_distribution as md
    v, y, s = _sintetico_gaussiana()

    def mk(mode):
        return lambda vals, final: md.fit_hyperfine_distribution(
            v, y, pmin=4.5, pmax=51.5, nbins=47, sigma=s, alpha=1e3, reg_mode=mode,
            delta=vals["delta"], gamma=vals["gamma"])
    base = {"delta": 0.08, "quad": 0.0, "gamma": 0.4, "delta_slope": 0.0,
            "quad_slope": 0.0, "d23": 2.0, "sharp": None}
    specs = [("dist_delta", "lin", -1.0, 1.0), ("dist_gamma", "loggamma", 0.06, 2.0)]
    res = md.refine_distribution_globals(mk("maxent"), specs, base,
                                         run_fit_outer=mk("tikhonov"))
    assert abs(res.values["delta"]) < 0.01 and abs(res.values["gamma"] - 0.3) < 0.02
    assert res.opt["outer_differs"] is True
    assert res.result.reg_mode == "maxent"
    chi2r = np.sum((res.result.residuals / s) ** 2) / y.size
    assert chi2r < 1.3


def test_lcurve_metrics_rugosidad_2d():
    """En 2D la rugosidad es la de los dos ejes, no la de los pesos aplanados
    (que mezclaría el final de una fila con el principio de la siguiente)."""
    from types import SimpleNamespace
    from mossbauer_distribution import lcurve_metrics
    w = np.outer(np.arange(5.0), np.ones(4))     # lineal en x, constante en y
    f = SimpleNamespace(residuals=np.zeros(3), weights=w)
    _r, rough, _c = lcurve_metrics([f])
    assert rough[0] == pytest.approx(0.0)        # aplanado: ‖Δ²‖ > 0 en los saltos de fila
    w2 = w.copy(); w2[2, 1] += 1.0
    _r, rough2, _c = lcurve_metrics([SimpleNamespace(residuals=np.zeros(3), weights=w2)])
    # Δ² del pico unidad en (2, 1): en x entra entero, [1, −2, 1] → 6; en y
    # (4 columnas, pico en la segunda) solo [−2, 1] → 5.
    assert rough2[0] == pytest.approx(np.sqrt(11.0))


@pytest.mark.parametrize("shape", ["Gaussiana", "VBF"])
def test_d23_tambien_en_la_gaussiana_y_el_vbf(shape):
    """La razón D23 llega al kernel de Gaussiana/VBF (antes fijo en polvo, 2):
    con un espectro texturado (D23 = 3.2), liberada, se recupera y el χ²
    baja mucho (en un control real la gaussiana quedaba en χ²ᵣ ≈ 13)."""
    from mossbauer_distribution import (OUTER_DIFF_STEP_PARAMETRIC,
                                        build_hyperfine_distribution_kernel,
                                        fit_vbf_hyperfine_distribution)
    rng = np.random.default_rng(5)
    v = np.linspace(-10, 10, 400)
    centers = np.linspace(20, 40, 81)
    p = np.exp(-0.5 * ((centers - 31.0) / 2.0) ** 2)
    K = build_hyperfine_distribution_kernel(v, centers, gamma=0.3, int2_rel=1.6)
    counts = 1e6 * (1.0 - 0.02 * K @ (p / p.sum()))
    y_raw = rng.poisson(counts).astype(float)
    norm = float(np.percentile(y_raw, 90))
    y, sigma = y_raw / norm, np.sqrt(y_raw) / norm

    def run_fit(vals, final):
        return fit_vbf_hyperfine_distribution(
            v, y, pmin=20, pmax=40, nbins=41, sigma=sigma, shape=shape,
            n_components=1 if shape == "Gaussiana" else 2,
            profile="Lorentz", gamma=vals["gamma"], int2_rel=0.5 * vals["d23"])

    base = {"delta": 0.0, "quad": 0.0, "gamma": 0.3, "delta_slope": 0.0,
            "quad_slope": 0.0, "d23": 2.0, "sharp": None}
    fijo = run_fit(base, True)
    res = refine_distribution_globals(run_fit, [("dist_d23", "lin", 0.0, 4.0)], base,
                                      diff_step=OUTER_DIFF_STEP_PARAMETRIC)
    assert abs(res.values["d23"] - 3.2) < 0.05
    chi_fijo = np.sum((fijo.residuals / sigma) ** 2) / v.size
    chi_libre = np.sum((res.result.residuals / sigma) ** 2) / v.size
    assert chi_libre < 1.2 and chi_fijo > 1.5 * chi_libre


def test_alpha_de_maxima_entropia_con_su_propia_l():
    """En máxima entropía la L-curve usa su penalización (distancia entrópica
    a la P uniforme) y la sugerencia es su esquina, sin la corrección por
    discrepancia (en el banco J la llevaba 1–2 décadas por encima del óptimo)."""
    from types import SimpleNamespace
    from mossbauer_distribution import choose_alpha, entropy_distance, lcurve_metrics
    assert entropy_distance(np.ones(10)) == pytest.approx(0.0)
    assert entropy_distance([1, 0, 0, 0]) == pytest.approx(np.sqrt(np.log(4)))
    f = SimpleNamespace(residuals=np.zeros(4), weights=np.array([1.0, 0, 0, 0]))
    assert lcurve_metrics([f], reg_mode="maxent")[1][0] == pytest.approx(np.sqrt(np.log(4)))
    alphas = np.logspace(-2, 8, 11)
    resid = np.r_[np.full(5, 10.0), 10.0 * 1.5 ** np.arange(1, 7)]
    rough = np.r_[2.0 ** -np.arange(5), np.full(6, 1 / 16) * 0.9 ** np.arange(6)]
    chi2r = (resid / 10.0) ** 2
    tik = choose_alpha(alphas, resid, rough, chi2r, 50)
    ent = choose_alpha(alphas, resid, rough, chi2r, 50, reg_mode="maxent")
    assert ent["rule"] == "corner_entropy" and ent["index"] == ent["corner"]
    assert tik["rule"] in ("corner", "discrepancy_over", "discrepancy_under")
