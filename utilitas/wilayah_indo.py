"""Nama wilayah di seluruh Indonesia untuk satu titik, dari berkas batas di server (tanpa layanan luar).

nama_wilayah(lat, lon) → 'Kec. Gambir, Kota Jakarta Pusat, DKI Jakarta', 'Distrik Jayapura Utara, Kota Jayapura, Papua',
'Sekitar Surabaya, Jawa Timur', atau '±28 km dari Kab. Jepara, Jawa Tengah' (laut / luar batas).

Berkas batas_kabupaten_indo.geojson dan batas_kecamatan_indo.geojson cacat di Jawa Timur: nama kecamatan pada 15
kabupaten/kota (TERTUKAR) menempel pada poligon yang salah, misalnya pusat Surabaya bernama Bangkalan. Kesalahannya
hanya antaranggota kelompok itu, jadi di sana dipakai kota terdekat dari kelompok yang sama. Pada tiga kabupaten di
Lampung (UTAMA_SAJA) hanya poligon terbesar yang benar.
"""
import json
import re
from functools import lru_cache

# nama di berkas: (nama kota, lat, lon)
TERTUKAR = {
    "BANGKALAN": ("Bangkalan", -7.045, 112.745), "GRESIK": ("Gresik", -7.160, 112.652),
    "LAMONGAN": ("Lamongan", -7.118, 112.415), "PAMEKASAN": ("Pamekasan", -7.160, 113.480),
    "SAMPANG": ("Sampang", -7.190, 113.250), "SUMENEP": ("Sumenep", -7.010, 113.860),
    "KOTA BATU": ("Batu", -7.870, 112.525), "KOTA BLITAR": ("Blitar", -8.098, 112.165),
    "KOTA KEDIRI": ("Kediri", -7.820, 112.015), "KOTA MADIUN": ("Madiun", -7.630, 111.523),
    "KOTA MALANG": ("Malang", -7.980, 112.630), "KOTA MOJOKERTO": ("Mojokerto", -7.470, 112.435),
    "KOTA PASURUAN": ("Pasuruan", -7.645, 112.905), "KOTA PROBOLINGGO": ("Probolinggo", -7.755, 113.215),
    "KOTA SURABAYA": ("Surabaya", -7.2575, 112.7521),
}
UTAMA_SAJA = {
    "LAMPUNG TENGAH": ("Gunung Sugih", -4.985, 105.210), "LAMPUNG UTARA": ("Kotabumi", -4.830, 104.900),
    "WAY KANAN": ("Blambangan Umpu", -4.560, 104.540),
}
GANTI_NAMA = {"MALUKU TENGGARA BARAT": "KEPULAUAN TANIMBAR", "MAMUJU UTARA": "PASANGKAYU", "TOBA SAMOSIR": "TOBA"}
PROVINSI = {"DKI JAKARTA": "DKI Jakarta", "DAERAH ISTIMEWA YOGYAKARTA": "DI Yogyakarta"}
# Berkas provinsi masih memakai batas lama (PAPUA, PAPUA BARAT); kabupaten yang pindah provinsi pada pemekaran 2022:
PEMEKARAN = {k: prov for prov, daftar in {
    "Papua Pegunungan": ("JAYAWIJAYA", "PEGUNUNGAN BINTANG", "YAHUKIMO", "TOLIKARA", "MAMBERAMO TENGAH", "YALIMO",
                         "LANNY JAYA", "NDUGA"),
    "Papua Selatan": ("MERAUKE", "BOVEN DIGOEL", "MAPPI", "ASMAT"),
    "Papua Tengah": ("NABIRE", "PUNCAK JAYA", "PUNCAK", "PANIAI", "MIMIKA", "DOGIYAI", "INTAN JAYA", "DEIYAI"),
    "Papua Barat Daya": ("KOTA SORONG", "SORONG", "SORONG SELATAN", "RAJA AMPAT", "TAMBRAUW", "MAYBRAT"),
}.items() for k in daftar}
KM_PER_DERAJAT = 111.0
TOLERANSI_KM = 3.0                                 # celah/garis pantai kasar: masih dianggap di wilayah itu


def _judul(nama):
    t = re.sub(r"\b(Ii|Iii|Iv|Vi|Vii|Viii|Ix)\b", lambda m: m.group().upper(), nama.title())
    return t.replace(" Dan ", " dan ")


def _label_kab(nama):
    nama = GANTI_NAMA.get(nama, nama)
    if nama.startswith("JAKARTA "):
        return "Kota " + _judul(nama)
    return _judul(nama) if nama.startswith("KOTA ") else "Kab. " + _judul(nama)


def _baca(teks, kunci):
    from django.contrib.gis.geos import GEOSGeometry
    out = []
    for f in json.loads(teks)["features"]:
        if f.get("geometry"):
            g = GEOSGeometry(json.dumps(f["geometry"]))
            out.append(((f["properties"].get(kunci) or "").strip(), g, g.extent))
    return out


@lru_cache(maxsize=3)
def _batas(tingkat):
    """[(NAMA, GEOSGeometry, bbox)]; dimuat sekali per proses (±1 detik per tingkat)."""
    from isoseismal.felt import _BOUNDARY_DIR
    kunci = {"provinsi": "PROVINSI", "kabupaten": "KAB_KOTA", "kecamatan": "KECAMATAN"}[tingkat]
    return _baca((_BOUNDARY_DIR / f"batas_{tingkat}_indo.geojson").read_text(), kunci)


def _utama(g):
    return max(g, key=lambda p: p.area) if g.geom_type == "MultiPolygon" else g


def _memuat(g, pt):
    from django.contrib.gis.geos import GEOSException
    try:
        return g.contains(pt)
    except GEOSException:                          # sebagian poligon berkas ini tidak valid
        return g.buffer(0).contains(pt)


def _di_dalam(tingkat, pt):
    for nama, g, bb in _batas(tingkat):
        if nama and bb[0] <= pt.x <= bb[2] and bb[1] <= pt.y <= bb[3] and _memuat(g, pt):
            return nama, g
    return None, None


def _terdekat(tingkat, pt):
    """(jarak km, NAMA) wilayah bernama yang terdekat; 0 bila titik di dalamnya."""
    d, nama = min((g.distance(pt), nama) for nama, g, _bb in _batas(tingkat) if nama)
    return d * KM_PER_DERAJAT, nama


@lru_cache(maxsize=600)
def _provinsi(kab):
    """Provinsi dari kabupatennya (bukan dari titiknya, yang bisa jauh di laut)."""
    if kab in PEMEKARAN:
        return PEMEKARAN[kab]
    geom = next(g for nama, g, _bb in _batas("kabupaten") if nama == kab)
    nama = _terdekat("provinsi", _utama(geom).centroid)[1]
    return PROVINSI.get(nama) or _judul(nama)


def _sekitar(kota, provinsi, lat, lon):
    from .gempa_lokasi import arah, jarak_km
    d, nama, la, lo = min((jarak_km(lat, lon, la, lo), n, la, lo) for n, la, lo in kota.values())
    if d <= 25:
        return f"Sekitar {nama}, {provinsi}"
    return f"±{round(d)} km arah {arah(la, lo, lat, lon)} dari {nama}, {provinsi}"


def nama_wilayah(lat, lon):
    from django.contrib.gis.geos import Point
    pt = Point(lon, lat)
    kab, geom = _di_dalam("kabupaten", pt)
    jarak = 0.0
    if kab is None:
        jarak, kab = _terdekat("kabupaten", pt)
    if kab in TERTUKAR:
        return _sekitar(TERTUKAR, "Jawa Timur", lat, lon)
    if kab in UTAMA_SAJA and geom is not None and not _memuat(_utama(geom), pt):
        return _sekitar(UTAMA_SAJA, "Lampung", lat, lon)

    prov = _provinsi(kab)
    bagian = [_label_kab(kab), prov]
    if jarak > TOLERANSI_KM:
        return f"±{round(jarak)} km dari " + ", ".join(bagian)
    kec = _di_dalam("kecamatan", pt)[0]
    if kec:
        bagian.insert(0, ("Distrik " if prov.startswith("Papua") else "Kec. ") + _judul(kec))
    return ", ".join(bagian)


def daftar_kabkota():
    """[[label, lat, lon], ...] semua kabupaten/kota Indonesia, mis. 'Kota Makassar, Sulawesi Selatan'.

    Titiknya di dalam poligon terbesar; untuk nama yang tertukar di berkas batas dipakai koordinat kotanya.
    """
    out = []
    for nama, g, _bb in _batas("kabupaten"):
        if not nama:
            continue
        if nama in TERTUKAR:
            _kota, lat, lon = TERTUKAR[nama]
        else:
            p = _utama(g).point_on_surface
            lat, lon = round(p.y, 4), round(p.x, 4)
        out.append([f"{_label_kab(nama)}, {_provinsi(nama)}", lat, lon])
    return sorted(out)
