"""Dibujar una componente sobre el espectro (editor de mínimos).

Con «Dibujar» activo en el editor de mínimos, el gesto con el ratón crea
una componente nueva (``core/component_drawing.py`` hace la cuenta):

- singlete: clic en el mínimo;
- doblete: arrastrar de una línea a la otra;
- sextete: arrastrar de la línea 1 a la 6, soltar, llevar el puntero a una
  línea interior (cuadrupolo) y hacer clic; clic derecho = sin cuadrupolo.

La profundidad sale de la altura del clic. Mientras se dibuja se ven las
líneas, la curva de la componente y sus valores; «Esc» cancela. La vista
previa se pinta con *blitting* (fondo guardado una vez) para que vaya fluida.
"""

from __future__ import annotations

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from core import component_drawing as cdraw
from core.fit_engine import Component, model_from_values
from gui.controls import CodeComboBox
from mossbauer_i18n import tr

_PREVIEW_COLOR = "#7c3aed"


class ComponentDrawingMixin:
    # ── Controles en el editor de mínimos ────────────────────────────────
    def _build_component_drawing_controls(self, lay: QtWidgets.QVBoxLayout) -> None:
        box = QtWidgets.QGroupBox(tr("draw.title"))
        v = QtWidgets.QVBoxLayout(box)
        v.setContentsMargins(6, 6, 6, 6)
        row = QtWidgets.QHBoxLayout()
        self.draw_kind_combo = CodeComboBox(
            [(k, tr(f"kind.{k}", default=k)) for k in cdraw.DRAWABLE_KINDS])
        self.draw_kind_combo.setCurrentText("Doblete")
        self.btn_draw = QtWidgets.QPushButton(tr("draw.button"))
        self.btn_draw.setCheckable(True)
        self.btn_draw.setToolTip(tr("draw.button_tip"))
        self.btn_draw.toggled.connect(self._on_draw_toggled)
        row.addWidget(self.draw_kind_combo, 1)
        row.addWidget(self.btn_draw)
        # «Mover»: tiradores sobre las componentes ya creadas.
        self._build_component_handles_button(row)
        v.addLayout(row)
        self.draw_kind_combo.codeChanged.connect(lambda *_: self._on_draw_kind_changed())
        self._update_draw_hint()
        lay.addWidget(box)
        self._draw_phase = None
        self._draw_artists = []

    def _connect_component_drawing(self) -> None:
        c = self.canvas
        c.mpl_connect("button_press_event", self._on_draw_press)
        c.mpl_connect("motion_notify_event", self._on_draw_motion)
        c.mpl_connect("button_release_event", self._on_draw_release)
        esc = QtGui.QShortcut(QtGui.QKeySequence(QtCore.Qt.Key_Escape), c)
        esc.setContext(QtCore.Qt.WidgetWithChildrenShortcut)
        esc.activated.connect(self._on_escape)
        # Desplazar/zoom de la barra y Dibujar/Mover/Máscara se excluyen: con
        # la mano activa el ratón movía el espectro y «Dibujar» no hacía nada,
        # sin decirlo.
        actions = getattr(getattr(self, "toolbar", None), "_actions", {}) or {}
        for name in ("pan", "zoom"):
            act = actions.get(name)
            if act is not None:
                act.toggled.connect(self._on_toolbar_mode_toggled)

    def _on_toolbar_mode_toggled(self, on: bool) -> None:
        if not on:
            return
        for name in ("btn_draw", "btn_move", "act_mask_edit"):
            w = getattr(self, name, None)
            if w is not None and w.isChecked():
                w.setChecked(False)

    def _release_toolbar_mode(self) -> None:
        """Quita desplazar/zoom de la barra (se reactivan desde ella)."""
        tb = getattr(self, "toolbar", None)
        mode = str(getattr(tb, "mode", "") or "")
        if "pan" in mode:
            tb.pan()
        elif "zoom" in mode:
            tb.zoom()

    @property
    def drawing_active(self) -> bool:
        btn = getattr(self, "btn_draw", None)
        return bool(btn is not None and btn.isChecked()
                    and (getattr(self, "_minima_edit_mode", False)
                         or getattr(self, "_draw_standalone", False)))

    # ── Dibujar sin el editor de mínimos (Modelo › Añadir componente) ────
    def start_drawing(self, kind: str) -> bool:
        """Dibujar una componente ``kind`` sobre el espectro sin abrir el
        editor de mínimos. Termina al crearla o con «Esc»."""
        from PySide6 import QtWidgets as _qw
        if self.file.velocity is None:
            _qw.QMessageBox.information(self, tr("draw.title"), tr("msg.no_file"))
            return False
        self.draw_kind_combo.setCurrentText(kind)
        self._draw_standalone = True
        self.btn_draw.setChecked(True)
        if getattr(self, "canvas", None) is not None:
            self.canvas.setCursor(QtCore.Qt.CursorShape.CrossCursor)
        self.statusBar().showMessage(
            tr("draw.standalone_hint", hint=self._draw_kind_hint()), 30000)
        return True

    def stop_drawing(self) -> None:
        """Sale del dibujo suelto (no toca el editor de mínimos si está abierto)."""
        if not getattr(self, "_draw_standalone", False):
            return
        self._draw_standalone = False
        self._cancel_drawing()
        if not getattr(self, "_minima_edit_mode", False):
            self.btn_draw.setChecked(False)
            if getattr(self, "canvas", None) is not None:
                self.canvas.unsetCursor()

    def _on_escape(self) -> None:
        drawing = getattr(self, "_draw_phase", None) is not None
        self._cancel_drawing()
        self._cancel_grab()
        self._cancel_mask_drag()
        if not drawing:
            self.stop_drawing()      # «Esc» sin nada a medias: deja de dibujar

    def _on_draw_toggled(self, on: bool) -> None:
        if not on:
            self._draw_standalone = False
        if on and getattr(self, "btn_move", None) is not None:
            self.btn_move.setChecked(False)
        if on:
            self._release_toolbar_mode()
        self._cancel_drawing()
        self._update_draw_hint()
        if on:
            self.canvas.setFocus()

    def _on_draw_kind_changed(self) -> None:
        self._cancel_drawing()
        self._update_draw_hint()

    def _draw_kind_hint(self) -> str:
        return tr(f"draw.hint_{self.draw_kind_combo.currentText()}")

    def _update_draw_hint(self) -> None:
        """Cómo se dibuja el tipo elegido: en los globos y, con «Dibujar»
        activo, en la barra de estado (donde se mira mientras se dibuja)."""
        hint = self._draw_kind_hint()
        self.draw_kind_combo.setToolTip(hint)
        self.btn_draw.setToolTip(tr("draw.button_tip") + "\n\n" + hint)
        if self.drawing_active:
            self.statusBar().showMessage(hint, 15000)

    # ── Eventos de ratón ─────────────────────────────────────────────────
    def _draw_event_ok(self, event) -> bool:
        if not self.drawing_active or self.file.velocity is None:
            return False
        if getattr(getattr(self, "toolbar", None), "mode", ""):
            return False          # zoom/desplazar de la barra: no se dibuja
        return event.inaxes is self.canvas.ax and event.xdata is not None

    def _on_draw_press(self, event) -> None:
        if self._handles_press(event):
            return
        if not self._draw_event_ok(event):
            return
        kind = self.draw_kind_combo.currentText()
        if getattr(self, "_draw_phase", None) == "quad":
            if event.button == 1:
                self._draw_values = cdraw.sextet_with_quad(self._draw_outer, event.xdata)
            elif event.button == 3:
                self._draw_values = dict(self._draw_outer)
            else:
                return
            self._commit_drawn_component()
            return
        if event.button != 1:
            return
        self._draw_kind = kind
        self._draw_fresh = self._fresh_component_view_state(
            self._draw_target_index() or len(self.components_panels))
        self._draw_x0, self._draw_y0 = float(event.xdata), float(event.ydata)
        self._draw_phase = "drag"
        self._draw_values = self._values_for_drag(self._draw_x0)
        self._start_preview()
        self._update_preview()

    def _on_draw_motion(self, event) -> None:
        if self._handles_motion(event):
            return
        if getattr(self, "_draw_phase", None) is None or not self._draw_event_ok(event):
            return
        if self._draw_phase == "drag":
            self._draw_values = self._values_for_drag(float(event.xdata))
            if self._draw_kind == "Singlete":
                self._draw_y0 = float(event.ydata)
        else:
            self._draw_values = cdraw.sextet_with_quad(self._draw_outer, float(event.xdata))
        self._update_preview()

    def _on_draw_release(self, event) -> None:
        if self._handles_release(event):
            return
        if getattr(self, "_draw_phase", None) != "drag" or event.button != 1:
            return
        x1 = float(event.xdata) if event.xdata is not None else self._draw_x1
        if self._draw_kind == "Singlete":
            if event.ydata is not None:
                self._draw_y0 = float(event.ydata)
            self._draw_values = cdraw.singlet_from_click(x1)
            self._commit_drawn_component()
            return
        if abs(x1 - self._draw_x0) < cdraw.MIN_DRAG:
            self._cancel_drawing()
            self.statusBar().showMessage(tr("draw.too_short"), 8000)
            return
        self._draw_values = self._values_for_drag(x1)
        if self._draw_kind == "Doblete":
            self._commit_drawn_component()
            return
        # Sextete: ahora el cuadrupolo.
        self._draw_outer = dict(self._draw_values)
        self._draw_phase = "quad"
        self.statusBar().showMessage(tr("draw.quad_step"), 15000)
        self._update_preview()

    def _values_for_drag(self, x1: float) -> dict:
        self._draw_x1 = x1
        if self._draw_kind == "Singlete":
            return cdraw.singlet_from_click(x1)
        if self._draw_kind == "Doblete":
            return cdraw.doublet_from_drag(self._draw_x0, x1)
        return cdraw.sextet_from_drag(self._draw_x0, x1)

    # ── Modelo de la componente sola ─────────────────────────────────────
    def _draw_target_index(self) -> int | None:
        """Casilla para la componente nueva: la siguiente libre, o la 1 si es
        la componente por defecto sin tocar (espectro recién abierto)."""
        n = self._ui_action_state().n_components
        if n == 1 and self._component_is_untouched(1):
            return 1
        return n + 1 if n < len(self.components_panels) else None

    def _component_is_untouched(self, idx: int) -> bool:
        fresh = self._fresh_component_view_state(idx)
        now = self.components_panels[idx - 1].to_view_state()
        return (now.kind == fresh.kind and now.fixed == fresh.fixed
                and all(abs(now.values[k] - fresh.values[k]) < 1e-12 for k in fresh.values)
                and not self.runtime_results.fit_result)

    def _drawn_param_values(self, values: dict, depth: float) -> dict[str, float]:
        vals = {**self._draw_fresh.values, **values, "depth": float(depth)}
        if self._draw_kind != "Sextete":
            vals["bhf"] = 0.0
        return vals

    def _model_of_drawn(self, v: np.ndarray, values: dict, depth: float) -> np.ndarray:
        idx = 1
        calib = self.calib.to_view_state()
        params = {f"s{idx}_{k}": float(x)
                  for k, x in self._drawn_param_values(values, depth).items()}
        params.update(calib.values_dict())
        comp = Component(idx=idx, enabled=True, kind=self._draw_kind,
                         intensity_mode="free", quad_treatment="1st_order")
        return np.asarray(model_from_values(np.asarray(v, dtype=float), params, [comp], [],
                                            absorber_model=self.absorber_model), dtype=float)

    def _baseline_at(self, x) -> np.ndarray:
        calib = self.calib.to_view_state()
        return calib.baseline + calib.slope * np.asarray(x, dtype=float)

    def _drawn_depth(self, values: dict) -> float:
        """Profundidad con la que el modelo pasa por la altura del clic."""
        x0, y0 = self._draw_x0, self._draw_y0
        if self._draw_kind == "Singlete":
            x0 = float(values["delta"])
        target = float(self._baseline_at(x0)) - y0

        def dip_at(depth: float) -> float:
            return float(self._baseline_at(x0) - self._model_of_drawn([x0], values, depth)[0])
        return cdraw.solve_depth(dip_at, target)

    # ── Vista previa (blitting) ──────────────────────────────────────────
    def _start_preview(self) -> None:
        ax = self.canvas.ax
        self._remove_preview()
        (curve,) = ax.plot([], [], color=_PREVIEW_COLOR, lw=1.4, ls="--",
                           zorder=8, animated=True)
        label = ax.text(0.01, 0.03, "", transform=ax.transAxes, fontsize=9,
                        color=_PREVIEW_COLOR, zorder=9, animated=True,
                        bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=_PREVIEW_COLOR,
                                  alpha=0.9))
        self._draw_curve, self._draw_label = curve, label
        self._draw_lines = []
        self._draw_artists = [curve, label]
        self.canvas.draw()
        self._draw_background = self.canvas.copy_from_bbox(ax.bbox)

    def _update_preview(self) -> None:
        if not self._draw_artists:
            return
        ax = self.canvas.ax
        values = self._draw_values
        depth = self._drawn_depth(values)
        v = np.asarray(self.file.velocity, dtype=float)
        grid = np.linspace(float(np.min(v)), float(np.max(v)), 600)
        self._draw_curve.set_data(grid, self._model_of_drawn(grid, values, depth))
        positions = cdraw.line_positions(self._draw_kind, values)
        while len(self._draw_lines) < len(positions):
            ln = ax.axvline(0.0, color=_PREVIEW_COLOR, lw=0.9, alpha=0.7,
                            zorder=8, animated=True)
            self._draw_lines.append(ln)
            self._draw_artists.append(ln)
        for ln, x in zip(self._draw_lines, positions):
            ln.set_xdata([x, x])
        self._draw_label.set_text(self._describe_drawn(values, depth))
        self.canvas.restore_region(self._draw_background)
        for art in self._draw_artists:
            ax.draw_artist(art)
        self.canvas.blit(ax.bbox)

    def _describe_drawn(self, values: dict, depth: float) -> str:
        parts = [tr(f"kind.{self._draw_kind}", default=self._draw_kind),
                 f"δ = {values['delta']:.3f}"]
        if self._draw_kind in ("Doblete", "Sextete"):
            parts.append(f"ΔEQ = {values.get('quad', 0.0):.3f}")
        if self._draw_kind == "Sextete":
            parts.append(f"BHF = {values['bhf']:.2f} T")
        parts.append(tr("draw.depth_label", depth=f"{depth:.4f}"))
        return "  ·  ".join(parts)

    def _remove_preview(self) -> None:
        for art in getattr(self, "_draw_artists", []):
            try:
                art.remove()
            except Exception:
                pass
        self._draw_artists = []
        self._draw_lines = []

    def _cancel_drawing(self) -> None:
        had = getattr(self, "_draw_phase", None) is not None
        self._draw_phase = None
        self._remove_preview()
        if had:
            self.canvas.draw_idle()

    # ── Crear la componente ──────────────────────────────────────────────
    def _commit_drawn_component(self) -> bool:
        values = dict(self._draw_values)
        depth = self._drawn_depth(values)
        kind = self._draw_kind
        self._draw_phase = None
        self._remove_preview()
        idx = self._draw_target_index()
        if idx is None:
            self.canvas.draw_idle()
            self.statusBar().showMessage(
                tr("draw.no_slot", n=len(self.components_panels)), 10000)
            return False
        replaced_default = idx == 1
        cp = self.components_panels[idx - 1]
        prev_building = self._building
        self._building = True
        try:
            self._sync_component_count(max(idx, self._ui_action_state().n_components))
            self._reset_component_panel(cp)
            cp.type_combo.setCurrentText(kind)
            cp.enabled.setChecked(True)
            for name, val in self._drawn_param_values(values, depth).items():
                if name in ("delta", "quad", "bhf", "depth") and name in cp.params:
                    cp.params[name].set_value(float(val), widen=True)
            # Un ΔEQ dibujado es un valor de partida: se ajusta.
            if kind == "Doblete" or (kind == "Sextete" and abs(values.get("quad", 0.0)) > 1e-3):
                cp.params["quad"].set_fixed(False)
        finally:
            self._building = prev_building
        self._simulate_enabled = True
        self.mark_dirty()
        self._refresh_fix_locks()
        self._check_layout()
        self._refresh_plot()
        self._refresh_minima_overlay()
        msg = tr("draw.created", idx=idx, what=self._describe_drawn(values, depth))
        if replaced_default:
            msg += " · " + tr("draw.replaced_default")
        self.stop_drawing()          # dibujo suelto: una componente y se sale
        self.statusBar().showMessage(msg, 15000)
        return True
