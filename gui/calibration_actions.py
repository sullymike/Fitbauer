"""Acciones de calibración local de la GUI Qt."""
from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from gui.isotope_ui import calibration_note, ref_tr
from mossbauer_i18n import tr


class CalibrationActionsMixin:
    # ── Equipos: biblioteca y asignación de calibración por fecha ─────────
    def _instrument_library(self):
        """Biblioteca de equipos (una por ventana; los tests la sustituyen)."""
        lib = getattr(self, "_instruments", None)
        if lib is None:
            from core.instruments import InstrumentLibrary
            lib = self._instruments = InstrumentLibrary()
        return lib

    def _instrument_profile(self, name):
        if not name:
            return None
        try:
            return self._instrument_library().get(name)
        except (OSError, ValueError):
            return None

    def _instrument_calibration(self, path, imported, instrument, record_id=None):
        """:class:`~core.instruments.CalibrationChoice` del equipo para un fichero:
        la elegida a mano (``record_id``) o la que da la regla del equipo."""
        from core.instruments import CalibrationChoice
        if self._instrument_profile(instrument) is None:
            return CalibrationChoice(None)
        return self._instrument_library().choose_calibration(
            instrument, imported, path, record_id=record_id)

    def _assign_instrument_calibration(self, path, imported, instrument,
                                       record_id=None) -> None:
        """Fija la calibración del equipo para el fichero: la elegida a mano
        (``record_id``) o la de la regla del equipo (por fecha o la más reciente)."""
        if not instrument:
            return
        choice = self._instrument_calibration(path, imported, instrument, record_id)
        info = (self._instrument_library().calibration_info(instrument, choice)
                if choice.record is not None else None)
        self._take_instrument_calibration(instrument, choice, info)

    def _take_instrument_calibration(self, instrument, choice, info, *,
                                     show: bool = True) -> str | None:
        """Deja fijada la calibración ``info`` del equipo o, si no hay ninguna
        aplicable, mantiene la fijada y devuelve el aviso del porqué (y lo
        muestra con ``show``; al cargar se muestra junto al resto)."""
        from core.spectrum_loading import missing_calibration_reason
        if info is not None:
            self.calibration_info = info
            self._refresh_calib_label()
            return None
        reason = missing_calibration_reason(choice)
        if reason == "none":
            msg = tr("instr.no_calibrations", name=instrument,
                     default="«{name}» no tiene calibraciones; "
                             "se mantiene la calibración actual.")
        elif reason == "no_date":
            msg = tr("instr.no_date", name=instrument,
                     default="Sin fecha de medida: no se asigna calibración de «{name}».")
        else:
            msg = tr("instr.no_calibration", name=instrument, date=choice.date.isoformat(),
                     default="«{name}» no tiene calibraciones del {date} o anteriores; "
                             "se mantiene la calibración actual.")
        if show:
            self.statusBar().showMessage(msg, 8000)
        return msg

    # ── Calibración rápida desde el cuadro de fichero ─────────────────────
    def _show_file_box_menu(self, pos: QtCore.QPoint) -> None:
        if self.file.path is None:
            return
        menu = QtWidgets.QMenu(self)
        act_quick = menu.addAction(tr("context.use_as_calibration_quick"))
        act_detail = menu.addAction(tr("context.use_as_calibration_detailed"))
        act_clear = None
        if self.calibration_info:
            menu.addSeparator()
            act_clear = menu.addAction(tr("data.clear_calibration"))
        chosen = menu.exec(self.file_box.mapToGlobal(pos))
        if chosen == act_quick:
            self._use_as_calibration_quick()
        elif chosen == act_detail:
            self._use_as_calibration_detailed()
        elif act_clear is not None and chosen == act_clear:
            self.on_clear_calibration()

    def _use_as_calibration_quick(self) -> None:
        if self.file.path is None:
            return
        calib_state = self.calib.to_view_state()
        comp_state = self.components_panels[0].to_view_state()
        vmax = float(calib_state.vmax)
        iso = float(comp_state.value("delta"))
        name = self.file.path.stem
        sv, si = self.calibration_fit_uncertainties()
        self.calibration_info = {
            "source": "local", "calibration_sample": name,
            "velocity_calibrated": vmax, "isomer_shift": iso,
            "vmax_uncertainty": sv, "isomer_shift_uncertainty": si,
            "calibration_file_name": self.file.path.name,
            "calibration_file_path": str(self.file.path),
            # Vmax e IS dependen del patrón con que se ajustó el α-Fe.
            "sextet_pattern": getattr(self, "sextet_pattern", "normos"),
            # Sentido del eje con que se midió: se aplica a lo que se abra.
            "reverse_velocity": bool(calib_state.reverse_velocity),
            **self._calibration_isotope_mark(),
        }
        self._refresh_calib_label()
        QtWidgets.QMessageBox.information(
            self, tr("file.use_as_calibration"),
            tr("msg.use_as_calib_quick_ok",
               name=name, vmax=f"{vmax:.4f}", iso=f"{iso:.4f}")
            + (f"\n\n{calibration_note()}" if calibration_note() else ""))

    def _calibration_isotope_mark(self) -> dict:
        """Marca de isótopo de una calibración nueva (sin marca, ⁵⁷Fe)."""
        return {} if self.isotope == "Fe57" else {"isotope": self.isotope}

    def _use_as_calibration_detailed(self) -> None:
        if self.file.path is None:
            return
        from core.param_overrides import effective_calibration_specs, effective_component_specs
        _cs = effective_calibration_specs()
        _cp = effective_component_specs()
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle(tr("file.use_as_calibration"))
        form = QtWidgets.QFormLayout(dlg)
        e_name = QtWidgets.QLineEdit(self.file.path.stem)
        calib_state = self.calib.to_view_state()
        comp_state = self.components_panels[0].to_view_state()
        e_vmax = QtWidgets.QDoubleSpinBox()
        e_vmax.setRange(_cs["vmax"].lo, _cs["vmax"].hi)
        e_vmax.setDecimals(_cs["vmax"].decimals)
        e_vmax.setValue(float(calib_state.vmax))
        e_iso = QtWidgets.QDoubleSpinBox()
        e_iso.setRange(_cp["delta"].lo, _cp["delta"].hi)
        e_iso.setDecimals(_cp["delta"].decimals)
        e_iso.setValue(float(comp_state.value("delta")))
        from gui.instrument_manager import sigma_spin, sigma_value
        sv, si = self.calibration_fit_uncertainties()
        s_vmax, s_iso = sigma_spin(sv), sigma_spin(si)
        form.addRow(tr("label.calib_sample_name"), e_name)
        for label, spin, sig in ((tr("label.calib_vmax"), e_vmax, s_vmax),
                                 (tr("label.calib_is"), e_iso, s_iso)):
            row = QtWidgets.QHBoxLayout()
            row.addWidget(spin, stretch=1)
            row.addWidget(sig)
            form.addRow(label, row)
        bb = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        if calibration_note():
            note = QtWidgets.QLabel(calibration_note())
            note.setWordWrap(True)
            form.addRow(note)
        bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
        form.addRow(bb)
        if dlg.exec() != QtWidgets.QDialog.Accepted:
            return
        self.calibration_info = {
            "source": "local",
            "calibration_sample": e_name.text() or self.file.path.stem,
            "velocity_calibrated": float(e_vmax.value()),
            "isomer_shift": float(e_iso.value()),
            "vmax_uncertainty": sigma_value(s_vmax),
            "isomer_shift_uncertainty": sigma_value(s_iso),
            "calibration_file_name": self.file.path.name,
            "calibration_file_path": str(self.file.path),
            "sextet_pattern": getattr(self, "sextet_pattern", "normos"),
            "reverse_velocity": bool(calib_state.reverse_velocity),
            **self._calibration_isotope_mark(),
        }
        self._refresh_calib_label()

    # ── Calibración fija: aplicación al cargar datos ──────────────────────
    def _calibration_scale(self) -> float:
        """Factor que lleva la Vmax (y el IS) de la calibración al patrón activo."""
        from core.constants import convert_vmax
        from core.spectrum_loading import calibration_pattern
        origen = calibration_pattern(self.calibration_info)
        if origen is None:
            return 1.0
        return convert_vmax(1.0, origen, getattr(self, "sextet_pattern", "normos"))

    def _fixed_calibration_vmax(self) -> float | None:
        """Vmax de la calibración fijada en el patrón activo (o ``None``).

        Si la calibración se hizo con otro patrón, se convierte: es la Vmax
        que da 33.0 T al mismo α-Fe con el patrón activo.
        """
        from core.spectrum_loading import calibration_vmax
        return calibration_vmax(self.calibration_info,
                                getattr(self, "sextet_pattern", "normos"), self.isotope)

    def _reapply_fixed_calibration(self) -> None:
        """Vuelve a imponer la Vmax de la calibración fijada (p. ej. al cambiar
        de patrón del sextete, que cambia la Vmax equivalente)."""
        vmax = self._fixed_calibration_vmax()
        if vmax is None or getattr(self.file, "path", None) is None:
            return
        if hasattr(self, "calib") and hasattr(self.calib, "vmax"):
            self.calib.vmax.set_value(float(vmax))
        self._refresh_calib_label()
        # set_value no emite señal: el eje de los datos y el gráfico se
        # rehacen aquí con la Vmax nueva.
        self._refresh_plot()

    def _set_vmax_quiet(self, vmax: float) -> None:
        """Fija el control de Vmax sin disparar refolds intermedios."""
        if not (hasattr(self, "calib") and hasattr(self.calib, "vmax")):
            return
        prev = bool(getattr(self, "_building", False))
        self._building = True
        try:
            self.calib.vmax.set_value(float(vmax))
        finally:
            self._building = prev

    def _apply_calibration_on_load(self, opened) -> None:
        """Aplica al cargar la prioridad entre calibraciones
        (:func:`core.spectrum_loading.calibration_after_load`) e impone su Vmax.

        Un fichero con eje de velocidad propio sustituye la calibración fijada
        (y se avisa si cambia la Vmax); unas cuentas usan la del equipo, si la
        hay, o la fijada.
        """
        from core.spectrum_loading import calibration_after_load
        before = self._fixed_calibration_vmax()
        previous = self.calibration_info
        panel_vmax = (float(self.calib.to_view_state().vmax)
                      if hasattr(self, "calib") else None)
        info = calibration_after_load(previous, opened, panel_vmax)
        if opened.has_velocity_axis:
            new = opened.file_vmax
            if before is not None and abs(before - new) > 1e-9:
                # Se muestra al terminar la carga, junto al resto de avisos.
                name = opened.path.name
                self._load_notes = getattr(self, "_load_notes", None) or []
                self._load_notes.append(
                    tr("status.calib_replaced", name=name,
                       old=f"{before:.4f}", new=f"{new:.4f}",
                       default=(f"Calibración sustituida por la del fichero "
                                f"{name}: Vmax {before:.4f} → {new:.4f} mm/s")))
        if info is not self.calibration_info:
            self.calibration_info = info
            self._refresh_calib_label()
        vmax = self._fixed_calibration_vmax()
        if (vmax is None and not opened.has_velocity_axis
                and (previous or {}).get("source") == "embedded"):
            # Tras un fichero con eje propio sin calibración detrás: vuelve
            # la Vmax que había en el panel antes de abrirlo.
            vmax = previous.get("replaced_vmax")
        if vmax is not None:
            self._set_vmax_quiet(vmax)

    def _has_own_velocity_axis(self) -> bool:
        """¿El espectro abierto trae su propio eje de velocidad (procesado)?

        Por lo leído del fichero o, si se restauró de una sesión sin el
        original (no hay lectura), porque hay datos sin cuentas por canal.
        """
        f = getattr(self, "file", None)
        imported = getattr(f, "imported", None)
        if imported is not None:
            return getattr(imported, "x_kind", None) == "velocity"
        return bool(f is not None and getattr(f, "counts", None) is None
                    and getattr(f, "y_data", None) is not None)

    def on_clear_calibration(self) -> None:
        """*Datos › Quitar calibración*: el espectro abierto queda sin calibrar
        y las cargas siguientes también (no vuelve la calibración anterior).

        Unas cuentas en bruto vuelven a la Vmax por defecto (los ficheros no
        declaran una nominal) y sin δ(α-Fe). Un fichero con eje propio no
        cambia: su eje es el suyo; solo se olvidan el δ(α-Fe) que traía de la
        calibración anterior y la calibración que volvería después.
        """
        if not self.calibration_info:
            self.statusBar().showMessage(tr("status.calib_none_to_clear"), 5000)
            return
        self.calibration_info = None
        msg = ref_tr("status.calib_cleared_axis")
        if getattr(self.file, "path", None) is not None and not self._has_own_velocity_axis():
            from core.param_overrides import effective_calibration_specs
            vmax = float(effective_calibration_specs()["vmax"].default)
            self.calib.vmax.set_value(vmax)
            msg = ref_tr("status.calib_cleared", vmax=f"{vmax:.4f}")
        self._refresh_calib_label()
        if hasattr(self, "mark_dirty") and getattr(self.file, "path", None) is not None:
            self.mark_dirty()
        self._refresh_plot()
        self.statusBar().showMessage(msg, 8000)

    def _refresh_acquisition_enabled(self) -> None:
        """Con un fichero de eje propio no se aplican forma de onda, plegado,
        sentido, Vmax ni punto de plegado (tampoco ajustarlos): se desactivan,
        con un globo que lo dice. «Ajustar Vmax» y «Ajustar punto de plegado»
        se desmarcan para que el ajuste no los use a escondidas, y vuelven
        como estaban con unas cuentas por canal."""
        calib = getattr(self, "calib", None)
        if calib is None:
            return
        own = self._has_own_velocity_axis()
        for w in (calib.drive_combo, calib.fold_combo, calib.reverse_velocity,
                  calib.vmax, calib.center, calib.fit_velocity, calib.fit_center):
            orig = w.property("_tip_cuentas")
            if orig is None:
                orig = w.toolTip()
                w.setProperty("_tip_cuentas", orig)
            w.setToolTip(tr("calib.own_axis_tip") if own else orig)
            w.setEnabled(not own)
        for cb in (calib.fit_velocity, calib.fit_center):
            # Sin señales: volver a marcar «Ajustar Vmax» no debe fijar BHF ni
            # sacar su aviso, que son para cuando lo marca el usuario.
            saved = cb.property("_checked_cuentas")
            blocked = cb.blockSignals(True)
            if own:
                if saved is None:
                    cb.setProperty("_checked_cuentas", cb.isChecked())
                cb.setChecked(False)
            elif saved is not None:
                cb.setChecked(bool(saved))
                cb.setProperty("_checked_cuentas", None)
            cb.blockSignals(blocked)
        if not own:
            calib._refresh_fold_widgets()

    def _release_calibration(self) -> None:
        """Libera la calibración fijada (deja de aplicarse a cargas futuras)."""
        self.calibration_info = None
        self._refresh_calib_label()
        try:
            self.statusBar().showMessage(
                tr("status.calib_released", default="Calibración liberada."), 4000)
        except Exception:
            pass

    @staticmethod
    def _instrument_calib_text(info: dict) -> str:
        """«Equipo X: calibración del … (por qué esa)» para la etiqueta."""
        rule = info.get("calibration_rule") or "date"
        name, cal = info.get("instrument", ""), info.get("calibration_date", "")
        if rule == "latest":
            return tr("instr.label_latest", name=name, cal=cal,
                      default="Equipo {name}: calibración del {cal} (la más reciente)")
        if rule == "manual":
            return tr("instr.label_manual", name=name, cal=cal,
                      default="Equipo {name}: calibración del {cal} (elegida a mano)")
        key = {"file": "instr.label_file_date", "name": "instr.label_name_date"}.get(
            info.get("measurement_date_source"), "instr.label")
        return tr(key, name=name, cal=cal, measured=info.get("measurement_date") or "",
                  default=("Equipo {name}: calibración del {cal} (medida {measured})"
                           if key == "instr.label" else
                           "Equipo {name}: calibración del {cal} (medida {measured}, "
                           "fecha del fichero)"))

    def _refresh_calib_label(self) -> None:
        if not self.calibration_info:
            loaded = getattr(getattr(self, "file", None), "path", None) is not None
            self.calib_label.setText(
                tr("calib.none_label") if loaded and not self._has_own_velocity_axis() else "")
            return
        info = self.calibration_info
        code = str(info.get("source") or "local")
        if code == "embedded":
            # Fichero procesado: su eje manda; se dice, y de dónde sale el
            # δ(α-Fe) si se arrastró de la calibración anterior.
            txt = tr("calib.embedded_label", name=info.get("calibration_file_name")
                     or info.get("calibration_sample", ""))
            iso_ref = self.calibration_iso_ref()
            if iso_ref is not None:
                prev = info.get("replaced_calibration") or {}
                origen = (prev.get("calibration_file_name") or prev.get("calibration_sample")
                          or "—")
                txt += "<br>" + ref_tr("calib.embedded_iso", iso=f"{iso_ref:.4f}", cal=origen)
            self.calib_label.setText(txt)
            return
        src = {"local": tr("calib.src_local"), "instrument": tr("calib.src_instrument"),
               "web_api": tr("calib.src_web_api"),
               "embedded": tr("calib.src_embedded")}.get(code, code)
        # Calibración local: el nombre del fichero dice más que su raíz
        # («calibration» parecía un rótulo sin traducir).
        sample = (info.get("calibration_file_name") if code == "local" else None) \
            or info.get("calibration_sample", "")
        vmax = info.get("velocity_calibrated")
        iso = info.get("isomer_shift")
        fija = tr("label.calib_fixed", default="fija") if vmax not in (None, "") else ""
        tag = f" · <b>{fija}</b>" if fija else ""
        txt = tr("calib.label", src=src, sample=sample) + f"{tag}<br>"
        escala = self._calibration_scale()
        if vmax is not None:
            try:
                vmax_txt, vmax_ok = f"{float(vmax) * escala:.4f}", True
            except (TypeError, ValueError):
                vmax_txt, vmax_ok = str(vmax), False
            # Con su error, si la calibración lo guarda (ajuste del α-Fe,
            # equipo o web): antes solo se veía en el gestor de equipos.
            s_v = self._calibration_sigma_vmax()
            if s_v and vmax_ok:
                vmax_txt += f" ± {s_v * escala:.4f}"
            iso_ref = self.calibration_iso_ref()
            iso_txt = f"{iso_ref:.4f}" if iso_ref is not None else "—"
            s_i = self.calibration_iso_sigma() if iso_ref is not None else None
            if s_i:
                iso_txt += f" ± {s_i:.4f}"
            txt += f"Vmax = {vmax_txt} mm/s · IS = {iso_txt} mm/s"
            if info.get("source") == "instrument":
                txt += "<br>" + self._instrument_calib_text(info)
            if code in ("local", "instrument") and info.get("reverse_velocity"):
                txt += "<br>" + tr("calib.reversed")
            if abs(escala - 1.0) > 1e-12:
                txt += "<br>" + tr(
                    "calib.converted", vmax=f"{float(vmax):.4f}",
                    default=("convertida desde el patrón histórico "
                             "(Vmax original {vmax} mm/s)").format(vmax=f"{float(vmax):.4f}"))
        other = self.other_isotope_calibration()
        if other:
            txt += f"<br><span style='color:#b45309'>⚠ {other}</span>"
        self.calib_label.setText(txt)
