<p align="center">
  <img src="assets/fitbauer_icon.png" alt="Fitbauer" width="140">
</p>

<h1 align="center">Fitbauer</h1>

<p align="center"><b>Software for Mössbauer spectrum fitting and analysis.</b></p>

<p align="center">
  <a href="README_ES.md">🇪🇸 Versión en español</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-6.1.0-0e7490" alt="version 6.1.0">
  <img src="https://img.shields.io/badge/validated%20against-NORMOS-2563eb" alt="validated against NORMOS">
  <img src="https://img.shields.io/badge/tests-1207%20passing-16a34a" alt="1207 tests passing">
  <img src="https://img.shields.io/badge/licence-Apache%202.0-64748b" alt="Apache 2.0">
</p>

Stable desktop application to load, fold, simulate and fit ⁵⁷Fe Mössbauer spectra.

Current stable version: **v6.1.0** — [what's new](#whats-new-in-61)  
The `main` branch already carries the next version, 6.2.0, still in development and not released: for testing only.  
**[⬇ Download](https://github.com/sullymike/Fitbauer/releases/latest)** — installers for Windows, Linux and macOS, no Python needed  
From source: `python fitbauer.py`  
Headless CLI fitting: `mossbauer_fit_cli.py` (discrete) · `fit_bhf_distribution_cli.py` (distributions)

**Authors:** Jorge Sánchez Marcos · Nieves Menéndez González  
Department of Physical Chemistry · UAM  
Website: [matelec.qfa.uam.es/en/fitbauer](https://matelec.qfa.uam.es/en/fitbauer/) — videos and tutorials  
📬 **Stay informed:** [Fitbauer announcements list](https://listas-correo.uam.es/sympa/info/fitbauer-l) — a few emails a year: new versions, important fixes, new videos

---

## What's new in 6.1

Full details in the [release notes](RELEASE_NOTES_v6.1.0.md).

- **Build the model with the mouse.** In the minima editor, draw a singlet,
  doublet or sextet on the spectrum, adjust it with handles, and delete any
  component with **×**.
- **Your own compound library.** Save components (several sites, measurement
  conditions) and load them back; phase identification searches it too.
  Export and import it to share.
- **Fit masks.** *Fit › Mark mask* leaves velocity ranges out of the fit, in
  discrete fits, distributions, batch fits and the CLI.
- **Export all** in one step (session, data, figure, reports, distribution),
  and the session now keeps the fit results.
- **Distributions:** several blocks with their own δ (e.g. Fe³⁺ and Fe²⁺ in a
  glass), a scan of the starting δ, VBF fits that no longer depend on the
  start, an adjustable D23 line ratio, and a CLI that does everything the
  window does.
- **Announcements list** to hear about new versions:
  [fitbauer-l@uam.es](https://listas-correo.uam.es/sympa/info/fitbauer-l).

What came in 6.0 (installers that update themselves, guided mode, fit
diagnostics, the new batch fitting) is in its
[release notes](RELEASE_NOTES_v6.0.0.md).

---

## What's new in 6.0

The largest update since the program started. Full details in the
[release notes](RELEASE_NOTES_v6.0.0.md).

- **Installs and updates itself.** Windows installer and portable `.exe`,
  Linux AppImage and `.deb`, macOS `.dmg`. *Help › Check for updates* installs
  the matching package.
- **Guided mode** (*View › Guided mode*). Walks through a fit in six steps,
  and each step explains what it did and why.
- **Fit diagnostics.** A ✓ / ⚠ / ✗ indicator tells you whether a fit can be
  trusted, with the threshold and what to do for each check.
- **Better starting models.** Component detection compares alternative
  interpretations by BIC, and *Auto-fit the residual* adds what is missing.
- **Batch fitting, redesigned.** Step-by-step review, evolution plots against
  temperature or any other metadata, warnings when the sample changes, PDF
  report, and series of distributions.
- **More control.** Locks to fix or release a component in one click,
  per-component bounds, a fit history tree, and δ shown relative to α-Fe with
  propagated calibration errors.
- **Other programs.** *File › Other programs* imports WMOSS (`.po`) and
  WinNormos (`.pxp`) models, next to NORMOS `.JOB` import and export.
- **Menus organised by workflow:** File · Data · Model · Fit · Results · Tools
  · View · Help.

<p align="center">
  <img src="docs/manual_en/img/gui_series_evolution.png" alt="Batch fit window: evolution of the fitted parameters with temperature" width="900">
</p>

---

## Contents

- [What's new in 6.1](#whats-new-in-61)
- [What's new in 6.0](#whats-new-in-60)
- [Fitbauer and NORMOS](#fitbauer-and-normos) — why it exists, and how it was validated against the original program
- [Features](#features)
- [Screenshots](#screenshots)
- [Quick start](#quick-start)
- [Fitting modes](#fitting-modes) — discrete, distribution and relaxation
- [Installation](#installation) — requirements, installer script, manual setup, running, updating, troubleshooting
- [Project structure](#project-structure)
- [Acknowledgements](#acknowledgements)
- [Changelog](#changelog)
- [License](#license)

---

## Fitbauer and NORMOS

NORMOS (R. A. Brand, 1990-1994) is the program behind a large part of the
published Mössbauer literature; it was originally distributed free of charge
with its source code, and it is written for MS-DOS. Fitbauer exists so that this body of work —and those
files— can **keep being used** from a current, open, cross-platform program.

That demands two things: producing the same numbers as NORMOS, and speaking its
file format. Both have been verified against the original program.

### Validated against NORMOS, with numbers

Fitbauer's physics has been checked on two independent benchmarks.

**1. Synthetic benchmark.** NORMOS generates a spectrum from known parameters,
Fitbauer fits it, and the result is compared with the truth.

| | spectra | fits | comparisons |
|---|---|---|---|
| Round-trip NORMOS → Fitbauer | 411 | ~1,150 | 6,497 |

Median deviation from the true value:

| Block | position | BHF | linewidth |
|---|---|---|---|
| First-order sextet/doublet | 2·10⁻⁷ mm/s | 6·10⁻⁶ T | 8·10⁻⁷ mm/s |
| Full Hamiltonian | 6·10⁻⁵ mm/s | 1.4·10⁻³ T | 5·10⁻⁴ mm/s |
| Texture and intensities | 2·10⁻⁷ mm/s | 6·10⁻⁶ T | 2·10⁻⁵ mm/s |
| Multi-site and constraints (up to 10 sites) | 7·10⁻⁶ mm/s | 1·10⁻⁵ T | 7·10⁻⁵ mm/s |

In the first-order core the agreement is **exact** to numerical precision. The
residual tail in the Hamiltonian case is the approximation made by NORMOS 1994
itself, not by Fitbauer.

**2. Real-job benchmark.** 407 distinct jobs fitted in NORMOS over the years —not
synthetic: laboratory measurements, with their models and their results—
reloaded into Fitbauer and refitted from NORMOS's own solution, on the data
folded exactly as NORMOS folds them (whole channel pairs at ⌊PFP⌋ + 0.5) and
with the same free parameters; recomputed this way, NORMOS's χ² matches the one
in its `.RES` to about 1 %. A comparison
only means something where NORMOS fitted well and both programs see the same
spectrum, so only those jobs are kept:

- NORMOS's reduced χ² ≤ 2: **214 jobs where NORMOS did not fit well are
  discarded**;
- Fitbauer reproduces NORMOS's curve at its solution (to 1 % of the peak), both
  see the same folded data (to 0.3 of the noise) and the `.JOB` still matches
  its `.RES` (19 jobs discarded, mostly with the folding point far from the
  centre, where NORMOS's folding cannot be reproduced);
- 28 jobs cannot be analysed (distribution jobs, missing spectrum or results).

On the remaining **146 jobs**:

- Fitbauer reaches the same or a lower χ² in **146 of 146**; median reduced
  χ²: NORMOS **1.40** · Fitbauer **1.38**.
- Median parameter agreement:

  | δ | ΔEQ | BHF | Γ | depth |
  |---|---|---|---|---|
  | 0.0006 mm/s | 0.0015 mm/s | 0.0034 T | 0.0014 mm/s | 0.0001 |

In units of NORMOS's own errors the differences have a median of 0.15–0.2σ
and no bias; the few above 3σ are jobs where NORMOS had stopped short of the
minimum (Fitbauer's χ² is lower, and NORMOS reaches it when started from
Fitbauer's solution). The figures hardly change with a χ² cut of 1.5 or 3. Among the discarded
jobs, two had NORMOS stopped in a local minimum: from the same starting values
Fitbauer reaches a reduced χ² of about 1.5 instead of 20–30, and NORMOS
confirms it when started there. The jobs are laboratory
data and are not distributed; the synthetic bank and the reports are in
[`validacion/informe/`](validacion/informe/).

### Opens and writes `.JOB` files

**File ▸ Other programs**

- **Import** rebuilds the model **and loads its spectrum**: a `.JOB` names its
  files in the header, and Fitbauer looks for them next to it. Both
  **NORMOS-SITE** jobs (discrete sites) and **NORMOS-DIST** jobs (distributions)
  work; the latter are detected automatically and open the P(BHF)/P(ΔEQ) panel.
- **Export** writes the current model in NORMOS format. **NORMOS has been
  verified to accept the file Fitbauer produces**, reproducing the original
  theory with a difference of exactly zero.
- The delicate convention conversions —`WID`/`W13` widths versus Γ₁, `D13`/`D23`
  area ratios versus depth ratios, the global numbering of `NDEX` constraints—
  are handled automatically, and the importer **warns about everything it could
  not carry over**.
- In the same submenu, **WMOSS models (`.po`) and WinNormos fits (`.pxp`)** are
  imported onto the loaded spectrum, also with a list of what was not carried
  over.

Fitbauer **does not run NORMOS and does not ship it**: it only speaks its text
format, which is not proprietary.

### What Fitbauer adds

- **2D distributions**: P(BHF,ΔEQ), P(IS,ΔEQ), P(BHF,IS), as a histogram or as bivariate Gaussians (VBF).
- **Regularizers**: Tikhonov, maximum entropy and **total variation** (edge-preserving); α from the L-curve, with automatic elbow and click-to-pick.
- **Distribution shapes**: histogram, Gaussian, binomial and multi-Gaussian VBF (Rancourt–Ping); P(IS) with a singlet, doublet or sextet kernel.
- **Uncertainties**: covariance matrix, Monte Carlo bootstrap and asymmetric profile-likelihood intervals.
- **Minimum search**: multi-start and automatic global escalation (differential evolution).
- **Series of spectra**: **sequential batch fitting** with warm start, each fit shown and checked.
- **Superparamagnetism**: Néel–Arrhenius with a lognormal size distribution and a **global multi-temperature fit**.
- **Diagnostics**: residual tests (lag-1, runs), correlations (also of P with Γ, δ…) and an insufficient-grid warning.
- **Outputs**: Markdown/PDF reports, TSV with subspectra and a complete JSON session; a CLI for discrete and distribution fits.
- **Everywhere**: Windows, macOS and Linux, 8 languages with integrated help, Apache 2.0 licence.

Some calculations are done exactly rather than approximated: Voigt lines from
the Faddeeva function, the hyperfine Hamiltonian diagonalised in double
precision with a Hermitian solver, a source kernel integrated over each channel,
and cubic interpolation when folding.

### What it still does not do

Stated just as plainly. None of this blocks routine ⁵⁷Fe work, but it is worth
knowing:

- **⁵⁷Fe only.** NORMOS also handles ¹¹⁹Sn, ¹⁹⁷Au, ¹⁵¹Eu and ¹²¹Sb.
- **Analytical Czjzek / Le Caër distributions.** The histogram reproduces their
  shape, but there is no 2-3 parameter closed form to fit directly.
- **External field in Ising relaxation** (`BEXT`): population polarization is
  there; the line shift it causes is not.
- **Emission spectra** (source in the sample).
- **Two overlapping distribution blocks**, each with its own grid. Fitbauer
  handles one, plus sharp components.
- **Octet** (ΔmI = ±2): modelled as a sextet plus two singlets, not as a
  component of its own.
- **Preprocessing**: channel rebinning, adding several spectra or rescaling
  counts.
- When importing a distribution `.JOB`, the **`LAMDA` smoothing parameter is not
  carried over**: NORMOS's is absolute and Fitbauer's is dimensionless, so it has
  to be set with the L-curve.

The complete inventory, capability by capability, is in
[`validacion/informe/COVERAGE_NORMOS_EN.md`](validacion/informe/COVERAGE_NORMOS_EN.md);
what remains, with what to touch and how to validate it, is in
[`PENDING_NORMOS_EN.md`](validacion/informe/PENDING_NORMOS_EN.md).

---

## Features

- Load local `.ws5` and `.adt` files; download measurements and calibrations from the laboratory web database.
- **Open spectra from any instrument** by their content: a generic reader works out the data block, columns and intensity type, with an import window to check and correct it. Folding is an explicit choice (fold, single sweep or two branches).
- **Instruments and dated calibrations** — each instrument remembers how to read and fold its files and which velocity calibration applies on each date; also in batch fits and the CLI (`--instrument`).
- Spectrum folding with a fractional folding point and cubic interpolation.
- **Discrete fitting** — singlets, doublets and sextets; Lorentzian/Voigt profiles; Poisson or Gaussian likelihood; robust loss functions; χ²/AIC/BIC.
- **Multi-start fitting** with configurable restarts and Monte Carlo bootstrap errors.
- **Profile-likelihood confidence intervals** with adaptive scan.
- **Distribution fitting** — `P(BHF)`, `P(ΔEQ)`, `P(IS)` and three 2D modes (`P(BHF,ΔEQ)`, `P(IS,ΔEQ)`, `P(BHF,IS)`); Hesse-Rübartsch regularization; L-curve α estimation; simultaneous sharp components.
- Advanced quadrupole: first-order, fixed Kündig, powder Kündig; sextet intensity texture.
- Physical constraint presets (3:2:1 powder, tied widths, linked δ/Γ across components).
- Relaxation models: phenomenological, Blume–Tjon two-state, Néel–Arrhenius with lognormal size distribution.
- Parameter limits fully configurable through the GUI (Model → Parameter limits…).
- Interactive Matplotlib figure with semi-manual minimum editor: **draw, move and delete components** with the mouse.
- **Compound library** of your own, with several sites and measurement conditions; **fit masks** to leave velocity ranges out of the fit; **Export all** in one step.
- **Guided mode** for newcomers, and a **fit diagnostics** panel (✓ / ⚠ / ✗) that explains every warning.
- **Component detection by model comparison** (BIC) and auto-fit of the residual.
- **Batch fitting** of discrete models and distributions: step-by-step review, evolution plots, PDF report.
- Import models from **NORMOS** (`.JOB`, also export), **WMOSS** (`.po`) and **WinNormos** (`.pxp`).
- Fit export as TSV with **per-component subspectra** and an informative header.
- Markdown/PDF reports: full report and condensed short report.
- Complete JSON session save/load; persistent settings across restarts.
- Ready-to-run packages for Windows, Linux and macOS that update themselves.
- Interface and integrated help in **English**, Spanish, French, German, Portuguese, Russian, Japanese and Chinese.

---

## Screenshots

> The interface language is English by default.

### Main window

<img src="docs/img/captura-pantalla-principal.png" alt="Fitbauer main window — spectrum, fit and component panels" width="900">

### Discrete fit (doublets)

<img src="docs/img/captura-ajuste-discreto.png" alt="Discrete fit with two doublets, area analysis and residuals" width="900">

### Hyperfine-field distribution P(BHF)

<img src="docs/img/captura-distribucion-bhf.png" alt="P(BHF) hyperfine field distribution with sharp components" width="900">

### Regularization L-curve

<img src="docs/img/captura-lcurve.png" alt="L-curve tool for choosing the regularization parameter α" width="900">

### Short Markdown/PDF report

<img src="docs/img/captura-informe-markdown-pdf.png" alt="Condensed PDF report with component parameters and spectrum figure" width="900">

---

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python fitbauer.py
```

Try the included sample data:

1. **File → Open…** → `data_sample/magnetita_Fe3O4.adt`
2. **File → Load session…** → `data_sample/Fe3O4_session.json`

Typical workflow:

```
Open spectrum → check folding/Vmax → choose model → fit
  → inspect residuals/areas → export session/report
```

---

## Fitting modes

### Discrete fit

Up to ten simultaneous components (singlet / doublet / sextet, plus the relaxation types below). Each component has its own type, parameters and fixed/free status. The **Fit** button optimises all free parameters; the status panel reports integrated areas, covariance or bootstrap (Monte Carlo) errors, and fit statistics.

For sextets the main parameters are:

| Parameter | Meaning |
|-----------|---------|
| δ (IS) | Isomer shift (mm/s) |
| ΔEQ | First-order quadrupole splitting (mm/s) |
| BHF | Hyperfine field (T) |
| Γ 1,6 | FWHM of the outer lines (mm/s) |
| Γ 2,5 rel / Γ 3,4 rel | Relative widths of lines 2,5 and 3,4 |
| Depth | Global absorption amplitude |
| int1 / int2 | Relative intensities (≈ D13, D23); int3 fixed to 1 |

### Distributions: P(BHF), P(ΔEQ), P(IS) and 2D

Models the spectrum as a sum of many sextets (or doublets) on a regular grid. The Hesse-Rübartsch-style optimisation minimises:

```
weighted spectral residual² + α · roughness(P)²
```

Use **L-curve α** to find a good compromise between residual and smoothness. Besides the histogram there are parametric shapes (Gaussian, VBF multi-Gaussian, NORMOS-style binomial, fixed and, for P(ΔEQ) of glasses and amorphous materials, pure or extended Czjzek); in the Gaussian shapes the width σ can be bounded with **σ min / σ max**. The **Add active sharp components** option mixes the distribution with discrete phases (e.g. a broad distribution + metallic Fe at BHF ≈ 33 T). Two-dimensional modes fit P(BHF, ΔEQ), P(IS, ΔEQ) and P(BHF, IS), as a regularized histogram or as bivariate Gaussians. The distribution plot shows a Monte Carlo 1σ band for the histogram and, when δ or ΔEQ are correlated with the grid variable (κ slopes), the δ(x)/ΔEQ(x) line with its uncertainty; each overlay can be switched off.

### Relaxation models

| Type | Description |
|------|-------------|
| Relajacion | Phenomenological blocked/superparamagnetic interpolation |
| BlumeTjon | Dynamic two-state ±BHF exchange |
| NeelSize | Néel–Arrhenius + lognormal size distribution (also as a global multi-temperature fit) |

---

## Installation

### Ready-to-run packages (no Python needed)

Each release on the [Releases page](https://github.com/sullymike/Fitbauer/releases)
ships packages that bundle Python and every dependency:

| System | File | How to use it |
|---|---|---|
| **Windows** | `Fitbauer-<version>-windows-x64-setup.exe` | Installer: Start-menu entry, uninstaller, no admin rights needed. |
| | `Fitbauer-<version>-windows-x64.exe` | Portable: a single file, double-click to run. |
| **Linux** | `Fitbauer-<version>-linux-x86_64.AppImage` | A single file: `chmod +x` it and run it. |
| | `Fitbauer-<version>-linux-amd64.deb` | Debian/Ubuntu package: `sudo apt install ./Fitbauer-…deb`. |
| **macOS** | `Fitbauer-<version>-macos-arm64.dmg` / `-macos-x86_64.dmg` | Open it and drag **Fitbauer** to *Applications* (Apple Silicon / Intel). |

*Help ▸ Check for updates* updates each of them in place with the matching package
from the new release, then restarts the program. The packages are not code-signed
yet: Windows SmartScreen may ask you to confirm (*More info ▸ Run anyway*), and on
macOS open the app the first time with right-click ▸ *Open*.

### From the Python source

You can also run Fitbauer from its Python source, either through the bundled
installer script (recommended) or by setting up the environment by hand. The
one-liner is in [Quick start](#quick-start); this section covers every case. The
standalone reference is [`INSTALL_EN.md`](INSTALL_EN.md).

### 1. Requirements

| | |
|---|---|
| **Python** | 3.11 or newer (CI runs on 3.12). On Windows, tick **“Add Python to PATH”** in the installer. |
| **pip** | Ships with Python; the installer upgrades it inside the virtual environment. |
| **OS** | Windows 10/11, macOS 12+, or Linux (X11 or Wayland). |
| **Internet** | Needed once to download the Python dependencies, and for *Help ▸ Check for updates*. |
| **Disk** | ~400 MB for the virtual environment (mostly PySide6/Qt). |

Runtime dependencies, installed automatically: `numpy >= 2.0`, `scipy`,
`matplotlib`, `requests`, `PySide6 >= 6.5`.

### 2. Get the code

Clone the repository:

```bash
git clone https://github.com/sullymike/Fitbauer.git
cd Fitbauer
```

…or download a release ZIP from the
[Releases page](https://github.com/sullymike/Fitbauer/releases), unzip it, and open
a terminal in the resulting folder. **The release ZIP is the source, not a
binary** — you still run one of the installs below.

### 3. Install — option A: installer script (recommended)

From the project folder:

**Linux / macOS**

```bash
python3 install.py
./fitbauer
```

**Windows**

```bat
py install.py
fitbauer.bat
```

If `py` is not recognised, use `python install.py`.

`install.py` does everything in one step:

- creates a local virtual environment in `.venv/`;
- installs the dependencies from `requirements.txt`;
- writes the launchers `fitbauer` (Linux/macOS) and `fitbauer.bat` (Windows);
- runs a quick byte-compile smoke test;
- **registers Fitbauer in the system application menu** (per-user, no admin
  rights) so it opens from the menu with its icon:
  - Linux — `~/.local/share/applications/fitbauer.desktop` (*Education* category);
  - Windows — a *Fitbauer* folder in the Start Menu;
  - macOS — menu registration is skipped; launch with `./fitbauer`.

Installer flags:

```bash
python install.py               # full install + menu registration
python install.py --menu-only   # only (re)register the menu entry
python install.py --no-menu     # install, leave the menus untouched
python install.py --uninstall   # remove the menu entry
```

### 4. Install — option B: manual virtual environment

If you would rather manage the environment yourself:

```bash
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
python fitbauer.py
```

For the test suite, also install the dev requirements:

```bash
pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen pytest -q   # add "xvfb-run -a" on headless Linux
```

### 5. Run it

- **Installer route:** `./fitbauer` (Linux/macOS) or `fitbauer.bat` (Windows), or
  the application-menu entry.
- **Manual route:** activate `.venv` and run `python fitbauer.py`.
- **Headless fitting, no GUI:** `python mossbauer_fit_cli.py` (discrete) or
  `python fit_bhf_distribution_cli.py` (distributions).

First run, with the bundled sample data:

1. **File ▸ Open…** → `data_sample/magnetita_Fe3O4.adt`
2. **File ▸ Load session…** → `data_sample/Fe3O4_session.json`

### 6. Update

- **From inside the app:** *Help ▸ Check for updates…* downloads the latest release
  ZIP. A stable/beta channel can be chosen in the update settings.
- **From source:** `git pull`, then re-run `python install.py` — it reuses `.venv`
  and refreshes the dependencies. With a release ZIP, unzip the new one over the
  folder and re-run `python install.py`.
- **Get notified:** subscribe to the [announcements list](https://listas-correo.uam.es/sympa/info/fitbauer-l) (also
  *Help ▸ Announcements mailing list…*), or on GitHub use *Watch ▸ Custom ▸
  Releases*.

### 7. Build a standalone executable (optional)

```bash
pip install pyinstaller
pyinstaller Fitbauer.spec        # → dist/Fitbauer/
```

The folder `dist/Fitbauer/` then runs without any Python installation.

### 8. Troubleshooting

| Symptom | Fix |
|---|---|
| `python3: command not found` | Install Python 3 from [python.org](https://www.python.org/downloads/) or your distro's package manager. |
| GUI does not start | Check the venv is active, then `pip install -r requirements.txt` and `python -m py_compile fitbauer.py mossbauer_qt.py`. |
| `ImportError` for PySide6, or a Qt *"platform plugin"* error on Linux | Install the system libraries Qt needs — on Debian/Ubuntu: `libgl1`, `libxkbcommon-x11-0`, `libegl1`. On a headless machine set `QT_QPA_PLATFORM=offscreen`. |
| PDF report fails | The Markdown report is still written; PDF export needs optional rendering libraries on some systems. |
| Menu entry not created | Re-run `python install.py --menu-only` (on macOS this step is intentionally skipped). |

---

## Project structure

```
core/          Physics and fitting engine (no GUI dependency)
gui/           Modular Qt/Matplotlib GUI — thin controllers only
locales/       Translations: en / es / fr / de / pt / ru / ja / ch
data_sample/   Sample spectra and sessions
tests/         Physics, fitting, CLI and Qt tests
```

The physics and fitting engines live exclusively in `core/`; the GUI is a thin client. See [`docs/architecture.md`](docs/architecture.md) for details.

---

## Acknowledgements

Our thanks to everyone who tests Fitbauer, reports bugs and suggests
improvements. Many of the program's features and fixes come from that
feedback, and every contribution is very welcome: bug reports and ideas can be
sent through the [GitHub issues](https://github.com/sullymike/Fitbauer/issues).

The people who have contributed are also credited in the program, under
*Help → About*.

---

## Changelog

See [`CHANGELOG.md`](CHANGELOG.md).

---

## License

Fitbauer is released under the **Apache License 2.0** — see [`LICENSE`](LICENSE) and
[`NOTICE`](NOTICE).

This program uses the **Qt** toolkit through the **PySide6** bindings, under the terms of
the **GNU Lesser General Public License v3 (LGPLv3)**. Qt is not modified; the full licence
text ships in [`licenses/LGPL-3.0.txt`](licenses/LGPL-3.0.txt) and
[`licenses/GPL-3.0.txt`](licenses/GPL-3.0.txt). In the binary builds, the Qt libraries are
bundled as ordinary shared libraries and can be replaced by a compatible build, as LGPLv3 §4
provides.

Every third-party component and its licence is listed in
[`THIRD-PARTY-LICENSES.md`](THIRD-PARTY-LICENSES.md).

© Jorge Sánchez Marcos, Nieves Menéndez González — Department of Physical Chemistry, UAM.
