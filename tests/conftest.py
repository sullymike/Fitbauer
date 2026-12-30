"""Configuración compartida de pytest.

Monkeypatch para entornos de desarrollo con NumPy<2: añade ``np.trapezoid``
(introducido en NumPy 2.0) apuntando a ``np.trapz`` si no existe.

En CI ``requirements.txt`` fija ``numpy>=2.0`` y este monkeypatch es no-op.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

# La raíz del repo en sys.path antes de nada: con «pytest» a secas no lo está
# todavía cuando se carga este conftest.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core.blas_threads  # noqa: E402,F401  (antes de numpy: BLAS con un hilo)
import numpy as np  # noqa: E402
import pytest

if not hasattr(np, "trapezoid"):
    np.trapezoid = np.trapz  # type: ignore[attr-defined]



@pytest.fixture(autouse=True, scope="session")
def _configuracion_aislada(tmp_path_factory):
    """Ningún test debe escribir en la configuración REAL del usuario.

    Los módulos resuelven `~/.config/mossbauer_fe33_gui/` al importarse, y la
    ventana guarda sus preferencias sola durante el arranque
    (`_apply_layout_preset` llama a `_save_settings`). El resultado es que basta
    con construir una `MossbauerQtWindow` en un test para machacar los ajustes
    de quien esté ejecutando la suite: se comprobó que
    `test_layout_presets_change_splitter_sizes` cambiaba el `layout_preset` real
    de «Tres columnas» a «Compacto», y que los layouts personalizados
    desaparecían.

    Este fixture redirige el directorio de configuración a uno temporal durante
    toda la sesión de pytest. Es autouse y de ámbito de sesión a propósito: si
    dependiera de que cada test se acuerde de parchearlo, volvería a pasar.
    """
    import core.data_io as data_io
    import core.instruments as instruments
    import core.param_overrides as param_overrides

    cfg = tmp_path_factory.mktemp("config_fitbauer")
    parches = [
        (data_io, "CONFIG_DIR", cfg),
        # Los equipos reales de quien ejecuta la suite no deben reconocer
        # (ni calibrar) los ficheros que abren los tests.
        (instruments, "DEFAULT_INSTRUMENTS_DIR", cfg / "instruments"),
        (data_io, "SETTINGS_PATH", cfg / "settings.json"),
        (data_io, "CREDENTIALS_PATH", cfg / "credentials.json"),
        (param_overrides, "CONFIG_DIR", cfg),
        (param_overrides, "PARAM_LIMITS_PATH", cfg / "param_limits.json"),
    ]
    # Los módulos que hicieron `from ... import SETTINGS_PATH` tienen su propia
    # referencia y hay que parchearlos también.
    for nombre, atributo in (("gui.layout_manager", "SETTINGS_PATH"),
                             ("gui.session_io", "CONFIG_DIR"),
                             ("gui.updates", "CONFIG_DIR"),
                             ("gui.fit_history", "HISTORY_PATH"),
                             ("gui.help", "SETTINGS_PATH")):
        try:
            modulo = importlib.import_module(nombre)
        except Exception:
            continue
        if not hasattr(modulo, atributo):
            continue
        destino = cfg / ("fit_history.json" if atributo == "HISTORY_PATH"
                         else "settings.json")
        parches.append((modulo, atributo, cfg if atributo == "CONFIG_DIR" else destino))

    for modulo, atributo, valor in parches:
        setattr(modulo, atributo, valor)
    # Sin restaurar al terminar, a propósito: ``pytest_unconfigure`` cierra
    # después las ventanas que queden y cada una guarda sus preferencias al
    # cerrarse. Con las rutas reales restauradas, eso machacaba la
    # configuración de quien ejecuta la suite en cada batería. El proceso
    # termina justo después (``os._exit``), así que no hace falta deshacerlo.
    yield cfg


@pytest.fixture(autouse=True)
def _convenios_del_nucleo_por_defecto():
    """Restaura los convenios globales del núcleo tras cada test.

    Patrón del sextete, convenio de intensidades y de relajación son globales
    (la GUI los fija al elegirlos en el menú): un test que los cambie no debe
    contaminar a los siguientes.
    """
    yield
    from core import physics
    from core.constants import DEFAULT_SEXTET_PATTERN, set_sextet_pattern
    set_sextet_pattern(DEFAULT_SEXTET_PATTERN)
    physics.INTENSITY_CONVENTION = "depth"
    physics.RELAX_CONVENTION = "blume"


@pytest.fixture(autouse=True)
def _abrir_sin_preguntar_equipo(monkeypatch):
    """«Abrir con equipo» es modal y colgaría la suite: en los tests acepta lo
    propuesto (el equipo que reconoce el fichero en exclusiva, o ninguno), que
    es lo que se hacía antes sin preguntar. Sus propios tests lo sustituyen."""
    try:
        from PySide6 import QtWidgets
        from gui.open_instrument_dialog import OpenInstrumentDialog
    except Exception:      # noqa: BLE001
        yield
        return
    monkeypatch.setattr(OpenInstrumentDialog, "exec",
                        lambda self: QtWidgets.QDialog.DialogCode.Accepted)
    yield


def pytest_sessionfinish(session, exitstatus):
    """Guarda el código de salida para :func:`pytest_unconfigure`."""
    session.config._fitbauer_exitstatus = int(exitstatus)


def pytest_unconfigure(config):
    """Sale sin pasar por la destrucción de objetos Qt al cerrar Python.

    En CI la suite pasaba entera y después el proceso moría con «Segmentation
    fault» (exit 139) al apagar el intérprete: PySide6 destruía ventanas,
    lienzos de matplotlib y diálogos en el orden que elegía el recolector,
    a veces después de la QApplication. Aquí, con el resumen de pytest ya
    impreso, se cierran y destruyen los widgets que queden y se termina con
    ``os._exit`` y el mismo código de salida de pytest (un test que falla
    sigue dando un código distinto de 0).
    """
    import os

    status = getattr(config, "_fitbauer_exitstatus", None)
    if status is None or "PySide6.QtWidgets" not in sys.modules:
        return
    try:
        from PySide6 import QtCore, QtWidgets

        app = QtWidgets.QApplication.instance()
        if app is not None:
            for w in QtWidgets.QApplication.topLevelWidgets():
                w.close()
                w.deleteLater()
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
            app.processEvents()
    except Exception:
        pass
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(status)
