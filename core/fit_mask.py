"""Máscaras de ajuste: rangos de velocidad que el ajuste no usa.

Para impurezas anchas, picos espurios o zonas dañadas que tuercen el ajuste.
Los rangos se guardan en mm/s (``[(lo, hi), …]``) en el ``model_state`` de la
sesión (``fit_mask``) y en :class:`core.fit_engine.FitState`.

Reglas (ver ``docs`` y la ayuda):

- Los canales excluidos se deciden UNA vez, al empezar el ajuste, con el eje
  de partida: si Vmax o el centro se ajustan, el eje se mueve, pero el
  conjunto de canales no cambia (si cambiara, χ² daría saltos).
- Los canales excluidos se QUITAN del residuo (no se les pone peso cero):
  χ², grados de libertad, χ²ᵣ, AIC y BIC cuentan solo los canales usados.
- Para que la máscara no esconda un mal modelo, el resultado da también χ²ᵣ
  sobre todos los canales (``red_chi2_all``) y cuántos se excluyeron.
"""

from __future__ import annotations

from typing import Iterable

import numpy as np

#: Por encima de esta fracción de canales excluidos se avisa.
MASK_WARN_FRACTION = 0.25
#: Mínimo de canales que deben quedar para ajustar.
MIN_KEPT_CHANNELS = 10


def normalize_ranges(ranges: Iterable | None) -> list[tuple[float, float]]:
    """Rangos ordenados, con ``lo < hi`` y los solapados unidos."""
    out: list[list[float]] = []
    for item in ranges or []:
        try:
            a, b = (float(item[0]), float(item[1]))
        except (TypeError, ValueError, IndexError):
            continue
        if not (np.isfinite(a) and np.isfinite(b)) or a == b:
            continue
        out.append([min(a, b), max(a, b)])
    out.sort()
    merged: list[list[float]] = []
    for lo, hi in out:
        if merged and lo <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    return [(lo, hi) for lo, hi in merged]


def excluded_channels(velocity, ranges) -> np.ndarray:
    """``True`` en los canales cuya velocidad cae dentro de algún rango."""
    v = np.asarray(velocity, dtype=float)
    out = np.zeros(v.shape, dtype=bool)
    for lo, hi in normalize_ranges(ranges):
        out |= (v >= lo) & (v <= hi)
    return out


def kept_channels(velocity, ranges) -> np.ndarray:
    """Canales que usa el ajuste (todo ``True`` si no hay máscara)."""
    return ~excluded_channels(velocity, ranges)


def remove_range_at(ranges, x: float) -> list[tuple[float, float]]:
    """Los rangos sin el que contiene ``x`` (igual si ninguno lo contiene)."""
    return [(lo, hi) for lo, hi in normalize_ranges(ranges) if not (lo <= x <= hi)]


def describe_ranges(ranges, digits: int = 2) -> str:
    """«−8.20 … −6.90, 1.00 … 1.40 mm/s» (vacío si no hay)."""
    rs = normalize_ranges(ranges)
    if not rs:
        return ""
    return ", ".join(f"{lo:.{digits}f} … {hi:.{digits}f}" for lo, hi in rs) + " mm/s"


def lines_inside(ranges, positions) -> list[float]:
    """Posiciones de líneas del modelo que caen dentro de la máscara."""
    rs = normalize_ranges(ranges)
    return [float(p) for p in positions
            if any(lo <= float(p) <= hi for lo, hi in rs)]


def mask_warnings(velocity, ranges, line_positions=()) -> list[tuple[str, dict]]:
    """Avisos ``(clave, datos)`` sobre una máscara: demasiados canales fuera,
    muy pocos dentro o líneas del modelo tapadas. Las claves son de
    ``locales`` (``mask.warn_*``); la GUI y el informe las traducen."""
    v = np.asarray(velocity, dtype=float)
    if not normalize_ranges(ranges) or v.size == 0:
        return []
    excl = excluded_channels(v, ranges)
    n_ex, n = int(excl.sum()), int(v.size)
    out: list[tuple[str, dict]] = []
    if n - n_ex < MIN_KEPT_CHANNELS:
        out.append(("mask.warn_too_few", {"kept": n - n_ex}))
    elif n_ex > MASK_WARN_FRACTION * n:
        out.append(("mask.warn_fraction", {"pct": 100.0 * n_ex / n}))
    hidden = lines_inside(ranges, line_positions)
    if hidden:
        out.append(("mask.warn_lines", {
            "n": len(hidden), "where": ", ".join(f"{p:.2f}" for p in hidden)}))
    return out
