"""Borrar una componente del modelo y renumerar las siguientes.

Todo lo que va por número de componente se mueve un puesto: los valores y
fijos (``s3_delta`` → ``s2_delta``), las cotas propias (``bounds_user``),
los mapas por componente (activa, tipo, modo de intensidades, tratamiento
del cuadrupolo, color) y las ligaduras. Una ligadura que use la componente
borrada no tiene sentido sin ella: se quita y se devuelve aparte para que la
GUI la enseñe antes de borrar (nada se pierde sin decirlo).

Trabaja sobre el ``model_state`` de la sesión (dict plano), así que sirve
igual para la GUI, plantillas y sesiones guardadas.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field

_PREFIX = re.compile(r"^s(\d+)_(.+)$")

#: Mapas ``{idx: valor}`` del ``model_state`` indexados por componente.
PER_COMPONENT_MAPS = ("sextet_enabled", "component_kind", "intensity_mode",
                      "quad_treatment", "component_color")
#: Diccionarios con claves ``s<idx>_<parámetro>``.
PREFIXED_MAPS = ("vars", "fixed", "bounds_user")


@dataclass
class ComponentRemoval:
    """Resultado de :func:`remove_component`."""

    state: dict
    removed: int
    #: Ligaduras que usaban la componente borrada (ya no están en ``state``).
    dropped_constraints: list[dict] = field(default_factory=list)
    #: Renumeración aplicada: ``{número antiguo: número nuevo}``.
    renumbered: dict[int, int] = field(default_factory=dict)


def _new_index(j: int, removed: int) -> int | None:
    """Número nuevo de la componente ``j`` (``None`` = la borrada)."""
    if j == removed:
        return None
    return j - 1 if j > removed else j


def rename_param(key: str, removed: int) -> str | None:
    """``s3_delta`` → ``s2_delta`` si se borra una anterior; ``None`` si el
    parámetro es de la borrada. Los que no son de componente no cambian."""
    m = _PREFIX.match(str(key))
    if not m:
        return key
    new = _new_index(int(m.group(1)), removed)
    return None if new is None else f"s{new}_{m.group(2)}"


def _shift_prefixed(mapping: dict, removed: int) -> dict:
    out = {}
    for k, v in mapping.items():
        nk = rename_param(k, removed)
        if nk is not None:
            out[nk] = v
    return out


def _shift_per_component(mapping, removed: int) -> dict:
    # Las sesiones antiguas guardaban algunos como listas (índice 0 = comp. 1).
    if isinstance(mapping, (list, tuple)):
        mapping = {str(i + 1): v for i, v in enumerate(mapping)}
    out = {}
    for k, v in dict(mapping or {}).items():
        try:
            j = int(k)
        except (TypeError, ValueError):
            continue
        new = _new_index(j, removed)
        if new is not None:
            out[str(new)] = v
    return out


def remove_component(state: dict, removed: int) -> ComponentRemoval:
    """Quita la componente ``removed`` (1…n) del ``model_state`` y renumera.

    El hueco del final queda vacío: quien lo use pone ahí una componente por
    defecto. ``n_components`` baja en uno (nunca por debajo de 1).
    """
    removed = int(removed)
    new_state = copy.deepcopy(state)
    for name in PREFIXED_MAPS:
        if isinstance(new_state.get(name), dict):
            new_state[name] = _shift_prefixed(new_state[name], removed)
    for name in PER_COMPONENT_MAPS:
        if name in new_state:
            new_state[name] = _shift_per_component(new_state[name], removed)

    kept, dropped = [], []
    for c in new_state.get("constraints") or []:
        try:
            target = rename_param(c["target"], removed)
            source = rename_param(c["source"], removed)
        except (KeyError, TypeError):
            kept.append(c)          # formato desconocido: no se toca
            continue
        if target is None or source is None:
            dropped.append(dict(c))
            continue
        kept.append({**c, "target": target, "source": source})
    if "constraints" in new_state or dropped:
        new_state["constraints"] = kept

    indices = {int(m.group(1)) for k in (state.get("vars") or {})
               if (m := _PREFIX.match(str(k)))}
    n_old = int(state.get("n_components") or max(indices, default=1))
    new_state["n_components"] = max(1, n_old - 1)
    # Lo que se le cuenta al usuario: solo las componentes en uso. La ventana
    # guarda valores de todas las casillas (hasta diez), y las que están por
    # encima de n_components también se desplazan, pero no «se renumeran».
    in_use = (set(range(1, n_old + 1)) if state.get("n_components")
              else indices | {1})
    renumbered = {j: j - 1 for j in sorted(in_use) if j > removed}
    return ComponentRemoval(state=new_state, removed=removed,
                            dropped_constraints=dropped, renumbered=renumbered)


def describe_constraint(c: dict) -> str:
    """``s2_gamma1 = 1·s3_gamma1 + 0`` en texto corto para avisos."""
    try:
        factor = float(c.get("factor", 1.0))
        offset = float(c.get("offset", 0.0))
    except (TypeError, ValueError):
        factor, offset = 1.0, 0.0
    text = f"{c.get('target', '?')} = {factor:g}·{c.get('source', '?')}"
    if offset:
        text += f" {'+' if offset > 0 else '−'} {abs(offset):g}"
    return text
