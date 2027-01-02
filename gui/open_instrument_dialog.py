"""Al abrir un espectro (Cargar, arrastrar, recientes): ¿con qué equipo y
calibración?

Sin esta ventana, el equipo que reconoce el fichero en exclusiva se aplicaba
sin preguntar y, si no lo reconocía ninguno (o varios), se abría sin equipo.
Aquí se ve qué se va a aplicar (calibración, forma de onda, plegado y
sentido) y se puede cambiar. Se puede dejar de preguntar desde la propia
ventana o en *Datos › Preguntar equipo y calibración al abrir*.
"""
from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtWidgets

from core.folding import FOLD_MODES
from core.instruments import InstrumentLibrary, InstrumentProfile
from core.spectrum_import import read_spectrum_file
from mossbauer_i18n import tr


def _profile_text(profile: InstrumentProfile) -> str:
    drive = tr("drive.sine" if profile.drive_form == "sine" else "drive.triangular")
    fold = tr(f"fold.{profile.fold_mode}", default=profile.fold_mode) \
        if profile.fold_mode in FOLD_MODES else profile.fold_mode
    sense = tr("openinstr.reversed" if profile.reverse_velocity else "openinstr.forward")
    return tr("openinstr.preparation", drive=drive, fold=fold, sense=sense)


class OpenInstrumentDialog(QtWidgets.QDialog):
    """Elige equipo y calibración para abrir ``path``; ``recognized`` son los
    equipos que lo reconocen (el único se propone)."""

    def __init__(self, parent, path: Path, library: InstrumentLibrary,
                 recognized: list[InstrumentProfile]):
        super().__init__(parent)
        self.path = Path(path)
        self.library = library
        self._spectrum = None
        self._read = None          # lectura del fichero con el equipo elegido
        self.setWindowTitle(tr("openinstr.title"))
        lay = QtWidgets.QVBoxLayout(self)
        names = [p.name for p in recognized]
        if len(names) == 1:
            head = tr("openinstr.recognized_one", file=self.path.name, name=names[0])
        elif names:
            head = tr("openinstr.recognized_many", file=self.path.name,
                      names=", ".join(names))
        else:
            head = tr("openinstr.recognized_none", file=self.path.name)
        label = QtWidgets.QLabel(head)
        label.setWordWrap(True)
        lay.addWidget(label)

        form = QtWidgets.QFormLayout()
        # Que los campos ocupen el ancho (los desplegables salían estrechos
        # y cortaban el nombre del equipo y la calibración).
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.instrument_combo = QtWidgets.QComboBox()
        self.instrument_combo.addItem(tr("openinstr.no_instrument"), None)
        # Los que lo reconocen, primero.
        others = [n for n in library.names() if n not in names]
        for n in names + others:
            mark = " ✓" if n in names else ""
            self.instrument_combo.addItem(n + mark, n)
        if len(names) == 1:
            self.instrument_combo.setCurrentIndex(1)
        form.addRow(tr("openinstr.instrument"), self.instrument_combo)
        self.calibration_combo = QtWidgets.QComboBox()
        for combo in (self.instrument_combo, self.calibration_combo):
            combo.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToContents)
            combo.setMinimumWidth(360)
            combo.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding,
                                QtWidgets.QSizePolicy.Policy.Fixed)
            # Altura mínima explícita: en algún escritorio los desplegables
            # salían como una línea fina mientras no había equipo elegido.
            combo.setMinimumHeight(max(combo.sizeHint().height(),
                                       combo.fontMetrics().height() + 12))
        # Sin equipo, la calibración está vacía: que diga por qué.
        self.calibration_combo.setPlaceholderText(tr("openinstr.choose_instrument_first"))
        form.addRow(tr("openinstr.calibration"), self.calibration_combo)
        lay.addLayout(form)
        self.summary = QtWidgets.QLabel()
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(QtCore.Qt.TextFormat.RichText)
        lay.addWidget(self.summary)

        self.ask_check = QtWidgets.QCheckBox(tr("openinstr.ask"))
        self.ask_check.setChecked(True)
        self.ask_check.setToolTip(tr("openinstr.ask_tip"))
        lay.addWidget(self.ask_check)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Open
            | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.instrument_combo.currentIndexChanged.connect(self._reload)
        self.calibration_combo.currentIndexChanged.connect(lambda *_: self._refresh_summary())
        self._reload()
        self.setMinimumWidth(520)

    # ── Lo elegido ───────────────────────────────────────────────────────
    def instrument_name(self) -> str | None:
        return self.instrument_combo.currentData()

    def calibration_id(self) -> str | None:
        return self.calibration_combo.currentData() if self.instrument_name() else None

    def ask_again(self) -> bool:
        return self.ask_check.isChecked()

    # ── Rellenar ─────────────────────────────────────────────────────────
    def _imported(self, profile: InstrumentProfile):
        try:
            hints = profile.import_hints if profile.import_hints.to_dict() else None
            return read_spectrum_file(self.path, hints)
        except Exception:      # noqa: BLE001 (si no se lee, se dirá al abrir)
            return None

    def _reload(self, *_):
        name = self.instrument_name()
        self.calibration_combo.blockSignals(True)
        self.calibration_combo.clear()
        if name:
            profile = self.library.get(name)
            self._read = self._imported(profile)
            choice = self.library.choose_calibration(name, self._read, self.path)
            rec = choice.record
            auto = (tr("openinstr.auto_rule", record=self._record_text(rec)) if rec
                    else tr("openinstr.auto_none"))
            self.calibration_combo.addItem(auto, None)
            for r in self.library.calibrations(name):
                self.calibration_combo.addItem(self._record_text(r), r.id)
        self.calibration_combo.blockSignals(False)
        self.calibration_combo.setEnabled(bool(name))
        self.calibration_combo.setCurrentIndex(0 if name else -1)
        self._refresh_summary()
        self.adjustSize()

    @staticmethod
    def _record_text(r) -> str:
        txt = f"{r.date.isoformat()} · Vmax {r.vmax:.4f}"
        return txt + (f" · {r.sample}" if r.sample else "")

    def _refresh_summary(self) -> None:
        name = self.instrument_name()
        if not name:
            self.summary.setText(tr("openinstr.summary_none"))
            return
        profile = self.library.get(name)
        lines = [self._calibration_text(name)] if profile else []
        lines.append(_profile_text(profile) if profile else "")
        self.summary.setText("<br>".join(l for l in lines if l))

    def _calibration_text(self, name: str) -> str:
        """La calibración que se aplicará (la de la regla o la elegida), con
        sus datos y el porqué, para comprobarla antes de abrir."""
        from gui.instrument_manager import calibration_details
        choice = self.library.choose_calibration(name, self._read, self.path,
                                                 record_id=self.calibration_id())
        if choice.record is None:
            return ""
        if choice.rule == "manual":
            why = tr("openinstr.why_manual")
        elif choice.rule == "latest":
            why = tr("openinstr.why_latest")
        else:
            why = tr({"file": "openinstr.why_date_file", "name": "openinstr.why_date_name"}
                     .get(choice.origin, "openinstr.why_date"),
                     date=choice.date.isoformat() if choice.date else "")
        return tr("openinstr.cal_details", details=calibration_details(choice.record), why=why)
