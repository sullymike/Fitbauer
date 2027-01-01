"""Añadir una componente de un tipo, dibujarla sin el editor de mínimos y
cambiar el orden de las componentes (esquema 6.2, paso 3)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from PySide6 import QtWidgets

import mossbauer_qt as mq
from core.component_edit import move_order, order_by_area, reorder_components

ROOT = Path(__file__).resolve().parents[1] / "data_sample"


# ── Núcleo ───────────────────────────────────────────────────────────────
def _state():
    return {"n_components": 3,
            "vars": {"s1_delta": 0.1, "s2_delta": 0.2, "s3_delta": 0.3, "s4_delta": 0.4,
                     "baseline": 1.0},
            "fixed": {"s1_bhf": True, "s3_bhf": False},
            "bounds_user": {"s2_gamma1": [0.1, 0.5]},
            "component_kind": {"1": "Sextete", "2": "Doblete", "3": "Singlete", "4": "Sextete"},
            "component_color": {"3": "#ff0000"},
            "constraints": [{"target": "s3_gamma1", "source": "s1_gamma1", "factor": 1.0,
                             "offset": 0.0}]}


def test_reordenar_mueve_todo_lo_que_va_por_numero():
    r = reorder_components(_state(), [3, 1, 2])
    s = r.state
    assert s["vars"] == {"s1_delta": 0.3, "s2_delta": 0.1, "s3_delta": 0.2, "s4_delta": 0.4,
                         "baseline": 1.0}
    assert s["fixed"] == {"s2_bhf": True, "s1_bhf": False}
    assert s["bounds_user"] == {"s3_gamma1": [0.1, 0.5]}
    assert s["component_kind"] == {"1": "Singlete", "2": "Sextete", "3": "Doblete",
                                   "4": "Sextete"}                 # la 4 (sin usar) no se mueve
    assert s["component_color"] == {"1": "#ff0000"}
    assert s["constraints"][0]["target"] == "s1_gamma1"
    assert s["constraints"][0]["source"] == "s2_gamma1"
    assert r.moved == {3: 1, 1: 2, 2: 3}


def test_orden_invalido_y_ayudas():
    with pytest.raises(ValueError):
        reorder_components(_state(), [1, 1, 2])
    assert move_order(3, 1, -1) is None and move_order(3, 3, 1) is None
    assert move_order(3, 2, -1) == [2, 1, 3] and move_order(3, 2, 1) == [1, 3, 2]
    assert order_by_area(3, {1: 10.0, 2: 30.0, 3: 20.0}) == [2, 3, 1]
    assert order_by_area(4, {2: 5.0, 4: 9.0}) == [4, 2, 1, 3]       # sin área, detrás
    assert order_by_area(3, {1: 5.0, 2: 5.0, 3: 5.0}) == [1, 2, 3]  # estable


# ── Ventana ──────────────────────────────────────────────────────────────
@pytest.fixture
def win(qapp, monkeypatch):
    ok = QtWidgets.QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical", "question"):
        monkeypatch.setattr(QtWidgets.QMessageBox, name,
                            staticmethod(lambda *a, **k: ok), raising=False)
    w = mq.MossbauerQtWindow()
    yield w
    w.mark_saved()
    w.close()
    w.deleteLater()


def test_anadir_componente_de_un_tipo(win):
    win._open_spectrum(ROOT / "Fe3O4.adt")
    assert win.on_add_component("Doblete") == 1        # sustituye la de por defecto sin tocar
    cp1 = win.components_panels[0]
    assert win._ui_action_state().n_components == 1 and cp1.kind == "Doblete"
    assert cp1.params["quad"].value() == pytest.approx(0.70)
    assert win.on_add_component("Singlete") == 2
    assert win._ui_action_state().n_components == 2
    assert win.components_panels[1].kind == "Singlete"
    # Las acciones del menú y el botón de la barra hacen lo mismo.
    win._action_registry["model.add_Sextete"].trigger()
    assert win._ui_action_state().n_components == 3
    assert win.components_panels[2].kind == "Sextete"
    assert win._toolbar_buttons["@add_component"].menu() is win._menus["menu.add_component"]


def test_mover_componentes_y_flechas(win):
    win._open_spectrum(ROOT / "Fe3O4.adt")
    win.on_add_component("Sextete")
    win.on_add_component("Doblete")
    win.components_panels[0].params["bhf"].set_value(49.0)
    win.components_panels[1].params["delta"].set_value(0.55)
    win.constraints = [{"target": "s2_gamma1", "source": "s1_gamma1", "factor": 1.0,
                        "offset": 0.0, "enabled": True}]
    cp1, cp2 = win.components_panels[:2]
    assert not cp1.up_btn.isEnabled() and cp1.down_btn.isEnabled()
    assert cp2.up_btn.isEnabled() and not cp2.down_btn.isEnabled()
    cp2.up_btn.click()                                  # la 2 pasa a ser la 1
    assert cp1.kind == "Doblete" and cp1.params["delta"].value() == pytest.approx(0.55)
    assert cp2.kind == "Sextete" and cp2.params["bhf"].value() == pytest.approx(49.0)
    assert win.constraints[0]["target"] == "s1_gamma1"
    assert win.constraints[0]["source"] == "s2_gamma1"
    assert "1→2" in win.statusBar().currentMessage()


def test_reordenar_descarta_el_resultado_y_ordenar_por_area(win, monkeypatch):
    win._open_spectrum(ROOT / "Fe3O4.adt")
    win.on_add_component("Sextete")
    win.on_add_component("Sextete")
    win.runtime_results.fit_result = object()
    monkeypatch.setattr(win, "component_area_percentages",
                        lambda values=None: ([1, 2], np.array([1.0, 3.0]), np.array([25., 75.])))
    win.components_panels[1].params["bhf"].set_value(45.5)
    assert win.on_sort_components_by_area()
    assert win.components_panels[0].params["bhf"].value() == pytest.approx(45.5)
    assert win.runtime_results.fit_result is None
    monkeypatch.setattr(win, "component_area_percentages",
                        lambda values=None: ([1, 2], np.array([3.0, 1.0]), np.array([75., 25.])))
    assert not win.on_sort_components_by_area()          # ya ordenadas
    win._action_registry["model.sort_by_area"].trigger()  # la acción existe y no rompe


def test_dibujar_sin_abrir_el_editor_de_minimos(win):
    assert not win.start_drawing("Doblete")              # sin espectro, no
    win._open_spectrum(ROOT / "Fe3O4.adt")
    assert win.start_drawing("Doblete")
    assert win.drawing_active and not win._minima_edit_mode
    assert win.draw_kind_combo.currentText() == "Doblete"
    win._on_escape()                                     # «Esc» sin nada a medias: sale
    assert not win.drawing_active and not win.btn_draw.isChecked()


# ── Borrar todas / trabajar sin componentes ──────────────────────────────
def test_borrar_todas_en_el_nucleo():
    from core.component_edit import clear_components
    s = _state()
    s["constraints"].append({"target": "baseline", "source": "slope", "factor": 1.0,
                             "offset": 0.0})
    r = clear_components(s)
    assert r.state["n_components"] == 0 and r.removed == 3
    assert not any(r.state["sextet_enabled"].values()) if "sextet_enabled" in r.state else True
    assert [c["target"] for c in r.state["constraints"]] == ["baseline"]
    assert [c["target"] for c in r.dropped_constraints] == ["s3_gamma1"]
    assert r.state["vars"]["s1_delta"] == 0.1          # las casillas no se tocan


def test_sin_componentes_el_nucleo_ajusta_solo_la_linea_base():
    from core.session import HeadlessSession, ModelState
    m = ModelState.defaults()
    m.n_components = 0
    for k in m.sextet_enabled:
        m.sextet_enabled[k] = False
    s = HeadlessSession(m)
    s.load_ws5(ROOT / "Fe3O4.adt")
    res = s.run_fit()
    assert set(res["values"]) == {"baseline", "slope"}
    assert res["stats"]["n_params"] == 2


def test_normos_no_exporta_sin_componentes():
    from core.normos_job import model_state_to_job
    from core.session import ModelState
    m = ModelState.defaults()
    m.n_components = 0
    for k in m.sextet_enabled:
        m.sextet_enabled[k] = False
    with pytest.raises(ValueError):
        model_state_to_job(m.to_model_state_dict())


def test_borrar_todas_y_recuperarlas(win):
    win._open_spectrum(ROOT / "Fe3O4.adt")
    win.on_add_component("Sextete")
    win.on_add_component("Doblete")
    win.components_panels[0].params["bhf"].set_value(47.5)
    win.constraints = [{"target": "s2_gamma1", "source": "s1_gamma1", "factor": 1.0,
                        "offset": 0.0, "enabled": True}]
    act_clear = win._action_registry["model.clear_components"]
    assert act_clear.isEnabled() and not win.act_restore_components.isEnabled()
    assert win.on_clear_components(confirm=False)
    assert win._ui_action_state().n_components == 0
    assert win.constraints == []
    assert not win.no_components_label.isHidden() and not act_clear.isEnabled()
    assert win.act_restore_components.isEnabled()
    assert not win.on_clear_components(confirm=False)        # nada que borrar
    # Sin componentes se ajusta la línea base y se guarda la sesión.
    win._refresh_plot()
    assert win.component_area_percentages()[0] == []
    # Recuperar: todo como estaba.
    assert win.on_restore_components(confirm=False)
    assert win._ui_action_state().n_components == 2
    assert win.components_panels[0].params["bhf"].value() == pytest.approx(47.5)
    assert win.components_panels[1].kind == "Doblete"
    assert win.constraints[0]["target"] == "s2_gamma1"
    assert win.no_components_label.isHidden() and not win.act_restore_components.isEnabled()


def test_borrar_la_ultima_con_la_x_y_anadir_otra(win, tmp_path):
    win._open_spectrum(ROOT / "Fe3O4.adt")
    win._confirm_component_removal = lambda *a, **k: True
    assert win.components_panels[0].remove_btn.isEnabled()
    assert win.on_remove_component(1)
    assert win._ui_action_state().n_components == 0
    win._write_session(tmp_path / "s.json")
    data = json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))
    assert data["model_state"]["n_components"] == 0
    assert win.load_session_file(tmp_path / "s.json")
    assert win._ui_action_state().n_components == 0
    assert win.on_add_component("Singlete") == 1
    assert win._ui_action_state().n_components == 1


def test_exportar_normos_sin_componentes_avisa(win, monkeypatch, tmp_path):
    from gui import file_dialogs
    win._open_spectrum(ROOT / "Fe3O4.adt")
    win.on_clear_components(confirm=False)
    dest = tmp_path / "x.JOB"
    monkeypatch.setattr(file_dialogs, "get_save_file_name", lambda *a, **k: (str(dest), ""))
    seen = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "information",
                        staticmethod(lambda *a, **k: seen.append(a[2])))
    win.on_export_normos_job()
    assert not dest.exists() and seen and "NORMOS" in seen[0]
