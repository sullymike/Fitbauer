"""Modo servidor del CLI (``mossbauer_fit_cli.py --serve``, core.fit_service)."""
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data_sample"
TEMPLATE = DATA / "template_alphaFe.json"
SPECTRUM = DATA / "hierro_metalico_alphaFe.adt"


def _counts():
    from core.spectrum_import import read_spectrum_file
    return read_spectrum_file(SPECTRUM).y.tolist()


def _req(**kw):
    base = {"id": "a", "template": json.loads(TEMPLATE.read_text(encoding="utf-8")),
            "counts": _counts(), "strategy": "local"}
    return {**base, **kw}


def _serve(lines):
    """Ejecuta serve() en el proceso con entrada y salida en memoria."""
    from mossbauer_fit_cli import serve
    out = io.StringIO()
    rc = serve(io.StringIO("".join(json.dumps(x) + "\n" if not isinstance(x, str) else x + "\n"
                                   for x in lines)), out)
    return rc, [json.loads(s) for s in out.getvalue().splitlines()]


def test_mismo_resultado_que_el_modo_por_fichero():
    from core.fit_service import fit_request
    from mossbauer_fit_cli import fit_spectrum
    ref = fit_spectrum(TEMPLATE, SPECTRUM, model_overrides={"fit_strategy": "local"})
    r = fit_request(_req())
    assert r["ok"], r
    b, rb = r["batch_fit_result"], ref["batch_fit_result"]
    for k in ("values", "errors", "stats", "free_keys", "verdict", "bound_releases",
              "best_start"):
        assert b[k] == rb[k], k
    # Devuelve las cuentas tal como las leyó, para comprobarlas.
    assert r["counts"] == [float(c) for c in _counts()] == ref["counts"]
    assert r["timing"]["fit_s"] <= r["timing"]["total_s"]


def test_un_ajuste_no_deja_rastro_en_el_siguiente():
    """El mismo espectro ajustado solo y después de 50 ajustes con otras
    opciones (patrón, convenio, plegado, estrategia) da lo mismo bit a bit."""
    from core.fit_service import fit_request
    solo = fit_request(_req())
    variantes = [dict(sextet_pattern="legacy"), dict(intensity_convention="area"),
                 dict(fold="two_branches"), dict(soft_bounds=False),
                 dict(relax_convention="normos"), dict(vmax=11.5)]
    for i in range(50):
        r = fit_request(_req(id=f"x{i}", **variantes[i % len(variantes)]))
        assert r["ok"], r
    otra = fit_request(_req(id="a"))
    assert json.dumps(otra["batch_fit_result"]) == json.dumps(solo["batch_fit_result"])


def test_protocolo_errores_y_fin():
    rc, resp = _serve([{"op": "hello", "id": 0}, "{roto", _req(id="c", counts=[1, 2]),
                       _req(id="d", stratgy="local"), _req(id="e", fold="plegado"),
                       {"op": "nada"}, _req(id="f"), {"op": "exit"}, _req(id="g")])
    assert rc == 0
    assert [r["id"] for r in resp] == [0, None, "c", "d", "e", None, "f"]
    assert resp[0]["ok"] and resp[0]["program"] == "Fitbauer"
    assert [r["ok"] for r in resp[1:]] == [False] * 5 + [True]
    assert "stratgy" in resp[3]["error"] and "plegado" in resp[4]["error"]
    # Tras {"op": "exit"} no se atiende nada más ("g").


def test_termina_con_eof_y_json_estricto():
    rc, resp = _serve([_req()])
    assert rc == 0 and len(resp) == 1 and resp[0]["ok"]
    from core.fit_service import json_safe
    assert json_safe({"a": float("nan"), "b": [float("inf"), 1.0]}) == {"a": None, "b": [None, 1.0]}


def test_opciones_como_las_banderas():
    from core.fit_service import fit_request
    r = fit_request(_req(soft_bounds=False, include_session=True, geometry_diagnostics=True))
    ms = r["session"]["model_state"]
    assert ms["soft_bounds"] is False and ms["fit_strategy"] == "local"
    assert "relative" in r["geometry_effect"]
    with pytest.raises(ValueError):
        from core.fit_service import overrides_from_request
        overrides_from_request({"soft_bounds": "no"})


def test_salida_estandar_solo_para_el_protocolo():
    """Proceso real: lo que no es respuesta (el aviso de arranque y cualquier
    print) va a stderr; cada línea de stdout es una respuesta JSON."""
    p = subprocess.run([sys.executable, str(ROOT / "mossbauer_fit_cli.py"), "--serve"],
                       input=json.dumps({"op": "hello"}) + "\n" + json.dumps(_req()) + "\n",
                       capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert p.returncode == 0, p.stderr
    lines = p.stdout.splitlines()
    assert len(lines) == 2 and all(json.loads(s)["ok"] for s in lines)
    assert "--serve" in p.stderr


def test_load_counts_igual_que_load_ws5():
    import numpy as np
    from core.session import HeadlessSession
    a, b = HeadlessSession(), HeadlessSession()
    a.load_ws5(SPECTRUM)
    b.load_counts(_counts())
    for k in ("counts", "folded", "y_data", "sigma"):
        assert np.array_equal(getattr(a.spectrum, k), getattr(b.spectrum, k)), k
    assert a.spectrum.center == b.spectrum.center
    assert a.geometry_effect == b.geometry_effect


def test_isotopo_en_la_peticion_y_por_fichero(tmp_path):
    """Un sextete de ¹¹⁹Sn con su eje de velocidad: ``isotope`` en la petición
    y ``--isotope`` en el CLI dan el mismo campo, y la sesión lo guarda."""
    import numpy as np
    from core.constants import active_isotope_name, isotope
    from core.fit_engine import Component, model_from_values
    from mossbauer_fit_cli import main
    v = np.linspace(-9, 9, 300)
    vals = {"baseline": 1.0, "slope": 0.0, "s1_delta": 1.5, "s1_quad": 0.0, "s1_bhf": 8.0,
            "s1_gamma1": 0.8, "s1_gamma2": 1.0, "s1_gamma3": 1.0, "s1_depth": 0.04,
            "s1_int1": 3.0, "s1_int2": 2.0, "s1_int3": 1.0}
    with isotope("Sn119"):
        y = model_from_values(v, vals, [Component(idx=1, enabled=True, kind="Sextete")], [])
    cuentas = np.round(1e6 * y + np.random.default_rng(5).normal(0, 1e3, v.size))
    tpl = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    estado = tpl.get("model_state", tpl)
    estado["vars"].update(vals, s1_bhf=7.6, s1_delta=1.4)
    estado["fixed"].update({k: False for k in ("s1_bhf", "s1_delta", "s1_gamma1", "s1_depth")})
    _rc, (r, fe) = _serve([
        {"id": "sn", "template": tpl, "velocity": v.tolist(), "counts": cuentas.tolist(),
         "strategy": "local", "isotope": "Sn119", "include_session": True},
        {"id": "fe", "template": tpl, "velocity": v.tolist(), "counts": cuentas.tolist(),
         "strategy": "local"}])
    assert r["ok"], r
    assert r["batch_fit_result"]["values"]["s1_bhf"] == pytest.approx(8.0, abs=0.05)
    assert r["batch_fit_result"]["stats"]["red_chi2"] < 1.5
    # La siguiente petición, sin isótopo, es de ⁵⁷Fe: no queda rastro.
    assert fe["batch_fit_result"]["stats"]["red_chi2"] > 5
    assert active_isotope_name() == "Fe57"

    (tmp_path / "t.json").write_text(json.dumps(tpl), encoding="utf-8")
    (tmp_path / "sn.txt").write_text(
        "\n".join(f"{a:.5f} {b:.0f}" for a, b in zip(v, cuentas)), encoding="utf-8")
    out = tmp_path / "o.json"
    assert main(["--template", str(tmp_path / "t.json"), "--spectrum", str(tmp_path / "sn.txt"),
                 "--out", str(out), "--isotope", "Sn119", "--strategy", "local", "--quiet"]) == 0
    ses = json.loads(out.read_text(encoding="utf-8"))
    assert ses["model_state"]["isotope"] == "Sn119"
    assert ses["batch_fit_result"]["values"]["s1_bhf"] == pytest.approx(8.0, abs=0.05)
