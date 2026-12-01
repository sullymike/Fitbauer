# NORMOS interoperability: `.JOB` files

Module: `core/normos_job.py` (pure functions) · GUI: **File ▸ Other programs**

---

## What it is and why

NORMOS (R. A. Brand, 1990-1994) is the program behind a large part of the
published Mössbauer literature. It runs under DOS, it is proprietary and it is no
longer maintained, yet many laboratories keep years of work stored as `.JOB` files.

Fitbauer reads and writes that format. It **does not run NORMOS and does not ship
it**: it only speaks its text format, which is not proprietary.

---

## Importing

**File ▸ Other programs ▸ Import NORMOS job…**

It rebuilds the model in the panels **and loads the spectrum**. A `.JOB` names its
files in the first four lines, with no path, because NORMOS ran under DOS with
everything in one directory:

```text
Fe080725.ws5      ← spectrum
distcri1.JOB      ← the job itself
Fe0807di.res      ← results NORMOS will write
Fe0807di.plt      ← plot
 &DATA
 NLTEXT=4, VMAX=-11.966, TRIANG=.true.,
 &END
```

`resuelve_fichero_de_datos()` looks for the spectrum next to the `.JOB`, ignoring
upper/lower case —the names come from DOS and rarely match the case on disk— and
if the declared one is missing it tries the job's own name and, as a last resort,
the only spectrum in the folder. It never returns a NORMOS output (`.RES`/`.PLT`).

> **Keep every file of the job in the same folder.** That is what NORMOS expects
> and what makes the import work in one go.

Two families are recognised automatically:

| Family | What its subspectra are | Where it ends up |
|---|---|---|
| **NORMOS-SITE** | discrete sites | singlet / doublet / sextet components |
| **NORMOS-DIST** | the points of a **grid** | P(BHF)/P(ΔEQ) panel |

For DIST jobs Fitbauer translates the grid (origin and step), the shape (histogram,
Gaussian, binomial, fixed, Czjzek or Le Caër), the δ(x) correlation and the edge anchors; the
"crystalline" subspectra (`NXLS`) become sharp components. NORMOS computes each
subspectrum at a node (origin + k·step) and Fitbauer at the centre of each bin, so
the edges of the imported grid lie half a step outside the first and last nodes:
the centres fall exactly on the NORMOS nodes.

## Exporting

**File ▸ Other programs ▸ Export NORMOS job…** writes the current model in NORMOS
format. NORMOS has been verified to **accept the file Fitbauer produces**,
reproducing the original theory with a difference of exactly zero.

---

## Convention conversions

This is the delicate part, and getting it wrong raises no error:

| NORMOS | Meaning in Fitbauer |
|---|---|
| `WID`, `W13`, `W23` | `WID` is the width of lines 3,4 and `W13`/`W23` are relative to it; `gamma1` is that of lines 1,6. The conversion is `gamma1 = WID·W13` |
| `D13`, `D23` | **Area** ratios. They go straight into `int1`/`int2` with the by-area intensity convention, which the import switches on |
| `DEP` (or `ARE`) | The subspectrum **area** in mm/s, not a depth |
| `NDEX`/`FACTOR`/`CONST` | Constraints in NORMOS's **global** numbering, `13 + 15·(n−1)` |

### The NORMOS conventions

Since v5.2.5 Fitbauer uses by default the same line pattern as NORMOS (derived from
the nuclear moments), so both give the same BHF. Fitbauer's legacy pattern (up to
v5.2.4) gave, on the same velocity axis, a BHF 0.035 % apart; see
`docs/calibration_33T.md`.

On import, the NORMOS intensities by area and relaxation rule are also switched on
(and its pattern, if the legacy one was selected), and the job gives NORMOS's values.
They can be changed in *Fit › Advanced fit options › Conventions (NORMOS
compatibility)*, and loading another spectrum afterwards switches back to Fitbauer's
(those chosen by hand in that menu are kept). The `.JOB`'s `VMAX` is NORMOS's,
consistent with its pattern. In a script the conventions go in the model:

```python
ms.sextet_pattern = "normos"          # ModelState (the default)
ms.intensity_convention = "area"
```

A `with sextet_pattern(...)` around the fit is **not enough**: the fit imposes the
model's pattern. It only applies when evaluating the model outside the fit.

---

## The folding point is not imposed

The `PFP` carried in `&DATA` is the **seed** of the folding-point search, not its
result: NORMOS refines it over two cycles, and in real jobs it ends up more than one
channel away from what the file asked for. Fitbauer runs its own search —the
correct counterpart— and reports the `PFP` as information only.

There is a second subtlety. The refined point NORMOS **prints** in its `.RES` is not
where it folds either. When folding, NORMOS turns that point into a whole channel
number by truncating it, and then adds the channels in pairs, at the same distance
on either side of that integer. The indices of each pair sum to `2·⌊PFP⌋ + 1`, so the
effective symmetry axis falls at `⌊PFP⌋ + 0.5`, not at the printed value. It lives
in `core.normos_job.punto_de_doblado_normos()`, and taking it into account is what
makes its fits reproducible.

### Sign of VMAX

In NORMOS a negative `VMAX` reverses the spectrum, and Fitbauer does the same
(reversed velocity axis); the importer keeps the sign and warns. It used to take
the absolute value, so those jobs opened mirrored, with δ of the wrong sign.

### Ising relaxation (`IRELAX`)

A subspectrum with `IRELAX(i)=.TRUE.` is imported as a **Blume–Tjon** component:
`OME` (MHz) = 2ν, the polarization is `P = BHF/BSAT` (the 1994 demo calls it
`BH0`) and the external field `BEXT` goes to «External field BEXT». The
equivalences are validated against the SITE binary. With `P > 0` NORMOS uses its
own rate convention, available in Fit ▸ Advanced fit options ▸ Conventions.

---

## What is not carried over

The importer warns about each of these, because what was **not** translated matters
as much as what was:

- `DISTRI=4` (Czjzek and Le Caër) **is** carried over. With `METHOD=7` it goes to
  the «Le Caër» shape: the same random EFG in sextets in a field, grid on the signed
  e²qQ/2 and the same σ; NORMOS reads those subspectra (Blaes powder spectra) from a
  spline file and Fitbauer computes them with the exact Hamiltonian. As the field is
  in that file and not in the `.JOB`, without `BHF` 33 T is set and a warning given. With `METHOD=6` it is carried over, to the
  «Czjzek» shape: a probe of the NORMOS-DIST binary (09.09.1993) gives exactly
  the same P ∝ ΔEQ⁴·exp(−ΔEQ²/2σ²), with **σ² = STG² + DTQ²** (exponent 4.000
  and σ to 1e-5 with DTQ from 0.06 to 0.36; independent of QUA and WID). In
  Fitbauer σ is imported as the value of the «Czjzek σ» control, fixed if the
  `.JOB` has `STGFIT=.FALSE.`; the import warning gives the equivalent σ.
- The width of the Gaussian (`DISTRI=2`) is not STG. According to the
  WinNormos manual (§2.3.2) and the source (`distcalf.for`, `distlstf.for`), in
  the Gaussian and in the Czjzek and Le Caër shapes NORMOS broadens STG
  with the step so that P is never narrower than a bin: the real σ, the one
  Fitbauer fits, is **√(STG² + DTB²)** (or DTQ, DTI). Checked on bank J1 (DTB =
  1 T): fitted σ 1.801/3.163/5.112 T against √(STG²+1) = 1.803/3.162/5.099 T.
  The import warning gives the equivalent value.
- The Billard–Chamberod neighbour model (`METHOD=3`).
- Several overlapping distribution blocks: Fitbauer handles one.
- The `LAMDA` smoothing parameter. NORMOS's is absolute and Fitbauer's `alpha` is
  dimensionless, so there is no one-to-one conversion: set it with the L-curve. The
  `BETA/LAMDA` **ratio** IS preserved and becomes the edge anchor.
- `DTQ` in field distributions. The `distcalf.for` loops for METHOD 1-5 compute
  `RH = BHF+PP*DTB` and `RI = ISO+PP*DTI` and **do not touch ΔEQ**, so carrying it
  over would introduce a correlation NORMOS never applied.

> **Watch out for inherited `.JOB` files.** The DIST format does not accept SITE
> keys such as `NLINE`, `DEP`, `W13` or `W23`. If they were copied from another
> job, NORMOS reads and discards them **without a word**, so that subspectrum never
> entered its fit. Fitbauer does warn about it.

---

## From the command line

The discrete-fit CLI accepts a `.JOB` as a template, detected by content rather
than by extension:

```bash
python mossbauer_fit_cli.py --template MY_JOB.JOB --spectrum measurement.ws5
python mossbauer_fit_cli.py --template model.json --spectrum measurement.ws5 \
       --export-job OUTPUT.JOB
```

---

## Validation

The equivalence with NORMOS is not a statement of intent: it is measured on two
independent benchmarks, 411 synthetic spectra and 407 real jobs made with the
original program. Of the real ones only the 146 where NORMOS fitted well (reduced
χ² ≤ 2) and both programs see the same spectrum count: starting from NORMOS's
solution, with the same free parameters and the data folded as NORMOS folds
them, Fitbauer reaches the same or a lower χ² in all 146, and the parameters
agree to a median of 0.0006 mm/s in δ and 0.0034 T in BHF. The real
jobs are not distributed (they are laboratory data); the synthetic bank and the
full reports are in
[`validacion/informe/`](https://github.com/sullymike/Fitbauer/tree/main/validacion/informe).
