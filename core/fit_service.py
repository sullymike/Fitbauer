"""Ajuste de un espectro a partir de una petición en memoria.

Fuente única de lo que hace el CLI por espectro, tanto en el modo por fichero
(``mossbauer_fit_cli.py --template … --spectrum …``) como en el modo servidor
(``--serve``): las mismas opciones con los mismos nombres y la misma
prioridad que las banderas (:func:`apply_model_overrides`), el mismo bloque de
resultado (:func:`result_block`) y una sesión nueva por ajuste, de modo que
un ajuste no deja rastro en el siguiente.

Petición (``--serve``, una por línea)::

    {"id": "caso-1",
     "template": {"model_state": {...}},      # sesión o plantilla de Fitbauer
     "counts": [100804, 100294, ...],         # cuentas por canal, sin doblar
     "vmax": 3.984375,                        # opcional
     "fold": "single_sweep",                  # y el resto de opciones: OPTION_KEYS
     "strategy": "local", "soft_bounds": false}

Respuesta: ``{"id", "ok": true, "counts", "batch_fit_result", "timing"}`` o
``{"id", "ok": false, "error"}``.
"""
from __future__ import annotations

import math
import time

from core.constants import (DEFAULT_SEXTET_PATTERN, SEXTET_PATTERN_ALIASES, isotope,
                            SEXTET_PATTERNS, sextet_pattern)
from core.isotopes import ISOTOPES

#: Opciones de la petición → clave de ``apply_model_overrides`` y valores
#: admitidos (None = cualquiera del tipo). Son las banderas del CLI.
OPTION_KEYS: dict[str, tuple[str, object]] = {
    "intensity_convention": ("intensity_convention", ("depth", "area")),
    "relax_convention": ("relax_convention", ("blume", "normos")),
    "sextet_pattern": ("sextet_pattern",
                       tuple(sorted(set(SEXTET_PATTERNS) | set(SEXTET_PATTERN_ALIASES)))),
    "isotope": ("isotope", tuple(sorted(ISOTOPES))),
    "fold": ("fold_mode", ("fold", "single_sweep", "two_branches")),
    "reverse_velocity": ("reverse_velocity", bool),
    "line_asym": ("line_asym", float),
    "src_frac": ("src_frac", float),
    "strategy": ("fit_strategy", ("local", "explore")),
    "soft_bounds": ("soft_bounds", bool),
}
#: Claves de la petición que no son opciones del modelo.
REQUEST_KEYS = {"id", "op", "template", "counts", "vmax", "include_session",
                "geometry_diagnostics", "velocity", "sigma"}


def apply_model_overrides(session_engine, overrides: dict | None) -> None:
    """Vuelca sobre el modelo las opciones del CLI o de la petición.

    Se aplican DESPUÉS de la plantilla para que la línea de comandos (o la
    petición) mande. ``line_asym``/``src_frac`` se fijan al valor dado.
    """
    if not overrides:
        return
    model = session_engine.model
    for key in ("intensity_convention", "relax_convention", "sextet_pattern",
                "fold_mode", "fit_strategy"):
        if overrides.get(key):
            setattr(model, key, str(overrides[key]))
    if overrides.get("isotope"):
        model.set_isotope(overrides["isotope"])
    if overrides.get("reverse_velocity") is not None:
        # En el CLI la bandera solo puede activarlo (None = la plantilla).
        if overrides["reverse_velocity"]:
            model.reverse_velocity = True
        elif overrides.get("_explicit_reverse"):
            model.reverse_velocity = False
    for key in ("line_asym", "src_frac"):
        if overrides.get(key) is not None:
            model.vars[key] = float(overrides[key])
            model.fixed[key] = True
    if overrides.get("fit_mask") is not None:
        # Máscara de la línea de órdenes: sustituye a la de la plantilla
        # ([] = --no-mask, todos los canales).
        from core.fit_mask import normalize_ranges
        model.fit_mask = normalize_ranges(overrides["fit_mask"])
    if overrides.get("no_soft_bounds"):
        model.soft_bounds = False
    if overrides.get("soft_bounds") is not None:
        model.soft_bounds = bool(overrides["soft_bounds"])
    session_engine.override_notes = _explore_notes(model, overrides)


def _explore_notes(model, overrides: dict) -> list[str]:
    """``explore`` pedido de forma explícita sobre una plantilla que no deja
    explorar (sin arranques ni pasada global): se ponen los del programa y se
    dice. Sin esto, ``--strategy explore`` hacía en silencio un ajuste local."""
    if overrides.get("fit_strategy") != "explore":
        return []
    from core.session import ModelState
    notes = []
    if int(model.multistart_n) <= 0:
        model.multistart_n = ModelState.multistart_n
        notes.append(f"explore: la plantilla no tenía arranques (multistart_n = 0); "
                     f"se usan {model.multistart_n}")
    if not model.auto_global:
        model.auto_global = True
        notes.append("explore: la plantilla tenía la pasada global apagada (auto_global); "
                     "se activa")
    return notes


def overrides_from_request(req: dict) -> dict:
    """Opciones de la petición, validadas. Una clave desconocida o un valor
    no admitido es un error: una errata no debe ajustar en silencio con el
    valor de la plantilla."""
    unknown = sorted(set(req) - REQUEST_KEYS - set(OPTION_KEYS))
    if unknown:
        raise ValueError(f"claves desconocidas en la petición: {', '.join(unknown)}")
    out: dict = {}
    for key, (target, allowed) in OPTION_KEYS.items():
        if key not in req or req[key] is None:
            continue
        val = req[key]
        if allowed is bool:
            if not isinstance(val, bool):
                raise ValueError(f"{key}: se espera true o false")
        elif allowed is float:
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValueError(f"{key}: se espera un número")
            val = float(val)
        elif val not in allowed:
            raise ValueError(f"{key}: {val!r} no es válido ({', '.join(allowed)})")
        out[target] = val
    if "reverse_velocity" in out:
        out["_explicit_reverse"] = True
    return out


def result_block(session_engine, fit_result: dict) -> dict:
    """Bloque ``batch_fit_result`` de la salida (igual en los dos modos)."""
    block = {
        "values": fit_result["values"],
        "errors": fit_result["errors"],
        "areas": fit_result.get("areas", {}),
        "stats": fit_result["stats"],
        "free_keys": fit_result["free_keys"],
        "verdict": fit_result.get("verdict"),
        "diagnostics": fit_result.get("diagnostics", []),
        # Puntos de partida (stats.n_starts) y, aparte, los parámetros que
        # acabaron en su cota blanda y se reajustaron con la dura.
        "bound_releases": fit_result.get("bound_releases", []),
        "best_start": fit_result.get("best_start", {}),
    }
    if session_engine.calibration_warning:
        block["warning"] = session_engine.calibration_warning
    if getattr(session_engine, "override_notes", None):
        block["notes"] = list(session_engine.override_notes)
    return block


def template_state(template: dict) -> dict:
    """El ``model_state`` de una sesión completa o la plantilla tal cual."""
    if not isinstance(template, dict):
        raise ValueError("template: se espera un objeto JSON (sesión o model_state)")
    return template.get("model_state", template)


def fit_request(req: dict) -> dict:
    """Atiende una petición de ajuste y devuelve la respuesta (sin lanzar).

    Sesión nueva por petición y el patrón del sextete fijado solo durante
    ella: el resultado no depende de las peticiones anteriores.
    """
    from core.session import HeadlessSession
    t0 = time.perf_counter()
    rid = req.get("id") if isinstance(req, dict) else None
    try:
        if not isinstance(req, dict):
            raise ValueError("la petición debe ser un objeto JSON")
        if "template" not in req or "counts" not in req:
            raise ValueError("faltan 'template' y/o 'counts'")
        overrides = overrides_from_request(req)
        engine = HeadlessSession()
        engine.apply_template_model_state(template_state(req["template"]))
        apply_model_overrides(engine, overrides)
        with sextet_pattern(engine.model.sextet_pattern or DEFAULT_SEXTET_PATTERN), \
                isotope(engine.model.isotope):
            vmax = req.get("vmax")
            if req.get("velocity") is not None:
                # Eje de velocidad propio (mm/s): se usa tal cual, sin doblar
                # ni Vmax; los puntos se ordenan por velocidad.
                if vmax is not None:
                    raise ValueError("'vmax' no se usa con 'velocity'")
                engine.load_velocity_data(req["velocity"], req["counts"],
                                          sigma=req.get("sigma"),
                                          name=str(rid or "velocity"))
            elif req.get("sigma") is not None:
                raise ValueError("'sigma' solo con 'velocity'")
            else:
                engine.load_counts(req["counts"], vmax=None if vmax is None else float(vmax),
                                   name=str(rid or "counts"))
            t_fit = time.perf_counter()
            fit_result = engine.run_fit()
            fit_s = time.perf_counter() - t_fit
            resp = {"id": rid, "ok": True,
                    "counts": engine.spectrum.counts.tolist(),
                    **({"velocity": engine.spectrum.velocity.tolist()}
                       if engine.spectrum.velocity is not None else {}),
                    "batch_fit_result": result_block(engine, fit_result)}
            if req.get("geometry_diagnostics", False):
                resp["geometry_effect"] = dict(engine.geometry_effect)
            if req.get("include_session", False):
                resp["session"] = engine.session_payload()
    except Exception as exc:  # una petición mala no tumba el servidor
        return {"id": rid, "ok": False, "error": f"{type(exc).__name__}: {exc}",
                "timing": {"total_s": time.perf_counter() - t0}}
    resp["timing"] = {"fit_s": fit_s, "total_s": time.perf_counter() - t0}
    return resp


def json_safe(obj):
    """NaN/±inf → None (JSON estricto) y tipos de numpy → nativos."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {str(k): json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_safe(v) for v in obj]
    if hasattr(obj, "item") and callable(obj.item):    # escalares numpy
        return json_safe(obj.item())
    if hasattr(obj, "tolist"):                          # arrays numpy
        return json_safe(obj.tolist())
    return obj
