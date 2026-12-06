# Batch fit (series)

Modules: `core/batch_fit.py` (pure core) · `core/fit_diagnostics.py`
(`check_series`) · `core.session.HeadlessSession.fit_series` (no interface) ·
`gui/series_window.py` (window) · `gui/series_report.py` (PDF report) ·
`mossbauer_fit_cli.py` (command line).

---

## Motivation

A typical experimental series measures the **same material at several
temperatures**, or several samples from a family, and one wants the trend of a
parameter (BHF, ΔEQ, δ, area) against an external variable (temperature, field,
time, composition). Fitting each spectrum from scratch is slow and prone to
local-minimum jumps between neighbouring spectra. **Warm-start** batch fitting uses
the fitted parameters of one spectrum as the starting point of the next.

The risk is the opposite one: a bad fit in the middle of the series is carried on
to the following ones. That is why the series **shows each fit with its
diagnostics** and lets you correct it and continue from there.

---

## The window (Tools → Batch fit (series)…)

It is not modal: the main window keeps working meanwhile.

1. **Files.** "Add files…", "Add folder…" or drag them in. They are fitted in the
   order of the table ("Sort": by name, by metadata or reverse; ↑ ↓ by hand). The
   **metadata** (axis of the plots) comes from the name through a pattern
   (`extract_metadata`), from the measurement date, or is typed with a double click.
2. **Starting point.** The template is the model of the main window ("Use the
   window's model"). It also fixes **how the files are read** (`SeriesReading`,
   below). Each fit starts from the previous accepted one (the usual choice) or all
   from the template.
3. **Fit.** "Fit step by step" fits one, shows it and waits ("Accept and
   continue", "Touch up in the window", "Discard and continue"). "Fit all in a row"
   does them all; "Stop if a fit goes wrong" stops at the first one with a ✗
   verdict. The window does not freeze: the iteration and the current model are
   shown, and "Stop" also cuts the fit in progress (that file stays pending).

Tabs: **Fit** (spectrum, subspectra, residual, diagnostics and parameter table),
**All** (grid, cascade or, in distribution mode, all the P(x)) and **Evolution**
(the ticked quantities against the metadata or the order; orange = with warnings,
red = bad; click a point to go to that fit).

Touching up: "Open in the window" loads that file with its fit into the main
window; after changing it, "Fit again from the window" refits it and the following
files start from it. Right-click in the table: refit that file or from it to the
end, discard or recover, and **"New template from here"**.

Saving: "Save series…" (JSON, `series_to_dict`) reopens it as it was with "Open
series…"; "Save table…" writes the TSV (`write_results_csv`); "PDF report…"
(`gui/series_report.py`) gathers a cover with the table, the cascade, the evolution
with its values and one page per fitted file. When quitting the program with unsaved
series fits, you are offered to save it.

**Distributions.** If the main window is in 1D distribution mode (with or without
sharp components), each file is fitted right there with the template's settings and
its curves and P(x) are stored. The evolution ticks the mean and width of P and the
areas by default. 2D distributions do not support series yet.

---

## The core (`core/batch_fit.py`)

### Fixed reading: `SeriesReading`

Each file used to be read with whatever was **at that moment** in the main window:
opening another spectrum there halfway through the series changed how the following
ones were prepared. Now the series carries its own reading, taken with the template:
reading corrections (`import_hints`), instrument, waveform, folding, direction,
Vmax, edge trimming and sextet pattern.

- `read_series_spectrum(path, reading)` reads the file (counts per channel required).
- `series_calibration(path, imported, reading, library)`: if the reading has an
  instrument, the Vmax is that of **its calibration in force on the measurement
  date** of that file (and the row records which calibration was used); otherwise,
  the reading's Vmax.
- `prepare_series_spectrum(path, reading, library)` → `(vmax, calibration,
  prepared)`: folding, normalisation and velocity axis, with the same
  `core.spectrum_loading.prepare_spectrum` as the window.

The **folding centre** is never inherited: each spectrum finds its own.

### Where each file starts: `series_start`

```python
from core.batch_fit import series_start, CHAIN_PREVIOUS

model, origin, j = series_start(i, template, entries, CHAIN_PREVIOUS)
# origin: "previous" (starts from file j), "template" or "new_template"
```

With `CHAIN_PREVIOUS` it starts from the last **accepted** fit (components, fixed
flags and values: if one was touched up in the window, the following ones continue
from it); if there is none, from the template. An entry can carry `new_template`
("New template from here"): from it on, that is the template, and the previous
accepted fit is only searched back to that boundary, so as not to inherit the old
model (a collapsing sextet, a phase that appears).

### Fitting one file: `fit_series_spectrum`

```python
result, fitted_model = fit_series_spectrum(
    model, velocity=v, y_data=y, sigma_data=s, counts=c, vmax=vmax,
    progress_cb=cb, previous=previous_result(i, entries))
```

The result carries values, errors, statistics, free parameters, the **reliability
diagnostics** (the same as in the main window, ✓/⚠/✗) and the **relative areas**
with their errors. `progress_cb` receives the iteration and the current values; if
it raises, the fit is cut (that is how "Stop" works).

### Warnings of change along the series: `check_series`

With `previous` (result of the previous accepted fit), the diagnostics add warnings
(`core/fit_diagnostics.py`, ⚠ only; what to do is up to whoever fits):

| Warning | Threshold |
|---|---|
| `series_area`: a component with almost no area | < `SERIES_AREA_MIN` = 3 % |
| `series_bhf`: a sextet's field drops from the previous one | > `SERIES_BHF_DROP` = 20 % |
| `series_chi2`: the χ²ᵣ jumps | > 1.5 × the previous one and +0.3 |

---

## Without the interface: `HeadlessSession.fit_series`

```python
from core.session import HeadlessSession, ModelState

session = HeadlessSession(ModelState.defaults())
session.load_ws5("spectrum_300K.ws5")          # first spectrum: reading and base model
session.apply_template_model_state(template)   # optional: component template

files = ["spectrum_300K.ws5", "spectrum_200K.ws5", "spectrum_80K.ws5"]
rows, entries = session.fit_series(files, metadata_list=[300.0, 200.0, 80.0],
                                   chain="previous", stop_on_bad=False)
```

It is the same path as the window. Each row of `rows` carries `file`, `metadata`,
`status`, `values`, `errors`, `stats`, `verdict`, `diagnostics` and `areas`; with
`stop_on_bad=True` the series stops at the first failure or ✗ and the rest stay
`pending`. `entries` is passed to `series_to_dict` to save the series and reopen it
in the GUI. `batch_fit_sequential(files, metadata_list)` is kept and delegates to
`fit_series`.

The command line does the same with several spectra:

```bash
python mossbauer_fit_cli.py --template T.json \
    --spectrum series_*.adt --meta-regex '(?P<v>\d+)\s*K' \
    --chain previous --stop-on-bad \
    --out series.batch.json --series series.json --table series.tsv
```

`--series` writes the series to open it in the window ("Open series…") and review
it there; `--table`, the same TSV as "Save table…". The console summarises each
file with ✓/⚠/✗ and its warnings.

`--strategy local` runs a single fit per file from its starting point, with no
randomly displaced starts and no automatic global pass (the window's *Local*
strategy). If a parameter ends up at its soft bound (depth, at 0.30), it is
refitted from that solution with the hard bound: that is not another start, so it
does not count in `n_starts`; it is listed in `bound_releases` (the parameters,
and their number in `stats`). `--no-soft-bounds` (or `"soft_bounds": false` in the
template) turns the soft bounds off: the hard bound from the start; `--strategy explore`, the multistart. Without the flag the template
decides (`fit_strategy`), and `explore` if it does not say. If `explore` is
requested and the template does not allow exploring (`multistart_n: 0` or
`auto_global: false`), the program's starts and global pass are used and a
`NOTA` says so (also in `notes` of the output).

`--mask=LO:HI` (repeatable; with "=" for negative numbers: `--mask=-7:-4`)
excludes that velocity range (mm/s) from the fit of every file, like *Fit › Mark
mask* in the window; it replaces the template's `fit_mask`, and `--no-mask`
cancels it. The channels are fixed at the start of each fit; the console says
how many are left out and χ²ᵣ with all of them (`n_masked`, `red_chi2_all` in
`stats`).

---

## Utilities

### Metadata from the name (`extract_metadata`)

```python
from core.batch_fit import extract_metadata

extract_metadata("sample_80K.ws5", r"(\d+)K")       # → 80.0
extract_metadata("Fe2O3_300.adt", r"_(?P<v>\d+)")   # → 300.0
```

- If the pattern has a named group `(?P<v>...)` it is used; otherwise the first
  capturing group; with no groups, the whole match.
- The value is returned as `float` when convertible, otherwise as `str`.
- Returns `None` if there is no match or the pattern is invalid.

### Results table (`write_results_csv`, `series_columns`)

TSV with **one row per spectrum**: `file`, `metadata`, `status`, `chi2`,
`red_chi2`, and `<key>` / `<key>_err` for each quantity. `series_columns(rows)`
gives the quantities that can be followed, in a stable order: χ²ᵣ, relative areas
(`area_s<n>`, if there is more than one component), globals in the order they
appear, then each component in panel order. `series_value(row, key)` gives the
(value, error) pair of any of them.

### Trend data (`collect_trend_data`)

```python
from core.batch_fit import collect_trend_data

trend = collect_trend_data(rows, ["s1_bhf"])
# trend["s1_bhf"] = [(80.0, 51.2, 0.3), (200.0, 49.8, 0.4), (300.0, 47.1, 0.5)]
#                    (metadata, value, error), sorted by metadata
```

Only rows with `status == "ok"` and numeric metadata.

### Series file (`series_to_dict` / `series_from_dict`)

JSON with `format = "fitbauer-series"`: the template, the options (chaining,
reading, mode) and, per file, path, metadata, note, status, fitted model, result,
calibration used, `new_template`, where it started from (`start_from`) and, for
distributions, `kind` and `payload` (curves and P(x)).

---

## Practical notes

- File order matters: sort them by the external variable, starting where the model
  is clearest (e.g. from the highest to the lowest hyperfine field), so that the
  warm-start is smooth.
- Fit the first one well (or use a template) before launching the series: "Open the
  first one in the window", fit it there and "Use the window's model".
- If the spectrum really changes along the series, do not force the old model: "New
  template from here".
- All of `core/batch_fit.py` is pure (no Qt): it is tested and run without a display
  (`tests/test_series_fit.py`, `tests/test_cli_extended.py`).
