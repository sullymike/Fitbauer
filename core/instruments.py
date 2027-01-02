"""Equipos (espectrómetros) como perfiles: cómo se leen y preparan sus datos.

Un perfil guarda las correcciones a la lectura automática
(:class:`core.spectrum_import.ImportHints`; solo lo que el usuario fijó, no lo
detectado en un fichero concreto) y cómo se preparan sus espectros: forma de
onda, plegado y sentido del eje. No hay equipos predefinidos ni límite de
número: cada laboratorio da de alta los suyos.

Cada equipo vive en su carpeta, ``<raíz>/<equipo>/``, con su perfil
(``instrument.json``) y sus calibraciones (``calibrations.json`` y la copia de
cada espectro de calibración en ``calibrations/``). La raíz se puede compartir
(p. ej. una carpeta de red del grupo). Un equipo borrado va entero a
``<raíz>/.borrados/`` (:meth:`InstrumentLibrary.delete`).

**Elección de la calibración** (``calibration_rule`` del equipo):

- ``"date"``: a un espectro medido el día *D* le corresponde la última
  calibración del equipo con fecha ≤ *D* (la vigente cuando se midió).
- ``"latest"``: la calibración más reciente del equipo, sin mirar fechas
  (equipos cuyos ficheros no traen fecha de medida).

Además, la GUI permite elegir una calibración concreta a mano
(:meth:`InstrumentLibrary.choose_calibration` con ``record_id``).

**Reconocimiento**: un equipo puede declarar cómo reconocer sus ficheros
(``match_text``: textos de su cabecera o pie; ``match_name``: patrones del
nombre de fichero, ``*.ws5``, ``FeB*``). Dentro de cada lista basta uno; si
declara las dos, se exigen ambas. Al abrir un fichero sin elegir equipo, el que
lo reconozca **en exclusiva** se aplica solo (:meth:`InstrumentLibrary.recognize`).
"""
from __future__ import annotations

import datetime as dt
import fnmatch
import json
import re
import shutil
import unicodedata
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from core.data_io import CONFIG_DIR
from core.folding import canonical_fold_mode
from core.constants import canonical_isotope, canonical_sextet_pattern
from core.isotopes import DEFAULT_ISOTOPE
from core.spectrum_import import (
    DATE_ORDERS, ImportedSpectrum, ImportHints, read_spectrum_file, read_text,
)

#: Reglas para elegir la calibración de un espectro (ver el docstring).
CALIBRATION_RULES = ("date", "latest")

#: Raíz por defecto de la biblioteca de equipos.
DEFAULT_INSTRUMENTS_DIR = CONFIG_DIR / "instruments"
PROFILE_FILE = "instrument.json"
CALIBRATIONS_FILE = "calibrations.json"
CALIBRATIONS_DIR = "calibrations"


@dataclass
class InstrumentProfile:
    name: str
    import_hints: ImportHints = field(default_factory=ImportHints)
    drive_form: str = "triangular"
    fold_mode: str = "fold"
    reverse_velocity: bool = False
    # Cómo leer fechas numéricas ambiguas (03/04/2025) en sus ficheros.
    date_order: str = "dmy"
    notes: str = ""
    # Cómo se elige la calibración de cada espectro (CALIBRATION_RULES).
    calibration_rule: str = "date"
    # Reconocimiento automático de sus ficheros (vacías = no se reconoce).
    match_text: list[str] = field(default_factory=list)
    match_name: list[str] = field(default_factory=list)
    # Isótopo de su fuente (core.isotopes). Un espectrómetro que alterna
    # fuentes lleva un equipo por fuente: cada cambio reinicia el transductor.
    isotope: str = DEFAULT_ISOTOPE

    @property
    def recognizable(self) -> bool:
        return bool(self.match_text or self.match_name)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "import_hints": self.import_hints.to_dict(),
            "drive_form": self.drive_form,
            "fold_mode": self.fold_mode,
            "reverse_velocity": bool(self.reverse_velocity),
            "date_order": self.date_order,
            "notes": self.notes,
            "calibration_rule": self.calibration_rule,
            "match_text": list(self.match_text),
            "match_name": list(self.match_name),
            # Solo si no es ⁵⁷Fe: los perfiles de siempre no cambian.
            **({"isotope": self.isotope} if self.isotope != DEFAULT_ISOTOPE else {}),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "InstrumentProfile":
        drive = str(data.get("drive_form", "triangular"))
        return cls(
            name=str(data["name"]),
            import_hints=ImportHints.from_dict(data.get("import_hints")),
            drive_form=drive if drive in ("triangular", "sine") else "triangular",
            fold_mode=canonical_fold_mode(data.get("fold_mode")),
            reverse_velocity=bool(data.get("reverse_velocity", False)),
            date_order=(data.get("date_order") if data.get("date_order") in DATE_ORDERS
                        else "dmy"),
            notes=str(data.get("notes", "")),
            calibration_rule=(data.get("calibration_rule")
                              if data.get("calibration_rule") in CALIBRATION_RULES else "date"),
            match_text=_str_list(data.get("match_text")),
            match_name=_str_list(data.get("match_name")),
            isotope=canonical_isotope(data.get("isotope")),
        )


def _str_list(value) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    return [str(v).strip() for v in value if str(v).strip()]


def split_patterns(text: str) -> list[str]:
    """``"FeB-1; *.ws5"`` → ``["FeB-1", "*.ws5"]`` (separador ``;``)."""
    return [t.strip() for t in str(text).split(";") if t.strip()]


def recognition_text(path: str | Path,
                     spectrum: ImportedSpectrum | None = None) -> list[str]:
    """Líneas de cabecera y pie de un fichero, donde se busca ``match_text``.

    Si el lector no encuentra datos, las primeras líneas del texto.
    """
    if spectrum is None:
        try:
            spectrum = read_spectrum_file(path)
        except (OSError, ValueError):
            try:
                return read_text(path).splitlines()[:100]
            except OSError:
                return []
    return list(spectrum.header) + list(spectrum.footer)


def profile_matches(profile: InstrumentProfile, file_name: str,
                    lines: list[str]) -> bool:
    """¿Reconoce ``profile`` el fichero? Sin criterios, nunca."""
    if not profile.recognizable:
        return False
    if profile.match_name:
        name = file_name.casefold()
        if not any(fnmatch.fnmatchcase(name, pat.casefold()) for pat in profile.match_name):
            return False
    if profile.match_text:
        text = "\n".join(lines).casefold()
        if not any(pat.casefold() in text for pat in profile.match_text):
            return False
    return True


@dataclass
class CalibrationRecord:
    """Una calibración de velocidad del equipo, vigente desde ``date``.

    ``vmax`` es la Vmax ajustada con el patrón ``sextet_pattern`` (la GUI la
    convierte al patrón activo). ``file_name`` es la copia del espectro de
    calibración dentro de la carpeta del equipo, si se guardó.
    """
    date: dt.date
    vmax: float
    sextet_pattern: str = "normos"
    isomer_shift: float | None = None
    #: Incertidumbres 1σ (del ajuste del α-Fe); ``None`` = no constan.
    vmax_uncertainty: float | None = None
    isomer_shift_uncertainty: float | None = None
    sample: str = ""
    file_name: str | None = None
    notes: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    #: Isótopo con cuya fuente se midió; ``""`` = el del equipo, que se
    #: anota al guardarla (:meth:`InstrumentLibrary.add_calibration`).
    isotope: str = ""

    def to_dict(self) -> dict:
        return {"id": self.id, "date": self.date.isoformat(), "vmax": float(self.vmax),
                "sextet_pattern": self.sextet_pattern, "isomer_shift": self.isomer_shift,
                "vmax_uncertainty": self.vmax_uncertainty,
                "isomer_shift_uncertainty": self.isomer_shift_uncertainty,
                "sample": self.sample, "file_name": self.file_name, "notes": self.notes,
                **({"isotope": self.isotope}
                   if self.isotope not in ("", DEFAULT_ISOTOPE) else {})}

    @classmethod
    def from_dict(cls, data: dict) -> "CalibrationRecord":
        iso = data.get("isomer_shift")

        def _sigma(key):
            try:
                v = float(data.get(key))
            except (TypeError, ValueError):
                return None
            return v if v > 0 else None
        return cls(
            date=dt.date.fromisoformat(str(data["date"])[:10]),
            vmax=float(data["vmax"]),
            sextet_pattern=canonical_sextet_pattern(data.get("sextet_pattern") or "normos"),
            isomer_shift=None if iso in (None, "") else float(iso),
            vmax_uncertainty=_sigma("vmax_uncertainty"),
            isomer_shift_uncertainty=_sigma("isomer_shift_uncertainty"),
            sample=str(data.get("sample", "")),
            file_name=data.get("file_name") or None,
            notes=str(data.get("notes", "")),
            id=str(data.get("id") or uuid.uuid4().hex[:12]),
            isotope=canonical_isotope(data.get("isotope")),
        )


def calibration_for_date(records: list[CalibrationRecord],
                         date: dt.date) -> CalibrationRecord | None:
    """La calibración vigente el día ``date``: la última con fecha ≤ ``date``.

    A igual fecha gana la añadida después. ``None`` si todas son posteriores.
    """
    valid = [(r.date, i, r) for i, r in enumerate(records) if r.date <= date]
    return max(valid, key=lambda t: (t[0], t[1]))[2] if valid else None


def latest_calibration(records: list[CalibrationRecord]) -> CalibrationRecord | None:
    """La calibración más reciente (a igual fecha, la añadida después)."""
    if not records:
        return None
    return max(enumerate(records), key=lambda t: (t[1].date, t[0]))[1]


@dataclass
class CalibrationChoice:
    """Calibración elegida para un espectro y por qué.

    ``rule``: ``"date"``, ``"latest"`` o ``"manual"``. ``date``/``origin`` son
    la fecha de medida y de dónde salió (``"header"``/``"name"``/``"file"``); pueden
    faltar sin que eso impida elegir con ``"latest"`` o ``"manual"``.
    """
    record: CalibrationRecord | None
    date: dt.date | None = None
    origin: str | None = None
    rule: str = "date"


def instrument_slug(name: str) -> str:
    """Nombre de carpeta seguro y estable para un equipo."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_").lower()
    return slug or "equipo"


#: Subcarpeta de la raíz donde van los equipos borrados.
TRASH_DIR = ".borrados"


class InstrumentLibrary:
    """Equipos guardados bajo una carpeta raíz (uno por subcarpeta)."""

    def __init__(self, root: str | Path | None = None):
        self.root = Path(root) if root is not None else DEFAULT_INSTRUMENTS_DIR

    def _folder(self, name: str) -> Path:
        return self.root / instrument_slug(name)

    def list(self) -> list[InstrumentProfile]:
        out = []
        if self.root.is_dir():
            for path in sorted(self.root.glob(f"*/{PROFILE_FILE}")):
                try:
                    out.append(InstrumentProfile.from_dict(
                        json.loads(path.read_text(encoding="utf-8"))))
                except (OSError, ValueError, KeyError, TypeError):
                    continue        # un perfil roto no tumba la lista
        return sorted(out, key=lambda p: p.name.casefold())

    def names(self) -> list[str]:
        return [p.name for p in self.list()]

    def get(self, name: str) -> InstrumentProfile | None:
        path = self._folder(name) / PROFILE_FILE
        if not path.is_file():
            return None
        profile = InstrumentProfile.from_dict(json.loads(path.read_text(encoding="utf-8")))
        return profile if profile.name == name else None

    def recognize(self, path: str | Path,
                  spectrum: ImportedSpectrum | None = None) -> list[InstrumentProfile]:
        """Equipos que reconocen el fichero (vacía si ninguno declara criterios).

        Solo debe aplicarse automáticamente si hay **uno**: con varios, el
        usuario elige (los criterios se solapan).
        """
        profiles = [p for p in self.list() if p.recognizable]
        if not profiles:
            return []
        lines = recognition_text(path, spectrum)
        name = Path(path).name
        return [p for p in profiles if profile_matches(p, name, lines)]

    def save(self, profile: InstrumentProfile) -> Path:
        """Guarda (o sustituye) el equipo; escritura atómica."""
        if not profile.name.strip():
            raise ValueError("instrument name is empty")
        folder = self._folder(profile.name)
        path = folder / PROFILE_FILE
        if path.is_file():
            old = json.loads(path.read_text(encoding="utf-8")).get("name")
            if old != profile.name:
                # Dos nombres que dan la misma carpeta («Equipo 1» / «equipo-1»).
                raise ValueError(f"'{profile.name}' clashes with existing '{old}'")
        folder.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(profile.to_dict(), ensure_ascii=False, indent=2),
                       encoding="utf-8")
        tmp.replace(path)
        return path

    # ── Calibraciones ─────────────────────────────────────────────────────
    def calibrations_folder(self, name: str) -> Path:
        return self._folder(name) / CALIBRATIONS_DIR

    def calibrations(self, name: str) -> list[CalibrationRecord]:
        """Calibraciones del equipo, de la más antigua a la más reciente."""
        path = self._folder(name) / CALIBRATIONS_FILE
        if not path.is_file():
            return []
        out = []
        for item in json.loads(path.read_text(encoding="utf-8")):
            try:
                out.append(CalibrationRecord.from_dict(item))
            except (KeyError, TypeError, ValueError):
                continue
        return sorted(out, key=lambda r: r.date)

    def usable_calibrations(self, name: str) -> list[CalibrationRecord]:
        """Las del isótopo del equipo: las únicas que se pueden aplicar."""
        profile = self.get(name)
        if profile is None:
            return []
        return [r for r in self.calibrations(name) if r.isotope == profile.isotope]

    def _write_calibrations(self, name: str, records: list[CalibrationRecord]) -> None:
        path = self._folder(name) / CALIBRATIONS_FILE
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps([r.to_dict() for r in records], ensure_ascii=False,
                                  indent=2), encoding="utf-8")
        tmp.replace(path)

    def add_calibration(self, name: str, record: CalibrationRecord,
                        source_file: str | Path | None = None) -> CalibrationRecord:
        """Añade una calibración; si se da ``source_file``, guarda una copia."""
        profile = self.get(name)
        if profile is None:
            raise KeyError(name)
        record.isotope = canonical_isotope(record.isotope or profile.isotope)
        if source_file is not None:
            src = Path(source_file)
            folder = self.calibrations_folder(name)
            folder.mkdir(parents=True, exist_ok=True)
            dest = folder / f"{record.date.isoformat()}_{record.id}_{src.name}"
            shutil.copy2(src, dest)
            record.file_name = dest.name
        records = self.calibrations(name)
        records.append(record)
        self._write_calibrations(name, records)
        return record

    def update_calibration(self, name: str, record: CalibrationRecord) -> bool:
        """Sustituye la calibración del mismo ``id`` (conserva su copia del
        espectro: ``file_name`` no se toca)."""
        records = self.calibrations(name)
        for i, r in enumerate(records):
            if r.id == record.id:
                record.file_name = r.file_name
                record.isotope = record.isotope or r.isotope
                records[i] = record
                self._write_calibrations(name, records)
                return True
        return False

    def remove_calibration(self, name: str, record_id: str) -> bool:
        records = self.calibrations(name)
        keep = [r for r in records if r.id != record_id]
        if len(keep) == len(records):
            return False
        gone = next(r for r in records if r.id == record_id)
        if gone.file_name:
            (self.calibrations_folder(name) / gone.file_name).unlink(missing_ok=True)
        self._write_calibrations(name, keep)
        return True

    def calibration_file(self, name: str, record: CalibrationRecord) -> Path | None:
        if not record.file_name:
            return None
        path = self.calibrations_folder(name) / record.file_name
        return path if path.is_file() else None

    def calibration_for(self, name: str, date: dt.date) -> CalibrationRecord | None:
        return calibration_for_date(self.usable_calibrations(name), date)

    def choose_calibration(self, name: str, spectrum: ImportedSpectrum | None = None,
                           path: str | Path | None = None, *,
                           record_id: str | None = None) -> CalibrationChoice:
        """Calibración que corresponde a un espectro de ``name``.

        Con ``record_id``, esa calibración (elegida a mano). Si no, la regla
        del equipo: ``"latest"`` o ``"date"`` (fecha de medida del fichero:
        cabecera/pie o, si no hay, fecha del fichero).

        Solo cuentan las calibraciones del isótopo del equipo, tampoco a mano:
        una de α-Fe no vale para ¹¹⁹Sn (otra fuente, y cambiarla obliga a
        parar el transductor).
        """
        from core.spectrum_import import measurement_date
        profile = self.get(name)
        if profile is None:
            return CalibrationChoice(None)
        date = origin = None
        if spectrum is not None:
            date, origin = measurement_date(spectrum, path, profile.date_order)
        records = self.usable_calibrations(name)
        if record_id:
            record = next((r for r in records if r.id == record_id), None)
            return CalibrationChoice(record, date, origin, "manual")
        if profile.calibration_rule == "latest":
            return CalibrationChoice(latest_calibration(records), date, origin, "latest")
        record = calibration_for_date(records, date) if date is not None else None
        return CalibrationChoice(record, date, origin, "date")

    def calibration_info(self, name: str, choice: CalibrationChoice) -> dict | None:
        """``calibration_info`` de sesión para la calibración elegida de ``name``
        (``None`` si no hay ninguna). Fuente única para la GUI y la sesión
        sin GUI: así ambas guardan lo mismo."""
        record, date = choice.record, choice.date
        if record is None:
            return None
        cal_file = self.calibration_file(name, record)
        try:
            profile = self.get(name)
        except (OSError, ValueError, KeyError):
            profile = None
        info = {
            "source": "instrument",
            "instrument": name,
            "calibration_sample": record.sample or record.date.isoformat(),
            "velocity_calibrated": float(record.vmax),
            "isomer_shift": record.isomer_shift,
            "vmax_uncertainty": record.vmax_uncertainty,
            "isomer_shift_uncertainty": record.isomer_shift_uncertainty,
            "sextet_pattern": record.sextet_pattern,
            **({"isotope": record.isotope}
               if record.isotope not in ("", DEFAULT_ISOTOPE) else {}),
            "calibration_id": record.id,
            "calibration_date": record.date.isoformat(),
            "calibration_rule": choice.rule,
            "measurement_date": date.isoformat() if date else None,
            "measurement_date_source": choice.origin,
            "calibration_file_name": record.file_name,
            "calibration_file_path": str(cal_file) if cal_file else None,
        }
        if profile is not None:
            # Sentido del eje del equipo: como en una calibración local, se
            # aplica a lo que se abra después con esta calibración fijada.
            info["reverse_velocity"] = bool(profile.reverse_velocity)
        return info

    @property
    def trash_folder(self) -> Path:
        """Papelera de equipos borrados (no se lista como equipo)."""
        return self.root / TRASH_DIR

    def delete(self, name: str) -> Path | None:
        """Borra el equipo ENTERO (perfil y calibraciones) moviendo su carpeta
        a la papelera, ``<raíz>/.borrados/<carpeta>-<fecha y hora>``, por si
        fue un error. Devuelve dónde quedó, o ``None`` si no existía.

        Antes solo se borraba el perfil y las calibraciones se quedaban,
        invisibles, en la carpeta: un equipo nuevo con el mismo nombre las
        heredaba sin avisar.
        """
        folder = self._folder(name)
        if self.get(name) is None:
            return None
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = self.trash_folder / f"{folder.name}-{stamp}"
        n = 2
        while dest.exists():
            dest = self.trash_folder / f"{folder.name}-{stamp}-{n}"
            n += 1
        self.trash_folder.mkdir(parents=True, exist_ok=True)
        shutil.move(str(folder), str(dest))
        return dest


# ═══════════════════════════════════════════════════════════════════════════
# Exportar e importar equipos (para llevarlos a otro ordenador o compartirlos)
# ═══════════════════════════════════════════════════════════════════════════
#: Fichero índice dentro del ZIP; su presencia identifica un paquete de equipos.
BUNDLE_MANIFEST = "fitbauer_instruments.json"
BUNDLE_FORMAT = "fitbauer-instruments"
BUNDLE_VERSION = 1
#: Tope por fichero al leer un paquete (los espectros ocupan kB; protege de
#: ZIP malformados o «bombas» de compresión).
BUNDLE_MAX_MEMBER = 50 * 1024 * 1024


@dataclass
class BundleInstrument:
    """Un equipo leído de un paquete, comparado con la biblioteca local.

    ``status``: ``"new"`` (no existe), ``"same"`` (existe con el mismo perfil)
    o ``"different"`` (existe con otro perfil: por defecto se conserva el
    local). ``new_records`` son las calibraciones que la biblioteca aún no
    tiene (mismo ``id``, o misma fecha, Vmax y patrón = ya está).
    """
    profile: InstrumentProfile
    records: list[CalibrationRecord]
    files: dict[str, bytes]
    status: str = "new"
    new_records: list[CalibrationRecord] = field(default_factory=list)
    error: str | None = None

    @property
    def duplicate_records(self) -> int:
        return len(self.records) - len(self.new_records)


@dataclass
class BundleImportReport:
    """Qué hizo :func:`import_instrument_bundle`, para enseñarlo."""
    created: list[str] = field(default_factory=list)
    profiles_replaced: list[str] = field(default_factory=list)
    profiles_kept: list[str] = field(default_factory=list)
    calibrations_added: dict[str, int] = field(default_factory=dict)
    calibrations_skipped: dict[str, int] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


def _safe_file_name(name: str | None) -> str | None:
    """Nombre de fichero de calibración sin rutas (nada de ``../``)."""
    if not name:
        return None
    base = Path(str(name).replace("\\", "/")).name
    return base if base not in ("", ".", "..") else None


def _same_calibration(a: CalibrationRecord, b: CalibrationRecord) -> bool:
    return a.id == b.id or (a.date == b.date
                            and (a.isotope or DEFAULT_ISOTOPE) == (b.isotope or DEFAULT_ISOTOPE)
                            and a.sextet_pattern == b.sextet_pattern
                            and abs(float(a.vmax) - float(b.vmax)) < 1e-6)


def export_instruments(library: InstrumentLibrary, names: list[str],
                       dest: str | Path) -> Path:
    """Escribe ``names`` (perfil, calibraciones y sus espectros) en un ZIP.

    El ZIP lleva un índice (:data:`BUNDLE_MANIFEST`) y una carpeta por equipo
    con la misma estructura que la biblioteca, así que también se puede
    descomprimir a mano en la carpeta de equipos.
    """
    import zipfile
    from core.constants import APP_VERSION
    dest = Path(dest)
    entries = []
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in names:
            profile = library.get(name)
            if profile is None:
                raise KeyError(name)
            slug = instrument_slug(name)
            records = library.calibrations(name)
            zf.writestr(f"{slug}/{PROFILE_FILE}",
                        json.dumps(profile.to_dict(), ensure_ascii=False, indent=2))
            zf.writestr(f"{slug}/{CALIBRATIONS_FILE}",
                        json.dumps([r.to_dict() for r in records], ensure_ascii=False,
                                   indent=2))
            for r in records:
                path = library.calibration_file(name, r)
                if path is not None:
                    zf.write(path, f"{slug}/{CALIBRATIONS_DIR}/{path.name}")
            entries.append({"name": name, "folder": slug, "calibrations": len(records)})
        zf.writestr(BUNDLE_MANIFEST, json.dumps(
            {"format": BUNDLE_FORMAT, "version": BUNDLE_VERSION, "app_version": APP_VERSION,
             "exported": dt.datetime.now().isoformat(timespec="seconds"),
             "instruments": entries}, ensure_ascii=False, indent=2))
    return dest


def is_instrument_bundle(path: str | Path) -> bool:
    """Si ``path`` es un ZIP de equipos exportado por Fitbauer."""
    import zipfile
    try:
        if not zipfile.is_zipfile(path):
            return False
        with zipfile.ZipFile(path) as zf:
            data = json.loads(zf.read(BUNDLE_MANIFEST).decode("utf-8"))
        return data.get("format") == BUNDLE_FORMAT
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return False


def read_instrument_bundle(path: str | Path,
                           library: InstrumentLibrary | None = None) -> list[BundleInstrument]:
    """Lee un paquete de equipos sin tocar nada y lo compara con ``library``.

    Solo se leen los ficheros que el índice y cada ``calibrations.json``
    nombran (sin rutas), así que un ZIP manipulado no puede escribir fuera
    de la carpeta de equipos.
    """
    import zipfile
    out: list[BundleInstrument] = []
    with zipfile.ZipFile(path) as zf:
        def _read(member: str) -> bytes:
            info = zf.getinfo(member)
            if info.file_size > BUNDLE_MAX_MEMBER:
                raise ValueError(f"{member}: too large")
            return zf.read(member)

        manifest = json.loads(_read(BUNDLE_MANIFEST).decode("utf-8"))
        if manifest.get("format") != BUNDLE_FORMAT:
            raise ValueError("not a Fitbauer instrument bundle")
        for entry in manifest.get("instruments", []):
            folder = _safe_file_name(entry.get("folder")) or ""
            try:
                profile = InstrumentProfile.from_dict(json.loads(
                    _read(f"{folder}/{PROFILE_FILE}").decode("utf-8")))
                try:
                    raw = json.loads(_read(f"{folder}/{CALIBRATIONS_FILE}").decode("utf-8"))
                except KeyError:
                    raw = []
                records, files = [], {}
                for item in raw:
                    rec = CalibrationRecord.from_dict(item)
                    rec.file_name = _safe_file_name(rec.file_name)
                    if rec.file_name:
                        try:
                            files[rec.file_name] = _read(
                                f"{folder}/{CALIBRATIONS_DIR}/{rec.file_name}")
                        except KeyError:
                            rec.file_name = None    # el índice la nombra pero no viene
                    records.append(rec)
                item = BundleInstrument(profile, sorted(records, key=lambda r: r.date), files)
            except (KeyError, TypeError, ValueError) as exc:
                bad = InstrumentProfile(name=str(entry.get("name") or folder or "?"))
                out.append(BundleInstrument(bad, [], {}, status="error", error=str(exc)))
                continue
            local = library.get(profile.name) if library is not None else None
            if local is None:
                item.status, item.new_records = "new", list(item.records)
            else:
                item.status = "same" if local.to_dict() == profile.to_dict() else "different"
                have = library.calibrations(profile.name)
                item.new_records = [r for r in item.records
                                    if not any(_same_calibration(r, h) for h in have)]
            out.append(item)
    return out


def import_instrument_bundle(library: InstrumentLibrary, items: list[BundleInstrument], *,
                             replace_profiles: bool = False) -> BundleImportReport:
    """Añade a ``library`` lo que traen ``items`` (de :func:`read_instrument_bundle`).

    Nunca borra ni sobrescribe calibraciones: añade las que faltan. Un equipo
    que ya existe conserva su perfil salvo ``replace_profiles``.
    """
    report = BundleImportReport()
    for item in items:
        name = item.profile.name
        if item.status == "error":
            report.errors[name] = item.error or "?"
            continue
        try:
            local = library.get(name)
            if local is None:
                library.save(item.profile)
                report.created.append(name)
            elif item.status == "different":
                if replace_profiles:
                    library.save(item.profile)
                    report.profiles_replaced.append(name)
                else:
                    report.profiles_kept.append(name)
            have = library.calibrations(name)
            added = 0
            for rec in item.records:
                if any(_same_calibration(rec, h) for h in have):
                    continue
                data = item.files.get(rec.file_name or "")
                if data is not None:
                    folder = library.calibrations_folder(name)
                    folder.mkdir(parents=True, exist_ok=True)
                    dest = folder / rec.file_name
                    if dest.exists():
                        dest = folder / f"{rec.id}_{rec.file_name}"
                        rec.file_name = dest.name
                    dest.write_bytes(data)
                else:
                    rec.file_name = None
                have.append(rec)
                added += 1
            library._write_calibrations(name, have)
            report.calibrations_added[name] = added
            report.calibrations_skipped[name] = len(item.records) - added
        except (OSError, ValueError) as exc:
            report.errors[name] = str(exc)
    return report
