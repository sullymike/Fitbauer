"""Pestaña «Autoajuste» de Preferencias: las reglas de
:mod:`core.autofit_rules` (tipos permitidos, forma de dobletes y sextetes y
regiones físicas del isótopo activo).

Por defecto no hay ninguna regla y el autoajuste es el de siempre; la pestaña
lo dice arriba. La tabla de regiones es la del isótopo activo; un isótopo sin
valores por defecto empieza vacío (y entonces no se comprueba nada).
"""

from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from core.autofit_rules import (DETECTION_KINDS, REGION_MODES, AutofitRules, Region,
                                load_rules, save_rules)
from core.constants import active_isotope_name
from mossbauer_i18n import tr

_NUM_COLS = ("delta_lo", "delta_hi", "quad_lo", "quad_hi", "bhf_lo", "bhf_hi")


#: Límite superior «sin límite» (JSON no tiene infinito).
_OPEN = 1e9


def _fmt(x) -> str:
    return "" if x is None or x >= _OPEN else f"{x:g}"


class AutofitRulesEditor(QtWidgets.QWidget):
    """Editor de las reglas. ``changed()`` / ``save()`` como el de límites."""

    def __init__(self, parent=None, isotope: str | None = None):
        super().__init__(parent)
        self.isotope = isotope or active_isotope_name() or "Fe57"
        self._rules0 = load_rules()
        lay = QtWidgets.QVBoxLayout(self)

        intro = QtWidgets.QLabel(tr("autofit_rules.intro"))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.status = QtWidgets.QLabel()
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        box = QtWidgets.QGroupBox(tr("autofit_rules.kinds_title"))
        bl = QtWidgets.QHBoxLayout(box)
        self.kind_checks: dict[str, QtWidgets.QCheckBox] = {}
        for kind in DETECTION_KINDS:
            ck = QtWidgets.QCheckBox(tr(f"kind.{kind}", default=kind))
            ck.toggled.connect(self._refresh_status)
            self.kind_checks[kind] = ck
            bl.addWidget(ck)
        bl.addStretch(1)
        lay.addWidget(box)

        shape = QtWidgets.QGroupBox(tr("autofit_rules.shape_title"))
        sl = QtWidgets.QVBoxLayout(shape)
        self.ck_sym = QtWidgets.QCheckBox(tr("autofit_rules.symmetric_doublets"))
        self.ck_eq = QtWidgets.QCheckBox(tr("autofit_rules.equal_sextet_widths"))
        for ck in (self.ck_sym, self.ck_eq):
            ck.toggled.connect(self._refresh_status)
            sl.addWidget(ck)
        lay.addWidget(shape)

        reg = QtWidgets.QGroupBox(tr("autofit_rules.regions_title", isotope=self.isotope))
        rl = QtWidgets.QVBoxLayout(reg)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel(tr("autofit_rules.region_mode")))
        self.cb_mode = QtWidgets.QComboBox()
        for mode in REGION_MODES:
            self.cb_mode.addItem(tr(f"autofit_rules.mode_{mode}"), mode)
        self.cb_mode.currentIndexChanged.connect(self._refresh_status)
        row.addWidget(self.cb_mode, 1)
        rl.addLayout(row)
        headers = [tr("autofit_rules.col_name")] + [
            tr(f"kind.{k}", default=k)[:4] + "." for k in DETECTION_KINDS] + [
            "δ mín", "δ máx", "|ΔE_Q| mín", "|ΔE_Q| máx", "B mín", "B máx"]
        self.table = QtWidgets.QTableWidget(0, len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        for j in range(1, 1 + len(DETECTION_KINDS)):
            hh.setSectionResizeMode(j, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        rl.addWidget(self.table, 1)
        btns = QtWidgets.QHBoxLayout()
        b_add = QtWidgets.QPushButton(tr("autofit_rules.add_region"))
        b_add.clicked.connect(lambda _c=False: self._add_row(
            Region(f"user{self.table.rowCount() + 1}", tr("autofit_rules.new_region"),
                   DETECTION_KINDS, (0.0, 0.0))))
        b_del = QtWidgets.QPushButton(tr("autofit_rules.remove_region"))
        b_del.clicked.connect(self._remove_rows)
        b_def = QtWidgets.QPushButton(tr("autofit_rules.restore_defaults"))
        b_def.setToolTip(tr("autofit_rules.restore_defaults_tip"))
        b_def.clicked.connect(lambda _c=False: self.set_rules(AutofitRules.default()))
        for b in (b_add, b_del):
            btns.addWidget(b)
        btns.addStretch(1)
        btns.addWidget(b_def)
        rl.addLayout(btns)
        note = QtWidgets.QLabel(tr("autofit_rules.regions_note"))
        note.setWordWrap(True)
        note.setStyleSheet("color: gray;")
        rl.addWidget(note)
        lay.addWidget(reg, 1)

        self.set_rules(self._rules0)

    # ── Volcar y leer ────────────────────────────────────────────────────
    def set_rules(self, rules: AutofitRules) -> None:
        for kind, ck in self.kind_checks.items():
            ck.setChecked(rules.allows(kind))
        self.ck_sym.setChecked(rules.symmetric_doublets)
        self.ck_eq.setChecked(rules.equal_sextet_widths)
        self.cb_mode.setCurrentIndex(REGION_MODES.index(rules.region_mode))
        self.table.setRowCount(0)
        for region in rules.regions_for(self.isotope):
            self._add_row(region)
        self._refresh_status()

    def _add_row(self, region: Region) -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        name = QtWidgets.QTableWidgetItem(region.display_label())
        name.setData(QtCore.Qt.ItemDataRole.UserRole, region.key)
        self.table.setItem(r, 0, name)
        for j, kind in enumerate(DETECTION_KINDS, start=1):
            it = QtWidgets.QTableWidgetItem()
            it.setFlags(QtCore.Qt.ItemFlag.ItemIsUserCheckable | QtCore.Qt.ItemFlag.ItemIsEnabled)
            it.setCheckState(QtCore.Qt.CheckState.Checked if kind in region.kinds
                             else QtCore.Qt.CheckState.Unchecked)
            self.table.setItem(r, j, it)
        nums = (*region.delta, *(region.quad or (None, None)), *(region.bhf or (None, None)))
        for j, x in enumerate(nums, start=1 + len(DETECTION_KINDS)):
            self.table.setItem(r, j, QtWidgets.QTableWidgetItem(_fmt(x)))

    def _remove_rows(self) -> None:
        for r in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(r)

    def _read_regions(self) -> list[Region]:
        """Las filas de la tabla; una fila mal escrita lanza ValueError."""
        out = []
        nk = len(DETECTION_KINDS)
        for r in range(self.table.rowCount()):
            name = self.table.item(r, 0)
            label = name.text().strip() if name else ""
            key = (name.data(QtCore.Qt.ItemDataRole.UserRole) if name else None) or f"user{r + 1}"
            kinds = tuple(k for j, k in enumerate(DETECTION_KINDS, start=1)
                          if self.table.item(r, j).checkState() == QtCore.Qt.CheckState.Checked)

            def num(col):
                it = self.table.item(r, 1 + nk + col)
                txt = (it.text() if it else "").strip().replace(",", ".")
                return None if txt == "" else float(txt)
            vals = [num(c) for c in range(len(_NUM_COLS))]
            if vals[0] is None or vals[1] is None:
                raise ValueError(tr("autofit_rules.need_delta", row=r + 1, name=label))

            def pair(a, b):
                if a is None and b is None:
                    return None
                return (a if a is not None else 0.0, b if b is not None else _OPEN)
            # Una región por defecto con su nombre traducido sin tocar se
            # guarda con su etiqueta original (así no cuenta como cambiada).
            default = next((d for d in AutofitRules.default().regions_for(self.isotope)
                            if d.key == key), None)
            if default is not None and label == default.display_label():
                label = default.label
            out.append(Region(str(key), label or str(key), kinds, (vals[0], vals[1]),
                              pair(vals[2], vals[3]), pair(vals[4], vals[5])))
        return out

    def rules(self) -> AutofitRules:
        rules = self._rules0.copy()
        rules.allowed_kinds = tuple(k for k, ck in self.kind_checks.items() if ck.isChecked())
        rules.symmetric_doublets = self.ck_sym.isChecked()
        rules.equal_sextet_widths = self.ck_eq.isChecked()
        rules.region_mode = self.cb_mode.currentData()
        regions = self._read_regions()
        defaults = AutofitRules.default().regions_for(self.isotope)
        if [r.to_dict() for r in regions] == [r.to_dict() for r in defaults]:
            rules.regions.pop(self.isotope, None)       # las de por defecto: no se copian
        else:
            rules.regions[self.isotope] = regions
        return rules

    def changed(self) -> bool:
        try:
            return self.rules().to_dict() != self._rules0.to_dict()
        except ValueError:
            return True

    def save(self) -> None:
        rules = self.rules()                      # ValueError si hay una fila mala
        if not rules.allowed_kinds:
            raise ValueError(tr("autofit_rules.need_kind"))
        save_rules(rules)
        self._rules0 = rules

    def _refresh_status(self, *_a) -> None:
        try:
            default = self.rules().is_default
        except ValueError:
            default = False
        self.status.setText(tr("autofit_rules.status_default") if default
                            else "<b>" + tr("autofit_rules.status_active") + "</b>")
