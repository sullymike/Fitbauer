"""Diálogos de fichero que recuerdan la última carpeta.

Todos los diálogos de abrir, guardar y elegir carpeta de la GUI pasan por
aquí: se abren en la carpeta del último fichero abierto o guardado (con
cualquier diálogo, o al cargar un espectro arrastrándolo o desde recientes),
conservando el nombre de fichero propuesto. La carpeta se guarda en
``settings.json`` (``last_dir``) y sobrevive a cerrar el programa.

Guardar es distinto: lo que sale de un espectro (exportaciones, informes,
sesiones) se propone junto a sus datos, en la carpeta del espectro, o en la
que se eligió la última vez al guardar algo de ese mismo espectro. Antes se
proponía la carpeta de la última exportación aunque fuera de otros datos. La
ventana que guarda dice cuáles son sus datos con ``export_data_path()`` (la
principal, el espectro cargado; la serie, su primer fichero). Lo que no sale
de unos datos (equipos, compuestos) pasa ``near_data=False``.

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
#: Carpeta donde se guardó algo de cada espectro en esta sesión.
_saved_for: dict[str, Path] = {}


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


def data_path(parent) -> Path | None:
    """Los datos de la ventana de ``parent`` (o de las que la contienen)."""
    w = parent
    while w is not None:
        fn = getattr(w, "export_data_path", None)
        if callable(fn):
            try:
                p = fn()
            except Exception:
                p = None
            return Path(p).resolve() if p else None
        w = w.parent() if callable(getattr(w, "parent", None)) else None
    return None


def save_dir(parent, near_data: bool = True) -> Path | None:
    """Dónde proponer guardar: junto a los datos de ``parent`` (o donde se
    guardó algo de ellos la última vez); sin datos, la última carpeta."""
    data = data_path(parent) if near_data else None
    if data is not None:
        folder = _saved_for.get(str(data))
        if folder is not None and folder.is_dir():
            return folder
        if data.parent.is_dir():
            return data.parent
    return last_dir()


def remember_save(parent, path: str | Path | None, near_data: bool = True) -> None:
    """Toma la carpeta de ``path`` como la de guardar los datos de ``parent``."""
    if not path:
        return
    remember(path)
    data = data_path(parent) if near_data else None
    p = Path(path)
    folder = p if p.is_dir() else p.parent
    if data is not None and folder.is_dir():
        _saved_for[str(data)] = folder.resolve()


def start_path(directory: str | Path | None = "", last: Path | None = None) -> str:
    """Dónde abrir el diálogo: la última carpeta, con el nombre propuesto.

    ``directory`` es lo que el llamador habría pasado a Qt: una carpeta o una
    ruta con nombre de fichero sugerido. Sin última carpeta se usa tal cual.
    """
    if last is None:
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
                       *args, near_data: bool = True, **kwargs):
    path, selected = QtWidgets.QFileDialog.getSaveFileName(
        parent, caption, start_path(directory, save_dir(parent, near_data)), filter,
        *args, **kwargs)
    remember_save(parent, path, near_data)
    return path, selected


def get_existing_directory(parent, caption: str = "", directory="", *args,
                           exact: bool = False, **kwargs):
    """``exact``: abrir en ``directory`` tal cual (p. ej. la carpeta que ya
    propone un diálogo), no en la última."""
    start = str(directory) if exact and directory and Path(directory).is_dir() \
        else start_path(directory)
    folder = QtWidgets.QFileDialog.getExistingDirectory(
        parent, caption, start, *args, **kwargs)
    remember(folder)
    return folder
