"""Borrar (una o todas) o reordenar componentes del modelo y renumerar.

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
    defecto. ``n_components`` baja en uno (puede quedar en 0: sin componentes).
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
    new_state["n_components"] = max(0, n_old - 1)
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


# ── Reordenar ────────────────────────────────────────────────────────────
@dataclass
class ComponentReorder:
    """Resultado de :func:`reorder_components`."""

    state: dict
    #: ``order[i]`` = número antiguo de la que pasa a ser la ``i + 1``.
    order: list[int]
    #: Solo las que cambian: ``{número antiguo: número nuevo}``.
    moved: dict[int, int] = field(default_factory=dict)


def _check_order(order, n: int) -> list[int]:
    order = [int(j) for j in order]
    if sorted(order) != list(range(1, n + 1)):
        raise ValueError(f"order must be a permutation of 1..{n}: {order}")
    return order


def _renamer(mapping: dict[int, int]):
    def rename(key: str) -> str:
        m = _PREFIX.match(str(key))
        if not m:
            return key
        j = int(m.group(1))
        return f"s{mapping.get(j, j)}_{m.group(2)}"
    return rename


def reorder_components(state: dict, order) -> ComponentReorder:
    """Cambia el orden de las ``n`` componentes en uso del ``model_state``.

    ``order`` lista los números antiguos en el orden nuevo (``[2, 1, 3]``
    intercambia la 1 y la 2). Se mueve todo lo que va por número (valores,
    fijos, cotas propias, tipo, modos, color, activa y ligaduras); ninguna
    ligadura se pierde y el modelo es el mismo: solo cambia la numeración. Las
    casillas por encima de ``n`` no se tocan.
    """
    n = int(state.get("n_components") or len(order))
    order = _check_order(order, n)
    old_to_new = {old: i + 1 for i, old in enumerate(order)}
    rename = _renamer(old_to_new)
    new_state = copy.deepcopy(state)
    for name in PREFIXED_MAPS:
        if isinstance(new_state.get(name), dict):
            new_state[name] = {rename(k): v for k, v in new_state[name].items()}
    for name in PER_COMPONENT_MAPS:
        if name not in new_state:
            continue
        mapping = new_state[name]
        if isinstance(mapping, (list, tuple)):
            mapping = {str(i + 1): v for i, v in enumerate(mapping)}
        out = {}
        for k, v in dict(mapping or {}).items():
            try:
                j = int(k)
            except (TypeError, ValueError):
                continue
            out[str(old_to_new.get(j, j))] = v
        new_state[name] = out
    if new_state.get("constraints"):
        new_state["constraints"] = [
            {**c, "target": rename(c["target"]), "source": rename(c["source"])}
            if isinstance(c, dict) and "target" in c and "source" in c else c
            for c in new_state["constraints"]]
    moved = {old: new for old, new in old_to_new.items() if old != new}
    return ComponentReorder(state=new_state, order=order, moved=moved)


def move_order(n: int, idx: int, step: int) -> list[int] | None:
    """Orden que sube (``step = -1``) o baja (``+1``) la componente ``idx``;
    ``None`` si ya está en el extremo."""
    j = idx + step
    if not (1 <= idx <= n and 1 <= j <= n):
        return None
    order = list(range(1, n + 1))
    order[idx - 1], order[j - 1] = order[j - 1], order[idx - 1]
    return order


def order_by_area(n: int, areas: dict[int, float]) -> list[int]:
    """Orden de mayor a menor área. Las que no tienen área (inactivas) van
    detrás en su orden; a igual área se respeta el orden actual."""
    with_area = sorted((j for j in range(1, n + 1) if j in areas),
                       key=lambda j: -float(areas[j]))
    return with_area + [j for j in range(1, n + 1) if j not in areas]


# ── Borrar todas ─────────────────────────────────────────────────────────
@dataclass
class ComponentsCleared:
    """Resultado de :func:`clear_components`."""
    state: dict                 # model_state sin componentes (n_components = 0)
    removed: int                # cuántas había en uso
    dropped_constraints: list[dict]


def clear_components(state: dict) -> ComponentsCleared:
    """Deja el ``model_state`` sin componentes en uso (``n_components = 0``).

    Las casillas conservan sus valores (quien añada una nueva pone los de por
    defecto); se desactivan todas y se quitan las ligaduras que nombran una
    componente. Línea base, máscara y demás opciones no se tocan.
    """
    new_state = copy.deepcopy(state)
    n_old = int(state.get("n_components") or 0)
    enabled = new_state.get("sextet_enabled")
    if isinstance(enabled, dict):
        new_state["sextet_enabled"] = {k: False for k in enabled}
    kept, dropped = [], []
    for c in new_state.get("constraints") or []:
        try:
            names = (str(c["target"]), str(c["source"]))
        except (KeyError, TypeError):
            kept.append(c)
            continue
        (dropped if any(_PREFIX.match(n) for n in names) else kept).append(c)
    if "constraints" in new_state or dropped:
        new_state["constraints"] = kept
    new_state["n_components"] = 0
    return ComponentsCleared(state=new_state, removed=n_old,
                             dropped_constraints=[dict(c) for c in dropped])
