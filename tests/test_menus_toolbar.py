"""Menús con submenús, barra de herramientas y estrategia sincronizada (6.2)."""
from __future__ import annotations

import pytest

from gui.menu_builder import MENU_LAYOUT, TOOLBAR_LAYOUT, TOOLBAR_TEXT, menu_items_by_top
from mossbauer_i18n import tr


@pytest.fixture
def win(qtbot):
    import mossbauer_qt
    w = mossbauer_qt.MossbauerQtWindow()
    qtbot.addWidget(w)
    yield w
    w._dirty = False


def _ids(items):
    for it in items:
        if isinstance(it, tuple):
            yield from _ids(it[1])
        elif it != "-":
            yield it


def test_cada_accion_en_un_solo_sitio():
    todos = [i for _k, items in MENU_LAYOUT for i in _ids(items)]
    assert len(todos) == len(set(todos))


def test_exportaciones_juntas_en_archivo(win):
    exp = win._menus["menu.export"]
    textos = [a.text() for a in exp.actions() if not a.isSeparator()]
    for aid in ("file.export_all", "file.save_fit", "file.export_report",
                "file.export_distribution", "file.copy_results"):
        assert win._action_registry[aid].text() in textos
        assert menu_items_by_top()[aid] == "menu.file"
    resultados = win._menus["menu.results"]
    assert win._action_registry["file.save_fit"] not in resultados.actions()


def test_submenus_con_su_titulo(win):
    for key in ("menu.export", "menu.autofit", "menu.constraints", "menu.strategy",
                "menu.mask", "menu.errors", "menu.plot", "menu.panels"):
        assert win._menus[key].title() == tr(key)


def test_barra_con_las_mismas_acciones(win):
    assert win.main_toolbar.isVisible() or not win.isVisible()
    for item in TOOLBAR_LAYOUT:
        if item == "-" or item.startswith("@"):
            continue
        act = win._action_registry[item]
        assert act in win.main_toolbar.actions()
        assert act.iconText() in (tr(TOOLBAR_TEXT[item]),) or "Diagn" in act.iconText()
    # Mismo QAction: lo desactivado en el menú también lo está en la barra.
    assert not win._toolbar_buttons["fit.run"].isEnabled()
    assert win._toolbar_buttons["@autofit"].menu() is win._menus["menu.autofit"]
    assert win._toolbar_buttons["@add_component"].menu() is win._menus["menu.add_component"]


def test_ocultar_la_barra_se_guarda(win):
    import json
    from core import data_io
    win.act_show_toolbar.setChecked(False)
    assert win.main_toolbar.isHidden()
    data = json.loads(data_io.SETTINGS_PATH.read_text(encoding="utf-8"))
    assert data["show_toolbar"] is False
    win.act_show_toolbar.setChecked(True)
    assert not win.main_toolbar.isHidden()


def test_estrategia_menu_y_panel_sincronizados(win):
    win._strategy_actions["explore"].trigger()
    assert win.strategy_combo.currentText() == "explore"
    win.strategy_combo.setCurrentText("local")
    assert win._strategy_actions["local"].isChecked()
    assert not win._strategy_actions["explore"].isChecked()


def test_ollama_fuera_del_panel(win):
    assert not hasattr(win, "btn_sim_ai")
    assert menu_items_by_top()["fit.ollama_start"] == "menu.tools"


def test_semaforo_del_diagnostico_en_la_barra(win):
    from core.fit_diagnostics import Check
    win._set_fit_diagnostics([Check(key="x", title="t", value="v", threshold="th",
                                    status="warn")], summary="s")
    assert win.act_fit_diagnostics.iconText().startswith("⚠")
    win._set_fit_diagnostics([])
    assert win.act_fit_diagnostics.iconText() == tr("toolbar.diagnostics")


def test_diagnostico_abierto_se_actualiza_con_otro_ajuste(win):
    """Con la ventana de diagnóstico abierta, un ajuste nuevo la rellena (antes:
    NameError al refrescar la barra)."""
    from core.fit_diagnostics import Check
    c = Check(key="x", title="t", value="v", threshold="th", status="warn")
    win._set_fit_diagnostics([c], note="nota 1")
    win.show_fit_diagnostics()
    dlg = win._fit_diag_dialog
    dlg.show()
    seen = []
    dlg.set_checks = lambda checks, note="": seen.append((len(checks), note))
    win._set_fit_diagnostics([c, c], note="nota 2")
    assert seen == [(2, "nota 2")]
    dlg.close()


def test_importar_solo_en_el_menu(win):
    """«Abrir» ya reconoce casi todos los formatos: «Importar…» sigue en Archivo
    (Ctrl+I) pero no en la barra (decisión del autor, 2026-12-31)."""
    assert "file.import" not in TOOLBAR_LAYOUT
    assert win._action_registry["file.import"] not in win.main_toolbar.actions()
    assert menu_items_by_top()["file.import"] == "menu.file"
