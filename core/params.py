"""Registro único de parámetros del modelo Mössbauer Fe-57.

Fuente única de: orden canónico, conjuntos usados por tipo de componente,
relevancia para el ajuste, valores por defecto, rangos/resolución de los
controles de la GUI y límites del ajuste. Lo consumen la interfaz Qt
(construcción de los controles de componente) y ``core.session`` (controlador
headless: valores por defecto y construcción del ``FitState``). No depende de
ninguna GUI.
"""
from __future__ import annotations

from dataclasses import dataclass

from core.isotopes import FE57, SN119

BHF_DEFAULT_T = FE57.calibration_field_t
# Máximo de componentes discretos en la GUI. El motor headless no tiene límite
# propio; el banco de validación NORMOS ajustó 10 sitios (D1_n10) sin
# problemas, así que la GUI ofrece hasta 10 (los paneles no activos se
# ocultan; ver gui/layout_manager._component_visibility).
MAX_COMPONENTS = 10

# Orden canónico de parámetros de componente (incluye ocultos int3/texture/beta).
PARAM_ORDER = (
    "delta", "quad", "bhf", "gamma1", "gamma2", "gamma3",
    "depth", "int1", "int2", "int3", "texture", "beta",
    "eta", "phi", "bex", "gax",
    "relax_fraction", "relax_log_nu", "relax_polarization", "relax_bext",
    "neel_temp_k", "neel_log10_keff", "neel_mean_d_nm",
    "neel_sigma", "neel_log10_tau0", "neel_bins",
)
# Parámetros "clásicos" reportados por componente activo en el ajuste por lotes.
ACTIVE_PARAM_ORDER = (
    "delta", "quad", "bhf", "gamma1", "gamma2", "gamma3",
    "depth", "int1", "int2", "int3", "relax_fraction", "relax_log_nu",
    "neel_temp_k", "neel_log10_keff", "neel_mean_d_nm",
    "neel_sigma", "neel_log10_tau0", "neel_bins",
)

# Conjunto de parámetros realmente usados por cada tipo de componente.
USED_BY = {
    "Sextete": {"delta", "quad", "bhf", "gamma1", "gamma2", "gamma3",
                "depth", "int1", "int2", "texture", "beta", "eta", "phi",
                "bex", "gax"},
    "Doblete": {"delta", "quad", "gamma1", "gamma2", "depth", "int2"},
    "Singlete": {"delta", "gamma1", "depth"},
    # Modelo fenomenológico de relajación: mezcla de sextete bloqueado y
    # doblete superparamagnético con conservación aproximada del área.
    "Relajacion": {"delta", "quad", "bhf", "gamma1", "gamma2", "gamma3",
                   "depth", "int1", "int2", "relax_fraction", "relax_log_nu"},
    "BlumeTjon": {"delta", "quad", "bhf", "gamma1", "gamma2", "gamma3",
                  "depth", "int1", "int2", "relax_log_nu",
                  "relax_polarization", "relax_bext"},
    "NeelSize": {"delta", "quad", "bhf", "gamma1", "gamma2", "gamma3",
                 "depth", "int1", "int2", "neel_temp_k",
                 "neel_log10_keff", "neel_mean_d_nm", "neel_sigma",
                 "neel_log10_tau0", "neel_bins"},
}

# Tipos de componente discreto válidos. Fuente única para las whitelists de la
# GUI (selector de tipo, restauración de sesión) y la validación. El orden
# refleja el del selector de la GUI.
COMPONENT_KINDS = (
    "Sextete", "Doblete", "Singlete", "Relajacion", "BlumeTjon", "NeelSize",
)

# Formas válidas de distribución hiperfina (selector del panel y validación).
DISTRIBUTION_SHAPES = ("Histograma", "Gaussiana", "VBF", "Binomial", "Fija",
                       "Czjzek", "Czjzek ext.", "Le Caër",
                       "2D", "Gaussiana 2D", "VBF 2D")
#: Formas de Czjzek (pura y extendida): solo tienen sentido para P(ΔEQ), la
#: distribución de |ΔEQ| de un gradiente de campo eléctrico aleatorio.
CZJZEK_SHAPES = ("Czjzek", "Czjzek ext.")
#: Le Caër con campo (``DISTRI=4`` + ``METHOD=7`` de NORMOS-DIST): EFG de
#: Czjzek en sextetes con campo fijo; la malla es e²qQ/2 con signo.
LECAER_SHAPE = "Le Caër"
#: Formas cuyo único parámetro de desorden es la σ del EFG aleatorio
#: (comparten el control «σ Czjzek» y su «Fijo»).
EFG_SIGMA_SHAPES = (*CZJZEK_SHAPES, LECAER_SHAPE)
#: Formas con gaussianas (VBF; la Gaussiana es VBF con N = 1): son las que
#: usan los límites σ de las gaussianas (``vbf_sigma_*``).
GAUSSIAN_DISTRIBUTION_SHAPES = ("Gaussiana", "VBF", "Gaussiana 2D", "VBF 2D")
# Formas de los modos 2D: «2D» es el histograma regularizado (código histórico,
# se muestra como «Histograma»); las otras dos, gaussianas bivariantes.
DISTRIBUTION_SHAPES_2D = ("2D", "Gaussiana 2D", "VBF 2D")


def is_2d_shape(shape: str | None) -> bool:
    """¿Es ``shape`` una forma de distribución bidimensional P(x, y)?"""
    return shape in DISTRIBUTION_SHAPES_2D

# Modos válidos de intensidad relativa para sextetes.
INTENSITY_MODES = ("free", "texture")

# Tratamientos cuadrupolares válidos para sextetes. "hamiltonian" =
# Hamiltoniano completo con promedio isótropo del haz (polvo);
# "hamiltonian_sc" = cristal único con haz γ en dirección fija (bex/gax,
# convenio BEX/GAX de NORMOS-SITE; banco-2 §K3).
# Hamiltoniano estático completo con intensidades desde autovectores y EFG
# no axial (eta, phi); validado contra NORMOS-SITE (banco de validación).
QUAD_TREATMENTS = ("1st_order", "kundig_fixed", "kundig_powder", "hamiltonian",
                   "hamiltonian_sc")


@dataclass(frozen=True)
class ParamSpec:
    """Rango/resolución/valor por defecto de un control de la GUI."""

    default: float
    lo: float
    hi: float
    step: float
    decimals: int


# Especificación del control de cada parámetro de componente (lo que ve la GUI).
COMPONENT_PARAM_SPECS = {
    "delta":   ParamSpec(0.0, -2.0, 3.0, 0.001, 4),
    "quad":    ParamSpec(0.0, -4.0, 4.0, 0.001, 4),
    "bhf":     ParamSpec(BHF_DEFAULT_T, 0.0, 60.0, 0.01, 3),
    "gamma1":  ParamSpec(0.30, 0.06, 4.0, 0.001, 4),
    "gamma2":  ParamSpec(1.0, 0.2, 6.0, 0.001, 4),
    "gamma3":  ParamSpec(1.0, 0.2, 6.0, 0.001, 4),
    "depth":   ParamSpec(0.020, 0.0, 0.07, 0.0001, 5),
    "int1":    ParamSpec(3.0, 0.0, 6.0, 0.01, 3),
    "int2":    ParamSpec(2.0, 0.0, 4.0, 0.01, 3),
    "texture": ParamSpec(2.0 / 3.0, 0.0, 1.0, 0.001, 4),
    "beta":    ParamSpec(0.0, 0.0, 90.0, 0.1, 2),
    "eta":     ParamSpec(0.0, 0.0, 1.0, 0.01, 3),
    "phi":     ParamSpec(0.0, 0.0, 90.0, 0.1, 2),
    # Dirección del haz γ en el marco del EFG (cristal único, hamiltonian_sc).
    # gax: azimut desde el eje x del EFG (mismo convenio que phi para B);
    # nota: el GAX de NORMOS-SITE está desplazado 90° (GAX = gax − 90,
    # medido en el banco-2 §K3).
    "bex":     ParamSpec(0.0, 0.0, 90.0, 0.1, 2),
    "gax":     ParamSpec(0.0, 0.0, 180.0, 0.1, 2),
    "relax_fraction": ParamSpec(1.0, 0.0, 1.0, 0.001, 4),
    "relax_log_nu": ParamSpec(5.0, 3.0, 12.0, 0.1, 2),
    # Polarización de las poblaciones de los dos estados (BHF/BSAT de NORMOS):
    # p± = (1 ± P)/2. 0 = 50/50 (comportamiento histórico).
    "relax_polarization": ParamSpec(0.0, -1.0, 1.0, 0.01, 3),
    # Campo externo aplicado (T), el BEXT de NORMOS: desplaza igual las líneas
    # de los dos estados (BEXT ± BHF). Es un dato del experimento: fijo por
    # defecto; 0 = sin imán (comportamiento histórico).
    "relax_bext": ParamSpec(0.0, -15.0, 15.0, 0.01, 3),
    "neel_temp_k": ParamSpec(300.0, 1.0, 800.0, 1.0, 1),
    "neel_log10_keff": ParamSpec(4.0, 2.0, 7.0, 0.05, 3),
    "neel_mean_d_nm": ParamSpec(8.0, 0.5, 100.0, 0.1, 3),
    "neel_sigma": ParamSpec(0.25, 0.01, 1.5, 0.01, 3),
    "neel_log10_tau0": ParamSpec(-9.0, -12.0, -6.0, 0.05, 3),
    "neel_bins": ParamSpec(20.0, 3.0, 80.0, 1.0, 0),
    "int3":    ParamSpec(1.0, 1.0, 1.0, 0.0, 3),
}
# Disposición de los controles en la GUI (dos columnas + ocultos).
# Columna izquierda: parámetros hiperfinos. Columna derecha: profundidad,
# intensidades, textura/β y los parámetros especializados (relajación / Néel).
# El bloque Néel se agrupa por significado: primero el tamaño (diámetro medio,
# anchura lognormal, nº de bins) y luego la dinámica de Arrhenius (T, K_eff, τ0).
COMPONENT_PARAM_LAYOUT = {
    "left": ("delta", "quad", "bhf", "gamma1", "gamma2", "gamma3"),
    "right": ("depth", "int1", "int2", "texture", "beta", "eta", "phi",
              "bex", "gax",
              "relax_fraction", "relax_log_nu", "relax_polarization", "relax_bext",
              "neel_mean_d_nm", "neel_sigma", "neel_bins",
              "neel_temp_k", "neel_log10_keff", "neel_log10_tau0"),
    "hidden": ("int3",),
}
# La profundidad por defecto del primer componente es mayor que la del resto.
DEPTH_DEFAULT_FIRST = 0.020
DEPTH_DEFAULT_OTHERS = 0.005

# Límites del AJUSTE (más amplios que los rangos de los controles de la GUI).
GLOBAL_FIT_BOUNDS = {
    # slope hasta ±0.02: los fondos lineales de NORMOS (BKG(2)) alcanzan
    # 7.5e-3 mm/s⁻¹ y la cota histórica ±0.005 degeneraba el ajuste
    # (banco NORMOS-2, caso K2_lin_p60).
    "baseline": (0.70, 1.30), "slope": (-0.02, 0.02),
    "vmax": (1.0, 15.0), "voigt_sigma": (0.0, 1.0), "sat_scale": (0.05, 50.0),
    # Mejoras banco NORMOS: curvatura de base (§6.8) y anchura de la fuente
    # de la integral de transmisión (§6.3). Por defecto van FIJOS a su valor
    # neutro y no cambian el comportamiento histórico.
    "curv": (-0.02, 0.02), "src_fwhm": (0.0, 1.0),
    # Fracción resonante de la fuente (FSO de NORMOS): acota la absorción
    # máxima. 1 = toda la radiación es resonante (defecto, sin cambio).
    "src_frac": (0.05, 1.0),
    # Fondo cúbico/cuártico (paridad con BKG(4)/BKG(5) de NORMOS, banco-2
    # §K2). Fijos a 0 por defecto: no cambian el comportamiento histórico.
    "curv3": (-0.005, 0.005), "curv4": (-0.005, 0.005),
    # Asimetría de línea por interferencia (AKS de NORMOS-SITE). Fija a 0 por
    # defecto: no cambia el comportamiento histórico. El rango cubre con
    # holgura los valores con sentido físico (|AKS| ≲ 0.5 en ⁵⁷Fe).
    "line_asym": (-1.0, 1.0),
}
COMPONENT_FIT_BOUNDS = {
    "delta": (-2.0, 3.0), "quad": (-4.0, 4.0), "bhf": (0.0, 60.0),
    "gamma1": (0.06, 4.0), "gamma2": (0.2, 6.0), "gamma3": (0.2, 6.0),
    # depth ≤ 1: una línea no absorbe más del 100 %. Con 0.30 un doblete con
    # líneas del 33 % (un espectro real medido) se quedaba en la cota y ensanchaba Γ.
    "depth": (0.0, 1.0), "int1": (0.0, 9.0), "int2": (0.0, 6.0),
    "int3": (0.0, 3.0), "texture": (0.0, 1.0), "beta": (0.0, 90.0),
    "eta": (0.0, 1.0), "phi": (0.0, 90.0),
    "bex": (0.0, 90.0), "gax": (0.0, 180.0),
    "relax_fraction": (0.0, 1.0), "relax_log_nu": (3.0, 12.0),
    "relax_polarization": (-1.0, 1.0), "relax_bext": (-15.0, 15.0),
    "neel_temp_k": (1.0, 800.0), "neel_log10_keff": (2.0, 7.0),
    "neel_mean_d_nm": (0.5, 100.0), "neel_sigma": (0.01, 1.5),
    "neel_log10_tau0": (-12.0, -6.0), "neel_bins": (3.0, 80.0),
}
# Cotas BLANDAS: el ajuste trabaja dentro de ellas y, si un parámetro acaba
# pegado a una, se suelta hasta la cota dura y se refina desde ahí (ver
# fit_engine.fit_discrete). La profundidad se ajusta en 0–0.30, como siempre,
# y solo pasa de ahí si los datos lo piden (doblete con líneas del 33 %).
# Con la cota dura de 1 desde el principio, el multiarranque, la DE y el
# escalado del TRF de scipy (que depende de la distancia a las cotas)
# cambiaban y dejaban ajustes multisitio en mínimos peores (banco NORMOS,
# D1_n05: χ²ᵣ 0.05 → 0.91).
COMPONENT_SOFT_BOUNDS = {"depth": (0.0, 0.30)}


# Especificación de los controles del panel de calibración.
CALIBRATION_PARAM_SPECS: dict[str, ParamSpec] = {
    "vmax":        ParamSpec(12.007, -15.0,  15.0,  0.0001, 4),
    # Punto de plegado: RELATIVO a N/2 (N = canales leídos), no absoluto; así
    # vale para 256, 512 o 1024 canales. Mín/Máx = margen a cada lado (lo usan
    # el control del panel, la detección automática y el ajuste del centro;
    # ver core.folding.fold_center_window). En seno no se aplica.
    "center":      ParamSpec(0.0,    -20.0,  20.0,  0.0001, 4),
    "baseline":    ParamSpec(1.0,      0.70,  1.30, 0.0005, 4),
    "slope":       ParamSpec(0.0,    -0.02,  0.02,   1e-5,  6),
    "voigt_sigma": ParamSpec(0.05,    0.0,   1.0,    0.001, 4),
    "sat_scale":   ParamSpec(5.0,     0.05, 50.0,    0.01,  3),
    # Curvatura de base (término v², mejora banco NORMOS §6.8) y anchura de
    # la fuente para la integral de transmisión (§6.3). Fijos por defecto.
    "curv":        ParamSpec(0.0,   -0.02,  0.02,   1e-5,  6),
    "src_fwhm":    ParamSpec(FE57.natural_width, 0.0, 1.0, 0.001, 4),
    # Fracción resonante de la fuente (FSO de NORMOS-SITE). Fija a 1.
    "src_frac":    ParamSpec(1.0,     0.05,  1.0,   0.001, 4),
    # Fondo cúbico/cuártico (BKG(4)/BKG(5) de NORMOS, banco-2 §K2).
    "curv3":       ParamSpec(0.0,  -0.005, 0.005,   1e-6,  7),
    "curv4":       ParamSpec(0.0,  -0.005, 0.005,   1e-6,  7),
    # Asimetría de línea por interferencia (AKS de NORMOS-SITE). Fija a 0.
    "line_asym":   ParamSpec(0.0,   -1.0,   1.0,    0.001, 4),
}

# Especificación de los controles del panel de distribución.
DISTRIBUTION_PARAM_SPECS: dict[str, ParamSpec] = {
    # Parámetros globales del perfil lineal
    "delta":       ParamSpec(0.0,          -2.5,  2.5,   0.001, 4),
    "quad":        ParamSpec(0.0,          -4.0,  4.0,   0.001, 4),
    # Campo del kernel de P(ΔEQ) con la opción avanzada «campo fijo»; lo
    # normal es B = 0 (dobletes), que es también el valor sin la opción.
    "fixed_bhf":   ParamSpec(0.0,           0.0, 60.0,   0.01,  3),
    "gamma":       ParamSpec(0.36,          0.06,  2.0,  0.001, 4),
    # Malla eje X  (BHF / ΔEQ / IS según modo)
    # Cuatro decimales y un mínimo algo por debajo de 0: una malla importada
    # de NORMOS pone los CENTROS de los bins en sus nodos (QUA + k·DTQ), así
    # que el borde inferior queda medio paso por debajo del primer nodo.
    "bmin":        ParamSpec(0.0,  -10.0,  60.0,  0.1, 4),
    "bmax":        ParamSpec(50.0, -10.0,  60.0,  0.1, 4),
    "nbins":       ParamSpec(50.0,  10.0, 100.0,  1.0, 0),
    # Hasta +10. Por defecto 3: en el banco J de NORMOS-DIST el α útil está en
    # log α ≈ 3–5 (más bajo cuantas más cuentas); con 0 casi no se regulariza.
    "log_alpha":   ParamSpec( 3.0,  -6.0,  10.0,  0.1, 2),
    # Límites exteriores del eje X en modo IS (δ) y ΔEQ distribuido.
    # Controlan hasta dónde pueden llegar los sliders bmin/bmax en esos modos.
    "is_lo":       ParamSpec(-2.5, -10.0,  0.0,  0.1, 2),
    "is_hi":       ParamSpec( 2.5,   0.0, 10.0,  0.1, 2),
    "quad_lo":     ParamSpec(-2.0,  -7.0,  0.0,  0.1, 2),
    "quad_hi":     ParamSpec( 7.0,   0.0, 15.0,  0.1, 2),
    # Malla eje Y en modo 2D (ΔEQ o IS)
    "qmin":        ParamSpec(-1.0,  -4.0,  4.0, 0.01, 3),
    "qmax":        ParamSpec(1.0,   -4.0,  4.0, 0.01, 3),
    "qbins":       ParamSpec(21.0,   5.0, 80.0,  1.0, 0),
    "log_alpha_q": ParamSpec( 3.0,  -6.0, 10.0,  0.1, 2),
    # Límites de anchura σ de las gaussianas de VBF/Gaussiana, comunes a todas
    # (unidades del eje: T o mm/s). 0 = automático (resolución de la malla /
    # anchura total). El eje Y solo existe en las formas 2D.
    "vbf_sigma_min":   ParamSpec(0.0, 0.0, 60.0, 0.01, 3),
    "vbf_sigma_max":   ParamSpec(0.0, 0.0, 60.0, 0.01, 3),
    "vbf_sigma_min_y": ParamSpec(0.0, 0.0, 15.0, 0.001, 3),
    "vbf_sigma_max_y": ParamSpec(0.0, 0.0, 15.0, 0.001, 3),
}

# Constante física: pesos estándar de las 6 líneas del sextete Fe-57.
SEXTET_WEIGHTS = (3.0, 2.0, 1.0, 1.0, 2.0, 3.0)

# Parámetros de inicialización automática del modelo (detección de picos → clips).
FIT_INIT_SPECS: dict[str, ParamSpec] = {
    # Límites BHF aceptables al ajustar sextetes a picos detectados
    "sextet_bhf_min":      ParamSpec(10.0,  0.0, 60.0,  0.5, 1),
    "sextet_bhf_max":      ParamSpec(60.0, 10.0, 60.0,  0.5, 1),
    "sextet_2pk_bhf_min":  ParamSpec(25.0,  0.0, 60.0,  0.5, 1),
    "init_bhf_min":        ParamSpec(20.0, 10.0, 60.0,  0.5, 1),
    # Clips de anchura, isomer shift y profundidad en la inicialización
    "init_gamma_min":      ParamSpec(0.10, 0.06,  1.0, 0.01, 3),
    "init_gamma_max":      ParamSpec(2.0,   0.3,  4.0,  0.1, 2),
    "init_delta_lo":       ParamSpec(-2.5, -5.0,  0.0,  0.1, 2),
    "init_delta_hi":       ParamSpec( 2.5,  0.0,  5.0,  0.1, 2),
    "init_depth_min":      ParamSpec(0.002, 0.0, 0.05, 0.001, 4),
    "init_depth_max":      ParamSpec(0.25,  0.05, 0.5,  0.01, 3),
    # Separación de picos para clasificar como doblete
    "doublet_sep_min":     ParamSpec(0.18, 0.05, 1.0,  0.01, 3),
    "doublet_sep_max":     ParamSpec(5.0,  1.0, 10.0,   0.1, 2),
    # L-curve: rango del barrido de α. Con [−4, +4] el codo quedaba fuera
    # (la regularización apenas actúa por debajo de log α ≈ 1) y la
    # «esquina» elegida era un punto sin regularizar; medido con los
    # sintéticos de distribución, el codo cae en log α ≈ 5.5–6.5.
    "lcurve_alpha_lo":     ParamSpec(-2.0, -10.0,  2.0,  0.5, 1),
    "lcurve_alpha_hi":     ParamSpec( 8.0,   0.0, 12.0,  0.5, 1),
    "lcurve_n_points":     ParamSpec(25.0,   5.0, 100.0,  1.0, 0),
    # Bootstrap
    "bootstrap_nrep":      ParamSpec(30.0,   5.0, 500.0,  5.0, 0),
    # Multistart
    "multistart_n_max":    ParamSpec(10.0,   1.0,  50.0,  1.0, 0),
}

# Umbrales de detección de picos y clasificación de componentes (avanzado).
PEAK_DETECTION_SPECS: dict[str, ParamSpec] = {
    "min_dist_factor":        ParamSpec(0.15, 0.05, 0.5,  0.01, 3),
    "height_thr_factor":      ParamSpec(0.06, 0.01, 0.3,  0.01, 3),
    "prom_thr_factor":        ParamSpec(0.05, 0.01, 0.3,  0.01, 3),
    "min_separation":         ParamSpec(0.15, 0.05, 0.5,  0.01, 3),
    "score_tol":              ParamSpec(0.45, 0.1,  2.0,  0.05, 3),
    "score_tol_factor":       ParamSpec(0.10, 0.0,  0.5,  0.01, 3),
    "narrow_tol_factor":      ParamSpec(0.50, 0.1,  1.0,  0.05, 3),
    "narrow_tol_min":         ParamSpec(0.20, 0.05, 0.5,  0.01, 3),
    "match_tol":              ParamSpec(0.18, 0.05, 0.5,  0.01, 3),
    "singlet_dominance":      ParamSpec(2.5,  1.0, 10.0,   0.1, 2),
    "doublet_ratio_min":      ParamSpec(0.40, 0.1,  0.9,  0.05, 3),
    "doublet_ratio_max":      ParamSpec(0.30, 0.1,  0.9,  0.05, 3),
    "plotly_tol_factor":      ParamSpec(1.5,  0.5,  5.0,   0.1, 2),
    "plotly_tol_min":         ParamSpec(0.05, 0.01, 0.3,  0.01, 3),
}

# Rango dinámico de la malla del histograma según la variable distribuida.
# El panel de distribución llama a set_range() con estos valores al cambiar de modo.
DIST_VAR_RANGE: dict[str, tuple[float, float]] = {
    "bhf":   (-10.0, 60.0),
    "quad":  (0.0,   7.0),
    "delta": (-2.5,  2.5),
}
DIST_RANGE_RESOLUTION: float = 0.1

#: Malla inicial de cada variable al entrar en su modo (la misma que la CLI).
#: «quad±» es ΔEQ con signo: el corrimiento cuadrupolar 2ε dentro de un
#: sextete (eje ΔEQ de P(BHF, ΔEQ)), donde el signo sí cambia el espectro.
DIST_VAR_DEFAULT_SPAN: dict[str, tuple[float, float]] = {
    "bhf":   (0.0, 50.0),
    "quad":  (0.0,  3.0),
    "quad±": (-1.0, 1.0),
    "delta": (-1.0, 2.0),
}


# ── Rangos y valores de partida de otros isótopos ─────────────────────────────
# Solo lo que cambia respecto al ⁵⁷Fe (las tablas de arriba). ¹¹⁹Sn, con δ
# respecto al SnO₂: Sn(IV) ≈ −0.5…2, β-Sn ≈ 2.6, Sn(II) ≈ 2.5…4.5 mm/s; ΔEQ hasta
# ~5 en organoestánnicos; anchura mínima observable 2Γ ≈ 0.64 mm/s; campos
# transferidos de pocos teslas (Sn en α-Fe, 8.1 T) a algunas decenas.
_SN119_WIDTH = round(2.0 * SN119.natural_width, 2)
ISOTOPE_SPECS: dict[str, dict[str, dict[str, ParamSpec]]] = {
    SN119.key: {
        "component": {
            "delta":  ParamSpec(0.0, -3.0, 6.0, 0.001, 4),
            "quad":   ParamSpec(0.0, -6.0, 6.0, 0.001, 4),
            "bhf":    ParamSpec(8.0, 0.0, 60.0, 0.01, 3),
            "gamma1": ParamSpec(0.85, 0.30, 6.0, 0.001, 4),
        },
        "calibration": {
            "src_fwhm": ParamSpec(SN119.natural_width, 0.0, 1.0, 0.001, 4),
        },
        "distribution": {
            "delta": ParamSpec(0.0, -3.0, 6.0, 0.001, 4),
            "quad":  ParamSpec(0.0, -6.0, 6.0, 0.001, 4),
            "gamma": ParamSpec(0.90, 0.30, 4.0, 0.001, 4),
            "bmax":  ParamSpec(20.0, -10.0, 60.0, 0.1, 4),
            "is_lo": ParamSpec(-3.0, -10.0, 0.0, 0.1, 2),
            "is_hi": ParamSpec(6.0, 0.0, 10.0, 0.1, 2),
            "qmin":  ParamSpec(-1.0, -6.0, 6.0, 0.01, 3),
            "qmax":  ParamSpec(1.0, -6.0, 6.0, 0.01, 3),
        },
        "fit_init": {
            "sextet_bhf_min":     ParamSpec(2.0, 0.0, 60.0, 0.5, 1),
            "sextet_2pk_bhf_min": ParamSpec(4.0, 0.0, 60.0, 0.5, 1),
            "init_bhf_min":       ParamSpec(2.0, 0.0, 60.0, 0.5, 1),
            "init_gamma_min":     ParamSpec(_SN119_WIDTH, 0.30, 2.0, 0.01, 3),
            "init_gamma_max":     ParamSpec(3.0, 0.5, 6.0, 0.1, 2),
            "init_delta_lo":      ParamSpec(-2.5, -5.0, 0.0, 0.1, 2),
            "init_delta_hi":      ParamSpec(5.0, 0.0, 8.0, 0.1, 2),
            "doublet_sep_min":    ParamSpec(0.35, 0.05, 1.0, 0.01, 3),
            "doublet_sep_max":    ParamSpec(6.0, 1.0, 10.0, 0.1, 2),
        },
    },
}
ISOTOPE_FIT_BOUNDS: dict[str, dict[str, tuple[float, float]]] = {
    SN119.key: {"delta": (-3.0, 6.0), "quad": (-6.0, 6.0), "gamma1": (0.30, 6.0)},
}
ISOTOPE_DIST_SPAN: dict[str, dict[str, tuple[float, float]]] = {
    SN119.key: {"bhf": (0.0, 20.0), "quad": (0.0, 5.0), "delta": (-1.0, 5.0)},
}
ISOTOPE_DIST_RANGE: dict[str, dict[str, tuple[float, float]]] = {
    SN119.key: {"delta": (-3.0, 6.0)},
}


def _iso_key(isotope: str | None) -> str:
    if isotope:
        return isotope
    from core.constants import active_isotope_name
    return active_isotope_name()


def component_fit_bounds(isotope: str | None = None) -> dict[str, tuple[float, float]]:
    """Cotas del ajuste del isótopo (``None`` = el activo)."""
    own = ISOTOPE_FIT_BOUNDS.get(_iso_key(isotope))
    return {**COMPONENT_FIT_BOUNDS, **own} if own else COMPONENT_FIT_BOUNDS


def dist_var_range(var: str, isotope: str | None = None) -> tuple[float, float]:
    own = ISOTOPE_DIST_RANGE.get(_iso_key(isotope), {})
    return own.get(var) or DIST_VAR_RANGE.get(var, DIST_VAR_RANGE["bhf"])


def dist_default_span(var: str, isotope: str | None = None) -> tuple[float, float] | None:
    own = ISOTOPE_DIST_SPAN.get(_iso_key(isotope), {})
    return own.get(var) or DIST_VAR_DEFAULT_SPAN.get(var)


def isotope_default_changes(category: str, old: str, new: str) -> dict[str, tuple[float, float]]:
    """``{parámetro: (defecto del isótopo old, defecto de new)}`` de los que cambian."""
    base = {"component": COMPONENT_PARAM_SPECS, "calibration": CALIBRATION_PARAM_SPECS,
            "distribution": DISTRIBUTION_PARAM_SPECS}[category]
    a = {**base, **ISOTOPE_SPECS.get(old, {}).get(category, {})}
    b = {**base, **ISOTOPE_SPECS.get(new, {}).get(category, {})}
    return {n: (a[n].default, b[n].default) for n in base if a[n].default != b[n].default}


def component_default_value(name: str, idx: int = 1, isotope: str | None = None) -> float:
    """Valor por defecto de un parámetro de componente (``depth`` depende del índice)."""
    if name == "depth":
        return DEPTH_DEFAULT_FIRST if idx == 1 else DEPTH_DEFAULT_OTHERS
    own = ISOTOPE_SPECS.get(_iso_key(isotope), {}).get("component", {})
    return (own.get(name) or COMPONENT_PARAM_SPECS[name]).default


def component_defaults(idx: int) -> dict[str, float]:
    """Valores por defecto de todos los parámetros de un componente."""
    return {name: component_default_value(name, idx) for name in PARAM_ORDER}


#: Punto de partida de una componente NUEVA (la que el usuario añade subiendo
#: el número de componentes), por tipo: siempre el mismo y con sentido físico,
#: en vez de lo que quedara en el panel. δ respecto a la referencia del ajuste.
#: El resto de parámetros, los de ``component_defaults``.
NEW_COMPONENT_VALUES: dict[str, dict[str, float]] = {
    "Sextete":  {"delta": 0.30, "quad": 0.0, "bhf": BHF_DEFAULT_T, "gamma1": 0.30},
    "Doblete":  {"delta": 0.35, "quad": 0.70, "gamma1": 0.30},
    "Singlete": {"delta": 0.30, "gamma1": 0.30},
}
#: Parámetros que empiezan fijos en una componente nueva (como el primer
#: componente: razones de intensidad y anchuras relativas). ΔEQ va fijo en un
#: sextete (corrimiento pequeño) y libre en un doblete, donde es lo que lo define.
NEW_COMPONENT_FIXED: dict[str, tuple[str, ...]] = {
    "Sextete":  ("int1", "int2", "int3", "gamma2", "gamma3", "quad", "texture", "relax_bext"),
    "Doblete":  ("int1", "int2", "int3", "gamma2", "gamma3", "texture", "relax_bext"),
    "Singlete": ("int1", "int2", "int3", "gamma2", "gamma3", "quad", "texture", "relax_bext"),
}


#: Lo mismo para otros isótopos (los de ⁵⁷Fe arriba). ¹¹⁹Sn: δ respecto al
#: SnO₂, Γ natural ancha; el doblete parte como un Sn(IV) con algo de ΔEQ y el
#: sextete con el campo transferido pequeño de ``ISOTOPE_SPECS``.
NEW_COMPONENT_VALUES_BY_ISOTOPE: dict[str, dict[str, dict[str, float]]] = {
    SN119.key: {
        "Sextete":  {"delta": 0.0, "quad": 0.0, "bhf": 8.0, "gamma1": 0.85},
        "Doblete":  {"delta": 0.0, "quad": 0.50, "gamma1": 0.85},
        "Singlete": {"delta": 0.0, "gamma1": 0.85},
    },
}


def new_component_state(kind: str, idx: int,
                        isotope: str | None = None) -> tuple[dict[str, float], set[str]]:
    """(valores, parámetros fijos) de una componente nueva de tipo ``kind``.

    Los tipos sin entrada propia (relajación, Blume–Tjon, Néel) parten como un
    sextete. En doblete y singlete las razones de intensidad valen 1.
    """
    base = kind if kind in NEW_COMPONENT_VALUES else "Sextete"
    iso = _iso_key(isotope)
    values = {name: component_default_value(name, idx, iso) for name in PARAM_ORDER}
    values.update(NEW_COMPONENT_VALUES_BY_ISOTOPE.get(iso, NEW_COMPONENT_VALUES)[base])
    if base in ("Doblete", "Singlete"):
        values["int1"] = 1.0
        values["int2"] = 1.0
    return values, set(NEW_COMPONENT_FIXED[base])


def relevant_params(kind: str, intensity_mode: str, quad_treatment: str) -> set[str]:
    """Parámetros realmente ajustables según tipo/modo de intensidad/cuadrupolo.

    Los no incluidos (p. ej. ``texture`` en modo libre, ``int1``/``int2`` en modo
    textura, ``beta`` salvo Kündig fijo, ``int3`` siempre) no deben ajustarse.
    """
    used = set(USED_BY.get(kind, set()))
    if kind == "Sextete":
        if intensity_mode == "texture":
            used.discard("int1")
            used.discard("int2")
        else:
            used.discard("texture")
        if quad_treatment not in ("kundig_fixed", "hamiltonian",
                                  "hamiltonian_sc"):
            used.discard("beta")
        if quad_treatment not in ("hamiltonian", "hamiltonian_sc"):
            used.discard("eta")
            used.discard("phi")
        if quad_treatment != "hamiltonian_sc":
            used.discard("bex")
            used.discard("gax")
        else:
            # Cristal único: la geometría de intensidades es explícita;
            # los pesos de textura int1/int2 no aplican.
            used.discard("int1")
            used.discard("int2")
    else:
        used.discard("texture")
        used.discard("beta")
        used.discard("eta")
        used.discard("phi")
        used.discard("bex")
        used.discard("gax")
    return used
