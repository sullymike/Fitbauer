"""Biblioteca de compuestos del usuario (sin GUI).

Complementa la base de referencia que trae el programa
(``data_sample/reference/mossbauer_reference.json``, minerales y óxidos) con
los compuestos propios de cada grupo. Cada **compuesto** tiene un nombre, un
color opcional (el de sus componentes en los gráficos) y **varias entradas**,
una por condición de medida: temperatura, campo aplicado, medio (sólido,
disolución congelada…) y disolvente. Cada entrada guarda el tipo de componente
y todos sus parámetros, para poder cargarla tal cual en un ajuste.

**Referencia de δ.** La base de referencia da δ respecto al α-Fe. Una entrada
guardada con una calibración que trae el δ(α-Fe) se guarda también respecto al
α-Fe (``delta_reference = "alpha_fe"``) y vale entre equipos. Sin esa
calibración se guarda respecto a la fuente (``"source"``) y se avisa: solo es
comparable con espectros de la misma fuente.

Se guarda en un único JSON (``<CONFIG_DIR>/compounds/compounds.json``) que se
puede exportar e importar (:func:`export_compounds`, :func:`read_compounds_file`,
:meth:`CompoundLibrary.merge`) para compartirla.
"""
from __future__ import annotations

import datetime as dt
import json
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from core.data_io import CONFIG_DIR

DEFAULT_COMPOUNDS_DIR = CONFIG_DIR / "compounds"
LIBRARY_FILE = "compounds.json"
#: Identifica un fichero de biblioteca (propio o exportado).
LIBRARY_FORMAT = "fitbauer-compounds"
LIBRARY_VERSION = 1
#: Medios de medida (código guardado; la GUI los traduce). "" = sin indicar.
MEDIA = ("", "solid", "frozen_solution", "solution", "other")
DELTA_REFERENCES = ("alpha_fe", "source")


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _opt_float(value) -> float | None:
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


@dataclass
class CompoundEntry:
    """Una medida de un compuesto en unas condiciones concretas."""
    kind: str
    params: dict[str, float]
    delta_reference: str = "alpha_fe"
    temperature_k: float | None = None
    field_t: float | None = None
    medium: str = ""
    solvent: str = ""
    errors: dict[str, float] = field(default_factory=dict)
    calibration: str = ""
    reference: str = ""
    notes: str = ""
    created: str = field(default_factory=lambda: dt.date.today().isoformat())
    id: str = field(default_factory=_new_id)

    @property
    def delta(self) -> float | None:
        return _opt_float(self.params.get("delta"))

    def conditions_text(self, medium_label=lambda m: m) -> str:
        """«80 K · 0.05 T · disolución congelada (THF)», lo que conste."""
        parts = []
        if self.temperature_k is not None:
            parts.append(f"{self.temperature_k:g} K")
        if self.field_t is not None:
            parts.append(f"{self.field_t:g} T")
        med = medium_label(self.medium) if self.medium else ""
        if self.solvent:
            med = f"{med} ({self.solvent})" if med else self.solvent
        if med:
            parts.append(med)
        return " · ".join(parts)

    def to_dict(self) -> dict:
        return {"id": self.id, "kind": self.kind,
                "params": {k: float(v) for k, v in self.params.items()},
                "errors": {k: float(v) for k, v in self.errors.items()},
                "delta_reference": self.delta_reference,
                "temperature_k": self.temperature_k, "field_t": self.field_t,
                "medium": self.medium, "solvent": self.solvent,
                "calibration": self.calibration, "reference": self.reference,
                "notes": self.notes, "created": self.created}

    @classmethod
    def from_dict(cls, data: dict) -> "CompoundEntry":
        params = {str(k): float(v) for k, v in dict(data.get("params") or {}).items()
                  if _opt_float(v) is not None}
        errors = {str(k): float(v) for k, v in dict(data.get("errors") or {}).items()
                  if _opt_float(v) is not None}
        ref = data.get("delta_reference")
        medium = str(data.get("medium") or "")
        return cls(
            kind=str(data["kind"]), params=params, errors=errors,
            delta_reference=ref if ref in DELTA_REFERENCES else "alpha_fe",
            temperature_k=_opt_float(data.get("temperature_k")),
            field_t=_opt_float(data.get("field_t")),
            medium=medium if medium in MEDIA else "other",
            solvent=str(data.get("solvent") or ""),
            calibration=str(data.get("calibration") or ""),
            reference=str(data.get("reference") or ""),
            notes=str(data.get("notes") or ""),
            created=str(data.get("created") or dt.date.today().isoformat()),
            id=str(data.get("id") or _new_id()))

    def same_measurement(self, other: "CompoundEntry") -> bool:
        """Misma entrada (por id) o la misma medida repetida (tipo, condiciones
        y parámetros iguales): al importar no se duplica."""
        if self.id == other.id:
            return True
        if (self.kind, self.delta_reference, self.temperature_k, self.field_t,
                self.medium, self.solvent) != (other.kind, other.delta_reference,
                                               other.temperature_k, other.field_t,
                                               other.medium, other.solvent):
            return False
        keys = set(self.params) | set(other.params)
        return all(abs(self.params.get(k, float("nan")) - other.params.get(k, float("nan")))
                   < 1e-9 for k in keys)


@dataclass
class Compound:
    """Un compuesto con sus entradas (una por condición de medida)."""
    name: str
    entries: list[CompoundEntry] = field(default_factory=list)
    color: str | None = None
    notes: str = ""
    id: str = field(default_factory=_new_id)

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "color": self.color, "notes": self.notes,
                "entries": [e.to_dict() for e in self.entries]}

    @classmethod
    def from_dict(cls, data: dict) -> "Compound":
        entries = []
        for item in data.get("entries") or []:
            try:
                entries.append(CompoundEntry.from_dict(item))
            except (KeyError, TypeError, ValueError):
                continue
        return cls(name=str(data["name"]), entries=entries,
                   color=(str(data["color"]) if data.get("color") else None),
                   notes=str(data.get("notes") or ""), id=str(data.get("id") or _new_id()))


def _document(compounds: list[Compound]) -> dict:
    from core.constants import APP_VERSION
    return {"format": LIBRARY_FORMAT, "version": LIBRARY_VERSION, "app_version": APP_VERSION,
            "compounds": [c.to_dict() for c in compounds]}


def _parse_document(data) -> list[Compound]:
    if not isinstance(data, dict) or data.get("format") != LIBRARY_FORMAT:
        raise ValueError("not a Fitbauer compound library")
    out = []
    for item in data.get("compounds") or []:
        try:
            out.append(Compound.from_dict(item))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def is_compounds_file(path: str | Path) -> bool:
    """Si ``path`` es una biblioteca de compuestos (propia o exportada)."""
    try:
        with open(path, encoding="utf-8") as fh:
            head = fh.read(4096)
        if LIBRARY_FORMAT not in head:
            return False
        _parse_document(json.loads(Path(path).read_text(encoding="utf-8")))
        return True
    except (OSError, ValueError, UnicodeDecodeError):
        return False


def read_compounds_file(path: str | Path) -> list[Compound]:
    return _parse_document(json.loads(Path(path).read_text(encoding="utf-8")))


def export_compounds(compounds: list[Compound], dest: str | Path) -> Path:
    dest = Path(dest)
    dest.write_text(json.dumps(_document(compounds), ensure_ascii=False, indent=2),
                    encoding="utf-8")
    return dest


@dataclass
class MergeReport:
    """Qué hizo :meth:`CompoundLibrary.merge` (para enseñarlo)."""
    created: list[str] = field(default_factory=list)
    entries_added: dict[str, int] = field(default_factory=dict)
    entries_skipped: dict[str, int] = field(default_factory=dict)


class CompoundLibrary:
    """La biblioteca del usuario: un JSON con todos sus compuestos."""

    def __init__(self, root: str | Path | None = None):
        self.root = Path(root) if root is not None else DEFAULT_COMPOUNDS_DIR

    @property
    def path(self) -> Path:
        return self.root / LIBRARY_FILE

    # ── Lectura y escritura ───────────────────────────────────────────────
    def list(self) -> list[Compound]:
        if not self.path.is_file():
            return []
        try:
            compounds = read_compounds_file(self.path)
        except (OSError, ValueError):
            return []
        return sorted(compounds, key=lambda c: c.name.casefold())

    def _write(self, compounds: list[Compound]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        if self.path.is_file():
            # Copia de la versión anterior, por si un cambio fue un error.
            shutil.copy2(self.path, self.path.with_suffix(".json.bak"))
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(_document(compounds), ensure_ascii=False, indent=2),
                       encoding="utf-8")
        tmp.replace(self.path)

    def get(self, compound_id: str) -> Compound | None:
        return next((c for c in self.list() if c.id == compound_id), None)

    def find(self, name: str) -> Compound | None:
        key = name.strip().casefold()
        return next((c for c in self.list() if c.name.strip().casefold() == key), None)

    # ── Cambios ───────────────────────────────────────────────────────────
    def add_entry(self, name: str, entry: CompoundEntry, *,
                  color: str | None = None) -> Compound:
        """Añade ``entry`` al compuesto ``name`` (lo crea si no existe). Con
        ``color``, fija el del compuesto."""
        if not name.strip():
            raise ValueError("compound name is empty")
        compounds = self.list()
        key = name.strip().casefold()
        comp = next((c for c in compounds if c.name.strip().casefold() == key), None)
        if comp is None:
            comp = Compound(name=name.strip())
            compounds.append(comp)
        comp.entries.append(entry)
        if color:
            comp.color = color
        self._write(compounds)
        return comp

    def update_compound(self, compound: Compound) -> None:
        """Sustituye el compuesto del mismo ``id`` (nombre, color, notas, entradas)."""
        compounds = [compound if c.id == compound.id else c for c in self.list()]
        if not any(c.id == compound.id for c in compounds):
            compounds.append(compound)
        self._write(compounds)

    def remove_entry(self, compound_id: str, entry_id: str) -> bool:
        compounds = self.list()
        for c in compounds:
            if c.id == compound_id:
                n = len(c.entries)
                c.entries = [e for e in c.entries if e.id != entry_id]
                if len(c.entries) != n:
                    self._write(compounds)
                    return True
        return False

    def remove_compound(self, compound_id: str) -> bool:
        compounds = self.list()
        keep = [c for c in compounds if c.id != compound_id]
        if len(keep) == len(compounds):
            return False
        self._write(keep)
        return True

    def merge(self, incoming: list[Compound]) -> MergeReport:
        """Añade compuestos y entradas de otra biblioteca sin borrar nada.

        Los compuestos se emparejan por nombre (sin distinguir mayúsculas); en
        uno que ya existe solo se añaden las entradas que faltan y se conservan
        su color y sus notas (si no tenía color, toma el del importado).
        """
        report = MergeReport()
        compounds = self.list()
        for inc in incoming:
            key = inc.name.strip().casefold()
            local = next((c for c in compounds if c.name.strip().casefold() == key), None)
            if local is None:
                compounds.append(Compound.from_dict(inc.to_dict()))
                report.created.append(inc.name)
                report.entries_added[inc.name] = len(inc.entries)
                report.entries_skipped[inc.name] = 0
                continue
            added = 0
            for e in inc.entries:
                if any(e.same_measurement(h) for h in local.entries):
                    continue
                local.entries.append(CompoundEntry.from_dict(e.to_dict()))
                added += 1
            if not local.color and inc.color:
                local.color = inc.color
            report.entries_added[local.name] = added
            report.entries_skipped[local.name] = len(inc.entries) - added
        self._write(compounds)
        return report

    # ── Para la identificación de fases ───────────────────────────────────
    def reference_entries(self, delta_offset: float = 0.0,
                          medium_label=lambda m: m) -> tuple[dict, ...]:
        """Las entradas con el formato de la base de referencia de
        :mod:`core.phase_id` (δ respecto al α-Fe), marcadas ``source="user"``.

        Una entrada guardada respecto a la fuente se pasa al α-Fe con el
        ``delta_offset`` (δ(α-Fe) de la calibración) del espectro activo: así
        se compara con el δ del panel tal cual, que es lo único que tiene
        sentido sin calibración.
        """
        out = []
        for comp in self.list():
            for e in comp.entries:
                delta = e.delta
                if delta is None:
                    continue
                is_alpha = delta - (delta_offset if e.delta_reference == "source" else 0.0)
                out.append({
                    "sample": comp.name, "class": "", "oxidation_state": "",
                    "T_K": e.temperature_k, "IS_mm_s": is_alpha,
                    "QS_mm_s": e.params.get("quad") if e.kind != "Singlete" else None,
                    "Bhf_T": e.params.get("bhf") if e.kind == "Sextete" else None,
                    "site": None, "site_total": None,
                    "reference": e.reference, "reference_url": "",
                    "source": "user", "kind": e.kind, "compound_id": comp.id,
                    "entry_id": e.id, "color": comp.color,
                    "conditions": e.conditions_text(medium_label),
                    "delta_reference": e.delta_reference,
                })
        return tuple(out)
