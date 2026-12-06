"""Borrar una componente del model_state y renumerar las siguientes."""

from core.component_edit import describe_constraint, remove_component, rename_param


def _state():
    return {
        "n_components": 3,
        "vars": {"vmax": 12.0, "s1_delta": 0.1, "s2_delta": 0.2, "s3_delta": 0.3,
                 "s3_bhf": 33.0},
        "fixed": {"vmax": True, "s1_delta": False, "s2_delta": True, "s3_delta": False},
        "bounds_user": {"s2_gamma1": [0.1, 0.5], "s3_gamma1": [0.2, 0.4]},
        "sextet_enabled": {"1": True, "2": True, "3": True},
        "component_kind": {"1": "Sextete", "2": "Doblete", "3": "Singlete"},
        "intensity_mode": {"1": "free", "2": "free", "3": "texture"},
        "quad_treatment": {"1": "1st_order", "2": "kundig_powder", "3": "1st_order"},
        "component_color": {"3": "#123456"},
        "constraints": [
            {"target": "s3_gamma1", "source": "s1_gamma1", "factor": 1.0, "offset": 0.0},
            {"target": "s2_depth", "source": "s1_depth", "factor": 2.0},
            {"target": "s1_bhf", "source": "s3_bhf", "factor": 1.0, "offset": -0.5},
        ],
    }


def test_rename_param():
    assert rename_param("s3_delta", 2) == "s2_delta"
    assert rename_param("s1_delta", 2) == "s1_delta"
    assert rename_param("s2_delta", 2) is None
    assert rename_param("vmax", 2) == "vmax"
    assert rename_param("s10_bhf", 2) == "s9_bhf"


def test_borrar_la_del_medio_sube_la_siguiente():
    r = remove_component(_state(), 2)
    s = r.state
    assert s["n_components"] == 2
    assert s["vars"] == {"vmax": 12.0, "s1_delta": 0.1, "s2_delta": 0.3, "s2_bhf": 33.0}
    assert s["fixed"] == {"vmax": True, "s1_delta": False, "s2_delta": False}
    assert s["bounds_user"] == {"s2_gamma1": [0.2, 0.4]}
    assert s["component_kind"] == {"1": "Sextete", "2": "Singlete"}
    assert s["intensity_mode"] == {"1": "free", "2": "texture"}
    assert s["quad_treatment"] == {"1": "1st_order", "2": "1st_order"}
    assert s["component_color"] == {"2": "#123456"}
    assert r.renumbered == {3: 2}


def test_ligaduras_se_renumeran_y_las_de_la_borrada_se_quitan():
    r = remove_component(_state(), 2)
    assert r.state["constraints"] == [
        {"target": "s2_gamma1", "source": "s1_gamma1", "factor": 1.0, "offset": 0.0},
        {"target": "s1_bhf", "source": "s2_bhf", "factor": 1.0, "offset": -0.5},
    ]
    assert r.dropped_constraints == [
        {"target": "s2_depth", "source": "s1_depth", "factor": 2.0}]


def test_borrar_la_ultima_y_la_primera():
    r = remove_component(_state(), 3)
    assert r.state["n_components"] == 2 and r.renumbered == {}
    assert "s3_delta" not in r.state["vars"]
    assert len(r.dropped_constraints) == 2      # s3_gamma1 y s3_bhf
    r = remove_component(_state(), 1)
    assert r.state["vars"]["s1_delta"] == 0.2 and r.state["vars"]["s2_delta"] == 0.3
    assert r.renumbered == {2: 1, 3: 2}


def test_no_toca_el_original_y_admite_listas_antiguas():
    st = _state()
    st["sextet_enabled"] = [True, False, True]
    remove_component(st, 1)
    assert st["vars"]["s1_delta"] == 0.1
    r = remove_component(st, 1)
    assert r.state["sextet_enabled"] == {"1": False, "2": True}


def test_describe_constraint():
    assert describe_constraint({"target": "s2_depth", "source": "s1_depth",
                                "factor": 2.0}) == "s2_depth = 2·s1_depth"
    assert describe_constraint({"target": "a", "source": "b", "offset": -0.5}) == "a = 1·b − 0.5"


def test_renumeradas_solo_las_componentes_en_uso():
    # La ventana manda valores de todas las casillas (hasta diez): al borrar la
    # última en uso no hay nada que renumerar, aunque haya casillas por encima.
    st = _state()
    for j in (4, 5, 6):
        st["vars"][f"s{j}_delta"] = 0.0
    assert remove_component(st, 3).renumbered == {}
    assert remove_component(st, 2).renumbered == {3: 2}
