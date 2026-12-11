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


def test_guardar_se_propone_junto_a_los_datos(tmp_path, monkeypatch):
    """Lo que sale de un espectro se propone en su carpeta, o donde se guardó
    algo de ese espectro; no en la carpeta de la última exportación de otros."""
    from PySide6 import QtWidgets
    monkeypatch.setattr(file_dialogs, "_cache", None)
    monkeypatch.setattr(file_dialogs, "_saved_for", {})
    d1 = tmp_path / "muestra1"; d1.mkdir(); (d1 / "a.adt").write_text("1\n")
    d2 = tmp_path / "muestra2"; d2.mkdir(); (d2 / "b.adt").write_text("1\n")
    res = tmp_path / "resultados"; res.mkdir()

    class Ventana:
        datos = d1 / "a.adt"

        def export_data_path(self):
            return self.datos

        def parent(self):
            return None

    win = Ventana()
    seen, answer = [], [None]

    def fake_save(parent, caption, directory, *rest, **kw):
        seen.append(directory)
        return answer[0], ""
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", fake_save)

    answer[0] = str(res / "a_informe.pdf")
    file_dialogs.get_save_file_name(win, "", "a_informe.pdf")
    assert seen[-1] == str(d1.resolve() / "a_informe.pdf")     # junto a los datos
    file_dialogs.get_save_file_name(win, "", "a_figura.png")
    assert seen[-1] == str(res.resolve() / "a_figura.png")     # mismo espectro: donde se guardó
    win.datos = d2 / "b.adt"
    file_dialogs.get_save_file_name(win, "", "b_informe.pdf")
    assert seen[-1] == str(d2.resolve() / "b_informe.pdf")     # otro: su carpeta
    # Sin datos (o near_data=False), la última carpeta, como antes.
    file_dialogs.get_save_file_name(win, "", "equipos.zip", near_data=False)
    assert seen[-1] == str(res.resolve() / "equipos.zip")
