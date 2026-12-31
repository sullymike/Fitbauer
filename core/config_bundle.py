"""Exportar e importar la configuración de Fitbauer en un ZIP con índice.

Sirve para llevarse la configuración a otro ordenador o compartir valores por
defecto en un grupo. Partes (:data:`PARTS`), que se eligen al exportar y al
importar:

- ``preferences``: las preferencias que duran entre sesiones, por **lista
  blanca** (:data:`PREFERENCE_KEYS`) más el canal de actualizaciones si se
  eligió. Nunca salen el estado de la sesión (valores, fijos, componentes), los
  ficheros recientes, la última carpeta, la geometría de la ventana, la
  dirección del servidor de Ollama ni las credenciales.
- ``param_limits``: el fichero de límites de parámetros.
- ``instruments``: los equipos con sus calibraciones, como el ZIP de
  :func:`core.instruments.export_instruments` metido dentro.
- ``compounds``: la biblioteca de compuestos, como el JSON de
  :func:`core.compound_library.export_compounds`.

Leer un paquete (:func:`read_config_bundle`) no toca nada. Al importar, los
equipos y los compuestos pasan por sus importaciones de siempre (que solo
añaden y enseñan los choques); las preferencias y los límites se comparan antes
(:func:`preference_differences`).
"""
from __future__ import annotations

import datetime as dt
import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_FORMAT = "fitbauer-config"
CONFIG_VERSION = 1
MANIFEST = "fitbauer_config.json"
PARTS = ("preferences", "param_limits", "instruments", "compounds")
#: Nombre fijo de cada parte dentro del ZIP (no se lee ningún otro miembro).
PART_MEMBERS = {"preferences": "preferences.json", "param_limits": "param_limits.json",
                "instruments": "instruments.zip", "compounds": "compounds.json"}
MAX_MEMBER = 200 * 1024 * 1024

#: Claves de ``settings.json`` que son preferencias (lo demás es de la sesión
#: o de este ordenador y no se exporta).
PREFERENCE_KEYS = (
    "ui_language", "qt_style", "color_theme", "plot_style", "show_residual", "show_legend",
    "layout_preset", "custom_layouts", "custom_shortcuts", "multistart_n",
    "wide_delta", "auto_global", "compact_params", "delta_vs_alpha", "depth_as_area",
    "ask_instrument_on_open", "show_fit_limits", "guided_mode", "show_toolbar",
    "sextet_pattern", "intensity_convention", "relax_convention", "conventions_version",
    "check_updates_on_startup", "verify_update_checksum",
    "ai_ollama_model", "ai_ollama_timeout", "autofit_rules",
)
#: Clave del paquete para el canal de ``update_settings.json``.
UPDATE_CHANNEL_KEY = "update_channel"


def _config_dir(config_dir: str | Path | None) -> Path:
    if config_dir is not None:
        return Path(config_dir)
    from core import data_io
    return Path(data_io.CONFIG_DIR)


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def current_preferences(config_dir: str | Path | None = None) -> dict:
    """Las preferencias exportables de este ordenador (lista blanca)."""
    cfg = _config_dir(config_dir)
    settings = _read_json(cfg / "settings.json")
    prefs = {k: settings[k] for k in PREFERENCE_KEYS if k in settings}
    channel = _read_json(cfg / "update_settings.json").get("channel")
    if channel in ("stable", "all"):
        prefs[UPDATE_CHANNEL_KEY] = channel
    return prefs


def _instrument_library(cfg: Path, library):
    if library is not None:
        return library
    from core.instruments import InstrumentLibrary
    return InstrumentLibrary(cfg / "instruments")


def _compound_library(cfg: Path, library):
    if library is not None:
        return library
    from core.compound_library import CompoundLibrary
    return CompoundLibrary(cfg / "compounds")


def available_parts(config_dir: str | Path | None = None, *, instrument_library=None,
                    compound_library=None) -> dict[str, int]:
    """Cuánto hay de cada parte para exportar (0 = nada; se desactiva)."""
    cfg = _config_dir(config_dir)
    return {
        "preferences": len(current_preferences(cfg)),
        "param_limits": sum(len(v) for v in _read_json(cfg / "param_limits.json").values()
                            if isinstance(v, dict)),
        "instruments": len(_instrument_library(cfg, instrument_library).list()),
        "compounds": len(_compound_library(cfg, compound_library).list()),
    }


def export_config(dest: str | Path, parts, config_dir: str | Path | None = None, *,
                  instrument_library=None, compound_library=None) -> Path:
    """Escribe en ``dest`` las ``parts`` pedidas (las vacías se saltan)."""
    import tempfile
    from core.constants import APP_VERSION
    cfg = _config_dir(config_dir)
    dest = Path(dest)
    written: list[str] = []
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for part in PARTS:
            if part not in parts:
                continue
            member = PART_MEMBERS[part]
            if part == "preferences":
                prefs = current_preferences(cfg)
                if prefs:
                    zf.writestr(member, json.dumps(prefs, ensure_ascii=False, indent=2))
                    written.append(part)
            elif part == "param_limits":
                limits = _read_json(cfg / "param_limits.json")
                if limits:
                    zf.writestr(member, json.dumps(limits, ensure_ascii=False, indent=2))
                    written.append(part)
            elif part == "instruments":
                from core.instruments import export_instruments
                lib = _instrument_library(cfg, instrument_library)
                names = [p.name for p in lib.list()]
                if names:
                    with tempfile.TemporaryDirectory() as tmp:
                        inner = export_instruments(lib, names, Path(tmp) / member)
                        zf.write(inner, member)
                    written.append(part)
            elif part == "compounds":
                from core.compound_library import _document
                compounds = _compound_library(cfg, compound_library).list()
                if compounds:
                    zf.writestr(member, json.dumps(_document(compounds), ensure_ascii=False,
                                                   indent=2))
                    written.append(part)
        zf.writestr(MANIFEST, json.dumps(
            {"format": CONFIG_FORMAT, "version": CONFIG_VERSION, "app_version": APP_VERSION,
             "exported": dt.datetime.now().isoformat(timespec="seconds"),
             "parts": written}, ensure_ascii=False, indent=2))
    return dest


@dataclass
class ConfigBundle:
    """Lo que trae un paquete de configuración, leído sin tocar nada."""
    path: Path
    manifest: dict
    preferences: dict | None = None
    param_limits: dict | None = None
    instruments_zip: bytes | None = None
    compounds_json: bytes | None = None
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def parts(self) -> list[str]:
        have = {"preferences": self.preferences, "param_limits": self.param_limits,
                "instruments": self.instruments_zip, "compounds": self.compounds_json}
        return [p for p in PARTS if have[p]]


def is_config_bundle(path: str | Path) -> bool:
    try:
        with zipfile.ZipFile(path) as zf:
            return json.loads(zf.read(MANIFEST).decode("utf-8")).get("format") == CONFIG_FORMAT
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return False


def read_config_bundle(path: str | Path) -> ConfigBundle:
    """Lee un paquete. Solo se leen los miembros de :data:`PART_MEMBERS` y, de
    las preferencias, solo las claves de la lista blanca."""
    path = Path(path)
    with zipfile.ZipFile(path) as zf:
        def _read(member: str) -> bytes:
            if zf.getinfo(member).file_size > MAX_MEMBER:
                raise ValueError(f"{member}: too large")
            return zf.read(member)

        manifest = json.loads(_read(MANIFEST).decode("utf-8"))
        if manifest.get("format") != CONFIG_FORMAT:
            raise ValueError("not a Fitbauer configuration bundle")
        bundle = ConfigBundle(path, manifest)
        for part in PARTS:
            member = PART_MEMBERS[part]
            try:
                raw = _read(member)
            except KeyError:
                continue
            try:
                if part == "preferences":
                    data = json.loads(raw.decode("utf-8"))
                    allowed = set(PREFERENCE_KEYS) | {UPDATE_CHANNEL_KEY}
                    bundle.preferences = {k: v for k, v in data.items() if k in allowed} or None
                elif part == "param_limits":
                    data = json.loads(raw.decode("utf-8"))
                    bundle.param_limits = data if isinstance(data, dict) and data else None
                elif part == "instruments":
                    bundle.instruments_zip = raw
                else:
                    bundle.compounds_json = raw
            except (ValueError, UnicodeDecodeError, AttributeError) as exc:
                bundle.errors[part] = str(exc)
    return bundle


def preference_differences(incoming: dict, config_dir: str | Path | None = None
                           ) -> list[tuple[str, object, object]]:
    """``[(clave, lo de aquí, lo del paquete)]`` de las preferencias que cambian."""
    mine = current_preferences(config_dir)
    return [(k, mine.get(k), v) for k, v in incoming.items() if mine.get(k) != v]


def limits_differences(incoming: dict, config_dir: str | Path | None = None) -> int:
    """Cuántos parámetros cambian si se importan los límites ``incoming``."""
    mine = _read_json(_config_dir(config_dir) / "param_limits.json")
    n = 0
    for cat, params in incoming.items():
        if not isinstance(params, dict):
            continue
        local = mine.get(cat, {}) if isinstance(mine.get(cat), dict) else {}
        n += sum(1 for name, spec in params.items() if local.get(name) != spec)
    return n


def apply_preferences(incoming: dict, config_dir: str | Path | None = None) -> list[str]:
    """Escribe las preferencias del paquete encima de las de aquí (solo las de la
    lista blanca; el resto de ``settings.json`` no se toca). Devuelve las claves."""
    cfg = _config_dir(config_dir)
    allowed = set(PREFERENCE_KEYS)
    prefs = {k: v for k, v in incoming.items() if k in allowed}
    if prefs:
        settings = _read_json(cfg / "settings.json")
        settings.update(prefs)
        _write_json(cfg / "settings.json", settings)
    channel = incoming.get(UPDATE_CHANNEL_KEY)
    if channel in ("stable", "all"):
        upd = _read_json(cfg / "update_settings.json")
        upd["channel"] = channel
        _write_json(cfg / "update_settings.json", upd)
        prefs[UPDATE_CHANNEL_KEY] = channel
    return list(prefs)


def apply_param_limits(incoming: dict, config_dir: str | Path | None = None) -> None:
    """Sustituye el fichero de límites por el del paquete."""
    _write_json(_config_dir(config_dir) / "param_limits.json", incoming)
