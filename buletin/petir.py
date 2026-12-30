"""Buletin Tahunan Listrik Udara (Petir): Word + PDF sambaran petir awan ke tanah (CG+ dan CG−) di wilayah Kota
Jayapura dan sekitarnya, rekap tahunan dan satu bab per bulan.

Data: tabel Strike (NexStorm) di kotak pengamatan yang sama dengan ringkasan harian (lightning/tasks.py), satu kali
per rekaman unik (waktu milidetik, koordinat, jenis): rekaman kembar dari berkas yang terimpor lebih dari sekali
tidak dihitung ulang. Hari = tanggal WIT. Peta kerapatan: grid 0,01° pipeline grid petir
(lightning/management/commands/compute_grid_pipeline.py), IDW pangkat 3 radius 0,5°, digambar dengan
lightning.layout.render_layout; batas kelas per peta dari sebaran nilai di Kota Jayapura.

Berkas di PRIVATE_MEDIA_ROOT/buletin_petir/<tahun>/: status.json, data.json, img/, buletin-petir.docx/.pdf.
"""
import datetime
import json
import logging
import math
import subprocess
from pathlib import Path
from types import SimpleNamespace

from django.conf import settings
from django.utils import timezone

from . import builder
from .tahunan import BULAN, REDAKSI_BAWAAN, docx_to_pdf
from .terbit import LOGO, NAVY, TerbitDoc, _cant_split, _dotted_bottom, _no_borders, tanggal_id

logger = logging.getLogger(__name__)

KIND = "buletin_petir"
DOCX_NAME = "buletin-petir.docx"
PDF_NAME = "buletin-petir.pdf"
TAHUN_AWAL = 2020
WIT = datetime.timezone(datetime.timedelta(hours=9))
STASIUN = (-2.514833, 140.704667, 444.97)            # lintang, bujur, ketinggian (m)
KOTAK = (-3.014833, -2.014833, 140.204667, 141.204667)  # S, N, W, E: sama dengan ringkasan harian (lightning/tasks.py)
G0_LAT, G0_LON, GRID, N = -3.01, 140.21, 0.01, 100      # titik tengah sel pertama; sama dengan pipeline grid
IDW_PANGKAT, IDW_RADIUS = 3.0, 0.5
MERAH, BIRU = "#C0392B", "#2E75B6"                       # CG+, CG−
JUMLAH_MIN_PETA = 3                                      # sel tersambar minimal agar peta digambar


# --------------------------------------------------------------------- edisi
def edisi_dir(year):
    return Path(settings.PRIVATE_MEDIA_ROOT) / KIND / f"{year:04d}"


def valid(year):
    return TAHUN_AWAL <= year <= datetime.date.today().year


def status(year):
    return builder.read_json(edisi_dir(year) / "status.json") or {"state": "none"}


def set_status(year, **fields):
    d = edisi_dir(year)
    d.mkdir(parents=True, exist_ok=True)
    st = builder.read_json(d / "status.json", {}) or {}
    st.update(fields)
    builder.write_json(d / "status.json", st)
    return st


def list_editions():
    root = Path(settings.PRIVATE_MEDIA_ROOT) / KIND
    out = []
    if root.is_dir():
        for p in sorted(root.iterdir(), reverse=True):
            if p.is_dir() and p.name.isdigit() and len(p.name) == 4:
                out.append({"year": int(p.name), **status(int(p.name))})
    return out


# --------------------------------------------------------------------- format
def angka(v, digits=0):
    """1234567 → '1.234.567'; 12.5 → '12,5'."""
    s = f"{v:,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return s


def persen(a, b, digits=1):
    return angka(100 * a / b, digits) if b else "0"


def tgl(iso, tahun=True):
    d = datetime.date.fromisoformat(iso)
    return f"{d.day} {BULAN[d.month]}" + (f" {d.year}" if tahun else "")


def daftar(items):
    items = list(items)
    if len(items) <= 2:
        return " dan ".join(items)
    return ", ".join(items[:-1]) + ", dan " + items[-1]


def rentang_hari(days):
    """[3, 4, 5, 9] → '3–5 dan 9'."""
    grup, mulai, akhir = [], None, None
    for d in sorted(days):
        if mulai is None:
            mulai = akhir = d
        elif d == akhir + 1:
            akhir = d
        else:
            grup.append((mulai, akhir))
            mulai = akhir = d
    if mulai is not None:
        grup.append((mulai, akhir))
    return daftar(f"{a}" if a == b else f"{a}–{b}" for a, b in grup)


def bulat_rapi(v):
    """Nilai bulat terdekat dari deret 1–2–5 (ambang kelas peta)."""
    if v <= 1:
        return 1
    e = 10 ** math.floor(math.log10(v))
    calon = [m * e for m in (1, 2, 5, 10)]
    return min(calon, key=lambda c: abs(math.log(c / v)))


def naik_rapi(v):
    e = 10 ** math.floor(math.log10(v))
    for m in (1, 2, 5, 10, 20):
        if m * e > v * 1.0001:
            return m * e
    return v * 2


# --------------------------------------------------------------------- data
def agregat(year):
    """Hitungan mentah dari tabel Strike (hanya SELECT): per (tanggal, jam, jenis), per (bulan, sel grid, jenis),
    tanggal yang punya data sama sekali (sambaran apa pun di seluruh jangkauan sensor) dan jumlah rekaman sebelum
    rekaman kembar dibuang."""
    from django.db import connection
    s, n, w, e = KOTAK
    a = datetime.datetime(year, 1, 1, tzinfo=WIT)
    b = a.replace(year=year + 1)
    unik = ("SELECT DISTINCT epoch_ms, latitude, longitude, strike_type, timestamp FROM lightning_strike "
            "WHERE timestamp >= %s AND timestamp < %s AND latitude BETWEEN %s AND %s "
            "AND longitude BETWEEN %s AND %s AND strike_type IN (0, 1)")
    args = [a, b, s, n, w, e]
    out = {}
    with connection.cursor() as c:
        c.execute("SELECT to_char(timestamp AT TIME ZONE 'Asia/Jayapura', 'YYYY-MM-DD'), "
                  "extract(hour FROM timestamp AT TIME ZONE 'Asia/Jayapura')::int, strike_type, count(*) "
                  f"FROM ({unik}) u GROUP BY 1, 2, 3", args)
        out["jam"] = c.fetchall()
        c.execute("SELECT extract(month FROM timestamp AT TIME ZONE 'Asia/Jayapura')::int, "
                  "floor((latitude - %s) / %s)::int, floor((longitude - %s) / %s)::int, strike_type, count(*) "
                  f"FROM ({unik}) u GROUP BY 1, 2, 3, 4", [G0_LAT - GRID / 2, GRID, G0_LON - GRID / 2, GRID] + args)
        out["grid"] = c.fetchall()
        c.execute("SELECT count(*) FROM lightning_strike WHERE timestamp >= %s AND timestamp < %s "
                  "AND latitude BETWEEN %s AND %s AND longitude BETWEEN %s AND %s AND strike_type IN (0, 1)", args)
        out["mentah"] = c.fetchone()[0]
        c.execute("SELECT DISTINCT to_char(timestamp AT TIME ZONE 'Asia/Jayapura', 'YYYY-MM-DD') FROM lightning_strike "
                  "WHERE timestamp >= %s AND timestamp < %s", [a, b])
        out["hari_ada"] = sorted(r[0] for r in c.fetchall())
    return out


_distrik_cache = None


def distrik_sel():
    """({(r, k): nama distrik} untuk sel grid yang titik tengahnya di Kota Jayapura, {nama: luas km²})."""
    global _distrik_cache
    if _distrik_cache is None:
        from django.contrib.gis.geos import GEOSGeometry, Point
        from lightning.views import KOTA_JAYAPURA_GEOJSON
        feats = json.loads(KOTA_JAYAPURA_GEOJSON.read_text())["features"]
        polys = []
        luas = {}
        for f in feats:
            g = GEOSGeometry(json.dumps(f["geometry"]), srid=4326)
            nama = f["properties"]["KECAMATAN"]
            luas[nama] = g.transform(32754, clone=True).area / 1e6       # UTM 54S
            polys.append((nama, g.prepared, g.extent))
        sel = {}
        for r in range(N):
            lat = G0_LAT + r * GRID
            for k in range(N):
                lon = G0_LON + k * GRID
                for nama, pg, (x0, y0, x1, y1) in polys:
                    if x0 <= lon <= x1 and y0 <= lat <= y1 and pg.contains(Point(lon, lat)):
                        sel[(r, k)] = nama
                        break
        _distrik_cache = (sel, luas)
    return _distrik_cache


def idw(grid, tepi=4):
    """IDW seperti pipeline grid (pangkat 3, radius 0,5°; bobot sel sendiri 1) → array N×N, baris 0 = selatan.
    Hanya dihitung di kotak Kota Jayapura ± tepi sel (peta dipotong ke batas kota); di luar itu 0."""
    import numpy as np
    pts = [(G0_LAT + r * GRID, G0_LON + k * GRID, v[0] + v[1]) for (r, k), v in grid.items()
           if v[0] + v[1] > 0 and 0 <= r < N and 0 <= k < N]
    out = np.zeros((N, N))
    if len(pts) < 3:
        return out
    sel, _luas = distrik_sel()
    r0, r1 = max(min(r for r, _k in sel) - tepi, 0), min(max(r for r, _k in sel) + tepi, N - 1)
    k0, k1 = max(min(k for _r, k in sel) - tepi, 0), min(max(k for _r, k in sel) + tepi, N - 1)
    p = np.array([(a, b) for a, b, _v in pts])
    val = np.array([v for _a, _b, v in pts], dtype=float)
    lon = G0_LON + np.arange(k0, k1 + 1) * GRID
    for r in range(r0, r1 + 1):
        lat = G0_LAT + r * GRID
        d = np.sqrt((p[:, 0][None, :] - lat) ** 2 + (p[:, 1][None, :] - lon[:, None]) ** 2)
        m = d <= IDW_RADIUS
        with np.errstate(divide="ignore"):
            wt = np.where(m, 1.0 / d ** IDW_PANGKAT, 0.0)
        wt[~np.isfinite(wt)] = 1.0
        s = wt.sum(1)
        out[r, k0:k1 + 1] = np.where(s > 0, (wt * val).sum(1) / np.where(s > 0, s, 1), 0)
    return out


def analisis_peta(grid):
    """Kerapatan IDW, ambang kelas, dan rekap per distrik Kota Jayapura untuk satu periode."""
    sel, luas = distrik_sel()
    nilai = idw(grid)
    kota = sorted(nilai[r, k] for r, k in sel)
    batas = None
    if any(kota):
        b1 = bulat_rapi(kota[len(kota) // 2])
        b2 = bulat_rapi(kota[int(len(kota) * 0.85)])
        if b2 <= b1:
            b2 = naik_rapi(b1)
        batas = [b1, b2]
    rows = {nama: {"nama": nama, "pos": 0, "neg": 0, "total": 0, "luas": luas[nama], "sel": 0, "tinggi": 0}
            for nama in luas}
    for (r, k), nama in sel.items():
        x = rows[nama]
        x["sel"] += 1
        v = grid.get((r, k))
        if v:
            x["pos"] += v[0]
            x["neg"] += v[1]
            x["total"] += v[0] + v[1]
        if batas and nilai[r, k] > batas[1]:
            x["tinggi"] += 1
    for x in rows.values():
        x["kerapatan"] = x["total"] / x["luas"] if x["luas"] else 0
        x["tinggi_persen"] = 100 * x["tinggi"] / x["sel"] if x["sel"] else 0
    distrik = sorted(rows.values(), key=lambda x: -x["total"])
    tersambar = sum(1 for v in grid.values() if v[0] + v[1] > 0)
    return {"batas": batas, "distrik": distrik, "kota": sum(x["total"] for x in distrik),
            "tersambar": tersambar, "nilai": nilai}


def _puncak(days, key):
    best = max(days, key=lambda x: x[key]) if days else None
    return {"tanggal": best["tanggal"], "n": best[key]} if best and best[key] else None


def _ringkas(days, jam):
    pos = sum(x["pos"] for x in days)
    neg = sum(x["neg"] for x in days)
    ada = [x for x in days if x["ada"] is not False]
    jam_total = [a + b for a, b in jam]
    return {
        "pos": pos, "neg": neg, "total": pos + neg, "hari": len(days),
        "aktif": sum(1 for x in days if x["total"]), "rata": (pos + neg) / len(ada) if ada else 0,
        "puncak": _puncak(days, "total"), "puncak_pos": _puncak(days, "pos"), "puncak_neg": _puncak(days, "neg"),
        "jam": jam, "jam_puncak": jam_total.index(max(jam_total)) if any(jam_total) else None,
        "kosong": [x["tanggal"] for x in days if x["ada"] is False],
    }


def olah(year, raw, warn):
    """Hitungan mentah (agregat) → data buletin; 'peta' tiap periode masih memuat array 'nilai' (dibuang sebelum
    disimpan ke data.json)."""
    hari_ada = set(raw["hari_ada"]) if raw.get("hari_ada") is not None else None
    awal = datetime.date(year, 1, 1)
    semua = [awal + datetime.timedelta(days=i) for i in range((datetime.date(year + 1, 1, 1) - awal).days)]
    hari = {d.isoformat(): {"tanggal": d.isoformat(), "pos": 0, "neg": 0} for d in semua}
    jam = {m: [[0, 0] for _ in range(24)] for m in range(1, 13)}
    for iso, h, t, c in raw["jam"]:
        x = hari.get(iso)
        if x is None:
            continue
        x["pos" if t == 0 else "neg"] += c
        jam[int(iso[5:7])][h][0 if t == 0 else 1] += c
    for x in hari.values():
        x["total"] = x["pos"] + x["neg"]
        x["ada"] = (x["tanggal"] in hari_ada) if hari_ada is not None else None
    grid = {m: {} for m in range(1, 13)}
    for m, r, k, t, c in raw["grid"]:
        v = grid[m].setdefault((r, k), [0, 0])
        v[0 if t == 0 else 1] += c
    tahunan_grid = {}
    for m in grid:
        for key, v in grid[m].items():
            a = tahunan_grid.setdefault(key, [0, 0])
            a[0] += v[0]
            a[1] += v[1]

    bulan = []
    for m in range(1, 13):
        days = [hari[d.isoformat()] for d in semua if d.month == m]
        for i, x in enumerate(days, 1):
            x["hari"] = i
        b = {"bulan": m, "nama": BULAN[m], "days": days, **_ringkas(days, jam[m])}
        b["peta"] = analisis_peta(grid[m])
        bulan.append(b)
    jam_tahun = [[sum(jam[m][h][0] for m in jam), sum(jam[m][h][1] for m in jam)] for h in range(24)]
    tahun = _ringkas(list(hari.values()), jam_tahun)
    tahun["peta"] = analisis_peta(tahunan_grid)
    ada_data = [b for b in bulan if b["total"]]
    tahun["bulan_maks"] = max(bulan, key=lambda b: b["total"])["bulan"] if ada_data else None
    tahun["bulan_min"] = min(ada_data, key=lambda b: b["total"])["bulan"] if ada_data else None
    tahun["mentah"] = raw.get("mentah", 0)
    if hari_ada is not None:
        kosong = tahun["kosong"]
        if kosong:
            warn.append(f"Tidak ada data sensor pada {len(kosong)} hari: {', '.join(kosong[:8])}"
                        + (" …" if len(kosong) > 8 else "") + ".")
    akhir = max(hari_ada) if hari_ada else None
    if year >= datetime.date.today().year and akhir and akhir < f"{year}-12-31":
        warn.append(f"Tahun {year} belum lengkap: data baru sampai {tgl(akhir)}.")
    return {"year": year, "bulan": bulan, "tahun": tahun, "akhir_data": akhir,
            "kotak": KOTAK, "stasiun": STASIUN, "dibuat": timezone.now().isoformat()}


def collect(year, warn):
    return olah(year, agregat(year), warn)


def untuk_json(d):
    """Salinan data tanpa array kerapatan (numpy) untuk data.json."""
    def bersih(p):
        return {k: v for k, v in p.items() if k != "nilai"}
    return {**d, "bulan": [{**b, "peta": bersih(b["peta"])} for b in d["bulan"]],
            "tahun": {**d["tahun"], "peta": bersih(d["tahun"]["peta"])}}


# --------------------------------------------------------------------- gambar
def _ax(w_mm, h_mm):
    from . import figures
    return figures._fig(w_mm, h_mm)


def _ribuan(ax):
    import matplotlib.ticker
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: angka(v)))


def grafik_bulanan(path, d):
    from . import figures
    fig, ax = _ax(165, 70)
    x = range(12)
    tot = [b["total"] for b in d["bulan"]]
    bars = ax.bar(x, tot, color="#" + NAVY, width=0.62)
    top = max(tot + [1])
    for r, v in zip(bars, tot):
        ax.text(r.get_x() + r.get_width() / 2, v + top * 0.015, angka(v), ha="center", va="bottom", fontsize=6.3,
                color="#1F2937")
    ax.set_xticks(list(x))
    ax.set_xticklabels([BULAN[m][:3] for m in range(1, 13)], fontsize=7)
    ax.set_ylim(0, top * 1.12)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("Jumlah sambaran", fontsize=7)
    _ribuan(ax)
    return figures._save(fig, path)


def grafik_cg(path, d):
    from . import figures
    fig, ax = _ax(165, 70)
    pos = [b["pos"] for b in d["bulan"]]
    neg = [b["neg"] for b in d["bulan"]]
    w = 0.38
    top = max(pos + neg + [1])
    for off, vals, col, lab in ((-w / 2, pos, MERAH, "CG+"), (w / 2, neg, BIRU, "CG−")):
        bars = ax.bar([i + off for i in range(12)], vals, width=w, color=col, label=lab)
        for r, v in zip(bars, vals):
            if v:
                ax.text(r.get_x() + r.get_width() / 2, v + top * 0.012, angka(v), ha="center", va="bottom",
                        fontsize=4.8, rotation=90, color="#1F2937")
    ax.set_xticks(range(12))
    ax.set_xticklabels([BULAN[m][:3] for m in range(1, 13)], fontsize=7)
    ax.set_ylim(0, top * 1.2)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("Jumlah sambaran", fontsize=7)
    ax.legend(fontsize=7, frameon=False, loc="upper left", ncol=2)
    _ribuan(ax)
    return figures._save(fig, path)


def grafik_jam(path, jam, w_mm=165, h_mm=62):
    from . import figures
    fig, ax = _ax(w_mm, h_mm)
    pos = [a for a, _b in jam]
    neg = [b for _a, b in jam]
    ax.bar(range(24), neg, color=BIRU, width=0.7, label="CG−")
    ax.bar(range(24), pos, bottom=neg, color=MERAH, width=0.7, label="CG+")
    ax.set_xticks(range(24))
    ax.set_xticklabels([f"{h:02d}" for h in range(24)], fontsize=6.5)
    ax.set_xlim(-0.6, 23.6)
    ax.grid(axis="x", visible=False)
    ax.set_xlabel("Jam (WIT)", fontsize=7)
    ax.set_ylabel("Jumlah sambaran", fontsize=7)
    ax.legend(fontsize=7, frameon=False, loc="upper left", ncol=2)
    _ribuan(ax)
    return figures._save(fig, path)


def grafik_harian(path, b):
    from . import figures
    fig, ax = _ax(165, 54)
    days = b["days"]
    x = [x["hari"] for x in days]
    w = 0.4
    ax.bar([i - w / 2 for i in x], [x["pos"] for x in days], width=w, color=MERAH, label="CG+")
    ax.bar([i + w / 2 for i in x], [x["neg"] for x in days], width=w, color=BIRU, label="CG−")
    for x_ in days:
        if x_["ada"] is False:
            ax.axvspan(x_["hari"] - 0.5, x_["hari"] + 0.5, color="#E5E7EB", zorder=0)
    ax.set_xticks(x)
    ax.set_xticklabels([str(i) for i in x], fontsize=6)
    ax.set_xlim(0.4, len(x) + 0.6)
    ax.grid(axis="x", visible=False)
    ax.set_xlabel("Tanggal", fontsize=7)
    ax.set_ylabel("Jumlah sambaran", fontsize=7)
    ax.legend(fontsize=7, frameon=False, loc="upper left", ncol=2)
    _ribuan(ax)
    return figures._save(fig, path)


def peta(path, year, month, p):
    """Peta kerapatan (lightning.layout) dari hasil analisis_peta; None bila sambaran terlalu sedikit."""
    from lightning.layout import render_layout
    if not p["batas"] or p["tersambar"] < JUMLAH_MIN_PETA:
        return None
    nilai = p["nilai"]
    cells = [SimpleNamespace(latitude=G0_LAT + r * GRID, longitude=G0_LON + k * GRID, idw_smooth=float(nilai[r, k]),
                             total=1 if nilai[r, k] > 0 else 0)
             for r in range(N) for k in range(N)]
    periode = None if month else f"TAHUN {year}"
    Path(path).write_bytes(render_layout(year, month, cells, batas=p["batas"], periode=periode))
    return Path(path).name


def figures_semua(d, imgdir, warn, step=None):
    figs = {}
    y = d["year"]

    def run(key, fn, *args):
        try:
            name = fn(*args)
            if name:
                figs[key] = name
        except Exception as exc:                     # noqa: BLE001
            logger.warning("Buletin petir %s: %s gagal: %s", y, key, exc)
            warn.append(f"Gambar {key} tidak bisa dibuat ({str(exc)[:120]}).")

    run("bulanan", grafik_bulanan, imgdir / "bulanan.png", d)
    run("cg", grafik_cg, imgdir / "cg-bulanan.png", d)
    run("jam", grafik_jam, imgdir / "jam.png", d["tahun"]["jam"])
    if step:
        step("Menggambar peta kerapatan tahunan")
    run("peta", peta, imgdir / "peta-tahun.png", y, None, d["tahun"]["peta"])
    for b in d["bulan"]:
        m = b["bulan"]
        if step:
            step(f"Menggambar grafik dan peta {b['nama']}")
        run(f"harian{m}", grafik_harian, imgdir / f"harian-{m:02d}.png", b)
        run(f"peta{m}", peta, imgdir / f"peta-{m:02d}.png", y, m, b["peta"])
    return figs


# --------------------------------------------------------------------- teks
LATAR = [
    "Petir adalah gejala alam berupa kilatan cahaya sesaat yang menyilaukan di langit, yang beberapa saat kemudian "
    "disusul suara menggelegar yang disebut guntur. Petir paling sering terjadi pada musim hujan. Secara fisis, petir "
    "merupakan pelepasan muatan listrik statis dari awan badai guntur (Cumulonimbus) yang disertai pancaran cahaya dan "
    "radiasi elektromagnetik. Berdasarkan arah pelepasan muatannya, petir dibedakan menjadi empat jenis, yaitu petir "
    "awan ke tanah (cloud to ground, CG), petir di dalam awan (intracloud, IC), petir antarawan (cloud to cloud, CC), "
    "dan petir awan ke udara (cloud to air, CA). Petir awan ke tanah paling berbahaya karena dapat langsung mengenai "
    "manusia, bangunan, dan peralatan, sehingga buletin ini berfokus pada jenis tersebut.",
    "Stasiun Geofisika Kelas I Jayapura mempunyai tugas pokok dan fungsi melaksanakan pengamatan, pengumpulan dan "
    "penyebaran data, pengolahan dan analisis, serta pelayanan jasa geofisika. Di bidang listrik udara, stasiun ini "
    "mengamati, mengumpulkan, mengolah, dan menganalisis data sambaran petir, khususnya di wilayah Kota Jayapura dan "
    "sekitarnya.",
    "Pengamatan petir dilakukan dengan sensor Boltek StormTracker Lightning Detector yang terpasang pada komputer "
    "melalui kartu PCI dan diolah dengan perangkat lunak NexStorm. Saat petir menyambar, sensor menangkap gelombang "
    "elektromagnetik yang dipancarkan arus petir. NexStorm kemudian menentukan waktu, jenis, dan koordinat setiap "
    "sambaran, lalu menyimpannya ke dalam basis data. Jangkauan deteksi alat ini mencapai sekitar 500 km dari stasiun.",
]

TIPS = [
    "Saat berada di luar ruangan, segera masuk ke bangunan yang kokoh atau ke dalam mobil dengan jendela tertutup.",
    "Hindari tempat terbuka, seperti sawah, lapangan, pantai, atau taman.",
    "Jangan berteduh di bawah pohon, terutama pohon tinggi yang berdiri sendiri.",
    "Jauhi tiang listrik, menara, dan benda tinggi lain yang mudah tersambar petir.",
    "Segera keluar dari kolam renang, laut, atau sungai, dan hindari genangan air.",
    "Jika sedang mengendarai sepeda motor, segera berhenti dan cari tempat berlindung.",
    "Jangan berdiri berdekatan dengan orang lain; beri jarak beberapa meter.",
    "Hindari menggunakan telepon dan peralatan elektronik, terutama yang tersambung ke jaringan listrik.",
    "Matikan peralatan elektronik dan cabut stekernya dari stopkontak.",
]
CATATAN = [
    "Jika terjebak di tempat terbuka dan tidak ada tempat berlindung, berjongkoklah dengan kedua kaki rapat, "
    "tundukkan kepala serendah mungkin, dan tutup telinga dengan tangan. Jangan berbaring di tanah. Posisi ini "
    "hanya upaya terakhir untuk mengurangi risiko, bukan perlindungan penuh.",
    "Alas kaki berbahan karet tidak melindungi dari sambaran langsung; tetap utamakan mencari tempat berlindung.",
    "Tunggu sekitar 30 menit setelah guntur terakhir terdengar sebelum kembali beraktivitas di luar ruangan.",
]
ISTILAH = [
    ("CG (cloud to ground)", "Petir awan ke tanah, yaitu pelepasan muatan listrik dari awan ke permukaan bumi."),
    ("CG+", "Sambaran awan ke tanah yang memindahkan muatan positif ke tanah. Jumlahnya lebih sedikit daripada CG−, "
            "tetapi arusnya umumnya lebih besar dan berlangsung lebih lama."),
    ("CG−", "Sambaran awan ke tanah yang memindahkan muatan negatif ke tanah; jenis sambaran yang paling umum."),
    ("IC (intracloud)", "Petir yang terjadi di dalam satu awan dan tidak mencapai tanah."),
    ("Grid", "Pembagian wilayah ke dalam sel persegi berukuran sama; buletin ini memakai sel 0,01° × 0,01° "
             "(± 1,1 km × 1,1 km)."),
    ("IDW", "Inverse Distance Weighting, yaitu interpolasi yang menaksir nilai suatu titik dari nilai di sekitarnya "
            "dengan bobot yang makin kecil untuk titik yang makin jauh."),
    ("Kerapatan sambaran", "Jumlah sambaran per satuan luas (sambaran/km²)."),
    ("WIT", "Waktu Indonesia Timur (UTC+9)."),
]


def _jam_teks(h):
    return f"{h:02d}.00–{h:02d}.59 WIT"


def teks_distrik(p):
    """Kalimat sambaran per distrik Kota Jayapura."""
    ds = [x for x in p["distrik"] if x["total"]]
    if not ds:
        return "Tidak tercatat sambaran petir di dalam batas wilayah Kota Jayapura."
    banyak = ds[0]
    rapat = max(ds, key=lambda x: x["kerapatan"])
    s = (f"Di dalam batas wilayah Kota Jayapura tercatat {angka(p['kota'])} sambaran. Sambaran terbanyak terjadi di "
         f"Distrik {banyak['nama']} ({angka(banyak['total'])} kali")
    if rapat["nama"] == banyak["nama"]:
        s += f"), yang sekaligus memiliki kerapatan tertinggi ({angka(rapat['kerapatan'], 1)} sambaran/km²)."
    else:
        s += (f"), sedangkan kerapatan tertinggi terdapat di Distrik {rapat['nama']} "
              f"({angka(rapat['kerapatan'], 1)} sambaran/km²).")
    tinggi = [x["nama"] for x in sorted(p["distrik"], key=lambda x: -x["tinggi_persen"]) if x["tinggi_persen"] >= 25]
    if p["batas"] and tinggi:
        s += (f" Kelas kerapatan tinggi (lebih dari {angka(p['batas'][1], 1 if p['batas'][1] % 1 else 0)} sambaran per "
              f"sel grid) terutama mencakup Distrik {daftar(tinggi)}.")
    return s


def teks_bulan(b, year, no_grafik, no_peta, no_tabel, sebelumnya=None):
    nama = f"{b['nama']} {year}"
    if not b["total"]:
        out = [f"Sepanjang bulan {nama} tidak tercatat sambaran petir awan ke tanah di wilayah Kota Jayapura dan "
               f"sekitarnya."]
        if b["kosong"]:
            out.append(f"Data tidak tersedia pada tanggal {rentang_hari(int(x[8:]) for x in b['kosong'])} {nama}.")
        return out
    p1 = (f"Sepanjang bulan {nama} tercatat {angka(b['total'])} sambaran petir awan ke tanah di wilayah Kota "
          f"Jayapura dan sekitarnya, terdiri atas {angka(b['pos'])} sambaran CG+ ({persen(b['pos'], b['total'])}%) dan "
          f"{angka(b['neg'])} sambaran CG− ({persen(b['neg'], b['total'])}%). Sambaran terjadi pada {b['aktif']} dari "
          f"{b['hari']} hari, dengan rata-rata {angka(b['rata'], 1)} sambaran per hari.")
    if sebelumnya and sebelumnya["total"]:
        ubah = 100 * (b["total"] - sebelumnya["total"]) / sebelumnya["total"]
        p1 += (f" Jumlah ini {'naik' if ubah >= 0 else 'turun'} {angka(abs(ubah), 1)}% dibandingkan bulan "
               f"{sebelumnya['nama']}.")
    pp, pn, pk = b["puncak_pos"], b["puncak_neg"], b["puncak"]
    p2 = f"Jumlah sambaran harian tertinggi terjadi pada tanggal {tgl(pk['tanggal'])}, yaitu {angka(pk['n'])} kali. "
    if pp and pn and pp["tanggal"] == pn["tanggal"]:
        p2 += (f"Sambaran CG+ dan CG− terbanyak sama-sama terjadi pada tanggal tersebut, masing-masing "
               f"{angka(pp['n'])} dan {angka(pn['n'])} kali" if pp["tanggal"] == pk["tanggal"] else
               f"Sambaran CG+ dan CG− terbanyak sama-sama terjadi pada tanggal {tgl(pp['tanggal'])}, masing-masing "
               f"{angka(pp['n'])} dan {angka(pn['n'])} kali")
    else:
        bag = []
        if pp:
            bag.append(f"CG+ terbanyak terjadi pada tanggal {tgl(pp['tanggal'])}, yaitu {angka(pp['n'])} kali")
        if pn:
            bag.append(f"CG− terbanyak {'' if pp else 'terjadi '}pada tanggal {tgl(pn['tanggal'])}, yaitu "
                       f"{angka(pn['n'])} kali")
        p2 += "Sambaran " + ", sedangkan ".join(bag)
    p2 += f" (Gambar {no_grafik})."
    if b["jam_puncak"] is not None:
        p2 += f" Sambaran paling sering terjadi pada pukul {_jam_teks(b['jam_puncak'])}."
    if b["kosong"]:
        p2 += (f" Data tidak tersedia pada tanggal {rentang_hari(int(x[8:]) for x in b['kosong'])} {nama}, sehingga "
               f"jumlah bulan ini dapat lebih kecil daripada kenyataannya.")
    p3 = teks_distrik(b["peta"])
    if no_peta:
        p3 = p3.rstrip(".") + f" (Gambar {no_peta})."
    p3 += f" Jumlah sambaran per hari selama bulan {nama} disajikan pada Tabel {no_tabel}."
    return [p1, p2, p3]


# --------------------------------------------------------------------- dokumen
class PetirDoc(TerbitDoc):
    KEPALA = "Buletin Tahunan Listrik Udara Tahun {year}"

    def __init__(self, d, imgdir, figs, redaksi=None, ttd=None, halaman=None):
        super().__init__(d, imgdir, "menit", redaksi, ttd, halaman)
        self.figs = figs

    def judul(self, text, break_before=True, after=10):
        p = self.par(text, 14, True, align="c", after=after, color=NAVY)
        if break_before:
            self.page_break(p)
        p.paragraph_format.keep_with_next = True
        return p

    def isi(self, text, after=6, spacing=1.3):
        return self.par(text, align="j", after=after, spacing=spacing, indent=1.0)

    def gambar(self, key, caption, width=165, break_before=False):
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Mm
        if not self.figs.get(key):
            return None
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = self._pt(4)
        if break_before:
            p.paragraph_format.page_break_before = True
        p.add_run().add_picture(str(self.imgdir / self.figs[key]), width=Mm(width))
        self.caption("Gambar", caption)
        return self.gambar_no

    @staticmethod
    def _pt(v):
        from docx.shared import Pt
        return Pt(v)

    def cover(self):
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Mm
        y = self.d["year"]
        self.par(before=70)
        if LOGO.is_file():
            p = self.doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.add_run().add_picture(str(LOGO), width=Mm(32))
        self.par("BULETIN TAHUNAN", 16, True, align="c", before=26, color=NAVY)
        self.par("LISTRIK UDARA (PETIR)", 24, True, align="c", before=4, color=NAVY)
        self.par(f"TAHUN {y}", 22, True, align="c", before=4, color="C55A11")
        self.par("Sambaran Petir Awan ke Tanah di Wilayah Kota Jayapura dan Sekitarnya", 12, align="c", before=18,
                 italic=True)
        self.par(before=150)
        self.par("BADAN METEOROLOGI, KLIMATOLOGI, DAN GEOFISIKA", 11, align="c", color=NAVY)
        self.par("STASIUN GEOFISIKA KELAS I JAYAPURA", 12, True, align="c", before=2, color=NAVY)

    def kata_pengantar(self):
        from docx.shared import Pt
        y = self.d["year"]
        self.par("KATA PENGANTAR", 14, True, align="c", after=18, color=NAVY)
        teks = [
            f"Puji syukur kami panjatkan ke hadirat Tuhan Yang Maha Esa atas terselesaikannya Buletin Tahunan Listrik "
            f"Udara Tahun {y} Stasiun Geofisika Kelas I Jayapura. Buletin ini menyajikan hasil pengamatan sambaran "
            f"petir awan ke tanah di wilayah Kota Jayapura dan sekitarnya selama tahun {y}, meliputi rekap tahunan, "
            f"analisis setiap bulan, peta kerapatan sambaran, dan jumlah sambaran harian.",
            "Kami berharap informasi ini bermanfaat bagi pemerintah daerah, instansi terkait, dan masyarakat sebagai "
            "bahan pertimbangan dalam upaya mitigasi bahaya petir, perencanaan pembangunan, serta perlindungan "
            "bangunan dan peralatan dari sambaran petir.",
            "Kami menyampaikan terima kasih kepada seluruh pegawai Stasiun Geofisika Kelas I Jayapura yang telah "
            "membantu penyusunan buletin ini. Kami menyadari bahwa buletin ini masih memiliki kekurangan. Oleh karena "
            "itu, kritik dan saran yang membangun sangat kami harapkan demi penyempurnaan edisi berikutnya.",
        ]
        for t in teks:
            self.par(t, align="j", after=8, spacing=1.4, indent=1.0)
        tbl = self.doc.add_table(rows=1, cols=2)
        _no_borders(tbl)
        self.widths(tbl, [95, 75])
        c = tbl.cell(0, 1)
        p = c.paragraphs[0]
        p.paragraph_format.space_before = Pt(30)
        p.add_run(f"Jayapura, {tanggal_id(self.ttd)}")
        c.add_paragraph("Kepala Stasiun,")
        for _ in range(3):
            c.add_paragraph()
        r = c.add_paragraph().add_run(self.redaksi.get("kepala") or REDAKSI_BAWAAN["kepala"])
        r.bold, r.underline = True, True

    def entri_isi(self):
        y = self.d["year"]
        e = [("item", "Kata Pengantar", "kata"), ("item", "Daftar Isi", "isi"),
             ("item", "Bab I  Pendahuluan", "pendahuluan"), ("sub", "1.1  Latar Belakang", "pendahuluan"),
             ("sub", "1.2  Tujuan", "pendahuluan"), ("item", "Bab II  Data dan Metode", "metode"),
             ("item", f"Bab III  Analisis Sambaran Petir Tahun {y}", "tahunan"),
             ("item", "Bab IV  Analisis Bulanan", "b1")]
        e += [("sub", f"4.{b['bulan']}  {b['nama']} {y}", f"b{b['bulan']}") for b in self.d["bulan"]]
        e += [("item", "Tips Menghindari Risiko Tersambar Petir", "tips"), ("item", "Daftar Istilah", "istilah")]
        return e

    def daftar_isi(self):
        from docx.shared import Pt
        h = self.halaman
        p = self.par("DAFTAR ISI", 14, True, align="c", after=12, color=NAVY)
        self.page_break(p)
        tbl = self.doc.add_table(rows=0, cols=2)
        _no_borders(tbl)
        for kind, text, key in self.entri_isi():
            row = tbl.add_row()
            _cant_split(row)
            a, b = row.cells
            size = 10 if kind == "item" else 9.5
            self.cell_text(a, ("      " if kind == "sub" else "") + text, size=size, bold=kind == "item", align="l")
            self.cell_text(b, str(h[key]) if h.get(key) else "", size=size, bold=kind == "item", align="r")
            for c in (a, b):
                _dotted_bottom(c)
                c.paragraphs[0].paragraph_format.space_before = Pt(1.5)
                c.paragraphs[0].paragraph_format.space_after = Pt(1.5)
        self.widths(tbl, [155, 15])
        self.redaksi_tabel()

    def pendahuluan(self):
        y = self.d["year"]
        self.judul("BAB I  PENDAHULUAN", after=8)
        self.subjudul("1.1  Latar Belakang", before=4)
        for t in LATAR:
            self.isi(t)
        self.subjudul("1.2  Tujuan")
        self.isi(f"Buletin Tahunan Listrik Udara Tahun {y} disusun dengan tujuan sebagai berikut:", after=3)
        for i, t in enumerate((
                f"menyajikan laporan hasil pengamatan petir yang dilakukan secara terus-menerus sepanjang tahun {y};",
                f"memberikan informasi kondisi sambaran petir di wilayah Kota Jayapura dan sekitarnya selama tahun "
                f"{y} sebagai bahan pertimbangan dalam upaya mitigasi bahaya petir."), 1):
            p = self.par(f"{i}.\t{t}", align="j", after=3, spacing=1.3)
            self._gantung(p)

    def _gantung(self, p, kiri=1.6, gantung=0.6):
        from docx.shared import Cm
        pf = p.paragraph_format
        pf.left_indent = Cm(kiri)
        pf.first_line_indent = Cm(-gantung)
        pf.tab_stops.add_tab_stop(Cm(kiri))

    def metode(self):
        lat, lon, elev = STASIUN
        s, n, w, e = KOTAK
        self.judul("BAB II  DATA DAN METODE")
        for t in (
            f"Stasiun Geofisika Kelas I Jayapura terletak pada koordinat {angka(abs(lat), 2)}° LS dan "
            f"{angka(lon, 2)}° BT dengan ketinggian {angka(elev, 2)} m di atas permukaan laut. Buletin ini menganalisis "
            f"sambaran petir awan ke tanah (CG+ dan CG−) di dalam kotak pengamatan 1° × 1° yang berpusat di stasiun, "
            f"yaitu {angka(abs(n), 2)}°–{angka(abs(s), 2)}° LS dan {angka(w, 2)}°–{angka(e, 2)}° BT (± 111 km × 111 km). "
            f"Kotak ini mencakup seluruh Kota Jayapura, sebagian Kabupaten Jayapura dan Kabupaten Keerom, serta "
            f"wilayah perbatasan Papua Nugini. Petir di dalam awan (IC) tidak dihitung.",
            "Waktu sambaran dinyatakan dalam Waktu Indonesia Timur (WIT = UTC+9); satu hari dihitung dari pukul 00.00 "
            "sampai 23.59 WIT.",
            "Data diambil dari basis data sambaran NexStorm. Rekaman kembar, yaitu rekaman dengan waktu (hingga "
            "milidetik), koordinat, dan jenis yang sama, hanya dihitung satu kali. Rekaman seperti ini muncul ketika "
            "satu berkas data terimpor lebih dari sekali, sehingga angka pada buletin ini dapat berbeda dengan "
            "laporan yang disusun sebelum data dibersihkan.",
            "Untuk peta kerapatan, wilayah dibagi ke dalam grid 0,01° × 0,01° (± 1,1 km × 1,1 km). Jumlah sambaran "
            f"setiap sel dihaluskan dengan interpolasi Inverse Distance Weighting (IDW; pangkat {IDW_PANGKAT:g}, "
            f"radius {angka(IDW_RADIUS, 1)}°), lalu dibagi ke dalam tiga kelas kerapatan: rendah, sedang, dan tinggi. "
            "Karena jumlah sambaran sangat berbeda antarbulan, batas kelas ditentukan untuk setiap peta dari sebaran "
            "nilai di wilayah Kota Jayapura (median dan persentil ke-85, dibulatkan) dan dicantumkan pada legenda.",
            "Jumlah sambaran per distrik dihitung dari sel grid yang titik tengahnya berada di dalam batas distrik "
            "(batas administrasi BPS). Kerapatan distrik adalah jumlah sambaran dibagi luas distrik.",
        ):
            self.isi(t)

    def tahunan(self):
        d, y, t = self.d, self.d["year"], self.d["tahun"]
        self.judul(f"BAB III  ANALISIS SAMBARAN PETIR TAHUN {y}")
        if not t["total"]:
            self.isi(f"Sepanjang tahun {y} tidak tercatat sambaran petir awan ke tanah di wilayah pengamatan.")
            return
        bmaks, bmin = BULAN[t["bulan_maks"]], BULAN[t["bulan_min"]]
        bm = d["bulan"][t["bulan_maks"] - 1]
        bn = d["bulan"][t["bulan_min"] - 1]
        g1 = self.gambar_no + 1
        tab = self.tabel_no + 1
        self.isi(
            f"Selama Januari sampai Desember {y} tercatat {angka(t['total'])} sambaran petir awan ke tanah di wilayah "
            f"Kota Jayapura dan sekitarnya, terdiri atas {angka(t['pos'])} sambaran CG+ ({persen(t['pos'], t['total'])}%) "
            f"dan {angka(t['neg'])} sambaran CG− ({persen(t['neg'], t['total'])}%). Sambaran terjadi pada {t['aktif']} "
            f"dari {t['hari']} hari, dengan rata-rata {angka(t['rata'], 1)} sambaran per hari (Tabel {tab}).")
        pk = t["puncak"]
        self.isi(
            f"Jumlah sambaran bulanan terbanyak terjadi pada bulan {bmaks}, yaitu {angka(bm['total'])} kali, dan "
            f"paling sedikit pada bulan {bmin}, yaitu {angka(bn['total'])} kali (Gambar {g1}). Sambaran CG+ dan CG− "
            + (f"terbanyak juga terjadi pada bulan {bmaks}, masing-masing {angka(bm['pos'])} dan {angka(bm['neg'])} "
               f"kali" if max(d["bulan"], key=lambda b: b["pos"])["bulan"] == bm["bulan"] ==
               max(d["bulan"], key=lambda b: b["neg"])["bulan"] else
               f"terbanyak masing-masing terjadi pada bulan {BULAN[max(d['bulan'], key=lambda b: b['pos'])['bulan']]} "
               f"dan {BULAN[max(d['bulan'], key=lambda b: b['neg'])['bulan']]}")
            + f" (Gambar {g1 + 1}). Jumlah sambaran harian tertinggi sepanjang tahun terjadi pada tanggal "
              f"{tgl(pk['tanggal'])}, yaitu {angka(pk['n'])} kali.")
        if t["jam_puncak"] is not None:
            jt = [a + b for a, b in t["jam"]]
            siang = sum(jt[12:24])
            self.isi(
                f"Berdasarkan waktu kejadiannya, sambaran paling sering terjadi pada pukul {_jam_teks(t['jam_puncak'])}; "
                f"{persen(siang, t['total'], 0)}% sambaran terjadi antara pukul 12.00 dan 23.59 WIT (Gambar {g1 + 2}).")
        self.isi(teks_distrik(t["peta"]).rstrip(".") + f" (Gambar {g1 + 3} dan Tabel {tab + 1}).")
        self.rekap_tabel()
        self.gambar("bulanan", f"Jumlah sambaran petir awan ke tanah per bulan, wilayah Kota Jayapura dan "
                               f"sekitarnya, tahun {y}.")
        self.gambar("cg", f"Jumlah sambaran CG+ dan CG− per bulan, wilayah Kota Jayapura dan sekitarnya, tahun {y}.")
        self.gambar("jam", f"Sebaran sambaran petir awan ke tanah menurut jam kejadian (WIT), tahun {y}.")
        self.gambar("peta", f"Peta kerapatan sambaran petir wilayah Kota Jayapura tahun {y}. Kelas kerapatan = "
                            f"jumlah sambaran per sel grid 0,01° hasil interpolasi IDW.", width=170)
        self.distrik_tabel(t["peta"], f"Jumlah dan kerapatan sambaran petir per distrik di Kota Jayapura, tahun {y}.")

    def rekap_tabel(self):
        y = self.d["year"]
        p = self.caption("Tabel", f"Rekapitulasi sambaran petir awan ke tanah per bulan, tahun {y}.")
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = self._pt(8)
        rows = []
        for b in self.d["bulan"]:
            pk = b["puncak"]
            rows.append([b["nama"], angka(b["pos"]), angka(b["neg"]), angka(b["total"]),
                         persen(b["pos"], b["total"]) if b["total"] else "–", str(b["aktif"]), angka(b["rata"], 1),
                         f"{int(pk['tanggal'][8:])} ({angka(pk['n'])})" if pk else "–"])
        t = self.d["tahun"]
        bold = "DEEAF6"
        rows.append([("Jumlah", bold), (angka(t["pos"]), bold), (angka(t["neg"]), bold), (angka(t["total"]), bold),
                     (persen(t["pos"], t["total"]) if t["total"] else "–", bold), (str(t["aktif"]), bold),
                     (angka(t["rata"], 1), bold), ("", bold)])
        self.tabel(["Bulan", "CG+", "CG−", "Total", "CG+ (%)", "Hari ada sambaran", "Rata-rata per hari",
                    "Hari puncak (jumlah)"], rows, [24, 20, 20, 22, 16, 20, 20, 28], size=8.5, align="lccccccc")

    def distrik_tabel(self, pk, caption):
        p = self.caption("Tabel", caption)
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = self._pt(8)
        rows = [[x["nama"], angka(x["luas"], 1), angka(x["pos"]), angka(x["neg"]), angka(x["total"]),
                 angka(x["kerapatan"], 1), persen(x["total"], pk["kota"]) if pk["kota"] else "–"]
                for x in pk["distrik"]]
        bold = "DEEAF6"
        luas = sum(x["luas"] for x in pk["distrik"])
        rows.append([("Kota Jayapura", bold), (angka(luas, 1), bold),
                     (angka(sum(x["pos"] for x in pk["distrik"])), bold),
                     (angka(sum(x["neg"] for x in pk["distrik"])), bold), (angka(pk["kota"]), bold),
                     (angka(pk["kota"] / luas, 1) if luas else "–", bold), ("100" if pk["kota"] else "–", bold)])
        self.tabel(["Distrik", "Luas (km²)", "CG+", "CG−", "Total", "Kerapatan (per km²)", "Porsi (%)"], rows,
                   [36, 20, 22, 22, 24, 26, 20], size=8.5, align="lcccccc")
        self.par("Luas dihitung dari poligon batas distrik; jumlah sambaran dari sel grid yang titik tengahnya di "
                 "dalam distrik.", 8, italic=True, before=3)

    def bulan_bab(self, b, sebelumnya):
        y = self.d["year"]
        m = b["bulan"]
        if m == 1:
            self.judul("BAB IV  ANALISIS BULANAN", after=8)
        p = self.par(f"4.{m}  {b['nama'].upper()} {y}", 13, True, after=8, color=NAVY)
        if m != 1:
            self.page_break(p)
        p.paragraph_format.keep_with_next = True
        no_g = self.gambar_no + 1
        no_p = no_g + 1 if self.figs.get(f"peta{m}") else None
        no_t = self.tabel_no + 1
        for t in teks_bulan(b, y, no_g, no_p, no_t, sebelumnya):
            self.isi(t, after=4, spacing=1.2)
        self.gambar(f"harian{m}", f"Jumlah sambaran CG+ dan CG− per hari, wilayah Kota Jayapura dan sekitarnya, "
                                  f"{b['nama']} {y}.")
        self.gambar(f"peta{m}", f"Peta kerapatan sambaran petir wilayah Kota Jayapura, {b['nama']} {y}.", width=138)
        self.harian_tabel(b)

    def harian_tabel(self, b):
        y = self.d["year"]
        p = self.caption("Tabel", f"Jumlah sambaran petir per hari di wilayah Kota Jayapura dan sekitarnya, "
                                  f"{b['nama']} {y}.")
        p.paragraph_format.page_break_before = True
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = self._pt(0)
        pk = b["puncak"]["tanggal"] if b["puncak"] else None
        rows = []
        for x in b["days"]:
            if x["ada"] is False:
                vals = [str(x["hari"]), tgl(x["tanggal"]), "–", "–", "–"]
            else:
                vals = [str(x["hari"]), tgl(x["tanggal"]), angka(x["pos"]), angka(x["neg"]), angka(x["total"])]
            if x["tanggal"] == pk:
                vals = [(v, "FFF2CC") for v in vals]
            rows.append(vals)
        bold = "DEEAF6"
        rows.append([("", bold), ("Jumlah", bold), (angka(b["pos"]), bold), (angka(b["neg"]), bold),
                     (angka(b["total"]), bold)])
        ada = [x for x in b["days"] if x["ada"] is not False] or [None]
        n = len(ada) if ada[0] else 1
        rows.append([("", bold), ("Rata-rata per hari", bold), (angka(b["pos"] / n, 1), bold),
                     (angka(b["neg"] / n, 1), bold), (angka(b["total"] / n, 1), bold)])
        tbl = self.tabel(["No", "Tanggal", "CG+", "CG−", "Total"], rows, [12, 48, 32, 32, 32], size=8.5,
                         align="ccccc")
        from docx.shared import Mm
        for row in tbl.rows:
            row.height = Mm(6.2)
        ket = "Baris kuning = hari dengan sambaran terbanyak."
        if b["kosong"]:
            ket += " Tanda – = data tidak tersedia."
        self.par(ket, 8, italic=True, before=3, align="c")

    def tips(self):
        self.judul("TIPS MENGHINDARI RISIKO TERSAMBAR PETIR")
        self.isi("Ketika awan gelap mulai menumpuk dan guntur terdengar, petir dapat menyambar di sekitar kita. "
                 "Lakukan langkah-langkah berikut untuk mengurangi risiko tersambar petir.", after=6)
        for t in TIPS:
            p = self.par(f"•\t{t}", align="j", after=4, spacing=1.3)
            self._gantung(p, 1.2, 0.6)
        self.subjudul("Catatan", before=10)
        for t in CATATAN:
            p = self.par(f"•\t{t}", align="j", after=4, spacing=1.3)
            self._gantung(p, 1.2, 0.6)

    def istilah(self):
        self.judul("DAFTAR ISTILAH", break_before=False, after=8)
        self.doc.paragraphs[-1].paragraph_format.space_before = self._pt(24)
        tbl = self.doc.add_table(rows=0, cols=2)
        _no_borders(tbl)
        for a, b in ISTILAH:
            row = tbl.add_row()
            _cant_split(row)
            self.cell_text(row.cells[0], a, size=10, bold=True, align="l")
            self.cell_text(row.cells[1], b, size=10, align="l")
            for c in row.cells:
                c.paragraphs[0].paragraph_format.space_after = self._pt(4)
                c.vertical_alignment = 0
        self.widths(tbl, [42, 128])

    def build(self, figs=None):
        from docx.enum.section import WD_SECTION
        from docx.oxml import OxmlElement
        from .terbit import _w
        self.setup()
        self.cover()
        sec = self.doc.add_section(WD_SECTION.NEW_PAGE)
        pg = sec._sectPr.find(_w("w:pgNumType"))
        if pg is None:
            pg = OxmlElement("w:pgNumType")
            sec._sectPr.append(pg)
        pg.set(_w("w:start"), "1")
        self.header_footer(sec)
        first = self.doc.sections[0]
        first.header.is_linked_to_previous = False
        first.footer.is_linked_to_previous = False
        self.kata_pengantar()
        self.daftar_isi()
        self.pendahuluan()
        self.metode()
        self.tahunan()
        for i, b in enumerate(self.d["bulan"]):
            self.bulan_bab(b, self.d["bulan"][i - 1] if i else None)
        self.tips()
        self.istilah()

    def save(self, path, figs=None):
        self.build()
        part = Path(path).with_suffix(".part.docx")
        self.doc.save(str(part))
        part.replace(path)


def build_docx(d, figs, imgdir, path, redaksi=None, ttd=None, halaman=None):
    PetirDoc(d, imgdir, figs, redaksi, ttd, halaman).save(path)


def cari_halaman(pdf_path, urutan):
    """{kunci: nomor halaman cetak} untuk judul [(kunci, teks baris judul)] yang dicari berurutan di teks PDF;
    halaman 'Hal' = halaman fisik − 1 (sampul)."""
    proc = subprocess.run(["pdftotext", str(pdf_path), "-"], capture_output=True, text=True, timeout=120)
    pages = [[" ".join(ln.split()) for ln in pg.splitlines() if ln.strip()] for pg in proc.stdout.split("\f")]
    out, mulai = {}, 2
    for key, judul in urutan:
        for i in range(mulai, len(pages) + 1):
            if judul in pages[i - 1]:
                out[key] = i - 1
                mulai = i
                break
    return out


def halaman_bagian(pdf_path, d):
    """Nomor halaman tiap entri Daftar Isi dan jumlah entri yang dicari."""
    y = d["year"]
    urutan = [("kata", "KATA PENGANTAR"), ("isi", "DAFTAR ISI"), ("pendahuluan", "BAB I PENDAHULUAN"),
              ("metode", "BAB II DATA DAN METODE"), ("tahunan", f"BAB III ANALISIS SAMBARAN PETIR TAHUN {y}")]
    urutan += [(f"b{b['bulan']}", f"4.{b['bulan']} {b['nama'].upper()} {y}") for b in d["bulan"]]
    urutan += [("tips", "TIPS MENGHINDARI RISIKO TERSAMBAR PETIR"), ("istilah", "DAFTAR ISTILAH")]
    return cari_halaman(pdf_path, urutan), len(urutan)


# --------------------------------------------------------------------- utama
def build(year, redaksi=None, ttd=None, raw=None):
    """Bangun edisi; selalu meninggalkan status.json ready/error. raw = hasil agregat() (uji tanpa basis data)."""
    outdir = edisi_dir(year)
    imgdir = outdir / "img"
    imgdir.mkdir(parents=True, exist_ok=True)
    ttd_date = datetime.date.fromisoformat(ttd) if ttd else datetime.date.today()
    warn = []

    def step(text):
        set_status(year, step=text)

    try:
        set_status(year, state="building", step="Menghitung sambaran petir", error="")
        d = olah(year, raw if raw is not None else agregat(year), warn)
        step("Membuat grafik")
        figs = figures_semua(d, imgdir, warn, step)
        builder.write_json(outdir / "data.json", {**untuk_json(d), "figs": figs})
        step("Menyusun dokumen Word")
        build_docx(d, figs, imgdir, outdir / DOCX_NAME, redaksi, ttd_date)
        step("Mencetak PDF")
        try:
            docx_to_pdf(outdir / DOCX_NAME, outdir / PDF_NAME)
            halaman, perlu = halaman_bagian(outdir / PDF_NAME, d)
            if len(halaman) >= perlu:
                step("Mengisi nomor halaman Daftar Isi")
                build_docx(d, figs, imgdir, outdir / DOCX_NAME, redaksi, ttd_date, halaman)
                docx_to_pdf(outdir / DOCX_NAME, outdir / PDF_NAME)
            else:
                warn.append("Sebagian nomor halaman Daftar Isi tidak terbaca dari PDF; periksa di berkas Word.")
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            logger.warning("Buletin petir %s: PDF gagal: %s", year, exc)
            (outdir / PDF_NAME).unlink(missing_ok=True)
            warn.append(f"PDF tidak bisa dibuat ({str(exc)[:200]}); unduh versi Word.")
        set_status(year, state="ready", step="Selesai", warnings=warn, finished=timezone.now().isoformat(),
                   total=d["tahun"]["total"], redaksi=redaksi or REDAKSI_BAWAAN, ttd=ttd_date.isoformat(),
                   akhir_data=d["akhir_data"])
        return True
    except Exception as exc:                      # noqa: BLE001 — status error untuk halaman
        logger.exception("Buletin petir %s gagal", year)
        set_status(year, state="error", error=str(exc)[:500], warnings=warn, finished=timezone.now().isoformat())
        return False

