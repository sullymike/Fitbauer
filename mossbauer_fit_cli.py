#!/usr/bin/env python3
"""Ajuste Mössbauer desde línea de comandos: una plantilla + espectros → ficheros de resultado.

Uso típico:

    python mossbauer_fit_cli.py \
        --template plantilla.json \
        --spectrum medida.adt \
        --out medida.fit.json

La plantilla es un fichero de sesión generado por la GUI (Archivo ▸ Guardar
sesión...). Aporta los parámetros iniciales del modelo (vars, fixed, tipos de
componente, perfil de línea, etc.). El centro de folding se detecta para cada
espectro automáticamente (la plantilla no impone el suyo).

Errores avanzados (opcionales, mismo motor que la GUI):

    --bootstrap N           errores por remuestreo Monte Carlo (N réplicas)
    --profile-likelihood    intervalos asimétricos 1σ/2σ por verosimilitud
                            perfilada (cruces Δχ²=1 y Δχ²=4)

Serie con warm-start: si se pasan varios espectros, cada ajuste parte de los
valores convergidos del anterior (``HeadlessSession.batch_fit_sequential``,
igual que el batch de la GUI) y ``--out`` recibe un único JSON con una fila
por fichero::

    python mossbauer_fit_cli.py --template T.json \
        --spectrum serie_010K.adt serie_050K.adt serie_100K.adt \
        --out serie.batch.json

Equipo (opcional): con ``--instrument NOMBRE`` se usan las correcciones de
lectura, la forma de onda y el plegado del equipo guardado desde la GUI
(Archivo ▸ Importar… / Equipos y calibraciones…) y, para cada espectro, la
calibración del equipo vigente en su fecha de medida (incompatible con
``--vmax``). Con ``--instrument auto`` el equipo es el que reconoce el
(primer) espectro por su nombre o su cabecera. Sin ``--instrument`` todo
funciona como siempre::

    python mossbauer_fit_cli.py --template T.json --instrument "Lab B" \
        --spectrum enero.dat junio.dat --out serie.batch.json

El proceso es completamente headless: no necesita ningún display ni Tk. Se
apoya en ``core.session.HeadlessSession`` (la misma numérica que usa la GUI
a través de ``core.fit_engine``).

Salida (un espectro): el .json escrito contiene la misma estructura que una
sesión guardada desde la GUI (``session_payload``) más una sección
``batch_fit_result`` con los valores y errores del último ajuste, y, si se
pidieron, ``bootstrap`` y ``profile_likelihood``.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import core.blas_threads  # noqa: F401  (antes de numpy: BLAS con un hilo)
from core.constants import (DEFAULT_SEXTET_PATTERN, SEXTET_PATTERN_ALIASES,
                            SEXTET_PATTERNS, sextet_pattern)
from core.isotopes import ISOTOPES


# Las opciones del modelo y el bloque de resultado son comunes al modo por
# fichero y al servidor (core.fit_service). Se conserva el nombre antiguo.
from core.fit_service import apply_model_overrides as _apply_model_overrides  # noqa: E402
from core.fit_service import result_block as _result_block  # noqa: E402


def _new_session(state: dict, instrument: str | None, instruments_dir: Path | None,
                 model_overrides: dict | None, first_spectrum: Path | None = None):
    """Sesión con la plantilla, el equipo (si hay) y las banderas, por ese orden.

    ``instrument="auto"``: el equipo que reconoce ``first_spectrum``.
    """
    from core.session import HeadlessSession
    session_engine = HeadlessSession()
    session_engine.apply_template_model_state(state)
    if instrument:
        from core.instruments import InstrumentLibrary
        lib = InstrumentLibrary(instruments_dir) if instruments_dir else None
        if instrument.casefold() == "auto":
            session_engine.recognize_instrument(first_spectrum, lib)
        else:
            session_engine.use_instrument(instrument, lib)
    _apply_model_overrides(session_engine, model_overrides)
    for nota in getattr(session_engine, "override_notes", []):
        print(f"NOTA {nota}", file=sys.stderr)
    return session_engine


def _load_template_state(template_path: Path) -> dict:
    """Plantilla desde una sesión .json de Fitbauer o un .JOB de NORMOS.

    El ``.JOB`` se detecta por contenido (bloque ``&PARAM``), no por extensión,
    porque NORMOS no impone una. Los avisos de la conversión se emiten por
    stderr: dicen lo que NO se ha podido trasladar, que es lo que hay que
    revisar a mano.
    """
    if not template_path.exists():
        raise FileNotFoundError(f"Plantilla no encontrada: {template_path}")
    texto = template_path.read_text(encoding="utf-8", errors="replace")
    if "&PARAM" in texto.upper():
        from core.normos_job import job_to_model_state
        convertido = job_to_model_state(texto)
        for aviso in convertido["warnings"]:
            print(f"  aviso (.JOB): {aviso}", file=sys.stderr)
        return convertido["model_state"]
    return json.loads(texto).get("model_state", json.loads(texto))


def _write_json(output_path: Path, payload: dict | list) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, default=str, ensure_ascii=False)


def fit_spectrum(template_path: Path, spectrum_path: Path,
                 output_path: Path | None = None,
                 vmax: float | None = None, *,
                 bootstrap_n: int = 0,
                 profile: bool = False,
                 model_overrides: dict | None = None,
                 instrument: str | None = None,
                 instruments_dir: Path | None = None) -> dict:
    """Carga plantilla + espectro, ejecuta el ajuste y devuelve la sesión final.

    Si ``output_path`` no es None se guarda allí el JSON resultado. Lanza
    ``FileNotFoundError`` si los ficheros no existen y propaga cualquier otra
    excepción del motor de ajuste. Con ``bootstrap_n>0`` añade la sección
    ``bootstrap`` (σ Monte Carlo por parámetro libre); con ``profile=True``,
    la sección ``profile_likelihood`` (intervalos asimétricos 1σ/2σ).
    """
    import numpy as np
    if not hasattr(np, "trapezoid"):
        np.trapezoid = np.trapz  # type: ignore[attr-defined]

    if not spectrum_path.exists():
        raise FileNotFoundError(f"Espectro no encontrado: {spectrum_path}")
    state = _load_template_state(template_path)

    # La plantilla se aplica ANTES de cargar: load_ws5 decide doblar o no según
    # drive_form y fold_mode, que vienen de la plantilla, del equipo o de --fold.
    session_engine = _new_session(state, instrument, instruments_dir, model_overrides,
                                  spectrum_path)
    session_engine.load_ws5(spectrum_path)
    # --vmax sobrescribe el de la plantilla (útil si la calibración varía).
    if vmax is not None:
        session_engine.set_vmax(vmax)
    fit_result = session_engine.run_fit()
    session = session_engine.session_payload()
    session["batch_fit_result"] = {
        "spectrum": str(spectrum_path),
        "template": str(template_path),
        **_result_block(session_engine, fit_result),
    }
    # Errores avanzados sobre el estado ya convergido (run_fit vuelca los
    # valores ajustados en el modelo, así que el ajuste base interno de
    # bootstrap/perfil arranca en el óptimo).
    if bootstrap_n > 0 or profile:
        fit_state = session_engine.build_fit_state()
    if bootstrap_n > 0:
        from core.fit_engine import bootstrap_errors
        bs = bootstrap_errors(fit_state, n_rep=int(bootstrap_n))
        session["bootstrap"] = {
            "n_rep": bs.n_rep,
            "n_ok": bs.n_ok,
            "std": {k: float(v) for k, v in bs.std.items()},
        }
    if profile:
        from core.fit_engine import profile_likelihood
        prof = profile_likelihood(fit_state)
        session["profile_likelihood"] = {
            key: {
                "best": res.get("best"),
                "minus_1s": res.get("minus_1s"),
                "plus_1s": res.get("plus_1s"),
                "minus_2s": res.get("minus_2s"),
                "plus_2s": res.get("plus_2s"),
            }
            for key, res in prof.items()
        }
    if output_path is not None:
        _write_json(output_path, session)
    return session


def fit_batch(template_path: Path, spectrum_paths: list[Path],
              output_path: Path | None = None,
              vmax: float | None = None,
              model_overrides: dict | None = None,
              instrument: str | None = None,
              instruments_dir: Path | None = None, *,
              chain: str = "previous", stop_on_bad: bool = False,
              meta_regex: str | None = None, series_path: Path | None = None,
              table_path: Path | None = None) -> list[dict]:
    """Ajusta una serie de espectros con warm-start secuencial.

    Mismo camino que la ventana de la serie (``HeadlessSession.fit_series``):
    cada espectro parte del anterior aceptado (``chain="previous"``) o de la
    plantilla, con diagnóstico de fiabilidad, avisos de cambio a lo largo de la
    serie y áreas relativas. Devuelve una fila por fichero con
    ``status``/``values``/``errors``/``stats``/``verdict``/``areas``…; los
    fallos no detienen la serie salvo ``stop_on_bad``. ``series_path`` escribe
    la serie para reabrirla en la GUI (Ajuste en serie → Abrir serie...);
    ``table_path``, la tabla TSV de la ventana.
    """
    import numpy as np
    if not hasattr(np, "trapezoid"):
        np.trapezoid = np.trapz  # type: ignore[attr-defined]

    missing = [p for p in spectrum_paths if not p.exists()]
    if missing:
        raise FileNotFoundError(
            "Espectros no encontrados: " + ", ".join(str(p) for p in missing))
    state = _load_template_state(template_path)

    session_engine = _new_session(state, instrument, instruments_dir, model_overrides,
                                  spectrum_paths[0] if spectrum_paths else None)
    if vmax is not None:
        session_engine.set_vmax(vmax)
    from core.batch_fit import (extract_metadata, series_columns, series_to_dict,
                                write_results_csv)
    metas = ([extract_metadata(p.name, meta_regex) for p in spectrum_paths]
             if meta_regex else None)
    rows, entries = session_engine.fit_series(spectrum_paths, metas, chain=chain,
                                              stop_on_bad=stop_on_bad)
    if series_path is not None:
        options = {"chain": chain, "stop_on_bad": stop_on_bad,
                   "meta_source": "name", "regex": meta_regex or "",
                   "template_source": Path(template_path).name,
                   "reading": session_engine.series_reading().to_dict()}
        _write_json(series_path, series_to_dict(session_engine.last_series_template,
                                                entries, options))
    if table_path is not None:
        keys = [k for k in series_columns(rows) if not k.startswith("area_s")
                and k != "red_chi2"]
        write_results_csv(table_path, keys, [dict(r, note="") for r in rows if r.get("stats")])
    payload = {
        "template": str(template_path),
        "spectra": [str(p) for p in spectrum_paths],
        "results": rows,
    }
    if session_engine.instrument is not None:
        payload["instrument"] = session_engine.instrument.name
        for row in rows:
            row["instrument"] = session_engine.instrument.name
    if output_path is not None:
        _write_json(output_path, payload)
    return rows


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--serve", action="store_true",
                   help="Modo servidor: lee una petición JSON por línea de la "
                        "entrada estándar y escribe una respuesta JSON por línea "
                        "en la salida estándar (ver docs/servidor_cli.md). Sin "
                        "--template/--spectrum/--out.")
    p.add_argument("--template", type=Path,
                   help="Fichero .json de sesión que sirve como plantilla.")
    p.add_argument("--spectrum", type=Path, nargs="+",
                   help="Espectro(s) a ajustar: cuentas por canal (.ws5, .adt, "
                        "texto) o un fichero con su propio eje de velocidad "
                        "(velocidad–cuentas, p. ej. .fld de Moessfit; se usa tal "
                        "cual, sin doblar ni Vmax). Con varios, serie con "
                        "warm-start secuencial y un único JSON de salida.")
    p.add_argument("--out", type=Path,
                   help="Fichero .json donde escribir el resultado.")
    p.add_argument("--chain", choices=("previous", "template"), default="previous",
                   help="Serie: cada ajuste parte del anterior aceptado (previous, "
                        "por defecto) o todos de la plantilla (template).")
    p.add_argument("--stop-on-bad", action="store_true",
                   help="Serie: parar en el primer ajuste que falle o salga ✗; "
                        "los siguientes quedan pendientes.")
    p.add_argument("--meta-regex", default=None, metavar="REGEX",
                   help="Serie: metadato (temperatura, campo…) sacado del nombre, "
                        r"p. ej. '(?P<v>\d+(?:\.\d+)?)\s*K'.")
    p.add_argument("--series", type=Path, default=None, metavar="SERIE.json",
                   help="Serie: además, la serie para reabrirla en la GUI "
                        "(Herramientas → Ajuste en serie → Abrir serie...).")
    p.add_argument("--table", type=Path, default=None, metavar="TABLA.tsv",
                   help="Serie: además, la tabla de resultados (TSV) con "
                        "diagnóstico y áreas relativas.")
    p.add_argument("--vmax", type=float, default=None,
                   help="Sobrescribe vmax (mm/s) — útil si la calibración varía.")
    p.add_argument("--bootstrap", type=int, default=0, metavar="N",
                   help="Errores por remuestreo Monte Carlo con N réplicas "
                        "(solo con un espectro).")
    p.add_argument("--profile-likelihood", action="store_true",
                   help="Intervalos asimétricos 1σ/2σ por verosimilitud "
                        "perfilada (solo con un espectro).")
    p.add_argument("--isotope", choices=sorted(ISOTOPES), default=None,
                   help="Isótopo Mössbauer: 'Fe57' o 'Sn119'. Por defecto, el de la "
                        "plantilla (sin él, Fe57). Con otro isótopo, "
                        "--sextet-pattern no interviene y la Vmax tiene que venir "
                        "de una calibración hecha con su propia fuente.")
    p.add_argument("--sextet-pattern",
                   choices=sorted(set(SEXTET_PATTERNS) | set(SEXTET_PATTERN_ALIASES)),
                   default=None,
                   help="Patrón de posiciones del sexteto: 'normos' (derivado de "
                        "los momentos nucleares, como NORMOS-SITE; por defecto) o "
                        "'legacy' (el histórico de Fitbauer hasta la v5.2.4; "
                        "'alpha_fe' es su alias). Afecta al sexteto discreto, al "
                        "Hamiltoniano completo y al kernel de distribución. Una "
                        "Vmax calibrada antes de la v5.2.5 se usa con 'legacy' o, "
                        "con el patrón por defecto, multiplicada por 0.999623.")
    p.add_argument("--relax-convention", choices=("blume", "normos"), default=None,
                   help="Relajación de dos estados con poblaciones desiguales "
                        "(relax_polarization ≠ 0): 'blume' (modelo físico, con "
                        "balance detallado; por defecto) o 'normos' (lo que "
                        "calcula NORMOS-SITE con BSAT/BH0, para reproducir sus "
                        "ajustes). Solo difieren con polarización > 0.")
    p.add_argument("--intensity-convention", choices=("depth", "area"), default=None,
                   help="Razones int1/int2 entre líneas de una componente: "
                        "'depth' (profundidad, histórico) o 'area' (ÁREA, que "
                        "es lo que son físicamente las probabilidades 3:2:1 y "
                        "lo que significan D13/D23 en NORMOS). Solo difieren "
                        "si las anchuras relativas no son 1. Sin la bandera, "
                        "la de la plantilla (un .JOB de NORMOS trae 'area'; "
                        "una plantilla sin dato, 'depth').")
    p.add_argument("--strategy", dest="fit_strategy", choices=("local", "explore"),
                   default=None,
                   help="'local': un único punto de partida, los valores de la "
                        "plantilla, sin arranques desplazados al azar ni pasada "
                        "global automática (como la estrategia Local de la GUI); "
                        "si un parámetro acaba en su cota blanda (profundidad "
                        "0.30), se reajusta desde esa solución con la cota dura "
                        "y se anota en bound_releases, no como otro arranque. "
                        "'explore': multiarranque. Sin la bandera manda la "
                        "plantilla (fit_strategy) y, si no lo dice, 'explore'.")
    p.add_argument("--no-soft-bounds", action="store_true",
                   help="Sin cotas blandas: el ajuste usa desde el principio las "
                        "cotas duras (profundidad hasta 1, en vez de trabajar en "
                        "0–0.30 y soltarla si se queda pegada). Igual que "
                        "\"soft_bounds\": false en la plantilla.")
    p.add_argument("--mask", dest="fit_mask", action="append", type=_mask_range,
                   default=None, metavar="LO:HI",
                   help="Rango de velocidad (mm/s) que el ajuste no usa; se puede "
                        "repetir. Con números negativos, con «=»: --mask=-7:-4. "
                        "Sustituye a la máscara de la plantilla (fit_mask). Los "
                        "canales se fijan al empezar; la salida da cuántos quedan "
                        "fuera y χ²ᵣ con todos.")
    p.add_argument("--no-mask", action="store_true",
                   help="Ajusta con todos los canales aunque la plantilla traiga "
                        "máscara (fit_mask).")
    p.add_argument("--export-job", type=Path, default=None, metavar="FICHERO",
                   help="Escribe el modelo ajustado como fichero .JOB de "
                        "NORMOS-SITE (para comparar en NORMOS o compartir la "
                        "configuración). No ejecuta NORMOS.")
    p.add_argument("--src-frac", type=float, default=None, metavar="F",
                   help="Fracción RESONANTE de la fuente (FSO de NORMOS-SITE), "
                        "solo con el modelo de absorbente 'transmission': la "
                        "transmisión satura en 1−F en vez de en 0. Por defecto "
                        "1 (toda la radiación es resonante).")
    p.add_argument("--line-asym", type=float, default=None, metavar="A",
                   help="Asimetría de línea por interferencia (AKS de "
                        "NORMOS-SITE): el perfil se multiplica por "
                        "1 − A·(v−v0)/Γ. Por defecto 0 (línea simétrica).")
    p.add_argument("--fold", dest="fold_mode",
                   choices=("fold", "single_sweep", "two_branches"), default=None,
                   help="Plegado de las cuentas por canal (drive triangular): "
                        "'fold' (doblar; por defecto), 'single_sweep' (ya "
                        "doblado o un solo barrido: v lineal de −Vmax a +Vmax) "
                        "o 'two_branches' (espectro crudo sin doblar, cada canal "
                        "en su velocidad). Sobrescribe el de la plantilla.")
    p.add_argument("--reverse-velocity", action="store_true",
                   help="Invierte el sentido del eje de velocidad (equipos que "
                        "barren de + a −).")
    p.add_argument("--instrument", default=None, metavar="NOMBRE",
                   help="Equipo guardado (opcional): sus correcciones de lectura, "
                        "forma de onda y plegado, y para cada espectro la "
                        "calibración vigente en su fecha de medida. 'auto': el "
                        "equipo que reconoce el (primer) espectro por su nombre o "
                        "su cabecera. Incompatible con --vmax.")
    p.add_argument("--instruments-dir", type=Path, default=None, metavar="DIR",
                   help="Carpeta de la biblioteca de equipos (por defecto la de "
                        "la GUI, ~/.config/mossbauer_fe33_gui/instruments).")
    p.add_argument("--quiet", action="store_true",
                   help="No imprimir el resumen por stdout (solo código de salida).")
    return p


def _print_single_summary(args, session: dict) -> None:
    result = session.get("batch_fit_result", {})
    geo = session.get("geometry_effect") or {}
    stats = result.get("stats", {})
    chi2 = stats.get("chi2")
    red = stats.get("red_chi2")
    chi2_txt = f"{chi2:.6g}" if isinstance(chi2, (int, float)) else "?"
    red_txt = f"{red:.6g}" if isinstance(red, (int, float)) else "?"
    print(f"OK  {args.spectrum[0].name}  χ²={chi2_txt}  red_χ²={red_txt}")
    if _mask_text(stats):
        print(f"  {_mask_text(stats)}")
    for idx, a in sorted((result.get("areas") or {}).items(), key=lambda kv: int(kv[0])):
        err = f" ± {a['area_err']:.2g}" if a.get("area_err") is not None else ""
        perr = f" ± {a['pct_err']:.2g}" if a.get("pct_err") is not None else ""
        print(f"  área s{idx}: {a['area']:.5g}{err} mm/s  ({a['pct']:.4g}{perr} %)")
    cal = session.get("calibration") or {}
    if cal.get("source") == "instrument":
        if cal.get("calibration_rule") == "latest":
            cuando = "la más reciente"
        else:
            nota = {"file": " (fecha del fichero)", "name": " (fecha del nombre del fichero)"}.get(
                cal.get("measurement_date_source"), "")
            cuando = f"medida {cal['measurement_date']}{nota}"
        print(f"  equipo {cal['instrument']}: {cuando} → "
              f"calibración del {cal['calibration_date']}, "
              f"vmax = {session['model_state']['vars']['vmax']:.6g}")
    if result.get("warning"):
        print(f"  AVISO {result['warning']}")
    # Diagnóstico del ajuste (el mismo que la ventana de la GUI): veredicto y
    # las comprobaciones que fallan, con su umbral.
    diags = [d for d in result.get("diagnostics", []) if d.get("status") in ("warn", "fail")]
    if result.get("verdict"):
        print(f"  diagnóstico: {result['verdict']}"
              + (f" ({len(diags)} aviso(s))" if diags else ""))
        for d in diags:
            marca = "✗" if d["status"] == "fail" else "⚠"
            print(f"    {marca} {d['title']}: {d['value']}  [umbral: {d['threshold']}]")
    rel = geo.get("relative")
    if isinstance(rel, (int, float)) and rel:
        # Diagnóstico portado de NORMOS: modulación de la tasa de cuentas con la
        # POSICIÓN del transductor. El doblado la cancela, así que no afecta al
        # ajuste; por encima de ~1 % delata un problema de geometría.
        aviso = "  ← revisar geometría" if abs(rel) > 0.01 else ""
        print(f"  efecto geométrico = {100.0 * rel:+.3f} % de la base{aviso}")
    bs_std = session.get("bootstrap", {}).get("std", {})
    prof = session.get("profile_likelihood", {})
    for k, v in result.get("values", {}).items():
        err = result.get("errors", {}).get(k)
        err_txt = f" ± {err:.4g}" if isinstance(err, (int, float)) and err else ""
        extra = ""
        if k in bs_std:
            extra += f"  [σ_MC {bs_std[k]:.4g}]"
        if k in prof:
            # minus_1s/plus_1s son distancias positivas desde el óptimo.
            lo, hi = prof[k].get("minus_1s"), prof[k].get("plus_1s")
            if isinstance(lo, (int, float)) and isinstance(hi, (int, float)):
                extra += f"  [1σ perfil −{lo:.4g}/+{hi:.4g}]"
        print(f"  {k} = {v:.6g}{err_txt}{extra}")


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.serve:
        return serve()
    missing = [f"--{n}" for n in ("template", "spectrum", "out") if not getattr(args, n)]
    if missing:
        parser.error("faltan " + ", ".join(missing) + " (o usa --serve)")
    # El convenio de posiciones envuelve TODO el ajuste (incluido el kernel de
    # distribución y el Hamiltoniano) y se restaura al salir.
    # El patrón viaja en la plantilla/sesión (ModelState.sextet_pattern) y lo
    # aplica el ajuste; --sextet-pattern lo sobrescribe. El contexto exterior
    # cubre además lo que se evalúa fuera del ajuste (curvas de salida).
    with sextet_pattern(args.sextet_pattern or DEFAULT_SEXTET_PATTERN):
        return _run(args)


def _mask_range(text: str) -> tuple[float, float]:
    """«LO:HI» (mm/s) → (lo, hi)."""
    try:
        lo, hi = (float(x) for x in str(text).replace(",", ".").split(":"))
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"rango no válido {text!r}: se espera LO:HI, p. ej. --mask=-7:-4")
    if lo == hi:
        raise argparse.ArgumentTypeError(f"rango vacío {text!r}")
    return (min(lo, hi), max(lo, hi))


def _mask_text(stats: dict) -> str:
    """«máscara: 43 de 256 canales fuera; red_χ² con todos = 1.28» o vacío."""
    n = stats.get("n_masked")
    if not n:
        return ""
    txt = f"máscara: {int(n)} de {int(stats.get('n_channels', 0))} canales fuera"
    red_all = stats.get("red_chi2_all")
    if isinstance(red_all, (int, float)):
        txt += f"; red_χ² con todos = {red_all:.6g}"
    return txt


def _overrides_from_args(args) -> dict:
    return {"fit_mask": ([] if args.no_mask else args.fit_mask),
            "intensity_convention": args.intensity_convention,
            "relax_convention": args.relax_convention,
            "sextet_pattern": args.sextet_pattern,
            "isotope": args.isotope,
            "fold_mode": args.fold_mode,
            "reverse_velocity": args.reverse_velocity,
            "line_asym": args.line_asym,
            "src_frac": args.src_frac,
            "fit_strategy": args.fit_strategy,
            "no_soft_bounds": args.no_soft_bounds}


def serve(stdin=None, out=None) -> int:
    """Modo servidor: una petición JSON por línea → una respuesta por línea.

    La salida estándar es solo del protocolo: mientras se atiende, todo lo
    demás (avisos, ``print`` de cualquier módulo) va a la salida de errores,
    porque el descriptor 1 se redirige a la 2 y las respuestas se escriben
    por una copia guardada del original, con flush tras cada una. Termina con
    EOF o con ``{"op": "exit"}``. Ver :mod:`core.fit_service`.
    """
    import os
    import time
    t0 = time.perf_counter()
    if out is None:
        out = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8")
        sys.stdout.flush()
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    stdin = stdin if stdin is not None else sys.stdin
    # Todo lo pesado se importa antes de la primera petición: así fit_s y
    # total_s no incluyen el arranque (startup_s, en «hello»).
    import numpy as np
    if not hasattr(np, "trapezoid"):
        np.trapezoid = np.trapz  # type: ignore[attr-defined]
    import core.fit_diagnostics  # noqa: F401
    import core.fit_engine  # noqa: F401
    import core.session  # noqa: F401
    from core.constants import APP_VERSION
    from core.fit_service import fit_request, json_safe
    startup_s = time.perf_counter() - t0

    def send(resp: dict) -> None:
        out.write(json.dumps(json_safe(resp), ensure_ascii=False, allow_nan=False) + "\n")
        out.flush()

    print(f"Fitbauer {APP_VERSION} --serve: listo ({startup_s:.2f} s)", file=sys.stderr)
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError as exc:
            send({"id": None, "ok": False, "error": f"JSON no válido: {exc}"})
            continue
        op = req.get("op", "fit") if isinstance(req, dict) else "fit"
        if op == "exit":
            break
        if op == "hello":
            send({"id": req.get("id"), "ok": True, "program": "Fitbauer",
                  "version": APP_VERSION, "startup_s": startup_s})
            continue
        if op != "fit":
            send({"id": req.get("id"), "ok": False, "error": f"op desconocida: {op!r}"})
            continue
        send(fit_request(req))
    return 0


def _run(args) -> int:
    # Ninguna salida puede pisar una entrada ni otra salida: antes el
    # resultado sobreescribía la plantilla en silencio con rc=0, y --series,
    # --table y --export-job no se comprobaban.
    inputs = [p for p in (args.template, *args.spectrum) if p is not None]
    outputs = [(opt, p) for opt, p in (
        ("--out", args.out), ("--series", getattr(args, "series", None)),
        ("--table", getattr(args, "table", None)),
        ("--export-job", getattr(args, "export_job", None))) if p is not None]
    seen: dict = {}
    for opt, p in outputs:
        r = p.resolve()
        for src in inputs:
            if src.resolve() == r:
                print(f"FAIL  {opt} coincide con el fichero de entrada {src}; "
                      "elige otra ruta de salida", file=sys.stderr)
                return 2
        if r in seen:
            print(f"FAIL  {opt} y {seen[r]} escriben en el mismo fichero {p}; "
                  "elige rutas distintas", file=sys.stderr)
            return 2
        seen[r] = opt
    if args.instrument and args.vmax is not None:
        print("FAIL  --vmax y --instrument son incompatibles: con equipo, la Vmax "
              "es la de su calibración vigente en la fecha de cada medida",
              file=sys.stderr)
        return 2
    if len(args.spectrum) > 1:
        if args.bootstrap or args.profile_likelihood:
            print("FAIL  --bootstrap/--profile-likelihood solo admiten un espectro",
                  file=sys.stderr)
            return 2
        try:
            rows = fit_batch(args.template, args.spectrum, args.out, args.vmax,
                             model_overrides=_overrides_from_args(args),
                             instrument=args.instrument,
                             instruments_dir=args.instruments_dir,
                             chain=args.chain, stop_on_bad=args.stop_on_bad,
                             meta_regex=args.meta_regex, series_path=args.series,
                             table_path=args.table)
        except Exception as exc:
            print(f"FAIL  batch  {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
        n_ok = sum(1 for r in rows if r.get("status") == "ok")
        if not args.quiet:
            for r in rows:
                if r.get("status") == "ok":
                    red = r.get("stats", {}).get("red_chi2")
                    red_txt = f"{red:.6g}" if isinstance(red, (int, float)) else "?"
                    cal = r.get("calibration") or {}
                    cal_txt = (f"  cal. {cal['date']} (medida {cal['measured']})"
                               if cal.get("date") else "")
                    mark = {"ok": "✓", "warn": "⚠", "fail": "✗"}.get(r.get("verdict"), "")
                    print(f"OK    {r['file']}  red_χ²={red_txt}  {mark}{cal_txt}")
                    if _mask_text(r.get("stats", {})):
                        print(f"      {_mask_text(r.get('stats', {}))}")
                    if r.get("warning"):
                        print(f"      AVISO {r['warning']}")
                    for d in r.get("diagnostics") or []:
                        if d.get("status") in ("warn", "fail"):
                            m = "✗" if d["status"] == "fail" else "⚠"
                            print(f"      {m} {d['title']}: {d['value']}")
                elif r.get("status") == "pending":
                    print(f"--    {r['file']}  (pendiente: serie parada)")
                else:
                    print(f"FAIL  {r['file']}  {r.get('error', '?')}")
            if rows and rows[0].get("instrument"):
                print(f"Equipo: {rows[0]['instrument']}")
            print(f"Serie: {n_ok}/{len(rows)} ajustes correctos → {args.out}")
        return 0 if n_ok == len(rows) else 1
    try:
        session = fit_spectrum(args.template, args.spectrum[0], args.out, args.vmax,
                               bootstrap_n=args.bootstrap,
                               profile=args.profile_likelihood,
                               model_overrides=_overrides_from_args(args),
                               instrument=args.instrument,
                               instruments_dir=args.instruments_dir)
    except Exception as exc:
        print(f"FAIL  {args.spectrum[0].name}  {type(exc).__name__}: {exc}",
              file=sys.stderr)
        return 1
    if not args.quiet:
        _print_single_summary(args, session)
    if args.export_job is not None:
        from core.normos_job import model_state_to_job
        estado = session.get("model_state", {})
        try:
            job = model_state_to_job(
                estado, stem=args.export_job.stem[:8].upper() or "FITBAUER",
                titles=("Exportado de Fitbauer", args.spectrum[0].name[:70]))
        except ValueError as exc:       # otro isótopo que el ⁵⁷Fe
            print(f"FAIL  --export-job: {exc}", file=sys.stderr)
            return 1
        args.export_job.parent.mkdir(parents=True, exist_ok=True)
        args.export_job.write_text(job, encoding="ascii", errors="replace")
        if not args.quiet:
            print(f"  .JOB de NORMOS escrito en {args.export_job}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
