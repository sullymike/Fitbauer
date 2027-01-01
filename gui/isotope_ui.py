"""Isótopo de la ventana: selector, y lo que cambia con él.

El isótopo fija el patrón del sextete, los rangos y los valores de partida (en
``core``) y la referencia de δ. Aquí solo se elige y se lleva a los paneles:

- un control cambia de valor solo si seguía en el de defecto del isótopo
  anterior; lo tocado a mano, cargado o ajustado se respeta;
- una calibración de otro isótopo no se borra, pero no se aplica, y se dice;
- lo que solo tiene sentido en ⁵⁷Fe (patrón histórico, calibración guiada con
  α-Fe) queda desactivado con su motivo.
"""
from __future__ import annotations

from core.constants import (active_isotope, active_isotope_name, canonical_isotope,
                            reference_line_positions)
from core.isotopes import FE57, ISOTOPES, get_isotope
from mossbauer_i18n import tr


def ref_tr(key: str, **kwargs) -> str:
    """Texto traducido con la referencia y el nombre del isótopo activo.

    Los textos del catálogo hablan de «α-Fe» y «Fe-57» en todos los idiomas
    (lo fija un test); en otro isótopo se leen con los suyos (SnO₂, Sn-119)."""
    return in_active_isotope(tr(key, **kwargs))


def in_active_isotope(text: str) -> str:
    """``text`` (que habla del ⁵⁷Fe) con los nombres del isótopo activo."""
    iso = active_isotope()
    if iso.key == FE57.key:
        return text
    return text.replace("α-Fe", iso.delta_reference).replace("Fe-57", plain_name())


def plain_name() -> str:
    """Nombre del isótopo activo sin superíndices: «Fe-57», «Sn-119»."""
    key = active_isotope_name()
    symbol = key.rstrip("0123456789")
    return f"{symbol}-{key[len(symbol):]}"


def isotope_label(key: str | None) -> str:
    try:
        return get_isotope(canonical_isotope(key)).label
    except (KeyError, ValueError):
        return str(key)


def fill_isotope_combo(combo) -> None:
    for key, iso in ISOTOPES.items():
        combo.addItem(iso.label, key)


def calibration_note() -> str:
    """Qué fija (y qué no) la muestra de referencia; vacío en ⁵⁷Fe."""
    iso = active_isotope()
    if iso.key == FE57.key:
        return ""
    return tr("isotope.calib_note", ref=iso.delta_reference)


class IsotopeMixin:
    """Isótopo del análisis en la ventana (``self.isotope``)."""

    isotope = FE57.key

    def set_isotope(self, key: str | None, *, quiet: bool = False) -> bool:
        """Cambia el isótopo del modelo; ``False`` si ya era ese.

        ``quiet``: sin mensaje, sin redibujar y sin marcar como modificado
        (al cargar una sesión o un espectro, que lo hacen al terminar)."""
        new = canonical_isotope(key)
        old = self.isotope
        if new == old:
            self._sync_isotope_ui()
            return False
        self.isotope = new
        self._apply_conventions()
        if getattr(self, "components_panels", None):
            prev, self._building = self._building, True
            try:
                self._isotope_to_panels(old, new)
            finally:
                self._building = prev
        self._sync_isotope_ui()
        if not quiet:
            self._reapply_fixed_calibration()
            self.mark_dirty()
            self._refresh_plot()
            self.statusBar().showMessage(self.isotope_change_text(), 15000)
        return True

    def isotope_change_text(self) -> str:
        iso = active_isotope()
        msg = tr("isotope.changed", label=iso.label, ref=iso.delta_reference)
        other = self.other_isotope_calibration()
        if other:
            msg += " · " + other
        return msg

    def applied_calibration(self) -> dict:
        """La calibración fijada si es del isótopo activo; si no, vacía."""
        from core.spectrum_loading import reference_isotope
        info = self.calibration_info or {}
        return info if info and reference_isotope(info) == self.isotope else {}

    def other_isotope_calibration(self) -> str:
        """Aviso si la calibración fijada es de otro isótopo (no se aplica)."""
        from core.spectrum_loading import calibration_isotope
        cal = calibration_isotope(self.calibration_info)
        if cal in (None, self.isotope):
            return ""
        return tr("isotope.calib_other", cal=isotope_label(cal),
                  label=isotope_label(self.isotope))

    def _isotope_to_panels(self, old: str, new: str) -> None:
        from core.param_overrides import (effective_calibration_specs,
                                          effective_component_specs)
        from core.params import isotope_default_changes
        specs = effective_component_specs()
        changes = isotope_default_changes("component", old, new)
        for cp in self.components_panels:
            move_defaults(cp.params, changes)
            cp.apply_specs(specs)
        calib = {"src_fwhm": self.calib.src_fwhm}
        move_defaults(calib, isotope_default_changes("calibration", old, new))
        self.calib.src_fwhm.apply_spec(effective_calibration_specs()["src_fwhm"])
        if getattr(self, "dist_panel", None) is not None:
            self.dist_panel.change_isotope(old, new)

    def _sync_isotope_ui(self) -> None:
        """Selector, rótulos y acciones según el isótopo activo."""
        combo = getattr(self, "isotope_combo", None)
        if combo is not None:
            combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(self.isotope))
            combo.blockSignals(False)
            self.reference_lines_label.setText(ref_tr(
                "controls.reference_lines",
                positions=", ".join(f"{x:+.3f}" for x in reference_line_positions())))
        fe = self.isotope == FE57.key
        only_fe = "" if fe else tr("isotope.only_fe57", label=FE57.label)
        act = getattr(self, "act_calibration_guide", None)
        if act is not None:
            act.setEnabled(fe)
            act.setToolTip(tr("calguide.menu_tip") if fe else only_fe)
        group = getattr(self, "_sextet_pattern_action_group", None)
        for a in group.actions() if group is not None else ():
            a.setEnabled(fe)
            a.setToolTip(tr("conventions.sextet_tip") if fe else only_fe)
        act = getattr(self, "act_delta_vs_alpha", None)
        if act is not None:
            act.setText(ref_tr("delta_ref.option"))
            act.setToolTip(ref_tr("delta_ref.option_tip"))
        act = getattr(self, "act_clear_calibration", None)
        if act is not None:
            act.setToolTip(ref_tr("data.clear_calibration_tip"))
        if not fe and getattr(self, "calibration_guide_active", lambda: False)():
            self.set_calibration_guide(False)
        if hasattr(self, "calib"):
            self.calib._apply_tooltips()
        if hasattr(self, "calib_label"):
            self._refresh_calib_label()
        self._refresh_delta_reference()


def move_defaults(controls: dict, changes: dict[str, tuple[float, float]]) -> None:
    """Pone el defecto nuevo en los controles que seguían en el anterior."""
    for name, (old, new) in changes.items():
        ctl = controls.get(name)
        if ctl is not None and abs(ctl.value() - old) < 5e-4:
            ctl.set_value(new, widen=True)
