"""Data halaman publik Peta Sesar di Indonesia (/peta-sesar/).

Garis sesar digambar di peramban dari gempa/static/gjson/indofaults.js (PuSGeN 2024, sama dengan layer peta
lain); modul ini hanya menyiapkan pelengkap per fitur, dengan urutan indeks yang sama dengan berkas itu:
  * spesifikasi (nama Indonesia, segmen, tipe, kode, Mmaks, laju geser, panjang, wilayah);
  * perkiraan guncangan bila sesar menghasilkan gempa sebesar Mmaks-nya, di jalur sesar dan pada 25/50 km,
    dengan persamaan yang sama dengan Cek Risiko Gempa (Atkinson, Worden & Wald 2014);
  * gempa merusak (repository.GempaMemusak) yang episenternya ≤ RADIUS_KM dari jalur sesar dan kedalamannya
    < 60 km (atau tidak diketahui). Ini kedekatan lokasi, bukan penetapan sumber gempa;
  * zona megathrust PuSGeN dengan gempa merusak yang episenternya di dalam zona.
Hasil di-cache 6 jam (katalog gempa merusak jarang berubah).
"""
import json
import math
import re

from django.core.cache import cache

from gempa import faults as F
from utilitas.gempa_lokasi import MMI_DAMPAK, ROMAWI, mmi_aww14

RADIUS_KM = 50
JARAK_SKENARIO = (0, 25, 50)
CACHE_KEY = 'theme:peta_sesar:v1'
WILAYAH = {'Sumatra': 'Sumatra', 'Java': 'Jawa–Bali', 'Kalimantan': 'Kalimantan', 'Sulawesi': 'Sulawesi',
           'Sulawesiaa': 'Sulawesi', 'NT-Banda': 'Nusa Tenggara–Banda', 'NMaluku-Papua': 'Maluku Utara–Papua'}


def _nama(p):
    return F.nama_struktur(p['nama']) if p.get('nama') else F.TIPE[p['tipe']].capitalize()


def _skenario(mmax):
    if not mmax:
        return []
    out = []
    for d in JARAK_SKENARIO:
        i = int(round(mmi_aww14(float(mmax), d)))
        out.append({'km': d, 'mmi': ROMAWI[i], 'dampak': MMI_DAMPAK[i]})
    return out


def _gempa_merusak():
    from repository.models import GempaMemusak
    from utilitas.gempa_lokasi import _tahun
    out = []
    for g in GempaMemusak.objects.filter(latitude__isnull=False, longitude__isnull=False).order_by('no'):
        korban = re.sub(r'\s+', ' ', g.korban_kerusakan or '').strip()
        out.append({
            'pk': g.pk, 'lat': g.latitude, 'lon': g.longitude, 'h': g.depth_km,
            'tgl': g.tanggal_text or (g.tanggal.isoformat() if g.tanggal else ''), 'th': _tahun(g),
            'm': g.magnitude, 'w': g.wilayah, 'ts': bool(g.tsunami),
            'k': korban[:180] + ('…' if len(korban) > 180 else ''),
        })
    return out


def _jarak_sesar(lat, lon, radius):
    """{indeks fitur: jarak km} untuk sesar yang jalurnya ≤ radius dari titik."""
    k = math.cos(math.radians(lat))
    best = {}
    for x1, y1, x2, y2, i in F._candidates(lat, lon, k, radius):
        ax, ay, dx, dy = (x1 - lon) * k, y1 - lat, (x2 - x1) * k, y2 - y1
        seg2 = dx * dx + dy * dy
        t = 0.0 if seg2 == 0 else min(1.0, max(0.0, -(ax * dx + ay * dy) / seg2))
        d2 = (ax + t * dx) ** 2 + (ay + t * dy) ** 2
        if d2 < best.get(i, float('inf')):
            best[i] = d2
    return {i: math.sqrt(d2) * 111.2 for i, d2 in best.items() if math.sqrt(d2) * 111.2 <= radius}


def hitung():
    props = F._lines()[0]
    gempa = _gempa_merusak()
    dekat = {i: [] for i in range(len(props))}
    for g in gempa:
        if g['h'] is not None and g['h'] >= F.INTERMEDIATE_KM:
            continue
        for i, km in _jarak_sesar(g['lat'], g['lon'], RADIUS_KM).items():
            dekat[i].append((g['pk'], round(km)))
    urut_tahun = {g['pk']: g['th'] or 0 for g in gempa}

    sesar = []
    for i, p in enumerate(props):
        daftar = sorted(dekat[i], key=lambda x: -urut_tahun[x[0]])
        sesar.append({
            'n': _nama(p), 's': p['segmen'] if p.get('segmen') and p['segmen'] != p['nama'] else '',
            'asli': p.get('nama') or '', 't': F.tipe_sesar(p), 'j': p['tipe'], 'k': p.get('kode') or '',
            'm': p.get('mmax'), 'sr': p.get('sliprate'), 'p': p.get('panjang_km'),
            'w': WILAYAH.get(p.get('wilayah'), p.get('wilayah') or ''),
            'mmi': _skenario(p.get('mmax')), 'g': [[pk, km] for pk, km in daftar],
        })

    mega_geo = json.loads(F.MEGATHRUST.read_text())
    for f, (nama, rings) in zip(mega_geo['features'], F._zones()):
        di_dalam = [g for g in gempa if any(F._inside(g['lon'], g['lat'], r) for r in rings)]
        f['properties'] = {'n': F.nama_megathrust(nama),
                           'g': [g['pk'] for g in sorted(di_dalam, key=lambda g: -(g['th'] or 0))]}

    dipakai = {pk for s in sesar for pk, _ in s['g']} | {pk for f in mega_geo['features'] for pk in f['properties']['g']}
    return {
        'sesar': sesar,
        'mega': mega_geo,
        'gempa': {g['pk']: {k: v for k, v in g.items() if k != 'pk'} for g in gempa if g['pk'] in dipakai},
        'radius': RADIUS_KM,
        'jumlah_gempa': len(gempa),
    }


def data():
    d = cache.get(CACHE_KEY)
    if d is None:
        d = hitung()
        cache.set(CACHE_KEY, d, 6 * 3600)
    return d


def daftar_wilayah(d):
    """[(wilayah, [{nama, segmen, mmax_maks, tipe}])] untuk daftar teks di bawah peta (juga untuk mesin pencari)."""
    grup = {}
    for s in d['sesar']:
        g = grup.setdefault(s['w'] or 'Lainnya', {})
        e = g.setdefault(s['n'], {'nama': s['n'], 'segmen': 0, 'mmax': None, 'tipe': set(), 'merusak': set()})
        e['segmen'] += 1
        if s['m'] and (e['mmax'] is None or s['m'] > e['mmax']):
            e['mmax'] = s['m']
        e['tipe'].add(s['t'])
        e['merusak'].update(pk for pk, _ in s['g'])
    urutan = ['Sumatra', 'Jawa–Bali', 'Kalimantan', 'Sulawesi', 'Nusa Tenggara–Banda', 'Maluku Utara–Papua']
    out = []
    for w in sorted(grup, key=lambda w: urutan.index(w) if w in urutan else 99):
        out.append((w, [dict(e, tipe=', '.join(sorted(e['tipe'])), merusak=len(e['merusak']))
                        for e in sorted(grup[w].values(), key=lambda e: e['nama'])]))
    return out
