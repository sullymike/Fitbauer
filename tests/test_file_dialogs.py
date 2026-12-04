"""Los diálogos de fichero se abren en la última carpeta usada."""

from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from gui import file_dialogs  # noqa: E402


def test_los_dialogos_recuerdan_la_ultima_carpeta(tmp_path, monkeypatch):
    from PySide6 import QtWidgets
    monkeypatch.setattr(file_dialogs, "_cache", None)
    a = tmp_path / "medidas"; a.mkdir()
    b = tmp_path / "informes"; b.mkdir()
    (a / "x.ws5").write_text("1\n")
    seen = []

    def fake_open(parent, caption, directory, *rest, **kw):
        seen.append(directory)
        return str(a / "x.ws5"), ""

    def fake_save(parent, caption, directory, *rest, **kw):
        seen.append(directory)
        return str(b / "informe.md"), ""

    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName", fake_open)
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", fake_save)
    file_dialogs.get_open_file_name(None, "abrir", str(tmp_path))
    # Guardar: se abre donde se abrió el último, con el nombre propuesto.
    file_dialogs.get_save_file_name(None, "guardar", str(tmp_path / "Fe_informe.md"))
    assert seen[-1] == str(a.resolve() / "Fe_informe.md")
    # Y lo guardado pasa a ser la última carpeta (también tras reiniciar).
    monkeypatch.setattr(file_dialogs, "_cache", None)
    assert file_dialogs.last_dir() == b.resolve()
    file_dialogs.get_open_file_name(None, "abrir", str(tmp_path))
    assert seen[-1] == str(b.resolve())
    # Cancelar no cambia nada; una carpeta borrada se ignora.
    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName",
                        lambda *a, **k: ("", ""))
    file_dialogs.get_open_file_name(None, "abrir", str(tmp_path))
    assert file_dialogs.last_dir() == a.resolve()      # la del último abierto
    (a / "x.ws5").unlink()
    a.rmdir()
    assert file_dialogs.last_dir() is None
    assert file_dialogs.start_path(str(tmp_path / "y.json")) == str(tmp_path / "y.json")
