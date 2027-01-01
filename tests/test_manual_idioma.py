"""Ayuda › Manual abre el manual del idioma de la interfaz (español o inglés)."""
from pathlib import Path

from gui.help import manual_location

RAIZ = Path(__file__).resolve().parents[1]


def test_espanol_abre_el_manual_en_espanol():
    folder, url = manual_location("es")
    assert folder == "manual"
    assert url.endswith("/docs/manual/main.pdf")


def test_ingles_y_demas_idiomas_abren_el_ingles():
    for lang in ("en", "fr", "de", "pt", "ru", "ja", "ch"):
        folder, url = manual_location(lang)
        assert folder == "manual_en", lang
        assert url.endswith("/docs/manual_en/main.pdf")


def test_los_manuales_que_se_abren_existen():
    for lang in ("es", "en"):
        folder, _url = manual_location(lang)
        assert (RAIZ / "docs" / folder / "main.pdf").exists()
