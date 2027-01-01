"""Ventana del ajuste en serie (Herramientas › Ajuste en serie…).

Se preparan los ficheros sin haber ajustado nada antes, se ajustan uno a uno
viendo cada resultado (o seguidos, con botón de parar) y se revisan después:
cada fichero guarda su modelo, así que se puede abrir en la ventana principal,
retocarlo y seguir la serie desde él. El ajuste de cada fichero vive en
``core.batch_fit`` (sin Qt); aquí solo se orquesta y se muestra.
"""
from __future__ import annotations

import copy
import html
import time
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from gui import file_dialogs
from PySide6.QtCore import Qt

from mossbauer_i18n import tr
from core.plot_styles import component_style
from gui.fit_workflow import FitCancelledError
from core.batch_fit import (CHAIN_PREVIOUS, CHAIN_TEMPLATE, SeriesReading,
                            extract_metadata, fit_series_spectrum,
                            prepare_series_spectrum, previous_result,
                            read_series_spectrum, series_start,
                            series_columns, series_from_dict, series_to_dict,
                            series_value, write_results_csv)

if TYPE_CHECKING:  # pragma: no cover
    from mossbauer_qt import MossbauerQtWindow

#: Columnas de la tabla.
COL_N, COL_FILE, COL_META, COL_STATUS, COL_CHI2, COL_DIAG, COL_NOTE = range(7)

_VERDICT_MARK = {"ok": "✓", "warn": "⚠", "fail": "✗"}
_VERDICT_COLOR = {"ok": "#15803d", "warn": "#b45309", "fail": "#b91c1c"}


def _fmt(x, nd: int = 3) -> str:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "—"
    return "—" if not np.isfinite(x) else f"{x:.{nd}f}"


def _meta_text(meta) -> str:
    if meta is None:
        return ""
    return f"{meta:g}" if isinstance(meta, (int, float)) else str(meta)


def _parse_meta(text: str):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return text


class SeriesWindow(QtWidgets.QDialog):
    """Ajuste en serie: preparar, ajustar viendo cada paso y revisar."""

    def __init__(self, parent: "MossbauerQtWindow"):
        super().__init__(parent)
        self.win = parent
        self.setWindowTitle(tr("msg.batch_title"))
        self.setWindowFlag(Qt.WindowType.Window, True)
        self.setModal(False)
        self.resize(1360, 820)
        self.setAcceptDrops(True)
        self.entries: list[dict] = []
        self.template = None            # core.session.ModelState
        self.template_source = ""
        self.reading: SeriesReading | None = None   # cómo se leen sus ficheros
        # Modo de la serie, fijado con la plantilla: «discrete» (ModelState) o
        # «distribution» (la sesión de la ventana: forma, α, nítidos…).
        self.mode = "discrete"
        self.template_payload: dict | None = None
        self.current: int | None = None
        self._queue: list[int] = []
        self._running = False
        self._stepping = False
        self._awaiting: int | None = None
        self._stop = False
        self._abort = False             # cortar el ajuste en curso
        self._filling = False
        self.dirty = False              # ajustes o cambios sin guardar
        self._build_ui()
        self._take_template_from_window(quiet=True)
        self._refresh_all()

    # ── Construcción ─────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        outer = QtWidgets.QVBoxLayout(self)
        split = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        outer.addWidget(split, 1)

        # Izquierda: preparar y ajustar.
        left = QtWidgets.QWidget()
        lv = QtWidgets.QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 6, 0)

        g_files = QtWidgets.QGroupBox(tr("series.step_files"))
        fv = QtWidgets.QVBoxLayout(g_files)
        row = QtWidgets.QHBoxLayout()
        self.btn_add = QtWidgets.QPushButton(tr("batch.add_files"))
        self.btn_add.clicked.connect(self._add_files)
        self.btn_add_dir = QtWidgets.QPushButton(tr("series.add_folder"))
        self.btn_add_dir.clicked.connect(self._add_folder)
        self.btn_rm = QtWidgets.QPushButton(tr("batch.remove"))
        self.btn_rm.clicked.connect(self._remove_selected)
        self.btn_up = QtWidgets.QToolButton(text="↑")
        self.btn_up.setToolTip(tr("series.move_up"))
        self.btn_up.clicked.connect(lambda: self._move(-1))
        self.btn_down = QtWidgets.QToolButton(text="↓")
        self.btn_down.setToolTip(tr("series.move_down"))
        self.btn_down.clicked.connect(lambda: self._move(1))
        self.btn_sort = QtWidgets.QToolButton(text=tr("series.sort"))
        self.btn_sort.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        sort_menu = QtWidgets.QMenu(self.btn_sort)
        sort_menu.addAction(tr("series.sort_name"), lambda: self._sort("name"))
        sort_menu.addAction(tr("series.sort_meta"), lambda: self._sort("meta"))
        sort_menu.addAction(tr("series.sort_reverse"), lambda: self._sort("reverse"))
        self.btn_sort.setMenu(sort_menu)
        for w in (self.btn_add, self.btn_add_dir, self.btn_rm):
            row.addWidget(w)
        row.addStretch(1)
        for w in (self.btn_up, self.btn_down, self.btn_sort):
            row.addWidget(w)
        fv.addLayout(row)

        self.table = QtWidgets.QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([
            "#", tr("batch.col_file"), tr("batch.col_meta"), tr("batch.col_status"),
            "χ²ᵣ", tr("series.col_diag"), tr("series.col_note")])
        hh = self.table.horizontalHeader()
        for c in range(7):
            hh.setSectionResizeMode(c, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(COL_FILE, QtWidgets.QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(COL_NOTE, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(
            QtWidgets.QAbstractItemView.EditTrigger.DoubleClicked
            | QtWidgets.QAbstractItemView.EditTrigger.EditKeyPressed)
        self.table.setToolTip(tr("series.table_tip"))
        self.table.itemSelectionChanged.connect(self._on_selection)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._table_menu)
        self.table.itemChanged.connect(self._on_item_changed)
        fv.addWidget(self.table, 1)

        mrow = QtWidgets.QHBoxLayout()
        mrow.addWidget(QtWidgets.QLabel(tr("series.meta_from")))
        self.meta_source = QtWidgets.QComboBox()
        self.meta_source.addItem(tr("series.meta_name"), "name")
        self.meta_source.addItem(tr("series.meta_date"), "date")
        self.meta_source.currentIndexChanged.connect(self._on_meta_source)
        mrow.addWidget(self.meta_source)
        self.regex_edit = QtWidgets.QLineEdit(r"(?P<v>[-+]?\d+(?:\.\d+)?)\s*K")
        self.regex_edit.setToolTip(tr("batch.regex_label"))
        mrow.addWidget(self.regex_edit, 1)
        self.btn_meta = QtWidgets.QPushButton(tr("batch.apply_regex"))
        self.btn_meta.clicked.connect(self._apply_metadata)
        mrow.addWidget(self.btn_meta)
        fv.addLayout(mrow)
        hint = QtWidgets.QLabel(tr("series.meta_hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: palette(mid);")
        fv.addWidget(hint)
        lv.addWidget(g_files, 1)

        g_tpl = QtWidgets.QGroupBox(tr("series.step_template"))
        tv = QtWidgets.QVBoxLayout(g_tpl)
        self.template_label = QtWidgets.QLabel()
        self.template_label.setWordWrap(True)
        self.template_label.setTextFormat(Qt.TextFormat.RichText)
        tv.addWidget(self.template_label)
        trow = QtWidgets.QHBoxLayout()
        self.btn_open_first = QtWidgets.QPushButton(tr("series.open_first"))
        self.btn_open_first.setToolTip(tr("series.open_first_tip"))
        self.btn_open_first.clicked.connect(self._open_first)
        self.btn_take_tpl = QtWidgets.QPushButton(tr("series.use_window_model"))
        self.btn_take_tpl.setToolTip(tr("series.use_window_model_tip"))
        self.btn_take_tpl.clicked.connect(lambda: self._take_template_from_window())
        trow.addWidget(self.btn_open_first)
        trow.addWidget(self.btn_take_tpl)
        tv.addLayout(trow)
        self.chain_prev = QtWidgets.QRadioButton(tr("series.chain_previous"))
        self.chain_prev.setToolTip(tr("series.chain_previous_tip"))
        self.chain_tpl = QtWidgets.QRadioButton(tr("series.chain_template"))
        self.chain_tpl.setToolTip(tr("series.chain_template_tip"))
        self.chain_prev.setChecked(True)
        tv.addWidget(self.chain_prev)
        tv.addWidget(self.chain_tpl)
        self.chk_stop_bad = QtWidgets.QCheckBox(tr("series.stop_on_bad"))
        self.chk_stop_bad.setToolTip(tr("series.stop_on_bad_tip"))
        self.chk_stop_bad.setChecked(True)
        tv.addWidget(self.chk_stop_bad)
        lv.addWidget(g_tpl)

        g_run = QtWidgets.QGroupBox(tr("series.step_run"))
        rv = QtWidgets.QVBoxLayout(g_run)
        rrow = QtWidgets.QHBoxLayout()
        self.btn_step = QtWidgets.QPushButton(tr("series.run_step"))
        self.btn_step.setToolTip(tr("series.run_step_tip"))
        self.btn_step.clicked.connect(lambda: self._start(step=True))
        self.btn_all = QtWidgets.QPushButton(tr("series.run_all"))
        self.btn_all.setToolTip(tr("series.run_all_tip"))
        self.btn_all.clicked.connect(lambda: self._start(step=False))
        self.btn_stop = QtWidgets.QPushButton(tr("series.stop"))
        self.btn_stop.clicked.connect(self._request_stop)
        for w in (self.btn_step, self.btn_all, self.btn_stop):
            rrow.addWidget(w)
        rv.addLayout(rrow)
        self.progress = QtWidgets.QLabel("")
        self.progress.setWordWrap(True)
        rv.addWidget(self.progress)
        # Lo que hace el ajuste en curso (iteración, rms), en vivo.
        self.live_label = QtWidgets.QLabel("")
        self.live_label.setStyleSheet("color:#2563eb")
        rv.addWidget(self.live_label)
        # Decisión tras cada ajuste en el modo paso a paso.
        self.review_box = QtWidgets.QFrame()
        self.review_box.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.review_box.setStyleSheet(
            "QFrame { background: #eff6ff; border: 1px solid #93c5fd; border-radius: 6px; }"
            "QLabel { border: none; background: transparent; }")
        bv = QtWidgets.QVBoxLayout(self.review_box)
        self.review_label = QtWidgets.QLabel()
        self.review_label.setWordWrap(True)
        bv.addWidget(self.review_label)
        brow = QtWidgets.QHBoxLayout()
        self.btn_accept = QtWidgets.QPushButton(tr("series.accept"))
        self.btn_accept.setDefault(True)
        self.btn_accept.clicked.connect(self._accept_current)
        self.btn_touch = QtWidgets.QPushButton(tr("series.touch_up"))
        self.btn_touch.setToolTip(tr("series.touch_up_tip"))
        self.btn_touch.clicked.connect(lambda: self._open_in_window(self._awaiting))
        self.btn_reject = QtWidgets.QPushButton(tr("series.reject"))
        self.btn_reject.setToolTip(tr("series.reject_tip"))
        self.btn_reject.clicked.connect(self._reject_current)
        for w in (self.btn_accept, self.btn_touch, self.btn_reject):
            brow.addWidget(w)
        bv.addLayout(brow)
        rv.addWidget(self.review_box)
        lv.addWidget(g_run)
        split.addWidget(left)

        # Derecha: lo que se ve.
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(self._build_fit_tab(), tr("series.tab_fit"))
        self.tabs.addTab(self._build_all_tab(), tr("series.tab_all"))
        self.tabs.addTab(self._build_evolution_tab(), tr("series.tab_evolution"))
        self.tabs.currentChanged.connect(lambda _i: self._refresh_views())
        split.addWidget(self.tabs)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([560, 800])

        bottom = QtWidgets.QHBoxLayout()
        self.btn_load = QtWidgets.QPushButton(tr("series.open_series"))
        self.btn_load.setToolTip(tr("series.open_series_tip"))
        self.btn_load.clicked.connect(self._open_series)
        self.btn_save = QtWidgets.QPushButton(tr("series.save_series"))
        self.btn_save.setToolTip(tr("series.save_series_tip"))
        self.btn_save.clicked.connect(self._save_series)
        self.btn_tsv = QtWidgets.QPushButton(tr("series.save_table"))
        self.btn_tsv.setToolTip(tr("series.save_table_tip"))
        self.btn_tsv.clicked.connect(self._save_table)
        self.btn_pdf = QtWidgets.QPushButton(tr("series.save_report"))
        self.btn_pdf.setToolTip(tr("series.save_report_tip"))
        self.btn_pdf.clicked.connect(self._save_report)
        self.btn_export_all = QtWidgets.QPushButton(tr("file.export_all"))
        self.btn_export_all.setToolTip(tr("export_all.series_tip",
                                          default="Serie, tabla, informe, figuras y evolución "
                                                  "a la vez, con el mismo nombre base."))
        self.btn_export_all.clicked.connect(self.on_export_all)
        self.btn_export_last = QtWidgets.QPushButton(tr("file.export_last"))
        self.btn_export_last.clicked.connect(self.on_export_last)
        for b in (self.btn_load, self.btn_save, self.btn_tsv, self.btn_pdf,
                  self.btn_export_all, self.btn_export_last):
            bottom.addWidget(b)
        bottom.addStretch(1)
        self.btn_close = QtWidgets.QPushButton(tr("button.close"))
        self.btn_close.clicked.connect(self.close)
        bottom.addWidget(self.btn_close)
        outer.addLayout(bottom)

    def _build_fit_tab(self) -> QtWidgets.QWidget:
        from gui.canvas import SpectrumCanvas
        w = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(w)
        nav = QtWidgets.QHBoxLayout()
        self.btn_prev = QtWidgets.QToolButton(text="◀")
        self.btn_prev.setToolTip(tr("series.prev"))
        self.btn_prev.clicked.connect(lambda: self._step_view(-1))
        self.btn_next = QtWidgets.QToolButton(text="▶")
        self.btn_next.setToolTip(tr("series.next"))
        self.btn_next.clicked.connect(lambda: self._step_view(1))
        self.view_title = QtWidgets.QLabel()
        self.view_title.setTextFormat(Qt.TextFormat.RichText)
        nav.addWidget(self.btn_prev)
        nav.addWidget(self.btn_next)
        nav.addWidget(self.view_title, 1)
        self.btn_open = QtWidgets.QPushButton(tr("series.open_in_window"))
        self.btn_open.setToolTip(tr("series.open_in_window_tip"))
        self.btn_open.clicked.connect(lambda: self._open_in_window(self.current))
        self.btn_take = QtWidgets.QPushButton(tr("series.take_from_window"))
        self.btn_take.setToolTip(tr("series.take_from_window_tip"))
        self.btn_take.clicked.connect(self._take_from_window)
        nav.addWidget(self.btn_open)
        nav.addWidget(self.btn_take)
        v.addLayout(nav)
        self.fit_canvas = SpectrumCanvas(w)
        self.fit_canvas.setMinimumHeight(320)
        v.addWidget(self.fit_canvas, 3)
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from matplotlib.figure import Figure
        self.dist_fig = Figure(figsize=(6, 1.8), dpi=100, constrained_layout=True)
        self.dist_canvas = FigureCanvasQTAgg(self.dist_fig)
        self.dist_canvas.setMinimumHeight(150)
        self.dist_canvas.setVisible(False)
        v.addWidget(self.dist_canvas, 1)
        self.fit_info = QtWidgets.QTextBrowser()
        self.fit_info.setOpenExternalLinks(False)
        v.addWidget(self.fit_info, 2)
        QtGui.QShortcut(QtGui.QKeySequence(Qt.Key.Key_PageUp), self,
                        activated=lambda: self._step_view(-1))
        QtGui.QShortcut(QtGui.QKeySequence(Qt.Key.Key_PageDown), self,
                        activated=lambda: self._step_view(1))
        return w

    # ── Ficheros ─────────────────────────────────────────────────────────
    def _start_dir(self) -> str:
        if self.entries:
            return str(self.entries[-1]["path"].parent)
        p = getattr(self.win.file, "path", None)
        return str(Path(p).parent) if p else str(Path.home())

    def add_paths(self, paths) -> None:
        """Añade ficheros (los repetidos no)."""
        have = {e["path"].resolve() for e in self.entries}
        for p in paths:
            p = Path(p)
            if not p.is_file() or p.resolve() in have:
                continue
            if p.suffix.lower() in getattr(self.win, "_NOT_SPECTRUM", ()):
                continue
            have.add(p.resolve())
            self.entries.append({"path": p, "metadata": None, "note": "",
                                 "status": "pending", "result": None, "model": None})
        if self.entries and self.current is None:
            self.current = 0
        self._apply_metadata(quiet=True)
        self._refresh_all()

    def export_data_path(self):
        """Primer fichero de la serie: lo que se guarde se propone en su
        carpeta (``gui.file_dialogs.save_dir``)."""
        return self.entries[0]["path"] if self.entries else None

    def _add_files(self) -> None:
        paths, _ = file_dialogs.get_open_file_names(
            self, tr("batch.add_files"), self._start_dir(), tr("series.file_filter"))
        self.add_paths(sorted(paths))

    def _add_folder(self) -> None:
        d = file_dialogs.get_existing_directory(self, tr("series.add_folder"),
                                                       self._start_dir())
        if d:
            self.add_paths(sorted(p for p in Path(d).iterdir() if p.is_file()))

    def dragEnterEvent(self, event) -> None:  # noqa: N802 (API de Qt)
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802 (API de Qt)
        paths = []
        for url in event.mimeData().urls():
            p = Path(url.toLocalFile())
            paths.extend(sorted(x for x in p.iterdir() if x.is_file()) if p.is_dir() else [p])
        self.add_paths(paths)

    def _selected_rows(self) -> list[int]:
        return sorted({i.row() for i in self.table.selectedIndexes()})

    def _remove_selected(self) -> None:
        self.mark_dirty()
        if self._running:
            return
        for r in reversed(self._selected_rows()):
            if 0 <= r < len(self.entries):
                del self.entries[r]
        self.current = (min(self.current, len(self.entries) - 1)
                        if self.entries and self.current is not None else None)
        self._refresh_all()

    def _move(self, delta: int) -> None:
        self.mark_dirty()
        rows = self._selected_rows()
        if self._running or len(rows) != 1:
            return
        r, t = rows[0], rows[0] + delta
        if not (0 <= t < len(self.entries)):
            return
        self.entries[r], self.entries[t] = self.entries[t], self.entries[r]
        self.current = t
        self._refresh_all()
        self.table.selectRow(t)

    def _sort(self, how: str) -> None:
        self.mark_dirty()
        if self._running:
            return
        cur = self.entries[self.current] if self.current is not None and self.entries else None
        if how == "reverse":
            self.entries.reverse()
        elif how == "name":
            self.entries.sort(key=lambda e: e["path"].name.lower())
        else:
            def key(e):
                m = e.get("metadata")
                return ((0, float(m), "") if isinstance(m, (int, float))
                        else (1, 0.0, str(m or "")))
            self.entries.sort(key=key)
        if cur is not None:
            self.current = self.entries.index(cur)
        self._refresh_all()

    def _on_meta_source(self) -> None:
        self.regex_edit.setEnabled(self.meta_source.currentData() == "name")

    def _apply_metadata(self, quiet: bool = False) -> None:
        """Metadato de cada fichero sin uno puesto a mano: del nombre (con la
        expresión) o la fecha de medida."""
        self.mark_dirty()
        source = self.meta_source.currentData()
        for e in self.entries:
            if e.get("meta_manual"):
                continue
            if source == "date":
                e["metadata"] = self._measurement_date(e["path"])
            else:
                e["metadata"] = extract_metadata(e["path"].name, self.regex_edit.text().strip())
        if not quiet:
            self._refresh_table()
            self._refresh_views()

    def _measurement_date(self, path: Path):
        try:
            from core.spectrum_import import measurement_date
            when, _origin = measurement_date(
                read_series_spectrum(path, self._reading()), path)
        except Exception:
            return None
        if when is None:
            return None
        return when.strftime("%Y-%m-%d %H:%M") if hasattr(when, "hour") else str(when)

    # ── Plantilla ────────────────────────────────────────────────────────
    def _series_model_state(self):
        """El modelo de la ventana para la serie, con su máscara de ajuste:
        la misma para todos los ficheros (se dice en la plantilla y se ve
        sombreada en cada espectro)."""
        return copy.deepcopy(self.win._model_state())

    def series_fit_mask(self) -> list:
        """Máscara de la serie: la de la plantilla (discreta) o la de su
        sesión (distribución)."""
        if self.mode == "distribution":
            ms = (self.template_payload or {}).get("model_state") or {}
            from core.fit_mask import normalize_ranges
            return normalize_ranges(ms.get("fit_mask"))
        return list(getattr(self.template, "fit_mask", None) or [])

    def _take_template_from_window(self, quiet: bool = False) -> None:
        """La plantilla pasa a ser el modelo que hay ahora en la ventana."""
        try:
            self.template = self._series_model_state()
        except Exception:
            self.template = None
        path = getattr(self.win.file, "path", None)
        self.template_source = Path(path).name if path else ""
        # La lectura de los ficheros se fija aquí, con la plantilla: lo que
        # luego se abra en la ventana principal ya no cambia la serie.
        try:
            self.reading = self.win._series_reading()
        except Exception:
            self.reading = None
        self.mode, self.template_payload = "discrete", None
        if getattr(self.win, "is_distribution_mode", False):
            if self._window_dist_is_2d():
                self.template = None
                if not quiet:
                    QtWidgets.QMessageBox.information(self, tr("msg.batch_title"),
                                                      tr("series.dist_2d_unsupported"))
                self._refresh_template_label()
                return
            self.mode = "distribution"
            self.template_payload = self._window_payload()
        if not quiet:
            self.progress.setText(tr("series.template_taken"))
        self._refresh_template_label()

    def _window_dist_is_2d(self) -> bool:
        try:
            from gui.distribution_fit import is_2d_shape
            st = self.win.dist_panel.to_view_state(variable=self.win.dist_variable)
            return bool(is_2d_shape(st.shape))
        except Exception:
            return False

    def _window_payload(self) -> dict:
        """Sesión de la ventana (lo que hace falta para repetir su ajuste de
        distribución en otro fichero), sin las cuentas del espectro."""
        p = copy.deepcopy(self.win._session_payload())
        p["counts"] = None
        return p

    def _dist_template_text(self) -> str:
        p = self.template_payload or {}
        var = {"bhf": "P(BHF)", "quad": "P(ΔEQ)", "delta": "P(IS)"}.get(
            getattr(self.win, "dist_variable", "bhf"), "P(BHF)")
        try:
            from gui.distribution_panel import DistributionPanel
            shape = DistributionPanel.shape_label(
                self.win.dist_panel.to_view_state(variable=self.win.dist_variable).shape)
        except Exception:
            shape = ""
        sharp = self._components_text(self.template) if self.template is not None else "—"
        return tr("series.template_dist", dist=var, shape=shape, sharp=sharp) if p else "—"

    def _reading(self) -> SeriesReading:
        if self.reading is None:
            self.reading = self.win._series_reading()
        return self.reading

    def prepare(self, path: Path):
        """``(vmax, calibración, preparado)`` de un fichero de la serie, con
        la lectura de la serie (no la de lo que haya ahora en la ventana)."""
        return prepare_series_spectrum(path, self._reading(),
                                       self.win._instrument_library())

    def reading_text(self) -> str:
        r = self.reading
        if r is None:
            return ""
        parts = []
        if r.instrument:
            parts.append(tr("series.reading_instrument", name=html.escape(r.instrument)))
        parts.append(tr(f"drive.{r.drive_form}", default=r.drive_form))
        fold = tr(f"fold.{r.fold_mode}", default=r.fold_mode)
        if r.reverse:
            fold += " · " + tr("fold.reverse")
        parts.append(fold)
        if r.vmax is not None:
            vm = f"Vmax {r.vmax:.4f} mm/s"
            if r.instrument:
                vm = tr("series.reading_vmax_instrument", vmax=vm)
            parts.append(vm)
        parts.append(tr("series.reading_pattern", name=html.escape(str(r.sextet_pattern))))
        return tr("series.reading_text", what=" · ".join(parts))

    def _components_text(self, model) -> str:
        if model is None:
            return "—"
        parts = []
        for idx in sorted(model.sextet_enabled):
            if model.sextet_enabled[idx]:
                kind = model.component_kind.get(idx, "Sextete")
                parts.append(f"{tr(f'kind.{kind}', default=kind)} {idx}")
        return ", ".join(parts) or "—"

    def _refresh_template_label(self) -> None:
        if self.template is None:
            self.template_label.setText(tr("series.template_none"))
            return
        src = (tr("series.template_from", name=html.escape(self.template_source))
               if self.template_source else tr("series.template_from_window"))
        what = (self._dist_template_text() if self.mode == "distribution"
                else self._components_text(self.template))
        self.template_label.setText(
            tr("series.template_text", components=html.escape(what),
               source=src)
            + "".join(f"<br><b>{tr('series.template_from_n', n=k + 1)}</b> "
                      f"{html.escape(self._components_text(e['new_template']))}"
                      for k, e in enumerate(self.entries) if e.get("new_template") is not None)
            + (f"<br><span style='color:#64748b'>{self.reading_text()}</span>"
               if self.reading is not None else "")
            + self._mask_template_text())

    def _mask_template_text(self) -> str:
        from core.fit_mask import describe_ranges
        mask = self.series_fit_mask()
        if not mask:
            return ""
        return ("<br><b>" + html.escape(tr("mask.series_note",
                                           ranges=describe_ranges(mask))) + "</b>")

    def _open_first(self) -> None:
        if not self.entries:
            QtWidgets.QMessageBox.information(self, tr("msg.batch_title"),
                                              tr("msg.batch_no_files"))
            return
        self._open_in_window(0)
        self.progress.setText(tr("series.open_first_done", name=self.entries[0]["path"].name))

    # ── Ajuste ───────────────────────────────────────────────────────────
    def _chain_mode(self) -> str:
        return CHAIN_PREVIOUS if self.chain_prev.isChecked() else CHAIN_TEMPLATE

    def _start(self, step: bool, indices: list[int] | None = None) -> None:
        if self._running:
            return
        if not self.entries:
            QtWidgets.QMessageBox.information(self, tr("msg.batch_title"),
                                              tr("msg.batch_no_files"))
            return
        if self.template is None:
            self._take_template_from_window(quiet=True)
            if self.template is None:
                QtWidgets.QMessageBox.information(self, tr("msg.batch_title"),
                                                  tr("series.template_none"))
                return
        if indices is None:
            indices = [i for i, e in enumerate(self.entries)
                       if e["status"] in ("pending", "failed", "review")]
        if not indices:
            self.progress.setText(tr("series.nothing_pending"))
            return
        if self.mode == "distribution" and not self.win.confirm_discard():
            # Cada fichero se ajusta EN la ventana principal: lo que tenga
            # abierto se sustituye.
            return
        self._queue = list(indices)
        self._total = len(indices)
        self._stepping = step
        self._stop = False
        self._running = True
        self._refresh_buttons()
        QtCore.QTimer.singleShot(0, self._run_next)

    def _request_stop(self) -> None:
        self._stop = True
        self._abort = True
        if self._awaiting is not None:
            self._finish(tr("series.stopped"))

    def _run_next(self) -> None:
        if self._stop or not self._queue:
            self._finish(tr("series.stopped") if self._stop else None)
            return
        i = self._queue.pop(0)
        done = self._total - len(self._queue)
        self.progress.setText(tr("progress.batch_step", i=done, n=self._total,
                                 name=self.entries[i]["path"].name))
        self._select(i)
        self._show(i)
        self.fit_entry(i, review=self._stepping)
        self.live_label.setText("")
        if self._stop:
            self._refresh_table()
            self._show(i)
            self._finish(tr("series.stopped"))
            return
        self._refresh_table()
        self._show(i)
        self._refresh_views()
        e = self.entries[i]
        bad = e["status"] == "failed" or (e.get("result") or {}).get("verdict") == "fail"
        if self._stepping and e["status"] == "review":
            self._await(i)
            return
        if bad and self.chk_stop_bad.isChecked():
            self._finish(tr("series.stopped_bad", name=e["path"].name))
            return
        QtCore.QTimer.singleShot(0, self._run_next)

    def _fit_progress(self, i: int, start):
        """Callback del ajuste: atiende la interfaz (la ventana no se queda
        congelada), cuenta iteraciones y rms, dibuja el modelo en curso cada
        poco y corta el ajuste si se ha pulsado «Parar»."""
        name = self.entries[i]["path"].name
        last = {"events": 0.0, "draw": 0.0}

        def cb(info) -> None:
            if self._abort:
                raise FitCancelledError()
            now = time.monotonic()
            if now - last["events"] < 0.08:
                return
            last["events"] = now
            if isinstance(info, dict):
                bits = [tr("series.fitting_now", name=name)]
                if info.get("iteration") is not None:
                    bits.append(tr("series.fit_iteration", n=int(info["iteration"])))
                if info.get("rms") is not None:
                    bits.append(f"rms {float(info['rms']):.4g}")
                self.live_label.setText(" · ".join(bits))
                vals = info.get("best_free_values") or info.get("free_values")
                if (vals is not None and info.get("free_keys")
                        and now - last["draw"] >= 0.4 and self.current == i
                        and self.tabs.currentIndex() == 0):
                    last["draw"] = now
                    self._draw_live(i, start, info["free_keys"], vals)
            QtWidgets.QApplication.processEvents()
            if self._abort:
                raise FitCancelledError()
        return cb

    def _draw_live(self, i: int, start, keys, values) -> None:
        e = self.entries[i]
        if e.get("data") is None:
            return
        live = copy.copy(start)
        live.vars = dict(start.vars)
        live.vars.update({k: float(v) for k, v in zip(keys, values)})
        try:
            v, y, rec = self.curves(dict(e, model=live))
        except Exception:
            return
        self._render(v, y, rec)

    def fit_entry(self, i: int, *, review: bool = False, start=None) -> None:
        """Ajusta el fichero ``i``: desde ``start`` o, si no, desde el anterior
        aceptado (o la plantilla, según la opción). Mientras ajusta, la ventana
        responde y «Parar» corta el ajuste (el fichero queda pendiente)."""
        self.mark_dirty()
        if self.mode == "distribution":
            self._fit_entry_dist(i, review=review, from_window=start is not None)
            return
        e = self.entries[i]
        self._abort = False
        try:
            vmax_file, cal, prep = self.prepare(e["path"])
            reading = self._reading()
            e["data"] = (np.asarray(prep.velocity), np.asarray(prep.y),
                         None if prep.sigma is None else np.asarray(prep.sigma))
            e["calibration"] = cal
            if start is None:
                start, origin, j = series_start(i, self.template, self.entries,
                                                self._chain_mode())
                e["start_from"] = {"origin": origin, "j": j}
            else:
                e["start_from"] = {"origin": "window", "j": None}
            result, fitted = fit_series_spectrum(
                start, velocity=prep.velocity, y_data=prep.y, sigma_data=prep.sigma,
                counts=prep.counts, norm_factor=prep.norm, center=prep.center,
                vmax=vmax_file if vmax_file is not None else reading.vmax,
                sigma_vmax=reading.sigma_vmax,
                progress_cb=self._fit_progress(i, start),
                previous=previous_result(i, self.entries))
            e.update(result=result, model=fitted, error=None,
                     status="review" if review else "ok")
        except FitCancelledError:
            e.update(status="pending" if e.get("result") is None else e["status"])
            self._stop = True
        except Exception as exc:
            e.update(result=None, error=f"{type(exc).__name__}: {exc}", status="failed")

    # ── Distribuciones (en la ventana principal) ────────────────────────
    def _dist_start(self, i: int):
        """Sesión de partida: la del anterior aceptado (sus globales y
        nítidos ajustados) o la de la plantilla."""
        if self._chain_mode() == CHAIN_PREVIOUS:
            for j in range(i - 1, -1, -1):
                e = self.entries[j]
                if e["status"] == "ok" and e.get("payload"):
                    return e["payload"], "previous", j
        return self.template_payload, "template", None

    def _run_window_dist_fit(self):
        """Ajuste de distribución de la ventana, sin abrir su ventana de la
        distribución. Devuelve el resultado o ``None`` si se canceló."""
        win = self.win
        before = win.runtime_results.distribution_result
        win._series_quiet = True
        try:
            win.on_fit_distribution()
        finally:
            win._series_quiet = False
        res = win.runtime_results.distribution_result
        return None if (res is None or res is before) else res

    def _fit_entry_dist(self, i: int, *, review: bool = False,
                        from_window: bool = False) -> None:
        """Ajuste de distribución del fichero ``i`` con el ajuste de la
        ventana principal: se abre allí con la sesión de partida, se ajusta
        (con su diálogo de progreso y su «Cancelar») y se recoge el resultado."""
        e = self.entries[i]
        win = self.win
        try:
            if not from_window:
                start, origin, j = self._dist_start(i)
                payload = copy.deepcopy(start)
                payload.update(file_path=str(e["path"]), file_name=e["path"].name,
                               counts=None)
                win._apply_session_payload(payload)
                e["start_from"] = {"origin": origin, "j": j}
            else:
                e["start_from"] = {"origin": "window", "j": None}
            res = self._run_window_dist_fit()
            if res is None:
                if e["status"] not in ("ok", "review"):
                    e["status"] = "pending"
                self._stop = True
                return
            e.update(result=self._dist_result(res), payload=self._window_payload(),
                     model=None, kind="distribution", error=None, data=None,
                     status="review" if review else "ok")
            win.mark_saved()
        except Exception as exc:
            e.update(result=None, error=f"{type(exc).__name__}: {exc}", status="failed")

    def _dist_result(self, res) -> dict:
        """Lo que la serie guarda de un ajuste de distribución: magnitudes con
        su σ (las del panel de resultados), bondad, diagnóstico y las curvas
        (datos, modelo, subespectros y P) para verlo sin volver a ajustar."""
        from core.fit_diagnostics import diagnose_distribution, verdict
        win = self.win
        resumen = win._distribution_summary(res)
        gv = getattr(res, "global_values", None) or {}
        checks = diagnose_distribution(res, resumen, outer=gv.get("outer"),
                                       budget_exhausted=bool(gv.get("budget_exhausted")))
        values, errors = win._distribution_values(res, resumen,
                                                  getattr(win, "dist_pair", ("bhf", "quad")))

        def num(x):
            try:
                x = float(x)
            except (TypeError, ValueError):
                return None
            return x if np.isfinite(x) else None
        values = {k: num(x) for k, x in values.items() if num(x) is not None}
        errors = {k: num(x) for k, x in errors.items() if num(x) is not None}
        gui = win.runtime_results.gui_result
        comps = []
        render = getattr(gui, "render", None)
        for idx, lbl, yy in (getattr(render, "components", None) or []):
            comps.append([int(idx), str(lbl), np.asarray(yy, float).tolist()])
        p_sigma = getattr(res, "probability_sigma", None)
        curves = {
            "v": np.asarray(win.file.velocity, float).tolist(),
            "y": np.asarray(win.file.y_data, float).tolist(),
            "model": np.asarray(res.fitted_curve, float).tolist(),
            "components": comps,
            "x": np.asarray(res.bhf_centers, float).tolist(),
            "p": np.asarray(res.probability, float).tolist(),
            "p_sigma": None if p_sigma is None else np.asarray(p_sigma, float).tolist(),
            "variable": resumen.get("variable", "bhf"),
        }
        return {
            "values": values, "errors": errors,
            "stats": {k: float(x) for k, x in resumen["goodness"].items()
                      if k in ("chi2", "red_chi2", "dof", "aic", "bic", "n_params",
                               "n_masked", "n_channels")},
            "free_keys": list(values), "verdict": verdict(checks),
            "diagnostics": [
                {"check": c.key, "status": c.status, "title": c.title, "value": c.value,
                 "threshold": c.threshold, "meaning": c.meaning, "action": c.action}
                for c in checks],
            "areas": None, "area_errors": None, "success": bool(res.success),
            "curves": curves,
        }

    def _await(self, i: int) -> None:
        self._awaiting = i
        e = self.entries[i]
        res = e.get("result") or {}
        v = res.get("verdict", "ok")
        self.review_label.setText(tr(
            "series.review_question", name=html.escape(e["path"].name),
            mark=_VERDICT_MARK.get(v, ""), verdict=tr(f"series.verdict_{v}")))
        self._refresh_buttons()
        self.btn_accept.setFocus()

    def _continue_after_review(self) -> None:
        self._awaiting = None
        self._refresh_table()
        self._refresh_views()
        self._refresh_buttons()
        QtCore.QTimer.singleShot(0, self._run_next)

    def _accept_current(self) -> None:
        self.mark_dirty()
        if self._awaiting is None:
            return
        self.entries[self._awaiting]["status"] = "ok"
        self._continue_after_review()

    def _reject_current(self) -> None:
        self.mark_dirty()
        if self._awaiting is None:
            return
        self.entries[self._awaiting]["status"] = "rejected"
        self._continue_after_review()

    def _finish(self, message: str | None = None) -> None:
        if self._awaiting is not None:
            # Parado mientras se revisaba: ese ajuste queda «por revisar».
            self._awaiting = None
        self._running = False
        self._queue = []
        counts = {s: sum(1 for e in self.entries if e["status"] == s)
                  for s in ("ok", "review", "failed", "rejected", "pending")}
        summary = tr("series.summary", **counts, n=len(self.entries))
        self.progress.setText((message + " " if message else "") + summary)
        self._refresh_all()

    # ── Ida y vuelta con la ventana principal ────────────────────────────
    def _open_in_window(self, i: int | None) -> None:
        """Abre el fichero ``i`` en la ventana principal, con su modelo
        ajustado si lo tiene (si no, con el modelo que haya allí)."""
        if i is None or not (0 <= i < len(self.entries)):
            return
        e = self.entries[i]
        win = self.win
        try:
            if e.get("kind") == "distribution" and e.get("payload"):
                payload = copy.deepcopy(e["payload"])
                payload.update(file_path=str(e["path"]), file_name=e["path"].name,
                               counts=None)
                win._apply_session_payload(payload)
                # Se repite su ajuste para que la ventana lo enseñe (mismo
                # punto de partida: mismo resultado).
                self._run_window_dist_fit()
                win.mark_saved()
            elif e.get("model") is not None:
                payload = win._session_payload()
                payload["file_path"] = str(e["path"])
                payload["file_name"] = e["path"].name
                payload["counts"] = None
                payload["model_state"] = e["model"].to_model_state_dict()
                win._apply_session_payload(payload)
                win._refresh_plot()
            else:
                win._open_spectrum(e["path"], ask=False)
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, tr("msg.batch_title"),
                                          f"{type(exc).__name__}: {exc}")
            return
        win.raise_()
        win.activateWindow()
        self._refresh_buttons()

    def _window_has(self, i: int | None) -> bool:
        if i is None or not (0 <= i < len(self.entries)):
            return False
        p = getattr(self.win.file, "path", None)
        try:
            return p is not None and Path(p).resolve() == self.entries[i]["path"].resolve()
        except OSError:
            return False

    def _take_from_window(self) -> None:
        """Vuelve a ajustar el fichero visto partiendo del modelo que hay en la
        ventana (lo que se haya retocado allí: componentes, fijos, valores)."""
        i = self._awaiting if self._awaiting is not None else self.current
        if not self._window_has(i):
            QtWidgets.QMessageBox.information(
                self, tr("msg.batch_title"),
                tr("series.window_other_file", name=self.entries[i]["path"].name
                   if i is not None and i < len(self.entries) else "—"))
            return
        start = self._series_model_state()
        was_running = self._running
        self._running = True
        self._refresh_buttons()
        try:
            self.fit_entry(i, review=self._awaiting == i, start=start)
        finally:
            self._running = was_running
            self._stop = False
            self.live_label.setText("")
            self._refresh_buttons()
        e = self.entries[i]
        if e["status"] == "review" and self._awaiting != i:
            e["status"] = "ok"
        self.progress.setText(tr("series.taken_from_window", name=e["path"].name))
        if self._awaiting == i:
            self._await(i)
        self._refresh_table()
        self._show(i)
        self._refresh_views()

    # ── Vista ────────────────────────────────────────────────────────────
    def _select(self, i: int) -> None:
        self.current = i
        self._filling = True
        try:
            self.table.selectRow(i)
        finally:
            self._filling = False

    def _on_selection(self) -> None:
        if self._filling:
            return
        rows = self._selected_rows()
        if rows:
            self.current = rows[0]
            self._show(self.current)
            self._refresh_buttons()
            self._refresh_views()

    def _step_view(self, delta: int) -> None:
        if not self.entries:
            return
        i = 0 if self.current is None else self.current + delta
        i = max(0, min(len(self.entries) - 1, i))
        self._select(i)
        self._show(i)
        self._refresh_buttons()

    def _ensure_data(self, e: dict) -> bool:
        if e.get("data") is not None:
            return True
        c = (e.get("result") or {}).get("curves")
        if c:
            e["data"] = (np.asarray(c["v"]), np.asarray(c["y"]), None)
            return True
        try:
            _vmax, _cal, prep = self.prepare(e["path"])
        except Exception:
            return False
        e["data"] = (np.asarray(prep.velocity), np.asarray(prep.y), None)
        return True

    def curves(self, e: dict):
        """Datos, modelo, subespectros y residuo de un fichero ajustado."""
        c = (e.get("result") or {}).get("curves")
        if c:
            # Distribución: las curvas que dio su ajuste (en los puntos).
            v, y, model = (np.asarray(c[k], float) for k in ("v", "y", "model"))
            comps = [SimpleNamespace(idx=int(idx), kind=str(lbl), y=np.asarray(yy, float))
                     for idx, lbl, yy in c.get("components") or []]
            return v, y, SimpleNamespace(model_dense=model, model_v=v,
                                         residual=y - model, components=comps)
        from core.constants import isotope, sextet_pattern
        from core.fit_engine import Component
        from core.reconstruction import reconstruct_discrete_model
        model = e.get("model")
        if model is None or not self._ensure_data(e):
            return None
        v, y, _s = e["data"]
        comps = [Component(idx=idx, enabled=bool(model.sextet_enabled.get(idx)),
                           kind=model.component_kind.get(idx, "Sextete"),
                           intensity_mode=model.intensity_mode.get(idx, "free"),
                           quad_treatment=model.quad_treatment.get(idx, "1st_order"))
                 for idx in sorted(model.sextet_enabled)]
        with isotope(model.isotope), sextet_pattern(model.sextet_pattern):
            rec = reconstruct_discrete_model(
                v, y, dict(model.vars), comps, model.constraints,
                absorber_model=model.absorber_model,
                line_profile_kind=model.line_profile,
                voigt_sigma=float(model.vars.get("voigt_sigma", 0.05)))
        return v, y, rec

    def _style(self) -> dict:
        from core.plot_styles import get_style
        return get_style(getattr(self.win, "plot_style_name", "classic"))

    def _show(self, i: int | None) -> None:
        if i is None or not (0 <= i < len(self.entries)):
            self.view_title.setText(tr("series.nothing_to_show"))
            self.fit_canvas.fig.clf()
            self.fit_canvas.draw_idle()
            self.fit_info.setHtml("")
            return
        self.current = i
        e = self.entries[i]
        meta = _meta_text(e.get("metadata"))
        self.view_title.setText(
            f"<b>{html.escape(e['path'].name)}</b>"
            + (f" · {html.escape(meta)}" if meta else "")
            + f" · {i + 1}/{len(self.entries)} · {tr('series.status_' + e['status'])}")
        drawn = False
        try:
            c = self.curves(e)
        except Exception:
            c = None
        if c is not None:
            v, y, rec = c
            self._render(v, y, rec)
            drawn = True
        elif self._ensure_data(e):
            v, y, _s = e["data"]
            self._render(v, y, None)
            drawn = True
        if not drawn:
            self.fit_canvas.fig.clf()
            self.fit_canvas.draw_idle()
        self._draw_entry_distribution(e)
        self.fit_info.setHtml(self._info_html(e))

    def _draw_entry_distribution(self, e: dict) -> None:
        c = (e.get("result") or {}).get("curves")
        show = bool(c and c.get("x"))
        self.dist_canvas.setVisible(show or self.mode == "distribution")
        fig = self.dist_fig
        fig.clf()
        if show:
            ax = fig.add_subplot(1, 1, 1)
            x, p = np.asarray(c["x"], float), np.asarray(c["p"], float)
            if c.get("p_sigma"):
                ps = np.asarray(c["p_sigma"], float)
                ax.fill_between(x, p - ps, p + ps, step="mid", color="#2563eb", alpha=0.2, lw=0)
            ax.step(x, p, where="mid", color="#2563eb", lw=1.4)
            var = c.get("variable", "bhf")
            ax.set_xlabel({"bhf": "BHF (T)", "quad": "ΔEQ (mm/s)",
                           "delta": "IS (mm/s)"}.get(var, var), fontsize=8)
            ax.set_ylabel("P", fontsize=8)
            ax.tick_params(labelsize=7)
            ax.grid(True, alpha=0.25)
        self.dist_canvas.draw_idle()

    def _render(self, v, y, rec) -> None:
        canvas = self.fit_canvas
        canvas.last_render = None
        if rec is None:
            canvas.render(v, y, None, None, style=self._style(), show_residual=False,
                          style_name=getattr(self.win, "plot_style_name", None))
            return
        comps = [(c.idx, c.kind, c.y) for c in rec.components]
        canvas.render(v, y, rec.model_dense, comps, style=self._style(),
                      model_v=rec.model_v, residual=rec.residual,
                      style_name=getattr(self.win, "plot_style_name", None),
                      component_colors=self._component_colors())
        mask = self.series_fit_mask()
        if mask:
            from gui.fit_mask_ui import draw_mask_spans
            draw_mask_spans(canvas, mask)
            canvas.draw_idle()

    def delta_offset(self) -> float:
        """Lo que se resta a δ para mostrarlo como en los paneles: el δ(α-Fe)
        de la calibración si está activo «δ respecto al α-Fe»; si no, 0."""
        try:
            off, _state = self.win.delta_reference()
            return float(off)
        except Exception:
            return 0.0

    def _param_label(self, key: str) -> str:
        try:
            return self.win._param_display_name(key)
        except Exception:
            return key

    def _info_html(self, e: dict) -> str:
        """Resumen legible del ajuste de un fichero: χ²ᵣ, diagnóstico con lo
        que falla y los parámetros de cada componente con sus áreas."""
        if e["status"] == "failed":
            return (f"<p style='color:#b91c1c'><b>{tr('series.status_failed')}</b>: "
                    f"{html.escape(str(e.get('error') or ''))}</p>")
        res = e.get("result")
        if not res:
            return f"<p>{tr('series.not_fitted')}</p>"
        stats = res.get("stats") or {}
        v = res.get("verdict", "ok")
        out = [f"<p><b>χ²ᵣ = {_fmt(stats.get('red_chi2'))}</b> · "
               f"<span style='color:{_VERDICT_COLOR.get(v, '#000')}'><b>"
               f"{_VERDICT_MARK.get(v, '')} {tr(f'series.verdict_{v}')}</b></span></p>"]
        from gui.fit_mask_ui import mask_result_note
        nota = mask_result_note(stats)
        if nota:
            out.append(f"<p style='color:#64748b'>{html.escape(nota)}</p>")
        bad = [d for d in res.get("diagnostics") or [] if d.get("status") in ("warn", "fail")]
        if bad:
            out.append("<ul style='margin-top:0'>")
            for d in bad:
                mark = "✗" if d["status"] == "fail" else "⚠"
                act = f"<br><i>→ {html.escape(d['action'])}</i>" if d.get("action") else ""
                if str(d.get("check", "")).startswith("series_") and d.get("meaning"):
                    act = f"<br>{html.escape(d['meaning'])}" + act
                out.append(f"<li>{mark} <b>{html.escape(d['title'])}</b>: "
                           f"{html.escape(str(d['value']))} "
                           f"({tr('series.threshold')}: {html.escape(str(d['threshold']))}){act}</li>")
            out.append("</ul>")
        origin = self._origin_text(e)
        if origin:
            out.append(f"<p style='color:#64748b'>{origin}</p>")
        out.append(self._params_table(e))
        return "".join(out)

    def _origin_text(self, e: dict) -> str:
        sf = e.get("start_from") or {}
        o, j = sf.get("origin"), sf.get("j")
        if o == "previous" and j is not None and j < len(self.entries):
            return tr("series.from_previous", n=j + 1,
                      name=html.escape(self.entries[j]["path"].name))
        if o == "new_template" and j is not None:
            return tr("series.from_new_template", n=j + 1)
        if o == "template":
            return tr("series.from_template")
        if o == "window":
            return tr("series.from_window")
        return ""

    def _params_table(self, e: dict) -> str:
        head, rows = self.params_rows(e)
        if not rows:
            return ""
        return ("<table cellspacing='0' cellpadding='3' border='1' "
                "style='border-collapse:collapse;border-color:#cbd5e1'><tr>"
                + "".join(f"<th>{html.escape(h)}</th>" for h in head) + "</tr>"
                + "".join("<tr>" + "".join(
                    f"<td{' align=right' if c else ''}>{html.escape(x)}</td>"
                    for c, x in enumerate(r)) + "</tr>" for r in rows)
                + "</table>")

    def params_rows(self, e: dict) -> tuple[list[str], list[list[str]]]:
        """Parámetros de un ajuste como tabla (cabecera, filas de texto): una
        fila por componente (δ, ΔEQ, BHF, Γ y área) o, en una distribución,
        una por magnitud. La usan la pestaña Ajuste y el informe PDF."""
        res, model = e.get("result") or {}, e.get("model")
        if e.get("kind") == "distribution":
            vals, errs = res.get("values") or {}, res.get("errors") or {}
            return ["", tr("series.value")], [
                [str(k), _fmt(x, 4) + (f" ± {float(errs[k]):.2g}" if errs.get(k) else "")]
                for k, x in vals.items()]
        if model is None:
            return [], []
        vals, errs = res.get("values") or {}, res.get("errors") or {}
        areas = {int(k): x for k, x in (res.get("areas") or {}).items()}
        aerr = {int(k): x for k, x in (res.get("area_errors") or {}).items()}
        free = set(res.get("free_keys") or [])
        names = ("delta", "quad", "bhf", "gamma1")
        head = [""] + [self._param_label("s1_" + n).split(" · ")[0] for n in names] \
            + [tr("series.area")]
        from core.params import relevant_params
        # δ en la referencia de los paneles (Vista › δ respecto al α-Fe).
        d_off = self.delta_offset()
        rows = []
        for idx in sorted(model.sextet_enabled):
            if not model.sextet_enabled[idx]:
                continue
            kind = model.component_kind.get(idx, "Sextete")
            try:
                used = relevant_params(kind, model.intensity_mode.get(idx, "free"),
                                       model.quad_treatment.get(idx, "1st_order"))
            except Exception:
                used = set(names)
            cells = []
            for n in names:
                k = f"s{idx}_{n}"
                x = vals.get(k, model.vars.get(k))
                if n == "delta" and x is not None:
                    x = float(x) - d_off
                if n not in used:
                    cells.append("—")
                elif k in free and errs.get(k):
                    cells.append(f"{_fmt(x)} ± {_fmt(errs[k])}")
                elif k in free:
                    cells.append(_fmt(x))
                else:
                    cells.append(f"{_fmt(x)} ({tr('series.fixed')})")
            area = (f"{areas[idx]:.1f} ± {aerr[idx]:.1f}" if idx in areas and idx in aerr
                    else (f"{areas[idx]:.1f}" if idx in areas else "—"))
            rows.append([f"{idx} · {tr(f'kind.{kind}', default=kind)}"] + cells + [area])
        return head, rows

    # ── Tabla y botones ──────────────────────────────────────────────────
    def _refresh_all(self) -> None:
        self._refresh_template_label()
        self._refresh_table()
        self._refresh_buttons()
        self._show(self.current)
        self._refresh_views()

    def _refresh_table(self) -> None:
        self._filling = True
        try:
            self.table.setRowCount(len(self.entries))
            for i, e in enumerate(self.entries):
                # Un pendiente (p. ej. a la espera de ajustarse de nuevo) no
                # enseña el resultado que tuvo.
                res = (e.get("result") or {}) if e["status"] != "pending" else {}
                v = res.get("verdict")
                cells = [
                    (str(i + 1) + (" ▸" if e.get("new_template") is not None else ""), False),
                    (e["path"].name, False),
                    (_meta_text(e.get("metadata")), True),
                    (tr(f"series.status_{e['status']}"), False),
                    (_fmt((res.get("stats") or {}).get("red_chi2")) if res else "", False),
                    ((_VERDICT_MARK.get(v, "") + " " + tr(f"series.verdict_{v}")) if v else "",
                     False),
                    (e.get("note", ""), True),
                ]
                for c, (text, editable) in enumerate(cells):
                    item = QtWidgets.QTableWidgetItem(text)
                    flags = item.flags()
                    if not editable:
                        flags &= ~Qt.ItemFlag.ItemIsEditable
                    item.setFlags(flags)
                    if c == COL_DIAG and v:
                        item.setForeground(QtGui.QColor(_VERDICT_COLOR[v]))
                        bad = [d["title"] for d in res.get("diagnostics") or []
                               if d.get("status") in ("warn", "fail")]
                        if bad:
                            item.setToolTip("\n".join(bad))
                    if c == COL_FILE:
                        item.setToolTip(str(e["path"]))
                        if e.get("error"):
                            item.setToolTip(f"{e['path']}\n{e['error']}")
                    if c == COL_STATUS and e["status"] in ("failed", "rejected"):
                        item.setForeground(QtGui.QColor("#b91c1c"))
                    self.table.setItem(i, c, item)
            if self.current is not None and self.current < len(self.entries):
                self.table.selectRow(self.current)
        finally:
            self._filling = False

    def _on_item_changed(self, item) -> None:
        if self._filling:
            return
        self.mark_dirty()
        r, c = item.row(), item.column()
        if not (0 <= r < len(self.entries)):
            return
        if c == COL_META:
            self.entries[r]["metadata"] = _parse_meta(item.text())
            self.entries[r]["meta_manual"] = True
        elif c == COL_NOTE:
            self.entries[r]["note"] = item.text()
        self._refresh_views()

    def _refresh_buttons(self) -> None:
        running = self._running
        awaiting = self._awaiting is not None
        for w in (self.btn_add, self.btn_add_dir, self.btn_rm, self.btn_up, self.btn_down,
                  self.btn_sort, self.btn_meta, self.btn_take_tpl, self.btn_open_first,
                  self.chain_prev, self.chain_tpl):
            w.setEnabled(not running)
        self.btn_load.setEnabled(not running)
        self.btn_save.setEnabled(not running and bool(self.entries))
        self.btn_tsv.setEnabled(not running and any(e.get("result") for e in self.entries))
        self.btn_pdf.setEnabled(not running and any(e.get("result") for e in self.entries))
        self.btn_step.setEnabled(not running and bool(self.entries))
        self.btn_all.setEnabled(not running and bool(self.entries))
        self.btn_stop.setEnabled(running)
        self.table.setEditTriggers(
            QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers if running else
            QtWidgets.QAbstractItemView.EditTrigger.DoubleClicked
            | QtWidgets.QAbstractItemView.EditTrigger.EditKeyPressed)
        self.review_box.setVisible(awaiting)
        has = self.current is not None and 0 <= self.current < len(self.entries)
        self.btn_prev.setEnabled(has and self.current > 0)
        self.btn_next.setEnabled(has and self.current < len(self.entries) - 1)
        self.btn_open.setEnabled(has and (not running or awaiting))
        self.btn_take.setEnabled(has and (not running or awaiting)
                                 and (self.entries[self.current].get("model") is not None
                                      or self.entries[self.current].get("payload") is not None
                                      or self._window_has(self.current)))

    # ── Todos los espectros ─────────────────────────────────────────────
    def _build_all_tab(self) -> QtWidgets.QWidget:
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from matplotlib.figure import Figure
        w = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(w)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel(tr("series.all_layout")))
        self.all_mode = QtWidgets.QComboBox()
        self.all_mode.addItem(tr("series.all_grid"), "grid")
        self.all_mode.addItem(tr("series.all_cascade"), "cascade")
        self.all_mode.addItem(tr("series.all_distributions"), "dist")
        self.all_mode.currentIndexChanged.connect(self._on_all_mode)
        row.addWidget(self.all_mode)
        self.all_components = QtWidgets.QCheckBox(tr("series.show_components"))
        self.all_components.setChecked(True)
        self.all_components.toggled.connect(lambda _b: self._refresh_views())
        row.addWidget(self.all_components)
        row.addStretch(1)
        btn = QtWidgets.QPushButton(tr("series.save_figure"))
        btn.clicked.connect(lambda: self._save_figure(self.all_fig))
        row.addWidget(btn)
        v.addLayout(row)
        hint = QtWidgets.QLabel(tr("series.all_hint"))
        hint.setStyleSheet("color: palette(mid);")
        v.addWidget(hint)
        self.all_fig = Figure(figsize=(8, 6), dpi=100, constrained_layout=True)
        self.all_canvas = FigureCanvasQTAgg(self.all_fig)
        self.all_canvas.mpl_connect("button_press_event", self._on_all_click)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.all_canvas)
        self.all_scroll = scroll
        v.addWidget(scroll, 1)
        self._all_axes: dict = {}
        return w

    def _on_all_mode(self) -> None:
        self.all_components.setEnabled(self.all_mode.currentData() == "grid")
        self._refresh_views()

    def _shown_entries(self) -> list[int]:
        """Ficheros con datos que se pueden dibujar (los descartados no)."""
        return [i for i, e in enumerate(self.entries) if e["status"] != "rejected"]

    def _draw_all(self) -> None:
        fig = self.all_fig
        fig.clf()
        self._all_axes = {}
        idxs = self._shown_entries()
        s = self._style()
        if not idxs:
            self.all_canvas.draw_idle()
            return
        comps_on = self.all_components.isChecked()
        colors = self._component_colors()
        if self.all_mode.currentData() == "dist":
            self._draw_all_distributions(fig, idxs)
            self.all_canvas.draw_idle()
            return
        if self.all_mode.currentData() == "grid":
            n = len(idxs)
            ncols = int(np.ceil(np.sqrt(n))) if n > 2 else n
            nrows = int(np.ceil(n / ncols))
            self.all_canvas.setMinimumHeight(max(380, 210 * nrows))
            for k, i in enumerate(idxs):
                ax = fig.add_subplot(nrows, ncols, k + 1)
                self._all_axes[ax] = i
                self._draw_small(ax, i, s, colors, comps_on)
        else:
            self.all_canvas.setMinimumHeight(max(380, 70 * len(idxs) + 120))
            self.draw_cascade(fig.add_subplot(1, 1, 1), idxs)
        self.all_canvas.draw_idle()

    def draw_cascade(self, ax, idxs: list[int]) -> None:
        """Espectros y modelos desplazados, de arriba abajo en el orden de la
        tabla (pestaña Todos e informe PDF)."""
        s = self._style()
        offset = 0.0
        for i in idxs:
            e = self.entries[i]
            if not self._ensure_data(e):
                continue
            c = None
            try:
                c = self.curves(e)
            except Exception:
                pass
            v_, y_, _s = e["data"]
            depth = float(np.nanmax(y_) - np.nanmin(y_)) or 0.05
            ax.plot(v_, y_ - offset, ".", ms=2, color=s.get("data", "#2563eb"), alpha=0.6)
            if c is not None:
                _v, _y, rec = c
                mv = rec.model_v if rec.model_v is not None else v_
                ax.plot(mv, rec.model_dense - offset, "-", lw=1.2,
                        color=s.get("model", "#dc2626"))
            label = e["path"].stem
            meta = _meta_text(e.get("metadata"))
            ax.annotate(meta or label, xy=(1.0, float(np.nanmedian(y_)) - offset),
                        xycoords=("axes fraction", "data"), xytext=(4, 0),
                        textcoords="offset points", va="center", fontsize=8,
                        color=self._entry_color(e))
            offset += depth * 1.15
        ax.set_yticks([])
        ax.set_xlabel(tr("plot.velocity_xlabel"))
        ax.set_title(tr("series.cascade_title"), fontsize=10)
        ax.grid(True, alpha=0.25)

    def _draw_all_distributions(self, fig, idxs) -> None:
        n = sum(1 for i in idxs if ((self.entries[i].get("result") or {}).get("curves") or {}).get("x"))
        self.all_canvas.setMinimumHeight(max(380, 60 * n + 120))
        self.draw_distributions(fig.add_subplot(1, 1, 1), idxs)

    def draw_distributions(self, ax, idxs) -> None:
        """P(x) de cada fichero, desplazadas en vertical (de arriba abajo en el
        orden de la tabla), con su metadato y su banda de σ si la hay
        (pestaña Todos e informe PDF)."""
        rows = [(i, (self.entries[i].get("result") or {}).get("curves")) for i in idxs]
        rows = [(i, c) for i, c in rows if c and c.get("x")]
        if not rows:
            ax.text(0.5, 0.5, tr("series.no_distributions"), ha="center", va="center",
                    transform=ax.transAxes, color="#64748b")
            ax.set_axis_off()
            return
        peak = max(float(np.nanmax(c["p"])) for _i, c in rows) or 1.0
        cmap = __import__("matplotlib").colormaps["viridis"]
        for k, (i, c) in enumerate(rows):
            e = self.entries[i]
            x, p = np.asarray(c["x"], float), np.asarray(c["p"], float)
            off = -k * peak * 1.15
            col = cmap(0.1 + 0.8 * k / max(1, len(rows) - 1))
            if c.get("p_sigma"):
                ps = np.asarray(c["p_sigma"], float)
                ax.fill_between(x, p - ps + off, p + ps + off, color=col, alpha=0.2, lw=0)
            ax.step(x, p + off, where="mid", color=col, lw=1.3)
            if ax.figure is self.all_fig:
                self._all_axes.setdefault(ax, i)
            meta = _meta_text(e.get("metadata"))
            ax.annotate(meta or e["path"].stem, xy=(1.0, off), xycoords=("axes fraction", "data"),
                        xytext=(4, 2), textcoords="offset points", fontsize=8,
                        color=self._entry_color(e))
        var = rows[0][1].get("variable", "bhf")
        ax.set_xlabel({"bhf": "BHF (T)", "quad": "ΔEQ (mm/s)", "delta": "IS (mm/s)"}.get(var, var))
        ax.set_yticks([])
        ax.set_title(tr("series.dist_cascade_title"), fontsize=10)
        ax.grid(True, alpha=0.25)

    def _entry_color(self, e: dict) -> str:
        v = (e.get("result") or {}).get("verdict")
        return _VERDICT_COLOR.get(v, "#334155") if v != "ok" else "#334155"

    def _component_colors(self) -> dict:
        """Colores elegidos a mano en las componentes de la ventana."""
        f = getattr(self.win, "component_colors", None)
        return f() if callable(f) else {}

    def _draw_small(self, ax, i: int, s: dict, colors: dict, comps_on: bool) -> None:
        e = self.entries[i]
        ax.tick_params(labelsize=7)
        ax.grid(True, alpha=0.25)
        if not self._ensure_data(e):
            ax.set_title(e["path"].name, fontsize=8)
            return
        v_, y_, _s = e["data"]
        ax.plot(v_, y_, ".", ms=1.6, color=s.get("data", "#2563eb"), alpha=0.6)
        c = None
        try:
            c = self.curves(e)
        except Exception:
            pass
        if c is not None:
            _v, _y, rec = c
            mv = rec.model_v if rec.model_v is not None else v_
            if comps_on:
                for comp in rec.components:
                    col, ls = component_style(s, comp.idx, colors)
                    ax.plot(mv, comp.y, linestyle=ls, lw=0.8, alpha=0.8, color=col)
            ax.plot(mv, rec.model_dense, "-", lw=1.1, color=s.get("model", "#dc2626"))
        res = e.get("result") or {}
        v = res.get("verdict")
        mark = _VERDICT_MARK.get(v, "") if v else ""
        chi = (res.get("stats") or {}).get("red_chi2")
        meta = _meta_text(e.get("metadata"))
        title = f"{mark} {e['path'].stem}" + (f" · {meta}" if meta else "")
        if chi is not None:
            title += f"\nχ²ᵣ {chi:.2f}"
        ax.set_title(title.strip(), fontsize=8, color=self._entry_color(e))
        if i == self.current:
            for sp in ax.spines.values():
                sp.set_color("#2563eb")
                sp.set_linewidth(2)

    def _on_all_click(self, event) -> None:
        i = None
        if event.inaxes in self._all_axes:
            i = self._all_axes[event.inaxes]
        if i is None:
            return
        self._goto(i)

    def _goto(self, i: int) -> None:
        """Muestra el fichero ``i`` en la pestaña Ajuste."""
        self._select(i)
        self._show(i)
        self._refresh_buttons()
        self.tabs.setCurrentIndex(0)

    # ── Evolución de los parámetros ─────────────────────────────────────
    def _build_evolution_tab(self) -> QtWidgets.QWidget:
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from matplotlib.figure import Figure
        w = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(w)
        side = QtWidgets.QVBoxLayout()
        side.addWidget(QtWidgets.QLabel(tr("series.evo_params")))
        self.evo_list = QtWidgets.QListWidget()
        self.evo_list.setMaximumWidth(260)
        self.evo_list.itemChanged.connect(lambda _it: self._draw_evolution())
        side.addWidget(self.evo_list, 1)
        side.addWidget(QtWidgets.QLabel(tr("series.evo_x")))
        self.evo_x = QtWidgets.QComboBox()
        self.evo_x.addItem(tr("series.evo_x_meta"), "meta")
        self.evo_x.addItem(tr("series.evo_x_order"), "order")
        self.evo_x.currentIndexChanged.connect(lambda _i: self._draw_evolution())
        side.addWidget(self.evo_x)
        self.evo_review = QtWidgets.QCheckBox(tr("series.evo_include_review"))
        self.evo_review.setToolTip(tr("series.evo_include_review_tip"))
        self.evo_review.setChecked(True)
        self.evo_review.toggled.connect(lambda _b: self._draw_evolution())
        side.addWidget(self.evo_review)
        b1 = QtWidgets.QPushButton(tr("series.save_figure"))
        b1.clicked.connect(lambda: self._save_figure(self.evo_fig))
        b2 = QtWidgets.QPushButton(tr("series.save_evolution_data"))
        b2.clicked.connect(self._save_evolution_data)
        side.addWidget(b1)
        side.addWidget(b2)
        h.addLayout(side)
        right = QtWidgets.QVBoxLayout()
        hint = QtWidgets.QLabel(tr("series.evo_hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: palette(mid);")
        right.addWidget(hint)
        self.evo_fig = Figure(figsize=(7, 6), dpi=100, constrained_layout=True)
        self.evo_canvas = FigureCanvasQTAgg(self.evo_fig)
        self.evo_canvas.mpl_connect("pick_event", self._on_evo_pick)
        right.addWidget(self.evo_canvas, 1)
        h.addLayout(right, 1)
        self._evo_keys_known: list[str] = []
        return w

    def evolution_rows(self) -> list[tuple[int, dict]]:
        """(índice, resultado) de los ficheros que entran en la evolución:
        aceptados y, si se marca, los que están por revisar."""
        ok = {"ok", "review"} if self.evo_review.isChecked() else {"ok"}
        return [(i, e["result"]) for i, e in enumerate(self.entries)
                if e["status"] in ok and e.get("result")]

    def key_label(self, key: str) -> str:
        """Nombre legible de una magnitud de la evolución."""
        if key == "red_chi2":
            return "χ²ᵣ"
        if key.startswith("area_s"):
            idx = key[len("area_s"):]
            return tr("series.area_of", idx=idx)
        return self._param_label(key)

    def _default_keys(self, keys: list[str]) -> set[str]:
        """Lo que se marca de entrada: áreas, δ, ΔEQ y BHF libres; en una
        distribución, la media y la anchura de P y el reparto de áreas."""
        if self.mode == "distribution":
            wanted = set()
            for short in ("BHF", "ΔEQ", "IS"):
                wanted.add(tr("info.p_mean", var=short))
                wanted.add(tr("info.p_width", var=short))
            pre = tr("info.area_pct_of", label="\x00").split("\x00")[0]
            return {k for k in keys if k in wanted or (pre and k.startswith(pre))}
        return {k for k in keys if k.startswith("area_")
                or k.split("_", 1)[-1] in ("delta", "quad", "bhf")}

    def _sync_evo_list(self) -> None:
        keys = series_columns([r for _i, r in self.evolution_rows()])
        if keys == self._evo_keys_known:
            return
        checked = {self.evo_list.item(i).data(Qt.ItemDataRole.UserRole)
                   for i in range(self.evo_list.count())
                   if self.evo_list.item(i).checkState() == Qt.CheckState.Checked}
        first = not self._evo_keys_known
        self.evo_list.blockSignals(True)
        self.evo_list.clear()
        defaults = self._default_keys(keys)
        for k in keys:
            it = QtWidgets.QListWidgetItem(self.key_label(k))
            it.setData(Qt.ItemDataRole.UserRole, k)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            on = (k in defaults) if first else (k in checked or (
                k not in self._evo_keys_known and k in defaults))
            it.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            self.evo_list.addItem(it)
        self.evo_list.blockSignals(False)
        self._evo_keys_known = keys

    def selected_keys(self) -> list[str]:
        return [self.evo_list.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(self.evo_list.count())
                if self.evo_list.item(i).checkState() == Qt.CheckState.Checked]

    def _x_values(self, rows) -> tuple[list, str]:
        """Eje x: el metadato si todos lo tienen numérico; si no, el orden."""
        metas = [self.entries[i].get("metadata") for i, _r in rows]
        if (self.evo_x.currentData() == "meta" and metas
                and all(isinstance(m, (int, float)) for m in metas)):
            return [float(m) for m in metas], tr("batch.col_meta")
        return [i + 1 for i, _r in rows], tr("series.evo_x_order")

    def evolution_table(self) -> tuple[list[str], list[list]]:
        """Cabecera y filas de lo que se dibuja (para guardar los datos)."""
        rows = self.evolution_rows()
        xs, xlabel = self._x_values(rows)
        keys = self.selected_keys()
        head = [tr("batch.col_file"), xlabel]
        for k in keys:
            head += [self.key_label(k), "±"]
        out = []
        d_off = self.delta_offset()
        for (i, r), x in zip(rows, xs):
            line = [self.entries[i]["path"].name, x]
            for k in keys:
                val, err = series_value(r, k)
                if val is not None and k.endswith("_delta"):
                    val -= d_off
                line += ["" if val is None else val, "" if err is None else err]
            out.append(line)
        return head, out

    def _draw_evolution(self) -> None:
        self.draw_evolution(self.evo_fig)
        self.evo_canvas.draw_idle()

    def draw_evolution(self, fig, keys: list[str] | None = None, *,
                       highlight: bool = True) -> bool:
        """Figuras de evolución de ``keys`` (por defecto, las marcadas) en
        ``fig``: la pestaña y el informe PDF dibujan lo mismo."""
        fig.clf()
        rows = self.evolution_rows()
        keys = self.selected_keys() if keys is None else keys
        if not rows or not keys:
            ax = fig.add_subplot(1, 1, 1)
            ax.axis("off")
            ax.text(0.5, 0.5, tr("series.evo_empty"), ha="center", va="center",
                    transform=ax.transAxes, color="#64748b")
            return False
        xs, xlabel = self._x_values(rows)
        ncols = 1 if len(keys) <= 3 else 2
        nrows = int(np.ceil(len(keys) / ncols))
        d_off = self.delta_offset()
        axes = []
        for n, k in enumerate(keys):
            ax = fig.add_subplot(nrows, ncols, n + 1, sharex=axes[0] if axes else None)
            axes.append(ax)
            pts = []
            for (i, r), x in zip(rows, xs):
                val, err = series_value(r, k)
                if val is None:
                    continue
                if k.endswith("_delta"):
                    val -= d_off
                pts.append((x, val, err or 0.0, r.get("verdict"), i))
            if pts:
                pts.sort(key=lambda p: p[0])
                px = [p[0] for p in pts]
                py = [p[1] for p in pts]
                ax.errorbar(px, py, yerr=[p[2] for p in pts], fmt="-", color="#94a3b8",
                            lw=1, ecolor="#94a3b8", elinewidth=1, capsize=2, zorder=1)
                colors = [_VERDICT_COLOR.get(p[3], "#2563eb") if p[3] != "ok" else "#2563eb"
                          for p in pts]
                sc = ax.scatter(px, py, c=colors, s=28, zorder=2, picker=6,
                                edgecolors="white", linewidths=0.6)
                sc._series_idx = [p[4] for p in pts]
                if highlight and self.current in sc._series_idx:
                    j = sc._series_idx.index(self.current)
                    ax.scatter([px[j]], [py[j]], s=110, facecolors="none",
                               edgecolors="#2563eb", linewidths=1.6, zorder=3)
            ax.set_ylabel(self.key_label(k), fontsize=8)
            # Sin «+1.48e1» encima del eje: el valor se lee tal cual.
            ax.ticklabel_format(axis="y", useOffset=False)
            ax.tick_params(labelsize=7)
            ax.grid(True, alpha=0.3)
        for ax in axes[-ncols:]:
            ax.set_xlabel(xlabel, fontsize=8)
        return True

    def _on_evo_pick(self, event) -> None:
        idxs = getattr(event.artist, "_series_idx", None)
        if idxs and len(event.ind):
            self._goto(idxs[int(event.ind[0])])

    # ── Refresco y exportación ──────────────────────────────────────────
    def _refresh_views(self) -> None:
        """Redibuja solo la pestaña visible (las otras, al mostrarlas)."""
        if not hasattr(self, "tabs"):
            return
        tab = self.tabs.currentIndex()
        if tab == 1:
            self._draw_all()
        elif tab == 2:
            self._sync_evo_list()
            self._draw_evolution()

    def _save_figure(self, fig) -> None:
        path, _ = file_dialogs.get_save_file_name(
            self, tr("series.save_figure"), self._start_dir(),
            "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if not path:
            return
        try:
            fig.savefig(path, dpi=200)
            self.progress.setText(tr("series.saved", path=path))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, tr("series.save_figure"),
                                           f"{type(exc).__name__}: {exc}")

    def _write_evolution_data(self, path) -> None:
        import csv
        head, rows = self.evolution_table()
        with open(path, "w", newline="", encoding="utf-8") as fh:
            wr = csv.writer(fh, delimiter="," if str(path).lower().endswith(".csv") else "\t")
            wr.writerow(head)
            wr.writerows(rows)

    def _save_evolution_data(self) -> None:
        path, _ = file_dialogs.get_save_file_name(
            self, tr("series.save_evolution_data"), self._start_dir(),
            "TSV (*.tsv);;CSV (*.csv)")
        if not path:
            return
        try:
            self._write_evolution_data(path)
            self.progress.setText(tr("series.saved", path=path))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, tr("series.save_evolution_data"),
                                           f"{type(exc).__name__}: {exc}")

    # ── Menú de la tabla: volver a ajustar ──────────────────────────────
    def _table_menu(self, pos) -> None:
        row = self.table.rowAt(pos.y())
        if self._running or not (0 <= row < len(self.entries)):
            return
        self._select(row)
        self._show(row)
        m = QtWidgets.QMenu(self)
        m.addAction(tr("series.menu_view"), lambda: self._goto(row))
        m.addAction(tr("series.open_in_window"), lambda: self._open_in_window(row))
        m.addSeparator()
        m.addAction(tr("series.menu_refit_one"), lambda: self.refit_from(row, step=False, only=True))
        m.addAction(tr("series.menu_refit_from_step"), lambda: self.refit_from(row, step=True))
        m.addAction(tr("series.menu_refit_from_all"), lambda: self.refit_from(row, step=False))
        m.addSeparator()
        a = m.addAction(tr("series.menu_new_template"), lambda: self.new_template_here(row))
        a.setToolTip(tr("series.menu_new_template_tip"))
        a.setEnabled(self.mode == "discrete")
        if self.entries[row].get("new_template") is not None:
            m.addAction(tr("series.menu_drop_template"), lambda: self.drop_template_here(row))
        m.setToolTipsVisible(True)
        m.addSeparator()
        if self.entries[row]["status"] == "rejected":
            m.addAction(tr("series.menu_unreject"), lambda: self._set_status(row, "ok"
                        if self.entries[row].get("result") else "pending"))
        else:
            m.addAction(tr("series.menu_reject"), lambda: self._set_status(row, "rejected"))
        m.exec(self.table.viewport().mapToGlobal(pos))

    def new_template_here(self, i: int, *, run: bool = True) -> None:
        """Desde el fichero ``i`` la plantilla pasa a ser el modelo de la
        ventana (para cuando el espectro cambia a lo largo de la serie) y se
        vuelve a ajustar desde él, paso a paso."""
        self.mark_dirty()
        try:
            model = self._series_model_state()
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, tr("msg.batch_title"),
                                          f"{type(exc).__name__}: {exc}")
            return
        self.entries[i]["new_template"] = model
        self.progress.setText(tr("series.new_template_set", n=i + 1,
                                 components=self._components_text(model)))
        self._refresh_template_label()
        self._refresh_table()
        if run:
            self.refit_from(i, step=True)

    def drop_template_here(self, i: int) -> None:
        self.mark_dirty()
        self.entries[i]["new_template"] = None
        self.progress.setText(tr("series.new_template_dropped", n=i + 1))
        self._refresh_template_label()
        self._refresh_table()

    def _set_status(self, i: int, status: str) -> None:
        self.mark_dirty()
        self.entries[i]["status"] = status
        self._refresh_table()
        self._refresh_views()

    def refit_from(self, i: int, *, step: bool, only: bool = False) -> None:
        """Vuelve a ajustar el fichero ``i`` (solo él) o desde él hasta el
        final, cada uno desde el anterior aceptado o la plantilla."""
        idx = [i] if only else list(range(i, len(self.entries)))
        idx = [j for j in idx if self.entries[j]["status"] != "rejected" or j == i]
        for j in idx:
            self.entries[j]["status"] = "pending"
        self._refresh_table()
        self._start(step=step, indices=idx)

    # ── Guardar y abrir la serie ────────────────────────────────────────
    def options(self) -> dict:
        return {"chain": self._chain_mode(),
                "stop_on_bad": self.chk_stop_bad.isChecked(),
                "meta_source": self.meta_source.currentData(),
                "regex": self.regex_edit.text(),
                "template_source": self.template_source,
                "reading": self.reading.to_dict() if self.reading is not None else None,
                "mode": self.mode, "template_payload": self.template_payload}

    def _apply_options(self, o: dict) -> None:
        (self.chain_tpl if o.get("chain") == CHAIN_TEMPLATE else self.chain_prev).setChecked(True)
        self.chk_stop_bad.setChecked(bool(o.get("stop_on_bad", True)))
        k = self.meta_source.findData(o.get("meta_source", "name"))
        if k >= 0:
            self.meta_source.setCurrentIndex(k)
        if o.get("regex") is not None:
            self.regex_edit.setText(str(o["regex"]))
        self.template_source = str(o.get("template_source") or "")
        self.reading = SeriesReading.from_dict(o.get("reading")) or self.reading
        self.mode = o.get("mode") or "discrete"
        self.template_payload = o.get("template_payload")

    def series_dict(self) -> dict:
        entries = [dict(e, note=e.get("note", "")) for e in self.entries]
        return series_to_dict(self.template, entries, self.options())

    # ── Cambios sin guardar ─────────────────────────────────────────────
    def mark_dirty(self) -> None:
        self.dirty = True

    def mark_saved(self) -> None:
        self.dirty = False

    def has_unsaved(self) -> bool:
        """Hay algo que se perdería al salir: cambios desde la última vez que
        se guardó o abrió la serie, y al menos un ajuste hecho."""
        return self.dirty and any(e.get("result") for e in self.entries)

    def _ask_unsaved(self) -> str:
        resp = QtWidgets.QMessageBox.question(
            self, tr("msg.batch_title"), tr("series.unsaved_question"),
            QtWidgets.QMessageBox.Save | QtWidgets.QMessageBox.Discard
            | QtWidgets.QMessageBox.Cancel, QtWidgets.QMessageBox.Save)
        return {QtWidgets.QMessageBox.Save: "save",
                QtWidgets.QMessageBox.Discard: "discard"}.get(resp, "cancel")

    def confirm_close(self) -> bool:
        """Antes de cerrar el programa: si la serie tiene ajustes sin guardar,
        ofrece guardarla. Devuelve si se puede seguir cerrando."""
        if self._running:
            self._request_stop()
        if not self.has_unsaved():
            return True
        self.show()
        self.raise_()
        answer = self._ask_unsaved()
        if answer == "cancel":
            return False
        if answer == "save":
            return self._save_series()
        return True

    def save_series(self, path: Path) -> None:
        import json
        data = self.series_dict()
        for e, src in zip(data["entries"], self.entries):
            if src.get("meta_manual"):
                e["meta_manual"] = True
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        self.mark_saved()

    def load_series(self, path: Path) -> list[str]:
        """Abre una serie guardada. Devuelve los ficheros que ya no están."""
        import json
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        gb = getattr(self.win._model_state(), "general_bounds", None)
        template, entries, options = series_from_dict(data, gb)
        raw = data.get("entries") or []
        for e, r in zip(entries, raw):
            e["meta_manual"] = bool(r.get("meta_manual"))
        self.template = template
        self.entries = entries
        self._apply_options(options)
        self.current = 0 if entries else None
        missing = [e["path"].name for e in entries if not e["path"].is_file()]
        for e in entries:
            if not e["path"].is_file():
                e["error"] = tr("series.missing_file")
        self._evo_keys_known = []
        self.mark_saved()
        self._refresh_all()
        return missing

    def _save_series(self) -> bool:
        path, _ = file_dialogs.get_save_file_name(
            self, tr("series.save_series"), self._start_dir(), tr("series.series_filter"))
        if not path:
            return False
        if not path.lower().endswith(".json"):
            path += ".json"
        try:
            self.save_series(Path(path))
            self.progress.setText(tr("series.saved", path=path))
            return True
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, tr("series.save_series"),
                                           f"{type(exc).__name__}: {exc}")
            return False

    def _open_series(self) -> None:
        path, _ = file_dialogs.get_open_file_name(
            self, tr("series.open_series"), self._start_dir(), tr("series.series_filter"))
        if not path:
            return
        try:
            missing = self.load_series(Path(path))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, tr("series.open_series"),
                                           f"{type(exc).__name__}: {exc}")
            return
        self.progress.setText(tr("series.opened", path=Path(path).name))
        if missing:
            QtWidgets.QMessageBox.warning(self, tr("series.open_series"),
                                          tr("series.missing_files", names="\n".join(missing)))

    def table_rows(self) -> tuple[list[str], list[dict]]:
        """Parámetros libres y filas para la tabla de resultados (TSV)."""
        rows, keys = [], []
        for e in self.entries:
            res = e.get("result")
            if not res:
                continue
            for k in res.get("free_keys") or []:
                if k not in keys:
                    keys.append(k)
            rows.append({"file": e["path"].name, "metadata": e.get("metadata"),
                         "free_keys": res.get("free_keys") or [],
                         "status": e["status"], "values": res.get("values", {}),
                         "errors": res.get("errors", {}), "stats": res.get("stats", {}),
                         "calibration": e.get("calibration"), "verdict": res.get("verdict"),
                         "note": e.get("note", ""), "areas": res.get("areas"),
                         "area_errors": res.get("area_errors")})
        return [k for k in series_columns(rows) if k in keys], rows

    def _save_report(self) -> None:
        path, _ = file_dialogs.get_save_file_name(
            self, tr("series.save_report"), self._start_dir(), "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        from gui.series_report import write_series_pdf
        QtWidgets.QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            n = write_series_pdf(self, Path(path))
            self.progress.setText(tr("series.report_saved", path=path, n=n))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, tr("series.save_report"),
                                           f"{type(exc).__name__}: {exc}")
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

    def _save_table(self) -> None:
        path, _ = file_dialogs.get_save_file_name(
            self, tr("series.save_table"), self._start_dir(), "TSV (*.tsv);;All (*.*)")
        if not path:
            return
        keys, rows = self.table_rows()
        try:
            write_results_csv(Path(path), keys, rows)
            self.progress.setText(tr("batch.tsv_saved", path=path))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, tr("series.save_table"),
                                           f"{type(exc).__name__}: {exc}")

    # ── Exportar todo… (mismo sistema que la ventana principal) ─────────
    def _write_spectra_figure(self, path: Path) -> None:
        self._draw_all()
        self.all_fig.savefig(str(path), dpi=200)

    def _write_evolution_figure(self, path: Path) -> None:
        self._sync_evo_list()
        self._draw_evolution()
        self.evo_fig.savefig(str(path), dpi=200)

    def _write_table(self, path: Path) -> None:
        keys, rows = self.table_rows()
        write_results_csv(Path(path), keys, rows)

    def _write_report(self, path: Path) -> None:
        from gui.series_report import write_series_pdf
        write_series_pdf(self, Path(path))

    def _export_items(self):
        from gui.export_all import TAILS, ExportItem
        has = bool(self.entries)
        fitted = any(e.get("result") for e in self.entries)
        need = tr("export_all.need_series", default="Añade espectros a la serie")
        need_fit = tr("export_all.need_series_fit", default="Ajusta antes la serie")
        return [
            ExportItem("series", tr("series.save_series"), TAILS["series"],
                       self.save_series, has, need, True),
            ExportItem("table", tr("series.save_table"), TAILS["table"],
                       self._write_table, fitted, need_fit, True),
            ExportItem("report", tr("series.save_report"), TAILS["series_report"],
                       self._write_report, fitted, need_fit, True),
            ExportItem("spectra_fig", tr("export_all.item_series_spectra",
                                         default="Figura de los espectros (PNG)"),
                       TAILS["spectra_fig"], self._write_spectra_figure, has, need),
            ExportItem("evolution_fig", tr("export_all.item_series_evolution",
                                           default="Figura de la evolución (PNG)"),
                       TAILS["evolution_fig"], self._write_evolution_figure, fitted, need_fit),
            ExportItem("evolution_data", tr("series.save_evolution_data"), TAILS["evolution_data"],
                       self._write_evolution_data, fitted, need_fit),
        ]

    def _export_base(self) -> str:
        if self.entries:
            return self.entries[0]["path"].parent.name or "series"
        return "series"

    def on_export_all(self) -> None:
        from gui.export_all import export_all
        export_all(self, "series", self._export_items(), self._export_base(),
                   status=self.progress.setText)

    def on_export_last(self) -> None:
        from gui.export_all import export_like_last
        export_like_last(self, "series", self._export_items(), self._export_base(),
                         status=self.progress.setText)

    def closeEvent(self, event) -> None:  # noqa: N802 (API de Qt)
        self._stop = True
        self._abort = True
        self._awaiting = None
        self._running = False
        super().closeEvent(event)
