"""Impor batas tiga provinsi (shapefile) ke buletin/data/wilayah_buletin_tahunan.geojson.

    python manage.py impor_wilayah_buletin /path/SHP_Papua_3_Provinsi.zip   (atau folder hasil ekstrak)

Dibaca berkas *_Batas_Provinsi.shp (kolom PROVINSI). Geometri disederhanakan (± 200 m) agar ringan
dipakai penyaring kejadian dan peta; koordinat dibulatkan 5 desimal.
"""
import json
import tempfile
import zipfile
from pathlib import Path

from django.contrib.gis.gdal import DataSource
from django.contrib.gis.geos import MultiPolygon
from django.core.management.base import BaseCommand, CommandError

from buletin.wilayah import DATA, PROVINSI

TOLERANSI = 0.002   # derajat


def _round(coords):
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], 5), round(coords[1], 5)]
    return [_round(c) for c in coords]


class Command(BaseCommand):
    help = "Impor batas Papua, Papua Pegunungan, Papua Selatan dari shapefile untuk Buletin Tahunan Gempa."

    def add_arguments(self, parser):
        parser.add_argument("sumber", help="Berkas .zip shapefile atau folder berisi *_Batas_Provinsi.shp")

    def handle(self, sumber, **opts):
        src = Path(sumber)
        if not src.exists():
            raise CommandError(f"Tidak ditemukan: {src}")
        with tempfile.TemporaryDirectory(prefix="wilayah-") as tmp:
            if src.is_file():
                with zipfile.ZipFile(src) as z:
                    z.extractall(tmp)
                src = Path(tmp)
            files = sorted(src.rglob("*_Batas_Provinsi.shp"))
            if not files:
                raise CommandError("Tidak ada berkas *_Batas_Provinsi.shp")
            feats = {}
            for f in files:
                layer = DataSource(str(f))[0]
                for ft in layer:
                    nama = str(ft.get("PROVINSI")).strip()
                    g = ft.geom
                    g.coord_dim = 2
                    geos = g.transform(4326, clone=True).geos if g.srid and g.srid != 4326 else g.geos
                    geos = geos.simplify(TOLERANSI, preserve_topology=True).buffer(0)
                    if geos.geom_type == "Polygon":
                        geos = MultiPolygon(geos)
                    feats[nama] = feats[nama].union(geos) if nama in feats else geos
        missing = [p for p in PROVINSI if p not in feats]
        if missing:
            raise CommandError(f"Provinsi tidak ditemukan: {', '.join(missing)} (ada: {', '.join(feats)})")
        fc = {"type": "FeatureCollection", "name": "wilayah_buletin_tahunan",
              "features": [{"type": "Feature", "properties": {"provinsi": p},
                            "geometry": {**json.loads(feats[p].geojson),
                                         "coordinates": _round(json.loads(feats[p].geojson)["coordinates"])}}
                           for p in PROVINSI]}
        DATA.write_text(json.dumps(fc, separators=(",", ":")), encoding="utf-8")
        n = sum(feats[p].num_coords for p in PROVINSI)
        self.stdout.write(self.style.SUCCESS(f"{DATA.name}: {len(PROVINSI)} provinsi, {n} titik, "
                                             f"{DATA.stat().st_size // 1024} KB"))
