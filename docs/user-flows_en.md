# User flows

The usual journeys through Fitbauer's window (v6). The menu bar follows the steps
of the work: **File · Data · Model · Fit · Results · Tools · View · Help**. The
full treatment, with screenshots, is in the
[user manual](https://github.com/sullymike/Fitbauer/blob/main/docs/manual_en/main.pdf).

*Español: [user-flows.md](user-flows.md).*

## 1. Guided fit (first time)

**View › Guided mode** opens a tab in the left column that walks through a
discrete fit in six steps:

1. **Calibration:** the α-Fe spectrum of the same instrument sets Vmax and the
   origin of δ. With a registered instrument it is chosen automatically.
2. **Spectrum:** open the measured file.
3. **Components:** detection from the absorption minima, with the closest
   reference phase.
4. **Fit**, then *Look for what's missing* (auto-fit the residual).
5. **Is it reliable?:** the diagnosis in plain language, with a fix button for
   each warning.
6. **Result:** δ, ΔEQ, BHF and area with their errors, the likely phase, a PDF
   report and saving the session.

Every step says what it did and why. The rest of the window keeps working, and
changes made there show up in the guide.

## 2. Open a spectrum

- **File › Open…** reads `.ws5`, `.adt`, Normos files and text spectra; drag
  and drop and *Open recent* work too.
- **File › Import…** reads a text spectrum from any instrument: it shows the
  header, data block and footer, what the reader deduced (columns, intensity,
  σ) and a preview, and lets you correct it and save it as an instrument.
- Unfolded spectra: the folding mode (fold, single sweep, two branches) and the
  sweep direction belong to the instrument profile.

## 3. Instruments and calibrations

- **Data › Instruments and calibrations…** keeps one profile per instrument
  (import hints, drive waveform, folding, direction) and its calibrations.
- Each calibration stores Vmax, δ(α-Fe) and their errors. When a spectrum is
  loaded, the instrument's calibration for its measurement date (or the latest)
  is applied, and the program says which.
- **Export instruments…** / **Import instruments…** in that window carry
  instruments and calibrations to another computer as a `.zip` (also opened by
  dragging it onto the window); **Folder** opens or copies where they are kept.
- **Data › Use current file as calibration…** turns a fitted α-Fe into a
  calibration; **File › Web › Web calibrations…** downloads the laboratory's.
- **View › Show δ relative to α-Fe** shows δ in the α-Fe reference, with the
  calibration error propagated.

## 4. Discrete fit

1. Set the number of components (up to ten) and the type of each: singlet,
   doublet, sextet or a relaxation model.
2. Starting values: **Model › Initialize from minima** compares several
   interpretations of the minima and keeps the one with the lowest BIC (a
   window lists every proposal). **Model › Edit minima (semi-manual)…** lets
   you add or toggle minima with the mouse. Each component's library button
   saves it to **your compound library** (with temperature, field, medium,
   solvent and a colour) or loads a saved entry; phase identification searches
   it too (**Model › Compound library…** to manage it, add literature values by hand,
   export and import it).
3. Fix parameters with their padlocks (one per component, plus a global one),
   add constraints (**Model › Parameter constraints…**) and per-component
   bounds (**Model › Bounds per component…**).
4. **Fit › Fit.** The *Strategy* selector next to it is *Local* by default
   (from the current values); *Exploration* tries several starts, tuned in
   **Fit › Advanced fit options…**.
5. **Model › Auto-fit the residual** looks for unexplained absorption and keeps
   new components only if the BIC drops by at least 6.
6. **Fit › Fit history** keeps every fit as a tree: going back and refitting
   opens a branch.

## 5. Is the fit reliable?

The ✓ / ⚠ / ✗ indicator at the bottom left opens **Results › Fit
diagnostics…**: convergence, reduced χ², structure in the residual, parameters
at a bound, strong correlations, missing errors, equivalent alternative
solutions and swapped components; and, for distributions, P piling up at the
edge, a coarse grid, superfluous Gaussians and so on. Each row gives its value,
its threshold and what to do.

Errors: covariance by default; **Results › Bootstrap errors (MC)…** and
**Results › Profile-likelihood errors…** for realistic, asymmetric intervals.

## 6. Distributions

1. **Fit › Fit mode**: `P(BHF)`, `P(ΔEQ)`, `P(IS)` or one of the 2D pairs.
2. In the distribution panel choose the range, bins, shape (histogram,
   Gaussian, VBF, binomial, Czjzek…), regulariser (Tikhonov, TV, maximum
   entropy), δ, Γ, the D23 line ratio and the δ(H)/ΔEQ(H) correlations; untick
   a padlock to refine that global.
3. **Results › L-curve α** suggests α and says which rule decided.
4. Optionally add **sharp components** (crystalline sites) fitted at the same
   time; the plot shows each one and the distribution envelope, and the report
   gives the area split.
5. **Fit › Fit**; **Results › Show distribution…** and **Results › Export
   distribution**.

See [Distribution fitting](../BHF_DISTRIBUTION_EN.md).

## 7. Series

**Tools › Batch fit (series)…** opens a non-modal window: add files or a
folder, take metadata (temperature, field, date…) from the name or the
measurement date, fit step by step or all in a row, review each file with its
diagnosis, and plot any parameter against the metadata in the *Evolution* tab.
It works for distributions too and saves, exports and reports the whole series.
See [Batch fitting](batch_fit.md).

## 8. Save and export

- **File › Save session…** / **Load session…**: data, model, fixed flags,
  constraints, bounds, fit options, distribution and calibration, in JSON, and
  the results of the last fit (errors, χ², diagnostics, P(x)), which come back
  without refitting. Older sessions still open.
- **Results › Save fit…**: velocity, data, model and residual as text.
- **File › Export all…** (Ctrl+Shift+E): session, data and fit, figure,
  reports and distribution at once, with the same base name and one ending per
  type; it shows the names and what would be overwritten. **Export like last
  time** (Ctrl+Alt+E) repeats it for the current spectrum after confirming.
  The series window has the same buttons.
- **Results › Export Markdown/PDF report…** (and the short report):
  traceability, calibration, parameters with errors, areas, metrics,
  correlations and the diagnosis.
- **File › Other programs**: NORMOS `.JOB` import and export, WMOSS models
  (`.po`) and WinNormos fits (`.pxp`). See
  [NORMOS (.JOB)](normos_job_en.md).

## 9. Without the window

The command-line tools use the same engines: see
[Command-line tools](https://github.com/sullymike/Fitbauer/wiki/Command-line-tools)
and, for many fits from another program, [the CLI as a server](cli_server.md).
