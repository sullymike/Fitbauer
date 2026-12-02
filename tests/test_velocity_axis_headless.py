"""Espectros con eje de velocidad propio sin ventana (HeadlessSession, CLI, --serve).

Ficheros de dos columnas velocidad–cuentas, como los .fld de Moessfit: eje
sinusoidal ya doblado (no uniforme). Antes el CLI los rechazaba («no contiene
cuentas por canal»); la GUI sí los abría.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
B_TRUE = 26.4


def _model_state():
    v = {"vmax": 10.0, "baseline": 1.0, "slope": 0.0,
         "s1_delta": -0.12, "s1_quad": 0.0, "s1_bhf": 26.0, "s1_gamma1": 0.28,
         "s1_gamma2": 1.0, "s1_gamma3": 1.0, "s1_depth": 0.05,
         "s1_int1": 3.0, "s1_int2": 3.5, "s1_int3": 1.0}
    fixed = {k: True for k in ("s1_gamma2", "s1_gamma3", "s1_int1", "s1_int3")}
    fixed.update(baseline=False, slope=True)
    return {"vars": v, "fixed": fixed, "sextet_enabled": {"1": True},
            "component_kind": {"1": "Sextete"}, "intensity_mode": {"1": "free"},
            "quad_treatment": {"1": "1st_order"}, "likelihood": "gauss",
            "sextet_pattern": "normos", "intensity_convention": "area",
            "fit_strategy": "local", "fit_velocity": True, "fit_center": True}


def _spectrum():
    """Sextete en un eje sinusoidal ordenado (paso de ~10⁻⁴ a ~0,06 mm/s)."""
    from core.physics import total_model
    n = 512
    # Seis decimales, como se escribe el fichero.
    v = np.round(np.sort(9.3 * np.sin(np.pi * (np.arange(n) + 0.5) / n - np.pi / 2)), 6)
    p = np.array([-0.12, 0.0, B_TRUE, 0.26, 1.0, 1.0, 0.045, 3.0, 3.6, 1.0])
    y = 7e5 * total_model(v, 1.0, 0.0, [("Sextete", p)])
    return v, np.random.default_rng(7).poisson(y).astype(float)


@pytest.fixture()
def fld(tmp_path):
    v, y = _spectrum()
    path = tmp_path / "lamina.fld"
    path.write_text(" 512 \n" + "".join(f"{a:.6f}\t{b:.6f}\n" for a, b in zip(v, y)))
    tpl = tmp_path / "plantilla.json"
    tpl.write_text(json.dumps({"model_state": _model_state()}))
    return path, tpl


def test_sesion_carga_y_ajusta_en_el_eje_del_fichero(fld):
    from core.session import HeadlessSession
    path, _ = fld
    s = HeadlessSession()
    s.apply_template_model_state(_model_state())
    s.load_ws5(path)
    v, y = _spectrum()
    assert np.array_equal(s.spectrum.velocity, v)
    assert np.array_equal(s.spectrum.counts, y)
    assert s.calibration_info["source"] == "embedded"
    state = s.build_fit_state()
    # Sin Vmax ni centro de doblado que ajustar, aunque la plantilla lo pida.
    assert not state.fit_velocity and not state.fit_center
    assert state.velocity is s.spectrum.velocity
    r = s.run_fit()
    assert abs(r["values"]["s1_bhf"] - B_TRUE) < 0.05
    assert "vmax" not in r["values"] and "center" not in r["values"]
    assert 0.8 < r["stats"]["red_chi2"] < 1.2


def test_eje_desordenado_se_ordena():
    from core.session import HeadlessSession
    v, y = _spectrum()
    o = np.random.default_rng(1).permutation(v.size)
    s = HeadlessSession()
    s.load_velocity_data(v[o], y[o])
    assert np.array_equal(s.spectrum.velocity, v)
    assert np.array_equal(s.spectrum.counts, y)
    np.testing.assert_allclose(s.spectrum.sigma, np.sqrt(y) / s.spectrum.norm_factor)
    with pytest.raises(ValueError):
        s.load_velocity_data(v[:-1], y)
    with pytest.raises(ValueError):
        s.load_velocity_data(v, y / y.max(), is_counts=False)   # transmisión sin σ


def test_cli_por_fichero_y_servidor_dan_lo_mismo(fld, tmp_path):
    from core.fit_service import fit_request
    path, tpl = fld
    out = tmp_path / "fit.json"
    p = subprocess.run([sys.executable, str(ROOT / "mossbauer_fit_cli.py"), "--template", str(tpl),
                        "--spectrum", str(path), "--out", str(out), "--quiet"],
                       capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert p.returncode == 0, p.stderr
    ref = json.loads(out.read_text())
    v, y = _spectrum()
    assert ref["velocity"] == v.tolist() and ref["counts"] == y.tolist()
    r = fit_request({"id": 1, "template": json.loads(tpl.read_text()),
                     "velocity": v.tolist(), "counts": y.tolist()})
    assert r["ok"], r
    assert r["velocity"] == v.tolist()
    for k in ("values", "errors", "stats", "free_keys"):
        assert r["batch_fit_result"][k] == ref["batch_fit_result"][k], k


def test_servidor_rechaza_combinaciones_sin_sentido():
    from core.fit_service import fit_request
    v, y = _spectrum()
    base = {"template": {"model_state": _model_state()}, "counts": y.tolist()}
    r = fit_request({**base, "velocity": v.tolist(), "vmax": 9.0})
    assert not r["ok"] and "vmax" in r["error"]
    r = fit_request({**base, "sigma": np.sqrt(y).tolist()})
    assert not r["ok"] and "sigma" in r["error"]
