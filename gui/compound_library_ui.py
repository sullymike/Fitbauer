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

from core.constants import active_isotope_name
from core.isotopes import DEFAULT_ISOTOPE, get_isotope
from core.params import component_default_value
from gui.isotope_ui import isotope_label, ref_tr
from mossbauer_i18n import tr
from core.compound_library import (  # noqa: I001
    CONFLICT_CHOICES, CompoundSite, read_library_origin,
    MEDIA, Compound, CompoundEntry, CompoundLibrary, export_compounds, read_compounds_file,
    export_compounds_csv, export_compounds_markdown,
)


def medium_label(code: str) -> str:
    if not code:
        return tr("compound.medium_none", default="—")
    return tr(f"compound.medium_{code}", default=code)


def _fmt(v: float | None, nd: int = 3) -> str:
    return "—" if v is None else f"{v:.{nd}f}"


def site_summary(kind: str, p: dict) -> str:
    """«δ 0.452 · ΔEQ 1.010 · B —» con lo que tenga el tipo."""
    parts = [f"δ {_fmt(p.get('delta'))}"]
    if kind != "Singlete" and "quad" in p:
        parts.append(f"ΔEQ {_fmt(p.get('quad'))}")
    if kind == "Sextete" and "bhf" in p:
        parts.append(f"B {_fmt(p.get('bhf'), 1)} T")
    if "gamma1" in p:
        parts.append(f"Γ {_fmt(p.get('gamma1'))}")
    return " · ".join(parts)


def site_name(site: CompoundSite, n: int) -> str:
    return site.label or tr("compound.site_n", n=n, default="sitio {n}")


def entry_summary(entry: CompoundEntry) -> str:
    """Resumen de los parámetros; con varios sitios, uno tras otro con su área."""
    sites = entry.sites()
    if len(sites) == 1:
        return site_summary(entry.kind, entry.params)
    out = []
    for n, site in enumerate(sites, start=1):
        area = f" ({site.area_pct:.0f} %)" if site.area_pct is not None else ""
        out.append(f"{site_name(site, n)}{area}: {site_summary(site.kind, site.params)}")
    return "  |  ".join(out)


def entry_kind_text(entry: CompoundEntry) -> str:
    if entry.n_sites == 1:
        return tr(f"kind.{entry.kind}", default=entry.kind)
    return tr("compound.n_sites", n=entry.n_sites, default="{n} sitios")


def _swatch(color: str | None) -> QtGui.QIcon:
    pix = QtGui.QPixmap(12, 12)
    pix.fill(QtGui.QColor(color) if color else QtCore.Qt.transparent)
    return QtGui.QIcon(pix)


class CompoundTree(QtWidgets.QTreeWidget):
    """Compuestos (con su color) y, dentro, sus entradas por condición."""

    COLUMNS = ("name", "kind", "params", "conditions", "delta_ref", "reference")

    #: Solo las entradas de este isótopo (``None`` = todas).
    isotope_filter: str | None = None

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
                       if (self.kind_filter is None or e.kind == self.kind_filter)
                       and self.isotope_filter in (None, e.isotope)]
            top = QtWidgets.QTreeWidgetItem([comp.name, "", "", "", "",
                                             comp.notes])
            top.setIcon(0, _swatch(comp.color))
            top.setData(0, QtCore.Qt.UserRole, (comp.id, None))
            for e in entries:
                ref = (_reference_name(e.isotope) if e.delta_reference == "alpha_fe"
                       else tr("compound.ref_source", default="fuente"))
                if e.isotope != DEFAULT_ISOTOPE:
                    ref += f" · {isotope_label(e.isotope)}"
                origin = (tr("compound.origin_short", origin=e.origin,
                             default="importada: {origin}") if e.origin else "")
                child = QtWidgets.QTreeWidgetItem([
                    e.created, entry_kind_text(e), entry_summary(e),
                    e.conditions_text(medium_label), ref,
                    "; ".join(t for t in (e.reference, e.notes, origin) if t)])
                if e.n_sites > 1:
                    child.setToolTip(2, entry_summary(e).replace("  |  ", "\n"))
                child.setData(0, QtCore.Qt.UserRole, (comp.id, e.id))
                top.addChild(child)
            if entries or (self.kind_filter is None and self.isotope_filter is None):
                self.addTopLevelItem(top)
                top.setExpanded(True)
        for i in range(self.columnCount()):
            self.resizeColumnToContents(i)

    def selected_ids(self) -> tuple[str | None, str | None]:
        items = self.selectedItems()
        if not items:
            return None, None
        return items[0].data(0, QtCore.Qt.UserRole)


#: Lo que el diálogo de la entrada da además de los parámetros.
ENTRY_CONDITION_KEYS = ("temperature_k", "field_t", "medium", "medium_other", "solvent",
                        "reference", "notes")

#: Tipos y parámetros que se pueden escribir a mano (los de la bibliografía).
MANUAL_KINDS = ("Singlete", "Doblete", "Sextete")
MANUAL_PARAMS = (("delta", "δ (mm/s)", -5.0, 5.0, 0.30),
                 ("quad", "ΔEQ / 2ε (mm/s)", -10.0, 10.0, 0.0),
                 ("bhf", "B (T)", 0.0, 80.0, 33.0),
                 ("gamma1", "Γ (mm/s)", 0.05, 6.0, 0.30))


def _reference_name(isotope: str) -> str:
    """Referencia de δ de un isótopo: α-Fe, SnO₂…"""
    try:
        return get_isotope(isotope).delta_reference
    except ValueError:
        return tr("compound.ref_alpha", default="α-Fe")


class SitesTable(QtWidgets.QTableWidget):
    """Los sitios de una entrada, uno por fila: nombre, tipo, % de área y los
    parámetros básicos (δ, ΔEQ, B, Γ). Con ``editable``, todo menos el tipo
    se puede cambiar (al editar una entrada); si no, solo se ve."""

    PARAMS = tuple((name, label) for name, label, *_ in MANUAL_PARAMS)

    def __init__(self, sites: list, editable: bool = False, parent=None):
        super().__init__(len(sites), 3 + len(self.PARAMS), parent)
        self._sites = sites
        self.setHorizontalHeaderLabels(
            [tr("compound.site_col", default="Sitio"), tr("compound.col_kind", default="Tipo"),
             tr("compound.area_col", default="Área (%)")] + [lab for _, lab in self.PARAMS])
        self.verticalHeader().setVisible(False)
        flags_ro = QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable
        flags_rw = flags_ro | QtCore.Qt.ItemFlag.ItemIsEditable
        for r, site in enumerate(sites):
            cells = [site_name(site, r + 1), tr(f"kind.{site.kind}", default=site.kind),
                     "" if site.area_pct is None else f"{site.area_pct:.1f}"]
            cells += ["" if name not in site.params else _fmt(site.params[name], 1 if name == "bhf" else 3)
                      for name, _ in self.PARAMS]
            for c, text in enumerate(cells):
                it = QtWidgets.QTableWidgetItem(text)
                # Tipo: no se cambia; un parámetro que el sitio no tiene, tampoco.
                rw = editable and c != 1 and not (c >= 3 and text == "")
                it.setFlags(flags_rw if rw else flags_ro)
                self.setItem(r, c, it)
        self.resizeColumnsToContents()
        self.horizontalHeader().setStretchLastSection(True)
        h = self.horizontalHeader().height() + sum(self.rowHeight(r) for r in range(len(sites)))
        self.setMinimumHeight(min(h + 2 * self.frameWidth() + 4, 260))
        self.setMinimumWidth(min(self.horizontalHeader().length() + 2 * self.frameWidth() + 4, 720))

    @staticmethod
    def _float(text: str) -> float | None:
        try:
            return float(text.strip().replace(",", ".")) if text.strip() else None
        except ValueError:
            return None

    def edited_sites(self) -> list:
        """Los sitios con lo escrito en la tabla. El error de un valor que se
        ha cambiado a mano ya no vale y se quita; el de los demás se queda."""
        out = []
        for r, site in enumerate(self._sites):
            params, errors = dict(site.params), dict(site.errors)
            for c, (name, _) in enumerate(self.PARAMS, start=3):
                if name not in params:
                    continue
                v = self._float(self.item(r, c).text())
                if v is not None and _fmt(v, 1 if name == "bhf" else 3) != _fmt(
                        params[name], 1 if name == "bhf" else 3):
                    params[name] = v
                    errors.pop(name, None)
            label = self.item(r, 0).text().strip()
            if label == site_name(CompoundSite(kind=site.kind, params={}), r + 1):
                label = site.label
            area = self._float(self.item(r, 2).text())
            out.append(CompoundSite(kind=site.kind, params=params, errors=errors,
                                    label=label, area_pct=area))
        return out


class AddToLibraryDialog(QtWidgets.QDialog):
    """Guardar una componente como entrada de un compuesto.

    Con ``manual=True`` (gestor → «Añadir a mano…») el tipo, δ, ΔEQ, B, Γ y
    la referencia de δ se escriben en el diálogo (valores de la bibliografía).
    """

    def __init__(self, parent, library: CompoundLibrary, kind: str, params: dict,
                 *, delta_reference: str, color: str | None = None,
                 calibration: str = "", manual: bool = False,
                 sites: list | None = None, edit_sites: bool = False):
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
                if active_isotope_name() != DEFAULT_ISOTOPE:
                    default = component_default_value(name)
                sp = QtWidgets.QDoubleSpinBox()
                sp.setRange(lo, hi)
                sp.setDecimals(1 if name == "bhf" else 3)
                sp.setSingleStep(0.1 if name == "bhf" else 0.01)
                sp.setValue(float(params.get(name, default)))
                self.param_spins[name] = sp
                form.addRow(label, sp)
            self.ref_combo = QtWidgets.QComboBox()
            self.ref_combo.addItem(_reference_name(active_isotope_name()), "alpha_fe")
            self.ref_combo.addItem(tr("compound.ref_source", default="fuente"), "source")
            form.addRow(tr("compound.col_delta_ref", default="δ respecto a"), self.ref_combo)
            self.kind_combo.currentIndexChanged.connect(self._sync_manual)
            self._sync_manual()
        elif sites and len(sites) > 1:
            # Tabla (antes, texto en una línea por sitio que no cabía).
            self.sites_table = SitesTable(sites, editable=edit_sites)
            form.addRow(tr("compound.sites", default="Sitios"), self.sites_table)
            if edit_sites:
                warn = QtWidgets.QLabel(tr("compound.edit_sites_note"))
                warn.setWordWrap(True)
                form.addRow(warn)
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
        self.medium_combo.setToolTip(tr("compound.medium_tip"))
        # «Otro»: el medio se escribe (p. ej. «vidrio», «matriz de Ar»).
        self.medium_other_edit = QtWidgets.QLineEdit()
        self.medium_other_edit.setPlaceholderText(tr("compound.medium_other_ph"))
        mrow = QtWidgets.QHBoxLayout()
        mrow.addWidget(self.medium_combo)
        mrow.addWidget(self.medium_other_edit, stretch=1)
        form.addRow(tr("compound.medium", default="Medio"), mrow)
        self.medium_combo.currentIndexChanged.connect(self._sync_medium)
        self._sync_medium()
        self.solvent_edit = QtWidgets.QLineEdit()
        self.solvent_edit.setPlaceholderText(tr("compound.solvent_ph", default="p. ej. THF"))
        form.addRow(tr("compound.solvent", default="Disolvente"), self.solvent_edit)
        self.reference_edit = QtWidgets.QLineEdit()
        form.addRow(tr("compound.reference", default="Referencia"), self.reference_edit)
        self.notes_edit = QtWidgets.QLineEdit()
        form.addRow(tr("instr.notes", default="Notas"), self.notes_edit)
        if manual:
            note = ref_tr("compound.manual_note",
                      default="Para valores de la bibliografía: δ suele darse respecto al "
                              "α-Fe a temperatura ambiente. Γ es la anchura (FWHM) de las "
                              "líneas; en un sextete, ΔEQ es el desplazamiento cuadrupolar.")
        elif delta_reference == "alpha_fe":
            note = ref_tr("compound.delta_alpha_note", calibration=calibration or "—",
                      default="δ se guarda respecto al α-Fe (calibración: {calibration}): "
                              "vale también con otros equipos.")
        else:
            note = ref_tr("compound.delta_source_note",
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

    def _sync_medium(self) -> None:
        other = self.medium_combo.currentData() == "other"
        self.medium_other_edit.setEnabled(other)
        if other:
            self.medium_other_edit.setFocus()

    def load_entry(self, entry: CompoundEntry) -> None:
        """Rellena el diálogo con una entrada existente (para editarla)."""
        if self.manual:
            self.kind_combo.setCurrentIndex(max(0, self.kind_combo.findData(entry.kind)))
            for name, sp in self.param_spins.items():
                if name in entry.params:
                    sp.setValue(float(entry.params[name]))
            self.ref_combo.setCurrentIndex(
                max(0, self.ref_combo.findData(entry.delta_reference)))
        for ed, value in ((self.temp_edit, entry.temperature_k),
                          (self.field_edit, entry.field_t)):
            ed.setText("" if value is None else f"{value:g}")
        self.medium_combo.setCurrentIndex(max(0, self.medium_combo.findData(entry.medium)))
        self.medium_other_edit.setText(entry.medium_other)
        self.solvent_edit.setText(entry.solvent)
        self.reference_edit.setText(entry.reference)
        self.notes_edit.setText(entry.notes)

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
                "medium_other": (self.medium_other_edit.text().strip()
                                 if self.medium_combo.currentData() == "other" else ""),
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
        self.tree.isotope_filter = active_isotope_name()
        self.tree.fill(library.list())
        v.addWidget(self.tree, stretch=1)
        site_row = QtWidgets.QHBoxLayout()
        self.site_label = QtWidgets.QLabel(tr("compound.load_sites", default="Sitios:"))
        self.site_combo = QtWidgets.QComboBox()
        site_row.addWidget(self.site_label)
        site_row.addWidget(self.site_combo, 1)
        v.addLayout(site_row)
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
        _comp, entry = self.selection()
        self.bb.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(entry is not None)
        self.site_combo.clear()
        multi = entry is not None and entry.n_sites > 1
        if multi:
            self.site_combo.addItem(tr("compound.load_all_sites", n=entry.n_sites,
                                       default="todos ({n}): en esta componente y las "
                                               "siguientes libres"), None)
            for n, site in enumerate(entry.sites(), start=1):
                self.site_combo.addItem(tr("compound.load_one_site", site=site_name(site, n),
                                           default="solo {site}"), n)
        self.site_label.setVisible(multi)
        self.site_combo.setVisible(multi)

    def chosen_site(self) -> int | None:
        """Sitio elegido (1…n) o ``None`` = todos."""
        return self.site_combo.currentData() if self.site_combo.isVisible() else 1

    def selection(self) -> tuple[Compound | None, CompoundEntry | None]:
        cid, eid = self.tree.selected_ids()
        comp = self.library.get(cid) if cid else None
        entry = next((e for e in comp.entries if e.id == eid), None) if comp and eid else None
        return comp, entry


PARAM_SYMBOL = {"delta": "δ", "quad": "ΔEQ", "bhf": "B", "gamma1": "Γ"}


class ImportPlanDialog(QtWidgets.QDialog):
    """Qué trae una biblioteca ajena y qué hacer con cada choque.

    Arriba, el resumen (compuestos nuevos, entradas nuevas y repetidas, colores
    que se conservan); debajo, una fila por choque —misma medida (tipo de
    sitios y condiciones) con otros valores— con lo que difiere y la decisión:
    guardar las dos (por defecto, no se pierde nada), quedarse con la propia o
    usar la importada. La procedencia se apunta en cada entrada importada.
    """

    def __init__(self, parent, plan, path: str | Path):
        super().__init__(parent)
        self.plan = plan
        self.setWindowTitle(tr("compound.import", default="Importar compuestos…"))
        self.resize(820, 460)
        v = QtWidgets.QVBoxLayout(self)
        lines = [Path(path).name]
        for name in plan.new_compounds:
            lines.append(tr("compound.import_new", name=name, n=plan.new_entries.get(name, 0),
                            default="«{name}»: nuevo, {n} entradas"))
        for name, n in plan.new_entries.items():
            if name in plan.new_compounds:
                continue
            lines.append(tr("compound.import_existing", name=name, n=n,
                            dup=plan.duplicates.get(name, 0),
                            default="«{name}»: ya existe; {n} entradas nuevas, {dup} ya estaban"))
        for name in plan.color_kept:
            lines.append(tr("compound.import_color_kept", name=name,
                            default="«{name}»: se conserva tu color"))
        summary = QtWidgets.QLabel("\n".join(lines))
        summary.setWordWrap(True)
        v.addWidget(summary)
        form = QtWidgets.QFormLayout()
        self.origin_edit = QtWidgets.QLineEdit(plan.origin)
        self.origin_edit.setPlaceholderText(tr("compound.origin_ph",
                                               default="persona o grupo (opcional)"))
        form.addRow(tr("compound.origin", default="Procedencia"), self.origin_edit)
        v.addLayout(form)
        self.combos: dict[str, QtWidgets.QComboBox] = {}
        if plan.conflicts:
            v.addWidget(QtWidgets.QLabel(tr(
                "compound.conflicts_intro", n=len(plan.conflicts),
                default="{n} entradas chocan con las tuyas: misma medida, otros valores. "
                        "Elige qué hacer con cada una.")))
            table = QtWidgets.QTableWidget(len(plan.conflicts), 4)
            table.setHorizontalHeaderLabels([
                tr("compound.col_name", default="Compuesto"),
                tr("compound.col_conditions", default="Condiciones"),
                tr("compound.conflict_diff", default="Tuyo → importado"),
                tr("compound.conflict_choice", default="Qué hacer")])
            table.verticalHeader().setVisible(False)
            table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
            for r, c in enumerate(plan.conflicts):
                table.setItem(r, 0, QtWidgets.QTableWidgetItem(c.compound))
                table.setItem(r, 1, QtWidgets.QTableWidgetItem(
                    c.local.conditions_text(medium_label) or "—"))
                diff = "; ".join(
                    (f"{site_name(c.local.sites()[i - 1], i)} " if c.local.n_sites > 1 else "")
                    + f"{PARAM_SYMBOL.get(k, k)} {_fmt(a)} → {_fmt(b)}"
                    for i, k, a, b in c.differences)
                table.setItem(r, 2, QtWidgets.QTableWidgetItem(diff))
                combo = QtWidgets.QComboBox()
                for choice in CONFLICT_CHOICES:
                    combo.addItem(tr(f"compound.conflict_{choice}"), choice)
                table.setCellWidget(r, 3, combo)
                self.combos[c.id] = combo
            table.resizeColumnsToContents()
            table.horizontalHeader().setStretchLastSection(True)
            v.addWidget(table, stretch=1)
        note = QtWidgets.QLabel(tr(
            "compound.import_note2", default="Nada de lo tuyo se borra salvo las entradas "
            "que decidas sustituir por la importada."))
        note.setWordWrap(True)
        v.addWidget(note)
        bb = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.button(QtWidgets.QDialogButtonBox.Ok).setText(
            tr("compound.import_do", default="Importar"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def resolutions(self) -> dict[str, str]:
        return {cid: combo.currentData() for cid, combo in self.combos.items()}


def import_compounds_interactive(parent, library: CompoundLibrary,
                                 path: str | Path | None = None) -> bool:
    """Leer una biblioteca exportada, enseñar qué trae y fusionarla."""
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
    plan = library.plan_merge(incoming, read_library_origin(path) or Path(path).stem)
    dlg = ImportPlanDialog(parent, plan, path)
    if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
        return False
    plan.origin = dlg.origin_edit.text().strip()
    rep = library.apply_merge(plan, dlg.resolutions())
    added = sum(rep.entries_added.values())
    msg = tr("compound.import_done", created=len(rep.created), n=added,
             default="{created} compuestos nuevos, {n} entradas añadidas.")
    if rep.replaced or rep.kept_mine:
        msg += " " + tr("compound.import_done_conflicts", replaced=rep.replaced,
                        kept=rep.kept_mine,
                        default="{replaced} sustituidas por la importada, {kept} con la tuya.")
    QtWidgets.QMessageBox.information(parent, title, msg)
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
        self.btn_edit = QtWidgets.QPushButton(tr("compound.edit_entry"))
        self.btn_edit.setToolTip(tr("compound.edit_entry_tip"))
        self.btn_rename = QtWidgets.QPushButton(tr("compound.rename", default="Renombrar…"))
        self.btn_color = QtWidgets.QPushButton(tr("compound.color_btn", default="Color…"))
        self.btn_delete = QtWidgets.QPushButton(tr("compound.delete", default="Eliminar"))
        self.btn_export = QtWidgets.QPushButton(tr("compound.export", default="Exportar…"))
        self.btn_import = QtWidgets.QPushButton(tr("compound.import", default="Importar compuestos…"))
        self.btn_table = QtWidgets.QPushButton(tr("compound.export_table"))
        self.btn_table.setToolTip(tr("compound.export_table_tip"))
        for b in (self.btn_manual, self.btn_edit, self.btn_rename, self.btn_color,
                  self.btn_delete):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(self.btn_export)
        row.addWidget(self.btn_table)
        row.addWidget(self.btn_import)
        row.addWidget(folder_button(self, library.root))
        close = QtWidgets.QPushButton(tr("button.close", default="Cerrar"))
        close.clicked.connect(self.accept)
        row.addWidget(close)
        v.addLayout(row)
        self.btn_manual.clicked.connect(self._on_manual)
        self.btn_edit.clicked.connect(self._on_edit)
        self.tree.itemDoubleClicked.connect(lambda *_: self._on_edit())
        self.btn_rename.clicked.connect(self._on_rename)
        self.btn_color.clicked.connect(self._on_color)
        self.btn_delete.clicked.connect(self._on_delete)
        self.btn_export.clicked.connect(self._on_export)
        self.btn_import.clicked.connect(self._on_import)
        self.btn_table.clicked.connect(self._on_export_table)
        self.tree.itemSelectionChanged.connect(self._refresh_buttons)
        self._reload()

    def _reload(self) -> None:
        self.tree.fill(self.library.list())
        self._refresh_buttons()

    def _refresh_buttons(self) -> None:
        cid, eid = self.tree.selected_ids()
        for b in (self.btn_rename, self.btn_color, self.btn_delete):
            b.setEnabled(cid is not None)
        self.btn_edit.setEnabled(eid is not None)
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
        for key in ENTRY_CONDITION_KEYS:
            setattr(entry, key, vals[key])
        try:
            self.library.add_entry(vals["name"], entry, color=vals["color"])
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.critical(self, dlg.windowTitle(), str(exc))
            return
        self._reload()

    def _on_edit(self) -> None:
        """Editar la entrada seleccionada: valores (si es de un sitio de tipo
        básico) y condiciones. El compuesto no cambia: para eso, Renombrar."""
        cid, eid = self.tree.selected_ids()
        comp = self.library.get(cid) if cid else None
        entry = next((e for e in comp.entries if e.id == eid), None) if comp else None
        if entry is None:
            return
        editable = entry.n_sites == 1 and entry.kind in MANUAL_KINDS
        dlg = AddToLibraryDialog(
            self, self.library, entry.kind, dict(entry.params),
            delta_reference=entry.delta_reference, color=comp.color,
            calibration=entry.calibration, manual=editable, sites=entry.sites(),
            edit_sites=entry.n_sites > 1)
        dlg.setWindowTitle(tr("compound.edit_title", name=comp.name))
        dlg.name_combo.setCurrentText(comp.name)
        dlg.name_combo.setEnabled(False)
        dlg.load_entry(entry)
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        vals = dlg.values()
        if editable:
            new = dlg.manual_entry()
            entry.kind, entry.delta_reference = new.kind, new.delta_reference
            # σ de un valor cambiado a mano ya no vale; la de los demás, sí.
            entry.errors = {k: s for k, s in entry.errors.items()
                            if k in new.params and entry.params.get(k) == new.params[k]}
            entry.params = new.params
        elif getattr(dlg, "sites_table", None) is not None:
            first, *rest = dlg.sites_table.edited_sites()
            entry.params, entry.errors = first.params, first.errors
            entry.site_label, entry.area_pct = first.label, first.area_pct
            entry.extra_sites = rest
        for key in ENTRY_CONDITION_KEYS:
            setattr(entry, key, vals[key])
        try:
            self.library.update_entry(comp.id, entry)
            if vals["color"] and vals["color"] != comp.color:
                comp = self.library.get(comp.id)
                comp.color = vals["color"]
                self.library.update_compound(comp)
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
            str(Path.home() / "fitbauer_compounds.json"), "JSON (*.json)", near_data=False)
        if not path:
            return
        from core.data_io import load_settings, update_settings
        origin, ok = QtWidgets.QInputDialog.getText(
            self, tr("compound.export", default="Exportar…"),
            tr("compound.export_origin", default="Quién la comparte (persona o grupo; "
                                                 "opcional, se verá al importarla):"),
            text=str(load_settings().get("compound_origin") or ""))
        if not ok:
            return
        origin = origin.strip()
        update_settings(compound_origin=origin)
        export_compounds(compounds, path, origin=origin)
        QtWidgets.QMessageBox.information(
            self, tr("compound.export", default="Exportar…"),
            tr("compound.export_done", n=len(compounds), path=path,
               default="{n} compuesto(s) exportado(s) a {path}"))

    def _on_export_table(self) -> None:
        """Toda la biblioteca como tabla legible (CSV o Markdown, según la
        extensión elegida). Solo para leer: no se vuelve a importar."""
        compounds = self.library.list()
        title = tr("compound.export_table")
        if not compounds:
            QtWidgets.QMessageBox.information(self, title, tr("compound.export_table_empty"))
            return
        path, chosen = file_dialogs.get_save_file_name(
            self, title, str(Path.home() / "fitbauer_compounds.csv"),
            "CSV (*.csv);;Markdown (*.md)", near_data=False)
        if not path:
            return
        markdown = path.lower().endswith(".md") or (
            "Markdown" in (chosen or "") and not path.lower().endswith(".csv"))
        if not path.lower().endswith((".csv", ".md")):
            path += ".md" if markdown else ".csv"
        if markdown:
            export_compounds_markdown(compounds, path, medium_label=medium_label)
        else:
            export_compounds_csv(compounds, path)
        QtWidgets.QMessageBox.information(
            self, title, tr("compound.export_done", n=len(compounds), path=path,
                            default="{n} compuesto(s) exportado(s) a {path}"))

    def _on_import(self) -> None:
        if import_compounds_interactive(self, self.library):
            self._reload()


class SitesDialog(QtWidgets.QDialog):
    """Qué componentes forman el compuesto y cómo se llama cada sitio."""

    def __init__(self, parent, panels: list, area_of: dict):
        super().__init__(parent)
        self.setWindowTitle(tr("compound.save_sites", default="Guardar varias componentes…"))
        v = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel(tr(
            "compound.save_sites_intro",
            default="Marca las componentes que son sitios del mismo compuesto y ponles "
                    "nombre (p. ej. A y B). Se guarda su % de área en el modelo actual."))
        intro.setWordWrap(True)
        v.addWidget(intro)
        grid = QtWidgets.QGridLayout()
        self.rows = []
        for r, cp in enumerate(panels):
            chk = QtWidgets.QCheckBox(tr("handles.component", idx=cp.idx))
            chk.setChecked(True)
            label = QtWidgets.QLineEdit()
            label.setPlaceholderText(tr("compound.site_n", n=r + 1, default="sitio {n}"))
            state = cp.to_view_state()
            area = area_of.get(cp.idx)
            info = QtWidgets.QLabel(
                f"{tr(f'kind.{cp.kind}', default=cp.kind)}: "
                f"{site_summary(cp.kind, state.values)}"
                + (f" · {area:.0f} %" if area is not None else ""))
            grid.addWidget(chk, r, 0)
            grid.addWidget(label, r, 1)
            grid.addWidget(info, r, 2)
            self.rows.append((cp, chk, label))
        v.addLayout(grid)
        bb = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def chosen(self) -> list[tuple]:
        return [(cp, label.text().strip()) for cp, chk, label in self.rows if chk.isChecked()]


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
        elif action == "save_sites":
            self.save_components_to_library(cp)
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
        for key in ENTRY_CONDITION_KEYS:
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
        site = dlg.chosen_site()
        if site is None:
            return self.apply_library_sites(cp, comp, entry, fix=dlg.fix_check.isChecked())
        self.apply_library_entry(cp, comp, entry, fix=dlg.fix_check.isChecked(), site=site)
        return True

    def apply_library_sites(self, cp, comp: Compound, entry: CompoundEntry, *,
                            fix: bool = False) -> bool:
        """Todos los sitios de una entrada: el 1 en ``cp`` y el resto en las
        siguientes casillas libres. La barra de estado dice dónde fue cada uno."""
        n = self._ui_action_state().n_components
        free = [c for c in self.components_panels[n:] if c is not cp]
        sites = entry.sites()
        if len(free) < len(sites) - 1:
            QtWidgets.QMessageBox.warning(
                self, tr("compound.pick_title", default="Cargar de la biblioteca"),
                tr("compound.no_room", n=len(sites), free=len(free) + 1,
                   default="El compuesto tiene {n} sitios y solo caben {free}: borra "
                           "alguna componente con «×»."))
            return False
        targets = [cp] + free[:len(sites) - 1]
        self._sync_component_count(max(n, max(c.idx for c in targets)))
        placed = []
        for k, (target, site) in enumerate(zip(targets, sites), start=1):
            self.apply_library_entry(target, comp, entry, fix=fix, site=k, quiet=True)
            placed.append(f"{site_name(site, k)} → {target.idx}")
        self.statusBar().showMessage(tr(
            "compound.loaded_sites", name=comp.name, placed=", ".join(placed),
            conditions=entry.conditions_text(medium_label) or "—",
            default="«{name}» ({conditions}): {placed}."), 12000)
        return True

    def save_components_to_library(self, cp=None) -> CompoundEntry | None:
        """Varias componentes activas como una entrada con varios sitios (con
        su % de área en el modelo actual)."""
        n = self._ui_action_state().n_components
        active = [c for c in self.components_panels[:n] if c.enabled.isChecked()]
        if len(active) < 2:
            QtWidgets.QMessageBox.information(
                self, tr("compound.save_sites", default="Guardar varias componentes…"),
                tr("compound.save_sites_need2",
                   default="Hacen falta al menos dos componentes activas."))
            return None
        try:
            ids, _areas, pct = self.component_area_percentages()
            area_of = dict(zip(ids, pct))
        except Exception:                                # noqa: BLE001
            area_of = {}
        pick = SitesDialog(self, active, area_of)
        if pick.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return None
        chosen = pick.chosen()
        if len(chosen) < 2:
            return None
        sites, cal, ref = [], "", "alpha_fe"
        for c, label in chosen:
            e, cal = self._component_entry(c)
            ref = e.delta_reference
            sites.append(CompoundSite(kind=e.kind, params=e.params, errors=e.errors,
                                      label=label, area_pct=area_of.get(c.idx)))
        total = sum(x.area_pct for x in sites if x.area_pct is not None)
        if total > 0 and all(x.area_pct is not None for x in sites):
            for x in sites:                 # % entre los sitios elegidos
                x.area_pct = 100.0 * x.area_pct / total
        lib = self._compound_library()
        dlg = AddToLibraryDialog(self, lib, sites[0].kind, sites[0].params,
                                 delta_reference=ref, color=getattr(chosen[0][0], "color", None),
                                 calibration=cal, sites=sites)
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return None
        vals = dlg.values()
        entry = CompoundEntry.from_sites(sites, delta_reference=ref, calibration=cal)
        for key in ENTRY_CONDITION_KEYS:
            setattr(entry, key, vals[key])
        try:
            lib.add_entry(vals["name"], entry, color=vals["color"])
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.critical(self, dlg.windowTitle(), str(exc))
            return None
        self.statusBar().showMessage(tr(
            "compound.saved_sites", n=len(sites), name=vals["name"],
            default="{n} componentes guardadas como sitios de «{name}»."), 8000)
        return entry

    def apply_library_entry(self, cp, comp: Compound, entry: CompoundEntry, *,
                            fix: bool = False, site: int = 1, quiet: bool = False) -> None:
        """Carga en ``cp`` el tipo, los parámetros y el color de una entrada.

        δ guardado respecto al α-Fe se pasa a la fuente con la calibración
        activa; si no la hay, se carga tal cual y se avisa.
        """
        iso = self.calibration_iso_ref() if hasattr(self, "calibration_iso_ref") else None
        sites = entry.sites()
        chosen = sites[max(1, min(site, len(sites))) - 1]
        self._building = True
        try:
            cp.enabled.setChecked(True)
            if cp.kind != chosen.kind:
                cp.type_combo.setCurrentText(chosen.kind)
            for name, value in chosen.params.items():
                ctl = cp.params.get(name)
                if ctl is None:
                    continue
                if name == "delta" and entry.delta_reference == "alpha_fe" and iso is not None:
                    value = value + float(iso)
                ctl.set_value(float(value), widen=True)
                if fix:
                    ctl.set_fixed(True)
            if comp.color:
                # Varios sitios: el mismo tono, más oscuro en cada sitio, para
                # distinguirlos en el gráfico sin perder de qué compuesto son.
                col = QtGui.QColor(comp.color)
                cp.set_color(col.darker(100 + 30 * (site - 1)).name() if site > 1
                             else comp.color)
        finally:
            self._building = False
        self._simulate_enabled = True
        self._refresh_plot()
        if quiet:
            return
        name = comp.name if len(sites) == 1 else f"{comp.name} · {site_name(chosen, site)}"
        msg = tr("compound.loaded", idx=cp.idx, name=name,
                 conditions=entry.conditions_text(medium_label) or "—",
                 default="Componente {idx}: cargado «{name}» ({conditions}).")
        if entry.delta_reference == "alpha_fe" and iso is None:
            msg += " " + ref_tr("compound.loaded_no_iso",
                            default="⚠ Sin δ del α-Fe en la calibración: δ se ha cargado "
                                    "respecto al α-Fe tal cual.")
        self.statusBar().showMessage(msg, 10000)
