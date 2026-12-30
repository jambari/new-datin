"""Buletin Tahunan Magnet Bumi: Word + PDF indeks K dan A serta hasil pengukuran absolut Observatorium Magnet Bumi
Jayapura (tanpa variasi harian).

Data: KIndexDaily (tanggal UTC, 8 nilai K per 3 jam, A dari K) dan MagneticObservation (D, I, F tersimpan beserta
H, Z, X, Y). Pengamatan yang belum punya hasil reduksi (MinGeo, direduksi di sistem luar) dihitung tetapi tidak
dipakai; hasil yang menyimpang jauh dari median tahunan dianggap salah catat dan didaftar terpisah.

Berkas di PRIVATE_MEDIA_ROOT/buletin_magnet/<tahun>/: status.json, data.json, img/, buletin-magnet.docx/.pdf.
"""
import datetime
import logging
import statistics
import subprocess
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from . import builder
from .petir import (STASIUN, PetirDoc, _cant_split, _no_borders, angka, cari_halaman, daftar, rentang_hari, tgl)
from .tahunan import BULAN, REDAKSI_BAWAAN, docx_to_pdf
from .terbit import NAVY, tanggal_id

logger = logging.getLogger(__name__)

KIND = "buletin_magnet"
DOCX_NAME = "buletin-magnet.docx"
PDF_NAME = "buletin-magnet.pdf"
TAHUN_AWAL = 2015
K_TO_A = (0, 3, 7, 15, 27, 48, 80, 140, 240, 400)
KRITERIA = ["Tenang", "Badai Kecil", "Badai Menengah", "Badai Besar"]
WARNA_KRITERIA = ["#4CAF50", "#F2C200", "#F57C00", "#C62828"]
FILL_KRITERIA = {"Badai Kecil": "FFF2CC", "Badai Menengah": "FCE4D6", "Badai Besar": "F4CCCC"}
MIN_BLOK = 6                                         # blok K minimal agar hari diberi kriteria (KIndexDaily)
JAM_BLOK = ["00", "03", "06", "09", "12", "15", "18", "21"]
KOMPONEN = [("declination", "D"), ("inclination", "I"), ("total_intensity", "F"), ("horizontal_intensity", "H"),
            ("vertical_intensity", "Z"), ("north_component", "X"), ("east_component", "Y")]
# Batas minimum simpangan dari median tahunan sebelum hasil absolut dianggap salah catat (D, I dalam derajat; F nT).
BATAS_SIMPANG = {"D": 0.3, "I": 0.3, "F": 150.0}
KALI_MAD = 5
# Keterangan bulan tanpa pengukuran absolut, kunci "YYYY-MM".
KETERANGAN_ABSOLUT = {
    "2026-02": "Peralihan dari MinGeo ke Bartington karena MinGeo sedang dalam pemeliharaan lensa.",
}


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
def nilai(v, digits=1):
    """Angka bertanda dengan minus tipografis: −14.708,8."""
    return "–" if v is None else angka(v, digits).replace("-", "−")


def derajat_menit_detik(v):
    """98°45′31″."""
    t = round(abs(v) * 3600)
    return f"{'−' if v < 0 else ''}{t // 3600}°{t % 3600 // 60:02d}′{t % 60:02d}″"


def derajat_menit(v, digits=1):
    """2.9123 → '2°54,7′'; −21.987 → '−21°59,2′'."""
    if v is None:
        return "–"
    a = abs(v)
    deg = int(a)
    mnt = round((a - deg) * 60, digits)
    if mnt >= 60:
        deg, mnt = deg + 1, 0.0
    return f"{'−' if v < 0 else ''}{deg}°{angka(mnt, digits).rjust(digits + 3, '0')}′"


def kriteria(a, n_blok=8):
    if n_blok == 0:
        return "Tidak ada data"
    if n_blok < MIN_BLOK:
        return "Data kurang"
    if a is None:
        return "Tidak ada data"
    if a < 30:
        return KRITERIA[0]
    if a < 50:
        return KRITERIA[1]
    if a < 100:
        return KRITERIA[2]
    return KRITERIA[3]


# --------------------------------------------------------------------- data
def agregat(year):
    """Isi tabel indeks K dan pengamatan absolut (tahun ini dan sebelumnya) sebagai dict biasa (hanya SELECT)."""
    from magnet.models import KIndexDaily, MagneticObservation

    def k_rows(y):
        return [{"tanggal": x.tanggal.isoformat(), "k": x.k_values, "cov": x.k_coverage, "a": x.a_index,
                 "sumber": x.sumber, "ket": x.keterangan}
                for x in KIndexDaily.objects.filter(tanggal__year=y).order_by("tanggal")]

    def abs_rows(y):
        out = []
        for x in MagneticObservation.objects.filter(observation_date__year=y).order_by("observation_date", "session",
                                                                                       "pk"):
            dk = x.deklinasi_readings if isinstance(x.deklinasi_readings, dict) else {}
            if "is_legacy" in dk:
                jenis = "legacy"
            elif any(isinstance(v, dict) and "deg" in v for v in dk.values()):
                jenis = "bartington"
            else:
                jenis = "mingeo"
            out.append({"pk": x.pk, "tanggal": x.observation_date.isoformat(), "sesi": x.session, "jenis": jenis,
                        **{f: (float(getattr(x, f)) if getattr(x, f) is not None else None) for f, _s in KOMPONEN}})
        return out

    return {"k": k_rows(year), "abs": abs_rows(year), "abs_lalu": abs_rows(year - 1), "k_lalu": k_rows(year - 1)}


def _hari_k(year, rows):
    by = {r["tanggal"]: r for r in rows}
    awal = datetime.date(year, 1, 1)
    out = []
    for i in range((datetime.date(year + 1, 1, 1) - awal).days):
        d = awal + datetime.timedelta(days=i)
        r = by.get(d.isoformat())
        k = list((r or {}).get("k") or [])
        k = (k + [None] * 8)[:8]
        valid = [v for v in k if v is not None]
        a = r.get("a") if r else None
        if a is None and valid:
            a = sum(K_TO_A[v] for v in valid) / len(valid)          # rata-rata blok yang ada
        cov = list((r or {}).get("cov") or [])
        out.append({"tanggal": d.isoformat(), "bulan": d.month, "hari": d.day, "k": k,
                    "a": round(a, 2) if a is not None and valid else None, "n_blok": len(valid),
                    "kmax": max(valid) if valid else None, "sum_k": sum(valid) if valid else None,
                    "kriteria": kriteria(a if valid else None, len(valid)),
                    "parsial": [i for i, (kv, c) in enumerate(zip(k, cov)) if kv is not None and c is not None and c < 90],
                    "sumber": (r or {}).get("sumber")})
    return out


def _rekap_k(days):
    rated = [x for x in days if x["kriteria"] in KRITERIA]
    with_k = [x for x in days if x["kmax"] is not None]
    a = [x["a"] for x in rated]
    top = max(rated, key=lambda x: x["a"]) if rated else None
    kmax = max((x["kmax"] for x in with_k), default=None)
    dist = [0] * 10
    for x in with_k:
        for v in x["k"]:
            if v is not None:
                dist[v] += 1
    return {
        "hari": len(days), "n_data": len(with_k), "n_rated": len(rated),
        "kosong": [x["tanggal"] for x in days if x["kmax"] is None],
        "kurang": [x["tanggal"] for x in days if x["kriteria"] == "Data kurang"],
        "jumlah": {c: sum(1 for x in rated if x["kriteria"] == c) for c in KRITERIA},
        "a_rata": round(statistics.mean(a), 2) if a else None,
        "a_max": top["a"] if top else None, "a_max_tanggal": top["tanggal"] if top else None,
        "k_max": kmax, "k_max_tanggal": [x["tanggal"] for x in with_k if x["kmax"] == kmax],
        "dist": dist,
        "badai": [{"tanggal": x["tanggal"], "a": x["a"], "kmax": x["kmax"], "kriteria": x["kriteria"]}
                  for x in rated if x["a"] >= 30],
    }


def saring(obs):
    """Pisahkan pengamatan absolut: dipakai, tanpa hasil reduksi, dan menyimpang (dengan alasannya)."""
    lengkap = [o for o in obs if all(o.get(f) is not None for f in ("declination", "inclination", "total_intensity"))]
    tanpa = [o for o in obs if o not in lengkap]
    batas = {}
    for f, s in (("declination", "D"), ("inclination", "I"), ("total_intensity", "F")):
        v = [o[f] for o in lengkap]
        if len(v) < 3:
            batas[s] = None
            continue
        med = statistics.median(v)
        mad = statistics.median(abs(x - med) for x in v) * 1.4826
        batas[s] = (med, max(KALI_MAD * mad, BATAS_SIMPANG[s]))
    pakai, tolak = [], []
    for o in lengkap:
        alasan = []
        for f, s in (("declination", "D"), ("inclination", "I"), ("total_intensity", "F")):
            if batas.get(s) and abs(o[f] - batas[s][0]) > batas[s][1]:
                med = batas[s][0]
                alasan.append(f"{s} {'naik' if o[f] > med else 'turun'} "
                              + (f"{angka(abs(o[f] - med), 0)} nT" if s == "F" else f"{angka(abs(o[f] - med), 2)}°")
                              + " dari median")
        (tolak if alasan else pakai).append({**o, "alasan": "; ".join(alasan)} if alasan else o)
    return pakai, tanpa, tolak, batas


def _rata(obs):
    out = {"n": len(obs)}
    for f, s in KOMPONEN:
        v = [o[f] for o in obs if o.get(f) is not None]
        out[s] = statistics.mean(v) if v else None
    return out


def _unik(pakai, tolak=()):
    """Sesi yang tercatat dua kali (form MinGeo/Bartington dan impor lama) dipakai sekali: impor lama didahulukan,
    kecuali bila hasil impor lama itu menyimpang. Mengembalikan (pakai, {(tanggal, sesi) yang diganti})."""
    lama = {(o["tanggal"], o["sesi"]) for o in pakai if o["jenis"] == "legacy"}
    pakai = [o for o in pakai if o["jenis"] == "legacy" or (o["tanggal"], o["sesi"]) not in lama]
    ada = {(o["tanggal"], o["sesi"]) for o in pakai}
    return pakai, {(o["tanggal"], o["sesi"]) for o in tolak if (o["tanggal"], o["sesi"]) in ada}


def olah(year, raw, warn):
    days = _hari_k(year, raw["k"])
    bulan = []
    for m in range(1, 13):
        dm = [x for x in days if x["bulan"] == m]
        bulan.append({"bulan": m, "nama": BULAN[m], "days": dm, **_rekap_k(dm)})
    tahun = _rekap_k(days)
    tahun["top"] = sorted([x for x in days if x["kriteria"] in KRITERIA], key=lambda x: -x["a"])[:10]
    sumber = {}
    for x in days:
        if x["sumber"]:
            sumber[x["sumber"]] = sumber.get(x["sumber"], 0) + 1
    tahun["sumber"] = sumber
    lalu = _rekap_k(_hari_k(year - 1, raw.get("k_lalu") or [])) if raw.get("k_lalu") else None

    pakai, tanpa, tolak, batas = saring(raw["abs"])
    pakai, ganti = _unik(pakai, tolak)
    tolak = [{**o, "alasan": o["alasan"] + "; sesi ini memakai hasil reduksi MinGeo"}
             if (o["tanggal"], o["sesi"]) in ganti and o["jenis"] == "legacy" else o for o in tolak]
    tanpa = [o for o in tanpa if (o["tanggal"], o["sesi"]) not in {(p["tanggal"], p["sesi"]) for p in pakai}]
    ab_bulan = []
    for m in range(1, 13):
        ob = [o for o in pakai if int(o["tanggal"][5:7]) == m]
        ab_bulan.append({"bulan": m, "nama": BULAN[m], **_rata(ob),
                         "ket": KETERANGAN_ABSOLUT.get(f"{year}-{m:02d}"),
                         "tanpa": sum(1 for o in tanpa if int(o["tanggal"][5:7]) == m),
                         "tolak": sum(1 for o in tolak if int(o["tanggal"][5:7]) == m)})
    pakai_lalu = _unik(saring(raw.get("abs_lalu") or [])[0])[0]
    absolut = {"pakai": pakai, "tanpa": len(tanpa), "tanpa_bulan": sorted({o["tanggal"][:7] for o in tanpa}),
               "tolak": tolak, "batas": batas, "bulan": ab_bulan, "tahun": _rata(pakai),
               "lalu": _rata(pakai_lalu) if len(pakai_lalu) >= 10 else None,
               "hari": len({o["tanggal"] for o in pakai}),
               "jenis": sorted({o["jenis"] for o in pakai})}
    if tahun["kosong"]:
        warn.append(f"Indeks K tidak tersedia pada {len(tahun['kosong'])} hari: {', '.join(tahun['kosong'][:8])}"
                    + (" …" if len(tahun["kosong"]) > 8 else "") + ".")
    if tanpa:
        warn.append(f"{len(tanpa)} pengamatan absolut belum punya hasil reduksi (D, I, F kosong) dan tidak dipakai: "
                    f"bulan {', '.join(absolut['tanpa_bulan'])}.")
    if tolak:
        warn.append(f"{len(tolak)} hasil pengamatan absolut menyimpang jauh dari median tahunan dan tidak dipakai: "
                    + ", ".join(f"{o['tanggal']} {o['sesi']} ({o['alasan']})" for o in tolak[:5])
                    + (" …" if len(tolak) > 5 else "") + ".")
    akhir = max((x["tanggal"] for x in days if x["kmax"] is not None), default=None)
    if year >= datetime.date.today().year and akhir and akhir < f"{year}-12-31":
        warn.append(f"Tahun {year} belum lengkap: indeks K baru sampai {tgl(akhir)}.")
    return {"year": year, "days": days, "bulan": bulan, "tahun": tahun, "lalu": lalu, "absolut": absolut,
            "akhir_data": akhir, "dibuat": timezone.now().isoformat()}


# --------------------------------------------------------------------- gambar
def _ax(w, h):
    from . import figures
    return figures._fig(w, h)


def _save(fig, path):
    from . import figures
    return figures._save(fig, path)


def grafik_a(path, d):
    """Indeks A harian setahun, batang berwarna menurut kriteria, garis ambang 30/50/100."""
    fig, ax = _ax(170, 70)
    xs, ys, cs = [], [], []
    for x in d["days"]:
        if x["a"] is None or x["kriteria"] not in KRITERIA:
            continue
        xs.append(datetime.date.fromisoformat(x["tanggal"]))
        ys.append(x["a"])
        cs.append(WARNA_KRITERIA[KRITERIA.index(x["kriteria"])])
    ax.bar(xs, ys, color=cs, width=1.0, linewidth=0)
    top = max(ys + [40])
    for v, lab in ((30, "30"), (50, "50"), (100, "100")):
        if v < top * 1.15:
            ax.axhline(v, color="#6B7280", lw=0.6, ls="--")
            ax.text(xs[-1] if xs else datetime.date(d["year"], 12, 31), v, f" {lab}", fontsize=6, va="center",
                    color="#6B7280")
    ax.set_ylim(0, top * 1.1)
    ax.set_xlim(datetime.date(d["year"], 1, 1), datetime.date(d["year"], 12, 31))
    ax.set_xticks([datetime.date(d["year"], m, 1) for m in range(1, 13)])
    ax.set_xticklabels([BULAN[m][:3] for m in range(1, 13)], fontsize=7)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("Indeks A", fontsize=7)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=c, label=k) for k, c in zip(KRITERIA, WARNA_KRITERIA)], fontsize=6.5,
              frameon=False, loc="upper right", ncol=4)
    return _save(fig, path)


def grafik_bulanan(path, d):
    """Jumlah hari per kriteria tiap bulan (bertumpuk) dan rata-rata indeks A (garis, sumbu kanan)."""
    fig, ax = _ax(170, 68)
    bawah = [0] * 12
    for k, c in zip(KRITERIA, WARNA_KRITERIA):
        v = [b["jumlah"][k] for b in d["bulan"]]
        ax.bar(range(12), v, bottom=bawah, color=c, width=0.62, label=k)
        bawah = [a + b for a, b in zip(bawah, v)]
    ax.set_xticks(range(12))
    ax.set_xticklabels([BULAN[m][:3] for m in range(1, 13)], fontsize=7)
    ax.set_ylabel("Jumlah hari", fontsize=7)
    ax.set_ylim(0, 34)
    ax.grid(axis="x", visible=False)
    ax2 = ax.twinx()
    ra = [b["a_rata"] for b in d["bulan"]]
    ax2.plot([i for i, v in enumerate(ra) if v is not None], [v for v in ra if v is not None], color="#1F3864",
             marker="o", ms=3, lw=1.2, label="Rata-rata A")
    ax2.set_ylim(0, max([v for v in ra if v is not None] + [10]) * 1.3)
    ax2.set_ylabel("Rata-rata indeks A", fontsize=7)
    ax2.tick_params(axis="y", labelsize=6.5)
    ax2.grid(False)
    for s in ("top",):
        ax2.spines[s].set_visible(False)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, fontsize=6.5, frameon=False, loc="upper center", ncol=5, bbox_to_anchor=(0.5, 1.12))
    return _save(fig, path)


def grafik_dist(path, d):
    fig, ax = _ax(120, 60)
    dist = d["tahun"]["dist"]
    tot = sum(dist) or 1
    warna = ["#4CAF50"] * 4 + ["#F2C200", "#F57C00", "#E65100", "#C62828", "#B71C1C", "#7F0000"]
    bars = ax.bar(range(10), dist, color=warna, width=0.7)
    for r, v in zip(bars, dist):
        if v:
            ax.text(r.get_x() + r.get_width() / 2, v + max(dist) * 0.015, f"{angka(100 * v / tot, 1)}%",
                    ha="center", va="bottom", fontsize=6)
    ax.set_xticks(range(10))
    ax.set_xlabel("Indeks K", fontsize=7)
    ax.set_ylabel("Jumlah selang 3 jam", fontsize=7)
    ax.set_ylim(0, max(dist + [1]) * 1.15)
    ax.grid(axis="x", visible=False)
    return _save(fig, path)


def grafik_kalender(path, d):
    """Kalender indeks A: baris = bulan, kolom = tanggal, warna = kriteria."""
    import calendar
    import matplotlib.colors as mcolors
    import numpy as np
    from matplotlib.patches import Patch, Rectangle
    fig, ax = _ax(170, 62)
    grid = np.full((12, 31), np.nan)
    for x in d["days"]:
        if x["kriteria"] in KRITERIA:
            grid[x["bulan"] - 1, x["hari"] - 1] = KRITERIA.index(x["kriteria"])
        elif x["kriteria"] == "Data kurang":
            grid[x["bulan"] - 1, x["hari"] - 1] = 4
    cmap = mcolors.ListedColormap(WARNA_KRITERIA + ["#BDBDBD"])
    cmap.set_bad("#FFFFFF")
    ax.imshow(np.ma.masked_invalid(grid), cmap=cmap, vmin=-0.5, vmax=4.5, aspect="auto")
    for m in range(12):
        for day in range(calendar.monthrange(d["year"], m + 1)[1], 31):
            ax.add_patch(Rectangle((day - 0.5, m - 0.5), 1, 1, fc="#F3F4F6", ec="none"))
    for x in d["days"]:
        if x["a"] is not None and x["kriteria"] in KRITERIA[1:]:
            ax.text(x["hari"] - 1, x["bulan"] - 1, f"{x['a']:.0f}", ha="center", va="center", fontsize=4.6,
                    color="white" if x["kriteria"] != KRITERIA[1] else "#111")
    ax.set_xticks(range(31))
    ax.set_xticklabels([str(i) for i in range(1, 32)], fontsize=5.8)
    ax.set_yticks(range(12))
    ax.set_yticklabels([BULAN[m][:3] for m in range(1, 13)], fontsize=6.5)
    ax.set_xticks(np.arange(-0.5, 31), minor=True)
    ax.set_yticks(np.arange(-0.5, 12), minor=True)
    ax.grid(which="minor", color="white", lw=0.8)
    ax.grid(which="major", visible=False)
    ax.tick_params(which="minor", length=0)
    ax.legend(handles=[Patch(color=c, label=k) for k, c in zip(KRITERIA + ["Data kurang"],
                                                                WARNA_KRITERIA + ["#BDBDBD"])],
              fontsize=6.2, frameon=False, loc="upper center", ncol=5, bbox_to_anchor=(0.5, 1.13))
    return _save(fig, path)


def grafik_absolut(path, d):
    """D, I, F tiap pengamatan (titik) dan rata-rata bulanan (garis); hasil yang tidak dipakai ditandai ×."""
    from . import figures
    figures._setup_fonts()
    fig, axs = _ax(170, 120)
    fig.clf()
    axs = fig.subplots(3, 1, sharex=True)
    ab = d["absolut"]
    y = d["year"]
    for ax, (f, s, sat) in zip(axs, (("declination", "D", "°"), ("inclination", "I", "°"),
                                     ("total_intensity", "F", "nT"))):
        xs = [datetime.date.fromisoformat(o["tanggal"]) for o in ab["pakai"]]
        ax.plot(xs, [o[f] for o in ab["pakai"]], "o", ms=2.4, color="#2E75B6", alpha=0.8, label="Pengamatan")
        bx = [datetime.date(y, b["bulan"], 15) for b in ab["bulan"] if b[s] is not None]
        ax.plot(bx, [b[s] for b in ab["bulan"] if b[s] is not None], "-", color="#C55A11", lw=1.3,
                label="Rata-rata bulanan")
        lim = ax.get_ylim()
        for o in ab["tolak"]:
            v = o[f]
            ax.plot([datetime.date.fromisoformat(o["tanggal"])], [min(max(v, lim[0]), lim[1])], "x", ms=4,
                    color="#9CA3AF")
        ax.set_ylim(lim)
        ax.set_ylabel(f"{s} ({sat})", fontsize=7)
        ax.tick_params(labelsize=6.5)
        ax.grid(axis="x", visible=False)
    axs[0].legend(fontsize=6.5, frameon=False, loc="upper right", ncol=2)
    axs[-1].set_xlim(datetime.date(y, 1, 1), datetime.date(y, 12, 31))
    axs[-1].set_xticks([datetime.date(y, m, 1) for m in range(1, 13)])
    axs[-1].set_xticklabels([BULAN[m][:3] for m in range(1, 13)], fontsize=7)
    fig.align_ylabels(axs)
    return _save(fig, path)


def figures_semua(d, imgdir, warn):
    figs = {}

    def run(key, fn, path):
        try:
            figs[key] = fn(path, d)
        except Exception as exc:                     # noqa: BLE001
            logger.warning("Buletin magnet %s: %s gagal: %s", d["year"], key, exc)
            warn.append(f"Gambar {key} tidak bisa dibuat ({str(exc)[:120]}).")

    if d["tahun"]["n_data"]:
        run("a", grafik_a, imgdir / "indeks-a.png")
        run("bulanan", grafik_bulanan, imgdir / "kriteria-bulanan.png")
        run("dist", grafik_dist, imgdir / "sebaran-k.png")
        run("kalender", grafik_kalender, imgdir / "kalender-a.png")
    if d["absolut"]["pakai"]:
        run("absolut", grafik_absolut, imgdir / "absolut.png")
    return figs


# --------------------------------------------------------------------- teks
LATAR = [
    "Medan magnet bumi melindungi bumi dari partikel bermuatan yang dipancarkan Matahari. Medan ini tidak tetap. "
    "Selain berubah perlahan dari tahun ke tahun (variasi sekuler), medan magnet bumi juga dapat terganggu oleh "
    "aktivitas Matahari, misalnya lontaran massa korona (coronal mass ejection, CME) dan aliran angin surya "
    "berkecepatan tinggi. Gangguan yang kuat disebut badai magnet bumi dan dapat memengaruhi komunikasi radio "
    "frekuensi tinggi, ketelitian navigasi satelit (GNSS), jaringan listrik, serta jaringan pipa.",
    "Stasiun Geofisika Kelas I Jayapura mengoperasikan observatorium magnet bumi yang merekam medan magnet bumi "
    "secara terus-menerus selama 24 jam dengan magnetometer fluxgate LEMI-018, serta melakukan pengukuran absolut "
    "secara berkala. Dari rekaman magnetometer dihitung indeks K dan indeks A sebagai ukuran tingkat gangguan magnet "
    "bumi di Jayapura, sedangkan pengukuran absolut menghasilkan nilai komponen medan magnet bumi, yaitu deklinasi, "
    "inklinasi, dan intensitas total, beserta komponen turunannya.",
]
ISTILAH = [
    ("Indeks K", "Indeks kuasi-logaritmik 0–9 yang menyatakan tingkat gangguan magnet bumi selama selang 3 jam."),
    ("Indeks A", "Indeks harian, yaitu rata-rata delapan amplitudo ekuivalen (a) dari indeks K dalam satu hari."),
    ("Badai magnet bumi", "Gangguan medan magnet bumi yang kuat akibat aktivitas Matahari; di buletin ini, hari "
                          "dengan indeks A ≥ 30."),
    ("Deklinasi (D)", "Sudut antara arah utara geografis dan arah utara magnetis (positif ke timur)."),
    ("Inklinasi (I)", "Sudut antara vektor medan magnet dan bidang horizontal (negatif = mengarah ke atas, seperti "
                      "di belahan bumi selatan)."),
    ("Intensitas total (F)", "Besar vektor medan magnet bumi, dalam nanotesla (nT)."),
    ("H, Z, X, Y", "Komponen horizontal, vertikal, utara, dan timur medan magnet bumi."),
    ("Variasi sekuler", "Perubahan medan magnet bumi yang berlangsung perlahan dari tahun ke tahun."),
    ("UTC", "Coordinated Universal Time; WIT = UTC + 9 jam."),
    ("nT", "Nanotesla, satuan kuat medan magnet (1 nT = 10⁻⁹ tesla)."),
]


def teks_bulan_k(b, year):
    nama = f"{b['nama']} {year}"
    if not b["n_data"]:
        return f"Indeks K tidak tersedia sepanjang bulan {nama}."
    j = b["jumlah"]
    badai = [x for x in b["badai"]]
    s = (f"Sepanjang bulan {nama}, indeks K tersedia pada {b['n_data']} dari {b['hari']} hari. Rata-rata indeks A "
         f"bulan ini {angka(b['a_rata'], 1)}, dengan {j['Tenang']} hari tenang")
    if badai:
        bag = [f"{j[k]} hari {k.lower()}" for k in KRITERIA[1:] if j[k]]
        s += f" dan {daftar(bag)}."
        terbesar = max(badai, key=lambda x: x["a"])
        s += (f" Indeks A tertinggi tercatat pada tanggal {tgl(terbesar['tanggal'])}, yaitu {angka(terbesar['a'], 1)} "
              f"({terbesar['kriteria'].lower()}), dengan indeks K maksimum {terbesar['kmax']}.")
    else:
        s += (f"; tidak ada hari badai magnet. Indeks A tertinggi {angka(b['a_max'], 1)} tercatat pada tanggal "
              f"{tgl(b['a_max_tanggal'])}.")
    if b["kosong"]:
        s += f" Indeks K tidak tersedia pada tanggal {rentang_hari(int(x[8:]) for x in b['kosong'])}."
    if b["kurang"]:
        s += (f" Pada tanggal {rentang_hari(int(x[8:]) for x in b['kurang'])} data kurang dari {MIN_BLOK} selang "
              f"sehingga hari tersebut tidak diberi kriteria.")
    return s


# --------------------------------------------------------------------- dokumen
class MagnetDoc(PetirDoc):
    KEPALA = "Buletin Tahunan Magnet Bumi Tahun {year}"

    def kata_pengantar(self):
        from docx.shared import Pt
        y = self.d["year"]
        self.par("KATA PENGANTAR", 14, True, align="c", after=18, color=NAVY)
        for t in (
            f"Puji syukur kami panjatkan ke hadirat Tuhan Yang Maha Esa atas terselesaikannya Buletin Tahunan Magnet "
            f"Bumi Tahun {y} Stasiun Geofisika Kelas I Jayapura. Buletin ini menyajikan indeks K dan A sebagai ukuran "
            f"aktivitas magnet bumi selama tahun {y}, serta hasil pengukuran absolut komponen medan magnet bumi di "
            f"Observatorium Magnet Bumi Jayapura.",
            "Kami berharap informasi ini bermanfaat bagi instansi terkait, peneliti, dan masyarakat, antara lain "
            "untuk pemantauan cuaca antariksa, kalibrasi kompas dan navigasi, serta kajian kemagnetan bumi.",
            "Kami menyampaikan terima kasih kepada seluruh pegawai Stasiun Geofisika Kelas I Jayapura yang telah "
            "membantu pengamatan dan penyusunan buletin ini. Kami menyadari bahwa buletin ini masih memiliki "
            "kekurangan. Oleh karena itu, kritik dan saran yang membangun sangat kami harapkan demi penyempurnaan "
            "edisi berikutnya.",
        ):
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
             ("item", f"Bab III  Aktivitas Magnet Bumi Tahun {y}", "tahunan"),
             ("item", "Bab IV  Indeks K dan A Bulanan", "b1")]
        e += [("sub", f"4.{b['bulan']}  {b['nama']} {y}", f"b{b['bulan']}") for b in self.d["bulan"]]
        e += [("item", "Bab V  Pengukuran Absolut", "absolut"), ("item", "Daftar Istilah", "istilah")]
        return e

    def pendahuluan(self):
        y = self.d["year"]
        self.judul("BAB I  PENDAHULUAN", after=8)
        self.subjudul("1.1  Latar Belakang", before=4)
        for t in LATAR:
            self.isi(t)
        self.subjudul("1.2  Tujuan")
        self.isi(f"Buletin Tahunan Magnet Bumi Tahun {y} disusun dengan tujuan sebagai berikut:", after=3)
        for i, t in enumerate((
                f"menyajikan indeks K dan A Observatorium Magnet Bumi Jayapura sepanjang tahun {y} sebagai gambaran "
                f"aktivitas magnet bumi dan cuaca antariksa;",
                f"menyajikan hasil pengukuran absolut serta nilai rata-rata komponen medan magnet bumi di Jayapura "
                f"selama tahun {y}."), 1):
            p = self.par(f"{i}.\t{t}", align="j", after=3, spacing=1.3)
            self._gantung(p)

    def metode(self):
        lat, lon, elev = STASIUN
        t, ab = self.d["tahun"], self.d["absolut"]
        self.judul("BAB II  DATA DAN METODE")
        self.isi(f"Observatorium Magnet Bumi Jayapura berada di Stasiun Geofisika Kelas I Jayapura, pada koordinat "
                 f"{angka(abs(lat), 2)}° LS dan {angka(lon, 2)}° BT dengan ketinggian {angka(elev, 2)} m di atas "
                 f"permukaan laut.")
        self.subjudul("2.1  Indeks K dan A", before=6)
        sumber = t["sumber"]
        asal = []
        if sumber.get("lokal"):
            asal.append(f"dihitung langsung dari data menit magnetometer LEMI-018 ({sumber['lokal']} hari)")
        if sumber.get("excel"):
            asal.append(f"diambil dari hasil pengolahan stasiun ({sumber['excel']} hari)")
        if sumber.get("fmi"):
            asal.append(f"dibaca dari citra FMI K-Indices BMKG ({sumber['fmi']} hari)")
        for s in (
            "Indeks K adalah indeks kuasi-logaritmik bernilai 0–9 yang menyatakan tingkat gangguan magnet bumi "
            "selama selang 3 jam (00–03, 03–06, …, 21–24 UTC). Indeks ini dihitung dari komponen horizontal (X dan Y) "
            "dengan metode FMI (Sucksdorff, Pirjola, dan Häkkinen, 1991): variasi hari tenang ditaksir dari data itu "
            "sendiri, lalu rentang simpangan terhadap variasi tersebut dalam setiap selang 3 jam dikonversi menjadi "
            f"indeks K dengan batas K = 9 sebesar {angka(getattr(settings, 'KINDEX_JYP_L9', 240.0), 0)} nT."
            + (f" Indeks K tahun ini {daftar(asal)}." if asal else ""),
            "Setiap nilai K diubah menjadi amplitudo ekuivalen a (0, 3, 7, 15, 27, 48, 80, 140, 240, dan 400 untuk "
            "K = 0 sampai 9). Indeks A harian adalah rata-rata delapan nilai a dalam satu hari. Berdasarkan indeks A, "
            "aktivitas magnet bumi harian digolongkan menjadi tenang (A < 30), badai kecil (30 ≤ A < 50), badai "
            f"menengah (50 ≤ A < 100), dan badai besar (A ≥ 100). Hari dengan kurang dari {MIN_BLOK} selang data "
            "tidak diberi kriteria. Tanggal mengikuti UTC.",
        ):
            self.isi(s)
        self.subjudul("2.2  Pengukuran Absolut", before=6)
        alat = []
        if "mingeo" in ab["jenis"]:
            alat.append("theodolit DI-flux MinGeo")
        elif "legacy" in ab["jenis"] or not ab["jenis"]:
            alat.append("theodolit DI-flux")
        if "bartington" in ab["jenis"]:
            alat.append("theodolit DI-flux dengan sensor Bartington")
        for s in (
            f"Pengukuran absolut dilakukan beberapa kali setiap bulan, umumnya dua sesi pada setiap hari pengamatan, "
            f"menggunakan {daftar(dict.fromkeys(alat))} untuk mengukur deklinasi (D) dan inklinasi (I), serta "
            "magnetometer untuk mengukur intensitas total (F). Komponen lainnya diturunkan dari ketiga nilai tersebut: "
            "H = F cos I, Z = F sin I, X = H cos D, dan Y = H sin D.",
            f"Hasil pengamatan yang menyimpang jauh dari median tahunan, yaitu lebih dari {KALI_MAD} kali simpangan "
            f"robust (minimal {angka(BATAS_SIMPANG['D'], 1)}° untuk D dan I serta {angka(BATAS_SIMPANG['F'], 0)} nT "
            "untuk F), dianggap salah catat dan tidak dipakai dalam perhitungan rata-rata. Pengamatan yang belum "
            "memiliki hasil reduksi di basis data juga tidak disertakan.",
        ):
            self.isi(s)
        if "mingeo" in ab["jenis"]:
            from magnet.reduksi import AZIMUT_TT
            self.isi("Pengamatan dengan theodolit MinGeo (skala grad) direduksi dari bacaan lingkaran. Deklinasi "
                     "diperoleh dari rata-rata empat posisi sensor terhadap rata-rata bacaan titik tetap, ditambah "
                     f"azimut titik tetap {derajat_menit_detik(AZIMUT_TT)}; inklinasi dari rata-rata empat posisi "
                     "sensor; dan intensitas total dari rata-rata empat bacaan magnetometer proton. Hasilnya berupa "
                     "nilai sesaat pada waktu pengukuran, tanpa koreksi baseline variometer.")

    def tahunan(self):
        d, y, t = self.d, self.d["year"], self.d["tahun"]
        self.judul(f"BAB III  AKTIVITAS MAGNET BUMI TAHUN {y}")
        if not t["n_data"]:
            self.isi(f"Indeks K tidak tersedia untuk tahun {y}.")
            return
        j = t["jumlah"]
        g = self.gambar_no + 1
        tab = self.tabel_no + 1
        s = (f"Sepanjang tahun {y}, indeks K tersedia pada {t['n_data']} dari {t['hari']} hari. Rata-rata indeks A "
             f"tahunan adalah {angka(t['a_rata'], 1)}. Dari {t['n_rated']} hari yang dapat digolongkan, "
             f"{j['Tenang']} hari ({angka(100 * j['Tenang'] / t['n_rated'], 1)}%) tergolong tenang")
        bag = [f"{j[k]} hari {k.lower()}" for k in KRITERIA[1:] if j[k]]
        s += (f", sedangkan {daftar(bag)}." if bag else "; tidak ada hari badai magnet.")
        s += f" Rekapitulasi bulanan disajikan pada Tabel {tab} dan Gambar {g + 1}."
        self.isi(s)
        lalu = d.get("lalu")
        if lalu and lalu["a_rata"] is not None:
            nb = sum(lalu["jumlah"][k] for k in KRITERIA[1:])
            nb_ini = sum(j[k] for k in KRITERIA[1:])
            self.isi(f"Sebagai pembanding, rata-rata indeks A tahun {y - 1} adalah {angka(lalu['a_rata'], 1)} dengan "
                     f"{nb} hari badai magnet, sehingga aktivitas magnet bumi tahun {y} "
                     + ("lebih tinggi" if t["a_rata"] > lalu["a_rata"] else "lebih rendah")
                     + f" daripada tahun sebelumnya ({nb_ini} hari badai magnet).")
        if t["a_max"] is not None:
            ks = daftar(tgl(x) for x in t["k_max_tanggal"][:4]) + (" dan beberapa tanggal lain"
                                                                   if len(t["k_max_tanggal"]) > 4 else "")
            self.isi(f"Indeks A tertinggi sepanjang tahun tercatat pada tanggal {tgl(t['a_max_tanggal'])}, yaitu "
                     f"{angka(t['a_max'], 1)} ({kriteria(t['a_max']).lower()}). Indeks K tertinggi adalah "
                     f"{t['k_max']}, tercatat pada tanggal {ks}. Indeks A harian sepanjang tahun ditunjukkan pada "
                     f"Gambar {g} dan kalender aktivitas pada Gambar {g + 2}; sepuluh hari paling terganggu disajikan "
                     f"pada Tabel {tab + 1}.")
        dist = t["dist"]
        tot = sum(dist)
        if tot:
            rendah = sum(dist[:4])
            self.isi(f"Dari {angka(tot)} selang 3 jam, {angka(100 * rendah / tot, 1)}% memiliki indeks K 0–3 "
                     f"(tenang) dan {angka(100 * sum(dist[5:]) / tot, 1)}% memiliki indeks K 5 atau lebih "
                     f"(Gambar {g + 3}).")
        self.gambar("a", f"Indeks A harian Observatorium Magnet Bumi Jayapura tahun {y}. Garis putus-putus: ambang "
                         f"badai kecil (30), badai menengah (50), dan badai besar (100).", width=170)
        self.rekap_tabel()
        self.gambar("bulanan", f"Jumlah hari menurut kriteria aktivitas magnet bumi dan rata-rata indeks A per "
                               f"bulan, tahun {y}.", width=170)
        self.gambar("kalender", f"Kalender aktivitas magnet bumi tahun {y}; angka = indeks A pada hari badai.",
                    width=170)
        self.top_tabel()
        self.gambar("dist", f"Sebaran nilai indeks K per selang 3 jam, tahun {y}.", width=120)

    def rekap_tabel(self):
        y = self.d["year"]
        p = self.caption("Tabel", f"Rekapitulasi indeks A dan kriteria aktivitas magnet bumi per bulan, tahun {y}.")
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = self._pt(8)
        rows = []
        for b in self.d["bulan"]:
            j = b["jumlah"]
            rows.append([b["nama"], str(b["n_data"]), angka(b["a_rata"], 1) if b["a_rata"] is not None else "–",
                         f"{angka(b['a_max'], 1)} ({int(b['a_max_tanggal'][8:])})" if b["a_max"] is not None else "–",
                         str(b["k_max"]) if b["k_max"] is not None else "–"]
                        + [str(j[k]) for k in KRITERIA])
        t = self.d["tahun"]
        bold = "DEEAF6"
        rows.append([(v, bold) for v in
                     ["Tahun", str(t["n_data"]), angka(t["a_rata"], 1) if t["a_rata"] is not None else "–",
                      angka(t["a_max"], 1) if t["a_max"] is not None else "–",
                      str(t["k_max"]) if t["k_max"] is not None else "–"] + [str(t["jumlah"][k]) for k in KRITERIA]])
        self.tabel(["Bulan", "Hari ada data", "Rata-rata A", "A maks (tgl)", "K maks", "Tenang", "Badai kecil",
                    "Badai menengah", "Badai besar"], rows, [24, 16, 18, 24, 14, 18, 18, 20, 18], size=8.5,
                   align="lcccccccc")

    def top_tabel(self):
        y = self.d["year"]
        top = self.d["tahun"]["top"]
        if not top:
            return
        p = self.caption("Tabel", f"Sepuluh hari dengan indeks A tertinggi, tahun {y} (UTC).")
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = self._pt(10)
        rows = []
        for x in top:
            fill = FILL_KRITERIA.get(x["kriteria"])
            rows.append([tgl(x["tanggal"])] + [("–" if k is None else str(k)) for k in x["k"]]
                        + [angka(x["a"], 1), (x["kriteria"], fill) if fill else x["kriteria"]])
        tbl = self.tabel(["Tanggal"] + JAM_BLOK + ["A", "Kriteria"], rows, [32] + [10] * 8 + [16, 30], size=8.5,
                         align="l" + "c" * 10)
        for row in tbl.rows[:-1]:                     # tabel pendek: jangan dipecah ke dua halaman
            for c in row.cells:
                c.paragraphs[0].paragraph_format.keep_with_next = True

    def bulan_bab(self, b):
        y = self.d["year"]
        m = b["bulan"]
        if m == 1:
            self.judul("BAB IV  INDEKS K DAN A BULANAN", after=8)
        p = self.par(f"4.{m}  {b['nama'].upper()} {y}", 13, True, after=6, color=NAVY)
        if m != 1:
            self.page_break(p)
        p.paragraph_format.keep_with_next = True
        self.isi(teks_bulan_k(b, y), after=4, spacing=1.2)
        self.k_tabel(b)

    def k_tabel(self, b):
        y = self.d["year"]
        p = self.caption("Tabel", f"Indeks K per 3 jam dan indeks A harian, {b['nama']} {y} (kolom = jam awal UTC).")
        p.paragraph_format.keep_with_next = True
        rows = []
        for x in b["days"]:
            vals = [str(x["hari"])]
            for i, k in enumerate(x["k"]):
                if k is None:
                    vals.append("–")
                else:
                    t = str(k) + ("*" if i in x["parsial"] else "")
                    vals.append((t, "FCE4D6" if k >= 6 else "FFF2CC") if k >= 5 else t)
            vals.append(str(x["sum_k"]) if x["sum_k"] is not None else "–")
            vals.append(angka(x["a"], 1) if x["a"] is not None else "–")
            fill = FILL_KRITERIA.get(x["kriteria"])
            vals.append((x["kriteria"], fill) if fill else x["kriteria"])
            rows.append(vals)
        tbl = self.tabel(["Tgl"] + JAM_BLOK + ["ΣK", "A", "Kriteria"], rows, [12] + [11] * 8 + [13, 17, 40],
                         size=8.5, align="c" * 12)
        from docx.shared import Mm
        for row in tbl.rows:
            row.height = Mm(5.9)
        ket = "Sel kuning: K = 5; sel jingga: K ≥ 6."
        if any(x["parsial"] for x in b["days"]):
            ket += " Tanda * = selang dengan data kurang dari 90%."
        self.par(ket, 8, italic=True, before=3, align="c")

    def absolut_bab(self):
        y, ab = self.d["year"], self.d["absolut"]
        self.judul("BAB V  PENGUKURAN ABSOLUT")
        t = ab["tahun"]
        if not ab["pakai"]:
            self.isi(f"Tidak ada hasil pengukuran absolut yang dapat dipakai untuk tahun {y}.")
            return
        tab = self.tabel_no + 1
        s = (f"Selama tahun {y} dilakukan {t['n']} pengukuran absolut yang hasilnya dipakai, pada {ab['hari']} hari "
             f"pengamatan. Rata-rata tahunan deklinasi adalah {derajat_menit(t['D'])} ({angka(t['D'], 4)}°), "
             f"inklinasi {derajat_menit(t['I'])} ({angka(t['I'], 4)}°), dan intensitas total {angka(t['F'], 1)} nT. "
             f"Komponen turunannya adalah H = {nilai(t['H'])} nT, Z = {nilai(t['Z'])} nT, X = "
             f"{nilai(t['X'])} nT, dan Y = {nilai(t['Y'])} nT (Tabel {tab}).")
        self.isi(s)
        lalu = ab.get("lalu")
        if lalu:
            dd = (t["D"] - lalu["D"]) * 60
            di = (t["I"] - lalu["I"]) * 60
            df = t["F"] - lalu["F"]
            self.isi(f"Dibandingkan rata-rata tahun {y - 1} ({lalu['n']} pengukuran), deklinasi berubah "
                     f"{'+' if dd >= 0 else '−'}{angka(abs(dd), 1)}′, inklinasi {'+' if di >= 0 else '−'}"
                     f"{angka(abs(di), 1)}′, dan intensitas total {'+' if df >= 0 else '−'}{angka(abs(df), 1)} nT. "
                     "Selisih ini merupakan perkiraan kasar variasi sekuler karena rata-rata tahunan dihitung dari "
                     "pengukuran sesaat yang waktunya tidak merata.")
        catatan = []
        if ab["tanpa"]:
            catatan.append(f"{ab['tanpa']} pengamatan belum memiliki hasil reduksi di basis data sehingga tidak "
                           "disertakan")
        if ab["tolak"]:
            catatan.append(f"{len(ab['tolak'])} hasil menyimpang jauh dari median tahunan dan tidak dipakai "
                           f"(Tabel {tab + 2})")
        if catatan:
            self.isi("Selain itu, " + "; ".join(catatan) + ".")
        for b in self._bulan_kosong():
            self.isi(f"Pada bulan {b['nama']} {y} tidak ada pengukuran absolut"
                     + (f". {b['ket']}" if b["ket"] else ".") )
        self.isi(f"Nilai setiap pengukuran disajikan pada Gambar {self.gambar_no + 1} dan Tabel {tab + 1}.")
        self.absolut_bulan_tabel()
        self.gambar("absolut", f"Deklinasi (D), inklinasi (I), dan intensitas total (F) hasil pengukuran absolut "
                               f"tahun {y}. Tanda × = hasil yang tidak dipakai.", width=170)
        self.absolut_daftar()
        if ab["tolak"]:
            self.absolut_tolak()

    def _bulan_kosong(self):
        """Bulan tanpa pengukuran yang dipakai, sampai bulan terakhir berdata (sisa tahun berjalan tidak disebut)."""
        bulan = self.d["absolut"]["bulan"]
        akhir = max((b["bulan"] for b in bulan if b["n"]), default=0)
        return [b for b in bulan if not b["n"] and (b["bulan"] < akhir or b["ket"])]

    def absolut_bulan_tabel(self):
        y, ab = self.d["year"], self.d["absolut"]
        p = self.caption("Tabel", f"Rata-rata bulanan komponen medan magnet bumi hasil pengukuran absolut, tahun {y}.")
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = self._pt(8)

        def baris(nama, r, bold=None):
            if not r["n"]:
                v = [nama, "0"] + ["–"] * 7
            else:
                v = [nama, str(r["n"]), derajat_menit(r["D"]), derajat_menit(r["I"])] + \
                    [nilai(r[s]) for s in ("F", "H", "Z", "X", "Y")]
            return [(x, bold) for x in v] if bold else v

        ket = [b for b in ab["bulan"] if b["ket"]]
        rows = [baris(b["nama"] + ("*" if b["ket"] else ""), b) for b in ab["bulan"]]
        rows.append(baris(f"Rata-rata {y}", ab["tahun"], "DEEAF6"))
        if ab.get("lalu"):
            rows.append(baris(f"Rata-rata {y - 1}", ab["lalu"], "F2F2F2"))
        self.tabel(["Bulan", "n", "D", "I", "F (nT)", "H (nT)", "Z (nT)", "X (nT)", "Y (nT)"], rows,
                   [26, 9, 19, 21, 19, 19, 19, 19, 19], size=8.5, align="lcccccccc")
        for b in ket:
            self.par(f"* {b['nama']} {y}: {b['ket']}", 8, italic=True, before=3)

    def absolut_daftar(self):
        y, ab = self.d["year"], self.d["absolut"]
        p = self.caption("Tabel", f"Hasil pengukuran absolut tahun {y}.")
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = self._pt(10)
        rows = []
        for i, o in enumerate(ab["pakai"], 1):
            rows.append([str(i), tgl(o["tanggal"]), o["sesi"].replace("Session ", ""), derajat_menit(o["declination"]),
                         derajat_menit(o["inclination"])]
                        + [nilai(o.get(f))
                           for f in ("total_intensity", "horizontal_intensity", "vertical_intensity",
                                     "north_component", "east_component")])
        self.tabel(["No", "Tanggal", "Sesi", "D", "I", "F (nT)", "H (nT)", "Z (nT)", "X (nT)", "Y (nT)"], rows,
                   [9, 30, 9, 18, 20, 17, 17, 17, 17, 16], size=8, align="c" * 10)

    def absolut_tolak(self):
        y, ab = self.d["year"], self.d["absolut"]
        p = self.caption("Tabel", f"Hasil pengukuran absolut yang tidak dipakai, tahun {y}.")
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = self._pt(10)
        rows = [[tgl(o["tanggal"]), o["sesi"].replace("Session ", ""), derajat_menit(o["declination"]),
                 derajat_menit(o["inclination"]), angka(o["total_intensity"], 1), o["alasan"]] for o in ab["tolak"]]
        self.tabel(["Tanggal", "Sesi", "D", "I", "F (nT)", "Alasan"], rows, [30, 10, 20, 22, 20, 68], size=8,
                   align="ccccc" + "l")
        b = ab["batas"]
        med = [f"{s} = {angka(b[s][0], 4 if s != 'F' else 1)}{'°' if s != 'F' else ' nT'}" for s in ("D", "I", "F")
               if b.get(s)]
        self.par(f"Median tahunan: {', '.join(med)}. Periksa kembali catatan pengamatan ini di menu Magnet Bumi.", 8,
                 italic=True, before=3)

    def istilah(self):
        self.judul("DAFTAR ISTILAH", after=8)
        tbl = self.doc.add_table(rows=0, cols=2)
        _no_borders(tbl)
        for a, b in ISTILAH:
            row = tbl.add_row()
            _cant_split(row)
            self.cell_text(row.cells[0], a, size=10, bold=True, align="l")
            self.cell_text(row.cells[1], b, size=10, align="l")
            for c in row.cells:
                c.paragraphs[0].paragraph_format.space_after = self._pt(4)
        self.widths(tbl, [42, 128])

    def build(self, figs=None):
        from docx.oxml import OxmlElement
        from .terbit import _w
        self.setup()                                  # tanpa sampul: halaman 1 = Kata Pengantar
        sec = self.doc.sections[0]
        pg = sec._sectPr.find(_w("w:pgNumType"))
        if pg is None:
            pg = OxmlElement("w:pgNumType")
            sec._sectPr.append(pg)
        pg.set(_w("w:start"), "1")
        self.header_footer(sec)
        self.kata_pengantar()
        self.daftar_isi()
        self.pendahuluan()
        self.metode()
        self.tahunan()
        for b in self.d["bulan"]:
            self.bulan_bab(b)
        self.absolut_bab()
        self.istilah()


def build_docx(d, figs, imgdir, path, redaksi=None, ttd=None, halaman=None):
    MagnetDoc(d, imgdir, figs, redaksi, ttd, halaman).save(path)


def halaman_bagian(pdf_path, d):
    y = d["year"]
    urutan = [("kata", "KATA PENGANTAR"), ("isi", "DAFTAR ISI"), ("pendahuluan", "BAB I PENDAHULUAN"),
              ("metode", "BAB II DATA DAN METODE"), ("tahunan", f"BAB III AKTIVITAS MAGNET BUMI TAHUN {y}")]
    urutan += [(f"b{b['bulan']}", f"4.{b['bulan']} {b['nama'].upper()} {y}") for b in d["bulan"]]
    urutan += [("absolut", "BAB V PENGUKURAN ABSOLUT"), ("istilah", "DAFTAR ISTILAH")]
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
        set_status(year, state="building", step="Mengambil indeks K dan pengukuran absolut", error="")
        d = olah(year, raw if raw is not None else agregat(year), warn)
        if not d["tahun"]["n_data"] and not d["absolut"]["pakai"]:
            raise RuntimeError(f"Tidak ada indeks K maupun hasil pengukuran absolut untuk tahun {year}.")
        step("Membuat grafik")
        figs = figures_semua(d, imgdir, warn)
        builder.write_json(outdir / "data.json", {**d, "figs": figs})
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
            logger.warning("Buletin magnet %s: PDF gagal: %s", year, exc)
            (outdir / PDF_NAME).unlink(missing_ok=True)
            warn.append(f"PDF tidak bisa dibuat ({str(exc)[:200]}); unduh versi Word.")
        set_status(year, state="ready", step="Selesai", warnings=warn, finished=timezone.now().isoformat(),
                   a_rata=d["tahun"]["a_rata"], n_absolut=len(d["absolut"]["pakai"]),
                   redaksi=redaksi or REDAKSI_BAWAAN, ttd=ttd_date.isoformat(), akhir_data=d["akhir_data"])
        return True
    except Exception as exc:                      # noqa: BLE001 — status error untuk halaman
        logger.exception("Buletin magnet %s gagal", year)
        set_status(year, state="error", error=str(exc)[:500], warnings=warn, finished=timezone.now().isoformat())
        return False
