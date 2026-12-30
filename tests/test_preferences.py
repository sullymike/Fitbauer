"""Ventana de Preferencias (6.2, paso 2): pestañas, accesos desde los menús
antiguos y que solo se aplique lo que cambia."""
from __future__ import annotations

import json

import pytest
from PySide6 import QtWidgets

from gui.preferences_dialog import PAGES, PreferencesDialog
from mossbauer_i18n import tr


@pytest.fixture
def win(qtbot):
    import mossbauer_qt
    w = mossbauer_qt.MossbauerQtWindow()
    qtbot.addWidget(w)
    yield w
    w._dirty = False


def _settings() -> dict:
    from core import data_io
    p = data_io.SETTINGS_PATH
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def test_preferencias_en_archivo_con_su_atajo(win):
    act = win._action_registry["file.preferences"]
    assert act in win._menus["menu.file"].actions()
    assert act.shortcut().toString() == "Ctrl+,"
    assert act.menuRole() == act.MenuRole.PreferencesRole


@pytest.mark.parametrize("aid, page", [
    ("data.ask_instrument", "general"),
    ("help.configure_updates", "general"),
    ("model.param_limits", "fit"),
    ("view.appearance_prefs", "appearance"),
])
def test_los_menus_antiguos_abren_su_pestana(win, monkeypatch, aid, page):
    abiertas = []

    def exec_(self):
        abiertas.append(PAGES[self.tabs.currentIndex()])
        return QtWidgets.QDialog.DialogCode.Rejected
    monkeypatch.setattr(PreferencesDialog, "exec", exec_)
    act = win._action_registry[aid]
    assert "→" in act.text()
    act.trigger()
    assert abiertas == [page]


def test_tema_e_idioma_salen_de_vista(win):
    vista = win._menus["menu.view"]
    titulos = [a.text() for a in vista.actions()]
    for key in ("options.theme", "options.color_theme", "menu.language"):
        assert tr(key) not in titulos


def test_aplicar_cambia_y_guarda(win):
    dlg = PreferencesDialog(win, "appearance")
    dlg.ck_ask_instrument.setChecked(not win.ask_instrument_on_open)
    otro_color = next(dlg.cb_color.itemData(i) for i in range(dlg.cb_color.count())
                      if dlg.cb_color.itemData(i) != win.color_theme)
    dlg.cb_color.setCurrentIndex(dlg.cb_color.findData(otro_color))
    dlg.cb_plot.setCurrentIndex(dlg.cb_plot.findData("publication"))
    dlg.ck_toolbar.setChecked(False)
    assert dlg.apply()
    assert win.color_theme == otro_color
    assert win.plot_style_name == "publication"
    marcado = [a.data() for a in win.style_action_group.actions() if a.isChecked()]
    assert marcado == ["publication"]
    assert win.show_toolbar is False and not win.act_show_toolbar.isChecked()
    s = _settings()
    assert s.get("ask_instrument_on_open") == win.ask_instrument_on_open
    assert s.get("show_toolbar") is False


def test_sin_cambios_no_se_toca_nada(win, monkeypatch):
    from core import param_overrides
    llamadas = []
    for name in ("_set_language", "_set_qt_style", "_apply_color_theme", "_set_plot_style",
                 "_set_ask_instrument_on_open", "apply_param_limits", "_save_qt_update_prefs"):
        monkeypatch.setattr(win, name, lambda *a, _n=name, **k: llamadas.append(_n))
    from gui import updates
    monkeypatch.setattr(updates, "save_update_settings",
                        lambda *a, **k: llamadas.append("channel"))
    dlg = PreferencesDialog(win)
    assert dlg.apply()
    assert llamadas == []
    assert not param_overrides.PARAM_LIMITS_PATH.exists()   # los defectos no se congelan


def test_limites_se_guardan_y_se_aplican(win, monkeypatch):
    from core import param_overrides
    aplicados = []
    monkeypatch.setattr(win, "apply_param_limits", lambda: aplicados.append(True))
    dlg = PreferencesDialog(win, "fit")
    tabla = dlg.limits._tab_component._table
    tabla.item(0, 3).setText("7.5")                         # máximo del primer parámetro
    assert dlg.apply()
    assert aplicados == [True]
    guardado = json.loads(param_overrides.PARAM_LIMITS_PATH.read_text(encoding="utf-8"))
    nombre = tabla.item(0, 0).data(0x0100)                  # Qt.UserRole
    assert guardado["component"][nombre]["hi"] == 7.5
    param_overrides.PARAM_LIMITS_PATH.unlink()


def test_canal_de_actualizaciones(win, monkeypatch):
    from gui import updates
    guardado = {}
    monkeypatch.setattr(updates, "save_update_settings",
                        lambda _d, cfg, parent=None: guardado.update(cfg))
    dlg = PreferencesDialog(win)
    (dlg.rb_stable if dlg.rb_all.isChecked() else dlg.rb_all).setChecked(True)
    assert dlg.apply()
    assert guardado["channel"] == ("all" if dlg.rb_all.isChecked() else "stable")


def test_atajo_repetido_no_se_guarda(win, monkeypatch):
    from PySide6 import QtGui
    avisos = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning",
                        staticmethod(lambda *a, **k: avisos.append(a)))
    dlg = PreferencesDialog(win, "general")
    edits = dlg.shortcuts.findChildren(QtWidgets.QKeySequenceEdit)
    edits[1].setKeySequence(QtGui.QKeySequence(edits[0].keySequence()))
    assert not dlg.apply()
    assert avisos and PAGES[dlg.tabs.currentIndex()] == "shortcuts"
