"""Exportar todo… y Exportar como la última vez.

Un solo diálogo para sacar a la vez varios ficheros de un análisis (sesión,
datos y ajuste, informes, figura…) con el mismo nombre base y una terminación
fija por tipo. Lo usan la ventana principal y la de serie, cada una con su
lista de :class:`ExportItem` (``context`` distingue lo que se recuerda).

Sin cajas negras: antes de escribir se ve el nombre exacto de cada fichero y
cuáles ya existen; *como la última vez* pide confirmación con esa misma lista.
Lo marcado y la carpeta se recuerdan en ``settings.json`` (``export_all``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6 import QtCore, QtWidgets

from core import data_io
from gui import file_dialogs
from mossbauer_i18n import tr

_SETTINGS_KEY = "export_all"

#: Terminación de cada tipo de fichero, siempre en inglés (igual en todos los
#: idiomas, para buscarlos o indicarlos a otra persona sin confusión). Fuente
#: única para Exportar todo… y para el nombre que proponen los menús sueltos.
TAILS = {
    "session": "_session.json",
    "fit": "_fit.dat",
    "figure": ".png",
    "short_md": "_short_report.md",
    "short_pdf": "_short_report.pdf",
    "report_md": "_report.md",
    "report_pdf": "_report.pdf",
    "distribution": "_distribution.dat",
    "map2d": "_map2D.png",
    "series": "_series.json",
    "table": "_results.tsv",
    "series_report": "_report.pdf",
    "spectra_fig": "_spectra.png",
    "evolution_fig": "_evolution.png",
    "evolution_data": "_evolution.tsv",
}


def default_name(stem: str | None, key: str) -> str:
    """Nombre propuesto para un fichero de tipo ``key`` del análisis ``stem``."""
    return f"{stem or 'fitbauer'}{TAILS[key]}"


@dataclass
class ExportItem:
    """Un fichero que se puede exportar."""
    key: str                          # estable: es lo que se recuerda
    label: str
    tail: str                         # terminación: "_fit.dat", ".png"…
    write: Callable[[Path], None]     # escribe en la ruta dada; lanza si falla
    available: bool = True
    reason: str = ""                  # por qué no está disponible
    default: bool = False             # marcado la primera vez

    def file_name(self, base: str) -> str:
        return f"{base}{self.tail}"


def _remembered(context: str) -> dict:
    data = data_io.load_settings().get(_SETTINGS_KEY)
    entry = data.get(context) if isinstance(data, dict) else None
    return entry if isinstance(entry, dict) else {}


def _remember(context: str, folder: Path, keys: list[str]) -> None:
    data = data_io.load_settings().get(_SETTINGS_KEY)
    data = dict(data) if isinstance(data, dict) else {}
    data[context] = {"folder": str(folder), "keys": list(keys)}
    try:
        data_io.update_settings(**{_SETTINGS_KEY: data})
    except Exception:
        pass


def safe_base(text: str) -> str:
    """Nombre base sin separadores de carpeta ni espacios en los extremos."""
    return text.strip().replace("/", "_").replace("\\", "_")


def write_items(items: list[ExportItem], folder: Path, base: str
                ) -> tuple[list[Path], list[tuple[Path, str]]]:
    """Escribe cada elemento; un fallo no detiene a los demás."""
    written: list[Path] = []
    failed: list[tuple[Path, str]] = []
    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
    try:
        for it in items:
            path = Path(folder) / it.file_name(base)
            try:
                it.write(path)
                written.append(path)
            except Exception as exc:                       # noqa: BLE001
                failed.append((path, f"{type(exc).__name__}: {exc}"))
    finally:
        QtWidgets.QApplication.restoreOverrideCursor()
    return written, failed


def _report(parent, title: str, written: list[Path], failed: list[tuple[Path, str]],
            status: Callable[[str], None] | None) -> None:
    msg = tr("export_all.done", n=len(written),
             names=", ".join(p.name for p in written),
             default="Exportados {n}: {names}")
    if status is not None:
        status(msg)
    if failed:
        QtWidgets.QMessageBox.warning(
            parent, title,
            tr("export_all.failed", default="No se pudieron escribir:") + "\n\n"
            + "\n".join(f"{p.name}: {err}" for p, err in failed)
            + ("\n\n" + msg if written else ""))


class ExportAllDialog(QtWidgets.QDialog):
    """Carpeta, nombre base y qué exportar, con el nombre de cada fichero."""

    def __init__(self, parent, items: list[ExportItem], *, folder: Path,
                 base: str, checked: set[str] | None):
        super().__init__(parent)
        self.setWindowTitle(tr("export_all.title", default="Exportar todo"))
        self.items = items
        self.folder = Path(folder)
        v = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        row = QtWidgets.QHBoxLayout()
        self.folder_label = QtWidgets.QLabel(str(self.folder))
        self.folder_label.setTextInteractionFlags(
            QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        btn = QtWidgets.QPushButton(tr("export_all.change_folder", default="Cambiar…"))
        btn.clicked.connect(self._pick_folder)
        row.addWidget(self.folder_label, 1)
        row.addWidget(btn)
        form.addRow(tr("export_all.folder", default="Carpeta"), row)
        self.base_edit = QtWidgets.QLineEdit(base)
        self.base_edit.textChanged.connect(self._refresh)
        form.addRow(tr("export_all.base", default="Nombre base"), self.base_edit)
        v.addLayout(form)

        self.table = QtWidgets.QTreeWidget()
        self.table.setRootIsDecorated(False)
        self.table.setHeaderLabels([tr("export_all.col_what", default="Exportar"),
                                    tr("export_all.col_file", default="Fichero")])
        for it in items:
            w = QtWidgets.QTreeWidgetItem([it.label, ""])
            w.setData(0, QtCore.Qt.ItemDataRole.UserRole, it.key)
            on = it.available and (it.key in checked if checked is not None else it.default)
            w.setCheckState(0, QtCore.Qt.CheckState.Checked if on
                            else QtCore.Qt.CheckState.Unchecked)
            if not it.available:
                w.setDisabled(True)
                w.setToolTip(0, it.reason)
                w.setToolTip(1, it.reason)
            self.table.addTopLevelItem(w)
        self.table.itemChanged.connect(lambda *_: self._refresh())
        v.addWidget(self.table, 1)

        self.warning = QtWidgets.QLabel()
        self.warning.setWordWrap(True)
        v.addWidget(self.warning)
        self.buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        self.buttons.button(QtWidgets.QDialogButtonBox.Ok).setText(
            tr("export_all.export", default="Exportar"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        v.addWidget(self.buttons)
        self.resize(640, 380)
        self._refresh()

    def _pick_folder(self) -> None:
        folder = file_dialogs.get_existing_directory(
            self, tr("export_all.folder", default="Carpeta"), str(self.folder), exact=True)
        if folder:
            self.folder = Path(folder)
            self.folder_label.setText(folder)
            self._refresh()

    def base(self) -> str:
        return safe_base(self.base_edit.text())

    def selected(self) -> list[ExportItem]:
        out = []
        for i, it in enumerate(self.items):
            w = self.table.topLevelItem(i)
            if it.available and w.checkState(0) == QtCore.Qt.CheckState.Checked:
                out.append(it)
        return out

    def _refresh(self) -> None:
        base = self.base()
        exists = []
        self.table.blockSignals(True)
        for i, it in enumerate(self.items):
            w = self.table.topLevelItem(i)
            if not it.available:
                w.setText(1, it.reason)
                continue
            name = it.file_name(base) if base else ""
            w.setText(1, name)
            on = w.checkState(0) == QtCore.Qt.CheckState.Checked
            if on and base and (self.folder / name).exists():
                exists.append(name)
        self.table.blockSignals(False)
        self.table.resizeColumnToContents(0)
        self.warning.setText(
            "⚠ " + tr("export_all.overwrite", names=", ".join(exists),
                      default="Ya existen y se sobrescribirán: {names}") if exists else "")
        self.buttons.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(
            bool(base) and bool(self.selected()))


def export_all(parent, context: str, items: list[ExportItem], default_base: str,
               status: Callable[[str], None] | None = None) -> list[Path]:
    """Archivo › Exportar todo…: elige carpeta, nombre y qué; lo recuerda."""
    last = _remembered(context)
    # Junto a los datos (o donde se exportaron la última vez), no en la
    # carpeta de la última exportación de otros datos.
    folder = file_dialogs.save_dir(parent) or Path.home()
    keys = last.get("keys")
    dlg = ExportAllDialog(parent, items, folder=folder, base=default_base,
                          checked=set(keys) if isinstance(keys, list) else None)
    if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
        return []
    chosen = dlg.selected()
    # Se recuerdan también las marcas de lo que ahora no estaba disponible.
    prev = set(keys) if isinstance(keys, list) else set()
    unavailable = {it.key for it in items if not it.available}
    remembered = [it.key for it in chosen] + sorted(prev & unavailable)
    _remember(context, dlg.folder, remembered)
    file_dialogs.remember_save(parent, dlg.folder)
    written, failed = write_items(chosen, dlg.folder, dlg.base())
    _report(parent, dlg.windowTitle(), written, failed, status)
    return written


def export_like_last(parent, context: str, items: list[ExportItem], default_base: str,
                     status: Callable[[str], None] | None = None) -> list[Path]:
    """Exportar como la última vez: misma carpeta y mismos ficheros, con el
    nombre del análisis actual, tras confirmar la lista."""
    title = tr("export_all.last_title", default="Exportar como la última vez")
    last = _remembered(context)
    # Los mismos ficheros que la última vez, junto a los datos actuales (o
    # donde se exportaron ellos), no en la carpeta de otros datos.
    folder = file_dialogs.save_dir(parent) or Path(last.get("folder") or "")
    keys = last.get("keys") if isinstance(last.get("keys"), list) else []
    if not keys or not str(folder) or not folder.is_dir():
        QtWidgets.QMessageBox.information(
            parent, title, tr("export_all.no_last",
                              default="Todavía no hay una exportación anterior (o su "
                                      "carpeta ya no existe): se abre Exportar todo…"))
        return export_all(parent, context, items, default_base, status)
    base = safe_base(default_base)
    chosen = [it for it in items if it.key in keys and it.available]
    skipped = [it for it in items if it.key in keys and not it.available]
    if not chosen:
        QtWidgets.QMessageBox.information(
            parent, title, tr("export_all.nothing_available",
                              default="Nada de lo exportado la última vez está "
                                      "disponible ahora."))
        return []
    lines = []
    for it in chosen:
        name = it.file_name(base)
        mark = (" — " + tr("export_all.will_overwrite", default="se sobrescribe")
                if (folder / name).exists() else "")
        lines.append(f"• {name}{mark}")
    text = tr("export_all.confirm", folder=str(folder),
              default="Se escribirán en {folder}:") + "\n\n" + "\n".join(lines)
    if skipped:
        text += "\n\n" + tr("export_all.skipped", default="No disponibles ahora (se omiten):") \
            + " " + ", ".join(it.label for it in skipped)
    ans = QtWidgets.QMessageBox.question(
        parent, title, text,
        QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
        QtWidgets.QMessageBox.StandardButton.Yes)
    if ans != QtWidgets.QMessageBox.StandardButton.Yes:
        return []
    file_dialogs.remember_save(parent, folder)
    written, failed = write_items(chosen, folder, base)
    _report(parent, title, written, failed, status)
    return written
