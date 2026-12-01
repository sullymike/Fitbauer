"""Importación de modelos de WinNormos (experimentos de Igor ``.pxp``).

WinNormos (R. A. Brand, WissEl) es NORMOS dentro de Igor Pro: cada espectro es
una carpeta ``root:Packages:Normos:<nombre>`` con sus ondas de datos y de ajuste.
De la parte SITE se leen:

* ``SiteL`` (enteros, 20 × (1+NSUB)): en la columna 0, ``NSUB`` en la fila 14;
  en la de cada sitio, ``NLINE`` en la fila 2 (1 singlete, 2 doblete, 6 u 8
  magnético).
* ``SiteValues`` (20 × (1+NSUB) × 5): capa 0 = valores iniciales, 1 = ajustados,
  2 = errores. Filas de un sitio: ARE, WID, ISO, QUA, BHF, W21, A21, A13, A23,
  A73, W13, W23, W73 (los nombres de NORMOS).
* ``SiteIndex`` (capa 0): 1 = el parámetro se ajusta.

El modelo se escribe como un ``.JOB`` de NORMOS y pasa por el mismo traductor
(:func:`core.normos_job.job_to_model_state`): WinNormos usa los convenios de
NORMOS. El orden de las filas se comprobó reproduciendo con Fitbauer la curva
teórica que WinNormos guarda (``SiteTheory``): singletes y dobletes coinciden a
1e-8; los sextetes difieren en las posiciones porque WinNormos 2020 usa otras
constantes nucleares para el ⁵⁷Fe (GFR = −0.56978, μ = 0.09062) que el NORMOS de
DOS, cuyo patrón es el de Fitbauer (se avisa).

El formato de Igor («packed experiment») es público: registros con cabecera
``(tipo, versión, bytes)``; los de tipo 3 son ondas en formato IBW v5 y los
9/10 abren y cierran carpetas. Solo se leen números; no se ejecuta nada.
"""
from __future__ import annotations

import struct
from pathlib import Path

import numpy as np

from mossbauer_i18n import tr

from core.normos_job import job_to_model_state

_FILAS = ("ARE", "WID", "ISO", "QUA", "BHF", "W21", "A21",
          "A13", "A23", "A73", "W13", "W23", "W73")
#: Parámetros de NORMOS que tiene cada tipo de subespectro (por NLINE).
_POR_NLINE = {
    1: ("ARE", "WID", "ISO"),
    2: ("ARE", "WID", "ISO", "QUA", "W21", "A21"),
    6: ("ARE", "WID", "ISO", "QUA", "BHF", "A13", "A23", "W13", "W23"),
    8: ("ARE", "WID", "ISO", "QUA", "BHF", "A13", "A23", "A73", "W13", "W23", "W73"),
}
#: Conjuntos de ejemplo que trae la plantilla de WinNormos.
EJEMPLOS_WINNORMOS = frozenset({"Cal08090", "DISTDEMO0"})

_TIPOS_NUMERICOS = {2: "f4", 4: "f8", 0x08: "i1", 0x10: "i2", 0x20: "i4",
                    0x48: "u1", 0x50: "u2", 0x60: "u4"}


class WinNormosError(ValueError):
    """El fichero no es un experimento de WinNormos que se sepa leer."""


def read_pxp_waves(data: bytes) -> dict[str, np.ndarray]:
    """Ondas numéricas de un ``.pxp``: ``{"carpeta/…/nombre": array}``.

    Las dimensiones van en el orden de Igor (filas primero).
    """
    for orden in ("<", ">"):
        try:
            return _lee(data, orden)
        except (struct.error, ValueError):
            continue
    raise WinNormosError(tr("winnormos.e_not_pxp",
                            default="No es un experimento de Igor (.pxp) legible."))


def _lee(data: bytes, o: str) -> dict[str, np.ndarray]:
    pos, carpetas, out = 0, [], {}
    while pos + 8 <= len(data):
        tipo, _ver, n = struct.unpack_from(o + "hhi", data, pos)
        if n < 0 or pos + 8 + n > len(data):
            raise ValueError("registro fuera del fichero")
        cuerpo = data[pos + 8: pos + 8 + n]
        tipo &= 0x7FFF
        if tipo == 9:
            carpetas.append(cuerpo[:32].split(b"\0")[0].decode("latin1"))
        elif tipo == 10 and carpetas:
            carpetas.pop()
        elif tipo == 3 and len(cuerpo) >= 64 + 320 \
                and struct.unpack_from(o + "h", cuerpo, 0)[0] == 5:
            wh = 64
            npnts = struct.unpack_from(o + "i", cuerpo, wh + 12)[0]
            wtipo = struct.unpack_from(o + "h", cuerpo, wh + 16)[0]
            nombre = cuerpo[wh + 28: wh + 60].split(b"\0")[0].decode("latin1")
            dims = [d for d in struct.unpack_from(o + "4i", cuerpo, wh + 68) if d] or [npnts]
            dt = _TIPOS_NUMERICOS.get(wtipo & 0xFF) if wtipo else None
            if dt and npnts and 320 + wh + npnts * np.dtype(dt).itemsize <= len(cuerpo):
                arr = np.frombuffer(cuerpo, o + dt, npnts, wh + 320)
                out["/".join(carpetas + [nombre])] = arr.reshape(dims, order="F")
        pos += 8 + n
    if not out:
        raise ValueError("sin ondas")
    return out


def _carpeta(ondas: dict, nombre: str) -> str:
    for clave in ondas:
        partes = clave.split("/")
        if len(partes) >= 4 and partes[-4] == "Normos" and partes[-3] == nombre:
            return "/".join(partes[:-2]) + "/"
    raise WinNormosError(tr("winnormos.e_no_dataset", name=nombre,
                            default="No hay ningún espectro «{name}» en el experimento."))


def list_datasets(ondas: dict) -> list[dict]:
    """Espectros con ajuste SITE: ``[{"name", "nsub", "kinds", "example"}]``."""
    vistos: list[dict] = []
    for clave, arr in ondas.items():
        partes = clave.split("/")
        if partes[-1] != "SiteL" or len(partes) < 4 or partes[-4] != "Normos":
            continue
        nombre = partes[-3]
        nsub = int(arr[14, 0]) if arr.ndim == 2 and arr.shape[0] > 14 else 0
        if nsub < 1 or arr.shape[1] < nsub + 1:
            continue
        nlines = [int(arr[2, i]) for i in range(1, nsub + 1)]
        vistos.append({"name": nombre, "nsub": nsub, "nlines": nlines,
                       "example": nombre in EJEMPLOS_WINNORMOS})
    return vistos


def dataset_to_job(ondas: dict, nombre: str) -> tuple[str, list[str], dict]:
    """El ajuste SITE de un espectro como texto ``.JOB`` (más avisos e info)."""
    base = _carpeta(ondas, nombre)
    try:
        sl = ondas[base + "Site/SiteL"]
        sv = ondas[base + "Site/SiteValues"]
        si = ondas[base + "Site/SiteIndex"]
    except KeyError as exc:
        raise WinNormosError(tr("winnormos.e_no_site", name=nombre,
                                default="«{name}» no tiene ajuste SITE.")) from exc
    nsub = int(sl[14, 0])
    capa = 1 if np.any(sv[:, 1:nsub + 1, 1]) else 0
    avisos: list[str] = []
    if capa == 0:
        avisos.append(tr("winnormos.w_initial",
                         default="El espectro no tiene ajuste guardado: se toman los valores iniciales."))
    pares = [f"NSUB={nsub}"]
    for i in range(1, nsub + 1):
        nline = int(sl[2, i])
        if nline not in _POR_NLINE:
            raise WinNormosError(tr("winnormos.e_nline", i=i, nline=nline,
                                    default="Sitio {i}: NLINE = {nline} no admitido."))
        pares.append(f"NLINE({i})={nline}")
        for fila, clave in enumerate(_FILAS):
            if clave not in _POR_NLINE[nline]:
                continue
            pares.append(f"{clave}({i})={float(sv[fila, i, capa]):.9g}")
            if int(si[fila, i, 0]):
                pares.append(f"{clave}FIT({i})=.TRUE.")
        if nline == 8 and float(sv[_FILAS.index("A73"), i, capa]) == 0.0:
            pares[pares.index(f"NLINE({i})=8")] = f"NLINE({i})=6"
    datos = ondas.get(base + "Data/SpecDPara")
    vmax = float(datos[0]) if datos is not None and datos.size else None
    gfr = float(sv[7, 0, capa]) if sv.shape[0] > 7 else None
    texto = ("WINNORMS.MOS\nWINNORMS.JOB\nWINNORMS.RES\nWINNORMS.PLT\n"
             " &DATA\n NLTEXT=0, TRIANG=.TRUE.,\n &END\n &PARAM\n "
             + ",\n ".join(pares) + ",\n &END\n")
    info = {"vmax": vmax, "gfr": gfr, "layer": capa,
            "nlines": [int(sl[2, i]) for i in range(1, nsub + 1)]}
    return texto, avisos, info


def pxp_to_model_state(path_or_bytes, dataset: str | None = None) -> dict:
    """Convierte el ajuste SITE de un espectro de un ``.pxp`` de WinNormos.

    Sin ``dataset`` se toma el primero que no sea un ejemplo de la plantilla.
    Devuelve lo mismo que :func:`core.normos_job.job_to_model_state` más
    ``"dataset"`` y ``"datasets"``.
    """
    data = (Path(path_or_bytes).read_bytes()
            if not isinstance(path_or_bytes, (bytes, bytearray)) else bytes(path_or_bytes))
    ondas = read_pxp_waves(data)
    conjuntos = list_datasets(ondas)
    if not conjuntos:
        raise WinNormosError(tr("winnormos.e_empty",
                                default="El experimento no tiene ningún ajuste SITE de WinNormos."))
    if dataset is None:
        propios = [c for c in conjuntos if not c["example"]]
        dataset = (propios or conjuntos)[0]["name"]
    texto, avisos, info = dataset_to_job(ondas, dataset)
    r = job_to_model_state(texto)
    r["warnings"] = avisos + list(r["warnings"])
    if any(n in (6, 8) for n in info["nlines"]):
        r["warnings"].append(tr(
            "winnormos.w_constants", gfr=f"{info['gfr']:.5f}" if info["gfr"] else "—",
            default=("WinNormos usa para el ⁵⁷Fe otras constantes nucleares (GFR = {gfr}) "
                     "que el NORMOS de DOS, cuyo patrón de líneas usa Fitbauer: el campo "
                     "de un sextete sale ~0.25 % distinto al reajustar.")))
    if info["vmax"]:
        r["warnings"].append(tr(
            "winnormos.w_vmax", vmax=f"{info['vmax']:+.4f}",
            default=("Vmax de WinNormos = {vmax} mm/s: no se aplica; se conserva la "
                     "calibración de Fitbauer.")))
    r["dataset"] = dataset
    r["datasets"] = conjuntos
    r["vmax"] = None
    return r
