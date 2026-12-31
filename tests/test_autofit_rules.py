"""Reglas del autoajuste (core.autofit_rules): por defecto no cambian nada;
con reglas, la detección solo propone tipos permitidos y respeta las regiones
físicas (avisar y penalizar, o descartar), y lo dice."""
from __future__ import annotations

from pathlib import Path

import pytest
from PySide6 import QtWidgets

from core import component_detection as cd
from core.autofit_rules import (DETECTION_KINDS, REGION_PENALTY, AutofitRules, Region,
                                check_components, load_rules, save_rules)
from core.session import HeadlessSession, ModelState

ROOT = Path(__file__).resolve().parents[1] / "data_sample"


def _state(path):
    s = HeadlessSession(ModelState.defaults())
    s.load_ws5(ROOT / path)
    return s.build_fit_state()


def _final(report):
    f = report.final
    vals = f.values or f.params
    return [(k, vals.get(f"s{i}_delta")) for i, k, _g in f.components]


# ── Núcleo ───────────────────────────────────────────────────────────────
def test_por_defecto_no_hay_reglas_y_se_guardan():
    r = AutofitRules.default()
    assert r.is_default and set(r.allowed_kinds) == set(DETECTION_KINDS)
    r2 = AutofitRules.from_dict(AutofitRules(allowed_kinds=("Doblete",), region_mode="warn",
                                             regions={"Fe57": [Region("x", "X", ("Doblete",),
                                                                      (0.0, 1.0))]}).to_dict())
    assert r2.allowed_kinds == ("Doblete",) and r2.region_mode == "warn"
    assert r2.regions_for("Fe57")[0].delta == (0.0, 1.0)
    assert AutofitRules.from_dict({"region_mode": "xx", "allowed_kinds": ["Nada"]}).is_default
    assert AutofitRules.default().regions_for("Sn119") == []      # sin valores por defecto


def test_regiones_con_offset_y_temperatura():
    rules = AutofitRules(region_mode="warn")
    comps = [(1, "Doblete"), (2, "Sextete")]
    vals = {"s1_delta": 1.15, "s1_quad": 1.80, "s2_delta": 0.37, "s2_quad": -0.2, "s2_bhf": 51.7}
    checks = check_components(comps, vals, rules)
    assert all(c.inside for c in checks)
    # δ respecto a la fuente: restando δ(α-Fe) = −0.11, el Fe²⁺ sigue dentro
    assert check_components(comps, vals, rules, delta_offset=-0.11)[0].inside
    # un doblete con δ = 2.5 mm/s no es de nada
    assert not check_components([(1, "Doblete")], {"s1_delta": 2.5, "s1_quad": 1.0},
                                rules)[0].inside
    # a 4.2 K el δ de la siderita sube ~0.12: se corrige antes de comparar
    frio = check_components([(1, "Doblete")], {"s1_delta": 1.25, "s1_quad": 2.9}, rules,
                            temperature=4.2)[0]
    assert frio.delta_alpha_fe < 1.25


def test_sin_reglas_la_deteccion_es_la_de_siempre():
    st = _state("siderita_FeCO3.adt")
    a = cd.evaluate_detection(st)
    b = cd.evaluate_detection(st, rules=cd.RuleContext(AutofitRules.default()))
    assert _final(a) == _final(b) and b.rules is None and b.rejected == []


def test_tipos_no_permitidos_fuera_y_contado():
    st = _state("siderita_FeCO3.adt")
    ctx = cd.RuleContext(AutofitRules(allowed_kinds=("Singlete",)))
    r = cd.evaluate_detection(st, rules=ctx)
    assert r is not None and set(r.final.kinds) == {"Singlete"}
    assert r.rejected and all(x["reason"] == "detect.rule_kind" for x in r.rejected)
    # Magnetita solo con dobletes: ninguna propuesta vale
    assert cd.evaluate_detection(_state("Fe3O4.adt"), rules=cd.RuleContext(
        AutofitRules(allowed_kinds=("Doblete",)))) is None


def test_regiones_estrictas_descartan_y_avisar_penaliza():
    st = _state("siderita_FeCO3.adt")
    estricto = cd.evaluate_detection(st, rules=cd.RuleContext(AutofitRules(region_mode="strict")))
    assert [k for k, _d in _final(estricto)] == ["Doblete"]
    assert any(x["reason"] == "detect.rule_region" for x in estricto.rejected)
    # Una región imposible: en «avisar» todo sale penalizado pero se elige igual
    nada = AutofitRules(region_mode="warn",
                        regions={"Fe57": [Region("x", "X", DETECTION_KINDS, (5.0, 6.0))]})
    aviso = cd.evaluate_detection(st, rules=cd.RuleContext(nada))
    assert aviso.final.outside and aviso.final.penalty == REGION_PENALTY * len(aviso.final.outside)
    assert cd.evaluate_detection(st, rules=cd.RuleContext(
        AutofitRules(region_mode="strict", regions=nada.regions))) is None


# ── Ventana ──────────────────────────────────────────────────────────────
@pytest.fixture
def reglas_restauradas():
    previas = load_rules()
    yield
    save_rules(previas)


@pytest.fixture
def win(qapp, monkeypatch):
    import mossbauer_qt as mq
    ok = QtWidgets.QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical", "question"):
        monkeypatch.setattr(QtWidgets.QMessageBox, name,
                            staticmethod(lambda *a, **k: ok), raising=False)
    w = mq.MossbauerQtWindow()
    yield w
    w.mark_saved()
    w.close()
    w.deleteLater()


def test_pestana_y_menu_avanzado(win, reglas_restauradas):
    from gui.preferences_dialog import PAGES, PreferencesDialog
    assert "autofit" in PAGES
    abiertas = []
    win.on_preferences = lambda page="general": abiertas.append(page)
    win._action_registry["fit.autofit_rules"].trigger()
    assert abiertas == ["autofit"]
    dlg = PreferencesDialog(win, "autofit")
    ed = dlg.autofit
    assert not ed.changed() and ed.table.rowCount() == 6
    ed.kind_checks["Sextete"].setChecked(False)
    ed.ck_sym.setChecked(True)
    ed.cb_mode.setCurrentIndex(2)
    assert ed.changed()
    assert dlg.apply()
    r = load_rules()
    assert r.allowed_kinds == ("Singlete", "Doblete") and r.symmetric_doublets
    assert r.region_mode == "strict" and "Fe57" not in r.regions      # regiones sin tocar
    dlg.close()


def test_autoajuste_con_reglas_en_la_ventana(win, reglas_restauradas):
    win._open_spectrum(ROOT / "siderita_FeCO3.adt")
    save_rules(AutofitRules(allowed_kinds=("Doblete", "Singlete"), symmetric_doublets=True,
                            region_mode="strict"))
    assert win.on_init_from_minima(show_message=False)
    rep = win._last_detection_report
    assert rep.rules is not None and set(rep.final.kinds) <= {"Doblete", "Singlete"}
    cp = win.components_panels[0]
    assert cp.kind == "Doblete" and cp.params["gamma2"].is_fixed()
    from gui.minima_analysis import detection_report_html
    assert "Proposals discarded" in detection_report_html(rep) or rep.rejected == []
    # Sin propuesta válida no se toca el modelo
    win._open_spectrum(ROOT / "Fe3O4.adt")
    save_rules(AutofitRules(allowed_kinds=("Doblete",)))
    n0 = win._ui_action_state().n_components
    assert not win.on_init_from_minima(show_message=False)
    assert win._ui_action_state().n_components == n0


def test_regiones_fe57_revisadas_con_el_autor():
    """Bordes revisados (2026-12-31): casos que antes quedaban fuera o dentro sin motivo."""
    from core.autofit_rules import FE57_REGIONS

    def dentro(kind, delta, quad=0.0, bhf=None):
        return [r.key for r in FE57_REGIONS if r.contains(kind, delta, quad, bhf)]

    assert "fe_ls" in dentro("Doblete", -0.26, 1.71)            # nitroprusiato sódico
    assert dentro("Doblete", 0.63, 0.8)                         # ya no hay hueco 0.60–0.70
    assert "fe_high" in dentro("Sextete", 0.05, 0.0, 33.0)      # SrFeO₃ ordenado
    assert "fe0" in dentro("Sextete", 0.03, 0.0, 38.0)          # Fe-Co rica en Co
    assert dentro("Sextete", 1.0, 1.0, 44.0) == []              # Fe²⁺ con 44 T: fuera
