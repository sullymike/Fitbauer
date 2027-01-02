"""Al abrir (Cargar, arrastrar, recientes): preguntar equipo y calibración."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6 import QtWidgets  # noqa: E402

import mossbauer_qt as mq  # noqa: E402
import numpy as np  # noqa: E402

from core.instruments import CalibrationRecord, InstrumentLibrary, InstrumentProfile  # noqa: E402
from mossbauer_i18n import tr  # noqa: E402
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
    assert win.ask_instrument_on_open is False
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


# ── Datos de la calibración a la vista y sentido del equipo ─────────────────
def _lib_con_datos(tmp_path):
    lib = InstrumentLibrary(tmp_path / "instr2")
    lib.save(InstrumentProfile(name="Lab R", reverse_velocity=True,
                               match_name=["calibration*"]))
    rec = CalibrationRecord(date=dt.date(2000, 1, 1), vmax=11.111, vmax_uncertainty=0.002,
                            isomer_shift=-0.1096, sample="alfa-Fe FC01", notes="lámina nueva")
    lib.add_calibration("Lab R", rec)
    return lib, rec


def test_dialogo_muestra_los_datos_de_la_calibracion(qapp, tmp_path):
    """Con «según la regla del equipo» se ve qué calibración es (título,
    fecha, Vmax, IS) y por qué, para comprobarla antes de abrir."""
    lib, rec = _lib_con_datos(tmp_path)
    dlg = OpenInstrumentDialog(None, SPECTRUM, lib, lib.recognize(SPECTRUM))
    assert dlg.calibration_id() is None
    txt = dlg.summary.text()
    for trozo in ("alfa-Fe FC01", "2000-01-01", "11.1110 ± 0.00200", "-0.1096", "lámina nueva"):
        assert trozo in txt
    assert tr("openinstr.why_latest") in txt or "2000" in txt
    dlg.calibration_combo.setCurrentIndex(1)                     # elegida a mano
    assert tr("openinstr.why_manual") in dlg.summary.text()


def test_importar_muestra_los_datos_de_la_calibracion(qapp, tmp_path):
    from gui.import_dialog import ImportDialog
    lib, rec = _lib_con_datos(tmp_path)
    dlg = ImportDialog(None, SPECTRUM, library=lib)
    assert dlg.instrument_name() == "Lab R"
    txt = dlg.summary.text()
    assert "alfa-Fe FC01" in txt and "-0.1096" in txt


def test_sin_equipo_tras_calibracion_de_equipo_aplica_su_sentido(win, lib, monkeypatch):
    """La calibración fijada de un equipo lleva su sentido del eje: al abrir
    después sin equipo, el espectro se invierte igual."""
    monkeypatch.setattr(win, "_instrument_library", lambda: lib)
    eleccion = ["Lab R"]

    def elegir(self):
        self.instrument_combo.setCurrentIndex(self.instrument_combo.findData(eleccion[0]))
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(OpenInstrumentDialog, "exec", elegir)
    win._open_spectrum(SPECTRUM)
    assert win.calibration_info["reverse_velocity"] is True
    assert tr("calib.reversed") in win.calib_label.text()
    win.calib.set_fold_mode(win.calib.fold_mode, False)          # alguien lo cambia
    eleccion[0] = None
    win._open_spectrum(SPECTRUM)
    assert win.file.instrument is None
    assert win.calib.reverse_velocity.isChecked()


def test_aplicar_calibracion_del_equipo_aplica_su_sentido(win, lib, monkeypatch):
    """Gestor → «Aplicar al espectro actual»: además de la Vmax, la forma de
    onda, el plegado y el sentido del equipo; los datos se vuelven a preparar."""
    monkeypatch.setattr(win, "_instrument_library", lambda: lib)
    win._set_ask_instrument_on_open(False)
    monkeypatch.setattr(lib, "recognize", lambda *a, **k: [])
    win._open_spectrum(SPECTRUM, ask=False)
    assert win.file.instrument is None and not win.calib.reverse_velocity.isChecked()
    antes = np.array(win.file.velocity, dtype=float).copy()
    rec = lib.calibrations("Lab R")[0]
    assert win._apply_instrument_calibration("Lab R", rec.id)
    assert win.calib.reverse_velocity.isChecked()
    assert win.calib.vmax.value() == pytest.approx(11.111)
    despues = np.array(win.file.velocity, dtype=float)
    # El eje se invierte (y la Vmax cambia de escala): v(canal) cambia de signo.
    assert np.sign(despues[0]) == -np.sign(antes[0])
    assert tr("status.reverse_from_instrument", name="Lab R") in win.statusBar().currentMessage()


def test_sin_equipo_los_desplegables_se_ven_y_la_calibracion_explica(qapp, lib):
    """Sin equipo elegido, los dos desplegables tienen su altura normal y el de
    calibración, vacío, dice que antes hay que elegir un equipo."""
    otro = Path("data_sample/Fe3O4.adt")                   # no lo reconoce nadie
    dlg = OpenInstrumentDialog(None, otro, lib, lib.recognize(otro))
    assert dlg.instrument_name() is None
    cal = dlg.calibration_combo
    assert cal.currentIndex() == -1
    assert cal.placeholderText() == tr("openinstr.choose_instrument_first")
    for combo in (dlg.instrument_combo, cal):
        assert combo.minimumHeight() >= combo.fontMetrics().height() + 12
    dlg.instrument_combo.setCurrentIndex(1)                # con equipo: la de la regla
    assert cal.currentIndex() == 0 and cal.isEnabled()
    dlg.instrument_combo.setCurrentIndex(0)
    assert cal.currentIndex() == -1 and not cal.isEnabled()
