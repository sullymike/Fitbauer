"""Núcleo del ajuste en serie con modelo propio por fichero (core.batch_fit)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.batch_fit import (CHAIN_PREVIOUS, CHAIN_TEMPLATE, chained_start,  # noqa: E402
                            fit_series_spectrum, series_columns, series_from_dict,
                            series_to_dict, series_value)
from core.session import HeadlessSession  # noqa: E402

DATA = ROOT / "data_sample"


@pytest.fixture(scope="module")
def fe3o4():
    s = HeadlessSession()
    s.load_ws5(DATA / "Fe3O4.adt")
    s.apply_template_model_state(
        json.loads((DATA / "Fe3O4_session.json").read_text())["model_state"])
    return s


def _fit(s, model):
    sp = s.spectrum
    return fit_series_spectrum(model, velocity=s._velocity(), y_data=sp.y_data,
                               sigma_data=sp.sigma, counts=sp.counts,
                               norm_factor=sp.norm_factor, center=sp.center)


def test_ajuste_de_un_fichero_trae_diagnostico_y_areas(fe3o4):
    res, fitted = _fit(fe3o4, fe3o4.model)
    assert res["verdict"] in ("ok", "warn", "fail")
    assert {d["check"] for d in res["diagnostics"]} >= {"chi2", "residual"}
    assert set(res["areas"]) == {1, 2}
    assert sum(res["areas"].values()) == pytest.approx(100.0)
    assert all(e > 0 for e in res["area_errors"].values())
    # El modelo ajustado lleva los valores del ajuste; el de partida no cambia.
    assert fitted.vars["s1_bhf"] == pytest.approx(res["values"]["s1_bhf"])
    assert fitted is not fe3o4.model


def test_arranque_encadenado_o_desde_la_plantilla(fe3o4):
    tpl = fe3o4.model
    _res, prev = _fit(fe3o4, tpl)
    prev.fixed["s2_bhf"] = True     # retocado: se arrastra a los siguientes
    prev.vars["center"] = 999.0     # el centro nunca se hereda
    a = chained_start(tpl, prev, mode=CHAIN_PREVIOUS)
    assert a.fixed["s2_bhf"] is True
    assert a.vars["s1_bhf"] == prev.vars["s1_bhf"]
    assert a.vars["center"] == tpl.vars["center"]
    b = chained_start(tpl, prev, mode=CHAIN_TEMPLATE)
    assert b.vars["s1_bhf"] == tpl.vars["s1_bhf"]
    assert chained_start(tpl, None).vars == tpl.vars
    assert a is not prev and b is not tpl


def test_columnas_y_valores_para_la_evolucion(fe3o4):
    res, _m = _fit(fe3o4, fe3o4.model)
    cols = series_columns([res])
    assert cols[:3] == ["red_chi2", "area_s1", "area_s2"]
    assert "s1_bhf" in cols and "s2_delta" in cols
    v, e = series_value(res, "area_s2")
    assert v == pytest.approx(res["areas"][2]) and e == pytest.approx(res["area_errors"][2])
    assert series_value(res, "s1_bhf") == (pytest.approx(res["values"]["s1_bhf"]),
                                           pytest.approx(res["errors"]["s1_bhf"]))
    assert series_value(res, "red_chi2")[1] is None
    assert series_columns([]) == []


def test_la_serie_se_guarda_y_se_reabre_igual(fe3o4, tmp_path):
    res, fitted = _fit(fe3o4, fe3o4.model)
    entries = [{"path": DATA / "Fe3O4.adt", "metadata": 300.0, "note": "bien",
                "status": "ok", "model": fitted, "result": res},
               {"path": DATA / "Fe3O4.adt", "metadata": "x", "status": "pending",
                "model": None, "result": None}]
    f = tmp_path / "serie.json"
    f.write_text(json.dumps(series_to_dict(fe3o4.model, entries, {"chain": "previous"})))
    tpl, back, opts = series_from_dict(json.loads(f.read_text()))
    assert opts == {"chain": "previous"}
    assert tpl.vars["s1_bhf"] == pytest.approx(fe3o4.model.vars["s1_bhf"])
    assert back[0]["note"] == "bien" and back[0]["metadata"] == 300.0
    assert back[0]["model"].vars["s2_bhf"] == pytest.approx(fitted.vars["s2_bhf"])
    assert back[0]["result"]["areas"][1] == pytest.approx(res["areas"][1])
    assert back[1]["model"] is None and back[1]["status"] == "pending"
    with pytest.raises(ValueError):
        series_from_dict({"format": "otra cosa"})
