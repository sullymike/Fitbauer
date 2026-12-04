"""Resultados del último ajuste dentro del fichero de sesión.

La sesión guardaba solo el modelo (valores, fijados, cotas…); los resultados
—errores, χ², diagnóstico, la curva y, en distribución, P(x)— se perdían al
recargarla y había que volver a ajustar. Aquí se pasan a JSON y se recuperan.

Solo se reconstruyen las clases de :data:`_CLASSES` (lista cerrada): una
sesión es un fichero que puede venir de otra persona y no debe poder crear
objetos arbitrarios. Los arrays de numpy, las tuplas y los diccionarios con
claves que no son texto se marcan para volver a su tipo.
"""

from __future__ import annotations

from typing import Any

import numpy as np

FORMAT_VERSION = 1


def _classes() -> dict[str, type]:
    from core.fit_diagnostics import Check
    from core.fit_engine import FitResult
    from gui.fit_workflow import GuiFitRenderState, GuiFitResult
    from mossbauer_distribution import BhfDistributionFit, BhfQuadDistribution2DFit
    return {c.__name__: c for c in (FitResult, BhfDistributionFit, BhfQuadDistribution2DFit,
                                     GuiFitResult, GuiFitRenderState, Check)}


def encode(obj: Any) -> Any:
    """Objeto → estructura JSON (con marcas de tipo donde hace falta)."""
    if obj is None or isinstance(obj, (bool, str)):
        return obj
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return {"__ndarray__": obj.tolist(), "dtype": str(obj.dtype)}
    if isinstance(obj, tuple):
        return {"__tuple__": [encode(x) for x in obj]}
    if isinstance(obj, list):
        return [encode(x) for x in obj]
    if isinstance(obj, dict):
        if all(isinstance(k, str) for k in obj):
            return {k: encode(v) for k, v in obj.items()}
        return {"__items__": [[encode(k), encode(v)] for k, v in obj.items()]}
    name = type(obj).__name__
    if name in _classes() and hasattr(obj, "__dict__"):
        return {"__class__": name,
                "fields": {k: encode(v) for k, v in vars(obj).items()}}
    raise TypeError(f"no serializable: {type(obj).__name__}")


def decode(data: Any) -> Any:
    """Inversa de :func:`encode`. Una clase fuera de la lista es un error."""
    if isinstance(data, list):
        return [decode(x) for x in data]
    if not isinstance(data, dict):
        return data
    if "__ndarray__" in data:
        return np.asarray(data["__ndarray__"], dtype=data.get("dtype") or None)
    if "__tuple__" in data:
        return tuple(decode(x) for x in data["__tuple__"])
    if "__items__" in data:
        return {_hashable(decode(k)): decode(v) for k, v in data["__items__"]}
    if "__class__" in data:
        cls = _classes().get(str(data["__class__"]))
        if cls is None:
            raise ValueError(f"clase no admitida en la sesión: {data['__class__']}")
        obj = cls.__new__(cls)
        for k, v in (data.get("fields") or {}).items():
            object.__setattr__(obj, str(k), decode(v))
        return obj
    return {k: decode(v) for k, v in data.items()}


def _hashable(key):
    return tuple(key) if isinstance(key, list) else key


def data_signature(y) -> dict | None:
    """Huella de los datos ajustados: el resultado solo vale para ellos."""
    if y is None:
        return None
    arr = np.asarray(y, dtype=float)
    return {"n": int(arr.size), "sum": float(np.nansum(arr)),
            "sum_sq": float(np.nansum(arr * arr))}


def same_data(sig: dict | None, y) -> bool:
    now = data_signature(y)
    if not sig or not now or int(sig.get("n", -1)) != now["n"]:
        return False
    for key in ("sum", "sum_sq"):
        a, b = float(sig.get(key, np.nan)), now[key]
        if not np.isclose(a, b, rtol=1e-9, atol=1e-12):
            return False
    return True
