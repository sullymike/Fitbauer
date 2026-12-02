#!/usr/bin/env python3
"""¿Hacen falta las cotas blandas? Mismo ajuste con y sin ellas.

Dos bloques:

1. **Banco NORMOS** (versión v1, con ruido): cada caso se reajusta dos veces
   con el protocolo del banco (``runner.fit_case``: arranque perturbado,
   multiarranque y escalados), una con cotas blandas (lo de siempre) y otra
   sin ellas (``soft_bounds=False``). Es el que justificó la cota blanda
   (D1_n05: χ²ᵣ 0.05 → 0.91 con la cota dura de 1 desde el principio).
2. **Profundos sintéticos**: el banco casi no tiene profundidades > 0.30, que
   es donde actúa la liberación. Dobletes y sextetes, solos y solapados, con
   profundidades 0.35–0.60, ruido de Poisson y arranque por debajo de 0.30,
   en estrategia local y en exploración.

Salida (en ``--out``, por defecto ``validacion/cotas_blandas/``):
``banco.csv``, ``profundos.csv`` y ``RESUMEN.md``.

  .venv/bin/python validacion/generador/compara_cotas_blandas.py [--jobs 6]
      [--series D1,D4] [--casos D1_n05] [--solo banco|profundos]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

GEN = Path(__file__).resolve().parent
sys.path.insert(0, str(GEN))
ROOT = GEN.parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np  # noqa: E402

MODULOS = ("serie_S0_convenciones", "series_AB", "series_CG", "series_HI",
           "series_M", "series_N", "series_ext", "serie_V", "series_KL")


# ── 1. Banco NORMOS ──────────────────────────────────────────────────────────

def casos_del_banco(series: set[str] | None):
    """(serie, Case) de los casos discretos ya ajustados en v1."""
    import importlib
    from runner import Case
    from normos_lib import VALID_ROOT
    vistos, out = set(), []
    for nombre in MODULOS:
        mod = importlib.import_module(nombre)
        listas = []
        for val in vars(mod).values():
            if isinstance(val, dict):
                listas += [v for v in val.values() if isinstance(v, list)]
            elif isinstance(val, list):
                listas.append(val)
        for lst in listas:
            for c in lst:
                if not isinstance(c, Case) or c.cid in vistos:
                    continue
                for cdir in VALID_ROOT.glob(f"*/{c.cid}"):
                    serie = cdir.parent.name
                    if series and serie not in series:
                        continue
                    # Solo los que el banco ajustó con fit_case (discretos).
                    if (cdir / "v1.dat").exists() and (cdir / "fitbauer_v1.json").exists():
                        vistos.add(c.cid)
                        out.append((serie, c))
                    break
    return out


def _un_ajuste(serie, case, blandas: bool) -> dict:
    import copy
    import runner
    from normos_lib import VALID_ROOT
    c = copy.deepcopy(case)
    em = dict(c.fit_kwargs.get("extra_model") or {})
    em["soft_bounds"] = blandas
    c.fit_kwargs = {**c.fit_kwargs, "extra_model": em}
    etiqueta = f"cb_{'con' if blandas else 'sin'}"
    t0 = time.time()
    rows = runner.fit_case(serie, c, version=etiqueta, data_version="v1")
    tmp = VALID_ROOT / serie / case.cid / f"fitbauer_{etiqueta}.json"
    res = {}
    if tmp.exists():
        res = json.loads(tmp.read_text(encoding="utf-8"))
        tmp.unlink()
    zs = [abs(float(r["z"])) for r in rows if r.get("z")]
    chi = res.get("stats", {}).get("red_chi2")
    return {"chi2red": chi, "max_z": max(zs) if zs else None,
            "n_z3": sum(z > 3 for z in zs), "convergido": bool(res.get("converged")),
            "liberados": "+".join(res.get("bound_releases", []) or []),
            "valores": res.get("values", {}), "t": time.time() - t0}


def compara_caso(serie, case) -> dict:
    con = _un_ajuste(serie, case, True)
    sin = _un_ajuste(serie, case, False)
    dif = max((abs(con["valores"][k] - sin["valores"][k])
               for k in con["valores"] if k in sin["valores"]), default=0.0)
    deep = max((float(c.get("dep", 0)) for c in case.comps), default=0.0)
    return {"serie": serie, "caso": case.cid,
            "chi2_con": con["chi2red"], "chi2_sin": sin["chi2red"],
            "maxz_con": con["max_z"], "maxz_sin": sin["max_z"],
            "nz3_con": con["n_z3"], "nz3_sin": sin["n_z3"],
            "conv_con": con["convergido"], "conv_sin": sin["convergido"],
            "liberados_con": con["liberados"], "max_dif_param": dif,
            "dep_max_verdad": deep, "t_con": con["t"], "t_sin": sin["t"]}


# ── 2. Profundos sintéticos ──────────────────────────────────────────────────

PROFUNDOS = [
    # (id, componentes [(tipo, δ, ΔEQ, BHF, Γ, depth)]). Intensidades 1 en
    # dobletes y singletes (depth = altura de línea) y 3:2:1 en sextetes (la
    # línea exterior mide 3·depth: un sextete con depth > 0.30 pasaría del 90 %
    # de absorción, así que los sextetes van finos y lo profundo son dobletes).
    ("dob_035", [("Doblete", 0.35, 0.80, 0, 0.28, 0.35)]),
    ("dob_050", [("Doblete", 0.35, 0.80, 0, 0.28, 0.50)]),
    ("dob_060", [("Doblete", 1.10, 2.60, 0, 0.30, 0.60)]),
    ("sing_045", [("Singlete", -0.10, 0, 0, 0.30, 0.45)]),
    ("2dob_sep", [("Doblete", 0.35, 0.80, 0, 0.28, 0.45), ("Doblete", 1.10, 2.60, 0, 0.30, 0.35)]),
    ("2dob_solap", [("Doblete", 0.35, 0.60, 0, 0.30, 0.35), ("Doblete", 0.40, 1.05, 0, 0.30, 0.32)]),
    ("2dob_prof+fino", [("Doblete", 0.35, 0.70, 0, 0.30, 0.45), ("Doblete", 1.05, 2.40, 0, 0.30, 0.06)]),
    ("dob+sing", [("Doblete", 0.35, 0.80, 0, 0.30, 0.40), ("Singlete", 0.05, 0, 0, 0.30, 0.20)]),
    ("sext+dob", [("Sextete", 0.37, -0.20, 51.5, 0.28, 0.10), ("Doblete", 0.35, 0.70, 0, 0.30, 0.40)]),
    ("2sext+dob", [("Sextete", 0.28, -0.02, 49.0, 0.28, 0.08), ("Sextete", 0.66, 0.0, 46.0, 0.34, 0.10),
                   ("Doblete", 1.10, 2.60, 0, 0.30, 0.38)]),
]


def _profundo(args) -> list[dict]:
    pid, comps, rep = args
    import dataclasses
    from core.fit_engine import fit_discrete, model_from_values
    from core.session import ModelState
    n = len(comps)
    ms = ModelState.defaults(n)
    vmax = 11.0 if any(c[0] == "Sextete" for c in comps) else 4.0
    for i, (kind, d, q, b, g, dep) in enumerate(comps, 1):
        ms.sextet_enabled[i] = True
        ms.component_kind[i] = kind
        ms.intensity_mode[i] = "free"
        ms.vars.update({f"s{i}_delta": d, f"s{i}_quad": q, f"s{i}_gamma1": g,
                        f"s{i}_depth": dep})
        if kind != "Sextete":
            ms.vars.update({f"s{i}_int1": 1.0, f"s{i}_int2": 1.0})
        if kind == "Sextete":
            ms.vars[f"s{i}_bhf"] = b
            ms.fixed[f"s{i}_bhf"] = False
            ms.fixed[f"s{i}_int1"] = ms.fixed[f"s{i}_int2"] = True   # 3:2:1
        ms.fixed[f"s{i}_quad"] = False
    v = np.linspace(-vmax, vmax, 512)
    st = ms.build_fit_state(velocity=v, y_data=np.ones(v.size), sigma_data=np.ones(v.size),
                            counts=None, norm_factor=1.0)
    y = model_from_values(v, st.values, st.components, st.constraints, bounds=st.bounds)
    rng = np.random.default_rng(1000 + rep)
    base = 2e6
    cuentas = rng.poisson(base * y).astype(float)
    y_obs, sig = cuentas / base, np.sqrt(np.maximum(cuentas, 1.0)) / base
    verdad = dict(st.values)
    start = dict(st.values)
    for i, (kind, d, q, b, g, dep) in enumerate(comps, 1):
        # Arranque por debajo de la cota blanda (como quien parte de 0.1–0.2).
        start[f"s{i}_depth"] = min(0.20, 0.6 * dep) * (1 + 0.1 * rng.uniform(-1, 1))
        start[f"s{i}_gamma1"] = g * (1 + 0.15 * rng.uniform(-1, 1))
        start[f"s{i}_delta"] = d + 0.05 * rng.uniform(-1, 1)
        start[f"s{i}_quad"] = q + 0.05 * rng.uniform(-1, 1)
        if kind == "Sextete":
            start[f"s{i}_bhf"] = b + 0.5 * rng.uniform(-1, 1)
    base_st = dataclasses.replace(st, y_data=y_obs, sigma_data=sig, values=start)
    out = []
    for estrategia in ("local", "explore"):
        r = {}
        for blandas in (True, False):
            s2 = dataclasses.replace(base_st, fit_strategy=estrategia,
                                     multistart_n=8 if estrategia == "explore" else 0)
            if not blandas:
                s2 = dataclasses.replace(s2, soft_bounds={})
            t0 = time.time()
            res = fit_discrete(s2)
            err = max(abs(res.values[f"s{i}_depth"] - verdad[f"s{i}_depth"]) /
                      max(res.errors.get(f"s{i}_depth", np.nan), 1e-12) for i in range(1, n + 1))
            r[blandas] = (res, err, time.time() - t0)
        (rc, zc, tc), (rs, zs, ts) = r[True], r[False]
        dif = max(abs(rc.values[k] - rs.values[k]) for k in rc.free_keys)
        out.append({"caso": pid, "rep": rep, "estrategia": estrategia,
                    "chi2_con": rc.stats.get("red_chi2"), "chi2_sin": rs.stats.get("red_chi2"),
                    "zdepth_con": zc, "zdepth_sin": zs,
                    "liberados_con": "+".join(rc.bound_releases),
                    "n_starts_con": rc.n_starts, "n_starts_sin": rs.n_starts,
                    "max_dif_param": dif, "t_con": tc, "t_sin": ts})
    return out


# ── Resumen ──────────────────────────────────────────────────────────────────

def _f(x, fmt=".3f"):
    return "—" if x in (None, "") else format(float(x), fmt)


def resumen(out: Path, banco: list[dict], prof: list[dict]) -> str:
    L = ["# Cotas blandas: con y sin", "",
         f"Generado por `validacion/generador/compara_cotas_blandas.py` el {time.strftime('%Y-%m-%d %H:%M')}.", ""]
    UMBRAL = 0.02   # diferencia relativa de χ²ᵣ que cuenta como «distinto»
    if banco:
        peor = [r for r in banco if r["chi2_con"] and r["chi2_sin"]
                and r["chi2_sin"] > r["chi2_con"] * (1 + UMBRAL)]
        mejor = [r for r in banco if r["chi2_con"] and r["chi2_sin"]
                 and r["chi2_con"] > r["chi2_sin"] * (1 + UMBRAL)]
        lib = [r for r in banco if r["liberados_con"]]
        L += ["## Banco NORMOS (v1)", "",
              f"- Casos: {len(banco)}. Con liberación (con cotas blandas): {len(lib)}.",
              f"- Sin cotas blandas, χ²ᵣ peor (> {UMBRAL:.0%}): **{len(peor)}**; mejor: **{len(mejor)}**; "
              f"igual: {len(banco) - len(peor) - len(mejor)}.",
              f"- Tiempo total: con {sum(r['t_con'] for r in banco)/60:.0f} min, "
              f"sin {sum(r['t_sin'] for r in banco)/60:.0f} min.", ""]
        dist = sorted(peor + mejor, key=lambda r: -abs((r["chi2_sin"] or 0) - (r["chi2_con"] or 0)))
        if dist:
            L += ["| serie | caso | χ²ᵣ con | χ²ᵣ sin | máx\\|z\\| con | máx\\|z\\| sin | liberados |",
                  "|---|---|---|---|---|---|---|"]
            for r in dist[:40]:
                L.append(f"| {r['serie']} | {r['caso']} | {_f(r['chi2_con'])} | {_f(r['chi2_sin'])} | "
                         f"{_f(r['maxz_con'], '.1f')} | {_f(r['maxz_sin'], '.1f')} | {r['liberados_con'] or '—'} |")
            L.append("")
        d1 = [r for r in banco if r["caso"] == "D1_n05"]
        if d1:
            r = d1[0]
            L += [f"D1_n05 (el caso que motivó la cota): χ²ᵣ con {_f(r['chi2_con'])}, sin {_f(r['chi2_sin'])}.", ""]
    if prof:
        L += ["## Profundos sintéticos (profundidad 0.30–0.60, arranque por debajo de 0.30)", "",
              "| caso | estrategia | reps | χ²ᵣ con (media) | χ²ᵣ sin (media) | sin peor | sin mejor | "
              "máx dif. parámetro | liberaciones |",
              "|---|---|---|---|---|---|---|---|---|"]
        claves = sorted({(r["caso"], r["estrategia"]) for r in prof}, key=lambda k: (k[0], k[1]))
        for caso, est in claves:
            rs = [r for r in prof if r["caso"] == caso and r["estrategia"] == est]
            peor = sum(r["chi2_sin"] > r["chi2_con"] * (1 + UMBRAL) for r in rs)
            mejor = sum(r["chi2_con"] > r["chi2_sin"] * (1 + UMBRAL) for r in rs)
            L.append(f"| {caso} | {est} | {len(rs)} | {np.mean([r['chi2_con'] for r in rs]):.3f} | "
                     f"{np.mean([r['chi2_sin'] for r in rs]):.3f} | {peor} | {mejor} | "
                     f"{max(r['max_dif_param'] for r in rs):.3g} | "
                     f"{sum(bool(r['liberados_con']) for r in rs)} |")
        L.append("")
    txt = "\n".join(L)
    (out / "RESUMEN.md").write_text(txt, encoding="utf-8")
    return txt


def _csv(path: Path, rows: list[dict]):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--series", default="", help="Series del banco, separadas por comas (todas si vacío)")
    ap.add_argument("--casos", default="", help="Casos sueltos del banco, separados por comas (p. ej. D1_n05)")
    ap.add_argument("--solo", choices=("banco", "profundos"), default=None)
    ap.add_argument("--reps", type=int, default=5, help="Réplicas de ruido de cada profundo")
    ap.add_argument("--out", type=Path, default=ROOT / "validacion" / "cotas_blandas")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    banco, prof = [], []
    with ProcessPoolExecutor(a.jobs) as ex:
        if a.solo != "banco":
            futs = [ex.submit(_profundo, (pid, comps, rep))
                    for pid, comps in PROFUNDOS for rep in range(a.reps)]
            for i, f in enumerate(as_completed(futs), 1):
                prof += f.result()
                print(f"[profundos] {i}/{len(futs)}", flush=True)
            _csv(a.out / "profundos.csv", sorted(prof, key=lambda r: (r["caso"], r["rep"], r["estrategia"])))
        if a.solo != "profundos":
            series = {s for s in a.series.split(",") if s} or None
            casos = casos_del_banco(series)
            if a.casos:
                quiero = {c for c in a.casos.split(",") if c}
                casos = [(s_, c) for s_, c in casos if c.cid in quiero]
            print(f"[banco] {len(casos)} casos", flush=True)
            futs = {ex.submit(compara_caso, s, c): c.cid for s, c in casos}
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    banco.append(f.result())
                except Exception as exc:   # un caso roto no para el resto
                    print(f"[banco] {futs[f]}: {type(exc).__name__}: {exc}", flush=True)
                if i % 10 == 0 or i == len(futs):
                    print(f"[banco] {i}/{len(futs)}", flush=True)
                    _csv(a.out / "banco.csv", sorted(banco, key=lambda r: (r["serie"], r["caso"])))
    print(resumen(a.out, banco, prof))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
