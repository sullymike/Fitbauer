# The CLI as a server (`--serve`)

*Español: [servidor_cli.md](servidor_cli.md).*

`mossbauer_fit_cli.py --serve` starts Fitbauer **once** and handles fits one at a
time: it reads one JSON request per line on standard input and writes one JSON
response per line on standard output. It is meant for programs that fit many
spectra, each from its own starting point, and want the full result of each
without paying Python's start-up every time (e.g. a cross-program benchmark).

| | One process per spectrum | `--serve` |
|---|---|---|
| Start-up (Python + Fitbauer) | ~0.7 s per spectrum | ~0.3 s, once |
| Simple local fit (α-Fe) | ~1.5 s in total | ~0.04 s per request (fit ~0.006 s) |
| Files per case | template, spectrum and result | none |

The fit is **the same** in both modes: they share the options, the loading, the
engine and the result block (`core/fit_service.py`), and tests check that they
agree bit for bit.

## Start and stop

```bash
python mossbauer_fit_cli.py --serve
```

- On start-up it writes `Fitbauer 6.0.0 --serve: listo (0.27 s)` to **standard error**.
- It ends at end of input (EOF, closing its stdin) or on the line `{"op": "exit"}`.
- **Standard output carries only the protocol**: one JSON line per request,
  flushed immediately. Any other message goes to standard error.

## Request

One line holding a JSON object. Three operations (`op`):

- `{"op": "hello"}` → version and start-up time:
  `{"id": null, "ok": true, "program": "Fitbauer", "version": "6.0.0", "startup_s": 0.27}`.
- `{"op": "exit"}` → ends, no response.
- `"fit"`, the default (`op` can be omitted):

```json
{"id": "OMBD7-000003",
 "template": {"model_state": {"vars": {...}, "fixed": {...}, "sextet_enabled": {...}, ...}},
 "counts": [100804, 100294, ...],
 "vmax": 3.984375,
 "fold": "single_sweep",
 "sextet_pattern": "normos",
 "intensity_convention": "area",
 "strategy": "local",
 "soft_bounds": false}
```

| Key | Required | Meaning |
|---|---|---|
| `id` | no | Echoed back in the response (any JSON value). |
| `template` | yes | A Fitbauer session (its `model_state` is used) or the `model_state` itself. Same format as `--template` (see `session_format.md`). |
| `counts` | yes | Counts per channel, **unfolded**, in acquisition order (≥ 8 channels, finite). With `velocity`, the intensity of each point. |
| `vmax` | no | Vmax in mm/s; without it, the template's. Not allowed with `velocity`. |
| `velocity` | no | Own velocity axis (mm/s), one value per point of `counts`, e.g. a spectrum already folded with a sine drive (non-uniform axis). Used as is: no folding, no Vmax or centre (`fit_velocity`/`fit_center` are ignored), and the points are sorted by velocity. |
| `sigma` | no | Only with `velocity`: σ of each point; without it, √counts. |
| `include_session` | no | `true`: adds the full session (`session`), like the normal mode's file. |
| `geometry_diagnostics` | no | `true`: adds the geometry effect (`geometry_effect`). Not computed by default. |

Model options are **the CLI flags**, with the same precedence (the request
overrides the template) and the same values. When absent, the template decides.

| Key | CLI flag | Values |
|---|---|---|
| `fold` | `--fold` | `fold`, `single_sweep`, `two_branches` |
| `reverse_velocity` | `--reverse-velocity` | `true` / `false` |
| `sextet_pattern` | `--sextet-pattern` | `normos`, `legacy` (alias `alpha_fe`) |
| `isotope` | `--isotope` | `Fe57`, `Sn119` |
| `intensity_convention` | `--intensity-convention` | `depth`, `area` |
| `relax_convention` | `--relax-convention` | `blume`, `normos` |
| `strategy` | `--strategy` | `local` (a single starting point), `explore` (multistart) |
| `soft_bounds` | `--no-soft-bounds` | `true` / `false` |
| `line_asym` | `--line-asym` | number (fixed) |
| `src_frac` | `--src-frac` | number (fixed) |

An unknown key (a typo such as `"stratgy"`) or a value that is not allowed is an
**error for that request**: it is never silently fitted with the template's value.

## Response

```json
{"id": "OMBD7-000003", "ok": true,
 "counts": [100804.0, 100294.0, ...],
 "batch_fit_result": {
   "values": {...}, "errors": {...}, "areas": {"1": {...}}, "stats": {...},
   "free_keys": [...], "verdict": "ok", "diagnostics": [...],
   "bound_releases": [], "best_start": {"label": "local", "n": 1}},
 "timing": {"fit_s": 0.0060, "total_s": 0.037}}
```

- `counts`: the counts as Fitbauer read them, to check they are the ones sent.
  With `velocity` they are sorted by velocity, and the response also carries
  `velocity` in that order.
- `batch_fit_result`: the same as the section of that name in the normal mode's
  file. In `stats`: `chi2`, `red_chi2`, `n_starts` (starting points),
  `bound_releases` (how many parameters were released from their soft bound)…
  The `bound_releases` list says which: a parameter that ended at its soft bound
  (depth 0.30) is refitted from there with the hard bound; that is not another
  starting point. `best_start` says which start the solution comes from.
- `areas`: the area of each component, by index: `area` (mm/s, on the
  normalised baseline) and `pct` (%), with `area_err` and `pct_err`
  propagated with the covariance of the fit (`pct_err` is `null` with a single
  component). `notes`: what an option of the request changed in the template
  (e.g. `strategy: explore` on a template without starts).
- `timing.fit_s`: the fit only (`time.perf_counter()`); `timing.total_s`: the
  whole request (reading the template, loading, fitting, building the response).
  Start-up is in neither: it is `startup_s` in `hello`.
- Non-finite numbers (an undefined error) are written as `null`: the output is
  strict JSON. All others are written with every digit (the same `float` when
  read back).

If something fails, the response is `{"id": ..., "ok": false, "error": "...", "timing": {...}}`
and the process **keeps** serving the next request. A line that is not JSON
gives `{"id": null, "ok": false, "error": "JSON no válido: ..."}`.

## Each fit is independent

- A new session per request: no values, bounds or series carry over.
- The sextet pattern and the intensity and relaxation conventions are set for the
  request and restored afterwards; so is the line profile.
- Randomly displaced starts use a fixed seed.

Test: the same spectrum fitted alone and after 50 fits with other options gives
a bit-for-bit identical result (`tests/test_cli_serve.py`).

## Example client (Python)

```python
import json, subprocess

p = subprocess.Popen(["python", "mossbauer_fit_cli.py", "--serve"],
                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                     cwd="/path/to/Fitbauer")

def fit(request: dict) -> dict:
    p.stdin.write(json.dumps(request) + "\n")
    p.stdin.flush()
    return json.loads(p.stdout.readline())

print(fit({"op": "hello"}))
r = fit({"id": "case-1", "template": template, "counts": counts,
         "vmax": 3.984375, "fold": "single_sweep", "strategy": "local"})
if r["ok"]:
    print(r["batch_fit_result"]["values"], r["timing"])
p.stdin.write('{"op": "exit"}\n'); p.stdin.flush(); p.wait()
```

- **Time limit.** A fit cannot be interrupted from inside. If one exceeds the
  limit, the client kills the process and starts another for the next case.
- **stderr.** If the client does not read standard error, send it to a file or
  to `DEVNULL`: a full pipe can block the process.
- **Cross-check.** The one-process-per-spectrum mode still exists and gives the
  same results; use it to check the adapter.
