"""Regresiones de la segunda revisión externa (68afbd5): distribuciones,
integración por canal, máscaras e informes (FB-15 a FB-26).

Los casos son los del informe, con sus controles independientes (NNLS sobre
columnas construidas a mano, promedio explícito sobre el canal, traza medida
perturbando los datos).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from scipy.optimize import minimize_scalar, nnls

import mossbauer_distribution as md
from core.fit_engine import Component, FitState, fit_discrete
from core.folding import channel_step, triangular_velocity_axis

ROOT = Path(__file__).resolve().parents[1]
FIXED = ["--baseline", 1, "--no-fit-baseline", "--no-fit-slope"]


def _cli(tmp_path, tag, path, *args):
    cmd = [sys.executable, "-B", str(ROOT / "fit_bhf_distribution_cli.py"), str(path),
           "--out-prefix", str(tmp_path / tag), "--moment-replicas", "0", "--alpha", "0",
           *map(str, args)]
    p = subprocess.run(cmd, text=True, capture_output=True, timeout=180)
    assert p.returncode == 0, p.stderr[-1500:]
    return (json.loads((tmp_path / f"{tag}_summary.json").read_text()),
            np.loadtxt(tmp_path / f"{tag}_spectrum.dat"))


def _csv(path, v, y, s):
    np.savetxt(path, np.c_[v, y, np.broadcast_to(s, v.shape)], delimiter=",", fmt="%.16g")
    return path


# ── FB-16/17/18: integración por canal ──────────────────────────────────────
def test_channel_step_con_dos_ramas():
    v = triangular_velocity_axis(128, 8, 64.5)
    assert np.median(np.diff(v)) == 0.0                 # la causa del fallo
    assert channel_step(v) == pytest.approx(16 / 63)
    assert channel_step(v[64:]) == pytest.approx(16 / 63)
    assert channel_step(v[::-1][64:]) == pytest.approx(16 / 63)


@pytest.mark.parametrize("mode", ["two_branches", "single_sweep"])
def test_fb16_discreto_integra_con_dos_ramas(mode):
    v = triangular_velocity_axis(128, 8, 64.5)
    dv, h = 16 / 63, 0.1
    y = 1 - 0.05 * h / dv * (np.arctan((v - 0.1 + dv / 2) / h) - np.arctan((v - 0.1 - dv / 2) / h))
    if mode == "single_sweep":
        v, y = v[64:], y[64:]
    p = dict(baseline=1.0, slope=0.0, s1_gamma1=0.2, s1_delta=0.1, s1_depth=0.05, s1_int1=1.0)
    st = FitState(velocity=v, y_data=y, sigma_data=np.full(v.size, 2e-4), values=dict(p),
                  components=[Component(idx=1, enabled=True, kind="Singlete")],
                  fixed={k: k not in ("s1_gamma1", "s1_depth") for k in p},
                  bounds={"s1_gamma1": (0.05, 0.6), "s1_depth": (0.001, 0.2)},
                  channel_sub=8, fit_strategy="local", fold_mode=mode)
    assert fit_discrete(st).values["s1_gamma1"] == pytest.approx(0.2, abs=1e-4)


def test_fb17_kernel_de_distribucion_integra_con_dos_ramas():
    v = triangular_velocity_axis(128, 8, 64.5)
    c = np.arange(29.5, 36)
    dv = 16 / 63
    x, b = np.polynomial.legendre.leggauss(8)
    manual = sum(0.5 * q * md.build_bhf_kernel(v + 0.5 * dv * z, c, gamma=0.2) for z, q in zip(x, b))
    with md.channel_integration(8):
        K8 = md.build_bhf_kernel(v, c, gamma=0.2)
    assert np.allclose(K8, manual, atol=1e-12)


def test_fb18_le_caer_integra_sobre_el_canal():
    v = np.linspace(-8, 8, 81)
    c = np.arange(-1, 1.01, 0.25)
    kw = dict(delta=0.0, delta_slope=0.0, href=0.0, bhf=33.0, gamma=0.18, eta=0.0)
    K1 = md._lecaer_kernel(v, c, **kw)
    with md.channel_integration(8):
        K8 = md._lecaer_kernel(v, c, **kw)
    x, b = np.polynomial.legendre.leggauss(8)
    manual = sum(0.5 * q * md._lecaer_kernel(v + 0.1 * z, c, **kw) for z, q in zip(x, b))
    assert np.allclose(K8, manual, atol=1e-12)
    assert not np.allclose(K1, K8)


# ── FB-19: P(δ) y P(ΔEQ) con el Hamiltoniano ────────────────────────────────
@pytest.mark.parametrize("variable", ["delta", "quad"])
def test_fb19_kernel_aplica_el_tratamiento(variable):
    v = np.linspace(-8, 8, 121)
    c = np.arange(-0.4, 0.41, 0.2)
    K = md.build_hyperfine_distribution_kernel(
        v, c, variable=variable, quad=1.2, bhf=33, gamma=0.25, treatment="hamiltonian")
    if variable == "delta":
        ref = [md.sextet_absorption(v, delta=d, quad=1.2, bhf=33, gamma=0.25,
                                    treatment="hamiltonian") for d in c]
    else:
        ref = [md.sextet_absorption(v, delta=0.0, quad=q, bhf=33, gamma=0.25,
                                    treatment="hamiltonian") for q in c]
    assert np.allclose(K, np.column_stack(ref), atol=1e-14)
    with pytest.raises(ValueError):
        md.build_hyperfine_distribution_kernel(v, c, variable=variable, treatment="polarized")


# ── FB-15: refinado exterior ponderado ──────────────────────────────────────
def test_fb15_liberar_delta_no_empeora_el_chi2(tmp_path):
    v = np.linspace(-8, 8, 321)
    c = np.arange(29.5, 36)
    w = 0.003 * np.array([1, 2, 4, 7, 4, 2, 1])

    def K(d):
        return md.build_hyperfine_distribution_kernel(v, c, delta=d, gamma=0.3)
    y = 1 - K(0.25) @ w
    bad = v > 3.9
    y[bad] = (1 - K(0.41) @ w)[bad]
    s = np.where(bad, 0.02, 0.0003)
    path = _csv(tmp_path / "fb15.csv", v, y, s)
    opts = ["--bmin", 29, "--bmax", 36, "--nbins", 7, "--gamma", 0.3, "--delta", 0.25, *FIXED]
    free, _ = _cli(tmp_path, "free", path, *opts, "--free", "delta")
    fixed, _ = _cli(tmp_path, "fixed", path, *opts)

    def chi(d):
        return nnls(K(d) / s[:, None], (1 - y) / s)[1] ** 2
    ref = minimize_scalar(chi, method="bounded", bounds=(0.20, 0.35), options={"xatol": 1e-10})
    assert free["stats"]["chi2"] <= fixed["stats"]["chi2"] + 0.01
    assert free["delta"] == pytest.approx(ref.x, abs=1e-4)


# ── FB-20: máscara que lo excluye todo ──────────────────────────────────────
def test_fb20_mascara_sin_canales_se_rechaza():
    with pytest.raises(ValueError):
        md.apply_fit_mask(np.ones(10), np.zeros(10, dtype=bool), 10)
    keep = np.ones(10, dtype=bool)
    keep[:3] = False
    out = md.apply_fit_mask(np.ones(10), keep, 10)
    assert np.isinf(out[:3]).all() and np.isfinite(out[3:]).all()


# ── FB-21: anclaje de bordes en los grados de libertad ──────────────────────
def test_fb21_anclaje_cuenta_en_la_traza():
    v = np.linspace(-8, 8, 101)
    c = np.arange(28.5, 37)
    K = md.build_bhf_kernel(v, c, gamma=0.25)
    w = np.array([1, 2, 3, 4, 5, 4, 3, 2, 1]) * 0.003
    y = 1 - K @ w + 1e-4 * np.sin(np.arange(v.size))
    kw = dict(pmin=28, pmax=37, nbins=9, gamma=0.25, alpha=0, baseline=1.0,
              fit_baseline=False, fit_slope=False, sigma=np.full(v.size, 2e-4))
    for beta in (0.0, 1e6):
        r = md.fit_hyperfine_distribution(v, y, edge_anchor=beta, **kw)
        assert np.min(r.weights) > 0
        h, tr = 1e-6, 0.0
        for i in range(v.size):
            u = y.copy()
            u[i] += h
            tr += (md.fit_hyperfine_distribution(v, u, edge_anchor=beta, **kw).fitted_curve[i]
                   - r.fitted_curve[i]) / h
        assert r.effective_dof == pytest.approx(tr, abs=1e-3)


# ── FB-23 y FB-24: CLI ──────────────────────────────────────────────────────
def test_fb23_textura_solo_en_nitidos_sextete(tmp_path):
    v = np.linspace(-8, 8, 321)
    w = 0.002 * np.array([1, 2, 3, 2, 1])
    K = md.build_bhf_kernel(v, np.arange(20.5, 25), gamma=0.25)
    sharp = [dict(bhf=33, gamma=0.25, int2_rel=1.25),
             dict(kind="Doblete", delta=0.6, quad=1.2, gamma=0.25, int2_rel=1.0),
             dict(kind="Singlete", delta=-0.5, gamma=0.25)]
    y = 1 - K @ w - md.build_sharp_kernel(v, sharp)[0] @ np.array([0.02, 0.02, 0.01])
    path = _csv(tmp_path / "fb23.csv", v, y, 3e-4)
    r, _ = _cli(tmp_path, "sharp", path, "--bmin", 20, "--bmax", 25, "--nbins", 5,
                "--gamma", 0.25, "--sharp-bhf", 33, "--sharp-doublet", ".6,1.2,.25",
                "--sharp-singlet=-.5,.25", "--free", "sharp_int2", *FIXED)
    par = r["refined_globals"]["parameters"]
    assert list(par) == ["sharp:0:int2_rel"]
    assert r["stats"]["n_params_outer"] == 1
    assert par["sharp:0:int2_rel"]["value"] == pytest.approx(1.25, abs=1e-3)


def test_fb24_invertir_el_eje_conserva_la_normalizacion(tmp_path):
    path = ROOT / "data_sample" / "hierro_metalico_alphaFe.adt"
    center = (np.loadtxt(path).size + 1) / 2
    opts = ["--center", center, "--vmax", 12, "--nbins", 9, "--norm-percentile", 50]
    r, u = _cli(tmp_path, "direct", path, *opts)
    s, z = _cli(tmp_path, "reverse", path, *opts, "--reverse-velocity")
    assert np.allclose(z[:, 0], -u[:, 0]) and np.allclose(u[:, 4], z[:, 4])
    p50 = np.percentile(z[:, 4], 50)
    assert r["norm_factor"] == pytest.approx(p50, abs=1e-4)
    assert s["norm_factor"] == pytest.approx(p50, abs=1e-4)


# ── FB-20, FB-22, FB-25, FB-26: ventana ─────────────────────────────────────
@pytest.fixture()
def dist_win(qapp, monkeypatch):
    from PySide6 import QtWidgets
    import mossbauer_qt as mq
    notices = []

    def modal(*args, **kwargs):
        notices.append(str(args[2]) if len(args) > 2 else "")
        return QtWidgets.QMessageBox.Ok
    for k in ("warning", "critical", "question", "information"):
        monkeypatch.setattr(QtWidgets.QMessageBox, k, staticmethod(modal))
    w = mq.MossbauerQtWindow()
    w._load_file(ROOT / "data_sample" / "hierro_metalico_alphaFe.adt")
    w.mode_combo.setCurrentIndex(1)
    delivered = []
    w._show_distribution_dialog = delivered.append
    d = w.dist_panel
    for obj in (d.gamma, d.delta, d.quad, d.d23):
        obj.set_fixed(True)
    d.nbins.set_value(12)
    w._test_delivered, w._test_notices = delivered, notices
    yield w
    w._dirty = False
    w.close()
    w.deleteLater()
    mq.QtCore.QCoreApplication.sendPostedEvents(None, mq.QtCore.QEvent.Type.DeferredDelete)


def test_fb20_ventana_no_acepta_un_ajuste_sin_canales(dist_win):
    w = dist_win
    w.set_fit_mask([(-20, 20)])
    before = w.runtime_results.distribution_result
    w.on_fit()
    assert not w._test_delivered
    assert w.runtime_results.distribution_result is before
    assert w._test_notices


def test_fb22_curva_l_con_la_textura_del_ajuste(dist_win):
    from PySide6 import QtWidgets
    import gui.distribution_fit as ui
    w, d = dist_win, dist_win.dist_panel
    d.nbins.set_value(20)
    d.d23.set_value(0.5)
    with patch.object(ui, "fit_hyperfine_distribution",
                      wraps=md.fit_hyperfine_distribution) as spy, \
            patch.object(QtWidgets.QDialog, "exec", return_value=0):
        w.on_lcurve()
        scan = [c.kwargs.get("int2_rel", 1.0) for c in spy.call_args_list]
        spy.reset_mock()
        w.on_fit()
        fit = spy.call_args_list[-1].kwargs["int2_rel"]
    assert fit == pytest.approx(0.25)
    assert scan and all(s == pytest.approx(fit) for s in scan)


def test_fb25_fb26_rms_e_informe_con_la_mascara_del_ajuste(dist_win, tmp_path):
    w = dist_win
    w.set_fit_mask([(-7, -3)])
    w.on_fit()
    r = w._test_delivered[-1]
    keep = w._dist_mask_keep()
    rms_used = float(np.sqrt(np.mean(np.asarray(r.residuals)[keep] ** 2)))
    assert r.rms == pytest.approx(rms_used, rel=1e-12)                    # FB-25
    g0 = w._distribution_summary(r)["goodness"]
    assert g0["rms"] == pytest.approx(rms_used, rel=1e-12)
    rep1 = tmp_path / "antes.md"
    w._write_report(rep1)
    w.on_clear_fit_mask()
    assert w.runtime_results.distribution_result is r
    rep2 = tmp_path / "despues.md"
    w._write_report(rep2)
    g1 = w._distribution_summary(r)["goodness"]                             # FB-26
    assert g1["n_points"] == g0["n_points"] == int(keep.sum())
    assert g1["chi2"] == pytest.approx(g0["chi2"])

    def chi_line(p):
        return [ln for ln in p.read_text(encoding="utf-8").splitlines()
                if ln.startswith("| χ² |")]
    assert chi_line(rep1) == chi_line(rep2) != []
