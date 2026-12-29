"""Una componente que el usuario añade empieza con los valores por defecto de
su tipo, no con lo que quedara en su panel oculto.

Petición de un usuario: al subir el número de componentes aparecían con
combinaciones de tipo y parámetros «aleatorias» (las de una sesión o un modelo
anterior). Las sesiones, el dibujo, la biblioteca y la detección siguen
poniendo sus propios valores.
"""
from __future__ import annotations

import pytest
from PySide6 import QtWidgets

import mossbauer_qt as mq
from core.params import NEW_COMPONENT_VALUES, new_component_state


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


def test_valores_por_tipo_en_el_nucleo():
    v, fijos = new_component_state("Doblete", 2)
    assert (v["delta"], v["quad"], v["gamma1"]) == (0.35, 0.70, 0.30)
    assert v["int1"] == v["int2"] == 1.0
    assert "quad" not in fijos and "gamma2" in fijos        # ΔEQ define el doblete
    v, fijos = new_component_state("Sextete", 3)
    assert v["bhf"] == NEW_COMPONENT_VALUES["Sextete"]["bhf"] and "quad" in fijos
    v, _ = new_component_state("NeelSize", 2)                # sin entrada: como sextete
    assert v["delta"] == NEW_COMPONENT_VALUES["Sextete"]["delta"]


def test_al_subir_el_numero_la_nueva_parte_de_cero(win):
    cp = win.components_panels[1]
    # Restos de un modelo anterior en el panel oculto.
    cp.type_combo.setCurrentText("Doblete")
    cp.params["delta"].set_value(1.9)
    cp.params["quad"].set_value(3.1)
    cp.params["gamma1"].set_value(2.5)
    cp.params["gamma1"].set_fit_limits(None, 3.0)
    cp.params["delta"].set_fixed(True)
    win.n_components_spin.setValue(2)                        # como el usuario
    assert cp.enabled.isChecked()
    assert cp.kind == "Doblete"
    assert cp.params["delta"].value() == pytest.approx(0.35)
    assert cp.params["quad"].value() == pytest.approx(0.70)
    assert cp.params["gamma1"].value() == pytest.approx(0.30)
    assert not cp.params["gamma1"].has_fit_limits()
    assert not cp.params["delta"].is_fixed() and not cp.params["quad"].is_fixed()
    assert cp.is_fresh


def test_cambiar_el_tipo_de_una_recien_anadida(win):
    """Sin tocarla, cambiar el tipo da los valores por defecto del nuevo; ya
    tocada, el cambio de tipo no borra lo que se escribió."""
    cp = win.components_panels[1]
    cp.type_combo.setCurrentText("Sextete")
    win.n_components_spin.setValue(2)
    assert cp.params["bhf"].value() == pytest.approx(NEW_COMPONENT_VALUES["Sextete"]["bhf"])
    cp.type_combo.setCurrentText("Doblete")
    assert cp.params["quad"].value() == pytest.approx(0.70) and not cp.params["quad"].is_fixed()
    cp.params["delta"].spin.setValue(0.9)                    # el usuario la toca
    assert not cp.is_fresh
    cp.type_combo.setCurrentText("Singlete")
    assert cp.params["delta"].value() == pytest.approx(0.9)


def test_valores_puestos_por_codigo_no_se_pierden(win):
    """El dibujo o la biblioteca escriben valores sin señales: la componente
    deja de ser «nueva» y un cambio de tipo posterior no los borra."""
    cp = win.components_panels[1]
    win.n_components_spin.setValue(2)
    cp.params["delta"].set_value(1.2, widen=True)            # sin señal
    assert not cp.is_fresh
    cp.type_combo.setCurrentText("Doblete" if cp.kind != "Doblete" else "Sextete")
    assert cp.params["delta"].value() == pytest.approx(1.2)


def test_la_sesion_no_pasa_por_los_valores_por_defecto(win):
    """Cargar una sesión con más componentes conserva sus valores."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data_sample"
    win._open_spectrum(root / "Fe3O4.adt")
    win.load_session_file(root / "Fe3O4_session.json")
    cp = win.components_panels[1]
    assert cp.enabled.isChecked()
    assert cp.params["bhf"].value() > 40                     # el de la sesión
    assert not cp.is_fresh


def test_bajar_y_subir_el_numero_devuelve_el_sitio(win):
    """Probar un modelo con un sitio menos no borra el sitio: al bajar el
    número la componente queda aparcada y, al volver a subirlo, recupera sus
    valores, tipo y fijos (caso del vídeo «¿es fiable?»)."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data_sample"
    win._open_spectrum(root / "Fe3O4.adt")
    win.load_session_file(root / "Fe3O4_session.json")
    cp = win.components_panels[1]
    antes = (cp.kind, cp._snapshot())
    assert antes[1][0]["bhf"] > 40
    win.n_components_spin.setValue(1)
    assert not cp.enabled.isChecked() and cp.is_parked
    win.n_components_spin.setValue(2)
    assert cp.enabled.isChecked()
    assert (cp.kind, cp._snapshot()) == antes
    assert not cp.is_parked


def test_aparcada_y_luego_otra_sesion_empieza_de_cero(win):
    """Si tras aparcarla se carga otro modelo, lo que queda en el panel ya no
    es suyo: al subir el número vuelve a los valores por defecto."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "data_sample"
    win._open_spectrum(root / "Fe3O4.adt")
    win.load_session_file(root / "Fe3O4_session.json")
    win.n_components_spin.setValue(1)
    otro = win._session_payload()                            # un modelo de un sitio
    cp = win.components_panels[1]
    assert cp.is_parked
    win._apply_session_payload(otro)                         # otro modelo cargado
    assert not cp.is_parked
    win.n_components_spin.setValue(2)
    assert cp.params["bhf"].value() == pytest.approx(NEW_COMPONENT_VALUES["Sextete"]["bhf"])
    assert cp.is_fresh


def test_aparcada_y_cambiada_por_codigo_empieza_de_cero(win):
    """Si algo escribe en el panel oculto mientras está aparcada, ya no es la
    que el usuario dejó: vuelve con los valores por defecto."""
    cp = win.components_panels[1]
    win.n_components_spin.setValue(2)
    cp.params["delta"].spin.setValue(0.9)
    win.n_components_spin.setValue(1)
    assert cp.is_parked
    cp.params["delta"].set_value(1.7, widen=True)            # resto de otro modelo
    assert not cp.is_parked
    win.n_components_spin.setValue(2)
    assert cp.params["delta"].value() == pytest.approx(NEW_COMPONENT_VALUES[cp.kind]["delta"]
                                                       if cp.kind in NEW_COMPONENT_VALUES else 0.30)
