"""Regresiones de la revisión externa de la 6.2.0 (f51ec6b).

Un test por incidencia arreglada (FB-01 a FB-12). Los datos son los mismos del
informe: el FLD de 512 puntos de ``test_velocity_axis_headless.py`` (eje
sinusoidal ordenado, BHF verdadero 26,4 T) y un singlete exacto de 81 puntos.
"""
from __future__ import annotations

import copy
import json

import numpy as np
import pytest

from core.session import HeadlessSession
from tests.test_velocity_axis_headless import B_TRUE, _model_state, _spectrum


def _write_fld(path, v, y):
    path.write_text(f" {v.size} \n" + "".join(f"{a:.6f}\t{b:.6f}\n" for a, b in zip(v, y)))
    return path


@pytest.fixture()
def fld(tmp_path):
    v, y = _spectrum()
    return _write_fld(tmp_path / "lamina.fld", v, y)


def _fit(path, **over):
    s = HeadlessSession()
    m = _model_state()
    m.update(over)
    s.apply_template_model_state(m)
    s.load_ws5(path)
    return s, s.run_fit()


# ── Eje propio: forma de onda, plegado, pesos (FB-02, 07, 08) ───────────────
def test_fb02_eje_propio_no_depende_de_la_forma_de_onda(fld):
    _, tri = _fit(fld, drive_form="triangular")
    _, sin = _fit(fld, drive_form="sine")
    assert abs(sin["values"]["s1_bhf"] - B_TRUE) < 0.05
    assert sin["values"]["s1_bhf"] == pytest.approx(tri["values"]["s1_bhf"], abs=1e-6)
    assert sin["stats"]["red_chi2"] == pytest.approx(tri["stats"]["red_chi2"], rel=1e-6)


def test_fb07_poisson_en_eje_propio_sin_promedio_de_dos_canales(fld):
    _, fold = _fit(fld, likelihood="poisson", fold_mode="fold")
    _, single = _fit(fld, likelihood="poisson", fold_mode="single_sweep")
    assert fold["stats"]["red_chi2"] == pytest.approx(single["stats"]["red_chi2"], rel=1e-6)
    assert fold["errors"]["s1_bhf"] == pytest.approx(single["errors"]["s1_bhf"], rel=1e-6)


def test_fb07_plegado_triangular_real_sigue_promediando():
    from core.folding import is_pair_averaged
    assert is_pair_averaged("fold", "triangular")


def test_fb08_transmision_usa_la_sigma_de_la_columna(tmp_path):
    v, c = _spectrum()
    rows = []
    for k in (1, 2):
        p = tmp_path / f"transmision_{k}.dat"
        p.write_text("".join(f"{a:.6f}\t{b / 7e5:.9g}\t{k * np.sqrt(b) / 7e5:.9g}\n"
                             for a, b in zip(v, c)))
        rows.append(p)
    res = {}
    for k, p in zip((1, 2), rows):
        for lik in ("poisson", "gauss"):
            s, r = _fit(p, likelihood=lik, fold_mode="single_sweep")
            assert not s.spectrum.is_counts
            assert s.build_fit_state().likelihood == "gauss"
            res[(k, lik)] = r
    for k in (1, 2):
        assert res[(k, "poisson")]["stats"]["red_chi2"] == pytest.approx(
            res[(k, "gauss")]["stats"]["red_chi2"], rel=1e-6)
    assert res[(2, "gauss")]["stats"]["red_chi2"] == pytest.approx(
        res[(1, "gauss")]["stats"]["red_chi2"] / 4, rel=1e-3)
    assert res[(2, "gauss")]["errors"]["s1_bhf"] == pytest.approx(
        2 * res[(1, "gauss")]["errors"]["s1_bhf"], rel=1e-3)


# ── Serie: Vmax y calibración (FB-03, FB-06) ────────────────────────────────
def _fixed_template(**over):
    m = _model_state()
    m.update(fit_velocity=False, fit_center=False)
    m.update(over)
    return m


def test_fb03_la_vmax_de_un_fld_no_pasa_al_fichero_siguiente(fld, tmp_path):
    import shutil
    from pathlib import Path
    raw = tmp_path / "hematita.adt"
    shutil.copy(Path(__file__).resolve().parents[1] / "data_sample/hematita_Fe2O3.adt", raw)
    out = []
    for files in ([raw], [fld, fld, raw]):
        s = HeadlessSession()
        s.apply_template_model_state(_fixed_template())
        rows, _ = s.fit_series(files, chain="template")
        out.append((rows[-1]["values"].get("vmax", s.model.vars["vmax"]),
                    float(np.max(np.abs(s._velocity())))))
    assert out[0] == pytest.approx(out[1])
    assert out[1][0] == pytest.approx(10.0)


def test_fb06_la_serie_no_ajusta_la_vmax_de_un_eje_propio(fld):
    tpl = _fixed_template(fit_velocity=True)
    tpl["vars"] = dict(tpl["vars"], s1_bhf=26.0)
    tpl["fixed"] = dict(tpl["fixed"], s1_bhf=True)
    s = HeadlessSession()
    s.apply_template_model_state(copy.deepcopy(tpl))
    s.load_ws5(fld)
    one = s.run_fit()
    s2 = HeadlessSession()
    s2.apply_template_model_state(copy.deepcopy(tpl))
    rows, _ = s2.fit_series([fld, fld], chain="template")
    row = rows[0]
    assert row["stats"]["n_params"] == one["stats"]["n_params"]
    assert row["stats"]["red_chi2"] == pytest.approx(one["stats"]["red_chi2"], rel=1e-6)
    assert row["values"]["vmax"] == pytest.approx(float(np.max(np.abs(_spectrum()[0]))))


# ── Sesión sin el espectro original (FB-05) ─────────────────────────────────
def test_fb05_sesion_del_cli_conserva_el_eje_propio(fld):
    from gui.state import ProjectState
    s, _ = _fit(fld)
    payload = s.session_payload()
    assert payload["y_kind"] == "counts" and len(payload["sigma"]) == 512
    sp = ProjectState.from_session_payload(payload).spectrum
    assert sp.counts is None
    assert np.array_equal(np.asarray(sp.velocity), _spectrum()[0])
    assert np.array_equal(np.asarray(sp.intensity), _spectrum()[1])


def test_fb05_sesion_antigua_de_cuentas_sin_eje():
    from gui.state import ProjectState
    payload = {"file_path": None, "counts": [1.0] * 512, "model_state": {}}
    sp = ProjectState.from_session_payload(payload).spectrum
    assert sp.velocity is None and sp.counts is not None and len(sp.counts) == 512


# ── CLI: salidas que pisan entradas (FB-09) y metadatos (FB-12) ─────────────
def test_fb09_el_cli_no_pisa_entradas_con_series_ni_table(fld, tmp_path, capsys):
    import mossbauer_fit_cli as cli
    tpl = tmp_path / "copia.json"
    tpl.write_text(json.dumps({"model_state": _model_state()}))
    a = _write_fld(tmp_path / "muestra_77K.adt", *_spectrum())
    b = _write_fld(tmp_path / "muestra_RT.adt", *_spectrum())
    before = {p: p.read_bytes() for p in (tpl, a, b)}
    for extra in (["--series", str(tpl)], ["--table", str(b)],
                  ["--series", str(tmp_path / "x.json"), "--table", str(tmp_path / "x.json")]):
        rc = cli.main(["--template", str(tpl), "--spectrum", str(a), str(b),
                       "--out", str(tmp_path / "batch.json"), "--quiet", *extra])
        assert rc == 2
        assert "FAIL" in capsys.readouterr().err
    assert all(p.read_bytes() == before[p] for p in before)
    assert not (tmp_path / "batch.json").exists()


def test_fb12_alternativa_sin_captura():
    from core.batch_fit import extract_metadata
    pat = r"(?P<v>\d+)K|RT"
    assert extract_metadata("muestra_77K.adt", pat) == 77.0
    assert extract_metadata("muestra_RT.adt", pat) == "RT"
    assert extract_metadata("muestra_RT.adt", r"(\d+)?RT") == "RT"
    assert extract_metadata("muestra_x.adt", pat) is None


# ── Áreas con el convenio del modelo (FB-01) ────────────────────────────────
@pytest.mark.parametrize("conv", ["area", "depth"])
def test_fb01_areas_con_el_convenio_del_modelo(conv):
    from core.batch_fit import component_areas
    from core.physics import doublet_absorption, intensity_convention
    from core.session import ModelState
    v = np.linspace(-6, 6, 601)
    m = ModelState.defaults(2)
    m.intensity_convention = conv
    vals = {"baseline": 1.0, "slope": 0.0}
    for i, d, g in [(1, -1.0, 2.0), (2, 1.0, 1.0)]:
        m.component_kind[i] = "Doblete"
        m.sextet_enabled[i] = True
        vals.update({f"s{i}_{k}": x for k, x in dict(
            delta=d, quad=0.8, gamma1=0.3, gamma2=g, depth=0.05, int1=1.0, int2=1.0).items()})
    m.vars.update(vals)
    with intensity_convention(conv):
        ref = component_areas(m, vals, v)
    # Con otro convenio global fuera, el resultado no cambia.
    other = "depth" if conv == "area" else "area"
    with intensity_convention(other):
        got = component_areas(m, vals, v)
    assert got[1]["pct"] == pytest.approx(ref[1]["pct"], abs=1e-9)
    if conv == "area":
        assert abs(got[1]["pct"] - 50.0) < 0.1


# ── Bootstrap y perfil (FB-10, FB-11) ───────────────────────────────────────
def _singlet_state(profile="Lorentziana", channel_sub=1, voigt_sigma=0.05):
    from core.fit_engine import Component, FitState, model_from_values
    from core.physics import line_profile
    v = np.linspace(-4, 4, 81)
    c = [Component(idx=1, enabled=True, kind="Singlete")]
    vals = dict(baseline=1.0, slope=0.0, s1_delta=0.03, s1_gamma1=0.16,
                s1_depth=0.08, s1_int1=1.0)
    with line_profile(profile, voigt_sigma):
        y = model_from_values(v, vals, c, channel_sub=channel_sub)
    free = ("s1_gamma1", "s1_depth")
    return FitState(velocity=v, y_data=y, sigma_data=np.full_like(v, 5e-4), values=vals,
                    components=c, bounds={"s1_gamma1": (0.05, 0.6), "s1_depth": (0.001, 0.2)},
                    fixed={k: k not in free for k in vals}, fit_strategy="local",
                    channel_sub=channel_sub, line_profile=profile, voigt_sigma=voigt_sigma)


def test_fb10_bootstrap_voigt_no_depende_del_perfil_global():
    from core.fit_engine import bootstrap_errors, fit_discrete
    from core.physics import line_profile
    st = _singlet_state("Voigt", voigt_sigma=0.10)
    base = fit_discrete(st)
    means = {}
    for g in ("Lorentziana", "Voigt"):
        with line_profile(g, 0.10):
            bs = bootstrap_errors(st, base=base, n_rep=10, seed=12)
        means[g] = float(np.mean(bs.samples["s1_gamma1"]))
    assert means["Lorentziana"] == pytest.approx(means["Voigt"], abs=1e-9)
    assert abs(means["Voigt"] - 0.16) < 0.005


@pytest.mark.parametrize("order", [1, 6])
def test_fb11_perfil_conserva_la_integracion_por_canal(order):
    from core.fit_engine import _replica_state, fit_discrete, profile_likelihood
    st = _singlet_state(channel_sub=order)
    base = fit_discrete(st)
    assert _replica_state(st, base.values, st.y_data, st.sigma_data).channel_sub == order
    r = profile_likelihood(st, base=base, points_per_side=3)["s1_gamma1"]
    i = int(np.argmin(np.abs(np.asarray(r["scan_values"]) - r["best"])))
    assert abs(r["d_chi2"][i]) < 0.01
    assert r["minus_1s"] is not None and r["plus_1s"] is not None


# ── Ventana: trabajo sin guardar y sesión sin original (FB-04, FB-05) ───────
@pytest.fixture()
def win(qapp, monkeypatch, tmp_path):
    from PySide6 import QtWidgets
    import mossbauer_qt as mq
    asked = []

    def _question(*a, **k):
        asked.append(a[1:3])
        return QtWidgets.QMessageBox.Cancel
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", staticmethod(_question))
    for n in ("information", "warning", "critical"):
        monkeypatch.setattr(QtWidgets.QMessageBox, n,
                            staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Ok))
    made = []

    def _make():
        w = mq.MossbauerQtWindow()
        made.append(w)
        return w
    _make.asked = asked
    yield _make
    for w in made:
        w._dirty = False
        w.close()
        w.deleteLater()
    mq.QtCore.QCoreApplication.sendPostedEvents(None, mq.QtCore.QEvent.Type.DeferredDelete)


def test_fb04_eje_propio_cuenta_como_trabajo_sin_guardar(win, fld):
    w = win()
    w._load_file(fld)
    assert w.file.counts is None and w.file.y_data.size == 512
    w._dirty = True
    assert w.has_unsaved_work()
    w._autosave_now()
    assert w._recovery_path.exists()
    assert not w.confirm_discard()          # Cancelar: no se cierra
    assert win.asked


def test_fb05_sesion_de_la_ventana_sin_el_original(win, fld, tmp_path):
    w = win()
    w._load_file(fld)
    ses = tmp_path / "ses.json"
    w._write_session(ses)
    fld.rename(tmp_path / "lamina.offline")
    w2 = win()
    assert w2.load_session_file(ses)
    assert w2.file.counts is None
    assert np.array_equal(w2.file.velocity, _spectrum()[0])
    assert np.allclose(w2.file.folded, _spectrum()[1])
    assert np.allclose(w2.file.sigma, w.file.sigma)


def test_fb02_ventana_con_seno_usa_el_eje_del_fichero(win, fld):
    w = win()
    w.calib.set_drive_form("sine")
    w._load_file(fld)
    st = w._build_state()
    assert st.drive_form == "triangular" and st.fold_mode == "single_sweep"
    assert not st.fit_velocity and not st.fit_center


# ── Grados de libertad con globales libres (FB-13) ──────────────────────────
def _masked_voigt(mask, fit_sigma=True):
    from tests.test_fit_mask import _synthetic
    st = _synthetic()
    st.values["voigt_sigma"] = 0.05
    st.line_profile = "Voigt"
    st.fit_sigma = fit_sigma
    st.fit_mask = mask
    return st


def test_fb13_sigma_voigt_libre_cuenta_como_parametro():
    from core.fit_engine import fit_discrete, fit_kept_channels
    st = _masked_voigt([(-9, -0.01), (0.37, 9)])
    assert int(fit_kept_channels(st).sum()) == 6
    with pytest.raises(ValueError):
        fit_discrete(st)          # 6 canales para 6 parámetros: sin grados de libertad


@pytest.mark.parametrize("mask,fit_sigma", [
    ([(-9, -0.08), (0.37, 9)], True),     # un canal más: 7 − 6 = 1
    ([(-9, -0.01), (0.37, 9)], False),    # σ fija: 6 − 5 = 1
])
def test_fb13_el_limite_deja_un_grado_de_libertad(mask, fit_sigma):
    from core.fit_engine import fit_discrete, fit_kept_channels
    st = _masked_voigt(mask, fit_sigma)
    r = fit_discrete(st)
    n_used = int(fit_kept_channels(st).sum())
    assert r.stats["dof"] == n_used - r.stats["n_params"] == 1


# ── Perfil con un solo parámetro libre (FB-14) ──────────────────────────────
def test_fb14_perfil_con_un_solo_parametro_libre():
    from core.fit_engine import fit_discrete, profile_likelihood
    st = _singlet_state()
    st.fixed = {k: k != "baseline" for k in st.values}
    st.bounds = {"baseline": (0.9, 1.1)}
    base = fit_discrete(st)
    r = profile_likelihood(st, base=base)["baseline"]
    s = 5e-4 / 9                                   # σ analítica: 81 puntos
    d = np.asarray(r["d_chi2"])
    assert np.all(np.isfinite(d))
    ref = 81 * ((np.asarray(r["scan_values"]) - 1.0) / 5e-4) ** 2
    assert d == pytest.approx(ref, abs=1e-6)
    for k, m in (("minus_1s", 1), ("plus_1s", 1), ("minus_2s", 2), ("plus_2s", 2)):
        assert r[k] == pytest.approx(m * s, rel=1e-3)


# ── Seguimiento de adc768b: FB-03 con equipo y FB-05 al reajustar ───────────
@pytest.mark.parametrize("instrument,expected", [(None, 10.0), ("SinCal", 10.0),
                                                 ("ConCal", 11.5)])
@pytest.mark.parametrize("n_fld", [0, 1, 2])
def test_fb03_vmax_tras_fld_con_y_sin_equipo(fld, tmp_path, instrument, expected, n_fld):
    import datetime as dt
    import shutil
    from pathlib import Path
    from core.instruments import CalibrationRecord, InstrumentLibrary, InstrumentProfile
    raw = tmp_path / "hematita_Fe2O3.adt"
    shutil.copy(Path(__file__).resolve().parents[1] / "data_sample" / raw.name, raw)
    lib = InstrumentLibrary(tmp_path / "equipos")
    for key in ("SinCal", "ConCal"):
        lib.save(InstrumentProfile(key, calibration_rule="latest"))
    lib.add_calibration("ConCal", CalibrationRecord(date=dt.date(2021, 1, 1), vmax=11.5))
    s = HeadlessSession()
    s.apply_template_model_state(_fixed_template())
    if instrument:
        s.use_instrument(instrument, lib)
    for _ in range(n_fld):
        s.load_ws5(fld)
    s.load_ws5(raw)
    assert s.model.vars["vmax"] == pytest.approx(expected, abs=1e-6)
    assert float(np.max(np.abs(s._velocity()))) == pytest.approx(expected, abs=1e-6)
    if instrument == "SinCal":
        assert "has no calibrations" in (s.calibration_warning or "")


@pytest.mark.parametrize("with_original", [False, True])
@pytest.mark.parametrize("fit_velocity", [True, False])
def test_fb05_sesion_del_cli_se_reajusta_en_la_ventana(win, fld, tmp_path,
                                                       with_original, fit_velocity):
    from mossbauer_fit_cli import fit_spectrum
    tpl = tmp_path / "plantilla.json"
    tpl.write_text(json.dumps({"model_state": _model_state()}))
    fit_spectrum(tpl, fld, tmp_path / "fit.json")
    caso = json.loads((tmp_path / "fit.json").read_text())
    caso["model_state"]["fit_velocity"] = fit_velocity
    if not with_original:
        fld.rename(tmp_path / "lamina.offline")
    ses = tmp_path / "caso.json"
    ses.write_text(json.dumps(caso))
    w = win()
    assert w.load_session_file(ses)
    assert w.file.velocity.size == 512 and w._has_own_velocity_axis()
    assert not w.calib.fit_velocity.isChecked() and not w.calib.fit_velocity.isEnabled()
    assert not w.calib.fit_center.isChecked() and not w.calib.fit_center.isEnabled()
    before = w.runtime_results.fit_result
    win.asked.clear()
    w.on_fit()
    assert w.runtime_results.fit_result is not None
    assert w.runtime_results.fit_result is not before
    assert abs(w.runtime_results.fit_result.values["s1_bhf"] - B_TRUE) < 0.05


def test_fb05_cuentas_por_canal_siguen_pidiendo_bhf_fijo(win, monkeypatch):
    from pathlib import Path
    from PySide6 import QtWidgets
    w = win()
    w._load_file(Path(__file__).resolve().parents[1] / "data_sample" / "hematita_Fe2O3.adt")
    assert w.file.counts is not None
    w.calib.fit_velocity.blockSignals(True)
    w.calib.fit_velocity.setChecked(True)
    w.calib.fit_velocity.blockSignals(False)
    if all(w._active_bhf_fixed_flags()):
        pytest.skip("la plantilla por defecto trae BHF fijo")
    warned = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning",
                        staticmethod(lambda *a, **k: warned.append(a[1:3])))
    before = w.runtime_results.fit_result
    w.on_fit()
    assert warned and w.runtime_results.fit_result is before
