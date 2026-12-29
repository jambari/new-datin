"""Gambar buletin: grafik (matplotlib, gaya datar seperti template v2) dan peta.

Semua gambar ditulis sebagai PNG ke folder `img/` edisi, lalu dipakai bersama oleh
HTML/PDF dan Word. Peta memakai pembuat peta yang sama dengan menu Lapbul:
peta seismisitas GMT (Lapbul › Gempa), layout kerapatan petir (Lapbul › Petir), shakemap.
"""
import logging
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from django.contrib.staticfiles import finders  # noqa: E402
from matplotlib import font_manager  # noqa: E402

logger = logging.getLogger(__name__)

MUTED = "#5E6B7A"
GRID = "#E3E8EE"
DPI = 200
_fonts_ready = False


def _setup_fonts():
    global _fonts_ready
    if _fonts_ready:
        return
    for name in ("PlusJakartaSans.ttf",):
        path = finders.find(f"buletin/fonts/{name}")
        if path:
            font_manager.fontManager.addfont(path)
    _fonts_ready = True


def _fig(w_mm, h_mm):
    _setup_fonts()
    plt.rcParams.update({
        "font.family": ["Plus Jakarta Sans", "DejaVu Sans"], "font.size": 7,
        "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
        "axes.edgecolor": MUTED, "axes.linewidth": 0.6, "axes.grid": True, "axes.axisbelow": True,
        "grid.color": GRID, "grid.linewidth": 0.5, "xtick.color": MUTED, "ytick.color": MUTED,
        "xtick.major.size": 0, "ytick.major.size": 0, "axes.labelcolor": MUTED,
    })
    fig, ax = plt.subplots(figsize=(w_mm / 25.4, h_mm / 25.4))
    return fig, ax


def _save(fig, path):
    fig.savefig(path, dpi=DPI, bbox_inches="tight", pad_inches=0.02, facecolor="white")
    plt.close(fig)
    return path.name


def fmt(v, digits=1):
    s = f"{v:,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return s[:-(digits + 1)] if digits and s.endswith("," + "0" * digits) else s


def daily_bars(path, days, values, color, navy, xlabel, ymax=None, label_min=None, thresholds=(),
               colors=None, w=170, h=58, unit=""):
    """Batang harian vertikal dengan label nilai langsung pada batang."""
    fig, ax = _fig(w, h)
    vals = [v or 0 for v in values]
    ax.bar(days, vals, color=colors or color, width=0.64)
    top = ymax or (max(vals + [1]) * 1.15)
    ax.set_ylim(0, top)
    ax.grid(axis="x", visible=False)
    for d, v in zip(days, values):
        if v is None:
            ax.axvspan(d - 0.45, d + 0.45, color="#F3F4F6", zorder=0)
        elif label_min is not None and v >= label_min and v > 0:
            ax.text(d, v + top * 0.015, fmt(v) + unit, ha="center", va="bottom", fontsize=5.6, color=navy,
                    fontweight="bold")
    for val, col, lab in thresholds:
        ax.axhline(val, color=col, lw=0.7, ls=(0, (3, 2)))
        ax.text(days[-1] + 0.5, val + top * 0.012, lab, ha="right", va="bottom", fontsize=5.8, color=col,
                fontweight="bold")
    ax.set_xticks(days)
    ax.set_xticklabels([str(d) for d in days], fontsize=5.6)
    ax.set_xlim(days[0] - 0.6, days[-1] + 0.6)
    ax.set_xlabel(xlabel, fontsize=6.4)
    ax.tick_params(axis="y", labelsize=6)
    ax.spines["bottom"].set_color(navy)
    return _save(fig, path)


def hbars(path, items, color, navy, pct=False, w=80, unit_suffix=""):
    """Batang horizontal untuk kategori (pengganti diagram pie)."""
    labels = [i[0] for i in items]
    vals = [i[1] for i in items]
    total = sum(vals) or 1
    fig, ax = _fig(w, 7.5 * len(items) + 4)
    y = list(range(len(items)))[::-1]
    mx = max(vals + [1])
    ax.barh(y, [mx] * len(vals), color="#EEF2F6", height=0.62)
    ax.barh(y, vals, color=color, height=0.62)
    for yy, it in zip(y, items):
        v = it[1]
        txt = (f"{fmt(it[2])}%  ·  {v} hari" if pct else f"{fmt(v, 0)}  ·  {fmt(100 * v / total)}%") + unit_suffix
        ax.text(v + mx * 0.02, yy, txt, va="center", fontsize=6.4, color=navy, fontweight="bold")
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=6.6, color=navy, fontweight="bold")
    ax.set_xlim(0, mx * 1.45)
    ax.set_xticks([])
    ax.grid(False)
    ax.spines["bottom"].set_visible(False)
    return _save(fig, path)


def kindex_bars(path, days, navy, label):
    """K-indeks per 3 jam (8 batang tipis per hari)."""
    kcol = {0: "#9BD3A7", 1: "#9BD3A7", 2: "#9BD3A7", 3: "#9BD3A7", 4: "#E9C46A", 5: "#F4A261", 6: "#F4A261",
            7: "#E76F51", 8: "#C0392B", 9: "#7B1E1E"}
    fig, ax = _fig(170, 38)
    for x in days:
        for j, k in enumerate(x["k"]):
            pos = x["day"] - 0.5 + (j + 0.5) / 8
            if k is None:
                ax.axvspan(pos - 1 / 16, pos + 1 / 16, color="#F3F4F6", zorder=0)
            else:
                ax.bar(pos, k, width=1 / 8, color=kcol.get(k, "#999"), edgecolor="white", linewidth=0.15)
    n = len(days)
    ax.set_xlim(0.5, n + 0.5)
    ax.set_ylim(0, 9)
    ax.set_yticks(range(0, 10, 3))
    ax.set_xticks(range(1, n + 1))
    ax.set_xticklabels([str(d) for d in range(1, n + 1)], fontsize=5.6)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("K-indeks", fontsize=6.4)
    ax.set_xlabel(label, fontsize=6.4)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=c, label=t) for c, t in (("#9BD3A7", "K 0–3"), ("#E9C46A", "K 4"),
                                                             ("#F4A261", "K 5–6"), ("#E76F51", "K 7"),
                                                             ("#C0392B", "K ≥ 8"))],
              fontsize=5.6, ncol=5, frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0))
    ax.spines["bottom"].set_color(navy)
    return _save(fig, path)


def petir_bars(path, days, c_neg, c_pos, navy, label):
    """Sambaran CG− dan CG+ per hari (bertumpuk)."""
    fig, ax = _fig(170, 60)
    x = [d["day"] for d in days]
    neg = [d["neg"] for d in days]
    pos = [d["pos"] for d in days]
    ax.bar(x, neg, color=c_neg, width=0.64, label="CG− (negatif)")
    ax.bar(x, pos, bottom=neg, color=c_pos, width=0.64, label="CG+ (positif)")
    for d in days:
        if not d["has"]:
            ax.axvspan(d["day"] - 0.45, d["day"] + 0.45, color="#F3F4F6", zorder=0)
    ax.set_xticks(x)
    ax.set_xticklabels([str(d) for d in x], fontsize=5.6)
    ax.set_xlim(0.4, len(x) + 0.6)
    ax.grid(axis="x", visible=False)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: fmt(v, 0)))
    ax.tick_params(axis="y", labelsize=6)
    ax.set_xlabel(label, fontsize=6.4)
    ax.legend(fontsize=6, frameon=False, loc="upper left", ncol=2)
    ax.spines["bottom"].set_color(navy)
    return _save(fig, path)


# --------------------------------------------------------------------- peta & gambar luar
def _month_range(year, month):
    import calendar
    import datetime
    return datetime.date(year, month, 1), datetime.date(year, month, calendar.monthrange(year, month)[1])


GMT_TRIES = 2       # PyGMT kadang gagal sesaat (mis. unduhan relief pertama kali): coba sekali lagi


def seismicity_map(path, year, month):
    """Peta seismisitas PyGMT, sama dengan tab Peta Seismisitas (GMT) di Lapbul › Gempa."""
    from repository.views import gmt_seismicity_png
    start, end = _month_range(year, month)
    for attempt in range(1, GMT_TRIES + 1):
        try:
            shutil.copyfile(gmt_seismicity_png(start, end, timeout=180), path)
            return path.name
        except RuntimeError:
            if attempt == GMT_TRIES:
                raise
            logger.warning("Peta GMT %s-%s gagal (percobaan %s), dicoba lagi", year, month, attempt)


def seismicity_map_fallback(path, year, month):
    """Cadangan bila PyGMT gagal: peta episenter matplotlib + OpenStreetMap seperti laporan Bukti SKP Gempabumi."""
    import base64
    from reporting.builders.gempabumi import _depth_class, _map
    from repository.views import _qc_map_entries_by_date
    start, end = _month_range(year, month)
    events = []
    for e in _qc_map_entries_by_date(start, end):
        dclass, dcolor = _depth_class(e["depth"])
        events.append({"lat": e["latitude"], "lon": e["longitude"], "mag": e["magnitude"], "depth": e["depth"],
                       "depth_class": dclass, "depth_color": dcolor})
    if not events:
        raise RuntimeError("tidak ada gempabumi untuk dipetakan")
    uri = _map(events)
    Path(path).write_bytes(base64.b64decode(uri.split(",", 1)[1]))
    return path.name


def petir_density_map(path, year, month):
    from lightning.layout import render_layout
    from lightning.models import LightningMonthlyGrid
    cells = list(LightningMonthlyGrid.objects.filter(year=year, month=month))
    Path(path).write_bytes(render_layout(year, month, cells))
    return path.name


def copy_image(src, path):
    """Salin gambar luar (shakemap, foto berita) ke folder edisi sebagai JPEG/PNG kecil."""
    from PIL import Image
    with Image.open(src) as im:
        im = im.convert("RGB")
        im.thumbnail((1800, 1800))
        im.save(path, "JPEG", quality=85, optimize=True)
    return path.name


def hist_pie(path, items, colors, navy="#1F2937", title="", w=165, h=62):
    """Histogram + diagram lingkaran (donat) berdampingan, seperti Gambar 2–3 Lapbul Datin."""
    labels = [i[0] for i in items]
    vals = [i[1] for i in items]
    total = sum(vals) or 1
    _setup_fonts()
    fig, ax = _fig(w, h)
    fig.clf()
    a1 = fig.add_axes([0.06, 0.16, 0.5, 0.7])
    a2 = fig.add_axes([0.62, 0.08, 0.36, 0.84])
    a1.bar(range(len(vals)), vals, color=colors, width=0.6)
    for i, v in enumerate(vals):
        a1.text(i, v + max(vals + [1]) * 0.02, fmt(v, 0), ha="center", va="bottom", fontsize=6.5, color=navy,
                fontweight="bold")
    a1.set_xticks(range(len(vals)))
    a1.set_xticklabels(labels, fontsize=6.2)
    a1.set_ylim(0, max(vals + [1]) * 1.18)
    a1.grid(axis="x", visible=False)
    a1.tick_params(axis="y", labelsize=6)
    a1.set_ylabel("Jumlah kejadian", fontsize=6.4)
    if title:
        a1.set_title(title, fontsize=7.5, fontweight="bold", color=navy, loc="left")
    shown = [(v, c, lab) for v, c, lab in zip(vals, colors, labels) if v]
    if shown:
        wedges, _ = a2.pie([s[0] for s in shown], colors=[s[1] for s in shown], startangle=90, counterclock=False,
                           wedgeprops=dict(width=0.42, edgecolor="white", linewidth=1))
        for wdg, (v, _c, _l) in zip(wedges, shown):
            import math
            ang = math.radians((wdg.theta1 + wdg.theta2) / 2)
            if v / total >= 0.04:
                a2.text(0.79 * math.cos(ang), 0.79 * math.sin(ang), f"{fmt(100 * v / total)}%", ha="center",
                        va="center", fontsize=6.2, color="white", fontweight="bold")
    a2.set_aspect("equal")
    a2.axis("off")
    return _save(fig, path)


BULAN_SINGKAT = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def month_bars(path, values, color, navy="#1F2937", ylabel="Jumlah kejadian", w=170, h=62):
    """Batang per bulan (Jan–Des) dengan label nilai di atas batang (Buletin Tahunan Gempa)."""
    fig, ax = _fig(w, h)
    x = list(range(12))
    ax.bar(x, values, color=color, width=0.62)
    top = max(list(values) + [1]) * 1.16
    for i, v in enumerate(values):
        ax.text(i, v + top * 0.015, fmt(v, 0), ha="center", va="bottom", fontsize=6.4, color=navy, fontweight="bold")
    ax.set_ylim(0, top)
    ax.set_xticks(x)
    ax.set_xticklabels(BULAN_SINGKAT, fontsize=6.6)
    ax.grid(axis="x", visible=False)
    ax.tick_params(axis="y", labelsize=6)
    ax.set_ylabel(ylabel, fontsize=6.4)
    ax.spines["bottom"].set_color(navy)
    return _save(fig, path)


def grouped_month_bars(path, series, navy="#1F2937", ylabel="Jumlah kejadian", w=170, h=70):
    """Batang berkelompok per bulan; series = [(label, [12 nilai], warna), ...]."""
    fig, ax = _fig(w, h)
    k = len(series)
    width = 0.8 / max(k, 1)
    top = max([max(v) for _l, v, _c in series] + [1]) * 1.12
    for j, (label, vals, color) in enumerate(series):
        xs = [i - 0.4 + width * (j + 0.5) for i in range(12)]
        ax.bar(xs, vals, width=width * 0.92, color=color, label=label)
        for xx, v in zip(xs, vals):
            if v:
                ax.text(xx, v + top * 0.01, fmt(v, 0), ha="center", va="bottom", fontsize=4.6, color=navy,
                        rotation=90 if k > 2 else 0)
    ax.set_ylim(0, top * (1.12 if k > 2 else 1))
    ax.set_xticks(range(12))
    ax.set_xticklabels(BULAN_SINGKAT, fontsize=6.6)
    ax.grid(axis="x", visible=False)
    ax.tick_params(axis="y", labelsize=6)
    ax.set_ylabel(ylabel, fontsize=6.4)
    ax.spines["bottom"].set_color(navy)
    ax.legend(fontsize=6, frameon=False, ncol=k, loc="upper center", bbox_to_anchor=(0.5, 1.12))
    return _save(fig, path)
