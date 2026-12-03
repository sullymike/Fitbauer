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
