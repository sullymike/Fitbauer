"""Colores de las componentes: paleta de diez por estilo y color elegido a mano.

Antes cada estilo tenía tres colores en ciclo: la componente 4 salía del mismo
verde que la 1 (aviso de un usuario).
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.plot_styles import STYLES, component_style  # noqa: E402
from core.session import ModelState  # noqa: E402


@pytest.mark.parametrize("name", sorted(STYLES))
def test_diez_componentes_distintas_en_cada_estilo(name):
    s = STYLES[name]
    estilos = [component_style(s, i) for i in range(1, 11)]
    assert len(set(map(str, estilos))) == 10


def test_color_elegido_manda_y_conserva_el_tipo_de_linea():
    s = STYLES["publication"]
    auto = component_style(s, 4)
    assert component_style(s, 4, {4: "#123456"}) == ("#123456", auto[1])
    assert component_style(s, 5, {4: "#123456"}) == component_style(s, 5)


def test_model_state_guarda_solo_colores_validos():
    ms = ModelState.defaults(n_components=3)
    assert "component_color" not in ms.to_model_state_dict()
    ms.apply_template({"component_color": {"2": "#AABBCC", "3": "rojo"}})
    assert ms.component_color == {2: "#aabbcc"}
    assert ms.to_model_state_dict()["component_color"] == {"2": "#aabbcc"}


@pytest.fixture
def win(qapp):
    mq = pytest.importorskip("mossbauer_qt")
    w = mq.MossbauerQtWindow()
    yield w
    w.mark_saved()
    w.close()
    w.deleteLater()


def _line_color(win, idx):
    from matplotlib.colors import to_hex
    lines = [ln for ln in win.canvas.ax.get_lines()
             if str(ln.get_label()).endswith(f" {idx}")]
    assert lines, [ln.get_label() for ln in win.canvas.ax.get_lines()]
    return to_hex(lines[0].get_color())


def test_color_por_componente_en_el_grafico_y_la_sesion(win, tmp_path):
    """La muestra enseña el color de la paleta; elegir otro cambia la curva y
    se guarda en la sesión; «Automático» vuelve a la paleta."""
    data = ROOT / "data_sample"
    win._open_spectrum(data / "Fe3O4.adt")
    win.load_session_file(data / "Fe3O4_session.json")
    win._simulate_enabled = True
    win._refresh_plot()
    cp = win.components_panels[1]
    auto = component_style(STYLES[win.plot_style_name], 2)[0]
    assert _line_color(win, 2) == auto
    assert auto in cp.color_btn.styleSheet()
    cp.set_color("#123456")
    assert _line_color(win, 2) == "#123456"
    assert win.component_colors() == {2: "#123456"}
    payload = win._session_payload()
    assert payload["model_state"]["component_color"] == {"2": "#123456"}
    path = tmp_path / "s.json"
    path.write_text(json.dumps(payload))
    cp.set_color(None)
    assert _line_color(win, 2) == auto and win.component_colors() == {}
    assert win.load_session_file(path)
    assert cp.color == "#123456"
