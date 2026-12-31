"""Construcción de la barra de menús y acciones globales."""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from mossbauer_i18n import tr, set_language
from core.data_io import update_settings
from gui.main_layout import fit_mode_labels

# Disposición de la barra de menús, por pasos del trabajo. Las acciones se
# crean en ``_build_menubar`` (con su conexión y estado); aquí solo se decide
# en qué menú y en qué orden aparecen. Para reagrupar, basta con mover ids.
# "-" = separador; "@nombre" = submenú construido aparte
# (``self._submenus[nombre]``); ``(clave, [...])`` = submenú declarado aquí
# mismo, con su título traducido; un id = acción registrada con ``_reg``
# (``self._action_registry[id]``). Cada acción, en un solo sitio.
MenuItem = "str | tuple[str, list[MenuItem]]"
MENU_LAYOUT: list[tuple[str, list]] = [
    ("menu.file", ["file.open", "file.import", "@recent", "-",
                   "file.save_session", "file.load_session", "-",
                   ("menu.export", ["file.export_all", "file.export_last", "-",
                                    "file.save_fit", "file.export_report",
                                    "file.export_short_report", "file.export_distribution",
                                    "-", "file.copy_results"]),
                   "-", "@web", "@other_programs", "-",
                   "file.preferences", "file.exit"]),
    ("menu.data", ["file.instruments", "data.ask_instrument", "data.calibration_guide",
                   "file.use_as_calibration", "data.clear_calibration", "-",
                   "fit.find_center", "-",
                   "file.compare_spectrum", "file.clear_comparison"]),
    ("menu.model", [("menu.add_component",
                     ["model.add_Sextete", "model.add_Doblete", "model.add_Singlete",
                      ("menu.more_kinds", ["model.add_Relajacion", "model.add_BlumeTjon",
                                           "model.add_NeelSize"]), "-",
                      ("menu.draw_component", ["model.draw_Sextete", "model.draw_Doblete",
                                               "model.draw_Singlete"])]),
                    "model.sort_by_area", "model.clear_components",
                    "model.restore_components", "-",
                    "fit.edit_minima",
                    ("menu.autofit", ["fit.init_from_minima", "fit.auto_from_minima",
                                      "fit.auto_residual", "-", "fit.autofit_rules"]), "-",
                    "model.compound_library", "fit.identify_phases", "model.phase_predict", "-",
                    ("menu.constraints", ["fit.free_all", "fit.fix_all", "-",
                                          "fit.constraints", "fit.physical_presets",
                                          "fit.component_limits"]), "-",
                    "model.param_limits"]),
    ("menu.fit", ["fit.run", "fit.undo_fit", "fit.history", "-",
                  "@mode",
                  ("menu.strategy", ["fit.strategy_explore", "fit.strategy_local"]),
                  ("menu.mask", ["fit.mask_edit", "fit.mask_clear"]), "-",
                  "fit.advanced_options"]),
    ("menu.results", ["results.diagnostics", "results.show_distribution", "-",
                      ("menu.errors", ["fit.bootstrap", "fit.profile_likelihood"]),
                      "fit.lcurve"]),
    ("menu.tools", ["fit.batch_fit", "fit.global_neel_fit", "-",
                    "fit.ollama_start"]),
    ("menu.view", ["view.guided_mode", "view.toolbar", "-",
                   ("menu.plot", ["view.show_residual", "view.show_legend",
                                  "view.show_component_fill", "-", "@plot_style"]),
                   ("menu.panels", ["view.compact_params", "view.delta_vs_alpha",
                                    "view.depth_as_area", "-", "view.configure_layout"]),
                   "-", "view.appearance_prefs"]),
]


def menu_items_by_top(layout=None) -> dict[str, str]:
    """{id o "@submenú": clave del menú de arriba que lo contiene}, recorriendo
    los submenús declarados. Sirve a los tests y al editor de atajos."""
    out: dict[str, str] = {}

    def walk(items, top):
        for it in items:
            if isinstance(it, tuple):
                walk(it[1], top)
            elif it != "-":
                out[it] = top
    for top, items in (layout or MENU_LAYOUT):
        walk(items, top)
    return out


# Barra de herramientas: atajos a entradas que también están en un menú.
# "-" = separador; "@autofit" = botón con desplegable (los tres autoajustes).
TOOLBAR_LAYOUT: list[str] = [
    "file.open", "file.import", "file.save_session", "-",
    "fit.run", "fit.undo_fit", "-",
    "@autofit", "@add_component", "fit.edit_minima", "-",
    "fit.mask_edit", "-",
    "results.diagnostics", "file.export_all",
]
#: Texto corto de cada botón de la barra (clave de traducción).
TOOLBAR_TEXT: dict[str, str] = {
    "file.open": "toolbar.open", "file.import": "toolbar.import",
    "file.save_session": "toolbar.save", "fit.run": "toolbar.fit",
    "fit.undo_fit": "toolbar.undo", "@autofit": "toolbar.autofit",
    "@add_component": "toolbar.add_component",
    "fit.edit_minima": "toolbar.minima", "fit.mask_edit": "toolbar.mask",
    "results.diagnostics": "toolbar.diagnostics", "file.export_all": "toolbar.export",
}

# Registro canónico de atajos configurables por el usuario.
# Cada entrada: (action_id, menu_label_key, action_label_key, default_shortcut)
# El action_id coincide con la clave de traducción de la acción salvo donde se
# anota, y se usa para casar la QAction con su fila en el editor de atajos.
# Un default vacío ("") indica que la acción no trae atajo de fábrica pero el
# usuario puede asignarle uno.
SHORTCUT_REGISTRY: list[tuple[str, str, str, str]] = [
    # ── Archivo ──
    ("file.open", "menu.file", "file.open", "Ctrl+O"),
    ("file.import", "menu.file", "file.import", "Ctrl+I"),
    ("file.save_session", "menu.file", "file.save_session", "Ctrl+S"),
    ("file.load_session", "menu.file", "file.load_session", "Ctrl+L"),
    ("file.export_all", "menu.file", "file.export_all", "Ctrl+Shift+E"),
    ("file.export_last", "menu.file", "file.export_last", "Ctrl+Alt+E"),
    ("file.preferences", "menu.file", "prefs.menu", "Ctrl+,"),
    ("file.exit", "menu.file", "file.exit", "Ctrl+Q"),
    # ── Datos ──
    ("file.instruments", "menu.data", "file.instruments", ""),
    ("data.ask_instrument", "menu.data", "openinstr.menu", ""),
    ("data.calibration_guide", "menu.data", "calguide.menu", ""),
    ("file.use_as_calibration", "menu.data", "file.use_as_calibration", ""),
    ("data.clear_calibration", "menu.data", "data.clear_calibration", ""),
    ("fit.find_center", "menu.data", "fit.find_center", ""),
    ("file.compare_spectrum", "menu.data", "file.compare_spectrum", ""),
    ("file.clear_comparison", "menu.data", "file.clear_comparison", ""),
    # ── Modelo ──
    ("fit.init_from_minima", "menu.model", "fit.init_from_minima", "Ctrl+M"),
    ("fit.auto_from_minima", "menu.model", "fit.auto_from_minima", "Ctrl+Shift+M"),
    ("fit.auto_residual", "menu.model", "fit.auto_residual", ""),
    ("fit.edit_minima", "menu.model", "minima.edit_action", "Ctrl+E"),
    ("model.add_Sextete", "menu.model", "component.add_Sextete", ""),
    ("model.add_Doblete", "menu.model", "component.add_Doblete", ""),
    ("model.add_Singlete", "menu.model", "component.add_Singlete", ""),
    ("model.sort_by_area", "menu.model", "component.sort_by_area", ""),
    ("model.clear_components", "menu.model", "component.clear_all", ""),
    ("model.phase_predict", "menu.model", "phase.predict_toggle", ""),
    ("fit.identify_phases", "menu.model", "phase.identify", ""),
    ("model.compound_library", "menu.model", "compound.menu", ""),
    ("fit.free_all", "menu.model", "fit.free_all", "Ctrl+F"),
    ("fit.fix_all", "menu.model", "fit.fix_all", "Ctrl+Shift+F"),
    ("fit.constraints", "menu.model", "options.constraints", ""),
    ("fit.physical_presets", "menu.model", "options.physical_presets", ""),
    ("model.param_limits", "menu.model", "view.param_limits", ""),
    ("fit.component_limits", "menu.model", "limits.menu_table", ""),
    # ── Ajuste ──
    ("fit.run", "menu.fit", "fit.run", "Ctrl+R"),
    ("fit.undo_fit", "menu.fit", "fit.undo_fit", "Ctrl+Z"),
    ("fit.history", "menu.fit", "history.title", ""),
    ("fit.mask_edit", "menu.fit", "mask.edit", ""),
    ("fit.mask_clear", "menu.fit", "mask.clear", ""),
    ("fit.strategy_explore", "menu.fit", "fit.strategy_explore", ""),
    ("fit.strategy_local", "menu.fit", "fit.strategy_local", ""),
    ("fit.advanced_options", "menu.fit", "options.advanced_fit", ""),
    # ── Resultados ──
    ("results.diagnostics", "menu.results", "results.diagnostics", ""),
    ("results.show_distribution", "menu.results", "button.show_distribution", ""),
    ("fit.bootstrap", "menu.results", "fit.bootstrap", ""),
    ("fit.profile_likelihood", "menu.results", "fit.profile_likelihood", ""),
    ("fit.lcurve", "menu.results", "bhf.lcurve_alpha", ""),
    ("file.copy_results", "menu.file", "file.copy_results", "Ctrl+Shift+C"),
    ("file.save_fit", "menu.file", "file.save_fit", ""),
    ("file.export_distribution", "menu.file", "file.export_distribution", ""),
    ("file.export_report", "menu.file", "file.export_report", ""),
    ("file.export_short_report", "menu.file", "file.export_short_report", ""),
    # ── Herramientas ──
    ("fit.batch_fit", "menu.tools", "fit.batch_fit", ""),
    ("fit.global_neel_fit", "menu.tools", "fit.global_neel_fit", ""),
    ("file.import_normos_job", "menu.file", "file.import_normos_job", ""),
    ("file.export_normos_job", "menu.file", "file.export_normos_job", ""),
    ("file.import_wmoss_po", "menu.file", "file.import_wmoss_po", ""),
    ("file.import_winnormos_pxp", "menu.file", "file.import_winnormos_pxp", ""),
    ("fit.ollama_start", "menu.tools", "fit.ollama_start", ""),
    # ── Vista ──
    ("view.guided_mode", "menu.view", "guided.menu", ""),
    ("view.toolbar", "menu.view", "view.toolbar", ""),
    ("view.show_residual", "menu.view", "options.show_residual", ""),
    ("view.show_legend", "menu.view", "options.show_legend", ""),
    ("view.show_component_fill", "menu.view", "options.show_component_fill", ""),
    ("view.compact_params", "menu.view", "options.compact_params", ""),
    ("view.delta_vs_alpha", "menu.view", "delta_ref.option", ""),
    ("view.depth_as_area", "menu.view", "depth_area.option", ""),
    ("view.configure_layout", "menu.view", "view.configure_layout", ""),
    ("view.appearance_prefs", "menu.view", "prefs.appearance_language", ""),
    # ── Ayuda ──
    ("help.open", "menu.help", "help.open", "F1"),
    ("help.manual", "menu.help", "help.manual", ""),
    ("help.about", "menu.help", "help.about", ""),
    ("help.changelog", "menu.help", "help.changelog", ""),
    ("help.check_updates", "menu.help", "help.check_updates", ""),
    ("help.configure_updates", "menu.help", "help.configure_updates", ""),
    ("help.news", "menu.help", "help.news", ""),
]


class MenuBuilderMixin:
    # ── Menubar ──────────────────────────────────────────────────────────
    # Estructura (``MENU_LAYOUT``): Archivo / Datos / Modelo / Ajuste /
    # Resultados / Herramientas / Vista / Ayuda. El antiguo menú
    # "Opciones" (herencia Tk) se eliminó: duplicaba entradas de Ajuste y
    # Vista compartiendo los mismos QActionGroup exclusivos, con lo que sus
    # checkmarks nunca podían reflejar el estado (mismo problema que el
    # "Tema visual" duplicado retirado en v4.7.1).

    def _shortcut_for(self, action_id: str, default: str = "") -> str:
        """Devuelve el atajo personalizado para action_id, o el predeterminado."""
        return getattr(self, "_custom_shortcuts", {}).get(action_id, default)

    def _reg(self, action_id: str, action: "QtGui.QAction") -> "QtGui.QAction":
        """Registra una QAction y le aplica su atajo (custom o predeterminado).

        Permite que cualquier acción de menú sea configurable desde el editor de
        atajos aunque no traiga uno de fábrica.
        """
        default = next((d for a, _, _, d in SHORTCUT_REGISTRY if a == action_id), "")
        sc = self._shortcut_for(action_id, default)
        if sc:
            action.setShortcut(QtGui.QKeySequence(sc))
        self._action_registry[action_id] = action
        return action

    def _apply_custom_shortcuts(self, shortcuts: dict) -> None:
        """Aplica un dict {action_id: shortcut_str} a los QAction registrados."""
        self._custom_shortcuts = dict(shortcuts)
        for action_id, action in getattr(self, "_action_registry", {}).items():
            default = next((d for a, _, _, d in SHORTCUT_REGISTRY if a == action_id), "")
            new_sc = shortcuts.get(action_id, default)
            action.setShortcut(QtGui.QKeySequence(new_sc) if new_sc else QtGui.QKeySequence())

    def _build_menubar(self) -> None:
        self._action_registry: dict[str, QtGui.QAction] = {}
        self._submenus: dict[str, QtWidgets.QMenu] = {}
        mb = self.menuBar()
        # Las acciones se crean en menús de trabajo sin barra; al final,
        # ``_arrange_menus`` las coloca según ``MENU_LAYOUT``.

        # ── Archivo ──────────────────────────────────────────────────────
        file_menu = QtWidgets.QMenu(self)
        act_open = QtGui.QAction(tr("file.open"), self)
        act_open.triggered.connect(self.on_open)
        file_menu.addAction(act_open)
        self._reg("file.open", act_open)
        act_import = QtGui.QAction(tr("file.import", default="Importar…"), self)
        act_import.triggered.connect(lambda _checked=False: self.on_import())
        file_menu.addAction(act_import)
        self._reg("file.import", act_import)
        act_instruments = QtGui.QAction(
            tr("file.instruments", default="Equipos y calibraciones…"), self)
        act_instruments.triggered.connect(lambda _checked=False: self.on_instruments())
        file_menu.addAction(act_instruments)
        self._reg("file.instruments", act_instruments)
        self.recent_menu = file_menu.addMenu(tr("file.open_recent", default="Abrir recientes"))
        self._rebuild_recent_menu()
        self._submenus["recent"] = self.recent_menu
        act_compare = QtGui.QAction(tr("file.compare_spectrum"), self)
        act_compare.triggered.connect(self.on_open_comparison)
        file_menu.addAction(act_compare)
        self._reg("file.compare_spectrum", act_compare)
        self.act_clear_comparison = QtGui.QAction(tr("file.clear_comparison"), self)
        self.act_clear_comparison.triggered.connect(self.on_clear_comparison)
        self.act_clear_comparison.setEnabled(False)
        file_menu.addAction(self.act_clear_comparison)
        self._reg("file.clear_comparison", self.act_clear_comparison)
        # Pasó a Preferencias › General; durante una versión queda aquí un acceso.
        act_ask_instrument = self._prefs_redirect("data.ask_instrument",
                                                  tr("openinstr.menu"), "general")
        file_menu.addAction(act_ask_instrument)
        self.act_calibration_guide = QtGui.QAction(tr("calguide.menu"), self)
        self.act_calibration_guide.setToolTip(tr("calguide.menu_tip"))
        self.act_calibration_guide.triggered.connect(self.on_calibration_guide)
        file_menu.addAction(self.act_calibration_guide)
        self._reg("data.calibration_guide", self.act_calibration_guide)
        self.act_use_as_calib = QtGui.QAction(tr("file.use_as_calibration"), self)
        self.act_use_as_calib.triggered.connect(self._use_as_calibration_detailed)
        self.act_use_as_calib.setEnabled(False)
        file_menu.addAction(self.act_use_as_calib)
        self._reg("file.use_as_calibration", self.act_use_as_calib)
        self.act_clear_calibration = QtGui.QAction(tr("data.clear_calibration"), self)
        self.act_clear_calibration.setToolTip(tr("data.clear_calibration_tip"))
        self.act_clear_calibration.triggered.connect(
            lambda _checked=False: self.on_clear_calibration())
        file_menu.addAction(self.act_clear_calibration)
        self._reg("data.clear_calibration", self.act_clear_calibration)
        file_menu.addSeparator()
        web_menu = file_menu.addMenu(tr("file.web"))
        self._submenus["web"] = web_menu
        act_web_meas = QtGui.QAction(tr("file.web_measurements"), self)
        act_web_meas.triggered.connect(lambda: self._open_web_dialog("measurements"))
        web_menu.addAction(act_web_meas)
        act_web_calib = QtGui.QAction(tr("file.web_calibrations"), self)
        act_web_calib.triggered.connect(lambda: self._open_web_dialog("calibrations"))
        web_menu.addAction(act_web_calib)
        self.act_upload_session = QtGui.QAction(tr("file.upload_session"), self)
        self.act_upload_session.triggered.connect(self.on_upload_session)
        self.act_upload_session.setEnabled(False)
        web_menu.addAction(self.act_upload_session)
        file_menu.addSeparator()
        self.act_copy_results = QtGui.QAction(tr("file.copy_results"), self)
        self.act_copy_results.triggered.connect(self.on_copy_results)
        file_menu.addAction(self.act_copy_results)
        self._reg("file.copy_results", self.act_copy_results)
        self.act_save_fit = QtGui.QAction(tr("file.save_fit"), self)
        self.act_save_fit.triggered.connect(self.on_save_fit)
        self.act_save_fit.setEnabled(False)
        file_menu.addAction(self.act_save_fit)
        self._reg("file.save_fit", self.act_save_fit)
        self.act_export_distribution = QtGui.QAction(tr("file.export_distribution"), self)
        self.act_export_distribution.triggered.connect(lambda: self._export_distribution_data())
        self.act_export_distribution.setEnabled(False)
        file_menu.addAction(self.act_export_distribution)
        self._reg("file.export_distribution", self.act_export_distribution)
        self.act_export_report = QtGui.QAction(tr("file.export_report"), self)
        self.act_export_report.triggered.connect(self.on_export_report)
        self.act_export_report.setEnabled(False)
        file_menu.addAction(self.act_export_report)
        self._reg("file.export_report", self.act_export_report)
        self.act_export_short_report = QtGui.QAction(tr("file.export_short_report"), self)
        self.act_export_short_report.triggered.connect(self.on_export_short_report)
        self.act_export_short_report.setEnabled(False)
        file_menu.addAction(self.act_export_short_report)
        self._reg("file.export_short_report", self.act_export_short_report)
        file_menu.addSeparator()
        act_save_session = QtGui.QAction(tr("file.save_session"), self)
        act_save_session.triggered.connect(self.on_save_session)
        file_menu.addAction(act_save_session)
        self._reg("file.save_session", act_save_session)
        act_load_session = QtGui.QAction(tr("file.load_session"), self)
        act_load_session.triggered.connect(self.on_load_session)
        file_menu.addAction(act_load_session)
        self._reg("file.load_session", act_load_session)
        self.act_export_all = QtGui.QAction(tr("file.export_all"), self)
        self.act_export_all.triggered.connect(self.on_export_all)
        self.act_export_all.setEnabled(False)
        file_menu.addAction(self.act_export_all)
        self._reg("file.export_all", self.act_export_all)
        self.act_export_last = QtGui.QAction(tr("file.export_last"), self)
        self.act_export_last.triggered.connect(self.on_export_last)
        self.act_export_last.setEnabled(False)
        file_menu.addAction(self.act_export_last)
        self._reg("file.export_last", self.act_export_last)
        file_menu.addSeparator()
        # Modelos de otros programas (NORMOS, WMOSS, WinNormos), todos juntos:
        # solo se leen o escriben sus ficheros; no se ejecuta nada suyo.
        otros_menu = file_menu.addMenu(
            tr("file.other_programs", default="Otros programas"))
        self._submenus["other_programs"] = otros_menu
        act_import_job = QtGui.QAction(tr("file.import_normos_job"), self)
        act_import_job.triggered.connect(self.on_import_normos_job)
        otros_menu.addAction(act_import_job)
        self._reg("file.import_normos_job", act_import_job)
        act_export_job = QtGui.QAction(tr("file.export_normos_job"), self)
        act_export_job.triggered.connect(self.on_export_normos_job)
        otros_menu.addAction(act_export_job)
        self._reg("file.export_normos_job", act_export_job)
        act_import_po = QtGui.QAction(tr("file.import_wmoss_po"), self)
        act_import_po.triggered.connect(self.on_import_wmoss_po)
        otros_menu.addAction(act_import_po)
        self._reg("file.import_wmoss_po", act_import_po)
        act_import_pxp = QtGui.QAction(tr("file.import_winnormos_pxp"), self)
        act_import_pxp.triggered.connect(self.on_import_winnormos_pxp)
        otros_menu.addAction(act_import_pxp)
        self._reg("file.import_winnormos_pxp", act_import_pxp)
        file_menu.addSeparator()
        act_prefs = QtGui.QAction(tr("prefs.menu"), self)
        act_prefs.setMenuRole(QtGui.QAction.MenuRole.PreferencesRole)  # macOS: menú de la app
        act_prefs.triggered.connect(lambda _c=False: self.on_preferences())
        file_menu.addAction(act_prefs)
        self._reg("file.preferences", act_prefs)
        act_exit = QtGui.QAction(tr("file.exit"), self)
        act_exit.triggered.connect(self.close)
        file_menu.addAction(act_exit)
        self._reg("file.exit", act_exit)

        # ── Ajuste ───────────────────────────────────────────────────────
        fit_menu = QtWidgets.QMenu(self)
        self.act_fit = QtGui.QAction(tr("fit.run"), self)
        self.act_fit.triggered.connect(self.on_fit)
        self.act_fit.setEnabled(False)
        fit_menu.addAction(self.act_fit)
        self._reg("fit.run", self.act_fit)
        self.act_undo_fit = QtGui.QAction(tr("fit.undo_fit"), self)
        self.act_undo_fit.triggered.connect(self._undo_fit)
        self.act_undo_fit.setEnabled(False)
        fit_menu.addAction(self.act_undo_fit)
        self._reg("fit.undo_fit", self.act_undo_fit)
        self.act_fit_history = QtGui.QAction(
            tr("history.title", default="Historial de ajustes…"), self)
        self.act_fit_history.triggered.connect(lambda _checked=False: self.on_fit_history())
        self.act_fit_history.setEnabled(bool(getattr(self, "fit_history", None)))
        fit_menu.addAction(self.act_fit_history)
        self._reg("fit.history", self.act_fit_history)
        fit_menu.addSeparator()
        self._build_fit_mask_actions(fit_menu)
        # Estrategia: los mismos dos valores del desplegable del panel,
        # sincronizados en los dos sentidos.
        self._strategy_actions: dict[str, QtGui.QAction] = {}
        strat_group = QtGui.QActionGroup(self)
        for code in ("explore", "local"):
            a = QtGui.QAction(tr(f"fit.strategy_{code}"), self, checkable=True)
            a.setToolTip(tr("fit.strategy_tip"))
            a.triggered.connect(
                lambda _checked=False, c=code: self.strategy_combo.setCurrentIndex(
                    self.strategy_combo.findData(c)))
            strat_group.addAction(a)
            self._strategy_actions[code] = a
            self._reg(f"fit.strategy_{code}", a)
        self.strategy_combo.codeChanged.connect(self._sync_strategy_actions)
        self._sync_strategy_actions()
        # Modo de ajuste: radios para TODOS los modos del combo lateral
        # (sincronizados en ambos sentidos vía _on_mode_changed).
        mode_menu = fit_menu.addMenu(tr("fit.mode_menu", default="Modo de ajuste"))
        self._submenus["mode"] = mode_menu
        self.mode_action_group = QtGui.QActionGroup(self)
        self._mode_menu_actions = []
        for idx, label in enumerate(fit_mode_labels()):
            a = QtGui.QAction(label, self, checkable=True)
            if idx == 0:
                a.setChecked(True)
            a.triggered.connect(lambda _c=False, i=idx: self.mode_combo.setCurrentIndex(i))
            mode_menu.addAction(a)
            self.mode_action_group.addAction(a)
            self._mode_menu_actions.append(a)
        fit_menu.addSeparator()
        # Preparación del ajuste (acciones pre-ajuste).
        prep_menu = fit_menu.addMenu(tr("fit.prepare_menu", default="Preparación"))
        self.act_find_center = QtGui.QAction(tr("fit.find_center"), self)
        self.act_find_center.triggered.connect(self.on_find_center)
        self.act_find_center.setEnabled(False)
        prep_menu.addAction(self.act_find_center)
        self._reg("fit.find_center", self.act_find_center)
        self.act_init = QtGui.QAction(tr("fit.init_from_minima"), self)
        # QAction.triggered emits a checked=False argument.  Use a lambda so it
        # does not override on_init_from_minima(show_message=True).
        self.act_init.triggered.connect(lambda _checked=False: self.on_init_from_minima(show_message=True))
        self.act_init.setEnabled(False)
        prep_menu.addAction(self.act_init)
        self._reg("fit.init_from_minima", self.act_init)
        # Interruptor maestro de la predicción de fases (desactivado por defecto).
        self.act_phase_predict = QtGui.QAction(
            tr("phase.predict_toggle", default="Predicción de fases"), self,
            checkable=True)
        self.act_phase_predict.setChecked(getattr(self, "phase_predict_enabled", False))
        self.act_phase_predict.toggled.connect(self._on_phase_predict_toggled)
        prep_menu.addAction(self.act_phase_predict)
        self._reg("model.phase_predict", self.act_phase_predict)
        self.act_identify_phases = QtGui.QAction(
            tr("phase.identify", default="Identificar fases…"), self)
        self.act_identify_phases.triggered.connect(
            lambda _checked=False: self.on_identify_phases())
        self.act_identify_phases.setEnabled(False)
        prep_menu.addAction(self.act_identify_phases)
        self._reg("fit.identify_phases", self.act_identify_phases)
        act_compounds = QtGui.QAction(
            tr("compound.menu", default="Biblioteca de compuestos…"), self)
        act_compounds.triggered.connect(lambda _checked=False: self.on_compound_library())
        prep_menu.addAction(act_compounds)
        self._reg("model.compound_library", act_compounds)
        self.act_edit_minima = QtGui.QAction(
            tr("minima.edit_action", default="Editar mínimos (semi-manual)…"), self)
        self.act_edit_minima.triggered.connect(lambda _checked=False: self.on_edit_minima())
        self.act_edit_minima.setEnabled(False)
        prep_menu.addAction(self.act_edit_minima)
        self._reg("fit.edit_minima", self.act_edit_minima)
        # Añadir componente de un tipo / dibujarla / ordenar (gui/component_order.py).
        from core.component_drawing import DRAWABLE_KINDS
        from core.params import COMPONENT_KINDS
        for kind in COMPONENT_KINDS:
            act = QtGui.QAction(tr(f"component.add_{kind}"), self)
            act.triggered.connect(lambda _c=False, k=kind: self.on_add_component(k))
            self._reg(f"model.add_{kind}", act)
        for kind in DRAWABLE_KINDS:
            act = QtGui.QAction(tr(f"kind.{kind}", default=kind) + "…", self)
            act.setToolTip(tr(f"draw.hint_{kind}"))
            act.triggered.connect(lambda _c=False, k=kind: self.start_drawing(k))
            self._reg(f"model.draw_{kind}", act)
        act_sort = QtGui.QAction(tr("component.sort_by_area"), self)
        act_sort.setToolTip(tr("component.sort_by_area_tip"))
        act_sort.triggered.connect(lambda _c=False: self.on_sort_components_by_area())
        self._reg("model.sort_by_area", act_sort)
        act_clear = QtGui.QAction(tr("component.clear_all"), self)
        act_clear.setToolTip(tr("component.clear_all_tip"))
        act_clear.triggered.connect(lambda _c=False: self.on_clear_components())
        self._reg("model.clear_components", act_clear)
        self.act_restore_components = QtGui.QAction(tr("component.restore_all"), self)
        self.act_restore_components.setEnabled(False)
        self.act_restore_components.triggered.connect(
            lambda _c=False: self.on_restore_components())
        self._reg("model.restore_components", self.act_restore_components)
        self.act_auto_fit = QtGui.QAction(tr("fit.auto_from_minima"), self)
        self.act_auto_fit.triggered.connect(lambda _checked=False: self.on_auto_fit_from_minima())
        self.act_auto_fit.setEnabled(False)
        prep_menu.addAction(self.act_auto_fit)
        self._reg("fit.auto_from_minima", self.act_auto_fit)
        # Autoajuste del residuo: añade componentes para lo que falta sin
        # tocar las existentes (quedan fijas durante ese ajuste).
        self.act_auto_residual = QtGui.QAction(tr("fit.auto_residual"), self)
        self.act_auto_residual.setToolTip(tr("fit.auto_residual_tip"))
        self.act_auto_residual.triggered.connect(lambda _checked=False: self.on_auto_fit_residual())
        self.act_auto_residual.setEnabled(False)
        prep_menu.addAction(self.act_auto_residual)
        self._reg("fit.auto_residual", self.act_auto_residual)
        act_rules = QtGui.QAction(tr("autofit_rules.menu"), self)
        act_rules.setToolTip(tr("autofit_rules.menu_tip"))
        act_rules.triggered.connect(lambda _c=False: self.on_preferences("autofit"))
        self._reg("fit.autofit_rules", act_rules)
        self.act_ai = QtGui.QAction(tr("fit.ollama_start"), self)
        self.act_ai.triggered.connect(self.on_ai_summary)
        self.act_ai.setEnabled(False)
        prep_menu.addAction(self.act_ai)
        self._reg("fit.ollama_start", self.act_ai)
        # Análisis de errores post-ajuste (incluida la L-curve del modo distribución).
        err_menu = fit_menu.addMenu(tr("fit.error_analysis_menu", default="Análisis de errores"))
        self.act_bootstrap = QtGui.QAction(tr("fit.bootstrap"), self)
        self.act_bootstrap.triggered.connect(self.on_bootstrap)
        self.act_bootstrap.setEnabled(False)
        err_menu.addAction(self.act_bootstrap)
        self._reg("fit.bootstrap", self.act_bootstrap)
        self.act_profile = QtGui.QAction(tr("fit.profile_likelihood"), self)
        self.act_profile.triggered.connect(self.on_profile_likelihood)
        self.act_profile.setEnabled(False)
        err_menu.addAction(self.act_profile)
        self._reg("fit.profile_likelihood", self.act_profile)
        self.act_lcurve = QtGui.QAction(tr("bhf.lcurve_alpha"), self)
        self.act_lcurve.triggered.connect(self.on_lcurve)
        self.act_lcurve.setEnabled(False)
        err_menu.addAction(self.act_lcurve)
        self._reg("fit.lcurve", self.act_lcurve)
        self.act_batch = QtGui.QAction(tr("fit.batch_fit"), self)
        self.act_batch.triggered.connect(self.on_batch_fit)
        fit_menu.addAction(self.act_batch)
        self._reg("fit.batch_fit", self.act_batch)
        self.act_global_neel = QtGui.QAction(tr("fit.global_neel_fit"), self)
        self.act_global_neel.triggered.connect(self.on_global_neel_fit)
        fit_menu.addAction(self.act_global_neel)
        self._reg("fit.global_neel_fit", self.act_global_neel)
        fit_menu.addSeparator()
        # Gestión de parámetros del modelo.
        act_free_all = QtGui.QAction(tr("fit.free_all"), self)
        act_free_all.triggered.connect(lambda: self._set_all_fixed(False))
        fit_menu.addAction(act_free_all)
        self._reg("fit.free_all", act_free_all)
        act_fix_all = QtGui.QAction(tr("fit.fix_all"), self)
        act_fix_all.triggered.connect(lambda: self._set_all_fixed(True))
        fit_menu.addAction(act_fix_all)
        self._reg("fit.fix_all", act_fix_all)
        act_constraints = QtGui.QAction(tr("options.constraints"), self)
        act_constraints.triggered.connect(self.on_constraints)
        fit_menu.addAction(act_constraints)
        self._reg("fit.constraints", act_constraints)
        act_limits = QtGui.QAction(tr("limits.menu_table"), self)
        act_limits.triggered.connect(self.on_component_limits)
        fit_menu.addAction(act_limits)
        self._reg("fit.component_limits", act_limits)
        act_presets = QtGui.QAction(tr("options.physical_presets"), self)
        act_presets.triggered.connect(self.on_physical_presets)
        fit_menu.addAction(act_presets)
        self._reg("fit.physical_presets", act_presets)
        fit_menu.addSeparator()
        # Submenú de opciones avanzadas.
        # Las opciones avanzadas viven en una ventana con pestañas
        # (gui/advanced_options_dialog.py). Este submenú ya no está en la
        # barra: sus acciones son el estado que la ventana muestra y cambia
        # (y que leen la sesión, los presets y el ajuste).
        adv_menu = fit_menu.addMenu(tr("options.advanced_fit"))
        act_adv = QtGui.QAction(tr("options.advanced_fit") + "…", self)
        act_adv.triggered.connect(lambda _checked=False: self.on_advanced_options())
        self._reg("fit.advanced_options", act_adv)
        # Perfil de línea
        prof_menu = adv_menu.addMenu(tr("options.line_profile"))
        self.profile_action_group = QtGui.QActionGroup(self)
        for kind, key in (("Lorentziana", "options.profile_lorentzian"),
                          ("Voigt", "options.profile_voigt")):
            a = QtGui.QAction(tr(key), self, checkable=True)
            if kind == "Lorentziana":
                a.setChecked(True)
            a.setData(kind)
            a.triggered.connect(lambda _c, k=kind: self.calib._set_line_profile(k))
            prof_menu.addAction(a); self.profile_action_group.addAction(a)
        # El perfil también se cambia desde el desplegable del panel y desde el
        # clic derecho sobre σ: el radio de este menú tiene que seguirlos.
        self.calib.profileChanged.connect(self._sync_profile_menu)
        # Verosimilitud
        lik_menu = adv_menu.addMenu(tr("options.likelihood"))
        self.likelihood_action_group = QtGui.QActionGroup(self)
        for val, key in (("gauss", "options.likelihood_gauss"),
                          ("poisson", "options.likelihood_poisson")):
            a = QtGui.QAction(tr(key), self, checkable=True)
            if val == self.likelihood:
                a.setChecked(True)
            a.triggered.connect(lambda _c=False, v=val: setattr(self, "likelihood", v))
            lik_menu.addAction(a); self.likelihood_action_group.addAction(a)
        # Pérdida robusta
        loss_menu = adv_menu.addMenu(tr("options.robust_loss"))
        self.loss_action_group = QtGui.QActionGroup(self)
        for val, key in (("linear", "options.loss_linear"),
                          ("soft_l1", "options.loss_soft_l1"),
                          ("huber", "options.loss_huber")):
            a = QtGui.QAction(tr(key), self, checkable=True)
            if val == self.robust_loss:
                a.setChecked(True)
            a.triggered.connect(lambda _c=False, v=val: setattr(self, "robust_loss", v))
            loss_menu.addAction(a); self.loss_action_group.addAction(a)
        # Propagar σ calibración (check)
        self.act_propagate = QtGui.QAction(tr("options.propagate_calib"), self,
                                            checkable=True)
        self.act_propagate.setChecked(self.propagate_calib)
        self.act_propagate.toggled.connect(
            lambda b: setattr(self, "propagate_calib", bool(b)))
        adv_menu.addAction(self.act_propagate)
        # Optimización global DE (check)
        self.act_global_opt = QtGui.QAction(tr("options.global_opt"), self,
                                             checkable=True)
        self.act_global_opt.setChecked(self.global_opt)
        self.act_global_opt.toggled.connect(
            lambda b: setattr(self, "global_opt", bool(b)))
        adv_menu.addAction(self.act_global_opt)
        # Arranques múltiples (spinbox inline)
        _wa = QtWidgets.QWidgetAction(self)
        _ms_container = QtWidgets.QWidget()
        _ms_h = QtWidgets.QHBoxLayout(_ms_container)
        _ms_h.setContentsMargins(16, 2, 8, 2)
        _ms_h.addWidget(QtWidgets.QLabel(tr("options.multistart_n")))
        _ms_h.addStretch(1)
        from core.param_overrides import effective_fit_init_specs as _eff_fi
        _fi = _eff_fi()
        self._multistart_spin = QtWidgets.QSpinBox()
        self._multistart_spin.setRange(0, int(_fi["multistart_n_max"].default))
        self._multistart_spin.setValue(getattr(self, "multistart_n", 8))
        self._multistart_spin.setFixedWidth(50)
        def _on_multistart_changed(v: int) -> None:
            self.multistart_n = v
            self._save_settings()
        self._multistart_spin.valueChanged.connect(_on_multistart_changed)
        _ms_h.addWidget(self._multistart_spin)
        _wa.setDefaultWidget(_ms_container)
        adv_menu.addAction(_wa)
        # Escalado global automático (DE si el multistart acaba con χ²red alto)
        self.act_auto_global = QtGui.QAction(
            tr("options.auto_global", default="Escalado global automático (DE)"),
            self, checkable=True)
        self.act_auto_global.setChecked(getattr(self, "auto_global", True))
        self.act_auto_global.toggled.connect(
            lambda b: (setattr(self, "auto_global", bool(b)), self._save_settings()))
        adv_menu.addAction(self.act_auto_global)
        # Cotas blandas (profundidad 0–0.30 que se suelta si se queda pegada).
        # Va con la sesión, no es preferencia: cambia el ajuste.
        self.act_soft_bounds = QtGui.QAction(
            tr("options.soft_bounds", default="Cotas blandas (profundidad ≤ 0.30, se sueltan si se pegan)"),
            self, checkable=True)
        self.act_soft_bounds.setChecked(getattr(self, "soft_bounds", True))
        self.act_soft_bounds.toggled.connect(
            lambda b: setattr(self, "soft_bounds", bool(b)))
        adv_menu.addAction(self.act_soft_bounds)
        # Integración del modelo sobre el canal (Gauss-Legendre, 1 = centro)
        _wa2 = QtWidgets.QWidgetAction(self)
        _cs_container = QtWidgets.QWidget()
        _cs_h = QtWidgets.QHBoxLayout(_cs_container)
        _cs_h.setContentsMargins(16, 2, 8, 2)
        _cs_h.addWidget(QtWidgets.QLabel(
            tr("options.channel_sub", default="Integración por canal")))
        _cs_h.addStretch(1)
        self._channel_sub_spin = QtWidgets.QSpinBox()
        self._channel_sub_spin.setRange(1, 8)
        self._channel_sub_spin.setValue(getattr(self, "channel_sub", 1))
        self._channel_sub_spin.setFixedWidth(50)
        self._channel_sub_spin.setToolTip(tr(
            "tooltip.channel_sub",
            default="1 = evaluar en el centro del canal (clásico). >1 integra el "
                    "modelo sobre la anchura del canal; útil si el canal no es ≪ Γ."))
        def _on_channel_sub_changed(v: int) -> None:
            self.channel_sub = v
            self._save_settings()
        self._channel_sub_spin.valueChanged.connect(_on_channel_sub_changed)
        _cs_h.addWidget(self._channel_sub_spin)
        _wa2.setDefaultWidget(_cs_container)
        adv_menu.addAction(_wa2)
        # Líneas sueltas: δ ampliado a ±(vmax+2)
        self.act_wide_delta = QtGui.QAction(
            tr("options.wide_delta", default="Líneas sueltas (δ sin límite físico)"),
            self, checkable=True)
        self.act_wide_delta.setChecked(getattr(self, "wide_delta", False))
        self.act_wide_delta.toggled.connect(
            lambda b: (setattr(self, "wide_delta", bool(b)), self._save_settings()))
        adv_menu.addAction(self.act_wide_delta)
        # Modelo de absorbente
        abs_menu = adv_menu.addMenu(tr("absorber.model_label"))
        self.absorber_action_group = QtGui.QActionGroup(self)
        for val, key in (("thin", "absorber.thin"),
                          ("thickness", "absorber.thickness"),
                          ("transmission", "absorber.transmission")):
            a = QtGui.QAction(tr(key), self, checkable=True)
            if val == self.absorber_model:
                a.setChecked(True)
            # Sincroniza el combo del panel (fuente que lee el motor); el combo
            # emite paramChanged, que re-sincroniza el atributo y refresca el
            # plot. Un setattr directo dejaba el fit usando el modelo antiguo.
            a.triggered.connect(lambda _c=False, v=val: self.calib.set_absorber_model(v))
            abs_menu.addAction(a); self.absorber_action_group.addAction(a)
        # Convenios de compatibilidad con NORMOS: tres elecciones excluyentes.
        # La primera opción de cada grupo es la de Fitbauer (defecto).
        conv_menu = adv_menu.addMenu(tr("conventions.menu",
                                        default="Convenios (compatibilidad NORMOS)"))
        conv_menu.setToolTipsVisible(True)
        grupos = (
            ("sextet_pattern", "conventions.sextet_title", "Patrón de líneas del sextete",
             (("normos", "conventions.sextet_normos_opt",
               "Momentos nucleares (Fitbauer y NORMOS)"),
              ("legacy", "conventions.sextet_legacy", "Histórico de Fitbauer (hasta v5.2.4)")),
             "conventions.sextet_tip",
             "Por defecto, posiciones derivadas de los momentos nucleares, como NORMOS. "
             "El histórico reproduce sesiones y calibraciones anteriores a la v5.2.5."),
            ("intensity_convention", "conventions.intensity_title", "Razones de intensidad",
             (("depth", "conventions.intensity_depth", "Por profundidad (Fitbauer)"),
              ("area", "conventions.intensity_area_opt", "Por área (NORMOS: D13/D23)")),
             "conventions.intensity_tip",
             "Solo difieren si las anchuras Γ2/Γ3 no son iguales a Γ1."),
            ("relax_convention", "conventions.relax_title", "Relajación con poblaciones desiguales",
             (("blume", "conventions.relax_blume", "Blume, balance detallado (Fitbauer)"),
              ("normos", "conventions.relax_normos_opt", "Regla de NORMOS (BSAT)")),
             "conventions.relax_tip",
             "Solo difieren con polarización P > 0; la de NORMOS no cumple el "
             "balance detallado."),
        )
        for kind, title_key, title_def, opciones, tip_key, tip_def in grupos:
            sub = conv_menu.addMenu(tr(title_key, default=title_def))
            sub.setToolTipsVisible(True)
            grupo = QtGui.QActionGroup(self)
            actual = getattr(self, kind, opciones[0][0])
            for val, key, defecto in opciones:
                a = QtGui.QAction(tr(key, default=defecto), self, checkable=True)
                a.setChecked(val == actual)
                a.setToolTip(tr(tip_key, default=tip_def))
                a.triggered.connect(
                    lambda _c=False, k=kind, v=val: self.set_convention(k, v))
                sub.addAction(a)
                grupo.addAction(a)
            setattr(self, f"_{kind}_action_group", grupo)
        adv_menu.addSeparator()
        # P(BHF) extras
        self.act_add_sharp = QtGui.QAction(tr("options.add_sharp"), self,
                                            checkable=True)
        self.act_add_sharp.setChecked(self.dist_use_sharp)
        self.act_add_sharp.toggled.connect(self._set_dist_use_sharp)
        adv_menu.addAction(self.act_add_sharp)
        # Reabrir el gráfico de la última distribución ajustada (1D/2D).
        self.act_show_distribution = QtGui.QAction(
            tr("button.show_distribution", default="Ver distribución…"), self)
        self.act_show_distribution.triggered.connect(self._on_reopen_map_dialog)
        self._reg("results.show_distribution", self.act_show_distribution)
        # Ventana de diagnóstico del último ajuste (también desde el indicador
        # de la barra de estado); activa solo cuando hay comprobaciones.
        self.act_fit_diagnostics = QtGui.QAction(
            tr("results.diagnostics", default="Diagnóstico del ajuste…"), self)
        self.act_fit_diagnostics.triggered.connect(
            lambda _checked=False: self.show_fit_diagnostics())
        self.act_fit_diagnostics.setEnabled(False)
        self._reg("results.diagnostics", self.act_fit_diagnostics)


        # ── Vista ────────────────────────────────────────────────────────
        view_menu = QtWidgets.QMenu(self)
        self.act_show_residual = QtGui.QAction(tr("options.show_residual"), self,
                                                checkable=True, checked=self._show_residual_pref)
        self.act_show_residual.toggled.connect(self._on_show_residual_toggled)
        self.act_show_residual.toggled.connect(lambda _: self._refresh_plot())
        view_menu.addAction(self.act_show_residual)
        self._reg("view.show_residual", self.act_show_residual)
        self.act_show_legend = QtGui.QAction(tr("options.show_legend"), self,
                                              checkable=True, checked=True)
        self.act_show_legend.toggled.connect(lambda _: self._refresh_plot())
        view_menu.addAction(self.act_show_legend)
        self._reg("view.show_legend", self.act_show_legend)
        self.act_show_component_fill = QtGui.QAction(tr("options.show_component_fill"), self,
                                                     checkable=True, checked=True)
        self.act_show_component_fill.toggled.connect(lambda _: self._refresh_plot())
        view_menu.addAction(self.act_show_component_fill)
        self._reg("view.show_component_fill", self.act_show_component_fill)
        # Modo compacto: los parámetros pierden el slider y pasan de dos filas
        # a una, para que quepan varios componentes a la vez. No esconde nada.
        self.act_compact_params = QtGui.QAction(
            tr("options.compact_params",
               default="Parámetros compactos (sin deslizadores)"),
            self, checkable=True)
        self.act_compact_params.setChecked(getattr(self, "compact_params", False))
        self.act_compact_params.toggled.connect(self._on_compact_params_toggled)
        view_menu.addAction(self.act_compact_params)
        self._reg("view.compact_params", self.act_compact_params)
        # Modo guiado: panel lateral con los pasos de un ajuste.
        self.act_guided_mode = QtGui.QAction(
            tr("guided.menu", default="Modo guiado"), self, checkable=True)
        self.act_guided_mode.setChecked(getattr(self, "guided_mode", False))
        self.act_guided_mode.toggled.connect(self._on_guided_toggled)
        self._reg("view.guided_mode", self.act_guided_mode)
        self.act_show_toolbar = QtGui.QAction(tr("view.toolbar"), self, checkable=True)
        self.act_show_toolbar.setChecked(bool(getattr(self, "show_toolbar", True)))
        self.act_show_toolbar.toggled.connect(self._on_show_toolbar_toggled)
        self._reg("view.toolbar", self.act_show_toolbar)
        # δ de los paneles respecto al α-Fe de la calibración (solo se ve
        # distinto: el ajuste sigue respecto a la fuente).
        self.act_delta_vs_alpha = QtGui.QAction(tr("delta_ref.option"), self, checkable=True)
        self.act_delta_vs_alpha.setChecked(getattr(self, "delta_vs_alpha", False))
        self.act_delta_vs_alpha.setToolTip(tr("delta_ref.option_tip"))
        self.act_delta_vs_alpha.toggled.connect(self._on_delta_vs_alpha_toggled)
        self._reg("view.delta_vs_alpha", self.act_delta_vs_alpha)
        # Profundidad de los paneles vista como área absoluta (solo se ve
        # distinto: el ajuste sigue con la profundidad).
        self.act_depth_as_area = QtGui.QAction(tr("depth_area.option"), self, checkable=True)
        self.act_depth_as_area.setChecked(getattr(self, "depth_as_area", False))
        self.act_depth_as_area.setToolTip(tr("depth_area.option_tip"))
        self.act_depth_as_area.toggled.connect(self._on_depth_as_area_toggled)
        self._reg("view.depth_as_area", self.act_depth_as_area)
        view_menu.addSeparator()
        style_menu = view_menu.addMenu(tr("options.plot_style"))
        self._submenus["plot_style"] = style_menu
        self.style_action_group = QtGui.QActionGroup(self)
        for value, label_key in (
            ("classic", "plot_style.classic"),
            ("modern", "plot_style.modern"),
            ("publication", "plot_style.publication"),
            ("dark", "plot_style.dark"),
        ):
            act = QtGui.QAction(tr(label_key), self, checkable=True)
            act.setData(value)
            if value == self.plot_style_name:
                act.setChecked(True)
            act.triggered.connect(lambda _checked=False, v=value: self._set_plot_style(v))
            style_menu.addAction(act)
            self.style_action_group.addAction(act)

        # Tema visual, tema de color e idioma pasaron a Preferencias › Apariencia
        # y General; durante una versión queda en Vista un acceso.
        self._prefs_redirect("view.appearance_prefs", tr("prefs.appearance_language"),
                             "appearance")
        view_menu.addSeparator()
        act_configure_layout = QtGui.QAction(tr("view.configure_layout"), self)
        act_configure_layout.triggered.connect(self.on_configure_layout)
        view_menu.addAction(act_configure_layout)
        self._reg("view.configure_layout", act_configure_layout)
        # Pasó a Preferencias › Ajuste (on_param_limits abre esa pestaña).
        self._prefs_redirect("model.param_limits",
                             tr("view.param_limits", default="Límites de parámetros…"), "fit")

        # ── Ayuda ────────────────────────────────────────────────────────
        help_menu = mb.addMenu(tr("menu.help"))
        act_help = QtGui.QAction(tr("help.open"), self)
        act_help.triggered.connect(lambda _checked=False: self.on_help())
        help_menu.addAction(act_help)
        self._reg("help.open", act_help)
        act_manual = QtGui.QAction(tr("help.manual", default="Manual (PDF, inglés)"), self)
        act_manual.triggered.connect(lambda _checked=False: self.on_open_manual())
        help_menu.addAction(act_manual)
        self._reg("help.manual", act_manual)
        act_shortcuts = QtGui.QAction(tr("help.shortcuts", default="Atajos de teclado…"), self)
        act_shortcuts.triggered.connect(lambda _checked=False: self.on_help(show_shortcuts=True))
        help_menu.addAction(act_shortcuts)
        act_about = QtGui.QAction(tr("help.about"), self)
        act_about.triggered.connect(self.on_about)
        help_menu.addAction(act_about)
        self._reg("help.about", act_about)
        help_menu.addSeparator()
        act_changelog = QtGui.QAction(tr("help.changelog"), self)
        act_changelog.triggered.connect(self.on_changelog)
        help_menu.addAction(act_changelog)
        self._reg("help.changelog", act_changelog)
        act_check_updates = QtGui.QAction(tr("help.check_updates"), self)
        act_check_updates.triggered.connect(self.on_check_updates)
        help_menu.addAction(act_check_updates)
        self._reg("help.check_updates", act_check_updates)
        help_menu.addAction(self._prefs_redirect(
            "help.configure_updates", tr("help.configure_updates"), "general"))
        act_news = QtGui.QAction(tr("help.news"), self)
        act_news.triggered.connect(lambda _checked=False: self.on_open_news())
        help_menu.addAction(act_news)
        self._reg("help.news", act_news)
        self._arrange_menus(help_menu)
        self._build_toolbar()

    def _arrange_menus(self, before: QtWidgets.QMenu) -> None:
        """Coloca en la barra los menús de ``MENU_LAYOUT`` delante de ``before``."""
        mb = self.menuBar()
        self._menus: dict[str, QtWidgets.QMenu] = {}

        def fill(menu: QtWidgets.QMenu, items) -> None:
            menu.setToolTipsVisible(True)
            for item in items:
                if item == "-":
                    menu.addSeparator()
                elif isinstance(item, tuple):
                    sub = menu.addMenu(tr(item[0]))
                    fill(sub, item[1])
                    self._menus[item[0]] = sub
                elif item.startswith("@"):
                    menu.addMenu(self._submenus[item[1:]])
                else:
                    menu.addAction(self._action_registry[item])

        for title_key, items in MENU_LAYOUT:
            menu = QtWidgets.QMenu(tr(title_key), mb)
            fill(menu, items)
            mb.insertMenu(before.menuAction(), menu)
            self._menus[title_key] = menu

    # ── Barra de herramientas ────────────────────────────────────────────
    def _build_toolbar(self) -> None:
        """Barra bajo los menús (``TOOLBAR_LAYOUT``): las mismas QAction de los
        menús, así que su estado (activo, marcado) es siempre el mismo."""
        tb = QtWidgets.QToolBar(tr("view.toolbar"), self)
        tb.setObjectName("MainToolBar")
        tb.setMovable(False)
        tb.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextOnly)
        self._toolbar_buttons: dict[str, QtWidgets.QToolButton] = {}
        for item in TOOLBAR_LAYOUT:
            if item == "-":
                tb.addSeparator()
                continue
            if item in ("@autofit", "@add_component"):
                menu_key = "menu.autofit" if item == "@autofit" else "menu.add_component"
                btn = QtWidgets.QToolButton(tb)
                btn.setText(tr(TOOLBAR_TEXT[item]))
                btn.setToolTip(tr(menu_key))
                btn.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
                btn.setMenu(self._menus[menu_key])
                tb.addWidget(btn)
            else:
                act = self._action_registry[item]
                # Texto corto en la barra (iconText); el menú sigue con el
                # largo y el bocadillo con el de la acción.
                act.setIconText(tr(TOOLBAR_TEXT[item]))
                tb.addAction(act)
                btn = tb.widgetForAction(act)
            self._toolbar_buttons[item] = btn
        self.addToolBar(QtCore.Qt.ToolBarArea.TopToolBarArea, tb)
        self.main_toolbar = tb
        tb.setVisible(bool(getattr(self, "show_toolbar", True)))

    def _on_show_toolbar_toggled(self, checked: bool) -> None:
        self.show_toolbar = bool(checked)
        tb = getattr(self, "main_toolbar", None)
        if tb is not None:
            tb.setVisible(self.show_toolbar)
        self._save_settings()

    # ── Estrategia (menú ↔ desplegable del panel) ────────────────────────
    def _sync_strategy_actions(self, *_args) -> None:
        code = self.strategy_combo.currentData() if hasattr(self, "strategy_combo") else None
        for c, act in getattr(self, "_strategy_actions", {}).items():
            act.blockSignals(True)
            act.setChecked(c == code)
            act.blockSignals(False)

    def on_preferences(self, page: str = "general") -> None:
        """Abre Preferencias en la pestaña ``page`` (``gui.preferences_dialog.PAGES``)."""
        from gui.preferences_dialog import PreferencesDialog
        dlg = PreferencesDialog(self, page)
        self._preferences_dialog = dlg
        try:
            dlg.exec()
        finally:
            self._preferences_dialog = None

    def _prefs_redirect(self, action_id: str, label: str, page: str) -> QtGui.QAction:
        """Acceso que queda en el menú antiguo de algo que pasó a Preferencias:
        «<rótulo> → Preferencias…», abre la pestaña ``page``."""
        act = QtGui.QAction(tr("prefs.moved", label=label.rstrip("…").rstrip(".")), self)
        act.setToolTip(tr("prefs.moved_tip"))
        act.triggered.connect(lambda _c=False, p=page: self.on_preferences(p))
        self._reg(action_id, act)
        return act

    def on_param_limits(self) -> None:
        """Límites de parámetros: hoy en Preferencias › Ajuste."""
        self.on_preferences("fit")

    def apply_param_limits(self) -> None:
        """Aplica al momento los límites guardados en el diálogo.

        Antes se leían solo al construir los controles y había que reiniciar.
        Cambian rangos, pasos y decimales de los controles (sin tocar sus
        valores) y los umbrales de inicialización y detección de mínimos.
        """
        from core.param_overrides import (effective_calibration_specs,
                                          effective_component_specs,
                                          effective_distribution_specs)
        from gui.controls import ParamControl
        from gui import minima_analysis
        minima_analysis.reload_param_specs()
        cspecs = effective_component_specs()
        for cp in self.components_panels:
            cp.apply_specs(cspecs)
        for name, spec in effective_calibration_specs().items():
            ctl = getattr(self.calib, name, None)
            if name != "center" and isinstance(ctl, ParamControl):
                ctl.apply_spec(spec)
        counts = getattr(self.file, "counts", None)
        n = int(len(counts)) if counts is not None else 512
        self._update_center_range(n)
        d = getattr(self, "dist_panel", None)
        if d is not None:
            dspecs = effective_distribution_specs()
            d._dist_eff_specs = dspecs
            for name, spec in dspecs.items():
                ctl = getattr(d, name, None)
                if isinstance(ctl, ParamControl):
                    ctl.apply_spec(spec)
        self.statusBar().showMessage(tr("param_limits.applied",
                                        default="Límites de parámetros aplicados."), 5000)

    def _set_dist_use_sharp(self, enabled: bool) -> None:
        self.dist_use_sharp = bool(enabled)
        act = getattr(self, "act_add_sharp", None)
        if act is not None and act.isChecked() != self.dist_use_sharp:
            act.blockSignals(True)
            act.setChecked(self.dist_use_sharp)
            act.blockSignals(False)
        if hasattr(self, "dist_panel") and self.dist_panel.use_sharp.isChecked() != self.dist_use_sharp:
            self.dist_panel.use_sharp.blockSignals(True)
            self.dist_panel.use_sharp.setChecked(self.dist_use_sharp)
            self.dist_panel.use_sharp.blockSignals(False)
        # En distribución, los sextetes solo se ven si se suman como nítidas.
        if hasattr(self, "_using_tabs") and self._using_tabs is not None:
            self._sync_component_count(self._ui_action_state().n_components)
            self._check_layout()
        self._simulate_enabled = True
        self._refresh_plot()


    def _sync_profile_menu(self, kind: str) -> None:
        """Marca en el menú el perfil activo, se haya cambiado donde se haya cambiado."""
        for act in getattr(self, "profile_action_group", QtGui.QActionGroup(self)).actions():
            act.setChecked(act.data() == kind)

    def _set_language(self, code: str) -> None:
        set_language(code)
        # Persistir (best-effort)
        try:
            update_settings(ui_language=code)
        except Exception:
            pass
        QtWidgets.QMessageBox.information(
            self, tr("language.restart_title"), tr("language.restart_message"))
