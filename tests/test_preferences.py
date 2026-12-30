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


def test_aplicar_cambia_y_guarda(win, config_restaurada):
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


def test_canal_de_actualizaciones(win, monkeypatch, config_restaurada):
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


# ── Exportar / importar configuración ────────────────────────────────────
def test_exportar_configuracion_desde_preferencias(win, monkeypatch, tmp_path,
                                                 config_restaurada):
    from core import config_bundle as cb
    from gui import file_dialogs
    win._set_plot_style("dark")
    dest = tmp_path / "mia"
    monkeypatch.setattr(file_dialogs, "get_save_file_name",
                        lambda *a, **k: (str(dest), "ZIP (*.zip)"))
    monkeypatch.setattr(QtWidgets.QDialog, "exec",
                        lambda self: QtWidgets.QDialog.DialogCode.Accepted)
    dlg = PreferencesDialog(win)
    dlg.btn_export.click()
    zipf = tmp_path / "mia.zip"
    b = cb.read_config_bundle(zipf)
    assert "preferences" in b.parts and b.preferences["plot_style"] == "dark"
    assert "recent_files" not in b.preferences


@pytest.fixture
def config_restaurada():
    """Deja settings.json y update_settings.json (los de prueba) como estaban: lo
    importado no debe llegar a las ventanas de los tests siguientes."""
    from core import data_io
    paths = [data_io.SETTINGS_PATH, data_io.CONFIG_DIR / "update_settings.json"]
    antes = {p: (p.read_bytes() if p.exists() else None) for p in paths}
    yield
    for p, data in antes.items():
        if data is None:
            p.unlink(missing_ok=True)
        else:
            p.write_bytes(data)


def test_importar_configuracion(win, monkeypatch, tmp_path, config_restaurada):
    from core import config_bundle as cb
    from gui import config_transfer, instrument_manager
    otro = tmp_path / "otro"
    otro.mkdir()
    from gui.themes import COLOR_THEMES
    color = next(k for k in COLOR_THEMES if k != win.color_theme)
    conv = "legacy" if win.sextet_pattern != "legacy" else "normos"
    barra = not win.show_toolbar
    win._save_settings()
    (otro / "settings.json").write_text(json.dumps(
        {"color_theme": color, "sextet_pattern": conv, "show_toolbar": barra}),
        encoding="utf-8")
    from core.instruments import InstrumentLibrary, InstrumentProfile
    InstrumentLibrary(otro / "instruments").save(InstrumentProfile(name="Equipo del grupo"))
    paquete = cb.export_config(tmp_path / "grupo.zip", cb.PARTS, otro)

    vistos = []
    monkeypatch.setattr(config_transfer.ImportConfigDialog, "exec",
                        lambda self: (vistos.append([r[0] for r in self.diffs]),
                                      QtWidgets.QDialog.DialogCode.Accepted)[1])
    equipos = []
    monkeypatch.setattr(instrument_manager, "import_instruments_interactive",
                        lambda parent, lib, path: equipos.append(path.name) or True)
    patron_abierto = win.sextet_pattern
    hechas = config_transfer.import_config_interactive(win, path=paquete)
    assert hechas == ["preferences", "instruments"]
    assert {"color_theme", "sextet_pattern", "show_toolbar"} <= set(vistos[0])
    assert win.color_theme == color
    assert win.show_toolbar is barra and win.act_show_toolbar.isChecked() is barra
    assert win.sextet_pattern == patron_abierto            # el análisis abierto no cambia
    assert win._pref_conventions["sextet_pattern"] == conv  # sí los análisis nuevos
    assert equipos == ["instruments.zip"]
    assert _settings()["color_theme"] == color


def test_importar_un_zip_que_no_es_de_configuracion(win, monkeypatch, tmp_path):
    import zipfile
    from gui import config_transfer
    malo = tmp_path / "otra_cosa.zip"
    with zipfile.ZipFile(malo, "w") as zf:
        zf.writestr("a.txt", "hola")
    avisos = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "critical",
                        staticmethod(lambda *a, **k: avisos.append(a[2])))
    assert config_transfer.import_config_interactive(win, path=malo) == []
    assert avisos and "Fitbauer" in avisos[0]
