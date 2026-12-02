"""Metadata stasiun seismik tanggung jawab Stasiun Geofisika Kelas I Jayapura (Lampiran 1 Lapbul Datin).

Sumber: halaman SISMON WRS (settings.SISMON_SLMON_URL), yang menyisipkan seluruh stasiun sebagai GeoJSON
`var datapeta = {...}`; diambil yang uptbmkg == settings.SISMON_UPT. Bila halaman tidak terjangkau,
dipakai salinan terakhir buletin/data/stasiun_seismik_jayapura.json (perbarui dengan
`python manage.py shell -c "from buletin import stasiun; stasiun.simpan_salinan()"`).

Alamat IP dan latensi tidak disimpan/ditampilkan (info jaringan internal dan berubah tiap saat).
Provinsi ditentukan dari koordinat dengan batas 6 provinsi Papua (buletin/sesar.py), karena kolom
provinsi di sumber tidak selalu benar.
"""
import json
import re
import urllib.request
from pathlib import Path

from django.conf import settings

SALINAN = Path(__file__).resolve().parent / "data" / "stasiun_seismik_jayapura.json"
FIELDS = ("net", "sta", "location", "provin", "merkdgtz", "merkbb", "merkac")


def _url():
    return getattr(settings, "SISMON_SLMON_URL", "http://202.90.198.40/sismon-wrs/web/slmon")


def _upt():
    return getattr(settings, "SISMON_UPT", "Stageof-Jayapura")


def parse_slmon(html, upt=None):
    """Daftar stasiun UPT dari HTML halaman slmon: [{net, sta, location, provin, merk*, lat, lon}]."""
    upt = (upt or _upt()).lower()
    i = html.index("var datapeta = ") + len("var datapeta = ")
    data, _ = json.JSONDecoder().raw_decode(html[i:])
    out = []
    for f in data.get("features", []):
        p = f.get("properties") or {}
        if (p.get("uptbmkg") or "").lower() != upt:
            continue
        lon, lat = (float(c) for c in f["geometry"]["coordinates"][:2])
        out.append({**{k: (p.get(k) or "").strip() for k in FIELDS}, "lat": round(lat, 4), "lon": round(lon, 4)})
    return sorted(out, key=lambda s: s["sta"])


def ambil(timeout=30):
    with urllib.request.urlopen(urllib.request.Request(_url(), headers={"User-Agent": "datin-buletin/1.0"}),
                                timeout=timeout) as resp:
        return parse_slmon(resp.read().decode("utf-8", "replace"))


def simpan_salinan():
    rows = ambil()
    SALINAN.parent.mkdir(exist_ok=True)
    SALINAN.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(rows)


def _spasi(teks):
    """'BonggoTimur,Sarmi' → 'Bonggo Timur, Sarmi'; 'PapuaBarat' → 'Papua Barat'."""
    teks = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", teks or "")
    return re.sub(r"\s*,\s*", ", ", teks).strip()


def _alat(teks):
    """'Quantera-Q8-2023-Idirect' → 'Quantera Q8 2023 Idirect'; isian kosong/'xxx' → '–'."""
    t = (teks or "").strip()
    return "–" if not t or t.lower() == "xxx" else t.replace("-", " ")


def _provinsi(rows):
    from django.contrib.gis.geos import Point
    from .sesar import provinces
    prov = provinces()
    for r in rows:
        pt = Point(r["lon"], r["lat"])
        r["provinsi"] = next((nama for nama, g in prov.items() if g.contains(pt)), None) \
            or min(prov.items(), key=lambda it: it[1].distance(pt))[0]


def daftar(warn=None):
    """Baris Lampiran 1 (sudah dirapikan). Sumber langsung SISMON, cadangan salinan berkas."""
    try:
        rows, sumber = ambil(), "langsung"
        if not rows:
            raise ValueError(f"tidak ada stasiun UPT {_upt()}")
    except Exception as exc:                       # noqa: BLE001 — pakai salinan
        rows = json.loads(SALINAN.read_text(encoding="utf-8")) if SALINAN.exists() else []
        sumber = "salinan"
        if warn is not None:
            warn.append(f"Daftar stasiun SISMON tidak terjangkau ({str(exc)[:120]}); dipakai salinan tersimpan "
                        f"({len(rows)} stasiun). Periksa kembali Lampiran 1.")
    try:
        _provinsi(rows)
    except Exception:                              # noqa: BLE001 — provinsi dari sumber
        for r in rows:
            r["provinsi"] = _spasi(r.get("provin"))
    return [{"net": r["net"], "sta": r["sta"], "lokasi": _spasi(r["location"]), "provinsi": r["provinsi"],
             "lat": r["lat"], "lon": r["lon"], "digitizer": _alat(r["merkdgtz"]), "broadband": _alat(r["merkbb"]),
             "akselero": _alat(r["merkac"])} for r in rows], sumber
