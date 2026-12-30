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

**Varios sitios.** Una entrada puede tener más de un sitio (la magnetita: A y
B; un complejo con dos centros de Fe): el primero va en ``kind``/``params``
—así la leen también versiones anteriores— y el resto en ``extra_sites``,
cada uno con su tipo, parámetros y % de área (:meth:`CompoundEntry.sites`).

Se guarda en un único JSON (``<CONFIG_DIR>/compounds/compounds.json``) que se
puede exportar e importar (:func:`export_compounds`, :func:`read_compounds_file`)
para compartirla. Al importar, :meth:`CompoundLibrary.plan_merge` dice qué es
nuevo, qué ya estaba y qué **choca** (mismas condiciones, otros valores) y
:meth:`CompoundLibrary.apply_merge` aplica lo que el usuario decide en cada
choque; cada entrada importada recuerda de dónde vino (``origin``).
"""
from __future__ import annotations

import datetime as dt
import json
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from core.constants import active_isotope_name
from core.data_io import CONFIG_DIR
from core.isotopes import DEFAULT_ISOTOPE

DEFAULT_COMPOUNDS_DIR = CONFIG_DIR / "compounds"
LIBRARY_FILE = "compounds.json"
#: Identifica un fichero de biblioteca (propio o exportado).
LIBRARY_FORMAT = "fitbauer-compounds"
LIBRARY_VERSION = 1
#: Medios de medida (código guardado; la GUI los traduce). "" = sin indicar.
#: «other» lleva su texto en ``CompoundEntry.medium_other``. No hay
#: «disolución»: en un líquido la fracción sin retroceso es prácticamente
#: nula y no hay espectro (se mide congelada). Las entradas antiguas con
#: "solution" (o con un medio desconocido) se leen como «other» con ese texto.
MEDIA = ("", "solid", "frozen_solution", "other")
DELTA_REFERENCES = ("alpha_fe", "source")


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _opt_float(value) -> float | None:
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


@dataclass
class CompoundSite:
    """Un sitio de una entrada con varios (el primero vive en la entrada)."""
    kind: str
    params: dict[str, float]
    errors: dict[str, float] = field(default_factory=dict)
    label: str = ""
    area_pct: float | None = None

    def to_dict(self) -> dict:
        return {"kind": self.kind, "params": {k: float(v) for k, v in self.params.items()},
                "errors": {k: float(v) for k, v in self.errors.items()},
                "label": self.label, "area_pct": self.area_pct}

    @classmethod
    def from_dict(cls, data: dict) -> "CompoundSite":
        return cls(kind=str(data["kind"]),
                   params={str(k): float(v) for k, v in dict(data.get("params") or {}).items()
                           if _opt_float(v) is not None},
                   errors={str(k): float(v) for k, v in dict(data.get("errors") or {}).items()
                           if _opt_float(v) is not None},
                   label=str(data.get("label") or ""),
                   area_pct=_opt_float(data.get("area_pct")))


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
    #: Texto del medio cuando ``medium == "other"`` (p. ej. «vidrio»).
    medium_other: str = ""
    calibration: str = ""
    reference: str = ""
    notes: str = ""
    created: str = field(default_factory=lambda: dt.date.today().isoformat())
    id: str = field(default_factory=_new_id)
    #: Sitio 1 (el de ``kind``/``params``): nombre y % de área si hay varios.
    site_label: str = ""
    area_pct: float | None = None
    #: Sitios 2…n.
    extra_sites: list[CompoundSite] = field(default_factory=list)
    #: Isótopo de la medida: el activo al crearla. ``"alpha_fe"`` en
    #: ``delta_reference`` se lee «la referencia del isótopo» (SnO₂ en ¹¹⁹Sn).
    isotope: str = field(default_factory=active_isotope_name)
    #: De dónde vino al importarla («biblioteca de X · fecha»); vacío = propia.
    origin: str = ""

    @property
    def delta(self) -> float | None:
        return _opt_float(self.params.get("delta"))

    def sites(self) -> list[CompoundSite]:
        """Todos los sitios, el 1 incluido."""
        first = CompoundSite(kind=self.kind, params=self.params, errors=self.errors,
                             label=self.site_label, area_pct=self.area_pct)
        return [first, *self.extra_sites]

    @classmethod
    def from_sites(cls, sites: list[CompoundSite], **kw) -> "CompoundEntry":
        """Entrada con varios sitios (el primero pasa a ``kind``/``params``)."""
        if not sites:
            raise ValueError("an entry needs at least one site")
        first, rest = sites[0], list(sites[1:])
        return cls(kind=first.kind, params=dict(first.params), errors=dict(first.errors),
                   site_label=first.label, area_pct=first.area_pct, extra_sites=rest, **kw)

    @property
    def n_sites(self) -> int:
        return 1 + len(self.extra_sites)

    def conditions_text(self, medium_label=lambda m: m) -> str:
        """«80 K · 0.05 T · disolución congelada (THF)», lo que conste."""
        parts = []
        if self.temperature_k is not None:
            parts.append(f"{self.temperature_k:g} K")
        if self.field_t is not None:
            parts.append(f"{self.field_t:g} T")
        med = medium_label(self.medium) if self.medium else ""
        if self.medium == "other" and self.medium_other:
            med = self.medium_other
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
                **({"medium_other": self.medium_other}
                   if self.medium == "other" and self.medium_other else {}),
                "calibration": self.calibration, "reference": self.reference,
                "notes": self.notes, "created": self.created,
                **({"site_label": self.site_label} if self.site_label else {}),
                **({"area_pct": self.area_pct} if self.area_pct is not None else {}),
                **({"extra_sites": [x.to_dict() for x in self.extra_sites]}
                   if self.extra_sites else {}),
                **({"isotope": self.isotope} if self.isotope != DEFAULT_ISOTOPE else {}),
                **({"origin": self.origin} if self.origin else {})}

    @classmethod
    def from_dict(cls, data: dict) -> "CompoundEntry":
        params = {str(k): float(v) for k, v in dict(data.get("params") or {}).items()
                  if _opt_float(v) is not None}
        errors = {str(k): float(v) for k, v in dict(data.get("errors") or {}).items()
                  if _opt_float(v) is not None}
        ref = data.get("delta_reference")
        medium = str(data.get("medium") or "")
        medium_other = str(data.get("medium_other") or "")
        if medium not in MEDIA:             # "solution" antigua o desconocido
            medium_other = medium_other or medium
            medium = "other"
        return cls(
            kind=str(data["kind"]), params=params, errors=errors,
            delta_reference=ref if ref in DELTA_REFERENCES else "alpha_fe",
            temperature_k=_opt_float(data.get("temperature_k")),
            field_t=_opt_float(data.get("field_t")),
            medium=medium, medium_other=medium_other if medium == "other" else "",
            solvent=str(data.get("solvent") or ""),
            calibration=str(data.get("calibration") or ""),
            reference=str(data.get("reference") or ""),
            notes=str(data.get("notes") or ""),
            created=str(data.get("created") or dt.date.today().isoformat()),
            id=str(data.get("id") or _new_id()),
            site_label=str(data.get("site_label") or ""),
            area_pct=_opt_float(data.get("area_pct")),
            extra_sites=[CompoundSite.from_dict(x) for x in data.get("extra_sites") or []
                         if isinstance(x, dict) and x.get("kind")],
            isotope=str(data.get("isotope") or DEFAULT_ISOTOPE),
            origin=str(data.get("origin") or ""))

    def same_conditions(self, other: "CompoundEntry") -> bool:
        """Mismo tipo de sitios y mismas condiciones de medida."""
        return ((self.isotope, tuple(x.kind for x in self.sites()), self.delta_reference,
                 self.temperature_k, self.field_t, self.medium, self.medium_other,
                 self.solvent)
                == (other.isotope, tuple(x.kind for x in other.sites()), other.delta_reference,
                    other.temperature_k, other.field_t, other.medium, other.medium_other,
                    other.solvent))

    def param_differences(self, other: "CompoundEntry", tol: float = 1e-9) -> list[tuple]:
        """``(sitio, parámetro, mío, suyo)`` de lo que difiere (mismos sitios)."""
        out = []
        for i, (a, b) in enumerate(zip(self.sites(), other.sites()), start=1):
            for k in sorted(set(a.params) | set(b.params)):
                va, vb = a.params.get(k), b.params.get(k)
                if va is None or vb is None or abs(va - vb) > tol:
                    out.append((i, k, va, vb))
        return out

    def same_measurement(self, other: "CompoundEntry") -> bool:
        """Misma entrada (por id) o la misma medida repetida (tipo, condiciones
        y parámetros iguales): al importar no se duplica."""
        if self.id == other.id:
            return True
        return self.same_conditions(other) and not self.param_differences(other)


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


def _document(compounds: list[Compound], origin: str = "") -> dict:
    from core.constants import APP_VERSION
    doc = {"format": LIBRARY_FORMAT, "version": LIBRARY_VERSION, "app_version": APP_VERSION,
           "compounds": [c.to_dict() for c in compounds]}
    if origin:
        doc["origin"] = origin
    return doc


def read_library_origin(path: str | Path) -> str:
    """Quién exportó la biblioteca (``origin`` del documento), si lo dijo."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return str(data.get("origin") or "") if isinstance(data, dict) else ""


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


def export_compounds(compounds: list[Compound], dest: str | Path, origin: str = "") -> Path:
    """Escribe ``compounds`` en ``dest``; ``origin`` (persona o grupo) viaja
    con el fichero y marca de dónde vienen sus entradas al importarlo."""
    dest = Path(dest)
    dest.write_text(json.dumps(_document(compounds, origin), ensure_ascii=False, indent=2),
                    encoding="utf-8")
    return dest


#: Orden de los parámetros en las tablas; los demás van detrás, por nombre.
TABLE_PARAM_ORDER = ("delta", "quad", "bhf", "gamma1")


def _table_params(compounds: list[Compound]) -> list[str]:
    seen = {k for c in compounds for e in c.entries for s in e.sites() for k in s.params}
    first = [k for k in TABLE_PARAM_ORDER if k in seen]
    return first + sorted(seen - set(first))


def compounds_table_rows(compounds: list[Compound]) -> tuple[list[str], list[dict]]:
    """Una fila por sitio de cada entrada: ``(columnas, filas)``.

    Las columnas tienen nombres fijos en inglés (cómodos para hojas de cálculo y
    scripts); cada parámetro lleva su error en ``<nombre>_err`` si lo hay.
    """
    params = _table_params(compounds)
    cols = (["compound", "color", "entry_id", "isotope", "site", "site_label", "kind"]
            + [x for k in params for x in (k, f"{k}_err")]
            + ["area_pct", "delta_reference", "temperature_K", "field_T", "medium",
               "solvent", "calibration", "reference", "notes", "origin", "created"])
    rows = []
    for c in compounds:
        for e in c.entries:
            medium = e.medium_other if e.medium == "other" and e.medium_other else e.medium
            for i, s in enumerate(e.sites(), start=1):
                row = {"compound": c.name, "color": c.color or "", "entry_id": e.id,
                       "isotope": e.isotope, "site": i, "site_label": s.label,
                       "kind": s.kind, "area_pct": s.area_pct,
                       "delta_reference": e.delta_reference, "temperature_K": e.temperature_k,
                       "field_T": e.field_t, "medium": medium, "solvent": e.solvent,
                       "calibration": e.calibration, "reference": e.reference,
                       "notes": e.notes, "origin": e.origin, "created": e.created}
                for k in params:
                    row[k] = s.params.get(k)
                    row[f"{k}_err"] = s.errors.get(k)
                rows.append({k: ("" if row.get(k) is None else row[k]) for k in cols})
    return cols, rows


def export_compounds_csv(compounds: list[Compound], dest: str | Path) -> Path:
    """Tabla CSV (una fila por sitio; UTF-8 con BOM para que Excel lea los acentos).

    Solo para leer o analizar: no se vuelve a importar en Fitbauer (para eso,
    :func:`export_compounds`)."""
    import csv
    dest = Path(dest)
    cols, rows = compounds_table_rows(compounds)
    with dest.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    return dest


def _fmt(value, err=None, digits: int = 3) -> str:
    if value is None or value == "":
        return "—"
    text = f"{float(value):.{digits}f}"
    if err not in (None, ""):
        text += f" ± {float(err):.{digits}f}"
    return text


def export_compounds_markdown(compounds: list[Compound], dest: str | Path,
                              medium_label=lambda m: m) -> Path:
    """Tabla Markdown legible: una sección por compuesto y una fila por sitio
    (δ, ΔE_Q, B, Γ y área, con sus errores; condiciones y referencia).

    Solo para leer: no se vuelve a importar en Fitbauer."""
    from mossbauer_i18n import tr
    dest = Path(dest)
    head = [tr("compound.md_conditions"), tr("compound.md_site"), tr("compound.md_kind"),
            "δ (mm/s)", "ΔE_Q (mm/s)", "B (T)", "Γ (mm/s)", tr("compound.md_area"),
            tr("compound.md_delta_ref"), tr("compound.md_reference")]
    ref_text = {"alpha_fe": tr("compound.md_ref_alpha"), "source": tr("compound.md_ref_source")}
    lines = [f"# {tr('compound.title', default='Biblioteca de compuestos')}", "",
             tr("compound.md_generated", date=dt.date.today().isoformat(), n=len(compounds)),
             ""]

    def cell(text) -> str:
        return str(text).replace("|", "\\|").replace("\n", " ")

    for c in sorted(compounds, key=lambda x: x.name.lower()):
        lines += [f"## {cell(c.name)}", ""]
        if c.notes:
            lines += [cell(c.notes), ""]
        lines += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        for e in c.entries:
            cond = e.conditions_text(medium_label) or "—"
            for i, s in enumerate(e.sites(), start=1):
                site = s.label or (str(i) if e.n_sites > 1 else "")
                p, er = s.params, s.errors
                row = [cond if i == 1 else "", site, tr(f"kind.{s.kind}", default=s.kind),
                       _fmt(p.get("delta"), er.get("delta")),
                       _fmt(p.get("quad"), er.get("quad")),
                       _fmt(p.get("bhf"), er.get("bhf"), 2),
                       _fmt(p.get("gamma1"), er.get("gamma1")),
                       _fmt(s.area_pct, None, 1),
                       ref_text.get(e.delta_reference, e.delta_reference) if i == 1 else "",
                       e.reference if i == 1 else ""]
                lines.append("| " + " | ".join(cell(x) for x in row) + " |")
        lines.append("")
    dest.write_text("\n".join(lines), encoding="utf-8")
    return dest


#: Qué hacer con un choque al importar.
CONFLICT_CHOICES = ("both", "mine", "theirs")


@dataclass
class MergeConflict:
    """Entrada importada con las mismas condiciones que una propia pero otros
    valores. Se resuelve con ``both`` (guardar las dos), ``mine`` (quedarse con
    la propia) o ``theirs`` (sustituirla por la importada)."""
    compound: str
    local: CompoundEntry
    incoming: CompoundEntry
    differences: list[tuple]
    id: str = field(default_factory=_new_id)


@dataclass
class MergePlan:
    """Qué haría la importación, antes de hacerla (para enseñarlo)."""
    incoming: list[Compound]
    origin: str
    new_compounds: list[str] = field(default_factory=list)
    new_entries: dict[str, int] = field(default_factory=dict)
    duplicates: dict[str, int] = field(default_factory=dict)
    conflicts: list[MergeConflict] = field(default_factory=list)
    #: Compuestos que ya existen con otro color (se queda el propio).
    color_kept: list[str] = field(default_factory=list)


@dataclass
class MergeReport:
    """Qué hizo :meth:`CompoundLibrary.merge` (para enseñarlo)."""
    created: list[str] = field(default_factory=list)
    entries_added: dict[str, int] = field(default_factory=dict)
    entries_skipped: dict[str, int] = field(default_factory=dict)
    replaced: int = 0
    kept_mine: int = 0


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

    def update_entry(self, compound_id: str, entry: CompoundEntry) -> bool:
        """Sustituye la entrada del mismo ``id`` en el compuesto ``compound_id``."""
        compounds = self.list()
        for c in compounds:
            if c.id == compound_id:
                for i, e in enumerate(c.entries):
                    if e.id == entry.id:
                        c.entries[i] = entry
                        self._write(compounds)
                        return True
        return False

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

    def plan_merge(self, incoming: list[Compound], origin: str = "") -> MergePlan:
        """Clasifica lo que trae ``incoming`` sin tocar nada: compuestos nuevos,
        entradas nuevas, repetidas y choques (mismas condiciones, otros valores)."""
        plan = MergePlan(incoming=incoming, origin=origin)
        local = {c.name.strip().casefold(): c for c in self.list()}
        for inc in incoming:
            have = local.get(inc.name.strip().casefold())
            if have is None:
                plan.new_compounds.append(inc.name)
                plan.new_entries[inc.name] = len(inc.entries)
                continue
            if inc.color and have.color and inc.color.lower() != have.color.lower():
                plan.color_kept.append(have.name)
            new = dup = 0
            for e in inc.entries:
                if any(e.same_measurement(h) for h in have.entries):
                    dup += 1
                    continue
                rival = next((h for h in have.entries if h.same_conditions(e)), None)
                if rival is not None:
                    plan.conflicts.append(MergeConflict(
                        compound=have.name, local=rival, incoming=e,
                        differences=rival.param_differences(e)))
                    continue
                new += 1
            plan.new_entries[have.name] = new
            plan.duplicates[have.name] = dup
        return plan

    def apply_merge(self, plan: MergePlan,
                    resolutions: dict[str, str] | None = None) -> MergeReport:
        """Aplica ``plan``. ``resolutions`` = ``{id del choque: both|mine|theirs}``;
        sin decisión, ``both`` (no se pierde nada). Las entradas importadas
        guardan su procedencia (``origin``) si no traían una."""
        resolutions = resolutions or {}
        report = MergeReport()
        compounds = self.list()
        stamp = (plan.origin or "").strip()
        today = dt.date.today().isoformat()

        def imported(e: CompoundEntry) -> CompoundEntry:
            copy = CompoundEntry.from_dict(e.to_dict())
            if not copy.origin:
                copy.origin = f"{stamp} · {today}" if stamp else today
            return copy

        conflict_of = {id(c.incoming): c for c in plan.conflicts}
        for inc in plan.incoming:
            key = inc.name.strip().casefold()
            local = next((c for c in compounds if c.name.strip().casefold() == key), None)
            if local is None:
                comp = Compound.from_dict(inc.to_dict())
                comp.entries = [imported(e) for e in inc.entries]
                compounds.append(comp)
                report.created.append(inc.name)
                report.entries_added[inc.name] = len(inc.entries)
                report.entries_skipped[inc.name] = 0
                continue
            added = skipped = 0
            for e in inc.entries:
                if any(e.same_measurement(h) for h in local.entries):
                    skipped += 1
                    continue
                conflict = conflict_of.get(id(e))
                choice = resolutions.get(conflict.id, "both") if conflict else "both"
                if choice == "mine":
                    report.kept_mine += 1
                    skipped += 1
                    continue
                if choice == "theirs" and conflict is not None:
                    local.entries = [imported(e) if h.id == conflict.local.id else h
                                     for h in local.entries]
                    report.replaced += 1
                    continue
                local.entries.append(imported(e))
                added += 1
            if not local.color and inc.color:
                local.color = inc.color
            report.entries_added[local.name] = added
            report.entries_skipped[local.name] = skipped
        self._write(compounds)
        return report

    def merge(self, incoming: list[Compound], origin: str = "") -> MergeReport:
        """Añade compuestos y entradas de otra biblioteca sin borrar nada (los
        choques se guardan las dos)."""
        return self.apply_merge(self.plan_merge(incoming, origin))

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
                sites = e.sites()
                for n, site in enumerate(sites, start=1):
                    delta = _opt_float(site.params.get("delta"))
                    if delta is None:
                        continue
                    is_alpha = delta - (delta_offset if e.delta_reference == "source" else 0.0)
                    multi = len(sites) > 1
                    out.append({
                        "sample": comp.name, "class": "", "oxidation_state": "",
                        "T_K": e.temperature_k, "IS_mm_s": is_alpha,
                        "QS_mm_s": site.params.get("quad") if site.kind != "Singlete" else None,
                        "Bhf_T": site.params.get("bhf") if site.kind == "Sextete" else None,
                        "site": n if multi else None,
                        "site_total": len(sites) if multi else None,
                        "site_label": site.label,
                        "reference": e.reference, "reference_url": "",
                        "source": "user", "isotope": e.isotope, "kind": site.kind, "compound_id": comp.id,
                        "entry_id": e.id, "color": comp.color,
                        "conditions": e.conditions_text(medium_label),
                        "delta_reference": e.delta_reference,
                        "medium": e.medium,
                    })
        return tuple(out)
