"""Cek risiko gempa di satu titik (Utilitas › Kebumian › Cek Risiko Gempa).

Yang dihitung (semuanya dari data yang sudah ada di server, tanpa layanan luar):
  * sesar aktif PuSGeN 2024 dalam RADIUS_SESAR km (gempa/faults.py) dan perkiraan guncangan di titik itu
    bila sesar tersebut menghasilkan gempa sebesar Mmax-nya, memakai persamaan prediksi intensitas
    Atkinson, Worden & Wald (2014) — perkiraan kasar, bukan analisis bahaya seismik probabilistik;
  * zona megathrust PuSGeN bila titik berada di atasnya;
  * gempa merusak sejak 1821 (repository.GempaMemusak) dalam RADIUS_SEJARAH km, diperluas untuk gempa besar
    sebesar separuh panjang rupture-nya (radius_sejarah());
  * statistik katalog Stasiun Geofisika Jayapura sejak 2011 (gempa.Gempa) dan gempa dirasakan
    (repository.FeltEarthquake) dalam RADIUS_KATALOG km.
Lokasi pengguna tidak disimpan.
"""
import math
import re

from django.core.cache import cache

RADIUS_SESAR = 150
RADIUS_SEJARAH = 150
RADIUS_KATALOG = 100
INDONESIA = (94.0, -11.5, 142.0, 6.5)          # lon_min, lat_min, lon_max, lat_max
PAPUA = (129.0, -9.6, 141.1, 1.6)               # cakupan katalog stasiun

ROMAWI = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
MMI_DAMPAK = {
    1: "Tidak dirasakan.",
    2: "Dirasakan sedikit orang yang diam, terutama di lantai atas.",
    3: "Dirasakan di dalam rumah seperti truk lewat; benda tergantung bergoyang.",
    4: "Dirasakan banyak orang di dalam rumah; jendela dan pintu berderik.",
    5: "Dirasakan hampir semua orang; benda kecil jatuh, sebagian orang terbangun.",
    6: "Orang panik dan berlari keluar; plester dinding retak, perabot bergeser.",
    7: "Bangunan sederhana rusak ringan sampai sedang; sulit berdiri.",
    8: "Bangunan tidak tahan gempa rusak berat; cerobong dan dinding roboh.",
    9: "Kerusakan berat pada bangunan kokoh; tanah retak.",
    10: "Banyak bangunan hancur; tanah longsor dan retakan besar.",
}

# Atkinson, Worden & Wald (2014), kerak aktif: MMI = c1 + c2 M + c3 logR + c4 R + c5 B + c6 M logR,
# R = √(D² + 14²), B = max(0, log(R/50)).
AWW14 = (0.309, 1.864, -1.672, -0.00219, 1.77, -0.383)


def mmi_aww14(m, jarak_km):
    c1, c2, c3, c4, c5, c6 = AWW14
    r = math.hypot(jarak_km, 14.0)
    lr = math.log10(r)
    b = max(0.0, math.log10(r / 50.0))
    return max(1.0, min(10.0, c1 + c2 * m + c3 * lr + c4 * r + c5 * b + c6 * m * lr))


def jarak_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(min(1.0, a)))


def arah(lat1, lon1, lat2, lon2):
    """Arah mata angin dari titik 1 ke titik 2 ('Barat Laut', ...)."""
    y = math.sin(math.radians(lon2 - lon1)) * math.cos(math.radians(lat2))
    x = math.cos(math.radians(lat1)) * math.sin(math.radians(lat2)) - \
        math.sin(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.cos(math.radians(lon2 - lon1))
    deg = (math.degrees(math.atan2(y, x)) + 360) % 360
    return ["Utara", "Timur Laut", "Timur", "Tenggara", "Selatan", "Barat Daya", "Barat", "Barat Laut"][
        int((deg + 22.5) // 45) % 8]


def di_indonesia(lat, lon):
    return INDONESIA[0] <= lon <= INDONESIA[2] and INDONESIA[1] <= lat <= INDONESIA[3]


def di_papua(lat, lon):
    return PAPUA[0] <= lon <= PAPUA[2] and PAPUA[1] <= lat <= PAPUA[3]


def wilayah(lat, lon):
    """'Distrik X, Kota Jayapura' bila di Tanah Papua, selain itu None."""
    if not di_papua(lat, lon):
        return None
    try:
        import json
        from django.contrib.gis.geos import GEOSGeometry, Point
        from isoseismal.felt import _kab_label, regions
        pt = Point(lon, lat)
        nama = {}
        for level in ("kecamatan", "kabupaten"):
            for name, geom, bb in regions(level):
                if bb[0] <= lon <= bb[2] and bb[1] <= lat <= bb[3] and GEOSGeometry(json.dumps(geom)).contains(pt):
                    nama[level] = name.title() if level == "kecamatan" else _kab_label(name)
                    break
        bagian = ([f"Distrik {nama['kecamatan']}"] if "kecamatan" in nama else []) + \
                 ([nama["kabupaten"]] if "kabupaten" in nama else [])
        return ", ".join(bagian) or None
    except Exception:                                   # noqa: BLE001 — nama wilayah hanya pelengkap
        return None


def tingkat(mmi):
    """Tingkat dari MMI yang ditampilkan (dibulatkan), supaya 'VIII' selalu 'Tinggi'."""
    mmi = int(round(mmi))
    if mmi >= 8:
        return {"kode": "tinggi", "label": "Tinggi"}
    if mmi >= 6:
        return {"kode": "sedang", "label": "Sedang"}
    return {"kode": "rendah", "label": "Rendah"}


# --- Katalog --------------------------------------------------------------------------------------------

_LAT = re.compile(r"(-?\d+(?:\.\d+)?)\s*°?\s*(LS|LU)?", re.I)


def _lat(teks):
    m = _LAT.search(teks or "")
    if not m:
        return None
    v = float(m.group(1))
    return -abs(v) if (m.group(2) or "").upper() == "LS" else v


def katalog_jay():
    """[(lat, lon, M, kedalaman, tanggal ISO)] katalog stasiun, di-cache 6 jam (±26 ribu baris)."""
    data = cache.get("utilitas:katalog_jay")
    if data is None:
        from gempa.models import Gempa
        data = []
        for lintang, bujur, m, h, tgl in Gempa.objects.values_list("lintang", "bujur", "magnitudo", "depth",
                                                                   "tanggal").iterator(chunk_size=5000):
            lat = _lat(lintang)
            if lat is None or bujur is None or m is None:
                continue
            data.append((lat, float(bujur), float(m), int(h or 0), tgl.isoformat()))
        cache.set("utilitas:katalog_jay", data, 6 * 3600)
    return data


def _tahun_awal_katalog():
    return int(min((e[4][:4] for e in katalog_jay()), default="2011"))


def _statistik(lat, lon):
    dekat = []
    for la, lo, m, h, tgl in katalog_jay():
        if abs(la - lat) > 1.0 or abs(lo - lon) > 1.0:
            continue
        d = jarak_km(lat, lon, la, lo)
        if d <= RADIUS_KATALOG:
            dekat.append((d, la, lo, m, h, tgl))
    if not dekat:
        return {"jumlah": 0, "tahun_katalog": _tahun_awal_katalog() if katalog_jay() else None}
    terbesar = max(dekat, key=lambda e: (e[3], e[5]))
    tahun = sorted({e[5][:4] for e in dekat})
    return {
        "jumlah": len(dekat),
        "jumlah_50": sum(1 for e in dekat if e[0] <= 50),
        "m5": sum(1 for e in dekat if e[3] >= 5),
        "m4": sum(1 for e in dekat if 4 <= e[3] < 5),
        "dangkal": sum(1 for e in dekat if e[4] < 60),
        "tahun_awal": int(tahun[0]), "tahun_akhir": int(tahun[-1]),
        "tahun_katalog": _tahun_awal_katalog(),
        "per_tahun": round(len(dekat) / max(1, int(tahun[-1]) - _tahun_awal_katalog() + 1), 1),
        "terbesar": {"m": terbesar[3], "kedalaman": terbesar[4], "tanggal": terbesar[5],
                     "jarak_km": round(terbesar[0]), "arah": arah(lat, lon, terbesar[1], terbesar[2]),
                     "lat": terbesar[1], "lon": terbesar[2]},
        "titik": [[round(e[1], 3), round(e[2], 3), e[3]] for e in sorted(dekat, key=lambda e: -e[3])[:400]],
    }


def _tahun(g):
    """Tahun kejadian: dari kolom tanggal bila masuk akal, selain itu dari teks ('16 Juni 2026')."""
    import datetime
    if g.tanggal and 1500 <= g.tanggal.year <= datetime.date.today().year:
        return g.tanggal.year
    m = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", g.tanggal_text or "")
    return int(m.group(1)) if m else None


def radius_sejarah(m):
    """Radius pencarian gempa merusak untuk magnitudo m: RADIUS_SEJARAH + separuh panjang rupture.

    Gempa besar (megathrust) merusak jauh dari episenternya: rupture Aceh 2004 (M9.0) membentang
    ±1.300 km dan tsunaminya melanda Banda Aceh, 260 km dari episenter. Panjang rupture permukaan
    dari Wells & Coppersmith (1994), semua jenis sesar: log10(SRL) = −3,22 + 0,69 M. Hasilnya
    ±154 km untuk M6, 250 km untuk M8, 639 km untuk M9 (regresi ini cenderung di bawah kenyataan
    untuk M ≥ 8,5, jadi tetap konservatif).
    """
    if m is None:
        return float(RADIUS_SEJARAH)
    return RADIUS_SEJARAH + 0.5 * 10 ** (-3.22 + 0.69 * min(float(m), 9.5))


def _merusak(lat, lon):
    from repository.models import GempaMemusak
    out = []
    # Tanpa saring kotak koordinat: radius gempa besar bisa >1.000 km dan katalognya hanya ±600 baris.
    qs = GempaMemusak.objects.filter(latitude__isnull=False, longitude__isnull=False)
    for g in qs:
        d = jarak_km(lat, lon, g.latitude, g.longitude)
        if d > radius_sejarah(g.magnitude):
            continue
        korban = re.sub(r"\s+", " ", g.korban_kerusakan or "").strip()
        out.append({
            "tanggal": g.tanggal_text or (g.tanggal.isoformat() if g.tanggal else ""),
            "tahun": _tahun(g),
            "m": g.magnitude, "wilayah": g.wilayah, "jarak_km": round(d), "arah": arah(lat, lon, g.latitude, g.longitude),
            "tsunami": bool(g.tsunami), "korban": korban[:220] + ("…" if len(korban) > 220 else ""),
            "jauh": d > RADIUS_SEJARAH,           # tercantum karena radius diperluas untuk gempa besar
            "lat": g.latitude, "lon": g.longitude, "no": g.no,
        })
    return sorted(out, key=lambda e: (e["tahun"] or 0), reverse=True)


def _dirasakan(lat, lon):
    from repository.models import FeltEarthquake
    out = []
    qs = FeltEarthquake.objects.filter(latitude__range=(lat - 1.0, lat + 1.0), longitude__range=(lon - 1.0, lon + 1.0))
    for f in qs:
        d = jarak_km(lat, lon, f.latitude, f.longitude)
        if d <= RADIUS_KATALOG:
            out.append({"waktu": f.event_datetime.isoformat(), "m": f.magnitude, "jarak_km": round(d),
                        "dirasakan": f.dirasakan, "wilayah": f.wilayah})
    out.sort(key=lambda e: e["waktu"], reverse=True)
    return {"jumlah": len(out), "terbaru": out[:5],
            "sejak": FeltEarthquake.objects.order_by("event_datetime").values_list("event_datetime", flat=True).first()}


# --- Ringkasan ------------------------------------------------------------------------------------------

def cek(lat, lon):
    from gempa.faults import sesar_sekitar, zona_megathrust
    sesar = []
    for f in sesar_sekitar(lat, lon, RADIUS_SESAR):
        if f.get("mmax"):
            mmi = mmi_aww14(float(f["mmax"]), f["jarak_km"])
            f.update(mmi=round(mmi, 1), mmi_romawi=ROMAWI[int(round(mmi))], dampak=MMI_DAMPAK[int(round(mmi))])
        sesar.append(f)
    skenario = sorted((f for f in sesar if f.get("mmi")), key=lambda f: -f["mmi"])
    puncak = skenario[0] if skenario else None
    mega = zona_megathrust(lat, lon)
    if puncak:
        level = tingkat(puncak["mmi"])
    else:
        level = {"kode": "rendah", "label": "Rendah"}
    if mega and level["kode"] == "rendah":
        level = {"kode": "sedang", "label": "Sedang"}
    felt = _dirasakan(lat, lon)
    return {
        "lat": round(lat, 5), "lon": round(lon, 5), "wilayah": wilayah(lat, lon),
        "papua": di_papua(lat, lon),
        "tingkat": level, "puncak": puncak, "megathrust": mega,
        "sesar": sesar[:8], "jumlah_sesar": len(sesar),
        "merusak": _merusak(lat, lon),
        "statistik": _statistik(lat, lon),
        "dirasakan": {**felt, "sejak": felt["sejak"].year if felt["sejak"] else None},
        "radius": {"sesar": RADIUS_SESAR, "sejarah": RADIUS_SEJARAH, "katalog": RADIUS_KATALOG},
    }
