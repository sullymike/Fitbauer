"""Equipos y sus calibraciones (Archivo → Equipos y calibraciones…).

Cada equipo guarda sus calibraciones de velocidad con la fecha desde la que
valen; al importar un espectro con ese equipo se le asigna la vigente en su
fecha de medida o la más reciente, según la regla del equipo
(:meth:`core.instruments.InstrumentLibrary.choose_calibration`). Aquí solo
hay controles: el almacenamiento vive en :mod:`core.instruments`.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Callable

from PySide6 import QtCore, QtGui, QtWidgets

from gui import file_dialogs

from core.constants import active_isotope_name
from core.isotopes import DEFAULT_ISOTOPE, get_isotope
from gui.isotope_ui import fill_isotope_combo, isotope_label
from mossbauer_i18n import tr
from core.instruments import (
    CalibrationRecord, InstrumentLibrary, InstrumentProfile, export_instruments,
    import_instrument_bundle, read_instrument_bundle, split_patterns,
)

_PATTERNS = (("normos", "conventions.sextet_normos_opt", "Momentos nucleares (Fitbauer y NORMOS)"),
             ("legacy", "conventions.sextet_legacy", "Histórico de Fitbauer (hasta v5.2.4)"))
_DATE_ORDERS = (("dmy", "instr.date_dmy", "día/mes/año"),
                ("mdy", "instr.date_mdy", "mes/día/año"))


def confirm_and_delete_instrument(parent, library: InstrumentLibrary, name: str) -> bool:
    """Pide confirmación y borra el equipo entero (va a la papelera de la
    biblioteca). Devuelve si se borró."""
    n = len(library.calibrations(name))
    ans = QtWidgets.QMessageBox.question(
        parent, tr("import.delete_instrument", default="Eliminar equipo"),
        tr("import.delete_confirm", name=name, n=n, trash=str(library.trash_folder),
           default="¿Eliminar el equipo «{name}» y sus {n} calibraciones? "
                   "Se guardan en {trash}, por si hiciera falta recuperarlas."))
    if ans != QtWidgets.QMessageBox.StandardButton.Yes:
        return False
    try:
        library.delete(name)
    except OSError as exc:
        QtWidgets.QMessageBox.critical(
            parent, tr("import.delete_instrument", default="Eliminar equipo"), str(exc))
        return False
    return True


def folder_button(parent, folder: Path) -> QtWidgets.QToolButton:
    """Botón «Carpeta» con menú: abrirla en el explorador o copiar su ruta
    (la carpeta de configuración está oculta y cuesta encontrarla)."""
    btn = QtWidgets.QToolButton(parent)
    btn.setText(tr("instr.folder", default="Carpeta"))
    btn.setToolTip(tr("instr.folder_tip", path=str(folder),
                      default="Dónde se guardan los equipos y sus calibraciones: {path}"))
    btn.setPopupMode(QtWidgets.QToolButton.InstantPopup)
    menu = QtWidgets.QMenu(btn)

    def _open() -> None:
        folder.mkdir(parents=True, exist_ok=True)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(folder)))

    menu.addAction(tr("instr.folder_open", default="Abrir la carpeta"), _open)
    menu.addAction(tr("instr.folder_copy", default="Copiar la ruta"),
                   lambda: QtWidgets.QApplication.clipboard().setText(str(folder)))
    btn.setMenu(menu)
    return btn


def export_instruments_interactive(parent, library: InstrumentLibrary,
                                   preselect: str | None = None) -> Path | None:
    """Elegir equipos y guardarlos (con calibraciones y espectros) en un ZIP."""
    names = library.names()
    if not names:
        return None
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle(tr("instr.export", default="Exportar equipos…"))
    v = QtWidgets.QVBoxLayout(dlg)
    lab = QtWidgets.QLabel(tr("instr.export_hint",
                              default="Se guardan el perfil, las calibraciones y la copia de "
                                      "cada espectro de calibración en un .zip, para llevarlos "
                                      "a otro ordenador (Importar… en esta misma ventana, o "
                                      "arrastrándolo a la ventana principal)."))
    lab.setWordWrap(True)
    v.addWidget(lab)
    lst = QtWidgets.QListWidget()
    for name in names:
        it = QtWidgets.QListWidgetItem(
            f"{name}  ({len(library.calibrations(name))})")
        it.setData(QtCore.Qt.UserRole, name)
        it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable)
        it.setCheckState(QtCore.Qt.Checked if preselect in (None, name)
                         else QtCore.Qt.Unchecked)
        lst.addItem(it)
    v.addWidget(lst)
    bb = QtWidgets.QDialogButtonBox(
        QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    v.addWidget(bb)
    if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
        return None
    chosen = [lst.item(i).data(QtCore.Qt.UserRole) for i in range(lst.count())
              if lst.item(i).checkState() == QtCore.Qt.Checked]
    if not chosen:
        return None
    default = f"fitbauer_{'instruments' if len(chosen) > 1 else chosen[0]}_{dt.date.today():%Y%m%d}.zip"
    path, _ = file_dialogs.get_save_file_name(
        parent, tr("instr.export", default="Exportar equipos…"),
        str(Path.home() / default.replace(" ", "_")), "ZIP (*.zip)", near_data=False)
    if not path:
        return None
    try:
        out = export_instruments(library, chosen, path)
    except (OSError, KeyError, ValueError) as exc:
        QtWidgets.QMessageBox.critical(parent, tr("instr.export", default="Exportar equipos…"),
                                       str(exc))
        return None
    QtWidgets.QMessageBox.information(
        parent, tr("instr.export", default="Exportar equipos…"),
        tr("instr.export_done", n=len(chosen), path=str(out),
           default="{n} equipo(s) exportado(s) a {path}"))
    return out


def import_instruments_interactive(parent, library: InstrumentLibrary,
                                   path: str | Path | None = None) -> bool:
    """Leer un ZIP de equipos, enseñar qué trae frente a lo que ya hay e
    importarlo si se acepta. Nada se borra: solo se añaden calibraciones."""
    title = tr("instr.import", default="Importar equipos…")
    if path is None:
        path, _ = file_dialogs.get_open_file_name(
            parent, title, str(Path.home()), "ZIP (*.zip);;All (*.*)")
        if not path:
            return False
    try:
        items = read_instrument_bundle(path, library)
    except Exception as exc:                            # noqa: BLE001
        QtWidgets.QMessageBox.critical(parent, title, tr(
            "instr.import_bad", error=f"{type(exc).__name__}: {exc}",
            default="No es un paquete de equipos de Fitbauer: {error}"))
        return False
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.resize(720, 320)
    v = QtWidgets.QVBoxLayout(dlg)
    v.addWidget(QtWidgets.QLabel(Path(path).name))
    table = QtWidgets.QTableWidget(len(items), 3)
    table.setHorizontalHeaderLabels([
        tr("import.instrument", default="Equipo"),
        tr("instr.import_status", default="En este ordenador"),
        tr("instr.import_cals", default="Calibraciones")])
    status_text = {
        "new": tr("instr.import_new", default="nuevo: se crea"),
        "same": tr("instr.import_same", default="ya existe (mismo perfil)"),
        "different": tr("instr.import_different",
                        default="ya existe con otro perfil: se conserva el local"),
        "error": tr("instr.import_error", default="no se puede leer"),
    }
    for i, it in enumerate(items):
        cals = (it.error or "") if it.status == "error" else tr(
            "instr.import_cal_counts", new=len(it.new_records), dup=it.duplicate_records,
            default="{new} nuevas, {dup} ya estaban")
        for j, text in enumerate((it.profile.name, status_text[it.status], cals)):
            table.setItem(i, j, QtWidgets.QTableWidgetItem(text))
    table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setStretchLastSection(True)
    table.resizeColumnsToContents()
    v.addWidget(table, stretch=1)
    replace = QtWidgets.QCheckBox(tr(
        "instr.import_replace",
        default="Sustituir el perfil local por el del paquete (lectura, plegado, "
                "reconocimiento) en los que ya existen"))
    replace.setVisible(any(it.status == "different" for it in items))
    v.addWidget(replace)
    note = QtWidgets.QLabel(tr(
        "instr.import_note", default="Solo se añaden calibraciones: ninguna de las que ya "
                                     "hay se borra ni se modifica."))
    note.setWordWrap(True)
    v.addWidget(note)
    bb = QtWidgets.QDialogButtonBox(
        QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    bb.button(QtWidgets.QDialogButtonBox.Ok).setText(tr("instr.import_do", default="Importar"))
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    v.addWidget(bb)
    if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
        return False
    rep = import_instrument_bundle(library, items, replace_profiles=replace.isChecked())
    lines = []
    for name in rep.created:
        lines.append(tr("instr.import_rep_created", name=name, default="«{name}»: creado"))
    for name in rep.profiles_replaced:
        lines.append(tr("instr.import_rep_replaced", name=name,
                        default="«{name}»: perfil sustituido"))
    for name, n in rep.calibrations_added.items():
        lines.append(tr("instr.import_rep_cals", name=name, n=n,
                        skipped=rep.calibrations_skipped.get(name, 0),
                        default="«{name}»: {n} calibraciones añadidas, {skipped} ya estaban"))
    for name, err in rep.errors.items():
        lines.append(f"«{name}»: {err}")
    QtWidgets.QMessageBox.information(parent, title, "\n".join(lines) or "—")
    return bool(rep.created or rep.profiles_replaced or any(rep.calibrations_added.values()))


def pattern_label(pattern: str) -> str:
    for value, key, default in _PATTERNS:
        if value == pattern:
            return tr(key, default=default)
    return pattern


def sigma_spin(value: float | None) -> QtWidgets.QDoubleSpinBox:
    """Casilla «± σ» de una calibración; 0 se muestra «—» (no consta)."""
    sp = QtWidgets.QDoubleSpinBox()
    sp.setRange(0.0, 1.0)
    sp.setDecimals(5)
    sp.setSingleStep(0.0001)
    sp.setPrefix("± ")
    sp.setSpecialValueText("± —")
    sp.setValue(float(value or 0.0))
    sp.setToolTip(tr("calib.sigma_tip"))
    return sp


def sigma_value(sp: QtWidgets.QDoubleSpinBox) -> float | None:
    v = float(sp.value())
    return v if v > 0 else None


def with_sigma(value: float | None, sigma: float | None, nd: int = 4) -> str:
    if value is None:
        return ""
    return f"{value:.{nd}f}" + (f" ± {sigma:.{nd + 1}f}" if sigma else "")


def calibration_details(record) -> str:
    """Una calibración en una línea, para revisarla antes de aplicarla:
    título (muestra), fecha de validez, Vmax, IS, patrón y notas, con sus
    errores si los guarda. Es texto enriquecido (muestra y notas, escapadas)."""
    from html import escape
    parts = [f"<b>{escape(record.sample)}</b>"] if record.sample else []
    parts.append(tr("instr.details_valid", date=record.date.isoformat(),
                    default="válida desde {date}"))
    parts.append(f"Vmax = {with_sigma(record.vmax, record.vmax_uncertainty)} mm/s")
    iso = with_sigma(record.isomer_shift, record.isomer_shift_uncertainty)
    parts.append(f"IS = {iso or '—'} mm/s")
    parts.append(f"{tr('instr.pattern', default='Patrón')}: {pattern_label(record.sextet_pattern)}")
    if record.notes:
        parts.append(f"{tr('instr.notes', default='Notas')}: {escape(record.notes)}")
    return " · ".join(parts)


class CalibrationEntryDialog(QtWidgets.QDialog):
    """Datos de una calibración: fecha, Vmax, patrón, IS, muestra y notas."""

    def __init__(self, parent, *, date: dt.date | None = None, vmax: float = 10.0,
                 pattern: str = "normos", isomer_shift: float | None = None,
                 sample: str = "", file_name: str | None = None,
                 vmax_uncertainty: float | None = None,
                 isomer_shift_uncertainty: float | None = None,
                 notes: str = "", isotope: str = DEFAULT_ISOTOPE):
        super().__init__(parent)
        self.setWindowTitle(tr("instr.add_calibration", default="Añadir calibración"))
        form = QtWidgets.QFormLayout(self)
        self.date_edit = QtWidgets.QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        d = date or dt.date.today()
        self.date_edit.setDate(QtCore.QDate(d.year, d.month, d.day))
        form.addRow(tr("instr.valid_from", default="Válida desde"), self.date_edit)
        self.vmax_spin = QtWidgets.QDoubleSpinBox()
        self.vmax_spin.setRange(-200.0, 200.0)
        self.vmax_spin.setDecimals(4)
        self.vmax_spin.setValue(float(vmax))
        self.vmax_sigma = sigma_spin(vmax_uncertainty)
        vrow = QtWidgets.QHBoxLayout()
        vrow.addWidget(self.vmax_spin, stretch=1)
        vrow.addWidget(self.vmax_sigma)
        form.addRow("Vmax (mm/s)", vrow)
        self.pattern_combo = QtWidgets.QComboBox()
        for value, key, default in _PATTERNS:
            self.pattern_combo.addItem(tr(key, default=default), value)
        self.pattern_combo.setCurrentIndex(max(0, self.pattern_combo.findData(pattern)))
        form.addRow(tr("conventions.sextet_title", default="Patrón de líneas del sextete"),
                    self.pattern_combo)
        # El patrón es un convenio del ⁵⁷Fe; en otro isótopo, qué da su muestra.
        form.setRowVisible(self.pattern_combo, isotope == DEFAULT_ISOTOPE)
        if isotope != DEFAULT_ISOTOPE:
            note = QtWidgets.QLabel(tr("isotope.calib_note",
                                       ref=get_isotope(isotope).delta_reference))
            note.setWordWrap(True)
            form.addRow(note)
        self.iso_check = QtWidgets.QCheckBox()
        self.iso_spin = QtWidgets.QDoubleSpinBox()
        self.iso_spin.setRange(-5.0, 5.0)
        self.iso_spin.setDecimals(4)
        self.iso_check.setChecked(isomer_shift is not None)
        self.iso_spin.setValue(float(isomer_shift or 0.0))
        self.iso_spin.setEnabled(isomer_shift is not None)
        self.iso_sigma = sigma_spin(isomer_shift_uncertainty)
        self.iso_sigma.setEnabled(isomer_shift is not None)
        self.iso_check.toggled.connect(self.iso_spin.setEnabled)
        self.iso_check.toggled.connect(self.iso_sigma.setEnabled)
        iso_row = QtWidgets.QHBoxLayout()
        iso_row.addWidget(self.iso_check)
        iso_row.addWidget(self.iso_spin, stretch=1)
        iso_row.addWidget(self.iso_sigma)
        form.addRow("IS (mm/s)", iso_row)
        self.sample_edit = QtWidgets.QLineEdit(sample)
        form.addRow(tr("label.calib_sample_name", default="Muestra"), self.sample_edit)
        self.notes_edit = QtWidgets.QLineEdit(notes)
        form.addRow(tr("instr.notes", default="Notas"), self.notes_edit)
        if file_name:
            form.addRow(tr("instr.file", default="Fichero"), QtWidgets.QLabel(file_name))
        bb = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def record(self) -> CalibrationRecord:
        q = self.date_edit.date()
        return CalibrationRecord(
            date=dt.date(q.year(), q.month(), q.day()),
            vmax=float(self.vmax_spin.value()),
            sextet_pattern=self.pattern_combo.currentData(),
            isomer_shift=float(self.iso_spin.value()) if self.iso_check.isChecked() else None,
            vmax_uncertainty=sigma_value(self.vmax_sigma),
            isomer_shift_uncertainty=(sigma_value(self.iso_sigma)
                                      if self.iso_check.isChecked() else None),
            sample=self.sample_edit.text().strip(),
            notes=self.notes_edit.text().strip(),
        )


class InstrumentManagerDialog(QtWidgets.QDialog):
    """Lista de equipos y, para el elegido, sus calibraciones por fecha.

    ``current_calibration`` devuelve la calibración que da el espectro activo
    (``dict`` con ``vmax``, ``isomer_shift``, ``sample``, ``path``, ``date``,
    ``sextet_pattern``) o ``None`` si no hay espectro. ``apply_calibration``
    (``(equipo, id) -> bool``) aplica la calibración seleccionada al espectro
    activo; sin ella no aparece el botón. ``open_calibration`` (igual firma)
    abre en la ventana la copia del espectro de la calibración seleccionada.
    """

    COLUMNS = ("date", "vmax", "pattern", "is", "sample", "file", "notes")

    def __init__(self, parent, library: InstrumentLibrary, instrument: str | None = None,
                 current_calibration: Callable[[], dict | None] | None = None,
                 apply_calibration: Callable[[str, str], bool] | None = None,
                 open_calibration: Callable[[str, str], bool] | None = None):
        super().__init__(parent)
        self.library = library
        self.current_calibration = current_calibration
        self.apply_calibration = apply_calibration
        self.open_calibration = open_calibration
        self.setWindowTitle(tr("instr.title", default="Equipos y calibraciones"))
        self.resize(900, 460)
        v = QtWidgets.QVBoxLayout(self)

        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel(tr("import.instrument", default="Equipo")))
        self.instrument_combo = QtWidgets.QComboBox()
        self.instrument_combo.setMinimumWidth(220)
        top.addWidget(self.instrument_combo, stretch=1)
        self.btn_new = QtWidgets.QPushButton(tr("instr.new", default="Nuevo equipo…"))
        top.addWidget(self.btn_new)
        self.btn_delete = QtWidgets.QPushButton(
            tr("instr.delete", default="Eliminar equipo…"))
        self.btn_delete.setToolTip(tr("instr.delete_tip"))
        top.addWidget(self.btn_delete)
        self.btn_export = QtWidgets.QPushButton(tr("instr.export", default="Exportar equipos…"))
        self.btn_export.setToolTip(tr("instr.export_tip", default="Guarda equipos con sus "
                                      "calibraciones en un .zip para otro ordenador."))
        self.btn_import = QtWidgets.QPushButton(tr("instr.import", default="Importar equipos…"))
        self.btn_import.setToolTip(tr("instr.import_tip", default="Añade los equipos y "
                                      "calibraciones de un .zip exportado por Fitbauer."))
        top.addWidget(self.btn_export)
        top.addWidget(self.btn_import)
        top.addWidget(folder_button(self, library.root))
        top.addWidget(QtWidgets.QLabel(tr("instr.date_order", default="Fechas en sus ficheros")))
        self.date_order_combo = QtWidgets.QComboBox()
        for value, key, default in _DATE_ORDERS:
            self.date_order_combo.addItem(tr(key, default=default), value)
        top.addWidget(self.date_order_combo)
        v.addLayout(top)

        # Isótopo de la fuente: solo valen las calibraciones del mismo.
        iso_row = QtWidgets.QHBoxLayout()
        iso_row.addWidget(QtWidgets.QLabel(tr("isotope.label")))
        self.isotope_combo = QtWidgets.QComboBox()
        fill_isotope_combo(self.isotope_combo)
        self.isotope_combo.setToolTip(tr("isotope.instr_tip"))
        iso_row.addWidget(self.isotope_combo)
        self.isotope_hint = QtWidgets.QLabel(tr("isotope.instr_tip"))
        self.isotope_hint.setWordWrap(True)
        iso_row.addWidget(self.isotope_hint, stretch=1)
        v.addLayout(iso_row)

        # Reconocimiento automático (Cargar / arrastrar sin elegir equipo).
        match = QtWidgets.QHBoxLayout()
        match.addWidget(QtWidgets.QLabel(tr("instr.match", default="Reconocer sus ficheros por:")))
        match.addWidget(QtWidgets.QLabel(tr("instr.match_text", default="texto de la cabecera")))
        self.match_text_edit = QtWidgets.QLineEdit()
        self.match_text_edit.setPlaceholderText(tr("instr.match_text_ph", default="p. ej. WissEl; Lab B"))
        match.addWidget(self.match_text_edit, stretch=1)
        match.addWidget(QtWidgets.QLabel(tr("instr.match_name", default="nombre de fichero")))
        self.match_name_edit = QtWidgets.QLineEdit()
        self.match_name_edit.setPlaceholderText(tr("instr.match_name_ph", default="p. ej. *.ws5; FeB*"))
        match.addWidget(self.match_name_edit, stretch=1)
        tip = tr("instr.match_tip",
                 default="Varios valores separados por «;»: basta uno. Si rellenas los dos "
                         "campos, se exigen ambos. Al abrir un fichero sin elegir equipo, "
                         "el único equipo que lo reconoce se aplica solo.")
        for w in (self.match_text_edit, self.match_name_edit):
            w.setToolTip(tip)
            w.editingFinished.connect(self._on_match_changed)
        v.addLayout(match)

        self.table = QtWidgets.QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels([
            tr("instr.valid_from", default="Válida desde"), "Vmax (mm/s)",
            tr("instr.pattern", default="Patrón"), "IS (mm/s)",
            tr("label.calib_sample_name", default="Muestra").rstrip(": ："),
            tr("instr.file", default="Fichero"), tr("instr.notes", default="Notas")])
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        v.addWidget(self.table, stretch=1)
        rule_row = QtWidgets.QHBoxLayout()
        rule_row.addWidget(QtWidgets.QLabel(
            tr("instr.rule_label", default="Calibración de cada espectro:")))
        self.rule_combo = QtWidgets.QComboBox()
        self.rule_combo.addItem(tr("instr.rule_date", default="Por fecha de medida"), "date")
        self.rule_combo.addItem(tr("instr.rule_latest", default="La más reciente"), "latest")
        rule_row.addWidget(self.rule_combo)
        self.rule_hint = QtWidgets.QLabel()
        self.rule_hint.setWordWrap(True)
        rule_row.addWidget(self.rule_hint, stretch=1)
        v.addLayout(rule_row)

        row = QtWidgets.QHBoxLayout()
        self.btn_add_current = QtWidgets.QPushButton(
            tr("instr.add_current", default="Añadir el espectro actual…"))
        self.btn_add_manual = QtWidgets.QPushButton(
            tr("instr.add_manual", default="Añadir a mano…"))
        self.btn_edit_cal = QtWidgets.QPushButton(tr("instr.edit_calibration"))
        self.btn_edit_cal.setToolTip(tr("instr.edit_calibration_tip"))
        self.btn_remove = QtWidgets.QPushButton(
            tr("instr.remove_calibration", default="Eliminar calibración"))
        self.btn_apply = QtWidgets.QPushButton(
            tr("instr.apply", default="Aplicar al espectro actual"))
        self.btn_apply.setToolTip(tr(
            "instr.apply_tip", default="Usa la calibración seleccionada para el espectro "
            "abierto, sea cual sea su fecha."))
        self.btn_apply.setVisible(apply_calibration is not None)
        self.btn_open = QtWidgets.QPushButton(
            tr("instr.open_spectrum", default="Abrir espectro de calibración"))
        self.btn_open.setToolTip(tr(
            "instr.open_spectrum_tip", default="Abre la copia guardada del espectro de "
            "calibración, con su equipo y esta calibración, para revisarla o reajustarla."))
        self.btn_open.setVisible(open_calibration is not None)
        btn_close = QtWidgets.QPushButton(tr("button.close", default="Cerrar"))
        for b in (self.btn_add_current, self.btn_add_manual, self.btn_edit_cal,
                  self.btn_remove, self.btn_apply, self.btn_open):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(btn_close)
        v.addLayout(row)

        btn_close.clicked.connect(self.accept)
        self.btn_new.clicked.connect(self._on_new)
        self.btn_delete.clicked.connect(self._on_delete)
        self.btn_export.clicked.connect(
            lambda: export_instruments_interactive(self, self.library, self.instrument_name()))
        self.btn_import.clicked.connect(self._on_import)
        self.btn_add_current.clicked.connect(self._on_add_current)
        self.btn_add_manual.clicked.connect(self._on_add_manual)
        self.btn_edit_cal.clicked.connect(self._on_edit_calibration)
        self.table.itemDoubleClicked.connect(lambda *_: self._on_edit_calibration())
        self.btn_remove.clicked.connect(self._on_remove)
        self.btn_apply.clicked.connect(self._on_apply)
        self.btn_open.clicked.connect(self._on_open)
        self.instrument_combo.currentIndexChanged.connect(lambda *_: self._refresh())
        self.date_order_combo.currentIndexChanged.connect(self._on_date_order)
        self.rule_combo.currentIndexChanged.connect(self._on_rule)
        self.isotope_combo.currentIndexChanged.connect(self._on_isotope)
        self.table.itemSelectionChanged.connect(self._refresh_buttons)
        self._reload(instrument)

    # ── Equipos ───────────────────────────────────────────────────────────
    def instrument_name(self) -> str | None:
        return self.instrument_combo.currentData()

    def _reload(self, select: str | None = None) -> None:
        self.instrument_combo.blockSignals(True)
        self.instrument_combo.clear()
        for name in self.library.names():
            self.instrument_combo.addItem(name, name)
        idx = self.instrument_combo.findData(select)
        self.instrument_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.instrument_combo.blockSignals(False)
        self._refresh()

    def _on_new(self) -> None:
        name, ok = QtWidgets.QInputDialog.getText(
            self, tr("instr.new", default="Nuevo equipo…"),
            tr("import.instrument_name", default="Nombre del equipo:"))
        name = name.strip()
        if not ok or not name:
            return
        if self.library.get(name) is None:
            try:
                self.library.save(InstrumentProfile(name=name,
                                                    isotope=active_isotope_name()))
            except (OSError, ValueError) as exc:
                QtWidgets.QMessageBox.critical(self, tr("instr.new", default="Nuevo equipo…"),
                                               str(exc))
                return
        self._reload(name)

    def _on_delete(self) -> None:
        name = self.instrument_name()
        if name and confirm_and_delete_instrument(self, self.library, name):
            self._reload(None)

    def _on_import(self) -> None:
        if import_instruments_interactive(self, self.library):
            self._reload(self.instrument_name())

    def _on_date_order(self) -> None:
        profile = self.library.get(self.instrument_name() or "")
        if profile is None:
            return
        profile.date_order = self.date_order_combo.currentData()
        self.library.save(profile)

    def _on_isotope(self) -> None:
        profile = self.library.get(self.instrument_name() or "")
        if profile is None:
            return
        profile.isotope = self.isotope_combo.currentData()
        self.library.save(profile)
        self._refresh()

    def _instrument_isotope(self) -> str:
        profile = self.library.get(self.instrument_name() or "")
        return profile.isotope if profile else DEFAULT_ISOTOPE

    def _on_rule(self) -> None:
        profile = self.library.get(self.instrument_name() or "")
        if profile is not None:
            profile.calibration_rule = self.rule_combo.currentData()
            self.library.save(profile)
        self._refresh_rule_hint()

    def _refresh_rule_hint(self) -> None:
        if self.rule_combo.currentData() == "latest":
            text = tr("instr.rule_latest_tip",
                      default="Se aplica la calibración más reciente del equipo, sin mirar "
                              "fechas (para ficheros que no las traen).")
        else:
            text = tr("instr.rule",
                      default="A cada espectro importado con este equipo se le aplica la "
                              "última calibración con fecha igual o anterior a la de su medida.")
        self.rule_hint.setText(text)

    def _on_match_changed(self) -> None:
        profile = self.library.get(self.instrument_name() or "")
        if profile is None:
            return
        text = split_patterns(self.match_text_edit.text())
        name = split_patterns(self.match_name_edit.text())
        if (text, name) == (profile.match_text, profile.match_name):
            return
        profile.match_text, profile.match_name = text, name
        self.library.save(profile)

    # ── Calibraciones ─────────────────────────────────────────────────────
    def _records(self) -> list[CalibrationRecord]:
        name = self.instrument_name()
        return self.library.calibrations(name) if name else []

    def _refresh(self) -> None:
        name = self.instrument_name()
        profile = self.library.get(name) if name else None
        self.date_order_combo.blockSignals(True)
        self.date_order_combo.setCurrentIndex(
            max(0, self.date_order_combo.findData(profile.date_order if profile else "dmy")))
        self.date_order_combo.blockSignals(False)
        self.date_order_combo.setEnabled(profile is not None)
        self.rule_combo.blockSignals(True)
        self.rule_combo.setCurrentIndex(
            max(0, self.rule_combo.findData(profile.calibration_rule if profile else "date")))
        self.rule_combo.blockSignals(False)
        self.rule_combo.setEnabled(profile is not None)
        self._refresh_rule_hint()
        own = profile.isotope if profile else DEFAULT_ISOTOPE
        self.isotope_combo.blockSignals(True)
        self.isotope_combo.setCurrentIndex(max(0, self.isotope_combo.findData(own)))
        self.isotope_combo.blockSignals(False)
        self.isotope_combo.setEnabled(profile is not None)
        for edit, values in ((self.match_text_edit, profile.match_text if profile else []),
                             (self.match_name_edit, profile.match_name if profile else [])):
            edit.blockSignals(True)
            edit.setText("; ".join(values))
            edit.blockSignals(False)
            edit.setEnabled(profile is not None)
        records = self._records()
        self.table.setRowCount(len(records))
        for i, r in enumerate(records):
            cells = (r.date.isoformat(), with_sigma(r.vmax, r.vmax_uncertainty),
                     (pattern_label(r.sextet_pattern) if r.isotope == DEFAULT_ISOTOPE
                      else isotope_label(r.isotope)),
                     with_sigma(r.isomer_shift, r.isomer_shift_uncertainty),
                     r.sample, r.file_name or "", r.notes)
            for j, text in enumerate(cells):
                item = QtWidgets.QTableWidgetItem(text)
                item.setData(QtCore.Qt.UserRole, r.id)
                if r.isotope != own:            # de otra fuente: no se usa
                    item.setForeground(self.palette().brush(
                        QtGui.QPalette.ColorGroup.Disabled, QtGui.QPalette.ColorRole.Text))
                    item.setToolTip(tr("isotope.calib_other", cal=isotope_label(r.isotope),
                                       label=isotope_label(own)))
                self.table.setItem(i, j, item)
        self.table.resizeColumnsToContents()
        self._refresh_buttons()

    def _refresh_buttons(self) -> None:
        has = self.instrument_name() is not None
        self.btn_delete.setEnabled(has)
        self.btn_export.setEnabled(has)
        self.btn_add_manual.setEnabled(has)
        cur = self.current_calibration() if self.current_calibration else None
        own = self._instrument_isotope()
        cur_iso = (cur or {}).get("isotope") or DEFAULT_ISOTOPE
        self.btn_add_current.setEnabled(has and cur is not None and cur_iso == own)
        self.btn_add_current.setToolTip(
            "" if cur is None or cur_iso == own else
            tr("isotope.current_other", label=isotope_label(cur_iso), instr=isotope_label(own)))
        selected = has and bool(self.table.selectedItems())
        self.btn_remove.setEnabled(selected)
        self.btn_edit_cal.setEnabled(selected)
        self.btn_apply.setEnabled(
            selected and self.apply_calibration is not None and cur is not None
            and (self._selected_record() or CalibrationRecord).isotope == own)
        record = self._selected_record()
        self.btn_open.setEnabled(
            record is not None and self.open_calibration is not None
            and self.library.calibration_file(self.instrument_name(), record) is not None)

    def _selected_record(self) -> CalibrationRecord | None:
        items = self.table.selectedItems()
        if not items:
            return None
        rid = items[0].data(QtCore.Qt.UserRole)
        return next((r for r in self._records() if r.id == rid), None)

    def _add(self, dlg: CalibrationEntryDialog, source: Path | None) -> None:
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        try:
            self.library.add_calibration(self.instrument_name(), dlg.record(), source)
        except (OSError, KeyError, ValueError) as exc:
            QtWidgets.QMessageBox.critical(self, dlg.windowTitle(), str(exc))
            return
        self._refresh()

    def _on_add_manual(self) -> None:
        self._add(CalibrationEntryDialog(self, isotope=self._instrument_isotope()), None)

    def _on_add_current(self) -> None:
        cur = self.current_calibration() if self.current_calibration else None
        if not cur:
            return
        path = Path(cur["path"]) if cur.get("path") else None
        self._add(CalibrationEntryDialog(
            self, date=cur.get("date"), vmax=cur["vmax"],
            pattern=cur.get("sextet_pattern", "normos"),
            isomer_shift=cur.get("isomer_shift"), sample=cur.get("sample", ""),
            vmax_uncertainty=cur.get("vmax_uncertainty"),
            isomer_shift_uncertainty=cur.get("isomer_shift_uncertainty"),
            isotope=self._instrument_isotope(),
            file_name=path.name if path else None),
            path if path and path.is_file() else None)

    def _on_apply(self) -> None:
        items = self.table.selectedItems()
        if not items or self.apply_calibration is None:
            return
        if self.apply_calibration(self.instrument_name(), items[0].data(QtCore.Qt.UserRole)):
            self.accept()

    def _on_open(self) -> None:
        record = self._selected_record()
        if record is None or self.open_calibration is None:
            return
        if self.open_calibration(self.instrument_name(), record.id):
            self.accept()

    def _on_edit_calibration(self) -> None:
        """Corregir los datos de una calibración (fecha, Vmax, IS, muestra,
        notas…). Conserva su copia del espectro."""
        r = self._selected_record()
        if r is None:
            return
        dlg = CalibrationEntryDialog(
            self, date=r.date, vmax=r.vmax, pattern=r.sextet_pattern,
            isomer_shift=r.isomer_shift, sample=r.sample, file_name=r.file_name,
            vmax_uncertainty=r.vmax_uncertainty,
            isomer_shift_uncertainty=r.isomer_shift_uncertainty, notes=r.notes,
            isotope=r.isotope)
        dlg.setWindowTitle(tr("instr.edit_calibration_title"))
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        new = dlg.record()
        new.id = r.id
        try:
            self.library.update_calibration(self.instrument_name(), new)
        except (OSError, KeyError, ValueError) as exc:
            QtWidgets.QMessageBox.critical(self, dlg.windowTitle(), str(exc))
            return
        self._refresh()

    def _on_remove(self) -> None:
        items = self.table.selectedItems()
        if not items:
            return
        record_id = items[0].data(QtCore.Qt.UserRole)
        ans = QtWidgets.QMessageBox.question(
            self, tr("instr.remove_calibration", default="Eliminar calibración"),
            tr("instr.remove_confirm", default="¿Eliminar la calibración seleccionada "
               "y su copia del espectro?"))
        if ans != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        self.library.remove_calibration(self.instrument_name(), record_id)
        self._refresh()
