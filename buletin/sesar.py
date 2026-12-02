"""Peta sesar aktif wilayah Papua (lampiran buletin), digambar ulang dari data PuSGeN 2024.

Data sesar dan palung sama dengan yang dipakai peta seismisitas GMT (repository/static/repository/js):
indofaults.js (PuSGeN 2024, Peta Sumber dan Bahaya Gempa Indonesia Tahun 2024) dan subduksi.js.
Batas provinsi: batas_provinsi_papua.js (5 provinsi); Papua Barat Daya dibentuk dari 6 kabupaten/kota
di batas_kabupaten_indo.geojson lalu dipotong dari Papua Barat.

Segmen yang berada di/dekat (≤ BUFFER_DEG) keenam provinsi diberi nomor dan masuk tabel; segmen lain
di dalam bingkai digambar abu-abu sebagai konteks. Petanya tidak bergantung bulan, jadi PNG di-cache
menurut isi data + skrip (MEDIA_ROOT/gmt_cache).
"""
import functools
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.gis.geos import GEOSGeometry, LineString

JS = Path(settings.BASE_DIR) / "repository" / "static" / "repository" / "js"
SCRIPT = Path(settings.BASE_DIR) / "scripts" / "gmt" / "fault_map.py"
REGION = [129.2, 141.4, -9.4, 1.1]            # W, E, S, N
GIGI_SIMPLIFY = 0.015                        # derajat; sama dengan GMT_SIMPLIFY di scripts/geodata/pusgen_faults_js.py
BUFFER_DEG = 0.25                            # ± 28 km dari garis pantai/batas provinsi
PBD_KAB = {"KOTA SORONG", "SORONG", "SORONG SELATAN", "RAJA AMPAT", "TAMBRAUW", "MAYBRAT"}
PROVINSI = ["Papua", "Papua Pegunungan", "Papua Selatan", "Papua Tengah", "Papua Barat", "Papua Barat Daya"]
# Posisi label nama provinsi yang tidak tertimpa garis sesar (lon, lat); lainnya: titik di dalam poligon.
LABEL_PROVINSI = {"Papua Barat Daya": (131.55, -2.1), "Papua Pegunungan": (139.15, -3.8)}
TIPE = {"naik": "Sesar naik", "turun": "Sesar turun", "geser": "Sesar geser"}
SUMBER = "PuSGeN 2024, Peta Sumber dan Bahaya Gempa Indonesia Tahun 2024"


def _load(name):
    text = (JS / name).read_text()
    if not name.endswith((".json", ".geojson")):
        text = text[text.index("=") + 1:].strip().rstrip(";")
    data = json.loads(text)
    return data if isinstance(data, list) else [data]


def _geom(g):
    """GEOS dari GeoJSON, disederhanakan (± 300 m) dan dirapikan agar union/difference tidak gagal."""
    return GEOSGeometry(json.dumps(g)).simplify(0.003, preserve_topology=True).buffer(0)


@functools.lru_cache(maxsize=1)
def provinces():
    """{nama: GEOS (Multi)Polygon} untuk keenam provinsi (cache per proses; berkas batas jarang berubah)."""
    out = {f["properties"]["WADMPR"]: _geom(f["geometry"])
           for fc in _load("batas_provinsi_papua.js") for f in fc["features"]}
    kab = [_geom(f["geometry"]) for fc in _load("batas_kabupaten_indo.geojson") for f in fc["features"]
           if (f["properties"].get("KAB_KOTA") or "").upper() in PBD_KAB]
    if kab:
        pbd = kab[0]
        for g in kab[1:]:
            pbd = pbd.union(g)
        out["Papua Barat Daya"] = pbd
        if "Papua Barat" in out:
            out["Papua Barat"] = out["Papua Barat"].difference(pbd.buffer(0.001))
    return out


def _nama(text):
    return (text or "").replace("Thurst", "Thrust").strip()


def build_data():
    """(cfg untuk skrip GMT, baris tabel) — tabel: [no, sesar, segmen, tipe, mmax, slip, panjang].

    Hasil di-cache per proses selama berkas data tidak berubah (union batas provinsi ± 15 detik).
    """
    names = ("indofaults.js", "subduksi.js", "batas_provinsi_papua.js", "batas_kabupaten_indo.geojson")
    return _build_data(tuple((JS / n).stat().st_mtime for n in names))


@functools.lru_cache(maxsize=1)
def _build_data(_mtimes):
    prov = provinces()
    papua = None
    for g in prov.values():
        papua = g if papua is None else papua.union(g)
    near = papua.buffer(BUFFER_DEG)
    w, e, s, n = REGION
    frame = GEOSGeometry(f"POLYGON(({w} {s},{e} {s},{e} {n},{w} {n},{w} {s}))")
    picked, context = [], []
    for fc in _load("indofaults.js"):
        for f in fc["features"]:
            g = f["geometry"]
            lines = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
            for coords in lines:
                if len(coords) < 2:
                    continue
                ls = LineString(coords)
                if not ls.intersects(frame):
                    continue
                (picked if ls.intersects(near) else context).append((ls, f["properties"]))
    # Nomor urut dari barat laut ke tenggara supaya mudah dicari di peta.
    picked.sort(key=lambda it: (-round(it[0].centroid.y, 0), it[0].centroid.x))
    faults, rows = [], []
    for i, (ls, p) in enumerate(picked, 1):
        mid = ls.interpolate_normalized(0.5)
        # "gigi": sisi hanging wall sudah di KIRI arah garis (pusgen_faults_js.py); sesar yang berimpit
        # palung ("palung") tidak diberi gigi agar tidak dobel dengan gigi palung.
        gigi = bool(p.get("gigi")) and not p.get("palung") and p.get("tipe") in ("naik", "turun")
        line = ls.simplify(GIGI_SIMPLIFY, preserve_topology=False) if gigi else ls
        faults.append({"coords": [list(c) for c in line.coords], "tipe": p.get("tipe"), "gigi": gigi, "no": i,
                       "label": [round(mid.x, 4), round(mid.y, 4)]})
        rows.append([i, _nama(p.get("nama")), _nama(p.get("segmen")), TIPE.get(p.get("tipe"), p.get("tipe") or "–"),
                     p.get("mmax"), p.get("sliprate"), p.get("panjang_km")])
    for ls, p in context:
        faults.append({"coords": [list(c) for c in ls.coords], "tipe": "konteks", "gigi": False, "no": None,
                       "label": None})
    prov_cfg = []
    for nama in PROVINSI:
        g = prov.get(nama)
        if g is None:
            continue
        polys = [g] if g.geom_type == "Polygon" else list(g)
        rings = [[list(c) for c in poly.exterior_ring.coords] for poly in polys if poly.area > 0.002]
        pt = max(polys, key=lambda p: p.area).point_on_surface
        label = LABEL_PROVINSI.get(nama, (round(pt.x, 3), round(pt.y, 3)))
        prov_cfg.append({"nama": nama, "rings": rings, "label": list(label)})
    cfg = {
        "title": "PETA SESAR AKTIF WILAYAH PAPUA",
        "subtitle": "Papua, Papua Pegunungan, Papua Selatan, Papua Tengah, Papua Barat, Papua Barat Daya",
        "region": REGION, "faults": faults, "provinces": prov_cfg,
        "subduction": str(JS / "subduksi.js"),
        "source_label": f"Data sesar: {SUMBER}. Digambar ulang oleh Stasiun Geofisika Kelas I Jayapura.",
    }
    return cfg, rows


def render_png(timeout=240):
    """PNG peta sesar (cache). Mengembalikan (Path, rows); RuntimeError bila PyGMT gagal."""
    cfg, rows = build_data()
    payload = json.dumps(cfg, sort_keys=True)
    key = hashlib.sha1((payload + SCRIPT.read_text()).encode()).hexdigest()[:20]
    cache_dir = Path(settings.MEDIA_ROOT) / "gmt_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    out = cache_dir / f"sesar_papua_{key}.png"
    if out.exists():
        return out, rows
    with tempfile.TemporaryDirectory(prefix="gmt_sesar_") as tmp:
        inp = Path(tmp) / "input.json"
        inp.write_text(payload)
        part = cache_dir / f"sesar_papua_{key}.{os.getpid()}.part.png"
        try:
            proc = subprocess.run([settings.PYGMT_PYTHON, str(SCRIPT), str(inp), str(part)], cwd=tmp,
                                  capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            part.unlink(missing_ok=True)
            raise RuntimeError(f"Peta sesar gagal: {exc}") from exc
        if proc.returncode != 0 or not part.exists():
            part.unlink(missing_ok=True)
            raise RuntimeError(f"Peta sesar gagal (kode {proc.returncode}): {proc.stderr[-1500:]}")
        part.replace(out)
    return out, rows
