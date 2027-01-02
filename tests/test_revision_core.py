"""Regresiones de la revisión interna de ``core/`` (tras FB-26).

1. La curva reconstruida (dibujo, exportación, RMS) es la del ajuste: perfil,
   σ de Voigt e integración por canal (``reconstruct_for_state``).
2. Integral de transmisión con el eje descendente: se convoluciona la fuente.
3. σ(Vmax) de la calibración se propaga a los errores con la Vmax fija.
4. Integración por canal con forma de onda senoidal: anchura de cada canal.
5. La detección de mínimos evalúa sus propuestas como en su ajuste.
"""
from __future__ import annotations

import numpy as np
import pytest

from core.fit_engine import Component, FitState, fit_discrete, model_for_state, model_from_values
from core.folding import channel_widths, sine_velocity_axis, symmetry_center_to_c0
from core.reconstruction import reconstruct_for_state


def _singlet_state(v, y, sigma, **kw):
    vals = dict(baseline=1.0, slope=0.0, s1_delta=0.03, s1_gamma1=0.2, s1_depth=0.07, s1_int1=1.0)
    vals.update(kw.pop("values", {}))
    return FitState(velocity=v, y_data=y, sigma_data=np.full(v.size, sigma), values=vals,
                    components=[Component(idx=1, enabled=True, kind="Singlete")],
                    fixed={k: k not in ("s1_gamma1", "s1_depth") for k in vals},
                    bounds={"s1_gamma1": (0.05, 0.9), "s1_depth": (0.001, 3.0)},
                    fit_strategy="local", **kw)


# ── 1. Curva reconstruida = modelo ajustado ─────────────────────────────────
@pytest.mark.parametrize("profile,sub", [("Voigt", 1), ("Lorentziana", 8), ("Voigt", 6)])
def test_reconstruccion_igual_al_ajuste(profile, sub):
    v = np.linspace(-4, 4, 121)
    truth = _singlet_state(v, np.ones_like(v), 5e-4, line_profile=profile, voigt_sigma=0.1,
                           channel_sub=sub, values=dict(s1_gamma1=0.16, s1_depth=0.08))
    y = model_for_state(truth, truth.values) + 5e-4 * np.sin(np.arange(v.size))
    st = _singlet_state(v, y, 5e-4, line_profile=profile, voigt_sigma=0.1, channel_sub=sub)
    r = fit_discrete(st)
    rec = reconstruct_for_state(st, y, dict(st.values, **r.values))
    assert np.sum((rec.residual / 5e-4) ** 2) == pytest.approx(r.stats["chi2"], rel=1e-9)
    assert np.allclose(rec.model, model_for_state(st, dict(st.values, **r.values)), atol=1e-14)


# ── 2. Transmisión con el eje descendente ───────────────────────────────────
def test_transmision_eje_descendente():
    v = np.linspace(-6, 6, 256)
    vals = dict(s1_delta=0.0, s1_gamma1=0.25, s1_depth=0.6, src_fwhm=0.2)
    truth = _singlet_state(v, np.ones_like(v), 1e-3, absorber_model="transmission", values=vals)
    y = model_for_state(truth, truth.values)
    out = []
    for vv, yy in ((v, y), (v[::-1], y[::-1])):
        st = _singlet_state(vv, yy, 1e-3, absorber_model="transmission",
                            values=dict(vals, s1_gamma1=0.3, s1_depth=0.5))
        out.append(fit_discrete(st).values["s1_gamma1"])
    assert out[0] == pytest.approx(0.25, abs=1e-6)
    assert out[1] == pytest.approx(0.25, abs=1e-6)


# ── 3. σ(Vmax) propagada con la Vmax fija ───────────────────────────────────
def _sextet_fit(propagate: bool, fit_velocity: bool):
    v = np.linspace(-10, 10, 256)
    vals = dict(baseline=1.0, slope=0.0, s1_delta=0.0, s1_quad=0.0, s1_bhf=33.0,
                s1_gamma1=0.25, s1_gamma2=0.25, s1_gamma3=0.25, s1_depth=0.05,
                s1_int1=3.0, s1_int2=2.0, s1_int3=1.0, vmax=10.0)
    c = [Component(idx=1, enabled=True, kind="Sextete")]
    y = model_from_values(v, vals, c) + np.random.default_rng(1).normal(0, 1e-3, v.size)
    free = {"s1_delta", "s1_depth", "baseline"} | ({"s1_bhf"} if not fit_velocity else set())
    st = FitState(velocity=v, y_data=y, sigma_data=np.full(v.size, 1e-3), values=dict(vals),
                  components=c, fixed={k: k not in free for k in vals}, bounds={},
                  fit_strategy="local", fit_velocity=fit_velocity,
                  propagate_calib=propagate, sigma_vmax=0.02)
    return fit_discrete(st)


def test_sigma_vmax_se_propaga_con_vmax_fija():
    r0, r1 = _sextet_fit(False, False), _sextet_fit(True, False)
    expected = np.hypot(r0.errors["s1_bhf"], 33.0 * 0.02 / 10.0)
    assert r1.errors["s1_bhf"] == pytest.approx(expected, rel=2e-2)
    assert r1.errors["s1_delta"] == pytest.approx(r0.errors["s1_delta"], rel=1e-3)   # δ = 0
    assert r1.stats["chi2"] == pytest.approx(r0.stats["chi2"], rel=1e-12)          # pesos iguales
    assert r1.stats.get("sigma_vmax_propagated") == 0.02


def test_sigma_vmax_no_cambia_el_ajuste_con_vmax_libre():
    r0, r1 = _sextet_fit(False, True), _sextet_fit(True, True)
    assert r1.errors["vmax"] == pytest.approx(r0.errors["vmax"], rel=1e-9)
    assert r1.stats["chi2"] == pytest.approx(r0.stats["chi2"], rel=1e-12)


# ── 4. Integración por canal con forma de onda senoidal ─────────────────────
def test_anchura_de_canal_en_seno():
    n, vmax = 512, 6.0
    c0 = symmetry_center_to_c0(n / 2 + 0.5, n)
    v = sine_velocity_axis(n, vmax, c0)
    w = channel_widths(v, "sine")
    phase = 2 * np.pi * (np.arange(1, n + 1) - c0) / n
    # Derivada local (centrada; en los dos canales de los extremos, de un lado).
    assert np.allclose(w[1:-1], (vmax * 2 * np.pi / n * np.abs(np.cos(phase)))[1:-1],
                       rtol=1e-3, atol=1e-6)
    assert np.ndim(channel_widths(np.linspace(-6, 6, 64))) == 0


def test_integracion_por_canal_en_seno_recupera_gamma():
    n, vmax = 512, 6.0
    c0 = symmetry_center_to_c0(n / 2 + 0.5, n)
    v = sine_velocity_axis(n, vmax, c0)
    comps = [Component(idx=1, enabled=True, kind="Sextete")]
    phys = dict(baseline=1.0, slope=0.0, s1_delta=0.0, s1_quad=0.0, s1_bhf=33.0,
                s1_gamma1=0.12, s1_gamma2=0.12, s1_gamma3=0.12, s1_depth=0.05,
                s1_int1=3.0, s1_int2=2.0, s1_int3=1.0)
    i = np.arange(1, n + 1, dtype=float)
    x, wq = np.polynomial.legendre.leggauss(16)
    y = sum(0.5 * q * model_from_values(vmax * np.sin(2 * np.pi * (i + 0.5 * z - c0) / n),
                                        phys, comps) for z, q in zip(x, wq))
    vals = dict(phys, s1_gamma1=0.15, vmax=vmax, center=n / 2 + 0.5)
    st = FitState(velocity=v, y_data=y, sigma_data=np.full(n, 2e-4), values=vals,
                  components=comps,
                  fixed={k: k not in ("s1_gamma1", "s1_depth") for k in vals},
                  bounds={"s1_gamma1": (0.05, 0.6), "s1_depth": (1e-3, 0.3)},
                  fit_strategy="local", channel_sub=8, drive_form="sine",
                  fold_mode="single_sweep")
    r = fit_discrete(st)
    assert r.values["s1_gamma1"] == pytest.approx(0.12, abs=1e-4)
    assert r.stats["red_chi2"] < 0.5


# ── 5. Detección: propuestas evaluadas como en su ajuste ────────────────────
def test_deteccion_evalua_con_el_perfil_del_ajuste():
    from core import component_detection as cd
    v = np.linspace(-4, 4, 121)
    base = _singlet_state(v, np.ones_like(v), 1e-3, line_profile="Voigt", voigt_sigma=0.15,
                          channel_sub=4)
    prop = cd.Proposal(origin=("test", {}), components=[(1, "Singlete", [])],
                       params={"s1_delta": 0.1, "s1_gamma1": 0.2, "s1_depth": 0.05,
                               "s1_int1": 1.0})
    prop.values = dict(base.values, s1_delta=0.1, s1_gamma1=0.2, s1_depth=0.05)
    st = cd._proposal_state(base, prop)
    st.values.update(prop.values)
    assert np.allclose(cd._fitted_model(base, prop), model_for_state(st, st.values), atol=1e-14)
    lor = model_from_values(v, st.values, st.components, [])
    assert not np.allclose(cd._fitted_model(base, prop), lor, atol=1e-6)


# ── 1 (ventana). Lo exportado es el modelo ajustado ─────────────────────────
def test_ventana_exporta_el_modelo_ajustado_con_voigt(qapp, tmp_path, monkeypatch):
    from pathlib import Path
    from PySide6 import QtWidgets
    import mossbauer_qt as mq
    for k in ("warning", "critical", "question", "information"):
        monkeypatch.setattr(QtWidgets.QMessageBox, k,
                            staticmethod(lambda *a, **kw: QtWidgets.QMessageBox.Ok))
    root = Path(__file__).resolve().parents[1]
    w = mq.MossbauerQtWindow()
    try:
        w._load_file(root / "data_sample" / "hierro_metalico_alphaFe.adt")
        w.calib._set_line_profile("Voigt")
        w.calib.voigt_sigma.set_value(0.12)
        w.channel_sub = 4
        w.on_fit()
        chi_fit = w.runtime_results.fit_result.stats["chi2"]
        out = tmp_path / "datos.tsv"
        w._write_fit_data(out)
        lines = [ln for ln in out.read_text(encoding="utf-8").splitlines()
                 if not ln.startswith("#")]
        hdr = lines[0].split("\t")
        arr = np.array([[float(x) for x in ln.split("\t")] for ln in lines[1:]])
        model = arr[:, hdr.index("model")]
        chi_tsv = float(np.sum(((w.file.y_data - model) / w.file.sigma) ** 2))
        # Solo el redondeo de los paneles separa las dos cifras (antes: 17 277 frente a 1080).
        assert chi_tsv == pytest.approx(chi_fit, rel=5e-3)
    finally:
        w._dirty = False
        w.close()
        w.deleteLater()
