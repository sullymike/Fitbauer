"""Paquete de configuración (core/config_bundle.py): qué sale, qué no y cómo vuelve."""
from __future__ import annotations

import json
import zipfile

import pytest

from core import config_bundle as cb
from core.compound_library import CompoundEntry, CompoundLibrary
from core.instruments import InstrumentLibrary, InstrumentProfile


@pytest.fixture
def origen(tmp_path):
    cfg = tmp_path / "origen"
    cfg.mkdir()
    (cfg / "settings.json").write_text(json.dumps({
        "ui_language": "en", "color_theme": "green", "custom_shortcuts": {"fit.run": "F5"},
        "recent_files": ["/datos/privado.adt"], "last_dir": "/home/alguien",
        "geometry": "1920x1080+0+0", "vars": {"vmax": 12.0}, "ai_ollama_url": "http://pc:11434",
        "info_text": "Fichero: privado.adt",
    }), encoding="utf-8")
    (cfg / "update_settings.json").write_text('{"channel": "all"}', encoding="utf-8")
    (cfg / "credentials.json").write_text('{"user": "x", "password": "y"}', encoding="utf-8")
    (cfg / "param_limits.json").write_text(json.dumps(
        {"component": {"bhf": {"default": 33.0, "lo": 0.0, "hi": 55.0, "step": 0.01,
                               "decimals": 3}}}), encoding="utf-8")
    InstrumentLibrary(cfg / "instruments").save(InstrumentProfile(name="Lab A"))
    CompoundLibrary(cfg / "compounds").add_entry(
        "Hematita", CompoundEntry(kind="Sextete", params={"delta": 0.37, "bhf": 51.7}))
    return cfg


def test_solo_salen_preferencias_de_la_lista_blanca(origen, tmp_path):
    dest = cb.export_config(tmp_path / "conf.zip", cb.PARTS, origen)
    with zipfile.ZipFile(dest) as zf:
        nombres = set(zf.namelist())
        prefs = json.loads(zf.read("preferences.json"))
        todo = b"".join(zf.read(n) for n in nombres)
    assert nombres == {cb.MANIFEST, "preferences.json", "param_limits.json",
                       "instruments.zip", "compounds.json"}
    assert prefs == {"ui_language": "en", "color_theme": "green",
                     "custom_shortcuts": {"fit.run": "F5"}, "update_channel": "all"}
    for secreto in (b"password", b"privado.adt", b"/home/alguien", b"pc:11434", b"1920x1080"):
        assert secreto not in todo


def test_partes_elegidas_y_vacias(origen, tmp_path):
    dest = cb.export_config(tmp_path / "solo.zip", ["param_limits"], origen)
    b = cb.read_config_bundle(dest)
    assert b.parts == ["param_limits"] and b.manifest["parts"] == ["param_limits"]
    vacio = tmp_path / "vacio"
    vacio.mkdir()
    assert cb.available_parts(vacio) == dict.fromkeys(cb.PARTS, 0)
    assert cb.read_config_bundle(cb.export_config(tmp_path / "v.zip", cb.PARTS, vacio)).parts == []


def test_ida_y_vuelta(origen, tmp_path):
    dest = cb.export_config(tmp_path / "conf.zip", cb.PARTS, origen)
    assert cb.is_config_bundle(dest)
    destino = tmp_path / "destino"
    destino.mkdir()
    (destino / "settings.json").write_text(json.dumps(
        {"color_theme": "blue", "recent_files": ["/mio.adt"], "vars": {"vmax": 11.9}}),
        encoding="utf-8")
    b = cb.read_config_bundle(dest)
    assert b.parts == list(cb.PARTS)
    difs = dict((k, (m, t)) for k, m, t in cb.preference_differences(b.preferences, destino))
    assert difs["color_theme"] == ("blue", "green")
    assert cb.limits_differences(b.param_limits, destino) == 1
    cb.apply_preferences(b.preferences, destino)
    cb.apply_param_limits(b.param_limits, destino)
    s = json.loads((destino / "settings.json").read_text(encoding="utf-8"))
    assert s["color_theme"] == "green" and s["ui_language"] == "en"
    assert s["recent_files"] == ["/mio.adt"] and s["vars"] == {"vmax": 11.9}   # lo suyo, intacto
    assert json.loads((destino / "update_settings.json").read_text())["channel"] == "all"
    assert json.loads((destino / "param_limits.json").read_text()) == b.param_limits
    assert cb.preference_differences(b.preferences, destino) == []
    # Los equipos y compuestos viajan en sus formatos de siempre.
    from core.instruments import is_instrument_bundle
    inner = tmp_path / "eq.zip"
    inner.write_bytes(b.instruments_zip)
    assert is_instrument_bundle(inner)
    assert json.loads(b.compounds_json)["compounds"][0]["name"] == "Hematita"


def test_paquete_manipulado(tmp_path):
    malo = tmp_path / "malo.zip"
    with zipfile.ZipFile(malo, "w") as zf:
        zf.writestr(cb.MANIFEST, json.dumps({"format": cb.CONFIG_FORMAT, "version": 1}))
        zf.writestr("preferences.json", json.dumps(
            {"color_theme": "red", "vars": {"vmax": 1}, "recent_files": ["/x"]}))
        zf.writestr("../fuera.json", "{}")
    b = cb.read_config_bundle(malo)
    assert b.preferences == {"color_theme": "red"}          # solo la lista blanca
    otro = tmp_path / "otro.zip"
    with zipfile.ZipFile(otro, "w") as zf:
        zf.writestr(cb.MANIFEST, json.dumps({"format": "otra-cosa"}))
    assert not cb.is_config_bundle(otro)
    with pytest.raises(ValueError):
        cb.read_config_bundle(otro)
