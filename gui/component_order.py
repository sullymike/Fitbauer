"""Añadir una componente de un tipo y cambiar el orden de las componentes.

- *Modelo › Añadir componente ▸* (y el mismo desplegable en la barra): una
  componente nueva del tipo elegido, con los valores por defecto de su tipo, en
  la siguiente casilla libre. En un espectro recién abierto, la componente por
  defecto sin tocar se sustituye (como al dibujar). «Dibujar en el espectro…»
  hace lo mismo con el ratón, sin abrir el editor de mínimos.
- Flechas ↑ ↓ en la cabecera de cada componente y *Modelo › Ordenar por área*:
  la renumeración la hace :func:`core.component_edit.reorder_components` sobre
  el ``model_state`` (valores, fijos, cotas, tipo, modos, color y ligaduras); el
  modelo no cambia, solo su numeración.

El resultado del último ajuste va por número de componente (valores, errores,
covarianza y diagnóstico), así que al reordenar se descarta y se dice; volver a
ajustar parte de los mismos valores y da el mismo resultado.
"""

from __future__ import annotations

from core.component_edit import move_order, order_by_area, reorder_components
from mossbauer_i18n import tr

#: Tipos del submenú principal; el resto va en «Más tipos».
MAIN_KINDS = ("Sextete", "Doblete", "Singlete")
MORE_KINDS = ("Relajacion", "BlumeTjon", "NeelSize")


class ComponentOrderMixin:
    # ── Añadir ───────────────────────────────────────────────────────────
    def on_add_component(self, kind: str = "Sextete") -> int | None:
        """Añade una componente ``kind`` con sus valores por defecto. Devuelve
        su número (``None`` si no queda casilla)."""
        idx = self._draw_target_index()
        if idx is None:
            self.statusBar().showMessage(
                tr("draw.no_slot", n=len(self.components_panels)), 10000)
            return None
        replaced_default = idx == 1 and self._ui_action_state().n_components == 1
        cp = self.components_panels[idx - 1]
        prev_building = self._building
        self._building = True
        try:
            self._sync_component_count(max(idx, self._ui_action_state().n_components))
            cp.unpark()
            cp.type_combo.setCurrentText(kind)
            cp.enabled.setChecked(True)
            cp.reset_to_defaults()
        finally:
            self._building = prev_building
        self._simulate_enabled = True
        self.mark_dirty()
        self._refresh_fix_locks()
        self._check_layout()
        self._refresh_plot()
        msg = tr("component.added", idx=idx, kind=tr(f"kind.{kind}", default=kind))
        if replaced_default:
            msg += " · " + tr("draw.replaced_default")
        self.statusBar().showMessage(msg, 10000)
        return idx

    # ── Reordenar ────────────────────────────────────────────────────────
    def on_move_component(self, idx: int, step: int) -> bool:
        """Sube (``step=-1``) o baja (``+1``) la componente ``idx``."""
        order = move_order(self._ui_action_state().n_components, idx, step)
        return order is not None and self._reorder_components(order)

    def on_sort_components_by_area(self) -> bool:
        """Ordena las componentes activas de mayor a menor área relativa."""
        n = self._ui_action_state().n_components
        areas: dict[int, float] = {}
        if self.file.velocity is not None:
            try:
                active, _abs, pct = self.component_area_percentages()
                areas = {int(j): float(p) for j, p in zip(active, pct)}
            except Exception:
                areas = {}
        if len(areas) < 2:
            self.statusBar().showMessage(tr("component.sort_need_two"), 8000)
            return False
        order = order_by_area(n, areas)
        if order == list(range(1, n + 1)):
            self.statusBar().showMessage(tr("component.sort_already"), 8000)
            return False
        return self._reorder_components(order)

    def _reorder_components(self, order: list[int]) -> bool:
        from gui.session_io import _per_component_map
        n = self._ui_action_state().n_components
        state = self._model_state().to_model_state_dict()
        state["n_components"] = n
        reorder = reorder_components(state, order)
        if not reorder.moved:
            return False
        new = reorder.state
        maps = {name: _per_component_map(new.get(name, {}))
                for name in ("component_kind", "intensity_mode", "quad_treatment",
                             "component_color", "sextet_enabled")}
        had_result = (self.runtime_results.fit_result is not None
                      or self.runtime_results.distribution_result is not None)
        prev_building = self._building
        self._building = True
        try:
            for cp in self.components_panels[:n]:
                cp.unpark()
                self._apply_component_panel_state(
                    cp, new, maps["component_kind"], maps["intensity_mode"],
                    maps["quad_treatment"], maps["component_color"],
                    maps["sextet_enabled"])
            self.constraints = list(new.get("constraints") or [])
            self._sync_component_count(n)
        finally:
            self._building = prev_building
        self.runtime_results.clear()
        if hasattr(self, "_set_fit_diagnostics"):
            self._set_fit_diagnostics(None)
        self._simulate_enabled = True
        self.mark_dirty()
        self._refresh_fix_locks()
        self._check_layout()
        self._refresh_plot()
        msg = tr("component.reordered", changes=", ".join(
            f"{a}→{b}" for a, b in sorted(reorder.moved.items())))
        if had_result:
            msg += " · " + tr("component.reordered_result")
        self.statusBar().showMessage(msg, 15000)
        return True
