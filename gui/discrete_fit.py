"""Ajuste discreto y bootstrap desde la GUI Qt."""
from __future__ import annotations

import dataclasses

import time

from PySide6 import QtWidgets

from mossbauer_i18n import tr
from core.fit_diagnostics import diagnose_discrete
from core.fit_engine import bootstrap_errors, fit_discrete
from core.param_overrides import effective_fit_init_specs as _eff_fi
from gui.fit_workflow import GuiFitResult

#: Intervalo mínimo entre redibujados del modelo intermedio durante un ajuste.
_INTERMEDIATE_RENDER_S = 0.5


class DiscreteFitMixin:
    def _apply_discrete_result_values(self, state, result) -> None:
        """Vuelca los valores de un ``FitResult`` discreto a los widgets.

        Cubre componentes y todos los globales ajustables (baseline, slope,
        vmax, σ-Voigt, sat_scale y centro de doblado, con re-doblado explícito
        porque ``set_value`` bloquea señales). Compartido por ``on_fit`` y por
        el bootstrap sin ajuste previo.
        """
        self._building = True
        calib_state = self.calib.to_view_state()
        self.calib.baseline.set_value(result.values.get("baseline", calib_state.baseline))
        self.calib.slope.set_value(result.values.get("slope", calib_state.slope))
        if state.fit_velocity:
            self.calib.vmax.set_value(result.values.get("vmax", calib_state.vmax))
        if state.fit_sigma:
            self.calib.voigt_sigma.set_value(result.values.get("voigt_sigma", calib_state.voigt_sigma))
        if "sat_scale" in result.free_keys:
            self.calib.sat_scale.set_value(result.values.get("sat_scale", calib_state.sat_scale))
        if "curv" in result.free_keys:
            self.calib.curv.set_value(result.values.get("curv", calib_state.curv))
        if "curv3" in result.free_keys:
            self.calib.curv3.set_value(result.values.get("curv3", calib_state.curv3))
        if "curv4" in result.free_keys:
            self.calib.curv4.set_value(result.values.get("curv4", calib_state.curv4))
        if "src_fwhm" in result.free_keys:
            self.calib.src_fwhm.set_value(result.values.get("src_fwhm", calib_state.src_fwhm))
        if state.fit_center and "center" in result.values:
            self.calib.center.set_value(result.values["center"])
        for cp in self.components_panels:
            cp.apply_values(result.values)
        self._building = False
        # set_value no emite valueChanged (bloquea señales): re-dobla explícitamente
        # los datos con el centro ajustado para que GUI y motor queden coherentes.
        if state.fit_center and "center" in result.values and self.file.counts is not None:
            self._on_center_value_changed(float(result.values["center"]))

    def on_fit(self) -> None:
        if self.is_distribution_mode:
            self._simulate_enabled = True
            self.on_fit_distribution()
            return
        self._simulate_enabled = True
        # Un ajuste discreto invalida cualquier mapa topográfico 2D previo.
        self._dist_map_2d = None
        _prev_fig = getattr(self, "_dist_map_2d_fig", None)
        if _prev_fig is not None:
            _prev_fig.clf()
        self._dist_map_2d_fig = None
        if hasattr(self, "dist_panel"):
            self.dist_panel.btn_show_map.setVisible(False)
        calib_state = self.calib.to_view_state()
        # Con eje propio no se ajusta la Vmax (restrict_to_own_axis): la
        # condición de BHF fijo no aplica aunque la casilla venga marcada.
        if (calib_state.fit_velocity and self.file.counts is not None
                and not all(self._active_bhf_fixed_flags())):
            QtWidgets.QMessageBox.warning(
                self,
                tr("msg.fit_velocity_title"),
                tr("msg.fit_velocity_requires_bhf_fixed"),
            )
            return
        state = self._build_state(validate_params=True)
        if state is None:
            return
        self._pre_fit_snapshot = self._project_state().to_session_payload()
        fuera = list(getattr(self, "_start_clipped", []))

        def _progress(update_progress):
            # Cada redibujado intermedio cuesta ~0.2 s (relayout de Matplotlib):
            # sin límite se llevaba más de la mitad de un ajuste de 2 s.
            last_render = [0.0]

            def cb(info):
                if isinstance(info, dict) and "best_free_values" in info:
                    # Nuevo mejor arranque: se dibuja siempre (es lo que
                    # quedaría si el ajuste terminara ahora).
                    last_render[0] = time.monotonic()
                    self._render_intermediate_fit(
                        state, info["free_keys"], info["best_free_values"])
                    return
                update_progress(info)
                if (isinstance(info, dict) and "free_values" in info
                        and info.get("render", True)):
                    now = time.monotonic()
                    if now - last_render[0] >= _INTERMEDIATE_RENDER_S:
                        last_render[0] = now
                        self._render_intermediate_fit(
                            state, info["free_keys"], info["free_values"])
            return fit_discrete(state, progress_cb=cb)

        result = self._run_with_fit_progress(
            tr("progress.fitting_title", default="Ajustando"),
            tr("progress.fit_prepare", default="Preparando ajuste…"),
            _progress,
            error_title=tr("fit.run"),
            disable_fit_action=True,
        )
        if result is None:
            return
        if hasattr(self, "act_undo_fit"):
            self.act_undo_fit.setEnabled(True)
        self.mark_dirty()
        self._last_fit_story = {
            "start": {k: float(state.values[k]) for k in result.free_keys if k in state.values},
            "end": {k: float(result.values[k]) for k in result.free_keys if k in result.values},
            "errors": dict(result.errors), "bounds": dict(result.bounds),
            "n_starts": int(result.n_starts),
            "best": str((result.best_start or {}).get("label", "")),
            "strategy": str(getattr(state, "fit_strategy", "explore")),
        }
        self._detection_fresh = False
        self._apply_discrete_result_values(state, result)
        red = result.stats.get("red_chi2", float("nan"))
        chi2 = result.stats.get("chi2", float("nan"))
        # Diagnóstico completo (core.fit_diagnostics): el veredicto sale de
        # todas las comprobaciones, no solo del χ²red, y queda en el indicador
        # pulsable de la barra de estado.
        checks = diagnose_discrete(
            result, start_values=dict(state.values),
            kinds={c.idx: c.kind for c in state.components},
            dependent_outside=self._dependent_outside(result),
            label=self._param_display_name)
        gui_result = GuiFitResult(
            mode="discrete",
            raw_result=result,
            message=f"χ²={chi2:.4g}  χ²red={red:.4g}  ·  " + tr("fit.n_starts", n=result.n_starts),
        )
        nota_mascara = self.fit_mask_result_note(result.stats)
        if nota_mascara:
            gui_result = dataclasses.replace(
                gui_result, message=gui_result.message + "  ·  " + nota_mascara)
        avisos = self._bound_warnings(result)
        avisos.extend(self.fit_mask_warnings())
        if fuera:
            avisos.insert(0, tr("limits.start_clipped", params=", ".join(fuera),
                                default="Valor de partida fuera de sus cotas, llevado a la cota: {params}"))
        if avisos:
            gui_result = dataclasses.replace(
                gui_result, message=gui_result.message + "  ·  ⚠ " + " · ".join(avisos))
        self.runtime_results.set_discrete_fit(result, gui_result=gui_result)
        self._finish_gui_fit_result(gui_result)
        self._set_fit_diagnostics(checks, summary=gui_result.message)
        self._refresh_plot()
        if hasattr(self, "_record_fit_history"):
            self._record_fit_history("discrete", result.stats)





    # ── Bootstrap MC ─────────────────────────────────────────────────────
    def on_bootstrap(self) -> None:
        """Estima errores por remuestreo Monte Carlo (solo modo discreto)."""
        if self.is_distribution_mode:
            QtWidgets.QMessageBox.information(
                self, tr("msg.bootstrap_title"), tr("msg.bootstrap_discrete_only"))
            return
        state = self._build_state(validate_params=True)
        if state is None:
            return
        _fi = _eff_fi()
        _bs = _fi["bootstrap_nrep"]
        nrep, ok = QtWidgets.QInputDialog.getInt(
            self, tr("msg.bootstrap_title"),
            tr("dialog.bootstrap_prompt", default="Número de réplicas:"),
            int(_bs.default), int(_bs.lo), int(_bs.hi), int(_bs.step))
        if not ok:
            return
        # Motor puro: ajuste base + remuestreo Monte Carlo (core.fit_engine).
        self.statusBar().showMessage(tr("status.base_fit", default="Base fit…"))
        QtWidgets.QApplication.processEvents()

        def _progress(msg: str, _i: int, _n: int) -> None:
            self.statusBar().showMessage(msg)
            QtWidgets.QApplication.processEvents()

        try:
            res = bootstrap_errors(state, n_rep=nrep, progress_cb=_progress)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, tr("msg.bootstrap_title"),
                                            f"{type(exc).__name__}: {exc}")
            return
        if not res.base.free_keys:
            QtWidgets.QMessageBox.information(
                self, tr("msg.bootstrap_title"), tr("msg.bootstrap_no_free"))
            return
        # Vuelca σ(MC) en el último ajuste para que el informe la use como
        # incertidumbre (más fiable que la covarianza cuando hay correlaciones).
        error_source = f"bootstrap Monte Carlo (n={res.n_ok})"
        if self.runtime_results.fit_result is not None:
            self.runtime_results.update_discrete_errors(res.std)
            self.runtime_results.set_error_source(error_source)
        else:
            self.runtime_results.replace_discrete_fit(
                res.base,
                errors=res.std,
                error_source=error_source,
            )
            # Sin ajuste previo, el ajuste base calculado dentro del bootstrap
            # es el resultado vigente: volcarlo a los widgets y refrescar para
            # que plot/panel no queden en la conjetura inicial.
            self._apply_discrete_result_values(state, res.base)
            self._simulate_enabled = True
            self._refresh_plot()
        self.act_export_report.setEnabled(True)
        self.act_export_short_report.setEnabled(True)
        msg_lines = [tr("msg.bootstrap_done", ok=res.n_ok, total=res.n_rep), ""]
        for k in res.base.free_keys:
            msg_lines.append(f"  {k:14s}  σ(MC) = {res.std[k]:.4g}")
        QtWidgets.QMessageBox.information(
            self, tr("msg.bootstrap_title"), "\n".join(msg_lines))
