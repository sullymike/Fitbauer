"""Sugeridor de fases: identifica fases compatibles con los parámetros de cada
componente, tanto tras el ajuste como al inicializar desde mínimos.

La lógica de comparación vive en ``core.phase_id`` (pura). Aquí sólo se leen los
parámetros de los paneles, se muestran las sugerencias y, opcionalmente, se
aplican los valores de referencia como punto de partida del ajuste.
"""
from __future__ import annotations

from PySide6 import QtWidgets

from mossbauer_i18n import tr
from core.phase_id import PhaseMatch, load_reference_db, suggest_phases


class PhaseIdMixin:
    # ── Interruptor maestro de la predicción ─────────────────────────────
    def _on_phase_predict_toggled(self, enabled: bool) -> None:
        """Activa/desactiva la predicción de fases (auto y manual)."""
        self.phase_predict_enabled = bool(enabled)
        # La acción manual solo está disponible si la predicción está activa y
        # hay un espectro cargado.
        if hasattr(self, "act_identify_phases"):
            has_spectrum = getattr(self.file, "velocity", None) is not None
            self.act_identify_phases.setEnabled(self.phase_predict_enabled and has_spectrum)
        if self.phase_predict_enabled:
            self.statusBar().showMessage(
                tr("phase.enabled", default="Predicción de fases activada"), 3000)

    def phase_database(self) -> tuple[dict, ...]:
        """Base del programa + biblioteca de compuestos propia. Las entradas
        propias guardadas respecto a la fuente se comparan con el δ del panel
        tal cual (ver ``CompoundLibrary.reference_entries``)."""
        db = load_reference_db()
        if hasattr(self, "_compound_library"):
            from gui.compound_library_ui import medium_label
            off = self.phase_delta_offset() if hasattr(self, "phase_delta_offset") else 0.0
            try:
                db = db + self._compound_library().reference_entries(off, medium_label)
            except OSError:
                pass
        return db

    # ── Lectura de parámetros de un panel de componente ──────────────────
    def _component_query(self, cp) -> tuple[float | None, float | None, float | None, str]:
        """Devuelve (delta, quad, bhf, kind) leídos del panel ``cp``."""
        kind = getattr(cp, "kind", None) or cp.type_combo.currentText()

        def _val(name: str) -> float | None:
            ctl = cp.params.get(name)
            return float(ctl.value()) if ctl is not None else None

        return _val("delta"), _val("quad"), _val("bhf"), kind

    def phase_conditions(self) -> dict:
        """Condiciones de la medida para la identificación (T en K y medio),
        las que se pusieron en el diálogo de fases; vacías = no se usan."""
        cond = getattr(self, "_phase_conditions", None)
        if cond is None:
            cond = self._phase_conditions = {"temperature": None, "medium": ""}
        return cond

    def _gather_suggestions(self) -> list[tuple[int, str, tuple, list[PhaseMatch]]]:
        """Para cada componente activo: (idx, kind, (δ,ΔEQ,B), matches).

        La base de fases da δ respecto al α-Fe y el panel respecto a la
        fuente: se resta el δ(α-Fe) de la calibración (antes se comparaban
        sin restar y, p. ej., el sitio B de la magnetita salía lepidocrocita).
        """
        out: list[tuple[int, str, tuple, list[PhaseMatch]]] = []
        off = self.phase_delta_offset() if hasattr(self, "phase_delta_offset") else 0.0
        db = self.phase_database()
        cond = self.phase_conditions()
        for cp in getattr(self, "components_panels", []):
            if not cp.enabled.isChecked():
                continue
            delta, quad, bhf, kind = self._component_query(cp)
            if delta is None:
                continue
            delta -= off
            matches = suggest_phases(delta, quad=quad, bhf=bhf, kind=kind, top_n=6, db=db,
                                     temperature=cond["temperature"], medium=cond["medium"])
            out.append((cp.idx, kind, (delta, quad, bhf), matches))
        return out

    # ── Acción de menú: identificar fases (post-ajuste) ──────────────────
    def on_identify_phases(self) -> None:
        data = self._gather_suggestions()
        if not data:
            QtWidgets.QMessageBox.information(
                self, tr("phase.identify", default="Identificar fases"),
                tr("phase.no_components",
                   default="No hay componentes activas con parámetros para identificar."))
            return
        self._show_phase_dialog(data, allow_apply=True)

    # ── Diálogo de sugerencias ───────────────────────────────────────────
    def _show_phase_dialog(self, data, allow_apply: bool) -> None:
        from gui.compound_library_ui import medium_label
        from core.compound_library import MEDIA
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle(tr("phase.dialog_title", default="Fases compatibles"))
        dlg.resize(860, 580)
        outer = QtWidgets.QVBoxLayout(dlg)

        intro = QtWidgets.QLabel(tr(
            "phase.intro",
            default="Fases de referencia compatibles con cada componente "
                    "(ordenadas por similitud). Selecciona una para usar sus "
                    "valores como punto de partida."))
        intro.setWordWrap(True)
        outer.addWidget(intro)

        # Condiciones de la medida: corrigen δ por temperatura y penalizan
        # otro medio. Vacías = como antes.
        cond = self.phase_conditions()
        crow = QtWidgets.QHBoxLayout()
        crow.addWidget(QtWidgets.QLabel(tr("phase.cond_label", default="Medida:")))
        t_edit = QtWidgets.QLineEdit("" if cond["temperature"] is None
                                     else f"{cond['temperature']:g}")
        t_edit.setPlaceholderText(tr("phase.cond_t_ph", default="T (K), p. ej. 80"))
        t_edit.setMaximumWidth(140)
        crow.addWidget(t_edit)
        m_combo = QtWidgets.QComboBox()
        for code in MEDIA:
            m_combo.addItem(medium_label(code) if code
                            else tr("phase.cond_medium_any", default="medio: sin indicar"), code)
        m_combo.setCurrentIndex(max(0, m_combo.findData(cond["medium"])))
        crow.addWidget(m_combo)
        btn_recalc = QtWidgets.QPushButton(tr("phase.cond_apply", default="Recalcular"))
        crow.addWidget(btn_recalc)
        crow.addStretch(1)
        outer.addLayout(crow)
        cond_note = QtWidgets.QLabel(tr(
            "phase.cond_note",
            default="Con la temperatura, δ de cada referencia se lleva a la de la medida "
                    "(Doppler de 2º orden, Debye θ = 450 K) y se dice cuánto; con el medio, "
                    "las entradas de otro medio bajan en la lista."))
        cond_note.setWordWrap(True)
        cond_note.setStyleSheet("color:#64748b;font-size:11px;")
        outer.addWidget(cond_note)

        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll, stretch=1)

        def fill(rows) -> None:
            inner = QtWidgets.QWidget()
            vbox = QtWidgets.QVBoxLayout(inner)
            self._fill_phase_tables(vbox, rows, allow_apply)
            vbox.addStretch(1)
            scroll.setWidget(inner)

        def recalc() -> None:
            text = t_edit.text().strip().replace(",", ".")
            try:
                cond["temperature"] = float(text) if text else None
            except ValueError:
                cond["temperature"] = None
            cond["medium"] = m_combo.currentData() or ""
            fill(self._gather_suggestions())

        btn_recalc.clicked.connect(recalc)
        t_edit.returnPressed.connect(recalc)
        m_combo.currentIndexChanged.connect(lambda *_: recalc())
        fill(data)
        self._phase_dialog = dlg

        bb = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        outer.addWidget(bb)

        if dlg.exec() == QtWidgets.QDialog.Accepted and allow_apply:
            self._apply_phase_selections()

    def _fill_phase_tables(self, vbox, data, allow_apply: bool) -> None:
        # combos[idx] = (QComboBox, kind) para aplicar al aceptar.
        self._phase_apply_combos: dict[int, tuple[QtWidgets.QComboBox, str]] = {}

        for idx, kind, (delta, quad, bhf), matches in data:
            box = QtWidgets.QGroupBox(self._component_header(idx, kind, delta, quad, bhf))
            bl = QtWidgets.QVBoxLayout(box)
            if not matches:
                bl.addWidget(QtWidgets.QLabel(
                    tr("phase.no_match", default="Sin fases compatibles en la base de datos.")))
            else:
                table = QtWidgets.QTableWidget(len(matches), 6)
                table.setHorizontalHeaderLabels([
                    tr("phase.col_phase", default="Fase"),
                    tr("phase.col_score", default="Similitud"),
                    tr("phase.col_params", default="δ / ΔEQ / B(T)"),
                    tr("phase.col_os", default="Fe"),
                    tr("phase.col_T", default="T (K)"),
                    tr("phase.col_ref", default="Referencia"),
                ])
                table.verticalHeader().setVisible(False)
                table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
                table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
                for r, m in enumerate(matches):
                    name_item = QtWidgets.QTableWidgetItem(self._match_name(m))
                    if m.source == "user":
                        name_item.setToolTip(tr("phase.user_tip",
                                                default="De tu biblioteca de compuestos"))
                    table.setItem(r, 0, name_item)
                    table.setItem(r, 1, QtWidgets.QTableWidgetItem(f"{m.score_pct:.0f}%"))
                    table.setItem(r, 2, QtWidgets.QTableWidgetItem(self._fmt_params(m)))
                    table.setItem(r, 3, QtWidgets.QTableWidgetItem(m.oxidation_state or "—"))
                    table.setItem(r, 4, QtWidgets.QTableWidgetItem(
                        "" if m.temperature_k is None else f"{m.temperature_k:g}"))
                    notes = [t for t in (m.conditions, m.reference) if t]
                    if abs(m.delta_shift) >= 5e-4:
                        notes.insert(0, tr("phase.delta_shift", shift=f"{m.delta_shift:+.3f}",
                                           default="δ {shift} por T (Doppler 2º orden)"))
                    if m.medium_mismatch:
                        notes.insert(0, tr("phase.medium_mismatch",
                                           default="⚠ otro medio"))
                    table.setItem(r, 5, QtWidgets.QTableWidgetItem(" · ".join(notes)))
                table.resizeColumnsToContents()
                table.horizontalHeader().setStretchLastSection(True)
                table.setMinimumHeight(min(38 + 26 * len(matches), 200))
                bl.addWidget(table)

                if allow_apply:
                    row = QtWidgets.QHBoxLayout()
                    row.addWidget(QtWidgets.QLabel(
                        tr("phase.apply_label", default="Usar valores de:")))
                    combo = QtWidgets.QComboBox()
                    combo.addItem(tr("phase.apply_none", default="(no aplicar)"), None)
                    for m in matches:
                        combo.addItem(f"{self._match_name(m)} ({m.score_pct:.0f}%)", m)
                    row.addWidget(combo, stretch=1)
                    bl.addLayout(row)
                    self._phase_apply_combos[idx] = (combo, kind)
            vbox.addWidget(box)

    def _apply_phase_selections(self) -> None:
        """Aplica los valores de referencia elegidos a cada componente."""
        applied = 0
        self._building = True
        try:
            for idx, (combo, kind) in getattr(self, "_phase_apply_combos", {}).items():
                m: PhaseMatch | None = combo.currentData()
                if m is None:
                    continue
                cp = next((c for c in self.components_panels if c.idx == idx), None)
                if cp is None:
                    continue
                self._apply_match_to_panel(cp, m, kind)
                applied += 1
        finally:
            self._building = False
        if applied:
            self._simulate_enabled = True
            self._refresh_plot()
            self.statusBar().showMessage(
                tr("phase.applied", n=applied,
                   default=f"Valores de referencia aplicados a {applied} componente(s)"), 5000)

    def _apply_match_to_panel(self, cp, m: PhaseMatch, kind: str) -> None:
        if m.source == "user" and hasattr(self, "_compound_library"):
            # Entrada propia: todos sus parámetros, su tipo y su color.
            comp = self._compound_library().get(m.compound_id or "")
            entry = next((e for e in comp.entries if e.id == m.entry_id), None) if comp else None
            if entry is not None:
                self.apply_library_entry(cp, comp, entry, site=m.site or 1)
                self._building = True
                return
        # δ de la base (respecto al α-Fe) → respecto a la fuente, como el panel.
        off = self.phase_delta_offset() if hasattr(self, "phase_delta_offset") else 0.0

        def _set(name: str, value: float | None) -> None:
            if value is None:
                return
            ctl = cp.params.get(name)
            if ctl is not None:
                ctl.set_value(float(value))

        _set("delta", None if m.delta is None else m.delta + off)
        if kind in ("Sextete", "Doblete"):
            _set("quad", abs(m.quad) if (m.quad is not None and kind == "Sextete") else m.quad)
        if kind == "Sextete":
            _set("bhf", m.bhf)

    # ── Sugerencia tras inicializar desde mínimos ────────────────────────
    def _suggest_phases_after_init(self) -> None:
        """Tras inicializar desde mínimos, ofrece identificar y sembrar fases.

        Solo actúa si la predicción de fases está activada (interruptor maestro).
        """
        if not getattr(self, "phase_predict_enabled", False):
            return
        data = self._gather_suggestions()
        if not any(matches for _i, _k, _p, matches in data):
            return
        self._show_phase_dialog(data, allow_apply=True)

    # ── Formato ──────────────────────────────────────────────────────────
    def _component_header(self, idx, kind, delta, quad, bhf) -> str:
        off = self.phase_delta_offset() if hasattr(self, "phase_delta_offset") else 0.0
        parts = [f"δ(α-Fe)={delta:.2f}" if off else f"δ={delta:.2f}"]
        if quad is not None:
            parts.append(f"ΔEQ={quad:.2f}")
        if bhf is not None and bhf > 5.0:
            parts.append(f"B={bhf:.1f} T")
        return tr("phase.component_header",
                  idx=idx, kind=tr(f"kind.{kind}", default=kind),
                  params="  ".join(parts),
                  default=f"Componente {idx} ({kind}):  " + "  ".join(parts))

    @staticmethod
    def _match_name(m: PhaseMatch) -> str:
        name = m.sample if m.source != "user" else "★ " + m.sample
        if m.site_total and m.site_total > 1:
            name += (f" ({m.site_label}, {m.site}/{m.site_total})" if m.site_label
                     else f" ({m.site}/{m.site_total})")
        return name

    @staticmethod
    def _fmt_params(m: PhaseMatch) -> str:
        d = "—" if m.delta is None else f"{m.delta:.2f}"
        q = "—" if m.quad is None else f"{m.quad:.2f}"
        b = "—" if m.bhf is None else f"{m.bhf:.1f}"
        return f"{d} / {q} / {b}"
