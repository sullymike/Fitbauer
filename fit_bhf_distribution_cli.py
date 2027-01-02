#!/usr/bin/env python3
"""CLI de ajuste de distribuciones hiperfinas sin GUI.

Cubre los mismos modos que la GUI (mismo motor, ``mossbauer_distribution``):

- Variable: ``--variable bhf`` (P(BHF), por defecto), ``--variable quad``
  (P(ΔEQ) con BHF fijo en ``--fixed-bhf``, 0 por defecto → doblete) o
  ``--variable delta`` (P(IS)).
- Forma: ``--shape histograma|gaussiana|vbf|binomial|czjzek|czjzek-ext|lecaer``
  (czjzek: P(ΔEQ) de un gradiente de campo aleatorio, χ de 5 grados de
  libertad; czjzek-ext: más un entorno ordenado ΔEQ₀; solo ``--variable quad``
  con dobletes). Gaussiana = VBF con
  N=1 y línea Lorentziana; ``--vbf-components`` fija N para VBF;
  ``--vbf-sigma-min``/``--vbf-sigma-max`` acotan la anchura σ común a todas
  las gaussianas, y ``--vbf-sigma-min-y``/``--vbf-sigma-max-y`` la del eje Y
  en 2D; 0 = automático; binomial =
  vecinos de soluto al estilo NORMOS-DIST ``DISTRI=3``, con
  ``--binomial-conc``/``--binomial-neighbors``/``--binomial-start``/
  ``--binomial-step`` y ``--fit-conc``).
- Regularizador (solo histograma): ``--reg-mode tikhonov|tv|maxent``.
- Física del kernel (solo histograma): ``--kernel-treatment
  1er_orden|hamiltoniano`` (+ ``--kernel-eta``) y textura ``--d13``/``--d23``
  (convenio de áreas NORMOS).
- Perfil de línea del kernel: ``--profile Lorentziana|Voigt`` + ``--voigt-sigma``.
- Correlación con la variable de la malla: ``--delta-slope``/``--quad-slope``.
- Distribuciones 2D: ``--dist-2d`` con ``--pair bhf-quad`` (P(BHF, ΔEQ), por
  defecto), ``--pair delta-quad`` (P(IS, ΔEQ)) o ``--pair bhf-delta``
  (P(BHF, IS)). La primera variable usa ``--bmin/--bmax/--nbins`` y la segunda
  ``--qmin/--qmax/--nbins-quad/--alpha-quad``.

Ejemplos:

    python3 fit_bhf_distribution_cli.py JA271025.ws5 --nbins 50 --plot   # α automático
    python3 fit_bhf_distribution_cli.py muestra.adt --variable quad --bmin 0 --bmax 3
    python3 fit_bhf_distribution_cli.py muestra.adt --shape vbf --vbf-components 2
    python3 fit_bhf_distribution_cli.py muestra.adt --shape vbf --vbf-sigma-min 0.5 --vbf-sigma-max 3
    python3 fit_bhf_distribution_cli.py muestra.adt --reg-mode maxent
    python3 fit_bhf_distribution_cli.py muestra.adt --dist-2d --qmin -1 --qmax 1
    python3 fit_bhf_distribution_cli.py muestra.adt --dist-2d --pair delta-quad

Genera tres ficheros (1D):
  *_bhf_spectrum.dat       velocidad, datos, ajuste, residuo, cuentas dobladas
  *_bhf_distribution.dat   variable, P, P_normalizada
  *_bhf_summary.json       parametros y metricas
En modo 2D, la distribución se guarda como matriz *_distribution2d.dat con las
mallas en *_<x>_axis.dat / *_<y>_axis.dat (p. ej. *_bhf_axis.dat y
*_quad_axis.dat para la pareja por defecto).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import core.blas_threads  # noqa: F401  (antes de numpy: BLAS con un hilo)
import numpy as np

from core.constants import (BHF_DEFAULT_T, DEFAULT_SEXTET_PATTERN, SEXTET_PATTERN_ALIASES,
                            SEXTET_PATTERNS, sextet_pattern)
from core.physics import intensity_convention, line_asymmetry
from core.param_overrides import effective_distribution_specs
from core.params import DIST_VAR_DEFAULT_SPAN
from mossbauer_bhf_pipeline import make_sharp_components
from mossbauer_distribution import (
    fit_bhf_quad_distribution,
    fit_vbf_2d_distribution,
    fit_binomial_hyperfine_distribution,
    fit_czjzek_hyperfine_distribution,
    fit_hyperfine_distribution,
    fit_vbf_hyperfine_distribution,
    vbf_joint_polish,
    ALPHA_SCAN_LOG10,
    ALPHA_SCAN_POINTS,
    DELTA_SCAN_HALF_SPAN,
    DELTA_SCAN_POINTS,
    delta_start_scan as core_delta_start_scan,
    refine_from_best_start,
    distribution_blocks_spec,
    distribution_goodness,
    distribution_moments,
    block_moments_with_errors,
    moments_with_errors,
    parameter_grid,
    area_shares,
    channel_integration,
    choose_alpha,
    lcurve_metrics,
    distribution_absorption_area,
    global_parameter_covariance,
    sharp_component_areas,
    refine_distribution_globals,
    OUTER_DIFF_STEP_PARAMETRIC,
)
from mossbauer_ws5 import folded_velocity_data, read_normos_sidecar_params


#: Parejas 2D admitidas (x, y), como en la GUI.
PAIRS_2D: dict[str, tuple[str, str]] = {
    "bhf-quad": ("bhf", "quad"),
    "delta-quad": ("delta", "quad"),
    "bhf-delta": ("bhf", "delta"),
}


def _span_2d(var: str, con_campo: bool) -> tuple[float, float]:
    """Rango por defecto de una variable de la malla 2D (mismo criterio que la GUI)."""
    if var == "quad":
        return DIST_VAR_DEFAULT_SPAN["quad±" if con_campo else "quad"]
    return DIST_VAR_DEFAULT_SPAN[var]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ajusta una distribución hiperfina P(BHF)/P(ΔEQ)/P(IS), 1D o 2D, a un espectro doblado.")
    parser.add_argument("input", type=Path, help="Fichero .ws5/.adt (o CSV de velocidad)")
    parser.add_argument("--out-prefix", type=Path, default=None, help="Prefijo de salida; por defecto <input>_bhf")
    parser.add_argument("--center", type=float, default=None, help="Centro interno de doblado. Si se omite usa .RES o búsqueda χ².")
    parser.add_argument("--vmax", type=float, default=None, help="Velocidad máxima (mm/s). Si se omite usa .JOB/.PLT o 12.")
    parser.add_argument("--norm-percentile", type=float, default=90.0, help="Percentil para normalizar cuentas dobladas.")
    parser.add_argument("--fold", choices=("fold", "single_sweep", "two_branches"),
                        default="fold",
                        help="Plegado de las cuentas por canal (drive triangular), como en el "
                             "ajuste normal: 'fold' (doblar; por defecto), 'single_sweep' (un "
                             "solo barrido o ya doblado: v lineal de −Vmax a +Vmax, sin doblar "
                             "ni recortar) o 'two_branches' (crudo sin doblar, cada canal en su "
                             "velocidad). Un fichero con eje de velocidad propio (p. ej. CSV "
                             "velocidad, cuentas) se usa tal cual.")
    parser.add_argument("--reverse-velocity", action="store_true",
                        help="Invierte el sentido del eje de velocidad (equipos que barren "
                             "de + a −).")
    parser.add_argument("--channel-sub", type=int, default=1, choices=range(1, 9),
                        metavar="N",
                        help="Integra el kernel sobre la anchura del canal con N nodos de "
                             "Gauss-Legendre (1 = centro del canal, por defecto). Es la "
                             "«Integración por canal» de la GUI; con Γ fija y canal no ≪ Γ, "
                             "evaluar en el centro ensancha P.")
    parser.add_argument("--unweighted", action="store_true",
                        help="Ajustar sin pesos (como antes): por defecto se pondera con la σ Poisson de las cuentas dobladas, igual que la interfaz.")

    parser.add_argument("--variable", choices=["bhf", "quad", "delta"], default="bhf",
                        help="Variable de la distribución: bhf → P(BHF); "
                             "quad → P(ΔEQ) con BHF fijo; delta → P(δ), "
                             "distribución de desplazamiento isomérico "
                             "(paridad con METHOD=8 de NORMOS-DIST; con "
                             "--fixed-bhf 0 y --quad 0 el kernel son "
                             "singletes, que es el caso de NORMOS, pero "
                             "también admite sexteto o doblete).")
    parser.add_argument("--fixed-bhf", type=float, default=0.0,
                        help="BHF fijo (T) del kernel con --variable quad/delta o --pair delta-quad (0 = doblete).")
    parser.add_argument("--shape", choices=["histograma", "gaussiana", "vbf", "binomial",
                                            "czjzek", "czjzek-ext", "lecaer"],
                        default="histograma",
                        help="Forma de la distribución (gaussiana = VBF con N=1 y línea "
                             "Lorentziana; czjzek/czjzek-ext = |ΔEQ| de un gradiente de "
                             "campo aleatorio, solo con --variable quad y dobletes; "
                             "lecaer = el mismo EFG en sextetes con campo, DISTRI=4 + "
                             "METHOD=7 de NORMOS: --variable quad con --fixed-bhf > 0, "
                             "malla en e²qQ/2 con signo).")
    parser.add_argument("--czjzek-sigma", type=float, default=None,
                        help="Czjzek: σ inicial (mm/s). Equivale a √(STG² + DTQ²) "
                             "de NORMOS-DIST.")
    parser.add_argument("--fix-czjzek-sigma", action="store_true",
                        help="Czjzek: no ajustar σ (requiere --czjzek-sigma).")
    parser.add_argument("--czjzek-delta0", type=float, default=None,
                        help="Czjzek extendido: ΔEQ₀ inicial (mm/s).")
    parser.add_argument("--fix-czjzek-delta0", action="store_true",
                        help="Czjzek extendido: no ajustar ΔEQ₀ (requiere --czjzek-delta0).")
    parser.add_argument("--binomial-conc", type=float, default=10.0,
                        help="Binomial (NORMOS DISTRI=3): concentración de soluto "
                             "en %% (CONC). Fija salvo --fit-conc.")
    parser.add_argument("--binomial-neighbors", type=int, default=12,
                        help="Binomial: nº de posiciones vecinas (NORMOS usa 12).")
    parser.add_argument("--binomial-start", type=float, default=None,
                        help="Binomial: valor de la variable sin vecinos de soluto "
                             "(BHF/QUA/ISO de NORMOS). Por defecto --bmin.")
    parser.add_argument("--binomial-step", type=float, default=None,
                        help="Binomial: cambio por vecino (DTB/DTQ/DTI de NORMOS). "
                             "Por defecto (bmax-bmin)/vecinos.")
    parser.add_argument("--fit-conc", action="store_true",
                        help="Binomial: ajustar también la concentración.")
    parser.add_argument("--vbf-components", type=int, default=2,
                        help="Número de gaussianas del VBF (solo --shape vbf).")
    parser.add_argument("--vbf-sigma-min", type=float, default=0.0,
                        help="Gaussiana/VBF: σ mínima común a todas las gaussianas, "
                             "en unidades de la variable (eje X en 2D). "
                             "0 = automático (1e-3 en 1D, ¼ de paso de malla en 2D).")
    parser.add_argument("--vbf-sigma-max", type=float, default=0.0,
                        help="Gaussiana/VBF: σ máxima común a todas las gaussianas "
                             "(eje X en 2D). 0 = automático (anchura del rango).")
    parser.add_argument("--vbf-sigma-min-y", type=float, default=0.0,
                        help="Gaussiana/VBF 2D: σ mínima del eje Y (mm/s). 0 = automático.")
    parser.add_argument("--vbf-sigma-max-y", type=float, default=0.0,
                        help="Gaussiana/VBF 2D: σ máxima del eje Y (mm/s). 0 = automático.")
    parser.add_argument("--reg-mode", choices=["tikhonov", "tv", "maxent"], default="tikhonov",
                        help="Regularizador del histograma Hesse-Rübartsch.")
    parser.add_argument("--profile", choices=["Lorentziana", "Voigt"], default="Lorentziana",
                        help="Perfil de línea del kernel.")
    parser.add_argument("--voigt-sigma", type=float, default=0.05,
                        help="Anchura gaussiana instrumental (mm/s) con --profile Voigt.")
    parser.add_argument("--delta-slope", type=float, default=0.0,
                        help="Correlación lineal δ(H): dδ/dH (mm/s por unidad de la malla). 0 = clásico.")
    parser.add_argument("--quad-slope", type=float, default=0.0,
                        help="Correlación lineal ΔEQ(H): dΔEQ/dH. 0 = clásico.")
    parser.add_argument("--d13", type=float, default=3.0,
                        help="Razón de áreas de las líneas (1,6)/(3,4) del kernel "
                             "sextete (convenio NORMOS D13; 3 = patrón "
                             "estándar). --shape histograma, gaussiana o vbf.")
    parser.add_argument("--d23", type=float, default=2.0,
                        help="Razón de áreas de las líneas (2,5)/(3,4) del kernel "
                             "sextete (convenio NORMOS D23; 2 = polvo, 0-4 = "
                             "textura). --shape histograma, gaussiana o vbf (1D).")
    parser.add_argument("--kernel-treatment",
                        choices=["1er_orden", "hamiltoniano"],
                        default="1er_orden",
                        help="Física del kernel sextete: '1er_orden' clásico "
                             "o 'hamiltoniano' (promedio de polvo del "
                             "Hamiltoniano completo; --quad pasa a ser el "
                             "módulo del EFG aleatorio, análogo exacto del "
                             "EXACT/QUP de NORMOS-DIST). Solo --shape "
                             "histograma.")
    parser.add_argument("--kernel-eta", type=float, default=0.0,
                        help="Asimetría η del EFG con --kernel-treatment "
                             "hamiltoniano.")
    parser.add_argument("--source-polarized", action="store_true",
                        help="Fuente POLARIZADA (paridad METHOD=4/POLAR de "
                             "NORMOS-DIST): kernel de peine 36 líneas por "
                             "selección de helicidad. Solo --shape "
                             "histograma con --variable bhf.")
    parser.add_argument("--source-bhf", type=float, default=33.0,
                        help="Campo hiperfino de la FUENTE (T) con "
                             "--source-polarized.")
    parser.add_argument("--source-theta", type=float, default=0.0,
                        help="Ángulo fuente-haz (grados) con "
                             "--source-polarized (0 = paralelo, validado).")
    parser.add_argument("--absorber-theta", type=float, default=0.0,
                        help="Ángulo campo del absorbente-haz (grados) con "
                             "--source-polarized (0 = alineado).")

    parser.add_argument("--dist-2d", action="store_true",
                        help="Distribución bidimensional (pareja en --pair): histograma "
                             "regularizado, o con --shape gaussiana/vbf gaussianas "
                             "bivariantes (A, μ, σ, ρ).")
    parser.add_argument("--pair", choices=list(PAIRS_2D), default="bhf-quad",
                        help="Pareja de variables en modo 2D: bhf-quad → P(BHF, ΔEQ) "
                             "(por defecto), delta-quad → P(IS, ΔEQ), bhf-delta → "
                             "P(BHF, IS). La primera usa --bmin/--bmax/--nbins y la "
                             "segunda --qmin/--qmax/--nbins-quad.")
    parser.add_argument("--qmin", type=float, default=None,
                        help="Mínimo de la segunda variable en modo 2D (mm/s). Por "
                             "defecto −1 para ΔEQ con campo, 0 para ΔEQ sin campo, −1 para IS.")
    parser.add_argument("--qmax", type=float, default=None,
                        help="Máximo de la segunda variable en modo 2D (mm/s). Por "
                             "defecto 1 para ΔEQ con campo, 3 sin campo, 2 para IS.")
    parser.add_argument("--nbins-quad", type=int, default=21, help="Bins de la segunda variable en modo 2D.")
    parser.add_argument("--alpha-quad", type=float, default=None,
                        help="Regularización en la dirección de la segunda variable (2D); "
                             "por defecto igual a --alpha (también en el barrido de "
                             "--alpha auto/--scan-alpha; dado a mano, queda fijo).")

    parser.add_argument("--delta", type=float, default=None, help="δ (desplazamiento isomérico) fijo. Por defecto intenta .RES o 0.")
    parser.add_argument("--quad", type=float, default=None, help="ΔEQ fijo. Por defecto intenta .RES/.JOB o 0.")
    parser.add_argument("--gamma", type=float, default=None, help="Γ FWHM fija. Por defecto intenta WID de .RES o 0.36.")
    parser.add_argument("--bmin", type=float, default=None,
                        help="Mínimo de la malla (T para bhf, mm/s para quad/delta). Por defecto 0 T / 0 mm/s / −1 mm/s.")
    parser.add_argument("--bmax", type=float, default=None,
                        help="Máximo de la malla (T para bhf, mm/s para quad/delta). Por defecto 50 T / 3 mm/s / 2 mm/s.")
    parser.add_argument("--nbins", type=int, default=50, help="Número de bins de la malla")
    parser.add_argument("--alpha", type=_alpha_arg, default="auto",
                        help="Regularización α del histograma, o «auto» (por defecto): barre α "
                             "y toma la esquina de la curva L salvo que el criterio de "
                             "discrepancia la descarte (choose_alpha, lo mismo que la GUI); "
                             "también en 2D. Hasta la v6.0.0 el valor por defecto era 0.01, "
                             "casi sin regularizar.")
    parser.add_argument("--no-fit-baseline", action="store_true", help="Fija la línea base")
    parser.add_argument("--no-fit-slope", action="store_true", help="Fija la pendiente")
    parser.add_argument("--baseline", type=float, default=None, help="Línea base inicial/fija")
    parser.add_argument("--slope", type=float, default=0.0, help="Pendiente inicial/fija")
    parser.add_argument(
        "--sharp-bhf",
        type=float,
        action="append",
        default=[],
        help="Añade un sextete nítido no regularizado con este BHF. Repetible, p.ej. --sharp-bhf 33",
    )
    parser.add_argument("--moment-replicas", type=int, default=MOMENT_REPLICAS,
                        help="Réplicas Monte Carlo del histograma para la σ de ⟨x⟩ y de la "
                             f"anchura (como la banda de la GUI; por defecto {MOMENT_REPLICAS}; "
                             "0 = sin σ). Las formas paramétricas la sacan de la covarianza.")
    parser.add_argument("--delta-scan", default=None, metavar="LO,HI,N",
                        help="Antes de elegir α y de refinar, ajusta P con N valores de δ de la "
                             "distribución entre LO y HI (resto de globales en su arranque) y "
                             "sigue desde el de menor χ². Evita quedarse en un mínimo local "
                             "cuando el δ de arranque está lejos. POR DEFECTO, si --free incluye "
                             f"delta: δ₀ ± {DELTA_SCAN_HALF_SPAN:g} mm/s, {DELTA_SCAN_POINTS} "
                             "puntos. El barrido completo queda en el resumen (delta_scan). "
                             "Solo 1D.")
    parser.add_argument("--no-delta-scan", action="store_true",
                        help="Sin el barrido de δ de arranque (refinado local desde --delta).")
    parser.add_argument("--sharp-doublet", action="append", default=[], metavar="δ,ΔEQ[,Γ]",
                        help="Añade un doblete nítido no regularizado (p. ej. el doblete "
                             "paramagnético junto a una P(BHF)). Repetible. Sin Γ usa --gamma.")
    parser.add_argument("--sharp-singlet", action="append", default=[], metavar="δ[,Γ]",
                        help="Añade un singlete nítido no regularizado. Repetible.")
    parser.add_argument("--block", action="append", default=[], metavar="CLAVE=VALOR,...",
                        help="Otro bloque de distribución de la misma variable con sus propios "
                             "globales, p. ej. Fe²⁺ junto a Fe³⁺ en P(ΔEQ): "
                             "--block delta=1.05,gamma=0.3,pmin=0,pmax=3.5,nbins=35. Claves: "
                             "delta, quad, bhf, gamma, pmin, pmax, nbins y, en vbf/gaussiana, n "
                             "(gaussianas del bloque, 1 por defecto). Lo que falte se toma del "
                             "bloque principal. Repetible. Solo histograma, vbf y gaussiana 1D; "
                             "regularización por bloques con α común.")
    parser.add_argument("--sharp-delta", type=float, default=None, help="δ de los sextetes nítidos; por defecto usa --delta")
    parser.add_argument("--sharp-quad", type=float, default=None, help="ΔEQ de los sextetes nítidos; por defecto usa --quad")
    parser.add_argument("--sharp-gamma", type=float, default=None, help="Γ de los sextetes nítidos; por defecto usa --gamma")

    parser.add_argument("--free", default="",
                        help="Parámetros a refinar alrededor del ajuste de P, separados por comas: "
                             "delta, quad, gamma, delta_slope, quad_slope, d23 (razón 2-5/3-4, "
                             "histograma, gaussiana o vbf 1D), sharp (δ, ΔEQ, BHF y Γ de cada nítido), uno a uno "
                             "sharp_delta, sharp_quad, sharp_bhf, sharp_gamma (p. ej. "
                             "--free sharp_delta,sharp_bhf deja Γ del nítido fija, como los demás "
                             "programas) y sharp_int2 (su razón 2-5/3-4, en el resumen como d23). "
                             "Es el mismo refinado global que la GUI "
                             "(refine_distribution_globals); el valor dado es el de arranque.")
    parser.add_argument("--scan-alpha", action="store_true", help="Además escanea α para una L-curve simple")
    parser.add_argument("--alpha-min", type=float, default=10.0 ** ALPHA_SCAN_LOG10[0])
    parser.add_argument("--alpha-max", type=float, default=10.0 ** ALPHA_SCAN_LOG10[1])
    parser.add_argument("--alpha-count", type=int, default=ALPHA_SCAN_POINTS)
    parser.add_argument("--plot", action="store_true", help="Guarda PNG con el espectro y la distribución")
    parser.add_argument("--edge-anchor", type=float, default=0.0, metavar="B",
                        help="Anclaje de los extremos de la malla (BETA1/BETA2 "
                             "de NORMOS-DIST): fuerza P->0 en el primer y "
                             "último bin. 0 = sin anclaje. Útil para que el "
                             "histograma no apile peso espurio en el borde.")
    parser.add_argument("--intensity-convention", choices=("depth", "area"),
                        default="depth",
                        help="Razones de intensidad entre líneas del kernel: "
                             "'depth' (profundidad, histórico) o 'area' (AREA, "
                             "convenio D13/D23 de NORMOS). Solo difieren si las "
                             "anchuras relativas no son 1.")
    parser.add_argument("--line-asym", type=float, default=0.0, metavar="A",
                        help="Asimetría de línea por interferencia (AKS de "
                             "NORMOS-SITE): el perfil se multiplica por "
                             "1 - A*(v-v0)/Γ. 0 = línea simétrica.")
    parser.add_argument("--sextet-pattern",
                        choices=sorted(set(SEXTET_PATTERNS) | set(SEXTET_PATTERN_ALIASES)),
                        default=DEFAULT_SEXTET_PATTERN,
                        help="Patrón de posiciones del sexteto del kernel: "
                             "'normos' (derivado de los momentos nucleares, como "
                             "NORMOS-SITE; por defecto) o 'legacy' (el histórico "
                             "de Fitbauer hasta la v5.2.4; 'alpha_fe' es su "
                             "alias). Una Vmax calibrada antes de la v5.2.5 se "
                             "usa con 'legacy' o multiplicada por 0.999623.")
    args = parser.parse_args()
    # Validación temprana: antes se detectaba tras completar el ajuste y
    # escribir 2 de los 3 ficheros de salida (cómputo perdido, salida parcial).
    if args.scan_alpha and args.shape != "histograma":
        parser.error("--scan-alpha solo aplica a --shape histograma "
                     "(las formas paramétricas no usan alpha).")
    if args.pair != "bhf-quad" and not args.dist_2d:
        parser.error("--pair solo aplica con --dist-2d.")
    if args.shape.startswith("czjzek") and (
            args.dist_2d or args.variable != "quad" or args.fixed_bhf > 0):
        parser.error("--shape czjzek/czjzek-ext solo aplica a --variable quad con "
                     "dobletes (--fixed-bhf 0), en 1D.")
    if args.shape == "lecaer" and (
            args.dist_2d or args.variable != "quad" or args.fixed_bhf <= 0):
        parser.error("--shape lecaer solo aplica a --variable quad con campo "
                     "(--fixed-bhf > 0), en 1D.")
    if args.fix_czjzek_sigma and args.czjzek_sigma is None:
        parser.error("--fix-czjzek-sigma requiere --czjzek-sigma.")
    if args.fix_czjzek_delta0 and args.czjzek_delta0 is None:
        parser.error("--fix-czjzek-delta0 requiere --czjzek-delta0.")
    if args.dist_2d and args.shape == "binomial":
        parser.error("--dist-2d admite --shape histograma, gaussiana o vbf.")
    sig_x = (args.vbf_sigma_min, args.vbf_sigma_max)
    sig_y = (args.vbf_sigma_min_y, args.vbf_sigma_max_y)
    if any(v < 0 for v in sig_x + sig_y):
        parser.error("--vbf-sigma-* no admite valores negativos (0 = automático).")
    if any(v > 0 for v in sig_x + sig_y) and args.shape not in ("gaussiana", "vbf"):
        parser.error("--vbf-sigma-* solo aplica a --shape gaussiana o vbf.")
    if any(v > 0 for v in sig_y) and not args.dist_2d:
        parser.error("--vbf-sigma-min-y/--vbf-sigma-max-y solo aplican con --dist-2d.")
    for lo, hi, name in ((*sig_x, "--vbf-sigma"), (*sig_y, "--vbf-sigma-*-y")):
        if lo > 0 and hi > 0 and hi <= lo:
            parser.error(f"{name}: σ máx ({hi:g}) debe ser mayor que σ mín ({lo:g}).")
    if (args.d13 != 3.0 or args.d23 != 2.0) and (
            args.shape not in D23_SHAPES or args.dist_2d):
        parser.error("--d13/--d23 solo aplican a --shape histograma, gaussiana o vbf (1D).")
    if (args.kernel_treatment != "1er_orden" and
            (args.shape != "histograma" or args.dist_2d)):
        parser.error("--kernel-treatment solo aplica a --shape histograma 1D.")
    args.free = [t.strip() for t in str(args.free).split(",") if t.strip()]
    unknown = [t for t in args.free if t not in FREE_CHOICES]
    if unknown:
        parser.error(f"--free: {', '.join(unknown)} no se reconoce "
                     f"(opciones: {', '.join(FREE_CHOICES)}).")
    if args.free and args.dist_2d and args.shape in ("gaussiana", "vbf"):
        parser.error("--free no aplica a las gaussianas 2D (ajustan δ/ΔEQ/Γ dentro).")
    if ({"delta_slope", "quad_slope"} & set(args.free)) and args.dist_2d:
        parser.error("--free delta_slope/quad_slope solo aplica en 1D.")
    if "d23" in args.free and (args.shape not in D23_SHAPES or args.dist_2d):
        parser.error("--free d23 solo aplica a --shape histograma, gaussiana o vbf 1D "
                     "(como --d23).")
    if "d23" in args.free and args.variable != "bhf" and args.fixed_bhf <= 0:
        parser.error("--free d23 necesita sextetes en el kernel (--variable bhf o --fixed-bhf > 0).")
    if "sharp_int2" in args.free and not args.sharp_bhf:
        parser.error("--free sharp_int2 requiere --sharp-bhf.")
    if "sharp" in args.free and not (args.sharp_bhf or args.sharp_doublet or args.sharp_singlet):
        parser.error("--free sharp requiere algún nítido (--sharp-bhf, --sharp-doublet o "
                     "--sharp-singlet).")
    try:
        args.sharp_doublet = [_floats(t, 2, 3, "--sharp-doublet") for t in args.sharp_doublet]
        args.sharp_singlet = [_floats(t, 1, 2, "--sharp-singlet") for t in args.sharp_singlet]
        args.block = [_block_spec(t) for t in args.block]
    except ValueError as exc:
        parser.error(str(exc))
    if args.no_delta_scan and args.delta_scan is not None:
        parser.error("--delta-scan y --no-delta-scan son incompatibles.")
    if args.delta_scan is not None:
        try:
            lo_s, hi_s, n_s = _floats(args.delta_scan, 3, 3, "--delta-scan")
        except ValueError as exc:
            parser.error(str(exc))
        if int(n_s) < 2 or hi_s <= lo_s:
            parser.error("--delta-scan: hace falta LO < HI y N ≥ 2.")
        if args.dist_2d:
            parser.error("--delta-scan solo aplica en 1D.")
        args.delta_scan = (lo_s, hi_s, int(n_s))
    if args.block and (args.dist_2d or args.shape not in ("histograma", "vbf", "gaussiana")):
        parser.error("--block solo aplica a --shape histograma, vbf o gaussiana 1D.")
    if any(t.startswith("block") for t in args.free) and not args.block:
        parser.error("--free block_* requiere --block.")
    if args.source_polarized and (
            args.shape != "histograma" or args.dist_2d
            or args.variable != "bhf"
            or args.kernel_treatment != "1er_orden"):
        parser.error("--source-polarized solo aplica a --shape histograma 1D "
                     "con --variable bhf y kernel 1er_orden.")
    return args


#: Réplicas Monte Carlo para la σ de los momentos del histograma (= banda de la GUI).
MOMENT_REPLICAS = 100

#: Lo que admite ``--free``.
#: Formas cuyo kernel admite la razón de líneas D13/D23 (1D).
D23_SHAPES = ("histograma", "gaussiana", "vbf")

FREE_CHOICES = ("delta", "quad", "gamma", "delta_slope", "quad_slope", "d23", "sharp",
                "sharp_delta", "sharp_quad", "sharp_bhf", "sharp_gamma", "sharp_int2",
                "block", "block_delta", "block_quad", "block_bhf", "block_gamma")

#: Claves de ``--block`` (``n`` = gaussianas del bloque en vbf/gaussiana).
BLOCK_ARG_KEYS = {"delta": float, "quad": float, "bhf": float, "gamma": float,
                  "pmin": float, "pmax": float, "nbins": int, "n": int}


def _floats(text: str, nmin: int, nmax: int, flag: str) -> list[float]:
    vals = [float(t) for t in str(text).split(",") if t.strip()]
    if not nmin <= len(vals) <= nmax:
        raise ValueError(f"{flag} {text!r}: se esperan {nmin}–{nmax} números separados por comas.")
    return vals


def _block_spec(text: str) -> dict:
    out = {}
    for part in str(text).split(","):
        if not part.strip():
            continue
        if "=" not in part:
            raise ValueError(f"--block {text!r}: cada elemento es CLAVE=VALOR.")
        k, val = (t.strip() for t in part.split("=", 1))
        if k not in BLOCK_ARG_KEYS:
            raise ValueError(f"--block: clave {k!r} no reconocida "
                             f"(opciones: {', '.join(BLOCK_ARG_KEYS)}).")
        out["n_components" if k == "n" else k] = BLOCK_ARG_KEYS[k](val)
    return out

#: Parámetros de cada nítido que libera ``--free sharp_<nombre>`` (``sharp``: todos).
SHARP_FREE = {"sharp_delta": "delta", "sharp_quad": "quad", "sharp_bhf": "bhf",
              "sharp_gamma": "gamma1"}


def outer_specs_for(args, sharp_components) -> list[tuple[str, str, float, float]]:
    """``specs`` del refinado global para ``--free``, con las mismas reglas y
    cotas por defecto que la GUI: no se refina una variable de la malla, las
    pendientes solo si tienen sentido con la variable, Γ en log."""
    from core.params import COMPONENT_PARAM_SPECS
    ds = effective_distribution_specs()
    free = set(args.free)
    dist_vars = PAIRS_2D[args.pair] if args.dist_2d else (args.variable,)
    specs: list[tuple[str, str, float, float]] = []
    for name in ("delta", "quad"):
        if name in free and name not in dist_vars:
            specs.append((f"dist_{name}", "lin", ds[name].lo, ds[name].hi))
    if "gamma" in free:
        specs.append(("dist_gamma", "loggamma", ds["gamma"].lo, ds["gamma"].hi))
    if "delta_slope" in free and args.variable in ("bhf", "quad"):
        specs.append(("dist_delta_slope", "lin", -0.02, 0.02))
    if "quad_slope" in free and args.variable in ("bhf", "delta"):
        specs.append(("dist_quad_slope", "lin", -0.02, 0.02))
    if "d23" in free:
        # Razón 2-5/3-4 del kernel (0 = momentos ∥ γ, 4 = ⊥, 2 = polvo).
        specs.append(("dist_d23", "lin", 0.0, 4.0))
    if "sharp_int2" in free:
        # Razón 2-5/3-4 de cada nítido SEXTETE (convenio del motor: int2_rel =
        # D23/2). Un doblete usaría ese valor para su segunda línea y un
        # singlete no la tiene: antes se añadían también y contaban como
        # parámetros externos.
        for pos, comp in enumerate(sharp_components):
            if comp.get("kind", "Sextete") != "Sextete":
                continue
            comp.setdefault("int2_rel", 1.0)
            specs.append((f"sharp:{pos}:int2_rel", "lin", 0.0, 2.0))
    sharp_names = [p for key, p in SHARP_FREE.items() if "sharp" in free or key in free]
    if sharp_names:
        for pos, _comp in enumerate(sharp_components):
            kind = _comp.get("kind", "Sextete")
            for pname in sharp_names:
                # Un doblete no tiene campo; un singlete, ni campo ni cuadrupolo.
                if (pname == "bhf" and kind != "Sextete") or (pname == "quad" and kind == "Singlete"):
                    continue
                spec = COMPONENT_PARAM_SPECS[pname]
                lo = max(spec.lo, 1e-4) if pname == "gamma1" else spec.lo
                specs.append((f"sharp:{pos}:{pname}",
                              "loggamma" if pname == "gamma1" else "lin", lo, spec.hi))
    # Globales de cada bloque adicional (la variable de la malla no se refina).
    for pos, _b in enumerate(getattr(args, "block", None) or []):
        for name in ("delta", "quad", "bhf"):
            if ("block" in free and name == "delta") or f"block_{name}" in free:
                if name not in dist_vars and not (name == "bhf" and args.variable != "quad"):
                    lo_b, hi_b = ((ds[name].lo, ds[name].hi) if name in ds else (0.0, 80.0))
                    specs.append((f"block:{pos}:{name}", "lin", lo_b, hi_b))
        if "block" in free or "block_gamma" in free:
            specs.append((f"block:{pos}:gamma", "loggamma", ds["gamma"].lo, ds["gamma"].hi))
    return specs


def refine_globals(args, fit_at, specs, base, sigma=None,
                   use_scan: bool = True) -> tuple[object, dict, dict]:
    """Refinado global con el motor: (resultado, valores finales, resumen).

    Tras un barrido de δ (``args.delta_scan_result``) que eligió otro δ se
    refina desde los dos arranques y queda el de menor χ²
    (:func:`refine_from_best_start`); lo dice ``delta_scan.kept``."""
    # Máxima entropía: bucle externo con Tikhonov y entropía solo en la P
    # final (su resolvedor deja el bucle quieto; ver refine_distribution_globals).
    outer_tik = args.reg_mode == "maxent" and args.shape == "histograma" and not args.dist_2d
    fit_outer = (lambda vals, final: fit_at(vals, final, "tikhonov")) if outer_tik else None

    def refine(b):
        return refine_distribution_globals(
            fit_at, specs, b, is_2d=bool(args.dist_2d), run_fit_outer=fit_outer,
            sigma=sigma,        # mismo χ² ponderado que el ajuste interno
            # Ajuste interno no lineal: paso de la jacobiana mayor que su tolerancia.
            diff_step=None if args.shape == "histograma" else OUTER_DIFF_STEP_PARAMETRIC)

    scan = getattr(args, "delta_scan_result", None)
    if use_scan and scan and any(k == "dist_delta" for k, *_ in specs):
        res, pick = refine_from_best_start(refine, base, scan, sigma)
        scan.update(pick)
    else:
        res = refine(base)
    if args.shape in ("vbf", "gaussiana") and not args.dist_2d:
        # Gaussianas y globales juntos desde lo refinado (vbf_joint_polish):
        # el bucle solo se paraba donde saltaba el ajuste interno.
        prev_init = getattr(args, "vbf_initial", None)

        def fit_joint(vals, init, free):
            args.vbf_initial, args.vbf_free_globals = init, free
            try:
                return fit_at(vals, False)
            finally:
                args.vbf_free_globals = None

        def refine_warm(vals, init):
            args.vbf_initial = init
            return refine(vals)

        out, jinfo = vbf_joint_polish(fit_joint, refine_warm, specs, res.values, res.result,
                                      sigma, d23_per_int2=2.0 * args.d13 / 3.0)
        if out is not None:
            res = out
        else:
            args.vbf_initial = prev_init
        jinfo.pop("initial", None)
        args.vbf_joint = jinfo
    info: dict = {"parameters": {}, "budget_exhausted": bool(res.opt.get("exhausted")),
                  "outer_reg_mode": "tikhonov" if outer_tik else None}
    cov = None
    if "jac" in res.opt:
        cov = global_parameter_covariance(
            res.opt["jac"], res.opt["fun"],
            float(getattr(res.result, "effective_dof", None) or 0.0))
    for i, (key, kind, lo, hi) in enumerate(specs):
        value = float(np.exp(res.x[i])) if kind == "loggamma" else float(res.x[i])
        err = None
        if cov is not None and cov[i, i] >= 0:
            err = float(np.sqrt(cov[i, i])) * (value if kind == "loggamma" else 1.0)
        tol = 1e-6 * max(float(res.hi[i] - res.lo[i]), 1e-9)
        at_bound = bool(min(res.x[i] - res.lo[i], res.hi[i] - res.x[i]) < tol)
        info["parameters"][key] = {"value": value, "error": err, "bounds": [lo, hi],
                                   "at_bound": at_bound}
    args.outer_specs, args.outer_opt = list(specs), dict(res.opt or {})
    return res.result, res.values, info


def blocks_summary(args, result, delta, quad, gamma) -> list[dict]:
    """Un registro por bloque de distribución (el principal es el 0): globales
    de su kernel, nodos ``[x, masa]`` (masa = peso × ancho de bin, como el
    área de P) y momentos con sus σ (las del principal son las de ``moments``)."""
    out = []
    specs, opt = getattr(args, "outer_specs", None), getattr(args, "outer_opt", None)
    errs = [moments_with_errors(result, specs, opt)] + block_moments_with_errors(result, specs, opt)
    main = {"block": 0, "delta": delta, "quad": quad, "gamma": gamma,
            "centers": np.asarray(result.bhf_centers), "weights": np.asarray(result.weights)}
    rows = [main] + [{"block": i + 1, **b} for i, b in enumerate(getattr(result, "blocks", None) or [])]
    for b in rows:
        c = np.asarray(b["centers"], dtype=float); w = np.maximum(np.asarray(b["weights"], dtype=float), 0.0)
        step = float(c[1] - c[0]) if c.size > 1 else 1.0
        mom = distribution_moments(c, w)
        rec = {"block": b["block"], "delta": float(b["delta"]), "gamma": float(b["gamma"]),
               "quad": (None if args.variable == "quad" else float(b.get("quad", 0.0) or 0.0)),
               "pmin": float(c[0] - step / 2) + 0.0, "pmax": float(c[-1] + step / 2), "nbins": int(c.size),
               "nodes": [[float(x), float(m)] for x, m in zip(c, w * step)],
               "mean": mom.get("mean"), "std": mom.get("std")}
        e = errs[b["block"]] if b["block"] < len(errs) else {}
        for k in ("mean_err", "std_err", "corr_mean_std", "method", "includes_globals"):
            if k in e:
                rec[k] = e[k]
        if b.get("vbf_components") is not None:
            rec["vbf_components"] = [list(t) for t in b["vbf_components"]]
        out.append(rec)
    return out


def area_split_summary(args, result, gamma, sharp_components) -> list[dict]:
    """Reparto del área completa (capa fina, absorción normalizada × mm/s)
    entre la distribución y cada nítido, como la GUI: P = Σ pesos × área de
    una columna del kernel (con su razón de líneas); cada nítido, su peso ×
    el área de su columna, sin recortar al rango medido."""
    profile = "Lorentz" if args.shape == "gaussiana" else args.profile
    int2_rel = int3_rel = 1.0
    if args.shape in D23_SHAPES and not args.dist_2d:
        int3_rel = 3.0 / args.d13
        int2_rel = 3.0 * args.d23 / (2.0 * args.d13)
    rows = [("P", 0, distribution_absorption_area(
        np.ravel(result.weights), gamma, profile, args.voigt_sigma, int2_rel, int3_rel))]
    for i, b in enumerate(getattr(result, "blocks", None) or []):
        rows.append((f"P block {i + 1}", f"block {i + 1}", distribution_absorption_area(
            np.ravel(b["weights"]), float(b["gamma"]), profile, args.voigt_sigma,
            int2_rel, int3_rel)))
    sw = [] if getattr(result, "sharp_weights", None) is None else list(result.sharp_weights)
    for i, area in enumerate(sharp_component_areas(sharp_components[:len(sw)], sw,
                                                   profile, args.voigt_sigma)):
        kind = sharp_components[i].get("kind", "Sextete")
        rows.append((f"sharp {i + 1} ({kind})", i + 1, area))
    return [{"name": n, "index": i, "area_mm_s": a, "percent": pct}
            for n, i, a, pct in area_shares(rows)]


def save_dat(path: Path, header: str, data: np.ndarray) -> None:
    np.savetxt(path, data, header=header, comments="# ", fmt="%.10g")


def _alpha_arg(text: str):
    """«auto» o un número positivo."""
    if str(text).strip().lower() == "auto":
        return "auto"
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("α debe ser un número o «auto»") from None
    if value < 0:
        raise argparse.ArgumentTypeError("α no puede ser negativo")
    return value


#: α cuando «auto» no barre (formas paramétricas, que no lo usan, o un barrido de
#: menos de 3 puntos): el de la GUI por defecto.
ALPHA_AUTO_FALLBACK = 1e3


def delta_start_scan(args, v, y, *, delta, quad, gamma, bmin, bmax, sharp_components,
                     sigma, blocks=None) -> float:
    """δ de arranque de la distribución con menor χ² en la rejilla de
    ``--delta-scan`` (α = el pedido, o ALPHA_AUTO_FALLBACK si es «auto»).
    Guarda la tabla en ``args.delta_scan_result`` para el resumen."""
    lo, hi, n = args.delta_scan
    a = argparse.Namespace(**{**vars(args), "band_replicas": 0,
                              "alpha": (ALPHA_AUTO_FALLBACK if args.alpha == "auto"
                                        else args.alpha)})
    scan = core_delta_start_scan(
        lambda d0: run_fit_1d(a, v, y, delta=d0, quad=quad, gamma=gamma, bmin=bmin,
                              bmax=bmax, sharp_components=sharp_components, sigma=sigma,
                              blocks=blocks),
        np.linspace(lo, hi, n), sigma)
    args.delta_scan_result = {"start_given": float(delta), "alpha_used": float(a.alpha),
                              "default": bool(getattr(args, "delta_scan_default", False)),
                              **scan}
    return scan["chosen"]


def alpha_scan(args, v, y, *, delta, quad, gamma, bmin, bmax, sharp_components, sigma,
               blocks=None):
    """Barrido de α del histograma: (filas del .dat, elección de choose_alpha).

    En 2D se barre α_B con α_Q = α_B, salvo un ``--alpha-quad`` dado a mano,
    que queda fijo; la columna del pico es la de la primera variable.
    """
    alphas = np.logspace(np.log10(args.alpha_min), np.log10(args.alpha_max), args.alpha_count)
    if args.dist_2d:
        scans = [run_fit_2d(argparse.Namespace(**{**vars(args), "alpha": float(a)}),
                            v, y, delta=delta, quad=quad, gamma=gamma, bmin=bmin, bmax=bmax,
                            sharp_components=sharp_components, sigma=sigma)
                 for a in alphas]
    else:
        scans = [run_fit_1d_alpha(args, v, y, delta=delta, quad=quad, gamma=gamma,
                                  bmin=bmin, bmax=bmax, sharp_components=sharp_components,
                                  alpha=float(a), sigma=sigma, blocks=blocks)
                 for a in alphas]
    reg_lc = "tikhonov" if args.dist_2d else args.reg_mode
    resid, rough, chi2r = lcurve_metrics(scans, sigma, reg_lc)
    rows = []
    for a, r, res_n, rough_n in zip(alphas, scans, resid, rough):
        sharp_total = 0.0 if r.sharp_weights is None else float(np.sum(r.sharp_weights))
        w = np.asarray(r.weights, dtype=float)
        peak = (r.bhf_centers[int(np.argmax(w.sum(axis=1)))] if w.ndim == 2
                else r.bhf_centers[int(np.argmax(w))])
        rows.append((float(a), r.rms, res_n, rough_n, r.baseline, r.slope, peak, sharp_total))
    choice = (choose_alpha(alphas, resid, rough, chi2r, len(y), reg_mode=reg_lc)
              if alphas.size >= 3 else None)
    return np.array(rows), choice


def write_alpha_scan(args, out_prefix: Path, summary: dict, scan_rows, alpha_choice,
                     var_label: str) -> None:
    """Con ``--scan-alpha``: el ``*_alpha_scan.dat`` (y su PNG) y la sugerencia."""
    if not args.scan_alpha or scan_rows is None:
        return
    lcurve_path = out_prefix.with_name(out_prefix.name + "_alpha_scan.dat")
    save_dat(lcurve_path, f"alpha rms norm_residual norm_LP baseline slope peak_{var_label} "
             "sharp_amplitude_sum", scan_rows)
    suggested_alpha = None if alpha_choice is None else alpha_choice["alpha"]
    summary["alpha_scan_file"] = str(lcurve_path)
    summary["suggested_alpha_lcurve"] = suggested_alpha
    if args.plot:
        lcurve_png_path = out_prefix.with_name(out_prefix.name + "_alpha_scan.png")
        maybe_plot_lcurve(lcurve_png_path, scan_rows, suggested_alpha)
        summary["alpha_scan_plot_file"] = str(lcurve_png_path)


def maybe_plot_lcurve(path: Path, curve_rows: np.ndarray, suggested_alpha: float | None) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = np.asarray(curve_rows, dtype=float)
    alpha, rms, misfit, rough = rows[:, 0], rows[:, 1], rows[:, 2], rows[:, 3]
    fig, (ax0, ax1) = plt.subplots(1, 2, figsize=(10, 4.2))
    sc = ax0.scatter(rough, misfit, c=np.log10(alpha), cmap="viridis", s=36)
    ax0.plot(rough, misfit, "-", color="0.55", lw=0.8, zorder=0)
    ax0.set_xscale("log")
    ax0.set_yscale("log")
    ax0.set_xlabel("||L P||")
    ax0.set_ylabel("||residuo||")
    ax0.set_title("L-curve")
    ax0.grid(True, alpha=0.3)
    fig.colorbar(sc, ax=ax0, label="log10(alpha)")

    ax1.loglog(alpha, rms, "-o", ms=3.5)
    if suggested_alpha is not None:
        ax1.axvline(suggested_alpha, color="crimson", ls="--", lw=1.2, label=f"sugerido {suggested_alpha:g}")
        ax1.legend()
    ax1.set_xlabel("alpha")
    ax1.set_ylabel("RMS")
    ax1.set_title("RMS vs regularizacion")
    ax1.grid(True, which="both", alpha=0.3)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def maybe_plot(path: Path, v: np.ndarray, y: np.ndarray, fit: np.ndarray, B: np.ndarray, Pn: np.ndarray) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    residual = y - fit
    fig = plt.figure(figsize=(9, 7))
    gs = fig.add_gridspec(3, 1, height_ratios=[3.0, 0.8, 1.8], hspace=0.08)
    ax = fig.add_subplot(gs[0])
    axr = fig.add_subplot(gs[1], sharex=ax)
    axp = fig.add_subplot(gs[2])

    ax.plot(v, y, ".", ms=3.5, color="black", label="datos")
    ax.plot(v, fit, "-", lw=2.0, color="crimson", label="ajuste P(BHF)")
    ax.set_ylabel("Transmision norm.")
    ax.grid(True, alpha=0.3)
    ax.legend()
    ax.tick_params(labelbottom=False)

    axr.axhline(0, color="0.35", lw=0.8)
    axr.plot(v, residual, "-", lw=1.0, color="tab:orange")
    axr.set_ylabel("res.")
    axr.set_xlabel("Velocidad (mm/s)")
    axr.grid(True, alpha=0.3)

    axp.plot(B, Pn, "-o", ms=3.0, color="tab:blue")
    axp.fill_between(B, Pn, 0, color="tab:blue", alpha=0.18)
    axp.set_xlabel("BHF (T)")
    axp.set_ylabel("P(BHF) norm.")
    axp.grid(True, alpha=0.3)

    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def run_fit_2d(args, v, y, *, delta, quad, gamma, bmin, bmax, sharp_components,
               sigma=None):
    """Ajuste 2D (pareja de --pair): histograma regularizado o gaussianas bivariantes."""
    x_var, y_var = PAIRS_2D[args.pair]
    # Sin BHF en la pareja, el kernel usa el campo fijo (0 → dobletes), como la GUI.
    kernel = dict(variable_x=x_var, variable_y=y_var,
                  bhf=(args.fixed_bhf if "bhf" not in (x_var, y_var) else BHF_DEFAULT_T))
    if args.shape in ("gaussiana", "vbf"):
        return fit_vbf_2d_distribution(
            v, y,
            n_components=(1 if args.shape == "gaussiana" else args.vbf_components),
            **kernel,
            delta=delta, quad=quad, gamma=gamma,
            bmin=bmin, bmax=bmax, nbins_bhf=args.nbins,
            qmin=args.qmin, qmax=args.qmax, nbins_quad=args.nbins_quad,
            fit_baseline=not args.no_fit_baseline,
            fit_slope=not args.no_fit_slope,
            baseline=args.baseline, slope=args.slope,
            sharp_components=sharp_components,
            profile=args.profile, voigt_sigma=args.voigt_sigma,
            sigma_x_min=args.vbf_sigma_min, sigma_x_max=args.vbf_sigma_max,
            sigma_y_min=args.vbf_sigma_min_y, sigma_y_max=args.vbf_sigma_max_y,
            sigma=sigma,
        )
    result = fit_bhf_quad_distribution(
        v, y,
        **kernel,
        delta=delta, quad=quad, gamma=gamma,
        bmin=bmin, bmax=bmax, nbins_bhf=args.nbins,
        qmin=args.qmin, qmax=args.qmax, nbins_quad=args.nbins_quad,
        alpha_bhf=args.alpha,
        alpha_quad=args.alpha if args.alpha_quad is None else args.alpha_quad,
        fit_baseline=not args.no_fit_baseline,
        fit_slope=not args.no_fit_slope,
        baseline=args.baseline, slope=args.slope,
        sharp_components=sharp_components,
        profile=args.profile, voigt_sigma=args.voigt_sigma,
        sigma=sigma,
    )
    return result


def run_fit_1d(args, v, y, *, delta, quad, gamma, bmin, bmax, sharp_components,
               sigma=None, blocks=None):
    """Enruta el ajuste 1D según --shape al motor moderno."""
    # --no-fit-baseline/--no-fit-slope aplican a TODAS las formas: antes solo
    # el histograma los recibía y en vbf/gaussiana/binomial se ignoraban en
    # silencio (el baseline se ajustaba libre aunque el usuario lo fijara).
    common = dict(
        variable=args.variable,
        delta=delta,
        quad=(0.0 if args.variable == "quad" else quad),
        bhf=args.fixed_bhf,
        gamma=gamma,
        pmin=bmin, pmax=bmax, nbins=args.nbins,
        baseline=args.baseline, slope=args.slope,
        fit_baseline=not args.no_fit_baseline,
        fit_slope=not args.no_fit_slope,
        sharp_components=sharp_components,
        # Pesos Poisson, como la interfaz: sin ellos la CLI y la GUI daban
        # resultados distintos con los mismos datos.
        sigma=sigma,
    )
    # Textura del kernel (convenio NORMOS D13/D23, ratios de área con
    # anchuras iguales): int3_rel = 3/D13, int2_rel = 3·D23/(2·D13)
    # (banco NORMOS-2, serie L6: DIST admite D23≠2 y el kernel clásico
    # 3:2:1 sesgaba ⟨B⟩ ~1.5 T y σ hasta +4 T). Histograma, gaussiana y VBF.
    if args.d13 <= 0:
        raise SystemExit("FAIL  --d13 debe ser > 0")
    int3_rel = 3.0 / args.d13
    int2_rel = 3.0 * args.d23 / (2.0 * args.d13)
    if args.shape == "histograma":
        return fit_hyperfine_distribution(
            v, y, alpha=args.alpha,
            reg_mode=args.reg_mode, edge_anchor=args.edge_anchor,
            profile=args.profile, voigt_sigma=args.voigt_sigma,
            delta_slope=args.delta_slope, quad_slope=args.quad_slope,
            int2_rel=int2_rel, int3_rel=int3_rel,
            kernel_treatment=("polarized" if args.source_polarized
                              else "hamiltonian"
                              if args.kernel_treatment == "hamiltoniano"
                              else "1st_order"),
            kernel_eta=args.kernel_eta,
            source_bhf=args.source_bhf,
            source_theta=args.source_theta,
            absorber_theta=args.absorber_theta,
            extra_blocks=blocks or None,
            band_replicas=int(getattr(args, "band_replicas", 0) or 0),
            **common)
    if args.shape in ("vbf", "gaussiana"):
        gaussian = args.shape == "gaussiana"
        return fit_vbf_hyperfine_distribution(
            v, y,
            n_components=1 if gaussian else max(1, args.vbf_components),
            profile="Lorentziana" if gaussian else args.profile,
            voigt_sigma=args.voigt_sigma,
            delta_slope=args.delta_slope, quad_slope=args.quad_slope,
            shape="Gaussiana" if gaussian else "VBF",
            sigma_min=args.vbf_sigma_min, sigma_max=args.vbf_sigma_max,
            int2_rel=int2_rel, int3_rel=int3_rel,
            extra_blocks=([{**b, "n_components": 1} for b in blocks] if gaussian and blocks
                          else blocks or None),
            initial_components=getattr(args, "vbf_initial", None),
            free_globals=getattr(args, "vbf_free_globals", None),
            **common)
    if args.shape in ("czjzek", "czjzek-ext", "lecaer"):
        return fit_czjzek_hyperfine_distribution(
            v, y, extended=args.shape == "czjzek-ext",
            lecaer=args.shape == "lecaer", kernel_eta=args.kernel_eta,
            czjzek_sigma=args.czjzek_sigma, fit_czjzek_sigma=not args.fix_czjzek_sigma,
            czjzek_delta0=args.czjzek_delta0, fit_czjzek_delta0=not args.fix_czjzek_delta0,
            profile=args.profile, voigt_sigma=args.voigt_sigma,
            delta_slope=args.delta_slope, quad_slope=args.quad_slope,
            **common)
    if args.shape == "binomial":
        return fit_binomial_hyperfine_distribution(
            v, y, profile=args.profile, voigt_sigma=args.voigt_sigma,
            conc=args.binomial_conc / 100.0, fit_conc=args.fit_conc,
            n_neighbors=args.binomial_neighbors,
            start=args.binomial_start, step=args.binomial_step,
            delta_slope=args.delta_slope, quad_slope=args.quad_slope,
            **common)
    raise ValueError(f"forma no reconocida: {args.shape}")


def main() -> None:
    args = parse_args()
    # El convenio de posiciones envuelve todo el ajuste y se restaura al salir.
    with sextet_pattern(args.sextet_pattern), \
            intensity_convention(args.intensity_convention), \
            line_asymmetry(args.line_asym), \
            channel_integration(args.channel_sub):
        _run(args)


def _run(args) -> None:
    in_path = args.input
    if not in_path.exists():
        raise SystemExit(f"FAIL  {in_path}: fichero de espectro no encontrado")
    out_prefix = args.out_prefix or in_path.with_suffix("")
    out_prefix = Path(str(out_prefix) + "_bhf") if args.out_prefix is None else out_prefix

    sidecar = read_normos_sidecar_params(in_path)
    delta = float(args.delta if args.delta is not None else sidecar.get("delta", 0.0))
    quad = float(args.quad if args.quad is not None else sidecar.get("quad", 0.0))
    # Mismo default de Γ que la GUI y el pipeline web (fuente única en core.params).
    _gamma_default = float(effective_distribution_specs()["gamma"].default)
    gamma = float(args.gamma if args.gamma is not None else sidecar.get("gamma", _gamma_default))
    # Rango de la malla por defecto según la variable (T para BHF, mm/s para ΔEQ/IS).
    if args.dist_2d:
        x_var, y_var = PAIRS_2D[args.pair]
        con_campo = "bhf" in (x_var, y_var) or args.fixed_bhf > 0
        _rango_defecto = _span_2d(x_var, con_campo)
        _rango_y = _span_2d(y_var, con_campo)
        if args.qmin is None:
            args.qmin = _rango_y[0]
        if args.qmax is None:
            args.qmax = _rango_y[1]
    else:
        _rango_defecto = DIST_VAR_DEFAULT_SPAN[args.variable]
    bmin = float(args.bmin) if args.bmin is not None else _rango_defecto[0]
    bmax = float(args.bmax) if args.bmax is not None else _rango_defecto[1]

    v, y, folded, center, vmax, norm, sigma = load_spectrum(in_path, args)
    if args.unweighted:
        sigma = None

    sharp_components = make_sharp_components(
        args.sharp_bhf,
        delta=delta,
        quad=quad,
        gamma=gamma,
        sharp_delta=args.sharp_delta,
        sharp_quad=args.sharp_quad,
        sharp_gamma=args.sharp_gamma,
    )
    for vals in args.sharp_doublet:
        sharp_components.append({"kind": "Doblete", "delta": vals[0], "quad": vals[1],
                                 "gamma": vals[2] if len(vals) > 2 else gamma})
    for vals in args.sharp_singlet:
        sharp_components.append({"kind": "Singlete", "delta": vals[0], "quad": 0.0,
                                 "gamma": vals[1] if len(vals) > 1 else gamma})
    # Bloques adicionales, completos (lo que falta, del principal) para que el
    # bucle externo pueda refinar sus globales.
    blocks = distribution_blocks_spec(
        args.block, delta=delta, quad=(0.0 if args.variable == "quad" else quad),
        bhf=args.fixed_bhf, gamma=gamma, pmin=bmin, pmax=bmax, nbins=args.nbins,
        delta_slope=args.delta_slope, quad_slope=args.quad_slope,
        n_components=1) if args.block else []

    base = {"delta": delta, "quad": quad, "gamma": gamma,
            "delta_slope": args.delta_slope, "quad_slope": args.quad_slope,
            "d23": args.d23, "sharp": sharp_components, "blocks": blocks}
    specs = outer_specs_for(args, sharp_components)
    refined_info = None

    # α automático: barrido con los valores de arranque, antes del refinado.
    if (args.delta_scan is None and not args.no_delta_scan and not args.dist_2d
            and "delta" in args.free):
        # Por defecto con δ libre: el refinado es local y un δ de arranque
        # lejano lo deja en otro mínimo (OMBD8-000201).
        args.delta_scan = (delta - DELTA_SCAN_HALF_SPAN, delta + DELTA_SCAN_HALF_SPAN,
                           DELTA_SCAN_POINTS)
        args.delta_scan_default = True
    if args.delta_scan is not None:
        delta = delta_start_scan(args, v, y, delta=delta, quad=quad, gamma=gamma,
                                 bmin=bmin, bmax=bmax, sharp_components=sharp_components,
                                 sigma=sigma, blocks=blocks)
        base["delta"] = delta

    scan_rows, alpha_choice = None, None
    if args.shape == "histograma" and (args.alpha == "auto" or args.scan_alpha):
        a_req = args.alpha
        if a_req == "auto":
            args.alpha = ALPHA_AUTO_FALLBACK        # solo para el barrido (no lo usa)
        scan_rows, alpha_choice = alpha_scan(
            args, v, y, delta=delta, quad=quad, gamma=gamma, bmin=bmin, bmax=bmax,
            sharp_components=sharp_components, sigma=sigma, blocks=blocks)
        args.alpha = a_req
    alpha_was_auto = args.alpha == "auto"
    if args.alpha == "auto":
        if alpha_choice is not None:
            args.alpha = alpha_choice["alpha"]
            args.alpha_selection = {
                "alpha": alpha_choice["alpha"], "rule": alpha_choice["rule"],
                "alpha_corner": float(scan_rows[alpha_choice["corner"], 0]),
                "alpha_discrepancy": float(scan_rows[alpha_choice["discrepancy"], 0]),
                "chi2r_threshold": alpha_choice["threshold"]}
        else:
            args.alpha = ALPHA_AUTO_FALLBACK
            args.alpha_selection = {"alpha": ALPHA_AUTO_FALLBACK, "rule": "default"}

    def fit_at(vals: dict, _final: bool, reg_mode: str | None = None):
        a = argparse.Namespace(**{**vars(args), "delta_slope": vals["delta_slope"],
                                  "quad_slope": vals["quad_slope"], "d23": vals["d23"],
                                  "reg_mode": reg_mode or args.reg_mode,
                                  "band_replicas": args.moment_replicas if _final else 0})
        if args.dist_2d:
            return run_fit_2d(a, v, y, delta=vals["delta"], quad=vals["quad"],
                              gamma=vals["gamma"], bmin=bmin, bmax=bmax,
                              sharp_components=vals["sharp"], sigma=sigma)
        return run_fit_1d(a, v, y, delta=vals["delta"], quad=vals["quad"], gamma=vals["gamma"],
                          bmin=bmin, bmax=bmax, sharp_components=vals["sharp"], sigma=sigma,
                          blocks=vals.get("blocks"))

    if specs:
        refined, vals, refined_info = refine_globals(args, fit_at, specs, base, sigma)
        delta, quad, gamma = vals["delta"], vals["quad"], vals["gamma"]
        blocks = vals.get("blocks") or blocks
        args.delta_slope, args.quad_slope = vals["delta_slope"], vals["quad_slope"]
        args.d23 = vals["d23"]
        sharp_components = vals["sharp"] or []
        args.refined_globals = refined_info
        if alpha_was_auto and not args.dist_2d and args.shape == "histograma":
            # α automático elegido de nuevo con los globales YA refinados: el
            # de antes se eligió con los del arranque, que el refinado
            # descarta (con otro δ de arranque salía otro α y otro χ²). Si
            # cambia, se refina otra vez desde los valores refinados.
            alpha0 = float(args.alpha)
            rows2, choice2 = alpha_scan(
                args, v, y, delta=delta, quad=quad, gamma=gamma, bmin=bmin, bmax=bmax,
                sharp_components=sharp_components, sigma=sigma, blocks=blocks)
            if choice2 is not None:
                scan_rows, alpha_choice = rows2, choice2
                args.alpha_selection = {
                    "alpha": choice2["alpha"], "rule": choice2["rule"],
                    "alpha_corner": float(rows2[choice2["corner"], 0]),
                    "alpha_discrepancy": float(rows2[choice2["discrepancy"], 0]),
                    "chi2r_threshold": choice2["threshold"],
                    "chosen_at": "refined_globals", "alpha_at_start": alpha0}
                if not np.isclose(float(choice2["alpha"]), alpha0):
                    args.alpha = float(choice2["alpha"])
                    refined, vals, refined_info = refine_globals(
                        args, fit_at, specs, vals, sigma, use_scan=False)
                    delta, quad, gamma = vals["delta"], vals["quad"], vals["gamma"]
                    blocks = vals.get("blocks") or blocks
                    args.delta_slope, args.quad_slope = vals["delta_slope"], vals["quad_slope"]
                    args.d23 = vals["d23"]
                    sharp_components = vals["sharp"] or []
                    args.refined_globals = refined_info

    if args.dist_2d:
        result2d = refined if specs else run_fit_2d(
            args, v, y, delta=delta, quad=quad, gamma=gamma,
            bmin=bmin, bmax=bmax, sharp_components=sharp_components, sigma=sigma)
        args.alpha_scan_rows, args.alpha_scan_choice = scan_rows, alpha_choice
        args.fit_sigma = sigma
        write_outputs_2d(args, in_path, out_prefix, v, y, folded, center, vmax, norm,
                         delta, quad, gamma, bmin, bmax, result2d)
        return

    result = refined if specs else run_fit_1d(
        argparse.Namespace(**{**vars(args), "band_replicas": args.moment_replicas}),
        v, y, delta=delta, quad=quad, gamma=gamma,
        bmin=bmin, bmax=bmax, sharp_components=sharp_components, sigma=sigma,
        blocks=blocks)

    var_label = {"quad": "DeltaEQ_mm_s", "delta": "IS_mm_s"}.get(
        args.variable, "BHF_T")
    var_unit = "T" if args.variable == "bhf" else "mm/s"

    spectrum_path = out_prefix.with_name(out_prefix.name + "_spectrum.dat")
    distribution_path = out_prefix.with_name(out_prefix.name + "_distribution.dat")
    summary_path = out_prefix.with_name(out_prefix.name + "_summary.json")
    save_dat(
        spectrum_path,
        "velocidad_mm_s datos_norm ajuste_norm residuo cuentas_dobladas",
        np.column_stack([v, y, result.fitted_curve, result.residuals, folded]),
    )
    save_dat(
        distribution_path,
        f"{var_label} P_amplitud P_normalizada",
        np.column_stack([result.bhf_centers, result.weights, result.probability]),
    )

    # Un fichero por bloque adicional, con las mismas columnas.
    block_paths = []
    for i, b in enumerate(getattr(result, "blocks", None) or []):
        bp = out_prefix.with_name(f"{out_prefix.name}_distribution_block{i + 1}.dat")
        save_dat(bp, f"{var_label} P_amplitud P_normalizada (bloque {i + 1}: "
                     f"delta={float(b['delta']):.6g} gamma={float(b['gamma']):.6g})",
                 np.column_stack([b["centers"], b["weights"], b["probability"]]))
        block_paths.append(str(bp))

    summary = result.as_dict()
    # No duplicar arrays grandes en el resumen JSON.
    for key in ("BHF_centers", "P", "probability", "fitted_curve", "residuals"):
        summary.pop(key, None)
    summary.update(
        {
            "input": str(in_path),
            "spectrum_file": str(spectrum_path),
            "distribution_file": str(distribution_path),
            "block_distribution_files": block_paths,
            "center_internal": center,
            "center_normos_equiv": 2.0 * center,
            "vmax": vmax,
            "norm_factor": norm,
            "weighted": not args.unweighted,
            "channel_sub": args.channel_sub,
            "refined_globals": getattr(args, "refined_globals", None),
            "d13": args.d13, "d23": args.d23,
            "alpha_selection": getattr(args, "alpha_selection", None),
            "delta_scan": getattr(args, "delta_scan_result", None),
            "vbf_joint": getattr(args, "vbf_joint", None),
            "area_split": area_split_summary(args, result, gamma, sharp_components),
            "variable": args.variable,
            "delta": delta,
            "quad": quad,
            "gamma": gamma,
            "bmin": bmin,
            "bmax": bmax,
            "nbins": args.nbins,
            "grid": grid_info(bmin, bmax, args.nbins, result.bhf_centers),
            "data_convention": data_convention(args, v, center),
            "stats": fit_stats(result, sigma, args),
            "moments": moments_with_errors(result, getattr(args, "outer_specs", None),
                                           getattr(args, "outer_opt", None)),
            "blocks": blocks_summary(args, result, delta, quad, gamma),
            "peak_position": float(result.bhf_centers[int(np.argmax(result.weights))]),
            "area_weights_trapz": float(np.trapezoid(result.weights, result.bhf_centers)),
            "sharp_components": [
                {"kind": comp.get("kind", "Sextete"), "bhf": comp.get("bhf"),
                 "delta": comp["delta"], "quad": comp.get("quad", 0.0),
                 "gamma": comp["gamma"], "d23": 2.0 * float(comp.get("int2_rel", 1.0)),
                 "amplitude": amp}
                for comp, amp in zip(sharp_components, [] if result.sharp_weights is None else result.sharp_weights.tolist())
            ],
        }
    )
    if args.variable == "bhf":
        summary["peak_bhf"] = summary["peak_position"]  # compatibilidad
        summary["fixed_bhf"] = None
    else:
        summary["fixed_bhf"] = args.fixed_bhf
    if result.vbf_components is not None:
        summary["vbf_components"] = [list(c) for c in result.vbf_components]

    write_alpha_scan(args, out_prefix, summary, scan_rows, alpha_choice, var_label)

    if args.plot:
        png_path = out_prefix.with_name(out_prefix.name + "_plot.png")
        maybe_plot(png_path, v, y, result.fitted_curve, result.bhf_centers, result.probability)
        summary["plot_file"] = str(png_path)

    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    dist_name = {"quad": "P(ΔEQ)", "delta": "P(δ)"}.get(args.variable, "P(BHF)")
    print(f"OK {dist_name} [{args.shape}]: RMS={result.rms:.6g}, "
          f"peak={summary['peak_position']:.3g} {var_unit}, alpha={args.alpha:g}")
    print(f"  espectro:     {spectrum_path}")
    print(f"  distribución: {distribution_path}")
    for bp in block_paths:
        print(f"  bloque:       {bp}")
    print(f"  resumen:      {summary_path}")


def run_fit_1d_alpha(args, v, y, *, delta, quad, gamma, bmin, bmax,
                     sharp_components, alpha, sigma=None, blocks=None):
    """Ajuste de histograma con un alpha concreto (para --scan-alpha).

    Reutiliza ``run_fit_1d`` cambiando solo α: antes repetía la llamada a mano
    y omitía --edge-anchor, --d13/--d23, la física del kernel y la fuente
    polarizada, así que el α sugerido correspondía a otro modelo.
    """
    scan_args = argparse.Namespace(**{**vars(args), "alpha": float(alpha)})
    return run_fit_1d(scan_args, v, y, delta=delta, quad=quad, gamma=gamma,
                      bmin=bmin, bmax=bmax, sharp_components=sharp_components,
                      sigma=sigma, blocks=blocks)


def load_spectrum(in_path: Path, args):
    """De un fichero a ``(v, y, cuentas_preparadas, centro, vmax, norm, σ)``.

    - Fichero con eje de velocidad propio (p. ej. CSV velocidad–cuentas,
      cualquier texto que reconozca ``core.spectrum_import``): se usa tal
      cual, sin doblar ni recortar, como en el ajuste normal; σ = √cuentas
      (o la del fichero). ``centro`` = 0 y ``vmax`` = máx |v|.
    - Cuentas por canal con ``--fold fold`` (por defecto) y sin
      ``--reverse-velocity``: el camino de siempre (``folded_velocity_data``).
    - Con ``--fold single_sweep`` / ``two_branches`` o ``--reverse-velocity``:
      ``core.spectrum_loading.prepare_spectrum``, la fuente única de la GUI y
      del ajuste normal (un solo barrido no se dobla ni se recorta).
    """
    from core.spectrum_loading import Acquisition, open_spectrum, prepare_spectrum
    opened = open_spectrum(in_path)
    imp = opened.imported
    if opened.has_velocity_axis:
        v = np.asarray(imp.x, dtype=float).ravel()
        if imp.is_counts:
            yy = np.asarray(imp.y, dtype=float).ravel()
            sg = (np.abs(np.asarray(imp.sigma, dtype=float).ravel())
                  if imp.sigma is not None else np.sqrt(np.maximum(yy, 1.0)))
            norm = float(np.percentile(yy, args.norm_percentile)) or 1.0
        else:
            yy, sg = (np.asarray(a, dtype=float).ravel() for a in imp.transmission())
            norm = 1.0
        args.data_source = {
            "kind": "velocity_axis_counts" if imp.is_counts else "velocity_axis_transmission",
            "sigma": ("file" if imp.sigma is not None else "sqrt_counts")
            if imp.is_counts else "file_transmission"}
        order = np.argsort(v, kind="stable")
        v, yy, sg = v[order], yy[order], sg[order]
        return v, yy / norm, yy, 0.0, float(np.max(np.abs(v))), norm, sg / norm
    if args.fold == "fold" and not args.reverse_velocity:
        v, y, folded, center, vmax, norm = folded_velocity_data(
            in_path, center=args.center, vmax=args.vmax,
            norm_percentile=args.norm_percentile)
        args.data_source = {"kind": "folded_pair_average", "sigma": "poisson_folded"}
        return v, y, folded, center, vmax, norm, poisson_sigma(folded, center, norm)
    vmax = args.vmax
    if vmax is None:
        vmax = read_normos_sidecar_params(in_path).get("vmax")
    if vmax is None or not np.isfinite(vmax) or vmax <= 0:
        vmax = 12.0
    from core.folding import is_pair_averaged
    args.data_source = {
        "kind": ("folded_pair_average" if is_pair_averaged(args.fold)
                 else f"channels_{args.fold}"),
        "sigma": "poisson_folded" if is_pair_averaged(args.fold) else "sqrt_counts"}
    prep = prepare_spectrum(np.asarray(imp.y, dtype=float),
                            Acquisition("triangular", args.fold, bool(args.reverse_velocity)),
                            abs(float(vmax)), center=args.center, path=in_path)
    # La normalización pedida (--norm-percentile), como en el sentido directo:
    # prepare_spectrum usa siempre el percentil 90, y al invertir el eje el
    # factor cambiaba. Se reescalan intensidad y σ con el mismo factor.
    folded_arr = np.asarray(prep.folded, dtype=float)
    norm = float(np.percentile(folded_arr, args.norm_percentile)) if folded_arr.size else 0.0
    if not (np.isfinite(norm) and norm > 0):
        norm = float(prep.norm)
    k = float(prep.norm) / norm
    return (prep.velocity, np.asarray(prep.y, dtype=float) * k, prep.folded, prep.center,
            abs(float(vmax)), norm, np.asarray(prep.sigma, dtype=float) * k)


def grid_info(lo: float, hi: float, n: int, centers) -> dict:
    """Malla de la distribución, explícita: bins de igual anchura entre
    ``lo`` y ``hi`` (bordes ``linspace(lo, hi, n + 1)``) con el nodo en el
    centro de cada bin. Las formas paramétricas (Gaussiana, VBF…) también se
    evalúan en estos nodos."""
    c = np.asarray(centers, dtype=float).ravel()
    try:
        regular = c.size == int(n) and np.allclose(c, parameter_grid(lo, hi, n),
                                                   rtol=0, atol=1e-9)
    except ValueError:
        regular = False
    if regular:
        return {"rule": "equal_bins_node_at_center", "lo": float(lo), "hi": float(hi),
                "n_bins": int(n), "bin_width": (float(hi) - float(lo)) / int(n),
                "nodes": c.tolist()}
    # Otra malla (p. ej. las posiciones de la binomial): solo los nodos.
    return {"rule": "explicit_nodes", "lo": float(lo), "hi": float(hi),
            "n_bins": int(c.size), "bin_width": None, "nodes": c.tolist()}


def data_convention(args, v, center=None) -> dict:
    """Cómo se compara el modelo con los datos, para que otro programa pueda
    recalcular la estadística (p. ej. la devianza de Poisson) sin suponerlo."""
    src = dict(getattr(args, "data_source", None) or {})
    vel = np.asarray(v, dtype=float)
    from core.folding import channel_step
    dv = channel_step(vel)          # la misma que aplica el kernel
    n_sub = int(args.channel_sub)
    conv = {
        "data": src.get("kind"),
        "spectrum_columns": {
            "datos_norm": "datos / norm_factor",
            "ajuste_norm": "modelo en las mismas unidades que datos_norm",
            "cuentas_dobladas": ("media de los dos canales que se doblan (no su suma)"
                                 if src.get("kind") == "folded_pair_average"
                                 else "cuentas por canal (o transmisión) tal como se ajustan"),
            "modelo_en_cuentas": "ajuste_norm * norm_factor",
        },
        # Las áreas están en las unidades de datos_norm, no relativas al fondo.
        "area_mm_s": "integral de la absorción en unidades de datos_norm; "
                     "relativa al fondo ajustado = area_mm_s / baseline",
        "sigma": "none (unweighted)" if args.unweighted else src.get("sigma"),
        "channel_model": ("value_at_channel_center" if n_sub <= 1
                          else "average_over_channel_width"),
        "channel_subdivisions": n_sub,
        "channel_quadrature": None if n_sub <= 1 else "gauss_legendre",
        "channel_width_mm_s": dv,
    }
    if src.get("sigma") == "poisson_folded" and not args.unweighted:
        from core.folding import fold_noise_factor
        conv["sigma_formula"] = ("sqrt(max(fold_noise_factor * cuentas_dobladas / 2, 1)) "
                                 "/ norm_factor")
        conv["fold_noise_factor"] = (float(fold_noise_factor(center))
                                     if center is not None else None)
    return conv


def fit_stats(result, sigma, args) -> dict:
    """χ², ν, χ²ᵣ, AIC y BIC con la misma definición que ``batch_fit_result.stats``
    del ajuste discreto (``distribution_goodness``): k = grados de libertad
    efectivos del ajuste interno + globales refinados por el bucle externo."""
    refined = getattr(args, "refined_globals", None) or {}
    n_outer = len(refined.get("parameters") or {})
    g = distribution_goodness(np.asarray(result.residuals, dtype=float), sigma,
                              getattr(result, "effective_dof", None), n_outer=n_outer)
    out = {k: float(g[k]) for k in ("chi2", "red_chi2", "dof", "n_params", "aic", "bic",
                                    "n_points", "rms", "n_masked") if k in g}
    out["n_params_effective_inner"] = getattr(result, "effective_dof", None)
    out["n_params_outer"] = n_outer
    out["n_params_rule"] = ("traza del operador regularizado (histograma) o nº de "
                            "parámetros (formas paramétricas) + globales del bucle externo")
    out["weighted"] = sigma is not None
    return out


def poisson_sigma(folded, center, norm):
    """σ Poisson de los datos doblados y normalizados, la misma que usa la
    interfaz (``core.folding.fold_and_normalize``)."""
    from core.folding import fold_noise_factor
    var = fold_noise_factor(center) * np.asarray(folded, dtype=float) / 2.0
    return np.sqrt(np.maximum(var, 1.0)) / float(norm)


def write_outputs_2d(args, in_path, out_prefix, v, y, folded, center, vmax, norm,
                     delta, quad, gamma, bmin, bmax, result) -> None:
    """Ficheros de salida del modo 2D (pareja de --pair)."""
    x_var, y_var = PAIRS_2D[args.pair]
    nombre = {"bhf": "BHF_T", "quad": "DeltaEQ_mm_s", "delta": "IS_mm_s"}
    etiqueta = {"bhf": "BHF", "quad": "ΔEQ", "delta": "IS"}
    spectrum_path = out_prefix.with_name(out_prefix.name + "_spectrum.dat")
    matrix_path = out_prefix.with_name(out_prefix.name + "_distribution2d.dat")
    bhf_axis_path = out_prefix.with_name(out_prefix.name + f"_{x_var}_axis.dat")
    quad_axis_path = out_prefix.with_name(out_prefix.name + f"_{y_var}_axis.dat")
    summary_path = out_prefix.with_name(out_prefix.name + "_summary.json")

    save_dat(
        spectrum_path,
        "velocidad_mm_s datos_norm ajuste_norm residuo cuentas_dobladas",
        np.column_stack([v, y, result.fitted_curve, result.residuals, folded]),
    )
    save_dat(matrix_path,
             f"P_normalizada[i,j]: filas={nombre[x_var]} (ver _{x_var}_axis), "
             f"columnas={nombre[y_var]} (ver _{y_var}_axis)",
             np.asarray(result.probability, dtype=float))
    save_dat(bhf_axis_path, nombre[x_var], np.asarray(result.bhf_centers, dtype=float))
    save_dat(quad_axis_path, nombre[y_var], np.asarray(result.quad_centers, dtype=float))

    summary = result.as_dict()
    for key in ("BHF_centers", "quad_centers", "P", "probability",
                "fitted_curve", "residuals", "marginal_bhf", "marginal_quad"):
        summary.pop(key, None)
    summary.update(
        {
            "input": str(in_path),
            "spectrum_file": str(spectrum_path),
            "distribution2d_file": str(matrix_path),
            "pair": args.pair,
            "x_axis_file": str(bhf_axis_path),
            "y_axis_file": str(quad_axis_path),
            "bhf_axis_file": str(bhf_axis_path),
            "quad_axis_file": str(quad_axis_path),
            "center_internal": center,
            "center_normos_equiv": 2.0 * center,
            "vmax": vmax,
            "norm_factor": norm,
            "weighted": not args.unweighted,
            "channel_sub": args.channel_sub,
            "refined_globals": getattr(args, "refined_globals", None),
            "alpha_selection": getattr(args, "alpha_selection", None),
            "d13": args.d13, "d23": args.d23,
            "delta": delta,
            "quad": quad,
            "gamma": gamma,
            "bmin": bmin, "bmax": bmax, "nbins_bhf": args.nbins,
            "qmin": args.qmin, "qmax": args.qmax, "nbins_quad": args.nbins_quad,
            "grid": {"x": grid_info(bmin, bmax, args.nbins, result.bhf_centers),
                     "y": grid_info(args.qmin, args.qmax, args.nbins_quad,
                                    result.quad_centers)},
            "data_convention": data_convention(args, v, center),
            "stats": fit_stats(result, getattr(args, "fit_sigma", None), args),
        }
    )
    write_alpha_scan(args, out_prefix, summary, getattr(args, "alpha_scan_rows", None),
                     getattr(args, "alpha_scan_choice", None), nombre[x_var])
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    ux = "T" if x_var == "bhf" else "mm/s"
    print(f"OK P({etiqueta[x_var]},{etiqueta[y_var]}) 2D: RMS={result.rms:.6g}, "
          f"<{etiqueta[x_var]}>={result.mean_bhf if result.mean_bhf is None else round(result.mean_bhf, 4)} {ux}, "
          f"<{etiqueta[y_var]}>={result.mean_quad if result.mean_quad is None else round(result.mean_quad, 4)} mm/s")
    for i, (a, mx, my, sx, sy, rho) in enumerate(result.vbf2d_components or (), start=1):
        print(f"  gaussiana {i}: A={a:.4g} μ=({mx:.4g} {ux}, {my:.4g} mm/s) "
              f"σ=({sx:.3g}, {sy:.3g}) ρ={rho:.3f}")
    print(f"  espectro:      {spectrum_path}")
    print(f"  distribución:  {matrix_path}")
    print(f"  resumen:       {summary_path}")


if __name__ == "__main__":
    main()
