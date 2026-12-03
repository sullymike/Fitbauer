"""Informe PDF de una serie: un documento con todo lo que enseña la ventana.

Portada con la plantilla, cómo se leyeron los ficheros, las opciones y la
tabla de la serie; la cascada de espectros (y de distribuciones); las
figuras de evolución con la tabla de sus valores; y una página por fichero
ajustado con su espectro, su diagnóstico y sus parámetros. Las figuras las
dibuja la propia ventana (mismas funciones que sus pestañas), así que el
informe enseña exactamente lo mismo.
"""
from __future__ import annotations

import html
import re
import textwrap
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from mossbauer_i18n import tr
from core.plot_styles import component_style

if TYPE_CHECKING:  # pragma: no cover
    from gui.series_window import SeriesWindow

A4 = (8.27, 11.69)
LEFT, RIGHT, TOP = 0.06, 0.94, 0.95
BLUE, DARK, GREY, ZEBRA, BORDER = "#1e40af", "#1f2937", "#64748b", "#f5f8ff", "#d1d5db"
VERDICT_COLOR = {"ok": "#15803d", "warn": "#c2410c", "fail": "#b91c1c"}
VERDICT_MARK = {"ok": "✓", "warn": "⚠", "fail": "✗"}
ROW_H = 0.019


def _plain(text: str) -> str:
    """Texto de una etiqueta con HTML (``<br>``, ``<b>``…) como texto plano."""
    text = re.sub(r"<br\s*/?>", "\n", text or "")
    return html.unescape(re.sub(r"<[^>]+>", "", text))


def _page():
    from matplotlib.figure import Figure
    fig = Figure(figsize=A4, dpi=100, facecolor="white")
    return fig


def _text_axes(fig):
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    return ax


def _footer(fig, title: str, n: int) -> None:
    fig.text(0.5, 0.015, f"Fitbauer · {title} · {n}", ha="center", va="bottom",
             fontsize=7, color=GREY)


def _wrap(ax, x, y, text, *, width=110, size=8.5, color=DARK, weight="normal",
          line=0.0155) -> float:
    for para in str(text).split("\n"):
        for ln in textwrap.wrap(para, width=width) or [""]:
            ax.text(x, y, ln, fontsize=size, color=color, fontweight=weight,
                    va="top", ha="left")
            y -= line
    return y


def _table(ax, y, header, rows, fracs, *, size=7.2, colors=None) -> float:
    from matplotlib.patches import Rectangle
    w = RIGHT - LEFT
    xs = [LEFT]
    for f in fracs[:-1]:
        xs.append(xs[-1] + f * w)
    ax.add_patch(Rectangle((LEFT, y - ROW_H), w, ROW_H, facecolor=BLUE, edgecolor="none"))
    for i, h in enumerate(header):
        ax.text(xs[i] + 0.004, y - ROW_H * 0.52, h, color="white", fontsize=size,
                fontweight="bold", va="center", ha="left")
    y -= ROW_H
    for r, row in enumerate(rows):
        ax.add_patch(Rectangle((LEFT, y - ROW_H), w, ROW_H,
                               facecolor=ZEBRA if r % 2 == 0 else "white",
                               edgecolor=BORDER, linewidth=0.25))
        for c, cell in enumerate(row):
            col = (colors[r][c] if colors and colors[r] and colors[r][c] else DARK)
            ax.text(xs[c] + 0.004, y - ROW_H * 0.52, str(cell), color=col,
                    fontsize=size, va="center", ha="left", clip_on=True)
        y -= ROW_H
    return y - 0.008


def _short(text: str, n: int) -> str:
    text = str(text)
    return text if len(text) <= n else text[:n - 1] + "…"


def _chunks(seq, n):
    for k in range(0, len(seq), n):
        yield seq[k:k + n]


def write_series_pdf(sw: "SeriesWindow", path: str | Path) -> int:
    """Escribe el informe de la serie ``sw`` en ``path``. Devuelve el número
    de páginas."""
    from matplotlib.backends.backend_pdf import PdfPages
    from core.constants import APP_VERSION
    from gui.series_window import _fmt, _meta_text

    title = tr("series.report_title")
    pages = []

    # ── Portada: plantilla, lectura, opciones y tabla de la serie ────────
    head = ["#", tr("batch.col_file"), tr("batch.col_meta"),
            tr("batch.col_status"), "χ²ᵣ", tr("series.col_diag"), tr("series.col_note")]
    fracs = [0.05, 0.27, 0.11, 0.13, 0.08, 0.16, 0.20]
    rows, colors = [], []
    for i, e in enumerate(sw.entries):
        res = (e.get("result") or {}) if e["status"] != "pending" else {}
        v = res.get("verdict")
        rows.append([str(i + 1), e["path"].name, _meta_text(e.get("metadata")),
                     tr(f"series.status_{e['status']}"),
                     _fmt((res.get("stats") or {}).get("red_chi2")) if res else "",
                     (VERDICT_MARK.get(v, "") + " " + tr(f"series.verdict_{v}")) if v else "",
                     str(e.get("note", ""))[:38]])
        colors.append([None] * 5 + [VERDICT_COLOR.get(v)] + [None])
    first = True
    for chunk_rows, chunk_cols in zip(_chunks(rows, 34) if rows else [[]],
                                      _chunks(colors, 34) if colors else [[]]):
        fig = _page()
        ax = _text_axes(fig)
        y = TOP
        if first:
            ax.text(LEFT, y, title, fontsize=17, fontweight="bold", color=BLUE, va="top")
            y -= 0.035
            y = _wrap(ax, LEFT, y, tr("series.report_generated",
                                      date=datetime.now().strftime("%Y-%m-%d %H:%M"),
                                      version=APP_VERSION), color=GREY)
            y -= 0.012
            tpl = (sw._dist_template_text() if sw.mode == "distribution"
                   else sw._components_text(sw.template))
            y = _wrap(ax, LEFT, y, f"{tr('series.report_template')}: {tpl}", weight="bold")
            if sw.template_source:
                y = _wrap(ax, LEFT, y, _plain(tr("series.template_from",
                                                 name=sw.template_source)), color=GREY)
            for k, e in enumerate(sw.entries):
                if e.get("new_template") is not None:
                    y = _wrap(ax, LEFT, y, _plain(tr("series.template_from_n", n=k + 1))
                              + " " + sw._components_text(e["new_template"]))
            if sw.reading is not None:
                y = _wrap(ax, LEFT, y, _plain(sw.reading_text()), color=GREY)
            opts = [sw.chain_prev.text() if sw.chain_prev.isChecked() else sw.chain_tpl.text()]
            if sw.chk_stop_bad.isChecked():
                opts.append(sw.chk_stop_bad.text())
            y = _wrap(ax, LEFT, y, " · ".join(opts), color=GREY)
            counts = {s: sum(1 for e in sw.entries if e["status"] == s)
                      for s in ("ok", "review", "failed", "rejected", "pending")}
            y -= 0.006
            y = _wrap(ax, LEFT, y, tr("series.summary", **counts, n=len(sw.entries)),
                      weight="bold")
            y -= 0.012
            first = False
        _table(ax, y, head, chunk_rows, fracs, colors=chunk_cols)
        pages.append(fig)

    shown = sw._shown_entries()
    fitted = [i for i in shown if sw.entries[i].get("result")]

    # ── Cascada de espectros (y de distribuciones) ───────────────────────
    if shown:
        fig = _page()
        if sw.mode == "distribution" and fitted:
            sw.draw_cascade(fig.add_axes([0.10, 0.52, 0.78, 0.42]), shown)
            sw.draw_distributions(fig.add_axes([0.10, 0.06, 0.78, 0.40]), fitted)
        else:
            sw.draw_cascade(fig.add_axes([0.10, 0.06, 0.78, 0.88]), shown)
        pages.append(fig)

    # ── Evolución: figuras y sus valores ────────────────────────────────
    keys = sw.selected_keys()
    if fitted and keys:
        fig = _page()
        fig.subplots_adjust(left=0.12, right=0.95, top=0.93, bottom=0.07,
                            hspace=0.35, wspace=0.35)
        sw.draw_evolution(fig, keys, highlight=False)
        fig.suptitle(tr("series.tab_evolution"), fontsize=12, color=BLUE)
        pages.append(fig)
        head_t, rows_t = sw.evolution_table()
        # La tabla de la pestaña lleva valor y error en columnas: aquí, juntos;
        # de cuatro en cuatro magnitudes, una tabla debajo de otra.
        names = head_t[2::2]
        fig = _page()
        ax = _text_axes(fig)
        ax.text(LEFT, TOP, tr("series.report_values"), fontsize=12, color=BLUE,
                fontweight="bold", va="top")
        y = TOP - 0.04
        for kk in _chunks(list(range(len(names))), 4):
            hdr = [head_t[0], head_t[1]] + [_short(names[k], 30) for k in kk]
            body = []
            for r in rows_t:
                cells = [str(r[0]), _meta_text(r[1])]
                for k in kk:
                    val, err = r[2 + 2 * k], r[3 + 2 * k]
                    cells.append("" if val in ("", None) else
                                 _fmt(val, 5) + (f" ± {float(err):.2g}" if err not in ("", None)
                                                 else ""))
                body.append(cells)
            fr = [0.22, 0.10] + [0.17] * len(kk)
            for part in _chunks(body, 40):
                if y - ROW_H * (len(part) + 1) < 0.05:
                    pages.append(fig)
                    fig = _page()
                    ax = _text_axes(fig)
                    y = TOP
                y = _table(ax, y, hdr, part, fr, size=6.4) - 0.01
        pages.append(fig)

    # ── Una página por fichero ajustado ──────────────────────────────────
    for i in fitted:
        pages.extend(_entry_page(sw, i))

    with PdfPages(str(path)) as pdf:
        for n, fig in enumerate(pages, start=1):
            _footer(fig, title, n)
            pdf.savefig(fig)
    return len(pages)


def _entry_page(sw, i: int):
    from gui.series_window import _fmt, _meta_text
    e = sw.entries[i]
    res = e.get("result") or {}
    fig = _page()
    ax = _text_axes(fig)
    v = res.get("verdict")
    meta = _meta_text(e.get("metadata"))
    ax.text(LEFT, TOP, f"{i + 1}. {e['path'].name}" + (f" · {meta}" if meta else ""),
            fontsize=13, fontweight="bold", color=BLUE, va="top")
    chi = (res.get("stats") or {}).get("red_chi2")
    ax.text(LEFT, TOP - 0.028,
            f"{tr('series.status_' + e['status'])} · χ²ᵣ = {_fmt(chi)} · "
            f"{VERDICT_MARK.get(v, '')} {tr(f'series.verdict_{v}') if v else ''}",
            fontsize=9, color=VERDICT_COLOR.get(v, DARK), va="top")
    dist = bool(res.get("curves"))
    top = 0.88
    h_spec = 0.30 if dist else 0.36
    a1 = fig.add_axes([0.10, top - h_spec, 0.85, h_spec])
    a2 = fig.add_axes([0.10, top - h_spec - 0.07, 0.85, 0.06], sharex=a1)
    try:
        c = sw.curves(e)
    except Exception:
        c = None
    s = sw._style()
    colors = sw._component_colors()
    if c is not None:
        vv, yy, rec = c
        mv = rec.model_v if rec.model_v is not None else vv
        a1.plot(vv, yy, ".", ms=2.2, color=s.get("data", "#2563eb"), alpha=0.7)
        for comp in rec.components:
            col, ls = (("#2563eb", "-") if comp.idx == 0
                       else component_style(s, comp.idx, colors))
            a1.plot(mv, comp.y, linestyle=ls, lw=0.9, color=col, alpha=0.9)
        a1.plot(mv, rec.model_dense, "-", lw=1.3, color=s.get("model", "#dc2626"))
        resid = np.asarray(rec.residual, float)
        a2.plot(vv[:len(resid)], resid, "-", lw=0.6, color="#475569")
        a2.axhline(0, color="#94a3b8", lw=0.6)
    a1.tick_params(labelsize=7, labelbottom=False)
    a1.grid(True, alpha=0.25)
    a2.tick_params(labelsize=6)
    a2.set_xlabel(tr("plot.velocity_xlabel"), fontsize=8)
    y = top - h_spec - 0.115
    cv = res.get("curves") or {}
    if dist and cv.get("x"):
        a3 = fig.add_axes([0.10, y - 0.15, 0.85, 0.14])
        x, p = np.asarray(cv["x"], float), np.asarray(cv["p"], float)
        if cv.get("p_sigma"):
            ps = np.asarray(cv["p_sigma"], float)
            a3.fill_between(x, p - ps, p + ps, step="mid", color="#2563eb", alpha=0.2, lw=0)
        a3.step(x, p, where="mid", color="#2563eb", lw=1.2)
        a3.set_xlabel({"bhf": "BHF (T)", "quad": "ΔEQ (mm/s)",
                       "delta": "IS (mm/s)"}.get(cv.get("variable"), "x"), fontsize=8)
        a3.tick_params(labelsize=7)
        a3.grid(True, alpha=0.25)
        y -= 0.21
    origin = _plain(sw._origin_text(e))
    if origin:
        y = _wrap(ax, LEFT, y, origin, color=GREY, size=8)
    bad = [d for d in res.get("diagnostics") or [] if d.get("status") in ("warn", "fail")]
    for d in bad:
        mark = "✗" if d["status"] == "fail" else "⚠"
        y = _wrap(ax, LEFT, y, f"{mark} {d['title']}: {d['value']} "
                  f"({tr('series.threshold')}: {d['threshold']})",
                  color=VERDICT_COLOR["fail" if d["status"] == "fail" else "warn"], size=8)
        if d.get("action"):
            y = _wrap(ax, LEFT + 0.02, y, "→ " + d["action"], size=7.5, color=GREY, width=118)
    if e.get("note"):
        y = _wrap(ax, LEFT, y, f"{tr('series.col_note')}: {e['note']}", size=8)
    figs = [fig]
    head, rows = sw.params_rows(e)
    if rows:
        y -= 0.008
        n = len(head)
        fr = ([0.5, 0.5] if n == 2 else [0.20] + [0.64 / (n - 2)] * (n - 2) + [0.16])
        while rows:
            room = int((y - 0.05) / ROW_H) - 1
            if room < 2:
                # No cabe aquí: sigue en otra página.
                fig = _page()
                ax = _text_axes(fig)
                ax.text(LEFT, TOP, f"{i + 1}. {e['path'].name} ({tr('series.report_cont')})",
                        fontsize=11, fontweight="bold", color=BLUE, va="top")
                figs.append(fig)
                y = TOP - 0.035
                continue
            y = _table(ax, y, head, rows[:room], fr, size=7)
            rows = rows[room:]
    return figs
