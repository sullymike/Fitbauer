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


# ── Segunda parte: varios sitios, condiciones y fusión ───────────────────
from core.compound_library import CompoundSite, read_library_origin  # noqa: E402
from core.phase_id import second_order_doppler, temperature_shift  # noqa: E402


def _magnetite_entry(**kw):
    return CompoundEntry.from_sites([
        CompoundSite("Sextete", {"delta": 0.28, "quad": 0.0, "bhf": 49.0}, label="A",
                     area_pct=34.0),
        CompoundSite("Sextete", {"delta": 0.67, "quad": 0.0, "bhf": 46.0}, label="B",
                     area_pct=66.0)], temperature_k=295.0, medium="solid", **kw)


def test_entrada_con_varios_sitios_se_guarda_y_se_identifica(tmp_path):
    lib = CompoundLibrary(tmp_path)
    lib.add_entry("Magnetita propia", _magnetite_entry())
    e = lib.find("Magnetita propia").entries[0]
    assert e.n_sites == 2 and [x.label for x in e.sites()] == ["A", "B"]
    assert [x.area_pct for x in e.sites()] == [34.0, 66.0]
    assert e.kind == "Sextete" and e.params["bhf"] == 49.0   # sitio 1 compatible
    refs = lib.reference_entries()
    assert [(r["site"], r["site_total"], r["site_label"]) for r in refs] == [
        (1, 2, "A"), (2, 2, "B")]
    m = suggest_phases(0.67, quad=0.0, bhf=46.0, kind="Sextete", db=refs, top_n=1)[0]
    assert m.site == 2 and m.site_label == "B"


def test_entradas_antiguas_siguen_leyendose():
    old = {"id": "x", "kind": "Doblete", "params": {"delta": 0.4, "quad": 1.0}}
    e = CompoundEntry.from_dict(old)
    assert e.n_sites == 1 and e.extra_sites == [] and e.origin == ""
    assert "extra_sites" not in e.to_dict() and "origin" not in e.to_dict()


def test_doppler_de_segundo_orden():
    # Alta T: −(3/2)·k/(Mc) ≈ −7.3e-4 mm/s/K; de 80 a 295 K, δ baja ~0.11.
    slope = (second_order_doppler(800) - second_order_doppler(700)) / 100
    assert slope == pytest.approx(-7.3e-4, rel=0.03)
    assert temperature_shift(80, 295) == pytest.approx(-0.111, abs=0.005)
    assert temperature_shift(None, 295) == 0.0


def test_identificacion_corrige_temperatura_y_penaliza_medio():
    db = ({"sample": "X", "T_K": 80.0, "IS_mm_s": 0.50, "QS_mm_s": 1.0, "Bhf_T": None,
           "source": "user", "medium": "frozen_solution"},)
    # Medido a 295 K: el δ esperado es 0.50 − 0.111.
    near = suggest_phases(0.389, quad=1.0, kind="Doblete", temperature=295.0, db=db)[0]
    far = suggest_phases(0.389, quad=1.0, kind="Doblete", db=db)[0]
    assert near.delta_shift == pytest.approx(-0.111, abs=0.005)
    assert near.distance < far.distance - 0.5
    same = suggest_phases(0.5, quad=1.0, kind="Doblete", medium="frozen_solution", db=db)[0]
    other = suggest_phases(0.5, quad=1.0, kind="Doblete", medium="solid", db=db)[0]
    assert not same.medium_mismatch and other.medium_mismatch
    assert other.distance > same.distance


def test_fusion_con_choques_y_procedencia(tmp_path):
    mine = CompoundLibrary(tmp_path / "mine")
    mine.add_entry("FeL", _entry(delta=0.45), color="#aa0000")
    mine.add_entry("FeL", _entry(delta=0.40, T=5.0))
    theirs = [c for c in CompoundLibrary(tmp_path / "x").list()]
    other = CompoundLibrary(tmp_path / "theirs")
    other.add_entry("fel", _entry(delta=0.47), color="#00aa00")     # choca (80 K)
    other.add_entry("fel", _entry(delta=0.40, T=5.0))              # repetida
    other.add_entry("fel", _entry(delta=0.44, T=150.0))            # nueva
    other.add_entry("Otro", _entry())
    dest = export_compounds(other.list(), tmp_path / "grupo.json", origin="Grupo B")
    assert read_library_origin(dest) == "Grupo B" and theirs == []

    plan = mine.plan_merge(read_compounds_file(dest), origin="Grupo B")
    assert plan.new_compounds == ["Otro"]
    assert plan.new_entries["FeL"] == 1 and plan.duplicates["FeL"] == 1
    assert len(plan.conflicts) == 1 and plan.color_kept == ["FeL"]
    c = plan.conflicts[0]
    assert c.differences == [(1, "delta", 0.45, 0.47)]

    rep = mine.apply_merge(plan, {c.id: "theirs"})
    fel = mine.find("FeL")
    deltas = sorted(e.params["delta"] for e in fel.entries)
    assert deltas == [0.40, 0.44, 0.47] and rep.replaced == 1
    assert fel.color == "#aa0000"                               # se queda el propio
    imported = [e for e in fel.entries if e.origin]
    assert len(imported) == 2 and all(e.origin.startswith("Grupo B · ") for e in imported)

    # «mine»: no cambia nada de lo propio; «both» (por defecto): guarda las dos.
    mine2 = CompoundLibrary(tmp_path / "mine2")
    mine2.add_entry("FeL", _entry(delta=0.45))
    p2 = mine2.plan_merge(read_compounds_file(dest))
    mine2.apply_merge(p2, {p2.conflicts[0].id: "mine"})
    assert [e.params["delta"] for e in mine2.find("FeL").entries if e.temperature_k == 80] == [0.45]
    mine3 = CompoundLibrary(tmp_path / "mine3")
    mine3.add_entry("FeL", _entry(delta=0.45))
    mine3.merge(read_compounds_file(dest))
    assert sorted(e.params["delta"] for e in mine3.find("FeL").entries
                  if e.temperature_k == 80) == [0.45, 0.47]


def test_biblioteca_como_tabla_csv_y_markdown(tmp_path):
    """Exportar como tabla: una fila por sitio, errores al lado, legible."""
    import csv
    from core.compound_library import (CompoundSite, compounds_table_rows,
                                       export_compounds_csv, export_compounds_markdown)
    lib = CompoundLibrary(tmp_path)
    lib.add_entry("Ferrocianuro | Fe(II)", _entry(errors={"delta": 0.01}, reference="Doe 2020"))
    lib.add_entry("Magnetita", CompoundEntry.from_sites([
        CompoundSite("Sextete", {"delta": 0.28, "bhf": 49.0}, label="A", area_pct=34.0),
        CompoundSite("Sextete", {"delta": 0.67, "bhf": 46.0}, label="B", area_pct=66.0)],
        temperature_k=295.0, medium="solid"))
    comps = lib.list()
    cols, rows = compounds_table_rows(comps)
    assert cols[:7] == ["compound", "color", "entry_id", "isotope", "site", "site_label", "kind"]
    assert cols[7:11] == ["delta", "delta_err", "quad", "quad_err"]
    assert len(rows) == 3                                     # 1 + 2 sitios
    mag = [r for r in rows if r["compound"] == "Magnetita"]
    assert [r["site_label"] for r in mag] == ["A", "B"] and mag[1]["area_pct"] == 66.0

    csv_path = export_compounds_csv(comps, tmp_path / "t.csv")
    leidas = list(csv.DictReader(csv_path.open(encoding="utf-8-sig")))
    fer = next(r for r in leidas if r["compound"].startswith("Ferro"))
    assert float(fer["delta"]) == 0.45 and float(fer["delta_err"]) == 0.01
    assert fer["quad_err"] == "" and fer["reference"] == "Doe 2020"

    md = export_compounds_markdown(comps, tmp_path / "t.md").read_text(encoding="utf-8")
    assert "## Ferrocianuro \\| Fe(II)" in md                 # la barra no rompe la tabla
    assert "0.450 ± 0.010" in md and "49.00" in md and "34.0" in md
    tabla = [ln for ln in md.splitlines() if ln.startswith("| ") and "0.67" in ln][0]
    assert tabla.count(" | ") == 9                            # 10 columnas
