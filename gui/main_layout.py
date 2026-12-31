"""Construcción del layout principal de la ventana Qt."""
from __future__ import annotations

from PySide6 import QtCore, QtWidgets
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT as NavigationToolbar

from mossbauer_i18n import tr
from core.build_info import full_version
from core.constants import APP_NAME, APP_AUTHOR, APP_DEPARTMENT
from gui.branding import _logo_pixmap
from gui.canvas import SpectrumCanvas
from gui.controls import CodeComboBox
from gui.distribution_panel import DistributionPanel
from gui.fix_lock import FixGroup, FixLockButton
from gui.isotope_ui import fill_isotope_combo
from gui.panels import CalibrationPanel, ComponentPanel, InfoPanel

from core.params import MAX_COMPONENTS as MAX_QT_COMPONENTS


def fit_mode_labels() -> list[str]:
    """Etiquetas de los modos de ajuste, en el orden del índice de modo.

    Fuente única para el combo lateral y el submenú Ajuste → Modo de ajuste:
    los índices deben coincidir con los que maneja ``_on_mode_changed``.
    """
    return [
        tr("options.discrete_sextets"),
        tr("options.distribution_bhf"),
        "P(ΔEQ)",
        "P(IS)",
        "P(BHF, ΔEQ) 2D",
        "P(IS, ΔEQ) 2D",
        "P(BHF, IS) 2D",
    ]


class MainLayoutMixin:
    # ── Construcción de la UI ────────────────────────────────────────────
    def _build_ui(self) -> None:
        central = QtWidgets.QWidget(self); self.setCentralWidget(central)
        layout = QtWidgets.QHBoxLayout(central); layout.setContentsMargins(4, 4, 4, 4)
        # El layout central NO debe redimensionar la ventana según su contenido:
        # al añadir/quitar componentes (apilado) el tamaño global se mantiene.
        layout.setSizeConstraint(QtWidgets.QLayout.SetNoConstraint)
        # Mínimo de ventana fijo e independiente del contenido.
        self.setMinimumSize(900, 520)
        splitter = QtWidgets.QSplitter(QtCore.Qt.Horizontal); layout.addWidget(splitter)
        self._main_splitter = splitter

        # ── Columna izquierda: cabecera + file info + calibración + sextete ─
        left = QtWidgets.QWidget()
        lv = QtWidgets.QVBoxLayout(left); lv.setContentsMargins(6, 6, 6, 6); lv.setSpacing(8)
        self._left_panels_layout = lv

        # Módulo cabecera (igual que en Tk): banner con nombre, subtítulo y autor.
        self.header_box = QtWidgets.QFrame()
        self.header_box.setObjectName("AppHeader")
        hb = QtWidgets.QHBoxLayout(self.header_box)
        hb.setContentsMargins(12, 8, 12, 8); hb.setSpacing(10)
        self.header_logo = QtWidgets.QLabel()
        _hpix = _logo_pixmap(54)
        if _hpix is not None:
            self.header_logo.setPixmap(_hpix)
            hb.addWidget(self.header_logo, 0, QtCore.Qt.AlignVCenter)
        _header_text = QtWidgets.QVBoxLayout(); _header_text.setSpacing(1)
        # Título + distintivo de versión en la misma línea: el salto a v5 es
        # una versión mayor y conviene que se vea al abrir el programa, sin
        # tener que ir a Ayuda → Acerca de.
        _title_row = QtWidgets.QHBoxLayout()
        _title_row.setSpacing(8)
        self.header_title = QtWidgets.QLabel(APP_NAME)
        self.header_title.setObjectName("AppHeaderTitle")
        self.header_title.setWordWrap(True)
        self.header_version = QtWidgets.QLabel(f"v{full_version()}")
        self.header_version.setObjectName("AppHeaderVersion")
        _title_row.addWidget(self.header_title, 0, QtCore.Qt.AlignVCenter)
        _title_row.addWidget(self.header_version, 0, QtCore.Qt.AlignVCenter)
        _title_row.addStretch(1)
        self._header_sub_labels = [
            QtWidgets.QLabel(tr("main.subtitle")),
            QtWidgets.QLabel(APP_AUTHOR),
            QtWidgets.QLabel(tr("app.department", default=APP_DEPARTMENT)),
        ]
        _header_text.addLayout(_title_row)
        for lbl in self._header_sub_labels:
            lbl.setWordWrap(True)
            _header_text.addWidget(lbl)
        hb.addLayout(_header_text, 1)
        lv.addWidget(self.header_box)

        self.file_box = QtWidgets.QGroupBox(tr("controls.file_box"))
        fb = QtWidgets.QVBoxLayout(self.file_box)
        self.file_label = QtWidgets.QLabel("—"); self.file_label.setWordWrap(True)
        fb.addWidget(self.file_label)
        self.calib_label = QtWidgets.QLabel("")
        self.calib_label.setWordWrap(True)
        self.calib_label.setStyleSheet("color: #0e7490; font-size: 9pt;")
        fb.addWidget(self.calib_label)
        # Clic derecho sobre el cuadro de fichero → menú "usar como calibración".
        self.file_box.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.file_box.customContextMenuRequested.connect(self._show_file_box_menu)
        self.file_label.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.file_label.customContextMenuRequested.connect(self._show_file_box_menu)
        lv.addWidget(self.file_box)

        # Isótopo del análisis y posiciones de sus líneas a 33 T.
        ref_box = QtWidgets.QGroupBox(tr("controls.reference_box"))
        rb = QtWidgets.QVBoxLayout(ref_box)
        iso_row = QtWidgets.QHBoxLayout()
        iso_row.addWidget(QtWidgets.QLabel(tr("isotope.label")))
        self.isotope_combo = QtWidgets.QComboBox()
        fill_isotope_combo(self.isotope_combo)
        self.isotope_combo.setToolTip(tr("isotope.tip"))
        self.isotope_combo.currentIndexChanged.connect(
            lambda _i: self.set_isotope(self.isotope_combo.currentData()))
        iso_row.addWidget(self.isotope_combo)
        iso_row.addStretch(1)
        rb.addLayout(iso_row)
        # El texto lo pone _sync_isotope_ui.
        self.reference_lines_label = QtWidgets.QLabel()
        self.reference_lines_label.setWordWrap(True)
        rb.addWidget(self.reference_lines_label)
        lv.addWidget(ref_box)

        # Selector de modo (discreto / P(BHF)) y controles de simulación.
        self.sim_controls_box = QtWidgets.QGroupBox(tr("controls.simulation_box"))
        sim_lay = QtWidgets.QVBoxLayout(self.sim_controls_box)
        mode_row = QtWidgets.QHBoxLayout()
        mode_row.addWidget(QtWidgets.QLabel(tr("controls.fit_mode_hint").split(":")[0] + ":"))
        self.mode_combo = QtWidgets.QComboBox()
        self.mode_combo.addItems(fit_mode_labels())
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        mode_row.addWidget(self.mode_combo, stretch=1)
        sim_lay.addLayout(mode_row)

        ncomp_row = QtWidgets.QHBoxLayout()
        ncomp_row.addWidget(QtWidgets.QLabel(tr("sim.n_components", default="Componentes:")))
        self.n_components_spin = QtWidgets.QSpinBox()
        self.n_components_spin.setRange(0, MAX_QT_COMPONENTS)
        self.n_components_spin.setValue(1)
        self.n_components_spin.setToolTip(
            tr("sim.n_components_tip", default="Número de componentes/sextetes activos"))
        self.n_components_spin.valueChanged.connect(self._on_n_components_changed)
        ncomp_row.addWidget(self.n_components_spin)
        ncomp_row.addWidget(QtWidgets.QLabel(
            tr("sim.n_components_max", n=MAX_QT_COMPONENTS,
               default=f"(máx. {MAX_QT_COMPONENTS})")))
        ncomp_row.addStretch(1)
        sim_lay.addLayout(ncomp_row)

        action_grid = QtWidgets.QGridLayout()
        action_grid.setContentsMargins(0, 0, 0, 0)
        action_grid.setHorizontalSpacing(6)
        action_grid.setVerticalSpacing(4)
        self.btn_sim_fit = QtWidgets.QPushButton(tr("fit.run"))
        # Candado global (antes «Liberar todos»): clic = fijar todo o volver a
        # como estaba; la flecha, fijar/liberar todos explícito.
        self.fix_group = FixGroup(self._lockable_controls)
        self.btn_sim_free_all = FixLockButton(self.fix_group, with_text=True,
                                              on_changed=self._on_global_lock_used)
        self.btn_sim_free_all.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                                            QtWidgets.QSizePolicy.Policy.Fixed)
        # Botón con flecha: clic = autoajustar desde mínimos (lo de siempre);
        # la flecha ofrece «Autoajustar el residuo» (conserva lo que hay).
        self.btn_sim_auto_min = QtWidgets.QToolButton()
        self.btn_sim_auto_min.setText(tr("fit.auto_from_minima"))
        self.btn_sim_auto_min.setPopupMode(
            QtWidgets.QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.btn_sim_auto_min.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                                            QtWidgets.QSizePolicy.Policy.Fixed)
        _auto_menu = QtWidgets.QMenu(self.btn_sim_auto_min)
        _act_res = _auto_menu.addAction(tr("fit.auto_residual"))
        _act_res.setToolTip(tr("fit.auto_residual_tip"))
        _act_res.triggered.connect(lambda _checked=False: self.on_auto_fit_residual())
        self.btn_sim_auto_min.setMenu(_auto_menu)
        # El de Ollama ya no va aquí: está en Herramientas (esquema de menús 6.2).
        action_grid.addWidget(self.btn_sim_fit, 0, 0)
        action_grid.addWidget(self.btn_sim_free_all, 0, 1)
        action_grid.addWidget(self.btn_sim_auto_min, 1, 0, 1, 2)
        action_grid.setColumnStretch(0, 1)
        action_grid.setColumnStretch(1, 1)
        self.btn_sim_fit.clicked.connect(self.on_fit)
        self.btn_sim_auto_min.clicked.connect(lambda _checked=False: self.on_auto_fit_from_minima())
        self._set_quick_action_buttons_enabled(False)
        sim_lay.addLayout(action_grid)

        # Estrategia de ajuste: local (un único ajuste desde los valores
        # actuales, con paso máximo opcional; por defecto) o exploración
        # (multiarranque). A un clic, no escondida en las opciones avanzadas.
        strat_row = QtWidgets.QHBoxLayout()
        _lbl_strat = QtWidgets.QLabel(tr("fit.strategy", default="Estrategia:"))
        _lbl_strat.setToolTip(tr("fit.strategy_tip"))
        strat_row.addWidget(_lbl_strat)
        self.strategy_combo = CodeComboBox([
            ("explore", tr("fit.strategy_explore", default="Exploración (varios arranques)")),
            ("local", tr("fit.strategy_local", default="Local (desde los valores actuales)")),
        ])
        self.strategy_combo.setToolTip(tr("fit.strategy_tip"))
        strat_row.addWidget(self.strategy_combo, stretch=1)
        # El bocadillo va también en el rótulo: la casilla está desactivada
        # fuera del modo local y ahí es donde se mira primero.
        _lbl_step = QtWidgets.QLabel(tr("fit.max_step", default="Paso máx.:"))
        _lbl_step.setToolTip(tr("fit.max_step_tip"))
        strat_row.addWidget(_lbl_step)
        self.max_step_spin = QtWidgets.QDoubleSpinBox()
        self.max_step_spin.setRange(0.0, 1.0)
        self.max_step_spin.setDecimals(3)
        self.max_step_spin.setSingleStep(0.01)
        self.max_step_spin.setValue(0.0)
        self.max_step_spin.setSpecialValueText(tr("fit.max_step_none", default="sin límite"))
        self.max_step_spin.setToolTip(tr("fit.max_step_tip"))
        strat_row.addWidget(self.max_step_spin)
        # Por defecto, local: lo habitual es refinar lo que ya se ve en
        # pantalla; la exploración se elige cuando el inicio es dudoso.
        self.strategy_combo.setCurrentText("local")
        self.max_step_spin.setEnabled(True)
        self.strategy_combo.codeChanged.connect(self._on_strategy_changed)
        sim_lay.addLayout(strat_row)

        self.calib = CalibrationPanel()
        lv.addWidget(self.calib)

        # Área de componentes con disposición adaptativa, igual que el panel
        # Tk modular: los sextetes se apilan verticalmente cuando hay espacio
        # debajo y solo pasan a pestañas cuando ya no caben. El combo superior
        # conserva la mejora Qt para elegir Discreto / P(BHF) / P(ΔEQ).
        self.dist_panel = DistributionPanel()
        self.components_panels: list[ComponentPanel] = []
        for i in range(1, MAX_QT_COMPONENTS + 1):
            self.components_panels.append(ComponentPanel(idx=i))

        # Contenedor que alberga las dos disposiciones intercambiables.
        self.comp_area = QtWidgets.QWidget()
        comp_area_lay = QtWidgets.QVBoxLayout(self.comp_area)
        comp_area_lay.setContentsMargins(0, 0, 0, 0)
        comp_area_lay.setSpacing(4)

        # Disposición en pestañas (QTabWidget).
        self.comp_tabs = QtWidgets.QTabWidget()
        comp_area_lay.addWidget(self.comp_tabs)

        # Disposición apilada (QVBoxLayout con envolturas tituladas).
        self.comp_stack = QtWidgets.QWidget()
        self._comp_stack_layout = QtWidgets.QVBoxLayout(self.comp_stack)
        self._comp_stack_layout.setContentsMargins(0, 0, 0, 0)
        self._comp_stack_layout.setSpacing(4)
        self._comp_stack_frames: dict[int, QtWidgets.QGroupBox] = {}
        comp_area_lay.addWidget(self.comp_stack)

        # Sin componentes: un rótulo dice qué hacer en lugar de un hueco vacío.
        self.no_components_label = QtWidgets.QLabel(tr("component.none_hint"))
        self.no_components_label.setWordWrap(True)
        self.no_components_label.setStyleSheet("font-style: italic; padding: 12px;")
        self.no_components_label.setAlignment(
            QtCore.Qt.AlignmentFlag.AlignTop | QtCore.Qt.AlignmentFlag.AlignLeft)
        # Ocupa el hueco de los paneles: así los controles de arriba no se separan.
        self.no_components_label.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Expanding)
        self.no_components_label.hide()
        comp_area_lay.addWidget(self.no_components_label)

        self._using_tabs: bool | None = None  # fuerza la primera construcción
        sim_lay.addWidget(self.comp_area)

        self.dist_panel.paramChanged.connect(self._on_model_param_changed)
        # La altura del panel cambia con la forma (VBF, 2D…): ¿sigue cabiendo
        # apilado? (después de que Qt recoloque el panel).
        self.dist_panel.paramChanged.connect(
            lambda *_: QtCore.QTimer.singleShot(0, self._check_layout))
        self.dist_panel.loadFixedRequested.connect(self._on_load_fixed_distribution)
        self.dist_panel.lcurve_link.clicked.connect(self.on_lcurve)
        self.dist_panel.use_sharp.toggled.connect(self._set_dist_use_sharp)
        self.dist_panel.btn_show_map.clicked.connect(self._on_reopen_map_dialog)
        self._init_live_alpha()
        self._rebuild_component_area(use_tabs=False)
        self._sync_component_count(1)
        lv.addWidget(self.sim_controls_box)
        lv.addStretch(1)

        scroll = QtWidgets.QScrollArea(); scroll.setWidget(left); scroll.setWidgetResizable(True)
        self._left_scroll = scroll
        splitter.addWidget(scroll)

        # ── Centro: canvas + toolbar + panel de info ─────────────────────
        center = QtWidgets.QWidget()
        cv = QtWidgets.QVBoxLayout(center); cv.setContentsMargins(0, 0, 0, 0)
        self._center_top_widget = QtWidgets.QWidget(center)
        self._center_top_layout = QtWidgets.QVBoxLayout(self._center_top_widget)
        self._center_top_layout.setContentsMargins(6, 6, 6, 0)
        self._center_top_layout.setSpacing(8)
        self.canvas = SpectrumCanvas(center)
        self.toolbar = NavigationToolbar(self.canvas, center)
        self.info_panel = InfoPanel()
        self.info_panel.label_for = self._param_short_name
        self._center_bottom_widget = QtWidgets.QWidget(center)
        self._center_bottom_layout = QtWidgets.QVBoxLayout(self._center_bottom_widget)
        self._center_bottom_layout.setContentsMargins(6, 0, 6, 6)
        self._center_bottom_layout.setSpacing(8)

        # Área de gráfico: canvas Matplotlib + toolbar, con el editor de mínimos
        # (panel lateral, oculto por defecto) a la derecha en un splitter.
        plot_container = QtWidgets.QWidget(center)
        plot_lay = QtWidgets.QVBoxLayout(plot_container)
        plot_lay.setContentsMargins(0, 0, 0, 0)
        plot_lay.addWidget(self.toolbar)
        # Estado del editor semi-manual de mínimos.
        self._minima_edit_mode = False
        self._minima_entries: list[dict] = []
        self._minima_rows: list[dict] = []
        self._minima_artists: list = []
        self.minima_editor = self._build_minima_editor()
        self.plot_split = QtWidgets.QSplitter(QtCore.Qt.Horizontal, plot_container)
        self.plot_split.addWidget(self.canvas)
        self.plot_split.addWidget(self.minima_editor)
        self.plot_split.setStretchFactor(0, 1)
        self.plot_split.setStretchFactor(1, 0)
        self.minima_editor.hide()
        plot_lay.addWidget(self.plot_split, stretch=1)
        # Clic sobre el canvas para añadir/alternar mínimos en modo edición.
        self.canvas.mpl_connect("button_press_event", self._on_minima_canvas_click)
        self._connect_component_drawing()
        self._connect_fit_mask()

        cv.addWidget(self._center_top_widget)
        cv.addWidget(plot_container, stretch=1)
        cv.addWidget(self._center_bottom_widget)
        splitter.addWidget(center)

        # ── Columna derecha: la completan los presets de layout ─────────────
        self._right_column = QtWidgets.QWidget()
        rv = QtWidgets.QVBoxLayout(self._right_column)
        rv.setContentsMargins(6, 6, 6, 6); rv.setSpacing(8)
        self._right_panels_layout = rv
        rv.addStretch(1)
        splitter.addWidget(self._right_column)

        self._layout_panel_names = {
            "header": tr("layout.panel.header", default="Cabecera"),
            "file_info": tr("layout.panel.file", default="Fichero"),
            "info_display": tr("layout.panel.info", default="Info"),
            "calibration": tr("layout.panel.calibration", default="Calibración"),
            "reference": tr("layout.panel.reference", default="Referencia"),
            "sim_controls": tr("controls.simulation_box"),
        }
        self._layout_panel_widgets = {
            "header": self.header_box,
            "file_info": self.file_box,
            "info_display": self.info_panel,
            "calibration": self.calib,
            "reference": ref_box,
            "sim_controls": self.sim_controls_box,
        }

        splitter.setSizes([430, 1000, 0])
        self._apply_layout_preset(self._layout_preset_with_available_space(self.layout_preset))

        # Conectar señales de cambio para refrescar el plot en vivo
        self.calib.paramChanged.connect(self._on_model_param_changed)
        self.calib.driveFormChanged.connect(self._on_drive_form_changed)
        self.calib.center.valueChanged.connect(self._on_center_value_changed)
        self.calib.absorber_combo.currentIndexChanged.connect(self._sync_absorber_model_from_panel)
        # Al activar "Ajustar Vmax", fijar automáticamente todos los BHF (el
        # ajuste de velocidad exige que el campo hiperfino esté fijo).
        self.calib.fit_velocity.toggled.connect(self._on_fit_velocity_toggled)
        for cp in self.components_panels:
            # Liberar una componente fijada con el candado global, sin memoria
            # propia, vuelve a lo que tenía antes de ese «fijar todo».
            cp.fix_group._fallback = lambda: self.fix_group.memory
            cp.paramChanged.connect(self._on_model_param_changed)
            cp.fixStateChanged.connect(self._on_fix_state_changed)
            cp.colorChanged.connect(self._on_component_color_changed)
            cp.libraryRequested.connect(
                lambda action, _cp=cp, self=self: self._on_component_library(_cp, action))
            cp.removeRequested.connect(
                lambda _cp=cp, self=self: self.on_remove_component(_cp.idx))
            cp.moveRequested.connect(
                lambda step, _cp=cp, self=self: self.on_move_component(_cp.idx, step))
            # Al cambiar el tipo, el panel puede crecer (p.ej. NeelSize tiene
            # más parámetros que Sextete): revisar si sigue cabiendo apilado.
            cp.type_combo.codeChanged.connect(
                lambda _text, self=self: self._check_layout()
            )
