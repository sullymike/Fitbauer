"""Plegado explícito en la GUI Qt: desplegable, datos y sesión."""
from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pytestqt")
try:
    import mossbauer_qt as mq
except Exception as exc:  # pragma: no cover
    pytest.skip(f"PySide6 / mossbauer_qt no disponible: {exc}", allow_module_level=True)

DATA = Path(__file__).resolve().parents[1] / "data_sample"
SPECTRUM = DATA / "hierro_metalico_alphaFe.adt"


@pytest.fixture
def make_window(qapp):
    created: list = []

    def _make():
        w = mq.MossbauerQtWindow()
        created.append(w)
        return w

    yield _make
    for w in created:
        w.mark_saved()          # sin «¿Guardar cambios?» modal al cerrar
        w.close()
        w.deleteLater()
    mq.QtCore.QCoreApplication.sendPostedEvents(None, mq.QtCore.QEvent.Type.DeferredDelete)
    qapp.processEvents()


def test_fold_combo_recomputes_data(make_window):
    win = make_window()
    win._load_file(SPECTRUM)
    n = win.file.counts.size
    assert win.file.y_data.size == n // 2
    win.calib.set_fold_mode("two_branches")
    assert win.file.y_data.size == win.file.velocity.size == n
    assert win.calib.fit_center.isEnabled()
    win.calib.set_fold_mode("single_sweep")
    assert win.file.velocity[0] == pytest.approx(-win.calib.vmax.value())
    assert not win.calib.fit_center.isEnabled() and not win.calib.center.isEnabled()
    win.calib.set_fold_mode("single_sweep", reverse=True)
    assert win.file.velocity[0] == pytest.approx(win.calib.vmax.value())
    win.calib.set_fold_mode("fold", reverse=False)
    assert win.file.y_data.size == n // 2


def test_sine_disables_fold_combo(make_window):
    win = make_window()
    win.calib.set_drive_form("sine")
    assert not win.calib.fold_combo.isEnabled()
    win.calib.set_drive_form("triangular")
    assert win.calib.fold_combo.isEnabled()


def test_session_roundtrip_restores_fold_before_data(make_window):
    win = make_window()
    win._load_file(SPECTRUM)
    win.calib.set_fold_mode("two_branches", reverse=True)
    payload = win._session_payload()
    assert payload["model_state"]["fold_mode"] == "two_branches"
    win2 = make_window()
    win2._apply_session_payload(payload)
    assert win2.calib.fold_mode == "two_branches"
    assert win2.calib.reverse_velocity.isChecked()
    # Los datos se prepararon ya con el modo de la sesión, no doblados.
    assert win2.file.y_data.size == win2.file.counts.size


def test_old_session_without_fold_is_folded(make_window):
    win = make_window()
    win._load_file(SPECTRUM)
    payload = win._session_payload()
    payload["model_state"].pop("fold_mode", None)
    payload["model_state"].pop("reverse_velocity", None)
    win2 = make_window()
    win2.calib.set_fold_mode("single_sweep")
    win2._apply_session_payload(payload)
    assert win2.calib.fold_mode == "fold"
    assert win2.file.y_data.size == win2.file.counts.size // 2


def test_fit_state_carries_fold_mode(make_window):
    win = make_window()
    win._load_file(SPECTRUM)
    win.calib.set_fold_mode("two_branches", reverse=True)
    st = win._build_state()
    assert st.fold_mode == "two_branches" and st.reverse_velocity
    assert st.velocity.size == st.y_data.size == win.file.counts.size


# ── Carga por contenido (lector genérico) ────────────────────────────────────

import numpy as np  # noqa: E402

from core.folding import single_sweep_velocity_axis  # noqa: E402


def _doublet_t(v):
    g = 0.15 ** 2
    return 1.0 - 0.08 * (g / ((v - 0.9) ** 2 + g) + g / ((v + 0.1) ** 2 + g))


def test_channel_counts_csv_is_folded(make_window, tmp_path):
    counts = np.loadtxt(SPECTRUM)
    p = tmp_path / "equipo.csv"
    p.write_text("Channel,Counts\n" + "\n".join(f"{i},{c:.0f}" for i, c in enumerate(counts)))
    win = make_window()
    win._load_file(p)
    assert win.file.counts is not None
    assert win.file.y_data.size == counts.size // 2


def test_counts_with_header_footer_and_unknown_extension(make_window, tmp_path):
    counts = np.loadtxt(SPECTRUM)
    p = tmp_path / "medida.spe"
    p.write_text("$SPEC_ID:\nalpha-Fe\n$DATA:\n0 511\n"
                 + "\n".join(f"{c:.0f}" for c in counts) + "\n$ROI:\n0\n")
    win = make_window()
    win._load_file(p)
    np.testing.assert_array_equal(win.file.counts, counts)


def test_absorbance_velocity_file_is_fitted_with_gaussian_weights(make_window, tmp_path):
    v = single_sweep_velocity_axis(256, 4.0)
    a = 100 * (1 - _doublet_t(v)) + np.random.default_rng(5).normal(0, 0.05, v.size)
    p = tmp_path / "abs.txt"
    p.write_text("v(mm/s)\tAbs(%)\n" + "\n".join(f"{x:.4f}\t{y:.4f}" for x, y in zip(v, a)))
    win = make_window()
    win._load_file(p)
    assert win.file.counts is None and win.file.y_kind == "absorption_percent"
    assert abs(np.percentile(win.file.y_data, 90) - 1.0) < 0.01
    st = win._build_state()
    assert st.likelihood == "gauss" and st.norm_factor is None
    assert st.fold_mode == "single_sweep" and not st.fit_center
    np.testing.assert_allclose(st.sigma_data, 5e-4, rtol=0.25)


def test_velocity_counts_file_uses_poisson_sigma(make_window):
    win = make_window()
    win._load_file(DATA / "public/alphaFe_calibracion_ESRF.dat")
    assert win.file.counts is None and win.file.y_kind == "counts"
    raw = win.file.folded
    np.testing.assert_allclose(win.file.sigma, np.sqrt(raw) / win.file.norm_factor)
    assert np.all(np.diff(win.file.velocity) >= 0)


# ── Ventana de importación ───────────────────────────────────────────────────

def _spe_with_footer(tmp_path: Path) -> Path:
    from core.folding import read_ws5_counts
    c = read_ws5_counts(SPECTRUM)
    p = tmp_path / "raro.xyz"
    p.write_text("Sample: alpha-Fe\nDate: 2025-03-14\n"
                 + "\n".join(f"{x:.0f}" for x in c) + "\nTotal 1 2 3\n")
    return p


def test_import_dialog_detects_and_previews(qapp, tmp_path):
    from core.instruments import InstrumentLibrary
    from core.spectrum_import import ImportHints
    from gui.import_dialog import ImportDialog
    dlg = ImportDialog(None, _spe_with_footer(tmp_path), library=InstrumentLibrary(tmp_path / "lib"))
    r = dlg.result
    assert r is not None and r.x_kind == "channel" and r.data_start == 2
    assert dlg.start_spin.value() == 3 and not dlg.start_spin.isEnabled()
    v, y = dlg.preview_data()
    assert v.size == y.size == r.y.size // 2
    dlg.fold_combo.setCurrentIndex(dlg.fold_combo.findData("two_branches"))
    assert dlg.preview_data()[0].size == r.y.size
    assert dlg.hints() == ImportHints()             # nada fijado a mano
    dlg.deleteLater()


def test_import_dialog_manual_range_and_instrument(qapp, tmp_path, monkeypatch):
    from core.instruments import InstrumentLibrary
    from gui.import_dialog import ImportDialog
    lib = InstrumentLibrary(tmp_path / "lib")
    dlg = ImportDialog(None, _spe_with_footer(tmp_path), library=lib)
    dlg.range_auto.setChecked(False)
    dlg.end_spin.setValue(dlg.end_spin.value() - 2)       # quita dos canales
    assert dlg.result.y.size == 510
    dlg.reverse_check.setChecked(True)
    monkeypatch.setattr(mq.QtWidgets.QInputDialog, "getText",
                        staticmethod(lambda *a, **k: ("Lab B", True)))
    dlg._on_save_instrument()
    prof = lib.get("Lab B")
    assert prof.import_hints.data_start == 2 and prof.import_hints.data_end == 512
    assert prof.reverse_velocity is True
    assert dlg.instrument_name() == "Lab B"
    dlg.deleteLater()
    # Un diálogo nuevo con el equipo lo aplica.
    dlg2 = ImportDialog(None, _spe_with_footer(tmp_path), library=lib, instrument="Lab B")
    assert not dlg2.range_auto.isChecked() and dlg2.result.y.size == 510
    assert dlg2.reverse()
    dlg2.deleteLater()


def test_import_loads_and_session_keeps_hints(make_window, tmp_path, monkeypatch):
    from core.spectrum_import import ImportHints
    from gui import import_dialog
    path = _spe_with_footer(tmp_path)
    hints = ImportHints(data_start=2, data_end=512)

    class FakeDialog:
        def __init__(self, *a, **k): pass
        def exec(self): return mq.QtWidgets.QDialog.DialogCode.Accepted
        def hints(self): return hints
        def drive_form(self): return "triangular"
        def fold_mode(self): return "two_branches"
        def reverse(self): return False
        def instrument_name(self): return "Lab B"
        def calibration_id(self): return None

    monkeypatch.setattr(import_dialog, "ImportDialog", FakeDialog)
    win = make_window()
    win.on_import(path)
    assert win.file.counts.size == 510 and win.calib.fold_mode == "two_branches"
    assert win.file.instrument == "Lab B"
    payload = win._session_payload()
    assert payload["import_hints"]["data_end"] == 512 and payload["instrument"] == "Lab B"
    # Al recargar la sesión se vuelve a leer con las mismas correcciones.
    win2 = make_window()
    win2._apply_session_payload(payload)
    assert win2.file.counts.size == 510 and win2.file.instrument == "Lab B"


# ── Calibración del equipo por fecha ────────────────────────────────────────

def _dated_copy(tmp_path: Path, name: str, date: str) -> Path:
    from core.folding import read_ws5_counts
    p = tmp_path / name
    p.write_text(f"Date: {date}\n" + "\n".join(f"{x:.0f}" for x in read_ws5_counts(SPECTRUM)))
    return p


def _lab(tmp_path):
    import datetime as dt
    from core.instruments import CalibrationRecord, InstrumentLibrary, InstrumentProfile
    lib = InstrumentLibrary(tmp_path / "lib")
    lib.save(InstrumentProfile(name="Lab B"))
    lib.add_calibration("Lab B", CalibrationRecord(date=dt.date(2025, 1, 10), vmax=10.5,
                                                   sample="aFe enero"))
    lib.add_calibration("Lab B", CalibrationRecord(date=dt.date(2025, 6, 1), vmax=11.0,
                                                   sextet_pattern="legacy"))
    return lib


def test_load_with_instrument_assigns_calibration_by_date(make_window, tmp_path):
    from core.constants import convert_vmax
    win = make_window()
    win._instruments = _lab(tmp_path)
    win._load_file(_dated_copy(tmp_path, "a.dat", "2025-03-14"), None, "Lab B")
    info = win.calibration_info
    assert info["source"] == "instrument" and info["calibration_date"] == "2025-01-10"
    assert info["measurement_date"] == "2025-03-14"
    assert win.calib.vmax.value() == pytest.approx(10.5)
    assert "2025-01-10" in win.calib_label.text()
    # Otra fecha → otra calibración (hecha con el patrón histórico: se convierte).
    win._load_file(_dated_copy(tmp_path, "b.dat", "2025-07-02"), None, "Lab B")
    assert win.calib.vmax.value() == pytest.approx(
        convert_vmax(11.0, "legacy", win.sextet_pattern), abs=1e-4)   # control a 4 decimales
    # Anterior a toda calibración: se mantiene la vigente.
    win._load_file(_dated_copy(tmp_path, "c.dat", "2024-12-31"), None, "Lab B")
    assert win.calibration_info["calibration_date"] == "2025-06-01"


def test_series_vmax_per_file(make_window, tmp_path):
    win = make_window()
    win._instruments = _lab(tmp_path)
    win._load_file(_dated_copy(tmp_path, "a.dat", "2025-03-14"), None, "Lab B")
    p = _dated_copy(tmp_path, "b.dat", "2025-02-01")
    vmax, cal, prep = win._prepare_series_file(p)
    assert vmax == pytest.approx(10.5) and cal["date"] == "2025-01-10"
    assert abs(prep.velocity).max() == pytest.approx(10.5, rel=0.02)


def test_import_dialog_shows_assigned_calibration(qapp, tmp_path):
    from gui.import_dialog import ImportDialog
    dlg = ImportDialog(None, _dated_copy(tmp_path, "a.dat", "2025-03-14"),
                       library=_lab(tmp_path), vmax=12.0, instrument="Lab B")
    choice = dlg.assigned_calibration()
    assert choice.record.vmax == 10.5 and choice.origin == "header" and choice.rule == "date"
    assert dlg.preview_vmax() == pytest.approx(10.5)
    assert "2025-01-10" in dlg.summary.text()
    dlg.deleteLater()


def test_latest_rule_ignores_dates(make_window, tmp_path):
    from gui.import_dialog import ImportDialog
    lib = _lab(tmp_path)
    prof = lib.get("Lab B"); prof.calibration_rule = "latest"; lib.save(prof)
    win = make_window()
    win._instruments = lib
    # Medida anterior a todas las calibraciones: por fecha no habría ninguna.
    win._load_file(_dated_copy(tmp_path, "a.dat", "2020-01-01"), None, "Lab B")
    info = win.calibration_info
    assert info["calibration_date"] == "2025-06-01" and info["calibration_rule"] == "latest"
    assert "2025-06-01" in win.calib_label.text()
    dlg = ImportDialog(None, _dated_copy(tmp_path, "b.dat", "2020-01-01"),
                       library=lib, vmax=12.0, instrument="Lab B")
    assert dlg.assigned_calibration().record.date.isoformat() == "2025-06-01"
    assert "2025-06-01" in dlg.summary.text()
    dlg.deleteLater()


def test_instrument_manager_rule_combo(qapp, tmp_path):
    from gui.instrument_manager import InstrumentManagerDialog
    lib = _lab(tmp_path)
    dlg = InstrumentManagerDialog(None, lib, "Lab B")
    assert dlg.rule_combo.currentData() == "date"
    dlg.rule_combo.setCurrentIndex(dlg.rule_combo.findData("latest"))
    assert lib.get("Lab B").calibration_rule == "latest"
    dlg.deleteLater()


def test_import_dialog_manual_calibration(make_window, tmp_path, monkeypatch):
    from gui.import_dialog import ImportDialog
    lib = _lab(tmp_path)
    path = _dated_copy(tmp_path, "a.dat", "2025-03-14")
    dlg = ImportDialog(None, path, library=lib, vmax=12.0, instrument="Lab B")
    combo = dlg.calibration_combo
    assert combo.isEnabled() and combo.count() == 3 and dlg.calibration_id() is None
    june = next(r for r in lib.calibrations("Lab B") if r.date.isoformat() == "2025-06-01")
    combo.setCurrentIndex(combo.findData(june.id))
    ch = dlg.assigned_calibration()
    assert ch.rule == "manual" and ch.record.id == june.id
    assert "2025-06-01" in dlg.summary.text()
    # Al cambiar a «sin equipo» no queda una calibración elegida.
    dlg.instrument_combo.setCurrentIndex(0)
    assert dlg.calibration_id() is None and not combo.isEnabled()
    dlg.deleteLater()
    # La ventana carga con la calibración elegida.
    win = make_window()
    win._instruments = lib
    win._load_file(path, None, "Lab B", calibration_id=june.id)
    assert win.calibration_info["calibration_id"] == june.id
    assert win.calibration_info["calibration_rule"] == "manual"
    assert "elegida a mano" in win.calib_label.text() or "manually" in win.calib_label.text()


def test_manager_applies_calibration_to_current_spectrum(make_window, tmp_path, monkeypatch):
    from core.constants import convert_vmax
    from gui.instrument_manager import InstrumentManagerDialog
    import gui.model_workflow as mw
    lib = _lab(tmp_path)
    win = make_window()
    win._instruments = lib
    win._load_file(_dated_copy(tmp_path, "a.dat", "2025-03-14"), None, "Lab B")
    assert win.calib.vmax.value() == pytest.approx(10.5)
    # Lo leído se guarda: aplicar o tomar la entrada no vuelve a leer el fichero.
    assert win.file.imported is not None

    def _no_read(*_a, **_k):
        raise AssertionError("no debería releer el espectro activo")
    monkeypatch.setattr(mw, "read_spectrum_file", _no_read)
    assert win._current_calibration_entry()["date"].isoformat() == "2025-03-14"
    dlg = InstrumentManagerDialog(win, lib, "Lab B", win._current_calibration_entry,
                                  apply_calibration=win._apply_instrument_calibration)
    assert dlg.btn_apply.isVisible() or not dlg.isVisible()
    assert not dlg.btn_apply.isEnabled()                 # nada seleccionado
    row = next(i for i in range(dlg.table.rowCount())
               if dlg.table.item(i, 0).text() == "2025-06-01")
    dlg.table.selectRow(row)
    assert dlg.btn_apply.isEnabled()
    dlg.btn_apply.click()
    assert win.calibration_info["calibration_date"] == "2025-06-01"
    assert win.calibration_info["calibration_rule"] == "manual"
    assert win.calib.vmax.value() == pytest.approx(
        convert_vmax(11.0, "legacy", win.sextet_pattern), abs=1e-4)
    # El eje de los datos sigue a la Vmax aplicada (antes se quedaba con la
    # anterior hasta el siguiente redibujado y un ajuste lo usaba así).
    assert abs(win.file.velocity).max() == pytest.approx(win.calib.vmax.value(), rel=1e-6)
    dlg.deleteLater()
    # Sin la función de aplicar (p. ej. desde Importar…) no hay botón.
    dlg2 = InstrumentManagerDialog(None, lib, "Lab B")
    assert dlg2.btn_apply.isHidden()
    dlg2.deleteLater()


def test_manager_opens_calibration_spectrum(make_window, tmp_path):
    import datetime as dt
    from core.instruments import CalibrationRecord
    from gui.instrument_manager import InstrumentManagerDialog
    lib = _lab(tmp_path)
    prof = lib.get("Lab B"); prof.fold_mode = "two_branches"; lib.save(prof)
    src = _dated_copy(tmp_path, "afe.dat", "2025-09-09")
    rec = lib.add_calibration("Lab B", CalibrationRecord(date=dt.date(2025, 9, 9), vmax=10.8,
                                                         sample="afe"), src)
    win = make_window()
    win._instruments = lib
    dlg = InstrumentManagerDialog(win, lib, "Lab B", win._current_calibration_entry,
                                  open_calibration=win._open_calibration_spectrum)
    rows = {dlg.table.item(i, 0).text(): i for i in range(dlg.table.rowCount())}
    dlg.table.selectRow(rows["2025-01-10"])              # sin copia del espectro
    assert not dlg.btn_open.isEnabled()
    dlg.table.selectRow(rows["2025-09-09"])
    assert dlg.btn_open.isEnabled()
    dlg.btn_open.click()
    assert win.file.path == lib.calibration_file("Lab B", rec)
    assert win.file.instrument == "Lab B" and win.calib.fold_mode == "two_branches"
    assert win.calibration_info["calibration_id"] == rec.id
    assert win.calib.vmax.value() == pytest.approx(10.8)
    dlg.deleteLater()
    assert InstrumentManagerDialog(None, lib, "Lab B").btn_open.isHidden()


def test_instrument_manager_add_and_remove(qapp, tmp_path, monkeypatch):
    import datetime as dt
    from gui.instrument_manager import CalibrationEntryDialog, InstrumentManagerDialog
    lib = _lab(tmp_path)
    src = _dated_copy(tmp_path, "afe.dat", "2025-09-09")
    cur = {"vmax": 10.8, "isomer_shift": -0.1, "sample": "afe", "path": str(src),
           "date": dt.date(2025, 9, 9), "sextet_pattern": "normos"}
    dlg = InstrumentManagerDialog(None, lib, "Lab B", lambda: cur)
    assert dlg.table.rowCount() == 2 and dlg.btn_add_current.isEnabled()
    monkeypatch.setattr(CalibrationEntryDialog, "exec",
                        lambda self: mq.QtWidgets.QDialog.DialogCode.Accepted)
    dlg._on_add_current()
    recs = lib.calibrations("Lab B")
    assert recs[-1].date == dt.date(2025, 9, 9) and recs[-1].vmax == pytest.approx(10.8)
    assert lib.calibration_file("Lab B", recs[-1]) is not None
    dlg.table.selectRow(2)
    monkeypatch.setattr(mq.QtWidgets.QMessageBox, "question",
                        staticmethod(lambda *a, **k: mq.QtWidgets.QMessageBox.StandardButton.Yes))
    dlg._on_remove()
    assert len(lib.calibrations("Lab B")) == 2 and dlg.table.rowCount() == 2
    dlg.date_order_combo.setCurrentIndex(dlg.date_order_combo.findData("mdy"))
    assert lib.get("Lab B").date_order == "mdy"
    dlg.deleteLater()


def test_global_relaxation_uses_calibration_per_date(make_window, tmp_path, monkeypatch):
    """Ajuste global Néel: cada fichero con el eje de la calibración de su fecha."""
    import numpy as np
    import core.relaxation as relax
    from gui.dialogs import GlobalNeelFitDialog
    captured = {}

    def fake_fit(spectra, **kw):
        captured["spectra"] = spectra
        return relax.GlobalRelaxationFitResult(
            shared={"bhf": 33.0}, local=[{"depth": 0.1} for _ in spectra],
            residuals=np.zeros(1), cost=1.0, success=True, message="ok", free_keys=["bhf"])

    monkeypatch.setattr(relax, "fit_neel_size_global", fake_fit)
    win = make_window()
    win._instruments = _lab(tmp_path)
    win._load_file(_dated_copy(tmp_path, "a.dat", "2025-03-14"), None, "Lab B")
    dlg = GlobalNeelFitDialog(win)
    for name, date, t in (("t1.dat", "2025-02-01", 10.0), ("t2.dat", "2025-07-01", 50.0),
                          ("t0.dat", "2024-01-01", 80.0)):
        dlg.entries.append({"path": _dated_copy(tmp_path, name, date), "temp_k": t,
                            "status": "pending"})
    dlg._refresh_table()
    win.calib.vmax.set_value(9.0)                  # Vmax del panel, para t0
    dlg._run()
    vmaxes = [abs(s.velocity).max() for s in captured["spectra"]]
    assert vmaxes[0] == pytest.approx(10.5, rel=0.02)
    assert vmaxes[1] == pytest.approx(10.9959, rel=0.02)
    assert vmaxes[2] == pytest.approx(9.0, rel=0.02)
    text = dlg.results_text.toPlainText()
    assert "2025-01-10" in text and "2024-01-01" in text
    dlg.deleteLater()


# ── Reconocimiento automático del equipo ──────────────────────────────────────

def _recognizing_lab(tmp_path):
    lib = _lab(tmp_path)
    profile = lib.get("Lab B")
    profile.match_text = ["Lab B"]
    profile.fold_mode = "two_branches"
    lib.save(profile)
    return lib


def _lab_b_file(tmp_path: Path, name: str, date: str) -> Path:
    p = _dated_copy(tmp_path, name, date)
    p.write_text("Instrument: Lab B\n" + p.read_text())
    return p


def test_open_recognizes_instrument(make_window, tmp_path):
    win = make_window()
    win._instruments = _recognizing_lab(tmp_path)
    win._open_spectrum(_lab_b_file(tmp_path, "a.dat", "2025-03-14"))
    assert win.file.instrument == "Lab B"
    assert win.calibration_info["calibration_date"] == "2025-01-10"
    assert win.calib.to_view_state().fold_mode == "two_branches"
    assert "Lab B" in win.statusBar().currentMessage()
    # Un fichero que no lo menciona se abre sin equipo.
    win._open_spectrum(_dated_copy(tmp_path, "otro.dat", "2025-03-14"))
    assert win.file.instrument is None


def test_open_with_two_candidates_uses_none(make_window, tmp_path):
    from core.instruments import InstrumentProfile
    win = make_window()
    lib = win._instruments = _recognizing_lab(tmp_path)
    lib.save(InstrumentProfile(name="Lab C", match_name=["*.dat"]))
    win._open_spectrum(_lab_b_file(tmp_path, "a.dat", "2025-03-14"))
    assert win.file.instrument is None
    assert "Lab C" in win.statusBar().currentMessage()


def test_import_dialog_preselects_recognized_instrument(qapp, tmp_path):
    from gui.import_dialog import ImportDialog
    dlg = ImportDialog(None, _lab_b_file(tmp_path, "a.dat", "2025-03-14"),
                       library=_recognizing_lab(tmp_path), vmax=12.0, instrument=None)
    assert dlg.instrument_name() == "Lab B" and dlg.fold_mode() == "two_branches"
    assert "Lab B" in dlg.summary.text() and "2025-01-10" in dlg.summary.text()
    dlg.deleteLater()


def test_instrument_manager_edits_recognition(qapp, tmp_path):
    from gui.instrument_manager import InstrumentManagerDialog
    lib = _lab(tmp_path)
    dlg = InstrumentManagerDialog(None, lib, "Lab B")
    assert dlg.match_text_edit.text() == "" and dlg.match_text_edit.isEnabled()
    dlg.match_text_edit.setText("Lab B; Spectro 2")
    dlg.match_name_edit.setText("*.ws5")
    dlg._on_match_changed()
    back = lib.get("Lab B")
    assert back.match_text == ["Lab B", "Spectro 2"] and back.match_name == ["*.ws5"]
    assert lib.calibrations("Lab B")            # el perfil se reescribe, las calibraciones siguen
    dlg.deleteLater()


def test_comparison_column_and_alpha_fe_shift(make_window, tmp_path, monkeypatch):
    from tests.test_spectrum_import import _winnormos_like
    text, fit = _winnormos_like()
    path = tmp_path / "winnormos.txt"
    path.write_text(text)
    win = make_window()
    win._load_file(SPECTRUM)
    win.calibration_info = {"source": "local", "velocity_calibrated": 12.0,
                            "isomer_shift": -0.115, "sextet_pattern": "normos"}
    # Sin preguntar: columna de datos y eje desplazado, deducido del centro.
    assert win._add_comparison(path, ask=False)
    c = win.comparison_spectra[-1]
    assert abs(0.5 * (c.velocity.min() + c.velocity.max())) < 1e-6
    # Ajuste total (3.ª columna) y eje tal cual.
    win._add_comparison(path, column=2, shift_alpha_fe=False, ask=False)
    c = win.comparison_spectra[-1]
    assert c.velocity.min() == pytest.approx(-6 + 0.115) and "[3]" in c.label
    assert np.allclose(c.y_data * np.percentile(fit, 90), fit, atol=1e-4)
    # El diálogo propone la detección y deja elegir.
    from gui.file_actions import ComparisonOptionsDialog
    from core.spectrum_import import intensity_column_choices, read_spectrum_file
    imp = read_spectrum_file(path)
    dlg = ComparisonOptionsDialog(win, path, imp, intensity_column_choices(imp), 1, -0.115, True)
    assert dlg.column_combo.count() == 3 and dlg.column() == 1 and dlg.shift_alpha_fe()
    dlg.deleteLater()


def test_window_axis_matches_headless_with_adaptive_trim(make_window):
    """Con recorte adaptativo de bordes (calibration.adt pierde un canal por
    lado) la ventana usa el mismo eje que la sesión sin GUI: recortado, no
    estirado a ±Vmax sobre menos puntos."""
    import numpy as np
    from core.session import HeadlessSession
    path = DATA / "calibration.adt"
    win = make_window()
    win._load_file(path)
    vmax = win.calib.vmax.value()
    s = HeadlessSession()
    s.load_ws5(path, vmax=vmax)
    assert win.file.y_data.size < win.file.counts.size // 2     # hubo recorte
    assert win.file.center == pytest.approx(s.spectrum.center)
    np.testing.assert_allclose(win.file.velocity, s._velocity(), rtol=0, atol=1e-12)
    assert abs(win.file.velocity[0]) < vmax


def test_window_uses_plausible_normos_fold_point(make_window, tmp_path):
    """La ventana dobla, como el CLI, en el centro de un ajuste previo de NORMOS."""
    import numpy as np
    from core.session import HeadlessSession
    p = tmp_path / "s.MOS"
    p.write_text("\n".join(str(x) for x in np.random.default_rng(3).poisson(1e4, 512)))
    (tmp_path / "s.RES").write_text(" Final folding point = 256.75\n")
    win = make_window()
    win._load_file(p)
    s = HeadlessSession()
    s.load_ws5(p, vmax=win.calib.vmax.value())
    assert win.file.center == s.spectrum.center == 256.75


def test_processed_file_vmax_does_not_stick(make_window, tmp_path):
    """La Vmax de un fichero procesado (máx |v|) es solo de ese fichero: las
    cuentas abiertas después vuelven a la calibración fijada o a la Vmax previa."""
    import numpy as np
    vfile = tmp_path / "proc.txt"
    v = np.linspace(-7.3, 7.3, 201)
    vfile.write_text("\n".join(f"{x:.5f}\t{1 - 0.02 * np.exp(-x * x):.6f}" for x in v))
    win = make_window()
    win.calibration_info = {"source": "local", "calibration_sample": "afe",
                            "velocity_calibrated": 6.05, "isomer_shift": -0.11,
                            "sextet_pattern": "normos"}
    win._load_file(vfile)
    assert win.calib.vmax.value() == pytest.approx(7.3, abs=1e-4)
    assert win.calibration_info["source"] == "embedded"
    win._load_file(SPECTRUM)
    assert win.calibration_info["source"] == "local"
    assert win.calib.vmax.value() == pytest.approx(6.05, abs=1e-4)
    # Sin calibración fijada: vuelve la Vmax que había en el panel.
    win2 = make_window()
    win2.calib.vmax.set_value(5.9)
    win2._load_file(vfile)
    win2._load_file(SPECTRUM)
    assert win2.calibration_info is None
    assert win2.calib.vmax.value() == pytest.approx(5.9, abs=1e-4)


def test_load_warnings_are_not_hidden_by_load_status(make_window, tmp_path):
    """El aviso de «sin calibración» del equipo y el de calibración sustituida
    se ven junto al mensaje de carga (antes este los tapaba al instante)."""
    import numpy as np
    lib = _lab(tmp_path)
    win = make_window()
    win._instruments = lib
    win._load_file(_dated_copy(tmp_path, "old.dat", "2024-01-01"), None, "Lab B")
    msg = win.statusBar().currentMessage()
    assert "2024-01-01" in msg and "old.dat" in msg
    vfile = tmp_path / "proc.txt"
    v = np.linspace(-7.3, 7.3, 201)
    vfile.write_text("\n".join(f"{x:.5f}\t{1 - 0.02 * np.exp(-x * x):.6f}" for x in v))
    win.calibration_info = {"source": "local", "velocity_calibrated": 6.05,
                            "sextet_pattern": "normos"}
    win._load_file(vfile)
    msg = win.statusBar().currentMessage()
    assert "6.0500" in msg and "7.3000" in msg and "proc.txt" in msg


def test_fit_state_axis_follows_panel_vmax(make_window):
    """Una Vmax puesta por código (sin señal) no deja el eje de los datos atrás:
    el estado del ajuste usa siempre el de la Vmax del panel."""
    import numpy as np
    win = make_window()
    win._load_file(SPECTRUM)
    win.calib.vmax.set_value(6.5)          # sin señal, como hacen sesión/web/calibración
    st = win._build_state()
    assert st.values["vmax"] == pytest.approx(6.5)
    assert np.abs(st.velocity).max() == pytest.approx(6.5, rel=1e-6)


def test_fit_result_outside_panel_range_is_not_clipped(make_window):
    """Un resultado fuera del rango del control (p. ej. profundidad 0.33 con el
    panel a 0.07) se muestra entero: antes se recortaba en silencio y el
    modelo dibujado y el siguiente ajuste partían del valor recortado."""
    win = make_window()
    cp = win.components_panels[0]
    hi = cp.params["depth"].spin.maximum()
    cp.apply_values({"s1_depth": hi + 0.25})
    assert cp.params["depth"].value() == pytest.approx(hi + 0.25)
    cp.params["depth"].set_value(hi + 1.0)          # a mano sigue recortando
    assert cp.params["depth"].value() == pytest.approx(hi + 0.25)


def test_doublet_frees_quadrupole_splitting(make_window):
    """Al pasar de sextete a doblete, ΔEQ queda libre (el sextete por defecto
    lo fija en 0 y antes se quedaba bloqueado)."""
    win = make_window()
    cp = win.components_panels[0]
    assert cp.params["quad"].is_fixed()
    cp.type_combo.setCurrentText("Doblete")
    assert not cp.params["quad"].is_fixed()


def test_sample_sessions_open_their_spectrum(make_window, monkeypatch):
    """Las sesiones de ejemplo abren su espectro junto a ellas (antes apuntaban
    a rutas de otro ordenador y se usaban las cuentas embebidas)."""
    # «Ajustar Vmax» de la sesión de calibración avisa con un diálogo modal.
    monkeypatch.setattr(mq.QtWidgets.QMessageBox, "information",
                        staticmethod(lambda *a, **k: mq.QtWidgets.QMessageBox.StandardButton.Ok))
    for name in ("calibration_session.json", "Fe3O4_session.json"):
        win = make_window()
        assert win.load_session_file(DATA / name)
        assert win.file.path.exists() and win.file.path.parent == DATA


def test_manager_deletes_whole_instrument_to_trash(qapp, tmp_path, monkeypatch):
    """«Eliminar equipo…» del gestor borra el equipo con sus calibraciones
    (a la papelera) tras confirmar; con «No» no toca nada."""
    from gui.instrument_manager import InstrumentManagerDialog
    QMB = mq.QtWidgets.QMessageBox
    lib = _lab(tmp_path)
    n = len(lib.calibrations("Lab B"))
    asked = []
    answer = [QMB.StandardButton.No]

    def _question(_parent, _title, text, *a, **k):
        asked.append(text)
        return answer[0]
    monkeypatch.setattr(QMB, "question", staticmethod(_question))
    dlg = InstrumentManagerDialog(None, lib, "Lab B")
    assert dlg.btn_delete.isEnabled()
    dlg.btn_delete.click()
    assert lib.get("Lab B") is not None and len(lib.calibrations("Lab B")) == n
    assert "Lab B" in asked[0] and str(n) in asked[0] and str(lib.trash_folder) in asked[0]
    answer[0] = QMB.StandardButton.Yes
    dlg.btn_delete.click()
    assert lib.get("Lab B") is None
    assert dlg.instrument_name() != "Lab B"
    trashed = list(lib.trash_folder.iterdir())
    assert len(trashed) == 1 and (trashed[0] / "calibrations.json").exists()
    # Uno nuevo con el mismo nombre empieza sin calibraciones.
    from core.instruments import InstrumentProfile
    lib.save(InstrumentProfile(name="Lab B"))
    assert lib.calibrations("Lab B") == []
    dlg.deleteLater()


def test_fixed_calibration_carries_velocity_direction(make_window, tmp_path, monkeypatch):
    """La calibración fijada guarda el sentido del eje y lo aplica a lo que se
    abre sin equipo; antes cada fichero heredaba el del último abierto."""
    import shutil
    from mossbauer_i18n import tr
    monkeypatch.setattr(mq.QtWidgets.QMessageBox, "information",
                        staticmethod(lambda *a, **k: None))
    win = make_window()
    from core.instruments import InstrumentLibrary
    win._instruments = InstrumentLibrary(tmp_path / "lib")      # sin equipos
    files = []
    for n in ("cal.adt", "a.adt", "b.adt"):
        shutil.copy(SPECTRUM, tmp_path / n)
        files.append(tmp_path / n)
    win._open_spectrum(files[0])
    rev = win.calib.reverse_velocity
    rev.setChecked(True)
    win._use_as_calibration_quick()
    assert win.calibration_info["reverse_velocity"] is True
    assert tr("calib.reversed") in win.calib_label.text()
    # Otro espectro dejó el panel sin invertir: el siguiente vuelve al de la calibración.
    rev.setChecked(False)
    win._open_spectrum(files[1])
    assert rev.isChecked() and win.file.velocity[0] > 0
    assert tr("status.reverse_from_calibration") in win.statusBar().currentMessage()
    # Calibración antigua (sin sentido guardado): se respeta el panel.
    win.calibration_info = {k: v for k, v in win.calibration_info.items()
                            if k != "reverse_velocity"}
    rev.setChecked(False)
    win._open_spectrum(files[2])
    assert not rev.isChecked() and win.file.velocity[0] < 0


def test_exportar_importar_equipos_desde_la_ventana(make_window, qapp, tmp_path, monkeypatch):
    """El gestor exporta equipos a un .zip; soltarlo (o abrirlo) en la ventana
    principal enseña qué trae y lo importa en la biblioteca local."""
    from PySide6 import QtWidgets
    from core.instruments import InstrumentLibrary
    from gui import instrument_manager as im
    src = _lab(tmp_path / "a")
    zip_path = tmp_path / "eq.zip"
    monkeypatch.setattr(QtWidgets.QDialog, "exec",
                        lambda self: QtWidgets.QDialog.DialogCode.Accepted)
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(zip_path), "")))
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", staticmethod(lambda *a, **k: None))
    dlg = im.InstrumentManagerDialog(None, src, "Lab B")
    assert dlg.btn_export.isEnabled()
    dlg.btn_export.click()
    assert zip_path.is_file()
    dlg.deleteLater()

    win = make_window()
    win._instruments = InstrumentLibrary(tmp_path / "b")
    win._import_instrument_bundle(zip_path)
    assert win._instruments.names() == ["Lab B"]
    assert len(win._instruments.calibrations("Lab B")) == len(src.calibrations("Lab B"))
    # La carpeta se puede copiar desde el gestor.
    btn = im.folder_button(None, tmp_path / "b")
    btn.menu().actions()[1].trigger()
    assert QtWidgets.QApplication.clipboard().text() == str(tmp_path / "b")


def test_importar_suelta_el_equipo_anterior_si_no_lee_el_fichero(qapp, tmp_path):
    """El equipo heredado con otro formato dejaba OK desactivado sin remedio."""
    from core.instruments import InstrumentLibrary, InstrumentProfile
    from core.spectrum_import import ImportHints
    from gui.import_dialog import ImportDialog
    lib = InstrumentLibrary(tmp_path / "lib")
    lib.save(InstrumentProfile(name="Lab V", import_hints=ImportHints(columns=("velocity", "y"))))
    ok = mq.QtWidgets.QDialogButtonBox.Ok
    dlg = ImportDialog(None, SPECTRUM, library=lib, instrument="Lab V")
    assert dlg.instrument_name() is None and dlg.hints() == ImportHints()
    assert dlg.buttons.button(ok).isEnabled() and dlg.result.y.size == 512
    assert "Lab V" in dlg.summary.text()            # se dice qué ha pasado
    # Elegido a mano se respeta, aunque no lea el fichero.
    dlg.instrument_combo.setCurrentIndex(dlg.instrument_combo.findData("Lab V"))
    assert dlg.instrument_name() == "Lab V" and not dlg.buttons.button(ok).isEnabled()
    dlg.deleteLater()


def test_distribucion_no_dibuja_nitidas_quitadas(make_window, monkeypatch):
    """Al bajar el número de componentes en modo distribución, el último
    ajuste (con la nítida que se quitó) dejaba de corresponder pero seguía
    dibujado: ahora se ven los datos y, en vista previa, la nítida que queda
    (con los valores de su panel) hasta volver a ajustar."""
    win = make_window()
    monkeypatch.setattr(win, "_show_distribution_dialog", lambda *_a, **_k: None)
    win._load_file(DATA / "sintetico_dist_bhf_nitido.adt")
    win.mode_combo.setCurrentIndex(1)
    win.dist_panel.use_sharp.setChecked(True)
    win.n_components_spin.setValue(2)
    win.components_panels[1].params["bhf"].set_value(45.0)
    win.on_fit()

    def dibujadas():
        return [ln.get_label() for ln in win.canvas.fig.axes[0].get_lines()
                if not ln.get_label().startswith("_")]
    assert len(dibujadas()) == 5                       # datos, P, 2 nítidas, modelo
    win.n_components_spin.setValue(1)
    assert len(dibujadas()) == 2                       # datos y la nítida que queda
    win.on_fit()
    assert len(dibujadas()) == 4


def test_desmarcar_paleta_automatica_pide_color(make_window, monkeypatch):
    """Desmarcar «Automático (paleta)» volvía a poner la paleta (la casilla
    reaparecía marcada). Ahora abre el selector, que parte del último color
    elegido; si se cancela, sigue la paleta."""
    from PySide6 import QtGui, QtWidgets
    win = make_window()
    cp = win.components_panels[0]
    pedido = []

    def selector(inicial, *_a, **_k):
        pedido.append(QtGui.QColor(inicial).name())
        return QtGui.QColor(respuesta[0])
    monkeypatch.setattr(QtWidgets.QColorDialog, "getColor", selector)

    def desmarcar_auto():
        cp._on_auto_color_triggered(False)          # lo que llega al desmarcarla

    respuesta = ["#00ff00"]
    desmarcar_auto()
    assert cp.color == "#00ff00"
    cp.set_color(None)                                  # vuelve a la paleta
    respuesta = [QtGui.QColor()]                        # cancelar
    desmarcar_auto()
    assert cp.color is None and pedido[-1] == "#00ff00"


def test_dibujar_y_desplazar_de_la_barra_se_excluyen(make_window):
    """Con la mano (desplazar) o el zoom de la barra activos, «Dibujar» se
    ignoraba sin avisar y el ratón movía el espectro. Ahora activar uno
    apaga el otro (también con Mover y Máscara)."""
    win = make_window()
    tb = win.toolbar
    tb.pan()
    assert "pan" in str(tb.mode)
    win.btn_draw.setChecked(True)
    assert not str(tb.mode)                       # Dibujar quita la mano
    tb.zoom()
    assert not win.btn_draw.isChecked()           # el zoom quita Dibujar
    win.btn_move.setChecked(True)
    assert not str(tb.mode) and win.btn_move.isChecked()
    tb.pan()
    assert not win.btn_move.isChecked()
    win.act_mask_edit.setChecked(True)
    assert not str(tb.mode)


def test_globo_de_i_rel_del_doblete_sigue_el_convenio(make_window):
    """En el doblete, I rel mostraba el globo del sextete (líneas 2,5/3,4).
    Ahora dice si es razón de alturas o de áreas según el convenio activo,
    con los nombres del menú, y cambia al cambiar el convenio."""
    from mossbauer_i18n import tr
    win = make_window()
    cp = win.components_panels[0]
    cp.type_combo.setCurrentText("Doblete")
    profundidad = cp.params["int2"]._help
    assert tr("conventions.intensity_depth") in profundidad
    assert tr("conventions.intensity_area_opt") in profundidad     # la ruta del menú
    assert "{" not in profundidad
    win.set_convention("intensity_convention", "area", persist=False)
    area = cp.params["int2"]._help
    assert area != profundidad and tr("conventions.intensity_area_opt") in area
    win.set_convention("intensity_convention", "depth", persist=False)


def test_editar_calibracion_conserva_id_y_copia(qapp, tmp_path, monkeypatch):
    """«Editar calibración…» corrige los datos de la seleccionada sin
    perder su id ni su copia del espectro."""
    from PySide6 import QtWidgets
    from gui.instrument_manager import CalibrationEntryDialog, InstrumentManagerDialog
    lib = _lab(tmp_path)
    antes = lib.calibrations("Lab B")[0]
    dlg = InstrumentManagerDialog(None, lib, "Lab B")
    dlg.table.selectRow(0)
    assert dlg.btn_edit_cal.isEnabled()

    def aceptar(self):
        assert self.vmax_spin.value() == pytest.approx(antes.vmax)   # parte de lo guardado
        self.vmax_spin.setValue(11.111)
        self.notes_edit.setText("corregida")
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(CalibrationEntryDialog, "exec", aceptar)
    dlg._on_edit_calibration()
    despues = next(r for r in lib.calibrations("Lab B") if r.id == antes.id)
    assert despues.vmax == pytest.approx(11.111) and despues.notes == "corregida"
    assert despues.file_name == antes.file_name
    dlg.deleteLater()


def test_editar_entrada_y_medio_otro(qapp, tmp_path, monkeypatch):
    """«Editar entrada…» corrige valores y condiciones de una entrada; el
    medio «otro» guarda su texto; ya no se ofrece «disolución» (líquida: sin
    espectro Mössbauer) y las entradas antiguas con ella se leen como «otro»."""
    from PySide6 import QtWidgets
    from core.compound_library import MEDIA, CompoundEntry, CompoundLibrary
    from gui.compound_library_ui import AddToLibraryDialog, CompoundLibraryDialog
    assert "solution" not in MEDIA
    vieja = CompoundEntry.from_dict({"kind": "Doblete", "params": {"delta": 0.4},
                                     "medium": "solution"})
    assert vieja.medium == "other" and vieja.medium_other == "solution"
    lib = CompoundLibrary(tmp_path)
    lib.add_entry("FeX", CompoundEntry(kind="Doblete",
                                       params={"delta": 0.40, "quad": 1.0, "gamma1": 0.3},
                                       errors={"delta": 0.01, "quad": 0.02},
                                       temperature_k=80.0, medium="solid"))
    comp = lib.find("FeX")
    dlg = CompoundLibraryDialog(None, lib)
    top = dlg.tree.topLevelItem(0)
    dlg.tree.setCurrentItem(top.child(0))
    assert dlg.btn_edit.isEnabled()

    def aceptar(self):
        assert self.param_spins["quad"].value() == pytest.approx(1.0)
        self.param_spins["quad"].setValue(1.25)
        self.medium_combo.setCurrentIndex(self.medium_combo.findData("other"))
        assert self.medium_other_edit.isEnabled()
        self.medium_other_edit.setText("vidrio")
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(AddToLibraryDialog, "exec", aceptar)
    dlg._on_edit()
    e = lib.find("FeX").entries[0]
    assert len(lib.find("FeX").entries) == 1 and e.id == comp.entries[0].id
    assert e.params["quad"] == pytest.approx(1.25) and e.temperature_k == 80.0
    assert e.errors == {"delta": 0.01}                  # la σ de ΔEQ ya no vale
    assert (e.medium, e.medium_other) == ("other", "vidrio")
    assert "vidrio" in e.conditions_text()
    dlg.deleteLater()


def test_editar_entrada_de_varios_sitios(qapp, tmp_path, monkeypatch):
    """Los sitios se ven en una tabla y se pueden corregir (nombre, % de área,
    δ/ΔEQ/B/Γ); el tipo no. El error de un valor cambiado se quita."""
    from PySide6 import QtWidgets
    from core.compound_library import CompoundEntry, CompoundLibrary, CompoundSite
    from gui.compound_library_ui import AddToLibraryDialog, CompoundLibraryDialog
    lib = CompoundLibrary(tmp_path)
    sitios = [CompoundSite(kind="Sextete", params={"delta": 0.28, "quad": -0.01, "bhf": 49.0,
                                                   "gamma1": 0.3},
                           errors={"delta": 0.01, "bhf": 0.1}, label="A", area_pct=34.0),
              CompoundSite(kind="Sextete", params={"delta": 0.66, "quad": 0.0, "bhf": 46.0,
                                                   "gamma1": 0.35},
                           errors={"bhf": 0.2}, label="B", area_pct=66.0),
              CompoundSite(kind="Doblete", params={"delta": 0.4, "quad": 0.7, "gamma1": 0.3},
                           area_pct=None)]
    lib.add_entry("Fe3O4", CompoundEntry.from_sites(sitios, delta_reference="alpha_fe"))
    dlg = CompoundLibraryDialog(None, lib)
    dlg.tree.setCurrentItem(dlg.tree.topLevelItem(0).child(0))

    def aceptar(self):
        t = self.sites_table
        assert t.rowCount() == 3
        assert not (t.item(0, 1).flags() & QtCore.Qt.ItemFlag.ItemIsEditable)   # tipo
        assert not (t.item(2, 5).flags() & QtCore.Qt.ItemFlag.ItemIsEditable)   # B del doblete
        t.item(1, 5).setText("45.6")          # B del sitio B
        t.item(0, 0).setText("tetra")
        t.item(0, 2).setText("33")
        return QtWidgets.QDialog.DialogCode.Accepted
    from PySide6 import QtCore
    monkeypatch.setattr(AddToLibraryDialog, "exec", aceptar)
    dlg._on_edit()
    e = lib.find("Fe3O4").entries[0]
    s = e.sites()
    assert len(s) == 3 and s[0].label == "tetra" and s[0].area_pct == pytest.approx(33)
    assert s[0].errors == {"delta": 0.01, "bhf": 0.1}           # sin tocar
    assert s[1].params["bhf"] == pytest.approx(45.6) and s[1].errors == {}
    assert s[2].kind == "Doblete" and "bhf" not in s[2].params and s[2].label == ""
    dlg.deleteLater()


def test_biblioteca_exportar_como_tabla(qtbot, tmp_path, monkeypatch):
    """Biblioteca › Exportar como tabla…: CSV o Markdown según la extensión."""
    from PySide6 import QtWidgets
    from core.compound_library import CompoundEntry, CompoundLibrary
    from gui import compound_library_ui as cl
    lib = CompoundLibrary(tmp_path / "lib")
    lib.add_entry("FeX", CompoundEntry(kind="Doblete", params={"delta": 0.4, "quad": 1.0},
                                       medium="frozen_solution"))
    dlg = cl.CompoundLibraryDialog(None, lib)
    qtbot.addWidget(dlg)
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", staticmethod(lambda *a, **k: 0))
    for nombre, filtro in (("tabla", "Markdown (*.md)"), ("hoja.csv", "CSV (*.csv)")):
        monkeypatch.setattr(cl.file_dialogs, "get_save_file_name",
                            lambda *a, _n=nombre, _f=filtro, **k: (str(tmp_path / _n), _f))
        dlg.btn_table.click()
    md = (tmp_path / "tabla.md").read_text(encoding="utf-8")
    assert "## FeX" in md and cl.medium_label("frozen_solution") in md
    assert (tmp_path / "hoja.csv").read_text(encoding="utf-8-sig").startswith("compound,")
