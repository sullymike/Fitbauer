"""Exportar / Importar configuración (botones de Preferencias).

La lógica vive en :mod:`core.config_bundle`; aquí solo se elige qué partes
van, se enseña qué trae un paquete y se aplica lo marcado. Equipos y
compuestos pasan por sus importaciones de siempre (que enseñan los choques).
"""
from __future__ import annotations

import datetime as dt
import json
import tempfile
from pathlib import Path

from PySide6 import QtWidgets

from core import config_bundle as cb
from gui import file_dialogs
from mossbauer_i18n import tr


def _part_label(part: str) -> str:
    return tr(f"config.part_{part}")


def _short(value) -> str:
    text = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
    return text if len(text) <= 60 else text[:57] + "…"


def export_config_interactive(win, parent=None) -> Path | None:
    """Elegir partes y fichero, y escribir el paquete."""
    parent = parent or win
    title = tr("config.export")
    counts = cb.available_parts(instrument_library=win._instrument_library(),
                                compound_library=win._compound_library())
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle(title)
    v = QtWidgets.QVBoxLayout(dlg)
    v.addWidget(QtWidgets.QLabel(tr("config.export_choose")))
    checks: dict[str, QtWidgets.QCheckBox] = {}
    for part in cb.PARTS:
        ck = QtWidgets.QCheckBox(f"{_part_label(part)} ({counts[part]})")
        ck.setChecked(counts[part] > 0)
        ck.setEnabled(counts[part] > 0)
        checks[part] = ck
        v.addWidget(ck)
    never = QtWidgets.QLabel(tr("config.never"))
    never.setWordWrap(True)
    never.setStyleSheet("color: gray;")
    v.addWidget(never)
    bb = QtWidgets.QDialogButtonBox(
        QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    v.addWidget(bb)
    if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
        return None
    parts = [p for p, ck in checks.items() if ck.isChecked()]
    if not parts:
        return None
    default = f"fitbauer_config_{dt.date.today().isoformat()}.zip"
    path, _ = file_dialogs.get_save_file_name(
        parent, title, str(Path.home() / default), "ZIP (*.zip)", near_data=False)
    if not path:
        return None
    if not path.lower().endswith(".zip"):
        path += ".zip"
    try:
        dest = cb.export_config(path, parts, instrument_library=win._instrument_library(),
                                compound_library=win._compound_library())
    except Exception as exc:                            # noqa: BLE001
        QtWidgets.QMessageBox.critical(parent, title, f"{type(exc).__name__}: {exc}")
        return None
    win.statusBar().showMessage(tr("config.exported", path=str(dest)), 8000)
    return dest


class ImportConfigDialog(QtWidgets.QDialog):
    """Qué trae el paquete frente a lo de aquí, con una casilla por parte."""

    def __init__(self, parent, bundle: cb.ConfigBundle):
        super().__init__(parent)
        self.bundle = bundle
        self.setWindowTitle(tr("config.import"))
        self.resize(760, 520)
        v = QtWidgets.QVBoxLayout(self)
        made = str(bundle.manifest.get("exported", "?")).replace("T", " ")
        ver = bundle.manifest.get("app_version", "?")
        v.addWidget(QtWidgets.QLabel(tr("config.import_header", name=bundle.path.name,
                                        date=made, version=ver)))
        self.checks: dict[str, QtWidgets.QCheckBox] = {}
        self.diffs = cb.preference_differences(bundle.preferences or {})
        n_limits = cb.limits_differences(bundle.param_limits or {})
        for part in bundle.parts:
            if part == "preferences":
                detail = tr("config.import_prefs", n=len(self.diffs))
            elif part == "param_limits":
                detail = tr("config.import_limits", n=n_limits)
            else:
                detail = tr("config.import_merge")
            ck = QtWidgets.QCheckBox(f"{_part_label(part)} — {detail}")
            ck.setChecked(not (part == "preferences" and not self.diffs)
                          and not (part == "param_limits" and n_limits == 0))
            self.checks[part] = ck
            v.addWidget(ck)
            if part == "preferences" and self.diffs:
                table = QtWidgets.QTableWidget(len(self.diffs), 3)
                table.setObjectName("prefs_diff_table")
                table.setHorizontalHeaderLabels([tr("config.col_key"), tr("config.col_mine"),
                                                 tr("config.col_theirs")])
                for i, (key, mine, theirs) in enumerate(self.diffs):
                    for j, text in enumerate((key, _short(mine) if mine is not None else "—",
                                              _short(theirs))):
                        table.setItem(i, j, QtWidgets.QTableWidgetItem(text))
                table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
                table.verticalHeader().setVisible(False)
                table.horizontalHeader().setStretchLastSection(True)
                table.resizeColumnsToContents()
                v.addWidget(table, 1)
        for part, err in bundle.errors.items():
            v.addWidget(QtWidgets.QLabel(f"{_part_label(part)}: {err}"))
        if not bundle.parts:
            v.addWidget(QtWidgets.QLabel(tr("config.import_empty")))
        note = QtWidgets.QLabel(tr("config.import_note"))
        note.setWordWrap(True)
        note.setStyleSheet("color: gray;")
        v.addWidget(note)
        bb = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.button(QtWidgets.QDialogButtonBox.Ok).setText(tr("config.import_do"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def chosen(self) -> list[str]:
        return [p for p, ck in self.checks.items() if ck.isChecked()]


def import_config_interactive(win, parent=None, path: str | Path | None = None) -> list[str]:
    """Leer un paquete, enseñar qué trae y aplicar las partes marcadas.

    Devuelve las partes aplicadas.
    """
    from gui.compound_library_ui import import_compounds_interactive
    from gui.instrument_manager import import_instruments_interactive
    parent = parent or win
    title = tr("config.import")
    if path is None:
        path, _ = file_dialogs.get_open_file_name(
            parent, title, str(Path.home()), "ZIP (*.zip);;All (*.*)")
        if not path:
            return []
    try:
        bundle = cb.read_config_bundle(path)
    except Exception as exc:                            # noqa: BLE001
        QtWidgets.QMessageBox.critical(parent, title, tr(
            "config.import_bad", error=f"{type(exc).__name__}: {exc}"))
        return []
    dlg = ImportConfigDialog(parent, bundle)
    if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
        return []
    done: list[str] = []
    chosen = dlg.chosen()
    if "preferences" in chosen and bundle.preferences:
        lang_before = win._ui_preferences_state().ui_language
        cb.apply_preferences(bundle.preferences)
        win._reload_imported_preferences()
        done.append("preferences")
        if bundle.preferences.get("ui_language") not in (None, lang_before):
            QtWidgets.QMessageBox.information(
                parent, tr("language.restart_title"), tr("language.restart_message"))
    if "param_limits" in chosen and bundle.param_limits:
        cb.apply_param_limits(bundle.param_limits)
        win.apply_param_limits()
        done.append("param_limits")
    with tempfile.TemporaryDirectory() as tmp:
        if "instruments" in chosen and bundle.instruments_zip:
            p = Path(tmp) / "instruments.zip"
            p.write_bytes(bundle.instruments_zip)
            if import_instruments_interactive(parent, win._instrument_library(), p):
                done.append("instruments")
        if "compounds" in chosen and bundle.compounds_json:
            p = Path(tmp) / "compounds.json"
            p.write_bytes(bundle.compounds_json)
            if import_compounds_interactive(parent, win._compound_library(), p):
                done.append("compounds")
    if done:
        win.statusBar().showMessage(tr("config.imported", parts=", ".join(
            _part_label(p) for p in done)), 8000)
    return done
