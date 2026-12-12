"""Calibración guiada con α-Fe: núcleo (core.alpha_fe_calibration) y panel."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from core import alpha_fe_calibration as afc
from core.constants import BHF_DEFAULT_T, SEXTET_PARAM_NAMES
from core.physics import component_absorption


@pytest.fixture
def make_window(qapp):
    pytest.importorskip("PySide6")
    import mossbauer_qt as mq
    created: list = []

    def _make():
        w = mq.MossbauerQtWindow()
        created.append(w)
        return w

    yield _make
    for w in created:
        w.mark_saved()
        w.close()
        w.deleteLater()
    mq.QtCore.QCoreApplication.sendPostedEvents(None, mq.QtCore.QEvent.Type.DeferredDelete)
    qapp.processEvents()


def _espectro(kind="Sextete", f=1.0, seed=1, **over):
    v = np.linspace(-11, 11, 512)
    p = dict(delta=-0.11, quad=0.0, bhf=33.0, gamma1=0.28, gamma2=1, gamma3=1,
             depth=0.25, int1=3, int2=2, int3=1)
    p.update(over)
    y = 1 - component_absorption(v, kind, np.array([p[k] for k in SEXTET_PARAM_NAMES]))
    y = y + np.random.default_rng(seed).normal(0, 0.003, v.size)
    return v * f, y


@pytest.mark.parametrize("f", [1.0, 0.95, 1.06])
def test_reconoce_el_alfa_fe_y_da_la_vmax_nominal(f):
    """Con el eje medido con una Vmax equivocada (factor f), la nominal la
    corrige: Vmax_nominal ≈ Vmax/f (mejor que 0.1 %)."""
    c = afc.check_alpha_fe(*_espectro(f=f), vmax=10.0)
    assert c.ok and c.reason == ""
    assert c.vmax_nominal == pytest.approx(10.0 / f, rel=1e-3)
    assert c.delta == pytest.approx(-0.11, abs=0.01)
    assert len(c.lines) == 6 and max(c.ratio_errors) < afc.RATIO_TOL


def test_rechaza_lo_que_no_es_alfa_fe():
    assert afc.check_alpha_fe(*_espectro("Doblete", quad=0.8, bhf=0.0), vmax=10.0).reason \
        == "few_lines"
    # Sextete con desplazamiento cuadrupolar (p. ej. hematites): centros distintos.
    assert afc.check_alpha_fe(*_espectro(quad=-0.2, bhf=51.7), vmax=10.0).reason == "center"


def test_pasos_fijan_b_y_deq_y_solo_el_ultimo_ajusta_vmax():
    for st in afc.STEPS:
        assert st.fixed["bhf"] == BHF_DEFAULT_T and st.fixed["quad"] == 0.0
        assert "bhf" not in st.free and "quad" not in st.free
    assert [s.fit_vmax for s in afc.STEPS] == [False, False, True]
    assert afc.step("first").fixed["int1"] == 3.0 and "int1" in afc.step("relax").free


def test_panel_calibra_y_guarda_en_el_equipo(make_window, monkeypatch, tmp_path):
    """Recorrido completo en la ventana con un α-Fe y la Vmax desajustada:
    la nominal acerca, los tres ajustes llegan a la Vmax correcta con B fijo
    en 33.0 T, δ se ve respecto a la fuente mientras dura y se guarda en el
    equipo reconocido (y se aplica)."""
    from PySide6 import QtWidgets
    from core.instruments import InstrumentLibrary, InstrumentProfile
    from gui.instrument_manager import CalibrationEntryDialog
    win = make_window()
    win._load_file(Path("data_sample/calibration.adt"))
    win.act_delta_vs_alpha.setChecked(True)
    win.calib.vmax.set_value(11.5)
    win.set_calibration_guide(True)
    g = win.calibration_guide
    assert not win.delta_vs_alpha                       # δ respecto a la fuente
    g.find_sextet()
    assert g.check.ok and g.check.vmax_nominal == pytest.approx(12.0, abs=0.05)
    g.use_nominal_vmax()
    for key in ("first", "relax", "vmax"):
        g.run_step(key)
        assert key in g.results
    assert win.calib.vmax.value() == pytest.approx(12.0, abs=0.03)
    assert win.components_panels[0].params["bhf"].value() == pytest.approx(BHF_DEFAULT_T)
    assert g.results["vmax"]["red_chi2"] < 3
    assert g.btn_save_instr.isEnabled()

    lib = InstrumentLibrary(tmp_path)
    lib.save(InstrumentProfile(name="Lab Z"))
    monkeypatch.setattr(win, "_instrument_library", lambda: lib)
    win.file.instrument = "Lab Z"
    aplicada = []
    monkeypatch.setattr(win, "_apply_instrument_calibration",
                        lambda name, rid: aplicada.append((name, rid)) or True)
    monkeypatch.setattr(CalibrationEntryDialog, "exec",
                        lambda self: QtWidgets.QDialog.DialogCode.Accepted)
    g.save_to_instrument()
    recs = lib.calibrations("Lab Z")
    assert len(recs) == 1 and recs[0].vmax == pytest.approx(win.calib.vmax.value())
    assert aplicada == [("Lab Z", recs[0].id)]
    win.set_calibration_guide(False)
    assert win.delta_vs_alpha                           # se restaura
    win.act_delta_vs_alpha.setChecked(False)            # la preferencia se guarda
    assert win._main_splitter.indexOf(win._left_scroll) >= 0


def test_rotulo_de_calibracion_con_errores(make_window):
    """El rótulo de la calibración da Vmax e IS con su error si lo guarda."""
    win = make_window()
    win._load_file(Path("data_sample/calibration.adt"))
    win.calibration_info = {"source": "local", "calibration_sample": "afe",
                            "calibration_file_name": "afe.adt",
                            "velocity_calibrated": 12.0084, "isomer_shift": -0.1092,
                            "vmax_uncertainty": 0.0018, "isomer_shift_uncertainty": 0.0006,
                            "sextet_pattern": win.sextet_pattern}
    win._refresh_calib_label()
    txt = win.calib_label.text()
    assert "± 0.0018" in txt and "± 0.0006" in txt
    win.calibration_info = dict(win.calibration_info, vmax_uncertainty=None,
                                isomer_shift_uncertainty=None)
    win._refresh_calib_label()
    assert "±" not in win.calib_label.text()
