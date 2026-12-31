"""Quitar la calibración y cómo se ven los datos procesados.

Petición de un usuario: una forma fiable de quitar la calibración de un
espectro, que la calibración no se aplique a datos ya procesados (eje de
velocidad propio) y que no se «herede» sin querer en la carga siguiente.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PySide6 import QtWidgets

import mossbauer_qt as mq
from core.param_overrides import effective_calibration_specs
from mossbauer_i18n import tr

ROOT = Path(__file__).resolve().parents[1] / "data_sample"


@pytest.fixture
def win(qapp, monkeypatch):
    ok = QtWidgets.QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical", "question"):
        monkeypatch.setattr(QtWidgets.QMessageBox, name,
                            staticmethod(lambda *a, **k: ok), raising=False)
    w = mq.MossbauerQtWindow()
    w.ask_instrument_on_open = False
    yield w
    w.mark_saved()
    w.close()
    w.deleteLater()


@pytest.fixture
def processed(tmp_path) -> Path:
    """Datos ya calibrados: velocidad y transmisión, mínimo en +0.30 mm/s."""
    v = np.linspace(-11.8, 11.8, 256)
    y = 1 - 0.05 * np.exp(-((v - 0.3) / 0.3) ** 2)
    path = tmp_path / "procesado.csv"
    path.write_text("velocity,transmission\n"
                    + "\n".join(f"{a:.5f},{b:.6f}" for a, b in zip(v, y)) + "\n")
    return path


def _calibrate(win) -> None:
    """Calibración local fijada desde calibration.adt (Vmax 11.95, IS −0.11)."""
    win._open_spectrum(ROOT / "calibration.adt", ask=False)
    win.calib.vmax.set_value(11.95)
    win.components_panels[0].params["delta"].set_value(-0.11)
    win._use_as_calibration_quick()
    assert win.calibration_info["source"] == "local"


def _v_min(win) -> float:
    return float(win.file.velocity[int(np.argmin(win.file.y_data))])


def test_quitar_calibracion_en_cuentas(win):
    """El espectro abierto vuelve a la Vmax por defecto y sin δ(α-Fe), y la
    carga siguiente no recupera la calibración quitada."""
    _calibrate(win)
    win._open_spectrum(ROOT / "Fe3O4.adt", ask=False)
    assert win.calib.vmax.value() == pytest.approx(11.95)
    win._action_registry["data.clear_calibration"].trigger()
    defecto = float(effective_calibration_specs()["vmax"].default)
    assert win.calibration_info is None
    assert win.calib.vmax.value() == pytest.approx(defecto)
    assert win.calibration_iso_ref() is None
    assert win.calib_label.text() == tr("calib.none_label")
    win._open_spectrum(ROOT / "Fe3O4.adt", ask=False)
    assert win.calibration_info is None
    assert win.calib.vmax.value() == pytest.approx(defecto)


def test_procesado_dice_que_usa_su_eje_y_de_donde_sale_el_delta(win, processed):
    """Con datos procesados la etiqueta dice que no se aplica calibración y
    de qué calibración sale el δ(α-Fe); forma de onda, plegado y sentido se
    desactivan. Al volver a unas cuentas, todo vuelve."""
    _calibrate(win)
    win.calib.set_fold_mode("fold", True)                 # sentido invertido
    win._open_spectrum(processed, ask=False)
    assert win.calibration_info["source"] == "embedded"
    assert _v_min(win) == pytest.approx(0.3, abs=0.1)     # su eje, sin invertir
    texto = win.calib_label.text()
    assert "procesado.csv" in texto and "calibration" in texto and "-0.1100" in texto
    for w in (win.calib.drive_combo, win.calib.fold_combo, win.calib.reverse_velocity):
        assert not w.isEnabled()
        assert w.toolTip() == tr("calib.own_axis_tip")
    win._open_spectrum(ROOT / "Fe3O4.adt", ask=False)
    assert win.calibration_info["source"] == "local"      # vuelve la fijada
    assert win.calib.vmax.value() == pytest.approx(11.95)
    assert win.calib.drive_combo.isEnabled() and win.calib.reverse_velocity.isEnabled()
    assert win.calib.reverse_velocity.toolTip() != tr("calib.own_axis_tip")


def test_quitar_con_procesado_abierto(win, processed):
    """El eje del fichero no cambia; se olvidan su δ(α-Fe) y la calibración
    que habría vuelto con las cuentas siguientes."""
    _calibrate(win)
    win._open_spectrum(processed, ask=False)
    vel = win.file.velocity.copy()
    win.on_clear_calibration()
    assert win.calibration_info is None
    np.testing.assert_allclose(win.file.velocity, vel)
    assert win.calibration_iso_ref() is None
    win._open_spectrum(ROOT / "Fe3O4.adt", ask=False)
    assert win.calibration_info is None


def test_sin_calibracion_no_hay_nada_que_quitar(win):
    win._open_spectrum(ROOT / "Fe3O4.adt", ask=False)
    win.calibration_info = None
    win.on_clear_calibration()
    assert win.statusBar().currentMessage() == tr("status.calib_none_to_clear")


def test_procesado_desactiva_vmax_y_punto_de_plegado(win, processed, monkeypatch):
    """Con eje propio, Vmax, punto de plegado y sus casillas de ajuste no se
    usan: desactivados y desmarcados. Con cuentas vuelven como estaban, sin
    fijar BHF ni sacar el aviso de «Ajustar Vmax»."""
    avisos = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "information",
                        staticmethod(lambda *a, **k: avisos.append(a)), raising=False)
    win._open_spectrum(ROOT / "Fe3O4.adt", ask=False)
    win.calib.fit_center.setChecked(True)
    win._open_spectrum(processed, ask=False)
    c = win.calib
    for w in (c.vmax, c.center, c.fit_velocity, c.fit_center):
        assert not w.isEnabled()
    assert not c.fit_velocity.isChecked() and not c.fit_center.isChecked()
    assert c.fit_center.toolTip() == tr("calib.own_axis_tip")
    st = c.to_view_state()                                # lo que entra en el ajuste
    assert not st.fit_velocity and not st.fit_center
    win._open_spectrum(ROOT / "Fe3O4.adt", ask=False)
    for w in (c.vmax, c.center, c.fit_velocity, c.fit_center):
        assert w.isEnabled()
    assert c.fit_center.isChecked() and not c.fit_velocity.isChecked()
    assert avisos == []
