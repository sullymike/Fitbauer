"""Versión exacta (tag y commit) de una copia de Fitbauer: core.build_info."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from core import build_info as bi
from core.constants import APP_VERSION
from mossbauer_updater import is_newer


@pytest.fixture
def info_file(tmp_path, monkeypatch):
    path = tmp_path / "_build_info.json"
    monkeypatch.setattr(bi, "BUILD_FILE", path)
    bi.build_info.cache_clear()
    yield path
    bi.build_info.cache_clear()


def test_candidata_desde_el_fichero(info_file):
    info_file.write_text(json.dumps({"tag": f"v{APP_VERSION}-rc2", "commit": "a" * 40,
                                     "date": "2026-12-07"}), encoding="utf-8")
    info = bi.build_info()
    assert (info.version, info.commit, info.date, info.source) == (
        f"{APP_VERSION}-rc2", "aaaaaaa", "2026-12-07", "file")
    # Una rc instalada ve la final como más nueva (antes se creía ya la final).
    assert is_newer(f"v{APP_VERSION}", bi.full_version())


def test_tag_de_otra_version_no_cuenta():
    assert bi.version_from_tag("v0.0.0-test") == APP_VERSION
    assert bi.version_from_tag(f"v{APP_VERSION}") == APP_VERSION
    assert bi.version_from_tag(None) == APP_VERSION
    assert bi.version_from_tag("basura") == APP_VERSION


def test_fichero_roto_cae_a_git_o_a_app_version(info_file):
    info_file.write_text("{no es json", encoding="utf-8")
    info = bi.build_info()
    assert info.source in ("git", "none")
    assert info.version.startswith(APP_VERSION)


@pytest.mark.skipif(shutil.which("git") is None or not (bi.APP_ROOT / ".git").exists(),
                    reason="sin repositorio git")
def test_desde_git(info_file):
    info = bi.build_info()
    head = subprocess.run(["git", "-C", str(bi.APP_ROOT), "log", "-1", "--format=%h"],
                          capture_output=True, text=True, check=True).stdout.strip()
    assert info.source == "git" and head.startswith(info.commit)


def test_acerca_de_muestra_version_y_commit(info_file, qapp):
    pytest.importorskip("pytestqt")
    import mossbauer_qt as mq
    from mossbauer_i18n import tr
    info_file.write_text(json.dumps({"tag": f"v{APP_VERSION}-rc2", "commit": "b" * 40,
                                     "date": "2026-12-07"}), encoding="utf-8")
    w = mq.MossbauerQtWindow()
    visto = {}

    def leer_y_cerrar():
        dlg = w._about_dialog
        visto["titulo"] = dlg.windowTitle()
        visto["texto"] = " ".join(lb.text() for lb in dlg.findChildren(mq.QtWidgets.QLabel))
        dlg.reject()
    try:
        mq.QtCore.QTimer.singleShot(0, leer_y_cerrar)
        w.on_about()
        assert f"{APP_VERSION}-rc2" in visto["titulo"]
        assert tr("help.about_commit", commit="bbbbbbb", date="2026-12-07") in visto["texto"]
    finally:
        w.mark_saved()
        w.close()
