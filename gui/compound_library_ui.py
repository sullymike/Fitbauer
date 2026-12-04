"""Biblioteca de compuestos propia: ventanas y acciones de la ventana principal.

El almacenamiento y la comparación viven en :mod:`core.compound_library` y
:mod:`core.phase_id`; aquí solo se leen los paneles, se enseñan las entradas
y se cargan en una componente.

- Cada componente tiene un botón de biblioteca: *Guardar en la biblioteca…*
  (sus parámetros, el tipo y las condiciones de medida) y *Cargar de la
  biblioteca…* (tipo, parámetros y color del compuesto).
- *Modelo › Biblioteca de compuestos…*: ver, renombrar, colorear, borrar,
  exportar e importar.
- La identificación de fases busca también en la biblioteca propia.
"""
from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from gui import file_dialogs

from mossbauer_i18n import tr
from core.compound_library import (
    MEDIA, Compound, CompoundEntry, CompoundLibrary, export_compounds, read_compounds_file,
)


def medium_label(code: str) -> str:
    if not code:
        return tr("compound.medium_none", default="—")
    return tr(f"compound.medium_{code}", default=code)


def _fmt(v: float | None, nd: int = 3) -> str:
    return "—" if v is None else f"{v:.{nd}f}"


def entry_summary(entry: CompoundEntry) -> str:
    """«δ 0.452 · ΔEQ 1.010 · B —» con lo que tenga el tipo."""
    p = entry.params
    parts = [f"δ {_fmt(p.get('delta'))}"]
    if entry.kind != "Singlete" and "quad" in p:
        parts.append(f"ΔEQ {_fmt(p.get('quad'))}")
    if entry.kind == "Sextete" and "bhf" in p:
        parts.append(f"B {_fmt(p.get('bhf'), 1)} T")
    if "gamma1" in p:
        parts.append(f"Γ {_fmt(p.get('gamma1'))}")
    return " · ".join(parts)


def _swatch(color: str | None) -> QtGui.QIcon:
    pix = QtGui.QPixmap(12, 12)
    pix.fill(QtGui.QColor(color) if color else QtCore.Qt.transparent)
    return QtGui.QIcon(pix)


class CompoundTree(QtWidgets.QTreeWidget):
    """Compuestos (con su color) y, dentro, sus entradas por condición."""

    COLUMNS = ("name", "kind", "params", "conditions", "delta_ref", "reference")

    def __init__(self, parent=None, kind_filter: str | None = None):
        super().__init__(parent)
        self.kind_filter = kind_filter
        self.setHeaderLabels([
            tr("compound.col_name", default="Compuesto"),
            tr("compound.col_kind", default="Tipo"),
            tr("compound.col_params", default="Parámetros (mm/s, T)"),
            tr("compound.col_conditions", default="Condiciones"),
            tr("compound.col_delta_ref", default="δ respecto a"),
            tr("compound.col_reference", default="Referencia / notas")])
        self.setRootIsDecorated(True)
        self.setAlternatingRowColors(True)

    def fill(self, compounds: list[Compound]) -> None:
        self.clear()
        for comp in compounds:
            entries = [e for e in comp.entries
                       if self.kind_filter is None or e.kind == self.kind_filter]
            top = QtWidgets.QTreeWidgetItem([comp.name, "", "", "", "",
                                             comp.notes])
            top.setIcon(0, _swatch(comp.color))
            top.setData(0, QtCore.Qt.UserRole, (comp.id, None))
            for e in entries:
                ref = (tr("compound.ref_alpha", default="α-Fe")
                       if e.delta_reference == "alpha_fe"
                       else tr("compound.ref_source", default="fuente"))
                child = QtWidgets.QTreeWidgetItem([
                    e.created, tr(f"kind.{e.kind}", default=e.kind), entry_summary(e),
                    e.conditions_text(medium_label), ref,
                    "; ".join(t for t in (e.reference, e.notes) if t)])
                child.setData(0, QtCore.Qt.UserRole, (comp.id, e.id))
                top.addChild(child)
            if entries or self.kind_filter is None:
                self.addTopLevelItem(top)
                top.setExpanded(True)
        for i in range(self.columnCount()):
            self.resizeColumnToContents(i)

    def selected_ids(self) -> tuple[str | None, str | None]:
        items = self.selectedItems()
        if not items:
            return None, None
        return items[0].data(0, QtCore.Qt.UserRole)


#: Tipos y parámetros que se pueden escribir a mano (los de la bibliografía).
MANUAL_KINDS = ("Singlete", "Doblete", "Sextete")
MANUAL_PARAMS = (("delta", "δ (mm/s)", -5.0, 5.0, 0.30),
                 ("quad", "ΔEQ / 2ε (mm/s)", -10.0, 10.0, 0.0),
                 ("bhf", "B (T)", 0.0, 80.0, 33.0),
                 ("gamma1", "Γ (mm/s)", 0.05, 5.0, 0.30))


class AddToLibraryDialog(QtWidgets.QDialog):
    """Guardar una componente como entrada de un compuesto.

    Con ``manual=True`` (gestor → «Añadir a mano…») el tipo, δ, ΔEQ, B, Γ y
    la referencia de δ se escriben en el diálogo (valores de la bibliografía).
    """

    def __init__(self, parent, library: CompoundLibrary, kind: str, params: dict,
                 *, delta_reference: str, color: str | None = None,
                 calibration: str = "", manual: bool = False):
        super().__init__(parent)
        self.manual = manual
        self.setWindowTitle(tr("compound.manual_title", default="Añadir a mano")
                            if manual else
                            tr("compound.add_title", default="Guardar en la biblioteca"))
        self.library = library
        form = QtWidgets.QFormLayout(self)
        self.name_combo = QtWidgets.QComboBox()
        self.name_combo.setEditable(True)
        self.name_combo.addItems([c.name for c in library.list()])
        self.name_combo.setCurrentText("")
        self.name_combo.lineEdit().setPlaceholderText(
            tr("compound.name_ph", default="nombre del compuesto (nuevo o existente)"))
        form.addRow(tr("compound.col_name", default="Compuesto"), self.name_combo)
        if manual:
            self.kind_combo = QtWidgets.QComboBox()
            for k in MANUAL_KINDS:
                self.kind_combo.addItem(tr(f"kind.{k}", default=k), k)
            self.kind_combo.setCurrentIndex(max(0, self.kind_combo.findData(kind)))
            form.addRow(tr("compound.col_kind", default="Tipo"), self.kind_combo)
            self.param_spins: dict[str, QtWidgets.QDoubleSpinBox] = {}
            for name, label, lo, hi, default in MANUAL_PARAMS:
                sp = QtWidgets.QDoubleSpinBox()
                sp.setRange(lo, hi)
                sp.setDecimals(1 if name == "bhf" else 3)
                sp.setSingleStep(0.1 if name == "bhf" else 0.01)
                sp.setValue(float(params.get(name, default)))
                self.param_spins[name] = sp
                form.addRow(label, sp)
            self.ref_combo = QtWidgets.QComboBox()
            self.ref_combo.addItem(tr("compound.ref_alpha", default="α-Fe"), "alpha_fe")
            self.ref_combo.addItem(tr("compound.ref_source", default="fuente"), "source")
            form.addRow(tr("compound.col_delta_ref", default="δ respecto a"), self.ref_combo)
            self.kind_combo.currentIndexChanged.connect(self._sync_manual)
            self._sync_manual()
        else:
            summary = entry_summary(CompoundEntry(kind=kind, params=params))
            form.addRow(tr("compound.col_kind", default="Tipo"),
                        QtWidgets.QLabel(f"{tr(f'kind.{kind}', default=kind)}: {summary}"))
        self.color = color
        self.color_btn = QtWidgets.QPushButton()
        self.color_btn.clicked.connect(self._pick_color)
        self._paint_color()
        form.addRow(tr("compound.color", default="Color del compuesto"), self.color_btn)
        self.temp_edit = self._number_edit(tr("compound.temp_ph", default="p. ej. 80"))
        form.addRow(tr("compound.temperature", default="Temperatura (K)"), self.temp_edit)
        self.field_edit = self._number_edit(tr("compound.field_ph", default="p. ej. 0.05"))
        form.addRow(tr("compound.field", default="Campo aplicado (T)"), self.field_edit)
        self.medium_combo = QtWidgets.QComboBox()
        for code in MEDIA:
            self.medium_combo.addItem(medium_label(code), code)
        form.addRow(tr("compound.medium", default="Medio"), self.medium_combo)
        self.solvent_edit = QtWidgets.QLineEdit()
        self.solvent_edit.setPlaceholderText(tr("compound.solvent_ph", default="p. ej. THF"))
        form.addRow(tr("compound.solvent", default="Disolvente"), self.solvent_edit)
        self.reference_edit = QtWidgets.QLineEdit()
        form.addRow(tr("compound.reference", default="Referencia"), self.reference_edit)
        self.notes_edit = QtWidgets.QLineEdit()
        form.addRow(tr("instr.notes", default="Notas"), self.notes_edit)
        if manual:
            note = tr("compound.manual_note",
                      default="Para valores de la bibliografía: δ suele darse respecto al "
                              "α-Fe a temperatura ambiente. Γ es la anchura (FWHM) de las "
                              "líneas; en un sextete, ΔEQ es el desplazamiento cuadrupolar.")
        elif delta_reference == "alpha_fe":
            note = tr("compound.delta_alpha_note", calibration=calibration or "—",
                      default="δ se guarda respecto al α-Fe (calibración: {calibration}): "
                              "vale también con otros equipos.")
        else:
            note = tr("compound.delta_source_note",
                      default="⚠ La calibración activa no trae el δ del α-Fe: δ se guarda "
                              "respecto a la fuente y solo es comparable con espectros "
                              "medidos con la misma fuente.")
        lab = QtWidgets.QLabel(note)
        lab.setWordWrap(True)
        form.addRow(lab)
        self.bb = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        self.bb.accepted.connect(self.accept)
        self.bb.rejected.connect(self.reject)
        form.addRow(self.bb)
        self.name_combo.currentTextChanged.connect(self._on_name)
        self._on_name(self.name_combo.currentText())

    def _sync_manual(self) -> None:
        kind = self.kind_combo.currentData()
        self.param_spins["quad"].setEnabled(kind != "Singlete")
        self.param_spins["bhf"].setEnabled(kind == "Sextete")

    def manual_entry(self) -> CompoundEntry:
        """La entrada escrita a mano (solo los parámetros de su tipo)."""
        kind = self.kind_combo.currentData()
        params = {n: float(sp.value()) for n, sp in self.param_spins.items() if sp.isEnabled()}
        return CompoundEntry(kind=kind, params=params,
                             delta_reference=self.ref_combo.currentData())

    @staticmethod
    def _number_edit(placeholder: str) -> QtWidgets.QLineEdit:
        ed = QtWidgets.QLineEdit()
        ed.setPlaceholderText(placeholder)
        ed.setValidator(QtGui.QDoubleValidator())
        return ed

    @staticmethod
    def _number(ed: QtWidgets.QLineEdit) -> float | None:
        text = ed.text().strip().replace(",", ".")
        try:
            return float(text) if text else None
        except ValueError:
            return None

    def _on_name(self, text: str) -> None:
        self.bb.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(bool(text.strip()))
        comp = self.library.find(text) if text.strip() else None
        if comp is not None and comp.color:
            self.color = comp.color
            self._paint_color()

    def _paint_color(self) -> None:
        self.color_btn.setIcon(_swatch(self.color))
        self.color_btn.setText(self.color or tr("compound.color_none", default="(ninguno)"))

    def _pick_color(self) -> None:
        col = QtWidgets.QColorDialog.getColor(QtGui.QColor(self.color or "#888888"), self)
        if col.isValid():
            self.color = col.name()
            self._paint_color()

    def values(self) -> dict:
        return {"name": self.name_combo.currentText().strip(), "color": self.color,
                "temperature_k": self._number(self.temp_edit),
                "field_t": self._number(self.field_edit),
                "medium": self.medium_combo.currentData() or "",
                "solvent": self.solvent_edit.text().strip(),
                "reference": self.reference_edit.text().strip(),
                "notes": self.notes_edit.text().strip()}


class PickFromLibraryDialog(QtWidgets.QDialog):
    """Elegir una entrada de la biblioteca para cargarla en una componente."""

    def __init__(self, parent, library: CompoundLibrary):
        super().__init__(parent)
        self.setWindowTitle(tr("compound.pick_title", default="Cargar de la biblioteca"))
        self.resize(860, 420)
        self.library = library
        v = QtWidgets.QVBoxLayout(self)
        self.tree = CompoundTree(self)
        self.tree.fill(library.list())
        v.addWidget(self.tree, stretch=1)
        self.fix_check = QtWidgets.QCheckBox(tr(
            "compound.fix_loaded", default="Fijar los parámetros cargados (p. ej. para "
                                           "ajustar solo su área)"))
        v.addWidget(self.fix_check)
        self.bb = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        self.bb.accepted.connect(self.accept)
        self.bb.rejected.connect(self.reject)
        v.addWidget(self.bb)
        self.tree.itemSelectionChanged.connect(self._refresh)
        self.tree.itemDoubleClicked.connect(
            lambda *_: self.accept() if self.selection()[1] else None)
        self._refresh()

    def _refresh(self) -> None:
        self.bb.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(
            self.selection()[1] is not None)

    def selection(self) -> tuple[Compound | None, CompoundEntry | None]:
        cid, eid = self.tree.selected_ids()
        comp = self.library.get(cid) if cid else None
        entry = next((e for e in comp.entries if e.id == eid), None) if comp and eid else None
        return comp, entry


def import_compounds_interactive(parent, library: CompoundLibrary,
                                 path: str | Path | None = None) -> bool:
    """Leer una biblioteca exportada, enseñar qué trae y fusionarla (sin borrar)."""
    title = tr("compound.import", default="Importar compuestos…")
    if path is None:
        path, _ = file_dialogs.get_open_file_name(
            parent, title, str(Path.home()), "JSON (*.json);;All (*.*)")
        if not path:
            return False
    try:
        incoming = read_compounds_file(path)
    except Exception as exc:                            # noqa: BLE001
        QtWidgets.QMessageBox.critical(parent, title, tr(
            "compound.import_bad", error=f"{type(exc).__name__}: {exc}",
            default="No es una biblioteca de compuestos de Fitbauer: {error}"))
        return False
    local = {c.name.strip().casefold(): c for c in library.list()}
    lines = []
    for inc in incoming:
        have = local.get(inc.name.strip().casefold())
        if have is None:
            lines.append(tr("compound.import_new", name=inc.name, n=len(inc.entries),
                            default="«{name}»: nuevo, {n} entradas"))
        else:
            new = sum(not any(e.same_measurement(h) for h in have.entries)
                      for e in inc.entries)
            lines.append(tr("compound.import_existing", name=inc.name, n=new,
                            dup=len(inc.entries) - new,
                            default="«{name}»: ya existe; {n} entradas nuevas, {dup} ya estaban"))
    msg = (Path(path).name + "\n\n" + "\n".join(lines) + "\n\n"
           + tr("compound.import_note", default="Solo se añaden compuestos y entradas: "
                                                "nada de lo que ya hay se borra ni cambia."))
    ans = QtWidgets.QMessageBox.question(parent, title, msg)
    if ans != QtWidgets.QMessageBox.StandardButton.Yes:
        return False
    rep = library.merge(incoming)
    added = sum(rep.entries_added.values())
    QtWidgets.QMessageBox.information(parent, title, tr(
        "compound.import_done", created=len(rep.created), n=added,
        default="{created} compuestos nuevos, {n} entradas añadidas."))
    return True


class CompoundLibraryDialog(QtWidgets.QDialog):
    """Modelo › Biblioteca de compuestos…: verla, ordenarla y compartirla."""

    def __init__(self, parent, library: CompoundLibrary):
        super().__init__(parent)
        from gui.instrument_manager import folder_button
        self.library = library
        self.setWindowTitle(tr("compound.title", default="Biblioteca de compuestos"))
        self.resize(940, 480)
        v = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel(tr(
            "compound.intro", default="Tus compuestos, con una entrada por condición de "
            "medida. Se guardan desde el botón de biblioteca de cada componente y la "
            "identificación de fases los busca junto con la base de referencia."))
        intro.setWordWrap(True)
        v.addWidget(intro)
        self.tree = CompoundTree(self)
        v.addWidget(self.tree, stretch=1)
        row = QtWidgets.QHBoxLayout()
        self.btn_manual = QtWidgets.QPushButton(tr("compound.manual", default="Añadir a mano…"))
        self.btn_manual.setToolTip(tr("compound.manual_tip",
                                      default="Escribir una entrada (p. ej. de la bibliografía) "
                                              "sin pasar por una componente."))
        self.btn_rename = QtWidgets.QPushButton(tr("compound.rename", default="Renombrar…"))
        self.btn_color = QtWidgets.QPushButton(tr("compound.color_btn", default="Color…"))
        self.btn_delete = QtWidgets.QPushButton(tr("compound.delete", default="Eliminar"))
        self.btn_export = QtWidgets.QPushButton(tr("compound.export", default="Exportar…"))
        self.btn_import = QtWidgets.QPushButton(tr("compound.import", default="Importar compuestos…"))
        for b in (self.btn_manual, self.btn_rename, self.btn_color, self.btn_delete):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(self.btn_export)
        row.addWidget(self.btn_import)
        row.addWidget(folder_button(self, library.root))
        close = QtWidgets.QPushButton(tr("button.close", default="Cerrar"))
        close.clicked.connect(self.accept)
        row.addWidget(close)
        v.addLayout(row)
        self.btn_manual.clicked.connect(self._on_manual)
        self.btn_rename.clicked.connect(self._on_rename)
        self.btn_color.clicked.connect(self._on_color)
        self.btn_delete.clicked.connect(self._on_delete)
        self.btn_export.clicked.connect(self._on_export)
        self.btn_import.clicked.connect(self._on_import)
        self.tree.itemSelectionChanged.connect(self._refresh_buttons)
        self._reload()

    def _reload(self) -> None:
        self.tree.fill(self.library.list())
        self._refresh_buttons()

    def _refresh_buttons(self) -> None:
        cid, _eid = self.tree.selected_ids()
        for b in (self.btn_rename, self.btn_color, self.btn_delete):
            b.setEnabled(cid is not None)
        self.btn_export.setEnabled(bool(self.library.list()))

    def _compound(self) -> Compound | None:
        cid, _ = self.tree.selected_ids()
        return self.library.get(cid) if cid else None

    def _on_manual(self) -> None:
        comp = self._compound()
        dlg = AddToLibraryDialog(self, self.library, "Doblete", {}, delta_reference="alpha_fe",
                                 color=comp.color if comp else None, manual=True)
        if comp is not None:
            dlg.name_combo.setCurrentText(comp.name)
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        vals = dlg.values()
        entry = dlg.manual_entry()
        for key in ("temperature_k", "field_t", "medium", "solvent", "reference", "notes"):
            setattr(entry, key, vals[key])
        try:
            self.library.add_entry(vals["name"], entry, color=vals["color"])
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.critical(self, dlg.windowTitle(), str(exc))
            return
        self._reload()

    def _on_rename(self) -> None:
        comp = self._compound()
        if comp is None:
            return
        name, ok = QtWidgets.QInputDialog.getText(
            self, tr("compound.rename", default="Renombrar…"),
            tr("compound.col_name", default="Compuesto"), text=comp.name)
        name = name.strip()
        if not ok or not name or name == comp.name:
            return
        other = self.library.find(name)
        if other is not None and other.id != comp.id:
            QtWidgets.QMessageBox.warning(self, tr("compound.rename", default="Renombrar…"),
                                          tr("compound.name_exists", name=name,
                                             default="Ya hay un compuesto «{name}»."))
            return
        comp.name = name
        self.library.update_compound(comp)
        self._reload()

    def _on_color(self) -> None:
        comp = self._compound()
        if comp is None:
            return
        col = QtWidgets.QColorDialog.getColor(QtGui.QColor(comp.color or "#888888"), self)
        if col.isValid():
            comp.color = col.name()
            self.library.update_compound(comp)
            self._reload()

    def _on_delete(self) -> None:
        cid, eid = self.tree.selected_ids()
        comp = self.library.get(cid) if cid else None
        if comp is None:
            return
        if eid:
            text = tr("compound.delete_entry_confirm", name=comp.name,
                      default="¿Eliminar esta entrada de «{name}»?")
        else:
            text = tr("compound.delete_confirm", name=comp.name, n=len(comp.entries),
                      default="¿Eliminar «{name}» y sus {n} entradas?")
        if QtWidgets.QMessageBox.question(self, tr("compound.delete", default="Eliminar"),
                                          text) != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        if eid:
            self.library.remove_entry(cid, eid)
        else:
            self.library.remove_compound(cid)
        self._reload()

    def _on_export(self) -> None:
        comp = self._compound()
        compounds = [comp] if comp is not None else self.library.list()
        if comp is not None and len(self.library.list()) > 1:
            ans = QtWidgets.QMessageBox.question(
                self, tr("compound.export", default="Exportar…"),
                tr("compound.export_which", name=comp.name,
                   default="¿Exportar solo «{name}»? (No = toda la biblioteca)"))
            if ans != QtWidgets.QMessageBox.StandardButton.Yes:
                compounds = self.library.list()
        path, _ = file_dialogs.get_save_file_name(
            self, tr("compound.export", default="Exportar…"),
            str(Path.home() / "fitbauer_compuestos.json"), "JSON (*.json)")
        if not path:
            return
        export_compounds(compounds, path)
        QtWidgets.QMessageBox.information(
            self, tr("compound.export", default="Exportar…"),
            tr("compound.export_done", n=len(compounds), path=path,
               default="{n} compuesto(s) exportado(s) a {path}"))

    def _on_import(self) -> None:
        if import_compounds_interactive(self, self.library):
            self._reload()


class CompoundLibraryMixin:
    """Acciones de la ventana principal sobre la biblioteca de compuestos."""

    def _compound_library(self) -> CompoundLibrary:
        """Biblioteca de compuestos (una por ventana; los tests la sustituyen)."""
        lib = getattr(self, "_compounds", None)
        if lib is None:
            lib = self._compounds = CompoundLibrary()
        return lib

    def on_compound_library(self) -> None:
        """Modelo › Biblioteca de compuestos…"""
        CompoundLibraryDialog(self, self._compound_library()).exec()

    def _on_component_library(self, cp, action: str) -> None:
        if action == "save":
            self.save_component_to_library(cp)
        elif action == "load":
            self.load_component_from_library(cp)

    def _component_entry(self, cp) -> tuple[CompoundEntry, str]:
        """La componente ``cp`` como entrada (δ respecto al α-Fe si la
        calibración trae su δ) y el texto de la calibración."""
        from gui.model_workflow import _fit_error
        state = cp.to_view_state()
        rel = cp.relevant_params()
        params = {k: float(v) for k, v in state.values.items() if k in rel}
        res = getattr(getattr(self, "runtime_results", None), "fit_result", None)
        errors = {}
        for k, v in params.items():
            err = _fit_error(res, f"s{cp.idx}_{k}", v)
            if err is not None:
                errors[k] = float(err)
        iso = self.calibration_iso_ref() if hasattr(self, "calibration_iso_ref") else None
        ref = "alpha_fe" if iso is not None else "source"
        if iso is not None and "delta" in params:
            params["delta"] -= float(iso)
        info = getattr(self, "calibration_info", None) or {}
        cal = " · ".join(str(x) for x in (info.get("instrument"),
                                         info.get("calibration_sample")) if x)
        return CompoundEntry(kind=state.kind, params=params, errors=errors,
                             delta_reference=ref, calibration=cal), cal

    def save_component_to_library(self, cp) -> CompoundEntry | None:
        entry, cal = self._component_entry(cp)
        lib = self._compound_library()
        dlg = AddToLibraryDialog(self, lib, entry.kind, entry.params,
                                 delta_reference=entry.delta_reference,
                                 color=getattr(cp, "color", None), calibration=cal)
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return None
        vals = dlg.values()
        for key in ("temperature_k", "field_t", "medium", "solvent", "reference", "notes"):
            setattr(entry, key, vals[key])
        try:
            lib.add_entry(vals["name"], entry, color=vals["color"])
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.critical(self, dlg.windowTitle(), str(exc))
            return None
        self.statusBar().showMessage(tr(
            "compound.saved", idx=cp.idx, name=vals["name"],
            default="Componente {idx} guardada en «{name}»."), 6000)
        return entry

    def load_component_from_library(self, cp) -> bool:
        lib = self._compound_library()
        if not lib.list():
            QtWidgets.QMessageBox.information(
                self, tr("compound.pick_title", default="Cargar de la biblioteca"),
                tr("compound.empty", default="La biblioteca de compuestos está vacía: guarda "
                                             "una componente con su botón de biblioteca."))
            return False
        dlg = PickFromLibraryDialog(self, lib)
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return False
        comp, entry = dlg.selection()
        if entry is None:
            return False
        self.apply_library_entry(cp, comp, entry, fix=dlg.fix_check.isChecked())
        return True

    def apply_library_entry(self, cp, comp: Compound, entry: CompoundEntry, *,
                            fix: bool = False) -> None:
        """Carga en ``cp`` el tipo, los parámetros y el color de una entrada.

        δ guardado respecto al α-Fe se pasa a la fuente con la calibración
        activa; si no la hay, se carga tal cual y se avisa.
        """
        iso = self.calibration_iso_ref() if hasattr(self, "calibration_iso_ref") else None
        self._building = True
        try:
            cp.enabled.setChecked(True)
            if cp.kind != entry.kind:
                cp.type_combo.setCurrentText(entry.kind)
            for name, value in entry.params.items():
                ctl = cp.params.get(name)
                if ctl is None:
                    continue
                if name == "delta" and entry.delta_reference == "alpha_fe" and iso is not None:
                    value = value + float(iso)
                ctl.set_value(float(value), widen=True)
                if fix:
                    ctl.set_fixed(True)
            if comp.color:
                cp.set_color(comp.color)
        finally:
            self._building = False
        self._simulate_enabled = True
        self._refresh_plot()
        msg = tr("compound.loaded", idx=cp.idx, name=comp.name,
                 conditions=entry.conditions_text(medium_label) or "—",
                 default="Componente {idx}: cargado «{name}» ({conditions}).")
        if entry.delta_reference == "alpha_fe" and iso is None:
            msg += " " + tr("compound.loaded_no_iso",
                            default="⚠ Sin δ del α-Fe en la calibración: δ se ha cargado "
                                    "respecto al α-Fe tal cual.")
        self.statusBar().showMessage(msg, 10000)
