"""Carga de espectros sin GUI (core.spectrum_loading): preparación y prioridad
de calibraciones, fuente única de la ventana, la serie y la sesión sin GUI."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pytest

from core.constants import convert_vmax
from core.instruments import CalibrationRecord, InstrumentLibrary, InstrumentProfile
from core.session import HeadlessSession
from core.spectrum_loading import (
    Acquisition, calibration_after_load, calibration_pattern, calibration_vmax,
    missing_calibration_reason, open_spectrum, prepare_spectrum,
)

DATA = Path(__file__).resolve().parents[1] / "data_sample"


def _counts_file(tmp_path, name="m.dat", header="Date: 2025-03-14\n"):
    c = np.random.default_rng(1).poisson(1e4, 256)
    p = tmp_path / name
    p.write_text(header + "\n".join(str(x) for x in c))
    return p


def _lib(tmp_path):
    lib = InstrumentLibrary(tmp_path / "lib")
    lib.save(InstrumentProfile(name="Lab"))
    lib.add_calibration("Lab", CalibrationRecord(date=dt.date(2025, 1, 10), vmax=10.0,
                                                 sextet_pattern="legacy", isomer_shift=-0.11))
    return lib


@pytest.mark.parametrize("acq", [Acquisition(), Acquisition(reverse=True),
                                 Acquisition(fold_mode="two_branches"),
                                 Acquisition(fold_mode="single_sweep"),
                                 Acquisition(drive_form="sine")])
def test_prepare_matches_headless(acq):
    """La preparación es la misma que la de la sesión sin GUI (y el CLI)."""
    path = DATA / "calibration.adt"
    s = HeadlessSession()
    s.model.drive_form, s.model.fold_mode = acq.drive_form, acq.fold_mode
    s.model.reverse_velocity = acq.reverse
    s.load_ws5(path, vmax=6.0)
    prep = prepare_spectrum(s.spectrum.counts, acq, 6.0)
    assert prep.center == s.spectrum.center
    np.testing.assert_array_equal(prep.y, s.spectrum.y_data)
    np.testing.assert_array_equal(prep.sigma, s.spectrum.sigma)
    np.testing.assert_array_equal(prep.velocity, s._velocity())
    assert prepare_spectrum(s.spectrum.counts, acq, None).velocity is None


def test_calibration_pattern_and_vmax():
    assert calibration_pattern(None) is None
    assert calibration_pattern({"source": "embedded"}) is None
    assert calibration_pattern({"source": "local"}) == "legacy"        # pre-v5.2.5
    assert calibration_pattern({"source": "web_api"}) == "normos"
    assert calibration_pattern({"source": "local", "sextet_pattern": "normos"}) == "normos"
    info = {"source": "local", "velocity_calibrated": 6.05}
    assert calibration_vmax(info, "normos") == convert_vmax(6.05, "legacy", "normos")
    assert calibration_vmax(info, "legacy") == 6.05
    assert calibration_vmax({"source": "embedded", "velocity_calibrated": 6.2}, "legacy") == 6.2
    assert calibration_vmax({"source": "local", "velocity_calibrated": ""}, "normos") is None
    assert calibration_vmax(None, "normos") is None


def test_open_with_instrument_and_priority(tmp_path):
    lib = _lib(tmp_path)
    path = _counts_file(tmp_path)
    fixed = {"source": "local", "velocity_calibrated": 6.0, "isomer_shift": -0.1}
    # Sin equipo: se mantiene la fijada.
    plain = open_spectrum(path)
    assert plain.choice is None and plain.calibration is None
    assert calibration_after_load(fixed, plain) is fixed
    # Con equipo y calibración aplicable: la del equipo.
    opened = open_spectrum(path, library=lib, instrument="Lab")
    assert opened.calibration["source"] == "instrument"
    assert opened.calibration["measurement_date"] == "2025-03-14"
    assert calibration_after_load(fixed, opened) is opened.calibration
    # Sin calibración aplicable (medida anterior): la fijada, con su motivo.
    old = open_spectrum(_counts_file(tmp_path, "o.dat", "Date: 2024-01-01\n"),
                        library=lib, instrument="Lab")
    assert old.calibration is None and missing_calibration_reason(old.choice) == "none_before"
    assert calibration_after_load(fixed, old) is fixed
    # Los tres motivos de «sin calibración».
    from core.instruments import CalibrationChoice
    assert missing_calibration_reason(CalibrationChoice(None, rule="latest")) == "none"
    assert missing_calibration_reason(CalibrationChoice(None, rule="manual")) == "none"
    assert missing_calibration_reason(CalibrationChoice(None)) == "no_date"


def test_velocity_file_brings_its_own_calibration(tmp_path):
    p = tmp_path / "v.csv"
    v = np.linspace(-6.2, 6.2, 101)
    p.write_text("\n".join(f"{x:.5f}\t{1 - 0.01 * np.exp(-x * x):.6f}" for x in v))
    opened = open_spectrum(p, library=_lib(tmp_path), instrument="Lab")
    assert opened.has_velocity_axis and opened.choice is None
    assert opened.file_vmax == pytest.approx(6.2)
    info = calibration_after_load({"source": "local", "isomer_shift": -0.1,
                                   "velocity_calibrated": 6.0}, opened)
    assert info["source"] == "embedded" and info["isomer_shift"] == -0.1
    assert calibration_vmax(info, "legacy") == pytest.approx(6.2)
    # Es solo de ese fichero: unas cuentas abiertas después recuperan la fijada,
    # también tras varios procesados seguidos.
    counts = open_spectrum(_counts_file(tmp_path))
    assert calibration_after_load(info, counts)["velocity_calibrated"] == 6.0
    info2 = calibration_after_load(info, opened)
    assert calibration_after_load(info2, counts)["velocity_calibrated"] == 6.0
    # Sin calibración fijada detrás: ninguna, y la Vmax de antes en replaced_vmax.
    bare = calibration_after_load(None, opened, vmax_before=5.5)
    assert bare["replaced_vmax"] == 5.5
    assert calibration_after_load(bare, counts) is None
    assert calibration_after_load(bare, opened)["replaced_vmax"] == 5.5


def test_open_rejects_channel_data_that_are_not_counts(tmp_path):
    """Por canales solo valen cuentas (una transmisión por canal no se dobla)."""
    p = tmp_path / "t.dat"
    p.write_text("\n".join(f"{1 - 0.01 * np.sin(i):.6f}" for i in range(256)))
    with pytest.raises(ValueError):
        open_spectrum(p)


def _with_res(tmp_path, name, n, pfp):
    c = np.random.default_rng(2).poisson(1e4, n)
    p = tmp_path / f"{name}.MOS"
    p.write_text("\n".join(str(x) for x in c))
    (tmp_path / f"{name}.RES").write_text(f" Final folding point = {pfp}\n")
    return p, c


def test_normos_fold_point_only_if_plausible(tmp_path):
    """El «Final folding point» de un .RES de NORMOS se usa (ventana y CLI) solo
    si cae en N/2 ± margen: hay .RES con 0 y, en 1024 canales, la regla
    ≥ 400 → ÷2 lo partía (512.5 → 256.25)."""
    from core.spectrum_loading import file_fold_center, initial_fold_center
    acq = Acquisition()
    good, c = _with_res(tmp_path, "good", 512, 256.75)
    assert file_fold_center(good, acq, 512) == 256.75
    assert initial_fold_center(c, acq, good) == 256.75
    assert file_fold_center(good, Acquisition(fold_mode="single_sweep"), 512) is None
    assert file_fold_center(good, Acquisition(drive_form="sine"), 512) is None
    zero, c0 = _with_res(tmp_path, "zero", 512, 0.0)
    assert file_fold_center(zero, acq, 512) is None
    assert initial_fold_center(c0, acq, zero) != 0.0
    big, cb = _with_res(tmp_path, "big", 1024, 512.5)
    assert file_fold_center(big, acq, 1024) is None
    assert 492 <= initial_fold_center(cb, acq, big) <= 532
    # La sesión sin GUI (CLI) usa la misma regla.
    for p, expected in ((good, 256.75), (zero, None), (big, None)):
        s = HeadlessSession()
        s.load_ws5(p, vmax=6.0)
        if expected is None:
            assert s.spectrum.center > 100
        else:
            assert s.spectrum.center == expected


def _doublet_fit(depths, start_depth, soft=True, strategy=None, no_soft=False):
    """Ajusta un espectro sintético de dobletes (sin ruido salvo uno leve)."""
    import dataclasses
    from core.fit_engine import fit_discrete, model_from_values
    from core.session import ModelState
    n = len(depths)
    ms = ModelState.defaults(n)
    for i, d in enumerate(depths, 1):
        ms.sextet_enabled[i] = True
        ms.component_kind[i] = "Doblete"
        ms.vars.update({f"s{i}_delta": 0.3 + 0.5 * i, f"s{i}_quad": 0.6 + 0.4 * i,
                        f"s{i}_gamma1": 0.30, f"s{i}_depth": d})
        ms.fixed[f"s{i}_quad"] = False
    v = np.linspace(-4, 4, 256)
    st = ms.build_fit_state(velocity=v, y_data=np.ones(256), sigma_data=np.full(256, 0.003),
                            counts=None, norm_factor=1.0)
    y = model_from_values(v, st.values, st.components, st.constraints, bounds=st.bounds)
    y = y + 0.003 * np.random.default_rng(1).standard_normal(y.size)
    values = dict(st.values)
    for i in range(1, n + 1):
        values[f"s{i}_depth"] = start_depth
        values[f"s{i}_gamma1"] = 0.35
    st = dataclasses.replace(st, y_data=y, values=values)
    if strategy:
        st = dataclasses.replace(st, fit_strategy=strategy)
    if no_soft:    # sin cotas blandas: la dura (1) desde el principio
        st = dataclasses.replace(st, soft_bounds={})
    if not soft:   # como antes: cota dura 0.30 y sin cotas blandas
        st = dataclasses.replace(st, soft_bounds={}, bounds={
            **st.bounds, **{f"s{i}_depth": (0.0, 0.30) for i in range(1, n + 1)}})
    return fit_discrete(st)


def test_deep_doublet_is_not_capped():
    """Un doblete con líneas del 40 % se ajusta sin topar con 0.30 (la cota
    blanda se suelta): antes Γ se ensanchaba para compensar."""
    from core.params import COMPONENT_FIT_BOUNDS
    assert COMPONENT_FIT_BOUNDS["depth"][1] >= 1.0
    r = _doublet_fit([0.40], start_depth=0.10)
    # Doblete asimétrico: (ΔEQ, int2) ≡ (−ΔEQ, 1/int2) con depth reescalada;
    # las dos ramas dan las mismas líneas (alturas 0.40 y 0.80).
    v = r.values
    alturas = sorted([v["s1_depth"], v["s1_depth"] * v["s1_int2"]])
    assert abs(alturas[0] - 0.40) < 0.01 and abs(alturas[1] - 0.80) < 0.02
    assert abs(v["s1_gamma1"] - 0.30) < 0.005
    assert r.bound_releases == ["s1_depth"] or max(alturas) > 0.30


def test_soltar_la_cota_blanda_no_cuenta_como_arranque():
    """Local con un doblete del 40 % que parte de 0.10: un único punto de
    partida; el reajuste con la cota dura va en ``bound_releases``, no en
    ``n_starts`` ni en ``starts`` (antes salía n_starts = 2)."""
    r = _doublet_fit([0.40], start_depth=0.10, strategy="local")
    assert abs(r.values["s1_depth"] - 0.40) < 0.01
    assert r.n_starts == 1
    assert r.bound_releases == ["s1_depth"]
    assert [s_["label"] for s_ in r.starts] == ["local"]
    poco = _doublet_fit([0.05], start_depth=0.04, strategy="local")
    assert poco.n_starts == 1 and poco.bound_releases == []


def test_shallow_fit_unchanged_by_soft_depth_bound():
    """Si ninguna profundidad toca 0.30, el ajuste es idéntico al de la cota
    dura antigua: la cota de 1 no cambia el multiarranque ni el TRF (banco
    NORMOS, D1_n05 pasaba de χ²ᵣ 0.05 a 0.91)."""
    a = _doublet_fit([0.05, 0.03, 0.02], start_depth=0.04)
    b = _doublet_fit([0.05, 0.03, 0.02], start_depth=0.04, soft=False)
    for k in a.free_keys:
        assert a.values[k] == b.values[k], k


def test_resolve_moved_session_spectrum(tmp_path):
    from core.spectrum_loading import resolve_session_spectrum
    sess = tmp_path / "s_session.json"
    (tmp_path / "cal.adt").write_text("1\n")
    assert resolve_session_spectrum("/otro/ordenador/CAL.ADT", sess) == tmp_path / "cal.adt"
    assert resolve_session_spectrum("cal.adt", sess) == tmp_path / "cal.adt"
    assert resolve_session_spectrum(str(tmp_path / "cal.adt"), sess) == tmp_path / "cal.adt"
    assert resolve_session_spectrum("/otro/nada.adt", sess) is None
    assert resolve_session_spectrum(None, sess) is None



def test_sin_cotas_blandas_desde_el_modelo():
    """``soft_bounds: false`` (plantilla, sesión o --no-soft-bounds): el ajuste
    usa directamente la cota dura y no hay nada que soltar."""
    from core.session import ModelState
    kw = dict(velocity=np.linspace(-4, 4, 64), y_data=np.ones(64),
              sigma_data=np.full(64, 0.01), counts=None, norm_factor=1.0)
    ms = ModelState.defaults(1)
    ms.sextet_enabled[1] = True
    assert "s1_depth" in ms.build_fit_state(**kw).soft_bounds
    ms2 = ModelState.defaults(1)
    ms2.apply_template({**ms.to_model_state_dict(), "soft_bounds": False})
    assert ms2.soft_bounds is False
    assert ms2.to_model_state_dict()["soft_bounds"] is False
    assert ms2.build_fit_state(**kw).soft_bounds == {}


def test_doblete_profundo_sin_cotas_blandas_no_suelta_nada():
    con = _doublet_fit([0.40], start_depth=0.10, strategy="local")
    sin = _doublet_fit([0.40], start_depth=0.10, strategy="local", no_soft=True)
    assert con.bound_releases == ["s1_depth"] and sin.bound_releases == []
    assert abs(sin.values["s1_depth"] - con.values["s1_depth"]) < 1e-3


def test_limites_del_ordenador_no_quitan_la_cota_blanda():
    """Cambiar los límites de la profundidad en Límites de parámetros… solo
    cambia la cota dura: la blanda sigue (antes se quitaba y la misma sesión
    ajustaba distinto en la ventana y en el CLI). Las cotas propias de la
    componente sí son duras y la quitan."""
    from core.session import ModelState
    kw = dict(velocity=np.linspace(-4, 4, 64), y_data=np.ones(64),
              sigma_data=np.full(64, 0.01), counts=None, norm_factor=1.0)
    ms = ModelState.defaults(1)
    ms.sextet_enabled[1] = True
    ms.general_bounds = {"depth": (None, 2.0)}
    st = ms.build_fit_state(**kw)
    assert st.bounds["s1_depth"] == (0.0, 2.0)
    assert st.soft_bounds["s1_depth"] == (0.0, 0.30)
    ms.user_bounds = {"s1_depth": (None, 0.8)}
    assert "s1_depth" not in ms.build_fit_state(**kw).soft_bounds
