"""Grafik Buletin Tahunan Gempa, tema "modern report": huruf Noto Sans (sama dengan dokumen), tanpa bingkai,
label nilai langsung pada batang, satu warna utama dan palet kelas yang tenang.

Setiap fungsi menulis PNG ke `path` dan mengembalikan nama berkasnya (pola buletin/figures.py).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.ticker import MaxNLocator  # noqa: E402

from .figures import BULAN_SINGKAT, fmt  # noqa: E402

PRIMER = "#0B4F8A"
GELAP = "#0F2A44"
AKSEN = "#F28C28"
MUTED = "#6B7280"
LATAR = "#EEF2F7"
GARIS = "#E5E9EF"
# Kelas magnitudo (biru berurutan) dan kedalaman (merah–kuning–hijau, sama dengan legenda peta seismisitas).
WARNA_MAG = ["#9CC3E6", "#3B7DC4", "#0F2A44"]
WARNA_MAG_BULAN = ["#C9DDF0", "#8DB8E2", "#3B7DC4", "#0F2A44"]
WARNA_KEDALAMAN = ["#D64545", "#F2B632", "#2E9E6A"]
DPI = 220
_FONT_DIR = (Path("/usr/share/fonts/truetype/noto"), Path.home() / ".local/share/fonts/noto")
_siap = False


def _font():
    global _siap
    if _siap:
        return
    for d in _FONT_DIR:
        for f in ("NotoSans-Regular.ttf", "NotoSans-Bold.ttf", "NotoSans-Italic.ttf"):
            if (d / f).is_file():
                font_manager.fontManager.addfont(str(d / f))
    _siap = True


def _fig(w_mm, h_mm):
    _font()
    plt.rcParams.update({
        "font.family": ["Noto Sans", "DejaVu Sans"], "font.size": 7, "text.color": GELAP,
        "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
        "axes.edgecolor": "#C5CCD6", "axes.linewidth": 0.6, "axes.grid": True, "axes.axisbelow": True,
        "grid.color": GARIS, "grid.linewidth": 0.5, "xtick.color": MUTED, "ytick.color": MUTED,
        "xtick.major.size": 0, "ytick.major.size": 0, "axes.labelcolor": MUTED,
    })
    return plt.subplots(figsize=(w_mm / 25.4, h_mm / 25.4))


def _save(fig, path):
    fig.savefig(path, dpi=DPI, bbox_inches="tight", pad_inches=0.03, facecolor="white")
    plt.close(fig)
    return Path(path).name


def distribusi(path, items, colors, w=170):
    """Batang horizontal per kelas, label 'jumlah · persen' di ujung batang (pengganti diagram donat)."""
    fig, ax = _fig(w, 11 * len(items) + 4)
    total = sum(v for _l, v in items) or 1
    mx = max([v for _l, v in items] + [1])
    y = list(range(len(items)))[::-1]
    ax.barh(y, [mx] * len(items), color=LATAR, height=0.6)
    ax.barh(y, [v for _l, v in items], color=colors[:len(items)], height=0.6)
    for yy, (_lab, v) in zip(y, items):
        ax.text(v + mx * 0.015, yy, f"{fmt(v, 0)}", va="center", fontsize=8.5, color=GELAP, fontweight="bold")
        ax.text(mx * 1.32, yy, f"{fmt(100 * v / total)}%", va="center", ha="right", fontsize=8.5, color=MUTED)
    ax.set_yticks(y)
    ax.set_yticklabels([lab for lab, _v in items], fontsize=8.5, color=GELAP)
    ax.set_xlim(0, mx * 1.33)
    ax.set_xticks([])
    ax.grid(False)
    ax.spines["bottom"].set_visible(False)
    return _save(fig, path)


def per_bulan(path, values, color=PRIMER, ylabel="Jumlah kejadian", w=170, h=58):
    """Batang Jan–Des dengan nilai di atas batang; bulan tertinggi diberi warna aksen."""
    fig, ax = _fig(w, h)
    top = max(list(values) + [1])
    warna = [AKSEN if v == top and v else color for v in values]
    ax.bar(range(12), values, color=warna, width=0.62)
    for i, v in enumerate(values):
        ax.text(i, v + top * 0.02, fmt(v, 0), ha="center", va="bottom", fontsize=6.8, color=GELAP,
                fontweight="bold")
    ax.set_ylim(0, top * 1.15)
    ax.set_xticks(range(12))
    ax.set_xticklabels(BULAN_SINGKAT, fontsize=7)
    ax.grid(axis="x", visible=False)
    ax.tick_params(axis="y", labelsize=6.4)
    ax.set_ylabel(ylabel, fontsize=6.8)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    return _save(fig, path)


def bertumpuk(path, series, ylabel="Jumlah kejadian", w=170, h=64):
    """Batang bertumpuk per bulan; series = [(label, [12 nilai], warna), ...]; total di atas batang."""
    fig, ax = _fig(w, h)
    bawah = [0] * 12
    for label, vals, color in series:
        ax.bar(range(12), vals, bottom=bawah, color=color, width=0.62, label=label, edgecolor="white",
               linewidth=0.4)
        bawah = [a + b for a, b in zip(bawah, vals)]
    top = max(bawah + [1])
    for i, v in enumerate(bawah):
        if v:
            ax.text(i, v + top * 0.02, fmt(v, 0), ha="center", va="bottom", fontsize=6.6, color=GELAP,
                    fontweight="bold")
    ax.set_ylim(0, top * 1.16)
    ax.set_xticks(range(12))
    ax.set_xticklabels(BULAN_SINGKAT, fontsize=7)
    ax.grid(axis="x", visible=False)
    ax.tick_params(axis="y", labelsize=6.4)
    ax.set_ylabel(ylabel, fontsize=6.8)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.legend(fontsize=6.6, frameon=False, ncol=len(series), loc="lower center", bbox_to_anchor=(0.5, 1.0),
              handlelength=1.2, columnspacing=1.4)
    return _save(fig, path)
