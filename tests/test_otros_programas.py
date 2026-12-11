"""Importación de modelos de otros programas: WMOSS (.po) y WinNormos (.pxp).

Los ficheros de prueba son sintéticos (los reales del grupo no van al
repositorio): un ``.po`` con la estructura de WMOSS y un ``.pxp`` mínimo que
el propio test escribe con el formato de Igor.
"""
from __future__ import annotations

import glob
import json
import struct

import numpy as np
import pytest

from core.constants import SEXTET_PARAM_NAMES
from core.physics import component_absorption, intensity_convention
from core.winnormos_pxp import (WinNormosError, list_datasets, pxp_to_model_state,
                                read_pxp_waves)
from core.wmoss_po import WmossPoError, parse_po, po_to_model_state

PO = """ WMOSS Program            For contact: www.wmoss.org
 'prueba.po                               '
 'Dos dobletes de prueba                                   '
 '--------Comment Line 2--------                           '
 'Reduced Chi squared =    1.234 for fit to data:          '
 ' espectro01                                              '
 ------------------------------------------------------------
 Fit Controls
   #   name             value
    1 'Nfipar    '        12
   11 'Theor.Modl'         3
 ------------------------------------------------------------
 Global Integer Parameters
   #   name             value
  103 'N Sites   '         2
 ------------------------------------------------------------
 Global Nonlinear Parameters
   #   name          value          kon        lb           ub
Local  1  Local  1  Local  1  Local  1  Local  1  Local  1
 Local Integer Parameters
   #   name             value
  101 'NLIPAR    '         3
 ------------------------------------------------------------
 Local Linear Parameters
   #   name          value          kon        wt
  101 'Rel. Area ' 0.7500000        101  1.000000
 ------------------------------------------------------------
 Local Nonlinear Parameters
   #   name          value          kon        lb           ub
  101 'Shift     ' 0.4000000        101 -.5000000      2.000000
  102 'dEq       '  1.200000        102  0.000000      4.000000
  103 'Gamma L   ' 0.3000000        103 0.2000000     0.5000000
  104 'Gamma R   ' 0.3000000        103 0.2000000     0.5000000
Local  2  Local  2  Local  2  Local  2  Local  2  Local  2
 Local Integer Parameters
   #   name             value
  201 'NLIPAR    '         3
 ------------------------------------------------------------
 Local Linear Parameters
   #   name          value          kon        wt
  201 'Rel Area 2' 0.2500000        201  1.000000
 ------------------------------------------------------------
 Local Nonlinear Parameters
   #   name          value          kon        lb           ub
  201 'Shift     '  1.100000        201 -.5000000      2.000000
  202 'dEq       '  2.600000          0  0.000000      4.000000
  203 'Gamma L   ' 0.4000000        203 0.2000000     0.8000000
  204 'Gamma R   ' 0.2500000        204 0.2000000     0.8000000
"""


def _absorcion(st: dict, i: int, v: np.ndarray) -> np.ndarray:
    p = np.array([st["vars"][f"s{i}_{n}"] for n in SEXTET_PARAM_NAMES], dtype=float)
    with intensity_convention(st["intensity_convention"]):
        return component_absorption(v, st["component_kind"][str(i)], p)


# ── WMOSS ────────────────────────────────────────────────────────────────────

def test_parse_po_lee_sitios_kon_y_chi2():
    po = parse_po(PO)
    assert po["chi2"] == pytest.approx(1.234)
    assert po["data_name"] == "espectro01"
    assert po["controls"]["Theor.Modl"] == 3
    assert len(po["sites"]) == 2
    s1 = po["sites"][0]
    assert s1["linear"][0]["value"] == pytest.approx(0.75)
    gr = s1["nonlinear"][3]
    assert (gr["num"], gr["kon"], gr["lb"], gr["ub"]) == (104, 103, 0.2, 0.5)


def test_po_valores_libres_y_ligaduras():
    st = po_to_model_state(PO, iso_ref=-0.11, total_area=0.2)["model_state"]
    v, f = st["vars"], st["fixed"]
    # Shift de WMOSS va referido al α-Fe: δ(fuente) = Shift + δ(α-Fe).
    assert v["s1_delta"] == pytest.approx(0.4 - 0.11)
    assert v["s1_quad"] == pytest.approx(1.2)
    assert v["s1_gamma1"] == pytest.approx(0.3)
    # Γ R ligada a Γ L → razón 1 y fija; en el sitio 2, libre con su valor.
    assert v["s1_gamma2"] == pytest.approx(1.0) and f["s1_gamma2"]
    assert v["s2_gamma2"] == pytest.approx(0.25 / 0.4) and not f["s2_gamma2"]
    # kon = 0 → fijo.
    assert f["s2_quad"] and not f["s2_delta"] and not f["s1_depth"]
    # Cotas: las de δ se desplazan con la referencia.
    assert st["bounds_user"]["s1_delta"] == pytest.approx([-0.61, 1.89])
    assert st["bounds_user"]["s2_gamma1"] == pytest.approx([0.2, 0.8])
    assert st["intensity_convention"] == "area"


def test_po_conserva_las_areas_y_las_iguala_entre_lineas():
    """Área total = la del espectro; cada doblete, su fracción; las dos líneas
    de un doblete con anchuras distintas tienen la misma área (WMOSS)."""
    st = po_to_model_state(PO, iso_ref=None, total_area=0.2)["model_state"]
    v = np.linspace(-60.0, 60.0, 120001)
    a1 = np.trapezoid(_absorcion(st, 1, v), v)
    a2 = np.trapezoid(_absorcion(st, 2, v), v)
    assert a1 + a2 == pytest.approx(0.2, rel=0.01)
    assert a1 / (a1 + a2) == pytest.approx(0.75, rel=0.01)
    centro = st["vars"]["s2_delta"]
    izq = np.trapezoid(np.where(v < centro, _absorcion(st, 2, v), 0.0), v)
    assert izq / a2 == pytest.approx(0.5, abs=0.01)


def test_po_avisa_sin_referencia_ni_espectro():
    r = po_to_model_state(PO)
    texto = " ".join(r["warnings"])
    assert "α-Fe" in texto and "0.1 mm/s" in texto


def test_po_modelo_no_admitido_y_fichero_ajeno():
    with pytest.raises(WmossPoError):
        po_to_model_state(PO.replace("'Theor.Modl'         3", "'Theor.Modl'         7"))
    with pytest.raises(WmossPoError):
        parse_po("esto no es un fichero de WMOSS\n")


# ── WinNormos (.pxp) ─────────────────────────────────────────────────────────

def _registro(tipo: int, cuerpo: bytes) -> bytes:
    return struct.pack("<hhi", tipo, 0, len(cuerpo)) + cuerpo


def _carpeta(nombre: str) -> bytes:
    return _registro(9, nombre.encode().ljust(32, b"\0"))


def _onda(nombre: str, arr: np.ndarray) -> bytes:
    arr = np.asarray(arr)
    tipo = {np.dtype("<f8"): 4, np.dtype("<i4"): 0x20}[arr.dtype.newbyteorder("<")]
    datos = np.asfortranarray(arr).tobytes(order="F")
    bin5 = struct.pack("<hhi", 5, 0, 320 + len(datos)) + b"\0" * 56
    wh = bytearray(320)
    struct.pack_into("<i", wh, 12, arr.size)
    struct.pack_into("<h", wh, 16, tipo)
    wh[28:60] = nombre.encode().ljust(32, b"\0")
    dims = list(arr.shape) + [0] * (4 - arr.ndim)
    struct.pack_into("<4i", wh, 68, *dims)
    return _registro(3, bin5 + bytes(wh) + datos)


_FILAS = ("ARE", "WID", "ISO", "QUA", "BHF", "W21", "A21",
          "A13", "A23", "A73", "W13", "W23", "W73")


def _conjunto(nombre: str, sitios: list[tuple[int, dict, set]]) -> bytes:
    nsub = len(sitios)
    sl = np.zeros((20, nsub + 1), dtype="<i4")
    sl[14, 0] = nsub
    sv = np.zeros((20, nsub + 1, 5), dtype="<f8")
    si = np.zeros((20, nsub + 1, 2), dtype="<i4")
    sv[0, 0, :2] = 1.0e6
    sv[7, 0, :2] = -0.56978
    for i, (nline, valores, libres) in enumerate(sitios, start=1):
        sl[0, i], sl[1, i], sl[2, i] = 1, 1, nline
        for clave, valor in valores.items():
            sv[_FILAS.index(clave), i, 1] = valor
        for clave in libres:
            si[_FILAS.index(clave), i, 0] = 1
    datos = np.array([-6.1, 1023.0, 0.0, 80.0], dtype="<f8")
    return (_carpeta(nombre) + _carpeta("Data") + _onda("SpecDPara", datos)
            + _registro(10, b"") + _carpeta("Site") + _onda("SiteL", sl)
            + _onda("SiteValues", sv) + _onda("SiteIndex", si)
            + _registro(10, b"") + _registro(10, b""))


def _pxp() -> bytes:
    doblete = {"ARE": 0.29, "WID": 0.336, "ISO": 1.21, "QUA": 1.05, "W21": 1.0, "A21": 1.0}
    sexteto = {"ARE": 0.24, "WID": 0.29, "ISO": -0.117, "BHF": 33.1, "A13": 2.56,
               "A23": 2.26, "W13": 0.99, "W23": 0.96, "W73": 1.0}
    return (_carpeta("Packages") + _carpeta("Normos")
            + _conjunto("Cal08090", [(8, sexteto, {"ISO", "BHF"})])
            + _conjunto("FeCl2_test", [(2, doblete, {"ARE", "WID", "ISO", "QUA"}),
                                       (1, {"ARE": 0.05, "WID": 0.4, "ISO": 0.3}, {"ISO"})])
            + _conjunto("Calib_x", [(8, sexteto, {"ISO", "BHF", "A13", "W13"})])
            + _registro(10, b"") + _registro(10, b""))


def test_pxp_lista_los_espectros_y_marca_los_ejemplos():
    conjuntos = list_datasets(read_pxp_waves(_pxp()))
    nombres = {c["name"]: c for c in conjuntos}
    assert set(nombres) == {"Cal08090", "FeCl2_test", "Calib_x"}
    assert nombres["Cal08090"]["example"]
    assert nombres["FeCl2_test"]["nlines"] == [2, 1]


def test_pxp_importa_el_primero_propio_con_sus_banderas():
    r = pxp_to_model_state(_pxp())
    assert r["dataset"] == "FeCl2_test"
    st = r["model_state"]
    v, f = st["vars"], st["fixed"]
    assert st["component_kind"] == {"1": "Doblete", "2": "Singlete"}
    assert v["s1_delta"] == pytest.approx(1.21) and v["s1_quad"] == pytest.approx(1.05)
    assert v["s1_gamma1"] == pytest.approx(0.336)
    assert not f["s1_delta"] and not f["s1_depth"] and f["s1_gamma2"]
    assert not f["s2_delta"] and f["s2_gamma1"]
    # Área del subespectro (ARE, mm/s) conservada, como en los .JOB.
    x = np.linspace(-60.0, 60.0, 120001)
    assert np.trapezoid(_absorcion(st, 1, x), x) == pytest.approx(0.29, rel=0.02)
    # La Vmax de WinNormos no se aplica.
    assert r["vmax"] is None and "vmax" not in st["vars"]


def test_pxp_sexteto_octete_sin_a73_es_sexteto_y_avisa_de_constantes():
    r = pxp_to_model_state(_pxp(), "Calib_x")
    st = r["model_state"]
    assert st["component_kind"]["1"] == "Sextete"
    assert st["vars"]["s1_bhf"] == pytest.approx(33.1)
    assert st["vars"]["s1_int1"] == pytest.approx(2.56)
    assert any("0.25" in a for a in r["warnings"])


def test_pxp_errores_claros():
    with pytest.raises(WinNormosError):
        read_pxp_waves(b"\x00\x01basura" * 10)
    with pytest.raises(WinNormosError):
        pxp_to_model_state(_pxp(), "NoExiste")


# ── GUI e idiomas ────────────────────────────────────────────────────────────

def test_claves_en_los_ocho_idiomas():
    claves = {"file.other_programs", "file.import_wmoss_po", "file.import_winnormos_pxp",
              "file.wmoss_imported", "file.winnormos_imported", "file.foreign_no_data",
              "winnormos.choose_dataset", "winnormos.w_constants", "wmoss.w_iso_ref",
              "wmoss.w_conventions"}
    catalogos = glob.glob("locales/*/strings.json")
    assert len(catalogos) >= 8
    for ruta in catalogos:
        with open(ruta, encoding="utf-8") as fh:
            d = json.load(fh)
        assert not claves - set(d), ruta


def test_la_gui_importa_un_po_y_un_pxp(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6 import QtWidgets

    import mossbauer_qt

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win = mossbauer_qt.MossbauerQtWindow()
    try:
        assert "file.import_wmoss_po" in win._action_registry
        assert "file.import_winnormos_pxp" in win._action_registry
        monkeypatch.setattr(QtWidgets.QMessageBox, "information",
                            staticmethod(lambda *a, **k: None))
        po = tmp_path / "prueba.po"
        po.write_text(PO, encoding="latin-1")
        win.import_wmoss_po_file(po)
        estado = win._session_payload()["model_state"]
        assert estado["vars"]["s2_quad"] == pytest.approx(2.6)
        assert win.intensity_convention == "area"

        pxp = tmp_path / "fits.pxp"
        pxp.write_bytes(_pxp())
        monkeypatch.setattr(QtWidgets.QInputDialog, "getItem",
                            staticmethod(lambda _p, _t, _l, items, *a, **k: (items[0], True)))
        win.import_winnormos_pxp_file(pxp)
        estado = win._session_payload()["model_state"]
        assert estado["vars"]["s1_quad"] == pytest.approx(1.05)
        assert win._conventions_from_job
    finally:
        win.close()
        win.deleteLater()
        app.processEvents()


def test_po_con_eje_ya_referido_al_alfa_fe():
    r = po_to_model_state(PO, iso_ref=0.0, total_area=0.2)
    assert r["model_state"]["vars"]["s1_delta"] == pytest.approx(0.4)
    assert any("α-Fe" in a for a in r["warnings"])


def test_modelo_importado_antes_del_espectro_se_repite_al_abrirlo(tmp_path, monkeypatch):
    """Importar un .po sin espectro y abrir después el espectro daba otro
    modelo que en el orden contrario: los convenios de WMOSS se perdían al
    abrir el espectro y las áreas se repartían sin conocerlo. Ahora la
    importación se repite al abrir el espectro: los dos órdenes coinciden."""
    pytest.importorskip("PySide6")
    from pathlib import Path
    from PySide6 import QtWidgets

    import mossbauer_qt

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setattr(QtWidgets.QMessageBox, "information",
                        staticmethod(lambda *a, **k: None))
    po = tmp_path / "prueba.po"
    po.write_text(PO, encoding="latin-1")
    espectro = Path("data_sample/sintetico_doblete.adt")
    if not espectro.exists():
        espectro = Path("data_sample/sintetico_dos_sextetes.adt")
    estados = []
    for primero_el_espectro in (True, False):
        win = mossbauer_qt.MossbauerQtWindow()
        try:
            if primero_el_espectro:
                win._open_spectrum(espectro)
                win.import_wmoss_po_file(po)
            else:
                win.import_wmoss_po_file(po)
                win._restore_conventions_after_job()      # lo que hace Cargar…
                win._open_spectrum(espectro)
            assert win.intensity_convention == "area"
            estados.append(win._session_payload()["model_state"]["vars"])
        finally:
            win.mark_saved()
            win.close()
            win.deleteLater()
            app.processEvents()
    assert estados[0] == pytest.approx(estados[1])
