"""Buletin Tahunan Gempa (Lapbul dan Infografis › Buletin Tahunan Gempa): Word + PDF satu tahun.

Pilihan: tahun, sumber repositori (Repositori Angkasa = qc_review, atau Integrasi = EventBrowser), dan
jarak laut dari garis pantai. Kejadian disaring ke wilayah Papua, Papua Pegunungan, dan Papua Selatan
beserta lautnya (buletin/wilayah.py); gempabumi dirasakan diambil dari menu Shakemap (FeltEarthquake +
gambar ShakemapEvent) dengan saringan wilayah yang sama, lalu shakemap tiap kejadian dimuat per bulan.

Dokumen Word disusun seluruhnya dari kode (buletin/tahunan_dokumen.py, tema "modern report"; grafik di
buletin/tahunan_grafik.py; teks tetap di buletin/tahunan_teks.py). PDF dibuat LibreOffice dari berkas Word itu,
jadi pratinjau sama persis dengan unduhan.

Berkas edisi di PRIVATE_MEDIA_ROOT/buletin_tahunan/<tahun>-<sumber>-<laut>km/:
status.json, data.json, img/, buletin-tahunan.docx, buletin-tahunan.pdf, buletin-tahunan.xlsx (daftar kejadian
dan statistik, buletin/tahunan_excel.py).

Kejadian di DIKECUALIKAN (waktu UTC, toleransi KECUALI_DETIK) tidak dihitung: kejadian yang dinilai bukan
gempabumi tektonik atau salah lokasi setelah ditinjau.
"""
import datetime
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone

from . import builder, figures, wilayah
from . import tahunan_grafik as grafik
from .data import BULAN, MAG_CLASSES, DEPTH_CLASSES, felt_entries, rapikan_region, romawi

logger = logging.getLogger(__name__)

KIND = "buletin_tahunan"
SUMBER = {"qc": "Repositori Angkasa", "integrasi": "Integrasi"}
SUMBER_DESC = {"qc": "Repositori Angkasa (hasil analisis SeisComP, menu QC)",
               "integrasi": "Integrasi (Event Browser)"}
TAHUN_AWAL = 2025
DOCX_NAME = "buletin-tahunan.docx"
PDF_NAME = "buletin-tahunan.pdf"
XLSX_NAME = "buletin-tahunan.xlsx"
# Kejadian yang dikeluarkan dari buletin (waktu asal UTC). Dicocokkan ±KECUALI_DETIK detik karena waktu asal
# Repositori Angkasa dan Integrasi bisa berbeda satu-dua detik untuk kejadian yang sama.
DIKECUALIKAN = ["2026-01-28 03:07:56", "2026-02-12 13:11:06", "2026-08-31 18:20:51"]
KECUALI_DETIK = 2
WIT = ZoneInfo("Asia/Jayapura")
# Kelas magnitudo per bulan (Tabel 2, sama dengan buletin cetak): < 3, 3–3,9, 4–4,9, ≥ 5.
MAG_BULAN = [("M < 3", None, 3.0), ("3 – 3,9", 3.0, 4.0), ("4 – 4,9", 4.0, 5.0), ("M ≥ 5", 5.0, None)]
PETA_REGION = [133.0, wilayah.PNG_BUJUR_TIMUR, -10.6, 2.2]   # W, E, S, N: tiga provinsi + laut + PNG perbatasan
GMT_TIMEOUT = 300
# Susunan redaksi bawaan (sama dengan berkas buletin 2026); bisa diganti di form.
REDAKSI_BAWAAN = {"kepala": "Herlambang Hudha, S.Si, M.Si", "editor": "Jambari, S.Tr, M.Si",
                  "tim": ["Achmad Prasetia Budi, S.Tr.Geof, M.Sc", "Richard M Pangkali, S.Tr.Geof",
                          "Gregorius Juan P.P. Halawa, S.Tr.Geof"]}
SOFFICE_TIMEOUT = 420


def edisi_key(year, sumber, laut_km):
    return f"{year:04d}-{sumber}-{int(laut_km)}km"


EDISI_RE = re.compile(r"^(\d{4})-(qc|integrasi)-(\d+)km$")


def edisi_dir(year, sumber, laut_km):
    return Path(settings.PRIVATE_MEDIA_ROOT) / KIND / edisi_key(year, sumber, laut_km)


def valid(year, sumber, laut_km):
    """True bila pilihan sah (tahun berjalan/lampau, sumber dan jarak laut dikenal)."""
    return (TAHUN_AWAL <= year <= datetime.date.today().year and sumber in SUMBER
            and laut_km in wilayah.LAUT_KM_PILIHAN)


def label(year, sumber, laut_km):
    return f"{year} · {SUMBER[sumber]} · laut ≤ {laut_km} km"


def status(year, sumber, laut_km):
    return builder.read_json(edisi_dir(year, sumber, laut_km) / "status.json") or {"state": "none"}


def set_status(year, sumber, laut_km, **fields):
    d = edisi_dir(year, sumber, laut_km)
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
            m = EDISI_RE.match(p.name)
            if m and p.is_dir():
                y, s, km = int(m.group(1)), m.group(2), int(m.group(3))
                out.append({"year": y, "sumber": s, "laut_km": km, "label": label(y, s, km),
                            **status(y, s, km)})
    return out


ARAH = {"timurlaut": "timur laut", "baratlaut": "barat laut", "baratdaya": "barat daya", "tenggara": "tenggara",
        "utara": "utara", "selatan": "selatan", "timur": "timur", "barat": "barat"}


def arah_rapi(lokasi):
    """'64 km TimurLaut Kobagma' → '64 km timur laut Kobagma'."""
    return re.sub(r"(\d+\s*km\s+)([A-Za-z]+)", lambda m: m.group(1) + ARAH.get(m.group(2).lower(), m.group(2)),
                  lokasi or "")


def waktu_wit(iso_utc):
    """'2026-09-02T00:04:55' (UTC) → '2 September 2026 pukul 09.04 WIT'."""
    t = datetime.datetime.fromisoformat(str(iso_utc)[:19]).replace(tzinfo=datetime.timezone.utc).astimezone(WIT)
    return f"{t.day} {BULAN[t.month]} {t.year} pukul {t:%H.%M} WIT"


def nama_rapi(nama):
    """'JAMBARI, S.Tr, M.Si' → 'Jambari, S.Tr, M.Si' (gelar tidak diubah)."""
    nama = " ".join((nama or "").split())
    inti, sep, gelar = nama.partition(",")
    return inti.title() + (sep + gelar if sep else "")


def ribu(v):
    return f"{int(v):,}".replace(",", ".")


def koma(v, digits=1):
    return f"{v:.{digits}f}".replace(".", ",")


# --------------------------------------------------------------------- data
def _events(year, sumber):
    """Kejadian satu tahun (tanggal UTC, sama dengan Event Browser): dict lat, lon, mag, depth, time, location."""
    start, end = datetime.date(year, 1, 1), datetime.date(year, 12, 31)
    if sumber == "qc":
        from repository.views import _qc_map_entries_by_date
        return [{"lat": e["latitude"], "lon": e["longitude"], "mag": e["magnitude"], "depth": e["depth"],
                 "time": e["time"][:19], "location": e["location"]}
                for e in _qc_map_entries_by_date(start, end)]
    from repository.models import EventBrowser
    return [{"lat": float(r["latitude"]), "lon": float(r["longitude"]), "mag": float(r["magnitude"]),
             "depth": float(r["depth_km"]), "time": r["origin_time"].astimezone(datetime.timezone.utc)
             .strftime("%Y-%m-%d %H:%M:%S"), "location": r["location"] or ""}
            for r in EventBrowser.objects.filter(origin_time__date__gte=start, origin_time__date__lte=end)
            .values("latitude", "longitude", "magnitude", "depth_km", "origin_time", "location")]


def _in(v, lo, hi):
    return (lo is None or v >= lo) and (hi is None or v < hi)


def _felt(year, laut_km):
    """Gempabumi dirasakan (menu Shakemap) tahun WIT `year` di wilayah buletin, bernomor urut waktu."""
    from repository.models import FeltEarthquake, ShakemapEvent
    start = datetime.datetime(year, 1, 1, tzinfo=WIT)
    end = datetime.datetime(year + 1, 1, 1, tzinfo=WIT)
    pad = datetime.timedelta(days=1)
    rows = felt_entries(FeltEarthquake.objects.filter(event_datetime__gte=start, event_datetime__lt=end),
                        ShakemapEvent.objects.filter(event_time__gte=start - pad, event_time__lt=end + pad))
    total = len(rows)
    rows = wilayah.saring(rows, laut_km, lat="lat", lon="lon")
    for i, f in enumerate(rows, 1):
        f["no"] = i
    return rows, total


def kecualikan(events):
    """(kejadian tersisa, kejadian dikecualikan) menurut DIKECUALIKAN."""
    batas = [datetime.datetime.fromisoformat(t) for t in DIKECUALIKAN]

    def kena(e):
        t = datetime.datetime.fromisoformat(str(e["time"])[:19])
        return any(abs((t - b).total_seconds()) <= KECUALI_DETIK for b in batas)

    sisa, buang = [], []
    for e in events:
        (buang if kena(e) else sisa).append(e)
    return sisa, sorted(buang, key=lambda e: e["time"])


def statistik(events):
    """Statistik satu kumpulan kejadian (tiga provinsi atau satu provinsi)."""
    mags = [e["mag"] for e in events]
    n = len(events)
    month = [0] * 12
    mag_bulan = [[0] * 12 for _ in MAG_BULAN]
    depth_bulan = [[0] * 12 for _ in DEPTH_CLASSES]
    for e in events:
        m = int(e["time"][5:7]) - 1
        month[m] += 1
        mag_bulan[next(i for i, (_l, lo, hi) in enumerate(MAG_BULAN) if _in(e["mag"], lo, hi))][m] += 1
        depth_bulan[next(i for i, (_l, lo, hi) in enumerate(DEPTH_CLASSES) if _in(e["depth"], lo, hi))][m] += 1
    biggest = max(events, key=lambda e: e["mag"]) if events else None
    busiest = max(range(12), key=lambda i: month[i]) if n else None
    return {
        "n": n,
        "darat": sum(1 for e in events if e["zona"] == "darat"), "laut": sum(1 for e in events if e["zona"] == "laut"),
        "month": month, "mag_bulan": mag_bulan, "depth_bulan": depth_bulan,
        "busiest": {"bulan": BULAN[busiest + 1], "n": month[busiest]} if busiest is not None else None,
        "mag_dist": [[lab, sum(1 for m in mags if _in(m, lo, hi))] for lab, lo, hi in MAG_CLASSES],
        "depth_dist": [[lab, sum(1 for e in events if _in(e["depth"], lo, hi))] for lab, lo, hi in DEPTH_CLASSES],
        "mag_min": round(min(mags), 1) if mags else None, "mag_max": round(max(mags), 1) if mags else None,
        "biggest": {"mag": round(biggest["mag"], 1), "depth": round(biggest["depth"]),
                    "location": rapikan_region(biggest["location"]), "time": biggest["time"],
                    "provinsi": biggest["provinsi"], "zona": biggest["zona"]} if biggest else None,
        "events_map": [{"lon": round(e["lon"], 3), "lat": round(e["lat"], 3), "depth": e["depth"], "mag": e["mag"]}
                       for e in events],
    }


def _felt_stat(felt):
    felt_bulan = [sum(1 for f in felt if f["month"] == m) for m in range(1, 13)]
    mmi = max((f["mmi"] for f in felt), default=0)
    felt_busiest = max(range(12), key=lambda i: felt_bulan[i]) if felt else None
    return {
        "felt": felt, "felt_bulan": felt_bulan,
        "felt_busiest": {"bulan": BULAN[felt_busiest + 1], "n": felt_bulan[felt_busiest]}
        if felt_busiest is not None else None,
        "felt_mmi_max": mmi, "felt_mmi_max_romawi": romawi(mmi),
        "felt_strongest": max(felt, key=lambda f: f["mag"]) if felt else None,
    }


def collect(year, sumber, laut_km):
    semua, dikecualikan = kecualikan(_events(year, sumber))
    events = wilayah.saring(semua, laut_km, lat="lat", lon="lon")
    events.sort(key=lambda e: e["time"])
    provinsi = []
    for p in wilayah.WILAYAH:
        darat = sum(1 for e in events if e["provinsi"] == p and e["zona"] == "darat")
        laut = sum(1 for e in events if e["provinsi"] == p and e["zona"] == "laut")
        provinsi.append({"nama": p, "darat": darat, "laut": laut, "total": darat + laut})
    felt, felt_total = _felt(year, laut_km)
    per_provinsi = [{"nama": p, **statistik([e for e in events if e["provinsi"] == p]),
                     **_felt_stat([f for f in felt if f.get("provinsi") == p])} for p in wilayah.PROVINSI]
    return {
        "year": year, "sumber": sumber, "sumber_label": SUMBER[sumber], "sumber_desc": SUMBER_DESC[sumber],
        "laut_km": laut_km, "label": label(year, sumber, laut_km),
        "n_sumber": len(semua), **statistik(events),
        "provinsi": provinsi, "png": sum(1 for e in events if e["provinsi"] == wilayah.PNG),
        "per_provinsi": per_provinsi,
        "events": [{"time": e["time"], "lat": e["lat"], "lon": e["lon"], "mag": e["mag"], "depth": e["depth"],
                    "location": e["location"], "provinsi": e["provinsi"], "zona": e["zona"]} for e in events],
        "dikecualikan": [{"time": e["time"], "mag": e["mag"], "depth": e["depth"], "lat": e["lat"], "lon": e["lon"],
                          "location": e["location"]} for e in dikecualikan],
        "felt_total": felt_total, **_felt_stat(felt),
    }


# --------------------------------------------------------------------- gambar
def _gmt(path, cfg):
    from repository.views import gmt_render
    for attempt in (1, 2):                      # PyGMT kadang gagal sesaat (unduhan relief): coba sekali lagi
        try:
            shutil.copyfile(gmt_render(cfg, timeout=GMT_TIMEOUT), path)
            return path.name
        except RuntimeError:
            if attempt == 2:
                raise


def _map_cfg(d, felt_only=False):
    js = Path(settings.BASE_DIR) / "repository" / "static" / "repository" / "js"
    prov = "PAPUA, PAPUA PEGUNUNGAN, DAN PAPUA SELATAN"
    cfg = {
        "title": f"PETA GEMPABUMI DIRASAKAN TAHUN {d['year']}" if felt_only else f"PETA SEISMISITAS {prov}",
        "subtitle": f"TAHUN {d['year']}",
        "region": PETA_REGION,
        "events": [] if felt_only else d["events_map"],
        "felt": [{"lon": f["lon"], "lat": f["lat"], "mag": f["mag"], "no": f["no"]} for f in d["felt"]],
        "faults": str(js / "indofaults.js"), "subduction": str(js / "subduksi.js"),
        "boundaries": str(wilayah.DATA), "boundaries_label": "Batas tiga provinsi",
        "mask_outside": True, "outside_label": "Di luar tiga provinsi",
        "source_label": (f"Data gempabumi: {d['sumber_desc']}, Stasiun Geofisika Kelas I Jayapura; "
                         f"darat tiga provinsi dan laut hingga {d['laut_km']} km dari garis pantai, serta Papua Nugini "
                         f"di sekitar perbatasan"),
    }
    if felt_only:
        cfg["felt_only"] = True
        cfg["source_label"] = ("Data gempabumi dirasakan: menu Shakemap, Stasiun Geofisika Kelas I Jayapura; "
                               f"laut hingga {d['laut_km']} km dari garis pantai")
    return cfg


def slug(nama):
    return nama.lower().replace(" ", "-")


def _region_provinsi(nama, events, pad=0.3):
    """[W, E, S, N] yang memuat daratan provinsi dan semua episenternya (termasuk laut)."""
    w, s, e, n = wilayah.load_provinsi()[nama].extent
    for ev in events:
        w, e, s, n = min(w, ev["lon"]), max(e, ev["lon"]), min(s, ev["lat"]), max(n, ev["lat"])
    return [round(w - pad, 2), round(e + pad, 2), round(s - pad, 2), round(n + pad, 2)]


def _map_cfg_provinsi(d, p, batas_path):
    """Peta seismisitas satu provinsi: daratan di luar provinsi abu-abu, batas provinsi saja."""
    cfg = _map_cfg(d)
    cfg.update({
        "title": f"PETA SEISMISITAS PROVINSI {p['nama'].upper()}",
        "region": _region_provinsi(p["nama"], p["events_map"]),
        "events": p["events_map"],
        "felt": [{"lon": f["lon"], "lat": f["lat"], "mag": f["mag"], "no": f["no"]} for f in p["felt"]],
        "boundaries": str(batas_path), "boundaries_label": f"Batas Provinsi {p['nama']}",
        "outside_label": f"Di luar Provinsi {p['nama']}", "scalebar_km": 100,
        "source_label": (f"Data gempabumi: {d['sumber_desc']}, Stasiun Geofisika Kelas I Jayapura; darat Provinsi "
                         f"{p['nama']} dan laut hingga {d['laut_km']} km dari garis pantai"),
    })
    return cfg


def _batas_provinsi(nama, path):
    """GeoJSON batas satu provinsi (untuk masker dan garis batas peta GMT)."""
    import json
    fc = wilayah.geojson_provinsi()
    fc = {**fc, "features": [f for f in fc["features"] if f["properties"].get("provinsi") == nama]}
    path.write_text(json.dumps(fc), encoding="utf-8")
    return path


def _map_fallback(path, d):
    """Cadangan bila PyGMT gagal: peta episenter matplotlib + OpenStreetMap (sama dengan buletin bulanan)."""
    import base64
    from reporting.builders.gempabumi import _depth_class, _map
    events = []
    for e in d["events_map"]:
        dclass, dcolor = _depth_class(e["depth"])
        events.append({**e, "depth_class": dclass, "depth_color": dcolor})
    if not events:
        raise RuntimeError("tidak ada gempabumi untuk dipetakan")
    uri = _map(events)
    Path(path).write_bytes(base64.b64decode(uri.split(",", 1)[1]))
    return path.name


def make_figures(d, outdir, warn, on_step=None):
    img = outdir / "img"
    if img.exists():
        shutil.rmtree(img)
    img.mkdir(parents=True)
    figs = {}

    def run(key, lab, fn, *args, **kw):
        try:
            figs[key] = fn(*args, **kw)
        except Exception as exc:                  # noqa: BLE001 — buletin tetap jadi tanpa gambar ini
            logger.warning("Buletin tahunan %s: gambar %s gagal: %s", d["label"], key, exc)
            warn.append(f"{lab} tidak bisa dibuat: {str(exc)[:200]}")

    if d["n"]:
        try:
            figs["peta"] = _gmt(img / "peta-seismisitas.png", _map_cfg(d))
        except Exception as exc:                  # noqa: BLE001 — PyGMT gagal: peta cadangan
            logger.warning("Buletin tahunan %s: peta GMT gagal: %s", d["label"], exc)
            run("peta", "Peta seismisitas (GMT maupun cadangan OSM)", _map_fallback, img / "peta-seismisitas.png", d)
            if figs.get("peta"):
                warn.append(f"Peta GMT gagal dibuat ({str(exc)[:150]}); dipakai peta cadangan OpenStreetMap.")
        run("mag", "Grafik magnitudo", grafik.distribusi, img / "magnitudo.png", d["mag_dist"], grafik.WARNA_MAG)
        run("depth", "Grafik kedalaman", grafik.distribusi, img / "kedalaman.png", d["depth_dist"],
            grafik.WARNA_KEDALAMAN)
        run("bulan", "Grafik jumlah per bulan", grafik.per_bulan, img / "per-bulan.png", d["month"])
        run("mag_bulan", "Grafik magnitudo per bulan", grafik.bertumpuk, img / "magnitudo-bulan.png",
            [(lab, vals, c) for (lab, _lo, _hi), vals, c in zip(MAG_BULAN, d["mag_bulan"], grafik.WARNA_MAG_BULAN)])
        run("depth_bulan", "Grafik kedalaman per bulan", grafik.bertumpuk, img / "kedalaman-bulan.png",
            [(lab, vals, c) for (lab, _lo, _hi), vals, c in zip(DEPTH_CLASSES, d["depth_bulan"],
                                                                grafik.WARNA_KEDALAMAN)])
    for p in d.get("per_provinsi", []):
        if not p["n"]:
            continue
        k = slug(p["nama"])
        if on_step:
            on_step(f"Membuat peta dan grafik Provinsi {p['nama']}")
        run(f"peta_{k}", f"Peta seismisitas Provinsi {p['nama']} (GMT)", lambda path, p=p, k=k: _gmt(
            path, _map_cfg_provinsi(d, p, _batas_provinsi(p["nama"], outdir / f"batas-{k}.geojson"))),
            img / f"peta-{k}.png")
        run(f"mag_{k}", f"Grafik magnitudo Provinsi {p['nama']}", grafik.distribusi, img / f"magnitudo-{k}.png",
            p["mag_dist"], grafik.WARNA_MAG)
        run(f"depth_{k}", f"Grafik kedalaman Provinsi {p['nama']}", grafik.distribusi, img / f"kedalaman-{k}.png",
            p["depth_dist"], grafik.WARNA_KEDALAMAN)
        run(f"bulan_{k}", f"Grafik per bulan Provinsi {p['nama']}", grafik.bertumpuk, img / f"per-bulan-{k}.png",
            [(lab, vals, c) for (lab, _lo, _hi), vals, c in zip(MAG_BULAN, p["mag_bulan"], grafik.WARNA_MAG_BULAN)])
    if d["felt"]:
        if on_step:
            on_step("Membuat peta gempabumi dirasakan")
        run("peta_felt", "Peta gempabumi dirasakan (GMT)", _gmt, img / "peta-dirasakan.png", _map_cfg(d, True))
        run("felt_bulan", "Grafik gempabumi dirasakan per bulan", grafik.per_bulan, img / "dirasakan-bulan.png",
            d["felt_bulan"], grafik.AKSEN, "Jumlah gempabumi dirasakan")
    for f in d["felt"]:
        if f["image_path"]:
            run(f"shakemap_{f['no']}", f"Shakemap {f['tanggal']}", figures.copy_image, f["image_path"],
                img / f"shakemap-{f['no']:03d}.jpg")
        else:
            warn.append(f"Gempabumi dirasakan {f['tanggal']} (M {koma(f['mag'])}) belum punya shakemap.")
    return figs


def ringkas(d):
    """data.json tanpa daftar kejadian (besar; daftar lengkap ada di berkas Excel)."""
    out = {k: v for k, v in d.items() if k not in ("events_map", "events")}
    out["per_provinsi"] = [{k: v for k, v in p.items() if k != "events_map"} for p in d.get("per_provinsi", [])]
    return out


# --------------------------------------------------------------------- Word
def build_docx(d, figs, imgdir, path, redaksi=None, halaman=None):
    """Dokumen Word disusun dari kode: lihat buletin/tahunan_dokumen.py."""
    from .tahunan_dokumen import GempaDoc
    GempaDoc(d, figs, imgdir, redaksi, halaman).save(path)


def halaman_bagian(pdf_path, year):
    from .tahunan_dokumen import halaman_bagian as cari
    return cari(pdf_path, year)


def docx_to_pdf(docx_path, pdf_path):
    """PDF dari berkas Word lewat LibreOffice (profil sementara agar bisa berjalan bersamaan)."""
    soffice = getattr(settings, "BULETIN_SOFFICE", "soffice")
    with tempfile.TemporaryDirectory(prefix="buletin-soffice-") as tmp:
        cmd = [soffice, f"-env:UserInstallation=file://{tmp}/profil", "--headless", "--norestore",
               "--convert-to", "pdf", "--outdir", tmp, str(docx_path)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=SOFFICE_TIMEOUT)
        out = Path(tmp) / (Path(docx_path).stem + ".pdf")
        if proc.returncode != 0 or not out.exists() or out.stat().st_size == 0:
            raise RuntimeError(f"LibreOffice gagal membuat PDF (kode {proc.returncode}): "
                               f"{(proc.stderr or proc.stdout)[-400:]}")
        part = Path(pdf_path).with_suffix(".part.pdf")
        shutil.copyfile(out, part)
        os.replace(part, pdf_path)


# --------------------------------------------------------------------- utama
def build(year, sumber, laut_km, redaksi=None):
    """Bangun edisi; selalu meninggalkan status.json ready/error. Mengembalikan True bila berhasil."""
    outdir = edisi_dir(year, sumber, laut_km)
    outdir.mkdir(parents=True, exist_ok=True)
    warn = []

    def step(text):
        set_status(year, sumber, laut_km, step=text)

    try:
        set_status(year, sumber, laut_km, state="building", step="Mengambil dan menyaring data", error="")
        d = collect(year, sumber, laut_km)
        step("Membuat peta dan grafik")
        figs = make_figures(d, outdir, warn, on_step=step)
        if year == datetime.date.today().year:
            warn.append(f"Tahun {year} belum berakhir: data sampai {datetime.date.today():%d-%m-%Y}.")
        if d["dikecualikan"]:
            warn.append(f"{len(d['dikecualikan'])} kejadian dikecualikan dari buletin: "
                        + ", ".join(f"{e['time']} UTC (M {koma(e['mag'])})" for e in d["dikecualikan"]) + ".")
        d["_figs"] = figs
        builder.write_json(outdir / "data.json", ringkas(d))
        step("Menyusun dokumen Word")
        build_docx(d, figs, outdir / "img", outdir / DOCX_NAME, redaksi)
        step("Menyusun berkas Excel")
        try:
            from .tahunan_excel import buat as buat_excel
            buat_excel(d, outdir / XLSX_NAME)
        except Exception as exc:                  # noqa: BLE001 — buletin tetap jadi tanpa Excel
            logger.warning("Buletin tahunan %s: Excel gagal: %s", d["label"], exc)
            (outdir / XLSX_NAME).unlink(missing_ok=True)
            warn.append(f"Berkas Excel tidak bisa dibuat: {str(exc)[:200]}")
        step("Mencetak PDF")
        try:
            docx_to_pdf(outdir / DOCX_NAME, outdir / PDF_NAME)
            # Cetak kedua: nomor halaman Daftar Isi diisi dari hasil cetak pertama (tata letak tidak berubah).
            halaman = halaman_bagian(outdir / PDF_NAME, year)
            if halaman:
                step("Mengisi nomor halaman Daftar Isi")
                build_docx(d, figs, outdir / "img", outdir / DOCX_NAME, redaksi, halaman)
                docx_to_pdf(outdir / DOCX_NAME, outdir / PDF_NAME)
            else:
                warn.append("Nomor halaman Daftar Isi tidak terbaca dari PDF; isi manual di berkas Word.")
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            logger.warning("Buletin tahunan %s: PDF gagal: %s", d["label"], exc)
            (outdir / PDF_NAME).unlink(missing_ok=True)
            warn.append(f"PDF tidak bisa dibuat ({str(exc)[:200]}); unduh versi Word.")
        set_status(year, sumber, laut_km, state="ready", step="Selesai", warnings=warn,
                   finished=timezone.now().isoformat(), n=d["n"], felt=len(d["felt"]),
                   redaksi=redaksi or REDAKSI_BAWAAN)
        return True
    except Exception as exc:                      # noqa: BLE001 — status error untuk halaman
        logger.exception("Buletin tahunan %s gagal", edisi_key(year, sumber, laut_km))
        set_status(year, sumber, laut_km, state="error", error=str(exc)[:500], warnings=warn,
                   finished=timezone.now().isoformat())
        return False
