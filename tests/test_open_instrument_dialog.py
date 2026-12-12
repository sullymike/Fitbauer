"""Al abrir (Cargar, arrastrar, recientes): preguntar equipo y calibración."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6 import QtWidgets  # noqa: E402

import mossbauer_qt as mq  # noqa: E402
from core.instruments import CalibrationRecord, InstrumentLibrary, InstrumentProfile  # noqa: E402
from gui.open_instrument_dialog import OpenInstrumentDialog  # noqa: E402

SPECTRUM = Path("data_sample/calibration.adt")


@pytest.fixture
def win(qapp):
    w = mq.MossbauerQtWindow()
    w._set_ask_instrument_on_open(True)
    yield w
    w._set_ask_instrument_on_open(True)      # la preferencia se guarda: no contagiar
    w.mark_saved()
    w.close()
    w.deleteLater()
    qapp.processEvents()


@pytest.fixture
def lib(tmp_path):
    lib = InstrumentLibrary(tmp_path / "instr")
    lib.save(InstrumentProfile(name="Lab R", reverse_velocity=True,
                               match_name=["calibration*"]))
    lib.add_calibration("Lab R", CalibrationRecord(date=dt.date(2000, 1, 1), vmax=11.111))
    lib.save(InstrumentProfile(name="Lab S"))
    return lib


def test_dialogo_propone_el_equipo_que_reconoce(qapp, lib):
    dlg = OpenInstrumentDialog(None, SPECTRUM, lib, lib.recognize(SPECTRUM))
    assert dlg.instrument_name() == "Lab R"
    assert "11.1110" in dlg.calibration_combo.itemText(0)       # la de la regla
    assert dlg.calibration_id() is None
    dlg.instrument_combo.setCurrentIndex(0)                       # sin equipo
    assert dlg.instrument_name() is None and not dlg.calibration_combo.isEnabled()


def test_abrir_aplica_lo_elegido_y_se_puede_dejar_de_preguntar(win, lib, monkeypatch):
    monkeypatch.setattr(win, "_instrument_library", lambda: lib)
    visto = []

    def elegir(self):
        visto.append(self.instrument_name())
        self.ask_check.setChecked(False)
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(OpenInstrumentDialog, "exec", elegir)
    win._open_spectrum(SPECTRUM)
    assert visto == ["Lab R"]
    assert win.file.instrument == "Lab R"
    assert win.calib.vmax.value() == pytest.approx(11.111)
    assert win.calib.reverse_velocity.isChecked()                 # el sentido del equipo
    assert win.ask_instrument_on_open is False and not win.act_ask_instrument.isChecked()
    win._open_spectrum(SPECTRUM)                                   # ya no pregunta
    assert visto == ["Lab R"]


def test_cancelar_no_abre(win, lib, monkeypatch):
    monkeypatch.setattr(win, "_instrument_library", lambda: lib)
    monkeypatch.setattr(OpenInstrumentDialog, "exec",
                        lambda self: QtWidgets.QDialog.DialogCode.Rejected)
    antes = win.file.path
    win._open_spectrum(SPECTRUM)
    assert win.file.path == antes and win.file.instrument is None


def test_en_la_calibracion_guiada_no_pregunta(win, lib, monkeypatch):
    """Se está midiendo la calibración: se abre con el equipo que lo reconoce
    (plegado y sentido) sin preguntar."""
    monkeypatch.setattr(win, "_instrument_library", lambda: lib)
    visto = []
    monkeypatch.setattr(OpenInstrumentDialog, "exec",
                        lambda self: visto.append(1) or QtWidgets.QDialog.DialogCode.Accepted)
    win.set_calibration_guide(True)
    win._open_spectrum(SPECTRUM)
    assert visto == [] and win.file.instrument == "Lab R"
    assert win.calib.reverse_velocity.isChecked()
    win.set_calibration_guide(False)
    win._open_spectrum(SPECTRUM)
    assert visto == [1]


def test_en_el_modo_guiado_no_pregunta(win, lib, monkeypatch):
    """En el modo guiado la calibración se elige en el paso 1."""
    monkeypatch.setattr(win, "_instrument_library", lambda: lib)
    visto = []
    monkeypatch.setattr(OpenInstrumentDialog, "exec",
                        lambda self: visto.append(1) or QtWidgets.QDialog.DialogCode.Accepted)
    win.set_guided_mode(True)
    try:
        win._open_spectrum(SPECTRUM)
        assert visto == []
    finally:
        win.set_guided_mode(False)       # la preferencia se guarda
