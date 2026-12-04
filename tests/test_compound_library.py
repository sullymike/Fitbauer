"""Biblioteca de compuestos propia (core/compound_library.py) y su uso en la
identificación de fases."""
from __future__ import annotations

import pytest

from core.compound_library import (
    CompoundEntry, CompoundLibrary, export_compounds, is_compounds_file, read_compounds_file,
)
from core.phase_id import suggest_phases


def _entry(delta=0.45, quad=1.01, T=80.0, **kw) -> CompoundEntry:
    return CompoundEntry(kind="Doblete", params={"delta": delta, "quad": quad, "gamma1": 0.3},
                         temperature_k=T, medium="frozen_solution", solvent="THF", **kw)


def test_varias_entradas_por_compuesto_y_color(tmp_path):
    lib = CompoundLibrary(tmp_path)
    assert lib.list() == []
    lib.add_entry("FeCl2(dppe)", _entry(), color="#aa0000")
    lib.add_entry("fecl2(DPPE)", _entry(T=5.0))          # mismo compuesto, otra T
    lib.add_entry("Fe(acac)3", CompoundEntry(kind="Singlete", params={"delta": 0.52}))
    comps = lib.list()
    assert [c.name for c in comps] == ["Fe(acac)3", "FeCl2(dppe)"]
    fe = lib.find("FeCl2(dppe)")
    assert fe.color == "#aa0000" and [e.temperature_k for e in fe.entries] == [80.0, 5.0]
    assert fe.entries[0].conditions_text() == "80 K · frozen_solution (THF)"
    assert lib.remove_entry(fe.id, fe.entries[1].id)
    assert len(lib.find("FeCl2(dppe)").entries) == 1
    assert (tmp_path / "compounds.json.bak").is_file()      # copia del estado anterior
    with pytest.raises(ValueError):
        lib.add_entry("  ", _entry())


def test_exportar_e_importar_sin_duplicar(tmp_path):
    a = CompoundLibrary(tmp_path / "a")
    a.add_entry("FeCl2(dppe)", _entry(), color="#aa0000")
    a.add_entry("FeCl2(dppe)", _entry(T=5.0))
    path = export_compounds(a.list(), tmp_path / "lib.json")
    assert is_compounds_file(path) and not is_compounds_file(tmp_path / "a" / "nada.json")
    b = CompoundLibrary(tmp_path / "b")
    b.add_entry("FeCl2(dppe)", _entry(T=5.0))               # ya tenía la de 5 K (otro id)
    rep = b.merge(read_compounds_file(path))
    assert rep.entries_added == {"FeCl2(dppe)": 1} and rep.entries_skipped == {"FeCl2(dppe)": 1}
    fe = b.find("FeCl2(dppe)")
    assert len(fe.entries) == 2 and fe.color == "#aa0000"   # sin color propio, toma el importado
    rep = b.merge(read_compounds_file(path))                # reimportar: nada nuevo
    assert rep.entries_added == {"FeCl2(dppe)": 0} and len(b.find("FeCl2(dppe)").entries) == 2


def test_la_identificacion_de_fases_busca_en_la_biblioteca(tmp_path):
    """Una entrada propia aparece entre las fases compatibles, con sus
    condiciones; si se guardó respecto a la fuente, se compara con el δ del
    panel tal cual (se le resta el mismo δ(α-Fe) que al panel)."""
    lib = CompoundLibrary(tmp_path)
    lib.add_entry("Complejo A", _entry(0.45, 1.01))
    lib.add_entry("Complejo B", _entry(0.56, 1.01, delta_reference="source"))
    off = 0.11                                    # δ(α-Fe) de la calibración activa
    db = lib.reference_entries(off)
    m = suggest_phases(0.45, quad=1.01, kind="Doblete", db=db, top_n=2)
    assert m[0].sample == "Complejo A" and m[0].source == "user" and m[0].score_pct > 99
    assert "80 K" in m[0].conditions
    # Panel δ (fuente) = 0.56 → respecto al α-Fe 0.45: casa también con B.
    m = suggest_phases(0.56 - off, quad=1.01, kind="Doblete", db=db, top_n=2)
    assert {x.sample for x in m} == {"Complejo A", "Complejo B"}
    assert all(x.score_pct > 99 for x in m)
