"""Buletin Tahunan Terbit dan Terbenam Matahari: Word + PDF untuk ibu kota kabupaten/kota di enam provinsi Papua.

Lokasi: titik ibu kota pada tabel katalog_cities (gempa.City), dipilih lewat LOKASI (nama baris → nama kabupaten/kota,
provinsi), jadi koordinat yang disunting di admin langsung terpakai. Waktu dihitung dengan Skyfield (efemeris DE421,
berkas yang sama dengan almanac fill_sunmoon): terbit/terbenam = tepi atas piringan Matahari di horizon, refraksi 34′
(definisi USNO, sama dengan kalkulator surya NOAA; selisih hasil dengan rumus NOAA hanya beberapa detik).

Berkas di PRIVATE_MEDIA_ROOT/buletin_terbit/<tahun>/: status.json, data.json, img/, buletin-terbit.docx/.pdf.
Nomor halaman Daftar Isi diisi dari cetak pertama (dua kali cetak, seperti Buletin Tahunan Gempa).
"""
import datetime
import logging
import subprocess
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from . import builder
from .tahunan import BULAN, REDAKSI_BAWAAN, docx_to_pdf

logger = logging.getLogger(__name__)

KIND = "buletin_terbit"
DOCX_NAME = "buletin-terbit.docx"
PDF_NAME = "buletin-terbit.pdf"
TAHUN_AWAL = 2020
TAHUN_DEPAN = 3                       # tahun mendatang yang boleh disiapkan (tabel biasa terbit sebelum tahunnya)
WIT = datetime.timezone(datetime.timedelta(hours=9))
EPHEMERIS = Path(settings.BASE_DIR) / "de421.bsp"
LOGO = Path(__file__).resolve().parent / "static" / "buletin" / "img" / "logo-bmkg.png"
NAVY = "1F3864"
FORMAT = {"menit": "Jam:menit (dibulatkan ke menit terdekat)", "detik": "Jam:menit:detik"}
SEMESTER = [(1, 6), (7, 12)]

PROVINSI = ["Papua", "Papua Pegunungan", "Papua Selatan", "Papua Tengah", "Papua Barat", "Papua Barat Daya"]
# nama baris katalog_cities → (kabupaten/kota, provinsi); urutan dalam provinsi = urutan di buletin
LOKASI = [
    ("KOTA-JAYAPURA-PAPUA", "Kota Jayapura", "Papua"),
    ("KAB-JAYAPURA-PAPUA", "Kabupaten Jayapura", "Papua"),
    ("KEEROM-PAPUA", "Kabupaten Keerom", "Papua"),
    ("SARMI-PAPUA", "Kabupaten Sarmi", "Papua"),
    ("MAMBERAMORAYA-PAPUA", "Kabupaten Mamberamo Raya", "Papua"),
    ("SERUI-PAPUA", "Kabupaten Kepulauan Yapen", "Papua"),
    ("WAROPEN-PAPUA", "Kabupaten Waropen", "Papua"),
    ("BIAK-PAPUA", "Kabupaten Biak Numfor", "Papua"),
    ("SUPIORI-PAPUA", "Kabupaten Supiori", "Papua"),
    ("WAMENA-PAPUAPEGNGN", "Kabupaten Jayawijaya", "Papua Pegunungan"),
    ("LANNYJAYA-PAPUAPEGNGN", "Kabupaten Lanny Jaya", "Papua Pegunungan"),
    ("KOBAGMA-PAPUAPEGNGN", "Kabupaten Mamberamo Tengah", "Papua Pegunungan"),
    ("NDUGA-PAPUAPEGNGN", "Kabupaten Nduga", "Papua Pegunungan"),
    ("OKSIBIL-PAPUAPEGNGN", "Kabupaten Pegunungan Bintang", "Papua Pegunungan"),
    ("TOLIKARA-PAPUAPEGNGN", "Kabupaten Tolikara", "Papua Pegunungan"),
    ("YAHUKIMO-PAPUAPEGNGN", "Kabupaten Yahukimo", "Papua Pegunungan"),
    ("YALIMO-PAPUAPEGNGN", "Kabupaten Yalimo", "Papua Pegunungan"),
    ("MERAUKE-PAPUA SELATAN", "Kabupaten Merauke", "Papua Selatan"),
    ("BOVENDIGOEL-PAPUASEL", "Kabupaten Boven Digoel", "Papua Selatan"),
    ("MAPPI-PAPUASEL", "Kabupaten Mappi", "Papua Selatan"),
    ("ASMAT-PAPUASEL", "Kabupaten Asmat", "Papua Selatan"),
    ("NABIRE-PAPUATENGAH", "Kabupaten Nabire", "Papua Tengah"),
    ("TIMIKA-PAPUATENGAH", "Kabupaten Mimika", "Papua Tengah"),
    ("ENAROTALI-PAPUATENGAH", "Kabupaten Paniai", "Papua Tengah"),
    ("DEIYAI-PAPUATENGAH", "Kabupaten Deiyai", "Papua Tengah"),
    ("DOGIYAI-PAPUA TENGAH", "Kabupaten Dogiyai", "Papua Tengah"),
    ("INTANJAYA-PAPUATENGAH", "Kabupaten Intan Jaya", "Papua Tengah"),
    ("PUNCAK-PAPUATENGAH", "Kabupaten Puncak", "Papua Tengah"),
    ("PUNCAKJAYA-PAPUATENGAH", "Kabupaten Puncak Jaya", "Papua Tengah"),
    ("MANOKWARI-PAPUABRT", "Kabupaten Manokwari", "Papua Barat"),
    ("RANSIKI-PAPUABRT", "Kabupaten Manokwari Selatan", "Papua Barat"),
    ("PEG-ARFAK-PAPUABRT", "Kabupaten Pegunungan Arfak", "Papua Barat"),
    ("TELUKWONDAMA-PAPUABRT", "Kabupaten Teluk Wondama", "Papua Barat"),
    ("TELUKBINTUNI-PAPUABRT", "Kabupaten Teluk Bintuni", "Papua Barat"),
    ("FAKFAK-PAPUABRT", "Kabupaten Fakfak", "Papua Barat"),
    ("KAIMANA-PAPUABRT", "Kabupaten Kaimana", "Papua Barat"),
    ("KOTA-SORONG-PAPUABRTDY", "Kota Sorong", "Papua Barat Daya"),
    ("KAB-SORONG-PAPUABRTDY", "Kabupaten Sorong", "Papua Barat Daya"),
    ("TEMINABUAN-PAPUABRTDY", "Kabupaten Sorong Selatan", "Papua Barat Daya"),
    ("RAJAAMPAT-PAPUABRTDY", "Kabupaten Raja Ampat", "Papua Barat Daya"),
    ("TAMBRAUW-PAPUABRTDY", "Kabupaten Tambrauw", "Papua Barat Daya"),
    ("MAYBRAT-PAPUABRTDY", "Kabupaten Maybrat", "Papua Barat Daya"),
]
BATAS = (-10.0, 0.5, 129.5, 141.5)      # S, N, W, E: koordinat di luar kotak ini dianggap salah isi


# --------------------------------------------------------------------- edisi
def edisi_dir(year):
    return Path(settings.PRIVATE_MEDIA_ROOT) / KIND / f"{year:04d}"


def valid(year):
    return TAHUN_AWAL <= year <= datetime.date.today().year + TAHUN_DEPAN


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
def tanggal_id(d):
    return f"{d.day} {BULAN[d.month]} {d.year}"


def dms(v, pos, neg):
    """-2.562715 → 2°33'45,8" LS."""
    a = abs(v)
    deg = int(a)
    mnt = int((a - deg) * 60)
    det = round(((a - deg) * 60 - mnt) * 60, 1)
    if det >= 60:
        det, mnt = 0.0, mnt + 1
    if mnt >= 60:
        mnt, deg = 0, deg + 1
    return f"{deg}°{mnt:02d}'{det:04.1f}\" {pos if v >= 0 else neg}".replace(".", ",")


def jam(detik, fmt="menit"):
    """Detik sejak 00:00 WIT → '05:32' (dibulatkan ke menit terdekat) atau '05:32:17'."""
    if detik is None:
        return "–"
    if fmt == "detik":
        s = int(detik + 0.5)                    # setengah ke atas (round() Python membulatkan ke genap)
        return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"
    m = int(detik / 60 + 0.5)
    return f"{m // 60:02d}:{m % 60:02d}"


def durasi(detik):
    m = int(detik / 60 + 0.5)
    return f"{m // 60} jam {m % 60} menit"


# --------------------------------------------------------------------- data
def lokasi(warn=None):
    """[{'nama', 'provinsi', 'lat', 'lon', 'no'}] dari katalog_cities sesuai LOKASI; baris yang hilang atau
    koordinatnya di luar Papua dilewati dengan catatan di warn."""
    from gempa.models import City
    warn = warn if warn is not None else []
    rows = {c.name: c for c in City.objects.filter(name__in=[k for k, _n, _p in LOKASI])}
    out, dipakai = [], {}
    for key, nama, prov in LOKASI:
        c = rows.get(key)
        if c is None:
            warn.append(f"{nama}: titik '{key}' tidak ada di tabel kota (katalog_cities), dilewati.")
            continue
        lat, lon = float(c.latitude), float(c.longitude)
        s, n, w, e = BATAS
        if not (s <= lat <= n and w <= lon <= e):
            warn.append(f"{nama}: koordinat {lat}, {lon} di luar wilayah Papua, dilewati; perbaiki di tabel kota.")
            continue
        for kunci, lain in dipakai.items():
            if kunci[0] == round(lat, 5) or kunci[1] == round(lon, 5):
                warn.append(f"{nama}: {'lintang' if kunci[0] == round(lat, 5) else 'bujur'} sama persis dengan "
                            f"{lain}; periksa koordinatnya di tabel kota.")
        dipakai[(round(lat, 5), round(lon, 5))] = nama
        out.append({"nama": nama, "provinsi": prov, "lat": lat, "lon": lon, "city_id": c.pk})
    for i, x in enumerate(out, 1):
        x["no"] = i
    return out


def hitung(year, lok):
    """Tambahkan x['terbit'], x['terbenam'] (detik sejak 00:00 WIT, satu nilai per hari; None bila tidak ada)."""
    from skyfield import almanac
    from skyfield.api import load, wgs84
    ts = load.timescale()
    eph = load(str(EPHEMERIS))
    earth, sun = eph["earth"], eph["sun"]
    awal = datetime.date(year, 1, 1)
    hari = (datetime.date(year + 1, 1, 1) - awal).days
    t0 = ts.from_datetime(datetime.datetime(year, 1, 1, tzinfo=WIT))
    t1 = ts.from_datetime(datetime.datetime(year + 1, 1, 1, tzinfo=WIT))
    for x in lok:
        obs = earth + wgs84.latlon(x["lat"], x["lon"])
        for key, finder in (("terbit", almanac.find_risings), ("terbenam", almanac.find_settings)):
            vals = [None] * hari
            times, ok = finder(obs, sun, t0, t1)
            for t, good in zip(times, ok):
                if not good:
                    continue
                w = t.utc_datetime().astimezone(WIT)
                i = (w.date() - awal).days
                if 0 <= i < hari and vals[i] is None:
                    vals[i] = w.hour * 3600 + w.minute * 60 + w.second + w.microsecond / 1e6
            x[key] = vals
    return lok


def ringkasan(year, x):
    """Terbit/terbenam paling awal dan paling lambat, siang terpanjang dan terpendek."""
    awal = datetime.date(year, 1, 1)

    def tgl(i):
        d = awal + datetime.timedelta(days=i)
        return f"{d.day} {BULAN[d.month]}"

    out = {}
    for key in ("terbit", "terbenam"):
        idx = [i for i, v in enumerate(x[key]) if v is not None]
        # menit yang sama bisa berlangsung beberapa hari; tanggal pertama dari nilai detik terkecil/terbesar
        lo = min(idx, key=lambda i: x[key][i])
        hi = max(idx, key=lambda i: x[key][i])
        out[key] = {"awal": (x[key][lo], tgl(lo)), "lambat": (x[key][hi], tgl(hi))}
    siang = [(b - a, i) for i, (a, b) in enumerate(zip(x["terbit"], x["terbenam"])) if a is not None and b is not None]
    out["siang_max"] = (max(siang)[0], tgl(max(siang)[1]))
    out["siang_min"] = (min(siang)[0], tgl(min(siang)[1]))
    return out


def koma(v, digits=1):
    return f"{v:.{digits}f}".replace("-", "−").replace(".", ",")


def desimal(v, digits=6):
    return f"{v:.{digits}f}".replace("-", "−").replace(".", ",")


def waktu_teks(iso, pendek=False, detik=False):
    """'2027-02-07T00:56:07+09:00' → '7 Februari 2027 pukul 00.56 WIT' atau (pendek) '7 Feb 00.56'."""
    w = datetime.datetime.fromisoformat(iso).astimezone(WIT)
    jm = w.strftime("%H.%M.%S" if detik else "%H.%M")
    if pendek:
        return f"{w.day} {BULAN[w.month][:3]} {jm}"
    return f"{w.day} {BULAN[w.month]} {w.year} pukul {jm} WIT"


MUSIM = ["Ekuinoks Maret", "Solstis Juni", "Ekuinoks September", "Solstis Desember"]
MUSIM_KET = ["Matahari tepat di atas khatulistiwa, bergerak ke utara",
             "Matahari di titik paling utara (23,4° LU); siang terpendek di belahan selatan",
             "Matahari tepat di atas khatulistiwa, bergerak ke selatan",
             "Matahari di titik paling selatan (23,4° LS); siang terpanjang di belahan selatan"]


def hari_tanpa_bayangan(year, lok):
    """Per lokasi: dua hari Matahari berkulminasi paling dekat ke zenit (deklinasi = lintang), jam kulminasi dan
    tinggi Matahari saat itu. Kosong untuk titik di luar sabuk 23,4° LU–LS (tidak terjadi di Papua)."""
    from skyfield import almanac
    from skyfield.api import wgs84
    from utilitas.langit import _eph
    ts, eph = _eph()
    t0 = ts.from_datetime(datetime.datetime(year, 1, 1, tzinfo=WIT))
    t1 = ts.from_datetime(datetime.datetime(year + 1, 1, 1, tzinfo=WIT))
    for x in lok:
        obs = eph["earth"] + wgs84.latlon(x["lat"], x["lon"])
        t = almanac.find_transits(obs, eph["sun"], t0, t1)
        alt = obs.at(t).observe(eph["sun"]).apparent().altaz()[0].degrees
        hasil = []
        tengah = datetime.date(year, 7, 1)
        for paruh in (True, False):
            idx = [i for i, ti in enumerate(t) if (ti.utc_datetime().astimezone(WIT).date() < tengah) == paruh]
            if not idx:
                continue
            i = max(idx, key=lambda j: alt[j])
            if alt[i] < 89.0:
                continue
            hasil.append({"waktu": t[i].utc_datetime().astimezone(WIT).isoformat(), "tinggi": round(float(alt[i]), 2)})
        x["htb"] = hasil
    return lok


def peristiwa(year, lok):
    """Ekuinoks/solstis, fase Bulan, gerhana (keadaan lokal tiap lokasi), hisab hilal tiap ijtimak per lokasi."""
    from skyfield import almanac
    from utilitas import langit
    ts, eph = langit._eph()
    t0 = ts.from_datetime(datetime.datetime(year, 1, 1, tzinfo=WIT))
    t1 = ts.from_datetime(datetime.datetime(year + 1, 1, 1, tzinfo=WIT))
    t, kode = almanac.find_discrete(t0, t1, almanac.seasons(eph))
    musim = [{"nama": MUSIM[int(k)], "ket": MUSIM_KET[int(k)],
              "waktu": ti.utc_datetime().astimezone(WIT).isoformat()} for ti, k in zip(t, kode)]
    fase = [{"waktu": w.isoformat(), "kode": k, "nama": langit.FASE[k]} for w, k in langit.fase_utama(t0, t1)]
    gerhana = langit.gerhana_lokasi(year, lok)
    hilal = []
    for f in fase:
        if f["kode"] != 0:
            continue
        w = datetime.datetime.fromisoformat(f["waktu"])
        per = [langit.hilal_lokasi(w, x) for x in lok]
        ada = next((h for h in per if h), None)
        if ada:
            hilal.append({"ijtimak": f["waktu"], "bulan_hijriah": ada["bulan_hijriah"], "lokasi": per})
    _urut_hijriah(hilal)
    return {"musim": musim, "fase": fase, "gerhana": gerhana, "hilal": hilal}


def _urut_hijriah(hilal):
    """Nama bulan Hijriah berurutan untuk tiap ijtimak. Kalender aritmetika bisa meleset 1–2 hari di sekitar
    ijtimak (nama bulan dobel/terlewat); dipakai pergeseran yang disepakati mayoritas ijtimak."""
    from collections import Counter
    from utilitas.langit import HIJRIAH
    indeks = []
    for i, h in enumerate(hilal):
        nama, th = h["bulan_hijriah"].rsplit(" ", 2)[0], int(h["bulan_hijriah"].split()[-2])
        indeks.append(th * 12 + HIJRIAH.index(nama) - 1 - i)
    if not indeks:
        return
    dasar = Counter(indeks).most_common(1)[0][0]
    for i, h in enumerate(hilal):
        n = dasar + i
        h["bulan_hijriah"] = f"{HIJRIAH[n % 12 + 1]} {n // 12} H"


def collect(year, warn):
    lok = hitung(year, lokasi(warn))
    hari_tanpa_bayangan(year, lok)
    return {"year": year, "lokasi": lok, "n": len(lok), "peristiwa": peristiwa(year, lok),
            "provinsi": [p for p in PROVINSI if any(x["provinsi"] == p for x in lok)]}


# --------------------------------------------------------------------- gambar
def peta(lok, path, warn):
    """Peta lokasi bernomor (sama dengan nomor di Tabel 1). Tanpa peta dasar OSM bila tile tidak bisa diambil."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    s, n, w, e = -9.4, 0.6, 129.6, 141.4
    try:
        from reporting.osm import ATTRIBUTION, StaticMap
        smap = StaticMap(s, n, w, e, zoom=6)
    except Exception as exc:                     # noqa: BLE001 — jaringan/tile; peta tetap dibuat
        logger.warning("Buletin terbit: peta dasar OSM gagal: %s", exc)
        warn.append("Peta dasar OpenStreetMap tidak bisa diambil; peta lokasi dibuat tanpa latar.")
        smap = None
    if smap is not None:
        fig, ax = plt.subplots(figsize=(6.6, 6.6 * smap.height / smap.width))
        ax.imshow(smap.image, extent=(0, smap.width, smap.height, 0))
        xy = [smap.project(x["lat"], x["lon"]) for x in lok]
        ax.set_xlim(0, smap.width)
        ax.set_ylim(smap.height, 0)
        ax.text(0.995, 0.005, ATTRIBUTION, transform=ax.transAxes, fontsize=5.5, ha="right", va="bottom",
                bbox=dict(boxstyle="square,pad=.15", fc="white", ec="none", alpha=.7))
    else:
        fig, ax = plt.subplots(figsize=(6.6, 5.6))
        xy = [(x["lon"], x["lat"]) for x in lok]
        ax.set_xlim(w, e)
        ax.set_ylim(s, n)
        ax.set_facecolor("#eaf2fb")
    for x, (px, py) in zip(lok, xy):
        ax.plot(px, py, "o", ms=4.5, mfc="#c0392b", mec="white", mew=.7)
        ax.annotate(str(x["no"]), (px, py), xytext=(3, 2), textcoords="offset points", fontsize=6.5,
                    fontweight="bold", color="#1F3864",
                    bbox=dict(boxstyle="round,pad=.08", fc="white", ec="none", alpha=.75))
    ax.set_xticks([])
    ax.set_yticks([])
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def grafik(year, lok, path):
    """Waktu terbit dan terbenam sepanjang tahun untuk lokasi paling utara dan paling selatan."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    pilih = [max(lok, key=lambda x: x["lat"]), min(lok, key=lambda x: x["lat"])]
    hari = [datetime.date(year, 1, 1) + datetime.timedelta(days=i) for i in range(len(lok[0]["terbit"]))]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.2, 2.7))
    warna = ["#1f77b4", "#d35400"]
    for x, c in zip(pilih, warna):
        for ax, key in ((a1, "terbit"), (a2, "terbenam")):
            ax.plot(hari, [v / 3600 if v is not None else None for v in x[key]], color=c, lw=1.4,
                    label=x["nama"].replace("Kabupaten ", "Kab. "))
    for ax, judul in ((a1, "Terbit"), (a2, "Terbenam")):
        ax.set_title(f"Waktu {judul.lower()} (WIT)", fontsize=8.5)
        ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 3, 5, 7, 9, 11]))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%m"))
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{int(v):02d}:{int(round(v % 1 * 60)):02d}"))
        ax.tick_params(labelsize=7)
        ax.grid(alpha=.3)
        ax.set_xlabel("Bulan", fontsize=7)
    a1.legend(fontsize=6.5, loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return [x["nama"] for x in pilih]


# --------------------------------------------------------------------- Word
def _w(tag):
    from docx.oxml.ns import qn
    return qn(tag)


def _shade(cell, fill):
    from docx.oxml import OxmlElement
    tcpr = cell._tc.get_or_add_tcPr()
    for e in tcpr.findall(_w("w:shd")):
        tcpr.remove(e)
    shd = OxmlElement("w:shd")
    shd.set(_w("w:val"), "clear")
    shd.set(_w("w:color"), "auto")
    shd.set(_w("w:fill"), fill)
    tcpr.append(shd)


def _borders(table, color="8EA9DB", sz=4, inside=True):
    from docx.oxml import OxmlElement
    tblpr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right") + (("insideH", "insideV") if inside else ()):
        e = OxmlElement(f"w:{side}")
        e.set(_w("w:val"), "single")
        e.set(_w("w:sz"), str(sz))
        e.set(_w("w:color"), color)
        b.append(e)
    for e in tblpr.findall(_w("w:tblBorders")):
        tblpr.remove(e)
    tblpr.append(b)


def _no_borders(table):
    from docx.oxml import OxmlElement
    tblpr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{side}")
        e.set(_w("w:val"), "nil")
        b.append(e)
    for e in tblpr.findall(_w("w:tblBorders")):
        tblpr.remove(e)
    tblpr.append(b)


def _dotted_bottom(cell):
    from docx.oxml import OxmlElement
    tcpr = cell._tc.get_or_add_tcPr()
    b = OxmlElement("w:tcBorders")
    e = OxmlElement("w:bottom")
    e.set(_w("w:val"), "dotted")
    e.set(_w("w:sz"), "6")
    e.set(_w("w:color"), "A6A6A6")
    b.append(e)
    tcpr.append(b)


def _repeat_header(row):
    from docx.oxml import OxmlElement
    trpr = row._tr.get_or_add_trPr()
    e = OxmlElement("w:tblHeader")
    trpr.append(e)


def _cant_split(row):
    from docx.oxml import OxmlElement
    row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))


def _field(par, instr, size=None):
    """Field Word (PAGE) di paragraf."""
    from docx.oxml import OxmlElement
    from docx.shared import Pt
    for kind in ("begin", None, "separate", "end"):
        run = par.add_run()
        if size:
            run.font.size = Pt(size)
        if kind is None:
            t = OxmlElement("w:instrText")
            t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            t.text = f" {instr} "
            run._r.append(t)
        else:
            f = OxmlElement("w:fldChar")
            f.set(_w("w:fldCharType"), kind)
            run._r.append(f)
            if kind == "separate":
                r2 = par.add_run("1")
                if size:
                    r2.font.size = Pt(size)


class TerbitDoc:
    KEPALA = "Buletin Terbit dan Terbenam Matahari Tahun {year}"      # teks kepala halaman

    def __init__(self, d, imgdir, fmt="menit", redaksi=None, ttd=None, halaman=None):
        from docx import Document
        from docx.shared import Pt
        self.d, self.imgdir, self.fmt = d, Path(imgdir), fmt
        self.redaksi = redaksi or REDAKSI_BAWAAN
        self.ttd = ttd or datetime.date.today()
        self.halaman = halaman or {}
        self.doc = Document()
        st = self.doc.styles["Normal"]
        st.font.name = "Times New Roman"
        st.font.size = Pt(11)
        st.element.rPr.rFonts.set(_w("w:eastAsia"), "Times New Roman")
        st.paragraph_format.space_after = Pt(0)
        self.tabel_no = 0
        self.gambar_no = 0

    # ----- bantu
    def par(self, text="", size=None, bold=False, italic=False, align=None, before=0, after=0, color=None,
            spacing=None, indent=None):
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Cm, Pt, RGBColor
        p = self.doc.add_paragraph()
        if text:
            r = p.add_run(text)
            r.bold, r.italic = bold, italic
            if size:
                r.font.size = Pt(size)
            if color:
                r.font.color.rgb = RGBColor.from_string(color)
        p.alignment = {"c": WD_ALIGN_PARAGRAPH.CENTER, "r": WD_ALIGN_PARAGRAPH.RIGHT,
                       "j": WD_ALIGN_PARAGRAPH.JUSTIFY, None: None}[align]
        pf = p.paragraph_format
        pf.space_before, pf.space_after = Pt(before), Pt(after)
        if spacing:
            pf.line_spacing = spacing
        if indent:
            pf.first_line_indent = Cm(indent)
        return p

    def page_break(self, p=None):
        p = p or self.doc.paragraphs[-1]
        p.paragraph_format.page_break_before = True

    def cell_text(self, cell, text, size=8, bold=False, align="c", color=None, italic=False):
        from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Pt, RGBColor
        p = cell.paragraphs[0]
        p.alignment = {"c": WD_ALIGN_PARAGRAPH.CENTER, "l": WD_ALIGN_PARAGRAPH.LEFT,
                       "r": WD_ALIGN_PARAGRAPH.RIGHT}[align]
        p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(0)
        r = p.add_run(text)
        r.font.size = Pt(size)
        r.bold, r.italic = bold, italic
        if color:
            r.font.color.rgb = RGBColor.from_string(color)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

    def caption(self, kind, text):
        if kind == "Tabel":
            self.tabel_no += 1
            no = self.tabel_no
        else:
            self.gambar_no += 1
            no = self.gambar_no
        p = self.par(align="c", before=4, after=6)
        from docx.shared import Pt
        r = p.add_run(f"{kind} {no}. ")
        r.bold = True
        r.font.size = Pt(9.5)
        r = p.add_run(text)
        r.font.size = Pt(9.5)
        return p

    def widths(self, table, mm, margin=None):
        """Lebar kolom tetap (tblGrid + tcW + tblLayout fixed; LibreOffice membaca tblGrid)."""
        from docx.oxml import OxmlElement
        from docx.shared import Mm
        table.autofit = False
        tbl = table._tbl
        grid = tbl.tblGrid
        for g in list(grid):
            grid.remove(g)
        for w in mm:
            g = OxmlElement("w:gridCol")
            g.set(_w("w:w"), str(int(Mm(w).twips)))
            grid.append(g)
        tblpr = tbl.tblPr
        for tag in ("w:tblW", "w:tblLayout", "w:tblCellMar"):
            for e in tblpr.findall(_w(tag)):
                tblpr.remove(e)
        tw = OxmlElement("w:tblW")
        tw.set(_w("w:w"), str(int(Mm(sum(mm)).twips)))
        tw.set(_w("w:type"), "dxa")
        tblpr.append(tw)
        lay = OxmlElement("w:tblLayout")
        lay.set(_w("w:type"), "fixed")
        tblpr.append(lay)
        if margin is not None:
            mar = OxmlElement("w:tblCellMar")
            for side in ("left", "right"):
                e = OxmlElement(f"w:{side}")
                e.set(_w("w:w"), str(int(Mm(margin).twips)))
                e.set(_w("w:type"), "dxa")
                mar.append(e)
            tblpr.append(mar)
        for row in table.rows:
            col = 0
            for tc in row._tr.tc_lst:
                span = tc.grid_span
                tc.width = Mm(sum(mm[col:col + span]))
                col += span

    # ----- halaman
    def setup(self):
        from docx.shared import Mm
        s = self.doc.sections[0]
        s.page_width, s.page_height = Mm(210), Mm(297)
        s.left_margin = s.right_margin = Mm(20)
        s.top_margin, s.bottom_margin = Mm(20), Mm(18)
        s.header_distance = s.footer_distance = Mm(9)

    def cover(self):
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Mm, Pt
        y = self.d["year"]
        self.par(before=70)
        if LOGO.is_file():
            p = self.doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.add_run().add_picture(str(LOGO), width=Mm(32))
        self.par("BULETIN TAHUNAN", 16, True, align="c", before=26, color=NAVY)
        self.par("TERBIT DAN TERBENAM MATAHARI", 22, True, align="c", before=4, color=NAVY)
        self.par(f"TAHUN {y}", 22, True, align="c", before=4, color="C55A11")
        self.par(f"Ibu Kota Kabupaten/Kota di Provinsi {self._daftar_prov()}", 12, align="c", before=18,
                 italic=True)
        p = self.par(before=150)
        for i, t in enumerate(("BADAN METEOROLOGI, KLIMATOLOGI, DAN GEOFISIKA", "STASIUN GEOFISIKA KELAS I JAYAPURA")):
            q = self.par(t, 12 if i else 11, bool(i), align="c", before=0 if i == 0 else 2, color=NAVY)
        q.paragraph_format.space_after = Pt(0)
        return p

    def _daftar_prov(self):
        prov = self.d["provinsi"]
        if len(prov) <= 2:
            return " dan ".join(prov)
        return ", ".join(prov[:-1]) + ", dan " + prov[-1]

    def header_footer(self, section):
        from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
        from docx.oxml import OxmlElement
        from docx.shared import Mm, Pt, RGBColor
        section.header.is_linked_to_previous = False
        section.footer.is_linked_to_previous = False
        hp = section.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r = hp.add_run(self.KEPALA.format(year=self.d["year"]))
        r.italic, r.bold = True, True
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor.from_string(NAVY)
        ppr = hp._p.get_or_add_pPr()
        bdr = OxmlElement("w:pBdr")
        b = OxmlElement("w:bottom")
        for k, v in (("w:val", "single"), ("w:sz", "8"), ("w:space", "3"), ("w:color", "C55A11")):
            b.set(_w(k), v)
        bdr.append(b)
        ppr.append(bdr)
        fp = section.footer.paragraphs[0]
        from docx.shared import Inches
        for pos in (Inches(3.25), Inches(6.5)):              # tab bawaan gaya Footer
            fp.paragraph_format.tab_stops.add_tab_stop(pos, WD_TAB_ALIGNMENT.CLEAR)
        fp.paragraph_format.tab_stops.add_tab_stop(Mm(170), WD_TAB_ALIGNMENT.RIGHT)
        ppr = fp._p.get_or_add_pPr()
        bdr = OxmlElement("w:pBdr")
        b = OxmlElement("w:top")
        for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "3"), ("w:color", NAVY)):
            b.set(_w(k), v)
        bdr.append(b)
        ppr.append(bdr)
        if LOGO.is_file():
            fp.add_run().add_picture(str(LOGO), height=Mm(6.5))
        r = fp.add_run("  Stasiun Geofisika Kelas I Jayapura")
        r.font.size = Pt(9)
        r.font.color.rgb = RGBColor.from_string(NAVY)
        r = fp.add_run("\tHal ")
        r.font.size = Pt(9)
        _field(fp, "PAGE", 9)

    def kata_pengantar(self):
        from docx.shared import Mm, Pt
        y, n = self.d["year"], self.d["n"]
        self.par("KATA PENGANTAR", 14, True, align="c", after=18, color=NAVY)
        teks = [
            f"Puji syukur kami panjatkan ke hadirat Tuhan Yang Maha Esa atas terselesaikannya Buletin Tahunan Terbit "
            f"dan Terbenam Matahari Tahun {y} Stasiun Geofisika Kelas I Jayapura. Buletin ini memuat waktu terbit dan "
            f"terbenam Matahari setiap hari sepanjang tahun {y} di {n} ibu kota kabupaten/kota di Provinsi "
            f"{self._daftar_prov()}, sebagai bagian dari layanan informasi tanda waktu BMKG. Buletin ini juga memuat "
            f"peristiwa astronomis tahun {y}, yaitu ekuinoks dan solstis, fase Bulan, gerhana, Hari Tanpa Bayangan, "
            f"serta data hisab hilal awal bulan Hijriah.",
            "Informasi ini dapat dimanfaatkan, antara lain, untuk keperluan ibadah, pelayaran, penerbangan, pertanian, "
            "pariwisata, serta perencanaan kegiatan masyarakat sehari-hari.",
            "Kami menyampaikan terima kasih kepada seluruh pegawai Stasiun Geofisika Kelas I Jayapura yang telah "
            "membantu penyusunan buletin ini. Kami menyadari bahwa buletin ini masih memiliki kekurangan. Oleh karena "
            "itu, kritik dan saran yang membangun sangat kami harapkan demi penyempurnaan edisi berikutnya. Semoga "
            "buletin ini bermanfaat bagi para penggunanya.",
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
        _ = Mm

    def daftar_isi(self):
        from docx.shared import Pt
        h = self.halaman
        p = self.par("DAFTAR ISI", 14, True, align="c", after=12, color=NAVY)
        self.page_break(p)
        umum = [("Kata Pengantar", h.get("kata")), ("Daftar Isi", h.get("isi")),
                ("Metode Perhitungan dan Daftar Lokasi", h.get("metode"))]
        if self.d.get("peristiwa"):
            umum += [(f"Peristiwa Astronomis Tahun {self.d['year']}", h.get("peristiwa")),
                     ("Hari Tanpa Bayangan", h.get("htb")), ("Hisab Hilal Awal Bulan Hijriah", h.get("hilal"))]
        blok = []
        for prov in self.d["provinsi"]:
            lok = [x for x in self.d["lokasi"] if x["provinsi"] == prov]
            blok.append([("prov", f"Provinsi {prov}", h.get(lok[0]["nama"]) if lok else None)]
                        + [("sub", x["nama"].replace("Kabupaten ", "Kab. "), h.get(x["nama"])) for x in lok])
        # provinsi dibagi ke dua kolom dengan jumlah baris sedekat mungkin
        total = sum(len(b) for b in blok)
        kiri, n = [], 0
        for b in blok:
            if n + len(b) / 2 <= total / 2 or not kiri:
                kiri.append(b)
                n += len(b)
        kanan = blok[len(kiri):]
        kol = [[e for b in kiri for e in b], [e for b in kanan for e in b]]
        tbl = self.doc.add_table(rows=0, cols=4)
        _no_borders(tbl)

        def isi(a, b, kind, text, hal):
            size = 9.5 if kind == "sub" else 10
            self.cell_text(a, ("   " if kind == "sub" else "") + text, size=size, bold=kind != "sub", align="l",
                           color=NAVY if kind == "prov" else None)
            self.cell_text(b, str(hal) if hal else "", size=size, bold=kind != "sub", align="r")
            if kind == "prov":
                _shade(a, "DEEAF6")
                _shade(b, "DEEAF6")
            else:
                _dotted_bottom(a)
                _dotted_bottom(b)
            for c in (a, b):
                c.paragraphs[0].paragraph_format.space_before = Pt(1.2)
                c.paragraphs[0].paragraph_format.space_after = Pt(1.2)

        for text, hal in umum:
            row = tbl.add_row()
            _cant_split(row)
            c = row.cells
            a = c[0].merge(c[2])
            isi(a, c[3], "item", text, hal)
        row = tbl.add_row()
        for c in row.cells:
            c.paragraphs[0].paragraph_format.space_after = Pt(4)
        for i in range(max(len(k) for k in kol)):
            row = tbl.add_row()
            _cant_split(row)
            c = row.cells
            for j, k in enumerate(kol):
                if i < len(k):
                    isi(c[2 * j], c[2 * j + 1], *k[i])
        self.widths(tbl, [70, 13, 74, 13])
        self.redaksi_tabel()

    def redaksi_tabel(self):
        from docx.shared import Pt
        r = self.redaksi
        self.par("Susunan Redaksi", 11.5, True, before=14, after=4, color=NAVY)
        baris = [("Penanggung Jawab", [r.get("kepala") or REDAKSI_BAWAAN["kepala"],
                                       "Kepala Stasiun Geofisika Kelas I Jayapura"])]
        if r.get("editor"):
            baris.append(("Editor", [r["editor"]]))
        if r.get("tim"):
            baris.append(("Tim Redaksi", list(r["tim"])))
        tbl = self.doc.add_table(rows=0, cols=2)
        _no_borders(tbl)
        for lab, isi in baris:
            row = tbl.add_row()
            _cant_split(row)
            self.cell_text(row.cells[0], lab, size=10, bold=True, align="l")
            c = row.cells[1]
            for i, t in enumerate(isi):
                if i == 0:
                    self.cell_text(c, t, size=10, align="l", italic=lab == "Penanggung Jawab" and i == 1)
                else:
                    p = c.add_paragraph()
                    run = p.add_run(t)
                    run.font.size = Pt(10)
                    run.italic = lab == "Penanggung Jawab"
            for p in c.paragraphs:
                p.paragraph_format.space_after = Pt(2)
        self.widths(tbl, [40, 130])

    def metode(self, figs):
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Mm
        p = self.par("METODE PERHITUNGAN", 14, True, align="c", after=12, color=NAVY)
        self.page_break(p)
        teks = [
            "Waktu terbit dan terbenam Matahari dihitung secara astronomis menggunakan pustaka Skyfield dengan "
            "efemeris planet JPL DE421. Terbit didefinisikan sebagai saat tepi atas piringan Matahari tepat muncul "
            "di horizon, dan terbenam sebagai saat tepi atas piringan Matahari tepat menghilang di bawah horizon, "
            "dengan koreksi refraksi atmosfer standar sebesar 34′. Definisi ini sama dengan yang dipakai U.S. Naval "
            "Observatory dan kalkulator posisi Matahari NOAA, sehingga hasilnya hanya berbeda beberapa detik.",
            "Pengamat dianggap berada di permukaan laut dengan horizon datar. Pengaruh ketinggian tempat dan bentang "
            "alam tidak diperhitungkan: pengamat di tempat tinggi dengan pandangan bebas dapat melihat Matahari "
            "sedikit lebih awal terbit dan lebih lambat terbenam, sedangkan pegunungan atau bangunan di sekitar "
            "lokasi dapat membuat Matahari tampak lebih lambat terbit dan lebih awal terbenam.",
            "Waktu dinyatakan dalam Waktu Indonesia Timur (WIT = UTC+9)"
            + (" dan dibulatkan ke menit terdekat." if self.fmt == "menit" else " hingga satuan detik."),
            "Koordinat setiap lokasi adalah titik ibu kota kabupaten/kota pada basis data Stasiun Geofisika Kelas I "
            "Jayapura (Tabel 1 dan Gambar 1). Hasil perhitungan bergantung langsung pada koordinat: pergeseran "
            "lokasi sejauh 0,25° bujur (± 28 km) ke arah timur memajukan waktu terbit dan terbenam sekitar satu "
            "menit, sehingga waktu di tabel dapat berbeda dengan sumber lain yang memakai titik acuan berbeda.",
        ]
        for t in teks:
            self.par(t, align="j", after=6, spacing=1.3, indent=1.0)
        if figs.get("grafik"):
            p = self.doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.keep_with_next = True
            p.add_run().add_picture(str(self.imgdir / figs["grafik"]), width=Mm(165))
            utara, selatan = figs["grafik_lokasi"]
            self.caption("Gambar", f"Waktu terbit dan terbenam Matahari sepanjang tahun {self.d['year']} di "
                                   f"{utara} (paling utara) dan {selatan} (paling selatan).")
        if figs.get("peta"):
            p = self.doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.page_break_before = True
            p.paragraph_format.keep_with_next = True
            p.add_run().add_picture(str(self.imgdir / figs["peta"]), width=Mm(170))
            self.caption("Gambar", "Lokasi ibu kota kabupaten/kota; nomor sesuai Tabel 1.")
        self.tabel_lokasi()

    def tabel_lokasi(self):
        from docx.shared import Pt
        p = self.caption("Tabel", "Koordinat lokasi perhitungan (ibu kota kabupaten/kota).")
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.page_break_before = True
        p.paragraph_format.space_before = Pt(0)
        lok = self.d["lokasi"]
        tbl = self.doc.add_table(rows=1, cols=7)
        _borders(tbl)
        for c, t in zip(tbl.rows[0].cells, ("No", "Kabupaten/Kota", "Provinsi", "Lintang", "Bujur", "Lintang (°)",
                                            "Bujur (°)")):
            self.cell_text(c, t, size=8.5, bold=True, color="FFFFFF")
            _shade(c, NAVY)
        _repeat_header(tbl.rows[0])
        for i, x in enumerate(lok):
            row = tbl.add_row()
            _cant_split(row)
            vals = (str(x["no"]), x["nama"], x["provinsi"], dms(x["lat"], "LU", "LS"), dms(x["lon"], "BT", "BB"),
                    desimal(x["lat"]), desimal(x["lon"]))
            for c, v, al in zip(row.cells, vals, "cllcccc"):
                self.cell_text(c, v, size=8, align=al)
                if i % 2:
                    _shade(c, "F2F2F2")
        self.widths(tbl, [8, 47, 27, 23, 25, 19, 21], margin=1.0)
        self.par("Lintang negatif = lintang selatan (LS); bujur positif = bujur timur (BT). Sumber: tabel kota "
                 "(katalog_cities) Stasiun Geofisika Kelas I Jayapura.", 8, italic=True, before=3)

    # ----- peristiwa astronomis
    def subjudul(self, text, before=12):
        p = self.par(text, 11.5, True, before=before, after=4, color=NAVY)
        p.paragraph_format.keep_with_next = True
        return p

    def tabel(self, header, rows, widths, size=8, align=None, zebra=True, header_size=None):
        """Tabel sederhana: baris judul biru tua (diulang di halaman baru), baris isi berzebra."""
        tbl = self.doc.add_table(rows=1, cols=len(header))
        _borders(tbl)
        for c, t in zip(tbl.rows[0].cells, header):
            self.cell_text(c, t, size=header_size or size, bold=True, color="FFFFFF")
            _shade(c, NAVY)
        _repeat_header(tbl.rows[0])
        _cant_split(tbl.rows[0])
        align = align or "c" * len(header)
        for i, vals in enumerate(rows):
            row = tbl.add_row()
            _cant_split(row)
            for c, v, al in zip(row.cells, vals, align):
                bold = isinstance(v, tuple)
                text, fill = (v[0], v[1]) if bold else (v, None)
                self.cell_text(c, text, size=size, align=al, bold=bool(fill and fill != "FFFFFF"))
                if fill:
                    _shade(c, fill)
                elif zebra and i % 2:
                    _shade(c, "F2F2F2")
        self.widths(tbl, widths, margin=0.8)
        return tbl

    def peristiwa_bagian(self):
        pr, y, lok = self.d["peristiwa"], self.d["year"], self.d["lokasi"]
        p = self.par(f"PERISTIWA ASTRONOMIS TAHUN {y}", 14, True, align="c", after=10, color=NAVY)
        self.page_break(p)
        self.par("Bagian ini memuat peristiwa astronomis sepanjang tahun yang berkaitan dengan posisi Matahari dan "
                 "Bulan: ekuinoks dan solstis, fase Bulan, gerhana, Hari Tanpa Bayangan, serta data hisab hilal awal "
                 "bulan Hijriah. Semua waktu dinyatakan dalam WIT (UTC+9) dan dihitung dengan efemeris JPL DE421.",
                 align="j", after=4, spacing=1.25, indent=1.0)
        self.subjudul("Ekuinoks dan Solstis", before=6)
        self.tabel(["Peristiwa", "Waktu (WIT)", "Keterangan"],
                   [(m["nama"], waktu_teks(m["waktu"]).replace(" WIT", ""), m["ket"]) for m in pr["musim"]],
                   [34, 50, 86], size=8.5, align="ccl")
        self.subjudul("Fase Bulan")
        baris, cur = [], None
        for f in pr["fase"]:
            if cur is None or f["kode"] == 0:
                cur = ["", "", "", ""]
                baris.append(cur)
            cur[f["kode"]] = waktu_teks(f["waktu"], pendek=True)
        self.tabel(["Bulan Baru (Ijtimak)", "Kuartal Pertama", "Purnama", "Kuartal Ketiga"], baris,
                   [42.5] * 4, size=8.5)
        self.par("Format: tanggal, bulan, dan pukul WIT.", 8, italic=True, before=2)
        self.gerhana_bagian()
        self.htb_bagian()
        self.hilal_bagian()

    def gerhana_bagian(self):
        pr, lok = self.d["peristiwa"], self.d["lokasi"]
        self.subjudul("Gerhana")
        ger = pr["gerhana"]
        if not ger:
            self.par(f"Tidak ada gerhana Matahari maupun gerhana Bulan pada tahun {self.d['year']}.", 10)
            return

        def ringkas(g):
            st = [l["status"] for l in g["lokal"]]
            penuh = sum(1 for t in st if t == "terlihat")
            sebagian = sum(1 for t in st if t.startswith("terlihat sebagian"))
            if penuh == len(st):
                return "Terlihat di seluruh lokasi"
            if penuh + sebagian == 0:
                alasan = {t.split("(")[-1].rstrip(")") for t in st if "(" in t}
                return "Tidak terlihat" + (f" ({'; '.join(sorted(alasan))})" if len(alasan) == 1 else "")
            bagian = []
            if penuh:
                bagian.append(f"terlihat di {penuh} lokasi")
            if sebagian:
                bagian.append(f"terlihat sebagian di {sebagian} lokasi")
            return ("; ".join(bagian) + f" dari {len(st)} lokasi").capitalize()

        def mag(g):
            if g["jenis"] == "bulan":
                return (f"penumbra {koma(g['magnitudo_penumbra'], 3)}"
                        + (f"; umbra {koma(g['magnitudo_umbra'], 3)}" if g["magnitudo_umbra"] > 0 else ""))
            return ""

        self.tabel(["No", "Gerhana", "Puncak (WIT)", "Magnitudo", "Keterlihatan di wilayah buletin"],
                   [(str(i), g["nama"], waktu_teks(g["puncak"]).replace(" WIT", ""), mag(g), ringkas(g))
                    for i, g in enumerate(ger, 1)], [8, 42, 42, 30, 48], size=8.5, align="clccl")
        self.par("Gerhana Bulan terlihat bila Bulan di atas ufuk saat gerhana; gerhana Matahari bila lokasi berada "
                 "di daerah bayangan Bulan dan Matahari di atas ufuk. Gerhana Bulan penumbra hanya meredupkan "
                 "piringan Bulan secara samar dan sulit diamati tanpa alat.", 8, italic=True, before=2, align="j")
        for i, g in enumerate(ger, 1):
            st = [l["status"] for l in g["lokal"]]
            terlihat = any(t.startswith("terlihat") for t in st)
            if not terlihat or (g["jenis"] == "bulan" and len(set(st)) == 1):
                continue
            self.subjudul(f"{g['nama']} {waktu_teks(g['puncak']).split(' pukul')[0]}: keadaan di tiap lokasi")
            if g["jenis"] == "bulan":
                self.tabel(["No", "Kabupaten/Kota", "Keterlihatan", "Tinggi Bulan saat puncak (°)"],
                           [(str(x["no"]), x["nama"], l["status"].capitalize(), koma(l["tinggi_bulan"], 1))
                            for x, l in zip(lok, g["lokal"])], [8, 52, 80, 30], size=8, align="clcc")
            else:
                def jm(v):
                    return datetime.datetime.fromisoformat(v).strftime("%H.%M") if v else "–"
                self.tabel(["No", "Kabupaten/Kota", "Mulai", "Puncak", "Selesai", "Magnitudo", "Tertutup (%)",
                            "Keterlihatan"],
                           [(str(x["no"]), x["nama"], jm(l.get("mulai")), jm(l.get("puncak")), jm(l.get("selesai")),
                             koma(l["magnitudo"], 3) if "magnitudo" in l else "–",
                             koma(l["ketertutupan"], 1) if "ketertutupan" in l else "–",
                             l["status"].capitalize()) for x, l in zip(lok, g["lokal"])],
                           [7, 40, 13, 13, 13, 16, 16, 52], size=7.5, align="cllllccl")

    def htb_bagian(self):
        lok = self.d["lokasi"]
        p = self.par("HARI TANPA BAYANGAN", 14, True, align="c", after=10, color=NAVY)
        self.page_break(p)
        self.par("Hari Tanpa Bayangan adalah hari ketika Matahari berkulminasi (mencapai titik tertinggi) tepat atau "
                 "hampir tepat di atas kepala, yaitu saat deklinasi Matahari sama dengan lintang tempat. Pada saat "
                 "kulminasi itu bayangan benda tegak menghilang karena bertumpuk dengan bendanya. Wilayah Papua yang "
                 "terletak di selatan khatulistiwa mengalaminya dua kali setahun, sekitar Februari–Maret dan "
                 "September–Oktober.", align="j", after=6, spacing=1.25, indent=1.0)
        rows = []
        for x in lok:
            h = x.get("htb") or []
            sel = []
            for j in range(2):
                if j < len(h):
                    w = datetime.datetime.fromisoformat(h[j]["waktu"])
                    sel += [f"{w.day} {BULAN[w.month]}", w.strftime("%H.%M.%S"), koma(h[j]["tinggi"], 2)]
                else:
                    sel += ["–", "–", "–"]
            rows.append([str(x["no"]), x["nama"]] + sel)
        self.tabel(["No", "Kabupaten/Kota", "Tanggal I", "Kulminasi (WIT)", "Tinggi (°)", "Tanggal II",
                    "Kulminasi (WIT)", "Tinggi (°)"], rows, [8, 50, 20, 20, 16, 20, 20, 16], size=8, align="clcccccc",
                   header_size=7.5)
        self.par("Tinggi = tinggi pusat Matahari saat kulminasi pada hari tersebut (90° = tepat di zenit).", 8,
                 italic=True, before=2)

    def hilal_bagian(self):
        pr, lok, y = self.d["peristiwa"], self.d["lokasi"], self.d["year"]
        p = self.par("HISAB HILAL AWAL BULAN HIJRIAH", 14, True, align="c", after=10, color=NAVY)
        self.page_break(p)
        for t in (
            "Data hisab hilal dihitung untuk setiap ijtimak (konjungsi, Bulan Baru) pada saat Matahari terbenam di "
            "hari ijtimak di setiap lokasi. Tinggi hilal adalah tinggi pusat Bulan toposentrik di atas ufuk dengan "
            "koreksi refraksi standar; elongasi adalah jarak sudut pusat Bulan dan pusat Matahari (geosentrik); umur "
            "Bulan dihitung dari saat ijtimak; lama hilal adalah selisih waktu terbenam Bulan dan Matahari.",
            "Sebagai acuan dicantumkan kriteria MABIMS (tinggi hilal ≥ 3° dan elongasi ≥ 6,4°). Nilai negatif "
            "berarti Bulan sudah terbenam lebih dulu atau ijtimak terjadi sesudah Matahari terbenam. Nama bulan "
            "Hijriah adalah perkiraan; penetapan awal bulan Hijriah tetap menjadi kewenangan Kementerian Agama "
            "melalui sidang isbat.",
        ):
            self.par(t, align="j", after=6, spacing=1.25, indent=1.0)
        self.subjudul("Ringkasan", before=4)
        rows = []
        for h in pr["hilal"]:
            v = [l for l in h["lokasi"] if l]
            tinggi = [l["tinggi"] for l in v]
            elong = [l["elongasi"] for l in v]
            ok = sum(1 for l in v if l["mabims"])
            rows.append([waktu_teks(h["ijtimak"], pendek=True), h["bulan_hijriah"],
                         f"{koma(min(tinggi), 2)} s.d. {koma(max(tinggi), 2)}",
                         f"{koma(min(elong), 2)} s.d. {koma(max(elong), 2)}",
                         ("Seluruh lokasi" if ok == len(v) else "Tidak ada" if ok == 0 else f"{ok} dari {len(v)}")])
        self.tabel(["Ijtimak (WIT)", "Perkiraan awal bulan", "Tinggi hilal (°)", "Elongasi (°)",
                    "Memenuhi MABIMS"], rows, [28, 38, 36, 36, 32], size=8.5)
        for h in pr["hilal"]:
            p = self.par(f"HILAL AWAL {h['bulan_hijriah'].upper()}", 12, True, align="c", after=2, color=NAVY)
            self.page_break(p)
            w = datetime.datetime.fromisoformat(h["ijtimak"])
            self.par(f"Ijtimak: {waktu_teks(h['ijtimak'], detik=True)}  ·  Hisab saat Matahari terbenam "
                     f"{w.day} {BULAN[w.month]} {w.year}", 9.5, align="c", after=6)
            rows = []
            for x, l in zip(lok, h["lokasi"]):
                if not l:
                    rows.append([str(x["no"]), x["nama"]] + ["–"] * 8)
                    continue
                jm = lambda v: datetime.datetime.fromisoformat(v).strftime("%H.%M") if v else "–"   # noqa: E731
                rows.append([str(x["no"]), x["nama"], jm(l["maghrib"]), jm(l["terbenam_bulan"]),
                             koma(l["lama_menit"], 0) if l["lama_menit"] is not None else "–",
                             koma(l["tinggi"], 2), koma(l["elongasi"], 2), koma(l["umur_jam"], 1),
                             koma(l["iluminasi"], 2), ("Ya", "E2EFDA") if l["mabims"] else "Tidak"])
            self.tabel(["No", "Kabupaten/Kota", "Matahari terbenam", "Bulan terbenam", "Lama hilal (menit)",
                        "Tinggi hilal (°)", "Elongasi (°)", "Umur Bulan (jam)", "Iluminasi (%)", "MABIMS"],
                       rows, [7, 41, 15, 15, 15, 15.5, 15.5, 15.5, 15.5, 15], size=7.5, header_size=7,
                       align="clcccccccc")

    def lokasi_halaman(self, x):
        """Dua halaman per lokasi: Januari–Juni dan Juli–Desember; ringkasan di bawah tabel kedua."""
        from docx.shared import Mm
        y, fmt = self.d["year"], self.fmt
        size = 7.5 if fmt == "detik" else 9
        for a, b in SEMESTER:
            p = self.par("WAKTU TERBIT DAN TERBENAM MATAHARI", 10, True, align="c", color="C55A11")
            self.page_break(p)
            self.par(x["nama"].upper(), 14, True, align="c", before=2, color=NAVY)
            self.par(f"Provinsi {x['provinsi']}", 9.5, align="c", before=2)
            self.par(f"{BULAN[a]} – {BULAN[b]} {y}  ·  Waktu Indonesia Timur (WIT)", 9.5, True, align="c",
                     before=1, after=6)
            bulan = list(range(a, b + 1))
            tbl = self.doc.add_table(rows=3 + 31, cols=1 + 2 * len(bulan))
            _borders(tbl)
            ket = tbl.rows[0].cells
            ket = ket[0].merge(ket[-1])
            self.cell_text(ket, f"Koordinat perhitungan (No. {x['no']} pada Tabel 1):  {dms(x['lat'], 'LU', 'LS')}  "
                                f"{dms(x['lon'], 'BT', 'BB')}   ({desimal(x['lat'])}°; {desimal(x['lon'])}°)",
                           size=8.5, bold=True, color=NAVY)
            _shade(ket, "FFF2CC")
            hdr, sub = tbl.rows[1].cells, tbl.rows[2].cells
            top = hdr[0].merge(sub[0])
            self.cell_text(top, "Tgl", size=size, bold=True, color="FFFFFF")
            _shade(top, NAVY)
            for j, m in enumerate(bulan):
                c = hdr[1 + 2 * j].merge(hdr[2 + 2 * j])
                self.cell_text(c, BULAN[m], size=size + .5, bold=True, color="FFFFFF")
                _shade(c, NAVY)
                for k, lab in enumerate(("Terbit", "Terbenam")):
                    cc = sub[1 + 2 * j + k]
                    self.cell_text(cc, lab, size=size - 1.5, bold=True, color=NAVY)
                    _shade(cc, "DEEAF6")
            for r in range(3):
                _cant_split(tbl.rows[r])
            _repeat_header(tbl.rows[0])
            awal = datetime.date(y, 1, 1)
            for day in range(1, 32):
                row = tbl.rows[2 + day].cells
                _cant_split(tbl.rows[2 + day])
                tbl.rows[2 + day].height = Mm(5.4)
                self.cell_text(row[0], str(day), size=size, bold=True)
                _shade(row[0], "DEEAF6")
                for j, m in enumerate(bulan):
                    try:
                        i = (datetime.date(y, m, day) - awal).days
                    except ValueError:
                        for k in range(2):
                            self.cell_text(row[1 + 2 * j + k], "", size=size)
                            _shade(row[1 + 2 * j + k], "D9D9D9")
                        continue
                    for k, key in enumerate(("terbit", "terbenam")):
                        self.cell_text(row[1 + 2 * j + k], jam(x[key][i], fmt), size=size)
                        if day % 2 == 0:
                            _shade(row[1 + 2 * j + k], "F5F8FC")
            self.widths(tbl, [9] + [(170 - 9) / (2 * len(bulan))] * (2 * len(bulan)), margin=0.6)
            if b == 12:
                self.ringkasan(x)

    def ringkasan(self, x):
        from docx.shared import Pt
        s = ringkasan(self.d["year"], x)
        f = self.fmt

        def w(v):
            return f"pukul {jam(v[0], f).replace(':', '.')} WIT ({v[1]})"

        t = (f"Sepanjang tahun {self.d['year']}, Matahari terbit paling awal {w(s['terbit']['awal'])} dan paling "
             f"lambat {w(s['terbit']['lambat'])}, serta terbenam paling awal {w(s['terbenam']['awal'])} dan paling "
             f"lambat {w(s['terbenam']['lambat'])}. Siang hari terpanjang {durasi(s['siang_max'][0])} "
             f"({s['siang_max'][1]}) dan terpendek {durasi(s['siang_min'][0])} ({s['siang_min'][1]}).")
        htb = x.get("htb") or []
        if htb:
            tgl = [datetime.datetime.fromisoformat(h["waktu"]) for h in htb]
            t += (" Hari Tanpa Bayangan terjadi pada " + " dan ".join(f"{w.day} {BULAN[w.month]}" for w in tgl)
                  + " (Matahari berkulminasi di atas kepala pukul "
                  + " dan ".join(w.strftime("%H.%M") for w in tgl) + " WIT).")
        p = self.par(t, 9, align="j", before=8, spacing=1.15)
        p.paragraph_format.keep_together = True
        _ = Pt

    def build(self, figs):
        from docx.enum.section import WD_SECTION
        self.setup()
        self.cover()
        sec = self.doc.add_section(WD_SECTION.NEW_PAGE)
        sec.different_first_page_header_footer = False
        pg = sec._sectPr.find(_w("w:pgNumType"))
        if pg is None:
            from docx.oxml import OxmlElement
            pg = OxmlElement("w:pgNumType")
            sec._sectPr.append(pg)
        pg.set(_w("w:start"), "1")
        self.header_footer(sec)
        # sampul tanpa kepala/kaki halaman
        first = self.doc.sections[0]
        first.header.is_linked_to_previous = False
        first.footer.is_linked_to_previous = False
        self.kata_pengantar()
        self.daftar_isi()
        self.metode(figs)
        if self.d.get("peristiwa"):
            self.peristiwa_bagian()
        for x in self.d["lokasi"]:
            self.lokasi_halaman(x)

    def save(self, path, figs):
        self.build(figs)
        part = Path(path).with_suffix(".part.docx")
        self.doc.save(str(part))
        part.replace(path)


def build_docx(d, figs, imgdir, path, fmt="menit", redaksi=None, ttd=None, halaman=None):
    TerbitDoc(d, imgdir, fmt, redaksi, ttd, halaman).save(path, figs)


def halaman_bagian(pdf_path, d):
    """Nomor halaman (cetak) tiap entri Daftar Isi dari teks PDF: halaman 'Hal' = halaman fisik − 1 (sampul)."""
    proc = subprocess.run(["pdftotext", str(pdf_path), "-"], capture_output=True, text=True, timeout=120)
    pages = [[" ".join(ln.split()) for ln in pg.splitlines() if ln.strip()] for pg in proc.stdout.split("\f")]
    out = {}

    def cari(key, cocok, mulai):
        for i in range(mulai, len(pages) + 1):
            if cocok(pages[i - 1]):
                out[key] = i - 1
                return i
        return None

    kata = cari("kata", lambda ls: "KATA PENGANTAR" in ls, 2) or 2
    isi = cari("isi", lambda ls: "DAFTAR ISI" in ls, kata) or kata
    mulai = cari("metode", lambda ls: "METODE PERHITUNGAN" in ls, isi + 1) or isi + 1
    if d.get("peristiwa"):
        mulai = cari("peristiwa", lambda ls: f"PERISTIWA ASTRONOMIS TAHUN {d['year']}" in ls, mulai) or mulai
        mulai = cari("htb", lambda ls: "HARI TANPA BAYANGAN" in ls, mulai) or mulai
        mulai = cari("hilal", lambda ls: "HISAB HILAL AWAL BULAN HIJRIAH" in ls, mulai) or mulai
    for x in d["lokasi"]:
        judul = x["nama"].upper()
        hit = cari(x["nama"], lambda ls, j=judul: j in ls and any(ln.startswith("Januari") for ln in ls), mulai)
        mulai = hit or mulai
    return out


# --------------------------------------------------------------------- utama
def build(year, fmt="menit", redaksi=None, ttd=None):
    """Bangun edisi; selalu meninggalkan status.json ready/error. Mengembalikan True bila berhasil."""
    outdir = edisi_dir(year)
    imgdir = outdir / "img"
    imgdir.mkdir(parents=True, exist_ok=True)
    ttd_date = datetime.date.fromisoformat(ttd) if ttd else datetime.date.today()
    warn = []

    def step(text):
        set_status(year, step=text)

    try:
        set_status(year, state="building", step="Menghitung waktu terbit dan terbenam", error="")
        d = collect(year, warn)
        if not d["lokasi"]:
            raise RuntimeError("Tidak ada lokasi yang bisa dihitung; periksa tabel kota (katalog_cities).")
        step("Membuat peta dan grafik")
        figs = {}
        try:
            peta(d["lokasi"], imgdir / "peta.png", warn)
            figs["peta"] = "peta.png"
        except Exception as exc:                 # noqa: BLE001
            logger.warning("Buletin terbit %s: peta gagal: %s", year, exc)
            warn.append(f"Peta lokasi tidak bisa dibuat ({str(exc)[:120]}).")
        try:
            figs["grafik_lokasi"] = grafik(year, d["lokasi"], imgdir / "grafik.png")
            figs["grafik"] = "grafik.png"
        except Exception as exc:                 # noqa: BLE001
            logger.warning("Buletin terbit %s: grafik gagal: %s", year, exc)
            warn.append(f"Grafik tidak bisa dibuat ({str(exc)[:120]}).")
        builder.write_json(outdir / "data.json", {**d, "figs": figs, "fmt": fmt})
        step("Menyusun dokumen Word")
        build_docx(d, figs, imgdir, outdir / DOCX_NAME, fmt, redaksi, ttd_date)
        step("Mencetak PDF")
        try:
            docx_to_pdf(outdir / DOCX_NAME, outdir / PDF_NAME)
            halaman = halaman_bagian(outdir / PDF_NAME, d)
            if len(halaman) >= 3 + (3 if d.get("peristiwa") else 0) + len(d["lokasi"]):
                step("Mengisi nomor halaman Daftar Isi")
                build_docx(d, figs, imgdir, outdir / DOCX_NAME, fmt, redaksi, ttd_date, halaman)
                docx_to_pdf(outdir / DOCX_NAME, outdir / PDF_NAME)
            else:
                warn.append("Sebagian nomor halaman Daftar Isi tidak terbaca dari PDF; periksa di berkas Word.")
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            logger.warning("Buletin terbit %s: PDF gagal: %s", year, exc)
            (outdir / PDF_NAME).unlink(missing_ok=True)
            warn.append(f"PDF tidak bisa dibuat ({str(exc)[:200]}); unduh versi Word.")
        set_status(year, state="ready", step="Selesai", warnings=warn, finished=timezone.now().isoformat(),
                   n=d["n"], fmt=fmt, redaksi=redaksi or REDAKSI_BAWAAN, ttd=ttd_date.isoformat())
        return True
    except Exception as exc:                      # noqa: BLE001 — status error untuk halaman
        logger.exception("Buletin terbit %s gagal", year)
        set_status(year, state="error", error=str(exc)[:500], warnings=warn, finished=timezone.now().isoformat())
        return False
