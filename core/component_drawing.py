"""Componentes dibujadas sobre el espectro: del gesto a los parámetros.

La GUI (``gui/component_drawing_ui.py``) recoge el gesto con el ratón y aquí
se traduce, sin widgets, a δ, ΔEQ y BHF con el patrón de sextete activo
(``core.constants.active_sextet_pattern``) y la misma convención de
cuadrupolo que el modelo (``LINE_QUAD_PATTERN``: líneas 1 y 6 a +ΔEQ/2, las
interiores a −ΔEQ/2).

Gestos:

- singlete: un clic en el mínimo → δ;
- doblete: arrastrar de una línea a la otra → δ (punto medio) y ΔEQ
  (separación);
- sextete: arrastrar de la línea 1 a la 6 → δ y BHF; después, llevar el
  puntero a una línea interior → ΔEQ (las líneas 1 y 6 quedan donde se
  dibujaron, las interiores se desplazan).

La profundidad sale de la altura del clic: :func:`solve_depth` busca la que
hace que el modelo de la componente sola pase por ese punto.
"""

from __future__ import annotations

from typing import Callable

import numpy as np

from core.constants import BHF_DEFAULT_T, LINE_QUAD_PATTERN, active_sextet_pattern
from core.physics import sextet_line_positions

#: |ΔEQ| máximo que se acepta al dibujar un sextete (mm/s).
MAX_DRAWN_QUAD = 4.0
#: Separación mínima del arrastre (mm/s): menos es un clic, no un arrastre.
MIN_DRAG = 0.05

DRAWABLE_KINDS = ("Singlete", "Doblete", "Sextete")


def singlet_from_click(x: float) -> dict[str, float]:
    return {"delta": float(x)}


def doublet_from_drag(x0: float, x1: float) -> dict[str, float]:
    """δ en el punto medio y ΔEQ = separación entre las dos líneas."""
    return {"delta": 0.5 * (float(x0) + float(x1)), "quad": abs(float(x1) - float(x0))}


def _outer_span_33t() -> float:
    p = active_sextet_pattern()
    return float(p[5] - p[0])


def sextet_from_drag(x0: float, x1: float) -> dict[str, float]:
    """Líneas 1 y 6 en ``x0``/``x1`` → δ y BHF (sin cuadrupolo)."""
    span = abs(float(x1) - float(x0))
    return {"delta": 0.5 * (float(x0) + float(x1)),
            "bhf": span / _outer_span_33t() * BHF_DEFAULT_T, "quad": 0.0}


def sextet_with_quad(outer: dict[str, float], x: float) -> dict[str, float]:
    """Cuadrupolo de un sextete ya dibujado: la línea interior más cercana al
    puntero (en su sitio sin cuadrupolo) se lleva a ``x``.

    Las líneas 1 y 6 no se mueven: su punto medio es δ + ΔEQ/2, así que δ
    baja en ΔEQ/2. ``|ΔEQ|`` se limita a :data:`MAX_DRAWN_QUAD`.
    """
    mid16 = float(outer["delta"])
    bhf = float(outer["bhf"])
    base = active_sextet_pattern() * (bhf / BHF_DEFAULT_T) + mid16
    inner = [1, 2, 3, 4]
    i = min(inner, key=lambda k: abs(base[k] - float(x)))
    # x = mid16 + P_i·B/33 − ΔEQ  (P_i·B/33 + mid16 = base[i]; ver LINE_QUAD_PATTERN)
    quad = float(np.clip(base[i] - float(x), -MAX_DRAWN_QUAD, MAX_DRAWN_QUAD))
    return {"delta": mid16 - LINE_QUAD_PATTERN[0] * quad, "bhf": bhf, "quad": quad}


def line_positions(kind: str, values: dict[str, float]) -> np.ndarray:
    """Posiciones de las líneas de la componente (para la vista previa)."""
    delta = float(values.get("delta", 0.0))
    quad = float(values.get("quad", 0.0))
    if kind == "Singlete":
        return np.array([delta])
    if kind == "Doblete":
        return np.array([delta - quad / 2.0, delta + quad / 2.0])
    return sextet_line_positions(delta, quad, float(values.get("bhf", 0.0)))


def solve_depth(dip_at: Callable[[float], float], target: float,
                start: float = 0.05, lo: float = 1e-5, hi: float = 5.0) -> float:
    """Profundidad con la que la componente sola baja ``target`` en el punto
    del clic. ``dip_at(depth)`` = cuánto baja el modelo ahí con esa
    profundidad. Es casi lineal (absorbente fino); unas pocas iteraciones de
    proporción bastan también con el modelo de espesor."""
    target = float(target)
    if not np.isfinite(target) or target <= 0:
        return lo
    depth = float(start)
    for _ in range(6):
        dip = float(dip_at(depth))
        if not np.isfinite(dip) or dip <= 1e-12:
            return float(np.clip(depth, lo, hi))
        new = float(np.clip(depth * target / dip, lo, hi))
        if abs(new - depth) <= 1e-6 * max(depth, 1e-9):
            return new
        depth = new
    return depth


# ── Tiradores sobre componentes existentes (mover lo ya creado) ──────────
#: Índice especial del tirador central (δ).
CENTER = -1


def handle_positions(kind: str, values: dict[str, float]) -> list[tuple[int, float]]:
    """Tiradores de una componente: ``(línea, x)`` por línea y el central
    (:data:`CENTER`) en δ. El singlete solo tiene el central."""
    delta = float(values.get("delta", 0.0))
    if kind == "Singlete":
        return [(CENTER, delta)]
    lines = line_positions(kind, values)
    return [(i, float(x)) for i, x in enumerate(lines)] + [(CENTER, delta)]


def handle_params(kind: str, line: int) -> tuple[str, ...]:
    """Parámetros que cambia arrastrar ese tirador."""
    if line == CENTER or kind == "Singlete":
        return ("delta",)
    if kind == "Doblete":
        return ("delta", "quad")
    return ("delta", "bhf") if line in (0, 5) else ("delta", "quad")


def drag_handle(kind: str, values: dict[str, float], line: int,
                x: float) -> dict[str, float]:
    """Valores nuevos al llevar el tirador ``line`` a ``x``.

    Como al dibujar, el otro extremo se queda quieto: en el doblete, la otra
    línea; en el sextete, la línea exterior opuesta (cambia BHF) o las dos
    exteriores (una interior cambia el cuadrupolo). El central traslada δ.
    """
    out = {k: float(v) for k, v in values.items()}
    x = float(x)
    if line == CENTER or kind == "Singlete":
        out["delta"] = x
        return out
    if kind == "Doblete":
        other = line_positions(kind, values)[1 - line]
        out.update(doublet_from_drag(other, x))
        return out
    quad = float(values.get("quad", 0.0))
    lines = line_positions(kind, values)
    mid16 = 0.5 * (lines[0] + lines[5])
    if line in (0, 5):
        other = lines[5 - line]
        outer = sextet_from_drag(other, x)
        out["bhf"] = outer["bhf"]
        out["delta"] = outer["delta"] - LINE_QUAD_PATTERN[0] * quad
        return out
    # Línea interior: x = mid16 + P_i·B/33 − ΔEQ.
    bhf = float(values.get("bhf", 0.0))
    base_i = mid16 + active_sextet_pattern()[line] * (bhf / BHF_DEFAULT_T)
    new_quad = float(np.clip(base_i - x, -MAX_DRAWN_QUAD, MAX_DRAWN_QUAD))
    out["quad"] = new_quad
    out["delta"] = mid16 - LINE_QUAD_PATTERN[0] * new_quad
    return out
