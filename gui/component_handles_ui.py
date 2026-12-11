"""Tiradores sobre las componentes ya creadas (editor de mínimos › Mover).

Con «Mover» activo, cada componente activa (singlete, doblete o sextete de
1er orden) enseña arriba del gráfico un triángulo por línea y un rombo en δ,
de su color. Arrastrar:

- el rombo traslada δ;
- una línea del doblete la mueve con la otra quieta (δ y ΔEQ);
- una línea exterior del sextete cambia BHF con la opuesta quieta;
- una interior cambia ΔEQ con las exteriores quietas.

La cuenta es :func:`core.component_drawing.drag_handle`. Si el parámetro que
cambiaría está fijo o es destino de una ligadura, no se coge y se dice por
qué. Mientras se arrastra se ve la componente con sus valores nuevos; al
soltar se pasan al panel (Esc cancela). Con líneas solapadas se coge la más
cercana al puntero y, a igualdad, la de número menor; la barra de estado
dice cuál.
"""

from __future__ import annotations

import numpy as np
from PySide6 import QtWidgets

from core import component_drawing as cdraw
from core.fit_engine import Component, model_from_values
from mossbauer_i18n import tr

#: Distancia (píxeles) a la que un tirador responde al ratón.
HANDLE_PICK_PX = 7


class ComponentHandlesMixin:
    def _build_component_handles_button(self, row: QtWidgets.QHBoxLayout) -> None:
        self.btn_move = QtWidgets.QPushButton(tr("handles.button"))
        self.btn_move.setCheckable(True)
        self.btn_move.setToolTip(tr("handles.button_tip"))
        self.btn_move.toggled.connect(self._on_move_toggled)
        row.addWidget(self.btn_move)
        self._handle_artists = []
        self._grab = None

    @property
    def moving_active(self) -> bool:
        btn = getattr(self, "btn_move", None)
        return bool(btn is not None and btn.isChecked()
                    and getattr(self, "_minima_edit_mode", False))

    def _on_move_toggled(self, on: bool) -> None:
        if on and getattr(self, "btn_draw", None) is not None:
            self.btn_draw.setChecked(False)
        if on:
            self._release_toolbar_mode()
        self._cancel_grab()
        if on:
            self.canvas.setFocus()
            self.statusBar().showMessage(tr("handles.hint"), 15000)
        self._draw_minima_overlay_mpl()

    # ── Qué tiradores hay ────────────────────────────────────────────────
    def _handle_components(self) -> list:
        """Paneles con tiradores: activos y de un tipo cuyas líneas sabemos
        situar (el sextete solo a 1er orden)."""
        n = self._ui_action_state().n_components
        out = []
        for cp in self.components_panels[:n]:
            if not cp.enabled.isChecked() or cp.kind not in cdraw.DRAWABLE_KINDS:
                continue
            if cp.kind == "Sextete" and cp.quad_treatment != "1st_order":
                continue
            out.append(cp)
        return out

    @staticmethod
    def _panel_values(cp) -> dict[str, float]:
        return {k: float(ctl.value()) for k, ctl in cp.params.items()}

    def _component_color(self, cp) -> str:
        return cp.color or getattr(cp, "_auto_color", "#475569")

    def _draw_component_handles(self) -> None:
        """Pinta los tiradores (o los quita si «Mover» no está activo)."""
        for art in getattr(self, "_handle_artists", []):
            try:
                art.remove()
            except Exception:
                pass
        self._handle_artists = []
        if not self.moving_active:
            return
        ax = self.canvas.ax
        trans = ax.get_xaxis_transform()
        for cp in self._handle_components():
            color = self._component_color(cp)
            for line, x in cdraw.handle_positions(cp.kind, self._panel_values(cp)):
                center = line == cdraw.CENTER
                (m,) = ax.plot([x], [0.965 if center else 0.985], transform=trans,
                               marker="D" if center else "v", ms=8 if center else 9,
                               color=color, mec="white", mew=1.0, zorder=10,
                               clip_on=False)
                self._handle_artists.append(m)
                if center:
                    self._handle_artists.append(ax.text(
                        x, 0.93, str(cp.idx), transform=trans, ha="center", va="top",
                        fontsize=8, color=color, zorder=10, clip_on=False))

    # ── Coger un tirador ─────────────────────────────────────────────────
    def _pick_handle(self, event):
        """``(panel, línea)`` del tirador más cercano al puntero, o ``None``."""
        ax = self.canvas.ax
        best = None
        for cp in self._handle_components():
            for line, x in cdraw.handle_positions(cp.kind, self._panel_values(cp)):
                px = ax.transData.transform((x, 0.0))[0]
                dist = abs(px - event.x)
                if dist <= HANDLE_PICK_PX and (best is None or dist < best[0] - 1e-9):
                    best = (dist, cp, line)
        return None if best is None else (best[1], best[2])

    def _handle_blocker(self, cp, line: int) -> str | None:
        """Por qué no se puede arrastrar ese tirador (``None`` si se puede)."""
        targets = {str(c.get("target")) for c in (self.constraints or [])}
        for name in cdraw.handle_params(cp.kind, line):
            label = tr(f"handles.param_{name}")
            if f"s{cp.idx}_{name}" in targets:
                return tr("handles.blocked_constraint", idx=cp.idx, param=label)
            if cp.params[name].is_fixed():
                return tr("handles.blocked_fixed", idx=cp.idx, param=label)
        return None

    def _handles_press(self, event) -> bool:
        """Clic con «Mover» activo. Devuelve si lo ha atendido."""
        if not self.moving_active or event.button != 1:
            return False
        if getattr(getattr(self, "toolbar", None), "mode", ""):
            return False
        if event.inaxes is not self.canvas.ax or event.xdata is None:
            return False
        picked = self._pick_handle(event)
        if picked is None:
            return True
        cp, line = picked
        why = self._handle_blocker(cp, line)
        if why:
            self.statusBar().showMessage(why, 10000)
            return True
        self._grab = {"cp": cp, "line": line, "start": self._panel_values(cp)}
        self._grab["values"] = dict(self._grab["start"])
        self._start_grab_preview(cp)
        self._update_grab_preview()
        return True

    def _handles_motion(self, event) -> bool:
        if self._grab is None:
            return False
        if event.inaxes is not self.canvas.ax or event.xdata is None:
            return True
        g = self._grab
        g["values"] = cdraw.drag_handle(g["cp"].kind, g["start"], g["line"],
                                        float(event.xdata))
        self._update_grab_preview()
        return True

    def _handles_release(self, event) -> bool:
        if self._grab is None or event.button != 1:
            return False
        g, self._grab = self._grab, None
        if event.inaxes is self.canvas.ax and event.xdata is not None:
            g["values"] = cdraw.drag_handle(g["cp"].kind, g["start"], g["line"],
                                            float(event.xdata))
        self._remove_grab_preview()
        cp, values = g["cp"], g["values"]
        names = cdraw.handle_params(cp.kind, g["line"])
        changes = [(n, g["start"][n], values[n]) for n in names
                   if abs(values[n] - g["start"][n]) > 1e-9]
        if not changes:
            self.canvas.draw_idle()
            return True
        prev = self._building
        self._building = True
        try:
            for name, _old, new in changes:
                cp.params[name].set_value(float(new), widen=True)
        finally:
            self._building = prev
        self._simulate_enabled = True
        self.mark_dirty()
        self._sync_constraint_targets()
        self._refresh_plot()
        self.statusBar().showMessage(tr("handles.moved", idx=cp.idx, changes=", ".join(
            f"{tr(f'handles.param_{n}')} {a:.3f} → {b:.3f}" for n, a, b in changes)), 15000)
        return True

    def _cancel_grab(self) -> None:
        if getattr(self, "_grab", None) is not None:
            self._grab = None
            self._remove_grab_preview()
            self.canvas.draw_idle()

    # ── Vista previa del arrastre ────────────────────────────────────────
    def _start_grab_preview(self, cp) -> None:
        ax = self.canvas.ax
        color = self._component_color(cp)
        (curve,) = ax.plot([], [], color=color, lw=1.6, ls="--", zorder=8, animated=True)
        label = ax.text(0.01, 0.03, "", transform=ax.transAxes, fontsize=9, color=color,
                        zorder=9, animated=True,
                        bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=color, alpha=0.9))
        self._grab_artists = [curve, label]
        self._grab_lines = []
        self.canvas.draw()
        self._grab_background = self.canvas.copy_from_bbox(ax.bbox)

    def _model_of_panel(self, cp, values: dict, v) -> np.ndarray:
        params = {f"s1_{k}": float(x) for k, x in values.items()}
        params.update(self.calib.to_view_state().values_dict())
        comp = Component(idx=1, enabled=True, kind=cp.kind,
                         intensity_mode=cp.intensity_mode, quad_treatment=cp.quad_treatment)
        return np.asarray(model_from_values(np.asarray(v, dtype=float), params, [comp], [],
                                            absorber_model=self.absorber_model), dtype=float)

    def _update_grab_preview(self) -> None:
        g = self._grab
        if g is None or not getattr(self, "_grab_artists", None):
            return
        ax, cp, values = self.canvas.ax, g["cp"], g["values"]
        curve, label = self._grab_artists[:2]
        v = np.asarray(self.file.velocity, dtype=float)
        grid = np.linspace(float(np.min(v)), float(np.max(v)), 600)
        curve.set_data(grid, self._model_of_panel(cp, values, grid))
        positions = cdraw.line_positions(cp.kind, values)
        while len(self._grab_lines) < len(positions):
            ln = ax.axvline(0.0, color=curve.get_color(), lw=0.9, alpha=0.7,
                            zorder=8, animated=True)
            self._grab_lines.append(ln)
            self._grab_artists.append(ln)
        for ln, x in zip(self._grab_lines, positions):
            ln.set_xdata([x, x])
        names = cdraw.handle_params(cp.kind, g["line"])
        label.set_text(tr("handles.component", idx=cp.idx) + ":  " + "  ·  ".join(
            f"{tr(f'handles.param_{n}')} = {values[n]:.3f}" for n in names))
        self.canvas.restore_region(self._grab_background)
        for art in self._grab_artists:
            ax.draw_artist(art)
        self.canvas.blit(ax.bbox)

    def _remove_grab_preview(self) -> None:
        for art in getattr(self, "_grab_artists", []):
            try:
                art.remove()
            except Exception:
                pass
        self._grab_artists = []
        self._grab_lines = []
