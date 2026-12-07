"""Tests de las opciones extendidas de los CLIs (bootstrap, batch, distribución)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mossbauer_fit_cli import fit_batch, fit_spectrum, main  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data_sample"
TEMPLATE = DATA / "template_alphaFe.json"


def test_fit_spectrum_bootstrap_section(tmp_path):
    out = tmp_path / "afe.fit.json"
    session = fit_spectrum(TEMPLATE, DATA / "hierro_metalico_alphaFe.adt", out,
                           bootstrap_n=5)
    bs = session["bootstrap"]
    assert bs["n_rep"] == 5
    assert bs["n_ok"] > 0
    assert bs["std"], "sin sigmas bootstrap"
    # Las σ_MC deben ser positivas y del orden del error de covarianza.
    errors = session["batch_fit_result"]["errors"]
    comparadas = 0
    for key, std in bs["std"].items():
        assert std >= 0.0
        cov_err = errors.get(key)
        if cov_err:
            assert std < 20 * cov_err
            comparadas += 1
    # sin esto, si la covarianza desapareciera no se compararía nada
    # (auditoría 2026-08-02)
    assert comparadas >= 2
    # Y la sección debe persistir en el fichero.
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert "bootstrap" in saved


def test_fit_batch_warm_start_rows(tmp_path):
    out = tmp_path / "serie.batch.json"
    spectra = [DATA / "hierro_metalico_alphaFe.adt", DATA / "hematita_Fe2O3.adt"]
    rows = fit_batch(TEMPLATE, spectra, out)
    assert [r["status"] for r in rows] == ["ok", "ok"]
    assert all(r["values"] for r in rows)
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["spectra"] == [str(p) for p in spectra]
    assert len(payload["results"]) == 2


def test_main_batch_and_option_conflicts(tmp_path):
    out = tmp_path / "x.json"
    # bootstrap + varios espectros → código 2 sin ajustar nada.
    code = main(["--template", str(TEMPLATE),
                 "--spectrum", str(DATA / "hierro_metalico_alphaFe.adt"),
                 str(DATA / "hematita_Fe2O3.adt"),
                 "--out", str(out), "--bootstrap", "3", "--quiet"])
    assert code == 2
    assert not out.exists()


def _run_dist_cli(tmp_path, *extra):
    cmd = [sys.executable, str(ROOT / "fit_bhf_distribution_cli.py"),
           str(DATA / "sintetico_dist_deq.adt"),
           "--out-prefix", str(tmp_path / "out"), *extra]
    return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)


def test_dist_cli_variable_quad(tmp_path):
    # δ y Γ verdaderos del sintético (generate_distribution_spectra.case_deq):
    # con δ = 0 el modelo es otro y el pico solo salía «bien» sin regularizar.
    proc = _run_dist_cli(tmp_path, "--variable", "quad", "--nbins", "25",
                         "--delta", "0.2408", "--gamma", "0.18")
    assert proc.returncode == 0, proc.stderr
    summary = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    assert summary["variable"] == "quad"
    assert summary["fixed_bhf"] == 0.0
    # El sintético P(ΔEQ) tiene el pico en ~1.4 mm/s.
    assert 0.5 < summary["peak_position"] < 3.0
    header = (tmp_path / "out_distribution.dat").read_text(encoding="utf-8").splitlines()[0]
    assert "DeltaEQ_mm_s" in header


def test_dist_cli_shape_vbf(tmp_path):
    proc = _run_dist_cli(tmp_path, "--variable", "quad", "--shape", "vbf",
                         "--vbf-components", "1", "--nbins", "25")
    assert proc.returncode == 0, proc.stderr
    summary = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    assert summary["shape"] == "VBF"
    comps = summary["vbf_components"]
    assert len(comps) == 1 and len(comps[0]) == 3



@pytest.mark.parametrize("shape,label", [("czjzek", "Czjzek"), ("czjzek-ext", "Czjzek ext.")])
def test_dist_cli_shape_czjzek(tmp_path, shape, label):
    proc = _run_dist_cli(tmp_path, "--variable", "quad", "--shape", shape, "--nbins", "40")
    assert proc.returncode == 0, proc.stderr
    summary = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    assert summary["shape"] == label
    assert summary["czjzek_sigma"] > 0
    assert (summary["czjzek_delta0"] is None) == (shape == "czjzek")


def test_dist_cli_czjzek_sigma_fija(tmp_path):
    proc = _run_dist_cli(tmp_path, "--variable", "quad", "--shape", "czjzek", "--nbins", "40",
                         "--czjzek-sigma", "0.4", "--fix-czjzek-sigma")
    assert proc.returncode == 0, proc.stderr
    summary = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    assert summary["czjzek_sigma"] == pytest.approx(0.4)
    assert summary["czjzek_sigma_err"] is None
    proc = _run_dist_cli(tmp_path, "--variable", "quad", "--shape", "czjzek",
                         "--fix-czjzek-sigma")
    assert proc.returncode == 2 and "--czjzek-sigma" in proc.stderr


def test_dist_cli_czjzek_solo_con_cuadrupolo(tmp_path):
    proc = _run_dist_cli(tmp_path, "--shape", "czjzek")         # --variable bhf
    assert proc.returncode == 2 and "czjzek" in proc.stderr


def test_dist_cli_lecaer_solo_con_campo(tmp_path):
    proc = _run_dist_cli(tmp_path, "--variable", "quad", "--shape", "lecaer")
    assert proc.returncode == 2 and "lecaer" in proc.stderr


def test_dist_cli_vbf_sigma_limits(tmp_path):
    """--vbf-sigma-min/--vbf-sigma-max llegan al motor y al resumen."""
    proc = _run_dist_cli(tmp_path, "--variable", "quad", "--shape", "vbf",
                         "--vbf-components", "2", "--nbins", "25",
                         "--vbf-sigma-min", "0.1", "--vbf-sigma-max", "0.4")
    assert proc.returncode == 0, proc.stderr
    summary = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    assert summary["vbf_sigma_bounds"] == [0.1, 0.4]
    assert all(0.1 - 1e-9 <= c[2] <= 0.4 + 1e-9 for c in summary["vbf_components"])


@pytest.mark.parametrize("extra", [
    ("--vbf-sigma-max", "2"),                                   # histograma
    ("--shape", "vbf", "--vbf-sigma-min", "3", "--vbf-sigma-max", "2"),
    ("--shape", "vbf", "--vbf-sigma-min-y", "0.1"),             # -y sin --dist-2d
    ("--shape", "vbf", "--vbf-sigma-min", "-1"),
])
def test_dist_cli_vbf_sigma_rechaza_combinaciones(tmp_path, extra):
    proc = _run_dist_cli(tmp_path, *extra)
    assert proc.returncode != 0 and "--vbf-sigma" in proc.stderr

def test_dist_cli_shape_binomial_normos(tmp_path):
    """--shape binomial es la binomial de vecinos de NORMOS (12 vecinos)."""
    proc = _run_dist_cli(tmp_path, "--shape", "binomial", "--binomial-conc", "20",
                         "--binomial-start", "33", "--binomial-step", "-2")
    assert proc.returncode == 0, proc.stderr
    summary = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    assert summary["shape"] == "Binomial"
    assert summary["binomial_n"] == 12
    assert summary["fitted_dist_p"] == 0.2          # CONC es dato, no se ajusta
    assert summary["binomial_step"] is not None


def test_dist_cli_gaussiana_2d(tmp_path):
    """--dist-2d --shape gaussiana: una gaussiana bivariante, sin α."""
    proc = _run_dist_cli(tmp_path, "--dist-2d", "--shape", "gaussiana",
                         "--bmin", "20", "--bmax", "40", "--nbins", "21",
                         "--qmin", "-0.5", "--qmax", "0.5", "--nbins-quad", "9")
    assert proc.returncode == 0, proc.stderr
    summary = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    assert summary["shape"] == "Gaussiana 2D"
    assert len(summary["vbf2d_components"]) == 1
    assert (tmp_path / "out_distribution2d.dat").exists()


def test_dist_cli_2d_pareja_is_quad(tmp_path):
    """--pair delta-quad: P(IS, ΔEQ) con dobletes, como el modo 2D de la GUI.

    La CLI solo hacía la pareja BHF–ΔEQ. Los ejes salen con el nombre de cada
    variable y el rango de ΔEQ por defecto es el de dobletes (0–3 mm/s).
    """
    proc = _run_dist_cli(tmp_path, "--dist-2d", "--pair", "delta-quad",
                         "--shape", "gaussiana", "--nbins", "15", "--nbins-quad", "11")
    assert proc.returncode == 0, proc.stderr
    summary = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    assert summary["pair"] == "delta-quad"
    assert summary["qmin"] == 0.0 and summary["qmax"] == 3.0
    assert (tmp_path / "out_delta_axis.dat").read_text(encoding="utf-8").startswith("# IS_mm_s")
    assert (tmp_path / "out_quad_axis.dat").exists()
    # El sintético P(ΔEQ) tiene el pico en ~1.4 mm/s.
    _a, _mx, my, _sx, _sy, _rho = summary["vbf2d_components"][0]
    assert 0.5 < my < 3.0


def test_dist_cli_pair_exige_dist_2d(tmp_path):
    proc = _run_dist_cli(tmp_path, "--pair", "delta-quad")
    assert proc.returncode != 0 and "--dist-2d" in proc.stderr


def test_dist_cli_2d_rechaza_binomial(tmp_path):
    proc = _run_dist_cli(tmp_path, "--dist-2d", "--shape", "binomial")
    assert proc.returncode != 0


def test_dist_cli_scan_alpha_requires_histogram(tmp_path):
    proc = _run_dist_cli(tmp_path, "--shape", "vbf", "--scan-alpha")
    assert proc.returncode != 0
    assert "histograma" in (proc.stderr + proc.stdout)


def test_dist_cli_scan_alpha_usa_el_mismo_kernel(tmp_path):
    """El barrido de α debe ajustar el mismo modelo que el ajuste principal:
    antes omitía --edge-anchor, --d13/--d23 y la física del kernel."""
    import numpy as np
    proc = _run_dist_cli(tmp_path, "--variable", "quad", "--nbins", "20",
                         "--alpha", "0.01", "--edge-anchor", "50",
                         "--scan-alpha", "--alpha-min", "0.01",
                         "--alpha-max", "0.01", "--alpha-count", "1")
    assert proc.returncode == 0, proc.stderr
    summary = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    scan = np.atleast_2d(np.loadtxt(summary["alpha_scan_file"]))
    assert scan[0, 1] == pytest.approx(summary["rms"], rel=1e-9)


def test_cli_serie_con_diagnostico_serie_y_tabla(tmp_path):
    """El CLI de serie usa el camino de la ventana: veredicto, diagnóstico y
    áreas por fichero; --series escribe una serie que se reabre (formato de
    la GUI) y --table, la tabla TSV; --meta-regex saca el metadato."""
    import csv
    import shutil
    from core.batch_fit import series_from_dict
    for t in (100, 300):
        shutil.copy(DATA / "Fe3O4.adt", tmp_path / f"Fe3O4_{t}K.adt")
    spectra = sorted(tmp_path.glob("*.adt"))
    out, serie, tabla = tmp_path / "o.json", tmp_path / "s.json", tmp_path / "t.tsv"
    code = main(["--template", str(DATA / "Fe3O4_session.json"),
                 "--spectrum", *map(str, spectra), "--out", str(out),
                 "--meta-regex", r"(?P<v>\d+)K", "--series", str(serie),
                 "--table", str(tabla), "--quiet"])
    assert code == 0
    rows = json.loads(out.read_text(encoding="utf-8"))["results"]
    assert [r["metadata"] for r in rows] == [100.0, 300.0]
    assert all(r["verdict"] in ("ok", "warn", "fail") and r["areas"] for r in rows)
    tpl, entries, opts = series_from_dict(json.loads(serie.read_text(encoding="utf-8")))
    assert [e["status"] for e in entries] == ["ok", "ok"]
    assert entries[1]["model"] is not None and tpl is not None
    assert opts["reading"]["fold_mode"] and opts["chain"] == "previous"
    head = next(csv.reader(tabla.open(encoding="utf-8"), delimiter="\t"))
    assert {"verdict", "area_s1", "s1_bhf"} <= set(head)


def test_dist_cli_pondera_con_la_sigma_de_la_interfaz(tmp_path):
    """La CLI de distribuciones pondera con la σ Poisson de las cuentas
    dobladas, la misma que la interfaz (antes ajustaba sin pesos y daba otro
    resultado con los mismos datos); ``--unweighted`` vuelve a lo anterior."""
    import importlib
    import numpy as np
    from core.folding import fold_and_normalize, fold_noise_factor
    from mossbauer_ws5 import folded_velocity_data, read_ws5_counts
    cli = importlib.import_module("fit_bhf_distribution_cli")
    path = DATA / "sintetico_dist_deq.adt"
    _v, y, folded, center, _vmax, norm = folded_velocity_data(path)
    sig = cli.poisson_sigma(folded, center, norm)
    f2, sig_gui, y_gui, _n = fold_and_normalize(read_ws5_counts(path), center)
    assert f2.size == folded.size
    assert np.allclose(sig, sig_gui) and np.allclose(y, y_gui)
    assert np.allclose(sig, np.sqrt(np.maximum(fold_noise_factor(center) * folded / 2, 1)) / norm)

    out = {}
    for tag, extra in (("w", ()), ("u", ("--unweighted",))):
        d = tmp_path / tag
        d.mkdir()
        proc = _run_dist_cli(d, "--variable", "quad", "--nbins", "25", *extra)
        assert proc.returncode == 0, proc.stderr
        out[tag] = json.loads((d / "out_summary.json").read_text(encoding="utf-8"))
    assert out["w"]["weighted"] is True and out["u"]["weighted"] is False
    assert out["w"]["rms"] != out["u"]["rms"]


def test_dist_cli_refinado_global_free(tmp_path):
    """``--free`` refina δ/Γ con el mismo bucle que la GUI
    (``refine_distribution_globals``) y deja valor, error y cotas en el
    resumen; sin ``--free`` no hay refinado."""
    cmd = [sys.executable, str(ROOT / "fit_bhf_distribution_cli.py"),
           str(DATA / "hierro_metalico_alphaFe.adt"), "--nbins", "30",
           "--bmin", "25", "--bmax", "40"]
    out = {}
    for tag, extra in (("fijo", ()), ("libre", ("--free", "delta,gamma"))):
        proc = subprocess.run([*cmd, "--out-prefix", str(tmp_path / tag), *extra],
                              capture_output=True, text=True, cwd=ROOT)
        assert proc.returncode == 0, proc.stderr
        out[tag] = json.loads((tmp_path / f"{tag}_summary.json").read_text(encoding="utf-8"))
    assert out["fijo"]["refined_globals"] is None
    ref = out["libre"]["refined_globals"]["parameters"]
    assert set(ref) == {"dist_delta", "dist_gamma"}
    assert ref["dist_delta"]["error"] > 0 and not ref["dist_gamma"]["at_bound"]
    assert out["libre"]["delta"] == ref["dist_delta"]["value"]
    assert out["libre"]["rms"] < 0.5 * out["fijo"]["rms"]
    # Área en mm/s (no la integral de los pesos): sin nítidos, todo es P.
    # α automático por defecto: dice qué criterio decidió; con --alpha, no.
    sel = out["fijo"]["alpha_selection"]
    assert sel["rule"] in ("corner", "discrepancy_over", "discrepancy_under")
    assert out["fijo"]["alpha"] == pytest.approx(sel["alpha"]) and sel["alpha"] > 1.0
    (fila,) = out["libre"]["area_split"]
    assert fila["name"] == "P" and fila["area_mm_s"] > 0 and fila["percent"] == 100.0
    # Razón 2-5/3-4 de un nítido (α-Fe de polvo: D23 = 2).
    proc = subprocess.run([sys.executable, str(ROOT / "fit_bhf_distribution_cli.py"),
                           str(DATA / "sintetico_dist_bhf_nitido.adt"),
                           "--out-prefix", str(tmp_path / "si"), "--bmin", "10", "--bmax", "55",
                           "--delta", "0.27", "--gamma", "0.26", "--sharp-bhf", "33",
                           "--sharp-delta", "-0.11", "--sharp-gamma", "0.14",
                           "--free", "sharp_int2"], capture_output=True, text=True, cwd=ROOT)
    assert proc.returncode == 0, proc.stderr
    si = json.loads((tmp_path / "si_summary.json").read_text(encoding="utf-8"))
    assert "sharp:0:int2_rel" in si["refined_globals"]["parameters"]
    assert abs(si["sharp_components"][0]["d23"] - 2.0) < 0.6
    # Integración por canal: llega al ajuste y queda anotada.
    proc = subprocess.run([*cmd, "--out-prefix", str(tmp_path / "cs"), "--alpha", "100",
                           "--channel-sub", "4"], capture_output=True, text=True, cwd=ROOT)
    assert proc.returncode == 0, proc.stderr
    cs = json.loads((tmp_path / "cs_summary.json").read_text(encoding="utf-8"))
    proc = subprocess.run([*cmd, "--out-prefix", str(tmp_path / "c1"), "--alpha", "100"],
                          capture_output=True, text=True, cwd=ROOT)
    c1 = json.loads((tmp_path / "c1_summary.json").read_text(encoding="utf-8"))
    assert cs["channel_sub"] == 4 and c1["channel_sub"] == 1 and cs["rms"] != c1["rms"]
    # La razón 2-5/3-4 del kernel (histograma 1D).
    proc = subprocess.run([*cmd, "--out-prefix", str(tmp_path / "d23"), "--free", "d23"],
                          capture_output=True, text=True, cwd=ROOT)
    assert proc.returncode == 0, proc.stderr
    s = json.loads((tmp_path / "d23_summary.json").read_text(encoding="utf-8"))
    d23 = s["refined_globals"]["parameters"]["dist_d23"]
    assert 0.0 <= d23["value"] <= 4.0 and s["d23"] == d23["value"]
    bad = subprocess.run([*cmd, "--out-prefix", str(tmp_path / "x"), "--free", "d23",
                          "--shape", "binomial"], capture_output=True, text=True, cwd=ROOT)
    assert bad.returncode != 0 and "d23" in bad.stderr
    bad = subprocess.run([*cmd, "--out-prefix", str(tmp_path / "x"), "--free", "bhf"],
                         capture_output=True, text=True, cwd=ROOT)
    assert bad.returncode != 0 and "--free" in bad.stderr


def test_dist_cli_2d_alpha_auto_y_barrido(tmp_path):
    """Histograma 2D: --alpha auto barre α (α_ΔEQ = α) y elige con la misma
    regla que en 1D; --scan-alpha escribe la L-curve también en 2D."""
    import numpy as np
    proc = _run_dist_cli(tmp_path, "--dist-2d",
                         "--bmin", "0", "--bmax", "6", "--nbins", "12",
                         "--qmin", "-0.5", "--qmax", "0.5", "--nbins-quad", "7",
                         "--alpha-count", "9", "--scan-alpha")
    assert proc.returncode == 0, proc.stderr
    summary = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    sel = summary["alpha_selection"]
    assert sel["rule"] in ("corner", "discrepancy_over", "discrepancy_under")
    assert summary["alpha_bhf"] == pytest.approx(sel["alpha"])
    assert summary["alpha_quad"] == pytest.approx(sel["alpha"])
    assert summary["suggested_alpha_lcurve"] == pytest.approx(sel["alpha"])
    rows = np.loadtxt(tmp_path / "out_alpha_scan.dat")
    assert rows.shape == (9, 8)
    # Con --alpha-quad dado a mano, queda fijo.
    proc = _run_dist_cli(tmp_path, "--dist-2d", "--bmin", "20", "--bmax", "40",
                         "--nbins", "11", "--qmin", "-0.5", "--qmax", "0.5",
                         "--nbins-quad", "5", "--alpha-count", "5", "--alpha-quad", "7")
    assert proc.returncode == 0, proc.stderr
    summary = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    assert summary["alpha_quad"] == pytest.approx(7.0)


def test_dist_cli_lee_sin_doblar(tmp_path):
    """OMBD y otros publican un solo barrido sin doblar o un CSV de velocidad
    y cuentas: la CLI de distribuciones lo lee como el ajuste normal
    (--fold single_sweep; el CSV con eje propio, tal cual), sin doblar ni
    recortar los bordes."""
    import numpy as np
    from mossbauer_ws5 import folded_velocity_data
    v, _y, folded, _c, _vmax, _n = folded_velocity_data(DATA / "sintetico_dist_bhf_gaussiana.adt")
    csv = tmp_path / "vel.csv"
    np.savetxt(csv, np.column_stack([v, folded]), delimiter=",",
               header="velocity_mm_s,counts", comments="")
    sweep = tmp_path / "sweep.dat"
    np.savetxt(sweep, np.round(folded).astype(int), fmt="%d")
    base = ["--nbins", "40", "--bmin", "10", "--bmax", "50", "--gamma", "0.3"]
    picos = []
    for f, extra in ((csv, []), (sweep, ["--fold", "single_sweep", "--vmax", str(float(np.max(np.abs(v))))])):
        proc = subprocess.run([sys.executable, str(ROOT / "fit_bhf_distribution_cli.py"), str(f),
                               "--out-prefix", str(tmp_path / f.stem), *base, *extra],
                              capture_output=True, text=True, cwd=ROOT)
        assert proc.returncode == 0, proc.stderr
        spec = np.loadtxt(tmp_path / f"{f.stem}_spectrum.dat")
        assert spec.shape[0] == folded.size                 # sin recortar
        assert spec[0, 0] == pytest.approx(-np.max(np.abs(v)), abs=1e-6)
        dist = np.loadtxt(tmp_path / f"{f.stem}_distribution.dat")
        picos.append(dist[int(np.argmax(dist[:, 1])), 0])
    assert picos[0] == pytest.approx(32.5, abs=1.5)
    assert picos[1] == pytest.approx(picos[0], abs=1.5)


def test_dist_cli_free_nitido_por_parametro(tmp_path):
    """--free sharp_delta,sharp_bhf refina δ y BHF del nítido y deja Γ fija
    (como los demás programas); --free sharp sigue liberando los cuatro."""
    proc = subprocess.run([sys.executable, str(ROOT / "fit_bhf_distribution_cli.py"),
                           str(DATA / "sintetico_dist_bhf_nitido.adt"),
                           "--out-prefix", str(tmp_path / "s"), "--bmin", "10", "--bmax", "55",
                           "--delta", "0.27", "--gamma", "0.26", "--sharp-bhf", "33",
                           "--sharp-delta", "-0.11", "--sharp-gamma", "0.14",
                           "--free", "sharp_delta,sharp_bhf"],
                          capture_output=True, text=True, cwd=ROOT)
    assert proc.returncode == 0, proc.stderr
    s = json.loads((tmp_path / "s_summary.json").read_text(encoding="utf-8"))
    claves = set(s["refined_globals"]["parameters"])
    assert claves == {"sharp:0:delta", "sharp:0:bhf"}
    assert s["sharp_components"][0]["gamma"] == pytest.approx(0.14)
    from fit_bhf_distribution_cli import outer_specs_for
    import argparse
    a = argparse.Namespace(free=["sharp"], dist_2d=False, pair="bhf-quad", variable="bhf")
    assert [k for k, *_ in outer_specs_for(a, [{}])] == [
        "sharp:0:delta", "sharp:0:quad", "sharp:0:bhf", "sharp:0:gamma1"]


def test_dist_cli_resumen_con_malla_convenio_y_estadistica(tmp_path):
    """Para recalcular la estadística sin suponer nada (OMBD 0.8): la malla
    explícita, el convenio de canal y σ, y χ²/ν/AIC/BIC como el discreto."""
    import numpy as np
    from core.folding import fold_noise_factor
    proc = _run_dist_cli(tmp_path, "--variable", "quad", "--nbins", "25",
                         "--delta", "0.2408", "--gamma", "0.18", "--channel-sub", "3")
    assert proc.returncode == 0, proc.stderr
    s = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    g = s["grid"]
    assert g["rule"] == "equal_bins_node_at_center" and g["n_bins"] == 25
    assert len(g["nodes"]) == 25
    assert abs(g["bin_width"] - (g["hi"] - g["lo"]) / 25) < 1e-12
    assert abs(g["nodes"][0] - (g["lo"] + g["bin_width"] / 2)) < 1e-9
    c = s["data_convention"]
    assert c["channel_model"] == "average_over_channel_width"
    assert c["channel_subdivisions"] == 3 and c["channel_quadrature"] == "gauss_legendre"
    assert c["data"] == "folded_pair_average" and c["sigma"] == "poisson_folded"
    st = s["stats"]
    for k in ("chi2", "red_chi2", "dof", "n_params", "aic", "bic"):
        assert np.isfinite(st[k]), k
    assert abs(st["dof"] + st["n_params"] - st["n_points"]) < 1e-9
    # χ² recalculado solo con los ficheros y el convenio declarado.
    v, y, fit, _r, counts = np.loadtxt(s["spectrum_file"]).T
    assert np.allclose(y * s["norm_factor"], counts)
    sig = np.sqrt(np.maximum(fold_noise_factor(s["center_internal"]) * counts / 2, 1.0))
    sig /= s["norm_factor"]
    assert abs(np.sum(((y - fit) / sig) ** 2) / st["chi2"] - 1) < 1e-5


def test_dist_cli_2d_resumen_con_mallas_y_estadistica(tmp_path):
    proc = _run_dist_cli(tmp_path, "--dist-2d", "--shape", "gaussiana",
                         "--bmin", "20", "--bmax", "40", "--nbins", "21",
                         "--qmin", "-0.5", "--qmax", "0.5", "--nbins-quad", "9")
    assert proc.returncode == 0, proc.stderr
    s = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    assert s["grid"]["x"]["n_bins"] == 21 and s["grid"]["y"]["n_bins"] == 9
    assert abs(s["grid"]["y"]["bin_width"] - 1.0 / 9) < 1e-12
    assert s["stats"]["chi2"] > 0 and "bic" in s["stats"]
    assert s["data_convention"]["channel_model"] == "value_at_channel_center"


def _q2_md_spectra(tmp_path):
    """Sintéticos de OMBD 0.8: Q2 (dos P(ΔEQ), Fe³⁺ y Fe²⁺ con δ distintos)
    y M-D (P(BHF) gaussiana + doblete paramagnético), velocidad–cuentas."""
    import numpy as np
    import mossbauer_distribution as md
    v = np.linspace(-4, 4, 256)
    c = md.parameter_grid(0, 3.5, 70)

    def g(grid, mu, s):
        w = np.exp(-0.5 * ((grid - mu) / s) ** 2)
        return w / np.trapezoid(w, grid)
    k1 = md.build_hyperfine_distribution_kernel(v, c, variable="quad", delta=0.35,
                                                gamma=0.25, bhf=0.0)
    k2 = md.build_hyperfine_distribution_kernel(v, c, variable="quad", delta=1.05,
                                                gamma=0.25, bhf=0.0)
    y0 = 1 - k1 @ (0.004 * g(c, 0.8, 0.25)) - k2 @ (0.006 * g(c, 2.1, 0.3))
    q2 = tmp_path / "q2.dat"
    np.savetxt(q2, np.column_stack([v, np.random.default_rng(1).poisson(y0 * 1e6)]))
    vb = 3 * v
    cb = md.parameter_grid(20, 40, 40)
    kb = md.build_hyperfine_distribution_kernel(vb, cb, variable="bhf", delta=0.3, gamma=0.25)
    wb = np.exp(-0.5 * ((cb - 30) / 3) ** 2)
    kd, _ = md.build_sharp_kernel(vb, [{"kind": "Doblete", "delta": 0.35, "quad": 0.7,
                                        "gamma": 0.25}])
    y1 = 1 - kb @ (0.08 * wb / wb.sum()) - kd[:, 0] * 0.03
    mdf = tmp_path / "md.dat"
    np.savetxt(mdf, np.column_stack([vb, np.random.default_rng(2).poisson(y1 * 1e6)]))
    return q2, mdf


def _dist_cli(tmp_path, data, *extra):
    cmd = [sys.executable, str(ROOT / "fit_bhf_distribution_cli.py"), str(data),
           "--out-prefix", str(tmp_path / "out"), *extra]
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    assert proc.returncode == 0, proc.stderr
    return json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))


def test_dist_cli_dos_bloques_q2(tmp_path):
    """--block: dos P(ΔEQ) con su propio δ refinado (OMBD 0.8, Q2), una
    gaussiana por bloque; nodos, momentos y áreas por bloque."""
    q2, _ = _q2_md_spectra(tmp_path)
    s = _dist_cli(tmp_path, q2, "--variable", "quad", "--shape", "gaussiana",
                  "--delta", "0.4", "--gamma", "0.25", "--bmin", "0", "--bmax", "3.5",
                  "--nbins", "35", "--block", "delta=1.0", "--free", "delta,block_delta")
    b0, b1 = s["blocks"]
    assert abs(b0["delta"] - 0.35) < 0.03 and abs(b1["delta"] - 1.05) < 0.03
    assert abs(b0["mean"] - 0.80) < 0.03 and abs(b1["mean"] - 2.10) < 0.03
    assert abs(b0["std"] - 0.25) < 0.03 and abs(b1["std"] - 0.30) < 0.03
    assert len(b0["nodes"]) == 35 and len(b1["vbf_components"]) == 1
    for b in (b0, b1):
        assert b["method"] == "parametric_covariance" and b["includes_globals"]
        assert 0 < b["mean_err"] < 0.05 and 0 < b["std_err"] < 0.05
    pct = [r["percent"] for r in s["area_split"]]
    assert abs(pct[0] - 40) < 3 and abs(pct[1] - 60) < 3
    assert s["stats"]["red_chi2"] < 1.3
    assert "block:0:delta" in s["refined_globals"]["parameters"]


def test_dist_cli_histograma_dos_bloques_con_sigma_de_momentos(tmp_path):
    q2, _ = _q2_md_spectra(tmp_path)
    s = _dist_cli(tmp_path, q2, "--variable", "quad", "--delta", "0.35", "--gamma", "0.25",
                  "--bmin", "0", "--bmax", "3.5", "--nbins", "35", "--alpha", "auto",
                  "--block", "delta=1.05", "--moment-replicas", "30")
    m = s["moments"]
    assert m["method"] == "monte_carlo_replicas" and not m["includes_globals"]
    assert 0 < m["mean_err"] < 0.1 and 0 < m["std_err"] < 0.2
    assert abs(s["blocks"][1]["mean"] - 2.1) < 0.1
    assert [r["name"] for r in s["area_split"]] == ["P", "P block 1"]
    # σ también en el bloque adicional, y su P en un .dat propio.
    b1 = s["blocks"][1]
    assert b1["method"] == "monte_carlo_replicas" and 0 < b1["mean_err"] < 0.1
    assert s["blocks"][0]["mean_err"] == m["mean_err"]
    import numpy as np
    (f,) = s["block_distribution_files"]
    x, w, _p = np.loadtxt(f).T
    assert x.size == 35 and np.allclose(w * (x[1] - x[0]), [n[1] for n in b1["nodes"]])


def test_dist_cli_doblete_nitido_md(tmp_path):
    """--sharp-doublet junto a P(BHF) (OMBD 0.8, M-D), con δ y ΔEQ del
    doblete refinados; σ de ⟨B⟩ y de la anchura con los globales."""
    _, mdf = _q2_md_spectra(tmp_path)
    s = _dist_cli(tmp_path, mdf, "--shape", "gaussiana", "--delta", "0.3", "--gamma", "0.25",
                  "--bmin", "15", "--bmax", "45", "--nbins", "30",
                  "--sharp-doublet", "0.3,0.8", "--free", "delta,sharp_delta,sharp_quad")
    (d,) = s["sharp_components"]
    assert d["kind"] == "Doblete" and d["bhf"] is None
    assert abs(d["delta"] - 0.35) < 0.03 and abs(d["quad"] - 0.70) < 0.04
    assert "sharp:0:bhf" not in s["refined_globals"]["parameters"]
    m = s["moments"]
    assert m["method"] == "parametric_covariance" and m["includes_globals"]
    assert abs(m["mean"] - 30) < 0.3 and 0 < m["mean_err"] < 0.3 and 0 < m["std_err"] < 0.3
    assert s["area_split"][1]["name"] == "sharp 1 (Doblete)"


def test_dist_cli_block_y_nitidos_validacion(tmp_path):
    for extra, msg in ((("--block", "foo=1"), "no reconocida"),
                       (("--sharp-doublet", "0.3"), "--sharp-doublet"),
                       (("--block", "delta=1", "--shape", "binomial"), "--block solo"),
                       (("--free", "block_delta"), "requiere --block")):
        proc = _run_dist_cli(tmp_path, *extra)
        assert proc.returncode != 0 and msg in proc.stderr, (extra, proc.stderr)


def test_dist_cli_delta_scan_elige_el_arranque(tmp_path):
    """--delta-scan: ajusta P en una rejilla de δ de arranque y sigue desde
    el de menor χ²; la tabla queda en el resumen (caso OMBD8-000201: un δ de
    arranque lejano dejaba el refinado en un mínimo local)."""
    proc = _run_dist_cli(tmp_path, "--variable", "quad", "--nbins", "25",
                         "--delta", "1.2", "--gamma", "0.18",
                         "--delta-scan=-0.2,1.2,15", "--free", "delta")
    assert proc.returncode == 0, proc.stderr
    s = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    ds = s["delta_scan"]
    assert ds["start_given"] == 1.2 and len(ds["rows"]) == 15
    assert ds["chosen"] == min(ds["rows"], key=lambda r: r["chi2"])["delta"]
    assert abs(s["refined_globals"]["parameters"]["dist_delta"]["value"] - 0.2408) < 0.05
    bad = _run_dist_cli(tmp_path, "--delta-scan", "1,0,5")
    assert bad.returncode != 0 and "LO < HI" in bad.stderr


def test_dist_cli_delta_scan_por_defecto_con_delta_libre(tmp_path):
    """Con --free delta el barrido va por defecto (δ₀ ± 1, 21 puntos);
    --no-delta-scan lo quita y con δ fijo nunca se toca."""
    base = ("--variable", "quad", "--nbins", "25", "--delta", "1.2", "--gamma", "0.18")
    s = json.loads((_run_dist_cli(tmp_path, *base, "--free", "delta") and
                    (tmp_path / "out_summary.json")).read_text(encoding="utf-8"))
    ds = s["delta_scan"]
    assert ds["default"] and len(ds["rows"]) == 21
    assert abs(ds["rows"][0]["delta"] - 0.2) < 1e-9 and abs(ds["rows"][-1]["delta"] - 2.2) < 1e-9
    for extra in (("--free", "delta", "--no-delta-scan"), ("--free", "gamma")):
        proc = _run_dist_cli(tmp_path, *base, *extra)
        assert proc.returncode == 0, proc.stderr
        s = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
        assert s["delta_scan"] is None
    s_fijo = s
    assert s_fijo["delta"] == 1.2


def test_dist_cli_alpha_auto_se_elige_con_los_globales_refinados(tmp_path):
    """Con --alpha auto y globales libres, α se vuelve a elegir con los
    globales ya refinados: no depende del δ de arranque (OMBD 0.8, casos
    000638/000172: el mismo ajuste final con α distinto según el arranque)."""
    alphas = []
    for d0 in ("0.0", "0.6"):
        proc = _run_dist_cli(tmp_path, "--variable", "quad", "--nbins", "25",
                             "--delta", d0, "--gamma", "0.18", "--alpha", "auto",
                             "--free", "delta")
        assert proc.returncode == 0, proc.stderr
        s = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
        sel = s["alpha_selection"]
        assert sel["chosen_at"] == "refined_globals" and "alpha_at_start" in sel
        assert s["alpha"] == pytest.approx(sel["alpha"])
        alphas.append(sel["alpha"])
    assert alphas[0] == pytest.approx(alphas[1], rel=1e-6)


def test_dist_cli_vbf_ajusta_juntos_gaussianas_y_globales(tmp_path):
    """VBF con globales libres: tras el bucle, gaussianas y globales juntos
    (vbf_joint en el resumen); el resultado final no es peor que el del bucle."""
    proc = _run_dist_cli(tmp_path, "--variable", "quad", "--shape", "vbf",
                         "--vbf-components", "1", "--nbins", "25", "--delta", "0.0",
                         "--gamma", "0.18", "--free", "delta")
    assert proc.returncode == 0, proc.stderr
    s = json.loads((tmp_path / "out_summary.json").read_text(encoding="utf-8"))
    j = s["vbf_joint"]
    assert j["kept"] in ("joint", "outer")
    assert j["chi2_final"] <= j["chi2_outer"] * (1 + 1e-9)
    assert s["refined_globals"]["parameters"]["dist_delta"]["value"] == pytest.approx(0.2408, abs=0.03)
