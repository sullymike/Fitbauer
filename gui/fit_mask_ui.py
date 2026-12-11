"""Máscara de ajuste en la GUI (Ajuste › Máscara de ajuste).

Con «Marcar máscara» activo, arrastrar sobre el gráfico añade un rango de
velocidad que el ajuste no usa; clic derecho sobre un rango lo quita (Esc
cancela el arrastre). Los rangos se ven siempre sombreados, y el residuo
queda atenuado en ellos. La cuenta vive en :mod:`core.fit_mask` y en el motor
(``FitState.fit_mask``); aquí solo se recoge el gesto, se dibuja y se dice:

- al cambiar la máscara, la barra de estado da los rangos, cuántos canales
  quedan fuera y los avisos (demasiados canales, líneas del modelo tapadas);
- tras el ajuste, el mensaje da χ²ᵣ con y sin máscara (``red_chi2_all``).

El ajuste de distribución todavía no la usa: se avisa en vez de ignorarla
en silencio.
"""

from __future__ import annotations

import numpy as np
from PySide6 import QtGui, QtWidgets

from core import component_drawing as cdraw
from core.fit_mask import (describe_ranges, excluded_channels, mask_warnings,
                           normalize_ranges, remove_range_at)
from mossbauer_i18n import tr

#: Arrastre mínimo (mm/s) para crear un rango: menos es un clic.
MIN_MASK_WIDTH = 0.05
_MASK_FACE = "#94a3b8"


def mask_result_note(stats: dict) -> str:
    """«máscara: 43 de 256 canales fuera; χ²red con todos = 1.28» (vacío sin
    máscara; sin χ²red con todos, solo los canales)."""
    if not stats or not stats.get("n_masked"):
        return ""
    n, total = int(stats["n_masked"]), int(stats.get("n_channels", 0))
    red_all = stats.get("red_chi2_all")
    if red_all is None or not np.isfinite(float(red_all)):
        return tr("mask.channels", n=n, total=total)
    return tr("mask.fit_note", n=n, total=total, all=f"{float(red_all):.4g}")


def draw_mask_spans(canvas, ranges) -> list:
    """Sombrea ``ranges`` en el espectro y atenúa el residuo en ellos.
    Devuelve los artistas (para quitarlos al redibujar)."""
    ax = getattr(canvas, "ax", None)
    if ax is None:
        return []
    ax_res = getattr(canvas, "ax_res", None)
    arts = []
    for lo, hi in normalize_ranges(ranges):
        arts.append(ax.axvspan(lo, hi, facecolor=_MASK_FACE, alpha=0.22, hatch="//",
                               edgecolor="#64748b", lw=0.0, zorder=0.5))
        if ax_res is not None:
            arts.append(ax_res.axvspan(lo, hi, facecolor=ax_res.get_facecolor(),
                                       alpha=0.75, lw=0.0, zorder=5))
            arts.append(ax_res.axvspan(lo, hi, facecolor=_MASK_FACE, alpha=0.18,
                                       lw=0.0, zorder=5.1))
    return arts


class FitMaskMixin:
    # ── Menú ─────────────────────────────────────────────────────────────
    def _build_fit_mask_actions(self, fit_menu: QtWidgets.QMenu) -> None:
        self.act_mask_edit = QtGui.QAction(tr("mask.edit"), self, checkable=True)
        self.act_mask_edit.setToolTip(tr("mask.edit_tip"))
        self.act_mask_edit.toggled.connect(self._on_mask_toggled)
        fit_menu.addAction(self.act_mask_edit)
        self._reg("fit.mask_edit", self.act_mask_edit)
        self.act_mask_clear = QtGui.QAction(tr("mask.clear"), self)
        self.act_mask_clear.triggered.connect(lambda _c=False: self.on_clear_fit_mask())
        self.act_mask_clear.setEnabled(False)
        fit_menu.addAction(self.act_mask_clear)
        self._reg("fit.mask_clear", self.act_mask_clear)
        self._mask_drag = None
        self._mask_artists = []

    @property
    def fit_mask(self) -> list[tuple[float, float]]:
        return list(getattr(self, "_fit_mask", []))

    @property
    def masking_active(self) -> bool:
        act = getattr(self, "act_mask_edit", None)
        return bool(act is not None and act.isChecked())

    def _on_mask_toggled(self, on: bool) -> None:
        if on:
            for name in ("btn_draw", "btn_move"):
                btn = getattr(self, name, None)
                if btn is not None:
                    btn.setChecked(False)
            self._release_toolbar_mode()
            self.canvas.setFocus()
            self.statusBar().showMessage(tr("mask.hint"), 15000)
        self._cancel_mask_drag()

    # ── Cambiar la máscara ───────────────────────────────────────────────
    def set_fit_mask(self, ranges, *, announce: bool = True, dirty: bool = True) -> None:
        """Fija la máscara, la dibuja y (``announce``) dice qué deja fuera."""
        self._fit_mask = normalize_ranges(ranges)
        if hasattr(self, "act_mask_clear"):
            self.act_mask_clear.setEnabled(bool(self._fit_mask))
        if dirty and hasattr(self, "mark_dirty"):
            self.mark_dirty()
        self._draw_fit_mask_overlay()
        if announce:
            self.statusBar().showMessage(self.fit_mask_status(), 20000)

    def on_clear_fit_mask(self) -> None:
        if self.fit_mask:
            self.set_fit_mask([], announce=False)
            self.statusBar().showMessage(tr("mask.cleared"), 10000)

    def fit_mask_line_positions(self) -> list[float]:
        """Líneas del modelo actual (componentes activas de tipo simple)."""
        out: list[float] = []
        n = self._ui_action_state().n_components
        for cp in self.components_panels[:n]:
            if not cp.enabled.isChecked() or cp.kind not in cdraw.DRAWABLE_KINDS:
                continue
            values = {k: float(c.value()) for k, c in cp.params.items()}
            out.extend(float(x) for x in cdraw.line_positions(cp.kind, values))
        return out

    def fit_mask_warnings(self) -> list[str]:
        v = getattr(self.file, "velocity", None)
        if v is None or not self.fit_mask:
            return []
        return [tr(key, **{k: (f"{x:.0f}" if isinstance(x, float) else x)
                           for k, x in data.items()})
                for key, data in mask_warnings(v, self.fit_mask,
                                               self.fit_mask_line_positions())]

    def fit_mask_status(self) -> str:
        """«Máscara: … mm/s · 23 de 256 canales fuera del ajuste · ⚠ …»."""
        if not self.fit_mask:
            return tr("mask.cleared")
        v = getattr(self.file, "velocity", None)
        text = tr("mask.status", ranges=describe_ranges(self.fit_mask))
        if v is not None:
            n_ex = int(excluded_channels(v, self.fit_mask).sum())
            text += " · " + tr("mask.channels", n=n_ex, total=int(np.asarray(v).size))
        warns = self.fit_mask_warnings()
        if warns:
            text += "  ·  ⚠ " + " · ".join(warns)
        return text

    def fit_mask_result_note(self, stats: dict) -> str:
        """Lo que añade la máscara al mensaje del ajuste (vacío sin máscara)."""
        return mask_result_note(stats)

    # ── Ratón ────────────────────────────────────────────────────────────
    def _connect_fit_mask(self) -> None:
        c = self.canvas
        c.mpl_connect("button_press_event", self._on_mask_press)
        c.mpl_connect("motion_notify_event", self._on_mask_motion)
        c.mpl_connect("button_release_event", self._on_mask_release)
        # Esc: el atajo del lienzo de gui/component_drawing_ui.py cancela también esto.

    def _mask_axes(self, event) -> bool:
        axes = [self.canvas.ax, getattr(self.canvas, "ax_res", None)]
        return event.inaxes is not None and event.inaxes in axes and event.xdata is not None

    def _on_mask_press(self, event) -> None:
        if not self.masking_active or self.file.velocity is None:
            return
        if getattr(getattr(self, "toolbar", None), "mode", ""):
            return
        if not self._mask_axes(event):
            return
        x = float(event.xdata)
        if event.button == 3:
            remaining = remove_range_at(self.fit_mask, x)
            if len(remaining) != len(self.fit_mask):
                self.set_fit_mask(remaining)
            return
        if event.button != 1:
            return
        self._mask_drag = {"x0": x, "x1": x}
        self._update_mask_preview()

    def _on_mask_motion(self, event) -> None:
        if self._mask_drag is None or not self._mask_axes(event):
            return
        self._mask_drag["x1"] = float(event.xdata)
        self._update_mask_preview()

    def _on_mask_release(self, event) -> None:
        if self._mask_drag is None or event.button != 1:
            return
        drag, self._mask_drag = self._mask_drag, None
        if self._mask_axes(event):
            drag["x1"] = float(event.xdata)
        self._remove_mask_preview()
        lo, hi = sorted((drag["x0"], drag["x1"]))
        if hi - lo < MIN_MASK_WIDTH:
            self.canvas.draw_idle()
            self.statusBar().showMessage(tr("mask.too_short"), 8000)
            return
        self.set_fit_mask(self.fit_mask + [(lo, hi)])

    def _cancel_mask_drag(self) -> None:
        if getattr(self, "_mask_drag", None) is not None:
            self._mask_drag = None
            self._remove_mask_preview()
            self.canvas.draw_idle()

    def _update_mask_preview(self) -> None:
        self._remove_mask_preview()
        d = self._mask_drag
        lo, hi = sorted((d["x0"], d["x1"]))
        self._mask_preview = self.canvas.ax.axvspan(
            lo, hi, facecolor=_MASK_FACE, alpha=0.35, edgecolor="#475569",
            ls="--", zorder=6)
        self.canvas.draw_idle()

    def _remove_mask_preview(self) -> None:
        art = getattr(self, "_mask_preview", None)
        if art is not None:
            try:
                art.remove()
            except Exception:
                pass
        self._mask_preview = None

    # ── Dibujo ───────────────────────────────────────────────────────────
    def _draw_fit_mask_overlay(self) -> None:
        """Rangos sombreados en el espectro y residuo atenuado en ellos."""
        for art in getattr(self, "_mask_artists", []):
            try:
                art.remove()
            except Exception:
                pass
        self._mask_artists = []
        canvas = getattr(self, "canvas", None)
        if getattr(canvas, "ax", None) is None:
            return
        self._mask_artists = draw_mask_spans(canvas, self.fit_mask)
        canvas.draw_idle()
