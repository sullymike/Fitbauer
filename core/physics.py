"""Funciones puras de física Mössbauer (sin dependencias de GUI)."""
from __future__ import annotations

from contextlib import contextmanager

import numpy as np
from scipy.special import wofz

from .constants import (
    LINE_QUAD_PATTERN, BHF_DEFAULT_T, E_GAMMA, active_sextet_pattern,
)
from .hamiltonian import (
    full_hamiltonian_lines,
    full_hamiltonian_lines_sc,
    kundig_sextet_positions,
    kundig_sextet_positions_batch,
    polycrystal_kundig_positions,
)

# Estado global del perfil de línea (modificado por la GUI).
LINE_PROFILE_KIND: str = "Lorentziana"
VOIGT_SIGMA: float = 0.05
#: Asimetría de línea por interferencia (paridad con el AKS de NORMOS-SITE).
#: 0 = línea simétrica (comportamiento histórico).
LINE_ASYM: float = 0.0
#: Convenio de las razones de intensidad entre líneas de una misma componente:
#: ``"depth"`` (razones de PROFUNDIDAD, histórico) o ``"area"`` (razones de
#: ÁREA, que es lo que son físicamente las probabilidades de transición 3:2:1 y
#: lo que significan D13/D23 en NORMOS). Coinciden si las anchuras son iguales.
INTENSITY_CONVENTION: str = "depth"


@contextmanager
def line_profile(kind: str = "Lorentziana", voigt_sigma: float = 0.05,
                 asym: float | None = None):
    """Fija de forma determinista el perfil de línea usado por ``lorentzian``.

    La forma de línea vive en las variables de módulo ``LINE_PROFILE_KIND`` /
    ``VOIGT_SIGMA`` / ``LINE_ASYM`` que ``lorentzian`` lee en cada llamada.
    Distintas rutas (ajuste discreto, distribución, previsualización) las
    escriben; este gestor las fija durante un bloque y las **restaura** al
    salir, evitando que el perfil quede "contaminado" entre operaciones.

    ``asym=None`` deja la asimetría como esté (no la toca).
    """
    global LINE_PROFILE_KIND, VOIGT_SIGMA, LINE_ASYM
    use_voigt = str(kind) == "Voigt"
    prev_kind, prev_sigma, prev_asym = LINE_PROFILE_KIND, VOIGT_SIGMA, LINE_ASYM
    LINE_PROFILE_KIND = "Voigt" if use_voigt else "Lorentziana"
    if use_voigt:
        VOIGT_SIGMA = max(float(voigt_sigma), 1e-9)
    if asym is not None:
        LINE_ASYM = float(asym)
    try:
        yield
    finally:
        LINE_PROFILE_KIND = prev_kind
        VOIGT_SIGMA = prev_sigma
        LINE_ASYM = prev_asym


@contextmanager
def line_asymmetry(asym: float):
    """Fija solo la asimetría de línea (AKS) durante un bloque y la restaura.

    Gestor dedicado para las rutas que evalúan el modelo a partir de un
    diccionario de parámetros (``fit_engine.model_from_values``) y no deben
    tocar el resto del estado del perfil.
    """
    global LINE_ASYM
    previous, LINE_ASYM = LINE_ASYM, float(asym)
    try:
        yield
    finally:
        LINE_ASYM = previous


#: Convenio de la relajación de dos estados con poblaciones desiguales
#: (``polarization`` ≠ 0). ``"blume"`` (defecto): modelo estocástico de Blume
#: con tasas que cumplen el balance detallado. ``"normos"``: lo que calcula
#: NORMOS-SITE (Ising con ``BSAT``/``BH0``), identificado con su binario:
#: mismos pesos (1 ± P)/2, pero la tasa MAYOR k(1 + |P|) siempre en el estado
#: a. Para P ≤ 0 ambos coinciden; para P > 0 el de NORMOS no cumple el
#: balance detallado (ver ``two_state_exchange_profile``).
RELAX_CONVENTION = "blume"


@contextmanager
def relaxation_convention(name: str):
    """Fija el convenio de la relajación polarizada durante un bloque."""
    global RELAX_CONVENTION
    key = str(name)
    if key not in ("blume", "normos"):
        raise ValueError(
            f"convenio de relajación desconocido: {name!r} (usa 'blume' o 'normos')")
    previous, RELAX_CONVENTION = RELAX_CONVENTION, key
    try:
        yield
    finally:
        RELAX_CONVENTION = previous


@contextmanager
def intensity_convention(name: str):
    """Fija el convenio de razones de intensidad durante un bloque.

    ``"depth"`` (histórico) o ``"area"`` (físico / NORMOS). Ver
    :data:`INTENSITY_CONVENTION`.
    """
    global INTENSITY_CONVENTION
    key = str(name)
    if key not in ("depth", "area"):
        raise ValueError(
            f"convenio de intensidad desconocido: {name!r} (usa 'depth' o 'area')")
    previous, INTENSITY_CONVENTION = INTENSITY_CONVENTION, key
    try:
        yield
    finally:
        INTENSITY_CONVENTION = previous


def profile_area(gamma) -> np.ndarray:
    """Área de la línea normalizada en PICO (:func:`lorentzian`) con el perfil
    activo, sin asimetría.

    Lorentziana: πΓ/2. Voigt: 1/V(0), con V la Voigt normalizada en área
    (Lorentziana de FWHM Γ ⊗ Gaussiana de σ = ``VOIGT_SIGMA``); ya no es
    proporcional a Γ, porque la parte gaussiana es común a todas las líneas.
    """
    g = np.maximum(np.asarray(gamma, dtype=float), 1e-9) / 2.0
    if LINE_PROFILE_KIND == "Voigt":
        sigma = max(float(VOIGT_SIGMA), 1e-9)
        peak = np.real(wofz(1j * g / (sigma * np.sqrt(2.0)))) / (sigma * np.sqrt(2.0 * np.pi))
        return 1.0 / np.maximum(peak, 1e-300)
    return np.pi * g


def _area_to_depth_weights(weights: np.ndarray, gammas: np.ndarray,
                           ref_gamma: float | None = None) -> np.ndarray:
    """Convierte razones de ÁREA en los pesos de pico que usa ``lorentzian``.

    Para que las áreas queden en la razón pedida, cada peso se divide por el
    área de su línea RELATIVA a la de referencia (la primera, o ``ref_gamma``).
    Con todas las anchuras iguales es la identidad, de modo que el convenio
    ``"area"`` solo se separa del histórico cuando se liberan ``gamma2``/
    ``gamma3``. El área sale del perfil activo (:func:`profile_area`): antes se
    suponía ∝ Γ, que solo vale para la Lorentziana (con Voigt σ = 0,2, áreas
    pedidas iguales salían 0,57:1).
    """
    g = np.asarray(gammas, dtype=float)
    ref = float(ref_gamma) if ref_gamma is not None else (float(g[0]) if g.size else 1.0)
    if not ref > 0:
        ref = 1.0
    rel = np.where(g > 0, profile_area(g) / profile_area(ref), 1.0)
    return np.asarray(weights, dtype=float) / rel


def lorentzian(v: np.ndarray, center: float, gamma: float) -> np.ndarray:
    """Perfil de línea normalizado en PICO, con la asimetría global aplicada.

    La asimetría reproduce el AKS de NORMOS-SITE: el perfil se multiplica por
    ``1 − a·(v−v₀)/Γ``. La fórmula se verificó contra el binario demo 27.01.1994 (rms 1.2·10⁻⁴, el
    suelo de precisión de su ``.PLT``).

    Divergencia deliberada: en modo Voigt, SITE aplica AKS solo a la mitad
    lorentziana de su pseudo-Voigt (su parte gaussiana lo ignora); aquí se aplica al
    perfil completo, que es lo coherente.
    """
    gamma_f = max(float(gamma), 1e-9)
    g = gamma_f / 2.0
    if LINE_PROFILE_KIND == "Voigt":
        sigma = max(float(VOIGT_SIGMA), 1e-9)
        denom = sigma * np.sqrt(2.0)
        norm = sigma * np.sqrt(2.0 * np.pi)
        prof = np.real(wofz(((v - center) + 1j * g) / denom)) / norm
        peak = float(np.real(wofz(1j * g / denom))) / norm
        shape = prof / max(peak, 1e-12)
    else:
        shape = g * g / ((v - center) ** 2 + g * g)
    if LINE_ASYM:
        shape = shape * (1.0 - float(LINE_ASYM) * (v - center) / gamma_f)
    return shape


def sextet_line_positions(delta: float, quad: float, bhf: float) -> np.ndarray:
    """Posiciones de las 6 líneas del sextete a 1er orden (patrón activo escalado).

    El patrón es el del convenio activo (``core.constants.sextet_pattern``):
    el de los momentos nucleares (NORMOS-SITE) por defecto, o el histórico de
    Fitbauer si se ha seleccionado.
    """
    return (active_sextet_pattern() * (float(bhf) / BHF_DEFAULT_T)
            + float(delta) + float(quad) * LINE_QUAD_PATTERN)


def sum_lorentzian_lines(
    v: np.ndarray, positions: np.ndarray, weights: np.ndarray, gammas: np.ndarray,
) -> np.ndarray:
    """Suma de líneas (perfil global Lorentz/Voigt) con pesos y anchuras por línea.

    Primitivo compartido por las dos convenciones de intensidad del proyecto
    (pesos explícitos en ``core.physics``; ``int2_rel``/``int3_rel`` con los
    factores 2/3 y 1/3 horneados en ``mossbauer_distribution``).
    """
    absorption = np.zeros_like(np.asarray(v, dtype=float), dtype=float)
    for pos, weight, gamma in zip(positions, weights, gammas):
        absorption += weight * lorentzian(v, float(pos), float(gamma))
    return absorption


def dispersion_line_widths(
    gamma1: float,
    sigma_bhf: float = 0.0,
    sigma_delta: float = 0.0,
    sigma_quad: float = 0.0,
) -> np.ndarray:
    """Anchuras por línea derivadas de DISPERSIONES físicas (modelo de Brand).

    Paridad conceptual con el ``METHOD=2`` de NORMOS-DIST (Brand et al. 1983): en vez de dejar libres ``gamma2``/``gamma3``, la anchura
    de cada línea sale de cuánto la desplaza cada variable dispersa::

        (Γ_i/2)² = (Γ/2)² + (∂v_i/∂B · σ_B)² + σ_δ² + (∂v_i/∂ΔE_Q · σ_Q)²

    con ``∂v_i/∂B`` el patrón del sexteto por Tesla y ``∂v_i/∂ΔE_Q`` el patrón
    cuadrupolar ``[+½, −½, −½, −½, −½, +½]``. La suma en cuadratura sobre
    ``(Γ/2)²`` es la de NORMOS (trata la dispersión como lorentziana), no la
    conversión gaussiana 2√(2ln2)·σ.

    Es lo que produce el patrón característico de las aleaciones desordenadas:
    con solo σ_B, las líneas 1 y 6 se ensanchan mucho más que las 3 y 4 —el
    factor entre ellas es ``|∂v_1/∂B| / |∂v_3/∂B|`` ≈ 6.35—, mientras que σ_δ
    ensancha todas por igual.

    No se replica la ASIMETRÍA de línea de Brand: su propio código advierte de
    que solo vale «si los términos asimétricos son mucho menores que la
    anchura», y para ese régimen Fitbauer tiene el histograma completo, que no
    aproxima nada.
    """
    per_t = active_sextet_pattern() / BHF_DEFAULT_T           # ∂v_i/∂B
    s2 = ((per_t * float(sigma_bhf)) ** 2
          + float(sigma_delta) ** 2
          + (LINE_QUAD_PATTERN * float(sigma_quad)) ** 2)
    return np.sqrt(float(gamma1) ** 2 + 4.0 * s2)


def sextet_absorption(
    v: np.ndarray,
    delta: float, quad: float, bhf: float,
    gamma1: float, gamma2: float, gamma3: float,
    depth: float, int1: float, int2: float, int3: float,
    *,
    treatment: str = "1st_order",
    beta: float = 0.0,
    n_quad: int = 20,
    eta: float = 0.0,
    phi: float = 0.0,
    beam_theta: float = 0.0,
    beam_phi: float = 0.0,
    width_model: str = "free",
    sigma_bhf: float = 0.0,
    sigma_delta: float = 0.0,
    sigma_quad: float = 0.0,
) -> np.ndarray:
    """Absorción del sextete.

    ``width_model="dispersion"`` sustituye ``gamma2``/``gamma3`` por anchuras
    derivadas de dispersiones físicas (ver :func:`dispersion_line_widths`).

    ``treatment``:
      * ``"1st_order"`` (default): patrón rígido aditivo (modelo histórico).
      * ``"kundig_fixed"``: posiciones por diagonalización del Hamiltoniano
        ω_e I_z + (ΔE_Q/6)(3 I_{z'}^2 − I(I+1)) con ángulo β fijo (rad)
        entre B y V_{zz} (EFG axial, η=0). Mejora 8b.
      * ``"kundig_powder"``: promedio policristal por cuadratura
        Gauss–Legendre de ``n_quad`` orientaciones (β ∈ [0, π]).
      * ``"hamiltonian"``: Hamiltoniano estático completo (EFG con ``eta`` y
        ángulos β=θ, ``phi`` en rad) con INTENSIDADES calculadas desde los
        autovectores (8 transiciones, CG + promedio isótropo del haz). Los
        pesos int1/int2 fijan la textura de los canales q (int1→q=±1,
        int2→q=0); int3 no aplica (la relación 1,6/3,4 = 3 es física).
        Validado contra NORMOS-SITE HAMILT (banco de validación, §6.1).
      * ``"hamiltonian_sc"``: cristal único — como ``"hamiltonian"`` pero con
        el haz γ en dirección fija (``beam_theta``, ``beam_phi``, rad, marco
        del EFG; BEX/GAX de NORMOS-SITE) y suma coherente entre canales q.
        int1/int2 no aplican. Banco de validación banco-2 §K3.
    """
    i3 = int3
    i2 = int3 * int2
    i1 = int3 * int1
    weights = np.array([i1, i2, i3, i3, i2, i1], dtype=float)
    g1 = gamma1
    g2 = gamma1 * gamma2
    g3 = gamma1 * gamma3
    gammas = np.array([g1, g2, g3, g3, g2, g1], dtype=float)
    if str(width_model) == "dispersion":
        # Las anchuras salen de las dispersiones; gamma2/gamma3 no se usan.
        gammas = dispersion_line_widths(gamma1, sigma_bhf, sigma_delta, sigma_quad)
        # Una dispersión ENSANCHA cada línea conservando su ÁREA (el número de
        # átomos no cambia), así que el peso de pico baja en proporción. Sin
        # esto el área crecía un 40 % con σ_B = 1 T.
        # El área de cada línea sale del perfil activo (con Voigt no es ∝ Γ).
        weights = weights * (profile_area(float(gamma1)) / profile_area(gammas))
        g1, g2, g3 = float(gammas[0]), float(gammas[1]), float(gammas[2])
    elif str(width_model) != "free":
        raise ValueError(f"width_model desconocido: {width_model!r}")
    if INTENSITY_CONVENTION == "area":
        # int1/int2 pasan a ser A13/A23 (razones de ÁREA, convenio NORMOS).
        weights = _area_to_depth_weights(weights, gammas)

    if treatment == "hamiltonian":
        positions, inten, wclass = full_hamiltonian_lines(
            bhf, delta, quad, eta=eta, theta=beta, phi=phi,
            int1=i1, int2=i2)
        g_by_class = {1: g1, 2: g2, 3: g3}
        gam8 = np.array([g_by_class[int(c)] for c in wclass], dtype=float)
        if INTENSITY_CONVENTION == "area":
            # Intensidades del Hamiltoniano como ÁREAS (antes se ignoraba el
            # convenio y las líneas 2-5 salían con Γ2/Γ1 veces su área).
            inten = _area_to_depth_weights(inten, gam8, ref_gamma=g1)
        return depth * sum_lorentzian_lines(v, positions, inten, gam8)

    if treatment == "hamiltonian_sc":
        # Cristal único (mejora banco-2 §K3): haz γ en dirección fija
        # (beam_theta, beam_phi) en el marco del EFG; int1/int2 no aplican
        # (la geometría de intensidades es explícita).
        positions, inten, wclass = full_hamiltonian_lines_sc(
            bhf, delta, quad, eta=eta, theta=beta, phi=phi,
            beam_theta=beam_theta, beam_phi=beam_phi)
        g_by_class = {1: g1, 2: g2, 3: g3}
        gam8 = np.array([g_by_class[int(c)] for c in wclass], dtype=float)
        if INTENSITY_CONVENTION == "area":
            inten = _area_to_depth_weights(inten, gam8, ref_gamma=g1)
        return depth * sum_lorentzian_lines(v, positions, inten, gam8)

    if treatment == "kundig_fixed":
        positions = kundig_sextet_positions(bhf, delta, quad, beta)
        return depth * sum_lorentzian_lines(v, positions, weights, gammas)

    if treatment == "kundig_powder":
        pos_grid, w_grid = polycrystal_kundig_positions(bhf, delta, quad, n_quad)
        absorption = np.zeros_like(v, dtype=float)
        for k in range(pos_grid.shape[0]):
            absorption += w_grid[k] * sum_lorentzian_lines(v, pos_grid[k], weights, gammas)
        return depth * absorption

    if treatment != "1st_order":
        # Sin esto, un tratamiento desconocido (typo, valor antiguo) caía en
        # SILENCIO al 1er orden — la misma clase de fallo que el preset de
        # layout huérfano (auditoría de tests 2026-08-02).
        raise ValueError(f"treatment desconocido: {treatment!r}")
    positions = sextet_line_positions(delta, quad, bhf)
    return depth * sum_lorentzian_lines(v, positions, weights, gammas)


def singlet_absorption(
    v: np.ndarray, delta: float, gamma1: float, depth: float, int1: float,
) -> np.ndarray:
    return depth * int1 * lorentzian(v, delta, gamma1)


def doublet_absorption(
    v: np.ndarray,
    delta: float, quad: float, gamma1: float, gamma2: float,
    depth: float, int1: float, int2: float,
) -> np.ndarray:
    g1 = gamma1
    g2 = gamma1 * gamma2
    w1, w2 = int1, int1 * int2
    if INTENSITY_CONVENTION == "area":
        # int2 pasa a ser A21 (razón de ÁREA, convenio NORMOS).
        w1, w2 = _area_to_depth_weights(
            np.array([w1, w2], dtype=float), np.array([g1, g2], dtype=float))
    return depth * (
        w1 * lorentzian(v, delta - quad / 2.0, g1)
        + w2 * lorentzian(v, delta + quad / 2.0, g2)
    )


def relaxation_transition_factors(log10_nu: float | None) -> tuple[float, float]:
    """Factores fenomenológicos (fracción bloqueada, ensanchamiento) de ν.

    Sigmoide centrado en el rango intermedio Mössbauer (~10^8.5 s⁻¹): ν lento
    conserva el sextete, ν intermedio añade ensanchamiento máximo y ν rápido
    colapsa hacia el doblete. Devuelve ``(f_blocked_factor, gamma_factor)``;
    con ``log10_nu=None`` es la identidad ``(1, 1)``. Fuente única del modelo
    empírico usado por ``core.physics`` y ``mossbauer_distribution``.
    """
    if log10_nu is None or not np.isfinite(float(log10_nu)):
        return 1.0, 1.0
    lognu = float(log10_nu)
    center = 8.5
    width = 0.55
    dynamic_blocked = 1.0 / (1.0 + np.exp((lognu - center) / width))
    broad = np.exp(-0.5 * ((lognu - center) / 0.75) ** 2)
    return float(dynamic_blocked), 1.0 + 1.6 * float(broad)


def match_positive_area(y: np.ndarray, ref: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Reescala ``y`` para que su área positiva integrada iguale la de ``ref``.

    Si alguna de las áreas no es finita o la de ``y`` es ~0, devuelve ``y``
    sin cambios (comportamiento histórico de la mezcla sextete/doblete).
    """
    try:
        area_ref = float(np.trapezoid(np.maximum(ref, 0.0), v))
        area_y = float(np.trapezoid(np.maximum(y, 0.0), v))
    except AttributeError:  # compatibilidad NumPy antiguo
        area_ref = float(np.trapz(np.maximum(ref, 0.0), v))
        area_y = float(np.trapz(np.maximum(y, 0.0), v))
    if np.isfinite(area_ref) and np.isfinite(area_y) and abs(area_y) > 1e-12:
        return y * (area_ref / area_y)
    return y


def relaxation_empirical_absorption(
    v: np.ndarray,
    delta: float, quad: float, bhf: float,
    gamma1: float, gamma2: float, gamma3: float,
    depth: float, int1: float, int2: float, int3: float,
    blocked_fraction: float,
    log10_nu: float | None = None,
) -> np.ndarray:
    """Modelo fenomenológico de relajación magnética/superparamagnética.

    Interpola entre una fracción bloqueada (sextete magnético) y una fracción
    de relajación rápida (doblete superparamagnético aparente). No es un modelo
    Blume–Tjon dinámico: es una componente interpretativa para no tratar el
    doblete de relajación rápida como fase química independiente por defecto.

    Si se da ``log10_nu`` (ν en s⁻¹), se aplica una transición fenomenológica:
    ν lento conserva el sextete, ν intermedio añade ensanchamiento máximo y ν
    rápido colapsa hacia el doblete. ``blocked_fraction`` actúa como fracción
    bloqueada máxima; con su valor por defecto 1, ``log10_nu`` gobierna toda la
    transición.

    La forma de doblete se escala para que su área integrada sea comparable al
    área del sextete de profundidad unitaria en la malla de velocidades usada.
    Así ``depth`` mantiene el papel de amplitud/área total aproximada.
    """
    f_dyn, g_factor = relaxation_transition_factors(log10_nu)
    f_blocked = max(0.0, min(1.0, float(blocked_fraction))) * f_dyn
    gamma_eff = float(gamma1) * g_factor
    sext = sextet_absorption(
        v, delta, quad, bhf, gamma_eff, gamma2, gamma3,
        1.0, int1, int2, int3,
    )
    doub = doublet_absorption(v, delta, quad, gamma_eff, gamma2, 1.0, int1, int2)
    doub = match_positive_area(doub, sext, v)
    return float(depth) * (f_blocked * sext + (1.0 - f_blocked) * doub)


_PLANCK_H = 6.62607015e-34
_K_BOLTZMANN = 1.380649e-23
#: Frecuencia (Hz) por mm/s del ⁵⁷Fe; para el isótopo activo, ver
#: :func:`_relax_rate_per_mm_s`.
_RELAX_RATE_PER_MM_S = E_GAMMA / (_PLANCK_H * 299_792_458_000.0)


def _relax_rate_per_mm_s() -> float:
    """Hz por mm/s con la energía del γ del isótopo activo."""
    from core.constants import active_isotope
    iso = active_isotope()
    if iso.e_gamma_j == E_GAMMA:
        return _RELAX_RATE_PER_MM_S
    return iso.e_gamma_j / (_PLANCK_H * 299_792_458_000.0)


def lognormal_diameter_distribution(
    mean_d_nm: float,
    sigma_lognormal: float,
    n_bins: int = 20,
) -> tuple[np.ndarray, np.ndarray]:
    """Malla y pesos lognormales de diámetros (nm).

    ``mean_d_nm`` se interpreta como mediana de la lognormal. Los pesos se
    normalizan a suma 1. La malla cubre aproximadamente ±4σ en log(d).
    """
    median = max(float(mean_d_nm), 1e-6)
    sigma = max(float(sigma_lognormal), 1e-6)
    n = max(1, int(round(n_bins)))
    if n == 1:
        return np.array([median], dtype=float), np.array([1.0], dtype=float)
    lo = median * np.exp(-4.0 * sigma)
    hi = median * np.exp(4.0 * sigma)
    d = np.exp(np.linspace(np.log(max(lo, 1e-6)), np.log(max(hi, lo * 1.001)), n))
    mu = np.log(median)
    w = np.exp(-0.5 * ((np.log(d) - mu) / sigma) ** 2) / np.maximum(d * sigma, 1e-300)
    w = np.maximum(w, 0.0)
    s = float(np.sum(w))
    if not np.isfinite(s) or s <= 0.0:
        w = np.ones_like(d) / d.size
    else:
        w = w / s
    return d.astype(float), w.astype(float)


def neel_log10_nu(
    diameter_nm: np.ndarray | float,
    temperature_k: float,
    log10_keff: float,
    log10_tau0: float = -9.0,
) -> np.ndarray:
    """Néel--Arrhenius: log10(ν/s⁻¹) para partículas esféricas."""
    d_m = np.asarray(diameter_nm, dtype=float) * 1e-9
    volume = np.pi * np.maximum(d_m, 0.0) ** 3 / 6.0
    keff = 10.0 ** float(log10_keff)
    temp = max(float(temperature_k), 1e-9)
    barrier = keff * volume / (_K_BOLTZMANN * temp)
    return -float(log10_tau0) - barrier / np.log(10.0)


def neel_blocking_temperature(
    diameter_nm: float,
    log10_keff: float,
    tau_m: float = 1e-8,
    log10_tau0: float = -9.0,
) -> float:
    """Temperatura de bloqueo aproximada para una partícula esférica."""
    d_m = max(float(diameter_nm), 0.0) * 1e-9
    volume = np.pi * d_m ** 3 / 6.0
    keff = 10.0 ** float(log10_keff)
    tau0 = 10.0 ** float(log10_tau0)
    denom = _K_BOLTZMANN * np.log(max(float(tau_m) / max(tau0, 1e-300), 1.0000001))
    return float(keff * volume / denom) if denom > 0 else float("nan")


def neel_size_relaxation_absorption(
    v: np.ndarray,
    delta: float, quad: float, bhf: float,
    gamma1: float, gamma2: float, gamma3: float,
    depth: float, int1: float, int2: float, int3: float,
    temperature_k: float,
    log10_keff: float,
    mean_d_nm: float,
    sigma_lognormal: float,
    log10_tau0: float = -9.0,
    n_bins: int = 20,
) -> np.ndarray:
    """Relajación Néel--Arrhenius integrada sobre distribución lognormal."""
    diam, weights = lognormal_diameter_distribution(mean_d_nm, sigma_lognormal, n_bins)
    lognus = neel_log10_nu(diam, temperature_k, log10_keff, log10_tau0)
    total = np.zeros_like(np.asarray(v, dtype=float), dtype=float)
    for w, lognu in zip(weights, lognus):
        total += float(w) * relaxation_blume_tjon_two_state_absorption(
            v, delta, quad, bhf, gamma1, gamma2, gamma3,
            1.0, int1, int2, int3, float(np.clip(lognu, -50.0, 50.0)),
        )
    return float(depth) * total


def _voigt_peak_normalized(v: np.ndarray, center: float, g: float) -> np.ndarray:
    """Voigt de semianchura lorentziana ``g`` y σ = ``VOIGT_SIGMA``, con la
    normalización de :func:`lorentzian` (pico 1), sin asimetría."""
    sigma = max(float(VOIGT_SIGMA), 1e-9)
    s2 = sigma * np.sqrt(2.0)
    return (np.real(wofz(((v - center) + 1j * g) / s2))
            / float(np.real(wofz(1j * g / s2))))


def _two_state_voigt(v: np.ndarray, c_a: float, c_b: float, g: float,
                     p_a: float, p_b: float, w_a: float, w_b: float) -> np.ndarray:
    """Forma de dos estados de Blume convolucionada con la Gaussiana de Voigt.

    ``g·N(v)/D(v)`` es racional con ``D`` cuadrático en ``v``: en fracciones
    simples es una suma de dos «lorentzianas complejas» ``A_k/(v − r_k)``, y la
    convolución de cada una con la Gaussiana es exacta con la función de
    Faddeeva. Se normaliza como :func:`lorentzian` en Voigt (pico 1 de la línea
    estática), así que el límite lento es el sextete Voigt estático. Antes la
    relajación iba siempre en Lorentziana aunque el perfil fuera Voigt.
    """
    sigma = max(float(VOIGT_SIGMA), 1e-9)
    s2 = sigma * np.sqrt(2.0)
    a_a, a_b = c_a + 1j * g, c_b + 1j * g
    # D(v) = z_a z_b + z_a w_b + z_b w_a, con z_j = i (v − a_j)
    #      = −v² + v (a_a + a_b + i (w_a + w_b)) − a_a a_b − i (a_a w_b + a_b w_a)
    coeffs = [-1.0, a_a + a_b + 1j * (w_a + w_b), -a_a * a_b - 1j * (a_a * w_b + a_b * w_a)]
    r1, r2 = np.roots(coeffs)
    if abs(r1 - r2) < 1e-12 * max(1.0, abs(r1)):
        r2 = r2 + 1e-9 * (1.0 + 1j)                 # polo doble: se separa un poco

    def numer(x):                                   # N(v) = p_a z_b + p_b z_a + w_a + w_b
        return 1j * (p_a * (x - a_b) + p_b * (x - a_a)) + w_a + w_b
    out = np.zeros_like(v, dtype=complex)
    for r, other in ((r1, r2), (r2, r1)):
        amp = numer(r) / (-(r - other))            # N/D = Σ A_k/(v − r_k), D = −(v−r1)(v−r2)
        if r.imag > 0:
            conv = 1j * np.pi * wofz((r - v) / s2)
        else:
            conv = -1j * np.pi * wofz((v - r) / s2)
        out += amp * conv
    # ⟨G, 1/(v−r)⟩ = conv / (σ√(2π)); a pico 1 de la línea estática: ÷ (π g V(0)).
    peak = float(np.real(wofz(1j * g / s2))) / (sigma * np.sqrt(2.0 * np.pi))
    return np.real(g * out / (sigma * np.sqrt(2.0 * np.pi))) / (np.pi * g * peak)


def two_state_exchange_profile(
    v: np.ndarray,
    center_a: float,
    center_b: float,
    gamma: float,
    log10_nu: float,
    polarization: float = 0.0,
) -> np.ndarray:
    """Línea de intercambio estocástico entre dos estados a tasa ν.

    Forma cerrada de Blume para dos frecuencias que intercambian. La tasa se
    introduce como ``log10_nu`` en s⁻¹ y se convierte a unidades de velocidad
    con la relación Doppler del ⁵⁷Fe. En el límite lento devuelve dos
    lorentzianas; en el rápido, una sola línea en el centro promedio.

    ``polarization`` (P ∈ [−1, 1]) desequilibra las POBLACIONES de los dos
    estados, ``p_a = (1 + P)/2`` y ``p_b = (1 − P)/2``: es el efecto de un
    campo externo que polariza los dos estados (el ``BHF/BSAT`` de
    NORMOS). Con P=0 (defecto) las poblaciones son 50/50.

    Es el modelo estocástico de dos estados de Blume (Phys. Rev. 174, 351,
    1968): ``I(v) ∝ Re[𝟙ᵀ (Z + W)⁻¹ p]`` con ``Z = diag(z_a, z_b)``,
    ``z_j = Γ/2 + i(v − v_j)`` y ``W`` la matriz de tasas. Para dos estados
    queda en forma cerrada::

        I(v) ∝ Re[ (p_a z_b + p_b z_a + w_a + w_b) / (z_a z_b + z_a w_b + z_b w_a) ]

    con las tasas de salida ligadas por balance detallado (``p_a w_a = p_b w_b``)
    y parametrizadas como ``w_a = 2k p_b``, ``w_b = 2k p_a``, de modo que P=0
    da ``w_a = w_b = k``. La forma conserva el área, es no negativa y es
    invariante al intercambiar los dos estados (``a ↔ b`` con ``P → −P``).

    Con ``RELAX_CONVENTION == "normos"`` las tasas son las de NORMOS-SITE:
    ``w_a = k(1 + |P|)`` y ``w_b = k(1 − |P|)`` con los mismos pesos. Coincide
    con lo anterior para P ≤ 0; para P > 0 no cumple el balance detallado, la
    forma puede tener regiones negativas (NORMOS no las recorta) y depende de
    qué estado se llame a. Verificado contra el binario de SITE (demo
    27.01.1994) con ``OME = 2k`` (MHz): ``validacion/generador/sonda_relajacion*.py``.
    """
    vv = np.asarray(v, dtype=float)
    g = max(float(gamma), 1e-9) / 2.0
    per_mm_s = _relax_rate_per_mm_s()
    try:
        rate_v = (10.0 ** float(log10_nu)) / per_mm_s
    except OverflowError:
        rate_v = 1e12 / per_mm_s
    k = max(float(rate_v), 0.0)
    pol = float(np.clip(float(polarization), -1.0, 1.0))
    p_a = 0.5 * (1.0 + pol)
    p_b = 0.5 * (1.0 - pol)
    z_a = g + 1j * (vv - float(center_a))
    z_b = g + 1j * (vv - float(center_b))
    voigt = LINE_PROFILE_KIND == "Voigt"
    if k <= 0.0:
        # Sin saltos: cada estado aporta según su población.
        if voigt:
            return (p_a * _voigt_peak_normalized(vv, float(center_a), g)
                    + p_b * _voigt_peak_normalized(vv, float(center_b), g))
        return p_a * np.real(g / z_a) + p_b * np.real(g / z_b)
    normos = RELAX_CONVENTION == "normos"
    if normos:
        w_a = k * (1.0 + abs(pol))
        w_b = k * (1.0 - abs(pol))
    else:
        w_a = 2.0 * k * p_b
        w_b = 2.0 * k * p_a
    if voigt:
        resp = _two_state_voigt(vv, float(center_a), float(center_b), g,
                                p_a, p_b, w_a, w_b)
        return resp if normos else np.maximum(resp, 0.0)
    det = z_a * z_b + z_a * w_b + z_b * w_a
    det = np.where(np.abs(det) < 1e-300, 1e-300 + 0j, det)
    resp = g * (p_a * z_b + p_b * z_a + w_a + w_b) / det
    # Blume es no negativo por construcción; el convenio NORMOS puede no
    # serlo y NORMOS no recorta, así que tampoco aquí.
    return np.real(resp) if normos else np.maximum(np.real(resp), 0.0)


def two_state_sextet_absorption(
    v: np.ndarray,
    delta: float, quad: float, bhf: float,
    weights: np.ndarray, gammas: np.ndarray,
    log10_nu: float,
    polarization: float = 0.0,
    bext: float = 0.0,
) -> np.ndarray:
    """Sextete de dos estados +BHF ↔ −BHF con pesos/anchuras explícitos por línea.

    Primitivo Blume–Tjon compartido: cada transición intercambia entre la
    frecuencia calculada con +BHF y la calculada con −BHF a tasa ν. Las dos
    convenciones de intensidad del proyecto construyen ``weights``/``gammas``
    y delegan aquí.

    ``bext`` (T) es un campo externo aplicado: el hiperfino se invierte con el
    espín y el externo no, así que los dos estados ven BEXT ± BHF y cada línea
    se desplaza igual en ambos, como en NORMOS-SITE. En el límite rápido el sextete colapsa a
    uno de campo BEXT (más P·BHF si las poblaciones están polarizadas) en lugar
    de a un doblete. 0 = sin campo externo (comportamiento histórico).
    """
    mag = active_sextet_pattern() * (float(bhf) / BHF_DEFAULT_T)
    ext = active_sextet_pattern() * (float(bext) / BHF_DEFAULT_T)
    q = float(quad) * LINE_QUAD_PATTERN
    c_plus = float(delta) + q + ext + mag
    c_minus = float(delta) + q + ext - mag
    out = np.zeros_like(np.asarray(v, dtype=float), dtype=float)
    for ca, cb, g, w in zip(c_plus, c_minus, gammas, weights):
        out += float(w) * two_state_exchange_profile(
            v, float(ca), float(cb), float(g), float(log10_nu),
            float(polarization))
    return out


def relaxation_blume_tjon_two_state_absorption(
    v: np.ndarray,
    delta: float, quad: float, bhf: float,
    gamma1: float, gamma2: float, gamma3: float,
    depth: float, int1: float, int2: float, int3: float,
    log10_nu: float,
    polarization: float = 0.0,
    bext: float = 0.0,
) -> np.ndarray:
    """Modelo dinámico simplificado de dos estados +BHF ↔ -BHF.

    Es la primera versión tipo Blume–Tjon: cada transición intercambia entre la
    frecuencia calculada con +BHF y la calculada con -BHF. Reproduce los límites
    lento (sextete), intermedio (ensanchamiento/coalescencia) y rápido
    (doblete/singlete promediado) sin interpretar la fracción rápida como fase
    química independiente.
    """
    weights = np.array([int3 * int1, int3 * int2, int3, int3, int3 * int2, int3 * int1], dtype=float)
    gammas = float(gamma1) * np.array([1.0, gamma2, gamma3, gamma3, gamma2, 1.0], dtype=float)
    if INTENSITY_CONVENTION == "area":
        # Como en el sextete estático: antes se ignoraba el convenio.
        weights = _area_to_depth_weights(weights, gammas)
    return float(depth) * two_state_sextet_absorption(
        v, delta, quad, bhf, weights, gammas, log10_nu, polarization, bext)


def component_absorption(
    v: np.ndarray, kind: str, p: np.ndarray, *, extras: dict | None = None,
) -> np.ndarray:
    if kind == "Singlete":
        delta, _quad, _bhf, gamma1, _gamma2, _gamma3, depth, int1, _int2, _int3 = p
        return singlet_absorption(v, delta, gamma1, depth, int1)
    if kind == "Doblete":
        delta, quad, _bhf, gamma1, gamma2, _gamma3, depth, int1, int2, _int3 = p
        return doublet_absorption(v, delta, quad, gamma1, gamma2, depth, int1, int2)
    if kind == "Relajacion":
        delta, quad, bhf, gamma1, gamma2, gamma3, depth, int1, int2, int3 = p
        frac = 1.0
        log10_nu = None
        if extras is not None:
            frac = float(extras.get("blocked_fraction", extras.get("relax_fraction", 1.0)))
            if "log10_nu" in extras or "relax_log_nu" in extras:
                log10_nu = float(extras.get("log10_nu", extras.get("relax_log_nu")))
        return relaxation_empirical_absorption(
            v, delta, quad, bhf, gamma1, gamma2, gamma3,
            depth, int1, int2, int3, frac, log10_nu,
        )
    if kind == "BlumeTjon":
        delta, quad, bhf, gamma1, gamma2, gamma3, depth, int1, int2, int3 = p
        log10_nu = 5.0
        if extras is not None:
            log10_nu = float(extras.get("log10_nu", extras.get("relax_log_nu", log10_nu)))
        pol = float(extras.get("polarization",
                                extras.get("relax_polarization", 0.0))) if extras else 0.0
        bext = float(extras.get("bext", extras.get("relax_bext", 0.0))) if extras else 0.0
        return relaxation_blume_tjon_two_state_absorption(
            v, delta, quad, bhf, gamma1, gamma2, gamma3,
            depth, int1, int2, int3, log10_nu, pol, bext,
        )
    if kind == "NeelSize":
        delta, quad, bhf, gamma1, gamma2, gamma3, depth, int1, int2, int3 = p
        extras = extras or {}
        return neel_size_relaxation_absorption(
            v, delta, quad, bhf, gamma1, gamma2, gamma3,
            depth, int1, int2, int3,
            temperature_k=float(extras.get("temperature_k", extras.get("neel_temp_k", 300.0))),
            log10_keff=float(extras.get("log10_keff", extras.get("neel_log10_keff", 4.0))),
            mean_d_nm=float(extras.get("mean_d_nm", extras.get("neel_mean_d_nm", 8.0))),
            sigma_lognormal=float(extras.get("sigma_lognormal", extras.get("neel_sigma", 0.25))),
            log10_tau0=float(extras.get("log10_tau0", extras.get("neel_log10_tau0", -9.0))),
            n_bins=int(round(float(extras.get("n_bins", extras.get("neel_bins", 20.0))))),
        )
    if extras:
        return sextet_absorption(
            v, *p,
            treatment=str(extras.get("treatment", "1st_order")),
            beta=float(extras.get("beta", 0.0)),
            n_quad=int(extras.get("n_quad", 20)),
            eta=float(extras.get("eta", 0.0)),
            phi=float(extras.get("phi", 0.0)),
            beam_theta=float(extras.get("beam_theta", 0.0)),
            beam_phi=float(extras.get("beam_phi", 0.0)),
            width_model=str(extras.get("width_model", "free")),
            sigma_bhf=float(extras.get("sigma_bhf", 0.0)),
            sigma_delta=float(extras.get("sigma_delta", 0.0)),
            sigma_quad=float(extras.get("sigma_quad", 0.0)),
        )
    return sextet_absorption(v, *p)


#: Semianchura del kernel de la fuente, en FWHM. La Lorentziana tiene colas
#: ~1/v², así que truncarla corta: a ±20 FWHM se pierde un 1.6 % del peso, y
#: RENORMALIZAR ese kernel truncado redistribuye el peso perdido al centro y
#: falsea la absorción. Medido contra el binario de SITE (sonda FSO), pasar de
#: ±20 renormalizado a ±200 sin renormalizar baja el rms del modelo de
#: 2.8·10⁻³ a 1.5·10⁻⁴ — 19× mejor.
SOURCE_KERNEL_HALF_WIDTHS = 200.0


def _source_kernel(v: np.ndarray, fwhm: float) -> np.ndarray | None:
    """Kernel Lorentziano de la línea de la fuente, integrado por canal.

    Cada peso es la integral analítica de la Lorentziana sobre la anchura del
    canal (diferencias de arctan): exacto incluso cuando la FWHM de la fuente
    es comparable al paso de la malla. Devuelve ``None`` si no procede
    convolucionar (malla degenerada o fuente ≪ canal).

    **No se renormaliza**: los pesos son las integrales reales y su suma es
    algo menor que 1. El déficit es la cola que queda fuera de la ventana, y
    dejarlo fuera equivale a suponer que allí no hay absorción — exactamente
    la corrección ``WING`` de NORMOS (rama IFTRAN).
    """
    if v.size < 5 or fwhm <= 0:
        return None
    # Paso en valor absoluto: con el eje descendente («sentido invertido») la
    # mediana con signo es negativa y antes se saltaba la convolución entera.
    # El kernel es simétrico, así que vale igual en los dos sentidos.
    dv = abs(float(np.median(np.diff(v))))
    if dv <= 0 or fwhm < 0.05 * dv:
        return None
    # Cota superior por tamaño: más allá del propio rango de datos la cola ya
    # solo ve el relleno de borde y no aporta.
    wanted = int(np.ceil(SOURCE_KERNEL_HALF_WIDTHS * fwhm / dv))
    half = max(3, min(wanted, 4 * int(v.size)))
    edges = (np.arange(-half, half + 2, dtype=float) - 0.5) * dv
    g = fwhm / 2.0
    cdf = np.arctan(edges / g)
    return np.diff(cdf) / np.pi


def _total_absorption(v: np.ndarray, components) -> np.ndarray:
    """Suma de las absorciones de ``components`` en ``v`` (ver ``total_model``)."""
    a_tot = np.zeros_like(v, dtype=float)
    for comp in components:
        if isinstance(comp, tuple):
            if len(comp) == 3:
                kind, p, extras = comp
                a_tot += component_absorption(v, kind, p, extras=extras)
            else:
                kind, p = comp
                a_tot += component_absorption(v, kind, p)
        else:
            a_tot += sextet_absorption(v, *comp)
    return a_tot


def _uniform_axis(v: np.ndarray, rel_tol: float = 1e-3) -> bool:
    """¿Paso constante en el orden dado? (eje triangular doblado o un barrido)."""
    if v.size < 3:
        return True
    dv = np.diff(v)
    med = float(np.median(dv))
    return med != 0.0 and float(np.max(np.abs(dv - med))) <= rel_tol * abs(med)


def _source_convolved(v: np.ndarray, a_eff: np.ndarray, fwhm: float, *,
                      fft: bool = False) -> np.ndarray:
    """Convolución de ``a_eff`` con la línea de la fuente en una malla UNIFORME.

    ``fft``: por FFT (mallas finas con kernels de miles de puntos, donde la
    convolución directa tarda segundos); difiere en ~10⁻¹⁶."""
    ker = _source_kernel(v, fwhm)
    if ker is None:
        return a_eff
    pad = ker.size // 2
    padded = np.concatenate([np.full(pad, a_eff[0]), a_eff, np.full(pad, a_eff[-1])])
    if fft:
        from scipy.signal import fftconvolve
        return fftconvolve(padded, ker, mode="valid")
    return np.convolve(padded, ker, mode="valid")


#: Puntos máximos de la malla uniforme auxiliar de la integral de transmisión.
NONUNIFORM_GRID_MAX = 200_000


def _source_convolved_nonuniform(v: np.ndarray, components, fwhm: float) -> np.ndarray:
    """Integral de transmisión en un eje NO uniforme (eje sinusoidal, eje propio
    del fichero, dos ramas).

    La convolución con la fuente va por índice de canal y supone paso constante:
    en un eje sinusoidal (paso de 10⁻⁴ a 10⁻² mm/s) se equivocaba hasta un 2 %
    de la línea base en el centro de las líneas. Aquí se evalúa 1 − exp(−τ) en
    una malla uniforme que cubre el rango de ``v``, con paso ≤ ¼ del mediano y
    ≤ FWHM/16, se convoluciona y se interpola a ``v``.
    """
    finite = np.isfinite(v)
    if not np.any(finite):
        return 1.0 - np.exp(-_total_absorption(v, components))
    vs = np.unique(v[finite])
    if vs.size < 3:
        return 1.0 - np.exp(-_total_absorption(v, components))
    step = float(np.median(np.diff(vs))) / 4.0
    if fwhm > 0:
        step = min(step, fwhm / 16.0)
    lo, hi = float(vs[0]), float(vs[-1])
    n = int(np.ceil((hi - lo) / step)) + 1
    n = max(5, min(n, NONUNIFORM_GRID_MAX))
    vu = np.linspace(lo, hi, n)
    au = _source_convolved(vu, 1.0 - np.exp(-_total_absorption(vu, components)), fwhm,
                           fft=True)
    return np.interp(v, vu, au)


def total_model(
    v: np.ndarray,
    baseline: float,
    slope: float,
    components,
    sat_scale: float | None = None,
    curv: float = 0.0,
    transmission_src: float | None = None,
    curv3: float = 0.0,
    curv4: float = 0.0,
    transmission_frac: float = 1.0,
) -> np.ndarray:
    """Modelo de transmisión.

    ``components`` es lista de ``(kind, params)`` o ``(kind, params, extras)``.

    Si ``sat_scale`` (C>0) se da, se aplica el modelo de absorbente grueso
    (saturación exponencial):

        T = baseline + slope·v − C·(1 − exp(−A_tot/C)),   A_tot = Σ_c A_c.

    En el límite C→∞ se recupera el modelo delgado lineal
    T = baseline + slope·v − A_tot. C es la amplitud de saturación (≈ f_s·baseline).

    Si ``transmission_src`` no es ``None`` (modo ``absorber_model=
    "transmission"``, mejora banco NORMOS §6.3), se calcula la INTEGRAL DE
    TRANSMISIÓN: A_tot se interpreta como profundidad óptica τ(E) y

        T = baseline + slope·v + curv·v² − f_s · L_src ⊗ [1 − exp(−τ)]

    con L_src la línea de la fuente (Lorentziana de FWHM ``transmission_src``
    en mm/s, normalizada; 0 → sin convolución). En el límite fino
    (τ≪1, fuente estrecha) reproduce el modelo delgado.

    ``transmission_frac`` (f_s) es la FRACCIÓN RESONANTE de la fuente: el FSO
    de NORMOS-SITE. Solo una fracción de los fotones que llegan pertenece a la
    línea Mössbauer; el resto atraviesa sin poder absorberse, así que la
    transmisión satura en ``1 − f_s`` y no en 0. Con f_s = 1 (defecto) no hay
    cambio. NO es degenerado con la profundidad: ``depth`` escala τ DENTRO de
    la exponencial y f_s escala el resultado ya saturado — solo se confunden
    en el límite fino.

    ``curv`` añade un término cuadrático de base (efecto geométrico residual
    tras el doblado; mejora banco NORMOS §6.8). ``curv3``/``curv4`` añaden
    los términos cúbico y cuártico (paridad con los fondos BKG(4)/BKG(5) de
    NORMOS, banco-2 §K2). Con todos a 0 no hay cambio.
    """
    a_tot = _total_absorption(v, components)
    if transmission_src is not None:
        v_arr = np.asarray(v, dtype=float)
        if _uniform_axis(v_arr):
            a_eff = _source_convolved(v_arr, 1.0 - np.exp(-a_tot),
                                      float(transmission_src))
        else:
            a_eff = _source_convolved_nonuniform(v_arr, components,
                                                 float(transmission_src))
        frac = float(transmission_frac)
        if frac != 1.0:
            a_eff = frac * a_eff
    elif sat_scale is not None and np.isfinite(sat_scale) and sat_scale > 0:
        a_eff = sat_scale * (1.0 - np.exp(-a_tot / sat_scale))
    else:
        a_eff = a_tot
    out = baseline + slope * v - a_eff
    if curv or curv3 or curv4:
        # Fondo polinómico hasta v⁴ (banco NORMOS-2 §K2: BKG(3..5) de SITE).
        vv = np.asarray(v, dtype=float)
        out = out + curv * vv ** 2 + curv3 * vv ** 3 + curv4 * vv ** 4
    return out
