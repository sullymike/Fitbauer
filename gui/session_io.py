"""Guardado y carga de sesiones de la GUI Qt."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np
from PySide6 import QtWidgets

from gui import file_dialogs

from mossbauer_i18n import tr
from core.data_io import CONFIG_DIR
from core.spectrum_import import ImportHints
from core.params import COMPONENT_KINDS, DISTRIBUTION_SHAPES, INTENSITY_MODES, QUAD_TREATMENTS
from gui.state import (
    CalibrationState,
    DistributionViewState,
    FileState,
    FitOptionsState,
    ProjectState,
    SpectrumState,
)

ROOT = Path(__file__).resolve().parents[1]


def _per_component_map(value) -> dict:
    """Normaliza mapas por componente del payload a dict {"1": v, ...}.

    Las sesiones antiguas guardaban ``sextet_enabled``/``component_kind``/
    ``intensity_mode`` como LISTAS ([v1, v2, v3], índice 0 = componente 1);
    tratarlas como dict rompía la carga con AttributeError.
    """
    if isinstance(value, (list, tuple)):
        return {str(i + 1): v for i, v in enumerate(value)}
    return dict(value) if isinstance(value, dict) else {}


class SessionIOMixin:
    # ── Save / Load session (formato compatible con la GUI Tk) ──────────
    def _project_state(self) -> ProjectState:
        """Snapshot formal del estado serializable de la GUI.

        Mantiene el payload histórico, pero centraliza la frontera widgets →
        estado. Las fases siguientes deberían ampliar este objeto en vez de
        añadir más lecturas directas de widgets en ``_session_payload``.
        """
        model_state = self._model_state().to_model_state_dict()
        model_state.pop("fit_mode", None)  # lo gestiona la GUI (discreto/distrib.)
        if hasattr(self, "mode_combo"):
            model_state["mode_combo_idx"] = self.mode_combo.currentIndex()
        ui_state = self._ui_action_state()
        model_state["n_components"] = ui_state.n_components
        distribution = (
            self.dist_panel.to_view_state(variable=self.dist_variable)
            if hasattr(self, "dist_panel") else DistributionViewState()
        )
        plot = ui_state.plot
        return ProjectState(
            spectrum=SpectrumState.from_file_state(self.file),
            calibration=CalibrationState(self.calibration_info),
            model_state=model_state,
            fit_options=self._fit_options_state(),
            distribution=distribution,
            plot=plot,
        )

    def _session_payload(self) -> dict:
        """Estado completo del Qt en el mismo formato que la GUI Tk."""
        return self._project_state().to_session_payload()

    def _undo_fit(self) -> None:
        snapshot = getattr(self, "_pre_fit_snapshot", None)
        if snapshot is None:
            return
        # Un ajuste no cambia el modo (discreto/distribución), así que
        # preservamos el modo activo: _apply_session_payload lo reconstruye a
        # partir de dist_variable (siempre "BHF" por defecto) y, sin este
        # guardado, deshacer un ajuste discreto saltaría a P(BHF).
        mode_idx = (
            self.mode_combo.currentIndex()
            if hasattr(self, "mode_combo") else None
        )
        head_entry = (self._history_entry(getattr(self, "_history_head", None))
                      if hasattr(self, "_history_entry") else None)
        self._apply_session_payload(snapshot)
        # El ajuste deshecho sigue en el historial; lo siguiente cuelga de su padre.
        self._history_head = head_entry.get("parent") if head_entry else None
        if mode_idx is not None and hasattr(self, "mode_combo"):
            self.mode_combo.setCurrentIndex(mode_idx)
        self._pre_fit_snapshot = None
        if hasattr(self, "act_undo_fit"):
            self.act_undo_fit.setEnabled(False)
        self._refresh_plot()

    def _apply_session_payload(self, data: dict) -> None:
        if hasattr(self, "_forget_cleared_components"):
            self._forget_cleared_components()   # la copia era del modelo anterior
        # Otra sesión o modelo sustituye a un modelo ajeno pendiente.
        self._pending_foreign = None
        # Otra sesión: el próximo ajuste empieza árbol (restaurar desde el
        # historial y deshacer vuelven a fijar el nodo después).
        if hasattr(self, "_history_reset_branch"):
            self._history_reset_branch()
        project = ProjectState.from_session_payload(data)
        spectrum = project.spectrum
        # 0. Forma de onda y plegado ANTES de cargar los datos: deciden cómo se
        #    preparan. Después solo se re-dobla si cambia el centro, así que
        #    fijarlos más tarde dejaba los datos con el modo anterior.
        from gui.state import FitOptionsState
        _opts0 = FitOptionsState.from_model_state(project.model_state)
        self.set_isotope(_opts0.isotope, quiet=True)
        _prev_building = self._building
        self._building = True
        try:
            if project.model_state.get("drive_form") in ("triangular", "sine"):
                self.calib.set_drive_form(project.model_state["drive_form"])
            self.calib.set_fold_mode(_opts0.fold_mode, _opts0.reverse_velocity)
        finally:
            self._building = _prev_building
        # 1. Datos: si trae un file_path existente o counts embebidos, los carga.
        if spectrum.path and spectrum.path.exists():
            try:
                # El lector decide por el contenido (cuentas o eje de velocidad),
                # con las mismas correcciones de lectura que al abrirlo.
                self._load_file(
                    spectrum.path,
                    ImportHints.from_dict(spectrum.import_hints)
                    if spectrum.import_hints else None,
                    spectrum.instrument)
            except Exception:
                pass
        elif spectrum.velocity is not None and spectrum.intensity is not None:
            self._restore_own_axis_spectrum(spectrum)
        elif spectrum.counts is not None:
            self.file = FileState(
                path=spectrum.path,
                counts=np.array(spectrum.counts, dtype=float),
            )
            counts = self.file.counts
            center = self._detect_center(counts)
            self.file.center = center
            folded, sigma, y = self._fold_counts_for_center(center)
            norm = float(np.percentile(folded, 90)) if folded.size else 1.0
            norm = norm or 1.0
            self.file.folded = folded
            self.file.norm_factor = norm
            self.file.sigma = sigma
            self.file.y_data = y
            self.file.velocity = self._velocity_for_folded(folded.size)
            self.file_label.setText(
                f"<b>{spectrum.file_name or '—'}</b><br>" +
                tr("file.channels_session", n=counts.size))
            self.act_fit.setEnabled(True)
            self._set_quick_action_buttons_enabled(True)
            # Igual que _load_file: los resultados runtime (y el mapa 2D) del
            # estado anterior no pertenecen a la sesión restaurada.
            self.runtime_results.clear()
            if hasattr(self, "_set_fit_diagnostics"):
                self._set_fit_diagnostics(None)
            self._dist_map_2d = None
            _prev_fig = getattr(self, "_dist_map_2d_fig", None)
            if _prev_fig is not None:
                _prev_fig.clf()
            self._dist_map_2d_fig = None
            if hasattr(self, "dist_panel"):
                self.dist_panel.btn_show_map.setVisible(False)

        # 2. Calibración guardada
        calib = project.calibration.info
        if isinstance(calib, dict):
            self.calibration_info = dict(calib)
            self._refresh_calib_label()
        else:
            # Sesión sin calibración: no heredar la de la GUI actual (afectaría
            # al δ corregido y a la incertidumbre de vmax en panel e informes).
            self.calibration_info = None
            self._refresh_calib_label()

        # 3. Modelo: aplicar vars / fixed / sextet_enabled / component_kind.
        state = project.model_state
        self._building = True
        try:
            vmap = state.get("vars", {})
            calib_state = self.calib.to_view_state()
            # ``widen``: un valor guardado no se recorta al rango del control
            # (puede venir de otro equipo con otros límites de parámetros).
            self.calib.vmax.set_value(vmap.get("vmax", calib_state.vmax), widen=True)
            self.calib.center.set_value(vmap.get("center", calib_state.center))
            self.calib.baseline.set_value(vmap.get("baseline", calib_state.baseline), widen=True)
            self.calib.slope.set_value(vmap.get("slope", calib_state.slope), widen=True)
            self.calib.voigt_sigma.set_value(vmap.get("voigt_sigma", calib_state.voigt_sigma), widen=True)
            self.calib.sat_scale.set_value(vmap.get("sat_scale", calib_state.sat_scale), widen=True)
            self.calib.curv.set_value(vmap.get("curv", calib_state.curv), widen=True)
            self.calib.curv3.set_value(vmap.get("curv3", calib_state.curv3), widen=True)
            self.calib.curv4.set_value(vmap.get("curv4", calib_state.curv4), widen=True)
            self.calib.src_fwhm.set_value(vmap.get("src_fwhm", calib_state.src_fwhm), widen=True)
            enabled_map = _per_component_map(state.get("sextet_enabled", {}))
            kind_map = _per_component_map(state.get("component_kind", {}))
            imode_map = _per_component_map(state.get("intensity_mode", {}))
            qtreat_map = _per_component_map(state.get("quad_treatment", {}))
            color_map = _per_component_map(state.get("component_color", {}))
            n_saved = state.get("n_components")
            if n_saved is None:
                enabled_idx = [int(k) for k, v in enabled_map.items()
                               if str(k).isdigit() and bool(v)]
                n_saved = max(enabled_idx, default=1)
            self._sync_component_count(int(n_saved))
            # Restaurar el modo ANTES de las casillas «activo» y de los valores
            # del panel de distribución: _on_mode_changed re-sincroniza el nº de
            # componentes (pisaría el patrón enabled restaurado) y configura los
            # rangos de la variable de distribución (con los rangos de la
            # variable anterior, set_value recortaba los valores guardados).
            mode_idx_saved = state.get("mode_combo_idx")
            if mode_idx_saved is not None:
                # Índice guardado explícitamente: cubre el modo discreto (0) y 2D (4/5/6)
                self.mode_combo.setCurrentIndex(int(mode_idx_saved))
            else:
                # Compatibilidad con sesiones antiguas sin mode_combo_idx. Si
                # declaran fit_mode="discrete", manda eso: dist_variable se
                # guarda siempre (es la variable del panel de distribución
                # aunque no se use) y por sí sola abría en modo distribución
                # sesiones discretas como data_sample/calibration_session.json.
                var_saved = state.get("dist_variable")
                _2d_var_to_idx = {"BHF-ΔEQ": 4, "IS-ΔEQ": 5, "BHF-IS": 6}
                if state.get("fit_mode") == "discrete":
                    self.mode_combo.setCurrentIndex(0)
                elif var_saved in _2d_var_to_idx:
                    self.mode_combo.setCurrentIndex(_2d_var_to_idx[var_saved])
                elif var_saved in ("BHF", "bhf"):
                    self.mode_combo.setCurrentIndex(1)
                elif var_saved in ("ΔEQ", "quad"):
                    self.mode_combo.setCurrentIndex(2)
                elif var_saved in ("IS", "delta"):
                    self.mode_combo.setCurrentIndex(3)
            # En modo discreto _on_mode_changed no toca la variable del panel de
            # distribución: alinearla con la guardada para que los rangos de los
            # controles casen con los valores que se restauran después.
            if self.mode_combo.currentIndex() == 0 and hasattr(self, "dist_panel"):
                _var_map = {"BHF": "bhf", "ΔEQ": "quad", "IS": "delta"}
                _var_lbl = state.get("dist_variable", "BHF")
                if _var_lbl in _var_map and hasattr(self.dist_panel, "set_distribution_variable"):
                    self.dist_panel.set_distribution_variable(_var_map[_var_lbl])
            # También antes de las casillas «activo»: mostrar u ocultar los
            # nítidos re-sincroniza el nº de componentes y las pisaba.
            if "dist_use_sharp" in state:
                self._set_dist_use_sharp(bool(state["dist_use_sharp"]))
            for cp in self.components_panels:
                self._apply_component_panel_state(
                    cp, state, kind_map, imode_map, qtreat_map, color_map, enabled_map)
            # Casillas «Fijo» de calibración (antes solo se restauraban las de
            # los componentes y la de σ; baseline/slope/sat_scale se perdían).
            fixed_map_calib = state.get("fixed", {})
            for name, ctl in (("baseline", self.calib.baseline),
                              ("slope", self.calib.slope),
                              ("sat_scale", self.calib.sat_scale),
                              ("curv", self.calib.curv),
                              ("curv3", self.calib.curv3),
                              ("curv4", self.calib.curv4),
                              ("src_fwhm", self.calib.src_fwhm)):
                f = fixed_map_calib.get(name)
                if f is not None:
                    ctl.set_fixed(bool(f))
            self.calib.fit_velocity.setChecked(bool(state.get("fit_velocity", False)))
            self.calib.fit_center.setChecked(bool(state.get("fit_center", False)))
            if hasattr(self, "_refresh_acquisition_enabled"):
                # Con eje propio, lo guardado vale para unas cuentas posteriores:
                # se reserva y las casillas quedan desmarcadas e inactivas.
                for cb in (self.calib.fit_velocity, self.calib.fit_center):
                    cb.setProperty("_checked_cuentas", None)
                self._refresh_acquisition_enabled()
            lp = state.get("line_profile")
            if lp in ("Lorentziana", "Voigt"):
                self.calib._set_line_profile(lp)
            # 'Ajustar σ' se controla ahora con la casilla 'Fijo' de σ. Después
            # del perfil, que fuera de Voigt la fija; y sincronizando a mano,
            # porque si la casilla no cambia no hay señal.
            self.calib.voigt_sigma.set_fixed(not bool(state.get("fit_sigma", False)))
            self.calib._refresh_fit_sigma()
            if "show_residual" in state and hasattr(self, "act_show_residual"):
                self.act_show_residual.setChecked(bool(state["show_residual"]))
            if "show_legend" in state and hasattr(self, "act_show_legend"):
                self.act_show_legend.setChecked(bool(state["show_legend"]))
            if "show_component_fill" in state and hasattr(self, "act_show_component_fill"):
                self.act_show_component_fill.setChecked(bool(state["show_component_fill"]))
            # Opciones avanzadas
            lk = state.get("likelihood")
            if lk in ("gauss", "poisson"):
                self.likelihood = lk
            rl = state.get("robust_loss")
            if rl in ("linear", "soft_l1", "huber"):
                self.robust_loss = rl
            if "propagate_calib" in state:
                self.propagate_calib = bool(state["propagate_calib"])
            if "global_opt" in state:
                self.global_opt = bool(state["global_opt"])
            if state.get("multistart_n") is not None:
                self.multistart_n = int(state["multistart_n"])
                spin = getattr(self, "_multistart_spin", None)
                if spin is not None:
                    spin.blockSignals(True)
                    spin.setValue(self.multistart_n)
                    spin.blockSignals(False)
            if state.get("channel_sub") is not None:
                self.channel_sub = max(1, min(8, int(state["channel_sub"])))
                cs_spin = getattr(self, "_channel_sub_spin", None)
                if cs_spin is not None:
                    cs_spin.blockSignals(True)
                    cs_spin.setValue(self.channel_sub)
                    cs_spin.blockSignals(False)
            if "wide_delta" in state:
                self.wide_delta = bool(state["wide_delta"])
            if "auto_global" in state:
                self.auto_global = bool(state["auto_global"])
            # Sin dato (sesiones anteriores): con cotas blandas, como siempre.
            self.soft_bounds = bool(state.get("soft_bounds", True))
            # Estrategia de ajuste y paso máximo (sin dato: local, la de defecto).
            combo = getattr(self, "strategy_combo", None)
            if combo is not None:
                combo.setCurrentText("explore" if state.get("fit_strategy") == "explore" else "local")
            spin = getattr(self, "max_step_spin", None)
            if spin is not None:
                spin.setValue(float(state.get("max_step_frac") or 0.0))
            # Convenios NORMOS: son parte del análisis. Una sesión sin ellos
            # (anterior a que existieran) se hizo con los de Fitbauer.
            from gui.state import FitOptionsState
            _opts = FitOptionsState.from_model_state(state)
            self.set_isotope(_opts.isotope, quiet=True)
            self.sextet_pattern = _opts.sextet_pattern
            self.intensity_convention = _opts.intensity_convention
            self.relax_convention = _opts.relax_convention
            self._apply_conventions()
            self._sync_convention_actions()
            am = state.get("absorber_model")
            if am in ("thin", "thickness", "transmission"):
                self.absorber_model = am
                self.calib.set_absorber_model(am)
            df = state.get("drive_form")
            if df in ("triangular", "sine"):
                self.calib.set_drive_form(df)
            # Plegado: una sesión anterior a que existiera se dobló siempre.
            self.calib.set_fold_mode(_opts.fold_mode, _opts.reverse_velocity)
            # dist_refine_global era un campo legacy (v4.5); se ignora silenciosamente
            if "constraints" in state:
                self.constraints = list(state.get("constraints") or [])
            # Máscara de ajuste: sin dato (sesiones anteriores), ninguna.
            if hasattr(self, "set_fit_mask"):
                self.set_fit_mask(state.get("fit_mask") or [], announce=False, dirty=False)
            shape_saved = state.get("dist_shape")
            reg_saved = state.get("dist_reg_mode")
            if reg_saved in ("tikhonov", "tv", "maxent") and hasattr(self, "dist_panel"):
                self.dist_panel.reg_mode_combo.setCurrentText(reg_saved)
            if hasattr(self, "dist_panel"):
                fixed_path = state.get("fixed_distribution_path")
                # None también resetea: una ruta fijada previamente no debe
                # sobrevivir a una sesión que no la contiene.
                self.dist_panel.fixed_path = Path(fixed_path) if fixed_path else None
            if shape_saved in DISTRIBUTION_SHAPES and hasattr(self, "dist_panel"):
                idx_shape = self.dist_panel.shape_combo.findData(shape_saved)
                if idx_shape >= 0:
                    self.dist_panel.shape_combo.setCurrentIndex(idx_shape)
            # Ajustes numéricos del panel de distribución (δ, ΔEQ, Γ, malla,
            # α, κδ/κq, nº de gaussianas VBF y sus límites σ). Antes no se
            # restauraban.
            if hasattr(self, "dist_panel"):
                dp = self.dist_panel
                _num_ctls = {
                    "dist_delta": dp.delta, "dist_quad": dp.quad,
                    "dist_fixed_bhf": dp.fixed_bhf, "dist_gamma": dp.gamma,
                    "dist_bmin": dp.bmin, "dist_bmax": dp.bmax,
                    "dist_nbins": dp.nbins, "dist_log_alpha": dp.log_alpha,
                    "dist_delta_slope": dp.delta_slope, "dist_quad_slope": dp.quad_slope,
                    "dist_d23": dp.d23,
                    "dist_kernel_eta": dp.kernel_eta,
                    "dist_source_bhf": dp.source_bhf,
                    "dist_source_theta": dp.source_theta,
                    "dist_absorber_theta": dp.absorber_theta,
                    "dist_qmin": dp.qmin, "dist_qmax": dp.qmax,
                    "dist_qbins": dp.qbins, "dist_log_alpha_q": dp.log_alpha_q,
                    "dist_binom_conc": dp.binom_conc,
                    "dist_binom_start": dp.binom_start,
                    "dist_binom_step": dp.binom_step,
                    "dist_czjzek_sigma": dp.czjzek_sigma,
                    "dist_czjzek_delta0": dp.czjzek_delta0,
                    "dist_vbf_sigma_min": dp.vbf_sigma_min,
                    "dist_vbf_sigma_max": dp.vbf_sigma_max,
                    "dist_vbf_sigma_min_y": dp.vbf_sigma_min_y,
                    "dist_vbf_sigma_max_y": dp.vbf_sigma_max_y,
                }
                for key, ctl in _num_ctls.items():
                    # Las sesiones antiguas guardaban estos ajustes dentro de
                    # model_state["vars"]; sin el fallback se reseteaban a los
                    # defaults en silencio.
                    val = state.get(key, vmap.get(key))
                    if val is not None:
                        try:
                            ctl.set_value(float(val), widen=True)
                        except (TypeError, ValueError):
                            pass
                # Después de dist_fixed_bhf: la regla de las sesiones antiguas
                # (sin la clave) depende de ese campo y de la variable.
                dp.field_enabled.setChecked(
                    DistributionViewState.field_enabled_from_state(state))
                kt = state.get("dist_kernel_treatment")
                if kt is not None:
                    if str(kt) == "polarized":
                        dp.source_polarized.setChecked(True)
                    else:
                        # Si la ventana venía de «fuente polarizada», seguía
                        # marcada y mandaba sobre el kernel de la sesión.
                        dp.source_polarized.setChecked(False)
                        ki = dp.kernel_combo.findData(str(kt))
                        if ki >= 0:
                            dp.kernel_combo.setCurrentIndex(ki)
                for key, spin in (("dist_vbf_n_components", dp.vbf_ncomp),
                                  ("dist_binom_neighbors", dp.binom_neighbors)):
                    if key in state:
                        try:
                            spin.setValue(int(state[key]))
                        except (TypeError, ValueError):
                            pass
                fixed_map = state.get("dist_fixed") or {}
                _fix_ctls = {
                    "delta": dp.delta, "quad": dp.quad, "gamma": dp.gamma,
                    "delta_slope": dp.delta_slope, "quad_slope": dp.quad_slope,
                    "d23": dp.d23,
                    "binom_conc": dp.binom_conc, "binom_start": dp.binom_start,
                    "binom_step": dp.binom_step,
                    "czjzek_sigma": dp.czjzek_sigma, "czjzek_delta0": dp.czjzek_delta0,
                }
                for name, ctl in _fix_ctls.items():
                    if name in fixed_map:
                        ctl.set_fixed(bool(fixed_map[name]))
                # Bloques adicionales y barrido de δ (sesiones antiguas: sin
                # bloques y con barrido, el comportamiento por defecto).
                dp.blocks_box.set_blocks(state.get("dist_blocks") or [])
                dp.delta_scan.setChecked(bool(state.get("dist_delta_scan", True)))
                # Sesiones sin D23 (anteriores a ella): 3:2:1 fijo, como eran.
                if "dist_d23" not in state:
                    dp.d23.set_value(2.0)
                if "d23" not in fixed_map:
                    dp.d23.set_fixed(True)
            # Sincroniza las acciones del menú avanzado si ya existen
            for grp_attr, val, items in (
                ("likelihood_action_group", self.likelihood, ("gauss", "poisson")),
                ("loss_action_group", self.robust_loss, ("linear", "soft_l1", "huber")),
                ("absorber_action_group", self.absorber_model,
                 ("thin", "thickness", "transmission")),
            ):
                grp = getattr(self, grp_attr, None)
                if grp is None:
                    continue
                actions = grp.actions()
                for idx_, key_ in enumerate(items):
                    if key_ == val and idx_ < len(actions):
                        actions[idx_].setChecked(True)
            for attr, value in (
                ("act_propagate", self.propagate_calib),
                ("act_global_opt", self.global_opt),
                ("act_add_sharp", self.dist_use_sharp),
                ("act_wide_delta", getattr(self, "wide_delta", False)),
                ("act_auto_global", getattr(self, "auto_global", True)),
                ("act_soft_bounds", getattr(self, "soft_bounds", True)),
            ):
                a = getattr(self, attr, None)
                if a is not None:
                    a.setChecked(bool(value))
            if hasattr(self, "dist_panel"):
                self.dist_panel.use_sharp.setChecked(bool(self.dist_use_sharp))
        finally:
            self._building = False
        # Los datos se doblaron con el centro auto-detectado; si la sesión trae
        # otro folding point (p. ej. ajustado con «Ajustar centro»), re-dobla con
        # él para que datos y widget queden coherentes.
        saved_center = float(self.calib.center.value())
        if (self.file.counts is not None and self.file.center is not None
                and abs(saved_center - float(self.file.center)) > 1e-9):
            self._refold_current_data(saved_center)
        self._simulate_enabled = True
        self._refresh_plot()

    def _apply_component_panel_state(self, cp, state: dict, kind_map: dict,
                                     imode_map: dict, qtreat_map: dict,
                                     color_map: dict, enabled_map: dict) -> None:
        """Vuelca en el panel ``cp`` su componente del ``model_state``.

        Lo usan la carga de sesión y el borrado de componentes
        (gui/component_removal.py)."""
        # Lo que se vuelca es otro modelo (o la componente renumerada): lo que
        # el usuario aparcó al bajar el número ya no es de este panel.
        if hasattr(cp, "unpark"):
            cp.unpark()
        vmap = state.get("vars", {})
        # Orden: primero tipo y modos (cambiar el tipo resetea valores
        # vía _on_type_changed, y los setters de modo re-layoutan el
        # grid); después los valores y las casillas «Fijo» guardados.
        # Con el orden antiguo (valores→tipo) un kind distinto al actual
        # machacaba int1/int2 recién restaurados, y la asignación
        # directa de los modos dejaba el grid agrisado obsoleto.
        ki = kind_map.get(str(cp.idx))
        if ki in COMPONENT_KINDS:
            cp.type_combo.setCurrentText(ki)
        im = imode_map.get(str(cp.idx))
        if im in INTENSITY_MODES:
            cp._set_intensity_mode(im)
        qt_v = qtreat_map.get(str(cp.idx))
        if qt_v in QUAD_TREATMENTS:
            cp._set_quad_treatment(qt_v)
        cp.apply_values(vmap)
        cp.set_color(color_map.get(str(cp.idx)), emit=False)
        en = enabled_map.get(str(cp.idx))
        if en is not None:
            cp.enabled.setChecked(bool(en))
        for name, ctl in cp.params.items():
            f = state.get("fixed", {}).get(f"s{cp.idx}_{name}")
            if f is not None:
                ctl.set_fixed(bool(f))
        # Cotas de ajuste propias (sin ellas en la sesión: las generales).
        cp.apply_limits(state.get("bounds_user") or {})

    # ── Autoguardado y recuperación ──────────────────────────────────────
    #: Cada cuánto se vuelca el trabajo en curso, en milisegundos.
    AUTOSAVE_MS = 3 * 60 * 1000

    @property
    def _recovery_path(self) -> Path:
        return CONFIG_DIR / "recuperacion.json"

    def _start_autosave(self) -> None:
        """Arranca el volcado periódico del trabajo en curso.

        Un ajuste fino puede llevar horas; sin esto, un cierre inesperado se
        las lleva. No sustituye a guardar la sesión: es una red de seguridad
        que se borra sola al cerrar bien.
        """
        from PySide6 import QtCore

        if getattr(self, "_autosave_timer", None) is not None:
            return
        self._autosave_timer = QtCore.QTimer(self)
        self._autosave_timer.setInterval(self.AUTOSAVE_MS)
        self._autosave_timer.timeout.connect(self._autosave_now)
        self._autosave_timer.start()

    def _restore_own_axis_spectrum(self, spectrum) -> None:
        """Reabre un espectro con eje propio guardado en la sesión, sin el
        fichero original: mismos pares velocidad–intensidad, sin plegar.

        Antes esa rama no existía: las intensidades se tomaban por cuentas por
        canal, se buscaba un centro y se doblaban (512 puntos → 256).
        """
        vel = np.asarray(spectrum.velocity, dtype=float)
        y_raw = np.asarray(spectrum.intensity, dtype=float)
        order = np.argsort(vel, kind="stable")
        vel, y_raw = vel[order], y_raw[order]
        is_counts = spectrum.y_kind == "counts"
        if spectrum.sigma is not None:
            sig_raw = np.asarray(spectrum.sigma, dtype=float)[order]
        elif is_counts:
            sig_raw = np.sqrt(np.maximum(y_raw, 1.0))
        else:
            sig_raw = np.full_like(y_raw, float(np.std(np.diff(y_raw))) / np.sqrt(2) or 1e-3)
        norm = (float(np.percentile(y_raw, 90)) or 1.0) if is_counts else 1.0
        self.file = FileState(
            path=spectrum.path, counts=None, folded=y_raw, sigma=sig_raw / norm,
            norm_factor=norm, center=None, velocity=vel, y_data=y_raw / norm,
            y_kind=spectrum.y_kind,
            import_hints=dict(spectrum.import_hints) if spectrum.import_hints else None,
            instrument=spectrum.instrument)
        self.file_label.setText(
            f"<b>{spectrum.file_name or '—'}</b><br>"
            + tr("file.points_session", n=int(vel.size),
                 default="{n} puntos (eje propio, de la sesión)"))
        self.act_fit.setEnabled(True)
        self._set_quick_action_buttons_enabled(True)
        self.runtime_results.clear()
        if hasattr(self, "_set_fit_diagnostics"):
            self._set_fit_diagnostics(None)
        if hasattr(self, "_refresh_acquisition_enabled"):
            self._refresh_acquisition_enabled()

    def _has_spectrum(self) -> bool:
        """¿Hay un espectro cargado? Cuentas por canal o eje propio."""
        f = getattr(self, "file", None)
        return bool(f is not None and (getattr(f, "counts", None) is not None
                                       or getattr(f, "y_data", None) is not None))

    def _autosave_now(self) -> None:
        """Vuelca la sesión al fichero de recuperación. Nunca interrumpe."""
        if not self._has_spectrum():
            return
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            payload = self._session_payload()
            results = self._fit_results_payload()
            if results is not None:
                payload["fit_results"] = results
            payload["_autosave"] = {
                "file_name": self.file.path.name if self.file.path else None,
            }
            # Escritura atómica: un corte a media escritura dejaría un JSON
            # roto justo en el fichero al que se recurre tras un cierre malo.
            tmp = self._recovery_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload), encoding="utf-8")
            tmp.replace(self._recovery_path)
        except Exception:
            pass

    def _clear_recovery(self) -> None:
        """Borra el punto de recuperación: se cerró bien, no hay nada que salvar."""
        try:
            self._recovery_path.unlink(missing_ok=True)
        except Exception:
            pass

    def offer_recovery(self) -> bool:
        """Si quedó trabajo de un cierre inesperado, ofrece recuperarlo."""
        ruta = self._recovery_path
        try:
            if not ruta.is_file():
                return False
            marca = datetime.fromtimestamp(ruta.stat().st_mtime)
        except Exception:
            return False

        datos = None
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
        except Exception:
            self._clear_recovery()
            return False
        nombre = (datos.get("_autosave") or {}).get("file_name") or "—"

        respuesta = QtWidgets.QMessageBox.question(
            self, tr("session.recover_title", default="Recuperar trabajo"),
            tr("session.recover_question",
               default=("Fitbauer se cerró sin guardar la sesión.\n\n"
                        "Espectro: {file}\nÚltimo guardado automático: {when}\n\n"
                        "¿Quieres recuperar ese trabajo?"))
            .replace("{file}", str(nombre))
            .replace("{when}", marca.strftime("%d/%m/%Y %H:%M")),
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.Yes)
        if respuesta != QtWidgets.QMessageBox.Yes:
            self._clear_recovery()
            return False
        try:
            self._apply_session_payload(datos)
            note = self._restore_fit_results(datos.get("fit_results"))
            self.statusBar().showMessage(
                tr("session.recovered", default="Trabajo recuperado")
                + (f" · {note}" if note else ""), 8000)
            return True
        except Exception as exc:                       # noqa: BLE001
            QtWidgets.QMessageBox.critical(
                self, tr("session.recover_title", default="Recuperar trabajo"),
                f"{type(exc).__name__}: {exc}")
            return False

    def on_save_session(self) -> bool:
        """Guarda la sesión. Devuelve si llegó a escribirse.

        El valor de retorno lo usa el aviso de cierre: si el usuario cancela el
        diálogo de guardar, la ventana no debe cerrarse.
        """
        from gui.export_all import default_name
        stem = self.file.path.stem if self.file.path is not None else None
        path, _ = file_dialogs.get_save_file_name(
            self, tr("file.save_session"), str(ROOT / default_name(stem, "session")),
            "JSON (*.json);;All (*.*)")
        if not path:
            return False
        try:
            self._write_session(Path(path))
            self.statusBar().showMessage(tr("status.session_saved", path=path), 5000)
            return True
        except Exception as exc:
            QtWidgets.QMessageBox.critical(
                self, tr("file.save_session"),
                f"{type(exc).__name__}: {exc}")
            return False

    def _write_session(self, path: Path) -> None:
        """Escribe la sesión en ``path`` (sin diálogo; los errores se propagan)."""
        data = self._session_payload()
        results = self._fit_results_payload()
        if results is not None:
            data["fit_results"] = results
        Path(path).write_text(
            json.dumps(data, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8")
        self.mark_saved()

    # ── Resultados del ajuste en el fichero de sesión ───────────────────────
    def _fit_results_payload(self) -> dict | None:
        """Último resultado (errores, χ², diagnóstico, curva, P(x)) para el
        fichero de sesión. Solo va en lo que se escribe a disco (guardar y
        autoguardado), no en los usos internos del payload (deshacer,
        historial, plantillas de la serie). Nunca impide guardar."""
        from gui import result_io
        rr = self.runtime_results
        if rr.fit_result is None and rr.distribution_result is None:
            return None
        try:
            import dataclasses
            lab = getattr(self, "fit_summary_label", None)
            gui = rr.gui_result
            # El resultado bruto ya va aparte: no se guarda dos veces.
            if gui is not None and getattr(gui, "raw_result", None) is not None:
                gui = dataclasses.replace(gui, raw_result=None)
            return {
                "format": result_io.FORMAT_VERSION,
                "active_mode": rr.active_mode,
                "error_source": rr.error_source,
                "fit_result": result_io.encode(rr.fit_result),
                "distribution_result": result_io.encode(rr.distribution_result),
                # Canales que usó el ajuste de distribución (None = todos).
                "distribution_mask": (None if rr.distribution_mask is None
                                      else [bool(x) for x in rr.distribution_mask]),
                "gui_result": result_io.encode(gui),
                "checks": result_io.encode(list(getattr(self, "_fit_checks", None) or [])),
                "checks_note": getattr(self, "_fit_checks_note", "") or "",
                "summary": lab.text() if lab is not None else "",
                "data": result_io.data_signature(self.file.y_data),
            }
        except Exception:                                   # noqa: BLE001
            return None

    def _restore_fit_results(self, block) -> str | None:
        """Restaura el resultado guardado si es de estos mismos datos.

        Devuelve el aviso para la barra de estado (restaurado, o por qué no).
        """
        from gui import result_io
        if not isinstance(block, dict):
            return None
        if not result_io.same_data(block.get("data"), self.file.y_data):
            return tr("session.results_stale",
                      default="Los resultados guardados eran de otros datos (otro "
                              "doblado o fichero): vuelve a ajustar para verlos.")
        try:
            fit = result_io.decode(block.get("fit_result"))
            dist = result_io.decode(block.get("distribution_result"))
            gui = result_io.decode(block.get("gui_result"))
            checks = result_io.decode(block.get("checks")) or []
        except Exception:                                   # noqa: BLE001
            return tr("session.results_unreadable",
                      default="No se pudieron leer los resultados guardados: "
                              "vuelve a ajustar para verlos.")
        rr = self.runtime_results
        if gui is not None and hasattr(gui, "raw_result"):
            import dataclasses
            raw = dist if block.get("active_mode") == "distribution" else fit
            gui = dataclasses.replace(gui, raw_result=raw)
        if block.get("active_mode") == "distribution" and dist is not None:
            mk = block.get("distribution_mask")
            if mk is not None and np.size(mk) == np.size(self.file.y_data):
                mk = np.asarray(mk, dtype=bool)
            elif "distribution_mask" in block:
                mk = None
            else:
                # Sesiones anteriores: la máscara guardada era la del ajuste.
                mk = self._dist_mask_keep() if hasattr(self, "_dist_mask_keep") else None
            rr.set_distribution_fit(dist, gui_result=gui, mask_keep=mk)
        elif fit is not None:
            rr.set_discrete_fit(fit, error_source=str(block.get("error_source")
                                                       or rr.error_source),
                                gui_result=gui)
        else:
            return None
        self._refresh_plot()
        if gui is not None and getattr(gui, "render", None) is not None:
            self._render_fit_result(gui.render)
        if hasattr(self, "_set_fit_diagnostics"):
            self._set_fit_diagnostics(list(checks), note=str(block.get("checks_note") or ""),
                                      summary=str(block.get("summary") or ""))
        return tr("session.results_restored",
                  default="Resultados del ajuste restaurados (errores, χ², diagnóstico)")

    # ── Trabajo sin guardar ─────────────────────────────────────────────────
    def mark_dirty(self) -> None:
        """Hay cambios que no están en ningún fichero de sesión."""
        self._dirty = True

    def mark_saved(self) -> None:
        """El estado actual está guardado: cerrar ya no pierde nada."""
        self._dirty = False

    def has_unsaved_work(self) -> bool:
        """¿Hay un espectro cargado y cambios sin guardar?"""
        return bool(getattr(self, "_dirty", False) and self._has_spectrum())

    def confirm_discard(self) -> bool:
        """Pregunta antes de perder el trabajo. Devuelve si se puede continuar.

        Antes la ventana se cerraba en silencio, y con el autoguardado eso pasó
        a ser peor: el cierre limpio borra el punto de recuperación, así que se
        iba el trabajo Y la red de seguridad.
        """
        if not self.has_unsaved_work():
            return True
        resp = QtWidgets.QMessageBox.question(
            self, tr("session.unsaved_title", default="Trabajo sin guardar"),
            tr("session.unsaved_question",
               default=("Hay un ajuste sin guardar.\n\n"
                        "¿Quieres guardar la sesión antes de salir?")),
            QtWidgets.QMessageBox.Save | QtWidgets.QMessageBox.Discard
            | QtWidgets.QMessageBox.Cancel,
            QtWidgets.QMessageBox.Save)
        if resp == QtWidgets.QMessageBox.Cancel:
            return False
        if resp == QtWidgets.QMessageBox.Save:
            return self.on_save_session()
        return True

    # ── Interoperabilidad con NORMOS (.JOB) ─────────────────────────────────
    # Fitbauer NO ejecuta NORMOS ni lo distribuye: solo lee y escribe su
    # formato de trabajo, que es texto y no es propietario.

    def on_import_normos_job(self) -> None:
        path, _ = file_dialogs.get_open_file_name(
            self, tr("file.import_normos_job"), str(ROOT),
            "NORMOS JOB (*.JOB *.job);;All (*.*)")
        if not path:
            return
        self.import_normos_job_file(Path(path))

    def import_normos_job_file(self, path) -> None:
        """Importa un .JOB desde una ruta concreta (sin diálogo)."""
        titulo = tr("file.import_normos_job")
        try:
            from core.normos_job import (es_job_de_dist,
                                         job_to_distribution_state,
                                         job_to_model_state, parse_job,
                                         resuelve_fichero_de_datos)
            texto = Path(path).read_text(encoding="utf-8", errors="replace")
            # Los .JOB de NORMOS-DIST tienen la misma pinta que los de SITE
            # pero su NSUB son los puntos de la MALLA de una distribución: van
            # al panel P(BHF)/P(ΔEQ), no a componentes discretos.
            es_dist = es_job_de_dist(parse_job(texto)["param"])
            convertido = (job_to_distribution_state(texto) if es_dist
                          else job_to_model_state(texto))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, titulo, f"{type(exc).__name__}: {exc}")
            return

        # El .JOB nombra su espectro en la primera línea, sin ruta: NORMOS
        # corría en DOS con todo en el mismo directorio. Se carga de ahí.
        datos = resuelve_fichero_de_datos(Path(path), texto)
        payload = {"model_state": convertido["model_state"],
                   "calibration": self.calibration_info}
        if datos is not None:
            payload["file_path"] = str(datos)
            payload["file_name"] = datos.name
        try:
            self._apply_session_payload(payload)
            # Los convenios de NORMOS los puso el .JOB: se deshacen al cargar
            # otro espectro (ver _restore_conventions_after_job).
            self._conventions_from_job = True
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, titulo, f"{type(exc).__name__}: {exc}")
            return

        avisos = list(convertido.get("warnings") or [])
        if datos is None:
            avisos.insert(0, tr(
                "file.normos_job_no_data",
                default="No se ha encontrado el espectro junto al .JOB: se "
                        "conserva el que ya estaba cargado. NORMOS espera "
                        "todos los ficheros en la misma carpeta."))
        clave = ("file.normos_dist_job_imported" if es_dist
                 else "file.normos_job_imported")
        defecto = ("Trabajo de NORMOS-DIST importado en el panel de distribución"
                   if es_dist else "Trabajo de NORMOS importado")
        mensaje = tr(clave, default=defecto) + f": {Path(path).name}"
        if datos is not None:
            mensaje += f" + {datos.name}"
        self.statusBar().showMessage(mensaje, 5000)
        if avisos:
            # Lo que NO se ha trasladado importa tanto como lo que sí.
            QtWidgets.QMessageBox.information(
                self, titulo,
                tr("file.normos_job_warnings",
                   default="Importado, con avisos:") + "\n\n• "
                + "\n\n• ".join(str(a) for a in avisos))

    # ── Modelos de otros programas (WMOSS .po, WinNormos .pxp) ──────────────
    # Igual que con los .JOB: solo se leen sus ficheros; el modelo se aplica
    # al espectro cargado, porque ninguno de los dos guarda el suyo aparte.

    def on_import_wmoss_po(self) -> None:
        path, _ = file_dialogs.get_open_file_name(
            self, tr("file.import_wmoss_po"), str(ROOT),
            "WMOSS (*.po *.PO);;All (*.*)")
        if path:
            self.import_wmoss_po_file(Path(path))

    def on_import_winnormos_pxp(self) -> None:
        path, _ = file_dialogs.get_open_file_name(
            self, tr("file.import_winnormos_pxp"), str(ROOT),
            "WinNormos / Igor (*.pxp);;All (*.*)")
        if path:
            self.import_winnormos_pxp_file(Path(path))

    def _absorption_area_of_loaded(self) -> float | None:
        """Área de absorción (mm/s) del espectro cargado, o None sin espectro."""
        f = getattr(self, "file", None)
        v = getattr(f, "velocity", None)
        y = getattr(f, "y_data", None)
        if v is None or y is None or len(y) < 20:
            return None
        v = np.asarray(v, dtype=float)
        y = np.asarray(y, dtype=float)
        base = float(np.median(np.r_[y[:8], y[-8:]]))
        if not np.isfinite(base) or base <= 0:
            return None
        orden = np.argsort(v)
        area = float(np.trapezoid(1.0 - y[orden] / base, v[orden]))
        return area if area > 0 else None

    def _apply_foreign_model(self, titulo: str, convertido: dict,
                             mensaje: str, again=None) -> None:
        """Pone el modelo de otro programa. Sin espectro, ``again`` (cómo
        repetir la importación) queda pendiente: al abrir el espectro se
        vuelve a importar con él. Antes el modelo se quedaba como estaba y
        perdía sus convenios al abrir el espectro, y en WMOSS las áreas se
        repartían sin conocer el espectro (profundidades 4-5 veces menores)."""
        payload = {"model_state": convertido["model_state"],
                   "calibration": self.calibration_info}
        try:
            self._apply_session_payload(payload)
            # Sus convenios se deshacen al cargar otro espectro, como los
            # de un .JOB (ver _restore_conventions_after_job).
            self._conventions_from_job = True
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, titulo, f"{type(exc).__name__}: {exc}")
            return
        avisos = list(convertido.get("warnings") or [])
        if getattr(getattr(self, "file", None), "y_data", None) is None:
            self._pending_foreign = again
            avisos.insert(0, tr(
                "file.foreign_no_data",
                default="No hay espectro cargado: el modelo queda listo para "
                        "cuando abras el espectro."))
        self.statusBar().showMessage(mensaje, 5000)
        if avisos:
            QtWidgets.QMessageBox.information(
                self, titulo,
                tr("file.normos_job_warnings", default="Importado, con avisos:")
                + "\n\n• " + "\n\n• ".join(str(a) for a in avisos))

    def _reapply_pending_foreign(self) -> None:
        """Al abrir un espectro: repite la importación pendiente con él."""
        again, self._pending_foreign = getattr(self, "_pending_foreign", None), None
        if again is not None:
            again()

    def import_wmoss_po_file(self, path) -> None:
        """Importa el modelo de un ``.po`` de WMOSS sobre el espectro cargado."""
        titulo = tr("file.import_wmoss_po")
        try:
            from core.wmoss_po import po_to_model_state
            from core.spectrum_import import axis_referred_to_alpha_fe
            texto = Path(path).read_text(encoding="latin-1", errors="replace")
            iso_ref = self.calibration_iso_ref()
            v = getattr(getattr(self, "file", None), "velocity", None)
            if iso_ref is not None and v is not None and axis_referred_to_alpha_fe(v, iso_ref):
                iso_ref = 0.0       # eje ya referido al α-Fe: Shift tal cual
            convertido = po_to_model_state(
                texto, iso_ref=iso_ref,
                total_area=self._absorption_area_of_loaded())
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, titulo, f"{type(exc).__name__}: {exc}")
            return
        mensaje = tr("file.wmoss_imported", default="Modelo de WMOSS importado") \
            + f": {Path(path).name}"
        if convertido.get("chi2") is not None:
            mensaje += f" (χ²ᵣ WMOSS = {convertido['chi2']:g})"
        self._apply_foreign_model(titulo, convertido, mensaje,
                                  again=lambda: self.import_wmoss_po_file(path))

    def import_winnormos_pxp_file(self, path, dataset: str | None = None) -> None:
        """Importa el ajuste SITE de un espectro de un experimento de WinNormos
        (``dataset``: cuál, sin preguntar)."""
        titulo = tr("file.import_winnormos_pxp")
        try:
            from core.winnormos_pxp import (list_datasets, pxp_to_model_state,
                                            read_pxp_waves)
            datos = Path(path).read_bytes()
            conjuntos = list_datasets(read_pxp_waves(datos))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, titulo, f"{type(exc).__name__}: {exc}")
            return
        if not conjuntos:
            QtWidgets.QMessageBox.critical(
                self, titulo, tr("winnormos.e_empty",
                                 default="El experimento no tiene ningún ajuste SITE de WinNormos."))
            return
        nombre = dataset
        if nombre is None and len(conjuntos) > 1:
            # Un experimento guarda varios espectros: se elige cuál, sin
            # adivinar (los de ejemplo de la plantilla van al final).
            orden = sorted(conjuntos, key=lambda c: c["example"])
            tipos = {1: "S", 2: "D", 6: "M", 8: "M"}
            etiquetas = [
                f"{c['name']}  ({c['nsub']}: {' + '.join(tipos.get(n, '?') for n in c['nlines'])})"
                + ("  — " + tr("winnormos.example", default="ejemplo de WinNormos")
                   if c["example"] else "")
                for c in orden]
            elegido, ok = QtWidgets.QInputDialog.getItem(
                self, titulo,
                tr("winnormos.choose_dataset",
                   default="El experimento tiene varios espectros. ¿Cuál importar?\n"
                           "(S = singlete, D = doblete, M = magnético)"),
                etiquetas, 0, False)
            if not ok:
                return
            nombre = orden[etiquetas.index(elegido)]["name"]
        try:
            convertido = pxp_to_model_state(datos, nombre)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, titulo, f"{type(exc).__name__}: {exc}")
            return
        mensaje = (tr("file.winnormos_imported", default="Ajuste de WinNormos importado")
                   + f": {Path(path).name} › {convertido['dataset']}")
        self._apply_foreign_model(
            titulo, convertido, mensaje,
            again=lambda: self.import_winnormos_pxp_file(path, convertido["dataset"]))

    def on_export_normos_job(self) -> None:
        path, _ = file_dialogs.get_save_file_name(
            self, tr("file.export_normos_job"), str(ROOT),
            "NORMOS JOB (*.JOB);;All (*.*)")
        if not path:
            return
        titulo = tr("file.export_normos_job")
        try:
            from core.normos_job import model_state_to_job
            destino = Path(path)
            estado = self._session_payload().get("model_state", {})
            nombre = (self.file.path.name if getattr(self, "file", None)
                      and self.file.path else "")
            destino.write_text(
                model_state_to_job(
                    estado, stem=(destino.stem[:8].upper() or "FITBAUER"),
                    titles=("Exported from Fitbauer", nombre[:70])),
                encoding="ascii", errors="replace")
        except ValueError as exc:            # el modelo no cabe en un .JOB
            QtWidgets.QMessageBox.information(self, titulo, str(exc))
            return
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, titulo, f"{type(exc).__name__}: {exc}")
            return
        self.statusBar().showMessage(
            tr("file.normos_job_exported", default="Trabajo de NORMOS exportado")
            + f": {path}", 5000)

    def on_load_session(self) -> None:
        path, _ = file_dialogs.get_open_file_name(
            self, tr("file.load_session"), str(ROOT),
            "JSON (*.json);;All (*.*)")
        if not path:
            return
        self.load_session_file(Path(path))

    def load_session_file(self, path: Path) -> bool:
        """Carga una sesión desde una ruta concreta (sin diálogo).

        Separado de :meth:`on_load_session` para que lo reutilicen el arrastrar
        y soltar y la recuperación de trabajo tras un cierre inesperado.
        """
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(
                self, tr("file.load_session"),
                f"{type(exc).__name__}: {exc}")
            return False
        # Sesión movida de sitio (otro ordenador, carpeta copiada): el espectro
        # se busca también junto a la sesión.
        from core.spectrum_loading import resolve_session_spectrum
        if isinstance(data, dict) and data.get("file_path"):
            found = resolve_session_spectrum(data["file_path"], path)
            if found is not None:
                data = dict(data, file_path=str(found))
        try:
            self._apply_session_payload(data)
            self._conventions_from_job = False   # la sesión trae los suyos
            note = (self._restore_fit_results(data.get("fit_results"))
                    if isinstance(data, dict) else None)
            self.statusBar().showMessage(tr("status.session_loaded", path=path)
                                         + (f" · {note}" if note else ""), 8000)
            return True
        except Exception as exc:
            QtWidgets.QMessageBox.critical(
                self, tr("file.load_session"),
                f"{type(exc).__name__}: {exc}")
            return False
