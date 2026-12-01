"""Actualización de los ejecutables empaquetados (instalador, .exe, AppImage, .deb, .app)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

import mossbauer_updater as u


def _release(tag="v9.0.0", names=()):
    assets = [{"name": n, "browser_download_url": f"https://example.invalid/{n}"} for n in names]
    return u.ReleaseInfo(tag=tag, name="", html_url="https://example.invalid/rel",
                         body="", zipball_url="", assets=assets)


# ── Tipo de instalación ──────────────────────────────────────────────────────

def test_source_when_not_frozen():
    assert u.install_kind(frozen=False) == u.INSTALL_SOURCE


def test_windows_setup_detected_by_uninstaller(tmp_path):
    exe = tmp_path / "Fitbauer.exe"
    exe.write_bytes(b"")
    (tmp_path / "unins000.exe").write_bytes(b"")
    kind = u.install_kind(frozen=True, executable=exe, platform_name="win32",
                          environ={}, meipass=tmp_path / "_internal")
    assert kind == u.INSTALL_WINDOWS_SETUP


def test_windows_portable_is_onefile(tmp_path):
    exe = tmp_path / "Fitbauer.exe"
    exe.write_bytes(b"")
    meipass = tmp_path / "temp" / "_MEI123"
    meipass.mkdir(parents=True)
    kind = u.install_kind(frozen=True, executable=exe, platform_name="win32",
                          environ={}, meipass=meipass)
    assert kind == u.INSTALL_WINDOWS_PORTABLE


def test_windows_onedir_without_installer_is_other(tmp_path):
    exe = tmp_path / "Fitbauer.exe"
    exe.write_bytes(b"")
    kind = u.install_kind(frozen=True, executable=exe, platform_name="win32",
                          environ={}, meipass=tmp_path / "_internal")
    assert kind == u.INSTALL_FROZEN_OTHER


def test_linux_appimage_and_deb(tmp_path):
    exe = tmp_path / "Fitbauer"
    exe.write_bytes(b"")
    assert u.install_kind(frozen=True, executable=exe, platform_name="linux",
                          environ={"APPIMAGE": "/x/F.AppImage"}) == u.INSTALL_APPIMAGE
    assert u.install_kind(frozen=True, executable=exe, platform_name="linux",
                          environ={}) == u.INSTALL_FROZEN_OTHER
    (tmp_path / u.DEB_MARKER).write_text("deb")
    assert u.install_kind(frozen=True, executable=exe, platform_name="linux",
                          environ={}) == u.INSTALL_DEB


def test_macos_app_bundle(tmp_path):
    exe = tmp_path / "Fitbauer.app" / "Contents" / "MacOS" / "Fitbauer"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert u.install_kind(frozen=True, executable=exe, platform_name="darwin",
                          environ={}) == u.INSTALL_MACOS_APP
    loose = tmp_path / "Fitbauer"
    loose.write_bytes(b"")
    assert u.install_kind(frozen=True, executable=loose, platform_name="darwin",
                          environ={}) == u.INSTALL_FROZEN_OTHER


# ── Paquete de la release ────────────────────────────────────────────────────

ALL_ASSETS = (
    "Fitbauer-v9.0.0.zip",
    "Fitbauer-v9.0.0-windows-x64-setup.exe",
    "Fitbauer-v9.0.0-windows-x64.exe",
    "Fitbauer-v9.0.0-linux-x86_64.AppImage",
    "Fitbauer-v9.0.0-linux-amd64.deb",
    "Fitbauer-v9.0.0-macos-arm64.dmg",
    "Fitbauer-v9.0.0-windows-x64.exe.sha256",
)


@pytest.mark.parametrize("kind, expected", [
    (u.INSTALL_SOURCE, "Fitbauer-v9.0.0.zip"),
    (u.INSTALL_WINDOWS_SETUP, "Fitbauer-v9.0.0-windows-x64-setup.exe"),
    (u.INSTALL_WINDOWS_PORTABLE, "Fitbauer-v9.0.0-windows-x64.exe"),
    (u.INSTALL_APPIMAGE, "Fitbauer-v9.0.0-linux-x86_64.AppImage"),
    (u.INSTALL_DEB, "Fitbauer-v9.0.0-linux-amd64.deb"),
    (u.INSTALL_MACOS_APP, "Fitbauer-v9.0.0-macos-arm64.dmg"),
])
def test_each_kind_gets_its_own_package(kind, expected):
    url, name = u.choose_update_download(_release(names=ALL_ASSETS), kind, machine="arm64")
    assert name == expected
    assert url.endswith("/" + expected)


def test_source_never_gets_an_exe_on_windows():
    """Antes se prefería cualquier .exe en Windows: la instalación desde código
    fuente habría descargado el instalador en vez del ZIP."""
    _, name = u.choose_update_download(_release(names=ALL_ASSETS), u.INSTALL_SOURCE)
    assert name == "Fitbauer-v9.0.0.zip"


def test_missing_package_returns_none():
    rel = _release(names=("Fitbauer-v9.0.0.zip",))
    assert u.choose_update_download(rel, u.INSTALL_APPIMAGE) is None
    # Mac Intel sin .dmg propio.
    assert u.choose_update_download(_release(names=ALL_ASSETS), u.INSTALL_MACOS_APP,
                                    machine="x86_64") is None
    assert u.choose_update_download(_release(names=ALL_ASSETS), u.INSTALL_FROZEN_OTHER) is None


def test_atom_feed_without_assets_builds_canonical_url():
    url, name = u.choose_update_download(_release(names=()), u.INSTALL_WINDOWS_SETUP)
    assert name == "Fitbauer-v9.0.0-windows-x64-setup.exe"
    assert url == f"{u.RELEASE_DOWNLOAD_URL}/v9.0.0/{name}"


def test_source_falls_back_to_old_zip_names():
    rel = _release(names=("Mossbauer-v9.0.0.zip",))
    _, name = u.choose_update_download(rel, u.INSTALL_SOURCE)
    assert name == "Mossbauer-v9.0.0.zip"


# ── Aplicar la actualización ─────────────────────────────────────────────────

@pytest.mark.skipif(sys.platform == "win32", reason="ruta POSIX")
def test_replace_executable_posix(tmp_path):
    current = tmp_path / "Fitbauer.AppImage"
    current.write_bytes(b"old")
    new = tmp_path / "download" / "Fitbauer-v9.AppImage"
    new.parent.mkdir()
    new.write_bytes(b"new")
    assert u.replace_executable(new, current) == current
    assert current.read_bytes() == b"new"
    assert os.access(current, os.X_OK)
    assert not current.with_name(current.name + ".new").exists()


def test_replace_executable_windows_keeps_old_until_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(u.sys, "platform", "win32")
    current = tmp_path / "Fitbauer.exe"
    current.write_bytes(b"old")
    new = tmp_path / "Fitbauer-v9.exe"
    new.write_bytes(b"new")
    u.replace_executable(new, current)
    assert current.read_bytes() == b"new"
    old = current.with_name("Fitbauer.exe.old")
    assert old.read_bytes() == b"old"

    monkeypatch.setattr(u, "current_executable", lambda kind, environ=None: current)
    u.cleanup_previous_update(u.INSTALL_WINDOWS_PORTABLE)
    assert not old.exists()
    assert current.exists()


def test_relaunch_environment_resets_pyinstaller_and_appimage():
    env = u.relaunch_environment({
        "LD_LIBRARY_PATH": "/tmp/_MEI/lib", "LD_LIBRARY_PATH_ORIG": "/usr/local/lib",
        "APPIMAGE": "/a.AppImage", "APPDIR": "/tmp/.mount", "HOME": "/home/x",
    })
    assert env["LD_LIBRARY_PATH"] == "/usr/local/lib"
    assert "LD_LIBRARY_PATH_ORIG" not in env
    assert "APPIMAGE" not in env and "APPDIR" not in env
    assert env["HOME"] == "/home/x"
    assert env["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
    env2 = u.relaunch_environment({"LD_LIBRARY_PATH": "/tmp/_MEI/lib"})
    assert "LD_LIBRARY_PATH" not in env2


def test_macos_swap_script_waits_swaps_and_reopens():
    script = u.macos_swap_script(4242, Path("/Applications/.Fitbauer-update.app"),
                                 Path("/Applications/My Apps/Fitbauer.app"))
    assert "kill -0 4242" in script
    assert "'/Applications/My Apps/Fitbauer.app'" in script  # rutas con espacios
    assert script.index("mv ") < script.index("open ")
    assert "com.apple.quarantine" in script


def test_pip_is_skipped_in_frozen_builds(tmp_path, monkeypatch):
    (tmp_path / "requirements.txt").write_text("numpy\n")
    monkeypatch.setattr(u.sys, "frozen", True, raising=False)
    called = []
    monkeypatch.setattr(u.subprocess, "run", lambda *a, **k: called.append(a))
    assert u._pip_install_requirements(tmp_path) == ""
    u.check_requirements_if_needed(tmp_path, tmp_path / "cfg")
    assert called == []
