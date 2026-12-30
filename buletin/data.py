"""Kumpulkan data satu edisi buletin dari database situs.

Hasilnya dict yang bisa disimpan sebagai JSON (data.json) dan dipakai ulang untuk pratinjau,
PDF, dan Word tanpa query ulang. Bulan gempabumi/petir/hujan/magnet = bulan kalender
(tanggal UTC untuk gempabumi, sama dengan Event Browser dan peta GMT; tanggal lokal lainnya).
"""
import calendar
import datetime
import html
import re
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.files.storage import default_storage

BULAN = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
         "Agustus", "September", "Oktober", "November", "Desember"]
WIT = ZoneInfo("Asia/Jayapura")
WIB = datetime.timezone(datetime.timedelta(hours=7))
# Urutan kota lampiran terbit/terbenam (sama dengan buletin cetak sebelumnya).
LAMPIRAN_KOTA = ["Jayapura", "Biak", "Sarmi", "Sentani", "Wamena", "Merauke", "Asmat", "Boven Digoel", "Nabire",
                 "Keerom", "Waropen", "Kep. Yapen", "Mimika", "Kaimana", "Wondama", "Ransiki", "Manokwari", "Sorong",
                 "Fakfak", "Raja Ampat"]
ROMAWI = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11, "XII": 12}
MAG_CLASSES = [("M < 3,0", None, 3.0), ("3,0 ≤ M < 5,0", 3.0, 5.0), ("M ≥ 5,0", 5.0, None)]
DEPTH_CLASSES = [("Dangkal < 60 km", 0, 60), ("Menengah 60–300 km", 60, 300), ("Dalam > 300 km", 300, None)]
# Kategori hujan baku (hujan.categories) dalam urutan intensitas.
HUJAN_KATEGORI = ["Nihil", "Sangat Ringan", "Ringan", "Sedang", "Lebat", "Sangat Lebat"]


def tanggal(d):
    return f"{d.day} {BULAN[d.month]}"


def next_month(year, month):
    return (year + 1, 1) if month == 12 else (year, month + 1)


def mmi_max(text):
    """Intensitas MMI tertinggi (angka) dari teks 'III Manokwari, II-III Sorong'; 0 bila tidak ada."""
    best = 0
    for tok in re.findall(r"\b([IVX]{1,4})\b", text or ""):
        best = max(best, ROMAWI.get(tok, 0))
    return best


def romawi(n):
    return {v: k for k, v in ROMAWI.items()}.get(n, "")


def rapikan_lokasi(wilayah):
    """'Pusat gempa berada di laut 13 km Timur Manokwari' → '13 km Timur Manokwari (laut)'."""
    teks = re.sub(r"^\s*Pusat gempa berada di\s+", "", wilayah or "", flags=re.I).strip()
    m = re.match(r"(darat|laut)\s+(.*)$", teks, flags=re.I)
    if m:
        teks = f"{m.group(2)} ({m.group(1).lower()})"
    return teks[:1].upper() + teks[1:]


def rapikan_region(region):
    """'155 Km Tenggara Oksibil-Papuapegngn' → '155 km Tenggara Oksibil'."""
    teks = (region or "").split("-")[0].strip()
    return re.sub(r"\bKm\b", "km", teks)


# --------------------------------------------------------------------- gempabumi
def felt_entries(felt_qs, shakemap_qs):
    """Gempabumi dirasakan (menu Shakemap: FeltEarthquake + gambar ShakemapEvent yang event_id-nya
    waktu WIB 'YYYYmmddHHMMSS'), urut waktu. Tanpa shakemap: peta lokasi FeltEarthquake bila ada."""
    from repository.shakemap_lookup import candidate_ids
    shk = {}                      # id WIB 14 digit (format baru dan id XML lama) -> record, yang bergambar diutamakan
    for s in shakemap_qs:
        key = s.event_id[:14]
        if key not in shk or (s.shakemap_image and not shk[key].shakemap_image):
            shk[key] = s
    out = []
    for f in felt_qs.order_by("event_datetime"):
        # origin SeisComP bisa selisih 1–5 detik dari waktu BMKG
        cocok = [shk[c] for c in candidate_ids(f.event_datetime.astimezone(WIB).strftime("%Y%m%d%H%M%S"))
                 if c in shk]
        s = next((x for x in cocok if x.shakemap_image), cocok[0] if cocok else None)
        image = s.shakemap_image if s and s.shakemap_image else (f.img_loc_map or None)
        wit = f.event_datetime.astimezone(WIT)
        out.append({
            "time_utc": f.event_datetime.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            "time_wit": wit.strftime("%Y-%m-%d %H:%M:%S"), "tanggal": tanggal(wit), "month": wit.month,
            "lat": round(f.latitude, 2), "lon": round(f.longitude, 2), "mag": round(f.magnitude, 1),
            "depth": round(f.depth_km), "lokasi": rapikan_lokasi(f.wilayah), "dirasakan": (f.dirasakan or "").strip(),
            "mmi": mmi_max(f.dirasakan), "image_path": image.path if image else None,
            "is_shakemap": bool(s and s.shakemap_image),
        })
    return out


def _gempa(year, month):
    from repository.models import FeltEarthquake, ShakemapEvent
    from repository.views import _qc_map_entries_by_date
    start = datetime.date(year, month, 1)
    end = datetime.date(year, month, calendar.monthrange(year, month)[1])
    events = _qc_map_entries_by_date(start, end)
    mags = [e["magnitude"] for e in events]
    n = len(events)

    def in_class(v, lo, hi):
        return (lo is None or v >= lo) and (hi is None or v < hi)

    biggest = max(events, key=lambda e: e["magnitude"]) if events else None
    felt = felt_entries(FeltEarthquake.objects.filter(event_datetime__year=year, event_datetime__month=month),
                        ShakemapEvent.objects.filter(event_time__year=year, event_time__month=month))
    mmi = max((f["mmi"] for f in felt), default=0)
    # Rekap harian (tanggal UTC): [total, M<3, 3≤M<5, M≥5, dangkal, menengah, dalam]
    daily = {day: [0] * 7 for day in range(1, end.day + 1)}
    for e in events:
        try:
            day = int(e["time"][8:10])
        except (TypeError, ValueError):
            continue
        row = daily.get(day)
        if row is None:
            continue
        row[0] += 1
        row[1 + next(i for i, (_l, lo, hi) in enumerate(MAG_CLASSES) if in_class(e["magnitude"], lo, hi))] += 1
        row[4 + next(i for i, (_l, lo, hi) in enumerate(DEPTH_CLASSES) if in_class(e["depth"], lo, hi))] += 1
    return {
        "n": n,
        "daily": [[day] + daily[day] for day in sorted(daily)],
        "mag_min": round(min(mags), 1) if mags else None,
        "mag_max": round(max(mags), 1) if mags else None,
        "biggest": {"mag": round(biggest["magnitude"], 1), "depth": round(biggest["depth"]),
                    "location": rapikan_region(biggest["location"]), "time": biggest["time"]} if biggest else None,
        "mag_dist": [[lab, sum(1 for m in mags if in_class(m, lo, hi))] for lab, lo, hi in MAG_CLASSES],
        "depth_dist": [[lab, sum(1 for e in events if in_class(e["depth"], lo, hi))] for lab, lo, hi in DEPTH_CLASSES],
        "shallow_pct": round(100 * sum(1 for e in events if e["depth"] < 60) / n) if n else 0,
        "felt": felt,
        "felt_mmi_max": mmi,
        "felt_mmi_max_romawi": romawi(mmi),
        "felt_strongest": max(felt, key=lambda f: f["mag"]) if felt else None,
    }


# --------------------------------------------------------------------- hujan
def _hujan(year, month):
    from hujan.categories import kategori_label
    from hujan.models import Hujan
    ndays = calendar.monthrange(year, month)[1]
    rows = {h.tanggal.day: h for h in Hujan.objects.filter(tanggal__year=year, tanggal__month=month)}
    days = []
    for d in range(1, ndays + 1):
        h = rows.get(d)
        obs = round(h.obs, 1) if h and h.obs is not None else None
        kat = kategori_label(h.kategori) if h else ""
        if h and kat in ("", "Lainnya"):
            kat = "Nihil" if not obs else ""
        days.append({"day": d, "obs": obs, "kategori": kat})
    measured = [x for x in days if x["obs"] is not None]
    wet = [x for x in measured if x["obs"] > 0]
    top = max(measured, key=lambda x: x["obs"]) if measured else None
    counts = [[k, sum(1 for x in measured if x["kategori"] == k)] for k in HUJAN_KATEGORI]
    counts = [c for c in counts if c[1]]
    return {
        "days": days, "ndays": ndays, "n_data": len(measured),
        "missing": [x["day"] for x in days if x["obs"] is None],
        "total": round(sum(x["obs"] for x in measured), 1),
        "wet_days": len(wet), "dry_days": len(measured) - len(wet),
        "dry_pct": round(100 * (len(measured) - len(wet)) / len(measured), 1) if measured else 0,
        "max": top["obs"] if top else None, "max_day": top["day"] if top else None,
        "max_kategori": top["kategori"] if top else "",
        "heavy_days": sum(1 for x in measured if x["kategori"] in ("Lebat", "Sangat Lebat")),
        "kategori": [[k, n, round(100 * n / len(measured), 1)] for k, n in counts] if measured else [],
    }


# --------------------------------------------------------------------- magnet
def _magnet(year, month):
    from magnet.models import KIndexDaily
    ndays = calendar.monthrange(year, month)[1]
    rows = {k.tanggal.day: k for k in KIndexDaily.objects.filter(tanggal__year=year, tanggal__month=month)}
    days = []
    for d in range(1, ndays + 1):
        k = rows.get(d)
        if k is None or not k.has_data:
            days.append({"day": d, "k": [None] * 8, "a": None, "kriteria": "Tidak ada data"})
            continue
        days.append({"day": d, "k": list(k.k_values), "a": round(k.a_index, 2) if k.a_index is not None else None,
                     "kmax": k.k_max, "kriteria": k.criteria_label})
    rated = [x for x in days if x["a"] is not None and x["kriteria"] not in ("Data kurang", "Tidak ada data")]
    with_k = [x for x in days if x.get("kmax") is not None]
    top = max(rated, key=lambda x: x["a"]) if rated else None
    kmax = max((x["kmax"] for x in with_k), default=None)
    storms = [x for x in rated if x["a"] >= 30]
    return {
        "days": days, "ndays": ndays,
        "missing": [x["day"] for x in days if x["a"] is None],
        "a_max": top["a"] if top else None, "a_max_day": top["day"] if top else None,
        "a_max_kriteria": top["kriteria"] if top else "",
        "storms": [{"day": x["day"], "a": x["a"], "kriteria": x["kriteria"]} for x in storms],
        "quiet_days": sum(1 for x in rated if x["a"] < 30),
        "k_max": kmax, "k_max_days": [x["day"] for x in with_k if x["kmax"] == kmax],
    }


# --------------------------------------------------------------------- petir
def _petir(year, month):
    from lightning.models import DailyStrikeSummary, LightningMonthlyGrid
    ndays = calendar.monthrange(year, month)[1]
    rows = {s.summary_date.day: s for s in DailyStrikeSummary.objects.filter(summary_date__year=year,
                                                                               summary_date__month=month)}
    days = [{"day": d, "total": rows[d].total_count if d in rows else 0,
             "pos": rows[d].cg_plus_count if d in rows else 0, "neg": rows[d].cg_minus_count if d in rows else 0,
             "has": d in rows} for d in range(1, ndays + 1)]
    peak = max(days, key=lambda x: x["total"])
    return {
        "days": days, "ndays": ndays,
        "missing": [x["day"] for x in days if not x["has"]],
        "total": sum(x["total"] for x in days), "pos": sum(x["pos"] for x in days),
        "neg": sum(x["neg"] for x in days),
        "active_days": sum(1 for x in days if x["total"] > 0),
        "peak": peak if peak["total"] else None,
        "has_grid": LightningMonthlyGrid.objects.filter(year=year, month=month).exists(),
    }


# --------------------------------------------------------------------- kegiatan (berita)
_P_RE = re.compile(r"<(p|h2|h3|li)[^>]*>(.*?)</\1>", re.S | re.I)
_FIG_RE = re.compile(r"<figure[^>]*>.*?</figure>", re.S | re.I)
_IMG_RE = re.compile(r'<img[^>]+src="([^"]+)"[^>]*>(?:.*?<figcaption[^>]*>(.*?)</figcaption>)?', re.S | re.I)


def _text(fragment):
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).replace("\xa0", " ").strip()


def _media_path(url):
    """Path berkas untuk URL di bawah MEDIA_URL, atau None."""
    if not url.startswith(settings.MEDIA_URL) or ".." in url:
        return None
    name = url[len(settings.MEDIA_URL):]
    try:
        path = default_storage.path(name)
    except NotImplementedError:
        return None
    return path if default_storage.exists(name) else None


def berita_blocks(content):
    """Isi berita (HTML yang sudah disanitasi) → (paragraf [(jenis, teks)], gambar [(path, caption)])."""
    images = []
    for m in _IMG_RE.finditer(content or ""):
        path = _media_path(html.unescape(m.group(1)))
        if path:
            images.append((path, _text(m.group(2) or "")))
    body = _FIG_RE.sub("", content or "")
    blocks = []
    for m in _P_RE.finditer(body):
        teks = _text(m.group(2))
        if teks:
            blocks.append(("h" if m.group(1).lower() in ("h2", "h3") else "li" if m.group(1).lower() == "li"
                           else "p", teks))
    return blocks, images


def _kegiatan(year, month):
    from berita.models import Berita
    start = datetime.datetime(year, month, 1, tzinfo=WIT)
    ny, nm = next_month(year, month)
    end = datetime.datetime(ny, nm, 1, tzinfo=WIT)
    out = []
    for b in Berita.objects.filter(status=Berita.STATUS_PUBLISHED, published_at__gte=start, published_at__lt=end) \
            .order_by("published_at"):
        blocks, images = berita_blocks(b.content)
        cover = b.cover.path if b.cover and default_storage.exists(b.cover.name) else None
        if cover:
            images = [(cover, "")] + [i for i in images if i[0] != cover]
        out.append({
            "title": b.title, "tanggal": tanggal(b.published_at.astimezone(WIT)),
            "day": b.published_at.astimezone(WIT).day,
            "excerpt": b.excerpt or "", "blocks": blocks, "images": images[:3],
            "url": settings.SITE_URL.rstrip("/") + b.get_absolute_url(),
        })
    return out


# --------------------------------------------------------------------- lampiran
def _fase(value):
    from almanac.templatetags.almanac_extras import _FASE
    if value is None:
        return "–"
    for threshold, nama, _ikon in _FASE:
        if value < threshold:
            return nama
    return "Bulan Baru"


def _lampiran(year, month):
    from almanac.models import SunMoonEvent
    ny, nm = next_month(year, month)
    rows = SunMoonEvent.objects.filter(date__year=ny, date__month=nm).order_by("date")
    hhmm = lambda t: t.astimezone(WIT).strftime("%H:%M") if t else "–"
    by_city = {}
    for r in rows:
        by_city.setdefault(r.city, []).append([r.date.day, hhmm(r.sun_rise), hhmm(r.sun_set),
                                               hhmm(r.moon_rise), hhmm(r.moon_set), _fase(r.moon_phase)])
    order = [c for c in LAMPIRAN_KOTA if c in by_city] + sorted(c for c in by_city if c not in LAMPIRAN_KOTA)
    return {"year": ny, "month": nm, "label": f"{BULAN[nm]} {ny}",
            "cities": [{"city": c, "rows": by_city[c]} for c in order]}


# --------------------------------------------------------------------- semua
def collect(year, month):
    ny, nm = next_month(year, month)
    return {
        "year": year, "month": month, "bulan": BULAN[month], "label": f"{BULAN[month]} {year}",
        "terbit": f"{BULAN[nm]} {ny}",                    # buletin terbit pada bulan berikutnya
        "site": settings.SITE_URL.split("//")[-1].rstrip("/"),
        "gempa": _gempa(year, month),
        "hujan": _hujan(year, month),
        "magnet": _magnet(year, month),
        "petir": _petir(year, month),
        "kegiatan": _kegiatan(year, month),
        "lampiran": _lampiran(year, month),
    }
