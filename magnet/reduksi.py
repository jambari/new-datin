"""Reduksi pengamatan absolut theodolit MinGeo (skala grad) menjadi D, I, dan F.

Bacaan lingkaran dalam grad (400 grad = 360°). Rumus mengikuti cara yang sama dengan form Bartington:
- Titik tetap: rata-rata bacaan CR (teleskop kanan) dan CL (kiri) di awal dan akhir sesi. CL berselisih 200 grad
  dari CR; bacaan CL yang tercatat tanpa selisih itu (salah ketik 109,7 untuk 309,7) tetap terbaca benar karena
  setiap bacaan dibawa ke dekat CR modulo 200 grad.
- Meridian magnet: rata-rata empat posisi sensor (WU, ED, WD, EU), juga modulo 200 grad sehingga kesalahan
  kolimasi dan offset sensor saling meniadakan.
- D = azimut titik tetap + (meridian − titik tetap) − 90°, dibawa ke rentang −90°…90°.
- I = −rata-rata(180 − NU, 360 − SD, ND − 180, SU) dalam derajat (SOP BMKG, belahan bumi selatan negatif).
- F = rata-rata empat bacaan magnetometer proton pada posisi inklinasi.
Hasilnya nilai sesaat saat pengukuran (tanpa koreksi baseline variometer).
"""
import math

GRAD = 0.9                                         # derajat per grad
AZIMUT_TT = 98 + 45 / 60 + 31 / 3600               # azimut titik tetap JYP (sama dengan yang dikirim ke form BMKG)
POSISI_D = ("WU", "ED", "WD", "EU")
POSISI_I = ("NU", "SD", "ND", "SU")


def _f(v):
    try:
        x = float(str(v).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _bacaan(readings, key):
    r = (readings or {}).get(key)
    return _f(r.get("circ")) if isinstance(r, dict) else None


def _dekat(x, acuan, periode=200.0):
    """Geser x dengan kelipatan `periode` hingga sedekat mungkin ke `acuan`."""
    return x - round((x - acuan) / periode) * periode


def reduksi_mingeo(cr_awal, cl_awal, cr_akhir, cl_akhir, deklinasi_readings, inklinasi_readings,
                   azimut_tt=AZIMUT_TT):
    """{'declination', 'inclination', 'total_intensity'} (float) atau None bila bacaan belum lengkap."""
    tt = [_f(v) for v in (cr_awal, cr_akhir, cl_awal, cl_akhir)]
    dek = [_bacaan(deklinasi_readings, k) for k in POSISI_D]
    ink = [_bacaan(inklinasi_readings, k) for k in POSISI_I]
    if tt[0] is None or None in dek or None in ink:
        return None
    tt = [v for v in tt if v is not None]
    acuan = tt[0]
    titik_tetap = sum(_dekat(v, acuan) for v in tt) / len(tt)
    meridian = sum(_dekat(v, dek[0]) for v in dek) / 4
    d = (azimut_tt + (meridian - titik_tetap) * GRAD - 90.0) % 180.0
    if d > 90.0:
        d -= 180.0
    nu, sd, nd, su = (v * GRAD for v in ink)
    i = -((180.0 - nu) + (360.0 - sd) + (nd - 180.0) + su) / 4
    if not -90.0 < i < 90.0:
        return None
    f = [_f(((inklinasi_readings or {}).get(k) or {}).get("ftotal")) for k in POSISI_I]
    f = [v for v in f if v]
    if len(f) != 4:
        return None
    return {"declination": round(d, 5), "inclination": round(i, 5), "total_intensity": round(sum(f) / 4, 2)}


def komponen(f, d, i):
    """H, Z, X, Y (nT) dari F (nT), D dan I (derajat)."""
    dr, ir = math.radians(d), math.radians(i)
    h = f * math.cos(ir)
    return {"horizontal_intensity": round(h, 2), "vertical_intensity": round(f * math.sin(ir), 2),
            "north_component": round(h * math.cos(dr), 2), "east_component": round(h * math.sin(dr), 2)}
