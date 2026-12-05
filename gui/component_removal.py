"""Botón «×» de cada componente: borrarla y renumerar las siguientes.

La renumeración (valores, fijos, cotas propias, tipo, modos, color y
ligaduras) la hace :func:`core.component_edit.remove_component` sobre el
``model_state``; aquí se pregunta antes —qué pasa a llamarse cómo, qué
ligaduras se pierden y que el resultado del ajuste deja de valer— y se
vuelca el estado nuevo en los paneles. El hueco del final queda como una
componente nueva por defecto.
"""

from __future__ import annotations

import html

from PySide6 import QtWidgets

from core.component_edit import describe_constraint, remove_component
from mossbauer_i18n import tr


class ComponentRemovalMixin:
    def on_remove_component(self, idx: int) -> bool:
        """Borra la componente ``idx`` tras confirmarlo. Devuelve si se borró."""
        n = self._ui_action_state().n_components
        if n <= 1 or not 1 <= idx <= n:
            return False
        state = self._model_state().to_model_state_dict()
        state["n_components"] = n
        removal = remove_component(state, idx)
        has_result = (self.runtime_results.fit_result is not None
                      or self.runtime_results.distribution_result is not None)
        if not self._confirm_component_removal(idx, n, removal, has_result):
            return False
        self._apply_component_removal(removal)
        partes = [tr("component.removed_status", idx=idx)]
        if removal.renumbered:
            partes.append(tr("component.removed_renumbered", changes=", ".join(
                f"{a}→{b}" for a, b in removal.renumbered.items())))
        if removal.dropped_constraints:
            partes.append(tr("component.removed_constraints",
                             n=len(removal.dropped_constraints)))
        if has_result:
            partes.append(tr("component.removed_result"))
        self.statusBar().showMessage(" · ".join(partes), 15000)
        return True

    def _confirm_component_removal(self, idx: int, n: int, removal,
                                   has_result: bool) -> bool:
        cp = self.components_panels[idx - 1]
        kind = tr(f"kind.{cp.kind}", default=cp.kind)
        lines = [tr("component.remove_question", idx=idx, kind=html.escape(kind))]
        if removal.renumbered:
            lines.append(tr("component.remove_renumber", first=idx + 1, last=n,
                            new_first=idx, new_last=n - 1)
                         if idx + 1 < n else
                         tr("component.remove_renumber_one", old=n, new=n - 1))
        if removal.dropped_constraints:
            items = "".join(f"<li>{html.escape(describe_constraint(c))}</li>"
                            for c in removal.dropped_constraints)
            lines.append(tr("component.remove_constraints") + f"<ul>{items}</ul>")
        if has_result:
            lines.append(tr("component.remove_result"))
        box = QtWidgets.QMessageBox(self)
        box.setIcon(QtWidgets.QMessageBox.Question)
        box.setWindowTitle(tr("component.remove_title", idx=idx))
        box.setText("<p>" + "</p><p>".join(lines) + "</p>")
        box.setStandardButtons(QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel)
        box.setDefaultButton(QtWidgets.QMessageBox.Cancel)
        box.button(QtWidgets.QMessageBox.Yes).setText(tr("component.remove_confirm"))
        self._remove_component_box = box
        return box.exec() == QtWidgets.QMessageBox.Yes

    def _fresh_component_view_state(self, idx: int):
        """Cómo es la componente ``idx`` recién creada (valores y fijos por
        defecto): se construye un panel suelto y se lee."""
        from gui.panels import ComponentPanel
        blank = ComponentPanel(idx)
        try:
            return blank.to_view_state()
        finally:
            blank.deleteLater()

    def _reset_component_panel(self, cp) -> None:
        """Deja el panel ``cp`` como una componente nueva (sin color ni cotas)."""
        fresh = self._fresh_component_view_state(cp.idx)
        key = str(cp.idx)
        state = {"vars": fresh.prefixed_values(), "fixed": fresh.prefixed_fixed(),
                 "bounds_user": {}}
        self._apply_component_panel_state(
            cp, state, {key: fresh.kind}, {key: fresh.intensity_mode},
            {key: fresh.quad_treatment}, {}, {})

    def _apply_component_removal(self, removal) -> None:
        from gui.session_io import _per_component_map
        state = dict(removal.state)
        # El último hueco: una componente nueva, con lo que trae por defecto.
        last = len(self.components_panels)
        fresh = self._fresh_component_view_state(last)
        state["vars"] = {**state.get("vars", {}), **fresh.prefixed_values()}
        state["fixed"] = {**state.get("fixed", {}), **fresh.prefixed_fixed()}
        maps = {name: _per_component_map(state.get(name, {}))
                for name in ("component_kind", "intensity_mode", "quad_treatment",
                             "component_color", "sextet_enabled")}
        maps["component_kind"][str(last)] = fresh.kind
        maps["intensity_mode"][str(last)] = fresh.intensity_mode
        maps["quad_treatment"][str(last)] = fresh.quad_treatment
        maps["component_color"].pop(str(last), None)
        maps["sextet_enabled"][str(last)] = False

        prev_building = self._building
        self._building = True
        try:
            self._sync_component_count(int(state["n_components"]))
            for cp in self.components_panels:
                self._apply_component_panel_state(
                    cp, state, maps["component_kind"], maps["intensity_mode"],
                    maps["quad_treatment"], maps["component_color"],
                    maps["sextet_enabled"])
            self.constraints = list(state.get("constraints") or [])
        finally:
            self._building = prev_building
        # El ajuste anterior incluía la componente borrada: ni sus errores ni
        # su χ² valen para el modelo nuevo.
        self.runtime_results.clear()
        if hasattr(self, "_set_fit_diagnostics"):
            self._set_fit_diagnostics(None)
        self._simulate_enabled = True
        self.mark_dirty()
        self._refresh_fix_locks()
        self._check_layout()
        self._refresh_plot()
