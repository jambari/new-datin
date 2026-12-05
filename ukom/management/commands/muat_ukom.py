"""Muat paket latihan uji kompetensi dari ukom/data/paket-NN.json ke basis data.

  manage.py muat_ukom               # tambahkan paket yang belum ada
  manage.py muat_ukom --ganti 3 7   # ganti paket 3 dan 7 dari JSON (suntingan admin pada paket itu hilang)
  manage.py muat_ukom --periksa     # validasi JSON saja, tanpa menulis

Format JSON (ringkas agar mudah ditulis):
  {"nomor": 1, "judul": ..., "jabatan": "analis_geofisika", "jenjang": "ahli_muda", "tema": ...,
   "soal": [{"k": "T", "t": "topik", "q": "soal", "o": [5 pilihan], "p": "pembahasan"}, ...]}
  k: T = teknis, M = manajerial, S = sosial kultural.
  o: teknis → pilihan pertama adalah jawaban benar; manajerial/sosial kultural → urut dari nilai 5 sampai 1.
Saat dimuat, urutan pilihan diacak secara tetap (benih = nomor paket + nomor soal) lalu diberi huruf A–E, sehingga
letak kunci tersebar dan hasilnya sama setiap kali dimuat. Pembahasan jangan merujuk huruf pilihan.
"""
import json
import random
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ukom.models import Paket, Soal

DATA = Path(__file__).resolve().parents[2] / 'data'
HURUF = 'ABCDE'
KOMP = {'T': Soal.TEKNIS, 'M': Soal.MANAJERIAL, 'S': Soal.SOSIAL}
JUMLAH = {'T': 60, 'M': 25, 'S': 15}
BATAS_PANJANG = 0.35
# Kompetensi manajerial dan sosial kultural ASN (PermenPANRB 38/2017)
MANAJERIAL = {'Integritas', 'Kerjasama', 'Komunikasi', 'Orientasi pada Hasil', 'Pelayanan Publik',
              'Pengembangan Diri dan Orang Lain', 'Mengelola Perubahan', 'Pengambilan Keputusan'}
SOSIAL = {'Perekat Bangsa'}
JENJANG_BOLEH = {
    'pranata': {'mahir', 'penyelia'},
    'analis_geofisika': {'ahli_muda', 'ahli_madya', 'ahli_utama'},
    'analis_mk': {'ahli_muda', 'ahli_madya', 'ahli_utama'},
    'instrumentasi': {'ahli_muda', 'ahli_madya', 'ahli_utama'},
}


def periksa(p, nama):
    """Kembalikan daftar masalah pada satu paket JSON (kosong bila valid)."""
    m = []
    if p.get('jabatan') not in JENJANG_BOLEH:
        m.append(f'jabatan tidak dikenal {p.get("jabatan")!r}')
    elif p.get('jenjang') not in JENJANG_BOLEH[p['jabatan']]:
        m.append(f'jenjang {p.get("jenjang")!r} tidak sah untuk {p["jabatan"]}')
    if not p.get('judul') or len(p['judul']) > 120:
        m.append('judul kosong atau > 120 karakter')
    if len(p.get('tema', '')) > 300:
        m.append('tema > 300 karakter')
    soal = p.get('soal', [])
    hitung = {k: sum(1 for s in soal if s.get('k') == k) for k in JUMLAH}
    if hitung != JUMLAH or len(soal) != sum(JUMLAH.values()):
        m.append(f'komposisi soal harus {JUMLAH}, ada {hitung} (total {len(soal)})')
    teks = set()
    for i, s in enumerate(soal, 1):
        tag = f'soal {i}'
        if s.get('k') not in KOMP:
            m.append(f'{tag}: k harus T/M/S')
            continue
        o = s.get('o', [])
        if len(o) != 5 or any(not str(x).strip() for x in o) or len({x.strip().lower() for x in o}) != 5:
            m.append(f'{tag}: harus 5 pilihan berbeda dan tidak kosong')
        if not s.get('q', '').strip() or not s.get('p', '').strip():
            m.append(f'{tag}: soal/pembahasan kosong')
        if not s.get('t') or len(s['t']) > 80:
            m.append(f'{tag}: topik kosong atau > 80 karakter')
        if s['k'] == 'M' and s.get('t') not in MANAJERIAL:
            m.append(f'{tag}: topik manajerial tidak dikenal {s.get("t")!r}')
        if s['k'] == 'S' and s.get('t') not in SOSIAL:
            m.append(f'{tag}: topik sosial kultural harus Perekat Bangsa')
        kunci = ' '.join(s.get('q', '').lower().split())
        if kunci in teks:
            m.append(f'{tag}: soal ganda')
        teks.add(kunci)
        for h in HURUF:
            if f'pilihan {h.lower()} ' in s.get('p', '').lower() or f'opsi {h.lower()} ' in s.get('p', '').lower():
                m.append(f'{tag}: pembahasan merujuk huruf pilihan ({h}); huruf berubah saat diacak')
    # Jawaban benar/terbaik tidak boleh mudah ditebak sebagai pilihan terpanjang atau terpendek (peluang acak 20%).
    for k in JUMLAH:
        grup = [s['o'] for s in soal if s.get('k') == k and len(s.get('o', [])) == 5]
        for arah, cocok in (('terpanjang', lambda a, b: a > b), ('terpendek', lambda a, b: a < b)):
            n = sum(1 for o in grup if all(cocok(len(o[0]), len(x)) for x in o[1:]))
            if grup and n / len(grup) > BATAS_PANJANG:
                m.append(f'{KOMP[k]}: jawaban terbaik adalah pilihan {arah} pada {n}/{len(grup)} soal '
                         f'(maks {BATAS_PANJANG:.0%}); variasikan panjang pilihan')
    return [f'{nama}: {x}' for x in m]


def susun(nomor_paket, n, s):
    """Acak pilihan secara tetap, kembalikan (opsi, nilai)."""
    urut = list(range(5))
    random.Random(f'ukom-{nomor_paket}-{n}').shuffle(urut)
    opsi = [[HURUF[i], s['o'][j].strip()] for i, j in enumerate(urut)]
    if s['k'] == 'T':
        nilai = {HURUF[urut.index(0)]: 1}
    else:
        nilai = {HURUF[i]: 5 - j for i, j in enumerate(urut)}
    return opsi, nilai


class Command(BaseCommand):
    help = 'Muat paket latihan uji kompetensi JF MKG dari ukom/data/paket-*.json'

    def add_arguments(self, parser):
        parser.add_argument('--ganti', nargs='*', type=int, metavar='NOMOR',
                            help='Ganti paket bernomor ini dari JSON (tanpa nomor: semua).')
        parser.add_argument('--periksa', action='store_true', help='Validasi saja.')

    def handle(self, *args, **opts):
        ganti = opts.get('ganti')
        berkas = sorted(DATA.glob('paket-*.json'))
        if not berkas:
            raise CommandError(f'Tidak ada paket-*.json di {DATA}')
        data, masalah, nomor = [], [], set()
        for f in berkas:
            p = json.loads(f.read_text())
            masalah += periksa(p, f.name)
            if p.get('nomor') in nomor:
                masalah.append(f'{f.name}: nomor paket {p.get("nomor")} ganda')
            nomor.add(p.get('nomor'))
            data.append(p)
        if masalah:
            raise CommandError('JSON tidak valid:\n  ' + '\n  '.join(masalah))
        self.stdout.write(f'{len(data)} paket valid.')
        if opts.get('periksa'):
            return
        for p in data:
            ada = Paket.objects.filter(nomor=p['nomor']).first()
            if ada and (ganti is None or (ganti and p['nomor'] not in ganti)):
                continue
            with transaction.atomic():
                if ada:
                    ada.delete()
                self._buat(p)
            self.stdout.write(self.style.SUCCESS(f'Paket {p["nomor"]:02d} {"diganti" if ada else "dibuat"}.'))

    def _buat(self, p):
        pk = Paket.objects.create(nomor=p['nomor'], judul=p['judul'], jabatan=p['jabatan'], jenjang=p['jenjang'],
                                  tema=p.get('tema', ''))
        # urutan tetap: teknis, manajerial, lalu sosial kultural
        urut = [s for k in 'TMS' for s in p['soal'] if s['k'] == k]
        Soal.objects.bulk_create([
            Soal(paket=pk, nomor=n, kompetensi=KOMP[s['k']], topik=s['t'], teks=s['q'].strip(),
                 opsi=o, nilai=v, pembahasan=s['p'].strip())
            for n, s in enumerate(urut, 1) for o, v in [susun(p['nomor'], n, s)]])
        return pk
