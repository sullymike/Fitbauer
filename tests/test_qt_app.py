"""Smoke tests del front-end Qt (mossbauer_qt.py).

Requiere PySide6 y pytest-qt. Si no están disponibles, los tests se omiten.
Se ejecutan con QT_QPA_PLATFORM=offscreen para no necesitar display real.
"""
from __future__ import annotations

import dataclasses
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Plataforma offscreen — no necesita Xvfb.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6 import QtWidgets  # noqa: F401
    import mossbauer_qt as mq
    from core.constants import APP_VERSION
except Exception as exc:  # pragma: no cover
    pytest.skip(f"PySide6 / mossbauer_qt no disponible: {exc}",
                allow_module_level=True)

DATA = ROOT / "data_sample"


@pytest.fixture
def app(qapp):
    """Reusa la QApplication única de pytest-qt."""
    return qapp


@pytest.fixture(autouse=True)
def _no_blocking_dialogs(monkeypatch):
    """Evita que los QMessageBox modales bloqueen los tests headless.

    En la app real estos diálogos informan al usuario y se cierran con OK; en
    los tests (sin usuario) se sustituyen por una respuesta inmediata.
    """
    ok = QtWidgets.QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical", "question"):
        monkeypatch.setattr(QtWidgets.QMessageBox, name,
                            staticmethod(lambda *a, **k: ok), raising=False)


@pytest.fixture
def make_window(app):
    """Crea ventanas Qt y las destruye de forma segura al terminar el test."""
    created: list = []

    def _make():
        w = mq.MossbauerQtWindow()
        created.append(w)
        return w

    yield _make

    for w in created:
        w.close()
        w.deleteLater()
    # processEvents() NO ejecuta los DeferredDelete: sin esto ninguna ventana
    # se destruía y se acumulaban todas (decenas de miles de widgets) hasta el
    # cierre del intérprete, donde PySide::destroyQCoreApplication las borraba
    # una a una y el proceso quedaba colgado al 100 % de CPU tras el resumen.
    mq.QtCore.QCoreApplication.sendPostedEvents(None, mq.QtCore.QEvent.Type.DeferredDelete)
    app.processEvents()


@pytest.fixture
def win(make_window):
    return make_window()


def test_window_starts_and_menus_exist(win):
    """La ventana arranca y tiene los menús básicos."""
    titles = [m.title() for m in win.menuBar().findChildren(QtWidgets.QMenu) if m.title()]
    # Los 4 menús principales deben estar presentes.
    assert any("File" in t or "Archivo" in t for t in titles)
    assert any("Fit" in t or "Ajuste" in t for t in titles)
    assert any("View" in t or "Vista" in t for t in titles)
    assert any("Help" in t or "Ayuda" in t for t in titles)


def test_ayuda_lista_de_anuncios_abre_su_pagina(win, monkeypatch):
    """Ayuda → Lista de anuncios abre la página de alta de la lista (Sympa)."""
    from core.constants import APP_NEWS_URL
    abiertas = []
    monkeypatch.setattr(mq.QtGui.QDesktopServices, "openUrl",
                        lambda url: abiertas.append(url.toString()) or True)
    act = win._action_registry["help.news"]
    assert act.text()
    act.trigger()
    assert abiertas == [APP_NEWS_URL]


def test_help_dialog_is_modeless(win, app, monkeypatch):
    """La ayuda se abre sin bloquear la ventana principal."""
    monkeypatch.setattr(
        QtWidgets.QDialog, "exec",
        lambda self_: pytest.fail("La ayuda debe abrirse con show(), no con exec()."))

    win.on_help()
    app.processEvents()

    dlg = win._help_dialog
    assert dlg is not None
    assert dlg.isVisible()
    assert not dlg.isModal()
    assert dlg.windowModality() == mq.QtCore.Qt.NonModal
    assert win.isEnabled()

    win.on_help()
    app.processEvents()
    assert win._help_dialog is dlg

    dlg.close()
    app.processEvents()


def test_fit_velocity_toggle_shows_tk_info_and_fixes_active_bhf(win, monkeypatch):
    """Activar Ajustar Vmax en Qt reproduce el aviso informativo de Tk."""
    cp = win.components_panels[0]
    cp.params["bhf"].set_fixed(False)
    captured = {}

    def fake_information(parent, title, text, *args, **kwargs):
        captured["title"] = title
        captured["text"] = text
        return QtWidgets.QMessageBox.StandardButton.Ok

    monkeypatch.setattr(QtWidgets.QMessageBox, "information",
                        staticmethod(fake_information))
    win.calib.fit_velocity.setChecked(True)

    assert cp.params["bhf"].is_fixed()
    assert captured["title"] == mq.tr("msg.fit_velocity_title")
    assert captured["text"] == mq.tr("msg.fit_velocity_info")


def test_fit_velocity_requires_bhf_fixed_before_qt_fit(win, monkeypatch):
    """Si Ajustar Vmax está activo y BHF queda libre, Qt avisa y no ajusta."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    cp = win.components_panels[0]
    win.calib.fit_velocity.setChecked(True)
    cp.params["bhf"].set_fixed(False)
    captured = {}

    def fake_warning(parent, title, text, *args, **kwargs):
        captured["title"] = title
        captured["text"] = text
        return QtWidgets.QMessageBox.StandardButton.Ok

    monkeypatch.setattr(QtWidgets.QMessageBox, "warning",
                        staticmethod(fake_warning))
    win.on_fit()

    assert captured["title"] == mq.tr("msg.fit_velocity_title")
    assert captured["text"] == mq.tr("msg.fit_velocity_requires_bhf_fixed")
    assert win.last_fit_result is None


def test_qt_component_count_selector_shows_max_components(win):
    """El selector de Qt permite activar hasta MAX_COMPONENTS componentes.

    El límite subió de 6 a 10 (v4.18.0) tras demostrar el banco NORMOS que el
    motor ajusta 10 sitios; la fuente única es core.params.MAX_COMPONENTS.
    """
    from core.params import MAX_COMPONENTS
    assert MAX_COMPONENTS == 10
    assert len(win.components_panels) == MAX_COMPONENTS
    assert win.n_components_spin.maximum() == MAX_COMPONENTS
    win.n_components_spin.setValue(4)
    assert [cp.enabled.isChecked() for cp in win.components_panels[:4]] == [True] * 4
    assert not win.components_panels[4].enabled.isChecked()
    # En modo pestañas: índice 0 = distribución, 1..6 = componentes. Con n=4 las
    # pestañas de los componentes 1-4 están visibles y la del 5 (índice 5) oculta.
    if not win._using_tabs:
        win._rebuild_component_area(use_tabs=True)
    assert win.comp_tabs.isTabVisible(4)        # componente 4 visible
    assert not win.comp_tabs.isTabVisible(5)    # componente 5 oculto


def test_qt_param_control_has_slider_bar_synced_with_spinbox(win):
    """Cada control numérico de Qt incluye una barra tipo slider sincronizada."""
    ctl = win.components_panels[0].params["bhf"]
    assert isinstance(ctl.slider, QtWidgets.QSlider)
    ctl.set_value(30.0)
    before = ctl.slider.value()
    ctl.spin.setValue(40.0)
    assert ctl.slider.value() > before
    ctl.slider.setValue(0)
    assert abs(ctl.value() - ctl.spin.minimum()) < 1e-6


def test_load_file_then_fit_recovers_alpha_fe(win):
    """Cargar α-Fe + lanzar Fit recupera BHF≈33 y δ≈ISO_REF."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    assert win.file.counts is not None and win.file.counts.size == 512
    # Valores iniciales razonables (ya por defecto en la UI)
    cp = win.components_panels[0]
    cp.params["delta"].set_value(-0.11)
    cp.params["bhf"].set_value(33.0)
    cp.params["gamma1"].set_value(0.28)
    cp.params["depth"].set_value(0.013)
    win.on_fit()
    bhf = cp.params["bhf"].value()
    delta = cp.params["delta"].value()
    assert abs(bhf - 33.0) < 1.0
    assert abs(delta - (-0.1092)) < 0.05


def test_fit_center_updates_widget_and_refolds(win):
    """Con «Ajustar centro» activo, el centro ajustado vuelve al widget y re-dobla.

    Regresión: el motor ajustaba el centro pero la GUI no volcaba el resultado
    al widget ni re-doblaba los datos (el folding point «no cambiaba»).
    """
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    auto_center = float(win.calib.center.value())
    # Desplaza el centro medio canal y pide ajustarlo.
    offset_center = auto_center + 0.5
    win.calib.center.set_value(offset_center)
    win._on_center_value_changed(offset_center)
    win.calib.fit_center.setChecked(True)
    cp = win.components_panels[0]
    cp.params["delta"].set_value(-0.11)
    cp.params["bhf"].set_value(33.0)
    cp.params["gamma1"].set_value(0.28)
    cp.params["depth"].set_value(0.013)
    win.on_fit()
    fitted_center = float(win.calib.center.value())
    # El widget debe reflejar el centro ajustado (ya no el valor desplazado)…
    assert fitted_center != pytest.approx(offset_center, abs=1e-9)
    assert abs(fitted_center - auto_center) < 0.5
    # …y los datos deben haberse re-doblado con ese centro.
    assert float(win.file.center) == pytest.approx(fitted_center)


def test_fit_sat_scale_updates_widget(win):
    """Con absorbente grueso y sat_scale libre, el valor ajustado vuelve al widget.

    Regresión: el motor ajustaba sat_scale pero on_fit no lo volcaba a la GUI.
    """
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.calib.set_absorber_model("thickness")
    win.calib.sat_scale.set_fixed(False)
    win.calib.sat_scale.set_value(0.5)
    cp = win.components_panels[0]
    cp.params["delta"].set_value(-0.11)
    cp.params["bhf"].set_value(33.0)
    cp.params["gamma1"].set_value(0.28)
    cp.params["depth"].set_value(0.013)
    win.on_fit()
    result = win.runtime_results.fit_result
    assert "sat_scale" in result.free_keys
    # El spinbox redondea a sus decimales; basta con que refleje el ajustado.
    assert float(win.calib.sat_scale.value()) == pytest.approx(
        float(result.values["sat_scale"]), abs=1e-2)
    assert float(win.calib.sat_scale.value()) != pytest.approx(0.5, abs=1e-2)


def test_session_restore_refolds_at_saved_center(win, make_window):
    """Cargar una sesión con folding point propio re-dobla los datos con él.

    Regresión: la restauración doblaba con el centro auto-detectado y luego
    ponía el centro guardado solo en el widget (datos y widget incoherentes).
    """
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    auto_center = float(win.calib.center.value())
    saved_center = auto_center + 0.5
    win.calib.center.set_value(saved_center)
    win._on_center_value_changed(saved_center)
    payload = win._session_payload()
    win2 = make_window()
    win2._apply_session_payload(payload)
    assert float(win2.calib.center.value()) == pytest.approx(saved_center)
    assert float(win2.file.center) == pytest.approx(saved_center)


def test_session_payload_full_roundtrip(win, make_window):
    """Guardar → cargar → guardar reproduce el model_state exactamente.

    Regresión de completitud: cualquier ajuste de la GUI que se guarde pero no
    se restaure (o viceversa) rompe esta igualdad. Cubre los huecos históricos:
    casillas «Fijo» de baseline/slope/sat_scale y la malla 2D (qmin/qmax/qbins/α_q).
    """
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    # Calibración: valores y casillas «Fijo» fuera de sus valores por defecto.
    win.calib.baseline.set_value(0.98)
    win.calib.baseline.set_fixed(True)
    win.calib.slope.set_value(0.001)
    win.calib.slope.set_fixed(True)
    win.calib.set_absorber_model("thickness")
    win.calib.sat_scale.set_value(2.5)
    win.calib.sat_scale.set_fixed(False)
    win.calib.fit_center.setChecked(True)
    # Componente con valores propios.
    cp = win.components_panels[0]
    cp.params["bhf"].set_value(30.5)
    cp.params["delta"].set_value(0.21)
    cp.params["bhf"].set_fixed(True)
    # Opciones avanzadas.
    win.likelihood = "poisson"
    win.robust_loss = "soft_l1"
    win.propagate_calib = True
    win.global_opt = True
    win.multistart_n = 3
    # Panel de distribución, incluida la malla 2D.
    dp = win.dist_panel
    dp.delta.set_value(0.2)
    dp.delta.set_fixed(True)
    dp.gamma.set_value(0.4)
    dp.bmin.set_value(5.0)
    dp.bmax.set_value(40.0)
    dp.qmin.set_value(-0.8)
    dp.qmax.set_value(0.9)
    dp.qbins.set_value(15)
    dp.log_alpha_q.set_value(-1.5)

    payload1 = win._session_payload()
    win2 = make_window()
    win2._apply_session_payload(payload1)
    payload2 = win2._session_payload()

    ms1, ms2 = payload1["model_state"], payload2["model_state"]
    assert set(ms1) == set(ms2)
    diffs = {k: (ms1[k], ms2[k]) for k in ms1 if ms1[k] != ms2[k]}
    assert diffs == {}
    assert payload2.get("calibration") == payload1.get("calibration")


def test_session_restore_kind_change_keeps_values(win, make_window):
    """Regresión: restaurar un Doblete sobre un panel en Sextete machacaba
    int1/int2 recién restaurados (apply_values antes que setCurrentText)."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    cp = win.components_panels[0]
    cp.type_combo.setCurrentText("Doblete")
    cp.params["int2"].set_value(1.3)      # ratio de ramas asimétrico
    payload = win._session_payload()
    win2 = make_window()                   # panel fresco: arranca en Sextete
    win2._apply_session_payload(payload)
    cp2 = win2.components_panels[0]
    assert cp2.kind == "Doblete"
    assert float(cp2.params["int2"].value()) == pytest.approx(1.3)


def test_session_restore_from_other_mode_keeps_enabled_pattern(win, make_window):
    """Regresión: restaurar desde otro modo pisaba el patrón activo/inactivo
    (mode_combo al final disparaba _sync_component_count)."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win._sync_component_count(3)
    win.components_panels[1].enabled.setChecked(False)   # {1:T, 2:F, 3:T}
    payload = win._session_payload()
    win2 = make_window()
    win2._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win2.mode_combo.setCurrentIndex(1)     # P(BHF): modo distinto al guardado
    win2._apply_session_payload(payload)
    assert win2.mode_combo.currentIndex() == 0
    flags = [cp.enabled.isChecked() for cp in win2.components_panels[:3]]
    assert flags == [True, False, True]


def test_session_restore_dist_values_not_clamped_by_old_variable(win, make_window):
    """Regresión: los valores de la malla se restauraban antes de configurar la
    variable → set_value recortaba con los rangos de la variable anterior."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.dist_panel.bmax.set_value(40.0)    # rango BHF (0-60)
    payload = win._session_payload()
    win2 = make_window()
    win2._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win2.mode_combo.setCurrentIndex(2)     # P(ΔEQ): rangos 0-7
    win2._apply_session_payload(payload)
    assert float(win2.dist_panel.bmax.value()) == pytest.approx(40.0)


def test_absorber_menu_syncs_panel_combo(win):
    """Regresión: el menú Modelo de absorbente solo escribía el atributo y el
    ajuste seguía usando el combo del panel (modelo antiguo).

    La escala de saturación ya no se agrisa fuera del modelo de espesor: se
    OCULTA, así que aquí se comprueba la visibilidad y no isEnabled().
    """
    actions = win.absorber_action_group.actions()
    actions[1].trigger()                   # "thickness"
    assert win.calib.absorber_model == "thickness"
    assert win.absorber_model == "thickness"
    assert win.calib.sat_scale.isVisibleTo(win.calib)
    actions[0].trigger()                   # vuelta a "thin"
    assert win.calib.absorber_model == "thin"
    assert not win.calib.sat_scale.isVisibleTo(win.calib)


def test_pbhf_fit_free_params_move_and_roundtrip(win, make_window):
    """P(BHF): todo lo libre (δ, Γ, κδ, baseline) varía en el ajuste y se
    recupera tras guardar/cargar la sesión (verificación E2E por modalidad)."""
    win._show_distribution_dialog = lambda r: None
    win._load_file(DATA / "sintetico_dist_bhf_gaussiana.adt")
    win.mode_combo.setCurrentIndex(1)
    dp = win.dist_panel
    dp.nbins.set_value(24)
    dp.delta.set_value(0.15)
    dp.gamma.set_value(0.55)
    dp.delta_slope.set_fixed(False)          # κδ libre
    win.calib.baseline.set_value(0.99)

    def _snap(w):
        return {
            "baseline": float(w.calib.baseline.value()),
            "dist_delta": float(w.dist_panel.delta.value()),
            "dist_gamma": float(w.dist_panel.gamma.value()),
            "dist_delta_slope": float(w.dist_panel.delta_slope.value()),
        }

    before = _snap(win)
    win.on_fit()
    after = _snap(win)
    for k, v0 in before.items():
        assert abs(after[k] - v0) > 1e-4, f"{k} no varió pese a estar libre"
    payload = win._session_payload()
    win2 = make_window()
    win2._apply_session_payload(payload)
    rec = _snap(win2)
    for k in after:
        assert rec[k] == pytest.approx(after[k], abs=5e-4), f"{k} no recuperado"


def test_init_from_minima_proposes_physical_gamma(win):
    """Regresión: el estimador CWT proponía Γ ~3× demasiado grande (0.75 en
    α-Fe frente al real ≈0.28) por no calibrar escala Ricker → FWHM."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.on_init_from_minima(show_message=False)
    cp = win.components_panels[0]
    gamma = float(cp.params["gamma1"].value())
    assert 0.15 <= gamma <= 0.45, f"Γ inicial no físico: {gamma}"


def test_init_from_minima_proposes_sextet(win):
    """Init from minima sobre α-Fe propone un sextete con BHF razonable."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    # Resetea s1 a valores muy alejados para que la detección sea informativa
    cp = win.components_panels[0]
    cp.params["delta"].set_value(0.0)
    cp.params["bhf"].set_value(20.0)
    win.on_init_from_minima()
    assert cp.kind == "Sextete"
    bhf = cp.params["bhf"].value()
    delta = cp.params["delta"].value()
    assert 28.0 < bhf < 38.0
    assert -0.3 < delta < 0.1


def test_init_from_minima_action_shows_detected_message(win, monkeypatch):
    """El QAction de Init from minima enseña el informe de la detección."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    captured = {}

    def fake_information(parent, title, text, *args, **kwargs):
        captured["title"] = title
        captured["text"] = text
        return QtWidgets.QMessageBox.StandardButton.Ok

    monkeypatch.setattr(QtWidgets.QMessageBox, "information",
                        staticmethod(fake_information))
    win.act_init.trigger()

    # Con las propuestas evaluadas, el informe va en una ventana no modal con
    # la tabla de propuestas (χ²red, ΔBIC) y la regla de elección.
    dlg = win._detection_dialog
    assert dlg.isVisible()
    html = dlg.view.toPlainText()
    assert "ΔBIC" in html and "χ²red" in html
    assert win._last_detection_report.final.kinds == ("Sextete",)
    dlg.close()


def test_mode_switch_to_pbhf_and_fit(win):
    """Cambio a modo P(BHF) y ajuste produce un pico cercano a 33 T."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    # Override del modal para no bloquear
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    win.mode_combo.setCurrentIndex(1)
    assert win.is_distribution_mode
    win.on_fit()
    r = captured["r"]
    import numpy as np
    i_max = int(np.argmax(r.probability))
    bhf_peak = float(r.bhf_centers[i_max])
    assert 28.0 < bhf_peak < 38.0


def test_pbhf_1d_reopen_distribution_dialog(win):
    """Tras un ajuste P(BHF) 1D, el botón reabre el gráfico desde el resultado guardado."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    win.mode_combo.setCurrentIndex(1)
    win.on_fit()
    # Botón visible y etiquetado como "Ver distribución…" (no el mapa 2D).
    assert not win.dist_panel.btn_show_map.isHidden()
    assert "distribu" in win.dist_panel.btn_show_map.text().lower()
    # Reabrir usa el resultado persistido, sin re-ajustar.
    reopened = {}
    win._show_distribution_dialog = lambda r: reopened.setdefault("r", r)
    win.dist_panel.btn_show_map.click()
    assert reopened.get("r") is win.runtime_results.distribution_result


def test_vista_previa_distribucion_no_simula_componentes_ocultos(win):
    """Regresión: en modo distribución, tocar un parámetro dibujaba el sextete
    por defecto del componente 1 (oculto) como «modelo»; tras un ajuste, el
    refresco lo sustituía por ese sextete."""
    import numpy as np
    from mossbauer_i18n import tr
    win._load_file(DATA / "magnetita_Fe3O4.adt")
    win.mode_combo.setCurrentIndex(3)                     # P(IS)
    win.dist_panel.gamma.set_value(0.30)                  # activa la simulación
    win._on_model_param_changed()
    labels = [ln.get_label() for ln in win.canvas.ax.get_lines()]
    assert tr("plot.legend_model") not in labels

    win.mode_combo.setCurrentIndex(1)                     # P(BHF)
    _fix_dist_globals(win.dist_panel)
    win._show_distribution_dialog = lambda r: None
    win.on_fit()
    fitted = win.runtime_results.distribution_result.fitted_curve
    win._on_model_param_changed()                         # refresco posterior
    ys = [ln.get_ydata() for ln in win.canvas.ax.get_lines()]
    assert any(len(yy) == len(fitted) and np.allclose(yy, fitted) for yy in ys)


def _fix_dist_globals(d):
    """Fija δ/quad/γ del panel de distribución para evitar el lazo externo lento."""
    d.delta.set_fixed(True)
    d.quad.set_fixed(True)
    d.gamma.set_fixed(True)


def test_pbhf_vbf_shape_fits_and_stores_components(win):
    """La forma VBF ajusta y guarda las componentes gaussianas (A, μ, σ)."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    win.mode_combo.setCurrentIndex(1)
    d = win.dist_panel
    _fix_dist_globals(d)
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("VBF"))
    d.vbf_ncomp.setValue(2)
    win.on_fit()
    r = captured["r"]
    assert r.vbf_components is not None and len(r.vbf_components) == 2
    # ordenadas por μ
    mus = [c[1] for c in r.vbf_components]
    assert mus == sorted(mus)




def test_banda_de_p_con_check_en_el_dialogo(win, monkeypatch):
    """Histograma: el ajuste final trae la banda MC de P; el diálogo la dibuja
    con un check que la oculta y se recuerda. VBF no tiene banda ni check."""
    win._load_file(DATA / "sintetico_dist_deq.adt")
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    win.mode_combo.setCurrentIndex(2)                     # P(ΔEQ)
    d = win.dist_panel
    _fix_dist_globals(d)
    win.on_fit()
    r = captured.pop("r")
    assert r.probability_sigma is not None and r.probability_sigma.shape == r.probability.shape

    monkeypatch.setattr(QtWidgets.QDialog, "exec", lambda self: 0)
    del win._show_distribution_dialog
    win._show_distribution_dialog(r)
    fill, leg = win._dist_dialog_band
    assert fill.get_visible() and leg.get_visible()
    win._dist_band_check.setChecked(False)
    assert not fill.get_visible() and not leg.get_visible()
    win._show_distribution_dialog(r)                      # se recuerda
    assert not win._dist_dialog_band[0].get_visible()
    assert not win._dist_band_check.isChecked()

    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("VBF"))
    win.on_fit()
    rv = captured.pop("r")
    assert rv.probability_sigma is None
    del win._show_distribution_dialog
    win._show_distribution_dialog(rv)
    assert win._dist_dialog_band is None

def test_curva_de_correlacion_en_el_dialogo_de_pdeq(win, monkeypatch):
    """Con κδ libre, el diálogo P(ΔEQ) dibuja δ(ΔEQ) ± 1σ en el eje derecho y un
    check la oculta (y se recuerda); con κδ = 0 no hay eje ni check."""
    import numpy as np
    win._load_file(DATA / "sintetico_dist_deq.adt")
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    win.mode_combo.setCurrentIndex(2)                     # P(ΔEQ)
    d = win.dist_panel
    d.gamma.set_fixed(True)
    d.delta.set_fixed(False)
    d.delta_slope.set_fixed(False)
    d.delta_slope.set_value(0.05)
    win.on_fit()
    r = captured["r"]
    assert r.fit_variable == "quad" and r.slope_ref == pytest.approx(np.mean(r.bhf_centers))
    assert {"dist_delta", "dist_delta_slope"} <= set(r.global_values["free"])
    curvas = win._distribution_correlation_curves(r)
    assert [c["label"] for c in curvas] == ["δ(ΔEQ)"]
    c = curvas[0]
    assert c["has_error"] and c["slope_sigma"] > 0
    # La curva es la que aplicó el kernel: δ final en la referencia.
    j = int(np.argmin(np.abs(r.bhf_centers - r.slope_ref)))
    assert c["curve"][j] == pytest.approx(
        r.global_values["dist_delta"] + r.delta_slope * (r.bhf_centers[j] - r.slope_ref))

    monkeypatch.setattr(QtWidgets.QDialog, "exec", lambda self: 0)
    del win._show_distribution_dialog                     # el método real
    win._show_distribution_dialog(r)
    ax, cax = win._dist_dialog_axes
    assert cax is not None and cax.get_visible()
    win._dist_corr_check.setChecked(False)
    assert not cax.get_visible() and win._dist_show_correlation is False
    win._show_distribution_dialog(r)                      # se recuerda
    assert not win._dist_dialog_axes[1].get_visible()
    assert not win._dist_corr_check.isChecked()

    sin_k = dataclasses.replace(r, delta_slope=0.0)
    win._show_distribution_dialog(sin_k)
    assert win._dist_dialog_axes[1] is None

def test_globales_de_la_distribucion_con_sus_errores(win):
    """El resultado guarda δ, ΔEQ, Γ y pendientes finales; Γ (refinada en
    log Γ) lleva su varianza en unidades de Γ, coherente con la de log Γ."""
    import numpy as np
    win._load_file(DATA / "sintetico_dist_deq.adt")
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    win.mode_combo.setCurrentIndex(2)                     # P(ΔEQ)
    d = win.dist_panel
    d.delta.set_fixed(False)
    d.gamma.set_fixed(False)
    win.on_fit()
    r = captured["r"]
    gv, cov = r.global_values, r.global_cov
    assert {"dist_delta", "dist_gamma"} <= set(gv["free"])
    assert gv["dist_gamma"] == pytest.approx(d.gamma.value())
    assert cov[("dist_gamma", "dist_gamma")] > 0
    assert cov[("dist_delta", "dist_gamma")] == pytest.approx(
        cov[("dist_gamma", "dist_delta")])
    # σ(Γ)/Γ pequeño pero no nulo: está en mm/s, no en unidades de log Γ.
    assert 1e-4 < np.sqrt(cov[("dist_gamma", "dist_gamma")]) / gv["dist_gamma"] < 0.5


def test_razon_d23_de_la_distribucion(win, tmp_path):
    """D23 (razón 2-5/3-4 del kernel) solo aparece con Histograma y sextetes,
    está fija en 2 por defecto, se guarda en la sesión y, desmarcada, se
    refina con los globales y sale en el resultado con su error. Una sesión
    sin D23 la deja fija en 2."""
    import json
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    win.mode_combo.setCurrentIndex(1)                     # P(BHF)
    d = win.dist_panel
    assert d.uses_d23() and d.d23.isVisibleTo(d) and d.d23.is_fixed()
    assert d.d23.value() == 2.0
    _fix_dist_globals(d)
    d.nbins.set_value(30)
    d.d23.set_fixed(False)
    win.on_fit()
    r = captured["r"]
    gv = r.global_values
    assert "dist_d23" in gv["free"]
    assert 0.0 <= gv["dist_d23"] <= 4.0 and gv["dist_d23"] == pytest.approx(d.d23.value())
    assert r.global_cov[("dist_d23", "dist_d23")] > 0
    ms = win._project_state().to_session_payload()["model_state"]
    assert ms["dist_d23"] == pytest.approx(d.d23.value()) and ms["dist_fixed"]["d23"] is False
    # Gaussiana y VBF también la usan (y la refinan); Binomial no: se oculta.
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("Gaussiana"))
    assert d.uses_d23() and d.d23.isVisibleTo(d)
    captured.clear()
    win.on_fit()
    assert "dist_d23" in captured["r"].global_values["free"]
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("Binomial"))
    assert not d.uses_d23() and not d.d23.isVisibleTo(d)
    # Sesión antigua (sin D23): vuelve a 2 y fija.
    payload = win._project_state().to_session_payload()
    payload["model_state"].pop("dist_d23")
    payload["model_state"]["dist_fixed"].pop("d23")
    path = tmp_path / "vieja.json"
    path.write_text(json.dumps(payload, default=str), encoding="utf-8")
    win.load_session_file(path)
    assert d.d23.value() == 2.0 and d.d23.is_fixed()
    win.mark_saved()


def test_integracion_por_canal_llega_a_la_distribucion(win, monkeypatch):
    """La opción «Integración por canal» (channel_sub) del ajuste discreto
    también integra el kernel de la distribución."""
    import mossbauer_distribution as md
    import gui.distribution_fit as gdf
    usados = []

    def espia(n):
        usados.append(n)
        return md.channel_integration(n)
    monkeypatch.setattr(gdf, "channel_integration", espia)
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win._show_distribution_dialog = lambda r: None
    win.mode_combo.setCurrentIndex(1)
    _fix_dist_globals(win.dist_panel)
    win.dist_panel.nbins.set_value(30)
    win.channel_sub = 4
    win.on_fit()
    assert usados == [4] and md._CHANNEL_SUB == 1
    win.channel_sub = 1


def test_pbhf_maxent_reg_mode_fits(win):
    """El modo de regularización 'maxent' ajusta un histograma P(BHF) positivo."""
    import numpy as np
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    win.mode_combo.setCurrentIndex(1)
    d = win.dist_panel
    _fix_dist_globals(d)
    d.nbins.set_value(30)
    d.reg_mode_combo.setCurrentText("maxent")
    win.on_fit()
    r = captured["r"]
    assert r.success
    assert np.all(np.asarray(r.weights) >= -1e-9)
    # el modo debe llegar al motor (los pesos son >=0 en TODOS los reg_mode:
    # sin esto el test pasaba aunque la GUI dejara de propagar reg_mode;
    # auditoría 2026-08-02).
    assert getattr(r, "reg_mode", None) == "maxent"


def test_2d_distribution_fit_renders_topographic_map(win):
    """Un ajuste 2D produce un resultado con probabilidad matricial y mapa.

    Cubre la regresión del AttributeError 'alpha' (el resultado 2D expone
    alpha_bhf/alpha_quad) y verifica que el canvas crea el panel de mapa y que
    la figura Plotly incluye un heatmap.
    """
    import numpy as np
    win._load_file(DATA / "magnetita_Fe3O4.adt")
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    # Modo P(BHF, ΔEQ) 2D
    win.mode_combo.setCurrentIndex(4)
    assert win.is_distribution_mode
    # Reduce el tamaño de malla para que el test sea rápido (qbins/nbins son
    # ParamControl, con API set_value).
    if hasattr(win.dist_panel, "qbins"):
        win.dist_panel.qbins.set_value(9)
    if hasattr(win.dist_panel, "nbins"):
        win.dist_panel.nbins.set_value(15)
    win.on_fit()  # no debe lanzar AttributeError
    res = win.runtime_results.distribution_result
    assert np.asarray(res.probability).ndim == 2
    # El canvas Matplotlib añadió el panel del mapa topográfico.
    assert win.canvas.ax_map is not None
    assert win.canvas.last_render.get("dist_map_2d") is res


def test_session_save_load_roundtrip(win, make_window, tmp_path):
    """Guardar y cargar una sesión reproduce los mismos parámetros."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    cp = win.components_panels[0]
    cp.params["delta"].set_value(0.123)
    cp.params["bhf"].set_value(42.0)
    cp.params["depth"].set_value(0.025)
    payload = win._session_payload()
    import json
    p = tmp_path / "sess.json"
    p.write_text(json.dumps(payload, default=str))

    win2 = make_window()
    win2._apply_session_payload(json.loads(p.read_text()))
    cp2 = win2.components_panels[0]
    assert abs(cp2.params["delta"].value() - 0.123) < 1e-6
    assert abs(cp2.params["bhf"].value() - 42.0) < 1e-6
    assert abs(cp2.params["depth"].value() - 0.025) < 1e-6


def test_plot_styles_apply(win):
    """Los 4 estilos existen en el registro y cambian el rc de matplotlib.

    Auditoría 2026-08-02: _set_plot_style acepta cualquier nombre y apply_rc
    hace no-op silencioso con nombres desconocidos; asertar solo
    plot_style_name era tautológico (clase del bug de presets huérfanos).
    """
    import matplotlib
    from core.plot_styles import STYLES
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    for style in ("classic", "modern", "publication", "dark"):
        assert style in STYLES, f"estilo inexistente en el registro: {style}"
        win._set_plot_style(style)
        assert win.plot_style_name == style
        rc = STYLES[style].get("rc") or {}
        for k, v in rc.items():
            if k == "font.family":
                continue                  # genérica → fuente concreta + CJK
            assert str(v) in str(matplotlib.rcParams[k]), (
                f"{style}: rc {k}={v} no aplicado")
        if "font.family" in rc:
            familia = list(matplotlib.rcParams["font.family"])
            assert familia[0] in rc[f"font.{rc['font.family']}"]


def test_el_estilo_clasico_no_hereda_del_anterior():
    """«Clásico» no define rc: antes heredaba la tipografía serif, los ticks
    hacia dentro y el marco de leyenda del estilo «publicación»."""
    import matplotlib

    from core.plot_styles import apply_rc
    apply_rc("publication")
    assert matplotlib.rcParams["xtick.direction"] == "in"
    apply_rc("classic")
    assert matplotlib.rcParams["xtick.direction"] == matplotlib.rcParamsDefault["xtick.direction"]
    assert matplotlib.rcParams["legend.frameon"] == matplotlib.rcParamsDefault["legend.frameon"]
    assert list(matplotlib.rcParams["font.family"])[0] != "DejaVu Serif"
    apply_rc("modern")


def test_respaldo_cjk_en_graficos_e_informes():
    """Con una fuente CJK instalada, la familia activa la lleva como respaldo.

    DejaVu no tiene kanji/hanzi: sin respaldo, el gráfico y los PDF en
    japonés y chino salían con cuadros vacíos.
    """
    import io
    import warnings

    import matplotlib
    from matplotlib.figure import Figure

    from core.plot_styles import apply_rc, cjk_fonts
    if not cjk_fonts():
        pytest.skip("sin fuentes CJK en el sistema")
    for style in ("modern", "publication"):
        apply_rc(style)
        familia = list(matplotlib.rcParams["font.family"])
        assert familia[-1] in cjk_fonts() and familia[0] not in cjk_fonts()
        fig = Figure()
        fig.text(0.1, 0.5, "速度 拟合报告 スペクトル")
        with warnings.catch_warnings():
            warnings.simplefilter("error")         # «Glyph … missing» → fallo
            fig.savefig(io.BytesIO(), format="pdf")
    apply_rc("modern")


def test_sigma_context_menu_toggle_profile(win):
    """Cambiar perfil Lorentziana→Voigt habilita el spinbox σ."""
    win.calib._set_line_profile("Voigt")
    assert win.calib.line_profile == "Voigt"
    assert win.calib.voigt_sigma.spin.isEnabled()
    # con σ libre y perfil Voigt, fit_sigma queda activo…
    win.calib.voigt_sigma.set_fixed(False)
    win.calib._refresh_fit_sigma()
    assert win.calib.fit_sigma.isChecked()
    # …y volver a Lorentziana debe desactivarlo (antes se comprobaba sobre un
    # estado que ya era False: aserción vacía; auditoría 2026-08-02).
    win.calib._set_line_profile("Lorentziana")
    assert not win.calib.fit_sigma.isChecked()
    win.calib.voigt_sigma.set_fixed(True)


def test_find_center_updates_calibration(win):
    """Fit ▸ Find center detecta un centro razonable y lo escribe al panel."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    # Mueve el slider center fuera del óptimo
    win.calib.center.set_value(258.0)
    win.on_find_center()
    c = win.calib.center.value()
    assert 254.0 < c < 258.5  # centro real esperado ≈ 256.5


def test_view_toggles(win):
    """Show residual / show legend togglean sin error."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.act_show_residual.setChecked(False)
    win.act_show_legend.setChecked(False)
    win._refresh_plot()
    win.act_show_residual.setChecked(True)
    win.act_show_legend.setChecked(True)
    win._refresh_plot()


def test_undo_discrete_fit_keeps_mode(win):
    """Deshacer un ajuste discreto NO debe saltar a modo P(BHF).

    Regresión: _apply_session_payload reconstruye el modo desde dist_variable
    (siempre 'BHF' por defecto), así que sin preservar el modo activo deshacer
    un ajuste en modo discreto cambiaba indebidamente a Distribución P(BHF).
    """
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.mode_combo.setCurrentIndex(0)
    assert not win.is_distribution_mode
    win._pre_fit_snapshot = win._session_payload()
    win.act_undo_fit.setEnabled(True)
    win._undo_fit()
    assert win.mode_combo.currentIndex() == 0
    assert not win.is_distribution_mode


def test_all_registered_shortcuts_have_actions(win):
    """Cada entrada de SHORTCUT_REGISTRY tiene su QAction en el registro."""
    from gui.menu_builder import SHORTCUT_REGISTRY
    for action_id, _menu, _label, _default in SHORTCUT_REGISTRY:
        assert action_id in win._action_registry, action_id


def test_custom_shortcut_applies_and_persists(win):
    """Aplicar un atajo custom lo refleja en la QAction y en las preferencias."""
    win._apply_custom_shortcuts({"fit.bootstrap": "Ctrl+B"})
    assert win._action_registry["fit.bootstrap"].shortcut().toString() == "Ctrl+B"
    # fit.run conserva su predeterminado al no estar en el dict custom
    assert win._action_registry["fit.run"].shortcut().toString() == "Ctrl+R"
    # Se serializa en las preferencias de interfaz
    prefs = win._ui_preferences_state()
    assert prefs.custom_shortcuts.get("fit.bootstrap") == "Ctrl+B"


def test_model_grid_is_denser_than_data(win):
    """La rejilla del modelo tiene muchos más puntos que los canales."""
    import numpy as np
    v = np.linspace(-10.0, 10.0, 256)
    mv = win._model_grid(v)
    assert mv is not None
    assert mv.size > v.size
    assert mv.size >= 1200
    assert mv[0] == pytest.approx(v.min())
    assert mv[-1] == pytest.approx(v.max())


def test_render_stores_dense_curve(win):
    """El render guarda la curva densa y el residual en last_render."""
    import numpy as np
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.components_panels[0].enabled.setChecked(True)
    win._simulate_enabled = True
    win._refresh_plot()
    lr = win.canvas.last_render
    assert lr is not None and lr["model"] is not None
    # El modelo se evalúa en una rejilla más densa que los datos.
    assert lr["model_v"].size >= lr["velocity"].size
    assert lr["model"].size == lr["model_v"].size
    # El residual va en la rejilla de los datos.
    assert lr["residual"] is not None
    assert lr["residual"].size == lr["velocity"].size


def test_incremental_render_reuses_artists(win):
    """Dos renders con la misma disposición reutilizan los mismos artistas."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.components_panels[0].enabled.setChecked(True)
    win._simulate_enabled = True
    win._refresh_plot()
    cv = win.canvas
    artists = cv._artists
    assert artists is not None
    data_line = artists["data"]
    win._refresh_plot()
    # Misma estructura -> no se reconstruye la figura.
    assert cv._artists is artists
    assert cv._artists["data"] is data_line


def test_edit_minima_populates_list(win):
    """Entrar en edición semi-manual detecta mínimos y crea filas editables."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.on_edit_minima(redetect=True)
    assert win._minima_edit_mode
    assert len(win._minima_entries) > 0
    assert len(win._minima_rows) == len(win._minima_entries)
    # α-Fe (sextete) debe dar varios mínimos.
    assert len(win._minima_entries) >= 5
    # Por defecto todos incluidos con una contribución.
    assert all(e["included"] and e["count"] == 1 for e in win._minima_entries)


def test_minima_marker_click_syncs_checkbox(win):
    """Clicar un marcador (vía puente) alterna incluir y sincroniza la casilla."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.on_edit_minima(redetect=True)
    before = win._minima_entries[0]["included"]
    win._on_minima_marker_clicked(0)
    assert win._minima_entries[0]["included"] is (not before)
    assert win._minima_rows[0]["check"].isChecked() == win._minima_entries[0]["included"]


def test_minima_overlay_drawn_on_canvas(win):
    """En modo edición se dibujan marcadores de mínimos sobre el canvas."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.on_edit_minima(redetect=True)
    # El overlay Matplotlib crea artistas de marcadores (incluidos/excluidos).
    assert win._minima_artists
    n_before = len(win._minima_artists)
    # Excluir uno mantiene el overlay (ahora con una capa de excluidos).
    win._on_minima_row_changed(0, included=False)
    assert win._minima_artists
    # Al salir de edición el overlay se limpia.
    win._exit_minima_edit()
    assert win._minima_artists == []
    assert n_before >= 1


def test_minima_canvas_click_adds_or_toggles(win):
    """Un clic sobre el canvas (evento Matplotlib) añade o alterna un mínimo."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.on_edit_minima(redetect=True)

    class _Ev:
        pass
    ev = _Ev()
    ev.inaxes = win.canvas.ax
    ev.button = 1
    # Clic lejos de los mínimos existentes → añade uno nuevo.
    xs = [e["pos"] for e in win._minima_entries]
    x_new = max(xs) + 3.0
    n0 = len(win._minima_entries)
    ev.xdata = x_new
    win._on_minima_canvas_click(ev)
    assert len(win._minima_entries) == n0 + 1
    # Clic sobre un mínimo existente → lo alterna (no añade).
    ev.xdata = win._minima_entries[0]["pos"]
    n1 = len(win._minima_entries)
    inc_before = win._minima_entries[0]["included"]
    win._on_minima_canvas_click(ev)
    assert len(win._minima_entries) == n1
    assert win._minima_entries[0]["included"] is (not inc_before)


def test_minima_add_button_and_empty_detection(win, monkeypatch):
    """«Añadir mínimo…» añade uno en la velocidad pedida (o avisa si ya lo
    hay), y sin mínimos detectados se entra igual a la edición para
    añadirlos a mano (antes avisaba y no dejaba hacer nada)."""
    from PySide6 import QtCore, QtWidgets
    from mossbauer_i18n import tr
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    monkeypatch.setattr(win, "detect_absorption_minima", lambda *a, **k: ([], 1.0, 0.0))
    win.on_edit_minima(redetect=True)
    assert win._minima_edit_mode and win._minima_entries == []
    assert win.btn_minima_add.text() == tr("minima.add")
    assert win.canvas.cursor().shape() == QtCore.Qt.CursorShape.CrossCursor
    answer = [(-5.3, True)]
    monkeypatch.setattr(QtWidgets.QInputDialog, "getDouble",
                        staticmethod(lambda *a, **k: answer[0]))
    win.btn_minima_add.click()
    assert len(win._minima_entries) == 1
    assert win._minima_entries[0]["pos"] == pytest.approx(-5.3, abs=0.1)
    assert len(win._minima_rows) == 1 and win._minima_entries[0]["depth"] > 0
    # En el mismo sitio: no lo duplica y lo dice.
    win.btn_minima_add.click()
    assert len(win._minima_entries) == 1
    assert "mm/s" in win.statusBar().currentMessage()
    answer[0] = (0.0, False)                        # cancelar: nada
    win.btn_minima_add.click()
    assert len(win._minima_entries) == 1
    win._exit_minima_edit()
    assert win.canvas.cursor().shape() != QtCore.Qt.CursorShape.CrossCursor


def test_propose_from_minima_builds_components(win):
    """Proponer desde mínimos curados configura componentes y simula."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.on_edit_minima(redetect=True)
    win.on_propose_from_minima()
    assert not win._minima_edit_mode          # se cierra la edición
    assert win._simulate_enabled
    active = [cp for cp in win.components_panels if cp.enabled.isChecked()]
    assert len(active) >= 1


def test_minima_multiplicity_adds_extra_components(win):
    """Marcar contribuciones extra añade más componentes que sin marcarlas."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.on_edit_minima(redetect=True)
    win.on_propose_from_minima()
    base = sum(cp.enabled.isChecked() for cp in win.components_panels)
    # Repite marcando todas las contribuciones como dobles.
    win.on_edit_minima(redetect=True)
    for k in range(len(win._minima_entries)):
        win._on_minima_row_changed(k, count=2)
    win.on_propose_from_minima()
    extra = sum(cp.enabled.isChecked() for cp in win.components_panels)
    assert extra > base


def test_propose_with_no_selection_warns_and_keeps_mode(win):
    """Si no hay mínimos marcados, avisa y no propone."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.on_edit_minima(redetect=True)
    for k in range(len(win._minima_entries)):
        win._on_minima_row_changed(k, included=False)
    win.on_propose_from_minima()
    # Sigue en modo edición (no se construyó propuesta).
    assert win._minima_edit_mode


def test_physical_preset_3_2_1_fixes_intensities(win):
    """Aplicar 3:2:1 fija int1=3, int2=2, int3=1 en componentes activas.

    Auditoría 2026-08-02: la versión anterior "simulaba el botón" escribiendo
    ella misma en los widgets y asertando sus propias escrituras (no ejecutaba
    ningún código de producto). Ahora invoca apply_preset_321().
    """
    cp = win.components_panels[0]
    cp.enabled.setChecked(True)
    cp.params["int1"].set_value(5.0); cp.params["int1"].set_fixed(False)
    cp.params["int2"].set_value(1.3); cp.params["int2"].set_fixed(False)
    win.apply_preset_321()
    assert cp.params["int1"].value() == 3.0 and cp.params["int1"].is_fixed()
    assert cp.params["int2"].value() == 2.0 and cp.params["int2"].is_fixed()
    assert cp.params["int3"].value() == 1.0 and cp.params["int3"].is_fixed()
    # y el preset de anchuras iguales
    cp.params["gamma2"].set_value(1.4); cp.params["gamma2"].set_fixed(False)
    win.apply_preset_equal_widths()
    assert cp.params["gamma2"].value() == 1.0 and cp.params["gamma2"].is_fixed()


def test_preset_ligar_delta_y_gamma_cubre_todos_los_componentes_activos(win):
    """«Ligar δ/Γ1» ata TODOS los componentes activos al 1, no solo el 2 y el 3."""
    assert len(win.components_panels) > 3
    activos = (2, 3, len(win.components_panels))
    for cp in win.components_panels:
        cp.enabled.setChecked(cp.idx == 1 or cp.idx in activos)
    win.constraints = [{"target": "s2_delta", "source": "s1_delta",
                        "factor": 2.0, "offset": 0.0}]
    win.apply_preset_tie("delta")
    win.apply_preset_tie("gamma1")
    for param in ("delta", "gamma1"):
        atados = {c["target"] for c in win.constraints if c["source"] == f"s1_{param}"}
        assert atados == {f"s{i}_{param}" for i in activos}
    # La restricción previa sobre s2_delta se sustituye, no se duplica.
    assert [c["factor"] for c in win.constraints if c["target"] == "s2_delta"] == [1.0]


def test_export_report_writes_markdown(win, tmp_path):
    """Exportar informe escribe un .md con secciones esperadas."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    out = tmp_path / "report.md"
    old = QtWidgets.QFileDialog.getSaveFileName
    QtWidgets.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (str(out), "Markdown (*.md)"))
    try:
        win.on_export_report()
    finally:
        QtWidgets.QFileDialog.getSaveFileName = old
    assert out.exists()
    content = out.read_text(encoding="utf-8")
    from mossbauer_i18n import tr
    assert "Mössbauer" in content and tr("rep.sec_components") in content


def test_informe_se_genera_en_todos_los_idiomas(win):
    """El informe completo y el reducido salen en el idioma activo.

    Estaban escritos en español fijo. Se comprueba que no queda ninguna clave
    sin traducir (``rep.*``) y que el inglés no arrastra palabras españolas.
    """
    import re
    from mossbauer_i18n import get_language, set_language, tr
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.on_fit()
    original = get_language()
    try:
        for lang in ("es", "en", "fr", "de", "pt", "ru", "ja", "ch"):
            set_language(lang)
            texto = "\n".join(win._build_report_lines() + win._build_short_report_lines())
            assert not re.search(r"\brep\.[a-z_]+", texto), lang
            # La sección de diagnóstico del residuo sale (estaba muerta).
            assert tr("rep.resid_diag") in texto and tr("rep.lag1") in texto, lang
            assert "\\|" not in texto, lang     # el PDF no entiende «\|» en tablas
            if lang == "en":
                for palabra in ("Parámetro", "Componente", "Calibración", "Línea base",
                                "fijo", "libre", "Glosario", "Fichero"):
                    assert palabra not in texto, palabra
    finally:
        set_language(original)


@pytest.mark.parametrize("modo", [1, 4])                  # P(BHF) 1D y P(BHF, ΔEQ) 2D
def test_informe_de_distribucion(win, tmp_path, modo):
    """En modo distribución el informe cuenta el ajuste de distribución
    (bondad, globales con σ, la distribución) y no los paneles discretos;
    los PDF llevan la figura de P o el mapa del resultado actual."""
    import re
    from mossbauer_i18n import get_language, set_language, tr
    win._load_file(DATA / "sintetico_dist_bhf_bimodal.adt")
    win._show_distribution_dialog = lambda r: None
    win.mode_combo.setCurrentIndex(modo)
    d = win.dist_panel
    if modo == 4:
        d.nbins.set_value(12)
        d.shape_combo.setCurrentIndex(d.shape_combo.findData("Gaussiana 2D"))
    else:
        d.nbins.set_value(30)
        d.gamma.set_fixed(False)
    win.on_fit()
    completo = "\n".join(win._build_report_lines())
    corto = "\n".join(win._build_short_report_lines())
    for texto in (completo, corto):
        assert "χ²ᵣ" in texto and "AIC" in texto
        assert tr("rep.globals_header") in texto
        assert tr("rep.sec_components") not in texto       # nada del discreto
        assert "s1_" not in texto
    assert tr("rep.dist_stats_header") in completo
    assert tr("rep.resid_diag") in completo
    if modo == 1:
        assert re.search(r"\| Γ \| [0-9.]+ mm/s \| ± [0-9.e-]+ \|", completo)
    win._render_pdf_report(tmp_path / "c.pdf", win._build_report_lines())
    win._render_short_pdf_report(tmp_path / "r.pdf")
    assert (tmp_path / "c.pdf").stat().st_size > 0 and (tmp_path / "r.pdf").stat().st_size > 0
    assert win._distribution_report_figure() is not None
    original = get_language()
    try:
        for lang in ("en", "ja"):
            set_language(lang)
            texto = "\n".join(win._build_report_lines() + win._build_short_report_lines())
            assert not re.search(r"\brep\.[a-z_]+", texto), lang
    finally:
        set_language(original)


def test_auto_fit_from_minima(win):
    """Auto-fit = init + fit; sobre α-Fe recupera BHF≈33."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    # Mete valores groseramente desviados
    cp = win.components_panels[0]
    cp.params["bhf"].set_value(20.0)
    cp.params["delta"].set_value(0.5)
    win.on_auto_fit_from_minima()
    bhf = cp.params["bhf"].value()
    assert abs(bhf - 33.0) < 1.0


def test_auto_fit_from_minima_magnetite_shared_lines(win):
    """Magnetita medida: el segundo sextete solo deja 3 mínimos propios
    (comparte las líneas interiores con el primero). Antes se emparejaban como
    un doblete centrado en −5.27 mm/s, fuera de las cotas de δ, y el ajuste ni
    arrancaba; ahora salen dos sextetes (sitios A y B)."""
    win._load_file(DATA / "Fe3O4.adt")
    win.last_fit_result = None
    win.on_auto_fit_from_minima()
    assert win.last_fit_result is not None
    on = [cp for cp in win.components_panels[:win.n_components_spin.value()]
          if cp.enabled.isChecked()]
    kinds = sorted(cp.type_combo.currentText() for cp in on)
    assert kinds == ["Sextete", "Sextete"]
    bhf = sorted(cp.params["bhf"].value() for cp in on)
    assert 45.5 < bhf[0] < 48.5 and 48.5 < bhf[1] < 50.5
    assert win.last_fit_result.stats["red_chi2"] < 2.0


def test_legend_follows_component_type_change(win):
    """Cambiar el tipo de una componente con las curvas ya dibujadas renombra
    su entrada de la leyenda. El refresco incremental del canvas (misma
    disposición) dejaba «Sextet 2» aunque ya fuera un doblete."""
    from mossbauer_i18n import tr
    win._load_file(DATA / "hematita_Fe2O3.adt")
    win.n_components_spin.setValue(2)
    win._simulate_enabled = True      # como al tocar un parámetro
    win._refresh_plot()

    def legend():
        lg = win.canvas.ax.get_legend()
        return [t.get_text() for t in lg.get_texts()] if lg is not None else []

    before = legend()
    assert any(t.endswith(" 2") for t in before)
    win.components_panels[1].type_combo.setCurrentText("Doblete")
    win._refresh_plot()
    after = legend()
    assert after != before
    assert tr("kind.Doblete", default="Doblete") + " 2" in after


def test_ai_summary_dialog_builds(win, monkeypatch):
    """AI summary construye un JSON con los picos detectados sin bloquear modal."""
    import json as _json
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    monkeypatch.setattr(
        QtWidgets.QDialog, "exec",
        lambda self_: QtWidgets.QDialog.Accepted)
    captured = {}
    orig_set = QtWidgets.QTextEdit.setPlainText
    monkeypatch.setattr(
        QtWidgets.QTextEdit, "setPlainText",
        lambda self_, s: (captured.setdefault("json", s), orig_set(self_, s))[1])
    win.on_ai_summary()
    # antes no había NINGUNA aserción (auditoría 2026-08-02)
    data = _json.loads(captured["json"])
    assert data["n_channels"] > 0
    assert data["detected_minima"], "sin mínimos detectados en alfa-Fe"
    assert {"v_mm_s", "depth", "fwhm_mm_s"} <= set(data["detected_minima"][0])


def test_recent_files_updates_on_load(win, monkeypatch):
    """Cargar un fichero añade su path a recent_files."""
    # No tocar settings.json real
    import mossbauer_qt as mq
    monkeypatch.setattr(mq.MossbauerQtWindow, "_save_settings", lambda self: None)
    win.recent_files = []
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    assert win.recent_files
    assert win.recent_files[0].endswith("hierro_metalico_alphaFe.adt")
    # Cargar otro lo pone al frente
    win._load_file(DATA / "hematita_Fe2O3.adt")
    assert win.recent_files[0].endswith("hematita_Fe2O3.adt")


def test_layout_presets_change_splitter_sizes(win):
    """Aplicar un preset cambia las proporciones del splitter principal.

    Nota: antes este test usaba nombres de preset INEXISTENTES ("Wide plot",
    "Balanced") y pasaba porque el bug de presets huérfanos los aceptaba
    dejando la ventana en blanco; ahora usa presets reales y el caso huérfano
    tiene su propio test de regresión.
    """
    win._apply_layout_preset("Tres columnas")
    sizes = win._main_splitter.sizes()
    assert sizes  # se aplicó algo
    assert win.layout_preset == "Tres columnas"
    win._apply_layout_preset("Compacto")
    assert win.layout_preset == "Compacto"


def test_login_dialog_cancel_returns_false(win, monkeypatch):
    """Si el usuario cierra el diálogo de login sin Ok, _login_dialog devuelve False."""
    # Fuerza credenciales vacías y simula cancelar el diálogo.
    import mossbauer_qt as mq
    monkeypatch.setattr(mq, "load_credentials", lambda: {})
    monkeypatch.setattr(
        QtWidgets.QDialog, "exec",
        lambda self_: QtWidgets.QDialog.Rejected)
    # Cliente dummy para no llamar al API real.
    class DummyClient:
        token = ""
    ok = win._login_dialog(DummyClient(), {})
    assert ok is False


def test_use_as_calibration_sets_info(win):
    """'Usar como calibración' guarda vmax/iso del estado actual."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    cp = win.components_panels[0]
    cp.params["delta"].set_value(-0.1092)
    QtWidgets.QMessageBox.information = staticmethod(lambda *a, **k: None)
    win._use_as_calibration_quick()
    assert win.calibration_info is not None
    assert abs(win.calibration_info["isomer_shift"] - (-0.1092)) < 1e-6
    assert win.calibration_info["source"] == "local"


def test_fixed_calibration_applied_on_counts_load(win):
    """Una calibración fijada se aplica al cargar datos sin calibración propia."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.calibration_info = {"source": "local", "calibration_sample": "alphaFe",
                            "velocity_calibrated": 9.876, "isomer_shift": -0.1}
    # Cargar otro espectro de cuentas (sin eje de velocidad propio).
    win._load_file(DATA / "magnetita_Fe3O4.adt")
    # La Vmax fijada se impone y la calibración no varía. Sin marca de patrón
    # es una calibración anterior a la v5.2.5, hecha con el patrón histórico:
    # se aplica convertida al patrón activo.
    # (el control de Vmax tiene 4 decimales)
    assert abs(float(win.calib.vmax.value()) - 9.876 * 0.999623) < 5.1e-5
    assert win.calibration_info["source"] == "local"
    assert abs(win.calibration_info["velocity_calibrated"] - 9.876) < 1e-6


def test_calibracion_y_patron_del_sextete(win):
    """La Vmax de una calibración depende del patrón con que se ajustó el α-Fe:
    se aplica tal cual con el mismo patrón y convertida con el otro, también
    al cambiar de patrón en el menú (y el IS de referencia igual)."""
    from core.constants import convert_vmax
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.calibration_info = {"source": "local", "calibration_sample": "alphaFe",
                            "velocity_calibrated": 12.0, "isomer_shift": -0.11,
                            "sextet_pattern": "normos"}
    win._load_file(DATA / "magnetita_Fe3O4.adt")
    assert abs(float(win.calib.vmax.value()) - 12.0) < 1e-9
    try:
        win.set_convention("sextet_pattern", "legacy", persist=False)
        esperado = convert_vmax(12.0, "normos", "legacy")
        assert abs(float(win.calib.vmax.value()) - esperado) < 5.1e-5   # 4 decimales
        assert abs(win.calibration_iso_ref() - (-0.11) * esperado / 12.0) < 1e-12
    finally:
        win.set_convention("sextet_pattern", "normos", persist=False)
    assert abs(float(win.calib.vmax.value()) - 12.0) < 1e-9
    # Una calibración nueva guarda el patrón activo.
    win._use_as_calibration_quick = getattr(win, "_use_as_calibration_quick")
    import PySide6.QtWidgets as _QtW
    _orig = _QtW.QMessageBox.information
    _QtW.QMessageBox.information = staticmethod(lambda *a, **k: None)
    try:
        win._use_as_calibration_quick()
    finally:
        _QtW.QMessageBox.information = _orig
    assert win.calibration_info["sextet_pattern"] == "normos"


def test_velocity_file_substitutes_fixed_calibration(win):
    """Un fichero con calibración propia (velocidad) sustituye la fijada."""
    from pathlib import Path as _P
    from types import SimpleNamespace
    import numpy as _np
    from core.spectrum_loading import OpenedSpectrum
    win.calibration_info = {"source": "local", "calibration_sample": "alphaFe",
                            "velocity_calibrated": 9.876, "isomer_shift": -0.1}
    opened = OpenedSpectrum(_P("otros/datos.csv"), SimpleNamespace(
        x_kind="velocity", x=_np.array([-11.5, 0.0, 11.5])))
    win._apply_calibration_on_load(opened)
    assert abs(float(win.calib.vmax.value()) - 11.5) < 1e-6
    assert win.calibration_info["source"] == "embedded"
    assert abs(win.calibration_info["velocity_calibrated"] - 11.5) < 1e-6
    # El IS de referencia se conserva al sustituir.
    assert abs(win.calibration_info["isomer_shift"] - (-0.1)) < 1e-6


def test_session_save_load_roundtrip_keeps_calibration(win, make_window, tmp_path):
    """Save→Load preserva calibration_info."""
    import json
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.calibration_info = {"source": "local", "calibration_sample": "X",
                             "velocity_calibrated": 12.0, "isomer_shift": -0.11}
    p = tmp_path / "s.json"
    p.write_text(json.dumps(win._session_payload(), default=str))
    win2 = make_window()
    win2._apply_session_payload(json.loads(p.read_text()))
    assert win2.calibration_info is not None
    assert win2.calibration_info["calibration_sample"] == "X"


def test_calibracion_web_legacy_se_convierte(win, tmp_path):
    """Una calibración que la web guardó con su ajuste antiguo llega marcada
    «legacy» y se aplica convertida al patrón activo."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win._apply_web_calibration_metadata(
        measurement={"id": 1, "calibration_id": 2},
        calibration={"id": 2, "velocity_calibrated": "12.012",
                     "isomer_shift": "-0.11", "sextet_pattern": "legacy"},
        calibration_path=None, debug=None)
    assert win.calibration_info["sextet_pattern"] == "legacy"
    assert abs(win.calib.vmax.value() - 12.012 * 0.999623) < 5.1e-5


def test_apply_web_calibration_metadata_sets_info_and_vmax(win, tmp_path):
    """La calibración web asociada actualiza la GUI y reescala el eje."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    calibration_file = tmp_path / "calibration.adt"
    calibration_file.write_text("dummy", encoding="utf-8")
    messages = []

    win._apply_web_calibration_metadata(
        measurement={"id": 1357, "calibration_id": 2468},
        calibration={
            "id": 2468,
            "sample": "alpha-Fe",
            "date": "2026-06-04",
            "velocity_calibrated": "11.966",
            "isomer_shift": "-0.1084",
        },
        calibration_path=calibration_file,
        debug=messages.append,
    )

    assert win.calibration_info is not None
    assert win.calibration_info["source"] == "web_api"
    assert win.calibration_info["medida_id"] == 1357
    assert win.calibration_info["calibration_id"] == 2468
    assert abs(float(win.calibration_info["velocity_calibrated"]) - 11.966) < 1e-6
    assert abs(float(win.calibration_info["isomer_shift"]) - (-0.1084)) < 1e-6
    assert win.calibration_info["calibration_file_name"] == "calibration.adt"
    # Las calibraciones de la web son VMAX de NORMOS: sin patrón en la API,
    # «normos», y se aplica tal cual.
    assert win.calibration_info["sextet_pattern"] == "normos"
    assert abs(win.calib.vmax.value() - 11.966) < 1e-6
    assert win.file.velocity is not None
    # El eje de velocidad recorta el primer y último canal (igual que la GUI Tk
    # modular), así que su máximo queda ~un canal por debajo de vmax. Se
    # comprueba que el eje se reconstruyó con el nuevo vmax con esa tolerancia.
    vmax_axis = float(max(abs(win.file.velocity)))
    channel = 2.0 * win.calib.vmax.value() / max(1, win.file.counts.size // 2 - 1)
    assert 0.0 <= win.calib.vmax.value() - vmax_axis < 1.5 * channel
    from mossbauer_i18n import tr
    prefijo = tr("web.calib_applied", id="", vmax="", iso="").split("id=")[0]
    assert any(msg.startswith(prefijo) for msg in messages)


def test_apply_web_calibration_metadata_handles_missing_isomer_shift(win):
    """El label no falla si la API no envía isomer_shift."""
    win._apply_web_calibration_metadata(
        calibration={"id": 1, "sample": "alpha-Fe", "velocity_calibrated": "12.0"},
    )

    assert win.calibration_info is not None
    assert win.calibration_info["isomer_shift"] is None
    assert "IS = —" in win.calib_label.text()


def test_bootstrap_returns_sigma_estimates(win):
    """Bootstrap MC con 5 réplicas devuelve un mensaje con σ(MC) por parámetro."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    cp = win.components_panels[0]
    cp.params["delta"].set_value(-0.11)
    cp.params["bhf"].set_value(33.0)
    cp.params["gamma1"].set_value(0.28)
    cp.params["depth"].set_value(0.013)
    # Override del input dialog para no bloquear (restaurado en finally:
    # antes quedaba fugado a todos los tests posteriores; auditoría 2026-08-02)
    _orig_getint = QtWidgets.QInputDialog.getInt
    QtWidgets.QInputDialog.getInt = staticmethod(lambda *a, **k: (5, True))
    captured = {}
    QtWidgets.QMessageBox.information = staticmethod(
        lambda *a, **k: captured.setdefault("msg", a[-1]))
    try:
        win.on_bootstrap()
    finally:
        QtWidgets.QInputDialog.getInt = _orig_getint
    assert "σ(MC)" in captured.get("msg", "")


def test_save_fit_writes_tsv(win, tmp_path):
    """Save fit exporta velocidad, datos, modelo y residuo en TSV."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    out = tmp_path / "fit.dat"
    # Bypass del diálogo de fichero
    old = QtWidgets.QFileDialog.getSaveFileName
    QtWidgets.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (str(out), "TSV (*.dat)"))
    try:
        win.on_save_fit()
    finally:
        QtWidgets.QFileDialog.getSaveFileName = old
    assert out.exists()
    content = out.read_text()
    # El fichero lleva líneas de cabecera comentadas (#); la línea de columnas
    # es la primera no comentada.
    col_line = next(l for l in content.splitlines() if not l.startswith("#"))
    assert "velocity_mm_s" in col_line and "data_norm" in col_line and "model" in col_line


def test_exportar_distribucion_y_guardar_ajuste_en_modo_distribucion(win, tmp_path, monkeypatch):
    """«Exportar distribución…» escribe P(x) con σ y un resumen en la cabecera;
    «Guardar ajuste…» en modo distribución exporta el modelo de la distribución
    (antes, el discreto de los paneles)."""
    import numpy as np
    win._load_file(DATA / "sintetico_dist_bhf_bimodal.adt")
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    win.mode_combo.setCurrentIndex(1)                     # P(BHF)
    _fix_dist_globals(win.dist_panel)
    win.dist_panel.nbins.set_value(30)
    win.on_fit()
    r = captured["r"]
    out = tmp_path / "dist.dat"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(out), "TSV (*.dat)")))
    assert win.act_export_distribution.isEnabled()
    win.act_export_distribution.trigger()
    lines = out.read_text(encoding="utf-8").splitlines()
    cabecera = [l for l in lines if l.startswith("#")]
    assert any("red_chi2=" in l and "aic=" in l for l in cabecera)
    assert any(l.startswith("# Γ = ") for l in cabecera)
    cols = next(l for l in lines if not l.startswith("#")).split("\t")
    assert cols == ["BHF_T", "P_normalized", "sigma_P", "weight"]
    datos = np.loadtxt(out, comments="#", skiprows=len(cabecera) + 1)
    assert datos.shape == (r.bhf_centers.size, 4)
    assert np.allclose(datos[:, 1], r.probability, rtol=1e-6)

    fit_out = tmp_path / "fit.dat"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(fit_out), "TSV (*.dat)")))
    win.on_save_fit()
    texto = fit_out.read_text(encoding="utf-8").splitlines()
    cols = next(l for l in texto if not l.startswith("#")).split("\t")
    filas = []
    for l in texto[texto.index("\t".join(cols)) + 1:]:
        if not l.strip() or l.startswith("#"):
            break
        filas.append([float(x) for x in l.split("\t")])
    modelo = np.asarray(filas)[:, cols.index("model")]
    assert np.allclose(modelo, r.fitted_curve, rtol=1e-6)
    assert "BHF_T\tP_normalized\tsigma_P\tweight" in texto


def test_qt_check_updates_uses_releaseinfo_without_tk_dict_bug(win, monkeypatch):
    """El actualizador Qt maneja ReleaseInfo (dataclass), no un dict de GitHub."""
    release = mq.ReleaseInfo(
        tag="v0.0.0", name="old", html_url="https://example.invalid/releases",
        body="", zipball_url="https://example.invalid/archive.zip", assets=[])
    monkeypatch.setattr(mq, "latest_release", lambda **kwargs: release)

    class ImmediateThread:
        def __init__(self, target, daemon=False):
            self.target = target
        def start(self):
            self.target()

    messages = []
    monkeypatch.setattr(mq.threading, "Thread", ImmediateThread)
    monkeypatch.setattr(
        QtWidgets.QMessageBox, "information",
        staticmethod(lambda *args, **kwargs: messages.append(args[2]) or QtWidgets.QMessageBox.Ok))

    win.on_check_updates()

    assert messages
    assert APP_VERSION in messages[0]  # versión presente en todos los idiomas


def test_qt_update_available_dialog_can_offer_release_download(win, monkeypatch):
    """Qt muestra una release nueva con cuerpo largo y permite cancelar sin lanzar."""
    release = mq.ReleaseInfo(
        tag="v999.0.0", name="future", html_url="https://example.invalid/releases",
        body="Notas de prueba", zipball_url="https://example.invalid/archive.zip", assets=[])
    monkeypatch.setattr(mq.QtWidgets.QDialog, "exec", lambda self: QtWidgets.QDialog.Rejected)
    opened = []
    monkeypatch.setattr(mq.webbrowser, "open", lambda url: opened.append(url))
    monkeypatch.setattr(
        QtWidgets.QMessageBox, "question",
        staticmethod(lambda *args, **kwargs: QtWidgets.QMessageBox.No))

    win._show_update_available_dialog(release, "solo estables", verify_checksum=True)

    assert opened == []


def test_qt_update_without_package_for_this_install_opens_release_page(win, monkeypatch):
    """Una instalación sin paquete propio (p. ej. la carpeta en ZIP de la v5.3.0)
    no descarga nada: abre la página de la release."""
    import gui.updates as gu
    release = mq.ReleaseInfo(
        tag="v999.0.0", name="future", html_url="https://example.invalid/rel",
        body="", zipball_url="", assets=[])
    monkeypatch.setattr(mq.QtWidgets.QDialog, "exec", lambda self: QtWidgets.QDialog.Accepted)
    monkeypatch.setattr(gu, "install_kind", lambda: "frozen-other")
    opened, downloads = [], []
    monkeypatch.setattr(mq.webbrowser, "open", lambda url: opened.append(url))
    monkeypatch.setattr(win, "_download_update_in_background",
                        lambda *a, **k: downloads.append(a))

    win._show_update_available_dialog(release, "solo estables", verify_checksum=True)

    assert opened == ["https://example.invalid/rel"]
    assert downloads == []


@pytest.mark.parametrize("closed", [True, False])
def test_qt_portable_update_replaces_exe_and_restarts(win, monkeypatch, tmp_path, closed):
    """El .exe portable / AppImage se sustituye y, si la ventana se cierra, se
    abre la versión nueva; si se cancela el cierre, queda para el próximo arranque."""
    import gui.updates as gu
    monkeypatch.setattr(QtWidgets.QMessageBox, "question",
                        staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes))
    current = tmp_path / "Fitbauer.exe"
    replaced, launched, quits = [], [], []
    monkeypatch.setattr(gu, "current_executable", lambda kind: current)
    monkeypatch.setattr(gu, "replace_executable",
                        lambda new, cur: replaced.append((new, cur)) or cur)
    monkeypatch.setattr(gu, "launch_detached", lambda args: launched.append(args))
    monkeypatch.setattr(gu.QtWidgets.QApplication, "quit", staticmethod(lambda: quits.append(1)))
    monkeypatch.setattr(win, "_close_for_update", lambda: closed)

    new = tmp_path / "Fitbauer-v999.0.0-windows-x64.exe"
    win._finish_downloaded_update(new, True, True, kind=gu.INSTALL_WINDOWS_PORTABLE)

    assert replaced == [(new, current)]
    assert launched == ([[str(current)]] if closed else [])
    assert quits == ([1] if closed else [])


def test_qt_windows_setup_update_runs_installer_after_closing(win, monkeypatch, tmp_path):
    import gui.updates as gu
    monkeypatch.setattr(QtWidgets.QMessageBox, "question",
                        staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes))
    order = []
    monkeypatch.setattr(win, "_close_for_update", lambda: order.append("close") or True)
    monkeypatch.setattr(gu, "launch_windows_setup", lambda p: order.append(("setup", p)))
    monkeypatch.setattr(gu.QtWidgets.QApplication, "quit", staticmethod(lambda: order.append("quit")))
    setup = tmp_path / "Fitbauer-v999.0.0-windows-x64-setup.exe"

    win._finish_downloaded_update(setup, True, True, kind=gu.INSTALL_WINDOWS_SETUP)

    assert order == ["close", ("setup", setup), "quit"]
def test_qt_distribution_range_limits_follow_mode(win):
    """Qt también ajusta límites de P(BHF) frente a P(ΔEQ)."""
    win.mode_combo.setCurrentIndex(1)
    # El borde inferior admite medio paso por debajo de 0: una malla importada
    # de NORMOS pone el centro del primer bin en su primer nodo (BHF = 0).
    assert win.dist_panel.bmin.spin.minimum() == -10.0
    assert win.dist_panel.bmin.spin.maximum() == 60.0
    assert win.dist_panel.bmax.spin.minimum() == -10.0
    assert win.dist_panel.bmax.spin.maximum() == 60.0

    win.dist_panel.bmin.set_value(10.0)
    win.dist_panel.bmax.set_value(50.0)
    win.mode_combo.setCurrentIndex(2)

    assert win.dist_panel.bmin.spin.minimum() == -2.0
    assert win.dist_panel.bmin.spin.maximum() == 7.0
    assert win.dist_panel.bmax.spin.minimum() == -2.0
    assert win.dist_panel.bmax.spin.maximum() == 7.0
    # Cada variable tiene su malla: P(ΔEQ) arranca en 0–3 mm/s y al volver a
    # P(BHF) se recupera 10–50 T (antes quedaba recortada a 7–7).
    assert win.dist_panel.bmin.value() == 0.0
    assert win.dist_panel.bmax.value() == 3.0
    win.dist_panel.bmax.set_value(4.0)
    win.mode_combo.setCurrentIndex(3)                     # P(IS): −1…2 mm/s
    assert (win.dist_panel.bmin.value(), win.dist_panel.bmax.value()) == (-1.0, 2.0)
    win.mode_combo.setCurrentIndex(1)
    assert (win.dist_panel.bmin.value(), win.dist_panel.bmax.value()) == (10.0, 50.0)
    win.mode_combo.setCurrentIndex(2)
    assert win.dist_panel.bmax.value() == 4.0
    # Junto a BHF, el eje ΔEQ del 2D admite valores negativos (2ε con signo).
    win.mode_combo.setCurrentIndex(4)
    assert win.dist_panel.qmin.spin.minimum() < 0.0
    assert win.dist_panel.qmin.value() == -1.0


def test_qt_distribution_2d_mode_is_exposed_and_persisted(win):
    """La opción P(BHF, ΔEQ) 2D aparece en el desplegable principal y en sesiones."""
    mode_items = [win.mode_combo.itemText(i) for i in range(win.mode_combo.count())]
    assert any("2D" in item and "BHF" in item for item in mode_items)
    assert any("P(IS)" in item for item in mode_items)
    assert any("IS" in item and "ΔEQ" in item for item in mode_items)

    win.mode_combo.setCurrentIndex(4)
    assert win.is_distribution_mode
    assert win.dist_panel.shape == "2D"
    # En 2D el combo ofrece las formas 2D: histograma regularizado («2D») y
    # las gaussianas bivariantes.
    shape_items = [win.dist_panel.shape_combo.itemData(i)
                   for i in range(win.dist_panel.shape_combo.count())]
    assert shape_items == ["2D", "Gaussiana 2D", "VBF 2D"]
    assert win.dist_panel.shape_combo.isEnabled()
    assert not win.dist_panel.qmin.isHidden()
    assert not win.dist_panel.quad.isEnabled()

    payload = win._session_payload()
    assert payload["model_state"]["dist_shape"] == "2D"
    assert payload["model_state"]["dist_variable"] == "BHF-ΔEQ"

    win.mode_combo.setCurrentIndex(0)
    win.dist_panel.shape_combo.setCurrentIndex(win.dist_panel.shape_combo.findData("Histograma"))
    win._apply_session_payload(payload)
    assert win.mode_combo.currentIndex() == 4
    assert win.dist_panel.shape == "2D"

    win.mode_combo.setCurrentIndex(5)
    assert win.dist_pair == ("delta", "quad")
    assert win._session_payload()["model_state"]["dist_variable"] == "IS-ΔEQ"


def test_formas_2d_gaussiana_y_vbf_en_el_panel(win):
    """En 2D se puede elegir Gaussiana/VBF: sin α y con nº de gaussianas en VBF."""
    d = win.dist_panel
    win.mode_combo.setCurrentIndex(1)                     # P(BHF)
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("Gaussiana"))
    win.mode_combo.setCurrentIndex(4)                     # P(BHF, ΔEQ) 2D
    assert d.shape == "Gaussiana 2D"                      # forma equivalente
    assert d.log_alpha_q.isHidden() and not d.log_alpha.isEnabled()
    assert d._vbf_row_widget.isHidden()
    assert not d.qmin.isHidden()
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("VBF 2D"))
    assert not d._vbf_row_widget.isHidden()
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("2D"))
    assert not d.log_alpha_q.isHidden() and d.log_alpha.isEnabled()
    from mossbauer_i18n import tr
    assert d.shape_combo.currentText() == tr("shape.Histograma")  # «2D» se rotula Histograma
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("VBF 2D"))
    win.mode_combo.setCurrentIndex(1)                     # de vuelta a 1D
    assert d.shape == "VBF"



def test_limites_sigma_gaussianas_en_el_panel(win):
    """σ mín/máx: solo con Gaussiana/VBF, par Y solo en 2D, unidades del eje y
    vuelta a «auto» al cambiar la variable."""
    from mossbauer_i18n import tr
    d = win.dist_panel
    win.mode_combo.setCurrentIndex(1)                     # P(BHF)
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("Histograma"))
    assert not d._vbf_sigma_box.isVisibleTo(d)
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("VBF"))
    assert d._vbf_sigma_box.isVisibleTo(d)
    assert d.vbf_sigma_min.isVisibleTo(d) and not d.vbf_sigma_min_y.isVisibleTo(d)
    assert d.vbf_sigma_min.label.text() == tr("slider.dist_vbf_sigma_min",
                                              var=d._VAR_SHORT["bhf"], unit="T")
    assert d.vbf_sigma_min.spin.specialValueText() == tr("bhf.vbf_sigma_auto")
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("Gaussiana"))
    assert d._vbf_sigma_box.isVisibleTo(d)
    d.vbf_sigma_min.set_value(1.0)
    d.vbf_sigma_max.set_value(4.0)
    st = d.to_view_state(variable=win.dist_variable)
    assert (st.vbf_sigma_min, st.vbf_sigma_max) == (1.0, 4.0)
    win.mode_combo.setCurrentIndex(4)                     # P(BHF, ΔEQ) 2D
    assert d.vbf_sigma_min_y.isVisibleTo(d) and d.vbf_sigma_max_y.isVisibleTo(d)
    assert "mm/s" in d.vbf_sigma_min_y.label.text()
    assert d.vbf_sigma_min.value() == 1.0                 # el eje X sigue siendo BHF
    win.mode_combo.setCurrentIndex(2)                     # P(ΔEQ): otra variable
    assert d.vbf_sigma_min.value() == 0.0 and d.vbf_sigma_max.value() == 0.0
    assert "mm/s" in d.vbf_sigma_min.label.text()


def test_limites_sigma_llegan_al_ajuste_y_a_la_sesion(win, make_window, monkeypatch):
    """Las cotas σ llegan al motor, se validan antes de ajustar y viajan en la sesión."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    win.mode_combo.setCurrentIndex(1)
    d = win.dist_panel
    _fix_dist_globals(d)
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("VBF"))
    d.vbf_ncomp.setValue(2)
    # máx ≤ mín: aviso y sin ajuste.
    avisos = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning",
                        lambda *a, **k: avisos.append(a))
    d.vbf_sigma_min.set_value(3.0)
    d.vbf_sigma_max.set_value(2.0)
    win.on_fit()
    assert avisos and "r" not in captured
    d.vbf_sigma_min.set_value(0.5)
    d.vbf_sigma_max.set_value(2.0)
    win.on_fit()
    r = captured["r"]
    assert r.vbf_sigma_bounds == (0.5, 2.0)
    assert all(0.5 - 1e-9 <= c[2] <= 2.0 + 1e-9 for c in r.vbf_components)

    payload = win._session_payload()
    win2 = make_window()
    win2._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win2._apply_session_payload(payload)
    d2 = win2.dist_panel
    assert d2.shape == "VBF"
    assert d2.vbf_sigma_min.value() == pytest.approx(0.5)
    assert d2.vbf_sigma_max.value() == pytest.approx(2.0)

def test_aviso_is_deq_2d_con_dobletes(win):
    d = win.dist_panel
    win.mode_combo.setCurrentIndex(5)                     # P(IS, ΔEQ) 2D
    assert d.var_warning.isVisibleTo(d)
    assert "δ ± ΔEQ/2" in d.var_warning.text()
    win.mode_combo.setCurrentIndex(4)                     # P(BHF, ΔEQ): identificable
    assert not d.var_warning.isVisibleTo(d)


@pytest.mark.parametrize("loc", ["es", "en", "fr", "de", "pt", "ru", "ja", "ch"])
def test_capitulo_de_avisos_con_sus_anclas(loc):
    """Cada aviso del panel enlaza a un ancla del mismo capítulo en todos los idiomas."""
    from gui.distribution_panel import WARNINGS_HELP_CHAPTER
    from gui.help import HelpMixin
    from mossbauer_help import get_help_groups, get_help_sections

    grupo, _, pos = WARNINGS_HELP_CHAPTER.partition(".")
    indices = [i for i, g in enumerate(get_help_groups(loc)) if g == grupo]
    _title, _heading, content = get_help_sections(lang=loc)[indices[int(pos)]]
    html_doc = HelpMixin._help_format_content(content)
    for anchor in ("is-gamma", "quad-gamma", "quad-field", "is-quad-doublets", "thin-absorber"):
        assert f"<a name='{anchor}'></a>" in html_doc, (loc, anchor)
    assert "[[#" not in html_doc



@pytest.mark.parametrize("loc", ["es", "en", "fr", "de", "pt", "ru", "ja", "ch"])
def test_ayuda_de_limites_sigma_con_su_ancla(loc):
    """La ayuda de σ mín/máx (clic derecho en el control) llega a su sección."""
    from gui.distribution_panel import VBF_SIGMA_HELP
    from gui.help import HelpMixin
    from mossbauer_help import get_help_groups, get_help_sections

    capitulo, _, ancla = VBF_SIGMA_HELP.partition("#")
    grupo, _, pos = capitulo.partition(".")
    indices = [i for i, g in enumerate(get_help_groups(loc)) if g == grupo]
    _title, _heading, content = get_help_sections(lang=loc)[indices[int(pos)]]
    html_doc = HelpMixin._help_format_content(content)
    assert f"<a name='{ancla}'></a>" in html_doc, loc
    assert "--vbf-sigma-min" in content

def test_el_aviso_enlaza_a_su_explicacion(win, app):
    """«Más información…» en el aviso abre la ayuda en la sección del aviso."""
    from PySide6 import QtCore

    from gui.distribution_panel import WARNINGS_HELP_CHAPTER
    from mossbauer_help import get_help_groups
    from mossbauer_i18n import get_language

    d = win.dist_panel
    win.mode_combo.setCurrentIndex(5)                     # P(IS, ΔEQ) 2D
    assert d.warning_anchor == "is-quad-doublets"
    href = f"{WARNINGS_HELP_CHAPTER}#is-quad-doublets"
    assert f"href='{href}'" in d.var_warning.text()

    d.var_warning.linkActivated.emit(href)
    app.processEvents()
    assert win._help_dialog is not None
    grupo, _, pos = WARNINGS_HELP_CHAPTER.partition(".")
    esperado = [i for i, g in enumerate(get_help_groups(get_language())) if g == grupo][int(pos)]
    assert win._help_tree.currentItem().data(0, QtCore.Qt.UserRole) == esperado
    # El texto baja hasta la sección (la última del capítulo).
    assert win._help_text.verticalScrollBar().value() > 0

    win.mode_combo.setCurrentIndex(3)                     # P(IS)
    d.gamma.set_fixed(False)
    d._sync_warning()
    assert d.warning_anchor == "is-gamma"
    win.mode_combo.setCurrentIndex(2)                     # P(ΔEQ) con dobletes
    d.gamma.set_fixed(False)
    d._sync_warning()
    assert d.warning_anchor == "quad-gamma"
    d.gamma.set_fixed(True)
    d._sync_warning()
    assert d.warning_anchor is None
    d.field_enabled.setChecked(True)                      # sextetes: Γ se separa
    d.fixed_bhf.set_value(30.0)
    d.gamma.set_fixed(False)
    d._sync_warning()
    assert d.warning_anchor == "quad-field"
    d.field_enabled.setChecked(False)
    win._help_dialog.close()
    app.processEvents()


def test_aviso_de_absorbente_grueso_en_distribucion(win):
    """La distribución supone absorbente delgado: el panel lo avisa si no lo es."""
    d = win.dist_panel
    win.mode_combo.setCurrentIndex(1)                     # P(BHF)
    combo = win.calib.absorber_combo
    combo.setCurrentIndex(combo.findData("thin"))
    assert d.warning_anchor is None
    for model in ("thickness", "transmission"):
        combo.setCurrentIndex(combo.findData(model))
        assert d.warning_anchor == "thin-absorber"
        assert d.var_warning.isVisibleTo(d)
    combo.setCurrentIndex(combo.findData("thin"))
    assert d.warning_anchor is None
    assert not d.var_warning.isVisibleTo(d)


def test_ajuste_gaussiana_2d_desde_la_gui(win):
    import numpy as np
    win._load_file(DATA / "magnetita_Fe3O4.adt")
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    win.mode_combo.setCurrentIndex(4)
    d = win.dist_panel
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("VBF 2D"))
    d.vbf_ncomp.setValue(2)
    d.qbins.set_value(9)
    d.nbins.set_value(25)
    win.on_fit()
    res = win.runtime_results.distribution_result
    assert res.shape == "VBF 2D" and len(res.vbf2d_components) == 2
    assert np.asarray(res.probability).ndim == 2
    assert win.canvas.last_render.get("dist_map_2d") is res
    report = "\n".join(win._distribution_report_lines())
    from mossbauer_i18n import tr
    assert tr("rep.g2d_header") in report and "α (" not in report
    payload = win._session_payload()
    assert payload["model_state"]["dist_shape"] == "VBF 2D"
    win.mode_combo.setCurrentIndex(0)
    win._apply_session_payload(payload)
    assert win.mode_combo.currentIndex() == 4 and d.shape == "VBF 2D"


def test_panel_distribucion_rotula_la_variable_activa(win):
    """Título, α y lista de formas siguen al modo: antes ponía siempre
    «Distribución BHF» y «log10 α BHF», y en 1D se podía elegir la forma 2D."""
    d = win.dist_panel
    win.mode_combo.setCurrentIndex(3)                     # P(IS)
    assert "P(IS)" in d.title()
    assert "BHF" not in d.log_alpha.label.text()
    assert "IS" in d.bmin.label.text()
    shapes = [d.shape_combo.itemData(i) for i in range(d.shape_combo.count())]
    assert "2D" not in shapes and d.shape_combo.isEnabled()
    win.mode_combo.setCurrentIndex(2)                     # P(ΔEQ)
    assert "P(ΔEQ)" in d.title()
    if win._using_tabs:
        assert "P(ΔEQ)" in win.comp_tabs.tabText(0)
    win.mode_combo.setCurrentIndex(5)                     # P(IS, ΔEQ) 2D
    assert "P(IS, ΔEQ)" in d.title()
    assert d.log_alpha.label.text().endswith("IS")
    assert d.log_alpha_q.label.text().endswith("ΔEQ")
    win.mode_combo.setCurrentIndex(3)                     # de vuelta a 1D
    assert d.shape == "Histograma"


def test_pdeq_y_pis_usan_dobletes_y_el_campo_es_opcion_avanzada(win, make_window):
    """P(ΔEQ)/P(IS) dibujaban sextetes: el kernel usaba «BHF fijo» = 33 T."""
    import numpy as np
    d = win.dist_panel
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.mode_combo.setCurrentIndex(3)                     # P(IS)
    st = d.to_view_state(variable=win.dist_variable)
    assert st.kernel_bhf == 0.0
    assert d.field_enabled.isHidden() and d.fixed_bhf.isHidden()
    assert not d.delta.isEnabled()                        # δ es la variable
    assert d._kernel_box.isHidden()                       # física del kernel: solo P(BHF)
    assert d.delta_slope.isHidden() and not d.quad_slope.isHidden()
    # Aviso de Γ libre, que desaparece al fijar Γ.
    assert not d.var_warning.isHidden()
    d.gamma.set_fixed(True)
    assert d.var_warning.isHidden()

    win.mode_combo.setCurrentIndex(2)                     # P(ΔEQ)
    assert not d.field_enabled.isHidden() and not d.field_enabled.isChecked()
    assert d.fixed_bhf.isHidden()
    assert d.to_view_state(variable=win.dist_variable).kernel_bhf == 0.0
    assert not d.delta_slope.isHidden() and d.quad_slope.isHidden()
    assert "ΔEQ" in d.delta_slope.label.text()
    d.field_enabled.setChecked(True)
    d.fixed_bhf.spin.setValue(5.0)                        # como al teclearlo
    assert not d.fixed_bhf.isHidden()
    assert d.to_view_state(variable=win.dist_variable).kernel_bhf == 5.0
    assert not d.var_warning.isHidden()                   # aviso de 1er orden

    # El ajuste usa dobletes: el modelo no tiene absorción en ±5 mm/s.
    d.field_enabled.setChecked(False)
    _fix_dist_globals(d)
    win._show_distribution_dialog = lambda r: None
    win.on_fit()
    r = win.runtime_results.distribution_result
    v = win.file.velocity
    outer = np.abs(v) > 4.0
    assert np.ptp(r.fitted_curve[outer] - (r.baseline + r.slope * v[outer])) < 1e-3

    # La opción viaja en la sesión; las antiguas con BHF > 0 la activan.
    d.field_enabled.setChecked(True)
    payload = win._session_payload()
    assert payload["model_state"]["dist_field_enabled"] is True
    win2 = make_window()
    win2._apply_session_payload(payload)
    assert win2.dist_panel.field_enabled.isChecked()
    legacy = dict(payload)
    legacy["model_state"] = {k: v for k, v in payload["model_state"].items()
                             if k != "dist_field_enabled"}
    legacy["model_state"]["dist_fixed_bhf"] = 33.0
    win3 = make_window()
    win3._apply_session_payload(legacy)
    assert win3.dist_panel.field_enabled.isChecked()


def test_pbhf_oculta_campo_y_muestra_kernel(win):
    d = win.dist_panel
    win.mode_combo.setCurrentIndex(1)
    assert d.field_enabled.isHidden() and d.fixed_bhf.isHidden()
    assert not d._kernel_box.isHidden()
    assert not d.delta_slope.isHidden() and not d.quad_slope.isHidden()
    assert "T⁻¹" in d.delta_slope.label.text()
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("VBF"))
    assert d._kernel_box.isHidden()


def test_binomial_de_vecinos_en_la_gui(win, make_window):
    """La forma Binomial usa vecinos/concentración/inicio/paso (NORMOS DISTRI=3)."""
    import numpy as np
    d = win.dist_panel
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.mode_combo.setCurrentIndex(1)
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("Binomial"))
    assert not d._binom_box.isHidden()
    assert d.bmin.isHidden() and d.nbins.isHidden()      # la malla no se usa
    assert d.binom_neighbors.value() == 12
    assert d.binom_conc.is_fixed()                       # CONC es dato
    assert "T" in d.binom_start.label.text()
    _fix_dist_globals(d)
    d.binom_conc.set_value(5.0)
    d.binom_start.set_value(33.0)
    d.binom_step.set_value(-2.0)
    win._show_distribution_dialog = lambda r: None
    win.on_fit()
    r = win.runtime_results.distribution_result
    assert r.shape == "Binomial" and r.binomial_n == 12
    assert r.fitted_dist_p == pytest.approx(0.05)
    assert d.binom_start.value() == pytest.approx(r.binomial_start, abs=1e-3)
    # α-Fe puro: casi todo el peso en la configuración sin vecinos, a ~33 T.
    assert r.bhf_centers[np.argmax(r.probability)] == pytest.approx(33.0, abs=1.0)

    payload = win._session_payload()
    assert payload["model_state"]["dist_binom_conc"] == pytest.approx(5.0)
    win2 = make_window()
    win2._apply_session_payload(payload)
    assert win2.dist_panel.shape == "Binomial"
    assert win2.dist_panel.binom_start.value() == pytest.approx(r.binomial_start, abs=1e-3)
    assert win2.dist_panel.binom_conc.is_fixed()

    win.mode_combo.setCurrentIndex(2)                    # P(ΔEQ): mm/s
    assert "mm/s" in d.binom_start.label.text()


# ── Regresión: restauración de tipo Relajacion en sesión ─────────────────────

def test_session_roundtrip_preserves_relajacion_type(win):
    """Guardar y cargar una sesión con tipo Relajacion recupera el tipo correctamente.

    Regresión: session_io.py filtraba ki in ('Sextete','Doblete','Singlete'),
    descartando silenciosamente Relajacion/BlumeTjon/NeelSize.
    """
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    cp = win.components_panels[0]
    cp.type_combo.setCurrentText("Relajacion")
    assert cp.kind == "Relajacion"

    payload = win._session_payload()
    assert payload["model_state"]["component_kind"]["1"] == "Relajacion"

    # Restablecer a Sextete y volver a aplicar
    cp.type_combo.setCurrentText("Sextete")
    win._apply_session_payload(payload)
    assert win.components_panels[0].kind == "Relajacion"


def test_session_roundtrip_preserves_blume_tjon_and_neel_size(win):
    """BlumeTjon y NeelSize también se restauran tras save+load."""
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")

    for tipo in ("BlumeTjon", "NeelSize"):
        win.components_panels[0].type_combo.setCurrentText(tipo)
        payload = win._session_payload()
        win.components_panels[0].type_combo.setCurrentText("Sextete")
        win._apply_session_payload(payload)
        assert win.components_panels[0].kind == tipo, f"Tipo {tipo} no se restauró"


# ── Regresión: validación acepta los nuevos tipos de componente ───────────────

def test_validate_fit_state_accepts_all_component_kinds():
    """validate_fit_state no debe reportar error para ningún tipo de componente válido.

    Regresión: la whitelist solo tenía Sextete/Doblete/Singlete.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from core.fit_engine import Component, FitState
    from core.params import COMPONENT_KINDS
    from core.validation import validate_fit_state
    import numpy as np

    v = np.linspace(-6, 6, 512)
    y = np.ones(512)
    for kind in COMPONENT_KINDS:
        state = FitState(
            velocity=v, y_data=y, sigma_data=np.ones(512),
            values={"baseline": 1.0}, fixed={}, bounds={},
            components=[Component(idx=1, enabled=True, kind=kind)],
            constraints=[], line_profile="Lorentziana",
        )
        issues = validate_fit_state(state)
        kind_issues = [i for i in issues if i.key == "s1_kind"]
        assert not kind_issues, f"validate_fit_state rechaza tipo válido {kind!r}"


# ── Botón Cancelar del diálogo de progreso ────────────────────────────────────

def test_cancel_button_aborts_fit_silently(win):
    """Pulsar Cancelar durante un ajuste aborta sin mostrar error y devuelve None.

    _run_with_fit_progress captura FitCancelledError en silencio y devuelve None.
    """
    from gui.fit_workflow import FitCancelledError
    from unittest.mock import patch

    errors = []
    with patch("PySide6.QtWidgets.QMessageBox.critical",
               side_effect=lambda *a, **kw: errors.append(a)):
        result = win._run_with_fit_progress(
            "Test", "Trabajando…",
            lambda upd: (_ for _ in ()).throw(FitCancelledError()),
        )

    assert result is None, "Debe devolver None al cancelar"
    assert not errors, "No debe mostrar QMessageBox de error al cancelar"


def test_progress_dialog_has_cancel_button(win):
    """El diálogo de progreso contiene un botón con el texto de cancelar."""
    from PySide6.QtWidgets import QPushButton

    _dlg, _update, close = win._open_progress_dialog("Test", "Trabajando…")
    try:
        btns = _dlg.findChildren(QPushButton)
        assert any(b.objectName() == "btn_cancel_fit" for b in btns), \
            "No se encontró el botón Cancelar en el diálogo de progreso"
    finally:
        close()


# ── Reflow del panel de componentes según el tipo ─────────────────────────────

def _placed_in_grid(panel):
    """{name: (row, col)} de los controles colocados y no ocultos."""
    g = panel.params_grid
    out = {}
    for name, ctl in panel.params.items():
        idx = g.indexOf(ctl)
        if idx >= 0 and not ctl.isHidden():
            r, c, _rs, _cs = g.getItemPosition(idx)
            out[name] = (r, c)
    return out


def test_component_panel_reflow_has_no_gaps_per_kind(win):
    """Para cada tipo, las columnas del grid se llenan sin huecos."""
    cp = win.components_panels[0]
    for kind in ("Sextete", "Doblete", "Singlete", "Relajacion", "BlumeTjon", "NeelSize"):
        cp.type_combo.setCurrentText(kind)
        placed = _placed_in_grid(cp)
        for col in (0, 1):
            rows = sorted(r for _, (r, c) in placed.items() if c == col)
            assert rows == list(range(len(rows))), \
                f"{kind} col{col} tiene huecos: filas {rows}"


def test_neelsize_hides_texture_beta_and_shows_neel_params(win):
    """NeelSize oculta textura/β y muestra los parámetros Néel agrupados."""
    cp = win.components_panels[0]
    cp.type_combo.setCurrentText("NeelSize")
    placed = _placed_in_grid(cp)
    assert "texture" not in placed and "beta" not in placed
    for p in ("neel_mean_d_nm", "neel_sigma", "neel_bins",
              "neel_temp_k", "neel_log10_keff", "neel_log10_tau0"):
        assert p in placed, f"falta {p} en NeelSize"
    # El bloque de tamaño aparece antes que el de dinámica en la columna derecha.
    assert placed["neel_mean_d_nm"][0] < placed["neel_temp_k"][0]


def test_doblete_hides_bhf_and_gamma3(win):
    """Un doblete no muestra BHF ni Γ3 (no greado: oculto)."""
    cp = win.components_panels[0]
    cp.type_combo.setCurrentText("Doblete")
    placed = _placed_in_grid(cp)
    assert "bhf" not in placed and "gamma3" not in placed
    assert "delta" in placed and "quad" in placed


def test_btn_show_map_lifecycle(win):
    """btn_show_map: oculto por defecto, visible tras ajuste 2D, oculto al cambiar modo."""
    import numpy as np

    # Antes de cualquier ajuste el botón debe estar oculto.
    # isHidden() refleja el estado explícito (setVisible) sin requerir que la
    # ventana principal esté mostrada (isVisible() requeriría win.show()).
    assert win.dist_panel.btn_show_map.isHidden()

    # Simular que se completa un ajuste 2D registrando un resultado falso.
    win._load_file(DATA / "magnetita_Fe3O4.adt")
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    win.mode_combo.setCurrentIndex(4)
    if hasattr(win.dist_panel, "qbins"):
        win.dist_panel.qbins.set_value(9)
    if hasattr(win.dist_panel, "nbins"):
        win.dist_panel.nbins.set_value(15)
    win.on_fit()
    res = win.runtime_results.distribution_result
    assert np.asarray(res.probability).ndim == 2
    # Tras el ajuste 2D el botón no debe estar oculto.
    assert not win.dist_panel.btn_show_map.isHidden()

    # Pulsar el botón reabre el diálogo (interceptado con lambda).
    reopened = {}
    win._show_distribution_dialog = lambda r: reopened.setdefault("r", r)
    win.dist_panel.btn_show_map.click()
    assert "r" in reopened, "btn_show_map no llamó a _show_distribution_dialog"

    # Cambiar a un modo no-2D debe ocultar el botón.
    win.mode_combo.setCurrentIndex(0)
    assert win.dist_panel.btn_show_map.isHidden()


def test_lorentzian_gamma_zero_returns_finite(win):
    """lorentzian con gamma=0 no produce NaN ni inf (guard 1e-9)."""
    import numpy as np
    from core.physics import lorentzian
    v = np.linspace(-5, 5, 100)
    result = lorentzian(v, center=0.0, gamma=0.0)
    assert np.all(np.isfinite(result)), "lorentzian(gamma=0) produce NaN/inf"
    assert float(result.max()) <= 1.0 + 1e-9


def test_sine_drive_toggle_changes_axis_size(win, tmp_path):
    """Cambiar a drive senoidal recarga los datos sin doblar (N canales)."""
    import numpy as np
    from core.folding import sine_velocity_axis
    from core.physics import total_model
    N, vmax = 512, 11.0
    v = sine_velocity_axis(N, vmax, 0.0)
    t = total_model(v, 1.0, 0.0,
                    [("Sextete", np.array([0., 0., 33., 0.3, 1., 1., 0.3, 3., 2., 1.]))])
    counts = np.maximum(t, 0.0) * 20000.0
    fp = tmp_path / "sine.adt"
    fp.write_text("\n".join(str(int(c)) for c in counts), encoding="utf-8")
    # Triangular por defecto → doblado (~254).
    win._load_file(fp)
    assert win.file.velocity.size < N
    # Cambiar a senoidal → sin doblar (N).
    win.calib.set_drive_form("sine")
    win._on_drive_form_changed()
    assert win.file.velocity.size == N
    assert abs(win.file.center - N / 4) < 6.0
    win._simulate_enabled = True
    win._refresh_plot()   # no debe reventar con eje no monótono
    assert win.canvas.last_render["velocity"].size == N


def test_qt_new_model_options_wiring(win):
    """Las opciones v4.18 de la GUI llegan al ModelState headless.

    Cubre: curv/src_fwhm del panel de calibración (valores y flags 'Fijo'),
    modo de absorbente "transmission", tratamiento "hamiltonian" con eta/phi,
    y las opciones channel_sub / wide_delta / auto_global.
    """
    win.calib.set_absorber_model("transmission")
    win.calib.curv.set_value(0.001)
    win.calib.curv.set_fixed(False)
    win.calib.src_fwhm.set_value(0.12)
    win.channel_sub = 3
    win.wide_delta = True
    win.auto_global = False
    cp = win.components_panels[0]
    cp._set_quad_treatment("hamiltonian")
    cp.params["eta"].set_value(0.5)
    cp.params["phi"].set_value(30.0)

    ms = win._model_state()
    assert ms.absorber_model == "transmission"
    assert ms.vars["curv"] == pytest.approx(0.001)
    assert ms.fixed["curv"] is False
    assert ms.vars["src_fwhm"] == pytest.approx(0.12)
    assert ms.channel_sub == 3
    assert ms.wide_delta is True
    assert ms.auto_global is False
    assert ms.quad_treatment[1] == "hamiltonian"
    assert ms.vars["s1_eta"] == pytest.approx(0.5)
    assert ms.vars["s1_phi"] == pytest.approx(30.0)
    # eta/phi son relevantes (ajustables) solo en modo hamiltonian
    assert {"eta", "phi"} <= cp.relevant_params()
    cp._set_quad_treatment("1st_order")
    assert not ({"eta", "phi"} & cp.relevant_params())


def test_qt_layout_preset_huerfano_no_deja_ventana_en_blanco(win):
    """Regresión: un preset guardado que ya no existe dejaba TODOS los
    paneles ocultos (ventana en blanco tras actualizar). Debe caer al
    preset por defecto y mantener los paneles colocados."""
    win._apply_layout_preset("PresetQueYaNoExiste")
    colocados = [pid for pid, wdg in win._layout_panel_widgets.items()
                 if wdg.parent() is not None]
    assert colocados, "ningún panel colocado: ventana en blanco"
    assert "calibration" in colocados
    assert win.layout_preset in win._all_presets()

    # La restauración de preferencias tampoco debe aceptar nombres huérfanos.
    from gui.state import UiPreferencesState
    antes = win.layout_preset
    prefs = win._ui_preferences_state()
    prefs = type(prefs)(**{**prefs.__dict__, "layout_preset": "OtroInexistente",
                           "custom_layouts": {}})
    win._apply_ui_preferences_state(prefs)
    assert win.layout_preset == antes


def test_open_dat_una_columna_carga_como_cuentas_crudas(win, tmp_path, monkeypatch):
    """Un .dat de una sola columna (cuentas crudas, como los v0/v1.dat del
    banco NORMOS) debe abrirse por Archivo→Abrir: el cargador CSV-velocidad
    lo rechazaba ("0 puntos válidos") y no había fallback."""
    import numpy as np
    n = 512
    i = np.arange(1, n + 1)
    prof = 1e6 * (1.0 - 0.05 * np.exp(-0.5 * ((np.abs(i - (n / 2 + 0.5)) - 60) / 6) ** 2))
    f = tmp_path / "v1.dat"
    f.write_text("\n".join(str(int(c)) for c in prof) + "\n")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: (str(f), "")))
    win.on_open()
    assert win.file.counts is not None and win.file.counts.size == n
    # doblado automático (el recorte de bordes deja n/2 − 2 canales)
    assert win.file.velocity is not None
    assert n // 2 - 4 <= win.file.velocity.size <= n // 2


def test_qt_fuente_polarizada_wiring(win):
    """El checkbox de fuente polarizada llega al estado y usa su kernel."""
    d = win.dist_panel
    assert d.kernel_treatment in ("1st_order", "hamiltonian")
    d.source_polarized.setChecked(True)
    d.source_bhf.set_value(30.0)
    d.source_theta.set_value(0.0)
    st = d.to_view_state(variable="BHF")
    assert st.kernel_treatment == "polarized"
    assert st.source_bhf == 30.0
    # el selector de física del kernel queda deshabilitado mientras tanto
    assert not d.kernel_combo.isEnabled()
    d.source_polarized.setChecked(False)
    assert d.kernel_combo.isEnabled()
    assert d.to_view_state(variable="BHF").kernel_treatment != "polarized"


def _abrir_editor_de_layout(win, monkeypatch):
    """Abre el editor de layouts y devuelve el diálogo sin bloquear."""
    from PySide6 import QtWidgets

    capturado = {}

    def _exec(self):
        capturado["dlg"] = self
        return QtWidgets.QDialog.Rejected

    monkeypatch.setattr(QtWidgets.QDialog, "exec", _exec)
    win.on_configure_layout()
    return capturado["dlg"]


def test_el_editor_de_layout_refleja_el_preset_seleccionado(win, monkeypatch, app):
    """Elegir otro preset debe recargar las cuatro columnas y los anchos."""
    from PySide6 import QtCore, QtWidgets

    dlg = _abrir_editor_de_layout(win, monkeypatch)
    listas = dlg.findChildren(QtWidgets.QListWidget)
    presets, columnas = listas[0], listas[1:]
    spins = dlg.findChildren(QtWidgets.QSpinBox)

    vistas = []
    for fila in range(presets.count()):
        presets.setCurrentRow(fila)
        app.processEvents()
        nombre = presets.currentItem().data(QtCore.Qt.UserRole)
        spec = win._all_presets()[nombre]
        contenido = [[c.item(i).data(QtCore.Qt.UserRole) for i in range(c.count())]
                     for c in columnas]
        vistas.append(tuple(map(tuple, contenido)))
        # Las columnas del editor son las del preset…
        assert contenido[1:] == [list(spec.get(k, []))
                                 for k in ("left", "center", "right")]
        # …y los anchos también.
        assert spins[0].value() == spec["left_width"]
        assert spins[1].value() == spec["right_width"]

    # Y de verdad hay más de una disposición: si todas salieran iguales, el
    # test anterior pasaría con un editor que nunca se recarga.
    assert len(set(vistas)) > 1


def test_la_columna_derecha_avisa_de_que_ancla_bajo_el_grafico(win, monkeypatch, app):
    """Con anchura 0 la columna derecha se oculta y su contenido va al centro.

    Verlo listado en «Derecha» y aparecer en el centro despista, así que el
    rótulo de la columna lo dice (antes solo estaba en la nota de cabecera).
    """
    from PySide6 import QtCore, QtWidgets

    dlg = _abrir_editor_de_layout(win, monkeypatch)
    presets = dlg.findChildren(QtWidgets.QListWidget)[0]
    derecha = dlg.findChildren(QtWidgets.QListWidget)[4]
    spin_derecha = dlg.findChildren(QtWidgets.QSpinBox)[1]

    def rotulo_derecha():
        # El rótulo de la columna derecha es el único que menciona su título
        # y puede llevar el sufijo del anclaje.
        from mossbauer_i18n import tr
        base = tr("layout.col.right", default="Right")
        return next(l.text() for l in dlg.findChildren(QtWidgets.QLabel)
                    if l.text().startswith(f"<b>{base}</b>"))

    def elegir(nombre):
        for fila in range(presets.count()):
            if presets.item(fila).data(QtCore.Qt.UserRole) == nombre:
                presets.setCurrentRow(fila)
                app.processEvents()
                return
        raise AssertionError(f"preset {nombre} no está en la lista")

    # «Estándar»: right_width=0 y sim_controls en la derecha → avisa.
    elegir("Estándar")
    assert spin_derecha.value() == 0 and derecha.count() > 0
    assert "0 px" in rotulo_derecha()

    # «Tres columnas»: la derecha tiene anchura propia → sin aviso.
    elegir("Tres columnas")
    assert spin_derecha.value() > 0
    assert "0 px" not in rotulo_derecha()

    # Y reacciona a editar la anchura a mano, no solo a cambiar de preset.
    spin_derecha.setValue(0)
    app.processEvents()
    assert "0 px" in rotulo_derecha()
    spin_derecha.setValue(400)
    app.processEvents()
    assert "0 px" not in rotulo_derecha()


def _visibles(cp):
    """Parámetros que el panel muestra.

    ``isVisibleTo`` en vez de ``isVisible``: la fixture no llama a ``show()``,
    y sin ventana mostrada todo hijo responde que no es visible.
    """
    return {n for n, c in cp.params.items() if c.isVisibleTo(cp)}


def test_el_panel_solo_muestra_los_parametros_ajustables(win, app):
    """Lo no aplicable al tipo Y modo actuales se oculta, no se agrisa.

    Antes la visibilidad era por tipo y lo no aplicable quedaba agrisado: un
    sextete de primer orden enseñaba 15 controles de los que solo 9 se podían
    tocar, y los 6 sobrantes costaban 3 filas. Con dos o tres componentes
    abiertos eso impedía verlos a la vez.
    """
    cp = win.components_panels[0]
    cp.type_combo.setCurrentText("Sextete")
    cp._set_quad_treatment("1st_order")
    cp._set_intensity_mode("free")
    app.processEvents()

    # Plegado: lo aplicable menos los secundarios fijos; desplegado, todo.
    assert _visibles(cp) == cp.relevant_params() - set(cp._hidden_secondary())
    cp.set_show_more(True)
    app.processEvents()
    assert _visibles(cp) == cp.relevant_params()
    # η/φ/β pertenecen al sextete pero solo existen con el Hamiltoniano.
    assert not (_visibles(cp) & {"eta", "phi", "beta", "bex", "gax", "texture"})
    # Y todo lo que se muestra se puede tocar.
    assert all(cp.params[n].isEnabled() for n in _visibles(cp))


def test_los_parametros_ocultos_reaparecen_y_conservan_su_valor(win, app):
    """Ocultar es solo presentación: ni pierde valores ni cambia el ajuste."""
    cp = win.components_panels[0]
    cp.type_combo.setCurrentText("Sextete")
    cp._set_quad_treatment("hamiltonian")
    app.processEvents()
    assert "eta" in _visibles(cp)
    cp.params["eta"].spin.setValue(0.37)

    claves_antes = set(win.active_param_keys())
    cp._set_quad_treatment("1st_order")
    app.processEvents()
    assert "eta" not in _visibles(cp)
    # El valor sigue ahí, y el snapshot del panel lo sigue exponiendo.
    assert cp.params["eta"].value() == pytest.approx(0.37)
    assert cp.to_view_state().values["eta"] == pytest.approx(0.37)
    # Y las claves del ajuste no dependen de qué se ve.
    assert set(win.active_param_keys()) == claves_antes

    cp._set_quad_treatment("hamiltonian")
    app.processEvents()
    assert "eta" in _visibles(cp)
    assert cp.params["eta"].value() == pytest.approx(0.37)


# sizeHint solo se actualiza con la ventana mostrada, y al mostrarla en
# offscreen matplotlib avisa de que los ejes del canvas quedan a cero: ajeno a
# lo que se prueba aquí.
@pytest.mark.filterwarnings("ignore:constrained_layout not applied")
def test_modo_compacto_quita_los_sliders_sin_perder_parametros(win, app, monkeypatch):
    """Compacto = una fila por parámetro en vez de dos. No esconde nada."""
    monkeypatch.setattr(win, "_save_settings", lambda *a, **k: None)
    win.show()
    cp = win.components_panels[0]
    cp.type_combo.setCurrentText("Sextete")
    app.processEvents()

    win.act_compact_params.setChecked(False)
    app.processEvents()
    alto_normal = cp.sizeHint().height()
    visibles_normal = _visibles(cp)

    win.act_compact_params.setChecked(True)
    app.processEvents()

    # Mismos parámetros, menos altura.
    assert _visibles(cp) == visibles_normal
    assert all(not c.slider.isVisibleTo(c) for c in cp.params.values())
    assert cp.sizeHint().height() < alto_normal * 0.8
    # Se aplica a todos los componentes, no solo al primero.
    assert all(not c.slider.isVisibleTo(c)
               for panel in win.components_panels for c in panel.params.values())
    # Y a la calibración, que es la misma preferencia de densidad.
    assert not win.calib.vmax.slider.isVisibleTo(win.calib.vmax)

    win.act_compact_params.setChecked(False)
    app.processEvents()
    assert cp.params["delta"].slider.isVisibleTo(cp.params["delta"])
    assert cp.sizeHint().height() == alto_normal


def test_el_modo_compacto_se_recuerda_entre_sesiones(make_window, tmp_path, monkeypatch):
    """Preferencia global persistida en settings.json (elección del usuario)."""
    import json

    import core.data_io as data_io
    import gui.layout_manager as layout_manager

    ajustes = tmp_path / "settings.json"
    ajustes.write_text(json.dumps({"compact_params": True}), encoding="utf-8")
    monkeypatch.setattr(data_io, "SETTINGS_PATH", ajustes)
    monkeypatch.setattr(layout_manager, "SETTINGS_PATH", ajustes)

    win = make_window()
    assert win.compact_params is True
    assert win.act_compact_params.isChecked() is True
    # _load_settings corre antes de _build_ui, así que esto comprueba que la
    # preferencia se aplica también a los paneles ya construidos.
    assert all(not c.slider.isVisibleTo(c)
               for c in win.components_panels[0].params.values())


@pytest.mark.parametrize("kind", ["Sextete", "Doblete", "Singlete",
                                  "Relajacion", "BlumeTjon", "NeelSize"])
def test_el_desplazamiento_isomerico_encabeza_el_panel(win, app, kind):
    """δ es el primer parámetro que se mira: va arriba a la izquierda.

    Regresión: el reequilibrio de columnas movía el PRIMERO de la columna
    larga (`pop(0)`) pese a que su comentario decía «desde el final». Al pasar
    a mostrar solo los parámetros ajustables, un sexteto de primer orden quedó
    en 6 contra 3 y eso mandaba δ al final de la columna DERECHA.
    """
    cp = win.components_panels[0]
    cp.type_combo.setCurrentText(kind)
    app.processEvents()

    g = cp.params_grid
    posicion = {}
    for i in range(g.count()):
        w = g.itemAt(i).widget()
        fila, col, _, _ = g.getItemPosition(i)
        for nombre, ctl in cp.params.items():
            if ctl is w:
                posicion[nombre] = (col, fila)
    assert posicion.get("delta") == (0, 0), (
        f"δ debería encabezar la columna izquierda en {kind}, "
        f"y está en {posicion.get('delta')}")


def test_las_anchuras_no_se_reparten_entre_columnas(win, app):
    """Γ1/Γ2/Γ3 se leen juntas: el reequilibrio no debe separarlas."""
    cp = win.components_panels[0]
    cp.type_combo.setCurrentText("Sextete")
    app.processEvents()

    columna = {}
    g = cp.params_grid
    for i in range(g.count()):
        w = g.itemAt(i).widget()
        _fila, col, _, _ = g.getItemPosition(i)
        for nombre, ctl in cp.params.items():
            if ctl is w:
                columna[nombre] = col
    gammas = {columna[n] for n in ("gamma1", "gamma2", "gamma3") if n in columna}
    assert len(gammas) == 1, "las anchuras quedaron repartidas entre columnas"


# ── Comodidad de uso: calibración, arrastrar y soltar, autoguardado ──────────

def test_calibracion_solo_muestra_los_parametros_del_modelo_activo(win, app):
    """σ Voigt, escala de saturación y Γ fuente solo cuando aplican.

    Antes se agrisaban y ocupaban tres filas permanentes de la columna
    izquierda que en el caso normal no se pueden tocar.
    """
    c = win.calib
    c.set_absorber_model("thin")
    c._set_line_profile("Lorentziana")
    app.processEvents()
    assert not c.sat_scale.isVisibleTo(c)
    assert not c.src_fwhm.isVisibleTo(c)
    assert not c.voigt_sigma.isVisibleTo(c)

    c.set_absorber_model("thickness")
    app.processEvents()
    assert c.sat_scale.isVisibleTo(c) and not c.src_fwhm.isVisibleTo(c)

    c.set_absorber_model("transmission")
    app.processEvents()
    assert c.src_fwhm.isVisibleTo(c) and not c.sat_scale.isVisibleTo(c)

    c._set_line_profile("Voigt")
    app.processEvents()
    assert c.voigt_sigma.isVisibleTo(c)
    # Y el valor se conserva mientras está oculto: es solo presentación.
    c.voigt_sigma.spin.setValue(0.21)
    c._set_line_profile("Lorentziana")
    app.processEvents()
    assert not c.voigt_sigma.isVisibleTo(c)
    assert c.to_view_state().voigt_sigma == pytest.approx(0.21)


def _soltar(win, ruta):
    """Simula soltar un fichero sobre la ventana; devuelve si se aceptó."""
    from PySide6 import QtCore, QtGui

    md = QtCore.QMimeData()
    md.setUrls([QtCore.QUrl.fromLocalFile(str(Path(ruta).resolve()))])
    ev = QtGui.QDropEvent(QtCore.QPointF(400, 300), QtCore.Qt.CopyAction, md,
                          QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
    win.dropEvent(ev)
    return ev.isAccepted()


def test_soltar_un_espectro_lo_abre(win, app):
    """Es el gesto que todo el mundo prueba con un fichero en el escritorio."""
    assert win.acceptDrops()
    assert _soltar(win, "data_sample/magnetita_Fe3O4.adt")
    app.processEvents()
    assert win.file.path is not None and win.file.path.name == "magnetita_Fe3O4.adt"
    assert win.file.counts is not None and win.file.counts.size == 512


def test_no_se_acepta_lo_que_no_sabemos_abrir(win, tmp_path):
    """Un fichero de otro tipo no debe teñir el cursor de 'soltar aquí'."""
    from PySide6 import QtCore, QtGui

    ajeno = tmp_path / "cualquiera.pdf"
    ajeno.write_text("x", encoding="ascii")
    md = QtCore.QMimeData()
    md.setUrls([QtCore.QUrl.fromLocalFile(str(ajeno))])
    ev = QtGui.QDragEnterEvent(QtCore.QPoint(1, 1), QtCore.Qt.CopyAction, md,
                               QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
    win.dragEnterEvent(ev)
    assert not ev.isAccepted()


def test_autoguardado_y_recuperacion(make_window, tmp_path, monkeypatch, app):
    """Un cierre inesperado no debe llevarse horas de ajuste fino."""
    from PySide6 import QtWidgets

    import core.data_io as data_io
    import gui.session_io as session_io

    monkeypatch.setattr(data_io, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(session_io, "CONFIG_DIR", tmp_path)

    win = make_window()
    monkeypatch.setattr(win, "_save_settings", lambda *a, **k: None)
    win._load_file(Path("data_sample/magnetita_Fe3O4.adt"))
    app.processEvents()
    win.components_panels[0].params["bhf"].spin.setValue(48.5)
    app.processEvents()
    win._autosave_now()

    recuperacion = tmp_path / "recuperacion.json"
    assert recuperacion.is_file()

    # Otra ventana encuentra el punto de recuperación y lo restaura.
    monkeypatch.setattr(QtWidgets.QMessageBox, "question",
                        staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes))
    otra = make_window()
    monkeypatch.setattr(otra, "_save_settings", lambda *a, **k: None)
    assert otra.offer_recovery() is True
    assert otra.components_panels[0].params["bhf"].value() == pytest.approx(48.5)

    # Y al cerrar bien se borra: no debe ofrecerse en el siguiente arranque.
    otra.close()
    app.processEvents()
    assert not recuperacion.exists()


def test_sin_punto_de_recuperacion_no_pregunta(make_window, tmp_path, monkeypatch):
    """Arranque normal: ni diálogo ni ruido."""
    import core.data_io as data_io
    import gui.session_io as session_io

    monkeypatch.setattr(data_io, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(session_io, "CONFIG_DIR", tmp_path)
    win = make_window()
    assert win.offer_recovery() is False


def test_los_atajos_del_flujo_diario_no_colisionan(win):
    """Abrir → arrancar el modelo → ajustar → deshacer → guardar, con teclado."""
    esperados = {
        "file.open": "Ctrl+O", "fit.init_from_minima": "Ctrl+M",
        "fit.run": "Ctrl+R", "fit.undo_fit": "Ctrl+Z",
        "file.save_session": "Ctrl+S", "fit.free_all": "Ctrl+F",
        "fit.fix_all": "Ctrl+Shift+F", "fit.edit_minima": "Ctrl+E",
    }
    for accion, atajo in esperados.items():
        assert win._action_registry[accion].shortcut().toString() == atajo, accion

    vistos = {}
    for clave, act in win._action_registry.items():
        s = act.shortcut().toString()
        if s:
            assert s not in vistos, f"{s} lo usan {vistos.get(s)} y {clave}"
            vistos[s] = clave


# ── Globos de ayuda de los parámetros ────────────────────────────────────────

def test_todos_los_parametros_tienen_globo_de_ayuda(win):
    """Un globo a medias es peor que ninguno: o están todos o no se fía nadie."""
    from gui.controls import ParamControl

    cp = win.components_panels[0]
    sin_globo = [n for n, c in cp.params.items() if not c.toolTip() and n != "int3"]
    assert not sin_globo, f"parámetros de componente sin globo: {sin_globo}"

    c = win.calib
    sin_calib = [n for n, v in vars(c).items()
                 if isinstance(v, ParamControl) and not v.toolTip()]
    assert not sin_calib, f"parámetros de calibración sin globo: {sin_calib}"


def test_los_parametros_de_la_distribucion_tienen_globo(win):
    """Mismo trato que las nítidas: globo sobre el rótulo y todo el control, y
    capítulo de ayuda existente; los rótulos por variable no lo pierden."""
    from collections import Counter

    from gui.controls import ParamControl
    from gui.distribution_panel import DIST_PARAM_HELP
    from mossbauer_help import get_help_groups
    from mossbauer_i18n import tr

    d = win.dist_panel
    controles = {n: v for n, v in vars(d).items() if isinstance(v, ParamControl)}
    assert set(controles) == set(DIST_PARAM_HELP)
    grupos = Counter(get_help_groups("es"))
    for nombre, ctl in controles.items():
        clave, capitulo = DIST_PARAM_HELP[nombre]
        texto = tr(f"tooltip.dist_{clave}")
        for w in (ctl, ctl.label, ctl.spin, ctl.slider):
            assert w.toolTip().startswith(texto), nombre
        grupo, _, pos = capitulo.partition("#")[0].partition(".")
        assert 0 <= int(pos) < grupos[grupo], nombre
    for w in (d.shape_label_w, d.shape_combo, d.reg_mode_label, d.kernel_label,
              d.vbf_ncomp_label, d.binom_neighbors_label, d.source_polarized, d.use_sharp):
        assert w.toolTip()
    d.set_distribution_variable("quad")
    assert d.bmin.label.text() == tr("slider.dist_bmin_quad")
    assert d.bmin.label.toolTip().startswith(tr("tooltip.dist_min"))
    assert d.fixed_bhf.label.text() == tr("slider.dist_fixed_bhf_active")
    d.set_distribution_variable("bhf")


def test_el_globo_avisa_del_menu_contextual(win):
    """El clic derecho es invisible si nada lo insinúa: el globo lo dice."""
    cp = win.components_panels[0]
    # ΔEQ abre el tratamiento del cuadrupolo.
    assert "quad" in cp.params
    texto = cp.params["quad"].toolTip().lower()
    assert "clic derecho" in texto or "right-click" in texto
    # Intensidades y profundidad abren el modo de intensidades.
    for nombre in ("int1", "int2", "depth"):
        t = cp.params[nombre].toolTip().lower()
        assert "clic derecho" in t or "right-click" in t, nombre
    # Y σ de Voigt, el perfil de línea.
    win.calib._set_line_profile("Voigt")
    t = win.calib.voigt_sigma.toolTip().lower()
    assert "clic derecho" in t or "right-click" in t


def test_el_globo_cubre_todo_el_control(win):
    """La etiqueta, la casilla y la barra: el ratón se posa en cualquiera."""
    ctl = win.components_panels[0].params["bhf"]
    esperado = ctl.toolTip()
    assert esperado
    assert ctl.label.toolTip() == esperado
    assert ctl.spin.toolTip() == esperado
    assert ctl.slider.toolTip() == esperado


def test_los_globos_estan_traducidos_en_los_ocho_idiomas():
    """Sin esto, tr() cae al español y el globo sale en un idioma ajeno.

    No basta con que la clave exista: se comprueba que el texto DIFIERE del
    español, que es el modo en que se colaría una traducción olvidada.
    """
    import json
    from pathlib import Path

    idiomas = ("es", "en", "fr", "de", "pt", "ru", "ja", "ch")
    catalogos = {
        loc: json.loads((Path("locales") / loc / "strings.json").read_text(encoding="utf-8"))
        for loc in idiomas
    }
    claves = [k for k in catalogos["es"] if k.startswith("tooltip.")]
    assert len(claves) >= 30, f"esperaba los globos de todos los parámetros, hay {len(claves)}"

    for clave in claves:
        for loc in idiomas:
            assert clave in catalogos[loc], f"{clave} falta en {loc}"
            assert catalogos[loc][clave].strip(), f"{clave} vacía en {loc}"
            if loc != "es":
                assert catalogos[loc][clave] != catalogos["es"][clave], (
                    f"{clave} sin traducir en {loc} (idéntica al español)")


def test_el_perfil_de_linea_tiene_desplegable_propio(win, app):
    """El perfil elige MODELO, como forma de onda y absorbente: mismo rango.

    Estaba escondido tras un clic derecho sobre σ y un submenú de opciones
    avanzadas; al ocultar σ en modo lorentziano no quedaba pista visible de que
    existiera el perfil Voigt.
    """
    c = win.calib
    assert hasattr(c, "profile_combo")
    valores = [c.profile_combo.itemData(i) for i in range(c.profile_combo.count())]
    assert valores == ["Lorentziana", "Voigt"]
    assert c.profile_combo.toolTip()

    # Elegir Voigt en el desplegable cambia el modelo y saca σ.
    c.profile_combo.setCurrentIndex(valores.index("Voigt"))
    app.processEvents()
    assert c.line_profile == "Voigt"
    assert c.voigt_sigma.isVisibleTo(c)
    assert c.to_view_state().line_profile == "Voigt"


@pytest.mark.parametrize("via", ["combo", "metodo", "menu"])
def test_el_perfil_queda_sincronizado_venga_de_donde_venga(win, app, via):
    """Tres caminos lo cambian: desplegable, clic derecho sobre σ y menú."""
    c = win.calib
    c._set_line_profile("Lorentziana")
    app.processEvents()

    if via == "combo":
        c.profile_combo.setCurrentIndex(
            [c.profile_combo.itemData(i) for i in range(c.profile_combo.count())].index("Voigt"))
    elif via == "metodo":
        c._set_line_profile("Voigt")          # lo que hace el clic derecho
    else:
        accion = next(a for a in win.profile_action_group.actions()
                      if a.data() == "Voigt")
        accion.trigger()
    app.processEvents()

    assert c.line_profile == "Voigt"
    assert c.profile_combo.currentData() == "Voigt"
    marcadas = [a.data() for a in win.profile_action_group.actions() if a.isChecked()]
    assert marcadas == ["Voigt"]


# ── «Más información»: del parámetro a su capítulo de ayuda ─────────────────

def test_los_grupos_de_ayuda_son_paralelos_en_los_ocho_idiomas():
    """Base de «grupo.posición» como identificador de capítulo.

    Los catálogos NO llevan los capítulos en el mismo orden global —el inglés
    tiene capítulos que el español no—, así que el índice global no sirve. Lo
    que sí coincide es cuántos capítulos tiene cada grupo y en qué orden van
    dentro. Si esto deja de cumplirse, «Más información» llevaría al capítulo
    equivocado en algún idioma, y en silencio.
    """
    import json
    from collections import Counter
    from pathlib import Path

    idiomas = ("es", "en", "fr", "de", "pt", "ru", "ja", "ch")
    cuentas = {}
    for loc in idiomas:
        caps = json.loads((Path("locales") / loc / "help.json").read_text(encoding="utf-8"))
        cuentas[loc] = Counter(c["group"] for c in caps)
    referencia = cuentas["es"]
    for loc in idiomas[1:]:
        assert cuentas[loc] == referencia, (
            f"{loc} tiene otro reparto de capítulos por grupo: "
            f"{cuentas[loc]} frente a {referencia}")


def test_catalogos_alineados_tienen_los_mismos_capitulos_en_el_mismo_orden():
    """En los idiomas ya alineados con el español, cada capítulo ocupa la misma
    posición y trae las mismas anclas ``[[#id]]``.

    Contar capítulos por grupo no basta: el inglés tenía «L-curve» donde el
    español tiene «P(ΔEQ): parámetros», con el mismo recuento. Al alinear otro
    idioma, añádelo a ``alineados``.
    """
    import json
    import re
    from pathlib import Path

    def firma(loc):
        caps = json.loads((Path("locales") / loc / "help.json").read_text(encoding="utf-8"))
        return [(c["group"], tuple(re.findall(r"\[\[#([\w-]+)\]\]", c["content"])))
                for c in caps]

    alineados = ("en", "pt", "fr", "de", "ru", "ja", "ch")
    referencia = firma("es")
    for loc in alineados:
        assert firma(loc) == referencia, f"{loc} no sigue el orden de capítulos del español"


def test_cada_parametro_apunta_a_un_capitulo_que_existe():
    """Ningún parámetro debe mandar a un capítulo fuera de rango."""
    from collections import Counter

    from mossbauer_help import get_help_groups
    from gui.panels import CALIB_HELP_CHAPTER, PARAM_HELP_CHAPTER

    grupos = Counter(get_help_groups("es"))
    for mapa in (PARAM_HELP_CHAPTER, CALIB_HELP_CHAPTER):
        for parametro, capitulo in mapa.items():
            grupo, _, pos = capitulo.partition(".")
            assert grupo in grupos, f"{parametro} → grupo inexistente {grupo!r}"
            assert 0 <= int(pos) < grupos[grupo], (
                f"{parametro} → {capitulo} fuera de rango "
                f"(el grupo {grupo} tiene {grupos[grupo]} capítulos)")


def test_el_globo_dice_como_llegar_a_mas_informacion(win):
    """De nada sirve el menú si el globo no lo anuncia."""
    cp = win.components_panels[0]
    for nombre in ("bhf", "delta", "gamma1"):
        texto = cp.params[nombre].toolTip().lower()
        assert "más información" in texto or "more information" in texto, nombre


def test_mas_informacion_abre_el_capitulo_del_parametro(win, app):
    """Del parámetro a su capítulo, en un clic."""
    from PySide6 import QtCore, QtWidgets

    from gui.panels import PARAM_HELP_CHAPTER, add_help_entry

    cp = win.components_panels[0]
    menu = QtWidgets.QMenu()
    add_help_entry(menu, cp, PARAM_HELP_CHAPTER["bhf"])
    acciones = [a for a in menu.actions() if a.text()]
    assert len(acciones) == 1

    acciones[0].trigger()          # abre la ayuda en «Modelo discreto»
    app.processEvents()
    assert win._help_dialog is not None
    seleccionado = win._help_tree.currentItem()
    assert seleccionado is not None

    from mossbauer_help import get_help_groups, get_help_sections
    from mossbauer_i18n import get_language

    grupos = get_help_groups(get_language())
    esperado = [i for i, g in enumerate(grupos) if g == "fitting"][0]
    assert seleccionado.data(0, QtCore.Qt.UserRole) == esperado
    assert seleccionado.text(0) == get_help_sections(lang=get_language())[esperado][0]

    win._help_dialog.close()
    app.processEvents()


# ── Cerrar sin guardar, estado vacío y copiar resultados ────────────────────

def test_cargar_un_espectro_no_deja_trabajo_sin_guardar(win, app):
    """Recién abierto no hay nada que perder: no debe preguntar al cerrar."""
    win._load_file(Path("data_sample/magnetita_Fe3O4.adt"))
    app.processEvents()
    assert win.has_unsaved_work() is False


def test_tocar_el_modelo_marca_trabajo_sin_guardar(win, app):
    win._load_file(Path("data_sample/magnetita_Fe3O4.adt"))
    app.processEvents()
    win.components_panels[0].params["bhf"].spin.setValue(45.0)
    app.processEvents()
    assert win.has_unsaved_work() is True


@pytest.mark.parametrize("respuesta, sigue_abierta", [
    ("Cancel", True),      # cancelar → la ventana NO se cierra
    ("Discard", False),    # salir sin guardar → se cierra
])
def test_cerrar_con_trabajo_sin_guardar_pregunta(win, app, monkeypatch,
                                                 respuesta, sigue_abierta):
    """Antes se cerraba en silencio y el trabajo se perdía.

    Peor aún desde el autoguardado: el cierre limpio borra el punto de
    recuperación, así que se iba el ajuste Y la red de seguridad.
    """
    from PySide6 import QtGui, QtWidgets

    win._load_file(Path("data_sample/magnetita_Fe3O4.adt"))
    app.processEvents()
    win.components_panels[0].params["bhf"].spin.setValue(45.0)
    app.processEvents()
    assert win.has_unsaved_work()

    boton = getattr(QtWidgets.QMessageBox, respuesta)
    monkeypatch.setattr(QtWidgets.QMessageBox, "question",
                        staticmethod(lambda *a, **k: boton))
    evento = QtGui.QCloseEvent()
    win.closeEvent(evento)
    assert evento.isAccepted() is not sigue_abierta


def test_guardar_al_cerrar_limpia_el_estado(win, app, monkeypatch, tmp_path):
    """Si el usuario elige Guardar, se guarda y deja de haber pendiente."""
    from PySide6 import QtWidgets

    win._load_file(Path("data_sample/magnetita_Fe3O4.adt"))
    app.processEvents()
    win.components_panels[0].params["bhf"].spin.setValue(45.0)
    app.processEvents()

    destino = tmp_path / "sesion.json"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(destino), "")))
    monkeypatch.setattr(QtWidgets.QMessageBox, "question",
                        staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Save))
    assert win.confirm_discard() is True
    assert destino.is_file()
    assert win.has_unsaved_work() is False


def test_el_estado_vacio_dice_como_empezar():
    """Decía «Carga un fichero .ws5» y el programa abre ocho extensiones."""
    import json
    from pathlib import Path as _P

    for loc in ("es", "en", "fr", "de", "pt", "ru", "ja", "ch"):
        d = json.loads((_P("locales") / loc / "strings.json").read_text(encoding="utf-8"))
        texto = d["plot.no_file"]
        assert ".adt" in texto, loc
        # El alemán llama Strg a la tecla Control, y así debe salir ahí.
        assert ("Ctrl+O" in texto or "Strg+O" in texto), loc
        # La barra de estado no admite saltos de línea.
        assert "\n" not in d["plot.no_file_status"], loc


def test_copiar_resultados_sin_ajuste_avisa(win):
    assert win.on_copy_results() is False
    assert win.statusBar().currentMessage()


def test_copiar_resultados_deja_una_tabla_pegable(win, app, monkeypatch):
    """Para llevar cuatro números al cuaderno no debería hacer falta un fichero."""
    from PySide6 import QtWidgets

    monkeypatch.setattr(win, "auto_global", False)
    win._load_file(Path("data_sample/siderita_FeCO3.adt"))
    app.processEvents()
    win.components_panels[0].type_combo.setCurrentText("Doblete")
    app.processEvents()
    win.on_fit()
    app.processEvents()

    assert win.on_copy_results() is True
    texto = QtWidgets.QApplication.clipboard().text()
    lineas = texto.split("\n")

    assert texto.startswith("# siderita_FeCO3.adt")
    assert any(l.startswith("# chi2_red") for l in lineas)
    from mossbauer_i18n import tr
    assert tr("rep.copy_header") in lineas
    comp = tr("rep.copy_component")
    assert any(l.startswith(f"# {comp} 1\tDoblete") for l in lineas)
    # Solo el componente activo, y sin los parámetros que su tipo no usa.
    assert not any(l.startswith(f"# {comp} 2") for l in lineas)
    assert not any(l.startswith("bhf\t") for l in lineas), "un doblete no tiene BHF"
    # Y compacto: volcarlo todo daban 269 líneas.
    assert len(lineas) < 40


# ── La configuración del usuario no se pierde ───────────────────────────────

def test_los_tests_no_escriben_en_la_configuracion_real():
    """El fixture de conftest debe haber desviado la configuración a un temporal.

    Regresión de una pérdida real: arrancar la ventana guarda las preferencias
    sola (`_apply_layout_preset` llama a `_save_settings`), así que la suite
    machacaba los ajustes de quien la ejecutase — se midió cómo
    `test_layout_presets_change_splitter_sizes` cambiaba el `layout_preset` de
    «Tres columnas» a «Compacto» y cómo desaparecían los layouts propios.
    """
    from pathlib import Path as _P

    import core.data_io as data_io
    import core.param_overrides as param_overrides
    import gui.layout_manager as layout_manager

    real = _P.home() / ".config" / "mossbauer_fe33_gui"
    for ruta in (data_io.SETTINGS_PATH, data_io.CONFIG_DIR,
                 data_io.CREDENTIALS_PATH, param_overrides.PARAM_LIMITS_PATH,
                 layout_manager.SETTINGS_PATH):
        assert real not in _P(ruta).parents and _P(ruta) != real, ruta


def test_arrancar_la_ventana_conserva_las_preferencias(make_window, tmp_path,
                                                       monkeypatch, app):
    """Abrir el programa no debe perder lo que había guardado."""
    import json

    import core.data_io as data_io
    import gui.layout_manager as layout_manager

    ajustes = tmp_path / "settings.json"
    previo = {
        "layout_preset": "Compacto",
        "color_theme": "teal",
        "custom_layouts": {"Mío": {"description": "propio", "left": ["header"],
                                    "center": [], "right": [],
                                    "left_width": 400, "right_width": 0}},
        "multistart_n": 5,
        # Claves que la ventana no gestiona pero que viven en el mismo fichero.
        "vars": {"vmax": 12.03}, "geometry": "1920x1023+0+0",
    }
    ajustes.write_text(json.dumps(previo), encoding="utf-8")
    monkeypatch.setattr(data_io, "SETTINGS_PATH", ajustes)
    monkeypatch.setattr(layout_manager, "SETTINGS_PATH", ajustes)

    win = make_window()
    app.processEvents()
    assert win.layout_preset == "Compacto"
    assert win.color_theme == "teal"
    assert "Mío" in win.custom_layouts

    guardado = json.loads(ajustes.read_text(encoding="utf-8"))
    assert guardado["layout_preset"] == "Compacto"
    assert guardado["color_theme"] == "teal"
    assert "Mío" in guardado["custom_layouts"]
    assert guardado["multistart_n"] == 5
    # Y lo que la ventana no gestiona sigue ahí: update_settings fusiona.
    assert guardado["vars"] == {"vmax": 12.03}
    assert guardado["geometry"] == "1920x1023+0+0"


def test_un_settings_corrupto_se_aparta_en_vez_de_perderse(tmp_path, monkeypatch):
    """Antes, un JSON truncado se convertía en pérdida total al guardar."""
    import json

    import core.data_io as data_io

    ajustes = tmp_path / "settings.json"
    ajustes.write_text('{"layout_preset": "Compacto", "vars": {tru', encoding="utf-8")
    monkeypatch.setattr(data_io, "SETTINGS_PATH", ajustes)

    data_io.update_settings(color_theme="teal")

    apartado = tmp_path / "settings.json.corrupto"
    assert apartado.is_file(), "el fichero ilegible debe conservarse"
    assert "Compacto" in apartado.read_text(encoding="utf-8")
    assert json.loads(ajustes.read_text(encoding="utf-8")) == {"color_theme": "teal"}


def test_el_guardado_es_atomico(tmp_path, monkeypatch):
    """No debe quedar un .tmp suelto ni un fichero a medio escribir."""
    import core.data_io as data_io

    ajustes = tmp_path / "settings.json"
    monkeypatch.setattr(data_io, "SETTINGS_PATH", ajustes)
    data_io.update_settings(a=1)
    data_io.update_settings(b=2)
    assert not (tmp_path / "settings.json.tmp").exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["settings.json"]


def test_constraints_dialog_lists_only_panel_params_with_panel_labels(win):
    """El diálogo de restricciones ofrece solo lo que se ve en el panel de
    simulación y ajuste, con sus etiquetas, y guarda las claves internas."""
    from gui.dialogs import ConstraintsDialog
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.n_components_spin.setValue(2)
    win.components_panels[1].type_combo.setCurrentText("Doblete")
    win.constraints = [{"target": "s2_delta", "source": "s1_delta",
                        "factor": 1.0, "offset": 0.0, "enabled": True}]
    dlg = ConstraintsDialog(win)
    cb = dlg.table.cellWidget(0, 0)
    keys = [cb.itemData(i) for i in range(cb.count())]
    labels = [cb.itemText(i) for i in range(cb.count())]
    # Solo componentes activos (1 y 2) y parámetros visibles de su forma.
    assert all(k.startswith(("s1_", "s2_")) for k in keys)
    assert "s1_bhf" in keys and "s2_bhf" not in keys     # el doblete no tiene BHF
    assert "s1_int3" not in keys                          # int3 nunca se muestra
    # Etiquetas del panel, no claves internas.
    p1 = win.components_panels[0].params["delta"].label.text()
    assert labels[keys.index("s1_delta")].endswith(p1)
    assert not any(lbl.startswith("s1_") for lbl in labels)
    assert cb.currentData() == "s2_delta"
    dlg._apply_and_accept()
    assert win.constraints[0]["target"] == "s2_delta"
    assert win.constraints[0]["source"] == "s1_delta"
    assert win.constraints[0]["enabled"] is True


def test_sesion_antigua_discreta_se_abre_en_modo_discreto(win, tmp_path):
    """Sesiones sin mode_combo_idx pero con fit_mode="discrete" no deben abrir
    en modo distribución aunque guarden dist_variable (así eran las sesiones
    de ejemplo de data_sample/ hasta v5.1.1)."""
    import json
    data = json.loads((DATA / "calibration_session.json").read_text())
    ms = data["model_state"]
    ms.pop("mode_combo_idx", None)
    ms["fit_mode"] = "discrete"
    ms["dist_variable"] = "BHF"
    antigua = tmp_path / "antigua.json"
    antigua.write_text(json.dumps(data))
    assert win.load_session_file(antigua)
    assert win.mode_combo.currentIndex() == 0


@pytest.mark.parametrize("session", ["calibration_session.json", "Fe3O4_session.json"])
def test_sesiones_de_ejemplo_discretas(win, session):
    assert win.load_session_file(DATA / session)
    assert win.mode_combo.currentIndex() == 0


def test_sesion_de_distribucion_sigue_abriendo_en_distribucion(win):
    assert win.load_session_file(DATA / "sintetico_dist_bhf_bimodal_session.json")
    assert win.mode_combo.currentIndex() == 1


# ── Convenios de compatibilidad con NORMOS en la GUI ─────────────────────────

# La alternativa a cada convenio por defecto (la segunda opción del menú). El
# patrón del sextete por defecto ya es el de NORMOS (v5.2.5); su alternativa es
# el histórico de Fitbauer.
_CONV_NORMOS = {"sextet_pattern": "legacy", "intensity_convention": "area",
                "relax_convention": "normos"}
_CONV_DEFECTO = {"sextet_pattern": "normos", "intensity_convention": "depth",
                 "relax_convention": "blume"}


def _globales_convenios():
    from core import physics
    from core.constants import active_sextet_pattern_name
    return {"sextet_pattern": active_sextet_pattern_name(),
            "intensity_convention": physics.INTENSITY_CONVENTION,
            "relax_convention": physics.RELAX_CONVENTION}


@pytest.fixture
def conv_win(make_window):
    """Ventana que, al terminar, deja convenios y settings en el defecto.

    Los convenios son globales del núcleo y la carpeta de settings aislada se
    comparte en toda la sesión de pytest: sin esto contaminarían otros tests.
    """
    w = make_window()
    yield w
    for k, v in _CONV_DEFECTO.items():
        w.set_convention(k, v)
    assert _globales_convenios() == _CONV_DEFECTO


def test_convenios_menu_por_defecto_fitbauer(conv_win):
    for kind, defecto in _CONV_DEFECTO.items():
        grupo = getattr(conv_win, f"_{kind}_action_group")
        marcadas = [a for a in grupo.actions() if a.isChecked()]
        assert len(marcadas) == 1 and grupo.actions()[0] is marcadas[0]
        assert getattr(conv_win, kind) == defecto
    assert _globales_convenios() == _CONV_DEFECTO


def test_convenios_se_aplican_al_nucleo_al_ajuste_y_al_panel(conv_win):
    conv_win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    # Por el menú, como el usuario
    for kind, valor in _CONV_NORMOS.items():
        grupo = getattr(conv_win, f"_{kind}_action_group")
        grupo.actions()[1].trigger()
    assert _globales_convenios() == _CONV_NORMOS
    ms = conv_win._model_state()
    assert (ms.sextet_pattern, ms.intensity_convention, ms.relax_convention) == \
        ("legacy", "area", "normos")
    conv_win._update_info_panel()
    assert "NORMOS" in conv_win.info_panel.text.toPlainText()
    assert conv_win.has_unsaved_work()


def test_convenios_viajan_en_la_sesion(conv_win, make_window):
    conv_win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    for k, v in _CONV_NORMOS.items():
        conv_win.set_convention(k, v, persist=False)
    payload = conv_win._session_payload()
    assert {k: payload["model_state"][k] for k in _CONV_NORMOS} == _CONV_NORMOS
    otra = make_window()            # arranca con el defecto
    assert _globales_convenios() == _CONV_DEFECTO
    otra._apply_session_payload(payload)
    assert {k: getattr(otra, k) for k in _CONV_NORMOS} == _CONV_NORMOS
    assert _globales_convenios() == _CONV_NORMOS
    grupo = otra._sextet_pattern_action_group
    assert grupo.actions()[1].isChecked()
    # Una sesión sin convenios (anterior a que existieran) se hizo con los de
    # entonces: el patrón histórico y los demás por defecto.
    viejo = dict(payload, model_state={k: v for k, v in payload["model_state"].items()
                                       if k not in _CONV_NORMOS})
    otra._apply_session_payload(viejo)
    assert _globales_convenios() == dict(_CONV_DEFECTO, sextet_pattern="legacy")
    # «alpha_fe», el nombre anterior del histórico, también.
    otra._apply_session_payload(dict(payload, model_state=dict(
        payload["model_state"], sextet_pattern="alpha_fe")))
    assert otra.sextet_pattern == "legacy"
    # Y lo que trae una sesión no se vuelve preferencia: una sesión antigua
    # no puede dejar el patrón histórico como defecto de los análisis nuevos.
    assert otra._ui_preferences_state().sextet_pattern == "normos"


def test_convenios_se_recuerdan_en_los_settings(conv_win, make_window):
    conv_win.set_convention("relax_convention", "normos")
    otra = make_window()
    assert otra.relax_convention == "normos"
    assert _globales_convenios()["relax_convention"] == "normos"
    # Al cerrarse, 'otra' guarda sus settings en la carpeta aislada que
    # comparte toda la sesión de pytest: si se quedara en NORMOS, las ventanas
    # de los tests siguientes arrancarían con ese convenio.
    otra.set_convention("relax_convention", "blume")


def test_al_cerrar_se_para_el_autoguardado(make_window, tmp_path, monkeypatch, app):
    """Una ventana cerrada no debe volver a escribir el punto de recuperación."""
    import core.data_io as data_io
    import gui.session_io as session_io
    monkeypatch.setattr(data_io, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(session_io, "CONFIG_DIR", tmp_path)
    win = make_window()
    monkeypatch.setattr(win, "_save_settings", lambda *a, **k: None)
    win._load_file(Path("data_sample/magnetita_Fe3O4.adt"))
    win._start_autosave()
    win.mark_saved()
    win.close()
    app.processEvents()
    assert not win._autosave_timer.isActive()


def test_mapa_2d_se_refresca_con_un_ajuste_nuevo(win):
    """Un segundo ajuste 2D con la misma disposición debe redibujar el mapa
    (antes el refresco incremental conservaba el heatmap del primero)."""
    import numpy as np
    from types import SimpleNamespace
    from matplotlib.collections import QuadMesh
    from core.plot_styles import get_style
    win._load_file(DATA / "magnetita_Fe3O4.adt")
    v, y = win.file.velocity, win.file.y_data

    def mapa(k):
        p = np.zeros((6, 4))
        p[k, 1] = 1.0
        return SimpleNamespace(bhf_centers=np.linspace(40, 50, 6),
                               quad_centers=np.linspace(-0.2, 0.2, 4),
                               probability=p, x_variable="bhf", y_variable="quad")

    def heatmap():
        mesh = [c for c in win.canvas.ax_map.collections if isinstance(c, QuadMesh)]
        return np.asarray(mesh[0].get_array()).reshape(4, 6).T

    style = get_style(win.plot_style_name)
    for k in (0, 3):
        res = mapa(k)
        win.canvas.render(v, y, model=y, components=[], style=style,
                          style_name=win.plot_style_name, dist_map_2d=res)
        assert win.canvas.last_render["dist_map_2d"] is res
        np.testing.assert_allclose(heatmap(), res.probability)


def test_ajuste_2d_con_nitidos_respeta_el_tope_de_evaluaciones(win, monkeypatch):
    """least_squares no cuenta las evaluaciones de la jacobiana en max_nfev:
    con nítidos el bucle externo hacía muchas más que las que anunciaba la
    barra (60) y parecía no terminar. Ahora el tope cuenta todas."""
    import gui.distribution_fit as gdf
    win._load_file(DATA / "magnetita_Fe3O4.adt")
    win.mode_combo.setCurrentIndex(4)
    d = win.dist_panel
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("2D"))
    d.nbins.set_value(8)
    d.qbins.set_value(4)
    win.dist_use_sharp = True
    win._show_distribution_dialog = lambda r: None
    calls, max_iter = [], set()
    orig = gdf.fit_bhf_quad_distribution
    monkeypatch.setattr(gdf, "fit_bhf_quad_distribution",
                        lambda *a, **k: calls.append(1) or orig(*a, **k))
    orig_open = win._open_progress_dialog

    def open_spy(*a, **k):
        dlg, update, close = orig_open(*a, **k)

        def update_spy(payload):
            if isinstance(payload, dict) and "max_iter" in payload:
                max_iter.add(payload["max_iter"])
            return update(payload)
        return dlg, update_spy, close
    monkeypatch.setattr(win, "_open_progress_dialog", open_spy)
    win.on_fit()
    assert win.runtime_results.distribution_result is not None
    # El refinado anuncia su tope; si lo agota, la jacobiana de los errores
    # es una fase aparte con el suyo (2 ajustes por parámetro externo).
    assert 1 <= len(max_iter) <= 2
    assert len(calls) <= sum(max_iter) + 1          # + la evaluación final


def test_cancelar_detiene_un_ajuste_vbf_2d(win, monkeypatch):
    """Cada evaluación de VBF 2D puede tardar segundos: «Cancelar» se atiende
    dentro del ajuste no lineal, no solo entre evaluaciones externas."""
    import time
    import gui.distribution_fit as gdf
    from PySide6 import QtWidgets
    win._load_file(DATA / "magnetita_Fe3O4.adt")
    win.mode_combo.setCurrentIndex(4)
    d = win.dist_panel
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("VBF 2D"))
    previo = win.runtime_results.distribution_result
    llamadas = []

    def fit_cancelado(*a, progress=None, **k):
        assert progress is not None, "el ajuste VBF 2D no recibe sondeo de cancelación"
        boton = next(w for w in QtWidgets.QApplication.allWidgets()
                     if w.objectName() == "btn_cancel_fit" and w.isVisible())
        boton.click()
        llamadas.append(1)
        time.sleep(0.15)                    # supera el muestreo de 0.1 s
        progress()                          # aquí debe abortar
        raise AssertionError("el ajuste siguió tras «Cancelar»")
    monkeypatch.setattr(gdf, "fit_vbf_2d_distribution", fit_cancelado)
    errores = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "critical",
                        lambda *a, **k: errores.append(a[-1]))
    win.on_fit()
    assert errores == []                    # cancelado, no un error
    assert llamadas == [1]
    assert win.runtime_results.distribution_result is previo


def test_limites_de_parametros_tienen_etiqueta_en_todos_los_idiomas():
    """Cada parámetro del diálogo de límites tiene etiqueta en los 8 catálogos.

    Antes las etiquetas vivían en el propio diálogo solo en es/en/fr, y en el
    resto de idiomas caían al español.
    """
    import json
    from core.param_overrides import effective_specs
    catalogos = {loc: json.loads((Path("locales") / loc / "strings.json").read_text(encoding="utf-8"))
                 for loc in ("es", "en", "fr", "de", "pt", "ru", "ja", "ch")}
    for categoria in ("component", "calibration", "distribution", "fit_init", "peak_detection"):
        for nombre in effective_specs(categoria):
            for loc, cat in catalogos.items():
                assert cat.get(f"plimit.{nombre}"), (loc, categoria, nombre)



def test_parametros_de_componente_tienen_etiqueta_en_todos_los_idiomas(win):
    """Cada control de componente lleva su etiqueta traducida, nunca la clave.

    La polarización de Blume–Tjon salía como «slider.s_relax_polarization» en
    los 8 idiomas porque faltaba la clave.
    """
    import json
    from core.params import PARAM_ORDER
    for loc in ("es", "en", "fr", "de", "pt", "ru", "ja", "ch"):
        cat = json.loads((Path("locales") / loc / "strings.json").read_text(encoding="utf-8"))
        for nombre in PARAM_ORDER:
            assert cat.get(f"slider.s_{nombre}"), (loc, nombre)
    for ctl in win.components_panels[0].params.values():
        assert not ctl.label.text().startswith("slider."), ctl.label.text()

def test_bext_de_blume_tjon_en_el_panel(win):
    """El campo del imán (BEXT) sale solo en Blume–Tjon y va fijo por defecto,
    también tras «Liberar todos»: es un dato del experimento."""
    cp = win.components_panels[0]
    cp.type_combo.setCurrentText("BlumeTjon")
    ctl = cp.params["relax_bext"]
    assert ctl.is_fixed() and not ctl.isVisibleTo(cp)     # secundario fijo: plegado
    cp.set_show_more(True)
    assert ctl.isVisibleTo(cp)
    win._set_all_fixed(False)
    assert ctl.is_fixed() and not cp.params["relax_log_nu"].is_fixed()
    cp.type_combo.setCurrentText("Sextete")
    assert not ctl.isVisibleTo(cp)


def test_botones_estandar_de_qt_en_el_idioma_activo(app):
    """Los botones estándar de Qt salen en el idioma de la interfaz.

    Nunca se instalaba el traductor de Qt, así que «Cancel», «Yes» o los
    diálogos de fichero salían en inglés en los ocho idiomas.
    """
    from PySide6 import QtWidgets
    from gui.qt_translations import install_qt_translator
    try:
        assert install_qt_translator("es")
        caja = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
        assert caja.button(QtWidgets.QDialogButtonBox.Cancel).text().replace("&", "") == "Cancelar"
        assert not install_qt_translator("en")      # inglés: no hace falta traductor
        caja = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
        assert caja.button(QtWidgets.QDialogButtonBox.Cancel).text().replace("&", "") == "Cancel"
    finally:
        traductor = getattr(app, "_fitbauer_qt_translator", None)
        if traductor is not None:
            app.removeTranslator(traductor)
            app._fitbauer_qt_translator = None


def test_forma_czjzek_en_la_gui(win, tmp_path):
    """Czjzek solo se ofrece en P(ΔEQ) con dobletes; ajusta, informa y se guarda."""
    from mossbauer_i18n import tr
    d = win.dist_panel
    item = lambda code: d.shape_combo.model().item(d.shape_combo.findData(code))
    win.mode_combo.setCurrentIndex(1)                     # P(BHF)
    assert not item("Czjzek").isEnabled() and not item("Czjzek ext.").isEnabled()
    win._load_file(DATA / "sintetico_dist_deq.adt")
    win._show_distribution_dialog = lambda r: None
    win.mode_combo.setCurrentIndex(2)                     # P(ΔEQ)
    assert item("Czjzek").isEnabled() and item("Czjzek ext.").isEnabled()
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("Czjzek ext."))
    assert d.shape == "Czjzek ext." and d.delta_slope.isEnabled()
    # Con sextetes de campo fijo deja de tener sentido: vuelve a Histograma.
    d.fixed_bhf.set_value(30.0)
    d.field_enabled.setChecked(True)
    assert d.shape == "Histograma"
    # Elegirla de nuevo quita el campo (Czjzek va con dobletes).
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("Czjzek"))
    assert d.shape == "Czjzek" and not d.field_enabled.isChecked()
    d.bmin.set_value(0.0); d.bmax.set_value(2.5); d.nbins.set_value(40)
    win.on_fit()
    res = win.runtime_results.distribution_result
    assert res.shape == "Czjzek" and res.czjzek_sigma > 0 and res.czjzek_sigma_err > 0
    texto = "\n".join(win._build_report_lines())
    assert tr("rep.czjzek_sigma") in texto and tr("rep.czjzek_delta0") not in texto
    # El panel recoge la σ ajustada; los controles solo se ven con Czjzek.
    assert d.czjzek_sigma.value() == pytest.approx(res.czjzek_sigma, rel=1e-3)
    assert d._czjzek_box.isVisibleTo(d) and not d.czjzek_delta0.isVisibleTo(d)
    # σ fija: el ajuste la respeta.
    d.czjzek_sigma.set_value(0.35); d.czjzek_sigma.set_fixed(True)
    win.on_fit()
    res = win.runtime_results.distribution_result
    assert res.czjzek_sigma == pytest.approx(0.35) and res.czjzek_sigma_err is None
    # La sesión conserva la forma, σ y su «fijo».
    payload = win._session_payload()
    win.mode_combo.setCurrentIndex(1)
    assert not d._czjzek_box.isVisibleTo(d)
    d.czjzek_sigma.set_fixed(False); d.czjzek_sigma.set_value(0.2)
    win._apply_session_payload(payload)
    assert win.mode_combo.currentIndex() == 2 and d.shape == "Czjzek"
    assert d.czjzek_sigma.value() == pytest.approx(0.35) and d.czjzek_sigma.is_fixed()


def test_forma_le_caer_en_la_gui(win):
    """Le Caër es lo contrario del Czjzek: solo en P(ΔEQ) CON campo fijo."""
    d = win.dist_panel
    item = lambda code: d.shape_combo.model().item(d.shape_combo.findData(code))
    win._load_file(DATA / "sintetico_dist_deq.adt")
    win._show_distribution_dialog = lambda r: None
    win.mode_combo.setCurrentIndex(2)                     # P(ΔEQ), dobletes
    # Se puede elegir siempre en P(ΔEQ): al elegirla se activa el sextete con
    # campo (33 T, porque el BHF fijo arranca en 0). Antes salía en gris.
    assert item("Le Caër").isEnabled() and item("Czjzek").isEnabled()
    assert not d.field_enabled.isChecked() and d.fixed_bhf.value() == 0.0
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("Le Caër"))
    assert d.shape == "Le Caër" and d._czjzek_box.isVisibleTo(d)
    assert d.field_enabled.isChecked() and d.effective_fixed_bhf() == 33.0
    assert not d.czjzek_delta0.isVisibleTo(d)
    d.bmin.set_value(-2.0); d.bmax.set_value(2.0); d.nbins.set_value(21)
    win.on_fit()
    res = win.runtime_results.distribution_result
    assert res.shape == "Le Caër" and res.czjzek_sigma > 0
    # Sin campo deja de tener sentido: vuelve a Histograma.
    d.field_enabled.setChecked(False)
    assert d.shape == "Histograma"


def test_correlaciones_en_estado_y_parametros(win):
    """El panel de estado muestra la matriz de correlación como tabla de
    colores: en P(ΔEQ) con Γ libre, la compensación Γ ↔ σ(ΔEQ); en el
    discreto, entre los parámetros libres. El informe lleva la matriz y el
    PDF su mapa de calor."""
    import numpy as np
    from mossbauer_i18n import tr
    win._show_distribution_dialog = lambda r: None
    win._load_file(DATA / "sintetico_dist_deq.adt")
    win.mode_combo.setCurrentIndex(2)                     # P(ΔEQ)
    d = win.dist_panel
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("Gaussiana"))
    d.delta.set_value(0.2408); d.delta.set_fixed(False)
    d.gamma.set_value(0.2); d.gamma.set_fixed(False)
    d.bmin.set_value(0.0); d.bmax.set_value(2.5); d.nbins.set_value(40)
    win.on_fit()
    ip = win.info_panel
    assert ip.corr_labels == ["δ", "Γ", tr("info.p_mean", var="ΔEQ"),
                              tr("info.p_width", var="ΔEQ")]
    # La media y la anchura de P se rotulan como tales, y cada gaussiana
    # lleva su σ junto a su μ.
    texto0 = ip.text.toPlainText()
    assert tr("info.p_width", var="ΔEQ") in texto0
    assert "vbf1_mu" in texto0 and "vbf1_sigma" in texto0
    m = np.asarray(ip.corr_matrix)
    assert np.allclose(m, m.T, equal_nan=True) and np.allclose(np.diag(m), 1.0)
    assert m[1, 3] < -0.9                                 # Γ ↔ σ(ΔEQ)
    html = ip.text.toHtml()
    assert "<table" in html and "bgcolor" in html
    texto = ip.text.toPlainText()
    assert tr("info.corr_matrix_title") in texto
    assert "χ²red=" in texto and "dof=0 " not in texto      # bondad real
    informe = "\n".join(win._build_report_lines())
    assert tr("info.corr_matrix_title") in informe and "| 2 Γ |" in informe
    assert win._correlation_report_figure() is not None
    win.mode_combo.setCurrentIndex(0)
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.on_fit()
    assert ip.corr_labels and "s1_bhf" in ip.corr_labels
    assert len(ip.corr_labels) == np.asarray(ip.corr_matrix).shape[0]
    assert win._correlation_report_figure() is not None


def test_errores_de_los_globales_en_el_histograma_2d(win):
    """En 2D la covarianza de los globales también sale de la jacobiana por
    diferencias centradas (antes, de la de least_squares, o nada si se agotaba
    el presupuesto)."""
    win._load_file(DATA / "magnetita_Fe3O4.adt")
    win._show_distribution_dialog = lambda r: None
    win.mode_combo.setCurrentIndex(4)                     # P(BHF, ΔEQ) 2D
    d = win.dist_panel
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("2D"))
    d.nbins.set_value(10)
    d.qbins.set_value(5)
    d.gamma.set_fixed(False)
    sigmas = []
    for g0 in (0.30, 0.40):                               # dos arranques
        d.gamma.set_value(g0)
        win.on_fit()
        cov = win.runtime_results.distribution_result.global_cov
        assert cov and cov[("dist_gamma", "dist_gamma")] > 0
        assert ("dist_P_mean", "dist_P_mean") not in cov   # sin momentos en 2D
        sigmas.append(cov[("dist_gamma", "dist_gamma")] ** 0.5)
    # Estable: con la jacobiana de least_squares cambiaba ×3 entre ajustes.
    assert max(sigmas) / min(sigmas) < 1.5


def test_alpha_en_directo_reajusta_el_histograma(win):
    """Tras un primer ajuste del histograma P(BHF), cambiar α reajusta solo (sin
    diálogo de progreso ni entrada en el historial) y redibuja la ventana P(BHF)
    abierta, que ya no es modal; cerrada, el directo no la reabre. Con otra
    forma que no use α no hay directo."""
    win._load_file(DATA / "sintetico_dist_bhf_bimodal.adt")
    win.mode_combo.setCurrentIndex(1)                     # P(BHF)
    d = win.dist_panel
    _fix_dist_globals(d)
    d._set_log_alpha(-2.0)
    assert not win._alpha_live_timer.isActive()           # sin ajuste previo, nada
    win.on_fit()
    dlg = win._dist_dialog_1d
    assert dlg.isVisible() and not dlg.isModal()
    r0 = win.runtime_results.distribution_result
    assert r0.shape == "Histograma" and r0.alpha == pytest.approx(1e-2)
    n_hist = len(win.fit_history)
    opened = []
    win._open_progress_dialog = lambda *a, **k: opened.append(a)

    d._set_log_alpha(3.0)                                 # preajuste / L-curve
    assert win._alpha_live_timer.isActive()
    win._alpha_live_timer.stop()
    win._live_alpha_refit()
    r1 = win.runtime_results.distribution_result
    assert r1 is not r0 and r1.alpha == pytest.approx(1e3)
    assert win._dist_dialog_1d is dlg and dlg.isVisible()  # la misma ventana, redibujada
    assert not opened and len(win.fit_history) == n_hist

    d.log_alpha.spin.setValue(1.0)                        # campo o deslizador
    assert win._alpha_live_timer.isActive()
    win._alpha_live_timer.stop()
    dlg.close()
    win._live_alpha_refit()
    assert win.runtime_results.distribution_result.alpha == pytest.approx(10.0)
    assert not dlg.isVisible()                            # cerrada: no se reabre

    d.shape_combo.setCurrentIndex(d.shape_combo.findData("VBF"))
    d._set_log_alpha(0.0)
    assert not win._alpha_live_timer.isActive()


def test_tipos_y_formas_se_muestran_traducidos(qapp):
    """El selector de tipo mostraba los códigos internos («Sextete», «Doblete»,
    «Relajacion») en cualquier idioma, y la barra de estado e informes las
    formas de distribución («Histograma»). Ahora se ve el rótulo del idioma,
    pero ``currentText()``/``setCurrentText()``/``kind`` siguen con el código."""
    from mossbauer_i18n import get_language, set_language
    from core.params import COMPONENT_KINDS
    from gui.distribution_panel import DistributionPanel
    from gui.panels import ComponentPanel
    original = get_language()
    try:
        set_language("en")
        cp = ComponentPanel(1)
        shown = [cp.type_combo.itemText(i) for i in range(cp.type_combo.count())]
        assert shown[:4] == ["Sextet", "Doublet", "Singlet", "Relaxation"]
        assert not set(shown) & set(COMPONENT_KINDS) - {"BlumeTjon"}
        cambios = []
        cp.type_combo.codeChanged.connect(cambios.append)
        cp.type_combo.setCurrentText("Doblete")              # por código
        assert cp.kind == "Doblete" and cp.type_combo.currentText() == "Doblete"
        assert cp.type_combo.currentLabel() == "Doublet"
        cp.type_combo.setCurrentText("Singlet")              # o por rótulo
        assert cp.kind == "Singlete" and cambios == ["Doblete", "Singlete"]
        assert DistributionPanel.shape_label("Histograma") == "Histogram"
        assert DistributionPanel.shape_label("2D").endswith("2D")
        set_language("es")
        assert ComponentPanel(1).type_combo.itemText(1) == "Doblete"
    finally:
        set_language(original)


def test_cargar_datos_con_calibracion_fijada_desmarca_ajustar_vmax(win):
    """Tras calibrar con el α-Fe, «Ajustar Vmax» seguía marcado al abrir la
    muestra y el ajuste reajustaba la Vmax con un BHF que no es 33 T. Con
    una calibración fijada se desmarca al cargar (y se avisa); sin ninguna
    se respeta (se está calibrando). La calibración trae también el δ(α-Fe)."""
    win.calibration_info = None
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.calib.fit_velocity.setChecked(True)
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    assert win.calib.fit_velocity.isChecked()                # calibrando: se respeta
    win.calibration_info = {"source": "local", "velocity_calibrated": 12.0,
                            "isomer_shift": -0.11, "sextet_pattern": "normos"}
    win._load_file(DATA / "hematita_Fe2O3.adt")
    assert not win.calib.fit_velocity.isChecked()
    assert win.calib.vmax.value() == pytest.approx(12.0)
    assert win.calibration_iso_ref() == pytest.approx(-0.11)
    from mossbauer_i18n import tr
    assert tr("status.fit_vmax_released") in win.statusBar().currentMessage()


def test_distribucion_con_nitido_da_el_reparto_de_area(win, monkeypatch):
    """Con nítidos, la distribución y cada nítido dan su % de área completa
    (panel e informe). Sintético: α-Fe ≈ 15.2 % del área."""
    from PySide6 import QtWidgets
    monkeypatch.setattr(QtWidgets.QDialog, "exec", lambda self: 0)
    win._load_file(DATA / "sintetico_dist_bhf_nitido.adt")
    win.load_session_file(DATA / "sintetico_dist_bhf_nitido_session.json")
    win.on_fit_distribution()
    split = win.runtime_results.distribution_result.area_split
    assert [s[1] for s in split] == [0, 1]
    assert sum(s[3] for s in split) == pytest.approx(100.0)
    assert split[1][3] == pytest.approx(15.2, abs=1.0)
    texto = "\n".join(win._build_report_lines())
    from mossbauer_i18n import tr
    assert tr("rep.area_split_header") in texto


def test_int2_del_nitido_se_refina_en_la_distribucion(win, monkeypatch):
    """Con «Fijo» desmarcado, el int2 de un nítido magnético entra en el
    refinado global (antes se ignoraba) y vuelve al panel en su convenio; el
    sintético es α-Fe de polvo (3:2:1, int2 = 2)."""
    from PySide6 import QtWidgets
    monkeypatch.setattr(QtWidgets.QDialog, "exec", lambda self: 0)
    win._load_file(DATA / "sintetico_dist_bhf_nitido.adt")
    win.load_session_file(DATA / "sintetico_dist_bhf_nitido_session.json")
    cp = win.components_panels[0]
    for name in ("delta", "quad", "bhf", "gamma1"):
        cp.params[name].set_fixed(True)
    cp.params["int2"].set_fixed(False)
    cp.params["int2"].set_value(3.0)
    win.on_fit_distribution()
    r = win.runtime_results.distribution_result
    outer = r.global_values["outer"]
    (fila,) = [o for o in outer if o[0] == win._param_display_name("s1_int2")]
    assert cp.params["int2"].value() == pytest.approx(fila[1], abs=0.006)
    assert abs(cp.params["int2"].value() - 2.0) < 0.6
    assert r.global_values["n_outer"] >= 1


def test_limites_de_parametros_se_aplican_sin_reiniciar(win):
    """Guardar el diálogo de límites cambia al momento el rango, el paso y los
    decimales de los controles (antes había que reiniciar), sin tocar los
    valores: si uno queda fuera del rango nuevo, el rango se amplía."""
    from core import param_overrides
    from gui import minima_analysis
    ctl = win.components_panels[0].params["gamma1"]
    ctl.set_value(0.5)
    param_overrides.save_raw({
        "component": {"gamma1": {"lo": 0.1, "hi": 0.3, "step": 0.002, "decimals": 3}},
        "calibration": {"baseline": {"lo": 0.9, "hi": 1.1}},
        "fit_init": {"sextet_bhf_min": {"default": 12.0}},
    })
    win.apply_param_limits()
    assert ctl.spin.decimals() == 3 and ctl.spin.singleStep() == pytest.approx(0.002)
    assert ctl.value() == pytest.approx(0.5)               # el valor no cambia
    assert ctl.spin.minimum() == pytest.approx(0.1) and ctl.spin.maximum() == pytest.approx(0.5)
    assert win.calib.baseline.spin.maximum() == pytest.approx(1.1)
    try:
        from core import component_detection
        assert component_detection._FI["sextet_bhf_min"].default == 12.0
    finally:
        param_overrides.save_raw({})                       # no contaminar otros tests
        minima_analysis.reload_param_specs()


def test_parametro_en_su_cota_se_marca_en_el_panel(win):
    """Tras un ajuste, el parámetro que queda en su cota se ve en el panel
    (borde naranja, «⚠» y el aviso en el globo); los demás no. La marca se
    quita en cuanto el usuario cambia el valor y no vuelve al refrescar."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data_sample"
    win._open_spectrum(root / "Fe3O4.adt")
    win.load_session_file(root / "Fe3O4_session.json")
    cp = win.components_panels[1]
    ctl = cp.params["gamma1"]
    ctl.set_value(0.45)
    ctl.apply_fit_limits(None, 0.35)
    win.on_fit()
    assert any("comp. 2" in a for a in win._bound_warnings())
    assert ctl.bound_hit and "0.35" in ctl.bound_hit
    assert ctl.label.text().endswith("⚠")
    assert "#d97706" in ctl.spin.styleSheet()
    assert ctl.label.toolTip().startswith("⚠")
    assert cp.params["delta"].bound_hit == ""
    assert "#d97706" not in cp.params["delta"].spin.styleSheet()
    ctl.spin.setValue(0.30)                                 # el usuario lo cambia
    assert ctl.bound_hit == "" and not ctl.label.text().endswith("⚠")
    assert ctl.spin.styleSheet() == ""
    win._update_info_panel()
    assert ctl.bound_hit == ""


def test_gamma2_gamma3_son_cocientes_en_el_globo(win):
    """Γ2/Γ3 son cocientes respecto a Γ1: el globo da la anchura en mm/s."""
    cp = win.components_panels[0]
    cp.params["gamma1"].spin.setValue(0.30)
    cp.params["gamma2"].spin.setValue(2.0)
    tip = cp.params["gamma2"].label.toolTip()
    assert "0.6 mm/s" in tip and "Γ₁" in tip
    cp.apply_values({"s1_gamma1": 0.25, "s1_gamma3": 1.5})  # volcado de un ajuste
    assert "0.375 mm/s" in cp.params["gamma3"].label.toolTip()


def test_cotas_de_ajuste_por_componente(win):
    """Cotas propias de un parámetro de una componente: sustituyen a la
    general en el lado dado, el valor de partida fuera de ellas se lleva a la
    cota, el resultado en la cota se avisa y la sesión las conserva."""
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data_sample"
    win._open_spectrum(root / "Fe3O4.adt")
    win.load_session_file(root / "Fe3O4_session.json")
    from PySide6 import QtWidgets
    from gui.fit_limits_dialog import ComponentLimitsDialog, ParamLimitsDialog
    cp = win.components_panels[1]
    ctl = cp.params["gamma1"]
    # En el panel no hay casillas: se editan en una ventanita (clic derecho)
    # o en la tabla de Ajuste › Cotas por componente.
    assert [e.objectName() for e in ctl.findChildren(QtWidgets.QLineEdit)] == ["qt_spinbox_lineedit"]
    ctl.set_value(0.45)
    dlg = ParamLimitsDialog(cp, ctl, "Γ", "gamma1")
    assert dlg.ed_hi.placeholderText() == "4"            # la general, de referencia
    dlg.ed_hi.setText("0,35")
    dlg._accept()
    assert ctl.fit_limits() == (None, 0.35)
    assert ctl.label.text().endswith("↔")
    state = win._build_state(validate_params=True)
    assert state is not None
    assert state.bounds["s2_gamma1"][1] == pytest.approx(0.35)
    assert state.values["s2_gamma1"] == pytest.approx(0.35)          # llevado a la cota
    assert "s1_gamma1" not in win._model_state().user_bounds
    win.on_fit()
    res = win.runtime_results.fit_result
    assert res.values["s2_gamma1"] <= 0.35 + 1e-9
    assert any("comp. 2" in a for a in win._bound_warnings())
    payload = win._session_payload()
    assert payload["model_state"]["bounds_user"] == {"s2_gamma1": [None, 0.35]}
    # La tabla enseña la misma cota y puede quitarla.
    tabla = ComponentLimitsDialog(win)
    fila = next(r for r, (c, _lo, _hi) in enumerate(tabla._rows) if c is ctl)
    assert tabla._rows[fila][2].text() == "0.3500"
    tabla._rows[fila][1].setText("abc")
    tabla._accept()
    assert tabla.error.isVisibleTo(tabla) and ctl.fit_limits() == (None, 0.35)
    tabla._clear_all()
    tabla._accept()
    assert ctl.fit_limits() == (None, None) and not ctl.label.text().endswith("↔")
    win._apply_session_payload(json.loads(json.dumps(payload)))
    assert win.components_panels[1].params["gamma1"].fit_limits() == (None, 0.35)
    win.mark_saved()


def test_rotulo_de_calibracion_traduce_el_origen(win):
    """El rótulo no muestra el código interno del origen («[local]») y, en una
    calibración local, enseña el nombre del fichero."""
    import mossbauer_i18n as i18n
    win.calibration_info = {"source": "local", "calibration_sample": "calibration",
                            "calibration_file_name": "calibration.ADT",
                            "velocity_calibrated": 12.03, "isomer_shift": -0.11}
    prev = i18n.get_language() if hasattr(i18n, "get_language") else "es"
    try:
        i18n.set_language("es")
        win._refresh_calib_label()
        txt = win.calib_label.text()
        assert "Calibración local: calibration.ADT" in txt and "[" not in txt
        i18n.set_language("en")
        win._refresh_calib_label()
        assert "Local calibration: calibration.ADT" in win.calib_label.text()
    finally:
        i18n.set_language(prev)


def test_panel_de_estado_legible(win):
    """El panel lista las componentes activas con su tipo, los fijos con su
    rótulo (sin claves internas ni la I₃ oculta) y parte las líneas largas
    al ancho del panel («Ampliar» para verlo grande)."""
    from pathlib import Path
    from PySide6 import QtWidgets
    root = Path(__file__).resolve().parents[1] / "data_sample"
    win._open_spectrum(root / "Fe3O4.adt")
    win.load_session_file(root / "Fe3O4_session.json")
    win.components_panels[0].type_combo.setCurrentText("Doblete")
    txt = win.info_panel.text.toPlainText()
    assert "(Doblete)" in txt or "(Doublet)" in txt
    fijos = [l for l in txt.splitlines() if "s1_" in l or "s2_" in l or "curv3" in l]
    assert not fijos, fijos
    assert win.info_panel.text.lineWrapMode() == QtWidgets.QTextEdit.LineWrapMode.WidgetWidth
    assert win._param_short_name("s2_quad").endswith("(2)")
    win.mark_saved()


def test_indicador_de_diagnostico_tras_ajustar(win):
    """Tras ajustar, abajo a la izquierda queda un indicador pulsable con el
    veredicto de todas las comprobaciones, que abre la ventana de diagnóstico;
    la estrategia local hace un único arranque."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data_sample"
    win._open_spectrum(root / "Fe3O4.adt")
    win.load_session_file(root / "Fe3O4_session.json")
    win.n_components_spin.setValue(1)
    win.on_fit()
    assert not win.fit_indicator.isHidden()
    assert "✗" in win.fit_indicator.text()                       # χ²red ≫ 3 con un sextete
    win.fit_indicator.click()
    dlg = win._fit_diag_dialog
    assert dlg.isVisible() and dlg.table.rowCount() >= 6
    dlg.close()
    win.load_session_file(root / "Fe3O4_session.json")
    win.strategy_combo.setCurrentText("local")
    assert win.max_step_spin.isEnabled()
    win.max_step_spin.setValue(0.02)
    win.on_fit()
    res = win.runtime_results.fit_result
    assert res.n_starts == 1 and res.best_start["label"] == "local"
    assert win._session_payload()["model_state"]["fit_strategy"] == "local"
    win.mark_saved()


def test_autoajustar_el_residuo_conserva_las_componentes(win, monkeypatch):
    """«Autoajustar el residuo»: con solo el sitio A de la magnetita, añade el
    sitio B sin mover el A (fijo durante el ajuste, con su «fijo» restaurado);
    repetido, lo que queda es ruido y se descarta por ΔBIC."""
    from pathlib import Path
    from PySide6 import QtWidgets
    avisos = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "information",
                        staticmethod(lambda *a, **k: avisos.append(a[2]) or 0))
    root = Path(__file__).resolve().parents[1] / "data_sample"
    win._open_spectrum(root / "Fe3O4.adt")
    win.load_session_file(root / "Fe3O4_session.json")
    win.on_fit()
    win.n_components_spin.setValue(1)
    c1 = win.components_panels[0].params
    c1["bhf"].set_fixed(True)
    antes = {k: c1[k].value() for k in ("bhf", "delta", "gamma1", "depth")}
    fijos = {k: c.is_fixed() for k, c in c1.items()}
    win.on_auto_fit_residual()
    activas = [(c.idx, c.kind) for c in win._active_component_states()]
    assert activas == [(1, "Sextete"), (2, "Sextete")]
    assert {k: c1[k].value() for k in antes} == antes
    assert {k: c.is_fixed() for k, c in c1.items()} == fijos
    res = win.runtime_results.fit_result
    assert res.values["s2_bhf"] == pytest.approx(46.1, abs=0.5)
    win.on_auto_fit_residual()
    assert [(c.idx, c.kind) for c in win._active_component_states()] == activas
    assert win.runtime_results.fit_result is res and avisos
    win.mark_saved()


def test_diagnostico_tras_ajuste_de_distribucion(win):
    """Un ajuste de distribución deja en el indicador las comprobaciones
    propias (borde y paso de la malla), no solo χ² y residuo."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data_sample"
    win._open_spectrum(root / "sintetico_dist_bhf_bimodal.adt")
    win.load_session_file(root / "sintetico_dist_bhf_bimodal_session.json")
    win.dist_panel.bmax.set_value(46.0)
    win.on_fit_distribution()
    checks = {c.key: c for c in win.fit_checks()}
    assert {"edge", "mesh", "convergence"} <= set(checks)
    assert checks["edge"].status == "warn"
    assert not win.fit_indicator.isHidden()
    win.mark_saved()


def test_panel_de_informacion_parte_lineas_y_ampliable(win, app):
    """Las líneas largas se parten al ancho del panel (sin barra horizontal)
    y «Ampliar» abre una ventana aparte con el mismo contenido, que sigue a
    cada actualización."""
    from PySide6 import QtWidgets
    p = win.info_panel
    assert p.text.lineWrapMode() == QtWidgets.QTextEdit.LineWrapMode.WidgetWidth
    p.set_lines(["línea larga " * 30, "segunda"])
    p.btn_expand.click()
    dlg = p._large
    assert dlg.isVisible() and "segunda" in dlg.view.toPlainText()
    p.set_lines(["otra cosa"])
    assert "otra cosa" in dlg.view.toPlainText()
    dlg.close()


def test_panel_de_estado_con_errores(win):
    """Tras ajustar, los parámetros libres llevan «± error» en el panel; si
    se toca la casilla después, queda «± —» (el ± está siempre) y los fijos
    llevan «(fijo)»."""
    from pathlib import Path
    from gui.model_workflow import format_value_error
    assert format_value_error(49.90612, 0.0312) == "49.906 ± 0.031"
    assert format_value_error(0.1965, None) == "0.1965"
    root = Path(__file__).resolve().parents[1] / "data_sample"
    win._open_spectrum(root / "Fe3O4.adt")
    win.load_session_file(root / "Fe3O4_session.json")
    win.on_fit()
    txt = win.info_panel.text.toPlainText()
    linea = next(l for l in txt.splitlines() if "BHF=" in l)
    assert linea.count("±") == 3, linea
    # Derivados propagados con la covarianza: Γ₂/Γ₃ reales e intensidades.
    lineas = txt.splitlines()
    i = next(k for k, l in enumerate(lineas) if "BHF=" in l)
    gam, prof = lineas[i + 1], lineas[i + 3]
    assert gam.count("±") == 3, gam
    assert prof.count("±") >= 3, prof        # profundidad + I₁, I₂ libres
    ctl = win.components_panels[0].params["bhf"]
    ctl.spin.setValue(ctl.value() + 1.0)
    win._update_info_panel()
    linea = next(l for l in win.info_panel.text.toPlainText().splitlines() if "BHF=" in l)
    assert "BHF=" in linea and linea.split(",")[0].endswith("± — T"), linea
    assert "± —:" in win.info_panel.text.toPlainText()      # la leyenda
    # Un cambio por debajo del redondeo de la casilla no lo quita.
    ctl.spin.setValue(ctl.value() - 1.0)
    win._update_info_panel()
    linea = next(l for l in win.info_panel.text.toPlainText().splitlines() if "BHF=" in l)
    assert "± —" not in linea, linea
    # Fijo: «(fijo)» en vez de error.
    from gui.model_workflow import _value_error_always
    assert _value_error_always(1.0, None, ".4g", mark="(fijo)") == "1 (fijo)"
    assert _value_error_always(0.2, None, ".4g") == "0.2 ± —"
    win.mark_saved()


def test_calibracion_guarda_sigmas_y_delta_corregido_con_error(win):
    """La calibración desde el α-Fe ajustado guarda σ(Vmax) y σ(IS) y el δ
    referido al α-Fe sale con su error combinado."""
    import datetime as dt
    import math
    from pathlib import Path
    from core.instruments import CalibrationRecord
    rec = CalibrationRecord(date=dt.date(2026, 1, 1), vmax=12.0, isomer_shift=-0.11,
                            vmax_uncertainty=0.002, isomer_shift_uncertainty=0.003)
    back = CalibrationRecord.from_dict(rec.to_dict())
    assert (back.vmax_uncertainty, back.isomer_shift_uncertainty) == (0.002, 0.003)
    assert CalibrationRecord.from_dict({"date": "2026-01-01", "vmax": 12}).vmax_uncertainty is None

    root = Path(__file__).resolve().parents[1] / "data_sample"
    win._open_spectrum(root / "Fe3O4.adt")
    win.load_session_file(root / "Fe3O4_session.json")
    win.on_fit()
    entry = win._current_calibration_entry()
    assert entry["isomer_shift_uncertainty"] and entry["isomer_shift_uncertainty"] > 0
    win.calibration_info = {"source": "local", "velocity_calibrated": 12.03,
                            "isomer_shift": -0.11, "isomer_shift_uncertainty": 0.003,
                            "vmax_uncertainty": 0.002, "sextet_pattern": "normos"}
    cs = win.components_panels[0].to_view_state()
    s_d = win.runtime_results.fit_result.errors["s1_delta"]
    txt = win.corrected_delta_text(cs, win.calibration_iso_ref(), win.runtime_results.fit_result)
    dc = cs.value("delta") - win.calibration_iso_ref()
    vmax = abs(win.calib.to_view_state().vmax)
    esperado = math.sqrt(s_d ** 2 + 0.003 ** 2 + (abs(dc) * 0.002 / vmax) ** 2)
    from gui.model_workflow import format_value_error
    assert format_value_error(dc, esperado) in txt, txt
    win.calibration_info = {"source": "local", "velocity_calibrated": 12.03,
                            "isomer_shift": -0.11, "sextet_pattern": "normos"}
    txt = win.corrected_delta_text(cs, win.calibration_iso_ref(), win.runtime_results.fit_result)
    assert "±" in txt and "σ" in txt                 # solo el del ajuste, y lo dice
    win.calibration_info = {}
    win.mark_saved()


def test_acerca_de_con_autores_y_agradecimientos(win, app, monkeypatch):
    """«Acerca de» muestra los autores, la sección de agradecimientos (con
    los colaboradores de APP_ACKNOWLEDGMENTS) y el enlace al repositorio."""
    from PySide6 import QtCore, QtWidgets
    import gui.help as gh
    from core.constants import APP_AUTHORS, APP_REPO_URL
    monkeypatch.setattr(gh, "APP_ACKNOWLEDGMENTS", (("Ana Prueba", "pruebas"),))
    textos = []

    def leer_y_cerrar():
        dlg = win._about_dialog
        textos.extend(lb.text() for lb in dlg.findChildren(QtWidgets.QLabel))
        dlg.reject()
    QtCore.QTimer.singleShot(0, leer_y_cerrar)
    win.on_about()
    todo = "\n".join(textos)
    for autor in APP_AUTHORS:
        assert autor in todo
    assert "Ana Prueba" in todo and APP_REPO_URL in todo
    assert "matelec.qfa.uam.es" in todo and "/fitbauer/" in todo
    from mossbauer_i18n import tr
    assert tr("help.about_thanks") in todo


def test_candados_fijan_y_vuelven_a_como_estaba(win):
    """Candado por componente y global: fijar recuerda lo fijado a mano y
    liberar vuelve a eso; liberar una componente tras un «fijar todo» global
    usa lo que había antes del global; el menú fija/libera todos."""
    from gui.fix_lock import FIXED, FREE, PARTIAL
    from mossbauer_i18n import tr
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    cp = win.components_panels[0]

    def fijos():
        return {id(c): c.is_fixed() for c in win._lockable_controls()}

    antes = fijos()
    assert cp.fix_group.state() == PARTIAL
    cp.lock_btn.click()
    assert cp.fix_group.state() == FIXED
    assert not cp.params["int3"].isVisible() and cp.params["int3"].is_fixed()
    cp.lock_btn.click()
    assert fijos() == antes

    win.btn_sim_free_all.click()
    assert win.fix_group.state() == FIXED and cp.fix_group.state() == FIXED
    assert win.btn_sim_free_all.text() == tr("fixlock.restore")
    cp.lock_btn.click()                     # desde el global: solo la componente
    comp = {id(c) for c in cp.lockable_params()}
    assert {k: v for k, v in fijos().items() if k in comp} == {
        k: v for k, v in antes.items() if k in comp}
    assert win.calib.baseline.is_fixed()
    cp.lock_btn.click()
    win.btn_sim_free_all.click()
    assert fijos() == antes

    # Rápido: fijar no cambia la curva, así que no se recalcula ni redibuja
    # (antes, un refresco del gráfico por cada parámetro).
    llamadas = []
    win._refresh_plot = lambda *a, **k: llamadas.append(1)
    cp.lock_btn.click()
    win.btn_sim_free_all.click()
    assert llamadas == []
    assert win._dirty

    win.fix_group.set_all(False)
    assert win.fix_group.state() == FREE
    assert cp.params["int3"].is_fixed()     # nunca se libera
    win.btn_sim_free_all.click()
    win.btn_sim_free_all.click()            # sin memoria parcial: libera todo
    assert win.fix_group.state() == FREE


def test_menus_por_pasos_del_trabajo(win):
    """La barra sigue ``MENU_LAYOUT`` y cada atajo está en el menú que dice."""
    from gui.menu_builder import MENU_LAYOUT, SHORTCUT_REGISTRY
    from mossbauer_i18n import tr
    titulos = [a.text() for a in win.menuBar().actions()]
    assert titulos == [tr(k) for k, _ in MENU_LAYOUT] + [tr("menu.help")]
    from gui.menu_builder import menu_items_by_top
    en_menu = menu_items_by_top()
    for action_id, menu_key, _, _ in SHORTCUT_REGISTRY:
        assert action_id in win._action_registry, action_id
        if menu_key == "menu.help":
            continue
        if action_id in ("file.import_normos_job", "file.export_normos_job",
                         "file.import_wmoss_po", "file.import_winnormos_pxp"):
            assert en_menu["@other_programs"] == menu_key
        else:
            assert en_menu[action_id] == menu_key, action_id
    # El diagnóstico se activa al haber comprobaciones.
    assert not win.act_fit_diagnostics.isEnabled()


def test_ventana_de_opciones_avanzadas_refleja_y_cambia_el_estado(win):
    """La ventana con pestañas cambia las mismas opciones que leía el menú
    (y que guarda la sesión), y se actualiza si cambian por otro lado."""
    from PySide6 import QtWidgets
    win.on_advanced_options()
    dlg = win._adv_dialog
    assert dlg.isVisible() and dlg.tabs.count() == 5
    combos = dlg.findChildren(QtWidgets.QComboBox)
    textos = {a.text().replace("&", ""): a for a in win.likelihood_action_group.actions()}
    lik = next(c for c in combos if c.itemText(0) in textos or c.itemText(1) in textos)
    i_poisson = next(i for i in range(lik.count())
                     if textos.get(lik.itemText(i)) is not None
                     and textos[lik.itemText(i)] is win.likelihood_action_group.actions()[1])
    lik.activated.emit(i_poisson)
    assert win.likelihood == "poisson"
    # Al revés: el estado cambia fuera (p. ej. al cargar una sesión).
    win.likelihood_action_group.actions()[0].trigger()
    assert win.likelihood == "gauss" and lik.currentIndex() != i_poisson
    checks = {c.text(): c for c in dlg.findChildren(QtWidgets.QCheckBox)}
    cb = checks[win.act_wide_delta.text().replace("&", "")]
    cb.setChecked(not win.act_wide_delta.isChecked())
    assert win.wide_delta == cb.isChecked()
    win.act_wide_delta.setChecked(False)
    assert not cb.isChecked()
    spins = dlg.findChildren(QtWidgets.QSpinBox)
    sp = next(s for s in spins if s.value() == win._multistart_spin.value()
              and s.maximum() == win._multistart_spin.maximum())
    sp.setValue(3)
    assert win.multistart_n == 3
    dlg.close()


def test_panel_de_componente_en_dos_niveles(win, app):
    """Plegado se ve lo básico; los secundarios fijos van tras «Más (n)» y
    uno secundario LIBRE se ve siempre, porque se ajusta."""
    cp = win.components_panels[0]
    cp.type_combo.setCurrentText("Sextete")
    cp._set_quad_treatment("1st_order")
    cp._set_intensity_mode("free")
    cp.set_show_more(False)
    app.processEvents()
    assert {"delta", "quad", "bhf", "gamma1", "depth"} <= _visibles(cp)
    ocultos = set(cp._hidden_secondary())
    assert ocultos and not (ocultos & _visibles(cp))
    assert cp.more_btn.isVisibleTo(cp) and str(len(ocultos)) in cp.more_btn.text()
    # Una sesión libera Γ2 estando plegado: aparece sin tocar nada.
    cp.params["gamma2"].set_fixed(False)
    app.processEvents()
    assert "gamma2" in _visibles(cp)
    cp.more_btn.click()
    app.processEvents()
    assert _visibles(cp) == cp.relevant_params()
    # Ocultar no cambia lo que se ajusta.
    claves = set(win.active_param_keys())
    cp.more_btn.click()
    assert set(win.active_param_keys()) == claves
    # El botón está siempre: sin nada que plegar, visible y desactivado.
    from gui.panels import SECONDARY_PARAMS
    for n in SECONDARY_PARAMS:
        if n in cp.params:
            cp.params[n].set_fixed(False)
    cp.set_show_more(False)
    app.processEvents()
    assert cp.more_btn.isVisibleTo(cp) and not cp.more_btn.isEnabled()
    assert "gamma2" in _visibles(cp)
    # Fijar uno a la vista no lo esconde de golpe: el botón ofrece ocultarlo.
    cp.params["gamma2"].set_fixed(True)
    app.processEvents()
    assert "gamma2" in _visibles(cp)
    assert cp.more_btn.isEnabled() and "(1)" in cp.more_btn.text()
    cp.more_btn.click()
    app.processEvents()
    assert "gamma2" not in _visibles(cp) and cp.more_btn.isEnabled()
    cp.type_combo.setCurrentText("Singlete")
    app.processEvents()
    assert cp.more_btn.isVisibleTo(cp)


def test_modo_guiado_pasos_y_arreglos(win, app):
    """Vista › Modo guiado: el panel lateral sigue los pasos (cargar,
    detectar, ajustar, diagnóstico, resultado) y ofrece el arreglo de cada
    aviso; la preferencia se guarda."""
    from pathlib import Path
    from PySide6 import QtWidgets
    win.show()
    win.act_guided_mode.setChecked(True)
    app.processEvents()
    panel = win.guided_panel
    # El asistente sustituye a la columna izquierda (pestañas), no añade otra.
    assert win._main_splitter.indexOf(win._left_tabs) == 0
    assert win._left_tabs.widget(0) is win._left_scroll and win._left_tabs.widget(1) is panel
    assert win._left_tabs.currentWidget() is panel and win._ui_preferences_state().guided_mode
    panel.refresh()
    assert not panel.s_comp.isEnabled() and not panel.s_fit.isEnabled()
    win._open_spectrum(Path(__file__).resolve().parents[1] / "data_sample" / "Fe3O4.adt")
    panel.refresh()
    assert panel.s_comp.isEnabled() and "Fe3O4.adt" in panel.s_file.status.text()
    panel.btn_detect.click()
    panel.refresh()
    assert [c.kind for c in win._active_component_states()] == ["Sextete", "Sextete"]
    panel.btn_fit.click()
    panel.refresh()
    assert win.runtime_results.fit_result is not None
    assert panel.table.rowCount() == 2 and panel.btn_report.isEnabled()
    avisos = [c for c in win.fit_checks() if c.status in ("warn", "fail")]
    botones = [b.text() for b in panel.findChildren(QtWidgets.QPushButton)]
    if any(c.key in ("chi2", "residual") for c in avisos):
        from mossbauer_i18n import tr
        assert tr("guided.fix_residual") in botones
    # «Probar con varios arranques» cambia a exploración y ajusta.
    win._guided_fit_explore()
    assert win._fit_strategy() == "explore"
    win.act_guided_mode.setChecked(False)
    app.processEvents()
    assert win._main_splitter.indexOf(win._left_scroll) == 0
    assert win._left_scroll.isVisible() and not win._left_tabs.isVisible()
    assert not win._ui_preferences_state().guided_mode
    win.mark_saved()


def test_modo_guiado_cuenta_lo_que_hace(win, app):
    """Cada paso cuenta lo que hizo: mínimos y su agrupación (con marcas en
    la gráfica), parámetros antes → después y la decisión ΔBIC de «Buscar lo
    que falta» en el panel, sin ventana emergente; y avisa si no hay
    calibración de δ."""
    from pathlib import Path
    from PySide6 import QtWidgets
    from mossbauer_i18n import tr
    emergentes = []
    orig = QtWidgets.QMessageBox.information
    QtWidgets.QMessageBox.information = staticmethod(lambda *a, **k: emergentes.append(a) or 0)
    try:
        win.show()
        win.act_guided_mode.setChecked(True)
        p = win.guided_panel
        win._open_spectrum(Path(__file__).resolve().parents[1] / "data_sample" / "Fe3O4.adt")
        win.calibration_info = {}
        p.refresh()
        assert "⚠" in p.s_file.status.text()                      # sin calibración
        assert "⚠" in p.s_cal.status.text() and not p.btn_use_calib.isEnabled()
        p.btn_detect.click(); p.refresh()
        det = win._last_detection
        assert det["n_peaks"] >= 6 and len(det["components"]) == 2
        assert str(det["n_peaks"]) in p.s_comp.status.text()
        # Propuestas evaluadas: se cuenta cuál ganó y se pueden ver todas.
        assert "BIC" in p.s_comp.status.text() and p.btn_proposals.isEnabled()
        # Marcas de la detección en la gráfica (▼).
        assert any(getattr(c, "get_paths", None) for c in win.canvas.ax.collections)
        p.btn_fit.click(); p.refresh()
        st = win._last_fit_story
        assert st and set(st["end"]) <= set(st["start"])
        assert "→" in p.s_fit.status.text()
        # Paso 1: tras ajustar se puede usar como calibración; con una
        # calibración fijada se ve su origen, Vmax e IS con σ.
        assert p.btn_use_calib.isEnabled()
        win.calibration_info = {"source": "local", "calibration_sample": "aFe",
                                "calibration_file_name": "aFe.adt",
                                "velocity_calibrated": 12.03, "isomer_shift": -0.11,
                                "vmax_uncertainty": 0.0011, "isomer_shift_uncertainty": 0.0007,
                                "sextet_pattern": "normos"}
        win._refresh_calib_label(); p.refresh()
        cal = p.s_cal.status.text()
        assert "✓" in cal and "aFe.adt" in cal and "± 0.0011" in cal and "± 0.0007" in cal
        # Tabla de resultados con errores (δ libre → «± …»; área con su error).
        assert "±" in p.table.item(0, 1).text() and "±" in p.table.item(0, 4).text()
        historia = win._last_fit_story
        p.btn_residual.click(); p.refresh()
        r = win._last_residual_story
        assert r["outcome"] in ("accepted", "rejected", "none") and not emergentes
        assert tr("guided.res_title") in p.s_fit.status.text()
        if r["outcome"] == "rejected":
            assert win._last_fit_story is historia               # relato restaurado
    finally:
        QtWidgets.QMessageBox.information = orig
        win.mark_saved()


def test_aviso_de_limites_nombra_la_pestana():
    """El texto del aviso lleva la pestaña (Componentes o Calibración)."""
    from mossbauer_i18n import tr
    t = tr("valid.limits_hint", tab=tr("param_limits.tab_calibration"))
    assert tr("param_limits.tab_calibration") in t and "{tab}" not in t


def test_guiado_candado_del_paso_ajustar(win):
    """El paso Ajustar del modo guiado tiene el candado global y dice
    cuántos parámetros se ajustan; «Más/Menos» sigue al candado."""
    from gui.fix_lock import FIXED
    from mossbauer_i18n import tr
    win.act_guided_mode.setChecked(True)
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    p, cp = win.guided_panel, win.components_panels[0]
    p.btn_lock.click()
    assert win.fix_group.state() == FIXED
    p._sig = None
    p.refresh()
    assert tr("guided.s3_free_none") in p.s_fit.status.text()
    # Todo fijo: los secundarios se pueden plegar (Más/Menos con los 4).
    assert "(4)" in cp.more_btn.text() and cp.more_btn.isEnabled()
    p.btn_lock.click()
    assert win.fix_group.state() != FIXED
    assert win.btn_sim_free_all.text() == p.btn_lock.text()


def test_delta_respecto_al_alpha_fe_solo_cambia_lo_mostrado(win):
    """Vista › Mostrar δ respecto al α-Fe: el panel enseña y edita
    δ − δ(α-Fe) de la calibración, con la referencia en el rótulo; el valor
    interno, las cotas y la sesión siguen respecto a la fuente."""
    from gui.fit_limits_dialog import ParamLimitsDialog
    from mossbauer_i18n import tr
    win.calibration_info = {"source": "local", "velocity_calibrated": 12.03,
                            "isomer_shift": -0.11}
    iso = win.calibration_iso_ref()
    assert iso is not None
    cp = win.components_panels[0]
    ctl = cp.params["delta"]
    ctl.set_value(0.25)
    assert ctl.label.text() == tr("delta_ref.short_source")
    win.act_delta_vs_alpha.setChecked(True)
    assert ctl.label.text() == tr("delta_ref.short_alpha")
    assert ctl.spin.value() == pytest.approx(0.25 - iso, abs=1e-4)
    assert ctl.value() == 0.25                        # exacto, sin redondeo
    assert win._component_states()[0].value("delta") == 0.25
    # Lo que se escribe está en la referencia mostrada.
    ctl.spin.setValue(0.40)
    assert ctl.value() == pytest.approx(0.40 + iso)
    # Cotas: se ven y se escriben respecto al α-Fe, se guardan respecto a la fuente.
    dlg = ParamLimitsDialog(cp, ctl, "δ", "delta")
    dlg.ed_lo.setText("0.30")
    dlg.ed_hi.setText("0.45")
    dlg._accept()
    lo, hi = ctl.fit_limits()
    assert (lo, hi) == (pytest.approx(0.30 + iso), pytest.approx(0.45 + iso))
    assert ParamLimitsDialog(cp, ctl, "δ", "delta").ed_lo.text() == "0.3000"
    # Los avisos dan valores internos: su rótulo es el de la fuente.
    assert win._param_label("s1_delta")[0] == tr("delta_ref.short_source")
    # Sin δ(α-Fe) en la calibración: respecto a la fuente y en color de aviso.
    win.calibration_info = None
    assert ctl.label.text() == tr("delta_ref.short_source") + " ↔"
    assert "color" in ctl.label.styleSheet()
    assert ctl.spin.value() == pytest.approx(0.40 + iso, abs=1e-4)
    win.act_delta_vs_alpha.setChecked(False)
    assert ctl.label.styleSheet() == ""
    win.mark_saved()


def test_historial_en_arbol_ramas_nota_y_diferencias(win):
    """Restaurar un ajuste y volver a ajustar abre una rama desde él; el
    diálogo es un árbol por fichero con el nodo actual, nota editable y qué
    cambió respecto al padre. Otro espectro empieza árbol; deshacer vuelve
    al padre."""
    from pathlib import Path
    from gui.fit_history import HistoryDialog
    from mossbauer_i18n import tr
    root = Path(__file__).resolve().parents[1] / "data_sample"
    win.fit_history.clear()
    win._open_spectrum(root / "Fe3O4.adt")
    win.load_session_file(root / "Fe3O4_session.json")
    assert win._history_head is None
    win._record_fit_history("discrete", {"red_chi2": 2.0})
    a = win.fit_history[-1]
    assert a["parent"] is None
    cp2 = win.components_panels[1]
    cp2.params["gamma1"].set_fixed(True)
    win._record_fit_history("discrete", {"red_chi2": 1.5})
    b = win.fit_history[-1]
    assert b["parent"] == a["id"]
    # Volver a «a» y probar otra cosa: rama nueva, «b» sigue ahí.
    win._restore_fit_history_entry(a)
    assert win._history_head == a["id"]
    win.components_panels[2].enabled.setChecked(True)
    win._record_fit_history("discrete", {"red_chi2": 1.2})
    c = win.fit_history[-1]
    assert c["parent"] == a["id"] and b in win.fit_history
    txt = win.history_changes_text(c)
    assert tr("history.diff_chi2", a="2", b="1.2") in txt
    assert "3" in txt and tr("history.diff_title") in txt
    assert tr("history.diff_fixed", params=win._param_display_name("s2_gamma1")) \
        in win.history_changes_text(b)
    # Diálogo: un grupo por fichero, a con dos hijos, c en negrita (actual).
    dlg = HistoryDialog(win)
    assert dlg.tree.topLevelItemCount() == 1
    it_a = dlg._items[a["id"]]
    assert it_a.childCount() == 2
    assert dlg._items[c["id"]].font(0).bold() and dlg._items[c["id"]].text(0).startswith("▶")
    assert dlg._items[c["id"]].text(2).startswith("-")          # Δχ²ᵣ respecto al padre
    dlg._items[b["id"]].setText(dlg.NOTE_COL, " sin Γ libre ")
    assert win._history_entry(b["id"])["note"] == "sin Γ libre"
    dlg.tree.setCurrentItem(dlg._items[b["id"]])
    assert dlg.changes.text() == win.history_changes_text(b)
    dlg.close()
    # Deshacer: el ajuste deshecho sigue, el siguiente cuelga de su padre.
    win._pre_fit_snapshot = win._session_payload()
    win._undo_fit()
    assert win._history_head == a["id"]
    # Otro espectro: árbol nuevo.
    win._open_spectrum(root / "calibration.adt")
    assert win._history_head is None
    # En disco: el espectro una vez y sin componentes inactivas; al volver a
    # leerlo, restaurar funciona igual.
    import json
    from gui import fit_history as fh
    disk = json.loads(fh.HISTORY_PATH.read_text(encoding="utf-8"))
    assert len(disk["spectra"]) == 1
    assert all("counts" not in e["payload"] for e in disk["entries"])
    win._load_fit_history()
    a2 = win._history_entry(a["id"])
    assert a2["payload"]["counts"] == a["payload"]["counts"]
    win._restore_fit_history_entry(a2)
    assert win.file.path.name == "Fe3O4.adt"
    assert not win.components_panels[2].enabled.isChecked()
    # Límite de ficheros en la ventana: se guarda.
    dlg = HistoryDialog(win)
    dlg.spin_files.setValue(7)
    assert win.fit_history_max_files == 7
    assert json.loads(fh.HISTORY_PATH.read_text(encoding="utf-8"))["max_files"] == 7
    dlg.close()
    win.mark_saved()


def test_identificar_fases_usa_delta_respecto_al_alpha_fe(win):
    """La base de fases da δ respecto al α-Fe; el panel, respecto a la
    fuente. Se resta el δ(α-Fe) de la calibración al comparar y se suma al
    aplicar una fase (antes el sitio B de la magnetita salía lepidocrocita)."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data_sample"
    win._open_spectrum(root / "Fe3O4.adt")
    win.load_session_file(root / "Fe3O4_session.json")
    iso = win.calibration_iso_ref()
    assert iso is not None and iso < 0
    data = {idx: (params, matches) for idx, _k, params, matches in win._gather_suggestions()}
    d2 = win.components_panels[1].params["delta"].value()
    assert data[2][0][0] == pytest.approx(d2 - iso)
    assert data[2][1][0].sample == "Magnetite"
    m = data[2][1][0]
    cp = win.components_panels[0]
    win._apply_match_to_panel(cp, m, "Sextete")
    assert cp.params["delta"].value() == pytest.approx(m.delta + iso, abs=1e-3)
    assert "δ(α-Fe)=" in win._component_header(2, "Sextete", 0.66, 0.0, 46.0)
    win.mark_saved()


def test_tabla_del_guiado_sigue_la_referencia_de_delta(win):
    """La tabla del paso 6 da δ en la referencia de los paneles y la fase
    sugerida se busca con δ respecto al α-Fe."""
    from pathlib import Path
    from mossbauer_i18n import tr
    root = Path(__file__).resolve().parents[1] / "data_sample"
    win._open_spectrum(root / "Fe3O4.adt")
    win.load_session_file(root / "Fe3O4_session.json")
    win.set_guided_mode(True)
    gp = win.guided_panel
    iso = win.calibration_iso_ref()
    d2 = win.components_panels[1].params["delta"].value()
    gp._fill_table(True)
    assert gp.table.item(1, 1).text().split("\n")[0] == f"{d2:.3f}"
    assert "Magnetite" in gp.table.item(1, 5).text()
    win.act_delta_vs_alpha.setChecked(True)
    gp._fill_table(True)
    assert gp.table.horizontalHeaderItem(1).text().startswith(tr("delta_ref.short_alpha"))
    assert gp.table.item(1, 1).text().split("\n")[0] == f"{d2 - iso:.3f}"
    win.act_delta_vs_alpha.setChecked(False)
    win.set_guided_mode(False)
    win.mark_saved()


def test_ajuste_en_serie_paso_a_paso_y_retoque_en_la_ventana(make_window, app, tmp_path):
    """La serie se prepara sin ajuste previo, se ajusta paso a paso (aceptar,
    descartar) y un fichero se retoca en la ventana y se vuelve a ajustar
    desde ella. Los siguientes parten del último aceptado."""
    import shutil
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data_sample"
    for t in (300, 100, 200):
        shutil.copy(root / "Fe3O4.adt", tmp_path / f"Fe3O4_{t}K.adt")
    w = make_window()
    w._open_spectrum(root / "Fe3O4.adt")
    w.load_session_file(root / "Fe3O4_session.json")
    w.on_batch_fit()
    sw = w._series_window
    assert sw.template is not None and "2" in sw.template_label.text()
    sw.add_paths(sorted(tmp_path.iterdir()))
    sw.add_paths([tmp_path / "Fe3O4_100K.adt"])          # repetido: no se añade
    assert len(sw.entries) == 3
    sw._sort("meta")
    assert [e["metadata"] for e in sw.entries] == [100.0, 200.0, 300.0]

    def spin():
        for _ in range(40):
            app.processEvents()

    sw._start(step=True)
    spin()
    assert sw._awaiting == 0 and sw.entries[0]["status"] == "review"
    assert sw.review_box.isVisibleTo(sw)
    assert "χ²ᵣ" in sw.fit_info.toPlainText()
    sw._accept_current(); spin()
    assert sw._awaiting == 1
    sw._reject_current(); spin()
    assert sw._awaiting == 2
    # El tercero parte del primero (el segundo se descartó).
    sw._accept_current(); spin()
    assert [e["status"] for e in sw.entries] == ["ok", "rejected", "ok"]
    assert not sw._running

    # Retocar el descartado en la ventana: se abre con su ajuste, se fija un
    # parámetro allí y se vuelve a ajustar desde la ventana.
    sw.current = 1
    sw._open_in_window(1)
    assert w.file.path.name == "Fe3O4_200K.adt"
    w.components_panels[1].params["bhf"].set_fixed(True)
    sw._take_from_window()
    e = sw.entries[1]
    assert e["status"] == "ok"
    assert e["model"].fixed["s2_bhf"] is True
    assert "s2_bhf" not in e["result"]["free_keys"]
    w.mark_saved()
    w._series_window.mark_saved()


def test_serie_vista_de_todos_y_evolucion(make_window, app, tmp_path):
    """Tras ajustar la serie seguida: la cuadrícula tiene un panel por
    fichero, la evolución marca de entrada áreas, δ, ΔEQ y BHF, usa el
    metadato como eje x y sus datos salen en orden; con δ respecto al α-Fe
    se resta el δ(α-Fe) de la calibración."""
    import shutil
    from pathlib import Path
    from mossbauer_i18n import tr
    root = Path(__file__).resolve().parents[1] / "data_sample"
    for t in (300, 100):
        shutil.copy(root / "Fe3O4.adt", tmp_path / f"Fe3O4_{t}K.adt")
    w = make_window()
    w._open_spectrum(root / "Fe3O4.adt")
    w.load_session_file(root / "Fe3O4_session.json")
    w.on_batch_fit()
    sw = w._series_window
    sw.add_paths(sorted(tmp_path.iterdir()))
    sw._sort("meta")
    sw._start(step=False)
    for _ in range(100):
        app.processEvents()
    assert [e["status"] for e in sw.entries] == ["ok", "ok"]

    sw.tabs.setCurrentIndex(1)
    assert len(sw._all_axes) == 2
    sw.all_mode.setCurrentIndex(1)                 # cascada: un solo eje
    assert not sw.all_components.isEnabled()

    sw.tabs.setCurrentIndex(2)
    keys = sw.selected_keys()
    assert "area_s1" in keys and "s1_bhf" in keys and "s1_delta" in keys
    assert "baseline" not in keys and "red_chi2" not in keys
    head, rows = sw.evolution_table()
    assert head[1] == tr("batch.col_meta")
    assert [r[1] for r in rows] == [100.0, 300.0]
    col = head.index(sw.key_label("s1_delta"))
    d_src = rows[0][col]
    w.act_delta_vs_alpha.setChecked(True)
    _h, rows2 = sw.evolution_table()
    assert rows2[0][col] == pytest.approx(d_src - w.calibration_iso_ref())
    w.act_delta_vs_alpha.setChecked(False)
    sw._goto(1)
    assert sw.current == 1 and sw.tabs.currentIndex() == 0
    w.mark_saved()
    w._series_window.mark_saved()


def test_serie_guardar_reabrir_tabla_y_reajustar_desde_aqui(make_window, app, tmp_path):
    """La serie se guarda y se reabre tal cual (notas, metadato a mano,
    descartados, modelos); la tabla TSV lleva diagnóstico, nota y áreas; y
    «desde aquí» vuelve a ajustar ese fichero y los siguientes."""
    import csv
    import shutil
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data_sample"
    for t in (300, 100, 200):
        shutil.copy(root / "Fe3O4.adt", tmp_path / f"Fe3O4_{t}K.adt")
    w = make_window()
    w._open_spectrum(root / "Fe3O4.adt")
    w.load_session_file(root / "Fe3O4_session.json")
    w.on_batch_fit()
    sw = w._series_window
    sw.add_paths(sorted(tmp_path.glob("*.adt")))
    sw._sort("meta")
    sw.chain_tpl.setChecked(True)
    sw._start(step=False)
    for _ in range(100):
        app.processEvents()
    sw.entries[0]["note"] = "referencia"
    sw.entries[1]["metadata"] = 150.0
    sw.entries[1]["meta_manual"] = True
    sw._set_status(2, "rejected")

    serie = tmp_path / "serie.json"
    sw.save_series(serie)
    tabla = tmp_path / "tabla.tsv"
    keys, rows = sw.table_rows()
    from core.batch_fit import write_results_csv
    write_results_csv(tabla, keys, rows)
    lines = list(csv.reader(tabla.open(encoding="utf-8"), delimiter="\t"))
    head = lines[0]
    assert {"verdict", "note", "area_s1", "area_s2_err"} <= set(head)
    assert lines[1][head.index("note")] == "referencia"

    # Otra ventana de serie vacía y se reabre.
    sw.entries = []
    sw.chain_prev.setChecked(True)
    (tmp_path / "Fe3O4_300K.adt").unlink()
    missing = sw.load_series(serie)
    assert missing == ["Fe3O4_300K.adt"]
    assert [e["status"] for e in sw.entries] == ["ok", "ok", "rejected"]
    assert sw.entries[0]["note"] == "referencia"
    assert sw.entries[1]["metadata"] == 150.0 and sw.entries[1]["meta_manual"]
    assert sw.chain_tpl.isChecked()
    assert sw.entries[0]["model"].vars["s1_bhf"] == pytest.approx(
        sw.entries[0]["result"]["values"]["s1_bhf"])
    # Los datos se vuelven a leer al verlos (el fichero sigue ahí).
    sw._show(0)
    assert sw.entries[0].get("data") is not None

    # Desde el segundo: se reajusta él (el descartado y borrado da error).
    sw.refit_from(1, step=False)
    for _ in range(100):
        app.processEvents()
    assert sw.entries[0]["status"] == "ok"
    assert sw.entries[1]["status"] == "ok"
    assert sw.entries[2]["status"] in ("rejected", "failed")
    w.mark_saved()
    w._series_window.mark_saved()


def test_serie_lee_con_lo_fijado_al_tomar_la_plantilla(make_window, app, tmp_path):
    """La lectura (Vmax, plegado…) se fija con la plantilla: cambiar la Vmax
    de la ventana principal a mitad de la serie no cambia cómo se preparan
    los ficheros; se guarda con la serie y se enseña junto a la plantilla."""
    import shutil
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data_sample"
    shutil.copy(root / "Fe3O4.adt", tmp_path / "Fe3O4_100K.adt")
    w = make_window()
    w._open_spectrum(root / "Fe3O4.adt")
    w.load_session_file(root / "Fe3O4_session.json")
    vmax0 = float(w.calib.to_view_state().vmax)
    w.on_batch_fit()
    sw = w._series_window
    assert sw.reading is not None and sw.reading.vmax == pytest.approx(vmax0)
    assert "Vmax" in sw.template_label.text()
    sw.add_paths([tmp_path / "Fe3O4_100K.adt"])
    w.calib.vmax.set_value(vmax0 * 1.1)          # se toca la ventana después
    _v, _c, prep = sw.prepare(sw.entries[0]["path"])
    assert prep.velocity.max() == pytest.approx(vmax0, rel=0.02)
    assert sw.options()["reading"]["vmax"] == pytest.approx(vmax0)
    w.mark_saved()
    w._series_window.mark_saved()


def test_serie_parar_corta_el_ajuste_en_curso(make_window, app, tmp_path):
    """«Parar» corta el ajuste que está en marcha (no espera a que acabe): ese
    fichero queda pendiente y la serie, parada y lista para seguir. Mientras
    ajusta, la ventana atiende eventos y enseña la iteración."""
    from mossbauer_i18n import tr
    import shutil
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data_sample"
    for t in (100, 200):
        shutil.copy(root / "Fe3O4.adt", tmp_path / f"Fe3O4_{t}K.adt")
    w = make_window()
    w._open_spectrum(root / "Fe3O4.adt")
    w.load_session_file(root / "Fe3O4_session.json")
    w.on_batch_fit()
    sw = w._series_window
    sw.add_paths(sorted(tmp_path.glob("*.adt")))
    seen = []
    orig = sw._fit_progress

    def fp(i, start):
        cb = orig(i, start)

        def wrapped(info):
            seen.append(sw.live_label.text())
            if len(seen) == 3:
                sw._request_stop()
            cb(info)
        return wrapped
    sw._fit_progress = fp
    sw._start(step=False)
    for _ in range(50):
        app.processEvents()
    assert not sw._running
    assert [e["status"] for e in sw.entries] == ["pending", "pending"]
    assert tr("series.stopped") in sw.progress.text()
    sw._fit_progress = orig
    sw._start(step=False)
    for _ in range(100):
        app.processEvents()
    assert [e["status"] for e in sw.entries] == ["ok", "ok"]
    w.mark_saved()
    w._series_window.mark_saved()


def test_serie_plantilla_nueva_desde_un_fichero(make_window, app, tmp_path):
    """Clic derecho → plantilla nueva desde aquí: ese fichero y los
    siguientes parten del modelo de la ventana (aquí, un solo sextete), se
    marca en la tabla, se ve de dónde partió cada uno y se guarda con la
    serie."""
    import shutil
    from pathlib import Path
    from mossbauer_i18n import tr
    root = Path(__file__).resolve().parents[1] / "data_sample"
    for t in (100, 200, 300):
        shutil.copy(root / "Fe3O4.adt", tmp_path / f"Fe3O4_{t}K.adt")
    w = make_window()
    w._open_spectrum(root / "Fe3O4.adt")
    w.load_session_file(root / "Fe3O4_session.json")
    w.on_batch_fit()
    sw = w._series_window
    sw.add_paths(sorted(tmp_path.glob("*.adt")))
    sw._start(step=False)
    for _ in range(100):
        app.processEvents()
    assert sw.entries[1]["start_from"] == {"origin": "previous", "j": 0}
    # En la ventana: solo el sextete 1.
    w.components_panels[1].enabled.setChecked(False)
    sw.chk_stop_bad.setChecked(False)       # un sextete solo ajusta mal: sigue
    sw.new_template_here(1, run=False)
    assert sw.table.item(1, 0).text().endswith("▸")
    assert tr("series.template_from_n", n=2) in sw.template_label.text()
    sw.refit_from(1, step=False)
    for _ in range(100):
        app.processEvents()
    assert sw.entries[1]["start_from"]["origin"] == "new_template"
    assert sw.entries[2]["start_from"] == {"origin": "previous", "j": 1}
    assert not sw.entries[2]["model"].sextet_enabled.get(2)
    assert "s2_bhf" not in sw.entries[2]["result"]["free_keys"]
    assert tr("series.from_previous", n=2, name="Fe3O4_200K.adt") in sw._info_html(sw.entries[2])
    data = sw.series_dict()
    assert data["entries"][1]["new_template"] is not None
    sw.drop_template_here(1)
    assert sw.entries[1]["new_template"] is None
    w.mark_saved()
    w._series_window.mark_saved()


def test_serie_sin_guardar_avisa_al_cerrar(make_window, app, tmp_path, monkeypatch):
    """Al cerrar el programa con una serie ajustada y sin guardar se ofrece
    guardarla: Cancelar no cierra; Guardar escribe la serie; tras guardarla
    (o sin ajustes) no se pregunta."""
    import shutil
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data_sample"
    shutil.copy(root / "Fe3O4.adt", tmp_path / "Fe3O4_100K.adt")
    w = make_window()
    w._open_spectrum(root / "Fe3O4.adt")
    w.load_session_file(root / "Fe3O4_session.json")
    w.mark_saved()
    w.on_batch_fit()
    sw = w._series_window
    sw.add_paths([tmp_path / "Fe3O4_100K.adt"])
    assert not sw.has_unsaved()                  # sin ajustes: nada que perder
    sw._start(step=False)
    for _ in range(50):
        app.processEvents()
    assert sw.has_unsaved()
    asked = []
    monkeypatch.setattr(sw, "_ask_unsaved", lambda: asked.append(1) or "cancel")
    assert not w.close()
    assert asked and w.isVisible() is not None
    out = tmp_path / "serie.json"
    monkeypatch.setattr(sw, "_ask_unsaved", lambda: "save")
    monkeypatch.setattr(mq.QtWidgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(out), "")))
    assert sw.confirm_close()
    assert out.is_file() and not sw.has_unsaved()
    sw._set_status(0, "rejected")
    assert sw.has_unsaved()
    sw.mark_saved()


def test_serie_de_distribuciones(make_window, app, tmp_path):
    """Con la ventana en modo distribución, la serie ajusta P(BHF) (con su
    nítido) fichero a fichero en la ventana principal, sin abrir el diálogo de
    la distribución: guarda magnitudes con σ, diagnóstico, curvas y P(x), la
    evolución marca la media y la anchura de P, «Todos» dibuja las
    distribuciones y la serie se guarda y se reabre en modo distribución."""
    import shutil
    from pathlib import Path
    from mossbauer_i18n import tr
    root = Path(__file__).resolve().parents[1] / "data_sample"
    for t in (10, 20):
        shutil.copy(root / "sintetico_dist_bhf_nitido.adt", tmp_path / f"d_{t}K.adt")
    w = make_window()
    w._open_spectrum(root / "sintetico_dist_bhf_nitido.adt")
    w.load_session_file(root / "sintetico_dist_bhf_nitido_session.json")
    assert w.is_distribution_mode
    w.mark_saved()
    dialogs = []
    w._show_distribution_dialog = lambda r: dialogs.append(r)
    w.on_batch_fit()
    sw = w._series_window
    assert sw.mode == "distribution" and sw.template_payload
    assert "P(BHF)" in sw.template_label.text()
    sw.add_paths(sorted(tmp_path.glob("*.adt")))
    sw._sort("meta")
    sw._start(step=False)
    for _ in range(100):
        app.processEvents()
    assert [e["status"] for e in sw.entries] == ["ok", "ok"], [e.get("error") for e in sw.entries]
    assert dialogs == []                         # sin la ventana de la distribución
    e = sw.entries[1]
    assert e["kind"] == "distribution" and e["start_from"] == {"origin": "previous", "j": 0}
    mean = tr("info.p_mean", var="BHF")
    assert mean in e["result"]["values"]
    assert e["result"]["curves"]["x"] and e["result"]["verdict"] in ("ok", "warn", "fail")
    v, y, rec = sw.curves(e)
    assert len(rec.model_dense) == len(y) and rec.components
    sw._show(1)
    assert sw.dist_canvas.isVisible() or not sw.isVisible()
    assert mean in sw._info_html(e)
    sw.tabs.setCurrentIndex(2)
    assert mean in sw.selected_keys()
    sw.tabs.setCurrentIndex(1)
    sw.all_mode.setCurrentIndex(sw.all_mode.findData("dist"))
    assert sw._all_axes
    data = sw.series_dict()
    assert data["options"]["mode"] == "distribution"
    assert data["entries"][0]["payload"] and data["entries"][0]["kind"] == "distribution"
    out = tmp_path / "s.json"
    sw.save_series(out)
    sw.entries = []
    sw.mode = "discrete"
    sw.load_series(out)
    assert sw.mode == "distribution" and sw.entries[1]["result"]["curves"]["p"]
    w.mark_saved()
    sw.mark_saved()


def test_serie_informe_pdf(make_window, app, tmp_path):
    """El informe PDF de la serie se escribe con portada, cascada, evolución,
    sus valores y una página por fichero ajustado (los descartados no)."""
    import shutil
    from pathlib import Path
    from gui.series_report import write_series_pdf
    root = Path(__file__).resolve().parents[1] / "data_sample"
    for t in (100, 200, 300):
        shutil.copy(root / "Fe3O4.adt", tmp_path / f"Fe3O4_{t}K.adt")
    w = make_window()
    w._open_spectrum(root / "Fe3O4.adt")
    w.load_session_file(root / "Fe3O4_session.json")
    w.on_batch_fit()
    sw = w._series_window
    sw.add_paths(sorted(tmp_path.glob("*.adt")))
    sw._start(step=False)
    for _ in range(100):
        app.processEvents()
    sw._set_status(2, "rejected")
    sw.tabs.setCurrentIndex(2)
    out = tmp_path / "informe.pdf"
    n = write_series_pdf(sw, out)
    assert out.read_bytes()[:4] == b"%PDF"
    # portada + cascada + evolución + valores + 2 ficheros
    assert n == 6
    assert sw.btn_pdf.isEnabled()
    w.mark_saved()
    sw.mark_saved()


def test_area_relativa_y_profundidad_vista_como_area(win):
    """Cada componente enseña su área relativa (y su error tras ajustar) y,
    con Vista › intensidad como área, la profundidad se ve y se escribe como
    área absoluta (mm/s) sin cambiar lo que se ajusta."""
    from pathlib import Path
    from gui.fit_limits_dialog import ParamLimitsDialog
    from mossbauer_i18n import tr
    root = Path(__file__).resolve().parents[1] / "data_sample"
    win._open_spectrum(root / "Fe3O4.adt")
    win.load_session_file(root / "Fe3O4_session.json")
    activos = [cp for cp in win.components_panels if cp.enabled.isChecked()]
    assert len(activos) >= 2
    _act, areas, pct = win.component_area_percentages()
    for cp, p in zip(activos, pct):
        assert cp.area_label.isVisible() or not win.isVisible()
        assert not cp.area_label.isHidden()
        assert f"{p:.1f}" in cp.area_label.text()
    assert all(cp.area_label.isHidden() for cp in win.components_panels
               if not cp.enabled.isChecked())

    cp = activos[0]
    ctl = cp.params["depth"]
    depth = ctl.value()
    win.act_depth_as_area.setChecked(True)
    assert ctl.label.text().rstrip(" ↔") == tr("depth_area.short")
    assert ctl.spin.value() == pytest.approx(areas[0], rel=1e-3, abs=1e-4)
    assert ctl.value() == depth                       # exacto, sin redondeo
    assert win._component_states()[0].value("depth") == depth
    factor = ctl.display_scale
    # Lo que se escribe es área: se guarda la profundidad que la da.
    ctl.spin.setValue(2.0 * ctl.spin.value())
    assert ctl.value() == pytest.approx(2.0 * depth, rel=1e-3)
    # Cambiar Γ cambia el área mostrada, no la profundidad.
    d_now = ctl.value()
    g = cp.params["gamma1"]
    g.spin.setValue(1.5 * g.value())
    assert ctl.value() == pytest.approx(d_now, rel=1e-6)
    assert ctl.display_scale > factor * 1.3
    # Las cotas se ven en área y se guardan en profundidad.
    dlg = ParamLimitsDialog(cp, ctl, "A", "depth")
    dlg.ed_lo.setText("0.01")
    dlg.ed_hi.setText("")
    dlg._accept()
    assert ctl.fit_limits()[0] == pytest.approx(0.01 / ctl.display_scale)
    ctl.apply_fit_limits(None, None)
    win.act_depth_as_area.setChecked(False)
    assert ctl.label.text() == tr("slider.s_depth")
    assert ctl.spin.value() == pytest.approx(ctl.value(), abs=1e-4)
    # Tras ajustar, el área relativa lleva su error.
    win.on_fit()
    assert "±" in activos[0].area_label.text()
    win.mark_saved()


def test_lcurve_en_el_histograma_2d(win, monkeypatch):
    """La L-curve también barre el histograma 2D: α del primer eje y α_ΔEQ con
    la diferencia de log α del panel; «Usar» fija los dos y dice qué criterio
    decidió."""
    import numpy as np
    from PySide6 import QtWidgets
    win._load_file(DATA / "sintetico_dist_bhf_gaussiana.adt")
    win.mode_combo.setCurrentIndex(4)                     # P(BHF, ΔEQ) 2D
    d = win.dist_panel
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("2D"))
    assert d.lcurve_link.isEnabled()
    d.nbins.set_value(11); d.qbins.set_value(5)
    d.log_alpha.set_value(3.0); d.log_alpha_q.set_value(2.0)   # diferencia −1

    def fake_exec(dlg):
        use = [b for b in dlg.findChildren(QtWidgets.QPushButton) if "log₁₀" in b.text()]
        assert use, "falta el botón «Usar α»"
        use[0].click()
        return 1

    monkeypatch.setattr(QtWidgets.QDialog, "exec", fake_exec)
    win.on_lcurve()
    choice = win._lcurve_choice
    la = float(np.log10(choice["alpha"]))
    assert d.log_alpha.value() == pytest.approx(la, abs=0.01)
    assert d.log_alpha_q.value() == pytest.approx(la - 1.0, abs=0.01)


def test_biblioteca_de_compuestos_guardar_cargar_e_identificar(win, tmp_path, monkeypatch):
    """Una componente se guarda en la biblioteca (δ respecto al α-Fe con la
    calibración activa), se carga en otra con tipo, parámetros y color, y la
    identificación de fases la propone con sus condiciones."""
    from core.compound_library import CompoundLibrary
    from gui import compound_library_ui as cl
    win._compounds = CompoundLibrary(tmp_path)
    win._load_file(DATA / "siderita_FeCO3.adt")
    win.calibration_info = {"source": "local", "calibration_sample": "alphaFe",
                            "velocity_calibrated": 12.0, "isomer_shift": -0.1,
                            "sextet_pattern": "normos"}
    iso = win.calibration_iso_ref()
    cp1, cp2 = win.components_panels[0], win.components_panels[1]
    cp1.type_combo.setCurrentText("Doblete")
    cp1.params["delta"].set_value(1.10)
    cp1.params["quad"].set_value(1.80)

    def _accept_add(self):
        self.name_combo.setCurrentText("Siderita propia")
        self.temp_edit.setText("80")
        self.medium_combo.setCurrentIndex(self.medium_combo.findData("solid"))
        self.color = "#123456"
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(cl.AddToLibraryDialog, "exec", _accept_add)
    cp1.libraryRequested.emit("save")
    comp = win._compounds.find("Siderita propia")
    entry = comp.entries[0]
    assert comp.color == "#123456" and entry.kind == "Doblete"
    assert entry.delta_reference == "alpha_fe"
    assert entry.params["delta"] == pytest.approx(1.10 - iso)
    assert entry.temperature_k == 80.0 and entry.medium == "solid"

    def _accept_pick(self):
        it = self.tree.topLevelItem(0).child(0)
        self.tree.setCurrentItem(it)
        self.fix_check.setChecked(True)
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(cl.PickFromLibraryDialog, "exec", _accept_pick)
    cp2.libraryRequested.emit("load")
    assert cp2.enabled.isChecked() and cp2.kind == "Doblete"
    assert cp2.params["delta"].value() == pytest.approx(1.10, abs=1e-3)
    assert cp2.params["quad"].value() == pytest.approx(1.80, abs=1e-3)
    assert cp2.params["quad"].is_fixed() and cp2.color == "#123456"

    data = win._gather_suggestions()
    best = {idx: m[0] for idx, _k, _p, m in data if m}
    assert best[1].sample == "Siderita propia" and best[1].source == "user"
    assert "80 K" in best[1].conditions
    # Está en el menú Modelo.
    assert "model.compound_library" in win._action_registry


def test_biblioteca_de_compuestos_entrada_a_mano(win, tmp_path, monkeypatch):
    """«Añadir a mano…» en el gestor: tipo, δ, ΔEQ, Γ y referencia de δ
    escritos (bibliografía); solo se guardan los parámetros del tipo."""
    from core.compound_library import CompoundLibrary
    from gui import compound_library_ui as cl
    lib = CompoundLibrary(tmp_path)

    def _fill(self):
        self.name_combo.setCurrentText("Lit. complejo")
        self.kind_combo.setCurrentIndex(self.kind_combo.findData("Doblete"))
        self.param_spins["delta"].setValue(0.52)
        self.param_spins["quad"].setValue(2.10)
        self.param_spins["gamma1"].setValue(0.35)
        self.ref_combo.setCurrentIndex(self.ref_combo.findData("alpha_fe"))
        self.temp_edit.setText("80")
        self.reference_edit.setText("Autor et al. 2020")
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(cl.AddToLibraryDialog, "exec", _fill)
    dlg = cl.CompoundLibraryDialog(win, lib)
    dlg.btn_manual.click()
    e = lib.find("Lit. complejo").entries[0]
    assert e.kind == "Doblete" and e.params == pytest.approx(
        {"delta": 0.52, "quad": 2.10, "gamma1": 0.35})
    assert e.delta_reference == "alpha_fe" and e.temperature_k == 80.0
    assert e.reference == "Autor et al. 2020"
    assert dlg.tree.topLevelItemCount() == 1
    dlg.deleteLater()


def test_exportar_todo_y_como_la_ultima_vez(make_window, app, tmp_path, monkeypatch):
    """Exportar todo… escribe lo marcado con el mismo nombre base y una
    terminación por tipo; lo no disponible (distribución sin ajustarla) no se
    puede marcar. «Como la última vez» repite carpeta y ficheros con el
    nombre del espectro actual tras confirmar, avisando de lo que sobrescribe."""
    from pathlib import Path
    from PySide6 import QtCore
    from gui import export_all as ea
    root = Path(__file__).resolve().parents[1] / "data_sample"
    w = make_window()
    w._open_spectrum(root / "Fe3O4.adt")
    w.load_session_file(root / "Fe3O4_session.json")
    assert w.act_export_all.isEnabled() and w.act_export_last.isEnabled()
    out = tmp_path / "salida"; out.mkdir()

    def _accept(dlg):
        dlg.folder = out
        dlg.base_edit.setText("muestra 1")
        keys = {"session", "fit", "figure", "short_md", "distribution"}
        for i, it in enumerate(dlg.items):
            item = dlg.table.topLevelItem(i)
            item.setCheckState(0, QtCore.Qt.CheckState.Checked if it.key in keys
                               else QtCore.Qt.CheckState.Unchecked)
        assert dlg.table.topLevelItem(1).text(1) == "muestra 1_fit.dat"
        assert not [it for it in dlg.items if it.key == "distribution"][0].available
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(ea.ExportAllDialog, "exec", _accept)
    written = w.on_export_all() or sorted(p.name for p in out.iterdir())
    assert written == ["muestra 1.png", "muestra 1_fit.dat", "muestra 1_session.json",
                       "muestra 1_short_report.md"]
    assert "muestra 1_fit.dat" in w.statusBar().currentMessage()

    asked = []
    def _question(parent, title, text, *a, **k):
        asked.append(text)
        return QtWidgets.QMessageBox.StandardButton.Yes
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", staticmethod(_question))
    w.on_export_last()
    names = sorted(p.name for p in out.iterdir())
    assert "Fe3O4_session.json" in names and "Fe3O4_fit.dat" in names
    assert "Fe3O4.png" in names and "Fe3O4_short_report.md" in names
    assert str(out) in asked[0] and "Fe3O4_fit.dat" in asked[0]
    # Segunda vez: la confirmación dice qué se sobrescribe; «No» no escribe.
    from mossbauer_i18n import tr
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", staticmethod(
        lambda p, t, text, *a, **k: asked.append(text) or QtWidgets.QMessageBox.StandardButton.No))
    before = {p.name: p.stat().st_mtime_ns for p in out.iterdir()}
    w.on_export_last()
    assert tr("export_all.will_overwrite") in asked[-1]
    assert {p.name: p.stat().st_mtime_ns for p in out.iterdir()} == before
    w.mark_saved()


def test_serie_exportar_todo(make_window, app, tmp_path, monkeypatch):
    """La serie usa el mismo Exportar todo…: sin ajustar, solo la serie y la
    figura de los espectros están disponibles."""
    import shutil
    from pathlib import Path
    from gui import export_all as ea
    root = Path(__file__).resolve().parents[1] / "data_sample"
    src = tmp_path / "medidas"; src.mkdir()
    for t in (300, 100):
        shutil.copy(root / "Fe3O4.adt", src / f"Fe3O4_{t}K.adt")
    w = make_window()
    w._open_spectrum(root / "Fe3O4.adt")
    w.load_session_file(root / "Fe3O4_session.json")
    w.on_batch_fit()
    sw = w._series_window
    sw.add_paths(sorted(src.iterdir()))
    out = tmp_path / "salida"; out.mkdir()
    avail = {}

    def _accept(dlg):
        dlg.folder = out
        avail.update({it.key: it.available for it in dlg.items})
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(ea.ExportAllDialog, "exec", _accept)
    sw.on_export_all()
    assert avail["series"] and avail["spectra_fig"] and not avail["table"]
    assert sorted(p.name for p in out.iterdir()) == ["medidas_series.json"]
    w.mark_saved()
    sw.mark_saved()


def test_sesion_guarda_y_restaura_los_resultados_del_ajuste(make_window, tmp_path):
    """La sesión guardada lleva el último resultado (errores, χ², diagnóstico,
    P(x)) y al recargarla vuelve sin reajustar; si los datos no son los mismos
    no se restaura y se avisa."""
    import json
    from pathlib import Path
    import numpy as np
    root = Path(__file__).resolve().parents[1] / "data_sample"
    w = make_window()
    w._open_spectrum(root / "Fe3O4.adt")
    w.load_session_file(root / "Fe3O4_session.json")
    w.on_fit()
    r = w.runtime_results.fit_result
    w._write_session(tmp_path / "d.json")
    w2 = make_window()
    w2.load_session_file(tmp_path / "d.json")
    r2 = w2.runtime_results.fit_result
    assert r2 is not None and r2.errors == r.errors and r2.stats == r.stats
    assert np.allclose(r2.cov, r.cov)
    assert w2.runtime_results.gui_result.raw_result is r2
    assert len(w2._fit_checks) == len(w._fit_checks)
    assert w2._build_short_report_lines()[3:] == w._build_short_report_lines()[3:]

    data = json.loads((tmp_path / "d.json").read_text())
    data["fit_results"]["data"]["sum"] += 1.0
    (tmp_path / "e.json").write_text(json.dumps(data))
    w3 = make_window()
    w3.load_session_file(tmp_path / "e.json")
    assert w3.runtime_results.fit_result is None

    wd = make_window()
    wd.load_session_file(root / "sintetico_dist_bhf_nitido_session.json")
    wd.on_fit()
    d = wd.runtime_results.distribution_result
    wd._write_session(tmp_path / "x.json")
    w4 = make_window()
    w4.load_session_file(tmp_path / "x.json")
    d4 = w4.runtime_results.distribution_result
    assert w4.runtime_results.active_mode == "distribution"
    assert np.allclose(d4.weights, d.weights) and np.allclose(d4.fitted_curve, d.fitted_curve)
    assert w4.runtime_results.gui_result.render is not None
    for x in (w, w2, w3, wd, w4):
        x.mark_saved()


def test_resultados_de_sesion_solo_clases_admitidas():
    """Una sesión no puede crear objetos de clases fuera de la lista."""
    import pytest
    from gui import result_io
    with pytest.raises(ValueError):
        result_io.decode({"__class__": "Popen", "fields": {}})
    arr = result_io.decode(result_io.encode({"a": (1, 2.5), (1, 2): [3]}))
    assert arr == {"a": (1, 2.5), (1, 2): [3]}


def test_borrar_componente_renumera_las_siguientes(win, monkeypatch):
    """«×» en la componente 2: la 3 pasa a 2 con valores, tipo, fijos, cotas
    y ligaduras; la ligadura que usaba la 2 se quita; el resultado se descarta."""
    win.n_components_spin.setValue(3)
    c1, c2, c3 = win.components_panels[:3]
    c2.type_combo.setCurrentText("Doblete")
    c2.params["delta"].set_value(0.9)
    c3.type_combo.setCurrentText("Singlete")
    c3.params["delta"].set_value(-0.25)
    c3.params["delta"].set_fixed(True)
    c3.params["gamma1"].set_fit_limits(0.15, 0.35)
    c3.set_color("#123456", emit=False)
    win.constraints = [
        {"target": "s3_gamma1", "source": "s1_gamma1", "factor": 1.0, "offset": 0.0},
        {"target": "s2_depth", "source": "s1_depth", "factor": 2.0, "offset": 0.0},
    ]
    win.runtime_results.fit_result = object()
    textos = []

    def _confirmar(self_, idx, n, removal, has_result):
        textos.append((idx, n, removal.dropped_constraints, has_result))
        return True

    monkeypatch.setattr(type(win), "_confirm_component_removal", _confirmar)
    assert c2.remove_btn.isEnabled()
    c2.remove_btn.click()

    assert textos and textos[0][0] == 2 and textos[0][3] is True
    assert win.n_components_spin.value() == 2
    assert c2.kind == "Singlete"
    assert abs(c2.params["delta"].value() + 0.25) < 1e-9
    assert c2.params["delta"].is_fixed()
    assert c2.params["gamma1"].fit_limits() == (0.15, 0.35)
    assert c2.color == "#123456"
    assert win.constraints == [
        {"target": "s2_gamma1", "source": "s1_gamma1", "factor": 1.0, "offset": 0.0}]
    assert win.runtime_results.fit_result is None
    # El hueco del final vuelve a ser una componente por defecto.
    assert c3.kind == "Sextete" and c3.color is None
    assert not c3.params["gamma1"].has_fit_limits()


def test_borrar_componente_cancelar_y_una_sola(win, monkeypatch):
    """Cancelar no cambia nada; la última componente también se puede borrar
    (sin componentes se ajusta solo la línea base)."""
    win.n_components_spin.setValue(2)
    c2 = win.components_panels[1]
    c2.params["delta"].set_value(0.7)
    monkeypatch.setattr(type(win), "_confirm_component_removal",
                        lambda *a, **k: False)
    assert win.on_remove_component(1) is False
    assert win.n_components_spin.value() == 2
    assert abs(c2.params["delta"].value() - 0.7) < 1e-9
    win.n_components_spin.setValue(1)
    assert win.components_panels[0].remove_btn.isEnabled()
    assert win.on_remove_component(1) is False             # cancelado: sigue la 1
    assert win.n_components_spin.value() == 1


def test_dibujar_componentes_sextete_con_cuadrupolo_y_doblete(win):
    """Editor de mínimos › Dibujar: el gesto crea la componente con δ, ΔEQ,
    BHF y la profundidad que marca la altura del clic."""
    from types import SimpleNamespace
    from core.physics import sextet_line_positions
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.on_edit_minima(redetect=True)
    def ev(x, y, button=1):
        # Los ejes se rehacen al redibujar: siempre los de ahora.
        return SimpleNamespace(inaxes=win.canvas.ax, xdata=x, ydata=y, button=button)

    baseline = win.calib.to_view_state().baseline
    y0 = baseline * 0.97
    win.draw_kind_combo.setCurrentText("Sextete")
    win.btn_draw.setChecked(True)
    lines = sextet_line_positions(0.0, 0.0, 33.0)
    win._on_draw_press(ev(lines[0], y0))
    win._on_draw_motion(ev(lines[5], y0))
    assert win._draw_artists                      # vista previa en pantalla
    win._on_draw_release(ev(lines[5], y0))
    assert win._draw_phase == "quad"
    win._on_draw_motion(ev(lines[2] - 0.1, y0))
    win._on_draw_press(ev(lines[2] - 0.1, y0))
    assert win._draw_phase is None and not win._draw_artists

    cp = win.components_panels[0]                 # sustituye a la 1 sin tocar
    assert win.n_components_spin.value() == 1
    assert cp.kind == "Sextete"
    assert abs(cp.params["bhf"].value() - 33.0) < 0.01
    assert abs(cp.params["quad"].value() - 0.1) < 1e-3
    assert abs(cp.params["delta"].value() + 0.05) < 1e-3
    assert not cp.params["quad"].is_fixed()
    # La componente sola pasa por la altura del clic en la línea 1.
    depth = cp.params["depth"].value()
    assert depth > 0
    dip = baseline - win._model_of_drawn([lines[0]], {"delta": -0.05, "quad": 0.1,
                                                      "bhf": 33.0}, depth)[0]
    assert abs(dip - (baseline - y0)) < 2e-3 * baseline

    # Doblete: ya no sustituye; va a la 2.
    win.draw_kind_combo.setCurrentText("Doblete")
    win._on_draw_press(ev(-0.5, y0))
    win._on_draw_motion(ev(1.3, y0))
    win._on_draw_release(ev(1.3, y0))
    c2 = win.components_panels[1]
    assert win.n_components_spin.value() == 2
    assert c2.kind == "Doblete"
    assert abs(c2.params["delta"].value() - 0.4) < 1e-3
    assert abs(c2.params["quad"].value() - 1.8) < 1e-3

    # Un clic sin arrastrar no crea nada; Esc cancela a medio gesto.
    win._on_draw_press(ev(0.2, y0))
    win._on_draw_release(ev(0.2, y0))
    win._on_draw_press(ev(0.2, y0))
    win._cancel_drawing()
    assert win.n_components_spin.value() == 2
    assert not win._draw_artists


def test_dibujar_singlete_y_no_interfiere_con_los_minimos(win):
    from types import SimpleNamespace
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.on_edit_minima(redetect=True)
    n_min = len(win._minima_entries)
    win.draw_kind_combo.setCurrentText("Singlete")
    win.btn_draw.setChecked(True)
    e = SimpleNamespace(inaxes=win.canvas.ax, xdata=0.33, ydata=0.98, button=1)
    win._on_minima_canvas_click(e)                # dibujando: no añade mínimos
    win._on_draw_press(e)
    win._on_draw_release(e)
    assert len(win._minima_entries) == n_min
    cp = win.components_panels[0]
    assert cp.kind == "Singlete" and abs(cp.params["delta"].value() - 0.33) < 1e-6
    win._exit_minima_edit()
    assert not win.btn_draw.isChecked()


def test_mover_componentes_con_tiradores(win):
    """Editor de mínimos › Mover: arrastrar una línea del doblete cambia δ y
    ΔEQ con la otra quieta; el rombo mueve δ; lo fijo o ligado no se coge."""
    from types import SimpleNamespace
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.on_edit_minima(redetect=True)
    cp = win.components_panels[0]
    cp.type_combo.setCurrentText("Doblete")
    cp.params["delta"].set_value(0.4)
    cp.params["quad"].set_value(1.0)
    cp.params["quad"].set_fixed(False)
    win.btn_move.setChecked(True)
    assert win._handle_artists                     # tiradores pintados

    def ev(x, button=1):
        ax = win.canvas.ax
        px, py = ax.transData.transform((x, 1.0))
        return SimpleNamespace(inaxes=ax, xdata=x, ydata=1.0, x=px, y=py, button=button)

    # Línea derecha (0.9) → 1.4: la izquierda (-0.1) no se mueve.
    win._on_draw_press(ev(0.9))
    assert win._grab is not None
    win._on_draw_motion(ev(1.4))
    assert win._grab_artists                       # vista previa
    win._on_draw_release(ev(1.4))
    assert abs(cp.params["quad"].value() - 1.5) < 1e-3
    assert abs(cp.params["delta"].value() - 0.65) < 1e-3
    assert "ΔEQ" in win.statusBar().currentMessage()

    # Rombo (δ = 0.65) → 0.2.
    win._on_draw_press(ev(0.65))
    win._on_draw_release(ev(0.2))
    assert abs(cp.params["delta"].value() - 0.2) < 1e-3
    assert abs(cp.params["quad"].value() - 1.5) < 1e-3

    # Fijo: no se coge y se dice por qué.
    cp.params["quad"].set_fixed(True)
    win._on_draw_press(ev(0.95))
    from mossbauer_i18n import tr
    assert win._grab is None
    assert win.statusBar().currentMessage() == tr("handles.blocked_fixed", idx=1, param="ΔEQ")
    # Ligado (destino de una ligadura): tampoco.
    cp.params["quad"].set_fixed(False)
    win.constraints = [{"target": "s1_delta", "source": "s1_quad", "factor": 0.1,
                        "offset": 0.0}]
    win._on_draw_press(ev(0.2))
    assert win._grab is None
    assert win.statusBar().currentMessage() == tr("handles.blocked_constraint", idx=1, param="δ")
    win.constraints = []
    # Esc a medio arrastre deja todo como estaba; «Dibujar» apaga «Mover».
    win._on_draw_press(ev(0.95))
    win._on_draw_motion(ev(2.0))
    win._cancel_grab()
    assert abs(cp.params["quad"].value() - 1.5) < 1e-3
    win.btn_draw.setChecked(True)
    assert not win.btn_move.isChecked() and not win._handle_artists


def test_biblioteca_varios_sitios_guardar_y_cargar(win, tmp_path, monkeypatch):
    """Guardar dos componentes como sitios de un compuesto y cargarlo entero:
    el sitio 1 en la componente elegida y el 2 en la siguiente libre."""
    from core.compound_library import CompoundLibrary
    from gui import compound_library_ui as clu
    win._compounds = CompoundLibrary(tmp_path / "lib")
    win._load_file(DATA / "magnetita_Fe3O4.adt")
    win.n_components_spin.setValue(2)
    c1, c2 = win.components_panels[:2]
    c1.params["delta"].set_value(0.28)
    c1.params["bhf"].set_value(49.0)
    c2.params["delta"].set_value(0.67)
    c2.params["bhf"].set_value(46.0)

    def sites_ok(self):
        self.rows[0][2].setText("A")
        self.rows[1][2].setText("B")
        return QtWidgets.QDialog.DialogCode.Accepted

    def add_ok(self):
        self.name_combo.setCurrentText("Magnetita propia")
        self.temp_edit.setText("295")
        return QtWidgets.QDialog.DialogCode.Accepted

    monkeypatch.setattr(clu.SitesDialog, "exec", sites_ok)
    monkeypatch.setattr(clu.AddToLibraryDialog, "exec", add_ok)
    entry = win.save_components_to_library(c1)
    assert entry is not None and entry.n_sites == 2
    saved = win._compounds.find("Magnetita propia").entries[0]
    assert [s.label for s in saved.sites()] == ["A", "B"]
    areas = [s.area_pct for s in saved.sites()]
    assert all(a is not None for a in areas) and abs(sum(areas) - 100.0) < 1e-6

    # Cargar todo en la componente 1 con solo una activa: B va a la 2.
    win.n_components_spin.setValue(1)
    comp = win._compounds.find("Magnetita propia")
    c1.params["delta"].set_value(0.0)
    assert win.apply_library_sites(c1, comp, comp.entries[0])
    assert win.n_components_spin.value() == 2
    assert abs(c1.params["bhf"].value() - 49.0) < 1e-6
    assert abs(c2.params["bhf"].value() - 46.0) < 1e-6
    assert "A → 1" in win.statusBar().currentMessage()
    assert "B → 2" in win.statusBar().currentMessage()


def test_biblioteca_importar_con_choques(win, tmp_path, monkeypatch):
    from core.compound_library import CompoundEntry, CompoundLibrary, export_compounds
    from gui import compound_library_ui as clu
    mine = win._compounds = CompoundLibrary(tmp_path / "mine")
    mine.add_entry("FeL", CompoundEntry(kind="Doblete", params={"delta": 0.45, "quad": 1.0},
                                        temperature_k=80.0))
    other = CompoundLibrary(tmp_path / "other")
    other.add_entry("FeL", CompoundEntry(kind="Doblete", params={"delta": 0.47, "quad": 1.0},
                                         temperature_k=80.0))
    path = export_compounds(other.list(), tmp_path / "x.json", origin="Grupo B")

    seen = {}

    def run(self):
        seen["origin"] = self.origin_edit.text()
        seen["rows"] = len(self.combos)
        combo = next(iter(self.combos.values()))
        combo.setCurrentIndex(combo.findData("theirs"))
        return QtWidgets.QDialog.DialogCode.Accepted

    monkeypatch.setattr(clu.ImportPlanDialog, "exec", run)
    monkeypatch.setattr(QtWidgets.QMessageBox, "information", lambda *a, **k: None)
    assert clu.import_compounds_interactive(win, mine, path)
    assert seen == {"origin": "Grupo B", "rows": 1}
    e = mine.find("FeL").entries
    assert [x.params["delta"] for x in e] == [0.47] and e[0].origin.startswith("Grupo B")


def test_identificar_fases_con_condiciones(win, tmp_path, monkeypatch):
    """La T de la medida corrige δ de la referencia y se dice en la tabla."""
    from core.compound_library import CompoundEntry, CompoundLibrary
    win._compounds = CompoundLibrary(tmp_path / "lib")
    win._compounds.add_entry("FeL", CompoundEntry(
        kind="Doblete", params={"delta": 0.50, "quad": 1.0}, temperature_k=80.0,
        medium="frozen_solution", delta_reference="source"))
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    cp = win.components_panels[0]
    cp.type_combo.setCurrentText("Doblete")
    cp.params["delta"].set_value(0.389)
    cp.params["quad"].set_value(1.0)
    monkeypatch.setattr(win, "phase_delta_offset", lambda: 0.0, raising=False)
    win.phase_conditions().update(temperature=295.0, medium="frozen_solution")
    data = win._gather_suggestions()
    best = next(m for m in data[0][3] if m.source == "user")
    assert abs(best.delta_shift + 0.111) < 0.005 and not best.medium_mismatch
    # Sin la T de la medida no se corrige y casa peor.
    win.phase_conditions().update(temperature=None)
    plain = next(m for m in win._gather_suggestions()[0][3] if m.source == "user")
    assert plain.delta_shift == 0.0 and plain.score < best.score


def test_mascara_de_ajuste(win):
    """Ajuste › Marcar máscara: arrastrar añade un rango, se dibuja, va al
    FitState y a la sesión; el ajuste dice cuántos canales quedan fuera y χ²ᵣ
    con todos; clic derecho lo quita y otro espectro la borra."""
    from types import SimpleNamespace
    from mossbauer_i18n import tr
    win._load_file(DATA / "hierro_metalico_alphaFe.adt")
    win.act_mask_edit.setChecked(True)

    def ev(x, button=1):
        ax = win.canvas.ax
        px, py = ax.transData.transform((x, 1.0))
        return SimpleNamespace(inaxes=ax, xdata=x, ydata=1.0, x=px, y=py, button=button)

    win._on_mask_press(ev(-1.0))
    win._on_mask_motion(ev(-0.4))
    assert win._mask_preview is not None
    win._on_mask_release(ev(-0.5))
    assert win.fit_mask == [(-1.0, -0.5)]
    assert win._mask_artists and win.act_mask_clear.isEnabled()
    assert "mm/s" in win.statusBar().currentMessage()
    # Un clic sin arrastre no crea nada.
    win._on_mask_press(ev(2.0))
    win._on_mask_release(ev(2.01))
    assert win.fit_mask == [(-1.0, -0.5)]

    state = win._build_state()
    assert state.fit_mask == [(-1.0, -0.5)]
    win.on_fit()
    stats = win.runtime_results.fit_result.stats
    assert stats["n_masked"] > 0 and "red_chi2_all" in stats
    assert win.fit_mask_result_note(stats) in win.runtime_results.gui_result.message

    # Sesión: se guarda y se restaura.
    payload = win._session_payload()
    assert payload["model_state"]["fit_mask"] == [[-1.0, -0.5]]
    win.set_fit_mask([], announce=False)
    win._apply_session_payload(payload)
    assert win.fit_mask == [(-1.0, -0.5)]

    # Clic derecho dentro: se quita.
    win._on_mask_press(ev(-0.7, button=3))
    assert win.fit_mask == [] and not win.act_mask_clear.isEnabled()

    # Otro espectro: la máscara de antes se quita.
    win.set_fit_mask([(1.0, 2.0)], announce=False)
    win._load_file(DATA / "magnetita_Fe3O4.adt")
    assert win.fit_mask == []
    win.act_mask_edit.setChecked(False)
    assert win.fit_mask_status() == tr("mask.cleared")


def test_mascara_en_distribucion_y_serie(win):
    """La distribución usa la máscara (canales fuera en el mensaje y en la
    bondad) y la serie la lleva en la plantilla, dicha y sombreada."""
    from mossbauer_i18n import tr
    win._show_distribution_dialog = lambda r: None
    win._load_file(DATA / "sintetico_dist_bhf_gaussiana.adt")
    win.mode_combo.setCurrentIndex(1)
    win.dist_panel.nbins.set_value(16)
    win.set_fit_mask([(-1.0, 1.0)], announce=False)
    win.on_fit()
    msg = win.runtime_results.gui_result.message
    assert tr("mask.fit_note", n=0, total=0, all="").split("0")[0] in msg
    res = win.runtime_results.distribution_result
    assert res.fitted_curve.size == win.file.y_data.size
    g = win._distribution_summary(res)["goodness"]
    keep = win._dist_mask_keep()
    assert g["n_masked"] == (~keep).sum() and g["n_points"] == keep.sum()

    # Serie (discreta): la plantilla lleva la máscara y lo dice.
    from gui.series_window import SeriesWindow
    win.mode_combo.setCurrentIndex(0)
    sw = SeriesWindow(win)
    sw._take_template_from_window(quiet=True)
    assert sw.series_fit_mask() == [(-1.0, 1.0)]
    assert tr("mask.series_note", ranges="").split("{")[0][:6] in sw.template_label.text()


def test_bloques_y_barrido_de_delta_en_la_ventana(win, tmp_path):
    """Dos P(ΔEQ) (Fe³⁺ y Fe²⁺ con δ distintos) desde el panel: tabla de
    bloques adicionales con δ libre, barrido del δ de arranque, subespectro
    y área de cada bloque, sus momentos con σ y la sesión que los guarda."""
    import json
    import numpy as np
    import mossbauer_distribution as md
    v = np.linspace(-4, 4, 256)
    c = md.parameter_grid(0, 3.5, 70)

    def g(mu, s):
        w = np.exp(-0.5 * ((c - mu) / s) ** 2)
        return w / np.trapezoid(w, c)
    k1 = md.build_hyperfine_distribution_kernel(v, c, variable="quad", delta=0.35,
                                                gamma=0.25, bhf=0.0)
    k2 = md.build_hyperfine_distribution_kernel(v, c, variable="quad", delta=1.05,
                                                gamma=0.25, bhf=0.0)
    y0 = 1 - k1 @ (0.004 * g(0.8, 0.25)) - k2 @ (0.006 * g(2.1, 0.3))
    path = tmp_path / "q2.dat"
    np.savetxt(path, np.column_stack([v, np.random.default_rng(1).poisson(y0 * 1e6)]),
               header="velocity counts")
    win._load_file(path)
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    win.mode_combo.setCurrentIndex(2)                     # P(ΔEQ)
    d = win.dist_panel
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("Gaussiana"))
    assert d.blocks_box.isVisibleTo(d) and d.delta_scan.isChecked()
    d.delta.set_value(1.2)                                # arranque lejano
    d.delta.set_fixed(False)
    d.gamma.set_value(0.25)
    d.gamma.set_fixed(True)
    d.bmin.set_value(0.0)
    d.bmax.set_value(3.5)
    d.nbins.set_value(35)
    d.blocks_box.add_block({"delta": 1.0, "gamma": 0.25, "pmin": 0.0, "pmax": 3.5,
                            "nbins": 35, "fix_delta": False, "fix_gamma": True})
    win.on_fit()
    r = captured["r"]
    (b,) = r.blocks
    gv = r.global_values
    assert gv["delta_scan"]["start_given"] == pytest.approx(1.2)
    assert len(gv["delta_scan"]["rows"]) == 21
    assert d.delta.value() == pytest.approx(0.35, abs=0.03)
    assert d.blocks_box.blocks()[0]["delta"] == pytest.approx(1.05, abs=0.03)
    assert gv["blocks"][0]["mean"] == pytest.approx(2.1, abs=0.05)
    assert gv["blocks"][0]["mean_err"] > 0
    assert gv["blocks"][0]["delta_err"] > 0 and "gamma_err" not in gv["blocks"][0]
    pcts = [row[3] for row in r.area_split]
    assert len(pcts) == 2 and pcts[0] == pytest.approx(40, abs=4)
    idxs = [idx for idx, _k, _c in win.canvas.last_render["components"]]
    assert 0 in idxs and -1 in idxs                       # bloque 1 y bloque 2
    msg = win.runtime_results.gui_result.message
    assert "1.200 →" in msg and "2" in msg
    # Se guarda en la sesión y se restaura.
    payload = win._project_state().to_session_payload()
    ms = payload["model_state"]
    assert len(ms["dist_blocks"]) == 1 and ms["dist_delta_scan"] is True
    d.blocks_box.set_blocks([])
    d.delta_scan.setChecked(False)
    sp = tmp_path / "s.json"
    sp.write_text(json.dumps(payload, default=str), encoding="utf-8")
    win.load_session_file(sp)
    assert len(d.blocks_box.blocks()) == 1 and d.delta_scan.isChecked()
    # Formas sin bloques: la tabla se oculta.
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("Binomial"))
    assert not d.blocks_box.isVisibleTo(d)


def test_vbf_ajusta_juntos_gaussianas_y_globales_en_la_ventana(win):
    """VBF con δ libre: tras el bucle externo, gaussianas y globales juntos
    (global_values["vbf_joint"]), nunca peor que el bucle; sin globales
    libres no se hace."""
    win._load_file(DATA / "sintetico_dist_deq.adt")
    captured = {}
    win._show_distribution_dialog = lambda r: captured.setdefault("r", r)
    win.mode_combo.setCurrentIndex(2)                     # P(ΔEQ)
    d = win.dist_panel
    d.shape_combo.setCurrentIndex(d.shape_combo.findData("VBF"))
    d.gamma.set_value(0.18)
    d.gamma.set_fixed(True)
    d.delta.set_value(0.0)
    d.delta.set_fixed(False)
    win.on_fit()
    j = captured.pop("r").global_values["vbf_joint"]
    assert j["kept"] in ("joint", "outer") and j["chi2_final"] <= j["chi2_outer"] * (1 + 1e-9)
    assert d.delta.value() == pytest.approx(0.2408, abs=0.03)
    d.delta.set_fixed(True)
    win.on_fit()
    assert captured.pop("r").global_values.get("vbf_joint") is None


def test_sesion_no_hereda_nada_de_la_ventana_que_la_carga(win, make_window):
    """Cargar una sesión da lo mismo venga la ventana de donde venga.

    Petición de usuarios: «carga algunos parámetros, pero no todos». Cinco
    cosas dependían del estado previo o del orden de restauración.
    """
    otra = make_window()
    # 1) σ de Voigt libre, sobre una ventana en Lorentziana.
    win.calib._set_line_profile("Voigt")
    win.calib.voigt_sigma.set_fixed(False)
    win.calib._refresh_fit_sigma()
    # 2) «Ajustar Vmax» con el BHF de una componente liberado después.
    win._building = True
    win.calib.fit_velocity.setChecked(True)
    win._building = False
    win._sync_component_count(3)
    win.components_panels[0].params["bhf"].set_fixed(False)
    # 3) Distribución con nítidos y una componente intermedia desactivada.
    win.mode_combo.setCurrentIndex(1)
    win._set_dist_use_sharp(True)
    win.components_panels[1].enabled.setChecked(False)
    # 4) Kernel normal, sobre una ventana con fuente polarizada.
    win.dist_panel.kernel_combo.setCurrentIndex(1)
    otra.dist_panel.source_polarized.setChecked(True)
    # 5) Un valor fuera del rango por defecto del control.
    win.calib.slope.set_value(win.calib.slope._hi * 2 + 1, widen=True)
    payload = win._session_payload()

    otra._apply_session_payload(payload)
    ms, guardado = otra._session_payload()["model_state"], payload["model_state"]
    assert guardado["fit_sigma"] and ms["fit_sigma"]
    assert ms["fit_velocity"] and ms["fixed"]["s1_bhf"] is False
    assert ms["sextet_enabled"] == guardado["sextet_enabled"]
    assert ms["dist_kernel_treatment"] == guardado["dist_kernel_treatment"] != "polarized"
    assert ms["vars"]["slope"] == pytest.approx(guardado["vars"]["slope"])


def test_distribucion_dibuja_las_nitidas_antes_de_ajustar(win, monkeypatch):
    """Sin ajuste de distribución, las nítidas activas se dibujan con los
    valores de su panel (para colocarlas); sin nítidas, solo los datos."""
    win._load_file(ROOT / "data_sample" / "Fe3O4.adt")
    win.n_components_spin.setValue(1)
    win.mode_combo.setCurrentIndex(1)                       # P(BHF)
    dibujado = []
    monkeypatch.setattr(win, "_render_fit_result", lambda r: dibujado.append(r))
    win.dist_panel.use_sharp.setChecked(True)
    win._refresh_plot()
    r = dibujado[-1]
    assert [c[0] for c in r.components] == [1] and r.model is None
    win.dist_panel.use_sharp.setChecked(False)
    win._refresh_plot()
    assert not dibujado[-1].components
