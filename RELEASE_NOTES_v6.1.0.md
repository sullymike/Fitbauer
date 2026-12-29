# Fitbauer v6.1.0

*[🇪🇸 Notas en español](https://github.com/sullymike/Fitbauer/blob/main/RELEASE_NOTES_v6.1.0_ES.md)*

Fitbauer 6.1 lets you **build the model with the mouse** (draw, move and delete
components on the spectrum), keeps a **library of your own compounds**, lets
you **leave velocity ranges out of the fit**, and **exports everything in one
step**. Distributions gain **several blocks with their own δ** and fits that no
longer depend on where they start. Many of these changes were asked for by
users.

**Your existing work still opens.** Sessions, templates, calibrations and
instruments from v6.0.0 load as before. A few distribution results can change
when refitted; see [What changes when you update](#what-changes-when-you-update).

---

## Download

No Python needed. Pick the file for your system from the **Assets** list at the
bottom of this page:

| System | File | What it is |
|---|---|---|
| **Windows** | `Fitbauer-v6.1.0-windows-x64-setup.exe` | Installer: Start-menu entry and uninstaller, **no admin rights needed** |
| | `Fitbauer-v6.1.0-windows-x64.exe` | Portable: a single file, double-click to run |
| **Linux** | `Fitbauer-v6.1.0-linux-x86_64.AppImage` | A single file: `chmod +x` it and run it |
| | `Fitbauer-v6.1.0-linux-amd64.deb` | Package for Debian/Ubuntu: `sudo apt install ./Fitbauer-…deb` |
| **macOS** | `Fitbauer-v6.1.0-macos-arm64.dmg` | Apple Silicon (M1 and later) |
| | `Fitbauer-v6.1.0-macos-x86_64.dmg` | Intel Macs |
| **Source** | `Fitbauer-v6.1.0.zip` | Python source |

Each package has a `.sha256` checksum next to it.

- **Coming from v6.0.0:** *Help › Check for updates…* downloads the package
  that matches your installation and restarts the program.
- **Coming from 6.1.0-rc1 or rc2:** these test versions identify themselves as
  6.1.0 and will not offer this update. Install a package from this page once.
- **Coming from v5.3.0 or older:** install a package from this page once.
  After that, updates are automatic.
- **Unsigned packages:** on first run, Windows SmartScreen needs *More info ›
  Run anyway*, and macOS needs right-click › *Open*.

---

## Build the model with the mouse

In the minima editor (*Model › Edit minima (semi-manual)…*, Ctrl+E):

- **Draw:** pick a type and press *Draw*. A singlet is one click on the
  minimum. A doublet is a drag from one line to the other (δ = midpoint,
  ΔEQ = separation). A sextet is a drag from line 1 to line 6 (δ and BHF),
  then a click on an inner line for the quadrupole shift. The values you see
  while drawing are the values the component gets.
- **Move:** each active component shows handles in its own colour. The
  diamond moves δ; a doublet line changes ΔEQ with the other line fixed; an
  outer sextet line changes BHF with the opposite line fixed.
- **Delete:** the **×** button next to each component removes it and moves the
  following ones up (values, locks, bounds, colour and constraints). It says
  what will change before doing it.
- **Add minimum…** adds a minimum by velocity, for when a click is not precise
  enough.

Video: *Draw, move and delete components* on the
[Fitbauer page](https://matelec.qfa.uam.es/en/fitbauer/).

## Your own compound library

Each component has a library button. *Save to the library…* stores its type,
all its parameters (with fit errors) and the measurement conditions
(temperature, applied field, medium, solvent, δ reference, notes). One compound
can hold several entries, one per condition, and an entry can have **several
sites** (saved from several components, with their area %).

- *Load from the library…* fills a component, or all the sites at once.
- *Edit entry…* (or a double click) corrects a saved entry. The medium can be
  solid, frozen solution or *other* (type it in).
- Phase identification also searches your library. It corrects δ for the
  second-order Doppler shift when the temperatures differ, and it penalises a
  different medium.
- **Export and import** as a file to share with colleagues. Clashes (same
  measurement, different values) are shown so you can keep yours, theirs or
  both, and each entry records where it came from.

## Leave parts of the spectrum out of the fit

*Fit › Mark mask (exclude ranges)*: drag on the plot to exclude a velocity range (a spurious
peak, a damaged region); right-click removes it. Excluded channels are shaded
and do not count in χ²; the result also reports χ² over all channels. The mask
works in discrete fits, distributions, bootstrap, profile likelihood, minima
detection and batch fits (the same mask for the whole series), it is saved
with the session, and the CLI accepts it with `--mask`.

## Export everything at once

*File › Export all…* (Ctrl+Shift+E) writes, in one step and with one base
name, whatever you tick: session, data and fit, PNG figure, short and full
reports (Markdown and PDF), and the distribution. *Export like last time*
repeats it for the current spectrum after showing the list of files to confirm.
The same works from the batch-fit window.

- Proposed file names always use the same English endings (`_session.json`,
  `_fit.dat`, `_report.pdf`…), whatever the language of the program.
- File dialogs open in the folder of the last file you opened or saved.
- **The session now keeps the fit results:** values with errors, covariance,
  χ²/AIC/BIC, diagnostics and, for distributions, P(x) and the subspectra.
  Reloading a session shows the fit as it was.

## Distributions

- **Several distribution blocks.** The *Extra blocks* table adds other
  distributions of the same variable, each with its own δ, Γ and grid (and
  number of Gaussians with VBF); δ and Γ can be refined. Typical case: a glass
  with Fe³⁺ and Fe²⁺ in P(ΔEQ), which do not share δ. Each block gets its own
  subspectrum on the plot, its own P in the distribution window, and its mean
  and width with errors and its area %. Video: *Two distributions in one
  spectrum* on the [Fitbauer page](https://matelec.qfa.uam.es/en/fitbauer/).
- **Scanning the starting δ.** With δ free, P is fitted at 21 values of δ
  around the panel value before refining, and the refinement starts from the
  best one (and also from the panel value, keeping the lower χ²). A starting δ
  far from the right one no longer leaves the fit in a false minimum. On by
  default; one checkbox turns it off.
- **VBF and Gaussian with free δ, ΔEQ, Γ or D23:** the Gaussians and these
  parameters are now fitted together at the end, from several starts. Before,
  the result could depend on the starting value down to its last digit.
- **Line ratio D23 of the kernel**, adjustable and refinable (texture), in
  histogram, Gaussian and VBF.
- **Maximum entropy** uses the same α scale as Tikhonov and has its own
  L-curve; the automatic α choice was recalibrated on a benchmark of known
  distributions.
- **Channel integration** (*Advanced fit options*) also integrates the
  distribution kernel.
- **2D histograms**: α is measured and chosen as in 1D.
- The distribution CLI does everything the window does: weights with σ,
  refines the globals, chooses α automatically, fits several blocks and sharp
  doublets or singlets, gives errors for the mean and width of P, and reads
  unfolded spectra and velocity–counts CSV files.

## Fitting

- **The fit stops when χ² stops improving** (less than 0.01 in 50 iterations)
  instead of creeping for thousands of iterations on a degenerate model. The
  diagnostics say so.
- **A parameter that ends at its bound is marked in its panel** after the fit
  (orange border and ⚠; the tooltip says which bound) until you change it.
- **Γ2 and Γ3 are ratios to Γ1**, not widths: their tooltip now gives the
  width in mm/s, and *Parameter limits* calls them ratios.
- **A new component starts from the default values of its type** (sextet,
  doublet or singlet), not from whatever its hidden panel held before.
- **Area with its error** for each component, in the panel header and in the
  CLI output. *View › Show component intensity as area (mm/s)* shows depth as
  area.
- **Ten colours per plot style** (before, three in a cycle), checked to stay
  distinguishable with colour-blindness; and one colour of your choice per
  component.
- **Soft bounds are optional** (*Advanced fit options › Minimum search*,
  `--no-soft-bounds`), and they are now released in every start, not only in
  the winner.
- Non-uniform velocity axes (sine drive, files with their own axis such as
  Moessfit `.fld`) are integrated correctly.
- CLI: `--strategy local|explore`, a server mode (`--serve`) for many fits
  without restarting, and the template's intensity convention is respected.

## Instruments and calibrations

- **Ask instrument and calibration when opening.** With an instrument
  registered, *Load*, drag and drop and recent files ask which instrument and
  calibration to use, propose the one that recognises the file and show the
  drive, folding and direction that will be applied. Turn it off in the window
  itself or in *Data › Ask instrument and calibration when opening*.
- **Guided calibration with α-Fe** (*Data › Guided calibration (α-Fe)…*, also
  from guided mode): a tab on the left takes you through it step by step. It
  checks that the spectrum is the α-Fe sextet, proposes a nominal Vmax and shows
  the calculation, fits the sextet with B = 33.0 T, ΔEQ = 0 and 3:2:1
  intensities fixed, then relaxes intensities and widths, then fits Vmax, and
  finally saves the calibration to the recognised instrument. Every step uses
  the usual panels, so you see what is fixed and what is fitted.
- *Edit calibration…* (or a double click) corrects a saved calibration.
- *Export instruments…* / *Import instruments…* move instruments with their
  calibrations to another computer as a `.zip`; *Open the folder* shows where they
  live.
- *Delete instrument…* in the instrument manager moves the whole instrument to
  a recycle folder instead of deleting it.
- A fixed calibration remembers whether the axis was reversed, and an
  instrument's calibration carries the instrument's direction: a reversed axis
  is applied with it. *Apply to current spectrum* also applies the drive,
  folding and direction.
- *Open with instrument* and *Import…* show the calibration that will be used
  (sample, validity date, Vmax and IS with errors, notes) and why it was chosen.
- **Clear calibration** (*Data* menu and the file box's context menu) leaves
  the spectrum uncalibrated, and the following loads do not bring it back.
- **Processed data** (files with their own velocity axis) never receive the
  calibration; the label says so, the drive, folding and direction controls
  are disabled, and if the δ(α-Fe) of the previous calibration is kept, the
  label says where it comes from.

## Updates

- With a test version (beta) installed and no channel chosen, *Check for
  updates…* also offers the next beta, not only the final release.
- With a beta newer than the latest release of your channel, it says so
  instead of “up to date”: it never goes back, and the next final release
  will arrive.

## Stay informed

*Help › Announcements mailing list…* subscribes you to
[fitbauer-l@uam.es](https://listas-correo.uam.es/sympa/info/fitbauer-l): a few
emails a year with new versions, important fixes and new videos.

---

## What changes when you update

Discrete fits give the same results as in v6.0.0. Some **distribution** results
can change when refitted:

- **α:** a new session starts at log α = 3 (before 0), and the Fine / Medium /
  Smooth shortcuts are 1 / 3 / 5. Saved sessions keep their α, but it may be
  too small: check it with the L-curve.
- **Maximum entropy:** with the same α it regularises much less than before,
  so a saved session gives a more detailed P. Choose α again with the L-curve.
- **Sharp components next to a distribution:** an unlocked `int2` is now
  refined (before it was ignored). Lock it for the old behaviour.
- **Parametric shapes with free globals** (Gaussian, VBF, Binomial, Czjzek…)
  converge where they used to stop; δ, ΔEQ and Γ can come out slightly
  different, and better fitted.
- **Distribution CLI:** with the same arguments it now weights with σ, chooses
  α automatically and scans the starting δ when δ is free. `--alpha 0.01
  --unweighted --no-delta-scan` reproduces the old behaviour. The summary JSON
  has new keys.
- **Fit history** is stored in a compact form. Going back to an older version
  with a compacted history is not safe.

## Fixes

- Every parameter of the distribution panel has a tooltip, and right-click
  opens its help chapter (before, only D23 and the σ limits).
- Distribution CLI: a sharp doublet next to a histogram with D23 other than 2
  was fitted with two unequal lines. It is now 1:1 unless you give or refine
  its own ratio. The window was not affected.
- Loading a session no longer depends on the previous state of the window.
  Some settings were lost or inherited: a free Voigt σ, BHF locks with *Fit
  Vmax* on, disabled sharp components next to a distribution, the polarised
  source, and values outside the range of their control.
- *Import…* no longer gets stuck when the instrument of the previous spectrum
  cannot read the new file: it switches to automatic detection and says so.
- Deleting the last component no longer announces renumberings that do not
  happen.
- Changing parameter limits under *View* no longer removes the soft bound, so
  the window and the CLI fit the same session in the same way.
- A soft bound released after the fit no longer counts as an extra start.
- The errors of a free δ or Γ of an extra distribution block are now shown.
- The help, the manuals and the fit diagnostics gave wrong advice on the
  folding point: with folded spectra, use the automatic search and leave *Fit
  folding point during the fit* unticked (the default).

## Documentation

- The user manuals (English and Spanish) and the in-app help (eight
  languages) describe all the new functions.
- Two new videos for 6.1 on the
  [Fitbauer page](https://matelec.qfa.uam.es/en/fitbauer/).

---

Full suite: **1265 tests passing**. Complete list of changes in
[`CHANGELOG.md`](https://github.com/sullymike/Fitbauer/blob/main/CHANGELOG.md).
