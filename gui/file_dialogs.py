"""Diálogos de fichero que recuerdan la última carpeta.

Todos los diálogos de abrir, guardar y elegir carpeta de la GUI pasan por
aquí: se abren en la carpeta del último fichero abierto o guardado (con
cualquier diálogo, o al cargar un espectro arrastrándolo o desde recientes),
conservando el nombre de fichero propuesto. La carpeta se guarda en
``settings.json`` (``last_dir``) y sobrevive a cerrar el programa.

Las funciones tienen la misma firma y el mismo resultado que las estáticas de
``QFileDialog`` y las llaman en tiempo de ejecución (los tests pueden
sustituirlas como siempre).
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtWidgets

from core import data_io

_SETTINGS_KEY = "last_dir"
_cache: Path | None = None


def last_dir() -> Path | None:
    """La última carpeta usada, si sigue existiendo."""
    global _cache
    if _cache is None:
        value = data_io.load_settings().get(_SETTINGS_KEY)
        if isinstance(value, str) and value:
            _cache = Path(value)
    if _cache is not None and _cache.is_dir():
        return _cache
    return None


def remember(path: str | Path | None) -> None:
    """Toma como última carpeta la de ``path`` (un fichero o una carpeta)."""
    global _cache
    if not path:
        return
    p = Path(path)
    folder = p if p.is_dir() else p.parent
    if not str(folder) or not folder.is_dir():
        return
    folder = folder.resolve()
    if folder == _cache:
        return
    _cache = folder
    try:
        data_io.update_settings(**{_SETTINGS_KEY: str(folder)})
    except Exception:
        pass


def start_path(directory: str | Path | None = "") -> str:
    """Dónde abrir el diálogo: la última carpeta, con el nombre propuesto.

    ``directory`` es lo que el llamador habría pasado a Qt: una carpeta o una
    ruta con nombre de fichero sugerido. Sin última carpeta se usa tal cual.
    """
    last = last_dir()
    if not directory:
        return str(last or Path.home())
    p = Path(directory)
    if last is None:
        return str(p)
    if p.is_dir():
        return str(last)
    return str(last / p.name)


def get_open_file_name(parent, caption: str = "", directory="", filter: str = "",
                       *args, **kwargs):
    path, selected = QtWidgets.QFileDialog.getOpenFileName(
        parent, caption, start_path(directory), filter, *args, **kwargs)
    remember(path)
    return path, selected


def get_open_file_names(parent, caption: str = "", directory="", filter: str = "",
                        *args, **kwargs):
    paths, selected = QtWidgets.QFileDialog.getOpenFileNames(
        parent, caption, start_path(directory), filter, *args, **kwargs)
    if paths:
        remember(paths[0])
    return paths, selected


def get_save_file_name(parent, caption: str = "", directory="", filter: str = "",
                       *args, **kwargs):
    path, selected = QtWidgets.QFileDialog.getSaveFileName(
        parent, caption, start_path(directory), filter, *args, **kwargs)
    remember(path)
    return path, selected


def get_existing_directory(parent, caption: str = "", directory="", *args, **kwargs):
    folder = QtWidgets.QFileDialog.getExistingDirectory(
        parent, caption, start_path(directory), *args, **kwargs)
    remember(folder)
    return folder
