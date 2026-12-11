"""Versión exacta de esta copia de Fitbauer: la de la release y su commit.

``APP_VERSION`` es la versión del código («6.1.0»), igual en todas las
candidatas. Las copias publicadas (ejecutables y ZIP del código) llevan además
``_build_info.json``, que escribe el workflow con el tag («v6.1.0-rc2»), el
commit y su fecha. Sin ese fichero (código clonado con git) se mira el propio
repositorio; si tampoco hay git, solo se sabe ``APP_VERSION``.

Python no se compila: el «commit» identifica el código exacto, que es lo que
importa al comparar resultados o informar de un fallo.
"""
from __future__ import annotations

import functools
import json
import re
import subprocess
from dataclasses import dataclass

from core.constants import APP_ROOT, APP_VERSION

BUILD_FILE = APP_ROOT / "_build_info.json"
_TAG = re.compile(r"v?(\d+(?:\.\d+)*)(?:-([0-9A-Za-z.-]+))?")


@dataclass(frozen=True)
class BuildInfo:
    version: str                    # «6.1.0» o «6.1.0-rc2»
    commit: str | None = None       # abreviado, 7 caracteres
    date: str | None = None         # fecha del commit, AAAA-MM-DD
    local_changes: bool = False     # código con cambios sin commit (solo con git)
    source: str = "none"            # "file", "git" o "none"


def version_from_tag(tag: str | None) -> str:
    """Versión que da un tag, si es de este código; si no, ``APP_VERSION``.

    Un tag de otra versión (p. ej. una rama de prueba construida como
    ``v0.0.0-test``, o un clon cuyo último tag es antiguo) no describe el
    código: entonces manda ``APP_VERSION``.
    """
    m = _TAG.fullmatch(str(tag or "").strip())
    if not m or m.group(1) != APP_VERSION:
        return APP_VERSION
    return APP_VERSION + (f"-{m.group(2)}" if m.group(2) else "")


def _from_file() -> BuildInfo | None:
    try:
        data = json.loads(BUILD_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    commit = str(data.get("commit") or "")[:7] or None
    return BuildInfo(version_from_tag(data.get("tag")), commit,
                     str(data.get("date") or "") or None, source="file")


def _git(*args: str) -> str:
    out = subprocess.run(["git", "-C", str(APP_ROOT), *args], capture_output=True,
                         text=True, timeout=3, check=True)
    return out.stdout.strip()


def _from_git() -> BuildInfo | None:
    if not (APP_ROOT / ".git").exists():
        return None
    try:
        commit, date = _git("log", "-1", "--format=%h %cs").split()
        dirty = bool(_git("status", "--porcelain", "--untracked-files=no"))
        try:                                    # solo si HEAD es justo un tag
            tag = _git("describe", "--tags", "--exact-match")
        except subprocess.CalledProcessError:
            tag = None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return BuildInfo(version_from_tag(tag), commit[:7], date, dirty, "git")


@functools.lru_cache(maxsize=1)
def build_info() -> BuildInfo:
    return _from_file() or _from_git() or BuildInfo(APP_VERSION)


def full_version() -> str:
    """«6.1.0-rc2» en una candidata; «6.1.0» en la final o si no se sabe más."""
    return build_info().version
