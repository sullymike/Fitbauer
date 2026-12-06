"""Tests del CLI de ajuste por fichero (mossbauer_fit_cli.py).

El CLI es completamente headless (core.session.HeadlessSession); no requiere Tk.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mossbauer_fit_cli import fit_spectrum, main  # noqa: E402

DATA = ROOT / "data_sample"


def _make_alpha_fe_template(tmp_path: Path) -> Path:
    """Escribe una plantilla .json con parámetros iniciales razonables para α-Fe."""
    template = {
        "model_state": {
            "vars": {
                "vmax": 12.007, "voigt_sigma": 0.05,
                "baseline": 1.0, "slope": 0.0,
                "s1_delta": -0.1, "s1_quad": 0.0, "s1_bhf": 33.0,
                "s1_gamma1": 0.28, "s1_gamma2": 1.0, "s1_gamma3": 1.0,
                "s1_depth": 0.013, "s1_int1": 3.0, "s1_int2": 2.0, "s1_int3": 1.0,
            },
            "fixed": {
                "s1_int1": True, "s1_int2": True, "s1_int3": True,
                "s1_gamma2": True, "s1_gamma3": True, "s1_quad": True,
            },
            "sextet_enabled": {"1": True, "2": False, "3": False},
            "component_kind": {"1": "Sextete", "2": "Sextete", "3": "Sextete"},
            "intensity_mode": {"1": "free"},
            "quad_treatment": {"1": "1st_order"},
            "fit_velocity": False, "fit_center": False,
            "line_profile": "Lorentziana", "likelihood": "gauss",
            "robust_loss": "linear", "constraints": [],
        }
    }
    path = tmp_path / "alpha_fe_template.json"
    with path.open("w", encoding="utf-8") as fh:
        json.dump(template, fh, ensure_ascii=False)
    return path


def test_fit_spectrum_recovers_alpha_fe(tmp_path):
    template = _make_alpha_fe_template(tmp_path)
    out = tmp_path / "result.json"
    session = fit_spectrum(template, DATA / "hierro_metalico_alphaFe.adt", out)
    assert out.exists()
    r = session["batch_fit_result"]
    assert abs(r["values"]["s1_bhf"] - 33.0) < 1.0
    assert abs(r["values"]["s1_delta"] - (-0.1)) < 0.1
    assert r["stats"].get("chi2") is not None


def test_fit_spectrum_writes_reloadable_session(tmp_path):
    template = _make_alpha_fe_template(tmp_path)
    out = tmp_path / "result.json"
    fit_spectrum(template, DATA / "hierro_metalico_alphaFe.adt", out)
    with out.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    # Tiene la misma estructura que una sesión guardada + batch_fit_result.
    assert "model_state" in data and "counts" in data
    assert "batch_fit_result" in data
    assert data["batch_fit_result"]["spectrum"].endswith("hierro_metalico_alphaFe.adt")


def test_main_exit_codes(tmp_path):
    template = _make_alpha_fe_template(tmp_path)
    out_ok = tmp_path / "ok.json"
    code = main(["--template", str(template),
                 "--spectrum", str(DATA / "hierro_metalico_alphaFe.adt"),
                 "--out", str(out_ok), "--quiet"])
    assert code == 0 and out_ok.exists()
    code = main(["--template", str(template),
                 "--spectrum", str(tmp_path / "no-existe.adt"),
                 "--out", str(tmp_path / "fail.json"), "--quiet"])
    assert code == 1


def test_strategy_local_desde_la_linea_de_comandos(tmp_path):
    """--strategy local: un único ajuste desde la plantilla, sin arranques
    desplazados; sin la bandera manda la plantilla (por defecto, explore)."""
    template = _make_alpha_fe_template(tmp_path)
    spec = DATA / "hierro_metalico_alphaFe.adt"
    for flag, esperado in ((["--strategy", "local"], "local"), ([], "explore")):
        out = tmp_path / f"r_{esperado}.json"
        rc = main(["--template", str(template), "--spectrum", str(spec),
                   "--out", str(out), "--quiet", *flag])
        assert rc == 0
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data["model_state"]["fit_strategy"] == esperado


def test_no_soft_bounds_desde_la_linea_de_comandos(tmp_path):
    template = _make_alpha_fe_template(tmp_path)
    spec = DATA / "hierro_metalico_alphaFe.adt"
    for flag, esperado in ((["--no-soft-bounds"], False), ([], True)):
        out = tmp_path / f"r_{esperado}.json"
        assert main(["--template", str(template), "--spectrum", str(spec),
                     "--out", str(out), "--quiet", *flag]) == 0
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data["model_state"]["soft_bounds"] is esperado


def test_sin_bandera_manda_el_convenio_de_intensidad_de_la_plantilla(tmp_path):
    """Antes --intensity-convention valía 'depth' por defecto y pisaba la
    plantilla: un .JOB de NORMOS (que trae 'area') se ajustaba por
    profundidad en el CLI y por área en la ventana."""
    template = _make_alpha_fe_template(tmp_path)
    data = json.loads(template.read_text(encoding="utf-8"))
    data.setdefault("model_state", data)["intensity_convention"] = "area"
    template.write_text(json.dumps(data), encoding="utf-8")
    spec = DATA / "hierro_metalico_alphaFe.adt"
    for flag, esperado in (([], "area"), (["--intensity-convention", "depth"], "depth")):
        out = tmp_path / f"r_{esperado}.json"
        assert main(["--template", str(template), "--spectrum", str(spec),
                     "--out", str(out), "--quiet", "--strategy", "local", *flag]) == 0
        res = json.loads(out.read_text(encoding="utf-8"))
        assert res["model_state"]["intensity_convention"] == esperado


def test_mascara_desde_la_linea_de_comandos(tmp_path, capsys):
    """--mask LO:HI quita esos canales; la salida lo dice; --no-mask anula
    la máscara de la plantilla."""
    template = _make_alpha_fe_template(tmp_path)
    spec = DATA / "hierro_metalico_alphaFe.adt"
    out = tmp_path / "m.json"
    assert main(["--template", str(template), "--spectrum", str(spec), "--out", str(out),
                 "--mask=-7:-4", "--mask=1.5:2.5", "--strategy", "local"]) == 0
    texto = capsys.readouterr().out
    assert "máscara:" in texto and "con todos" in texto
    sesion = json.loads(out.read_text(encoding="utf-8"))
    assert sesion["model_state"]["fit_mask"] == [[-7.0, -4.0], [1.5, 2.5]]
    # Plantilla con máscara + --no-mask: todos los canales.
    tpl = json.loads(template.read_text(encoding="utf-8"))
    tpl["model_state"]["fit_mask"] = [[-7, -4]]
    template.write_text(json.dumps(tpl), encoding="utf-8")
    assert main(["--template", str(template), "--spectrum", str(spec), "--out", str(out),
                 "--no-mask", "--strategy", "local"]) == 0
    assert "máscara:" not in capsys.readouterr().out


def test_strategy_explore_explora_aunque_la_plantilla_no_tenga_arranques():
    """--strategy explore (o 'strategy' en --serve) sobre una plantilla con
    multistart_n = 0 y auto_global = false explora de verdad y lo dice."""
    from core.fit_service import fit_request
    template = {"model_state": {
        "vars": {"vmax": 12.007, "baseline": 1.0, "slope": 0.0,
                 "s1_delta": 0.3, "s1_quad": 0.8, "s1_gamma1": 0.3, "s1_depth": 0.02},
        "fixed": {}, "sextet_enabled": {"1": True}, "component_kind": {"1": "Doblete"},
        "fit_strategy": "local", "multistart_n": 0, "auto_global": False}}
    counts = [int(x) for x in (DATA / "siderita_FeCO3.adt").read_text().split()[:512]]
    base = fit_request({"template": template, "counts": counts, "vmax": 12.007})
    assert "notes" not in base["batch_fit_result"]
    r = fit_request({"template": template, "counts": counts, "vmax": 12.007,
                     "strategy": "explore"})
    notas = r["batch_fit_result"]["notes"]
    assert len(notas) == 2 and all(n.startswith("explore:") for n in notas)
    assert r["batch_fit_result"]["stats"].get("n_starts", 1) > base["batch_fit_result"]["stats"].get("n_starts", 1)


def test_salida_con_area_y_su_error(tmp_path, capsys):
    """La salida da el área de cada componente (mm/s y %) con su σ,
    propagada con la covarianza; coincide con la de la ventana."""
    template = _make_alpha_fe_template(tmp_path)
    out = tmp_path / "a.json"
    assert main(["--template", str(template),
                 "--spectrum", str(DATA / "hierro_metalico_alphaFe.adt"),
                 "--out", str(out), "--strategy", "local"]) == 0
    assert "área s1:" in capsys.readouterr().out
    res = json.loads(out.read_text(encoding="utf-8"))["batch_fit_result"]
    a = res["areas"]["1"]
    assert a["pct"] == 100.0 and a["pct_err"] is None        # una sola componente
    assert a["area"] > 0 and 0 < a["area_err"] < 0.05 * a["area"]
