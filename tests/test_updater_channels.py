"""Actualizaciones entre betas (rc) y versiones finales.

Todos los saltos posibles con una lista de releases simulada (sin red): qué se
ofrece en cada canal, qué canal vale si el usuario no eligió ninguno y qué
dice la comprobación cuando la copia es una beta más nueva que lo publicado.
"""
from __future__ import annotations

import json

import pytest

import mossbauer_updater as u
from mossbauer_updater import ReleaseInfo


def _release(tag: str) -> ReleaseInfo:
    return ReleaseInfo(tag=tag, name=tag, html_url="", body="", zipball_url="",
                       assets=[], prerelease=u._is_prerelease_tag(tag), draft=False)


def _offer(monkeypatch, current: str, tags: list[str], channel: str) -> str:
    releases = [_release(t) for t in tags]
    monkeypatch.setattr(u, "_releases_via_api", lambda timeout: releases)
    latest = u.latest_release(include_prereleases=(channel == "all"))
    return latest.tag if u.is_newer(latest.tag, current) else "-"


@pytest.mark.parametrize("current, tags, stable, all_", [
    ("6.0.0", ["v6.0.0", "v6.1.0-rc3"], "-", "v6.1.0-rc3"),
    ("6.0.0", ["v6.0.0", "v6.1.0-rc3", "v6.1.0"], "v6.1.0", "v6.1.0"),
    ("6.1.0-rc3", ["v6.0.0", "v6.1.0-rc3"], "-", "-"),
    ("6.1.0-rc3", ["v6.0.0", "v6.1.0-rc3", "v6.1.0-rc4"], "-", "v6.1.0-rc4"),
    ("6.1.0-rc3", ["v6.0.0", "v6.1.0-rc4", "v6.1.0"], "v6.1.0", "v6.1.0"),
    ("6.1.0", ["v6.1.0", "v6.2.0-rc1"], "-", "v6.2.0-rc1"),
    ("6.2.0-rc1", ["v6.1.0", "v6.2.0-rc1"], "-", "-"),
    ("6.1.0-rc9", ["v6.0.0", "v6.1.0-rc10"], "-", "v6.1.0-rc10"),
])
def test_saltos_entre_betas_y_finales(monkeypatch, current, tags, stable, all_):
    assert _offer(monkeypatch, current, tags, "stable") == stable
    assert _offer(monkeypatch, current, tags, "all") == all_


def test_canal_por_defecto_segun_la_copia(tmp_path):
    """Sin canal elegido: betas en una beta, solo finales en una final. El
    elegido manda siempre."""
    sin_fichero = u.load_update_settings(tmp_path)
    assert "channel" not in sin_fichero
    assert u.update_channel(sin_fichero, "6.1.0-rc3") == "all"
    assert u.update_channel(sin_fichero, "6.1.0") == "stable"
    u.save_update_settings(tmp_path, {"channel": "stable"})
    elegido = u.load_update_settings(tmp_path)
    assert u.update_channel(elegido, "6.1.0-rc3") == "stable"
    (tmp_path / "update_settings.json").write_text(json.dumps({"channel": "all"}))
    assert u.update_channel(u.load_update_settings(tmp_path), "6.1.0") == "all"


@pytest.mark.parametrize("latest, current, expected", [
    ("v6.1.0", "6.1.0-rc3", "newer"),
    ("v6.1.0", "6.1.0", "up_to_date"),
    ("v6.1.0", "6.2.0-rc1", "beta_ahead"),     # beta más nueva que la estable
    ("v6.1.0-rc3", "6.1.0-rc3", "up_to_date"),
    ("v6.0.0", "6.1.0", "up_to_date"),         # una final no es «beta adelantada»
])
def test_que_se_dice_tras_comprobar(latest, current, expected):
    assert u.update_offer(latest, current) == expected


def test_la_ventana_avisa_de_beta_adelantada(qapp, monkeypatch):
    """Con la 6.2.0-rc1 y la estable en la 6.1.0, el aviso no es «al día»:
    dice que es una beta más nueva y que llegará la próxima final."""
    import mossbauer_qt as mq
    from PySide6 import QtWidgets
    from gui import updates
    from mossbauer_i18n import tr

    vistos: list[str] = []
    ok = QtWidgets.QMessageBox.StandardButton.Ok
    for name in ("warning", "critical", "question"):        # nada modal
        monkeypatch.setattr(QtWidgets.QMessageBox, name,
                            staticmethod(lambda *a, **k: ok), raising=False)
    monkeypatch.setattr(QtWidgets.QMessageBox, "information",
                        staticmethod(lambda _p, _t, msg, *a, **k: vistos.append(msg)))
    monkeypatch.setattr(updates, "full_version", lambda: "6.2.0-rc1")
    monkeypatch.setattr(updates, "load_update_settings", lambda _d: {"channel": "stable"})
    monkeypatch.setattr(mq, "latest_release",
                        lambda include_prereleases=False: _release("v6.1.0"))

    class _Sync:
        def __init__(self, target, daemon=None):
            self._target = target

        def start(self):
            self._target()

    win = mq.MossbauerQtWindow()
    # Después de crear la ventana: solo el hilo de la comprobación va en línea.
    monkeypatch.setattr(mq, "threading", type("T", (), {"Thread": _Sync}))
    try:
        win._run_in_ui_thread = lambda fn: fn()
        win.check_for_updates(silent=False)
        assert vistos == [tr("updates.beta_ahead", version="6.2.0-rc1", latest="6.1.0",
                             channel=tr("updates.channel_txt_stable"))]
        assert "6.2.0-rc1" in vistos[0] and "6.1.0" in vistos[0]
    finally:
        win.mark_saved()
        win.close()
        win.deleteLater()
