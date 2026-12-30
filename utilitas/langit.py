"""Kalender fase Bulan, gerhana, dan data hisab hilal (Utilitas › Astronomi › Kalender Bulan & Gerhana).

Semua dihitung dengan Skyfield + efemeris JPL DE421 (BASE_DIR/de421.bsp, berlaku 1900–2053) yang juga dipakai
almanac/management/commands/fill_sunmoon.py. Waktu ditampilkan dalam WIT (UTC+9).

* Fase utama: skyfield.almanac.moon_phases.
* Gerhana Bulan: skyfield.eclipselib.lunar_eclipses; keterlihatan = ketinggian Bulan di kota terpilih.
* Gerhana Matahari: Skyfield tidak menyediakannya, jadi dihitung dari geometri bayangan Bulan di sekitar
  tiap bulan baru: jarak sumbu bayangan ke pusat Bumi (gamma) menentukan ada/tidaknya gerhana dan apakah
  sentral; jenis total/cincin dari ukuran semu Bulan vs Matahari di titik sumbu menembus Bumi (gerhana
  hibrida tidak dibedakan). Keadaan lokal (kontak, magnitudo, ketertutupan) dihitung per menit dari
  posisi topocentrik di kota terpilih.
* Hilal: saat Matahari terbenam pada hari ijtimak, tinggi pusat Bulan (toposentrik, dengan refraksi standar)
  dan elongasi Bulan–Matahari, dibandingkan dengan kriteria MABIMS (tinggi ≥ 3°, elongasi ≥ 6,4°).
  Penetapan awal bulan Hijriah tetap oleh Kementerian Agama melalui sidang isbat.
"""
import calendar
import datetime as dt
import math
from functools import lru_cache

from django.conf import settings
from django.core.cache import cache

WIT = dt.timezone(dt.timedelta(hours=9))
TAHUN_MIN, TAHUN_MAKS = 1950, 2050
R_BUMI, R_BULAN, R_MATAHARI = 6378.137, 1737.4, 696_000.0
FASE = ["Bulan Baru", "Kuartal Pertama", "Purnama", "Kuartal Ketiga"]
BULAN = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
         "November", "Desember"]
HIJRIAH = ["", "Muharam", "Safar", "Rabiulawal", "Rabiulakhir", "Jumadilawal", "Jumadilakhir", "Rajab", "Syakban",
           "Ramadan", "Syawal", "Zulkaidah", "Zulhijah"]
VERSI = 3                        # naikkan bila rumus berubah supaya cache lama tidak dipakai


HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


def teks_waktu(iso, hari=True, jam=True):
    """'2026-03-03T20:33:10+09:00' → 'Selasa, 3 Mar 2026 20:33 WIT'."""
    w = dt.datetime.fromisoformat(iso).astimezone(WIT)
    tgl = f"{w.day} {BULAN[w.month][:3]} {w.year}"
    return (f"{HARI[w.weekday()]}, " if hari else "") + tgl + (f" {w:%H:%M} WIT" if jam else "")


def jam(iso):
    return dt.datetime.fromisoformat(iso).astimezone(WIT).strftime("%H:%M")


def kota_list():
    return settings.SUNMOON_CITIES


def kota(nama):
    return next((c for c in kota_list() if c["name"] == nama), kota_list()[0])


@lru_cache(maxsize=1)
def _eph():
    from skyfield.api import load
    return load.timescale(), load(str(settings.BASE_DIR / "de421.bsp"))


def _ts_wit(d, jam=0, menit=0):
    ts, _ = _eph()
    return ts.from_datetime(dt.datetime(d.year, d.month, d.day, jam, menit, tzinfo=WIT))


def _wit(t):
    return t.utc_datetime().astimezone(WIT).replace(microsecond=0)


# --- Hijriah tabular (hanya untuk memberi nama bulan; awal bulan resmi oleh Kemenag) ----------------------

def _jd(d):
    a = (14 - d.month) // 12
    y, m = d.year + 4800 - a, d.month + 12 * a - 3
    return d.day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045


def hijriah_tabular(d):
    """(tahun, bulan, hari) kalender Hijriah aritmetika; bisa selisih 1–2 hari dari penetapan resmi."""
    jd = _jd(d)
    l_ = jd - 1948440 + 10632
    n = (l_ - 1) // 10631
    l_ = l_ - 10631 * n + 354
    j = ((10985 - l_) // 5316) * ((50 * l_) // 17719) + (l_ // 5670) * ((43 * l_) // 15238)
    l_ = l_ - ((30 - j) // 15) * ((17719 * j) // 50) - (j // 16) * ((15238 * j) // 43) + 29
    m = (24 * l_) // 709
    return 30 * n + j - 30, m, l_ - (709 * m) // 24


# --- Ikon fase ---------------------------------------------------------------------------------------------

def ikon_path(elongasi, r=14.0, cx=16.0, cy=16.0):
    """Jalur SVG bagian Bulan yang terang (tampilan belahan utara: sisi kanan terang saat bulan muda)."""
    e = elongasi % 360
    k = (1 - math.cos(math.radians(e))) / 2          # fraksi terang
    if k < 0.01:
        return ""
    if k > 0.99:
        return f"M{cx},{cy - r}A{r},{r} 0 1 1 {cx},{cy + r}A{r},{r} 0 1 1 {cx},{cy - r}Z"
    rx = round(r * abs(1 - 2 * k), 2)
    if e < 180:      # bulan muda/menuju purnama: tepi kanan terang
        sweep = 0 if k < 0.5 else 1
        return f"M{cx},{cy - r}A{r},{r} 0 0 1 {cx},{cy + r}A{rx},{r} 0 0 {sweep} {cx},{cy - r}Z"
    sweep = 0 if k < 0.5 else 1
    return f"M{cx},{cy - r}A{r},{r} 0 0 0 {cx},{cy + r}A{rx},{r} 0 0 {1 - sweep} {cx},{cy - r}Z"


# --- Fase -------------------------------------------------------------------------------------------------

def fase_utama(t0, t1):
    from skyfield import almanac
    ts, eph = _eph()
    times, kode = almanac.find_discrete(t0, t1, almanac.moon_phases(eph))
    return [(_wit(t), int(k)) for t, k in zip(times, kode)]


def elongasi_harian(tanggal):
    """[(tanggal, elongasi ekliptika °, % terang)] pukul 12:00 WIT."""
    from skyfield import almanac
    ts, eph = _eph()
    t = ts.from_datetimes([dt.datetime(d.year, d.month, d.day, 12, tzinfo=WIT) for d in tanggal])
    e = almanac.moon_phase(eph, t).degrees
    terang = almanac.fraction_illuminated(eph, "moon", t)
    return [(d, float(ei), round(float(fi) * 100)) for d, ei, fi in zip(tanggal, e, terang)]


def kalender(tahun, bulan, nama_kota):
    kunci = f"langit:v{VERSI}:kal:{tahun}:{bulan}:{nama_kota}"
    hasil = cache.get(kunci)
    if hasil is not None:
        return hasil
    from almanac.models import SunMoonEvent
    hari = calendar.monthrange(tahun, bulan)[1]
    tanggal = [dt.date(tahun, bulan, i) for i in range(1, hari + 1)]
    utama = {}
    awal = dt.date(tahun, bulan, 1)
    akhir = awal + dt.timedelta(days=hari)
    for waktu, k in fase_utama(_ts_wit(awal), _ts_wit(akhir)):
        utama[waktu.date()] = {"nama": FASE[k], "kode": k, "jam": waktu.strftime("%H:%M")}
    terbit = {e.date: e for e in SunMoonEvent.objects.filter(city=nama_kota, date__gte=awal, date__lt=akhir)}
    hari_list = []
    for d, e, pct in elongasi_harian(tanggal):
        ev = terbit.get(d)
        hari_list.append({
            "tanggal": d.isoformat(), "hari": d.day, "minggu": d.weekday(), "elongasi": round(e, 1), "terang": pct,
            "path": ikon_path(e), "utama": utama.get(d),
            "terbit": ev.moon_rise.astimezone(WIT).strftime("%H:%M") if ev and ev.moon_rise else None,
            "terbenam": ev.moon_set.astimezone(WIT).strftime("%H:%M") if ev and ev.moon_set else None,
        })
    hasil = {"hari": hari_list, "kosong_awal": tanggal[0].weekday(),
             "utama": [{"tanggal": d.isoformat(), **v} for d, v in sorted(utama.items())]}
    cache.set(kunci, hasil, 30 * 86400)
    return hasil


def hari_ini(nama_kota):
    from skyfield import almanac
    ts, eph = _eph()
    now = ts.now()
    e = float(almanac.moon_phase(eph, now).degrees)
    terang = round(float(almanac.fraction_illuminated(eph, "moon", now)) * 100)
    lalu = fase_utama(ts.tt_jd(now.tt - 30), now)
    baru = [w for w, k in lalu if k == 0]
    umur = (dt.datetime.now(WIT) - baru[-1]).total_seconds() / 86400 if baru else None
    nanti = fase_utama(now, ts.tt_jd(now.tt + 30))[:2]
    return {"elongasi": round(e, 1), "terang": terang, "path": ikon_path(e, r=46, cx=50, cy=50),
            "umur": round(umur, 1) if umur is not None else None,
            "fase": _nama_fase(e),
            "berikut": [{"nama": FASE[k], "waktu": w.isoformat()} for w, k in nanti]}


def _nama_fase(e):
    e %= 360
    for batas, nama in ((10, "Bulan Baru"), (80, "Sabit Muda"), (100, "Kuartal Pertama"), (170, "Cembung Awal"),
                        (190, "Purnama"), (260, "Cembung Akhir"), (280, "Kuartal Ketiga"), (350, "Sabit Tua")):
        if e < batas:
            return nama
    return "Bulan Baru"


# --- Gerhana Bulan ----------------------------------------------------------------------------------------

def _alt(observer, body, t):
    return observer.at(t).observe(body).apparent().altaz()[0].degrees


def gerhana_bulan(tahun, c):
    from skyfield import eclipselib
    ts, eph = _eph()
    t, jenis, det = eclipselib.lunar_eclipses(ts.utc(tahun, 1, 1), ts.utc(tahun + 1, 1, 1), eph)
    out = []
    for i, ti in enumerate(t):
        nama = {0: "Gerhana Bulan Penumbra", 1: "Gerhana Bulan Sebagian", 2: "Gerhana Bulan Total"}[int(jenis[i])]
        out.append({
            "jenis": "bulan", "nama": nama, "kode": ["penumbra", "sebagian", "total"][int(jenis[i])],
            "puncak": _wit(ti).isoformat(), "magnitudo_umbra": round(float(det["umbral_magnitude"][i]), 3),
            "magnitudo_penumbra": round(float(det["penumbral_magnitude"][i]), 3),
            "lokal": _lokal_bulan(ti, c),
        })
    return out


def _lokal_bulan(ti, c):
    """Keterlihatan gerhana Bulan dari satu titik: tinggi Bulan 1,5 jam sebelum, saat, dan sesudah puncak."""
    from skyfield.api import wgs84
    ts, eph = _eph()
    obs = eph["earth"] + wgs84.latlon(c["lat"], c["lon"])
    sekitar = ts.tt_jd([ti.tt - 1.5 / 24, ti.tt, ti.tt + 1.5 / 24])
    alt = _alt(obs, eph["moon"], sekitar)
    if alt[1] > 0:
        lihat = "terlihat" if min(alt) > 0 else "terlihat sebagian (Bulan terbit/terbenam saat gerhana)"
    else:
        lihat = "terlihat sebagian (Bulan terbit/terbenam saat gerhana)" if max(alt) > 0 else "tidak terlihat"
    return {"status": lihat, "tinggi_bulan": round(float(alt[1]), 1)}


# --- Gerhana Matahari ---------------------------------------------------------------------------------------

def _vek(t):
    """Posisi geosentrik Matahari dan Bulan (km, larik 3×N)."""
    ts, eph = _eph()
    bumi = eph["earth"].at(t)
    return bumi.observe(eph["sun"]).position.km, bumi.observe(eph["moon"]).position.km


def _gamma(S, M):
    """Jarak sumbu bayangan ke pusat Bumi (km) dan parameter s titik terdekat (dari Bulan, arah ke Bumi)."""
    import numpy as np
    u = (M - S) / np.linalg.norm(M - S, axis=0)
    s0 = -np.sum(M * u, axis=0)
    titik = M + s0 * u
    return np.linalg.norm(titik, axis=0), s0, u


def _global_matahari(t_baru):
    """Jenis gerhana Matahari global di sekitar bulan baru, atau None."""
    import numpy as np
    ts, _ = _eph()
    jd = t_baru.tt + np.arange(-360, 361, 5) / 1440.0
    S, M = _vek(ts.tt_jd(jd))
    g, _, _ = _gamma(S, M)
    i = int(np.argmin(g))
    jd2 = jd[i] + np.arange(-6, 6.01, 0.25) / 1440.0
    t2 = ts.tt_jd(jd2)
    S, M = _vek(t2)
    g, s0, u = _gamma(S, M)
    i = int(np.argmin(g))
    S, M, s0i, ui, gi = S[:, i], M[:, i], s0[i], u[:, i], g[i]
    jarak_sm = float(np.linalg.norm(M - S))
    l1 = R_BULAN + s0i * (R_MATAHARI + R_BULAN) / jarak_sm          # jari-jari penumbra di bidang dasar
    if gi > R_BUMI + l1:
        return None
    jenis = "sebagian"
    if gi < R_BUMI:
        b = float(np.dot(M, ui))
        c_ = float(np.dot(M, M)) - R_BUMI ** 2
        s = -b - math.sqrt(max(b * b - c_, 0.0))                     # titik tembus pertama (sisi Bulan)
        P = M + s * ui
        bulan = math.asin(R_BULAN / float(np.linalg.norm(M - P)))
        matahari = math.asin(R_MATAHARI / float(np.linalg.norm(S - P)))
        jenis = "total" if bulan > matahari else "cincin"
    return {"jenis": jenis, "puncak": t2[i], "gamma": round(gi / R_BUMI, 4)}


def _lokal_matahari(t_puncak, c):
    import numpy as np
    from skyfield.api import wgs84
    ts, eph = _eph()
    obs = eph["earth"] + wgs84.latlon(c["lat"], c["lon"])
    jd = t_puncak.tt + np.arange(-300, 301, 1) / 1440.0
    t = ts.tt_jd(jd)
    o = obs.at(t)
    sun, moon = o.observe(eph["sun"]).apparent(), o.observe(eph["moon"]).apparent()
    sep = sun.separation_from(moon).radians
    rs = np.arcsin(R_MATAHARI / sun.distance().km)
    rm = np.arcsin(R_BULAN / moon.distance().km)
    alt = sun.altaz()[0].degrees
    tumpang = sep < rs + rm
    if not tumpang.any():
        return {"status": "tidak terlihat (jalur gerhana tidak melewati kota ini)"}
    idx = np.where(tumpang)[0]
    terlihat = tumpang & (alt > -0.83)
    i = int(np.argmin(np.where(tumpang, sep, np.inf)))
    mag = float((rs[i] + rm[i] - sep[i]) / (2 * rs[i]))
    tutup = _ketertutupan(float(rs[i]), float(rm[i]), float(sep[i]))
    jenis = "sebagian"
    if sep[i] < abs(rm[i] - rs[i]):
        jenis = "total" if rm[i] > rs[i] else "cincin"
    if not terlihat.any():
        return {"status": "tidak terlihat (Matahari di bawah ufuk)"}
    elif terlihat.all() or (alt[idx[0]] > -0.83 and alt[idx[-1]] > -0.83):
        status = "terlihat"
    else:
        status = "terlihat sebagian (saat Matahari terbit/terbenam)"
    return {
        "status": status, "jenis": jenis, "mulai": _wit(t[int(idx[0])]).isoformat(),
        "puncak": _wit(t[i]).isoformat(), "selesai": _wit(t[int(idx[-1])]).isoformat(),
        "magnitudo": round(mag, 3), "ketertutupan": round(tutup * 100, 1), "tinggi_matahari": round(float(alt[i]), 1),
    }


def _ketertutupan(rs, rm, d):
    """Fraksi luas piringan Matahari yang tertutup Bulan."""
    if d >= rs + rm:
        return 0.0
    if d <= abs(rm - rs):
        return 1.0 if rm >= rs else (rm * rm) / (rs * rs)
    a1 = rs * rs * math.acos((d * d + rs * rs - rm * rm) / (2 * d * rs))
    a2 = rm * rm * math.acos((d * d + rm * rm - rs * rs) / (2 * d * rm))
    a3 = 0.5 * math.sqrt(max(0.0, (-d + rs + rm) * (d + rs - rm) * (d - rs + rm) * (d + rs + rm)))
    return (a1 + a2 - a3) / (math.pi * rs * rs)


def gerhana_matahari(tahun, c):
    ts, _ = _eph()
    out = []
    for waktu, k in fase_utama(ts.utc(tahun, 1, 1) - 0.0, ts.utc(tahun + 1, 1, 1)):
        if k != 0:
            continue
        g = _global_matahari(ts.from_datetime(waktu))
        if not g:
            continue
        nama = {"total": "Gerhana Matahari Total", "cincin": "Gerhana Matahari Cincin",
                "sebagian": "Gerhana Matahari Sebagian"}[g["jenis"]]
        out.append({"jenis": "matahari", "nama": nama, "kode": g["jenis"], "puncak": _wit(g["puncak"]).isoformat(),
                    "lokal": _lokal_matahari(g["puncak"], c)})
    return out


def gerhana(tahun, nama_kota):
    kunci = f"langit:v{VERSI}:gerhana:{tahun}:{nama_kota}"
    hasil = cache.get(kunci)
    if hasil is None:
        c = kota(nama_kota)
        hasil = sorted(gerhana_bulan(tahun, c) + gerhana_matahari(tahun, c), key=lambda g: g["puncak"])
        cache.set(kunci, hasil, 30 * 86400)
    return hasil


# --- Hisab hilal ------------------------------------------------------------------------------------------

def hilal(tahun, bulan, nama_kota):
    """Data hisab untuk tiap ijtimak (bulan baru) yang jatuh pada bulan Masehi ini."""
    kunci = f"langit:v{VERSI}:hilal:{tahun}:{bulan}:{nama_kota}"
    hasil = cache.get(kunci)
    if hasil is not None:
        return hasil
    c = kota(nama_kota)
    awal = dt.date(tahun, bulan, 1)
    akhir = awal + dt.timedelta(days=calendar.monthrange(tahun, bulan)[1])
    hasil = []
    for waktu, k in fase_utama(_ts_wit(awal), _ts_wit(akhir)):
        if k != 0:
            continue
        h = hilal_lokasi(waktu, c)
        if h:
            hasil.append(h)
    cache.set(kunci, hasil, 30 * 86400)
    return hasil


def hilal_lokasi(waktu, c):
    """Data hisab hilal pada hari ijtimak `waktu` (datetime WIT) untuk titik c {'lat', 'lon'}: saat Matahari terbenam,
    tinggi pusat Bulan toposentrik (refraksi standar), elongasi geosentrik, umur Bulan, terbenam Bulan, lama hilal di
    atas ufuk, dan iluminasi. None bila Matahari tidak terbenam pada hari itu."""
    from skyfield import almanac
    from skyfield.api import wgs84
    ts, eph = _eph()
    obs = eph["earth"] + wgs84.latlon(c["lat"], c["lon"])
    hari = waktu.date()
    t_set, _ok = almanac.find_settings(obs, eph["sun"], _ts_wit(hari, 12), _ts_wit(hari + dt.timedelta(days=1)))
    if not len(t_set):
        return None
    ts_ = t_set[0]
    o = obs.at(ts_)
    bulan_ap = o.observe(eph["moon"]).apparent()
    alt = float(bulan_ap.altaz("standard")[0].degrees)
    geo = eph["earth"].at(ts_)                         # elongasi geosentrik, sesuai kriteria MABIMS
    elong = float(geo.observe(eph["sun"]).apparent().separation_from(geo.observe(eph["moon"]).apparent()).degrees)
    umur = (_wit(ts_) - waktu).total_seconds() / 3600
    # hari ijtimak: Bulan terbenam paling lama beberapa jam dari Matahari, cukup dicari ±6 jam
    m_set, _ok = almanac.find_settings(obs, eph["moon"], ts.tt_jd(ts_.tt - 0.25), ts.tt_jd(ts_.tt + 0.25))
    terbenam_bulan = None
    if len(m_set):
        terbenam_bulan = min(m_set, key=lambda t: abs(t.tt - ts_.tt))
    iluminasi = float(almanac.fraction_illuminated(eph, "moon", ts_)) * 100
    th, bl, _ = hijriah_tabular(hari + dt.timedelta(days=2))
    return {
        "ijtimak": waktu.isoformat(), "maghrib": _wit(ts_).isoformat(), "tinggi": round(alt, 2),
        "elongasi": round(elong, 2), "umur_jam": round(umur, 1),
        "mabims": alt >= 3 and elong >= 6.4, "ijtimak_sebelum_maghrib": umur > 0,
        "bulan_hijriah": f"{HIJRIAH[bl]} {th} H",
        "terbenam_bulan": _wit(terbenam_bulan).isoformat() if terbenam_bulan is not None else None,
        "lama_menit": round((terbenam_bulan.tt - ts_.tt) * 1440, 1) if terbenam_bulan is not None else None,
        "iluminasi": round(iluminasi, 2),
    }


def gerhana_lokasi(tahun, daftar):
    """Semua gerhana pada tahun ini dengan keadaan lokal untuk setiap titik di daftar ([{'lat', 'lon', ...}]):
    [{'jenis', 'nama', 'kode', 'puncak', 'lokal': [keadaan per titik, urutan sama dengan daftar]}]."""
    from skyfield import eclipselib
    ts, eph = _eph()
    out = []
    t, jenis, det = eclipselib.lunar_eclipses(ts.utc(tahun, 1, 1), ts.utc(tahun + 1, 1, 1), eph)
    for i, ti in enumerate(t):
        out.append({
            "jenis": "bulan", "kode": ["penumbra", "sebagian", "total"][int(jenis[i])],
            "nama": {0: "Gerhana Bulan Penumbra", 1: "Gerhana Bulan Sebagian", 2: "Gerhana Bulan Total"}[int(jenis[i])],
            "puncak": _wit(ti).isoformat(), "magnitudo_umbra": round(float(det["umbral_magnitude"][i]), 3),
            "magnitudo_penumbra": round(float(det["penumbral_magnitude"][i]), 3),
            "lokal": [_lokal_bulan(ti, c) for c in daftar],
        })
    for waktu, k in fase_utama(ts.utc(tahun, 1, 1), ts.utc(tahun + 1, 1, 1)):
        if k != 0:
            continue
        g = _global_matahari(ts.from_datetime(waktu))
        if not g:
            continue
        out.append({"jenis": "matahari", "kode": g["jenis"],
                    "nama": {"total": "Gerhana Matahari Total", "cincin": "Gerhana Matahari Cincin",
                             "sebagian": "Gerhana Matahari Sebagian"}[g["jenis"]],
                    "puncak": _wit(g["puncak"]).isoformat(),
                    "lokal": [_lokal_matahari(g["puncak"], c) for c in daftar]})
    return sorted(out, key=lambda g: g["puncak"])
