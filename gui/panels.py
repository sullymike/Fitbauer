"""Paneles principales reutilizables de la GUI Qt."""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from mossbauer_i18n import tr
from dataclasses import astuple

from core.params import (
    COMPONENT_KINDS, COMPONENT_PARAM_LAYOUT, INTENSITY_MODES, QUAD_TREATMENTS, USED_BY,
    component_default_value, new_component_state, relevant_params as _relevant_params,
)
from core.folding import fold_center_window
from core.param_overrides import effective_calibration_specs, effective_component_specs
from gui.fix_lock import FixGroup, FixLockButton
from gui.isotope_ui import calibration_note, in_active_isotope, ref_tr
from gui.controls import CodeComboBox, ParamControl
from core.result_views import discrete_result_view
from gui.state import CalibrationViewState, ComponentViewState


#: Parámetros con menú contextual (clic derecho) y la clave que dice qué
#: ofrece. Sin esta pista el menú es invisible: nadie prueba el clic derecho
#: sobre una casilla numérica si nada lo insinúa.
CONTEXT_HINTS = {
    "quad": "tooltip.more_quad",
    "int1": "tooltip.more_intensity",
    "int2": "tooltip.more_intensity",
    "depth": "tooltip.more_intensity",
    "texture": "tooltip.more_intensity",
}


#: Capítulo de la ayuda al que lleva «Más información» de cada parámetro.
#: El formato es "grupo.posición_en_el_grupo". Los ocho catálogos tienen los
#: mismos capítulos en el mismo orden (lo fija un test), pero el identificador
#: no depende del orden global, solo del de cada grupo.
PARAM_HELP_CHAPTER = {
    # Modelo discreto (fitting.0)
    **{k: "fitting.0" for k in (
        "delta", "quad", "bhf", "gamma1", "gamma2", "gamma3", "depth",
        "int1", "int2", "texture", "beta", "eta", "phi", "bex", "gax")},
    # Relajación magnética (fitting.1)
    **{k: "fitting.1" for k in (
        "relax_fraction", "relax_log_nu", "relax_polarization", "relax_bext")},
    # Ajuste global Néel-Arrhenius (fitting.2)
    **{k: "fitting.2" for k in (
        "neel_temp_k", "neel_log10_keff", "neel_mean_d_nm", "neel_sigma",
        "neel_log10_tau0", "neel_bins")},
}

#: Ídem para los parámetros de calibración.
CALIB_HELP_CHAPTER = {
    # Folding, velocidad y fondo (files.2)
    **{k: "files.2" for k in (
        "vmax", "center", "baseline", "slope", "curv", "curv3", "curv4")},
    "voigt_sigma": "fitting.3",   # Perfil de línea
    "sat_scale": "menus.3",       # Menú Ajuste (opciones de absorbente)
    "src_fwhm": "menus.3",
}


def _nombre_de(params: dict, ctl) -> str:
    """Nombre del parámetro cuyo control es ``ctl`` (para elegir capítulo)."""
    for nombre, c in params.items():
        if c is ctl:
            return nombre
    return ""


def add_help_entry(menu, panel, chapter: str) -> None:
    """Añade «Más información» al menú, si hay capítulo al que llevar.

    El enlace no puede ir DENTRO del globo: Qt lo cierra en cuanto el ratón
    sale del control, así que un ``<a href>`` ahí sería inalcanzable. Por eso
    el globo solo anuncia que hay más y el enlace vive en el menú del clic
    derecho, que sí se puede pulsar.
    """
    if not chapter:
        return
    ventana = panel.window()
    if not hasattr(ventana, "on_help"):
        return
    menu.addSeparator()
    act = menu.addAction(tr("context.more_help", default="Más información…"))
    act.triggered.connect(
        lambda _checked=False, c=chapter: ventana.on_help(chapter=c))


def attach_help_menu(panel, ctl, chapter: str) -> None:
    """Da menú contextual de solo «Más información» a un control sin menú propio.

    Los que ya tienen menú (ΔEQ, intensidades, σ) reciben la entrada al final
    del suyo; el resto la necesitan aquí o no habría forma de llegar a la
    ayuda desde el parámetro.
    """
    if not chapter:
        return

    def _menu(pos, _ctl=ctl, _cap=chapter):
        menu = QtWidgets.QMenu(panel)
        add_help_entry(menu, panel, _cap)
        if menu.isEmpty():
            return
        emisor = panel.sender()
        anclaje = emisor if isinstance(emisor, QtWidgets.QWidget) else _ctl.spin
        menu.exec(anclaje.mapToGlobal(pos))

    for w in (ctl, ctl.label, ctl.spin, ctl.slider):
        w.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        w.customContextMenuRequested.connect(_menu)


def _component_tooltip(name: str, kind: str, convention: str | None) -> str:
    """Globo que depende del tipo y del convenio de intensidades.

    En el doblete, Γ e I rel se refieren a sus dos líneas (no a las 1,6/2,5
    del sextete), e I rel es razón de ALTURAS («por profundidad») o de ÁREAS
    («por área»): con anchuras distintas, I rel = 1 por profundidad NO da
    áreas iguales. En el sextete se añade de qué razón se trata.
    """
    if convention is None:
        from core import physics
        convention = physics.INTENSITY_CONVENTION
    conv = "area" if convention == "area" else "depth"
    # Nombres de menú y de convenio tomados de sus propias claves: el globo
    # dice exactamente lo que se ve en el menú, en cualquier idioma.
    mode = (f"{tr('conventions.intensity_title')}: "
            + tr("conventions.intensity_area_opt" if conv == "area"
                 else "conventions.intensity_depth"))
    path = " › ".join(tr(k) for k in ("menu.fit", "options.advanced_fit", "conventions.menu",
                                      "conventions.intensity_title",
                                      "conventions.intensity_area_opt"))
    if kind == "Doblete":
        if name == "int2":
            return tr(f"tooltip.p_int2_doblete_{conv}", default="", mode=mode, path=path)
        if name in ("gamma1", "gamma2"):
            return tr(f"tooltip.p_{name}_doblete", default="")
        return ""
    if kind == "Sextete" and name in ("int1", "int2"):
        base = tr(f"tooltip.p_{name}", default="")
        nota = tr(f"tooltip.int_ratio_{conv}", default="", mode=mode)
        return f"{base} {nota}".strip() if base else ""
    return ""


def param_tooltip(name: str, prefijo: str = "p", kind: str = "",
                  convention: str | None = None) -> str:
    """Texto del globo de ayuda de un parámetro, con su pista de menú.

    ``prefijo`` es ``p`` para los parámetros de componente y ``c`` para los de
    calibración. Las claves viven en ``locales/<idioma>/strings.json``; si
    faltara alguna, ``tr`` cae al idioma por defecto, así que las traducciones
    tienen que estar completas en los ocho idiomas o el globo saldría en
    español a quien no lo lee.
    """
    texto = tr(f"tooltip.{prefijo}_{name}", default="")
    if prefijo == "p":
        texto = _component_tooltip(name, kind, convention) or texto
    pista = CONTEXT_HINTS.get(name)
    if not pista and prefijo == "p":
        pista = "tooltip.more_limits"
    if pista:
        extra = tr(pista, default="")
        if extra:
            texto = f"{texto}\n\n{extra}" if texto else extra
    mapa = PARAM_HELP_CHAPTER if prefijo == "p" else CALIB_HELP_CHAPTER
    if name in mapa:
        mas = tr("tooltip.more_help", default="")
        if mas:
            texto = f"{texto}\n\n{mas}" if texto else mas
    return texto



class CalibrationPanel(QtWidgets.QGroupBox):
    """Panel de calibración equivalente al de Tk.

    Incluye vmax/center/baseline/slope/σ-Voigt, las casillas de ajuste y el
    selector de modelo de absorbente con ``sat_scale``.
    """

    paramChanged = QtCore.Signal()
    driveFormChanged = QtCore.Signal()   # cambio de forma de onda (recomputar datos)
    profileChanged = QtCore.Signal(str)  # perfil de línea (para el radio del menú)

    def __init__(self, parent=None):
        super().__init__(tr("controls.calibration_box"), parent)
        v = QtWidgets.QVBoxLayout(self)
        v.setSpacing(2)

        _cs = effective_calibration_specs()
        self.vmax = ParamControl(tr("slider.vmax"), *astuple(_cs["vmax"]), with_fixed=False)
        self.fit_velocity = QtWidgets.QCheckBox(tr("checkbox.fit_vmax"))
        # El centro es relativo a N/2 en los límites (Parámetros): hasta cargar
        # un fichero se usa la ventana de 512 canales; luego, la del fichero.
        _c = _cs["center"]
        _c_lo, _c_hi = fold_center_window(512, offsets=(_c.lo, _c.hi))
        self.center = ParamControl(tr("slider.center"),
                                   min(_c_hi, max(_c_lo, 256.0 + _c.default)),
                                   _c_lo, _c_hi, _c.step, _c.decimals, with_fixed=False)
        self.fit_center = QtWidgets.QCheckBox(tr("checkbox.fit_center"))
        self.fit_center.setToolTip(tr("tooltip.fit_center"))
        self.baseline = ParamControl(tr("slider.baseline"), *astuple(_cs["baseline"]))
        self.slope = ParamControl(tr("slider.slope"), *astuple(_cs["slope"]))
        self.voigt_sigma = ParamControl(tr("slider.voigt_sigma"), *astuple(_cs["voigt_sigma"]), with_fixed=True)
        self.voigt_sigma.set_fixed(True)  # σ fija por defecto; con perfil Voigt, desmárcala para refinarla
        if self.voigt_sigma.fixed_cb is not None:
            self.voigt_sigma.fixed_cb.setToolTip(
                tr("tooltip.fit_sigma",
                   default="Con perfil Voigt, desmarca 'Fijo' para refinar σ en el ajuste."))
        self.line_profile = "Lorentziana"
        # Casilla interna (oculta): refleja "refinar σ", derivado de la casilla
        # 'Fijo' de σ + perfil Voigt. Es lo que consumen el motor y la sesión.
        self.fit_sigma = QtWidgets.QCheckBox(tr("checkbox.fit_sigma"), self)
        self.fit_sigma.hide()

        # Menú contextual (clic derecho) del perfil de línea: solo sobre el
        # control de σ-Voigt (etiqueta, slider y spinbox). No aparece sobre el
        # resto de la caja de calibración ni sobre la casilla 'Ajustar σ'.
        for w in (self.voigt_sigma, self.voigt_sigma.label,
                  self.voigt_sigma.slider, self.voigt_sigma.spin):
            w.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
            w.customContextMenuRequested.connect(self._show_sigma_menu)

        # Perfil de línea como desplegable, al lado de los de forma de onda y
        # absorbente: los tres eligen el MODELO y hasta ahora este era el único
        # escondido tras un clic derecho y un submenú. Con σ oculta en modo
        # lorentziano, sin esto no quedaba ninguna pista visible de que exista
        # el perfil Voigt.
        profile_row = QtWidgets.QHBoxLayout()
        profile_row.addWidget(QtWidgets.QLabel(tr("options.line_profile")))
        self.profile_combo = QtWidgets.QComboBox()
        for value, key in (("Lorentziana", "options.profile_lorentzian"),
                           ("Voigt", "options.profile_voigt")):
            self.profile_combo.addItem(tr(key, default=value), value)
        self.profile_combo.setToolTip(tr(
            "tooltip.c_line_profile",
            default="Lorentziana: la forma natural de la línea. Voigt: además "
                    "una anchura gaussiana σ para el ensanchamiento "
                    "instrumental o un desorden pequeño."))
        profile_row.addWidget(self.profile_combo, stretch=1)

        absorber_row = QtWidgets.QHBoxLayout()
        absorber_row.addWidget(QtWidgets.QLabel(tr("absorber.model_label")))
        self.absorber_combo = QtWidgets.QComboBox()
        for value, key in (("thin", "absorber.thin"),
                           ("thickness", "absorber.thickness"),
                           ("transmission", "absorber.transmission")):
            self.absorber_combo.addItem(tr(key, default=value), value)
        absorber_row.addWidget(self.absorber_combo, stretch=1)
        self.sat_scale = ParamControl(tr("slider.sat_scale"), *astuple(_cs["sat_scale"]))
        # Integral de transmisión: anchura FWHM de la línea de la fuente
        # (fija por defecto; desmarcar 'Fijo' para refinarla).
        self.src_fwhm = ParamControl(tr("slider.src_fwhm", default="Γ fuente (mm/s)"),
                                     *astuple(_cs["src_fwhm"]), with_fixed=True)
        self.src_fwhm.set_fixed(True)
        # Curvatura de base (término v²), fija a 0 por defecto.
        self.curv = ParamControl(tr("slider.curv", default="Curvatura base"),
                                 *astuple(_cs["curv"]), with_fixed=True)
        self.curv.set_fixed(True)
        # Fondo cúbico/cuártico (BKG(4)/BKG(5) de NORMOS), fijos a 0.
        self.curv3 = ParamControl(tr("slider.curv3", default="Base v³"),
                                  *astuple(_cs["curv3"]), with_fixed=True)
        self.curv3.set_fixed(True)
        self.curv4 = ParamControl(tr("slider.curv4", default="Base v⁴"),
                                  *astuple(_cs["curv4"]), with_fixed=True)
        self.curv4.set_fixed(True)

        # Forma de onda del drive: triangular (aceleración cte, se dobla + eje
        # lineal) o senoidal (NORMOS FOLD=.FALSE.: sin doblar, v = vmax·sin).
        drive_row = QtWidgets.QHBoxLayout()
        drive_row.addWidget(QtWidgets.QLabel(tr("drive.model_label", default="Forma de onda")))
        self.drive_combo = QtWidgets.QComboBox()
        for value, key in (("triangular", "drive.triangular"), ("sine", "drive.sine")):
            self.drive_combo.addItem(tr(key, default=("Triangular" if value == "triangular" else "Senoidal")), value)
        self.drive_combo.setToolTip(tr(
            "drive.tooltip",
            default="Triangular (aceleración constante): se dobla y el eje es lineal. "
                    "Senoidal: no se dobla; v = vmax·sin(2π(i−c0)/N)."))
        drive_row.addWidget(self.drive_combo, stretch=1)

        # Plegado explícito de las cuentas por canal (FOLD de NORMOS, aparte de
        # la forma de onda): lo decide el usuario, no el formato del fichero.
        fold_row = QtWidgets.QHBoxLayout()
        fold_row.addWidget(QtWidgets.QLabel(tr("fold.label", default="Plegado")))
        self.fold_combo = QtWidgets.QComboBox()
        for value, default in (("fold", "Doblar"),
                               ("single_sweep", "Sin doblar: un solo barrido"),
                               ("two_branches", "Sin doblar: dos ramas")):
            self.fold_combo.addItem(tr(f"fold.{value}", default=default), value)
        self.fold_combo.setToolTip(tr(
            "fold.tooltip",
            default="Doblar: se promedian las dos ramas del barrido. Un solo barrido: "
                    "datos ya doblados por el equipo (v lineal de −Vmax a +Vmax). Dos "
                    "ramas: espectro crudo sin doblar, cada canal en su velocidad."))
        fold_row.addWidget(self.fold_combo, stretch=1)
        self.reverse_velocity = QtWidgets.QCheckBox(
            tr("fold.reverse", default="Invertir sentido"))
        self.reverse_velocity.setToolTip(tr(
            "fold.reverse_tooltip",
            default="Para equipos que barren de +Vmax a −Vmax."))

        for w in (self.vmax, self.fit_velocity, self.center, self.fit_center,
                  self.baseline, self.slope, self.curv, self.curv3,
                  self.curv4):
            v.addWidget(w)
        # Cada desplegable, justo encima de los parámetros que gobierna: así se
        # ve de dónde salen y por qué aparecen o desaparecen.
        v.addLayout(profile_row)
        v.addWidget(self.voigt_sigma)
        v.addLayout(drive_row)
        v.addLayout(fold_row)
        v.addWidget(self.reverse_velocity)
        v.addLayout(absorber_row)
        v.addWidget(self.sat_scale)
        v.addWidget(self.src_fwhm)
        self._refresh_absorber_widgets()
        v.addStretch(1)

        for w in (self.vmax, self.center, self.baseline, self.slope, self.curv,
                  self.curv3, self.curv4,
                  self.voigt_sigma, self.sat_scale, self.src_fwhm):
            w.valueChanged.connect(lambda *_: self.paramChanged.emit())
            w.fixedChanged.connect(lambda *_: self.paramChanged.emit())
        self.profile_combo.currentIndexChanged.connect(
            lambda *_: self._set_line_profile(
                self.profile_combo.currentData() or "Lorentziana"))
        self.absorber_combo.currentIndexChanged.connect(lambda *_: (self._refresh_absorber_widgets(), self.paramChanged.emit()))
        self.drive_combo.currentIndexChanged.connect(lambda *_: self.driveFormChanged.emit())
        # Mismo recálculo que la forma de onda (cambia el tamaño de los datos).
        self.drive_combo.currentIndexChanged.connect(lambda *_: self._refresh_fold_widgets())
        self.fold_combo.currentIndexChanged.connect(lambda *_: self._refresh_fold_widgets())
        self.fold_combo.currentIndexChanged.connect(lambda *_: self.driveFormChanged.emit())
        self.reverse_velocity.toggled.connect(lambda *_: self.driveFormChanged.emit())
        for cb in (self.fit_velocity, self.fit_center):
            cb.toggled.connect(lambda *_: self.paramChanged.emit())
        # La casilla 'Fijo' de σ dirige el refinado (fit_sigma). Estado inicial coherente.
        self.voigt_sigma.fixedChanged.connect(lambda *_: self._refresh_fit_sigma())
        self._set_line_profile(self.line_profile)
        self._apply_tooltips()

    def _apply_tooltips(self) -> None:
        """Globo de ayuda en cada parámetro de calibración."""
        for nombre in ("vmax", "center", "baseline", "slope", "curv", "curv3",
                       "curv4", "voigt_sigma", "sat_scale", "src_fwhm"):
            ctl = getattr(self, nombre, None)
            if ctl is None:
                continue
            texto = param_tooltip(nombre, "c")
            if nombre == "vmax" and calibration_note():
                texto = tr("isotope.vmax_tip") + " " + calibration_note()
            if nombre == "voigt_sigma":
                extra = tr("tooltip.more_profile", default="")
                texto = f"{texto}\n\n{extra}" if texto and extra else (texto or extra)
            if texto:
                ctl.set_help(texto)
            if nombre != "voigt_sigma":
                attach_help_menu(self, ctl, CALIB_HELP_CHAPTER.get(nombre, ""))

    def _show_sigma_menu(self, pos: QtCore.QPoint) -> None:
        """Menú contextual sobre σ: cambiar perfil Lorentziana/Voigt + Ajustar σ."""
        menu = QtWidgets.QMenu(self)
        title = menu.addAction(tr("context.sigma_profile_title"))
        title.setEnabled(False)
        menu.addSeparator()
        for kind in ("Lorentziana", "Voigt"):
            act = menu.addAction(tr(f"options.profile_{'voigt' if kind == 'Voigt' else 'lorentzian'}"))
            act.setCheckable(True)
            act.setChecked(self.line_profile == kind)
            act.triggered.connect(lambda _checked=False, k=kind: self._set_line_profile(k))
        add_help_entry(menu, self, CALIB_HELP_CHAPTER.get("voigt_sigma", ""))
        sender = self.sender()
        anchor = sender if isinstance(sender, QtWidgets.QWidget) else self.voigt_sigma.spin
        menu.exec(anchor.mapToGlobal(pos))

    @property
    def absorber_model(self) -> str:
        return self.absorber_combo.currentData() or "thin"

    def set_absorber_model(self, model: str) -> None:
        idx = self.absorber_combo.findData(model)
        if idx >= 0:
            self.absorber_combo.setCurrentIndex(idx)
        self._refresh_absorber_widgets()

    @property
    def drive_form(self) -> str:
        return self.drive_combo.currentData() or "triangular"

    def set_drive_form(self, form: str) -> None:
        idx = self.drive_combo.findData(form)
        if idx >= 0:
            self.drive_combo.setCurrentIndex(idx)

    @property
    def fold_mode(self) -> str:
        return self.fold_combo.currentData() or "fold"

    def set_fold_mode(self, mode: str, reverse: bool | None = None) -> None:
        idx = self.fold_combo.findData(mode)
        if idx >= 0:
            self.fold_combo.setCurrentIndex(idx)
        if reverse is not None:
            self.reverse_velocity.setChecked(bool(reverse))

    def _refresh_fold_widgets(self) -> None:
        """En seno nunca se dobla: el modo de plegado no aplica. En un solo
        barrido no hay punto de plegado que mover ni ajustar."""
        sine = self.drive_form == "sine"
        self.fold_combo.setEnabled(not sine)
        single = not sine and self.fold_mode == "single_sweep"
        self.center.setEnabled(not single)
        self.fit_center.setEnabled(not single)

    def _refresh_absorber_widgets(self) -> None:
        """Solo se muestran los parámetros del modelo de absorbente activo.

        Antes se agrisaban: la escala de saturación y la Γ de la fuente
        ocupaban dos filas permanentes que en el caso normal (absorbente
        delgado) no se pueden tocar. Es el mismo criterio que en los paneles de
        componente; el combo «Absorbente» está siempre visible, así que
        reaparecen en cuanto se cambia de modelo.
        """
        self.sat_scale.setVisible(self.absorber_model == "thickness")
        self.src_fwhm.setVisible(self.absorber_model == "transmission")

    def to_view_state(self) -> CalibrationViewState:
        """Snapshot del panel sin exponer widgets al resto de la GUI."""
        return CalibrationViewState(
            vmax=self.vmax.value(),
            center=self.center.value(),
            baseline=self.baseline.value(),
            slope=self.slope.value(),
            voigt_sigma=self.voigt_sigma.value(),
            sat_scale=self.sat_scale.value(),
            curv=self.curv.value(),
            curv3=self.curv3.value(),
            curv4=self.curv4.value(),
            src_fwhm=self.src_fwhm.value(),
            line_profile=self.line_profile,
            absorber_model=self.absorber_model,
            drive_form=self.drive_form,
            fold_mode=self.fold_mode,
            reverse_velocity=self.reverse_velocity.isChecked(),
            fit_velocity=self.fit_velocity.isChecked(),
            fit_center=self.fit_center.isChecked(),
            fit_sigma=self.fit_sigma.isChecked(),
            fixed={
                "baseline": self.baseline.is_fixed(),
                "slope": self.slope.is_fixed(),
                "sat_scale": self.sat_scale.is_fixed(),
                "curv": self.curv.is_fixed(),
                "curv3": self.curv3.is_fixed(),
                "curv4": self.curv4.is_fixed(),
                "src_fwhm": self.src_fwhm.is_fixed(),
                "vmax": True,
                "center": True,
                "voigt_sigma": self.voigt_sigma.is_fixed(),
            },
        )

    def _set_line_profile(self, kind: str) -> None:
        self.line_profile = kind
        # El perfil se puede cambiar desde tres sitios (este desplegable, el
        # clic derecho sobre σ y el menú Ajuste): el combo refleja el estado
        # venga de donde venga, con las señales bloqueadas para no reentrar.
        combo = getattr(self, "profile_combo", None)
        if combo is not None:
            idx = combo.findData(kind)
            if idx >= 0 and combo.currentIndex() != idx:
                combo.blockSignals(True)
                combo.setCurrentIndex(idx)
                combo.blockSignals(False)
        is_voigt = kind == "Voigt"
        # Fuera de Voigt el control se OCULTA: no se puede tocar y ocupa dos
        # filas. El perfil se cambia desde Ajuste ▸ Opciones avanzadas ▸ Perfil
        # de línea, y con Voigt activo vuelve a estar aquí con su menú
        # contextual de clic derecho.
        self.voigt_sigma.setVisible(is_voigt)
        self.voigt_sigma.slider.setEnabled(is_voigt)
        self.voigt_sigma.spin.setEnabled(is_voigt)
        if self.voigt_sigma.fixed_cb is not None:
            self.voigt_sigma.fixed_cb.setEnabled(is_voigt)
            if not is_voigt:
                self.voigt_sigma.set_fixed(True)  # fuera de Voigt σ no se refina
        self._refresh_fit_sigma()
        self.profileChanged.emit(kind)
        self.paramChanged.emit()

    def _refresh_fit_sigma(self) -> None:
        """Sincroniza la casilla interna fit_sigma: refinar σ = perfil Voigt y σ NO fija."""
        refine = self.line_profile == "Voigt" and not self.voigt_sigma.is_fixed()
        if self.fit_sigma.isChecked() != refine:
            self.fit_sigma.setChecked(refine)


#: Parámetros secundarios: con el panel plegado («Más ▸») solo se ven si
#: están LIBRES; fijos, se esconden. Así nada de lo que se ajusta queda
#: oculto y el panel básico se reduce a δ, ΔEQ, BHF, Γ y profundidad (más
#: los parámetros que definen cada tipo de relajación).
SECONDARY_PARAMS = frozenset({
    "gamma2", "gamma3", "int1", "int2", "texture", "beta", "eta", "phi",
    "bex", "gax", "relax_polarization", "relax_bext",
    "neel_sigma", "neel_log10_tau0", "neel_bins",
})


class ComponentPanel(QtWidgets.QWidget):
    """10 parámetros + selector de tipo (Sextete/Doblete/Singlete) + 'activo'.

    Los parámetros que no aplican al tipo seleccionado se desactivan en gris.
    """

    paramChanged = QtCore.Signal()
    #: Solo cambió qué está fijo (candado): no hace falta recalcular la curva.
    fixStateChanged = QtCore.Signal()
    #: Cambió el color elegido a mano (solo el dibujo).
    colorChanged = QtCore.Signal()
    #: Botón de biblioteca de compuestos: ``"save"`` o ``"load"``.
    libraryRequested = QtCore.Signal(str)
    #: Botón «×»: borrar esta componente (la ventana renumera las siguientes).
    removeRequested = QtCore.Signal()
    #: Flechas ↑ ↓: mover esta componente un puesto (−1 sube, +1 baja).
    moveRequested = QtCore.Signal(int)

    # Qué parámetros usa cada tipo (los demás se agrisan).
    # 'int3' es la intensidad de referencia (=1, oculta y siempre fija, igual
    # que en Tk): no se incluye aquí para que nunca se libere ni se ajuste.
    # Conjuntos por tipo: fuente única en core.params (compartida con core.session).
    _USED_BY = USED_BY

    def __init__(self, idx: int, parent=None):
        super().__init__(parent)
        self.idx = idx
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(6, 6, 6, 6)
        v.setSpacing(2)

        # Cabecera: tipo + activo
        row = QtWidgets.QHBoxLayout()
        self.enabled = QtWidgets.QCheckBox(tr("component.enable", idx=idx))
        self.enabled.setChecked(idx == 1)
        self.type_combo = CodeComboBox(
            [(k, tr(f"kind.{k}", default=k)) for k in COMPONENT_KINDS])
        row.addWidget(self.enabled)
        self.remove_btn = QtWidgets.QToolButton()
        self.remove_btn.setText("×")
        self.remove_btn.setAutoRaise(True)
        _f = self.remove_btn.font()
        _f.setBold(True)
        _f.setPointSizeF(_f.pointSizeF() * 1.3)
        self.remove_btn.setFont(_f)
        self.remove_btn.setToolTip(tr("component.remove_tip"))
        self.remove_btn.clicked.connect(lambda _c=False: self.removeRequested.emit())
        row.addWidget(self.remove_btn)
        # Mover un puesto (la ventana renumera todo lo que va por número).
        self.up_btn = QtWidgets.QToolButton()
        self.up_btn.setArrowType(QtCore.Qt.ArrowType.UpArrow)
        self.up_btn.setAutoRaise(True)
        self.up_btn.setToolTip(tr("component.move_up_tip"))
        self.up_btn.clicked.connect(lambda _c=False: self.moveRequested.emit(-1))
        self.down_btn = QtWidgets.QToolButton()
        self.down_btn.setArrowType(QtCore.Qt.ArrowType.DownArrow)
        self.down_btn.setAutoRaise(True)
        self.down_btn.setToolTip(tr("component.move_down_tip"))
        self.down_btn.clicked.connect(lambda _c=False: self.moveRequested.emit(1))
        row.addWidget(self.up_btn)
        row.addWidget(self.down_btn)
        # Color de la componente en el gráfico: la muestra enseña el que se
        # usa (el de la paleta o el elegido); clic → elegir o volver al automático.
        self.color: str | None = None
        self._auto_color = "#888888"
        self.color_btn = QtWidgets.QToolButton()
        self.color_btn.setFixedSize(16, 16)
        self.color_btn.setToolTip(tr("component.color_tip"))
        self.color_btn.clicked.connect(self._show_color_menu)
        row.addWidget(self.color_btn)
        self._paint_color_btn()
        # Biblioteca de compuestos propia: guardar esta componente o cargar
        # una entrada (gui/compound_library_ui.py).
        self.library_btn = QtWidgets.QToolButton()
        self.library_btn.setAutoRaise(True)
        self.library_btn.setIcon(self.style().standardIcon(
            QtWidgets.QStyle.SP_FileDialogDetailedView))
        self.library_btn.setToolTip(tr("compound.button_tip"))
        self.library_btn.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        lib_menu = QtWidgets.QMenu(self.library_btn)
        lib_menu.addAction(tr("compound.save_action"),
                           lambda: self.libraryRequested.emit("save"))
        lib_menu.addAction(tr("compound.save_sites"),
                           lambda: self.libraryRequested.emit("save_sites"))
        lib_menu.addAction(tr("compound.load_action"),
                           lambda: self.libraryRequested.emit("load"))
        self.library_btn.setMenu(lib_menu)
        row.addWidget(self.library_btn)
        # Plegar/desplegar los parámetros secundarios fijos.
        self.show_more = False
        self.more_btn = QtWidgets.QToolButton()
        self.more_btn.setAutoRaise(True)
        self.more_btn.setToolTip(tr("component.more_tip"))
        self.more_btn.clicked.connect(self._toggle_more)
        row.addWidget(self.more_btn)
        row.addStretch(1)
        # Área relativa de la componente (con su error tras un ajuste).
        self.area_label = QtWidgets.QLabel()
        self.area_label.setToolTip(tr("component.area_share_tip"))
        self.area_label.hide()
        row.addWidget(self.area_label)
        # Candado: fija o libera de una vez los parámetros de la componente
        # (gui/fix_lock.py); se crea abajo, cuando ya existen los controles.
        self._lock_slot = row.count()
        row.addWidget(QtWidgets.QLabel(tr("component.shape_label")))
        row.addWidget(self.type_combo)
        v.addLayout(row)

        # Orden y rangos de los controles: fuente única en core.params
        # (δ · ΔEQ · BHF · Γ1-Γ3 | profundidad · intensidades · textura · β).
        _cspecs = effective_component_specs()
        def _spec_rows(names):
            rows = []
            for name in names:
                s = _cspecs[name]
                rows.append((name, tr(f"slider.s_{name}"),
                             component_default_value(name, idx),
                             s.lo, s.hi, s.step, s.decimals))
            return rows

        # Se crean TODOS los controles una sola vez; su colocación en el grid se
        # decide dinámicamente en _relayout_params según el tipo seleccionado, de
        # modo que aparezcan/desaparezcan sin dejar huecos.
        all_specs = (_spec_rows(COMPONENT_PARAM_LAYOUT["left"])
                     + _spec_rows(COMPONENT_PARAM_LAYOUT["right"])
                     + _spec_rows(COMPONENT_PARAM_LAYOUT["hidden"]))
        self.params: dict[str, ParamControl] = {}
        self.params_grid = QtWidgets.QGridLayout()
        self.params_grid.setContentsMargins(0, 0, 0, 0)
        self.params_grid.setHorizontalSpacing(10)
        self.params_grid.setVerticalSpacing(2)
        self.params_grid.setColumnStretch(0, 1)
        self.params_grid.setColumnStretch(1, 1)
        for name, label, val, lo, hi, step, dec in all_specs:
            ctl = ParamControl(label, val, lo, hi, step, dec)
            # Con el panel como padre desde el principio: los que el tipo actual
            # no coloca en el grid quedaban como ventanas huérfanas (16 por
            # componente) que no se destruían con la ventana.
            ctl.setParent(self)
            ctl.hide()
            self.params[name] = ctl
            ctl.valueChanged.connect(lambda *_: self.paramChanged.emit())
            ctl.fixedChanged.connect(lambda *_: self.paramChanged.emit())
            ctl.enable_fit_limits()
            ctl.limitsChanged.connect(lambda *_: self.paramChanged.emit())
            if name in SECONDARY_PARAMS:
                # Liberado desde fuera (sesión, preset…) estando escondido:
                # tiene que aparecer, porque se va a ajustar.
                # Fijado a la vista: no se esconde, el botón ofrece ocultarlo.
                ctl.fixedChanged.connect(
                    lambda fixed, c=ctl: (self._relayout_params()
                                          if not fixed and c.isHidden()
                                          else self._update_more_btn()))
        # El campo del imán es un dato del experimento, no algo que ajustar.
        self.params["relax_bext"].set_fixed(True)
        v.addLayout(self.params_grid)
        self.enabled.toggled.connect(lambda *_: self.paramChanged.emit())
        self.type_combo.codeChanged.connect(self._on_type_changed)
        # No se comprime: si los componentes apilados no caben, el QScrollArea
        # del panel izquierdo proporciona desplazamiento.
        self.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)

        # Estado para los menús contextuales (clic derecho). Ya no hay
        # desplegables: el modo de intensidades y el tratamiento del cuadrupolo
        # se eligen únicamente con el menú contextual, aligerando el panel.
        self.intensity_mode = "free"       # "free" / "texture"
        self.quad_treatment = "1st_order"  # 1st_order / kundig_fixed / kundig_powder

        # Un solo menú contextual por parámetro (clic derecho): el modo de
        # intensidades (intensidades y profundidad), el tratamiento del
        # cuadrupolo (ΔEQ), «Cotas de ajuste…» y «Más información».
        self.params["texture"].valueChanged.connect(lambda *_: self._update_texture_intensities())
        for name, ctl in self.params.items():
            for w in (ctl, ctl.spin, ctl.label, ctl.slider):
                w.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
                w.customContextMenuRequested.connect(
                    lambda pos, n=name: self._show_param_menu(n, pos))

        # Fijos típicos para α-Fe (intensidades + gammas relativas + quad).
        for k in ("int1", "int2", "int3", "gamma2", "gamma3", "quad", "texture"):
            self.params[k].set_fixed(True)
        self.fix_group = FixGroup(self.lockable_params)
        self.lock_btn = FixLockButton(self.fix_group, parent=self,
                                      on_changed=self._on_lock_used)
        row.insertWidget(self._lock_slot, self.lock_btn)
        for ctl in self.params.values():
            ctl.fixedChanged.connect(lambda *_: self._on_fixed_changed())
        v.addStretch(1)
        self._apply_tooltips()
        self._on_type_changed(self.type_combo.currentText())
        for name in ("gamma1", "gamma2", "gamma3"):
            self.params[name].valueChanged.connect(lambda *_: self.refresh_width_tips())
        self.refresh_width_tips()

    def refresh_width_tips(self) -> None:
        """Γ2 y Γ3 son cocientes respecto a Γ1, no anchuras: el globo da la
        anchura en mm/s que resulta, para que no se lean como tales."""
        g1 = self.params["gamma1"].value()
        for name in ("gamma2", "gamma3"):
            ratio = self.params[name].value()
            self.params[name].set_extra_tip(tr(
                "tooltip.width_ratio_abs", ratio=f"{ratio:.4g}", g1=f"{g1:.4g}",
                width=f"{g1 * ratio:.4g}",
                default="Es un cociente, sin unidades: {ratio} × Γ₁ ({g1} mm/s) = {width} mm/s."))

    def _apply_tooltips(self) -> None:
        """Globo de ayuda en cada parámetro del componente.

        Se vuelve a aplicar en cada relayout porque las etiquetas de Γ y de
        int2 cambian con el tipo (sextete/doblete/singlete) y el globo debe
        decir lo mismo que la etiqueta que hay al lado.
        """
        for nombre, ctl in self.params.items():
            texto = param_tooltip(nombre, "p", kind=getattr(self, "kind", ""))
            if nombre == "delta":
                texto = in_active_isotope(texto)
            if texto:
                ctl.set_help(texto)

    def _show_param_menu(self, name: str, pos: QtCore.QPoint) -> None:
        ctl = self.params[name]
        menu = QtWidgets.QMenu(self)
        if name in ("int1", "int2", "texture", "depth"):
            self._add_intensity_items(menu)
        elif name == "quad":
            self._add_quad_items(menu)
        if ctl.limits_enabled and ctl in self.lockable_params():
            if not menu.isEmpty():
                menu.addSeparator()
            act = menu.addAction(tr("limits.menu"))
            act.triggered.connect(lambda _c=False, n=name: self.edit_limits(n))
        add_help_entry(menu, self, PARAM_HELP_CHAPTER.get(name, ""))
        if menu.isEmpty():
            return
        sender = self.sender()
        anchor = sender if isinstance(sender, QtWidgets.QWidget) else ctl.spin
        menu.exec(anchor.mapToGlobal(pos))

    def edit_limits(self, name: str) -> None:
        """Ventanita de cotas de ajuste de un parámetro."""
        from gui.fit_limits_dialog import ParamLimitsDialog
        ctl = self.params[name]
        title = tr("limits.param_name", idx=self.idx,
                   param=ctl.label.text().rstrip(" ↔"))
        dlg = ParamLimitsDialog(self, ctl, title, name)
        self._limits_dialog = dlg
        dlg.exec()

    def _add_intensity_items(self, menu: QtWidgets.QMenu) -> None:
        title = menu.addAction(tr("context.intensity_mode_title"))
        title.setEnabled(False)
        for val, key in zip(INTENSITY_MODES,
                            ("context.intensity_mode_free",
                             "context.intensity_mode_texture")):
            act = menu.addAction(tr(key))
            act.setCheckable(True)
            act.setChecked(self.intensity_mode == val)
            act.triggered.connect(lambda _c=False, v=val: self._set_intensity_mode(v))

    def _set_intensity_mode(self, mode: str) -> None:
        if mode not in INTENSITY_MODES:
            return
        self.intensity_mode = mode
        # En modo textura, fija int1=3 / int2 (configurable via t implícito) /
        # int3=1 manteniéndolos como referencia 3:4t/(2-t):1 (t≈2/3 por defecto).
        if mode == "texture":
            self._update_texture_intensities()
            for k in ("int1", "int2", "int3"):
                self.params[k].set_fixed(True)
        self._on_type_changed(self.kind)
        self.paramChanged.emit()

    def _update_texture_intensities(self) -> None:
        if self.intensity_mode != "texture":
            return
        t = float(self.params["texture"].value())
        denom = max(2.0 - t, 1e-9)
        self.params["int1"].set_value(3.0)
        self.params["int2"].set_value(4.0 * t / denom)
        self.params["int3"].set_value(1.0)

    def _add_quad_items(self, menu: QtWidgets.QMenu) -> None:
        title = menu.addAction(tr("context.quad_treatment_title"))
        title.setEnabled(False)
        for val, key in zip(QUAD_TREATMENTS,
                            ("context.quad_treatment_1st_order",
                             "context.quad_treatment_kundig_fixed",
                             "context.quad_treatment_kundig_powder",
                             "context.quad_treatment_hamiltonian",
                             "context.quad_treatment_hamiltonian_sc")):
            act = menu.addAction(tr(key))
            act.setCheckable(True)
            act.setChecked(self.quad_treatment == val)
            act.triggered.connect(lambda _c=False, v=val: self._set_quad_treatment(v))

    def _set_quad_treatment(self, treatment: str) -> None:
        if treatment not in QUAD_TREATMENTS:
            return
        self.quad_treatment = treatment
        self._on_type_changed(self.kind)
        self.paramChanged.emit()

    @property
    def kind(self) -> str:
        return self.type_combo.currentText()

    def lockable_params(self) -> list["ParamControl"]:
        """Lo que fija/libera el candado: lo ajustable ahora (int3 y el campo
        del imán nunca lo son), en el orden del panel."""
        used = self.relevant_params() - {"int3", "relax_bext"}
        return [ctl for name, ctl in self.params.items() if name in used]

    def set_delta_reference(self, offset: float, state: str, tip: str) -> None:
        """Referencia con la que se ve δ: ``state`` = "alpha" (δ − δ(α-Fe) de
        la calibración), "source" (tal cual) o "missing" (se pidió α-Fe pero
        la calibración no trae su δ: se ve respecto a la fuente, en aviso).
        Solo cambia lo mostrado: el valor, el rango y las cotas siguen
        respecto a la fuente, que es lo que se ajusta."""
        ctl = self.params.get("delta")
        if ctl is None:
            return
        ctl.set_display_offset(offset if state == "alpha" else 0.0)
        ctl.source_label = tr("delta_ref.short_source")
        ctl.set_label(ref_tr("delta_ref.short_alpha") if state == "alpha"
                      else tr("delta_ref.short_source"))
        ctl.set_label_warning(state == "missing")
        ctl.reference_note = ref_tr("delta_ref.long_alpha" if state == "alpha"
                                else "delta_ref.long_source")
        ctl.set_extra_tip(tip)

    # ── Color en el gráfico ───────────────────────────────────────────────
    def _paint_color_btn(self) -> None:
        col = self.color or self._auto_color
        border = "#111827" if self.color else "#9ca3af"
        self.color_btn.setStyleSheet(
            f"QToolButton {{ background: {col}; border: 1px solid {border};"
            f" border-radius: 3px; }}")

    def set_auto_color(self, color: str) -> None:
        """Color que le da la paleta del estilo (se ve si no se eligió otro)."""
        if color and color != self._auto_color:
            self._auto_color = color
            self._paint_color_btn()

    def set_color(self, color: str | None, *, emit: bool = True) -> None:
        """Color elegido a mano (``None`` = el de la paleta)."""
        color = QtGui.QColor(color).name() if color and QtGui.QColor(color).isValid() else None
        if color == self.color:
            return
        self.color = color
        if color:
            self._last_color = color
        self._paint_color_btn()
        if emit:
            self.colorChanged.emit()

    def _show_color_menu(self) -> None:
        menu = QtWidgets.QMenu(self)
        pick = menu.addAction(tr("component.color_pick", default="Elegir color…"))
        pick.triggered.connect(lambda _c=False: self._pick_color())
        auto = menu.addAction(tr("component.color_auto", default="Automático (paleta)"))
        auto.setCheckable(True)
        auto.setChecked(self.color is None)
        auto.triggered.connect(self._on_auto_color_triggered)
        menu.exec(self.color_btn.mapToGlobal(self.color_btn.rect().bottomLeft()))

    def _on_auto_color_triggered(self, checked: bool = False) -> None:
        """Marcar «Automático» = paleta. Desmarcarlo = color propio: antes
        también ponía la paleta, y la casilla volvía marcada sin cambiar nada."""
        if checked:
            self.set_color(None)
        else:
            self._pick_color()

    def _pick_color(self) -> None:
        col = QtWidgets.QColorDialog.getColor(
            QtGui.QColor(self.color or getattr(self, "_last_color", None) or self._auto_color),
            self,
            tr("component.color_title", idx=self.idx, default="Color de la componente {idx}"))
        if col.isValid():
            self.set_color(col.name())

    def set_area_share(self, pct: float | None, err: float | None = None) -> None:
        """Área relativa (%) en la cabecera; ``None`` la oculta."""
        if pct is None:
            self.area_label.hide()
            return
        err_txt = f" ± {err:.2g}" if err is not None and err > 0 else ""
        self.area_label.setText(tr("component.area_share", pct=f"{pct:.1f}", err=err_txt))
        self.area_label.show()

    def set_depth_as_area(self, area_per_depth: float | None) -> None:
        """Muestra la profundidad como área absoluta (mm/s) si se da el área por
        unidad de profundidad; con ``None``, como profundidad. Solo cambia lo
        que se ve: fijo, cotas y ligaduras siguen sobre la profundidad."""
        ctl = self.params.get("depth")
        if ctl is None:
            return
        on = area_per_depth is not None and area_per_depth > 0
        ctl.set_display_scale(area_per_depth if on else 1.0)
        ctl.source_label = tr("slider.s_depth")
        ctl.set_label(tr("depth_area.short") if on else tr("slider.s_depth"))
        ctl.reference_note = (tr("depth_area.reference", factor=f"{area_per_depth:.5g}")
                              if on else None)
        ctl.set_extra_tip(ctl.reference_note or "")

    def after_bulk_fix(self) -> None:
        """Tras fijar/liberar en bloque con las señales de cada parámetro
        calladas: lo que esas señales habrían actualizado en el panel. Un
        secundario liberado estando escondido tiene que aparecer (se va a
        ajustar); si no, solo cambia lo que ofrece «Más/Menos»."""
        used = self.relevant_params()
        if any(n in used and self.params[n].isHidden() and not self.params[n].is_fixed()
               for n in SECONDARY_PARAMS):
            self._relayout_params()
        else:
            self._update_more_btn()
        self.lock_btn.refresh()

    def _on_lock_used(self) -> None:
        self.after_bulk_fix()
        self.fixStateChanged.emit()

    def _on_fixed_changed(self) -> None:
        group = getattr(self, "fix_group", None)
        if group is None:
            return
        self.lock_btn.refresh()

    def relevant_params(self) -> set[str]:
        """Parámetros realmente usados por el tipo y modo actuales (core.params)."""
        return _relevant_params(self.kind, self.intensity_mode, self.quad_treatment)

    def set_show_more(self, show: bool) -> None:
        self.show_more = bool(show)
        self._relayout_params()

    def _toggle_more(self) -> None:
        # Si hay secundarios fijos a la vista (desplegado, o recién fijados
        # estando plegado), el botón los oculta; si no, enseña los ocultos.
        self.set_show_more(not self._visible_fixed_secondary())

    def _visible_fixed_secondary(self) -> list[str]:
        """Secundarios aplicables, fijos y a la vista: lo que se puede ocultar."""
        return [n for n in self.relevant_params() & SECONDARY_PARAMS
                if self.params[n].is_fixed() and not self.params[n].isHidden()]

    def _update_more_btn(self) -> None:
        """Texto y estado del botón según lo que se ve AHORA, sin recolocar.

        Al fijar un parámetro no se esconde en el acto (molestaría mientras
        se fijan varios): el botón pasa a ofrecer «Menos (n)» para ocultar
        los fijos. Está siempre; sin nada que plegar ni desplegar queda
        desactivado y el tooltip dice por qué."""
        if not hasattr(self, "intensity_mode"):
            return          # aún construyéndose; _relayout_params lo pondrá
        sec = self.relevant_params() & SECONDARY_PARAMS
        ocultos = [n for n in sec if self.params[n].isHidden()]
        a_ocultar = self._visible_fixed_secondary()
        self.more_btn.setVisible(True)
        if a_ocultar:
            self.more_btn.setEnabled(True)
            self.more_btn.setText(tr("component.less_n", n=len(a_ocultar)))
            self.more_btn.setToolTip(tr("component.less_tip"))
        elif ocultos:
            self.more_btn.setEnabled(True)
            self.more_btn.setText(tr("component.more", n=len(ocultos)))
            self.more_btn.setToolTip(tr("component.more_tip"))
        else:
            self.more_btn.setEnabled(False)
            self.more_btn.setText(tr("component.more", n=0))
            self.more_btn.setToolTip(tr("component.more_none_tip"))

    def _hidden_secondary(self) -> list[str]:
        """Secundarios aplicables que el panel plegado esconde (fijos)."""
        if self.show_more:
            return []
        return [n for n in self.relevant_params() & SECONDARY_PARAMS
                if self.params[n].is_fixed()]

    def set_compact(self, compact: bool) -> None:
        """Propaga el modo compacto a todos los controles del componente."""
        for ctl in self.params.values():
            ctl.set_compact(compact)
        self.updateGeometry()

    #: Valores y fijos con los que ``reset_to_defaults`` dejó la componente.
    _fresh_snapshot: tuple[dict, dict] | None = None
    #: Tipo, valores y fijos con que el usuario la ocultó al bajar el número
    #: de componentes (``park``); ``None`` si no está aparcada.
    _parked_snapshot: tuple | None = None

    def park(self) -> None:
        """El usuario baja el número de componentes y esta queda oculta: se
        apunta cómo estaba para devolvérsela tal cual si lo vuelve a subir."""
        self._parked_snapshot = (self.kind, self._snapshot())

    def unpark(self) -> None:
        """Deja de estar aparcada: lo que hay en el panel ya no es suyo
        (sesión cargada, componentes renumeradas al borrar)."""
        self._parked_snapshot = None

    @property
    def is_parked(self) -> bool:
        """Oculta por el usuario y sin cambios desde entonces: al volver a
        subir el número recupera sus valores en vez de los de por defecto."""
        return (self._parked_snapshot is not None
                and self._parked_snapshot == (self.kind, self._snapshot()))

    def _snapshot(self) -> tuple[dict, dict]:
        return ({k: c.value() for k, c in self.params.items()},
                {k: c.is_fixed() for k, c in self.params.items()})

    @property
    def is_fresh(self) -> bool:
        """Recién añadida y sin tocar: sigue exactamente como la dejó
        ``reset_to_defaults``. Se compara con lo que hay (no con señales),
        porque el dibujo, la biblioteca o una sesión escriben los valores sin
        emitirlas; en cuanto algo cambia un valor o un «fijo», deja de serlo."""
        return self._fresh_snapshot is not None and self._snapshot() == self._fresh_snapshot

    def reset_to_defaults(self) -> None:
        """Deja la componente como nueva para su tipo (``new_component_state``):
        valores y fijos por defecto, sin cotas propias, intensidades libres y
        ΔEQ de primer orden. Es lo que recibe una componente que el usuario
        añade, en vez de lo que quedara en el panel oculto."""
        values, fixed = new_component_state(self.kind, self.idx)
        try:
            self.intensity_mode = "free"
            self.quad_treatment = "1st_order"
            for name, ctl in self.params.items():
                ctl.set_fit_limits(None, None)
                ctl.set_bound_hit(None)
                ctl.set_value(values.get(name, component_default_value(name, self.idx)),
                              widen=True)
                ctl.set_fixed(name in fixed)
            self._last_initialized_kind = self.kind
            self._relayout_params()
            self.refresh_width_tips()
            if hasattr(self, "lock_btn"):
                self.lock_btn.refresh()
        finally:
            self._fresh_snapshot = self._snapshot()
        self.paramChanged.emit()

    def _on_type_changed(self, kind: str) -> None:
        if self.is_fresh:
            # Recién añadida y sin tocar: los valores por defecto del tipo nuevo.
            self.reset_to_defaults()
            return
        prev = getattr(self, "_last_initialized_kind", None)
        if kind != prev:
            self._last_initialized_kind = kind
            if kind == "Doblete":
                self.params["int1"].set_value(1.0)
                self.params["int1"].set_fixed(True)
                self.params["int2"].set_value(1.0)
                self.params["int2"].set_fixed(True)
                # ΔEQ es lo que define un doblete: el sextete por defecto lo
                # deja fijado en 0 y, al cambiar de tipo, se quedaba bloqueado.
                self.params["quad"].set_fixed(False)
            elif kind == "Singlete":
                self.params["int1"].set_value(1.0)
                self.params["int1"].set_fixed(True)
            elif prev == "Doblete":
                self.params["int2"].set_value(2.0)
        self._relayout_params()
        if hasattr(self, "lock_btn"):
            self.lock_btn.refresh()
        self.paramChanged.emit()

    def _relayout_params(self) -> None:
        """Recoloca el grid mostrando solo los parámetros ajustables ahora.

        Visibilidad = ``relevant_params(tipo, modo de intensidad, tratamiento
        del cuadrupolo)``: un doblete no muestra BHF/Γ3, un Néel no muestra
        textura/β, y un sextete de primer orden no muestra η/φ/Bex/Gax, que
        solo existen con el Hamiltoniano.

        Antes la visibilidad era por TIPO (``USED_BY[kind]``) y lo no aplicable
        se agrisaba: un sextete enseñaba 15 controles de los que solo 9 se
        podían tocar, y los 6 agrisados costaban 3 filas (397 px frente a 262).
        Con dos o tres componentes abiertos eso impedía verlos a la vez.
        Ocultarlos es la misma regla que ya se aplicaba al tipo, llevada hasta
        el final; los parámetros reaparecen al cambiar el tratamiento o el modo
        de intensidad, que son combos siempre visibles.
        """
        used = self.relevant_params()
        ocultos = self._hidden_secondary()
        shown = set(used) - set(ocultos)
        # Saca todo del grid (los widgets siguen vivos como hijos del panel).
        for ctl in self.params.values():
            self.params_grid.removeWidget(ctl)

        # Filtra los visibles para cada columna respetando el orden canónico.
        col0 = [n for n in COMPONENT_PARAM_LAYOUT["left"]  if n in shown]
        col1 = [n for n in COMPONENT_PARAM_LAYOUT["right"] if n in shown]

        # Reequilibra solo si una columna dobla holgadamente a la otra, y
        # entonces mueve el ÚLTIMO de la larga al final de la corta.
        #
        # Antes movía el PRIMERO (`pop(0)`) pese a que el comentario decía lo
        # contrario, y con un sexteto de primer orden —6 a la izquierda contra
        # 3 a la derecha— eso mandaba el DESPLAZAMIENTO ISOMÉRICO al final de
        # la columna derecha. δ es el primer parámetro que se mira y tiene que
        # encabezar el panel, como en el doblete y el singlete.
        #
        # El margen es 3 y no 2 para que ese mismo caso ni se reequilibre: la
        # fila de más que cuesta vale menos que romper el orden de lectura y
        # separar las Γ entre columnas.
        while len(col1) > len(col0) + 3:
            col0.append(col1.pop())
        while len(col0) > len(col1) + 3:
            col1.append(col0.pop())

        for col, names in enumerate((col0, col1)):
            for row, name in enumerate(names):
                ctl = self.params[name]
                self.params_grid.addWidget(ctl, row, col)
                ctl.setVisible(True)
                # Todo lo que se muestra es ajustable: lo que no, ya no está.
                ctl.setEnabled(True)

        # Oculta los no visibles ni ocultos.
        visible = set(col0) | set(col1)
        for name, ctl in self.params.items():
            if name not in visible:
                ctl.setVisible(False)
        self._update_more_btn()

        # Etiquetas adaptadas al tipo. Γ1 es la anchura absoluta (global, mm/s)
        # y Γ2/Γ3 son relativas a ella; los números de línea (1,6 / 2,5) solo
        # tienen sentido en el sextete, así que doblete/singlete usan variantes
        # propias. int2 pasa de I23 (sextete) a ratio entre ramas (doblete).
        # Variante por tipo: si no existe la clave específica, se usa la base.
        suffix = {"Doblete": "_doblete", "Singlete": "_singlete"}.get(self.kind, "")
        for name in ("gamma1", "gamma2", "int2"):
            ctl = self.params.get(name)
            if ctl is None:
                continue
            base_key = f"slider.s_{name}"
            ctl.set_label(tr(f"{base_key}{suffix}", default=tr(base_key)))

        # El grupo oculto (int3) nunca se muestra ni ocupa celda.
        for name in COMPONENT_PARAM_LAYOUT["hidden"]:
            ctl = self.params.get(name)
            if ctl is not None:
                ctl.setVisible(False)

        self._apply_tooltips()

    def to_view_state(self) -> ComponentViewState:
        """Snapshot del panel sin exponer widgets al resto de la GUI."""
        return ComponentViewState(
            idx=self.idx,
            enabled=self.enabled.isChecked(),
            kind=self.kind,
            intensity_mode=self.intensity_mode,
            quad_treatment=self.quad_treatment,
            values={k: ctl.value() for k, ctl in self.params.items()},
            fixed={k: ctl.is_fixed() for k, ctl in self.params.items()},
            limits={k: ctl.fit_limits() for k, ctl in self.params.items()
                    if ctl.has_fit_limits()},
        )

    def values_dict(self) -> dict[str, float]:
        return self.to_view_state().prefixed_values()

    def fixed_dict(self) -> dict[str, bool]:
        return self.to_view_state().prefixed_fixed()

    def apply_limits(self, limits: dict) -> None:
        """Cotas propias de una sesión o plantilla (``{"s1_gamma1": [lo, hi]}``);
        las que no aparecen se quitan."""
        for k, ctl in self.params.items():
            lim = limits.get(f"s{self.idx}_{k}")
            if isinstance(lim, (list, tuple)) and len(lim) == 2:
                ctl.set_fit_limits(*lim)
            else:
                ctl.set_fit_limits(None, None)

    def apply_specs(self, specs) -> None:
        """Rangos, pasos y decimales nuevos de los límites de parámetros."""
        for name, ctl in self.params.items():
            spec = specs.get(name)
            if spec is not None:
                ctl.apply_spec(spec)

    def apply_values(self, values: dict[str, float]) -> None:
        """Vuelca valores (de un ajuste, una sesión…) sin recortarlos al rango
        del control: si alguno se sale, el rango se amplía."""
        for k, ctl in self.params.items():
            v = values.get(f"s{self.idx}_{k}")
            if v is not None:
                ctl.set_value(v, widen=True)
        self.refresh_width_tips()


def _mezcla(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> str:
    """Color entre ``c1`` (t=0) y ``c2`` (t=1) en ``#rrggbb``."""
    t = min(max(float(t), 0.0), 1.0)
    return "#%02x%02x%02x" % tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))


#: Rojo para r > 0, azul para r < 0 (como un mapa de calor RdBu).
_ROJO, _AZUL = (220, 38, 38), (37, 99, 235)


def correlation_matrix_html(labels: list[str], matrix, *, base=(255, 255, 255),
                            text=(31, 41, 55)) -> str:
    """Tabla HTML de correlaciones: filas y columnas = parámetros.

    El color de cada celda codifica r (rojo positiva, azul negativa, más
    intenso cuanto mayor |r|), así que se lee de un vistazo. Las columnas se
    numeran para que la tabla sea estrecha; las filas llevan número y
    nombre. |r| ≥ 0.95 va en negrita. ``base``/``text`` son los colores del
    tema (fondo y texto) para que encaje también en el tema oscuro.
    """
    import html as _html

    import numpy as np

    m = np.asarray(matrix, dtype=float)
    n = len(labels)
    gris = _mezcla(base, text, 0.18)
    filas = ["<table cellspacing='1' cellpadding='3' style='font-size:8pt;'>",
             "<tr><td></td>" + "".join(
                 f"<td align='center'><b>{k + 1}</b></td>" for k in range(n)) + "</tr>"]
    for i, lab in enumerate(labels):
        nombre = _html.escape(str(lab)).replace(" ", "&nbsp;")   # sin partir el rótulo
        celdas = [f"<td nowrap><b>{i + 1}</b>&nbsp;{nombre}</td>"]
        for j in range(n):
            r = m[i, j]
            if i == j:
                celdas.append(f"<td bgcolor='{gris}'></td>")
                continue
            if not np.isfinite(r):
                celdas.append("<td align='center'>·</td>")
                continue
            a = abs(r)
            fondo = _mezcla(base, _ROJO if r > 0 else _AZUL, a)
            color = "#ffffff" if a >= 0.55 else "#%02x%02x%02x" % text
            valor = f"{r:+.2f}".replace("0.", ".")
            if a >= 0.95:
                valor = f"<b>{valor}</b>"
            celdas.append(f"<td nowrap align='center' bgcolor='{fondo}' "
                          f"style='color:{color};'>{valor}</td>")
        filas.append("<tr>" + "".join(celdas) + "</tr>")
    filas.append("</table>")
    return "".join(filas)


class InfoPanel(QtWidgets.QGroupBox):
    """Panel de estado y parámetros, equivalente al resumen de la GUI Tk."""

    def __init__(self, parent=None):
        super().__init__(tr("controls.info_box"), parent)
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        self.text = QtWidgets.QTextEdit()
        self.text.setReadOnly(True)
        self.text.setMinimumHeight(120)
        self.text.setStyleSheet("QTextEdit { font-family: monospace; font-size: 10pt; }")
        # Las líneas largas se parten al ancho del panel (sin barra
        # horizontal); «Ampliar» abre una ventana grande donde cada dato
        # cabe en su línea.
        self.text.setLineWrapMode(QtWidgets.QTextEdit.LineWrapMode.WidgetWidth)
        self.text.setWordWrapMode(QtGui.QTextOption.WrapMode.WordWrap)
        #: Traduce claves internas (``s1_delta``) a rótulos legibles.
        self.label_for = None
        # El botón va en la línea del título del recuadro (posición a mano en
        # resizeEvent) para no gastar una fila.
        self.btn_expand = QtWidgets.QToolButton(self)
        self.btn_expand.setText("⤢ " + tr("info.expand"))
        self.btn_expand.setToolTip(tr("info.expand_tip"))
        self.btn_expand.setAutoRaise(True)
        self.btn_expand.clicked.connect(self.open_large)
        self.btn_expand.setStyleSheet("QToolButton { padding: 0 4px; }")
        v.addWidget(self.text)
        self.btn_expand.raise_()        # por encima del cuadro de texto
        self._large: QtWidgets.QDialog | None = None

    def resizeEvent(self, event):  # noqa: N802 (API de Qt)
        super().resizeEvent(event)
        b = self.btn_expand
        b.adjustSize()
        b.setFixedHeight(self.fontMetrics().height() + 4)
        b.move(self.width() - b.width() - 6, 0)
        b.raise_()

    def open_large(self) -> None:
        """Ventana aparte, redimensionable y no modal, con el mismo contenido;
        se actualiza sola con cada ajuste (Ctrl + rueda cambia el tamaño)."""
        if self._large is None:
            dlg = QtWidgets.QDialog(self.window())
            dlg.setWindowTitle(tr("controls.info_box"))
            dlg.resize(900, 700)
            lay = QtWidgets.QVBoxLayout(dlg)
            view = QtWidgets.QTextEdit()
            view.setReadOnly(True)
            view.setLineWrapMode(QtWidgets.QTextEdit.LineWrapMode.NoWrap)
            view.setStyleSheet("QTextEdit { font-family: monospace; font-size: 11pt; }")
            lay.addWidget(view)
            bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
            btn_copy = bb.addButton(tr("diag.copy"), QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
            btn_copy.clicked.connect(
                lambda: QtWidgets.QApplication.clipboard().setText(view.toPlainText()))
            bb.rejected.connect(dlg.close)
            lay.addWidget(bb)
            dlg.view = view
            self._large = dlg
        self._sync_large()
        self._large.show()
        self._large.raise_()
        self._large.activateWindow()

    def _sync_large(self) -> None:
        dlg = self._large
        if dlg is None:
            return
        bar = dlg.view.verticalScrollBar()
        pos = bar.value()
        dlg.view.setHtml(self.text.toHtml())
        bar.setValue(pos)

    def set_lines(self, lines: list[str], correlations: dict | None = None) -> None:
        """Texto del panel y, si hay ``correlations``, su tabla de colores."""
        import html as _html

        from core.result_views import correlation_matrix

        datos = correlation_matrix(correlations)
        self.corr_labels, self.corr_matrix = datos if datos else (None, None)
        if datos is None:
            self.text.setPlainText("\n".join(lines) if lines else "—")
            self._sync_large()
            return
        pal = self.text.palette()
        base = pal.color(pal.ColorRole.Base).getRgb()[:3]
        texto = pal.color(pal.ColorRole.Text).getRgb()[:3]
        cuerpo = _html.escape("\n".join(lines))
        leyenda = _html.escape(tr("info.corr_matrix_legend"))
        etiquetas = datos[0]
        if self.label_for is not None:
            etiquetas = [self.label_for(k) for k in etiquetas]
        self.text.setHtml(
            f"<div style='white-space: pre-wrap; font-family: monospace; font-size: 10pt;'>"
            f"{cuerpo}</div>"
            f"<p><b>{_html.escape(tr('info.corr_matrix_title'))}</b></p>"
            + correlation_matrix_html(etiquetas, datos[1], base=base, text=texto)
            + f"<p style='font-size:8pt;'>{leyenda}</p>")
        self._sync_large()

    def show_result(self, result) -> None:
        """Compatibilidad para llamadas antiguas: muestra sólo el ajuste."""
        lines = []
        view = discrete_result_view(result)
        s = view.stats_dict()
        if s:
            lines.append(
                f"χ²={s.get('chi2', float('nan')):.6g}   "
                f"χ²red={s.get('red_chi2', float('nan')):.4g}   "
                f"dof={int(s.get('dof', 0))}   "
                f"AIC={s.get('aic', float('nan')):.4g}   "
                f"BIC={s.get('bic', float('nan')):.4g}"
            )
            lines.append(tr("results.starts_free", n=view.n_starts(), free=len(view.free_keys())))
            lines.append("")
        if view.free_keys():
            # Ancho de la columna de nombres según el más largo (los rótulos
            # «⟨ΔEQ⟩ media de P» no caben en 14 caracteres).
            ancho = max([14] + [len(str(k)) for k in view.free_keys()])
            for estimate in view.parameters(keys=view.free_keys()):
                val = estimate.value if estimate.value is not None else float("nan")
                err = estimate.error
                if err is not None and err > 0:
                    lines.append(f"  {estimate.key:{ancho}s} = {val:.6g}  ± {err:.3g}")
                else:
                    lines.append(f"  {estimate.key:{ancho}s} = {val:.6g}")
        self.set_lines(lines, view.correlations())
