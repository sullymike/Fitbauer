"""Helpers puros para el ajuste en serie (Capa 1: encadenado por warm-start).

No tienen dependencias de GUI/Tk; viven aquí para poder probarlos sin display.
"""
from __future__ import annotations

import csv
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Iterable

from core.constants import uses_model_isotope


def extract_metadata(name: str, pattern: str) -> float | str | None:
    """Extrae un valor numérico (o de texto) del nombre del fichero.

    Si el patrón usa un grupo nombrado ``(?P<v>...)`` o cualquier grupo
    capturador, se devuelve el primer grupo capturado como float si convertible;
    si no, como cadena. Devuelve ``None`` si no hay coincidencia o si el
    patrón es inválido.

    Si hay coincidencia pero el grupo no participó (alternativas, p. ej.
    ``(?P<v>\\d+)K|RT`` con «muestra_RT»), se devuelve el texto de la
    coincidencia completa («RT»), no un error.
    """
    if not pattern:
        return None
    try:
        rx = re.compile(pattern)
    except re.error:
        return None
    m = rx.search(name)
    if not m:
        return None
    try:
        text = m.group("v")
    except (IndexError, KeyError):
        text = m.group(1) if m.groups() else m.group(0)
    if text is None:            # el grupo no participó en la alternativa elegida
        text = m.group(0)
    text = text.strip()
    try:
        return float(text)
    except ValueError:
        return text


def write_results_csv(path: Path, free_keys: Iterable[str],
                      rows: list[dict]) -> None:
    """Escribe un CSV con una fila por espectro.

    Cabeceras: ``file``, ``metadata``, ``status``, ``chi2``, ``red_chi2``,
    y para cada parámetro libre ``<key>`` y ``<key>_err``. Si alguna fila
    trae ``calibration`` (calibración del equipo asignada por fecha), se
    añaden ``measured``, ``calibration`` y ``vmax_cal``. Al final, si alguna
    fila los trae (ventana de la serie): ``verdict`` (diagnóstico), ``note`` y
    las áreas relativas ``area_s<i>`` / ``area_s<i>_err``.
    """
    free_keys = list(free_keys)
    with_cal = any(row.get("calibration") for row in rows)
    with_verdict = any(row.get("verdict") for row in rows)
    with_note = any(row.get("note") for row in rows)
    area_idx = sorted({int(i) for row in rows for i in (row.get("areas") or {})})
    if len(area_idx) < 2:
        area_idx = []
    headers = ["file", "metadata", "status", "chi2", "red_chi2"]
    if with_cal:
        headers += ["measured", "calibration", "vmax_cal"]
    for k in free_keys:
        headers.append(k)
        headers.append(f"{k}_err")
    if with_verdict:
        headers.append("verdict")
    if with_note:
        headers.append("note")
    for i in area_idx:
        headers += [f"area_s{i}", f"area_s{i}_err"]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, delimiter="\t")
        writer.writerow(headers)
        for row in rows:
            values = row.get("values", {})
            errors = row.get("errors", {})
            stats = row.get("stats", {})
            line: list = [
                row.get("file", ""),
                row.get("metadata", ""),
                row.get("status", ""),
                stats.get("chi2", ""),
                stats.get("red_chi2", ""),
            ]
            if with_cal:
                cal = row.get("calibration") or {}
                line += [cal.get("measured", ""), cal.get("date", ""), cal.get("vmax", "")]
            for k in free_keys:
                line.append(values.get(k, ""))
                line.append(errors.get(k, ""))
            if with_verdict:
                line.append(row.get("verdict", ""))
            if with_note:
                line.append(row.get("note", ""))
            areas = {int(i): v for i, v in (row.get("areas") or {}).items()}
            aerr = {int(i): v for i, v in (row.get("area_errors") or {}).items()}
            for i in area_idx:
                line += [areas.get(i, ""), aerr.get(i, "")]
            writer.writerow(line)


def collect_trend_data(rows: list[dict], free_keys: Iterable[str]
                       ) -> dict[str, list[tuple[float, float, float | None]]]:
    """Para cada parámetro libre, devuelve [(metadata, value, error), ...]
    solo de las filas con status OK y metadato numérico, ordenadas por metadato.
    """
    trend: dict[str, list[tuple[float, float, float | None]]] = {}
    for k in free_keys:
        points: list[tuple[float, float, float | None]] = []
        for row in rows:
            if row.get("status") != "ok":
                continue
            meta = row.get("metadata")
            if not isinstance(meta, (int, float)):
                continue
            val = row.get("values", {}).get(k)
            if val is None:
                continue
            err = row.get("errors", {}).get(k)
            points.append((float(meta), float(val), float(err) if err else None))
        points.sort(key=lambda p: p[0])
        if points:
            trend[k] = points
    return trend


# ── Serie con modelo propio por fichero (ventana «Ajuste en serie») ───────
#
# La ventana de la serie no toca los widgets de la principal: cada fichero
# guarda su ``ModelState`` (el de partida y, tras ajustar, el ajustado), así
# que se puede revisar uno, retocarlo en la ventana y seguir desde él.

#: Cómo arranca cada ajuste: del último ajuste aceptado o de la plantilla.
CHAIN_PREVIOUS = "previous"
CHAIN_TEMPLATE = "template"

START_PREVIOUS, START_TEMPLATE, START_NEW_TEMPLATE = "previous", "template", "new_template"


def series_start(i: int, template, entries: list[dict], mode: str = CHAIN_PREVIOUS):
    """De qué parte el fichero ``i``: ``(modelo, origen, j)``.

    Una entrada puede llevar ``new_template`` (el modelo cambió a lo largo de
    la serie: un sextete que colapsa, una componente que aparece): desde ella
    la plantilla es esa. El anterior aceptado solo se busca hasta esa
    frontera, para no heredar el modelo viejo. ``origen`` es
    ``previous`` (``j`` = fichero del que parte), ``template`` o
    ``new_template`` (``j`` = fichero que la fija).
    """
    k = next((j for j in range(i, -1, -1) if entries[j].get("new_template") is not None), None)
    base = template if k is None else entries[k]["new_template"]
    lo = 0 if k is None else k
    if mode == CHAIN_PREVIOUS:
        for j in range(i - 1, lo - 1, -1):
            e = entries[j]
            if e.get("status") == "ok" and e.get("model") is not None:
                return chained_start(base, e["model"], mode=mode), START_PREVIOUS, j
    start = chained_start(base, None, mode=CHAIN_TEMPLATE)
    return start, (START_TEMPLATE if k is None else START_NEW_TEMPLATE), k


def previous_result(i: int, entries: list[dict]) -> dict | None:
    """Resultado del anterior aceptado (para los avisos de cambio)."""
    for j in range(i - 1, -1, -1):
        e = entries[j]
        if e.get("status") == "ok" and e.get("result"):
            return e["result"]
    return None


def chained_start(template, previous=None, *, mode: str = CHAIN_PREVIOUS):
    """``ModelState`` de partida de un fichero de la serie.

    Con ``mode == CHAIN_PREVIOUS`` y un ajuste anterior aceptado, se parte de
    él entero (componentes, parámetros fijos y valores ajustados): si se
    retocó uno en la ventana, los siguientes siguen desde ese. Si no, de la
    plantilla. El centro de plegado nunca se hereda.
    """
    import copy
    base = previous if (mode == CHAIN_PREVIOUS and previous is not None) else template
    start = copy.deepcopy(base)
    start.vars["center"] = template.vars.get("center", start.vars.get("center"))
    return start


class _AreaComponent:
    """Lo mínimo que pide ``component_area_percentages``."""

    def __init__(self, idx: int, kind: str, intensity_mode: str, quad_treatment: str,
                 values: dict):
        self.idx, self.kind = idx, kind
        self.intensity_mode, self.quad_treatment = intensity_mode, quad_treatment
        self._values = values

    def prefixed_values(self) -> dict:
        p = f"s{self.idx}_"
        return {k: float(v) for k, v in self._values.items() if k.startswith(p)}


@uses_model_isotope
def component_areas(model, values: dict, velocity, free_keys=(), cov=None) -> dict[int, dict]:
    """Área de cada componente activa: absoluta (mm/s, sobre la base
    normalizada) y relativa (%), con sus errores propagados con la covarianza
    del ajuste (diferencias centradas en cada parámetro libre). Clave: índice
    de la componente; ``{"area", "area_err", "pct", "pct_err"}`` (errores
    ``None`` si no hay covarianza)."""
    from core.reconstruction import component_area_percentages

    comps = [_AreaComponent(idx, model.component_kind.get(idx, "Sextete"),
                            model.intensity_mode.get(idx, "free"),
                            model.quad_treatment.get(idx, "1st_order"), values)
             for idx in sorted(model.sextet_enabled) if model.sextet_enabled[idx]]
    if not comps:
        return {}

    from contextlib import nullcontext
    from core.constants import sextet_pattern
    from core.physics import intensity_convention, relaxation_convention
    pattern = getattr(model, "sextet_pattern", None)

    def calc(vals: dict):
        for c in comps:
            c._values = vals
        # Los convenios son del modelo, como en el ajuste: fuera de él quedaba
        # el global (p. ej. «depth»), y con «area» las áreas de dos dobletes
        # de igual área salían 60/40.
        with intensity_convention(getattr(model, "intensity_convention", "depth")), \
                relaxation_convention(getattr(model, "relax_convention", "blume")), \
                (sextet_pattern(pattern) if pattern else nullcontext()):
            return component_area_percentages(
                comps, velocity, vals, constraints=model.constraints,
                line_profile_kind=model.line_profile,
                voigt_sigma=float(vals.get("voigt_sigma", 0.05)))

    active, area0, pct0 = calc(values)
    out = {int(i): {"area": float(a), "area_err": None, "pct": float(p), "pct_err": None}
           for i, a, p in zip(active, area0, pct0)}
    keys = [k for k in free_keys if k in values]
    if cov is not None and keys and active:
        import numpy as np
        try:
            jac_p = np.zeros((len(active), len(free_keys)))
            jac_a = np.zeros_like(jac_p)
            for j, key in enumerate(free_keys):
                if key not in values:
                    continue
                x = float(values[key])
                h = max(1e-6, abs(x) * 1e-5)
                _i, ap, pp = calc(dict(values, **{key: x + h}))
                _i, am, pm = calc(dict(values, **{key: x - h}))
                jac_p[:, j] = (pp - pm) / (2.0 * h)
                jac_a[:, j] = (ap - am) / (2.0 * h)
            c = np.asarray(cov)
            var_p = np.diag(jac_p @ c @ jac_p.T)
            var_a = np.diag(jac_a @ c @ jac_a.T)
            for i, vp, va in zip(active, var_p, var_a):
                if va >= 0:
                    out[int(i)]["area_err"] = float(np.sqrt(va))
                if vp >= 0 and len(active) > 1:
                    out[int(i)]["pct_err"] = float(np.sqrt(vp))
        except Exception:
            pass
    return out


def area_percentages(model, values: dict, velocity, free_keys=(), cov=None
                     ) -> tuple[dict[int, float], dict[int, float]]:
    """Área relativa (%) de cada componente activa y su error (ver
    :func:`component_areas`). Componentes con el índice como clave."""
    areas = component_areas(model, values, velocity, free_keys, cov)
    return ({i: a["pct"] for i, a in areas.items()},
            {i: a["pct_err"] for i, a in areas.items() if a["pct_err"] is not None})


# ── Cómo se leen los ficheros de la serie ─────────────────────────────────
@dataclass
class SeriesReading:
    """Lectura y preparación de los ficheros de una serie, fijadas al tomar la
    plantilla: correcciones de lectura, equipo (sus calibraciones por fecha),
    forma de onda, plegado, sentido, Vmax, recorte y patrón del sextete.

    Antes cada fichero se leía con lo que hubiera EN ESE MOMENTO en la
    ventana principal: abrir allí otro espectro a mitad de la serie cambiaba
    cómo se preparaban los siguientes. Ahora la serie lleva la suya.
    """

    import_hints: dict | None = None
    instrument: str | None = None
    drive_form: str = "triangular"
    fold_mode: str = "fold"
    reverse: bool = False
    vmax: float | None = None
    edge_trim: int = 0
    sextet_pattern: str = "normos"
    isotope: str = "Fe57"
    sigma_vmax: float | None = None
    source: str = ""            # fichero del que se tomó (solo informativo)

    def acquisition(self):
        from core.spectrum_loading import Acquisition
        return Acquisition(self.drive_form, self.fold_mode, bool(self.reverse))

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict | None) -> "SeriesReading | None":
        if not d:
            return None
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})


def read_series_spectrum(path, reading: SeriesReading):
    """Lee un fichero de la serie con las correcciones de ``reading``. Exige
    cuentas por canal (la serie dobla y ajusta con estadística de Poisson)."""
    from mossbauer_i18n import tr
    from core.spectrum_import import ImportHints, read_spectrum_file
    hints = ImportHints.from_dict(reading.import_hints) if reading.import_hints else None
    imported = read_spectrum_file(path, hints)
    if imported.x_kind != "channel" or not imported.is_counts:
        raise ValueError(tr("load.not_channel_counts", name=Path(path).name,
                            default="{name} does not contain counts per channel."))
    return imported


def series_calibration(path, imported, reading: SeriesReading, library=None):
    """Vmax del fichero según las calibraciones de su equipo (o ``None``: la
    Vmax de ``reading``) y la fila de calibración para la tabla de resultados."""
    from core.spectrum_loading import calibration_vmax
    if not reading.instrument or library is None:
        return None, None
    try:
        library.get(reading.instrument)
    except (OSError, ValueError, KeyError):
        return None, None
    choice = library.choose_calibration(reading.instrument, imported, path)
    record, date = choice.record, choice.date
    measured = date.isoformat() if date else ""
    if record is None:
        return None, ({"measured": measured, "date": "", "vmax": ""} if date else None)
    info = library.calibration_info(reading.instrument, choice)
    vmax = calibration_vmax(info, reading.sextet_pattern, reading.isotope)
    if vmax is None:        # calibración de otro isótopo: no se aplica
        return None, {"measured": measured, "date": "", "vmax": ""}
    return vmax, {"measured": measured, "date": record.date.isoformat(),
                  "vmax": vmax, "date_source": choice.origin}


def prepare_series_spectrum(path, reading: SeriesReading, library=None):
    """Un fichero de la serie listo para ajustar: ``(vmax, calibración,
    preparado)``. ``vmax`` es la de su calibración del equipo (``None`` = la de
    ``reading``); el preparado trae cuentas, centro, y, σ, norma y velocidad."""
    from core.spectrum_loading import prepare_spectrum
    imported = read_series_spectrum(path, reading)
    vmax, cal = series_calibration(path, imported, reading, library)
    prep = prepare_spectrum(imported.y, reading.acquisition(),
                            reading.vmax if vmax is None else vmax,
                            path=path, edge_trim=int(reading.edge_trim))
    return vmax, cal, prep


@uses_model_isotope
def fit_series_spectrum(model, *, velocity, y_data, sigma_data, counts=None,
                        norm_factor=None, center=None, vmax=None,
                        sigma_vmax=None, progress_cb=None,
                        previous: dict | None = None,
                        is_counts: bool = False) -> tuple[dict, object]:
    """Ajusta un espectro de la serie partiendo de ``model`` (``ModelState``).

    Devuelve ``(resultado, modelo_ajustado)``. El resultado lleva valores,
    errores, estadísticos, parámetros libres, el diagnóstico de fiabilidad
    (el mismo de la ventana) y las áreas relativas con su error. El modelo
    ajustado es ``model`` con los valores del ajuste: es el punto de partida
    del siguiente fichero y lo que se abre en la ventana para retocarlo.

    ``progress_cb`` se pasa a ``fit_discrete`` (iteración, rms, valores en
    curso); si lanza una excepción, el ajuste se corta y la propaga.
    ``previous`` (resultado del anterior aceptado) añade al diagnóstico los
    avisos de cambio a lo largo de la serie (:func:`check_series`).
    """
    import copy
    import numpy as np
    from core.fit_diagnostics import check_series, diagnose_discrete, verdict
    from core.fit_engine import fit_discrete, restrict_to_own_axis

    start = copy.deepcopy(model)
    if center is not None:
        start.vars["center"] = float(center)
    if vmax is not None:
        start.vars["vmax"] = float(vmax)
    state = start.build_fit_state(velocity=velocity, y_data=y_data, sigma_data=sigma_data,
                                  counts=counts, norm_factor=norm_factor)
    if counts is None:
        # Eje de velocidad del fichero: sin Vmax, centro, plegado ni forma de
        # onda (antes se quedaba «ajustar Vmax», que escalaba un eje ya dado).
        # ``is_counts`` = son cuentas y cabe Poisson; por defecto, sin Poisson.
        restrict_to_own_axis(state, is_counts=is_counts)
    state.sigma_vmax = sigma_vmax
    # Un valor de partida libre fuera de sus cotas se lleva a la cota (como
    # en la ventana); si no, el optimizador ni arranca.
    for key, (lo, hi) in (state.bounds or {}).items():
        if key in state.values and not state.fixed.get(key, False):
            state.values[key] = float(np.clip(state.values[key], lo, hi))
    start_values = dict(state.values)
    result = fit_discrete(state, progress_cb=progress_cb)
    kinds = {c.idx: c.kind for c in state.components if c.enabled}
    checks = diagnose_discrete(result, start_values=start_values, kinds=kinds)
    fitted = copy.deepcopy(start)
    for k, v in result.values.items():
        if k in fitted.vars:
            fitted.vars[k] = float(v)
    areas, area_err = area_percentages(fitted, dict(result.values), velocity,
                                       list(result.free_keys), result.cov)
    checks += check_series(areas=areas, values=dict(result.values), kinds=kinds,
                           red_chi2=float(result.stats.get("red_chi2", float("nan"))),
                           previous=previous)
    out = {
        "values": {k: float(v) for k, v in result.values.items()},
        "errors": {k: float(v) for k, v in result.errors.items()},
        "stats": {k: float(v) for k, v in result.stats.items()
                  if isinstance(v, (int, float))},
        "free_keys": list(result.free_keys),
        "verdict": verdict(checks),
        "diagnostics": [
            {"check": c.key, "status": c.status, "title": c.title, "value": c.value,
             "threshold": c.threshold, "meaning": c.meaning, "action": c.action}
            for c in checks],
        "areas": areas,
        "area_errors": area_err,
        "success": bool(result.success),
    }
    return out, fitted


def series_columns(rows: list[dict]) -> list[str]:
    """Magnitudes que se pueden seguir a lo largo de la serie, en orden:
    χ²ᵣ, áreas relativas (``area_s<i>``) y los parámetros que quedaron libres
    en algún ajuste."""
    keys: list[str] = []
    areas: set[int] = set()
    for r in rows:
        for k in r.get("free_keys", []) or []:
            if k not in keys:
                keys.append(k)
        areas.update(int(i) for i in (r.get("areas") or {}))
    from core.constants import SEXTET_PARAM_NAMES
    names = list(SEXTET_PARAM_NAMES)

    def order(k: str):
        # Globales primero; luego por componente, en el orden de los paneles.
        m = re.fullmatch(r"s(\d+)_(\w+)", k)
        if not m:
            # Globales (y las magnitudes de una distribución) en el orden en
            # que aparecen, que es el del panel de resultados.
            return (0, keys.index(k), 0, "")
        n = m.group(2)
        return (1, int(m.group(1)), names.index(n) if n in names else len(names), n)
    if not rows:
        return []
    # Con una sola componente el área relativa es siempre 100 %.
    area_keys = [f"area_s{i}" for i in sorted(areas)] if len(areas) > 1 else []
    return ["red_chi2"] + area_keys + sorted(keys, key=order)


def series_value(row: dict, key: str) -> tuple[float | None, float | None]:
    """(valor, error) de ``key`` en una fila de la serie (ver :func:`series_columns`)."""
    if key == "red_chi2":
        v = (row.get("stats") or {}).get("red_chi2")
        return (None if v is None else float(v)), None
    m = re.fullmatch(r"area_s(\d+)", key)
    if m:
        idx = int(m.group(1))
        areas = {int(k): v for k, v in (row.get("areas") or {}).items()}
        errs = {int(k): v for k, v in (row.get("area_errors") or {}).items()}
        v = areas.get(idx)
        return (None if v is None else float(v)), errs.get(idx)
    v = (row.get("values") or {}).get(key)
    e = (row.get("errors") or {}).get(key)
    return (None if v is None else float(v)), (None if e is None else float(e))


SERIES_FORMAT = "fitbauer-series"


def series_to_dict(template, entries: list[dict], options: dict) -> dict:
    """Serie completa para guardarla (JSON): plantilla, opciones y, por
    fichero, ruta, metadato, nota, estado, modelo ajustado y resultado."""
    def ms(m):
        return None if m is None else m.to_model_state_dict()
    return {
        "format": SERIES_FORMAT, "version": 1,
        "template": ms(template),
        "options": dict(options),
        "entries": [{
            "path": str(e["path"]),
            "metadata": e.get("metadata"),
            "note": e.get("note", ""),
            "status": e.get("status", "pending"),
            "model": ms(e.get("model")),
            "result": e.get("result"),
            "calibration": e.get("calibration"),
            "new_template": ms(e.get("new_template")),
            "start_from": e.get("start_from"),
            "kind": e.get("kind", "discrete"),
            "payload": e.get("payload"),
        } for e in entries],
    }


def model_from_dict(state: dict | None, general_bounds: dict | None = None):
    """``ModelState`` a partir del bloque ``model_state`` guardado."""
    if not isinstance(state, dict):
        return None
    from core.session import ModelState
    n = int(state.get("n_components") or max(
        [int(k) for k in (state.get("sextet_enabled") or {}) if str(k).isdigit()] or [1]))
    m = ModelState.defaults(n_components=max(1, n))
    m.apply_template(state)
    if general_bounds:
        m.general_bounds = dict(general_bounds)
    return m


def series_from_dict(data: dict, general_bounds: dict | None = None):
    """Inversa de :func:`series_to_dict`: ``(plantilla, entradas, opciones)``.
    Las rutas son ``Path``; los modelos, ``ModelState``."""
    if not isinstance(data, dict) or data.get("format") != SERIES_FORMAT:
        raise ValueError("not a Fitbauer series file")
    template = model_from_dict(data.get("template"), general_bounds)
    entries = []
    for e in data.get("entries") or []:
        res = e.get("result")
        if isinstance(res, dict):
            for k in ("areas", "area_errors"):
                if isinstance(res.get(k), dict):
                    res[k] = {int(i): v for i, v in res[k].items()}
        entries.append({
            "path": Path(e["path"]),
            "metadata": e.get("metadata"),
            "note": e.get("note", ""),
            "status": e.get("status", "pending"),
            "model": model_from_dict(e.get("model"), general_bounds),
            "result": res,
            "calibration": e.get("calibration"),
            "new_template": model_from_dict(e.get("new_template"), general_bounds),
            "start_from": e.get("start_from"),
            "kind": e.get("kind", "discrete"),
            "payload": e.get("payload"),
        })
    return template, entries, dict(data.get("options") or {})
