"""Importación de modelos de WMOSS (ficheros de parámetros ``.po``).

WMOSS (SEE Co.) guarda cada ajuste en un fichero de texto con los controles del
ajuste y, por sitio, sus parámetros lineales (área relativa) y no lineales
(desplazamiento, desdoblamiento, anchuras), cada uno con ``kon`` y cotas::

     101 'Rel. Area ' 0.9398129        101  1.000000
     101 'Shift     ' 0.1999012        101 -.5000000      2.000000
     103 'Gamma L   ' 0.3883509        103 0.2000000     0.5000000
     104 'Gamma R   ' 0.3883509        103 0.2000000     0.5000000

Convenios, comprobados contra las curvas de ajuste que WMOSS exporta (``.b``)
con los ficheros de ejemplo del grupo:

* ``Theor.Modl = 3`` son dobletes cuadrupolares de Lorentzianas: líneas en
  ``Shift ∓ dEq/2`` con anchuras ``Gamma L`` / ``Gamma R`` (FWHM, la izquierda y
  la derecha) y **la misma área** las dos, aunque las anchuras difieran.
* ``Rel. Area`` es la fracción del área total de absorción.
* ``kon`` igual al número del propio parámetro = libre; 0 = fijo; el número de
  otro parámetro = igual a él (``Gamma R`` → ``Gamma L``: anchuras iguales).
  Lineales y no lineales numeran cada uno por su lado (``101`` es a la vez el
  área y el desplazamiento del sitio 1).
* ``Shift`` va referido al α-Fe; Fitbauer da δ respecto a la fuente, así que se
  suma el δ(α-Fe) de la calibración activa cuando se conoce.

Solo se lee el formato de texto; no se ejecuta nada de WMOSS.
"""
from __future__ import annotations

import re

import numpy as np

from mossbauer_i18n import tr

from core.params import component_defaults

#: Modelos teóricos de WMOSS que se saben traducir.
_MODELOS = {3: "Doblete"}

_FILA = re.compile(r"^\s*(\d+)\s+'([^']*)'\s+(.*)$")
_NUM = re.compile(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[EeDd][-+]?\d+)?")


class WmossPoError(ValueError):
    """El fichero no es un ``.po`` de WMOSS que se sepa traducir."""


def es_po_de_wmoss(text: str) -> bool:
    """¿Parece un fichero de parámetros de WMOSS?"""
    alto = text.upper()
    return "LOCAL NONLINEAR PARAMETERS" in alto and (
        "FIT CONTROLS" in alto or "WMOSS" in alto[:400])


def _numeros(resto: str) -> list[float]:
    return [float(x.replace("D", "E").replace("d", "e")) for x in _NUM.findall(resto)]


def parse_po(text: str) -> dict:
    """Descompone un ``.po`` sin interpretar la física.

    Devuelve ``{"title", "chi2", "data_name", "controls", "global_int",
    "global_nonlinear", "sites"}``; cada sitio lleva ``integer``, ``linear`` y
    ``nonlinear`` como listas de ``{"num", "name", "value", "kon", "lb", "ub"}``.
    """
    if not es_po_de_wmoss(text):
        raise WmossPoError(tr("wmoss.e_not_po",
                              default="No es un fichero de parámetros de WMOSS (.po)."))
    lineas = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: dict = {"title": "", "chi2": None, "data_name": "", "controls": {},
                 "global_int": {}, "global_nonlinear": [], "sites": []}
    citas = [m.group(1).strip() for l in lineas[:8] for m in [re.match(r"^\s*'(.*)'\s*$", l)] if m]
    if len(citas) >= 2:
        out["title"] = citas[1]
    for i, l in enumerate(lineas[:12]):
        m = re.search(r"Reduced Chi squared\s*=\s*(" + _NUM.pattern + ")", l, re.I)
        if m:
            out["chi2"] = float(m.group(1))
            if i + 1 < len(lineas):
                out["data_name"] = lineas[i + 1].strip().strip("'").strip()
    seccion = None
    sitio: dict | None = None
    for l in lineas:
        alto = l.strip().upper()
        if alto.startswith("LOCAL ") and "LOCAL" in alto[6:]:
            sitio = {"integer": {}, "linear": [], "nonlinear": []}
            out["sites"].append(sitio)
            seccion = None
            continue
        if alto.startswith("FIT CONTROLS"):
            seccion = "controls"; continue
        if alto.startswith("GLOBAL INTEGER"):
            seccion = "global_int"; continue
        if alto.startswith("GLOBAL NONLINEAR"):
            seccion = "global_nonlinear"; continue
        if alto.startswith("LOCAL INTEGER"):
            seccion = "integer"; continue
        if alto.startswith("LOCAL LINEAR"):
            seccion = "linear"; continue
        if alto.startswith("LOCAL NONLINEAR"):
            seccion = "nonlinear"; continue
        if alto.startswith("PARAMETER OUTPUT") or alto.startswith("---"):
            if alto.startswith("PARAMETER OUTPUT"):
                seccion = None
            continue
        m = _FILA.match(l)
        if not m or seccion is None:
            continue
        num, nombre, resto = int(m.group(1)), m.group(2).strip(), m.group(3)
        nums = _numeros(resto)
        if not nums:
            continue
        if seccion in ("controls", "global_int"):
            out[seccion][nombre] = nums[0]
            continue
        if seccion == "integer" and sitio is not None:
            sitio["integer"][nombre] = nums[0]
            continue
        fila = {"num": num, "name": nombre, "value": nums[0],
                "kon": int(nums[1]) if len(nums) > 1 else num,
                "lb": nums[2] if len(nums) > 2 and seccion != "linear" else None,
                "ub": nums[3] if len(nums) > 3 and seccion != "linear" else None}
        if seccion == "global_nonlinear":
            out["global_nonlinear"].append(fila)
        elif sitio is not None and seccion in ("linear", "nonlinear"):
            sitio[seccion].append(fila)
    return out


def _papel(nombre: str) -> str | None:
    """Papel físico de un parámetro no lineal de WMOSS por su nombre."""
    n = re.sub(r"[^a-z]", "", nombre.lower())
    if n.startswith("shift") or n in ("is", "isomershift", "cs"):
        return "shift"
    if n.startswith("deq") or n.startswith("qs") or n.startswith("quad"):
        return "deq"
    if n in ("gammal", "gammaleft", "widthl", "gl"):
        return "gamma_l"
    if n in ("gammar", "gammaright", "widthr", "gr"):
        return "gamma_r"
    return None


def po_to_model_state(text: str, *, iso_ref: float | None = None,
                      total_area: float | None = None) -> dict:
    """Convierte un ``.po`` de WMOSS en un ``model_state`` de Fitbauer.

    ``iso_ref`` es el δ(α-Fe) respecto a la fuente de la calibración activa: se
    suma al ``Shift`` de WMOSS, que va referido al α-Fe. ``0.0`` significa que
    el eje del espectro cargado ya está referido al α-Fe (un procesado de WMOSS). ``total_area`` (mm/s)
    es el área de absorción del espectro cargado, para pasar las áreas
    relativas a profundidades; sin ella se reparten 0.1 mm/s.

    Devuelve ``{"model_state", "chi2", "data_name", "warnings"}``.
    """
    po = parse_po(text)
    avisos: list[str] = []
    modelo = int(po["controls"].get("Theor.Modl", 3))
    tipo = _MODELOS.get(modelo)
    if tipo is None:
        raise WmossPoError(tr(
            "wmoss.e_model", model=modelo,
            default=("Modelo teórico {model} de WMOSS: solo se sabe traducir el 3 "
                     "(dobletes cuadrupolares de Lorentzianas).")))
    sitios = po["sites"]
    if not sitios:
        raise WmossPoError(tr("wmoss.e_no_sites", default="El .po no tiene sitios."))
    if po["global_nonlinear"]:
        avisos.append(tr(
            "wmoss.w_global", names=", ".join(f["name"] for f in po["global_nonlinear"]),
            default="Parámetros globales de WMOSS no trasladados: {names}."))

    variables: dict[str, float] = {"baseline": 1.0, "slope": 0.0}
    fijos: dict[str, bool] = {"baseline": False, "slope": True}
    cotas: dict[str, list] = {}
    tipos: dict[int, str] = {}
    ligaduras: list[dict] = []
    desplaza = float(iso_ref) if iso_ref is not None else 0.0
    if iso_ref is None:
        avisos.append(tr(
            "wmoss.w_no_iso_ref",
            default=("Sin calibración con δ(α-Fe): el desplazamiento de WMOSS (respecto "
                     "al α-Fe) se pone tal cual como δ respecto a la fuente.")))
    elif desplaza == 0.0:
        avisos.append(tr(
            "wmoss.w_axis_alpha",
            default=("El eje del espectro ya está referido al α-Fe: el Shift de WMOSS "
                     "se usa tal cual como δ.")))
    else:
        avisos.append(tr(
            "wmoss.w_iso_ref", iso=f"{desplaza:+.4f}",
            default=("δ: al Shift de WMOSS (respecto al α-Fe) se le suma el δ(α-Fe) "
                     "de la calibración activa, {iso} mm/s.")))

    # Número de parámetro de WMOSS → (clave de Fitbauer, escala), para las
    # ligaduras entre sitios. Lineales y no lineales numeran por separado.
    claves_nl: dict[int, str] = {}
    claves_lin: dict[int, str] = {}
    areas: list[float] = []
    for i, s in enumerate(sitios, start=1):
        tipos[i] = tipo
        pref = f"s{i}_"
        for nombre, valor in component_defaults(i).items():
            variables[pref + nombre] = valor
        por_papel = {}
        for f in s["nonlinear"]:
            papel = _papel(f["name"])
            if papel is None:
                avisos.append(tr("wmoss.w_param", i=i, name=f["name"],
                                 default="Sitio {i}: parámetro «{name}» no trasladado."))
                continue
            por_papel[papel] = f
        faltan = {"shift", "deq", "gamma_l"} - set(por_papel)
        if faltan:
            raise WmossPoError(tr("wmoss.e_missing", i=i, names=", ".join(sorted(faltan)),
                                  default="Sitio {i}: faltan {names}."))
        gl = float(por_papel["gamma_l"]["value"])
        gr_f = por_papel.get("gamma_r")
        gr = float(gr_f["value"]) if gr_f else gl
        variables[pref + "delta"] = float(por_papel["shift"]["value"]) + desplaza
        variables[pref + "quad"] = float(por_papel["deq"]["value"])
        variables[pref + "gamma1"] = gl
        variables[pref + "gamma2"] = gr / gl if gl > 0 else 1.0
        variables[pref + "int1"] = 1.0
        variables[pref + "int2"] = 1.0       # áreas iguales (convenio por área)
        for nombre in component_defaults(i):
            fijos[pref + nombre] = True
        claves = {"shift": pref + "delta", "deq": pref + "quad", "gamma_l": pref + "gamma1"}
        for papel, clave in claves.items():
            f = por_papel[papel]
            claves_nl[f["num"]] = clave
            fijos[clave] = f["kon"] != f["num"]
            if f["lb"] is not None and f["ub"] is not None and f["lb"] < f["ub"]:
                extra = desplaza if papel == "shift" else 0.0
                cotas[clave] = [f["lb"] + extra, f["ub"] + extra]
        if gr_f:
            if gr_f["kon"] == gr_f["num"]:
                fijos[pref + "gamma2"] = False          # anchura derecha libre
            elif gr_f["kon"] == por_papel["gamma_l"]["num"]:
                variables[pref + "gamma2"] = 1.0        # Γ derecha = Γ izquierda
            elif gr_f["kon"] != 0:
                avisos.append(tr("wmoss.w_link", i=i, name=gr_f["name"], kon=gr_f["kon"],
                                 default="Sitio {i}: «{name}» ligado a {kon} no se traslada; queda fija."))
        lin = s["linear"][0] if s["linear"] else None
        rel = float(lin["value"]) if lin else 1.0 / len(sitios)
        areas.append(rel)
        if lin:
            claves_lin[lin["num"]] = pref + "depth"
            fijos[pref + "depth"] = lin["kon"] == 0
        else:
            fijos[pref + "depth"] = False

    # Ligaduras entre parámetros (kon = número de otro): misma magnitud.
    for i, s in enumerate(sitios, start=1):
        for grupo, claves in (("nonlinear", claves_nl), ("linear", claves_lin)):
            for f in s[grupo]:
                destino = claves.get(f["num"])
                if destino is None or f["kon"] in (0, f["num"]):
                    continue
                fuente = claves.get(f["kon"])
                if fuente is None:
                    avisos.append(tr("wmoss.w_link", i=i, name=f["name"], kon=f["kon"],
                                     default="Sitio {i}: «{name}» ligado a {kon} no se traslada; queda fija."))
                    continue
                ligaduras.append({"target": destino, "source": fuente,
                                  "factor": 1.0, "offset": 0.0})
                fijos[destino] = True

    # Profundidades: con áreas por línea iguales, el área del doblete es
    # (π/2)·Γ1·depth·(1 + 1) en el convenio por área (como en los .JOB).
    escala = float(total_area) if total_area and total_area > 0 else 0.1
    if not (total_area and total_area > 0):
        avisos.append(tr("wmoss.w_no_area",
                         default="Sin espectro cargado: las áreas relativas se reparten "
                                 "sobre 0.1 mm/s; ajusta las profundidades."))
    suma_rel = sum(areas) or 1.0
    for i, rel in enumerate(areas, start=1):
        area = escala * rel / suma_rel
        denom = (np.pi / 2.0) * variables[f"s{i}_gamma1"] * 2.0
        variables[f"s{i}_depth"] = float(area / denom) if denom > 0 else 0.02

    estado = {
        "vars": variables, "fixed": fijos,
        "sextet_enabled": {str(k): True for k in tipos},
        "component_kind": {str(k): v for k, v in tipos.items()},
        "intensity_mode": {str(k): "free" for k in tipos},
        "quad_treatment": {str(k): "1st_order" for k in tipos},
        "constraints": ligaduras,
        "n_components": len(tipos),
        "absorber_model": "thin",
        # WMOSS da a las dos líneas del doblete la misma ÁREA aunque sus
        # anchuras difieran: es el convenio de intensidades por área.
        "intensity_convention": "area",
        "sextet_pattern": "normos",
        "relax_convention": "blume",
        "bounds_user": cotas,
    }
    avisos.append(tr(
        "wmoss.w_conventions",
        default=("Intensidades por área (WMOSS da la misma área a las dos líneas de "
                 "cada doblete). Al cargar otro espectro se vuelve a los convenios "
                 "de Fitbauer.")))
    return {"model_state": estado, "chi2": po["chi2"],
            "data_name": po["data_name"], "warnings": avisos}
