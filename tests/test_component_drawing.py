"""Del gesto con el ratón a los parámetros de la componente."""

import numpy as np
import pytest

from core.component_drawing import (MAX_DRAWN_QUAD, doublet_from_drag, line_positions,
                                    sextet_from_drag, sextet_with_quad, singlet_from_click,
                                    solve_depth)
from core.physics import sextet_line_positions


def test_singlete_y_doblete():
    assert singlet_from_click(0.31) == {"delta": 0.31}
    d = doublet_from_drag(1.2, -0.4)
    assert d["delta"] == pytest.approx(0.4) and d["quad"] == pytest.approx(1.6)
    assert line_positions("Doblete", d) == pytest.approx([-0.4, 1.2])


def test_sextete_reproduce_sus_lineas_exteriores():
    ref = sextet_line_positions(0.12, 0.0, 51.5)
    s = sextet_from_drag(ref[0], ref[5])
    assert s["delta"] == pytest.approx(0.12)
    assert s["bhf"] == pytest.approx(51.5)
    assert s["quad"] == 0.0


def test_cuadrupolo_mueve_las_interiores_y_conserva_las_exteriores():
    real = {"delta": 0.37, "quad": -0.20, "bhf": 51.0}
    lines = sextet_line_positions(real["delta"], real["quad"], real["bhf"])
    outer = sextet_from_drag(lines[0], lines[5])
    assert outer["bhf"] == pytest.approx(51.0)
    for k in (1, 2, 3, 4):            # cualquier línea interior sirve
        s = sextet_with_quad(outer, lines[k])
        assert s["quad"] == pytest.approx(real["quad"])
        assert s["delta"] == pytest.approx(real["delta"])
        got = line_positions("Sextete", s)
        assert got[[0, 5]] == pytest.approx(lines[[0, 5]])


def test_cuadrupolo_limitado():
    outer = sextet_from_drag(-8.0, 8.0)
    s = sextet_with_quad(outer, 100.0)
    assert abs(s["quad"]) <= MAX_DRAWN_QUAD


def test_solve_depth_lineal_y_no_lineal():
    assert solve_depth(lambda d: 0.4 * d, 0.02) == pytest.approx(0.05)
    # Saturación tipo transmisión: dip = 1 − exp(−k·d)
    d = solve_depth(lambda d: 1 - np.exp(-3 * d), 0.3)
    assert 1 - np.exp(-3 * d) == pytest.approx(0.3, rel=1e-3)
    assert solve_depth(lambda d: d, -0.1) == pytest.approx(1e-5)


def test_tiradores_doblete_y_singlete():
    from core.component_drawing import CENTER, drag_handle, handle_params, handle_positions
    d = {"delta": 0.4, "quad": 1.0, "gamma1": 0.3}
    assert [h for h, _ in handle_positions("Doblete", d)] == [0, 1, CENTER]
    moved = drag_handle("Doblete", d, 1, 1.4)          # la línea 0 (en -0.1) quieta
    assert moved["quad"] == pytest.approx(1.5) and moved["delta"] == pytest.approx(0.65)
    assert moved["gamma1"] == 0.3
    assert drag_handle("Doblete", d, CENTER, -0.2)["delta"] == pytest.approx(-0.2)
    assert handle_params("Doblete", 0) == ("delta", "quad")
    assert handle_positions("Singlete", {"delta": 0.2}) == [(CENTER, 0.2)]


def test_tiradores_sextete_conservan_lo_que_no_se_toca():
    from core.component_drawing import drag_handle, handle_params
    s = {"delta": 0.1, "quad": -0.2, "bhf": 50.0}
    lines = line_positions("Sextete", s)
    # Línea 6 hacia fuera: cambia BHF, la 1 no se mueve y ΔEQ se conserva.
    m = drag_handle("Sextete", s, 5, lines[5] + 0.5)
    new = line_positions("Sextete", m)
    assert new[0] == pytest.approx(lines[0]) and new[5] == pytest.approx(lines[5] + 0.5)
    assert m["quad"] == pytest.approx(-0.2) and m["bhf"] > 50.0
    assert handle_params("Sextete", 5) == ("delta", "bhf")
    # Línea interior: cambia ΔEQ; las exteriores y BHF quietos.
    m = drag_handle("Sextete", s, 2, lines[2] + 0.1)
    new = line_positions("Sextete", m)
    assert new[[0, 5]] == pytest.approx(lines[[0, 5]])
    assert new[2] == pytest.approx(lines[2] + 0.1)
    assert m["bhf"] == pytest.approx(50.0)
    assert handle_params("Sextete", 2) == ("delta", "quad")
