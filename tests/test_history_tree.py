"""Historial de ajustes en árbol: migración, recorte y diferencias."""
from gui import history_tree as ht


def _e(i, parent=None, f="a.adt", note="", **ms):
    return {"id": f"e{i}", "parent": parent, "note": note, "file_path": f,
            "file_name": f, "mode": "discrete", "red_chi2": 2.0 - 0.1 * i,
            "payload": {"model_state": ms}}


def _tr(key, default=None, **kw):
    return key + ("" if not kw else ":" + ",".join(f"{k}={v}" for k, v in sorted(kw.items())))


def test_migrar_encadena_las_entradas_antiguas_por_fichero():
    old = [{"file_name": "a", "payload": {"file_path": "/x/a"}},
           {"file_name": "b", "payload": {"file_path": "/x/b"}},
           {"file_name": "a", "payload": {"file_path": "/x/a"}}]
    m = ht.migrate(old)
    assert m[0]["parent"] is None and m[1]["parent"] is None
    assert m[2]["parent"] == m[0]["id"]
    assert all(e["note"] == "" for e in m)
    assert ht.migrate(m) == m                       # idempotente


def test_recorte_quita_ramas_abandonadas_y_respeta_notas():
    # e1 → e2 → e3 (rama principal); e1 → e4 (abandonada, hoja antigua)
    entries = [_e(1), _e(2, "e1"), _e(4, "e1"), _e(3, "e2")]
    out = ht.prune(entries, 3)
    assert [e["id"] for e in out] == ["e1", "e2", "e3"]
    # Sin hojas que quitar: la más antigua; sus hijos pasan a su padre.
    out = ht.prune(out, 2)
    assert [e["id"] for e in out] == ["e2", "e3"] and out[0]["parent"] is None
    # La nota y el nodo actual protegen.
    entries = [_e(1, note="buena"), _e(2, "e1"), _e(3, "e2")]
    out = ht.prune(entries, 1, protect={"e2"})
    assert {e["id"] for e in out} == {"e1", "e2", "e3"}
    # Ficheros: se quedan los de uso más reciente.
    many = [_e(i, f=f"f{i}") for i in range(25)]
    assert len(ht.prune(many, 5)) == ht.MAX_FILES


def test_arbol_y_huerfanos():
    entries = [_e(1), _e(2, "e1"), _e(3, "e1"), _e(5, "e9")]
    roots, kids = ht.children_map(entries)
    assert [r["id"] for r in roots] == ["e1", "e5"]
    assert [k["id"] for k in kids["e1"]] == ["e2", "e3"]


def test_diferencias_respecto_al_padre():
    base = dict(sextet_enabled={"1": True, "2": False},
                component_kind={"1": "Sextete", "2": "Doblete"},
                quad_treatment={"1": "1st_order", "2": "1st_order"},
                intensity_mode={"1": "free", "2": "free"},
                fixed={"s1_gamma1": False, "s1_texture": True, "vmax": True},
                constraints=[], line_profile="Lorentz")
    hijo = dict(base, sextet_enabled={"1": True, "2": True},
                fixed={"s1_gamma1": True, "s1_texture": False, "vmax": False},
                constraints=[{"target": "s2_delta"}], line_profile="Voigt",
                bounds_user={"s1_bhf": [45, None]})
    lines = ht.describe_changes(_e(1, **base), _e(2, "e1", **hijo), label=str, tr=_tr)
    assert "history.diff_added:idx=2,kind=kind.Doblete" in lines
    assert "history.diff_fixed:params=s1_gamma1" in lines
    assert "history.diff_freed:params=vmax" in lines        # textura no se usa: no sale
    assert "history.diff_constraints:a=0,b=1" in lines
    assert "history.diff_bounds:params=s1_bhf" in lines
    assert "history.diff_option:a=Lorentz,b=Voigt,name=line_profile" in lines
    assert lines[-1].startswith("history.diff_chi2")
    same = ht.describe_changes(_e(1, **base), _e(2, "e1", **base), label=str, tr=_tr)
    assert same[0] == "history.diff_none"


def _full(i, counts, enabled, parent=None, f="a.adt"):
    vars_ = {"baseline": 1.0}
    fixed = {"baseline": False}
    for k in range(1, 4):
        for n in ("delta", "bhf", "neel_temp_k"):
            vars_[f"s{k}_{n}"] = 0.1 * k + i
            fixed[f"s{k}_{n}"] = False
    ms = {"vars": vars_, "fixed": fixed,
          "sextet_enabled": {str(k): k in enabled for k in range(1, 4)},
          "component_kind": {str(k): "Sextete" for k in range(1, 4)},
          "intensity_mode": {str(k): "free" for k in range(1, 4)},
          "quad_treatment": {str(k): "1st_order" for k in range(1, 4)},
          "line_profile": "Lorentziana"}
    return {"id": f"e{i}", "parent": parent, "note": "", "file_path": f, "file_name": f,
            "mode": "discrete", "red_chi2": 1.0,
            "payload": {"file_path": f, "counts": counts, "model_state": ms}}


def test_en_disco_cuentas_una_vez_y_solo_lo_que_se_usa():
    """El historial guardaba en cada ajuste las cuentas y las diez
    componentes; en disco van las cuentas una vez por espectro y, de cada
    componente, solo si está activa y lo que su tipo usa. Al leer, todo
    vuelve (lo no guardado, con los valores por defecto)."""
    import json
    c1, c2 = [100.0, 99.0, 98.0], [7.0, 8.0]
    full = [_full(1, c1, {1}), _full(2, c1, {1, 2}, "e1"), _full(3, c2, {1}, f="b.adt")]
    packed, spectra = ht.pack(full)
    assert len(spectra) == 2
    assert all("counts" not in e["payload"] for e in packed)
    ms = packed[0]["payload"]["model_state"]
    assert "s1_delta" in ms["vars"] and "s2_delta" not in ms["vars"]
    assert "s1_neel_temp_k" not in ms["vars"]           # un sextete no lo usa
    assert set(ms["component_kind"]) == {"1"} and len(ms["sextet_enabled"]) == 3
    assert full[0]["payload"]["counts"] == c1           # no toca lo de memoria
    back = ht.unpack(json.loads(json.dumps(packed)), json.loads(json.dumps(spectra)))
    for a, b in zip(full, back):
        assert b["payload"]["counts"] == a["payload"]["counts"]
        assert "spectrum_id" not in b["payload"]
        en = [k for k, v in a["payload"]["model_state"]["sextet_enabled"].items() if v]
        for k in en:
            for n in ("delta", "bhf"):
                key = f"s{k}_{n}"
                assert b["payload"]["model_state"]["vars"][key] \
                    == a["payload"]["model_state"]["vars"][key]
    # Lo inactivo vuelve con el valor por defecto, para poder restaurar.
    assert "s2_delta" in back[0]["payload"]["model_state"]["vars"]
    # Un historial antiguo (completo) se lee tal cual.
    assert ht.unpack(full, None)[0]["payload"] == full[0]["payload"]


def test_limite_de_ficheros_configurable():
    many = [_e(i, f=f"f{i}") for i in range(12)]
    out = ht.prune(many, 5, max_files=4)
    assert [e["file_path"] for e in out] == [f"f{i}" for i in range(8, 12)]
