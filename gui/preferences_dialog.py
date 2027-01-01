"""Ventana de Preferencias: la configuración que dura entre sesiones, en un sitio.

Pestañas: *General* (idioma, equipo al abrir, actualizaciones), *Apariencia*
(estilo, tema de color, estilo de gráficos, barra, disposición), *Ajuste*
(límites de parámetros) y *Atajos*. Lo que es de cada análisis (opciones del
ajuste, convenios, máscara, ligaduras) se guarda con la sesión y sigue en su
menú.

La ventana no guarda nada por su cuenta: al aceptar o aplicar llama a los mismos
métodos de la ventana principal que usaban los menús (``_set_language``,
``_set_qt_style``, ``_apply_color_theme``…), así que el estado y su
persistencia tienen una sola fuente. Solo se aplica lo que ha cambiado.
"""
from __future__ import annotations

from PySide6 import QtWidgets

from mossbauer_i18n import available_languages, get_language, tr

PAGES = ("general", "appearance", "fit", "autofit", "shortcuts")

PLOT_STYLES = (("classic", "plot_style.classic"), ("modern", "plot_style.modern"),
               ("publication", "plot_style.publication"), ("dark", "plot_style.dark"))


def _combo(items, current) -> QtWidgets.QComboBox:
    """Desplegable con (dato, texto); selecciona ``current`` si está."""
    cb = QtWidgets.QComboBox()
    for data, text in items:
        cb.addItem(text, data)
    i = cb.findData(current)
    if i >= 0:
        cb.setCurrentIndex(i)
    return cb


class PreferencesDialog(QtWidgets.QDialog):
    """Preferencias de Fitbauer. ``page`` = pestaña inicial (ver ``PAGES``)."""

    def __init__(self, win, page: str = "general"):
        super().__init__(win)
        self.win = win
        self.setObjectName("PreferencesDialog")
        self.setWindowTitle(tr("prefs.title"))
        self.resize(900, 640)
        v = QtWidgets.QVBoxLayout(self)

        intro = QtWidgets.QLabel(tr("prefs.intro"))
        intro.setWordWrap(True)
        intro.setStyleSheet("color: gray;")
        v.addWidget(intro)

        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(self._build_general(), tr("prefs.tab_general"))
        self.tabs.addTab(self._build_appearance(), tr("prefs.tab_appearance"))
        self.tabs.addTab(self._build_fit(), tr("prefs.tab_fit"))
        self.tabs.addTab(self._build_autofit(), tr("prefs.tab_autofit"))
        self.tabs.addTab(self._build_shortcuts(), tr("prefs.tab_shortcuts"))
        v.addWidget(self.tabs, 1)
        self.show_page(page)

        row = QtWidgets.QHBoxLayout()
        self.btn_export = QtWidgets.QPushButton(tr("config.export"))
        self.btn_export.setToolTip(tr("config.export_tip"))
        self.btn_export.clicked.connect(lambda _c=False: self._export_config())
        self.btn_import = QtWidgets.QPushButton(tr("config.import"))
        self.btn_import.setToolTip(tr("config.import_tip"))
        self.btn_import.clicked.connect(lambda _c=False: self._import_config())
        row.addWidget(self.btn_export)
        row.addWidget(self.btn_import)
        row.addStretch(1)
        bb = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
            | QtWidgets.QDialogButtonBox.Apply)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        bb.button(QtWidgets.QDialogButtonBox.Apply).clicked.connect(lambda _c=False: self.apply())
        row.addWidget(bb)
        v.addLayout(row)

    # ── Páginas ──────────────────────────────────────────────────────────
    def show_page(self, page: str) -> None:
        if page in PAGES:
            self.tabs.setCurrentIndex(PAGES.index(page))

    def _build_general(self) -> QtWidgets.QWidget:
        from gui import updates as upd
        w = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(w)
        self.cb_language = _combo(available_languages().items(), get_language())
        form.addRow(tr("prefs.language"), self.cb_language)
        self.ck_ask_instrument = QtWidgets.QCheckBox(tr("openinstr.menu"))
        self.ck_ask_instrument.setToolTip(tr("openinstr.ask_tip"))
        self.ck_ask_instrument.setChecked(bool(getattr(self.win, "ask_instrument_on_open", True)))
        form.addRow(self.ck_ask_instrument)

        box = QtWidgets.QGroupBox(tr("prefs.updates"))
        bv = QtWidgets.QVBoxLayout(box)
        bv.addWidget(QtWidgets.QLabel(tr("updates.channel_label")))
        self.rb_stable = QtWidgets.QRadioButton(tr("updates.channel_stable"))
        self.rb_all = QtWidgets.QRadioButton(tr("updates.channel_all"))
        self._channel0 = upd.update_channel(upd.load_update_settings(upd.CONFIG_DIR),
                                            upd.full_version())
        (self.rb_all if self._channel0 == "all" else self.rb_stable).setChecked(True)
        bv.addWidget(self.rb_stable)
        bv.addWidget(self.rb_all)
        hint = QtWidgets.QLabel(tr("updates.beta_hint"))
        hint.setWordWrap(True)
        bv.addWidget(hint)
        qt_cfg = self.win._qt_update_prefs()
        self.ck_startup = QtWidgets.QCheckBox(tr("updates.check_on_startup"))
        self.ck_startup.setChecked(bool(qt_cfg.get("check_updates_on_startup", False)))
        self.ck_checksum = QtWidgets.QCheckBox(tr("updates.verify_checksum"))
        self.ck_checksum.setChecked(bool(qt_cfg.get("verify_update_checksum", True)))
        bv.addWidget(self.ck_startup)
        bv.addWidget(self.ck_checksum)
        self._updates0 = (self.ck_startup.isChecked(), self.ck_checksum.isChecked())
        form.addRow(box)
        return w

    def _build_appearance(self) -> QtWidgets.QWidget:
        from gui.themes import COLOR_THEMES
        w = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(w)
        app = QtWidgets.QApplication.instance()
        current_style = getattr(self.win, "qt_style", None) or (
            app.style().name() if app is not None else "")
        styles = QtWidgets.QStyleFactory.keys()
        current_style = next((s for s in styles if s.lower() == str(current_style).lower()),
                             current_style)
        self.cb_style = _combo([(s, s) for s in styles], current_style)
        form.addRow(tr("options.theme"), self.cb_style)
        self.cb_color = _combo(
            [(k, tr(f"theme.{k}", default=t.get("label", k))) for k, t in COLOR_THEMES.items()],
            getattr(self.win, "color_theme", "blue"))
        form.addRow(tr("options.color_theme", default="Tema de color"), self.cb_color)
        self.cb_plot = _combo([(k, tr(lbl)) for k, lbl in PLOT_STYLES],
                              getattr(self.win, "plot_style_name", "classic"))
        form.addRow(tr("options.plot_style"), self.cb_plot)
        self.ck_toolbar = QtWidgets.QCheckBox(tr("view.toolbar"))
        self.ck_toolbar.setChecked(bool(getattr(self.win, "show_toolbar", True)))
        form.addRow(self.ck_toolbar)
        btn_layout = QtWidgets.QPushButton(tr("view.configure_layout"))
        btn_layout.clicked.connect(lambda _c=False: self.win.on_configure_layout())
        form.addRow(btn_layout)
        self._appearance0 = self._appearance_values()
        return w

    def _build_fit(self) -> QtWidgets.QWidget:
        from gui.param_limits_dialog import ParamLimitsEditor
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        title = QtWidgets.QLabel(f"<b>{tr('param_limits.title')}</b>")
        lay.addWidget(title)
        self.limits = ParamLimitsEditor(w)
        lay.addWidget(self.limits, 1)
        note = QtWidgets.QLabel(tr("prefs.fit_note"))
        note.setWordWrap(True)
        note.setStyleSheet("color: gray;")
        lay.addWidget(note)
        return w

    def _build_autofit(self) -> QtWidgets.QWidget:
        from gui.autofit_rules_editor import AutofitRulesEditor
        self.autofit = AutofitRulesEditor(self, isotope=getattr(self.win, "isotope", None))
        return self.autofit

    def _build_shortcuts(self) -> QtWidgets.QWidget:
        self.shortcuts = self.win._build_shortcuts_editor(self, standalone=False)
        return self.shortcuts

    # ── Aplicar ──────────────────────────────────────────────────────────
    def _appearance_values(self) -> tuple:
        return (self.cb_style.currentData(), self.cb_color.currentData(),
                self.cb_plot.currentData(), self.ck_toolbar.isChecked())

    def apply(self) -> bool:
        """Aplica lo que ha cambiado. False si algo no se pudo guardar (y se avisó)."""
        from gui import updates as upd
        win = self.win
        # General
        lang = self.cb_language.currentData()
        if lang and lang != get_language():
            win._set_language(lang)
        if self.ck_ask_instrument.isChecked() != bool(getattr(win, "ask_instrument_on_open", True)):
            win._set_ask_instrument_on_open(self.ck_ask_instrument.isChecked())
        channel = "all" if self.rb_all.isChecked() else "stable"
        upd_vals = (self.ck_startup.isChecked(), self.ck_checksum.isChecked())
        try:
            if channel != self._channel0:
                upd.save_update_settings(upd.CONFIG_DIR, {"channel": channel}, parent=None)
                self._channel0 = channel
            if upd_vals != self._updates0:
                win._save_qt_update_prefs(startup=upd_vals[0], checksum=upd_vals[1])
                self._updates0 = upd_vals
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, tr("prefs.updates"), str(exc))
            return False
        # Apariencia
        style, color, plot, toolbar = self._appearance_values()
        s0, c0, p0, t0 = self._appearance0
        if style != s0:
            win._set_qt_style(style)
        if color != c0:
            win._apply_color_theme(color)
        if plot != p0:
            win._set_plot_style(plot)
        if toolbar != t0:
            win.act_show_toolbar.setChecked(toolbar)
        self._appearance0 = (style, color, plot, toolbar)
        # Ajuste
        if self.limits.changed():
            try:
                self.limits.save()
            except Exception as exc:
                QtWidgets.QMessageBox.warning(
                    self, tr("param_limits.save_error_title", default="Error al guardar"),
                    str(exc))
                return False
            win.apply_param_limits()
        # Autoajuste
        if self.autofit.changed():
            try:
                self.autofit.save()
            except ValueError as exc:
                self.tabs.setCurrentIndex(PAGES.index("autofit"))
                QtWidgets.QMessageBox.warning(self, tr("prefs.tab_autofit"), str(exc))
                return False
        # Atajos
        if self.shortcuts.shortcuts_changed() and not self.shortcuts.save_shortcuts():
            self.tabs.setCurrentIndex(PAGES.index("shortcuts"))
            return False
        return True

    def _export_config(self) -> None:
        """Exporta lo guardado; si hay cambios sin aplicar, pregunta antes."""
        from gui.config_transfer import export_config_interactive
        if self._pending() and QtWidgets.QMessageBox.question(
                self, tr("config.export"), tr("config.apply_first")) \
                == QtWidgets.QMessageBox.StandardButton.Yes:
            if not self.apply():
                return
        export_config_interactive(self.win, self)

    def _import_config(self) -> None:
        """Importa un paquete; si se aplicó algo, esta ventana se cierra (sus
        valores ya no son los guardados)."""
        from gui.config_transfer import import_config_interactive
        if import_config_interactive(self.win, self):
            self.reject()

    def _pending(self) -> bool:
        """¿Hay algo cambiado en la ventana y sin aplicar?"""
        channel = "all" if self.rb_all.isChecked() else "stable"
        return any((
            self.cb_language.currentData() not in (None, get_language()),
            self.ck_ask_instrument.isChecked() != bool(
                getattr(self.win, "ask_instrument_on_open", True)),
            channel != self._channel0,
            (self.ck_startup.isChecked(), self.ck_checksum.isChecked()) != self._updates0,
            self._appearance_values() != self._appearance0,
            self.limits.changed(),
            self.autofit.changed(),
            self.shortcuts.shortcuts_changed(),
        ))

    def _ok(self) -> None:
        if self.apply():
            self.accept()
