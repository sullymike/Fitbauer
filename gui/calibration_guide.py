"""Calibración guiada con un α-Fe: pestaña de la columna izquierda.

Los pasos son los que un usuario con experiencia haría a mano, uno a uno y a
la vista (nada de un botón que lo haga todo):

1. Espectro de α-Fe — el fichero, el equipo reconocido y la Vmax actual. δ se
   ve respecto a la fuente mientras dura (respecto al α-Fe sería circular).
2. Comprobar el sextete — seis líneas con el patrón del α-Fe; propone la Vmax
   nominal y enseña la cuenta.
3. Primer ajuste — B = 33.0 T, ΔEQ = 0, intensidades 3:2:1 y anchuras iguales,
   fijos; se ajustan δ, Γ y la profundidad.
4. Relajar — se liberan intensidades y anchuras (B y ΔEQ siguen fijos).
5. Ajustar Vmax — con B fijo en 33.0 T (Vmax y B escalan igual el espectro).
6. Guardar — como calibración del equipo (con la copia del fichero) o solo
   para esta sesión.

La lógica (qué es un α-Fe, la Vmax nominal, qué se fija en cada paso) vive en
:mod:`core.alpha_fe_calibration`; aquí solo se pone en los paneles de siempre
y se llama a «Ajustar». Lo que haga el usuario en la ventana se ve aquí.
"""
from __future__ import annotations

import math

from PySide6 import QtCore, QtWidgets

from core import alpha_fe_calibration as afc
from core.constants import BHF_DEFAULT_T
from gui.guided_mode import _COLOR, _Step
from mossbauer_i18n import tr

#: Salto de Vmax a partir del cual se avisa de que quizá no es un α-Fe.
VMAX_JUMP_WARN = 0.15


def _f(x, nd: int = 4) -> str:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "—"
    return f"{x:.{nd}f}" if math.isfinite(x) else "—"


def _color(kind: str, text: str) -> str:
    return f"<span style='color:{_COLOR[kind]}'>{text}</span>"


class CalibrationGuidePanel(QtWidgets.QWidget):
    def __init__(self, win):
        super().__init__()
        self._win = win
        self.check: afc.AlphaFeCheck | None = None
        self.results: dict[str, dict] = {}       # paso → {"red_chi2", "vmax", ...}
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        intro = QtWidgets.QLabel(tr("calguide.intro"))
        intro.setWordWrap(True)
        outer.addWidget(intro)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(inner)
        lay.setSpacing(8)
        scroll.setWidget(inner)
        outer.addWidget(scroll, stretch=1)

        w = win
        self.s_file = _Step(1, tr("calguide.s1_title"), tr("calguide.s1_hint"))
        self.s_file.add_button(tr("guided.s1_open"), w.on_open, primary=True)
        self.s_file.add_button(tr("file.import", default="Importar…"), lambda: w.on_import())
        self.s_check = _Step(2, tr("calguide.s2_title"), tr("calguide.s2_hint"))
        self.btn_check = self.s_check.add_button(tr("calguide.s2_find"), self.find_sextet,
                                                 primary=True)
        self.btn_nominal = self.s_check.add_button(tr("calguide.s2_use_nominal"),
                                                   self.use_nominal_vmax)
        self.s_first = _Step(3, tr("calguide.s3_title"),
                             tr("calguide.s3_hint", bhf=f"{BHF_DEFAULT_T:.1f}"))
        self.btn_first = self.s_first.add_button(tr("calguide.fit"),
                                                 lambda: self.run_step("first"), primary=True)
        self.s_relax = _Step(4, tr("calguide.s4_title"), tr("calguide.s4_hint"))
        self.btn_relax = self.s_relax.add_button(tr("calguide.fit"),
                                                 lambda: self.run_step("relax"), primary=True)
        self.s_vmax = _Step(5, tr("calguide.s5_title"),
                            tr("calguide.s5_hint", bhf=f"{BHF_DEFAULT_T:.1f}"))
        self.btn_vmax = self.s_vmax.add_button(tr("calguide.fit_vmax"),
                                               lambda: self.run_step("vmax"), primary=True)
        self.s_save = _Step(6, tr("calguide.s6_title"), tr("calguide.s6_hint"))
        self.btn_save_instr = self.s_save.add_button(tr("calguide.s6_instrument"),
                                                     self.save_to_instrument, primary=True)
        self.btn_save_session = self.s_save.add_button(
            tr("calguide.s6_session"), lambda: w._use_as_calibration_detailed())
        self.btn_save_session.setToolTip(tr("guided.s0_use_tip"))
        self.steps = (self.s_file, self.s_check, self.s_first, self.s_relax, self.s_vmax,
                      self.s_save)
        for s in self.steps:
            lay.addWidget(s)
        lay.addStretch(1)
        close = QtWidgets.QPushButton(tr("calguide.close"))
        close.clicked.connect(lambda: w.set_calibration_guide(False))
        outer.addWidget(close)

        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(800)
        self._timer.timeout.connect(self.refresh)
        self._file_sig = None

    # ── Ciclo de vida ────────────────────────────────────────────────────
    def showEvent(self, event):  # noqa: N802 (API de Qt)
        super().showEvent(event)
        self.refresh()
        self._timer.start()

    def hideEvent(self, event):  # noqa: N802 (API de Qt)
        super().hideEvent(event)
        self._timer.stop()

    def reset(self) -> None:
        """Otro espectro: lo visto y ajustado ya no vale."""
        self.check = None
        self.results.clear()

    # ── Paso 2: el sextete ───────────────────────────────────────────────
    def find_sextet(self) -> None:
        w = self._win
        if w.file.velocity is None or w.file.counts is None:
            return
        w._sync_velocity_axis()        # el eje, con la Vmax que hay ahora en el panel
        self.check = afc.check_alpha_fe(w.file.velocity, w.file.y_data,
                                        float(w.calib.vmax.value()))
        self.results.clear()
        self.refresh()

    def use_nominal_vmax(self) -> None:
        c = self.check
        if c is None or not c.ok:
            return
        self._win.calib.vmax.set_value(float(c.vmax_nominal))
        # El eje cambia con la Vmax: lo visto ya está en la escala nueva.
        self.find_sextet()

    # ── Pasos 3-5: ajustes ───────────────────────────────────────────────
    def run_step(self, key: str) -> None:
        w = self._win
        if w.file.velocity is None:
            return
        st = afc.step(key)
        if w.is_distribution_mode:
            w.mode_combo.setCurrentIndex(0)
        if key == "first":
            w.n_components_spin.setValue(1)
        cp = w.components_panels[0]
        if key == "first":
            cp.enabled.setChecked(True)
            cp.type_combo.setCurrentText("Sextete")
            cp._set_intensity_mode("free")
            cp._set_quad_treatment("1st_order")
            if self.check is not None and self.check.ok:
                for name, value in afc.starting_values(self.check).items():
                    cp.params[name].set_value(value)
        for name, value in st.fixed.items():
            if value is not None:
                cp.params[name].set_value(value)
        # Fijo todo lo que no se ajusta en este paso; libre lo que sí.
        for ctl in cp.lockable_params():
            ctl.set_fixed(True)
        for name in st.free:
            cp.params[name].set_fixed(False)
        prev, w._building = w._building, True   # sin el aviso de «Ajustar Vmax»
        try:
            w.calib.fit_velocity.setChecked(st.fit_vmax)
        finally:
            w._building = prev
        w.on_fit()
        res = w.runtime_results.fit_result
        if res is not None:
            sv, si = w.calibration_fit_uncertainties()
            self.results[key] = {
                "red_chi2": res.stats.get("red_chi2", float("nan")),
                "vmax": float(w.calib.vmax.value()), "vmax_sigma": sv,
                "delta": float(cp.params["delta"].value()), "delta_sigma": si}
            # Lo que viene después del paso ajustado ya no vale.
            order = [s.key for s in afc.STEPS]
            for later in order[order.index(key) + 1:]:
                self.results.pop(later, None)
        self.refresh()

    # ── Paso 6: guardar ──────────────────────────────────────────────────
    def save_to_instrument(self) -> None:
        """Guarda en el equipo reconocido (confirmando los datos) y la aplica;
        sin equipo, abre el gestor para elegirlo o crearlo."""
        w = self._win
        cur = w._current_calibration_entry()
        instrument = getattr(w.file, "instrument", None)
        if cur is None:
            return
        if not instrument:
            w.on_instruments()
            return
        from pathlib import Path
        from gui.instrument_manager import CalibrationEntryDialog
        path = Path(cur["path"]) if cur.get("path") else None
        dlg = CalibrationEntryDialog(
            w, date=cur.get("date"), vmax=cur["vmax"], pattern=cur.get("sextet_pattern"),
            isomer_shift=cur.get("isomer_shift"), sample=cur.get("sample", ""),
            vmax_uncertainty=cur.get("vmax_uncertainty"),
            isomer_shift_uncertainty=cur.get("isomer_shift_uncertainty"),
            file_name=path.name if path else None)
        dlg.setWindowTitle(tr("calguide.save_title", instrument=instrument))
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        try:
            record = w._instrument_library().add_calibration(
                instrument, dlg.record(), path if path and path.is_file() else None)
        except (OSError, KeyError, ValueError) as exc:
            QtWidgets.QMessageBox.critical(self, dlg.windowTitle(), str(exc))
            return
        w._apply_instrument_calibration(instrument, record.id)
        self.results["saved"] = {"instrument": instrument, "date": str(record.date)}
        self.refresh()

    # ── Estado de cada paso ──────────────────────────────────────────────
    def refresh(self) -> None:
        w = self._win
        has_file = w.file.velocity is not None
        sig = (str(getattr(w.file, "path", "")), getattr(w.file, "instrument", None))
        if sig != self._file_sig:
            if self._file_sig is not None:
                self.reset()
            self._file_sig = sig
        # 1. Espectro
        if not has_file:
            self.s_file.status.setText(tr("guided.s1_empty"))
        else:
            instr = getattr(w.file, "instrument", None)
            self.s_file.status.setText(
                tr("calguide.s1_status", file=w.file.path.name if w.file.path else "—",
                   vmax=_f(w.calib.vmax.value()))
                + "<br>" + (tr("calguide.s1_instrument", instrument=instr) if instr
                            else _color("warn", tr("calguide.s1_no_instrument"))))
        # 2. Sextete
        c = self.check
        own_axis = has_file and w.file.counts is None
        has_file = has_file and not own_axis
        self.btn_check.setEnabled(has_file)
        self.btn_nominal.setEnabled(bool(c and c.ok))
        self.s_check.status.setText(
            _color("fail", "✗ " + tr("calguide.no_counts")) if own_axis
            else self._check_text(c) if has_file else "")
        # 3-5. Ajustes
        ok = bool(c and c.ok)
        self.btn_first.setEnabled(has_file and ok)
        self.btn_relax.setEnabled(has_file and "first" in self.results)
        self.btn_vmax.setEnabled(has_file and "relax" in self.results)
        for key, s in (("first", self.s_first), ("relax", self.s_relax),
                       ("vmax", self.s_vmax)):
            s.status.setText(self._fit_text(key))
        # 6. Guardar
        done = "vmax" in self.results
        self.btn_save_instr.setEnabled(done)
        self.btn_save_session.setEnabled(done)
        instr = getattr(w.file, "instrument", None)
        self.btn_save_instr.setText(tr("calguide.s6_instrument_named", instrument=instr)
                                    if instr else tr("calguide.s6_instrument"))
        saved = self.results.get("saved")
        self.s_save.status.setText(
            _color("ok", "✓ " + tr("calguide.s6_saved", **saved)) if saved else "")

    def _check_text(self, c: afc.AlphaFeCheck | None) -> str:
        if c is None:
            return ""
        if not c.ok:
            return _color("fail", "✗ " + tr(f"calguide.no_{c.reason}", n=len(c.lines)))
        lines = ", ".join(_f(x, 3) for x in c.lines)
        txt = (_color("ok", "✓ " + tr("calguide.found")) + "<br>"
               + tr("calguide.lines", lines=lines) + "<br>"
               + tr("calguide.ratios", err=_f(100 * max(c.ratio_errors), 1),
                    spread=_f(c.center_spread, 3)) + "<br>"
               + tr("calguide.nominal", sep=_f(c.separations[0], 3),
                    exp=_f(c.expected[0], 3), bhf=f"{BHF_DEFAULT_T:.1f}",
                    vmax=_f(c.vmax), nominal=_f(c.vmax_nominal)))
        jump = abs(c.scale - 1.0)
        if jump > VMAX_JUMP_WARN:
            txt += "<br>" + _color("warn", "⚠ " + tr("calguide.big_jump",
                                                      pct=_f(100 * jump, 0)))
        return txt

    def _fit_text(self, key: str) -> str:
        r = self.results.get(key)
        if not r:
            return ""
        txt = tr("calguide.chi2", chi2=_f(r["red_chi2"], 3))
        if key == "vmax":
            sv = r.get("vmax_sigma")
            sd = r.get("delta_sigma")
            txt = (_color("ok", "✓ ") + tr(
                "calguide.vmax_result",
                vmax=_f(r["vmax"]) + (f" ± {_f(sv)}" if sv else ""),
                delta=_f(r["delta"]) + (f" ± {_f(sd)}" if sd else "")) + "<br>" + txt)
        return txt


class CalibrationGuideMixin:
    """Datos › Calibración guiada (α-Fe)…: pestaña de la columna izquierda."""

    def set_calibration_guide(self, enabled: bool) -> None:
        panel = getattr(self, "calibration_guide", None)
        if enabled:
            if panel is None:
                panel = self.calibration_guide = CalibrationGuidePanel(self)
            # δ respecto a la fuente mientras dura: respecto al α-Fe, con la
            # calibración que se está midiendo, sería circular.
            if not hasattr(self, "_calguide_prev_delta_vs_alpha"):
                self._calguide_prev_delta_vs_alpha = bool(getattr(self, "delta_vs_alpha", False))
                act = getattr(self, "act_delta_vs_alpha", None)
                if act is not None and act.isChecked():
                    act.setChecked(False)
        self._set_left_tab(panel, tr("calguide.tab"), bool(enabled)) if panel else None
        if not enabled and hasattr(self, "_calguide_prev_delta_vs_alpha"):
            prev = self.__dict__.pop("_calguide_prev_delta_vs_alpha")
            act = getattr(self, "act_delta_vs_alpha", None)
            if act is not None and act.isChecked() != prev:
                act.setChecked(prev)

    def calibration_guide_active(self) -> bool:
        """¿Está abierta la pestaña de la calibración guiada?"""
        panel = getattr(self, "calibration_guide", None)
        tabs = getattr(self, "_left_tabs", None)
        return bool(panel is not None and tabs is not None and tabs.indexOf(panel) >= 0)

    def on_calibration_guide(self) -> None:
        self.set_calibration_guide(True)
