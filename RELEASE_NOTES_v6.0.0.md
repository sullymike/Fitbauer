# Fitbauer v6.0.0

*[🇪🇸 Notas en español](https://github.com/sullymike/Fitbauer/blob/main/RELEASE_NOTES_v6.0.0_ES.md)*

Fitbauer 6.0 is the largest update since the program started. It now installs
like any other desktop application and updates itself. It can **guide a fit
step by step** and **tells you whether a fit can be trusted**. It proposes
starting models by comparing alternatives instead of applying fixed rules. It
also brings a completely new **batch (series) fitting** window, which works for
distributions too.

**Your existing work still opens.** Saved sessions, templates, calibrations and
instruments load as they did in v5.3.0. Two changes affect habits rather than
results:

- **The menus are reorganised** (see the table [below](#where-did-it-go)).
- **The default fit strategy in the window is now *Local*,** starting from the
  current values. Multi-start *Exploration* is one click away. Sessions saved
  with exploration keep it, and the command line still uses exploration by
  default.

---

## Download

No Python needed. Pick the file for your system from the **Assets** list at the
bottom of this page:

| System | File | What it is |
|---|---|---|
| **Windows** | `Fitbauer-v6.0.0-windows-x64-setup.exe` | Installer: Start-menu entry and uninstaller, **no admin rights needed** |
| | `Fitbauer-v6.0.0-windows-x64.exe` | Portable: a single file, double-click to run |
| **Linux** | `Fitbauer-v6.0.0-linux-x86_64.AppImage` | A single file: `chmod +x` it and run it |
| | `Fitbauer-v6.0.0-linux-amd64.deb` | Package for Debian/Ubuntu: `sudo apt install ./Fitbauer-…deb` |
| **macOS** | `Fitbauer-v6.0.0-macos-arm64.dmg` | Apple Silicon (M1 and later) |
| | `Fitbauer-v6.0.0-macos-x86_64.dmg` | Intel Macs |
| **Source** | `Fitbauer-v6.0.0.zip` | Python source, as in previous releases |

Each package has a `.sha256` checksum next to it.

- **Updating:** from now on, *Help › Check for updates…* recognises how Fitbauer
  was installed, downloads the matching package and restarts the program.
- **Coming from v5.3.0 or older:** install a package from this page once. After
  that, updates are automatic.
- **Unsigned packages:** they are not code-signed yet. On first run, Windows
  SmartScreen needs *More info › Run anyway*, and macOS needs right-click ›
  *Open*.

---

## Guided mode

*View › Guided mode* opens a tab in the left column that walks through a
discrete fit in six steps:

1. **Calibration**
2. **Spectrum**
3. **Components:** detection from the absorption minima, with the closest
   reference phase.
4. **Fit**, then *Look for what's missing*.
5. **Is it reliable?:** the diagnosis in plain language, with a fix button
   for each warning.
6. **Result:** δ, ΔEQ, BHF and area with their errors, the likely phase, a PDF
   report and saving the session.

Every step says what it did and why: how the minima were grouped, which
proposal won and by how much, and which parameters moved the most. Nothing is
hidden. The rest of the window keeps working, and changes made there show up
in the guide.

<p align="center">
  <img src="https://raw.githubusercontent.com/sullymike/Fitbauer/main/docs/manual_en/img/gui_guided_mode.png" alt="Guided mode" width="360">
</p>

## Is the fit reliable? Fit diagnostics

A permanent **✓ / ⚠ / ✗ indicator** at the bottom left opens *Results › Fit
diagnostics…*. It shows one row per check, with its value, its threshold, what
it means and what to do. The checks are:

- convergence;
- reduced χ² too high, or too low (overestimated σ);
- structure in the residual;
- parameters stuck at a bound;
- correlations ≥ 0.95;
- missing errors;
- other starting points that give different solutions with equivalent χ²;
- two components of the same type swapped.

Distribution fits have their own checks:

- P piling up at the edge of the grid;
- a grid step that is too coarse for the linewidth;
- superfluous or bound-limited Gaussians;
- sharp components with almost no area;
- regularisation that barely acts.

The diagnosis also goes into reports, the headless session and the command
line.

## Better starting models

- **Component detection compares alternatives.** *Initialize from minima*
  builds several interpretations of the same minima, fits them and keeps the
  one with the lowest BIC. A model with more components must lower the BIC by
  at least 6. The detection then simplifies the winner and looks at the
  residual for anything left over. A window lists every proposal with its
  reduced χ² and ΔBIC. On 21 example spectra with a known answer it gets the
  component types right in all 21 (the old rules: 17).
- **Auto-fit the residual** (*Look for what's missing*) searches the residual
  for unexplained absorption and adds components there. It keeps them only if
  the BIC drops by at least 6; otherwise it restores the previous model.
- Spectra like magnetite, where two sextets share lines, are now initialised
  correctly.

## More control while fitting

- **Fit strategy: Local or Exploration.**
  - *Local* fits from the current values, with an optional maximum step per
    iteration.
  - *Exploration* is the classic multi-start.
  - The live plot follows your own start instead of the perturbed ones.
- **Locks.**
  - Each component has a padlock that fixes or releases all of its
    parameters in one click.
  - A second click restores what was there before, and parameters you fixed
    by hand are respected.
  - A global padlock next to *Fit* does the same for everything. This is
    useful to fit by parts, for example fixing the A site of Fe₃O₄ while
    fitting the B site.
- **Per-component fit bounds.**
  - Set them by right-clicking a parameter (*Fit bounds…*), or edit them all
    in one table (*Model › Bounds per component…*).
  - They are saved in sessions and templates and apply to batch fits and the
    command line.
- **Parameter limits now also bound the fit,** and they apply immediately,
  without a restart.
- **Two-level component panels.** Fixed secondary parameters (relative
  widths, intensities, texture, angles…) fold away behind *More ▸*. Free ones
  are always visible.
- **Advanced fit options in one window** (*Fit › Advanced fit options*), with tabs and a one-line
  explanation per option. It replaces six submenus.
- **Fit history as a tree** (*Fit › Fit history*).
  - Going back to an earlier fit and refitting opens a new branch; nothing is
    lost.
  - Each entry can carry a note and shows its Δχ² and what changed from its
    parent.

## δ relative to α-Fe, with errors

- *View › Show δ relative to α-Fe* displays and edits the isomer shift in the
  α-Fe reference, so it can be compared directly with tables. The label always
  says which reference is in use. Internally nothing changes: sessions and
  fits stay referred to the source.
- **Calibrations store σ(Vmax) and σ(IS).** The corrected δ carries the
  propagated error (fit + calibration + Vmax).
- **Phase identification compares δ relative to α-Fe.** For example, the B
  site of magnetite is now identified as magnetite instead of lepidocrocite.

## Batch (series) fitting, redesigned

*Tools › Batch fit (series)…* opens a new, non-modal window.

<p align="center">
  <img src="https://raw.githubusercontent.com/sullymike/Fitbauer/main/docs/manual_en/img/gui_series_evolution.png" alt="Batch fit window, Evolution tab" width="900">
</p>

**Preparing the series**
- Add files or a folder, sort them, and take metadata (temperature, field,
  date…) from the file name or the measurement date, or type it in.

**Running the fits**
- Fit **step by step** (accept, retouch in the main window, or discard each
  one) or **all in a row**.
- The window no longer freezes while it fits. *Stop* interrupts the current
  fit.

**Reviewing the results**
- Each file shows its plot, reduced χ², diagnosis and a table of δ, ΔEQ, BHF,
  Γ and relative areas with errors.
- The **All** tab shows a grid or a cascade of every spectrum.
- The **Evolution** tab plots any parameter, with error bars, against the
  metadata.

**When the sample changes along the series**
- The window warns when a component vanishes, a hyperfine field collapses or
  χ² jumps.
- You can start a new template from any file.

**Saving the work**
- Save and reopen the whole series.
- Export the table (TSV) and the figures.
- Produce a full **PDF report**.

**Distributions**
- **Distribution fits** (1D, with or without sharp components) can now run
  as a series.

**Command line**
- The command line follows the same code path, with new options: `--chain`,
  `--stop-on-bad`, `--meta-regex`, `--series` and `--table`.

## Other programs: NORMOS, WMOSS and WinNormos

**File › Other programs** gathers everything that talks to other programs:

- **NORMOS:** import and export of `.JOB` files, as before (previously
  *File › NORMOS (.JOB)*).
- **WMOSS (new):** import of models (`.po`), with doublets, widths, relative
  areas, links and bounds.
- **WinNormos (new):** import of fits (`.pxp`, Igor packed experiments).
- Dragging any of these files onto the window also works.
- Anything that cannot be carried over is listed in the warnings.
- `.JOB` export now writes a sinusoidal drive correctly. Before, it was always
  exported as triangular.

## Distributions

- **Live α:** after a first histogram fit, changing log₁₀ α refits on the fly.
- The default **L-curve** range now reaches the corner.
- With sharp components, the report gives the **area split** between the
  distribution and each sharp component.

## More accurate numbers

- **Area percentages** now integrate the full Lorentzian tails and evaluate
  each component exactly as in the fit. Before, broad components near the edge
  of the velocity range could lose a large part of their area.
- **Errors everywhere:**
  - Vmax, baseline and slope carry their error.
  - Real Γ₂/Γ₃ and the real intensities carry an error propagated with the
    full covariance.
  - The status panel always shows a ± (or says why it cannot).
- *Fit Vmax* is unticked automatically when a calibration is fixed, so a
  sample fit can no longer overwrite the calibration.

## Fixes

- A negative Vmax is no longer rejected.
- Only active components, and the parameters their type uses, are validated
  before a fit.
- Component types and distribution shapes are translated in every language.
- The plot legend updates when a component changes type.
- Calibration labels show the file name instead of internal codes.

## Documentation

- The in-program help (8 languages) now has one chapter per menu, plus new
  chapters on guided mode and batch fitting.
- The user manuals (English and Spanish) follow the new menus, with
  screenshots.

## Where did it go?

The menu bar is now organised by the steps of the work:
**File · Data · Model · Fit · Results · Tools · View · Help**.

| What | Now in |
|---|---|
| Instruments and calibrations, find center, compare spectrum | **Data** |
| Initialize from minima, auto-fit the residual, phases, fix/release, constraints, parameter limits, bounds per component | **Model** |
| Fit, undo fit, fit history, fit mode, advanced fit options | **Fit** |
| Fit diagnostics, distribution view, errors, export, reports | **Results** |
| Batch fit, global Néel fit, local AI (Ollama) | **Tools** |
| NORMOS `.JOB`, WMOSS `.po`, WinNormos `.pxp` | **File › Other programs** |
| Guided mode, δ relative to α-Fe | **View** |

Keyboard shortcuts are unchanged.

## Thanks

Thanks to Dr Benedek Stadler (Neidig group, University of Oxford) for his
comments and suggestions. The *About* window now lists everyone who helps by
testing the program, reporting bugs and proposing improvements.

---

Full suite: **1061 tests passing**. Complete list of changes in
[`CHANGELOG.md`](https://github.com/sullymike/Fitbauer/blob/main/CHANGELOG.md).
