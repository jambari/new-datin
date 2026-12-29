"""Wilayah Buletin Tahunan Gempa: tiga provinsi (Papua, Papua Pegunungan, Papua Selatan) beserta lautnya,
ditambah wilayah Papua Nugini (PNG) di sekitar perbatasan.

Batas darat: shapefile batas provinsi (SHP_Papua_3_Provinsi), disederhanakan dan disimpan di
buletin/data/wilayah_buletin_tahunan.geojson oleh `manage.py impor_wilayah_buletin <zip|folder>`.

Pembagian kejadian (lihat `Pembagi.bagi`):
  1. Episenter di dalam salah satu dari tiga provinsi → provinsi itu (darat).
  2. Episenter di sisi PNG garis batas RI–PNG, sampai bujur PNG_BUJUR_TIMUR (tepi timur peta buletin) →
     "Papua Nugini": darat bila di daratan PNG (data/png_darat.geojson, GMT DCW), laut bila ≤ `laut_km`
     dari pantai PNG. Lebih ke timur → tidak masuk.
  3. Episenter di daratan tetangga (Papua Tengah, Papua Barat, Papua Barat Daya; batas dari
     batas_provinsi_papua.js lewat buletin.sesar) → tidak masuk.
  4. Selain itu dianggap di laut: masuk bila jarak ke garis pantai tiga provinsi ≤ `laut_km` dan
     tidak lebih dekat ke daratan provinsi tetangga (laut dibagi menurut daratan terdekat, mis. di
     Teluk Cenderawasih). Kejadian laut dicatat pada provinsi terdekat.
"""
import functools
import json
from pathlib import Path

from django.contrib.gis.gdal import CoordTransform, SpatialReference
from django.contrib.gis.geos import GEOSGeometry, Point, Polygon
from django.contrib.gis.geos.prepared import PreparedGeometry  # noqa: F401  (tipe hasil .prepared)

DATA = Path(__file__).resolve().parent / "data" / "wilayah_buletin_tahunan.geojson"
PNG_DATA = Path(__file__).resolve().parent / "data" / "png_darat.geojson"
PNG = "Papua Nugini"
PNG_BUJUR_TIMUR = 142.6          # sama dengan tepi timur peta buletin (tahunan.PETA_REGION)
PNG_BORDER = Path(__file__).resolve().parents[1] / "repository" / "static" / "repository" / "js" / "batasinapng.js"
PROVINSI = ["Papua", "Papua Pegunungan", "Papua Selatan"]
WILAYAH = PROVINSI + [PNG]       # urutan baris tabel per wilayah
TETANGGA = ["Papua Tengah", "Papua Barat", "Papua Barat Daya"]
LAUT_KM_PILIHAN = [50, 100, 150, 200]
LAUT_KM_BAWAAN = 100
# Proyeksi jarak sama (azimuthal equidistant) di tengah Tanah Papua: galat jarak < 1 % di wilayah buletin.
AEQD = "+proj=aeqd +lat_0=-4 +lon_0=138 +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs"
LAUT = "Laut"


def _proj():
    return CoordTransform(SpatialReference(4326), SpatialReference(AEQD))


def _to_m(geom):
    g = geom.clone()
    if g.srid is None:
        g.srid = 4326
    g.transform(_proj())
    return g


def _png_side():
    """Poligon di timur garis batas RI–PNG (darat dan laut PNG), ditutup jauh ke timur."""
    text = PNG_BORDER.read_text()
    data = json.loads(text[text.index("=") + 1:].strip().rstrip(";"))
    line = max((f["geometry"]["coordinates"] for fc in (data if isinstance(data, list) else [data])
                for f in fc["features"] if f["geometry"]["type"] == "LineString"), key=len)
    north, south = line[0], line[-1]
    if north[1] < south[1]:
        line = line[::-1]
        north, south = south, north
    ring = [(north[0], 3.0)] + [tuple(p[:2]) for p in line] + [(south[0], -12.0), (160.0, -12.0), (160.0, 3.0),
                                                                (north[0], 3.0)]
    return Polygon(ring, srid=4326).buffer(0)


def load_provinsi():
    """{nama: GEOS MultiPolygon (EPSG:4326)} dari berkas data; KeyError/OSError bila belum diimpor."""
    fc = json.loads(DATA.read_text(encoding="utf-8"))
    out = {}
    for f in fc["features"]:
        g = GEOSGeometry(json.dumps(f["geometry"]), srid=4326)
        out[f["properties"]["provinsi"]] = g
    missing = [p for p in PROVINSI if p not in out]
    if missing:
        raise KeyError(f"Batas provinsi belum lengkap di {DATA.name}: {', '.join(missing)}")
    return out


def geojson_provinsi():
    """FeatureCollection batas tiga provinsi (untuk peta GMT/Leaflet)."""
    return json.loads(DATA.read_text(encoding="utf-8"))


class Pembagi:
    """Penguji cepat: dibuat sekali, dipakai untuk ribuan kejadian."""

    def __init__(self, laut_km=LAUT_KM_BAWAAN):
        from . import sesar
        self.laut_m = float(laut_km) * 1000.0
        prov = load_provinsi()
        self.prov = [(nama, prov[nama].prepared, _to_m(prov[nama])) for nama in PROVINSI]
        tetangga = sesar.provinces()
        others = [tetangga[n] for n in TETANGGA if n in tetangga]
        self.other_land = [g.prepared for g in others]
        self.other_land_m = [_to_m(g) for g in others]
        self.png = _png_side().prepared
        png_land = GEOSGeometry(json.dumps(json.loads(PNG_DATA.read_text(encoding="utf-8"))["features"][0]["geometry"]),
                                srid=4326)
        self.png_land = png_land.prepared
        self.png_land_m = _to_m(png_land)
        self.ct = _proj()
        bbox = None
        for _n, _p, g in self.prov:
            bbox = g.envelope if bbox is None else bbox.union(g.envelope)
        self.near_m = bbox.buffer(self.laut_m + 1000.0).envelope   # saringan awal murah

    def bagi(self, lat, lon):
        """(provinsi, 'darat'|'laut') atau None bila di luar wilayah buletin."""
        try:
            pt = Point(float(lon), float(lat), srid=4326)
        except (TypeError, ValueError):
            return None
        for nama, prep, _g in self.prov:
            if prep.contains(pt):
                return nama, "darat"
        if self.png.contains(pt) or self.png_land.contains(pt):
            if pt.x > PNG_BUJUR_TIMUR:
                return None
            if self.png_land.contains(pt):
                return PNG, "darat"
            pm = pt.clone()
            pm.transform(self.ct)
            return (PNG, "laut") if self.png_land_m.distance(pm) <= self.laut_m else None
        if any(p.contains(pt) for p in self.other_land):
            return None
        pm = pt.clone()
        pm.transform(self.ct)
        if not self.near_m.contains(pm):
            return None
        dists = [(g.distance(pm), nama) for nama, _p, g in self.prov]
        d, nama = min(dists)
        if d > self.laut_m:
            return None
        if any(g.distance(pm) < d for g in self.other_land_m):
            return None
        return nama, "laut"


@functools.lru_cache(maxsize=4)
def pembagi(laut_km=LAUT_KM_BAWAAN):
    return Pembagi(laut_km)


def saring(events, laut_km=LAUT_KM_BAWAAN, lat="latitude", lon="longitude"):
    """Kejadian di wilayah buletin; tiap dict diberi 'provinsi' (salah satu WILAYAH) dan 'zona' ('darat'/'laut')."""
    p = pembagi(laut_km)
    out = []
    for e in events:
        hasil = p.bagi(e[lat], e[lon])
        if hasil:
            out.append({**e, "provinsi": hasil[0], "zona": hasil[1]})
    return out
