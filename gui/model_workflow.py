"""Flujo de modelo, datos, estado e información de la GUI Qt."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6 import QtWidgets

from gui import file_dialogs

from mossbauer_i18n import tr
from core.constants import GLOBAL_PARAM_NAMES, SEXTET_PARAM_NAMES, active_isotope
from core.folding import channel_velocity_axis, detect_fold_center, fold_center_window
from core.spectrum_import import ImportedSpectrum, ImportHints, read_spectrum_file
from core.instruments import is_instrument_bundle
from core.compound_library import is_compounds_file
from core.spectrum_loading import (
    Acquisition, PreparedSpectrum, initial_fold_center, open_spectrum, prepare_spectrum,
)
from core.fit_engine import FitState, resolve_values
from core.result_views import discrete_result_view
from core.reconstruction import (
    component_area_per_depth as core_component_area_per_depth,
    component_area_percentages as core_component_area_percentages,
    component_absorption_area,
    component_params_array,
    dense_velocity_grid,
    reconstruct_discrete_model,
)
from core.session import ModelState
from core.validation import format_validation_issues, validate_fit_state
from gui.controls import ParamControl
from gui.panels import ComponentPanel
from gui.fit_workflow import GuiFitRenderState
from gui.isotope_ui import ref_tr
from gui.state import FileState, FitOptionsState, PlotViewState, UiActionState

ROOT = Path(__file__).resolve().parents[1]



def format_value_error(value, err, fmt: str = ".6g") -> str:
    """«49.906 ± 0.031»: el valor redondeado a la precisión del error (dos
    cifras significativas); sin error, el valor con ``fmt``."""
    import math
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if err is None or not (math.isfinite(err) and err > 0) or not math.isfinite(v):
        return f"{v:{fmt}}"
    nd = max(0, 1 - int(math.floor(math.log10(err))))
    if nd > 8:
        return f"{v:{fmt}} ± {err:.2g}"
    return f"{v:.{nd}f} ± {err:.{nd}f}"


def _value_error_always(value, err, fmt: str = ".6g", mark: str | None = None) -> str:
    """Como ``format_value_error`` pero el ± está siempre: ``mark``
    («(fijo)», «(ligado)») si el parámetro no se ajustó libremente y «± —»
    si no hay error que le corresponda (sin ajuste todavía, o el valor se
    cambió después)."""
    if err is not None:
        txt = format_value_error(value, err, fmt)
        if "±" in txt:
            return txt
    try:
        base = f"{float(value):{fmt}}"
    except (TypeError, ValueError):
        base = str(value)
    if mark:
        return f"{base} {mark}"
    return f"{base} ± —"


def _propagated_error(result, func, shown) -> float | None:
    """Error de una magnitud derivada ``func(valores)`` (Γ₂ real = Γ₁·Γ₂/Γ₁,
    intensidades reales…) por propagación lineal con la covarianza del
    ajuste: σ² = J·Cov·Jᵀ, con J por diferencias centradas respecto a los
    parámetros libres (incluye sus correlaciones). ``None`` si no hay
    covarianza, si no depende de ningún libre o si el valor mostrado ya no
    es el del ajuste."""
    import math
    if result is None or getattr(result, "cov", None) is None or not result.free_keys:
        return None
    base = dict(result.values)
    try:
        f0 = float(func(base))
        jac = np.zeros(len(result.free_keys))
        for j, key in enumerate(result.free_keys):
            if key not in base:
                continue
            x = float(base[key])
            h = max(1e-6, abs(x) * 1e-5)
            vp = dict(base); vp[key] = x + h
            vm = dict(base); vm[key] = x - h
            jac[j] = (float(func(vp)) - float(func(vm))) / (2.0 * h)
        if not np.any(jac):
            return None
        var = float(jac @ np.asarray(result.cov, dtype=float) @ jac)
        err = math.sqrt(var) if var > 0 else None
        shown = float(shown)
    except Exception:
        return None
    if err is None or abs(shown - f0) > _shown_tolerance(err, f0):
        return None
    return err


def _fit_error(result, key: str, shown) -> float | None:
    """Error del ajuste para ``key`` si el valor mostrado es aún el ajustado
    (si se tocó la casilla después, el error ya no le corresponde)."""
    if result is None:
        return None
    err = (getattr(result, "errors", None) or {}).get(key)
    val = (getattr(result, "values", None) or {}).get(key)
    try:
        err = float(err); val = float(val); shown = float(shown)
    except (TypeError, ValueError):
        return None
    if not err > 0:
        return None
    if key == "vmax":
        # El ajuste trabaja con |Vmax|; el signo solo invierte el eje.
        val, shown = abs(val), abs(shown)
    if abs(shown - val) > _shown_tolerance(err, val):
        return None
    return err


def _shown_tolerance(err: float, val: float) -> float:
    """Cuánto puede diferir el valor mostrado del ajustado sin que su error
    deje de valer: medio error, o el redondeo de la casilla (hasta 3
    decimales en BHF o intensidades), lo que sea mayor."""
    return max(0.5 * err, 1e-3 * abs(val), 5e-4 if abs(val) >= 0.05 else 0.0)

class ModelWorkflowMixin:
    def _ui_action_state(self) -> UiActionState:
        """Snapshot ligero de acciones Qt usadas como estado runtime."""
        n_components = (
            int(self.n_components_spin.value())
            if hasattr(self, "n_components_spin") else 1
        )
        plot = PlotViewState(
            show_residual=(
                bool(self.act_show_residual.isChecked())
                if hasattr(self, "act_show_residual") else bool(getattr(self, "_show_residual_pref", True))
            ),
            show_legend=(
                bool(self.act_show_legend.isChecked())
                if hasattr(self, "act_show_legend") else True
            ),
            show_component_fill=(
                bool(self.act_show_component_fill.isChecked())
                if hasattr(self, "act_show_component_fill") else True
            ),
        )
        return UiActionState(n_components=n_components, plot=plot)

    # ── Cambio de modo ───────────────────────────────────────────────────
    def _on_mode_changed(self, idx: int) -> None:
        is_dist = (idx in (1, 2, 3, 4, 5, 6))
        is_deq = (idx == 2)
        is_delta = (idx == 3)
        is_2d = (idx in (4, 5, 6))
        # El mapa topográfico 2D solo pertenece a un ajuste 2D vigente.
        if not is_2d:
            self._dist_map_2d = None
            _prev_fig = getattr(self, "_dist_map_2d_fig", None)
            if _prev_fig is not None:
                _prev_fig.clf()
            self._dist_map_2d_fig = None
            if hasattr(self, "dist_panel"):
                self.dist_panel.btn_show_map.setVisible(False)
        self._sync_component_count(self._ui_action_state().n_components)
        # La visibilidad de dist_panel/sextetes la fija _sync_component_count
        # según el modo y el contenedor (apilado o pestañas).
        # Sincroniza el radio del menú Ajuste → Modo de ajuste (los 7 modos).
        if hasattr(self, "_mode_menu_actions") and 0 <= idx < len(self._mode_menu_actions):
            self._mode_menu_actions[idx].setChecked(True)
        if is_dist:
            # El panel ajusta solo su lista de formas: en 2D solo «2D» y, al
            # volver a 1D desde 2D, Histograma.
            if is_2d:
                self.dist_panel.set_distribution_pair(*self.dist_pair)
            else:
                var = "delta" if is_delta else ("quad" if is_deq else "bhf")
                self.dist_panel.set_distribution_variable(var)
            self._sync_dist_tab_title()
        self._check_layout()
        self._refresh_plot()

    def _sync_dist_tab_title(self) -> None:
        """La pestaña del panel de distribución lleva el nombre de la variable."""
        tabs = getattr(self, "comp_tabs", None)
        if tabs is None:
            return
        idx = tabs.indexOf(self.dist_panel)
        if idx < 0 and getattr(self, "_dist_scroll", None) is not None:
            idx = tabs.indexOf(self._dist_scroll)      # dentro de su área con barra
        if idx >= 0:
            tabs.setTabText(idx, self.dist_panel.title())

    @property
    def is_distribution_mode(self) -> bool:
        return self.mode_combo.currentIndex() in (1, 2, 3, 4, 5, 6)

    @property
    def dist_variable(self) -> str:
        idx = self.mode_combo.currentIndex()
        if idx == 2:
            return "quad"
        if idx == 3:
            return "delta"
        return "bhf"

    @property
    def dist_pair(self) -> tuple[str, str]:
        """Par de variables para modos 2D (eje X, eje Y)."""
        idx = self.mode_combo.currentIndex()
        if idx == 5:
            return ("delta", "quad")   # P(IS, ΔEQ) 2D
        if idx == 6:
            return ("bhf", "delta")    # P(BHF, IS) 2D
        return ("bhf", "quad")         # P(BHF, ΔEQ) 2D (idx==4)

    def _on_model_param_changed(self, *args) -> None:
        self._refresh_fix_locks()
        if not self._building:
            self._simulate_enabled = True
            self.mark_dirty()
        self._sync_absorber_model_from_panel()
        self._sync_constraint_targets()
        self._refresh_plot()

    def _sync_constraint_targets(self) -> None:
        """Actualiza los widgets dependientes cuando hay restricciones lineales activas.

        resolve_values() ya calcula los valores correctos para el plot; este método
        escribe esos valores de vuelta en los spinboxes de los parámetros objetivo.
        set_value() bloquea señales, por lo que no provoca reentrada.
        """
        state = self._build_state()
        if state is None or not state.constraints:
            return
        resolved = resolve_values(state.values, state.components, state.constraints, state.bounds)
        target_keys = {c["target"] for c in state.constraints if "target" in c}
        if not target_keys:
            return
        target_resolved = {k: v for k, v in resolved.items() if k in target_keys}
        # Preserva el valor previo de _building: este método puede ejecutarse
        # dentro de una carga de sesión (paramChanged en cascada) y un False
        # incondicional en el finally desbloqueaba las señales a mitad de carga.
        _prev_building = self._building
        self._building = True
        try:
            for cp in getattr(self, "components_panels", []):
                cp.apply_values(target_resolved)
            calib = getattr(self, "calib", None)
            if calib is not None:
                if "baseline" in target_keys and "baseline" in resolved:
                    calib.baseline.set_value(resolved["baseline"])
                if "slope" in target_keys and "slope" in resolved:
                    calib.slope.set_value(resolved["slope"])
        finally:
            self._building = _prev_building

    def _sync_absorber_model_from_panel(self, *args) -> None:
        if hasattr(self, "calib"):
            self.absorber_model = self.calib.to_view_state().absorber_model
            if hasattr(self, "dist_panel"):
                self.dist_panel.set_absorber_model(self.absorber_model)

    def _set_quick_action_buttons_enabled(self, enabled: bool) -> None:
        for name in ("btn_sim_fit", "btn_sim_auto_min", "btn_sim_ai"):
            btn = getattr(self, name, None)
            if btn is not None:
                btn.setEnabled(bool(enabled))

    def _active_bhf_controls(self) -> list[ParamControl]:
        """Controles BHF que participan en operaciones de escritura de la UI."""
        controls: list[ParamControl] = []
        for cp in getattr(self, "components_panels", []):
            comp_state = cp.to_view_state()
            if comp_state.enabled and comp_state.kind in ("Sextete", "Relajacion", "BlumeTjon", "NeelSize"):
                ctl = cp.params.get("bhf")  # widget necesario para fijarlo
                if ctl is not None:
                    controls.append(ctl)
        return controls

    def _active_bhf_fixed_flags(self) -> list[bool]:
        """Snapshot de los flags 'fixed' de BHF de sextetes activos."""
        flags: list[bool] = []
        for cp in getattr(self, "components_panels", []):
            comp_state = cp.to_view_state()
            if comp_state.enabled and comp_state.kind in ("Sextete", "Relajacion", "BlumeTjon", "NeelSize"):
                flags.append(comp_state.is_fixed("bhf"))
        return flags

    def _on_fit_velocity_toggled(self, checked: bool) -> None:
        """Al activar 'Ajustar Vmax', fija BHF y muestra el aviso de Tk.

        Solo si lo activa el usuario: al cargar una sesión (``_building``) los
        candados son los guardados."""
        if not checked or self._building:
            return
        for ctl in self._active_bhf_controls():
            ctl.set_fixed(True)
        QtWidgets.QMessageBox.information(
            self,
            tr("msg.fit_velocity_title"),
            tr("msg.fit_velocity_info"),
        )

    def _on_show_residual_toggled(self, checked: bool) -> None:
        """Reserva o libera el espacio de la diferencia y persiste la opción."""
        if hasattr(self, "canvas"):
            self.canvas.residual_pref = bool(checked)
            # Sin fichero cargado, _refresh_plot no redibuja: actualiza el
            # marcador de 'sin fichero' con la nueva disposición.
            if self.file.velocity is None:
                self.canvas.show_no_file()
        self._save_settings()

    # ── Referencia de δ en los paneles (fuente / α-Fe) ──────────────────
    @property
    def calibration_info(self) -> dict | None:
        return getattr(self, "_calibration_info", None)

    @calibration_info.setter
    def calibration_info(self, info: dict | None) -> None:
        # Cambiar de calibración cambia la referencia con la que se ve δ.
        self._calibration_info = info
        self._refresh_delta_reference()

    def delta_reference(self) -> tuple[float, str]:
        """(δ(α-Fe) que se resta al mostrar δ, estado): "alpha" si la opción
        está activa y la calibración trae δ(α-Fe); "missing" si está activa
        pero no lo trae; "source" si está desactivada."""
        if not getattr(self, "delta_vs_alpha", False):
            return 0.0, "source"
        iso = self.calibration_iso_ref()
        return (0.0, "missing") if iso is None else (float(iso), "alpha")

    def _refresh_delta_reference(self) -> None:
        panels = getattr(self, "components_panels", None)
        if not panels:
            return
        iso, state = self.delta_reference()
        if state == "alpha":
            tip = ref_tr("delta_ref.tip_alpha", iso=f"{iso:+.4f}")
        elif state == "missing":
            tip = ref_tr("delta_ref.tip_missing")
        else:
            tip = ref_tr("delta_ref.tip_source")
        key = (iso, state, tip)
        if key == getattr(self, "_delta_ref_applied", None):
            return
        self._delta_ref_applied = key
        for cp in panels:
            cp.set_delta_reference(iso, state, tip)

    def _on_delta_vs_alpha_toggled(self, checked: bool) -> None:
        self.delta_vs_alpha = bool(checked)
        self._refresh_delta_reference()
        self._update_info_panel()
        self._save_settings()

    def _on_compact_params_toggled(self, checked: bool) -> None:
        self.compact_params = bool(checked)
        self._apply_compact_params()
        self._save_settings()

    def _param_label(self, key: str) -> tuple[str, int | None]:
        """(rótulo legible, índice de componente o None) de una clave interna.

        Usa el rótulo que muestra el propio control (traducido y propio del
        tipo de componente: el ΔEQ de un doblete no es el 2ε de un sextete).
        """
        import re
        from gui.controls import ParamControl
        m = re.fullmatch(r"s(\d+)_(\w+)", key)
        if m:
            idx, name = int(m.group(1)), m.group(2)
            panels = getattr(self, "components_panels", [])
            ctl = panels[idx - 1].params.get(name) if 0 < idx <= len(panels) else None
            # El rótulo de la referencia del valor interno (δ «fuente»): los
            # avisos que lo usan dan valores internos, no los mostrados.
            label = (getattr(ctl, "source_label", None)
                     or getattr(ctl, "_label_text", None)
                     or tr(f"slider.s_{name}", default=name))
            return label, idx
        ctl = getattr(getattr(self, "calib", None), key, None)
        if isinstance(ctl, ParamControl):
            return ctl._label_text, None
        return tr(f"slider.{key}", default=key), None

    def _param_display_name(self, key: str) -> str:
        """«Γ 1,6 (global) · comp. 2» para ``s2_gamma1``; «Pendiente» para ``slope``."""
        label, idx = self._param_label(key)
        if idx is None:
            return label
        return tr("limits.param_in_comp", param=label, idx=idx,
                  default="{param} · comp. {idx}")

    def _show_validation_issues(self, issues, bounds=None) -> None:
        """Aviso de parámetros no válidos, con nombres legibles y un botón que
        abre la ventana de límites cuando el problema es un valor fuera de
        ellos."""
        box = QtWidgets.QMessageBox(self)
        box.setIcon(QtWidgets.QMessageBox.Icon.Warning)
        box.setWindowTitle(tr("msg.validation_title", default="Parámetros no válidos"))
        box.setText(format_validation_issues(issues))
        fuera = [i.key for i in issues if i.key in (bounds or {})]
        btn_lim = None
        if fuera and hasattr(self, "on_param_limits"):
            from core.session import clean_user_bounds
            propias = clean_user_bounds(self._model_state().user_bounds)
            # Cota propia de la componente (casillas mín/máx del panel) o la
            # general de Vista › Límites de parámetros: el aviso dice cuál.
            if any(k in propias for k in fuera):
                box.setInformativeText(tr("valid.limits_hint_own"))
            else:
                box.setInformativeText(tr("valid.limits_hint"))
                btn_lim = box.addButton(tr("valid.open_limits"),
                                        QtWidgets.QMessageBox.ButtonRole.ActionRole)
        box.addButton(QtWidgets.QMessageBox.StandardButton.Ok)
        box.exec()
        if btn_lim is not None and box.clickedButton() is btn_lim:
            self.on_param_limits()

    def _param_short_name(self, key: str) -> str:
        """Rótulo corto para tablas: «ΔEQ (2)» para ``s2_quad``."""
        label, idx = self._param_label(key)
        return label if idx is None else f"{label} ({idx})"

    def _fixed_params_text(self, keys: list[str]) -> str:
        """Parámetros fijos agrupados: «comp. 1: Γ 2,5 / Γ₁, I13 · Curvatura…»."""
        generales: list[str] = []
        por_comp: dict[int, list[str]] = {}
        for key in keys:
            label, idx = self._param_label(key)
            if idx is not None:
                # Los ocultos (p. ej. I₃, referencia siempre fija) no aportan.
                ctl = self.components_panels[idx - 1].params.get(key.split("_", 1)[1])
                if ctl is not None and ctl.isHidden():
                    continue
            if idx is None:
                generales.append(label)
            else:
                por_comp.setdefault(idx, []).append(label)
        partes = [tr("info.comp_short", idx=idx, default="comp. {idx}") + ": " + ", ".join(labs)
                  for idx, labs in sorted(por_comp.items())]
        if generales:
            partes.append(", ".join(generales))
        return " · ".join(partes) if partes else tr("info.none")

    def _bound_warnings(self, result=None) -> list[str]:
        """Avisos de cotas del último ajuste discreto.

        Parámetros libres pegados a una cota (su error no tiene sentido) y
        parámetros dependientes de una restricción que quedan fuera de sus
        cotas propias (las restricciones mandan sobre las cotas).
        """
        from core.fit_engine import parameters_at_bounds
        result = result if result is not None else self.runtime_results.fit_result
        if result is None or not getattr(result, "bounds", None):
            return []
        out = []
        for key, value, side, bound in parameters_at_bounds(result):
            kw = dict(param=self._param_display_name(key),
                      value=f"{value:.5g}", bound=f"{bound:.5g}")
            out.append(tr("limits.at_bound_min", **kw) if side == "min"
                       else tr("limits.at_bound_max", **kw))
        for key, v in self._dependent_outside(result):
            out.append(tr("limits.dependent_outside", param=self._param_display_name(key),
                          value=f"{v:.5g}",
                          default="{param} = {value} fuera de sus cotas (lo fija una restricción)"))
        return out

    def _param_control(self, key: str):
        """El ``ParamControl`` de una clave interna (``s2_gamma1``, ``vmax``…)."""
        import re
        from gui.controls import ParamControl
        m = re.fullmatch(r"s(\d+)_(\w+)", key)
        if m:
            idx, name = int(m.group(1)), m.group(2)
            panels = getattr(self, "components_panels", [])
            return panels[idx - 1].params.get(name) if 0 < idx <= len(panels) else None
        ctl = getattr(getattr(self, "calib", None), key, None)
        return ctl if isinstance(ctl, ParamControl) else None

    def _refresh_bound_marks(self) -> None:
        """Marca en los paneles los parámetros que el último ajuste discreto
        dejó en una cota (los mismos que avisa ``_bound_warnings``).

        Solo mientras el control conserva el valor ajustado: si el usuario lo
        cambia, o ya no hay ajuste vigente, la marca desaparece.
        """
        from core.fit_engine import parameters_at_bounds
        from gui.controls import ParamControl
        controls: list = []
        for cp in getattr(self, "components_panels", []):
            controls.extend(cp.params.values())
        calib = getattr(self, "calib", None)
        if calib is not None:
            controls.extend(c for c in vars(calib).values() if isinstance(c, ParamControl))
        hits: dict[int, str] = {}
        runtime = getattr(self, "runtime_results", None)
        result = runtime.fit_result if runtime is not None else None
        if result is not None and getattr(result, "bounds", None):
            accion = tr("diag.bounds_action")
            for key, value, side, bound in parameters_at_bounds(result):
                ctl = self._param_control(key)
                if ctl is None:
                    continue
                tol = max(1e-9, 1e-6 * max(1.0, abs(value)))
                if abs(ctl.value() - value) > tol:
                    continue
                kw = dict(param=self._param_display_name(key),
                          value=f"{value:.5g}", bound=f"{bound:.5g}")
                msg = tr("limits.at_bound_min", **kw) if side == "min" \
                    else tr("limits.at_bound_max", **kw)
                hits[id(ctl)] = f"{msg}\n{accion}"
        for ctl in controls:
            ctl.set_bound_hit(hits.get(id(ctl)))

    def _dependent_outside(self, result) -> list[tuple[str, float]]:
        """Dependientes de una restricción que quedan fuera de sus cotas propias."""
        from core.session import clean_user_bounds
        if result is None:
            return []
        targets = {c.get("target") for c in self.enabled_constraints()}
        out = []
        for key, (lo, hi) in clean_user_bounds(self._model_state().user_bounds).items():
            if key not in targets or key not in result.values:
                continue
            v = float(result.values[key])
            if (lo is not None and v < lo) or (hi is not None and v > hi):
                out.append((key, v))
        return out

    def _clip_start_to_user_bounds(self, state) -> list[str]:
        """Lleva a su cota los valores de partida libres que caen fuera de
        una cota propia; devuelve sus nombres para el aviso."""
        from core.session import clean_user_bounds
        out = []
        for key in clean_user_bounds(self._model_state().user_bounds):
            if key not in state.values or state.fixed.get(key, False) or key not in state.bounds:
                continue
            lo, hi = state.bounds[key]
            v = float(state.values[key])
            if v < lo or v > hi:
                state.values[key] = min(max(v, lo), hi)
                out.append(self._param_display_name(key))
        return out

    def _fit_strategy(self) -> str:
        combo = getattr(self, "strategy_combo", None)
        return combo.currentText() if combo is not None else "explore"

    def _max_step_frac(self) -> float:
        spin = getattr(self, "max_step_spin", None)
        if spin is None or self._fit_strategy() != "local":
            return 0.0
        return float(spin.value())

    def _on_strategy_changed(self, *_):
        local = self._fit_strategy() == "local"
        spin = getattr(self, "max_step_spin", None)
        if spin is not None:
            spin.setEnabled(local)

    def on_component_limits(self) -> None:
        """Ajuste › Cotas por componente…: tabla con todas las cotas propias."""
        from gui.fit_limits_dialog import ComponentLimitsDialog
        dlg = ComponentLimitsDialog(self)
        self._component_limits_dialog = dlg
        dlg.exec()

    def _apply_compact_params(self) -> None:
        """Aplica el modo compacto a TODOS los controles de parámetro.

        Compacto = el ``ParamControl`` pierde el slider y pasa de dos filas a
        una. Un sextete cae de 397 px a 177 (con los no aplicables ya ocultos),
        así que caben dos o tres componentes donde antes uno. Se aplica también
        a calibración y distribución: es una preferencia de densidad de la
        interfaz, y dejar unos paneles compactos y otros no se ve descuadrado.
        """
        compacto = bool(getattr(self, "compact_params", False))
        for panel in getattr(self, "components_panels", []):
            panel.set_compact(compacto)
        for nombre in ("calib", "dist_panel"):
            panel = getattr(self, nombre, None)
            if panel is None:
                continue
            for ctl in vars(panel).values():
                if isinstance(ctl, ParamControl):
                    ctl.set_compact(compacto)
        self._check_layout()

    # ── Helpers UI ───────────────────────────────────────────────────────
    def _lockable_controls(self) -> list[ParamControl]:
        """Lo que fija/libera el candado global: línea base, pendiente, la
        escala de saturación si el absorbente es grueso, y lo ajustable de
        cada componente activa."""
        calib = getattr(self, "calib", None)
        if calib is None:
            return []
        ctls = [calib.baseline, calib.slope]
        if calib.absorber_model == "thickness":
            ctls.append(calib.sat_scale)
        for cp in getattr(self, "components_panels", []):
            if cp.enabled.isChecked():
                ctls.extend(cp.lockable_params())
        return ctls

    def _refresh_fix_locks(self) -> None:
        group = getattr(self, "fix_group", None)
        if group is None:
            return
        self.btn_sim_free_all.refresh()
        guided = getattr(self, "guided_panel", None)
        if guided is not None:
            guided.refresh_lock()
        for cp in getattr(self, "components_panels", []):
            cp.lock_btn.refresh()

    def _on_global_lock_used(self) -> None:
        # Las memorias de cada componente ya no valen tras un cambio global.
        for cp in self.components_panels:
            cp.fix_group.memory = None
            cp.after_bulk_fix()
        self._on_fix_state_changed()

    def _on_fix_state_changed(self) -> None:
        """Solo cambió qué está fijo (candados): sesión modificada, panel de
        estado (marca «fijo») y candados; la curva es la misma, no se
        recalcula ni se redibuja."""
        if not self._building:
            self.mark_dirty()
        self._refresh_fix_locks()
        self._update_info_panel()

    def _set_all_fixed(self, value: bool) -> None:
        if getattr(self, "fix_group", None) is not None:
            self.fix_group.memory = None
            for cp in self.components_panels:
                cp.fix_group.memory = None
        self._building = True
        for ctl in (self.calib.baseline, self.calib.slope, self.calib.sat_scale):
            ctl.set_fixed(value)
        for cp in self.components_panels:
            for name, ctl in cp.params.items():
                # int3 (intensidad de referencia = 1) permanece siempre fija,
                # igual que en Tk; no se libera con "Liberar todos".
                # Tampoco el campo del imán (BEXT): es un dato del experimento.
                if name in ("int3", "relax_bext"):
                    ctl.set_fixed(True)
                    continue
                ctl.set_fixed(value)
        self._building = False
        self._refresh_fix_locks()
        self._refresh_plot()

    def _drive_form(self) -> str:
        return self.calib.to_view_state().drive_form

    def _fold_mode(self) -> str:
        return self.calib.to_view_state().fold_mode

    def _update_center_range(self, n: int) -> None:
        """Rango del control del centro para ``n`` canales (N/2 ± el margen de
        Parámetros; en seno, el de la fase). Antes era fijo, 250–263, y con
        1024 canales recortaba el centro (~512) a 263."""
        self.calib.center.set_range(*fold_center_window(n, drive_form=self._drive_form()))

    def _detect_center(self, counts: np.ndarray) -> float:
        """Punto de plegado (fase en seno) según la forma de onda y el modo."""
        return detect_fold_center(counts, drive_form=self._drive_form(),
                                  fold_mode=self._fold_mode())

    def _acquisition(self) -> Acquisition:
        """Forma de onda, plegado y sentido del panel."""
        st = self.calib.to_view_state()
        return Acquisition(st.drive_form, st.fold_mode, bool(st.reverse_velocity))

    def _read_like_active(self, path: Path) -> ImportedSpectrum:
        """Lee otro fichero (serie, comparación) como el espectro activo: mismas
        correcciones de lectura (las del equipo). Exige cuentas por canal."""
        profile = self._instrument_profile(getattr(self.file, "instrument", None))
        if profile is not None:
            hints = profile.import_hints
        else:
            # Correcciones del fichero activo, salvo su rango de líneas, que
            # es de ese fichero.
            d = dict(getattr(self.file, "import_hints", None) or {})
            d.pop("data_start", None)
            d.pop("data_end", None)
            hints = ImportHints.from_dict(d) if d else None
        imported = read_spectrum_file(path, hints)
        if imported.x_kind != "channel" or not imported.is_counts:
            raise ValueError(tr("load.not_channel_counts", name=Path(path).name,
                                default="{name} does not contain counts per channel."))
        return imported

    def _prepare_like_active(self, counts: np.ndarray, vmax: float | None = None,
                             path: Path | None = None) -> PreparedSpectrum:
        """Prepara otras cuentas como las del espectro activo: misma forma de
        onda, plegado, recorte, sentido y (salvo ``vmax``) Vmax del panel.
        Con ``path``, el centro de un ajuste previo de NORMOS si lo hay."""
        return prepare_spectrum(
            counts, self._acquisition(),
            self.calib.to_view_state().vmax if vmax is None else vmax,
            path=path, edge_trim=int(getattr(self, "_edge_trim", 0)))

    def _prepare_series_file(self, path: Path):
        """Un fichero de una serie listo para ajustar, con la calibración de su
        equipo si el activo se abrió con uno. Devuelve ``(vmax, calibración,
        preparado)``: ``vmax`` es la del equipo (``None`` = la del panel) y la
        calibración, la fila para la tabla de resultados (o ``None``)."""
        from core.batch_fit import prepare_series_spectrum
        return prepare_series_spectrum(path, self._series_reading(),
                                       self._instrument_library())

    def _series_reading(self):
        """Cómo se leen ahora los ficheros de una serie (o de una comparación):
        como el espectro activo. La ventana de la serie lo fija al tomar la
        plantilla (:class:`core.batch_fit.SeriesReading`)."""
        from core.batch_fit import SeriesReading
        instrument = getattr(self.file, "instrument", None)
        profile = self._instrument_profile(instrument)
        if profile is not None:
            hints = profile.import_hints.to_dict()
        else:
            # Correcciones del fichero activo, salvo su rango de líneas, que
            # es de ese fichero.
            hints = dict(getattr(self.file, "import_hints", None) or {})
            hints.pop("data_start", None)
            hints.pop("data_end", None)
        st = self.calib.to_view_state()
        path = getattr(self.file, "path", None)
        return SeriesReading(
            import_hints=hints or None,
            instrument=instrument if profile is not None else None,
            drive_form=st.drive_form, fold_mode=st.fold_mode,
            reverse=bool(st.reverse_velocity), vmax=float(st.vmax),
            edge_trim=int(getattr(self, "_edge_trim", 0)),
            sextet_pattern=str(getattr(self, "sextet_pattern", "normos")),
            isotope=self.isotope,
            sigma_vmax=self._calibration_sigma_vmax(),
            source=Path(path).name if path else "")

    def _fold_counts_for_center(self, center: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Dobla las cuentas o las deja sin doblar (seno o modo sin doblar)."""
        if self.file.counts is None:
            raise ValueError("No hay cuentas cargadas")
        prep = prepare_spectrum(self.file.counts, self._acquisition(), None, center=center,
                                edge_trim=int(getattr(self, "_edge_trim", 0)))
        return prep.folded, prep.sigma, prep.y

    def _velocity_for_folded(self, n_points: int) -> np.ndarray:
        """Eje de velocidad de los datos (doblados, por canal o senoidal).

        El mismo que la serie y la sesión sin GUI: al doblar, el recorte de
        bordes se deduce de ``n_points``. Antes se pasaba el recorte mínimo
        fijo (0) y, si el recorte adaptativo quitaba canales, el eje se
        estiraba a ±Vmax sobre menos puntos (escala ~0.8 % mayor).
        """
        if self.file.counts is None:
            return np.array([], dtype=float)
        calib_state = self.calib.to_view_state()
        center = float(self.file.center) if self.file.center is not None else float(calib_state.center)
        return channel_velocity_axis(
            self.file.counts.size, calib_state.vmax, n_points, center=center,
            fold_mode=calib_state.fold_mode, drive_form=calib_state.drive_form,
            reverse=calib_state.reverse_velocity)

    def _refold_current_data(self, center: float) -> None:
        """Recalcula datos normalizados/sigma/eje cuando cambia el folding point."""
        if self.file.counts is None:
            return
        folded, sigma, y = self._fold_counts_for_center(center)
        self.file.folded = folded
        self.file.center = float(center)
        self.file.norm_factor = float(np.percentile(folded, 90)) if folded.size else 1.0
        self.file.norm_factor = self.file.norm_factor or 1.0
        self.file.sigma = sigma
        self.file.y_data = y
        self.file.velocity = self._velocity_for_folded(folded.size)

    def _on_center_value_changed(self, center: float) -> None:
        if self._building or self.file.counts is None:
            return
        self._refold_current_data(float(center))
        if self.file.path is not None:
            self.file_label.setText(f"<b>{self.file.path.name}</b><br>" +
                                    tr("file.label_info", n=self.file.counts.size,
                                       center=f"{float(center):.3f}",
                                       norm=f"{self.file.norm_factor:.4g}"))
        self.statusBar().showMessage(tr("status.refolded", center=f"{float(center):.4f}", default=f"Refolded with center={float(center):.4f}"), 3000)
        self._refresh_plot()

    def _on_drive_form_changed(self) -> None:
        """Cambio triangular↔seno: re-detecta el centro y recomputa los datos.

        Cambiar la forma de onda cambia el tamaño de los arrays (doblar vs no
        doblar), así que hay que recomputar folded/velocidad/σ desde las cuentas.
        """
        if self._building or self.file.counts is None:
            self._refresh_plot()
            return
        counts = self.file.counts
        center = initial_fold_center(counts, self._acquisition(), self.file.path)
        self._building = True
        try:
            self._update_center_range(counts.size)
            self.calib.center.set_value(center)
        finally:
            self._building = False
        self._refold_current_data(float(center))
        self._refresh_plot()

    # ── Resumen de estado y parámetros (paridad con la GUI Tk) ───────────
    def _component_states(self):
        return [cp.to_view_state() for cp in self.components_panels]

    def _active_component_states(self):
        return [state for state in self._component_states() if state.enabled]

    def _active_components(self) -> list[ComponentPanel]:
        # Compatibilidad: algunas acciones aún necesitan modificar widgets.
        return [cp for cp in self.components_panels if cp.to_view_state().enabled]

    def active_param_keys(self) -> list[str]:
        keys = list(GLOBAL_PARAM_NAMES)
        keys.extend(("curv", "curv3", "curv4"))
        if self.absorber_model == "thickness":
            keys.append("sat_scale")
        elif self.absorber_model == "transmission":
            keys.append("src_fwhm")
        for comp_state in self._active_component_states():
            keys.extend(f"s{comp_state.idx}_{name}" for name in SEXTET_PARAM_NAMES)
            if comp_state.kind == "Sextete":
                keys.extend((f"s{comp_state.idx}_texture", f"s{comp_state.idx}_beta",
                             f"s{comp_state.idx}_eta", f"s{comp_state.idx}_phi",
                             f"s{comp_state.idx}_bex", f"s{comp_state.idx}_gax"))
        return keys

    def _fixed_param_keys(self) -> list[str]:
        fixed = []
        calib_state = self.calib.to_view_state()
        if calib_state.is_fixed("baseline"):
            fixed.append("baseline")
        if calib_state.is_fixed("slope"):
            fixed.append("slope")
        if calib_state.absorber_model == "thickness" and calib_state.is_fixed("sat_scale"):
            fixed.append("sat_scale")
        if calib_state.is_fixed("curv"):
            fixed.append("curv")
        if calib_state.is_fixed("curv3"):
            fixed.append("curv3")
        if calib_state.is_fixed("curv4"):
            fixed.append("curv4")
        if calib_state.absorber_model == "transmission" and calib_state.is_fixed("src_fwhm"):
            fixed.append("src_fwhm")
        for comp_state in self._active_component_states():
            for name in SEXTET_PARAM_NAMES:
                if comp_state.is_fixed(name):
                    fixed.append(f"s{comp_state.idx}_{name}")
        return fixed

    def _component_params_array(self, cp: ComponentPanel, values: dict[str, float] | None = None) -> np.ndarray:
        comp_state = cp.to_view_state() if hasattr(cp, "to_view_state") else cp
        return component_params_array(comp_state, values)

    def component_area_from_params(self, kind: str, p: np.ndarray) -> float:
        return component_absorption_area(kind, p, self.file.velocity)

    def component_area_percentages(
        self, values: dict[str, float] | None = None
    ) -> tuple[list[int], np.ndarray, np.ndarray]:
        calib_state = self.calib.to_view_state()
        return core_component_area_percentages(
            self._active_component_states(),
            self.file.velocity,
            values,
            constraints=self.enabled_constraints(),
            line_profile_kind=calib_state.line_profile,
            voigt_sigma=calib_state.voigt_sigma,
        )

    def component_percentage_errors(self) -> dict[int, float]:
        return self.component_area_errors()[0]

    def component_area_errors(self) -> tuple[dict[int, float], dict[int, float]]:
        """Errores del área relativa (%) y de la absoluta (mm/s) de cada
        componente, propagados con la covarianza del último ajuste."""
        result = self.runtime_results.fit_result
        if result is None or result.cov is None or not result.free_keys:
            return {}, {}
        base_values = dict(result.values)
        active, _areas, _pct0 = self.component_area_percentages(base_values)
        if not active:
            return {}, {}
        jac = np.zeros((len(active), len(result.free_keys)), dtype=float)
        jac_a = np.zeros_like(jac)
        for j, key in enumerate(result.free_keys):
            if key not in base_values:
                continue
            x = float(base_values[key])
            step = max(1e-6, abs(x) * 1e-5)
            vals_p = base_values.copy(); vals_m = base_values.copy()
            vals_p[key] = x + step
            vals_m[key] = x - step
            _a, area_p, pct_p = self.component_area_percentages(vals_p)
            _a, area_m, pct_m = self.component_area_percentages(vals_m)
            jac[:, j] = (pct_p - pct_m) / (2.0 * step)
            jac_a[:, j] = (area_p - area_m) / (2.0 * step)
        try:
            errs = np.sqrt(np.maximum(np.diag(jac @ result.cov @ jac.T), 0.0))
            errs_a = np.sqrt(np.maximum(np.diag(jac_a @ result.cov @ jac_a.T), 0.0))
        except Exception:
            return {}, {}
        return ({idx: float(e) for idx, e in zip(active, errs)},
                {idx: float(e) for idx, e in zip(active, errs_a)})

    def _refresh_component_areas(self, pct_active=(), percentages=(),
                                 pct_errors: dict | None = None) -> None:
        """Área relativa en la cabecera de cada componente (con dos o más
        activas) y, si se pide, la profundidad vista como área absoluta."""
        panels = getattr(self, "components_panels", None)
        if not panels:
            return
        pct = dict(zip(pct_active, percentages)) if len(pct_active) > 1 else {}
        pct_errors = pct_errors or {}
        for cp in panels:
            cp.set_area_share(pct.get(cp.idx), pct_errors.get(cp.idx))
        factors: dict[int, float] = {}
        if getattr(self, "depth_as_area", False):
            calib_state = self.calib.to_view_state()
            try:
                factors = core_component_area_per_depth(
                    self._active_component_states(), self.file.velocity,
                    constraints=self.enabled_constraints(),
                    line_profile_kind=calib_state.line_profile,
                    voigt_sigma=calib_state.voigt_sigma)
            except Exception:
                factors = {}
            # Las inactivas también se ven como área (con sus parámetros).
            missing = [cp for cp in panels if cp.idx not in factors]
            if missing:
                try:
                    factors.update(core_component_area_per_depth(
                        [cp.to_view_state() for cp in missing], self.file.velocity,
                        line_profile_kind=calib_state.line_profile,
                        voigt_sigma=calib_state.voigt_sigma))
                except Exception:
                    pass
        for cp in panels:
            cp.set_depth_as_area(factors.get(cp.idx) if factors else None)

    def component_colors(self) -> dict[int, str]:
        """Colores elegidos a mano (``{idx: "#rrggbb"}``); el resto, paleta."""
        return {cp.idx: cp.color for cp in getattr(self, "components_panels", [])
                if getattr(cp, "color", None)}

    def _on_component_color_changed(self) -> None:
        if not self._building:
            self.mark_dirty()
        self._refresh_plot()

    def _on_depth_as_area_toggled(self, checked: bool) -> None:
        self.depth_as_area = bool(checked)
        self._update_info_panel()
        if not hasattr(self, "info_panel"):
            self._refresh_component_areas()
        self._save_settings()

    def calibration_iso_ref(self) -> float | None:
        """δ del α-Fe de la calibración, en la escala de velocidad del patrón
        activo (se convierte igual que su Vmax)."""
        info = self.applied_calibration()
        if not info:
            return None
        value = info.get("isomer_shift")
        try:
            iso = float(value) if value not in (None, "") else None
        except (TypeError, ValueError):
            return None
        return None if iso is None else iso * self._calibration_scale()

    def phase_delta_offset(self) -> float:
        """Lo que se resta a δ (respecto a la fuente) para compararlo con la
        base de fases, que está referida al α-Fe: el δ(α-Fe) de la
        calibración, o 0 si no lo hay (entonces se compara tal cual)."""
        iso = self.calibration_iso_ref()
        return float(iso) if iso is not None else 0.0

    def calibration_fit_uncertainties(self) -> tuple[float | None, float | None]:
        """σ(Vmax) y σ(δ de la componente 1) del ajuste actual, para guardarlas
        con la calibración que da este α-Fe; ``None`` si ese parámetro no se
        ajustó o se tocó después."""
        res = self.runtime_results.fit_result
        vmax = float(self.calib.to_view_state().vmax)
        delta = float(self.components_panels[0].to_view_state().value("delta"))
        sv = _fit_error(res, "vmax", abs(vmax)) or _fit_error(res, "vmax", vmax)
        return sv, _fit_error(res, "s1_delta", delta)

    def calibration_iso_sigma(self) -> float | None:
        """σ del δ(α-Fe) de la calibración, en la escala del patrón activo."""
        info = self.applied_calibration()
        for key in ("isomer_shift_uncertainty", "isomer_shift_error", "sigma_isomer_shift"):
            try:
                v = float(info.get(key))
            except (TypeError, ValueError):
                continue
            if v > 0:
                return v * self._calibration_scale()
        return None

    def corrected_delta_text(self, comp_state, iso_ref: float, res) -> str:
        """δ referido al α-Fe con su error: σ² = σ_δ² (ajuste) + σ_IS² (calibración)
        + (δ_corr·σ_V/V)² (la escala de velocidades de la calibración)."""
        import math
        delta = float(comp_state.value("delta"))
        dc = delta - iso_ref
        s_d = _fit_error(res, f"s{comp_state.idx}_delta", delta)
        s_i = self.calibration_iso_sigma()
        s_v = self._calibration_sigma_vmax()
        vmax = abs(float(self.calib.to_view_state().vmax)) or 1.0
        partes = [s for s in (s_d, s_i, (abs(dc) * s_v / vmax) if s_v else None) if s]
        err = math.sqrt(sum(s * s for s in partes)) if partes else None
        txt = tr("info.delta_corrected", value=format_value_error(dc, err),
                 ref=format_value_error(iso_ref, s_i))
        if err is not None and s_i is None:
            txt += " " + tr("info.calib_no_iso_sigma")
        return txt

    def calibration_uncertainty_text(self) -> str | None:
        if not self.calibration_info:
            return None
        if not self.applied_calibration():
            return self.other_isotope_calibration() or None
        for key in ("velocity_uncertainty", "vmax_uncertainty", "velocity_error", "vmax_error", "sigma_vmax"):
            val = self.calibration_info.get(key)
            if val not in (None, ""):
                try:
                    return tr("info.calib_uncertainty", field=key, value=f"{float(val):.4g}")
                except (TypeError, ValueError):
                    return tr("info.calib_uncertainty_raw", field=key, value=val)
        return tr("info.calib_no_uncertainty")

    def enabled_constraints(self) -> list[dict]:
        keys = {"vmax", "center", "baseline", "slope", "voigt_sigma", "sat_scale",
                "curv", "curv3", "curv4", "src_fwhm"}
        for comp_state in self._component_states():
            keys.update(f"s{comp_state.idx}_{name}" for name in comp_state.values)
        return [
            c for c in self.constraints
            if c.get("enabled", True) and c.get("target") in keys and c.get("source") in keys
        ]

    def texture_derived(self, cp: "ComponentPanel") -> dict | None:
        """Magnitudes derivadas del parámetro de textura t = sin²θ.

        Acepta tanto un ``ComponentPanel`` como un ``ComponentViewState`` para
        facilitar la transición a snapshots sin depender de widgets.
        """
        comp_state = cp.to_view_state() if hasattr(cp, "to_view_state") else cp
        if comp_state.kind != "Sextete" or comp_state.intensity_mode != "texture":
            return None
        import math
        t = comp_state.value("texture", 0.0)
        tc = min(max(t, 0.0), 1.0)
        denom = max(2.0 - tc, 1e-9)
        theta_deg = math.degrees(math.asin(math.sqrt(tc)))
        r23 = 4.0 * tc / denom
        s_orient = 1.0 - 1.5 * tc
        sigma_t = None
        if self.runtime_results.fit_result is not None:
            sigma_t = discrete_result_view(self.runtime_results.fit_result).error_for(f"s{comp_state.idx}_texture")
        sigma_theta_deg = sigma_r23 = sigma_s = None
        if sigma_t is not None and sigma_t > 0:
            if 1e-6 < tc < 1.0 - 1e-6:
                sigma_theta_deg = math.degrees(
                    sigma_t / (2.0 * math.sqrt(tc * (1.0 - tc)))
                )
            sigma_r23 = 8.0 / (denom * denom) * sigma_t
            sigma_s = 1.5 * sigma_t
        return {
            "t": t, "theta_deg": theta_deg, "r23": r23, "s": s_orient,
            "sigma_t": sigma_t, "sigma_theta_deg": sigma_theta_deg,
            "sigma_r23": sigma_r23, "sigma_s": sigma_s,
        }

    def _info_rms(self) -> float:
        if self.file.velocity is None or self.file.y_data is None or not self._simulate_enabled:
            return float("nan")
        state = self._build_state()
        if state is None:
            return float("nan")
        try:
            reconstruction = reconstruct_discrete_model(
                state.velocity,
                self.file.y_data,
                state.values,
                state.components,
                state.constraints,
                absorber_model=state.absorber_model,
            )
        except Exception:
            return float("nan")
        return float(np.sqrt(np.mean(reconstruction.residual ** 2)))

    def _update_info_panel(self) -> None:
        # Por si la calibración cambió por dentro o cambió el patrón (su δ(α-Fe)
        # se convierte al patrón activo): no cuesta nada si nada cambió.
        self._refresh_delta_reference()
        self._refresh_bound_marks()
        for cp in getattr(self, "components_panels", []):
            cp.refresh_width_tips()
        if not hasattr(self, "info_panel"):
            return
        if self.file.counts is None or self.file.folded is None:
            self.info_panel.set_lines([])
            self._refresh_component_areas()
            return
        active = [comp_state.idx for comp_state in self._active_component_states()]
        fixed = self._fixed_param_keys()
        pct_active, areas, percentages = self.component_area_percentages()
        pct_errors, area_errors = self.component_area_errors()
        self._refresh_component_areas(pct_active, percentages, pct_errors)
        calib_state = self.calib.to_view_state()
        center = float(calib_state.center)
        _res = self.runtime_results.fit_result
        fixed_set = set(fixed)
        if not calib_state.fit_velocity:
            fixed_set.add("vmax")
        tied_set = {c["target"] for c in self.enabled_constraints()}

        def _mark(*keys: str) -> str | None:
            """«(ligado)» si alguno sale de una ligadura, «(fijo)» si todos
            están fijos; si no, nada (le toca un error)."""
            if any(k in tied_set for k in keys):
                return tr("info.tied_mark")
            if keys and all(k in fixed_set for k in keys):
                return tr("info.fixed_mark")
            return None

        def ve(key: str, value: float, fmt: str = ".6g") -> str:
            """«valor ± error» si ``key`` se ajustó y el valor mostrado sigue
            siendo el del ajuste; si no, solo el valor."""
            return _value_error_always(value, _fit_error(_res, key, value), fmt,
                                       mark=_mark(key))

        lines = [
            tr("info.file", name=self.file.path.name if self.file.path else "-"),
            *([] if self.isotope == "Fe57" else
              [f"{tr('isotope.label')} {active_isotope().label}"]),
            tr("info.channels_read", n=self.file.counts.size),
            tr("info.folding_center", center=f"{center:.5f}"),
            tr("info.folding_normos", value=f"{2.0 * center:.5f}"),
            tr("info.folded_pairs", n=int(self.file.folded.size)),
            tr("info.normalization", factor=f"{self.file.norm_factor:.6g}"),
            tr("info.vmax", value=ve("vmax", calib_state.vmax)),
            tr("info.baseline", value=ve("baseline", calib_state.baseline)),
            tr("info.slope", value=ve("slope", calib_state.slope)),
            # Todas las componentes activas con su tipo (antes «Sextetes
            # activos» listaba también los dobletes y singletes).
            tr("info.active_components", list=", ".join(
                f"{c.idx} ({tr(f'kind.{c.kind}', default=c.kind)})"
                for c in self._active_component_states()) or tr("info.none")),
            tr("info.fit_velocity_yes") if calib_state.fit_velocity else tr("info.fit_velocity_no"),
            tr("info.rms", value=f"{self._info_rms():.6g}"),
        ]
        no_defecto = self._non_default_conventions()
        if no_defecto:
            lines.append(tr("info.conventions", list=", ".join(no_defecto),
                            default="Convenios NORMOS activos: {list}"))
        result = self.runtime_results.fit_result
        result_view = discrete_result_view(result) if result is not None else None
        stats = ({metric.key: metric.value for metric in result_view.metrics()} if result_view is not None else {})
        if stats:
            lines.extend([
                tr("info.chi2_line", red_chi2=f"{stats.get('red_chi2', float('nan')):.6g}",
                   chi2=f"{stats.get('chi2', float('nan')):.6g}", dof=f"{stats.get('dof', float('nan')):.0f}"),
                tr("info.aic_bic_line", aic=f"{stats.get('aic', float('nan')):.6g}",
                   bic=f"{stats.get('bic', float('nan')):.6g}", n_params=f"{stats.get('n_params', len(result.free_keys)):.0f}"),
                tr("info.residual_diag", lag1=f"{stats.get('resid_lag1', float('nan')):.3f}",
                   z=f"{stats.get('resid_runs_z', float('nan')):.3f}"),
                tr("info.model_comparison"),
                tr("info.multistart_count", n=f"{result.n_starts:.0f}"),
            ])
            if (abs(stats.get("resid_lag1", 0.0)) > 0.35
                    or abs(stats.get("resid_runs_z", 0.0)) > 2.0):
                lines.extend([tr("info.residual_warning_1"), tr("info.residual_warning_2")])
        if getattr(self, "fit_mask", None):
            lines.append(self.fit_mask_status())
            raw = result.stats if result is not None else {}
            note = self.fit_mask_result_note(raw)
            if note:
                lines.append(note)
        cal_unc = self.calibration_uncertainty_text()
        if cal_unc:
            lines.append(cal_unc)
        corr = result.correlations if result is not None else {}
        # Las correlaciones van como tabla de colores al final (set_lines).
        lines.append("")
        if pct_active:
            lines.append(tr("info.area_percent_header"))
            for idx, area, pct in zip(pct_active, areas, percentages):
                err = pct_errors.get(idx)
                err_txt = f" ± {err:.3g}%" if err is not None else ""
                a_err = area_errors.get(idx)
                area_txt = f"{area:.6g}" + (f" ± {a_err:.3g}" if a_err is not None else "")
                comp_state = self.components_panels[idx - 1].to_view_state()
                kind_disp = tr(f"kind.{comp_state.kind}", default=comp_state.kind)
                lines.append(tr("info.component_percent_line", idx=idx, kind=kind_disp,
                               pct=pct, err_txt=err_txt, area=area_txt))
            lines.append("")
        avisos_cotas = self._bound_warnings(result)
        if avisos_cotas:
            lines.append(tr("info.bounds_header", default="⚠ Cotas del ajuste:"))
            lines.extend(f"  {a}" for a in avisos_cotas)
            lines.append("")
        iso_ref = self.calibration_iso_ref()
        for comp_state in self._active_component_states():
            i3_real = comp_state.value("int3", 1.0)
            i2_real = i3_real * comp_state.value("int2", 1.0)
            i1_real = i3_real * comp_state.value("int1", 1.0)
            g1 = comp_state.value("gamma1")
            g2 = g1 * comp_state.value("gamma2", 1.0)
            g3 = g1 * comp_state.value("gamma3", 1.0)
            kind_disp = tr(f"kind.{comp_state.kind}", default=comp_state.kind)
            pre = f"s{comp_state.idx}_"

            def vp(func, shown, deps, fmt=".4g", _p=pre):
                return _value_error_always(
                    shown, _propagated_error(_res, func, shown), fmt,
                    mark=_mark(*(_p + d for d in deps)))

            def _g(vals, k, d=1.0, _p=pre):
                return float(vals.get(_p + k, d))
            lines.extend([
                tr("info.component_params_line", kind=kind_disp, idx=comp_state.idx,
                   bhf=ve(pre + "bhf", comp_state.value("bhf")),
                   delta=ve(pre + "delta", comp_state.value("delta")),
                   quad=ve(pre + "quad", comp_state.value("quad"))),
                tr("info.gamma_hwhm", g1=ve(pre + "gamma1", g1, ".4g"),
                   g2=vp(lambda v: _g(v, "gamma1") * _g(v, "gamma2"), g2, ("gamma1", "gamma2")),
                   g3=vp(lambda v: _g(v, "gamma1") * _g(v, "gamma3"), g3, ("gamma1", "gamma3"))),
                tr("info.gamma_rel", gamma2=comp_state.value("gamma2", 1.0), gamma3=comp_state.value("gamma3", 1.0)),
                tr("info.depth_intensities", depth=ve(pre + "depth", comp_state.value("depth")),
                   i1=vp(lambda v: _g(v, "int3") * _g(v, "int1"), i1_real, ("int3", "int1")),
                   i2=vp(lambda v: _g(v, "int3") * _g(v, "int2"), i2_real, ("int3", "int2")),
                   i3=vp(lambda v: _g(v, "int3"), i3_real, ("int3",))),
            ])
            derived = self.texture_derived(comp_state)
            if derived is not None:
                def _fmt_err(v: float | None) -> str:
                    return f" ± {v:.3g}" if v is not None and v > 0 else ""
                lines.append(tr(
                    "info.texture_derived",
                    t=f"{derived['t']:.4g}",
                    theta=f"{derived['theta_deg']:.4g}",
                    theta_err=_fmt_err(derived["sigma_theta_deg"]),
                    r23=f"{derived['r23']:.4g}",
                    r23_err=_fmt_err(derived["sigma_r23"]),
                    s=f"{derived['s']:.4g}",
                    s_err=_fmt_err(derived["sigma_s"]),
                ))
            if iso_ref is not None:
                lines.append(self.corrected_delta_text(comp_state, iso_ref, _res))
        if any("± —" in ln for ln in lines):
            lines.append(tr("info.error_legend"))
        lines.extend(["", tr("info.fixed_line", fixed=self._fixed_params_text(fixed))])
        cons = self.enabled_constraints()
        if cons:
            lines.append("")
            lines.append(tr("info.constraints_header"))
            for c in cons:
                lines.append(tr("info.constraint_line", target=c["target"], factor=float(c.get("factor", 1.0)),
                               source=c["source"], offset=float(c.get("offset", 0.0))))
        self.info_panel.set_lines(lines, corr or None)

    # ── Construcción del FitState a partir de la UI ───────────────────────
    def _fit_options_state(self) -> FitOptionsState:
        """Snapshot formal de opciones globales de ajuste leídas de la GUI."""
        calib_state = self.calib.to_view_state()
        return FitOptionsState(
            line_profile=calib_state.line_profile,
            likelihood=self.likelihood,
            robust_loss=self.robust_loss,
            absorber_model=calib_state.absorber_model,
            drive_form=calib_state.drive_form,
            fold_mode=calib_state.fold_mode,
            reverse_velocity=calib_state.reverse_velocity,
            propagate_calib=self.propagate_calib,
            global_opt=self.global_opt,
            fit_velocity=calib_state.fit_velocity,
            fit_center=calib_state.fit_center,
            fit_sigma=calib_state.fit_sigma,
            multistart_n=getattr(self, "multistart_n", 8),
            channel_sub=getattr(self, "channel_sub", 1),
            wide_delta=getattr(self, "wide_delta", False),
            auto_global=getattr(self, "auto_global", True),
            soft_bounds=getattr(self, "soft_bounds", True),
            fit_strategy=self._fit_strategy(),
            max_step_frac=self._max_step_frac(),
            sextet_pattern=getattr(self, "sextet_pattern", "normos"),
            intensity_convention=getattr(self, "intensity_convention", "depth"),
            relax_convention=getattr(self, "relax_convention", "blume"),
            isotope=self.isotope,
        )

    # ── Convenios de compatibilidad con NORMOS ────────────────────────────
    # (atributo de la ventana, opciones; la primera es la de Fitbauer)
    _CONVENTIONS = {
        "sextet_pattern": ("normos", "legacy"),
        "intensity_convention": ("depth", "area"),
        "relax_convention": ("blume", "normos"),
    }

    def _apply_conventions(self) -> None:
        """Fija los convenios globales del núcleo según la ventana.

        Son globales a propósito: así los respetan a la vez la simulación en
        vivo, los ajustes discretos y de distribución, el bootstrap y el
        perfil de verosimilitud. Los ajustes discretos los reciben además en el
        FitState (``fit_discrete`` los fija durante el ajuste).
        """
        from core import physics
        from core.constants import set_isotope, set_sextet_pattern
        set_isotope(getattr(self, "isotope", "Fe57"))
        set_sextet_pattern(getattr(self, "sextet_pattern", "normos"))
        physics.INTENSITY_CONVENTION = getattr(self, "intensity_convention", "depth")
        physics.RELAX_CONVENTION = getattr(self, "relax_convention", "blume")
        # El globo de I rel dice si es razón de alturas o de áreas.
        for cp in getattr(self, "components_panels", []) or []:
            cp._apply_tooltips()

    def set_convention(self, kind: str, value: str, *, persist: bool = True) -> None:
        """Cambia un convenio (``kind`` es una clave de ``_CONVENTIONS``)."""
        opciones = self._CONVENTIONS[kind]
        if value not in opciones:
            raise ValueError(f"{kind}: {value!r} no es una de {opciones}")
        # Elegido a mano: ya no es «lo que trajo el .JOB» y se respeta.
        self._conventions_from_job = False
        cambia_pref = persist and self._preference_conventions().get(kind) != value
        if persist:
            # Elegido en el menú: pasa a ser la preferencia de los análisis nuevos.
            self._preference_conventions()[kind] = value
        if getattr(self, kind, opciones[0]) == value:
            if cambia_pref:
                self._save_settings()
            return
        setattr(self, kind, value)
        self._apply_conventions()
        self._sync_convention_actions()
        if kind == "sextet_pattern":
            # La Vmax de una calibración fijada depende del patrón.
            self._reapply_fixed_calibration()
        if persist:
            self._save_settings()
            self.mark_dirty()
        self._refresh_plot()

    def _sync_convention_actions(self) -> None:
        for kind, opciones in self._CONVENTIONS.items():
            grupo = getattr(self, f"_{kind}_action_group", None)
            if grupo is None:
                continue
            actual = getattr(self, kind, opciones[0])
            for accion, valor in zip(grupo.actions(), opciones):
                accion.blockSignals(True)
                accion.setChecked(valor == actual)
                accion.blockSignals(False)

    def _preference_conventions(self) -> dict:
        """Convenios preferidos (los elegidos en el menú), sin los de una
        sesión o un .JOB cargados."""
        if not hasattr(self, "_pref_conventions"):
            self._pref_conventions = {k: getattr(self, k, opciones[0])
                                      for k, opciones in self._CONVENTIONS.items()}
        return self._pref_conventions

    def _restore_conventions_after_job(self) -> None:
        """Vuelve a los convenios de Fitbauer si los puso un .JOB importado.

        Importar un .JOB activa los de NORMOS para reproducir ese trabajo;
        al cargar después otro espectro se vuelve a los de Fitbauer. Los que
        el usuario eligió en el menú, o los que trae una sesión, se respetan.
        """
        if not getattr(self, "_conventions_from_job", False):
            return
        self._conventions_from_job = False
        cambiados = False
        for kind, opciones in self._CONVENTIONS.items():
            if getattr(self, kind, opciones[0]) != opciones[0]:
                setattr(self, kind, opciones[0])
                cambiados = True
        if not cambiados:
            return
        self._apply_conventions()
        self._sync_convention_actions()
        self._save_settings()
        self.statusBar().showMessage(
            tr("conventions.restored",
               default="Convenios de Fitbauer restaurados (los de NORMOS eran del .JOB importado)"),
            6000)

    def _non_default_conventions(self) -> list[str]:
        """Etiquetas de los convenios que no son los de Fitbauer."""
        etiquetas = {
            "sextet_pattern": tr("conventions.sextet_legacy_short",
                                 default="patrón histórico del sextete"),
            "intensity_convention": tr("conventions.intensity_area", default="intensidades por área"),
            "relax_convention": tr("conventions.relax_normos", default="relajación NORMOS"),
        }
        return [etiquetas[k] for k, opciones in self._CONVENTIONS.items()
                if getattr(self, k, opciones[0]) != opciones[0]]

    def _model_state(self) -> ModelState:
        """Vuelca el estado de los widgets en un ``core.session.ModelState``.

        Fuente única del estado del modelo: a partir de aquí, la construcción del
        ``FitState`` y el ``model_state`` de la sesión se delegan en el
        controlador headless (``core.session``), sin lógica duplicada en la GUI.
        """
        ms = ModelState.defaults(n_components=max(1, len(self.components_panels)))
        calib_state = self.calib.to_view_state()
        ms.vars.update(calib_state.values_dict())
        ms.fixed.update({
            "vmax": True, "center": True,
            "baseline": calib_state.is_fixed("baseline"),
            "slope": calib_state.is_fixed("slope"),
            "sat_scale": calib_state.is_fixed("sat_scale"),
            "curv": calib_state.is_fixed("curv"),
            "curv3": calib_state.is_fixed("curv3"),
            "curv4": calib_state.is_fixed("curv4"),
            "src_fwhm": calib_state.is_fixed("src_fwhm"),
        })
        for cp in self.components_panels:
            comp_state = cp.to_view_state()
            ms.vars.update(comp_state.prefixed_values())
            ms.fixed.update(comp_state.prefixed_fixed())
            ms.user_bounds.update(comp_state.prefixed_limits())
            ms.sextet_enabled[comp_state.idx] = comp_state.enabled
            ms.component_kind[comp_state.idx] = comp_state.kind
            ms.intensity_mode[comp_state.idx] = comp_state.intensity_mode
            ms.quad_treatment[comp_state.idx] = comp_state.quad_treatment
        ms.component_color = self.component_colors()
        self._fit_options_state().apply_to_model_state(ms)
        from core.param_overrides import (component_fit_bound_overrides,
                                          global_fit_bound_overrides)
        ms.general_bounds = {**component_fit_bound_overrides(),
                             **global_fit_bound_overrides()}
        ms.constraints = list(self.constraints)
        ms.fit_mask = list(getattr(self, "fit_mask", []))
        return ms

    def _calibration_sigma_vmax(self) -> float | None:
        """σ(vmax) numérica de la calibración asociada, si consta."""
        info = self.applied_calibration()
        if not info:
            return None
        for key in ("velocity_uncertainty", "vmax_uncertainty", "velocity_error",
                    "vmax_error", "sigma_vmax"):
            val = info.get(key)
            if val is None:
                continue
            try:
                f = float(val)
            except (TypeError, ValueError):
                continue
            if f > 0:
                return f
        return None

    def _sync_velocity_axis(self) -> None:
        """Ajusta el eje de los datos a la Vmax del panel (cuentas por canal).

        La Vmax puede cambiar por código sin señal (calibración aplicada,
        sesión, web, resultado de un ajuste) y ``file.velocity`` se quedaba
        con la anterior hasta el siguiente redibujado: un ajuste justo después
        usaba el eje viejo (y con «ajustar Vmax», arrancaba de una escala
        incoherente). Un fichero con eje propio no se toca.
        """
        v, y = self.file.velocity, self.file.y_data
        if v is None or y is None or self.file.counts is None:
            return
        expected = self._velocity_for_folded(y.size)
        if v.size and expected.size == v.size and not np.allclose(v, expected, atol=1e-9, rtol=0.0):
            self.file.velocity = expected

    def _build_state(self, *, validate_params: bool = False) -> FitState | None:
        if self.file.velocity is None or self.file.y_data is None:
            return None
        self._sync_velocity_axis()
        state = self._model_state().build_fit_state(
            velocity=self.file.velocity, y_data=self.file.y_data,
            sigma_data=self.file.sigma, counts=self.file.counts,
            norm_factor=self.file.norm_factor)
        if self.file.counts is None:
            # Eje de velocidad del fichero: cada punto es una medida, no un
            # promedio de dos canales, y no hay punto de plegado.
            state.fold_mode = "single_sweep"
            state.fit_center = False
            if self.file.y_kind != "counts":
                # Sin cuentas no hay Poisson: pesos con la σ del fichero/estimada.
                state.likelihood = "gauss"
                state.norm_factor = None
        # «Propagar incertidumbre de calibración» necesita σ(vmax): sin este
        # cableado el flag era un no-op silencioso (sigma_vmax quedaba None).
        state.sigma_vmax = self._calibration_sigma_vmax()
        # Cotas propias: un valor de partida libre fuera de ellas se lleva a la
        # cota (con aviso tras el ajuste) en vez de bloquear el ajuste.
        self._start_clipped = self._clip_start_to_user_bounds(state)
        if validate_params:
            issues = validate_fit_state(state, label=self._param_display_name)
            if issues:
                self._show_validation_issues(issues, getattr(state, "bounds", {}) or {})
                return None
        return state

    # ── Arrastrar y soltar ───────────────────────────────────────────────
    #: Lo que seguro no es un espectro. No hay lista de admitidas: cada equipo
    #: usa su extensión y lo que decide es el contenido.
    _NOT_SPECTRUM = frozenset({
        ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".svg",
        ".doc", ".docx", ".odt", ".rtf", ".xls", ".xlsx", ".ods", ".ppt", ".pptx",
        ".odp", ".zip", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".exe", ".dll",
        ".py", ".md", ".html", ".htm", ".tex", ".mp4", ".mp3", ".wav"})

    def dragEnterEvent(self, event) -> None:  # noqa: N802 (API de Qt)
        """Acepta el arrastre solo si trae algún fichero que sepamos abrir."""
        if self._ruta_soltada(event) is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, event) -> None:  # noqa: N802 (API de Qt)
        """Abre lo que se suelte: espectro, sesión o trabajo de NORMOS.

        Es el gesto que todo el mundo prueba primero con un fichero en el
        escritorio; antes había que ir al menú y navegar por carpetas.
        """
        ruta = self._ruta_soltada(event)
        if ruta is None:
            event.ignore()
            return
        event.acceptProposedAction()
        sufijo = ruta.suffix.lower()
        try:
            if sufijo == ".json" and is_compounds_file(ruta):
                from gui.compound_library_ui import import_compounds_interactive
                import_compounds_interactive(self, self._compound_library(), ruta)
            elif sufijo == ".json":
                self.load_session_file(ruta)
            elif sufijo == ".job":
                self.import_normos_job_file(ruta)
            elif sufijo == ".po":
                self.import_wmoss_po_file(ruta)
            elif sufijo == ".pxp":
                self.import_winnormos_pxp_file(ruta)
            elif sufijo == ".zip":
                self._import_instrument_bundle(ruta)
            else:
                self._restore_conventions_after_job()
                self._open_spectrum(ruta)
        except Exception as exc:                       # noqa: BLE001
            QtWidgets.QMessageBox.critical(
                self, tr("file.open"), f"{type(exc).__name__}: {exc}")

    def _ruta_soltada(self, event) -> Path | None:
        """Primer fichero local del arrastre.

        Sesiones (``.json``) y trabajos de NORMOS (``.job``) se reconocen por
        la extensión; cualquier otro fichero que no sea claramente otra cosa
        (:attr:`_NOT_SPECTRUM`) se intenta abrir como espectro.
        """
        datos = event.mimeData()
        if not datos.hasUrls():
            return None
        for url in datos.urls():
            if not url.isLocalFile():
                continue
            ruta = Path(url.toLocalFile())
            if ruta.is_file() and ruta.suffix.lower() not in self._NOT_SPECTRUM:
                return ruta
            # Un .zip de equipos exportado por Fitbauer sí se abre.
            if ruta.suffix.lower() == ".zip" and is_instrument_bundle(ruta):
                return ruta
        return None

    def on_open(self) -> None:
        path, _ = file_dialogs.get_open_file_name(
            self, tr("file.open"), str(ROOT),
            f"{tr('filter.mossbauer_spectra')} (*.ws5 *.adt *.WS5 *.ADT *.csv *.txt *.dat *.exp);;"
            "WS5/ADT (*.ws5 *.adt *.WS5 *.ADT);;"
            f"{tr('filter.velocity_csv')} (*.csv *.txt *.dat *.exp);;"
            f"{tr('filter.instrument_bundle')} (*.zip);;"
            f"{tr('filter.all')} (*.*)")
        if not path:
            return
        p = Path(path)
        if p.suffix.lower() == ".zip" and is_instrument_bundle(p):
            self._import_instrument_bundle(p)
            return
        self._restore_conventions_after_job()
        try:
            self._open_spectrum(p)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, tr("file.open"),
                                           f"{type(exc).__name__}: {exc}")

    def _import_instrument_bundle(self, path: Path) -> None:
        """Un .zip de equipos (Cargar o arrastrar): vista previa e importación."""
        from gui.instrument_manager import import_instruments_interactive
        import_instruments_interactive(self, self._instrument_library(), path)

    def on_instruments(self) -> None:
        """Archivo → Equipos y calibraciones…"""
        from gui.instrument_manager import InstrumentManagerDialog
        InstrumentManagerDialog(self, self._instrument_library(),
                                getattr(self.file, "instrument", None),
                                self._current_calibration_entry,
                                apply_calibration=self._apply_instrument_calibration,
                                open_calibration=self._open_calibration_spectrum).exec()

    def _apply_instrument_calibration(self, instrument: str, record_id: str) -> bool:
        """Aplica al espectro activo una calibración concreta de un equipo
        (gestor → «Aplicar al espectro actual»). Solo cuentas por canal."""
        path = getattr(self.file, "path", None)
        if path is None or getattr(self.file, "counts", None) is None:
            return False
        imported = self._active_imported()
        if imported is not None and imported.x_kind != "channel":
            self.statusBar().showMessage(tr(
                "instr.apply_velocity",
                default="El espectro activo trae su propio eje de velocidad: "
                        "no se le aplica una calibración."), 8000)
            return False
        profile = self._instrument_profile(instrument)
        if profile is not None:          # la calibración es de la fuente del equipo
            self.set_isotope(profile.isotope, quiet=True)
        before = self.calibration_info
        self._assign_instrument_calibration(path, imported, instrument, record_id)
        if self.calibration_info is before:
            return False
        self._reapply_fixed_calibration()
        # Con la calibración, cómo se midió en ese equipo: forma de onda,
        # plegado y sentido del eje. Antes solo cambiaba la Vmax y el espectro
        # seguía con el sentido que tuviera.
        notes = self._apply_instrument_acquisition(instrument)
        self.mark_dirty()
        info = self.calibration_info
        msg = tr("instr.applied", name=instrument, cal=info.get("calibration_date", ""),
                 default="Aplicada la calibración del {cal} de «{name}» al espectro actual.")
        self.statusBar().showMessage(" · ".join([msg, *notes]), 8000)
        return True

    def _apply_instrument_acquisition(self, instrument: str) -> list[str]:
        """Pone en el panel la forma de onda, el plegado y el sentido del equipo
        y, si algo cambia, vuelve a preparar el espectro activo. Devuelve los
        avisos (p. ej. que el sentido del eje se ha invertido)."""
        profile = self._instrument_profile(instrument)
        if profile is None:
            return []
        st = self.calib.to_view_state()
        same = (st.drive_form == profile.drive_form and st.fold_mode == profile.fold_mode
                and bool(st.reverse_velocity) == bool(profile.reverse_velocity))
        if same:
            return []
        prev, self._building = self._building, True
        try:
            self.calib.set_drive_form(profile.drive_form)
            self.calib.set_fold_mode(profile.fold_mode, profile.reverse_velocity)
        finally:
            self._building = prev
        self._on_drive_form_changed()
        if bool(st.reverse_velocity) == bool(profile.reverse_velocity):
            return []
        return [tr("status.reverse_from_instrument" if profile.reverse_velocity
                   else "status.forward_from_instrument", name=instrument)]

    def _active_imported(self):
        """Lo leído del espectro activo; si no se guardó (p. ej. una sesión
        antigua), se vuelve a leer con sus correcciones. ``None`` si no se puede."""
        imported = getattr(self.file, "imported", None)
        path = getattr(self.file, "path", None)
        if imported is not None or path is None:
            return imported
        hints = getattr(self.file, "import_hints", None)
        try:
            imported = read_spectrum_file(path, ImportHints.from_dict(hints) if hints else None)
        except (OSError, ValueError):
            return None
        self.file.imported = imported
        return imported

    def _current_calibration_entry(self) -> dict | None:
        """La calibración que da el espectro activo (α-Fe ajustado): Vmax del
        panel en el patrón activo, δ del componente 1 y fecha de medida."""
        path = getattr(self.file, "path", None)
        if path is None or getattr(self.file, "counts", None) is None:
            return None
        date = None
        imported = self._active_imported()
        if imported is not None:
            from core.spectrum_import import measurement_date
            profile = self._instrument_profile(getattr(self.file, "instrument", None))
            try:
                date, _origin = measurement_date(imported, path,
                                                 profile.date_order if profile else "dmy")
            except (OSError, ValueError):
                pass
        sv, si = self.calibration_fit_uncertainties()
        return {
            "vmax": float(self.calib.to_view_state().vmax),
            "isomer_shift": float(self.components_panels[0].to_view_state().value("delta")),
            "vmax_uncertainty": sv, "isomer_shift_uncertainty": si,
            "sample": Path(path).stem, "path": str(path), "date": date,
            "sextet_pattern": getattr(self, "sextet_pattern", "normos"),
            "isotope": self.isotope,
        }

    def on_import(self, path: Path | None = None) -> None:
        """Abre un fichero en la ventana de importación (vista previa,
        correcciones y equipos) y lo carga como allí se haya dejado."""
        from gui.import_dialog import ImportDialog

        if path is None:
            name, _ = file_dialogs.get_open_file_name(
                self, tr("file.import", default="Importar…"), str(ROOT),
                f"{tr('filter.all')} (*)")
            if not name:
                return
            path = Path(name)
        calib_state = self.calib.to_view_state()
        cal_reverse = self._calibration_reverse()
        try:
            dlg = ImportDialog(
                self, Path(path), library=self._instrument_library(),
                vmax=calib_state.vmax, drive_form=calib_state.drive_form,
                fold_mode=calib_state.fold_mode,
                reverse=(calib_state.reverse_velocity if cal_reverse is None
                         else cal_reverse),
                instrument=getattr(self.file, "instrument", None),
                sextet_pattern=getattr(self, "sextet_pattern", "normos"),
                current_calibration=self._current_calibration_entry)
        except Exception as exc:    # que ningún fallo quede sin mensaje
            QtWidgets.QMessageBox.critical(self, tr("file.import", default="Importar…"),
                                           f"{type(exc).__name__}: {exc}")
            return
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        self._restore_conventions_after_job()
        prev, self._building = self._building, True
        try:
            self.calib.set_drive_form(dlg.drive_form())
            self.calib.set_fold_mode(dlg.fold_mode(), dlg.reverse())
        finally:
            self._building = prev
        try:
            self._load_file(Path(path), dlg.hints(), dlg.instrument_name(),
                            calibration_id=dlg.calibration_id())
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, tr("file.import", default="Importar…"),
                                           f"{type(exc).__name__}: {exc}")

    def _open_spectrum(self, path: Path, *, ask: bool = True) -> None:
        """Abre un espectro sin ventana de importación (Cargar, arrastrar,
        recientes). Si un equipo de la biblioteca lo reconoce en exclusiva
        (por su nombre o su cabecera), se abre con ese equipo: correcciones de
        lectura, forma de onda, plegado y calibración por fecha.

        Con *Preguntar equipo y calibración al abrir* (y algún equipo dado de
        alta), antes se pregunta: se ve lo que se aplicaría y se puede elegir
        otro equipo, otra calibración o ninguno. No se pregunta en la
        calibración guiada (se está midiendo la calibración, no eligiéndola)
        ni en el modo guiado (la calibración se elige en su paso 1): se abre
        como sin la pregunta."""
        path = Path(path)
        if (getattr(self, "guided_mode", False)
                or getattr(self, "calibration_guide_active", lambda: False)()):
            ask = False
        lib = self._instrument_library()
        try:
            found = lib.recognize(path)
        except OSError:
            found = []
        profile = found[0] if len(found) == 1 else None
        calibration_id = None
        if ask and getattr(self, "ask_instrument_on_open", True) and lib.names():
            from gui.open_instrument_dialog import OpenInstrumentDialog
            dlg = OpenInstrumentDialog(self, path, lib, found)
            accepted = dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted
            if not dlg.ask_again():
                self._set_ask_instrument_on_open(False)
            if not accepted:
                return
            name = dlg.instrument_name()
            profile = lib.get(name) if name else None
            calibration_id = dlg.calibration_id()
        if profile is None:
            self._apply_calibration_reverse()
            self._load_file(path)
            if len(found) > 1:
                self.statusBar().showMessage(tr(
                    "instr.ambiguous", names=", ".join(p.name for p in found),
                    default="Varios equipos reconocen este fichero ({names}); "
                            "se ha abierto sin equipo. Elige uno en Importar…"), 15000)
            return
        self._load_with_profile(path, profile, calibration_id=calibration_id)
        msg = tr("instr.recognized", name=profile.name,
                 default="Equipo reconocido: {name}")
        current = self.statusBar().currentMessage()
        self.statusBar().showMessage(f"{msg} · {current}" if current else msg, 15000)

    def _set_ask_instrument_on_open(self, on: bool) -> None:
        self.ask_instrument_on_open = bool(on)
        act = getattr(self, "act_ask_instrument", None)
        if act is not None and act.isChecked() != bool(on):
            act.blockSignals(True)
            act.setChecked(bool(on))
            act.blockSignals(False)
        if hasattr(self, "_save_settings"):
            self._save_settings()

    def _calibration_reverse(self) -> bool | None:
        """Sentido del eje guardado con la calibración fijada: el de la
        calibración local o el del equipo de una calibración de equipo
        (``None`` si no lo guarda: web, sesiones o calibraciones anteriores)."""
        info = self.calibration_info or {}
        if info.get("source") not in ("local", "instrument") or "reverse_velocity" not in info:
            return None
        return bool(info["reverse_velocity"])

    def _apply_calibration_reverse(self) -> None:
        """Al abrir un fichero sin equipo, el sentido del eje es el de la
        calibración fijada, si lo guarda; antes se quedaba el del último
        espectro abierto. Si cambia, se avisa al terminar la carga."""
        rev = self._calibration_reverse()
        if rev is None or rev == self.calib.reverse_velocity.isChecked():
            return
        prev, self._building = self._building, True
        try:
            self.calib.set_fold_mode(self.calib.fold_mode, rev)
        finally:
            self._building = prev
        self._pre_load_notes = [tr(
            "status.reverse_from_calibration" if rev else "status.forward_from_calibration")]

    def _load_with_profile(self, path: Path, profile, calibration_id: str | None = None) -> None:
        """Carga ``path`` como un fichero del equipo ``profile``: sus
        correcciones de lectura, forma de onda, plegado y calibración."""
        prev, self._building = self._building, True
        try:
            self.calib.set_drive_form(profile.drive_form)
            self.calib.set_fold_mode(profile.fold_mode, profile.reverse_velocity)
        finally:
            self._building = prev
        self._load_file(path, profile.import_hints if profile.import_hints.to_dict() else None,
                        profile.name, calibration_id=calibration_id)

    def _open_calibration_spectrum(self, instrument: str, record_id: str) -> bool:
        """Abre la copia del α-Fe guardada con una calibración (gestor →
        «Abrir espectro de calibración»), con su equipo y esa calibración,
        para revisarla o reajustar la Vmax."""
        lib = self._instrument_library()
        profile = lib.get(instrument)
        record = next((r for r in lib.calibrations(instrument) if r.id == record_id), None)
        path = lib.calibration_file(instrument, record) if (profile and record) else None
        if path is None:
            self.statusBar().showMessage(tr(
                "instr.no_file", default="Esta calibración no guarda copia del espectro."), 8000)
            return False
        try:
            self._load_with_profile(path, profile, calibration_id=record_id)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, tr("file.open"),
                                           f"{type(exc).__name__}: {exc}")
            return False
        return True

    def _load_file(self, path: Path, hints: ImportHints | None = None,
                   instrument: str | None = None, *,
                   calibration_id: str | None = None) -> None:
        """Abre un espectro de cualquier equipo; lo que contiene decide la ruta.

        El lector genérico (:mod:`core.spectrum_import`) localiza los datos
        entre cabecera y pie y deduce las columnas. Las cuentas por canal se
        doblan (o no) según el panel; un eje de velocidad se usa tal cual.
        """
        if hasattr(self, "_history_reset_branch"):
            self._history_reset_branch()     # el próximo ajuste empieza árbol
        lib = self._instrument_library() if instrument else None
        opened = open_spectrum(path, hints, library=lib, instrument=instrument,
                               calibration_id=calibration_id)
        imported = opened.imported
        # Avisos de antes de abrir (p. ej. el sentido de la calibración).
        self._load_notes = list(getattr(self, "_pre_load_notes", None) or [])
        self._pre_load_notes = None
        # El isótopo es el de la fuente del equipo.
        profile = self._instrument_profile(instrument)
        if profile is not None and self.set_isotope(profile.isotope, quiet=True):
            iso = active_isotope()
            self._load_notes.append(tr("isotope.changed", label=iso.label,
                                       ref=iso.delta_reference))
        # Una máscara es de un espectro: con otro se quita, y se dice.
        if getattr(self, "fit_mask", None):
            self.set_fit_mask([], announce=False, dirty=False)
            self._load_notes.append(tr("mask.cleared_on_load"))
        if opened.has_velocity_axis:
            self._load_velocity_data(opened)
        else:
            # Con equipo: su calibración (por fecha, la más reciente o la
            # elegida) pasa a ser la fijada antes de doblar.
            if instrument:
                msg = self._take_instrument_calibration(
                    instrument, opened.choice, opened.calibration, show=False)
                if msg:
                    self._load_notes.append(msg)
            self._load_counts(opened)
        self._release_fit_velocity_after_load()
        self.file.import_hints = (hints.to_dict() or None) if hints else None
        self.file.instrument = instrument
        self.file.imported = imported
        self._refresh_acquisition_enabled()
        self._refresh_calib_label()
        # Avisos (calibración del equipo, lectura) delante del mensaje de
        # carga, en vez de taparse unos a otros.
        notes = self._load_notes + [tr(f"import.warn.{w}", default=w)
                                     for w in imported.warnings]
        self._load_notes = []
        if notes:
            current = self.statusBar().currentMessage()
            self.statusBar().showMessage(" · ".join(notes + ([current] if current else [])),
                                         15000)

    def _release_fit_velocity_after_load(self) -> None:
        """Desmarca «Ajustar Vmax» al abrir datos con una calibración fijada.

        Tras calibrar con el α-Fe la casilla seguía marcada y el siguiente
        ajuste de la muestra reajustaba la Vmax con su BHF, que no es 33 T:
        la calibración quedaba sustituida por un valor incorrecto. Con una
        calibración fijada (local, del equipo, web o el eje del fichero) la
        Vmax es esa; sin ninguna se respeta la casilla (se está calibrando).
        """
        if not (hasattr(self, "calib") and self.calib.fit_velocity.isChecked()):
            return
        if self._fixed_calibration_vmax() is None:
            return
        self.calib.fit_velocity.setChecked(False)
        self._load_notes.append(tr(
            "status.fit_vmax_released",
            default="«Ajustar Vmax» desmarcado: se usa la Vmax de la calibración fijada."))

    def _reset_for_new_spectrum(self) -> None:
        """Lo que se reinicia al abrir cualquier espectro (cuentas o velocidad)."""
        self._simulate_enabled = False
        self.mark_saved()      # espectro recién cargado: nada que perder aún
        self._dist_map_2d = None
        _prev_fig = getattr(self, "_dist_map_2d_fig", None)
        if _prev_fig is not None:
            _prev_fig.clf()
        self._dist_map_2d_fig = None
        if hasattr(self, "dist_panel"):
            self.dist_panel.btn_show_map.setVisible(False)

    def _on_spectrum_loaded(self, path: Path, *, has_counts: bool, status: str) -> None:
        """Cierre común de cualquier carga: acciones, recientes, estado y gráfico.

        Sin cuentas por canal (eje de velocidad propio) no hay centro que
        detectar ni fichero que tomar como calibración.
        """
        for act in (self.act_fit, self.act_init, self.act_edit_minima,
                    self.act_auto_fit, self.act_auto_residual, self.act_ai,
                    self.act_upload_session,
                    self.act_profile, self.act_save_fit,
                    self.act_export_distribution, self.act_export_report,
                    self.act_export_all, self.act_export_last,
                    self.act_export_short_report, self.act_bootstrap,
                    self.act_lcurve):
            act.setEnabled(True)
        if hasattr(self, 'act_identify_phases'):
            self.act_identify_phases.setEnabled(
                getattr(self, 'phase_predict_enabled', False))
        self.act_find_center.setEnabled(has_counts)
        self.act_use_as_calib.setEnabled(has_counts)
        self._set_quick_action_buttons_enabled(True)
        self._add_recent(path)
        self.statusBar().showMessage(status)
        self.runtime_results.clear()
        if hasattr(self, "_set_fit_diagnostics"):
            self._set_fit_diagnostics(None)
        self._refresh_plot()
        # Modelo de WMOSS/WinNormos importado sin espectro: se repite ahora.
        if getattr(self, "_pending_foreign", None) is not None:
            self._reapply_pending_foreign()

    def _load_counts(self, opened) -> None:
        """Carga cuentas por canal (``OpenedSpectrum``) y las dobla según el panel."""
        path, counts = opened.path, opened.imported.y
        prep = prepare_spectrum(counts, self._acquisition(), None, path=path,
                                edge_trim=int(getattr(self, "_edge_trim", 0)))
        center = prep.center
        self.file = FileState(path=path, counts=counts, center=center)
        self._reset_for_new_spectrum()
        # Cuentas en bruto: el fichero NO trae calibración propia → se aplica la
        # del equipo o la fijada (si la hay) antes de construir el eje.
        self._apply_calibration_on_load(opened)
        self.file.folded = prep.folded
        self.file.sigma = prep.sigma
        self.file.norm_factor = norm = prep.norm
        self.file.velocity = self._velocity_for_folded(prep.folded.size)
        self.file.y_data = prep.y
        # actualiza UI
        self._update_center_range(counts.size)
        self.calib.center.set_value(center)
        self.file_label.setText(f"<b>{path.name}</b><br>" +
                                tr("file.label_info", n=counts.size, center=f"{center:.3f}",
                                   norm=f"{norm:.4g}"))
        self._on_spectrum_loaded(
            path, has_counts=True,
            status=tr("status.file_loaded", name=path.name, n=counts.size,
                      center=f"{center:.3f}"))

    def _load_velocity_data(self, opened) -> None:
        """Carga un espectro con eje de velocidad propio (no se dobla).

        ``FileState.counts`` queda en ``None``: no hay cuentas por canal, así
        que «Detectar centro» y el plegado no aplican. Si son cuentas, cada
        punto es una medida (σ = √cuentas); si es transmisión o absorción, la σ
        es la de la columna de errores o la estimada del ruido, y el ajuste usa
        pesos gaussianos (ver ``_build_state``).
        """
        path, imported = opened.path, opened.imported
        order = np.argsort(imported.x, kind="stable")
        vel = imported.x[order]
        if imported.is_counts:
            y_raw = imported.y[order]
            norm = float(np.percentile(y_raw, 90)) if y_raw.size else 1.0
            norm = norm or 1.0
            y = y_raw / norm
            sigma = np.asarray(imported.sigma, dtype=float)[order] / norm
        else:
            t, s = imported.transmission()
            y_raw = y = t[order]
            sigma = s[order]
            norm = 1.0

        vmax = opened.file_vmax     # aproximada, del eje de velocidad

        self.file = FileState(
            path=path,
            counts=None,       # sin cuentas en bruto
            folded=y_raw,      # las cuentas CSV hacen las veces de «folded»
            sigma=sigma,
            norm_factor=norm,
            center=None,
            velocity=vel,
            y_data=y,
            y_kind=imported.y_kind,
        )
        self._reset_for_new_spectrum()

        # El fichero trae calibración propia (eje de velocidad): sustituye la
        # calibración fijada por la del fichero y actualiza el control de Vmax.
        self._apply_calibration_on_load(opened)

        n_pts = int(vel.size)
        self.file_label.setText(
            f"<b>{path.name}</b><br>"
            f"{n_pts} puntos · velocidad CSV · norm={norm:.4g}"
        )
        self._on_spectrum_loaded(
            path, has_counts=False,
            status=f"{path.name} · {n_pts} puntos · CSV velocidad · vmax≈{vmax:.3g} mm/s")

    def _refresh_plot(self) -> None:
        if self._building or self.file.velocity is None:
            return
        v = self.file.velocity
        y = self.file.y_data
        # Recalcular velocidad si vmax cambia, respetando el recorte de bordes.
        self._sync_velocity_axis()
        v = self.file.velocity
        if self.is_distribution_mode:
            # En distribución los paneles de componentes están ocultos y el
            # modelo discreto no es lo que se ajusta: simularlo pintaba el
            # sextete por defecto del componente 1 al tocar cualquier
            # parámetro. Se redibuja el último ajuste de distribución de estos
            # datos o, si no lo hay, solo los datos.
            prev = self.runtime_results.gui_result
            render = (getattr(prev, "render", None)
                      if self.runtime_results.active_mode == "distribution" else None)
            if (render is None or np.shape(render.y_data) != np.shape(y)
                    or not self._render_has_current_sharps(render)):
                render = self._sharp_preview_render(v, y)
            self._render_fit_result(render)
            self._update_info_panel()
            self._refresh_minima_overlay()
            return
        state = self._build_state()
        if state is None or not self._simulate_enabled:
            self._render_fit_result(GuiFitRenderState(velocity=v, y_data=y))
            self._update_info_panel()
            self._refresh_minima_overlay()
            return
        try:
            reconstruction = reconstruct_discrete_model(
                v,
                y,
                state.values,
                state.components,
                state.constraints,
                absorber_model=state.absorber_model,
                line_profile_kind=state.line_profile,
                voigt_sigma=state.voigt_sigma,
            )
        except Exception:
            self._render_fit_result(GuiFitRenderState(velocity=v, y_data=y))
            self._update_info_panel()
            self._refresh_minima_overlay()
            return
        self._render_fit_result(GuiFitRenderState(
            velocity=v,
            y_data=y,
            model=reconstruction.model_dense,
            components=[(curve.idx, curve.kind, curve.y) for curve in reconstruction.components],
            residual=reconstruction.residual,
            model_v=reconstruction.model_v,
        ))
        self._update_info_panel()
        self._refresh_minima_overlay()

    def _sharp_preview_render(self, v, y) -> GuiFitRenderState:
        """Sin ajuste de distribución: los datos y, si se suman nítidas, cada
        una con los valores de su panel (como la simulación del discreto),
        para colocarlas antes de ajustar. Sin modelo total ni residuo: la
        distribución aún no existe."""
        _comps, active = self._active_sharp_components_for_distribution()
        state = self._build_state() if active else None
        if state is None or not state.components:
            return GuiFitRenderState(velocity=v, y_data=y)
        try:
            rec = reconstruct_discrete_model(
                v, y, state.values, state.components, state.constraints,
                absorber_model=state.absorber_model, line_profile_kind=state.line_profile,
                voigt_sigma=state.voigt_sigma)
        except Exception:      # noqa: BLE001 (parámetros a medio escribir)
            return GuiFitRenderState(velocity=v, y_data=y)
        curves = [(c.idx, c.kind, c.y) for c in rec.components if c.idx in set(active)]
        if not curves:
            # Con un solo componente no se separan curvas: el modelo es él.
            comp = next((c for c in state.components if getattr(c, "enabled", False)), None)
            if comp is not None and int(comp.idx) in set(active):
                curves = [(int(comp.idx), str(comp.kind), rec.model_dense)]
        return GuiFitRenderState(velocity=v, y_data=y, components=curves,
                                 model_v=rec.model_v)

    def export_data_path(self):
        """Espectro cargado: lo que se guarde se propone en su carpeta
        (``gui.file_dialogs.save_dir``)."""
        return getattr(getattr(self, "file", None), "path", None)

    def _render_has_current_sharps(self, render) -> bool:
        """¿El ajuste de distribución dibujado tiene las nítidas activas de
        ahora? Al bajar el número de componentes (o desactivar una) seguía
        dibujándose la que ya no está. En ``render.components`` los índices
        > 0 son nítidas; 0 y negativos, la distribución y sus bloques."""
        drawn = {int(c[0]) for c in (render.components or []) if int(c[0]) > 0}
        _comps, active = self._active_sharp_components_for_distribution()
        return drawn == set(active or [])

    def _render_intermediate_fit(self, state: FitState, free_keys: list[str], free_values: list[float]) -> None:
        """Renderiza el modelo con los parámetros intermedios del optimizador.

        Se llama desde el progress_cb durante el ajuste discreto; no toca widgets
        ni emite señales. El render se limita a superponer el modelo total sobre
        los datos experimentales.
        """
        v = self.file.velocity
        y = self.file.y_data
        if v is None or y is None:
            return
        merged = dict(state.values)
        merged.update(zip(free_keys, free_values))
        try:
            reconstruction = reconstruct_discrete_model(
                v, y, merged, state.components, state.constraints,
                absorber_model=state.absorber_model,
            )
        except Exception:
            return
        from gui.fit_workflow import GuiFitRenderState
        self._render_fit_result(GuiFitRenderState(
            velocity=v,
            y_data=y,
            model=reconstruction.model_dense,
            components=[(c.idx, c.kind, c.y) for c in reconstruction.components],
            residual=reconstruction.residual,
            model_v=reconstruction.model_v,
        ))

    def _model_grid(self, v: np.ndarray) -> np.ndarray | None:
        """Compatibilidad: delega la rejilla densa en ``core.reconstruction``."""
        return dense_velocity_grid(v)

