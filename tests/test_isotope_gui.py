"""Isótopo en la ventana: selector, rangos, calibraciones y sesión."""
import json
from pathlib import Path

import numpy as np
import pytest

from core import constants
from core.isotopes import FE57, SN119

qt = pytest.importorskip("PySide6.QtWidgets")
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def win(qtbot, monkeypatch, tmp_path):
    import gui.layout_manager as lm
    import mossbauer_qt
    monkeypatch.setattr(lm, "SETTINGS_PATH", tmp_path / "settings.json")
    w = mossbauer_qt.MossbauerQtWindow()
    qtbot.addWidget(w)
    from core.instruments import InstrumentLibrary
    w._instruments = InstrumentLibrary(tmp_path / "instruments")
    yield w
    w._dirty = False
    constants.set_isotope("Fe57")


def _choose(w, key):
    w.isotope_combo.setCurrentIndex(w.isotope_combo.findData(key))


def _sn_counts(path, *, vmax=8.0, n=512, delta=1.5, bhf=8.1):
    """Sextete de ¹¹⁹Sn en cuentas por canal (onda triangular, dos ramas)."""
    from core.fit_engine import Component, model_from_values
    half = np.linspace(-vmax, vmax, n // 2)
    vals = {"baseline": 1.0, "slope": 0.0, "s1_delta": delta, "s1_quad": 0.0, "s1_bhf": bhf,
            "s1_gamma1": 0.85, "s1_gamma2": 1.0, "s1_gamma3": 1.0, "s1_depth": 0.06,
            "s1_int1": 3.0, "s1_int2": 2.0, "s1_int3": 1.0}
    with constants.isotope("Sn119"):
        y = model_from_values(half, vals, [Component(idx=1, enabled=True, kind="Sextete")], [])
    counts = np.concatenate([y[::-1], y]) * 1e6
    counts = np.random.default_rng(3).poisson(counts)
    path.write_text("\n".join(str(int(c)) for c in counts) + "\n")
    return path


def test_selector_cambia_lineas_rangos_y_rotulos(win, qtbot):
    c1 = win.components_panels[0].params
    c1["gamma1"].set_value(0.5)                     # tocado: se respeta
    _choose(win, "Sn119")
    assert win.isotope == constants.active_isotope_name() == "Sn119"
    assert c1["bhf"].value() == 8.0 and c1["gamma1"].value() == 0.5
    assert win.components_panels[1].params["gamma1"].value() == 0.85
    assert win.calib.src_fwhm.value() == pytest.approx(SN119.natural_width, abs=1e-4)
    assert c1["delta"]._spec_range == (-3.0, 6.0)
    assert (win.dist_panel.bmin.value(), win.dist_panel.bmax.value()) == (0.0, 20.0)
    assert "Sn-119" in win.reference_lines_label.text()
    assert "SnO₂" in win.act_delta_vs_alpha.text()
    assert not win.act_calibration_guide.isEnabled()
    assert not any(a.isEnabled() for a in win._sextet_pattern_action_group.actions())
    assert "SnO₂" in win.statusBar().currentMessage()      # se dice lo que cambia
    from gui.advanced_options_dialog import AdvancedOptionsDialog
    adv = AdvancedOptionsDialog(win)
    qtbot.addWidget(adv)
    group = win._sextet_pattern_action_group
    assert not adv._bind_combo(group).isEnabled()
    assert win._model_state().isotope == "Sn119"
    _choose(win, "Fe57")
    assert c1["bhf"].value() == 33.0 and c1["gamma1"].value() == 0.5
    assert win.calib.src_fwhm.value() == pytest.approx(FE57.natural_width, abs=1e-4)
    assert (win.dist_panel.bmin.value(), win.dist_panel.bmax.value()) == (0.0, 50.0)
    assert win.act_calibration_guide.isEnabled()
    assert "isotope" not in win._session_payload()["model_state"]


def test_una_calibracion_de_fe_no_se_aplica_al_sn(win):
    win.calibration_info = {"source": "local", "velocity_calibrated": 10.5,
                            "isomer_shift": -0.1, "vmax_uncertainty": 0.01,
                            "sextet_pattern": "normos"}
    win._refresh_calib_label()
    assert win._fixed_calibration_vmax() == 10.5 and win.calibration_iso_ref() == -0.1
    _choose(win, "Sn119")
    assert win._fixed_calibration_vmax() is None
    assert win.calibration_iso_ref() is None and win._calibration_sigma_vmax() is None
    assert win.other_isotope_calibration() in win.calib_label.text()
    _choose(win, "Fe57")                                   # no se ha perdido
    assert win._fixed_calibration_vmax() == 10.5
    assert win.other_isotope_calibration() == ""


def test_equipo_de_sn_abre_ajusta_y_guarda_sesion(win, tmp_path, qtbot):
    import datetime as dt
    from core.fit_engine import fit_discrete
    from core.instruments import CalibrationRecord, InstrumentProfile
    lib = win._instruments
    lib.save(InstrumentProfile(name="Sn", isotope="Sn119", calibration_rule="latest"))
    lib.add_calibration("Sn", CalibrationRecord(date=dt.date(2026, 1, 1), vmax=8.0,
                                                isomer_shift=0.02, sample="SnO2"))
    path = _sn_counts(tmp_path / "sn.adt")
    win._load_with_profile(path, lib.get("Sn"))
    assert win.isotope == "Sn119" and win.isotope_combo.currentData() == "Sn119"
    assert win._fixed_calibration_vmax() == 8.0
    assert win.calib.vmax.value() == pytest.approx(8.0)
    assert win.calibration_iso_ref() == pytest.approx(0.02)
    win._update_info_panel()
    assert SN119.label in win.info_panel.text.toPlainText()
    win.components_panels[0].params["delta"].set_value(1.4)
    win.components_panels[0].params["depth"].set_value(0.04)
    state = win._build_state()
    constants.set_isotope("Fe57")          # el ajuste impone el del modelo
    res = fit_discrete(state)
    constants.set_isotope("Sn119")
    assert res.values["s1_bhf"] == pytest.approx(8.1, abs=0.05)
    assert res.values["s1_delta"] == pytest.approx(1.5, abs=0.02)

    payload = json.loads(json.dumps(win._session_payload()))
    assert payload["model_state"]["isotope"] == "Sn119"
    _choose(win, "Fe57")
    win._apply_session_payload(payload)
    assert win.isotope == "Sn119"
    assert win.components_panels[0].params["delta"].value() == pytest.approx(1.4)


def test_sesion_de_fe_devuelve_el_fe(win):
    fe = json.loads(json.dumps(win._session_payload()))
    _choose(win, "Sn119")
    win._apply_session_payload(fe)
    assert win.isotope == "Fe57" == constants.active_isotope_name()


def test_gestor_isotopo_del_equipo(win, qtbot):
    import datetime as dt
    from core.instruments import CalibrationRecord, InstrumentProfile
    from gui.instrument_manager import CalibrationEntryDialog, InstrumentManagerDialog
    lib = win._instruments
    lib.save(InstrumentProfile(name="A"))
    lib.add_calibration("A", CalibrationRecord(date=dt.date(2026, 1, 1), vmax=10.0))
    cur = {"vmax": 8.0, "isotope": "Fe57"}
    dlg = InstrumentManagerDialog(win, lib, "A", lambda: cur, apply_calibration=lambda *_: True)
    qtbot.addWidget(dlg)
    dlg.table.selectRow(0)
    assert dlg.btn_add_current.isEnabled() and dlg.btn_apply.isEnabled()
    dlg.isotope_combo.setCurrentIndex(dlg.isotope_combo.findData("Sn119"))
    assert lib.get("A").isotope == "Sn119"
    assert dlg.table.item(0, 0).toolTip()                  # en gris, con su motivo
    dlg.table.selectRow(0)
    assert not dlg.btn_apply.isEnabled()
    assert not dlg.btn_add_current.isEnabled() and dlg.btn_add_current.toolTip()
    cur["isotope"] = "Sn119"
    dlg._refresh_buttons()
    assert dlg.btn_add_current.isEnabled()
    entry = CalibrationEntryDialog(win, isotope="Sn119")
    qtbot.addWidget(entry)
    assert not entry.pattern_combo.isVisibleTo(entry)
    # Editar una calibración vieja de ⁵⁷Fe no le cambia el isótopo.
    rec = lib.calibrations("A")[0]
    new = CalibrationRecord(date=rec.date, vmax=9.0)
    new.id = rec.id
    lib.update_calibration("A", new)
    assert lib.calibrations("A")[0].isotope == "Fe57"


def test_los_textos_con_referencia_la_nombran_en_todos_los_idiomas():
    """``ref_tr`` sustituye «α-Fe»/«Fe-57»: tienen que estar escritos así."""
    import re
    keys = set()
    for f in (ROOT / "gui").glob("*.py"):
        keys |= set(re.findall(r'\bref_tr\(\s*"([\w.]+)"', f.read_text(encoding="utf-8")))
    assert len(keys) > 10
    for cat in sorted((ROOT / "locales").glob("*/strings.json")):
        d = json.loads(cat.read_text(encoding="utf-8"))
        for k in keys:
            assert "α-Fe" in d[k] or "Fe-57" in d[k], (cat.parent.name, k)


def test_componente_nueva_con_valores_del_isotopo(win):
    from core.params import NEW_COMPONENT_VALUES_BY_ISOTOPE, new_component_state
    _choose(win, "Sn119")
    v, _ = new_component_state("Doblete", 2)
    assert v == new_component_state("Doblete", 2, "Sn119")[0]
    assert (v["delta"], v["quad"], v["gamma1"]) == (0.0, 0.50, 0.85)
    cp = win.components_panels[1]
    cp.type_combo.setCurrentText("Sextete")
    win.n_components_spin.setValue(2)                       # como el usuario
    sext = NEW_COMPONENT_VALUES_BY_ISOTOPE["Sn119"]["Sextete"]
    assert cp.params["bhf"].value() == pytest.approx(sext["bhf"])
    assert cp.params["gamma1"].value() == pytest.approx(sext["gamma1"])
    # El ⁵⁷Fe sigue con sus valores.
    assert new_component_state("Sextete", 2, "Fe57")[0]["bhf"] == pytest.approx(33.0)


def test_textos_de_quitar_calibracion_nombran_la_referencia_del_isotopo(win):
    _choose(win, "Sn119")
    assert "SnO₂" in win.act_clear_calibration.toolTip()
    from gui.isotope_ui import ref_tr
    assert "SnO₂" in ref_tr("status.calib_cleared", vmax="8.0000")
    assert "α-Fe" not in ref_tr("calib.embedded_iso", iso="0.0", cal="x")
    _choose(win, "Fe57")
    assert "α-Fe" in win.act_clear_calibration.toolTip()
