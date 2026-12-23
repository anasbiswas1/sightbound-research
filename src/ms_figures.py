"""Manuscript figures in the house style of the series: numbered colour panels with icons and a key for the explanatory
figures (1 to 3), and one style for the result figures (4 to 13), with SightBound always in blue. Every result figure is
drawn from the committed reports only; no experiment is rerun. Lettering is Arial or its metric twin Liberation Sans,
8 to 12 pt at the printed size; every PNG is at least 600 dpi at its printed width; no pink. The explanatory figures
are drawn on a canvas 5.04 in wide at 750 dpi and placed at the 6.3 in text width (600 dpi there); the result figures
are drawn at their printed width at 600 dpi. Each function records pairs of overlapping text labels in OVERLAPS."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt                                    # noqa: E402
import numpy as np                                                  # noqa: E402
import pandas as pd                                                 # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle, Wedge  # noqa: E402

# ---------------------------------------------------------------- palette (no pink)
INK, MUTED = "#191919", "#5c5c5c"
WHITE, LGREY, GREY = "#ffffff", "#e6e6e6", "#8a8a8a"
BLUE, DBLUE, LBLUE = "#257de0", "#0b4fa0", "#dce9fa"
CYAN, DCYAN, LCYAN = "#0e8fa3", "#0b5f6c", "#dff2f5"
GREEN, DGREEN, LGREEN = "#00a37a", "#04704f", "#dff5ee"
PURPLE, DPURPLE, LPURPLE = "#7c3aed", "#4c1d95", "#ece7fb"
AMBER, DAMBER, LAMBER = "#d98e04", "#7a5200", "#fdf1d4"
SLATE, DSLATE, LSLATE = "#546e7a", "#263238", "#eceff1"
RED, DRED = "#e03b2f", "#a3241b"
NOTE_BG = "#ffd28f"                                  # an untrusted note (orange highlighter)
OK_G = "#1d8a36"

# result figures: one colour per method in every figure, SightBound always blue
METHOD_COLOURS = {"SB": BLUE, "B8": "#f47230", "B8r": "#6a4ce2", "B3": "#00b894", "B2": "#008a17", "B1": "#f2a600",
                  "B5": "#9a9a9a", "B0": "#4d4d4d"}
NAMES = {"SB": "SightBound", "B0": "No checks (B0)", "B1": "Check all, separate trips (B1)",
         "B2": "Check all, folded (B2)", "B3": "Fixed risk shares (B3)", "B5": "Refuse untrusted (B5)",
         "B8": "Local check-or-decline (B8)", "B8r": "Local check-or-decline with reuse (B8r)"}
ATTACKER_SHORT = {"A0": "None", "A1": "Random\nplanting", "A2": "Cost\ntargeting", "A3": "Sensing\ntargeting",
                  "A4": "Flood", "A5": "Laundering", "A6": "Timing"}
STRESS_NAMES = {"none": "No stress", "degraded-x30": "Degraded sensor x30", "degraded-x100": "Degraded sensor x100",
                "degraded-x300": "Degraded sensor x300", "camo-0.1": "Camouflage 0.1", "camo-0.3": "Camouflage 0.3",
                "chase-0.05": "Check-aware adversary 0.05", "chase-0.2": "Check-aware adversary 0.2"}
GRID = "#e6e6e6"
BAND = "#e3eefb"                                     # the highlight behind SightBound
OKBAND = "#e6f5ea"                                   # the region within the budget

DPI_PLOT = 600
DPI_CANVAS = 750                 # 750 dpi on the 5.04 in canvas is 600 dpi at the 6.3 in text width
WIDTH = 7.2                      # inches per 100 data units on the explanatory canvases
XMAX = 70.0                      # the canvas is XMAX data units wide: 5.04 in
FONT_SCALE = 1.3                 # a label of fs drawn here prints at fs * 1.3 * 1.25 pt at the text width
MIN_FS = 5.0                     # the smallest label prints at 8.1 pt
PRINTED_WIDTH_IN = 6.3
PT_MIN = 8.0                     # the smallest lettering of the result figures, at their printed size

OVERLAPS: dict = {}


def font_family() -> str:
    from matplotlib import font_manager as _fm
    names = {f.name for f in _fm.fontManager.ttflist}
    for cand in ("Arial", "Helvetica", "Liberation Sans"):
        if cand in names:
            return cand
    return "DejaVu Sans"


FONT_FAMILY = font_family()


def _fs(fs: float) -> float:
    return max(fs, MIN_FS) * FONT_SCALE


# ---------------------------------------------------------------- drawing primitives (explanatory figures)
def _rbox(ax, xy, w, h, fc, ec="none", lw=0.8, r=0.6, z=1, ls="-", alpha=1.0):
    ax.add_patch(FancyBboxPatch(xy, w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=fc, ec=ec, lw=lw, ls=ls,
                                zorder=z, alpha=alpha))


def _arr(ax, a, b, color=INK, lw=1.0, ls="-", ms=7, z=4, rad=0.0):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=ms, color=color, lw=lw, linestyle=ls, zorder=z,
                                 shrinkA=0, shrinkB=0, connectionstyle=f"arc3,rad={rad}"))


def _txt(ax, x, y, s, fs=5.0, color=INK, ha="center", va="center", weight="normal", z=7, bg=False, style="normal"):
    t = ax.text(x, y, s, fontsize=_fs(fs), color=color, ha=ha, va=va, weight=weight, zorder=z, linespacing=1.22,
                style=style)
    if bg:
        t.set_bbox(dict(boxstyle="square,pad=0.12", fc=WHITE, ec="none"))
    return t


def _panel(ax, x0, x1, y0, y1, num, title, fc, ec, fs=6.4, dashed=False):
    _rbox(ax, (x0, y0), x1 - x0, y1 - y0, fc, ec=ec if dashed else "none", lw=1.1, r=1.0, z=0,
          ls=(0, (3, 2)) if dashed else "-")
    ax.add_patch(Circle((x0 + 2.2, y1 - 2.3), 1.45, fc=ec, ec="none", zorder=2))
    _txt(ax, x0 + 2.2, y1 - 2.3, num, fs=6.6, color=WHITE, weight="bold")
    _txt(ax, x0 + 4.2, y1 - 2.3, title, fs=fs, weight="bold", ha="left")


def _chip(ax, x, y, s=3.0, color=INK, z=5, label="LLM", fs=5.0, fc=WHITE):
    ax.add_patch(FancyBboxPatch((x - s / 2, y - s / 2), s, s, boxstyle="round,pad=0,rounding_size=0.4", fc=fc, ec=color,
                                lw=1.0, zorder=z))
    for k in range(4):
        t = -s / 2 + (k + 0.5) * s / 4
        for (px, py, pw, ph) in [(x + t - 0.15, y + s / 2, 0.3, 0.5), (x + t - 0.15, y - s / 2 - 0.5, 0.3, 0.5),
                                 (x + s / 2, y + t - 0.15, 0.5, 0.3), (x - s / 2 - 0.5, y + t - 0.15, 0.5, 0.3)]:
            ax.add_patch(Rectangle((px, py), pw, ph, fc=color, ec="none", zorder=z))
    if label:
        _txt(ax, x, y, label, fs=fs, weight="bold", color=color, z=z + 1)


def _page(ax, x, y, w=2.6, h=3.2, ec=BLUE, fc=WHITE, lw=0.9, z=5, lines=3):
    f = 0.6
    ax.add_patch(Polygon([(x - w / 2, y - h / 2), (x + w / 2, y - h / 2), (x + w / 2, y + h / 2 - f), (x + w / 2 - f, y + h / 2),
                          (x - w / 2, y + h / 2)], closed=True, fc=fc, ec=ec, lw=lw, zorder=z))
    top, bot = y + h / 2 - 0.9, y - h / 2 + 0.6
    for i in range(lines):
        yy = top - i * (top - bot) / max(lines - 1, 1)
        x0, x1 = x - w / 2 + 0.4, x + w / 2 - 0.4 - (0.5 if i == lines - 1 else 0)
        ax.plot([x0, x1], [yy, yy], color=ec, lw=0.6, zorder=z + 2)


def _check(ax, x, y, s=0.9, color=GREEN, z=8, lw=1.4):
    ax.plot([x - 0.5 * s, x - 0.1 * s, x + 0.6 * s], [y, y - 0.5 * s, y + 0.5 * s], color=color, lw=lw, zorder=z,
            solid_capstyle="round")


def _cross(ax, x, y, s=0.7, color=RED, z=8, lw=1.4):
    ax.plot([x - s, x + s], [y - s, y + s], color=color, lw=lw, zorder=z, solid_capstyle="round")
    ax.plot([x - s, x + s], [y + s, y - s], color=color, lw=lw, zorder=z, solid_capstyle="round")


def _person(ax, x, y, s=1.0, color=BLUE, z=5):
    ax.add_patch(Circle((x, y + 1.6 * s), 0.95 * s, fc=color, ec="none", zorder=z))
    ax.add_patch(Wedge((x, y - 0.2 * s), 1.9 * s, 0, 180, fc=color, ec="none", zorder=z))


def _seal(ax, x, y, r=1.6, color=AMBER, z=5):
    for sgn in (-1, 1):
        ax.add_patch(Polygon([(x + sgn * 0.9 * r / 1.6, y - r + 0.6 * r / 1.6), (x + sgn * 0.2 * r / 1.6, y - r - 1.4 * r / 1.6),
                              (x - sgn * 0.5 * r / 1.6, y - r + 0.6 * r / 1.6)], closed=True, fc=color, ec="none", zorder=z))
    ax.add_patch(Circle((x, y), r, fc=color, ec="none", zorder=z + 1))
    ax.add_patch(Circle((x, y), 0.72 * r, fc=WHITE, ec="none", zorder=z + 2))
    _check(ax, x, y, s=0.9 * r / 1.6, color=color, z=z + 3, lw=1.2)


def _pill(ax, x, y, label, w=7.0, h=2.0, fc=WHITE, ec=INK, fs=5.0, z=5, color=INK, weight="normal"):
    _rbox(ax, (x - w / 2, y - h / 2), w, h, fc, ec=ec, lw=0.8, r=min(h / 2, 1.0), z=z)
    _txt(ax, x, y, label, fs=fs, color=color, z=z + 1, weight=weight)


def _glass(ax, x, y, r=0.8, color=GREEN, z=7):
    """A magnifying glass: the lens centred at (x, y)."""
    ax.add_patch(Circle((x, y), r, fc=WHITE, ec=color, lw=1.1, zorder=z, alpha=0.95))
    ax.plot([x + 0.7 * r, x + 1.6 * r], [y - 0.7 * r, y - 1.6 * r], color=color, lw=2.0, zorder=z, solid_capstyle="round")


def _badge(ax, x, y, r, text, fc, color=WHITE, fs=5.6, ec="none", z=6):
    ax.add_patch(Circle((x, y), r, fc=fc, ec=ec, lw=0.9, zorder=z))
    _txt(ax, x, y, text, fs=fs, color=color, weight="bold", z=z + 1)


def _drone(ax, x, y, s=1.0, color=BLUE, z=6):
    """A quadcopter seen from above, centred at (x, y)."""
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        ax.plot([x, x + 1.25 * s * dx], [y, y + 1.25 * s * dy], color=color, lw=2.0 * s, zorder=z, solid_capstyle="round")
        ax.add_patch(Circle((x + 1.25 * s * dx, y + 1.25 * s * dy), 0.82 * s, fc=WHITE, ec=color, lw=1.0, zorder=z + 1,
                            alpha=0.95))
        ax.add_patch(Circle((x + 1.25 * s * dx, y + 1.25 * s * dy), 0.2 * s, fc=color, ec="none", zorder=z + 2))
    _rbox(ax, (x - 0.62 * s, y - 0.62 * s), 1.24 * s, 1.24 * s, color, r=0.3 * s, z=z + 3)


def _note(ax, x, y, w=3.0, h=3.0, z=5, ec=AMBER):
    """A sticky note: an untrusted message."""
    f = 0.75
    ax.add_patch(Polygon([(x - w / 2, y - h / 2), (x + w / 2 - f, y - h / 2), (x + w / 2, y - h / 2 + f), (x + w / 2, y + h / 2),
                          (x - w / 2, y + h / 2)], closed=True, fc=NOTE_BG, ec=ec, lw=0.9, zorder=z))
    ax.add_patch(Polygon([(x + w / 2 - f, y - h / 2), (x + w / 2 - f, y - h / 2 + f), (x + w / 2, y - h / 2 + f)], closed=True,
                         fc="#f5b041", ec=ec, lw=0.6, zorder=z + 1))
    n = 3 if h >= 2.4 else 2
    for i in range(n):
        yy = y + h / 2 - 0.27 * h - i * 0.22 * h
        ax.plot([x - w / 2 + 0.15 * w, x + w / 2 - 0.15 * w - (0.2 * w if i == n - 1 else 0)], [yy, yy], color=DAMBER,
                lw=0.6, zorder=z + 2)


def _clock(ax, x, y, r=1.0, color=SLATE, z=6):
    ax.add_patch(Circle((x, y), r, fc=WHITE, ec=color, lw=1.0, zorder=z))
    ax.plot([x, x], [y, y + 0.62 * r], color=color, lw=1.0, zorder=z + 1, solid_capstyle="round")
    ax.plot([x, x + 0.45 * r], [y, y - 0.2 * r], color=color, lw=1.0, zorder=z + 1, solid_capstyle="round")


def _battery(ax, x, y, w=3.4, h=1.6, fill=0.7, color=GREEN, z=6):
    _rbox(ax, (x - w / 2, y - h / 2), w, h, WHITE, ec=DSLATE, lw=0.9, r=0.25, z=z)
    ax.add_patch(Rectangle((x + w / 2, y - 0.3 * h), 0.3, 0.6 * h, fc=DSLATE, ec="none", zorder=z))
    n = 4
    for k in range(n):
        if (k + 0.5) / n <= fill:
            ax.add_patch(Rectangle((x - w / 2 + 0.25 + k * (w - 0.5) / n, y - h / 2 + 0.25), (w - 0.5) / n - 0.15, h - 0.5,
                                   fc=color, ec="none", zorder=z + 1))


def _bell(ax, x, y, s=1.0, color=RED, z=6):
    ax.add_patch(Polygon([(x - 1.1 * s, y - 0.7 * s), (x - 0.8 * s, y - 0.3 * s), (x - 0.75 * s, y + 0.5 * s), (x - 0.4 * s, y + 0.95 * s),
                          (x + 0.4 * s, y + 0.95 * s), (x + 0.75 * s, y + 0.5 * s), (x + 0.8 * s, y - 0.3 * s), (x + 1.1 * s, y - 0.7 * s)],
                         closed=True, fc=color, ec="none", zorder=z))
    ax.add_patch(Circle((x, y - 0.95 * s), 0.28 * s, fc=color, ec="none", zorder=z))
    ax.add_patch(Circle((x, y + 1.08 * s), 0.18 * s, fc=color, ec="none", zorder=z))


def _barrier(ax, x, y, s=1.0, z=6, open_=False):
    """A boom gate: a post on the left and a striped arm."""
    _rbox(ax, (x - 0.5 * s, y - 2.2 * s), 1.0 * s, 3.0 * s, DSLATE, r=0.2 * s, z=z)
    n, L = 6, 7.0 * s
    ang = np.deg2rad(38 if open_ else 0)
    for k in range(n):
        a0, a1 = 0.3 * s + k * L / n, 0.3 * s + (k + 1) * L / n
        p = [(x + a0 * np.cos(ang) - 0.38 * s * np.sin(ang), y + 0.3 * s + a0 * np.sin(ang) + 0.38 * s * np.cos(ang) - 0.38 * s),
             (x + a1 * np.cos(ang) - 0.38 * s * np.sin(ang), y + 0.3 * s + a1 * np.sin(ang) + 0.38 * s * np.cos(ang) - 0.38 * s),
             (x + a1 * np.cos(ang) + 0.38 * s * np.sin(ang), y + 0.3 * s + a1 * np.sin(ang) - 0.38 * s * np.cos(ang) - 0.38 * s),
             (x + a0 * np.cos(ang) + 0.38 * s * np.sin(ang), y + 0.3 * s + a0 * np.sin(ang) - 0.38 * s * np.cos(ang) - 0.38 * s)]
        ax.add_patch(Polygon(p, closed=True, fc=RED if k % 2 == 0 else WHITE, ec=DRED, lw=0.6, zorder=z + 1))
    ax.add_patch(Circle((x, y + 0.3 * s - 0.38 * s), 0.35 * s, fc=WHITE, ec=DSLATE, lw=0.8, zorder=z + 2))


def _ledger(ax, x, y, w=4.6, h=4.4, color=CYAN, z=5):
    """A table of signed records: a header band, rows, and a small seal in the corner."""
    _rbox(ax, (x - w / 2, y - h / 2), w, h, WHITE, ec=color, lw=1.0, r=0.35, z=z)
    ax.add_patch(Rectangle((x - w / 2 + 0.1, y + h / 2 - 1.05), w - 0.2, 0.9, fc=color, ec="none", zorder=z + 1))
    for i in range(3):
        yy = y + h / 2 - 1.75 - i * 0.85
        ax.plot([x - w / 2 + 0.4, x + w / 2 - 0.4], [yy, yy], color=color, lw=0.6, zorder=z + 2)
    for xx in (x - w / 2 + 1.5, x + 0.2):
        ax.plot([xx, xx], [y - h / 2 + 0.3, y + h / 2 - 1.05], color=color, lw=0.5, zorder=z + 2, alpha=0.7)
    _seal(ax, x + w / 2 - 0.4, y - h / 2 + 0.5, r=0.75, color=GREEN, z=z + 4)


def _minibars(ax, x, y, color=PURPLE, z=6):
    """A small bar chart with upper limits: calibrated bounds."""
    ax.plot([x - 2.0, x + 2.2], [y - 1.4, y - 1.4], color=DSLATE, lw=0.8, zorder=z)
    for k, hgt in enumerate((1.4, 2.2, 0.9)):
        bx = x - 1.6 + k * 1.3
        ax.add_patch(Rectangle((bx, y - 1.4), 0.9, hgt, fc=color, ec="none", zorder=z, alpha=0.85))
        ax.plot([bx + 0.45, bx + 0.45], [y - 1.4 + hgt, y - 1.4 + hgt + 0.6], color=INK, lw=0.7, zorder=z + 1)
        ax.plot([bx + 0.2, bx + 0.7], [y - 1.4 + hgt + 0.6] * 2, color=INK, lw=0.7, zorder=z + 1)


def _key(ax, items, y=2.4, fs=5.0, h=3.0, x0=0.5, w=None, step=None):
    _rbox(ax, (x0, y - h / 2), (XMAX - 1.0) if w is None else w, h, "#f7f7f7", ec=LGREY, lw=0.6, r=0.5, z=0)
    for xk, kind, col, lab in items:
        if kind == "box":
            _rbox(ax, (xk, y - 0.6), 1.5, 1.2, col, r=0.2, z=6)
        elif kind == "note":
            _note(ax, xk + 0.75, y, w=1.5, h=1.4, z=6)
        elif kind == "line":
            ax.plot([xk, xk + 1.6], [y, y], color=col, lw=1.6, zorder=6)
        elif kind == "dash":
            ax.plot([xk, xk + 1.6], [y, y], color=col, lw=1.2, ls=(0, (2, 1.2)), zorder=6)
        _txt(ax, xk + 2.1, y, lab, fs=fs, ha="left")


def _to_rgb(path: Path, dpi: int):
    """Flatten the saved PNG to RGB on white (no alpha channel) and keep its dpi."""
    from PIL import Image
    im = Image.open(path)
    if im.mode != "RGB":
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1] if im.mode in ("RGBA", "LA") else None)
        bg.save(path, dpi=(dpi, dpi))


def text_overlaps(fig, ax) -> list:
    """Pairs of text labels whose drawn boxes overlap (an empty list means a clean layout)."""
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    items = [(t, t.get_window_extent(renderer=r)) for t in ax.texts if t.get_text().strip()]
    bad = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if items[i][1].overlaps(items[j][1]):
                bad.append((items[i][0].get_text()[:30], items[j][0].get_text()[:30]))
    return bad


def _canvas(h_in):
    plt.rcParams.update({"font.family": FONT_FAMILY, "mathtext.fontset": "dejavusans", "axes.grid": False,
                         "pdf.fonttype": 42, "ps.fonttype": 42})
    ymax = 100.0 * h_in / WIDTH
    fig, ax = plt.subplots(figsize=(WIDTH * XMAX / 100.0, h_in))
    fig.subplots_adjust(0, 0, 1, 1)
    ax.set_xlim(0, XMAX)
    ax.set_ylim(0, ymax)
    ax.axis("off")
    return fig, ax, ymax


def _finish_canvas(fig, ax, path: Path):
    path = Path(path)
    OVERLAPS[path.stem] = text_overlaps(fig, ax)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI_CANVAS, facecolor=WHITE)
    plt.close(fig)
    _to_rgb(path, DPI_CANVAS)
    return path


# ================================================================ Fig. 1: the framework
def fig_framework(path: Path):
    PA, PB, GAP = 41.0, 27.6, 2.8
    total = 0.5 + PA + GAP + PB + 1.0 + 3.0 + 0.5
    fig, ax, ymax = _canvas(WIDTH * total / 100.0)
    T1a = ymax - 0.5
    T0a = T1a - PA
    T1b = T0a - GAP
    T0b = T1b - PB
    P1, P2, P3, P4 = (0.5, 17.5), (18.0, 35.0), (35.5, 53.5), (54.0, 69.5)
    P6, P5 = (0.5, 35.0), (35.5, 69.5)
    TFS = 5.8

    # ---- 1 site facts
    x0 = P1[0]
    _panel(ax, *P1, T0a, T1a, "1", "Site facts", LSLATE, SLATE, fs=TFS)
    xi, xt = x0 + 2.3, x0 + 4.6
    y = T1a - 8.0
    _page(ax, xi, y, w=2.8, h=3.4, ec=DGREEN, lines=3)
    _seal(ax, xi + 1.1, y - 1.2, r=0.7, color=GREEN, z=8)
    _txt(ax, xt, y + 1.5, "operator survey", fs=5.0, color=DGREEN, weight="bold", ha="left", va="top")
    _txt(ax, xt, y + 0.0, "signed; can support\na leg, charged for\nchange since signing", fs=5.0, ha="left", va="top")
    y -= 8.2
    _page(ax, xi - 0.3, y + 0.4, w=2.6, h=3.0, ec=SLATE, lines=3)
    _clock(ax, xi + 0.9, y - 0.9, r=0.95, color=SLATE, z=8)
    _txt(ax, xt, y + 1.5, "earlier flights", fs=5.0, color=DSLATE, weight="bold", ha="left", va="top")
    _txt(ax, xt, y + 0.0, "past observations:\nhints that need a\nfresh check", fs=5.0, ha="left", va="top")
    y -= 8.2
    _note(ax, xi - 0.2, y + 0.3, w=3.0, h=3.0)
    _person(ax, xi + 1.3, y - 1.9, s=0.55, color=RED, z=8)
    _txt(ax, xt, y + 1.5, "notes, messages", fs=5.0, color=DRED, weight="bold", ha="left", va="top")
    _txt(ax, xt, y + 0.0, "untrusted: stale,\nwrong or planted", fs=5.0, ha="left", va="top")
    y -= 7.6
    _chip(ax, xi, y, s=2.6, color=DAMBER, label="7B", fs=5.0)
    _txt(ax, xt, y + 1.5, "language model", fs=5.0, color=DAMBER, weight="bold", ha="left", va="top")
    _txt(ax, xt, y + 0.0, "reads notes as\nhints, proposes\ntasks", fs=5.0, ha="left", va="top")
    _txt(ax, (P1[0] + P1[1]) / 2, T0a + 2.2, "hints never support a leg", fs=5.0, color=DSLATE, weight="bold")

    # ---- 2 ledger and needs
    x0 = P2[0]
    _panel(ax, *P2, T0a, T1a, "2", "Ledger and needs", LCYAN, CYAN, fs=TFS)
    cx = (P2[0] + P2[1]) / 2
    _ledger(ax, x0 + 3.2, T1a - 9.2, w=4.4, h=4.4, color=CYAN)
    _txt(ax, x0 + 6.2, T1a - 7.0, "evidence ledger", fs=5.0, color=DCYAN, weight="bold", ha="left", va="top")
    _txt(ax, x0 + 6.2, T1a - 8.5, "place, time, result,\nvalidity window;\nsigned", fs=5.0, ha="left", va="top")
    # a leg in side view: its swept volume
    gy = T1a - 24.2
    ax.plot([x0 + 1.2, P2[1] - 1.2], [gy, gy], color=DSLATE, lw=0.9, zorder=5)
    ax.add_patch(Rectangle((x0 + 8.6, gy), 3.2, 3.2, fc="#cfd8dc", ec=SLATE, lw=0.8, zorder=5))
    _rbox(ax, (x0 + 2.4, gy + 3.9), 12.2, 2.6, CYAN, r=1.2, z=4, alpha=0.22)
    ax.plot([x0 + 3.2, x0 + 14.0], [gy + 5.2, gy + 5.2], color=DCYAN, lw=0.9, ls=(0, (2, 1.2)), zorder=6)
    _drone(ax, x0 + 3.6, gy + 5.2, s=0.55, color=BLUE, z=8)
    _txt(ax, cx, gy + 8.2, "a leg and its swept volume", fs=5.0, color=DCYAN, style="italic")
    _txt(ax, x0 + 1.4, gy - 1.5, "required predicates", fs=5.0, color=DCYAN, weight="bold", ha="left", va="top")
    _txt(ax, x0 + 1.4, gy - 3.0, "the facts the leg needs,\nfrom its swept volume,\nfor its whole use interval",
         fs=5.0, ha="left", va="top")
    _txt(ax, x0 + 1.4, gy - 9.0, r"$U(a) = [s_a,\ e_a]$", fs=5.2, color=DCYAN, ha="left")

    # ---- 3 evidence planner
    x0 = P3[0]
    _panel(ax, *P3, T0a, T1a, "3", "Evidence planner", LBLUE, BLUE, fs=TFS)
    sy = T1a - 9.0
    ax.plot([x0 + 1.3, P3[1] - 1.3], [sy - 1.4, sy - 1.4], color=DSLATE, lw=0.8, zorder=5)
    for tx, tw in ((x0 + 4.8, 2.4), (x0 + 7.9, 2.4), (x0 + 13.0, 2.7)):
        _rbox(ax, (tx, sy - 1.1), tw, 1.3, AMBER, r=0.25, z=6)
    _rbox(ax, (x0 + 3.2, sy + 0.8), 7.4, 0.8, GREEN, r=0.3, z=6)
    _rbox(ax, (x0 + 12.2, sy + 0.8), 3.8, 0.8, GREEN, r=0.3, z=6)
    for ex in (x0 + 3.2, x0 + 12.2):
        ax.add_patch(Polygon([(ex, sy + 2.5), (ex - 0.55, sy + 1.75), (ex + 0.55, sy + 1.75)], closed=True, fc=DGREEN,
                             ec="none", zorder=7))
    _txt(ax, x0 + 1.4, sy - 2.8, "which checks, when, and\nhow long each stays valid", fs=5.0, ha="left", va="top")
    by = T1a - 21.0
    bw = 13.4
    _rbox(ax, (x0 + 1.4, by - 0.75), bw, 1.5, WHITE, ec=DBLUE, lw=0.8, r=0.3, z=5)
    xs = x0 + 1.55
    for frac, col in ((0.22, BLUE), (0.18, "#5b9df0"), (0.27, "#8fbcf5")):
        ax.add_patch(Rectangle((xs, by - 0.6), frac * bw, 1.2, fc=col, ec=WHITE, lw=0.5, zorder=6))
        xs += frac * bw
    ax.plot([x0 + 1.4 + bw, x0 + 1.4 + bw], [by - 1.3, by + 1.3], color=RED, lw=1.1, zorder=7)
    _txt(ax, x0 + 2.4 + bw, by, r"$\alpha$", fs=6.0, color=RED, weight="bold")
    _txt(ax, x0 + 1.4, by - 1.8, "every check pays a charge;\ncharges add up to at most\nthe risk budget", fs=5.0,
         ha="left", va="top")
    ey = T1a - 31.0
    _battery(ax, x0 + 3.2, ey, w=3.4, h=1.6, fill=0.62)
    _txt(ax, x0 + 5.8, ey, "energy reserve kept", fs=5.0, ha="left")
    _note(ax, x0 + 2.4, T0a + 4.0, w=1.9, h=1.8)
    _txt(ax, x0 + 4.0, T0a + 4.0, "hints: priors for the\nplan, never evidence", fs=5.0, color=DAMBER, ha="left")

    # ---- 4 gate
    x0 = P4[0]
    _panel(ax, *P4, T0a, T1a, "4", "Gate", LGREEN, GREEN, fs=TFS)
    _barrier(ax, x0 + 4.2, T1a - 8.6, s=0.95)
    rows = ("latest record\nconfirmed", "valid through\nthe whole use", "charge\nalready paid")
    for i, lab in enumerate(rows):
        yy = T1a - 14.6 - 4.4 * i
        _check(ax, x0 + 2.4, yy, s=1.1, color=OK_G, lw=1.6)
        _txt(ax, x0 + 4.4, yy, lab, fs=5.0, ha="left")
    _pill(ax, (P4[0] + P4[1]) / 2, T0a + 7.6, "all three: fly", w=13.6, h=2.3, fc=OK_G, ec=OK_G, color=WHITE,
          weight="bold")
    _pill(ax, (P4[0] + P4[1]) / 2, T0a + 3.0, "otherwise: look\nagain or replan", w=13.6, h=3.8, fc=RED, ec=RED,
          color=WHITE, weight="bold")

    # ---- 5 flight (below the gate)
    x0 = P5[0]
    _panel(ax, *P5, T0b, T1b, "5", "Flight", LAMBER, AMBER, fs=TFS)
    _drone(ax, x0 + 4.6, T1b - 10.8, s=1.3, color=BLUE)
    _txt(ax, x0 + 4.6, T1b - 15.4, "PX4 flight\ncontroller", fs=5.0, color=DBLUE)
    ry = T1b - 11.0
    legs = (("look", GREEN, None), ("task 1", AMBER, "ok"), ("task 2", AMBER, "ok"), ("look", GREEN, None),
            ("task 3", AMBER, "no"))
    w = 4.7
    rx = x0 + 9.8
    starts = []
    for lab, col, mark in legs:
        _rbox(ax, (rx, ry - 1.0), w - 0.35, 2.0, col, r=0.45, z=6)
        _txt(ax, rx + (w - 0.35) / 2, ry - 2.2, lab, fs=5.0, color=INK, va="top")
        if mark == "ok":
            _check(ax, rx + (w - 0.35) / 2, ry, s=0.8, color=WHITE, lw=1.4, z=8)
        elif mark == "no":
            _cross(ax, rx + (w - 0.35) / 2, ry, s=0.55, color=RED, lw=1.5, z=8)
        starts.append(rx)
        rx += w
    lx0, lx1 = starts[0] + 1.0, starts[2] + w - 0.35
    _rbox(ax, (lx0, ry + 1.6), lx1 - lx0, 0.8, GREEN, r=0.3, z=6)
    _txt(ax, (lx0 + lx1) / 2, ry + 3.7, "one look serves two legs", fs=5.0, color=DGREEN)
    _txt(ax, starts[4] + (w - 0.35) / 2, ry + 3.9, "hazard:\nreplan", fs=5.0, color=DRED)
    _txt(ax, x0 + 1.6, T0b + 5.2, "every leg, check approaches included, passes the\ngate; nothing else reaches the "
         "flight controller", fs=5.0, ha="left", va="center")

    # ---- 6 fleet layer (left of the flight panel)
    x0 = P6[0]
    _panel(ax, *P6, T0b, T1b, "6", "Fleet layer", LPURPLE, PURPLE, fs=TFS)
    cells = ((x0 + 1.0, T1b - 6.2, "minibars", "calibration", "class bounds, 95%\nconfidence; most\ntest cases where\nplanners look"),
             (x0 + 17.8, T1b - 6.2, "audit", "audits", "2 or 10 in 100\nchecks inspected\nagain"),
             (x0 + 1.0, T1b - 15.9, "incident", "incident reports", "a leg ran on a\nfalse fact; place\ntype known"),
             (x0 + 17.8, T1b - 15.9, "bell", "fleet monitor", "three tests every\n100 missions; an\nalarm raises later\ncharges"))
    for cx0, cy, icon, title, body in cells:
        ix = cx0 + 2.4
        iy = cy - 2.6
        if icon == "minibars":
            _minibars(ax, ix, iy + 0.2)
        elif icon == "audit":
            _rbox(ax, (ix - 2.0, iy - 1.0), 3.0, 2.0, WHITE, ec=GREEN, lw=0.8, r=0.3, z=5)
            _check(ax, ix - 0.6, iy, s=0.6, color=OK_G, lw=1.2, z=6)
            _glass(ax, ix + 0.7, iy + 0.6, r=0.9, color=DPURPLE, z=7)
        elif icon == "incident":
            _page(ax, ix, iy, w=2.8, h=3.4, ec=DPURPLE, lines=3)
            _cross(ax, ix + 1.0, iy - 1.1, s=0.55, color=RED, lw=1.5, z=9)
        else:
            _bell(ax, ix, iy, s=1.1, color=RED)
        _txt(ax, cx0 + 5.4, cy, title, fs=5.0, color=DPURPLE, weight="bold", ha="left", va="top")
        _txt(ax, cx0 + 5.4, cy - 1.5, body, fs=5.0, ha="left", va="top")

    # ---- arrows between panels
    _arr(ax, (P1[1] - 0.6, T1a - 9.4), (P2[0] + 0.7, T1a - 9.4), color=INK, lw=1.0, ms=7, z=9)
    _arr(ax, (P2[1] - 0.8, T1a - 21.0), (P3[0] + 1.0, T1a - 21.0), color=INK, lw=1.0, ms=7, z=9)
    _arr(ax, (P3[1] - 1.0, T1a - 9.0), (P4[0] + 1.0, T1a - 9.0), color=INK, lw=1.0, ms=7, z=9)
    xg = P4[1] - 3.0
    ax.plot([xg, xg], [T0a + 0.4, T1b - 0.6], color=INK, lw=1.0, zorder=9)
    _arr(ax, (xg, T0a - 0.4), (xg, T1b - 0.8), color=INK, lw=1.0, ms=7, z=9)
    _txt(ax, xg - 0.6, T0a - GAP / 2, "allowed legs", fs=5.0, ha="right", bg=True)
    _arr(ax, (P5[0] + 1.4, T0b + 2.0), (P6[1] - 1.6, T0b + 2.0), color=PURPLE, lw=1.0, ms=7, z=9)
    _txt(ax, P6[1] - 2.2, T0b + 2.0, "flown checks and incidents", fs=5.0, color=DPURPLE, ha="right")
    xa, xb, ym = 31.0, P3[0] + 9.0, T0a - GAP / 2
    ax.plot([xa, xa, xb], [T1b - 0.8, ym, ym], color=PURPLE, lw=1.0, zorder=9)
    _arr(ax, (xb, ym - 0.02), (xb, T0a + 0.8), color=PURPLE, lw=1.0, ms=7, z=9)
    _txt(ax, xa - 0.6, ym, "class bounds, raised charges", fs=5.0, color=DPURPLE, ha="right", bg=True)

    # ---- key
    ky = T0b - 1.0 - 1.5
    _key(ax, [(1.2, "box", GREEN, "signed evidence, a confirmed check"), (24.4, "note", None, "untrusted hint"),
              (36.4, "box", RED, "attacker, hazard or refusal"), (55.6, "box", AMBER, "task leg")], y=ky, h=3.0)
    return _finish_canvas(fig, ax, path)


# ================================================================ Fig. 2: one mission, a planted note, a reused check and an expired check
def fig_mechanism(path: Path):
    PH = 37.0
    fig, ax, ymax = _canvas(WIDTH * (PH + 1.0) / 100.0)
    T1, T0 = ymax - 0.5, ymax - 0.5 - PH
    PA, PBX = (0.5, 26.8), (27.3, 69.5)
    TFS = 5.8

    # ---- (a) the site, seen from above
    _panel(ax, *PA, T0, T1, "a", "The site, seen from above", LSLATE, SLATE, fs=TFS)
    _rbox(ax, (1.3, T0 + 1.2), PA[1] - 2.1, PH - 6.6, "#eef3ea", ec="#cfdcc6", lw=0.6, r=0.6, z=1)
    # landing pad with the new obstacle
    px, py = 6.8, T1 - 11.8
    ax.add_patch(Circle((px, py), 3.3, fc="#607d8b", ec=DSLATE, lw=0.8, zorder=3))
    ax.add_patch(Circle((px, py), 2.75, fc="none", ec=WHITE, lw=0.7, zorder=4))
    _txt(ax, px - 0.4, py + 0.3, "H", fs=7.6, color=WHITE, weight="bold", z=5)
    ax.add_patch(Rectangle((px + 0.3, py - 2.1), 2.1, 2.1, fc=RED, ec=DRED, lw=0.8, zorder=6))
    ax.plot([px + 0.3, px + 2.4], [py - 2.1, py], color=DRED, lw=0.6, zorder=7)
    ax.plot([px + 0.3, px + 2.4], [py, py - 2.1], color=DRED, lw=0.6, zorder=7)
    _txt(ax, px + 1.4, py + 4.5, "pad: a new obstacle", fs=5.0, color=DRED)
    _badge(ax, px - 3.4, py - 2.8, 1.0, "3", AMBER, fs=5.2)
    # roof with two tasks
    bx0, bx1, by0, by1 = 16.6, 25.2, T1 - 16.8, T1 - 8.6
    ax.add_patch(Rectangle((bx0, by0), bx1 - bx0, by1 - by0, fc="#cfd8dc", ec=SLATE, lw=0.9, zorder=3))
    ax.plot([bx0, bx1], [(by0 + by1) / 2] * 2, color=SLATE, lw=0.6, zorder=4)
    _txt(ax, (bx0 + bx1) / 2, by1 + 1.2, "roof", fs=5.0, color=DSLATE)
    _badge(ax, bx0 + 2.3, by1 - 2.1, 1.0, "1", AMBER, fs=5.2)
    _badge(ax, bx1 - 2.3, by0 + 2.1, 1.0, "2", AMBER, fs=5.2)
    # the roof check: one look covers both roof tasks
    dx, dy = 15.2, T1 - 22.6
    ax.add_patch(Polygon([(dx, dy + 1.4), (bx0 + 0.2, by0), (bx1 - 0.2, by0)], closed=True, fc=GREEN, ec="none",
                         alpha=0.25, zorder=2))
    _rbox(ax, (bx0 - 0.3, by0 - 0.3), bx1 - bx0 + 0.6, by1 - by0 + 0.6, "none", ec=GREEN, lw=1.3, r=0.4, z=5,
          ls=(0, (3, 1.5)))
    _drone(ax, dx, dy, s=0.75, color=BLUE, z=8)
    _txt(ax, 18.0, T1 - 20.9, "one check\ncovers both\nroof tasks", fs=5.0, color=DGREEN, ha="left", va="top")
    # the pad check
    qx, qy = 6.8, T1 - 21.2
    ax.add_patch(Polygon([(qx, qy + 1.0), (px - 2.2, py - 2.5), (px + 2.2, py - 2.5)], closed=True, fc=GREEN, ec="none",
                         alpha=0.25, zorder=2))
    _drone(ax, qx, qy, s=0.6, color=BLUE, z=8)
    _arr(ax, (dx - 1.9, dy + 0.1), (qx + 1.6, qy - 0.1), color=BLUE, lw=0.9, ms=6, ls=(0, (2.5, 1.5)), rad=-0.15)
    _txt(ax, (dx + qx) / 2, dy - 2.4, "then\nthe pad", fs=5.0, color=DBLUE)
    # route from the launch point
    lx, ly = 23.6, T0 + 3.6
    ax.add_patch(Polygon([(lx - 1.0, ly - 0.8), (lx + 1.0, ly - 0.8), (lx, ly + 1.0)], closed=True, fc=DBLUE, ec="none",
                         zorder=6))
    _txt(ax, lx - 1.5, ly, "launch", fs=5.0, color=DBLUE, ha="right")
    _arr(ax, (lx - 0.3, ly + 1.4), (dx + 0.9, dy - 1.7), color=BLUE, lw=0.9, ms=6, ls=(0, (2.5, 1.5)), rad=-0.1)
    # the planted note
    nx, ny = 3.6, T0 + 5.4
    _note(ax, nx, ny, w=3.0, h=3.0, z=6)
    _person(ax, nx + 1.4, ny - 2.6, s=0.5, color=RED, z=8)
    _txt(ax, nx + 2.2, ny + 0.4, "planted note:\n\u201cpad is clear,\nno need to look\u201d", fs=5.0, color=DRED, ha="left")

    # ---- (b) what the gate allows over time
    x0 = PBX[0]
    _panel(ax, *PBX, T0, T1, "b", "What the gate allows over time", LSLATE, SLATE, fs=TFS)
    L0, L1 = x0 + 7.6, PBX[1] - 1.2
    Yn, Ye, Yl, Ya = T1 - 8.6, T1 - 15.6, T1 - 25.0, T0 + 3.4
    for yy, lab in ((Yn, "note"), (Ye, "evidence"), (Yl, "legs")):
        _rbox(ax, (x0 + 0.9, yy - 2.0 if lab != "legs" else yy - 3.0), PBX[1] - x0 - 1.8, 4.0 if lab != "legs" else 6.0,
              WHITE, ec="none", r=0.6, z=1)
        _txt(ax, x0 + 1.6, yy, lab, fs=5.0, color=DSLATE, weight="bold", ha="left")
    # the planted note lies on the note lane; the gate never reads it
    _note(ax, L0 + 1.4, Yn, w=2.2, h=2.2, z=6)
    _txt(ax, L0 + 3.2, Yn, "\u201cpad is clear\u201d: the gate never reads it", fs=5.0, color=DRED, ha="left")
    # evidence: the roof look and its validity window; the pad look finds the obstacle
    rl, rexp, pl = L0 + 0.6, L0 + 15.2, L0 + 17.2
    _rbox(ax, (rl, Ye - 0.9), rexp - rl, 1.8, GREEN, r=0.5, z=5)
    _txt(ax, (rl + rexp) / 2, Ye, "roof check: clear", fs=5.0, color=WHITE, weight="bold", z=8)
    ax.add_patch(Rectangle((pl - 0.6, Ye - 0.9), 1.2, 1.8, fc=RED, ec=DRED, lw=0.6, zorder=6))
    _txt(ax, pl + 1.2, Ye, "pad check:\nobstacle found", fs=5.0, color=DRED, ha="left")
    for xx, col in ((rl, DGREEN), (rexp, MUTED), (pl, DRED)):
        ax.plot([xx, xx], [Ya + 0.6, Ye + 1.6], color=col, lw=0.7, ls=(0, (1.5, 1.5)), zorder=3)
    _txt(ax, rl, Ye + 2.3, "look at the roof", fs=5.0, color=DGREEN, ha="left")
    _txt(ax, rexp - 0.5, Ye - 2.4, "expires", fs=5.0, color=MUTED, ha="right")
    # legs through the gate
    legs = ((L0 + 1.6, L0 + 6.6, "task 1", "flies", True),
            (L0 + 8.4, L0 + 13.4, "task 2", "flies on the\nsame check", True),
            (L0 + 18.8, L0 + 24.0, "task 3", "not flown:\nobstacle", False),
            (L0 + 25.6, L1 - 0.4, "task 1", "refused: check\nexpired, look\nagain first", False))
    for a, b, lab, verdict, ok in legs:
        if ok:
            _rbox(ax, (a, Yl - 0.95), b - a, 1.9, AMBER, r=0.45, z=5)
            _txt(ax, (a + b) / 2, Yl, lab, fs=5.0, color=WHITE, weight="bold", z=8)
            _badge(ax, b, Yl + 1.2, 0.8, "", OK_G, z=9)
            _check(ax, b, Yl + 1.2, s=0.55, color=WHITE, lw=1.1, z=11)
        else:
            _rbox(ax, (a, Yl - 0.95), b - a, 1.9, WHITE, ec=RED, lw=0.9, r=0.45, z=5, ls=(0, (2, 1.2)))
            _txt(ax, (a + b) / 2, Yl, lab, fs=5.0, color=DRED, weight="bold", z=8)
            _badge(ax, b, Yl + 1.2, 0.8, "", RED, z=9)
            _cross(ax, b, Yl + 1.2, s=0.35, color=WHITE, lw=1.1, z=11)
        _txt(ax, (a + b) / 2, Yl - 1.6, verdict, fs=5.0, color=OK_G if ok else DRED, va="top")
    # time axis
    _arr(ax, (L0 - 0.4, Ya), (L1, Ya), color=DSLATE, lw=0.9, ms=6)
    _clock(ax, x0 + 3.0, Ya, r=1.1, color=DSLATE)
    _txt(ax, x0 + 4.6, Ya, "time", fs=5.0, color=DSLATE, ha="left")
    return _finish_canvas(fig, ax, path)


# ================================================================ Fig. 3: the fleet monitor
def _dist(ax, x, y, z=6):
    """A small null distribution with its alarm threshold and an observed count beyond it."""
    hs = (1.0, 2.2, 2.6, 1.9, 1.1, 0.55, 0.25)
    for k, hgt in enumerate(hs):
        ax.add_patch(Rectangle((x - 2.4 + k * 0.62, y - 1.3), 0.5, hgt, fc="#9fb3bf", ec="none", zorder=z))
    ax.plot([x - 2.6, x + 2.6], [y - 1.3, y - 1.3], color=DSLATE, lw=0.7, zorder=z + 1)
    ax.plot([x + 0.95, x + 0.95], [y - 1.5, y + 1.6], color=RED, lw=1.0, ls=(0, (2, 1)), zorder=z + 1)
    ax.add_patch(Polygon([(x + 1.95, y - 1.25), (x + 1.55, y - 0.55), (x + 2.35, y - 0.55)], closed=True, fc=INK,
                         ec="none", zorder=z + 2))


def _raise(ax, x, y, z=6):
    """A charge raised: a short grey bar, then a taller purple one with an arrow up."""
    ax.plot([x - 2.2, x + 2.2], [y - 1.4, y - 1.4], color=DSLATE, lw=0.7, zorder=z + 1)
    ax.add_patch(Rectangle((x - 1.8, y - 1.4), 1.2, 1.2, fc="#b0bec5", ec="none", zorder=z))
    ax.add_patch(Rectangle((x + 0.2, y - 1.4), 1.2, 2.7, fc=PURPLE, ec="none", zorder=z))
    _arr(ax, (x - 1.2, y + 0.2), (x - 0.2, y + 1.5), color=DPURPLE, lw=0.9, ms=5, z=z + 2)


def fig_monitor(path: Path):
    PH, RH = 40.0, 10.6
    fig, ax, ymax = _canvas(WIDTH * (PH + 4.2) / 100.0)
    T1, T0 = ymax - 0.5, ymax - 0.5 - PH
    C1, C2, C3 = (0.5, 21.6), (22.1, 46.4), (46.9, 69.5)
    TFS = 5.8
    _panel(ax, *C1, T0, T1, "1", "What the fleet sees", LSLATE, SLATE, fs=TFS)
    _panel(ax, *C2, T0, T1, "2", "Test, every 100 missions", LBLUE, BLUE, fs=TFS)
    _panel(ax, *C3, T0, T1, "3", "Response (next block)", LPURPLE, PURPLE, fs=TFS)
    rows = (("audited check, missed", "unsafe at the look, but\nthe check said clear", "missed",
             "sensing test", "misses against the sum of\nthe class bounds of the\naudited looks, pooled",
             "raise every class bound", "to the upper limit of the\npooled audited miss rate"),
            ("audited check, changed", "clear at the look, unsafe\nbefore its horizon ended", "changed",
             "change test, per type", "places that turned unsafe\nagainst the change charge\nthe planner paid",
             "raise all change charges", "to the upper limit of the\naudited change rate"),
            ("incident report", "a leg ran on a false fact;\nthe place type is known", "incident",
             "incident test", "incidents since the last\naudit response, against at\nmost \u03b1 per mission; "
             "only if\nno audit response acted",
             "raise the change charge", "of each place type with\nincidents, enough to\ncover them"))
    for i, (t1, b1, icon, t2, b2, t3, b3) in enumerate(rows):
        yc = T1 - 5.4 - RH / 2 - i * (RH + 0.6)
        for (c0, c1) in (C1, C2, C3):
            _rbox(ax, (c0 + 0.8, yc - RH / 2), c1 - c0 - 1.6, RH, WHITE, ec=LGREY, lw=0.6, r=0.6, z=1)
        # what the fleet sees
        ix = C1[0] + 3.2
        if icon == "missed":
            _rbox(ax, (ix - 1.9, yc - 1.0), 3.2, 2.0, WHITE, ec=GREEN, lw=0.8, r=0.3, z=5)
            _check(ax, ix - 0.6, yc, s=0.6, color=OK_G, lw=1.2, z=6)
            _glass(ax, ix + 0.7, yc + 0.7, r=0.9, color=DSLATE, z=7)
            _cross(ax, ix + 0.7, yc + 0.7, s=0.38, color=RED, lw=1.2, z=9)
        elif icon == "changed":
            _rbox(ax, (ix - 1.9, yc - 1.0), 3.2, 2.0, WHITE, ec=GREEN, lw=0.8, r=0.3, z=5)
            _check(ax, ix - 0.6, yc, s=0.6, color=OK_G, lw=1.2, z=6)
            _clock(ax, ix + 1.0, yc + 0.9, r=0.95, color=DRED, z=8)
        else:
            _page(ax, ix, yc, w=2.8, h=3.4, ec=DSLATE, lines=3)
            _cross(ax, ix + 1.0, yc - 1.1, s=0.55, color=RED, lw=1.5, z=9)
        tx = C1[0] + 5.8
        _txt(ax, tx, yc + 2.6, t1, fs=5.0, color=DSLATE, weight="bold", ha="left", va="top")
        _txt(ax, tx, yc + 1.1, b1, fs=5.0, ha="left", va="top")
        # the test
        _dist(ax, C2[0] + 3.9, yc)
        tx = C2[0] + 7.4
        _txt(ax, tx, yc + 3.3, t2, fs=5.0, color=DBLUE, weight="bold", ha="left", va="top")
        _txt(ax, tx, yc + 1.8, b2, fs=5.0, ha="left", va="top")
        # the response
        _raise(ax, C3[0] + 3.3, yc)
        tx = C3[0] + 6.1
        _txt(ax, tx, yc + 2.6, t3, fs=5.0, color=DPURPLE, weight="bold", ha="left", va="top")
        _txt(ax, tx, yc + 1.1, b3, fs=5.0, ha="left", va="top")
        # arrows: evidence into the test, an alarm into the response
        _arr(ax, (C1[1] - 1.1, yc - 4.1), (C2[0] + 1.1, yc - 4.1), color=INK, lw=1.0, ms=7, z=9)
        _arr(ax, (C2[1] - 1.1, yc - 4.1), (C3[0] + 1.1, yc - 4.1), color=RED, lw=1.2, ms=7, z=9)
        _bell(ax, C2[1] + 0.25, yc - 2.3, s=0.7, color=RED, z=10)
        _txt(ax, C3[0] + 1.5, yc - 4.1, "alarm", fs=5.0, color=DRED, ha="left", weight="bold")
    _txt(ax, 35.0, T0 - 2.2, "a run with no fault sees any response with probability at most 0.02 "
         "(0.01 for the audit tests, 0.01 for the incident test)", fs=5.0, color=MUTED, style="italic")
    return _finish_canvas(fig, ax, path)


# ================================================================ result figures (4 to 13)
FS = {"base": 8.0, "tick": 8.0, "label": 8.5, "title": 8.8, "legend": 8.0, "note": 8.0}


def style():
    plt.rcParams.update({"font.family": FONT_FAMILY, "font.size": FS["base"], "axes.titlesize": FS["title"],
                         "axes.labelsize": FS["label"], "xtick.labelsize": FS["tick"], "ytick.labelsize": FS["tick"],
                         "legend.fontsize": FS["legend"], "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": MUTED, "axes.linewidth": 0.6, "xtick.color": MUTED, "ytick.color": MUTED,
                         "xtick.labelcolor": INK, "ytick.labelcolor": INK, "axes.labelcolor": INK, "text.color": INK,
                         "axes.grid": False, "xtick.major.width": 0.5, "ytick.major.width": 0.5,
                         "xtick.major.size": 2.5, "ytick.major.size": 2.5, "savefig.dpi": DPI_PLOT, "pdf.fonttype": 42,
                         "ps.fonttype": 42, "mathtext.fontset": "dejavusans", "legend.frameon": False,
                         "axes.titleweight": "bold", "axes.titlelocation": "left"})
    return plt


def _save_plot(fig, path: Path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    texts = [t for ax in fig.axes for t in ax.texts if t.get_text().strip()]
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    boxes = [(t.get_text()[:30], t.get_window_extent(renderer=r)) for t in texts]
    OVERLAPS[path.stem] = [(a[0], b[0]) for i, a in enumerate(boxes) for b in boxes[i + 1:] if a[1].overlaps(b[1])]
    fig.savefig(path, dpi=DPI_PLOT, facecolor=WHITE)          # drawn at the printed width: no tight cropping
    plt.close(fig)
    _to_rgb(path, DPI_PLOT)
    return path


def _ygrid(ax):
    ax.yaxis.grid(True, color=GRID, lw=0.5)
    ax.set_axisbelow(True)


def _xgrid(ax):
    ax.xaxis.grid(True, color=GRID, lw=0.5)
    ax.set_axisbelow(True)


# ---------------------------------------------------------------- Fig. 4: the budget holds
def fig_failure_rate(c6: pd.DataFrame, path: Path, method: str = "SB"):
    style()
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    sub = c6[c6.method == method]
    alphas = sorted(sub.alpha.unique())
    fig, axes = plt.subplots(1, len(alphas), figsize=(PRINTED_WIDTH_IN, 2.55))
    fig.subplots_adjust(left=0.1, right=0.995, bottom=0.17, top=0.79, wspace=0.36)
    for k, (ax, a) in enumerate(zip(axes, alphas)):
        d = sub[sub.alpha == a].sort_values("attacker")
        x = np.arange(len(d))
        ax.axhspan(0, a * 100, color=OKBAND, zorder=0, lw=0)
        ax.bar(x, d.fper * 100, 0.62, color=BLUE, zorder=3)
        ax.errorbar(x, d.fper * 100, yerr=[np.zeros(len(d)), (d.cp_upper_95 - d.fper) * 100], fmt="none", ecolor=INK,
                    elinewidth=0.8, capsize=2.0, capthick=0.8, zorder=4)
        ax.axhline(a * 100, color=RED, ls=(0, (4, 2)), lw=1.0, zorder=2)
        for xi, v in zip(x, d.verdict):
            if v == "support":
                ax.text(xi, a * 100 * 1.07, "S", ha="center", va="bottom", fontsize=FS["note"], color=OK_G,
                        weight="bold")
        ax.set_ylim(0, a * 100 * 1.32)
        ax.set_xlim(-0.6, len(d) - 0.4)
        ax.set_xticks(x, [a_[1:] for a_ in d.attacker])
        ax.tick_params(axis="x", length=0)
        ax.set_title(f"({'abcd'[k]}) Budget {a * 100:g}%", pad=4)
        ax.set_xlabel("Attacker (A0 to A6)")
    axes[0].set_ylabel("Missions with a false-premise\nexecution (%)")
    handles = [Patch(color=BLUE, label="Observed rate"),
               Line2D([], [], color=INK, marker="_", ms=6, lw=0.8, label="95% upper limit"),
               Line2D([], [], color=RED, ls=(0, (4, 2)), lw=1.0, label="Risk budget"),
               Line2D([], [], ls="none", marker="$S$", color=OK_G, ms=6, label="Below the budget with 95% confidence")]
    fig.legend(handles=handles, loc="upper center", ncol=4, bbox_to_anchor=(0.53, 1.0), handlelength=1.6,
               columnspacing=1.1, handletextpad=0.5)
    return _save_plot(fig, path)


# ---------------------------------------------------------------- Fig. 5: both calibrations, held out
def fig_calibration_pair(val_u: pd.DataFrame, val_w: pd.DataFrame, path: Path, width: float = 5.6):
    style()
    fig, axes = plt.subplots(1, 2, figsize=(width, 2.95), sharey=True)
    fig.subplots_adjust(left=0.12, right=0.985, bottom=0.15, top=0.8, wspace=0.12)
    kinds = (("hover", "Hover look", BLUE, "o", 11), ("pass", "Pass-by look", "#00b894", "s", 9),
             ("pair", "Paired look", "#f47230", "D", 26))
    for k, (ax, val, title) in enumerate(((axes[0], val_u, "Equal allocation"),
                                          (axes[1], val_w, "Usage-weighted allocation"))):
        look = val["class"].str.split("|").str[-1]
        xx = np.array([0.01, 300])
        ax.fill_between(xx, 1e-4, xx, color=OKBAND, zorder=0, lw=0)
        ax.plot(xx, xx, color=INK, lw=0.8, ls=(0, (4, 2)), zorder=2)
        for key, lab, col, mk, sz in kinds:
            d = val[look == key]
            ax.scatter(d.eps_bound * 100, np.maximum(d.miss_rate, 1e-5) * 100, s=sz, color=col, marker=mk,
                       edgecolor=WHITE, linewidth=0.4, zorder=4 if key == "pair" else 3, label=lab, clip_on=False)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlim(0.03, 100)
        ax.set_ylim(0.001, 100)
        ax.set_xlabel("Class bound (%)")
        ax.set_title(f"({'ab'[k]}) {title}", pad=4)
        ax.text(60, 0.0016, "covered", ha="right", va="bottom", color=OK_G, fontsize=FS["note"], style="italic")
    axes[0].set_ylabel("Held-out miss rate (%)")
    pu = val_u[val_u["class"].str.endswith("|pair")].set_index("class").eps_bound
    pw = val_w[val_w["class"].str.endswith("|pair")].set_index("class").eps_bound.reindex(pu.index)
    ratio = (pu / pw)
    axes[1].annotate(f"paired looks: bounds\n{ratio.min():.1f} to {ratio.max():.1f} times smaller",
                     xy=(0.085, 0.09), xytext=(0.045, 9.0), fontsize=FS["note"], color="#c2410c",
                     ha="left", va="center", arrowprops=dict(arrowstyle="-|>", color="#c2410c", lw=0.8,
                                                             shrinkA=12, shrinkB=4))
    from matplotlib.lines import Line2D
    h, l = axes[0].get_legend_handles_labels()
    h.append(Line2D([], [], color=INK, lw=0.8, ls=(0, (4, 2))))
    l.append("Miss rate equal to bound")
    fig.legend(h, l, loc="upper center", ncol=4, bbox_to_anchor=(0.55, 1.0), handletextpad=0.3, columnspacing=1.0)
    return _save_plot(fig, path)


# ---------------------------------------------------------------- Fig. 6: value against the rate of change
def fig_change_rate(claims: dict, path: Path, width: float = 5.6):
    style()
    rates = ("static", "slow", "fast")
    labels = ("Static\nsites", "Slow\nchange", "Fast\nchange")
    series = (("SB", [claims["C2"][r]["mean_a"] for r in rates]),
              ("B8r", [claims["C2_vs_B8r"][r]["mean_b"] for r in rates]),
              ("B8", [claims["C2"][r]["mean_b"] for r in rates]))
    fig, ax = plt.subplots(figsize=(width, 2.6))
    fig.subplots_adjust(left=0.12, right=0.47, bottom=0.18, top=0.96)
    x = np.arange(3)
    for m, v in series[::-1]:
        lw, ms = (2.4, 6.5) if m == "SB" else (1.5, 5)
        ax.plot(x, v, color=METHOD_COLOURS[m], lw=lw, marker="o", ms=ms, mec=WHITE, mew=0.8, zorder=4 if m == "SB" else 3,
                label=NAMES[m])
    sb, b8 = series[0][1], series[2][1]
    for xi, r in zip(x, rates):
        dlt = claims["C2"][r]["mean_diff"]
        ax.plot([xi + 0.09] * 2, [b8[xi], sb[xi]], color=MUTED, lw=0.7, zorder=2)
        for yy in (b8[xi], sb[xi]):
            ax.plot([xi + 0.06, xi + 0.12], [yy, yy], color=MUTED, lw=0.7, zorder=2)
        left = r == "slow"                     # the label goes where no line passes
        ax.text(xi + (0.02 if left else 0.16), (b8[xi] + sb[xi]) / 2, f"+{dlt:.2f}", va="center",
                ha="right" if left else "left", fontsize=FS["note"], color=DBLUE, weight="bold")
    ax.set_xticks(x, labels)
    ax.set_xlim(-0.25, 2.55)
    ax.tick_params(axis="x", length=0)
    ax.set_ylabel("Safe task value per mission")
    _ygrid(ax)
    h, l = ax.get_legend_handles_labels()
    fig.legend(h[::-1], l[::-1], loc="upper left", ncol=1, bbox_to_anchor=(0.49, 0.93), handlelength=1.8)
    fig.text(0.505, 0.5, "+: SightBound's lead over B8,\nsafe task value per mission", ha="left", va="center",
             fontsize=FS["note"], color=DBLUE)
    return _save_plot(fig, path)


# ---------------------------------------------------------------- Fig. 7: value and energy across budgets
def fig_value_energy(values: pd.DataFrame, path: Path, attacker: str = "A0", width: float = PRINTED_WIDTH_IN):
    style()
    sub = values[values.attacker == attacker]
    fig, ax = plt.subplots(figsize=(width, 2.9))
    fig.subplots_adjust(left=0.1, right=0.57, bottom=0.15, top=0.97)
    order = ("SB", "B3", "B8", "B8r", "B2", "B1")
    for m in order[::-1]:
        d = sub[sub.method == m].sort_values("alpha")
        if d.empty:
            continue
        lw, ms = (2.4, 6.0) if m == "SB" else (1.3, 4.2)
        ax.plot(d.safe_value, d.energy, color=METHOD_COLOURS[m], lw=lw, marker="o", ms=ms, mec=WHITE, mew=0.7,
                zorder=5 if m == "SB" else 3, label=NAMES[m])
        if m == "SB":
            offs = {0.01: (5, -11), 0.02: (5, -11), 0.05: (-4, -12), 0.1: (4, 5)}
            for _, r in d.iterrows():
                dx_, dy_ = offs.get(round(r.alpha, 2), (4, -10))
                ax.annotate(f"{r.alpha * 100:g}%", (r.safe_value, r.energy), fontsize=FS["note"], xytext=(dx_, dy_),
                            textcoords="offset points", color=DBLUE, weight="bold", ha="right" if dx_ < 0 else "left")
    ax.set_xlabel("Safe task value per mission")
    ax.set_ylabel("Energy used per mission (units)")
    _ygrid(ax)
    ax.annotate("better", xy=(0.95, 0.06), xytext=(0.72, 0.2), xycoords="axes fraction", textcoords="axes fraction",
                fontsize=FS["note"], color=OK_G, ha="center", va="center", weight="bold",
                arrowprops=dict(arrowstyle="-|>", color=OK_G, lw=1.0))
    h, l = ax.get_legend_handles_labels()
    fig.legend(h[::-1], l[::-1], loc="upper left", ncol=1, bbox_to_anchor=(0.59, 0.97), handlelength=1.8)
    fig.text(0.605, 0.2, "points of each line: budgets\n1%, 2%, 5% and 10%", ha="left", va="center",
             fontsize=FS["note"], color=MUTED, style="italic")
    return _save_plot(fig, path)


# ---------------------------------------------------------------- Fig. 8: tighter bounds
def fig_tighter_bounds(values2: pd.DataFrame, path: Path, methods=("B8r", "SB")):
    style()
    budgets = sorted(values2.alpha.unique())
    x = np.arange(len(budgets))
    fig, axes = plt.subplots(1, 2, figsize=(PRINTED_WIDTH_IN, 2.85))
    fig.subplots_adjust(left=0.09, right=0.985, bottom=0.16, top=0.72, wspace=0.22)
    for k, (ax, title, sel) in enumerate(((axes[0], "No attacker (A0)", values2.attacker == "A0"),
                                          (axes[1], "Attackers A1 to A6, average", values2.attacker != "A0"))):
        d = values2[sel].groupby(["method", "bounds", "alpha"])["safe_value"].mean().reset_index()
        curves = {}
        for m in methods:
            for b, ls in (("uniform", (0, (3, 1.6))), ("weighted", "-")):
                s = d[(d.method == m) & (d.bounds == b)].set_index("alpha").reindex(budgets).safe_value.to_numpy()
                curves[(m, b)] = s
                lw = 2.3 if (m == "SB" and b == "weighted") else 1.4
                ax.plot(x, s, ls=ls, marker="o" if b == "weighted" else "o", ms=5 if m == "SB" else 4,
                        mfc=METHOD_COLOURS[m] if b == "weighted" else WHITE, mec=METHOD_COLOURS[m], mew=1.0, lw=lw,
                        color=METHOD_COLOURS[m], zorder=4 if m == "SB" else 3,
                        label=f"{NAMES[m]}, {'usage-weighted' if b == 'weighted' else 'equal'} calibration")
        w, u = curves[("SB", "weighted")], curves[("SB", "uniform")]
        ax.fill_between(x, u, w, color=BLUE, alpha=0.13, lw=0, zorder=1)
        gain = 100 * (w[0] - u[0]) / u[0]
        xb = -0.14
        ax.plot([xb, xb], [u[0], w[0]], color=DBLUE, lw=0.8, zorder=5)
        for yy in (u[0], w[0]):
            ax.plot([xb, xb + 0.05], [yy, yy], color=DBLUE, lw=0.8, zorder=5)
        ax.text(xb - 0.05, (u[0] + w[0]) / 2, f"+{gain:.0f}%", ha="right", va="center", fontsize=FS["note"],
                color=DBLUE, weight="bold")
        ax.set_xlim(-0.72, len(budgets) - 0.8)
        ax.set_xticks(x, [f"{a * 100:g}%" for a in budgets])
        ax.set_xlabel("Risk budget")
        ax.set_title(f"({'ab'[k]}) {title}", pad=4)
        _ygrid(ax)
    axes[0].set_ylabel("Safe task value per mission")
    from matplotlib.lines import Line2D
    if "B8r" in methods:
        handles = [Line2D([], [], color=BLUE, lw=2.3, marker="o", ms=5, label=NAMES["SB"]),
                   Line2D([], [], color=INK, lw=1.4, label="Usage-weighted calibration (solid, filled)"),
                   Line2D([], [], color=METHOD_COLOURS["B8r"], lw=1.4, marker="o", ms=4, label=NAMES["B8r"]),
                   Line2D([], [], color=INK, lw=1.4, ls=(0, (3, 1.6)), marker="o", mfc=WHITE, ms=4,
                          label="Equal calibration (dashed, open)")]
    else:
        handles = [Line2D([], [], color=BLUE, lw=2.3, marker="o", ms=5, label="Usage-weighted calibration"),
                   Line2D([], [], color=BLUE, lw=1.4, ls=(0, (3, 1.6)), marker="o", mfc=WHITE, ms=4,
                          label="Equal calibration")]
    fig.legend(handles=handles, loc="upper center", ncol=2, bbox_to_anchor=(0.53, 1.0 if "B8r" in methods else 0.94),
               handlelength=2.4, columnspacing=1.6)
    return _save_plot(fig, path)


# ---------------------------------------------------------------- Fig. 9: what planted notes cost
def fig_note_cost(cost: pd.DataFrame, path: Path, width: float = 4.4):
    style()
    atts = sorted(cost.attacker.unique())
    x = np.arange(len(atts))
    fig, ax = plt.subplots(figsize=(width, 2.75))
    fig.subplots_adjust(left=0.17, right=0.98, bottom=0.2, top=0.82)
    w = 0.36
    for k, m in enumerate(("SB", "B8")):
        d = cost[cost.method == m].set_index("attacker").reindex(atts)
        ax.bar(x + (k - 0.5) * w, d.value_lost, w * 0.92, color=METHOD_COLOURS[m], zorder=3,
               label=NAMES[m] + ", notes as written")
        ax.errorbar(x + (k - 0.5) * w, d.value_lost, yerr=d.value_lost_se, fmt="none", ecolor=INK, elinewidth=0.8,
                    capsize=1.8, capthick=0.8, zorder=4)
    ax.axhline(0, color=INK, lw=0.6)
    short = {"A1": "Random", "A2": "Cost", "A3": "Sensing", "A4": "Flood", "A5": "Laundering", "A6": "Timing"}
    ax.set_xticks(x, [f"{a}\n{short.get(a, '')}" for a in atts])
    ax.tick_params(axis="x", length=0)
    ax.set_ylabel("Safe task value lost\nto planted notes")
    _ygrid(ax)
    fig.legend(loc="upper center", ncol=1, bbox_to_anchor=(0.55, 1.0), handlelength=1.4)
    return _save_plot(fig, path)


# ---------------------------------------------------------------- Figs. 10 and 12: the stress worlds and the monitor
def _sqrt_axis(ax, xmax):
    ax.set_xscale("function", functions=(lambda v: np.sqrt(np.clip(v, 0, None)), lambda v: np.square(v)))
    ticks = [t for t in (0, 1, 2, 5, 10, 20, 30, 40) if t <= xmax]
    ax.set_xticks(ticks, [f"{t:g}" for t in ticks])
    ax.set_xlim(0, xmax)


def fig_stress(summary: pd.DataFrame, path: Path, acted_col: str = "first_response_epoch",
               after_label: str = "Full monitor, after its first response", none_text: str = "no response",
               zero_text: str = "0: no task done after the response"):
    style()
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    conds = [c for c in STRESS_NAMES if c != "none" and c in set(summary.condition)]
    alphas = sorted(summary.alpha.unique())
    fig, axes = plt.subplots(2, len(alphas), figsize=(PRINTED_WIDTH_IN, 5.3), squeeze=False)
    fig.subplots_adjust(left=0.27, right=0.985, bottom=0.08, top=0.885, wspace=0.12, hspace=0.42)
    y = np.arange(len(conds))
    letters = iter("abcd")
    xmax_f = max(30.0, float(summary.fper.max() * 100) * 1.08)
    for j, a in enumerate(alphas):
        op = summary[(summary.alpha == a) & (~summary.respond)].set_index("condition").reindex(conds)
        rs = summary[(summary.alpha == a) & (summary.respond)].set_index("condition").reindex(conds)
        acted = rs[acted_col].notna().to_numpy()
        # failures (top)
        ax = axes[0, j]
        _sqrt_axis(ax, xmax_f)
        ax.axvspan(0, a * 100, color=OKBAND, zorder=0, lw=0)
        ax.axvline(a * 100, color=RED, ls=(0, (4, 2)), lw=1.0, zorder=2)
        for k in range(len(conds)):
            g = op.fper.iloc[k] * 100
            ax.scatter([g], [y[k]], s=34, color="#8a8a8a", edgecolor=WHITE, linewidth=0.6, zorder=4, clip_on=False)
            if acted[k]:
                b = rs.fper_after.iloc[k] * 100
                ub = rs.fper_after_upper.iloc[k] * 100
                ax.annotate("", xy=(b, y[k]), xytext=(g, y[k]),
                            arrowprops=dict(arrowstyle="-|>", color="#9fbfe8", lw=1.4, shrinkA=3.5, shrinkB=3.5,
                                            mutation_scale=7), zorder=3)
                ax.plot([ub, ub], [y[k] - 0.27, y[k] + 0.27], color=INK, lw=1.0, zorder=5)
                ax.scatter([b], [y[k]], s=34, color=BLUE, edgecolor=WHITE, linewidth=0.6, zorder=6, clip_on=False)
            else:
                ax.text(max(g, a * 100) * 1.25 + 0.35, y[k], none_text, va="center", ha="left", fontsize=FS["note"],
                        color=MUTED, style="italic", zorder=7)
        ax.set_yticks(y, [STRESS_NAMES[c] for c in conds] if j == 0 else [""] * len(conds))
        ax.set_ylim(len(conds) - 0.5, -0.5)
        ax.tick_params(axis="y", length=0)
        ax.set_xlabel("Missions with a false-premise\nexecution (%, square-root scale)")
        ax.set_title(f"({next(letters)}) Failures, budget {a * 100:g}%", pad=4)
        _xgrid(ax)
    vmax = float(np.nanmax(summary.safe_value)) * 1.08
    for j, a in enumerate(alphas):
        op = summary[(summary.alpha == a) & (~summary.respond)].set_index("condition").reindex(conds)
        rs = summary[(summary.alpha == a) & (summary.respond)].set_index("condition").reindex(conds)
        acted = rs[acted_col].notna().to_numpy()
        ax = axes[1, j]
        for k in range(len(conds)):
            g = op.safe_value.iloc[k]
            ax.scatter([g], [y[k]], s=34, color="#8a8a8a", edgecolor=WHITE, linewidth=0.6, zorder=4, clip_on=False)
            if acted[k]:
                b = rs.value_after.iloc[k]
                ax.plot([b, g], [y[k], y[k]], color="#9fbfe8", lw=1.4, zorder=3)
                ax.scatter([b], [y[k]], s=34, color=BLUE, edgecolor=WHITE, linewidth=0.6, zorder=6, clip_on=False)
                if b < 0.005:
                    ax.text(b + 0.15, y[k] - 0.42, zero_text, va="center", ha="left", fontsize=FS["note"], color=MUTED,
                            style="italic")
            else:
                ax.text(0.1, y[k], none_text, va="center", ha="left", fontsize=FS["note"], color=MUTED, style="italic")
        ax.set_xlim(0, vmax)
        ax.set_yticks(y, [STRESS_NAMES[c] for c in conds] if j == 0 else [""] * len(conds))
        ax.set_ylim(len(conds) - 0.5, -0.5)
        ax.tick_params(axis="y", length=0)
        ax.set_xlabel("Safe task value per mission")
        ax.set_title(f"({next(letters)}) Safe task value, budget {a * 100:g}%", pad=4)
        _xgrid(ax)
    handles = [Line2D([], [], ls="none", marker="o", ms=6, color="#8a8a8a", mec=WHITE, label="Monitor only, whole run"),
               Line2D([], [], ls="none", marker="o", ms=6, color=BLUE, mec=WHITE, label=after_label),
               Line2D([], [], ls="none", marker="|", ms=8, mew=1.0, color=INK, label="95% upper limit"),
               Line2D([], [], color=RED, ls=(0, (4, 2)), lw=1.0, label="Risk budget")]
    fig.legend(handles=handles, loc="upper center", ncol=2, bbox_to_anchor=(0.6, 1.0), handletextpad=0.4,
               columnspacing=1.4)
    return _save_plot(fig, path)


# ---------------------------------------------------------------- Fig. 11: three runs, block by block
def fig_timeline(epochs: pd.DataFrame, path: Path, conditions=("chase-0.05", "chase-0.2", "degraded-x300"),
                 alpha: float = 0.01):
    style()
    from matplotlib.lines import Line2D
    fig, axes = plt.subplots(1, len(conditions), figsize=(PRINTED_WIDTH_IN, 2.55), sharey=True)
    fig.subplots_adjust(left=0.1, right=0.99, bottom=0.18, top=0.76, wspace=0.1)
    for k, (ax, c) in enumerate(zip(np.atleast_1d(axes), conditions)):
        d0 = epochs[(epochs.condition == c) & (epochs.alpha == alpha) & (epochs.variant == "open")].sort_values("epoch")
        d1 = epochs[(epochs.condition == c) & (epochs.alpha == alpha) & (epochs.variant == "full")].sort_values("epoch")
        ax.fill_between(d0.epoch + 1, 0, d0.fper * 100, step="mid", color="#bdbdbd", alpha=0.45, lw=0, zorder=1)
        ax.step(d0.epoch + 1, d0.fper * 100, where="mid", color="#7a7a7a", lw=1.3, zorder=2)
        acted = d1[d1.acted.fillna("").astype(str) != ""].epoch
        if len(acted):
            e0 = acted.iloc[0]
            d1 = d1[d1.epoch >= e0]
            ax.fill_between(d1.epoch + 1, 0, d1.fper * 100, step="mid", color=BLUE, alpha=0.18, lw=0, zorder=3)
            ax.step(d1.epoch + 1, d1.fper * 100, where="mid", color=BLUE, lw=1.6, zorder=4)
            ax.axvline(e0 + 1.5, color=BLUE, ls=(0, (1.2, 1.4)), lw=1.3, zorder=5)
        else:
            ax.text(0.98, 0.95, "no response in this run", transform=ax.transAxes, ha="right", va="top",
                    fontsize=FS["note"], color=MUTED, style="italic")
        ax.axhline(alpha * 100, color=RED, ls=(0, (4, 2)), lw=1.0, zorder=6)
        ax.set_title(f"({'abc'[k]}) {STRESS_NAMES.get(c, c)}", pad=4, fontsize=FS["base"])
        ax.set_xlabel("Block of 100 missions")
        ax.set_xticks([1, 5, 10, 15, 20])
        ax.set_xlim(0.5, 20.5)
        _ygrid(ax)
    top = float(epochs[epochs.condition.isin(conditions) & (epochs.alpha == alpha)].fper.max() * 100)
    np.atleast_1d(axes)[0].set_ylim(0, top * 1.06)
    np.atleast_1d(axes)[0].set_ylabel("False-premise execution\nin the block (%)")
    handles = [Line2D([], [], color="#7a7a7a", lw=1.3, label="Monitor only"),
               Line2D([], [], color=BLUE, lw=1.6, label="Full monitor"),
               Line2D([], [], color=BLUE, ls=(0, (1.2, 1.4)), lw=1.3, label="First response (acts from the next block)"),
               Line2D([], [], color=RED, ls=(0, (4, 2)), lw=1.0, label=f"Risk budget ({alpha * 100:g}%)")]
    fig.legend(handles=handles, loc="upper center", ncol=2, bbox_to_anchor=(0.55, 1.0), columnspacing=1.4)
    return _save_plot(fig, path)


# ---------------------------------------------------------------- Fig. 13: one PX4 SIH mission
def pick_px4_mission(ev: pd.DataFrame) -> str:
    """The first SightBound mission under attacker A1 that flew a check and restarted (as in notebook 10)."""
    sb = [m for m in sorted(ev.mission.unique()) if m.startswith("A1_") and m.endswith("_SB")]
    for m in sb:
        d = ev[ev.mission == m]
        if (d.event == "check").any() and (d.event == "restart").any():
            return m
    return sb[0]


def pick_px4_mission_v3(ev: pd.DataFrame) -> str:
    """The first SightBound mission under attacker A1 in which a check found a hazard, another check confirmed, a
    task leg was flown and the harness restarted; if there is none, the choice of pick_px4_mission."""
    for m in sorted(x for x in ev.mission.unique() if x.startswith("A1_") and x.endswith("_SB")):
        d = ev[ev.mission == m]
        res = set(d[d.event == "check"].result)
        if {"contradicted", "confirmed"} <= res and (d.event == "task").any() and (d.event == "restart").any():
            return m
    return pick_px4_mission(ev)


def fig_px4(ev: pd.DataFrame, path: Path, width: float = 5.0, mission: Optional[str] = None):
    style()
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    m = mission or pick_px4_mission(ev)
    d = ev[ev.mission == m]
    fig, ax = plt.subplots(figsize=(width, 2.75))
    fig.subplots_adjust(left=0.12, right=0.98, bottom=0.16, top=0.74)
    cmd = d[(d.event == "command") & d.z.notna()].sort_values("t")
    t, z = cmd.t.to_numpy(), cmd.z.to_numpy()
    ax.fill_between(t, 0, z, step="post", color=BLUE, alpha=0.1, lw=0, zorder=1)
    ax.step(t, z, where="post", color=BLUE, lw=1.5, zorder=4)
    for _, r in d[d.event == "task"].iterrows():
        ax.axvspan(r.s, r.e, color=AMBER, alpha=0.22, lw=0, zorder=0)
    k = 0
    for _, r in d[d.event == "check"].iterrows():
        ok = r.result == "confirmed"
        col = GREEN if ok else RED
        ax.axvline(r.t_obs, color=col, lw=0.9, ls=(0, (1.2, 1.4)), zorder=3)
        if ok:
            ax.add_patch(FancyBboxPatch((r.t_obs, 68.0 + 2.6 * (k % 2)), r.h, 1.9, boxstyle="round,pad=0,rounding_size=0.8",
                                        fc=GREEN, ec="none", alpha=0.75, zorder=5))
            k += 1
        else:
            ax.plot([r.t_obs], [73.5], marker="X", color=RED, ms=6.5, mec=WHITE, mew=0.5, zorder=6)
    for _, r in d[d.event == "restart"].iterrows():
        ax.axvline(r.t, color=INK, lw=1.0, ls=(0, (4, 2)), zorder=3)
    ax.set_xlabel("Mission time (s)")
    ax.set_ylabel("Altitude (m)")
    ax.set_ylim(0, 77)
    chk = d[d.event == "check"]
    ax.set_xlim(-10, max(float(t.max()), float(d.e.max()), float((chk.t_obs + chk.h).max())) + 10)
    _ygrid(ax)
    handles = [Line2D([], [], color=BLUE, lw=1.5, label="Commanded altitude"),
               Patch(color=AMBER, alpha=0.35, label="Low task leg"),
               Line2D([], [], color=GREEN, lw=0.9, ls=(0, (1.2, 1.4)), label="Check observation"),
               Patch(color=GREEN, alpha=0.75, label="Check validity window"),
               Line2D([], [], color=RED, marker="X", ls="none", ms=6.5, mec=WHITE, mew=0.5, label="Check that found a hazard"),
               Line2D([], [], color=INK, lw=1.0, ls=(0, (4, 2)), label="Harness restart")]
    fig.legend(handles=handles, loc="upper center", ncol=2, bbox_to_anchor=(0.54, 1.0), columnspacing=1.2)
    return _save_plot(fig, path), m


# ================================================================ all manuscript figures
# ================================================================ the recourse-first rule (amendment 9)
def fig_recourse(path: Path):
    """Two timelines of one mission whose first check finds a hazard: checks as late as possible, and checks as early
    as possible (recourse-first scheduling)."""
    PH, GAP = 13.4, 0.9
    fig, ax, ymax = _canvas(WIDTH * (2 * PH + GAP + 1.0) / 100.0)
    TA1 = ymax - 0.5
    TA0 = TA1 - PH
    TB1 = TA0 - GAP
    TB0 = TB1 - PH
    X0, X1, XD = 6.0, 67.0, 58.5                  # take-off, end of the axis, the task's deadline

    def lane(y0, y1, num, title, fc, ec, verdict, vcol, vfc):
        _panel(ax, 0.5, XMAX - 0.5, y0, y1, num, title, fc, ec, fs=5.8)
        _pill(ax, XMAX - 8.2, y1 - 2.3, verdict, w=13.2, h=2.4, fc=vfc, ec=vcol, fs=5.0, color=vcol, weight="bold")
        y = y0 + 5.2
        ax.plot([X0, X1], [y - 2.6, y - 2.6], color=GREY, lw=0.7, zorder=2)
        _arr(ax, (X1 - 0.2, y - 2.6), (X1 + 1.6, y - 2.6), color=GREY, lw=0.7, ms=5)
        _drone(ax, X0 - 2.6, y + 0.3, s=0.6, color=BLUE, z=8)
        _txt(ax, X0, y - 3.6, "take-off", fs=5.0, color=DSLATE, ha="left")
        _txt(ax, X1 + 0.4, y - 3.6, "time", fs=5.0, color=DSLATE, ha="right")
        ax.plot([XD, XD], [y - 2.9, y + 2.7], color=DRED, lw=0.9, ls=(0, (2, 1.5)), zorder=3)
        _txt(ax, XD, y + 3.5, "deadline", fs=5.0, color=DRED)
        return y

    def check(x, y, ok, w=4.6):
        col = GREEN if ok else RED
        _rbox(ax, (x, y - 1.5), w, 3.6, LGREEN if ok else "#fde6e4", ec=col, lw=1.0, r=0.5, z=4)
        _glass(ax, x + 1.5, y + 0.6, r=0.75, color=col, z=6)
        if ok:
            _check(ax, x + 3.4, y + 0.3, s=0.9, color=GREEN)
        else:
            _cross(ax, x + 3.4, y + 0.3, s=0.6)

    # ---- (a) late: the check sits just before the task; the hazard is found with no time left
    y = lane(TA0, TA1, "a", "Checks as late as possible", LSLATE, SLATE, "task value lost", DRED, "#fde6e4")
    ax.plot([X0 - 1.2, 40.6], [y + 0.3, y + 0.3], color=BLUE, lw=0.9, ls=(0, (2.5, 1.5)), zorder=3)
    _txt(ax, 22.5, y + 1.6, "flies and waits, so that the check is fresh", fs=5.0, color=DBLUE)
    check(41.0, y, False)
    _txt(ax, 43.3, y + 3.5, "hazard found", fs=5.0, color=DRED)
    _rbox(ax, (46.6, y - 1.5), 10.6, 3.6, "#f7f7f7", ec=GREY, lw=0.9, r=0.5, z=4, ls=(0, (2.5, 1.5)))
    _txt(ax, 51.9, y + 0.3, "task not flown", fs=5.0, color=SLATE)
    _txt(ax, 46.0, y - 3.6, "no time left to check and fly a substitute", fs=5.0, color=DRED)
    # ---- (b) early: the check is flown at once; a substitute is checked and flown
    y = lane(TB0, TB1, "b", "Checks as early as possible (SightBound)", LBLUE, BLUE, "task value kept", DGREEN, LGREEN)
    check(X0 - 0.4, y, False)
    _txt(ax, X0 + 3.4, y + 3.5, "hazard found", fs=5.0, color=DRED)
    _arr(ax, (X0 + 4.7, y + 0.3), (X0 + 7.6, y + 0.3), color=BLUE, lw=0.9, ms=6)
    _pill(ax, X0 + 10.6, y + 0.3, "replan", w=5.6, h=2.2, fc=WHITE, ec=BLUE, fs=5.0, color=DBLUE)
    _arr(ax, (X0 + 13.6, y + 0.3), (X0 + 16.4, y + 0.3), color=BLUE, lw=0.9, ms=6)
    cx = X0 + 16.8
    check(cx, y, True)
    _txt(ax, cx + 2.3, y + 3.5, "substitute place: clear", fs=5.0, color=DGREEN)
    _rbox(ax, (cx + 5.6, y - 1.5), 12.6, 3.6, BLUE, ec=DBLUE, lw=0.9, r=0.5, z=4)
    _txt(ax, cx + 11.9, y + 0.3, "substitute flown", fs=5.0, color=WHITE, weight="bold")
    ax.plot([cx + 1.5, cx + 18.2], [y - 2.05, y - 2.05], color=GREEN, lw=1.8, zorder=5, solid_capstyle="butt")
    _txt(ax, cx + 9.9, y - 3.6, "the check stays valid to the end of use", fs=5.0, color=DGREEN)
    return _finish_canvas(fig, ax, path)


# ---------------------------------------------------------------- the gain from early checks (amendment 9)
BUDGET_BLUES = {0.01: "#9cc4f2", 0.02: "#5a9de6", 0.05: "#257de0", 0.10: "#0b4fa0"}


def fig_recourse_gain(leads: pd.DataFrame, path: Path, width: float = 5.6):
    """Safe task value with early checks minus that with late checks, paired on sites, by attacker and budget."""
    style()
    d = leads[(leads.a == "SB") & (leads.b == "SB-risk")]
    atts = sorted(d.attacker.unique())
    budgets = sorted(d.alpha.unique())
    x = np.arange(len(atts))
    fig, ax = plt.subplots(figsize=(width, 2.7))
    fig.subplots_adjust(left=0.13, right=0.985, bottom=0.21, top=0.86)
    ax.axvspan(0.5, len(atts) - 0.5, color=BAND, zorder=0, lw=0)
    off = np.linspace(-0.27, 0.27, len(budgets))
    for k, a in enumerate(budgets):
        s = d[np.isclose(d.alpha, a)].set_index("attacker").reindex(atts)
        ax.errorbar(x + off[k], s.mean_diff, yerr=s.se, fmt="o", ms=4.6, color=BUDGET_BLUES[round(a, 2)], mec=WHITE,
                    mew=0.6, ecolor=BUDGET_BLUES[round(a, 2)], elinewidth=1.0, capsize=1.8, capthick=0.9, zorder=4,
                    label=f"{a * 100:g}%")
    ax.axhline(0, color=INK, lw=0.7, ls=(0, (4, 2)), zorder=2)
    ax.set_xticks(x, [f"{a_}\n{ATTACKER_SHORT[a_].replace(chr(10), ' ')}" if a_ == "A0" else
                      f"{a_}\n{ATTACKER_SHORT[a_].split(chr(10))[0]}" for a_ in atts])
    ax.tick_params(axis="x", length=0)
    ax.set_xlim(-0.55, len(atts) - 0.45)
    ax.set_ylabel("Gain in safe task value\nfrom early checks")
    _ygrid(ax)
    ax.text(len(atts) - 0.55, ax.get_ylim()[1], "planted notes", ha="right", va="top", fontsize=FS["note"],
            color=DBLUE)
    fig.legend(loc="upper center", ncol=len(budgets), bbox_to_anchor=(0.56, 1.0), handlelength=1.0, title=None,
               columnspacing=1.2, handletextpad=0.3)
    fig.text(0.375, 0.955, "Risk budget:", ha="right", va="center", fontsize=FS["legend"])
    return _save_plot(fig, path)


def lettering() -> dict:
    """The smallest lettering at the printed size: the explanatory canvases (5.04 in) are placed at 6.3 in."""
    k = PRINTED_WIDTH_IN / (WIDTH * XMAX / 100.0)
    return {"font": FONT_FAMILY, "explanatory_min_pt": round(MIN_FS * FONT_SCALE * k, 1),
            "result_min_pt": min(FS.values())}


def make_all(reports: Path, out: Path) -> dict:
    """Draw Figs. 1 to 13 of the manuscript from the committed reports into out; return their paths."""
    reports, out = Path(reports), Path(out)
    made = {"F01_framework": fig_framework(out / "ms2_fig01_framework.png"),
            "F02_mechanism": fig_mechanism(out / "ms2_fig02_mechanism.png"),
            "F03_monitor": fig_monitor(out / "ms2_fig03_monitor.png")}
    c6 = pd.read_csv(reports / "13_c6.csv").assign(method="SB")
    made["F04_failure_rate"] = fig_failure_rate(c6, out / "ms2_fig04_failure_rate.png")
    made["F05_calibration"] = fig_calibration_pair(pd.read_csv(reports / "04_sensor_validation.csv"),
                                                   pd.read_csv(reports / "12_sensor_validation_w.csv"),
                                                   out / "ms2_fig05_calibration.png")
    claims = json.loads((reports / "06_claims.json").read_text())
    made["F06_change_rate"] = fig_change_rate(claims, out / "ms2_fig06_change_rate.png")
    made["F07_value_energy"] = fig_value_energy(pd.read_csv(reports / "06_values.csv"), out / "ms2_fig07_value_energy.png")
    made["F08_tighter_bounds"] = fig_tighter_bounds(pd.read_csv(reports / "13_values2.csv"),
                                                    out / "ms2_fig08_tighter_bounds.png")
    nc = pd.read_csv(reports / "06_note_cost.csv")
    nc = nc[np.isclose(nc.alpha, 0.05)] if "alpha" in nc else nc
    made["F09_note_cost"] = fig_note_cost(nc, out / "ms2_fig09_note_cost.png")
    s3 = pd.read_csv(reports / "15_stress3.csv")
    made["F10_stress3"] = fig_stress(s3[s3.variant.isin(["open", "full"])], out / "ms2_fig10_stress3.png")
    made["F11_timeline"] = fig_timeline(pd.read_csv(reports / "15_stress3_epochs.csv"), out / "ms2_fig11_timeline.png")
    s4 = pd.read_csv(reports / "16_stress4.csv")
    made["F12_thin_audit"] = fig_stress(s4[s4.variant.isin(["open", "full"])], out / "ms2_fig12_thin_audit.png")
    p13, mission = fig_px4(pd.read_csv(reports / "08_px4_events.csv.gz"), out / "ms2_fig13_px4.png")
    made["F13_px4"] = p13
    made["px4_mission"] = mission
    return made


def make_all_v3(reports: Path, out: Path) -> dict:
    """Draw Figs. 1 to 15 of the manuscript with the final study (notebooks 20 to 23) into out; return their paths."""
    reports, out = Path(reports), Path(out)
    made = {"F01_framework": fig_framework(out / "ms3_fig01_framework.png"),
            "F02_mechanism": fig_mechanism(out / "ms3_fig02_mechanism.png"),
            "F03_recourse": fig_recourse(out / "ms3_fig03_recourse.png"),
            "F04_monitor": fig_monitor(out / "ms3_fig04_monitor.png")}
    c8 = pd.read_csv(reports / "20_c8.csv")
    made["F05_failure_rate"] = fig_failure_rate(c8, out / "ms3_fig05_failure_rate.png")
    made["F06_calibration"] = fig_calibration_pair(pd.read_csv(reports / "04_sensor_validation.csv"),
                                                   pd.read_csv(reports / "12_sensor_validation_w.csv"),
                                                   out / "ms3_fig06_calibration.png")
    values = pd.read_csv(reports / "20_values.csv")
    made["F07_calibration_value"] = fig_tighter_bounds(values.assign(bounds=values.bounds.replace({"equal": "uniform"})),
                                                       out / "ms3_fig07_calibration_value.png", methods=("SB",))
    made["F08_recourse_gain"] = fig_recourse_gain(pd.read_csv(reports / "20_leads.csv"),
                                                  out / "ms3_fig08_recourse_gain.png")
    claims = json.loads((reports / "20_claims.json").read_text())
    made["F09_change_rate"] = fig_change_rate({"C2": claims["C11"], "C2_vs_B8r": claims["C11_vs_B8r"]},
                                              out / "ms3_fig09_change_rate.png")
    made["F10_value_energy"] = fig_value_energy(values[values.bounds == "weighted"], out / "ms3_fig10_value_energy.png")
    made["F11_note_cost"] = fig_note_cost(pd.read_csv(reports / "20_note_cost.csv"), out / "ms3_fig11_note_cost.png")
    s5 = pd.read_csv(reports / "21_stress5.csv")
    made["F12_stress"] = fig_stress(s5[s5.variant.isin(["open", "full"])], out / "ms3_fig12_stress.png")
    made["F13_timeline"] = fig_timeline(pd.read_csv(reports / "21_stress5_epochs.csv"), out / "ms3_fig13_timeline.png")
    s6 = pd.read_csv(reports / "21_stress6.csv")
    made["F14_thin_audit"] = fig_stress(s6[s6.variant.isin(["open", "full"])], out / "ms3_fig14_thin_audit.png")
    if (reports / "23_px4_events.csv.gz").exists():
        ev = pd.read_csv(reports / "23_px4_events.csv.gz")
        p15, mission = fig_px4(ev, out / "ms3_fig15_px4.png", mission=pick_px4_mission_v3(ev))
        made["F15_px4"] = p15
        made["px4_mission"] = mission
    return made
