"""Muat ujian IELTS dari ielts/data/ujian-NN.json ke basis data.

  manage.py muat_ielts               # tambahkan ujian yang belum ada; tautkan audio/gambar baru
  manage.py muat_ielts --ganti 3 7   # ganti ujian 3 dan 7 dari JSON (suntingan admin pada ujian itu hilang)
  manage.py muat_ielts --periksa     # validasi JSON saja, tanpa menulis

Audio dibuat terpisah oleh scripts/ielts_audio.py (Piper TTS) ke MEDIA_ROOT/ielts/audio/ dan dicatat di
ielts/data/audio.json; perintah ini hanya menautkannya bila sidik naskahnya cocok.
"""
import json
import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ielts import grafik, naskah
from ielts.models import Bagian, Kelompok, Modul, Soal, Ujian

DATA = Path(__file__).resolve().parents[2] / 'data'
JUMLAH_BAGIAN = {'listening': 4, 'reading': 3, 'writing': 2, 'speaking': 3}
TIPE = {t for t, _ in Kelompok.TIPE}


def periksa(u, nama):
    """Kembalikan daftar masalah pada satu ujian JSON (kosong bila valid)."""
    masalah = []
    for jenis, n in JUMLAH_BAGIAN.items():
        if len(u.get(jenis, [])) != n:
            masalah.append(f'{jenis}: harus {n} bagian, ada {len(u.get(jenis, []))}')
    for jenis in ('listening', 'reading'):
        nomor = []
        for b in u.get(jenis, []):
            for k in b.get('kelompok', []):
                if k.get('tipe') not in TIPE:
                    masalah.append(f'{jenis} {b["nomor"]}: tipe tidak dikenal {k.get("tipe")!r}')
                huruf = {o[0] for o in k.get('opsi', [])}
                for s in k['soal']:
                    nomor.append(s['n'])
                    if not s.get('jawab') or not s.get('alasan'):
                        masalah.append(f'Q{s["n"]}: jawaban/alasan kosong')
                    if k.get('tipe') == Kelompok.ISIAN and f'{{{s["n"]}}}' not in k.get('konten', '') and not s.get('teks'):
                        masalah.append(f'Q{s["n"]}: isian tanpa tempat {{{s["n"]}}} di konten atau teks soal')
                    if k.get('tipe') in (Kelompok.COCOK, Kelompok.PILIH_KATA, Kelompok.PG_MULTI):
                        if not set(s['jawab']) <= huruf:
                            masalah.append(f'Q{s["n"]}: jawaban {s["jawab"]} tidak ada di opsi {sorted(huruf)}')
                    if k.get('tipe') == Kelompok.PG and not set(s['jawab']) <= {o[0] for o in s.get('opsi', [])}:
                        masalah.append(f'Q{s["n"]}: jawaban {s["jawab"]} tidak ada di opsi soal')
                    if k.get('tipe') == Kelompok.TFNG and not set(s['jawab']) <= {'TRUE', 'FALSE', 'NOT GIVEN'}:
                        masalah.append(f'Q{s["n"]}: jawaban TFNG tidak sah')
                    if k.get('tipe') == Kelompok.YNNG and not set(s['jawab']) <= {'YES', 'NO', 'NOT GIVEN'}:
                        masalah.append(f'Q{s["n"]}: jawaban YNNG tidak sah')
        for b in u.get(jenis, []):
            if jenis == 'listening':
                sumber = [baris[1] for baris in b.get('naskah', []) if baris[0] != 'jeda']
            else:   # satu potongan teks per simpul teks HTML, sama seperti penyorot di peramban
                sumber = [t for t in re.split(r'<[^>]+>', b.get('teks', '')) if t.strip()]
            for k in b.get('kelompok', []):
                for s in k['soal']:
                    if s.get('bukti') and not any(s['bukti'] in t for t in sumber):
                        masalah.append(f'Q{s["n"]}: bukti tidak ditemukan utuh di naskah/bacaan: {s["bukti"][:50]!r}')
        if sorted(nomor) != list(range(1, 41)):
            masalah.append(f'{jenis}: nomor soal harus 1–40 tanpa celah/ganda (ada {len(nomor)})')
    for b in u.get('listening', []):
        kode = set(b.get('pembicara', {}))
        for baris in b.get('naskah', []):
            if baris[0] != 'jeda' and baris[0] not in kode:
                masalah.append(f'listening {b["nomor"]}: pembicara {baris[0]!r} tidak didefinisikan')
                break
    return [f'{nama}: {m}' for m in masalah]


class Command(BaseCommand):
    help = 'Muat bank soal IELTS dari ielts/data/*.json'

    def add_arguments(self, parser):
        parser.add_argument('--ganti', nargs='*', type=int, metavar='NOMOR',
                            help='Ganti ujian bernomor ini dari JSON (tanpa nomor: semua).')
        parser.add_argument('--periksa', action='store_true', help='Validasi saja.')

    def handle(self, *args, **opts):
        ganti, periksa_saja = opts.get('ganti'), opts.get('periksa')
        berkas = sorted(DATA.glob('ujian-*.json'))
        if not berkas:
            raise CommandError(f'Tidak ada ujian-*.json di {DATA}')
        data, masalah = [], []
        for f in berkas:
            u = json.loads(f.read_text())
            masalah += periksa(u, f.name)
            data.append(u)
        if masalah:
            raise CommandError('JSON tidak valid:\n  ' + '\n  '.join(masalah))
        self.stdout.write(f'{len(data)} ujian valid.')
        if periksa_saja:
            return
        manifes_f = DATA / 'audio.json'
        manifes = json.loads(manifes_f.read_text()) if manifes_f.exists() else {}
        for u in data:
            ada = Ujian.objects.filter(nomor=u['nomor']).first()
            if ada and (ganti is None or (ganti and u['nomor'] not in ganti)):
                n = self._tautkan(ada, u, manifes)
                if n:
                    self.stdout.write(f'Ujian {u["nomor"]:02d}: {n} audio/gambar ditautkan.')
                continue
            with transaction.atomic():
                if ada:
                    ada.delete()
                uj = self._buat(u)
                n = self._tautkan(uj, u, manifes)
            self.stdout.write(self.style.SUCCESS(f'Ujian {u["nomor"]:02d} {"diganti" if ada else "dibuat"} '
                                                 f'({n} audio/gambar).'))

    def _buat(self, u):
        uj = Ujian.objects.create(nomor=u['nomor'], judul=u['judul'], tema=u.get('tema', ''))
        for jenis, _ in Modul.JENIS:
            m = Modul.objects.create(ujian=uj, jenis=jenis, durasi=Modul.DURASI[jenis])
            for b in u[jenis]:
                bag = Bagian.objects.create(
                    modul=m, nomor=b['nomor'], judul=b.get('judul', ''), konteks=b.get('konteks', ''),
                    teks=b.get('teks', ''), naskah=b.get('naskah', []), pembicara=b.get('pembicara', {}),
                    data=b.get('data', {}))
                for i, k in enumerate(b.get('kelompok', []), 1):
                    kel = Kelompok.objects.create(bagian=bag, urutan=i, tipe=k['tipe'], instruksi=k['instruksi'],
                                                  judul=k.get('judul', ''), konten=k.get('konten', ''),
                                                  opsi=k.get('opsi', []))
                    Soal.objects.bulk_create(
                        Soal(kelompok=kel, nomor=s['n'], teks=s.get('teks', ''), opsi=s.get('opsi', []),
                             jawaban=s['jawab'], alasan=s['alasan'], bukti=s.get('bukti', ''))
                        for s in k['soal'])
        return uj

    def _tautkan(self, uj, u, manifes):
        """Tautkan audio (dari manifes, bila sidik cocok) dan gambar grafik yang belum terpasang."""
        media = Path(settings.MEDIA_ROOT)
        n = 0
        audio = {k: s for k, s, *_ in naskah.klip_listening(u)}
        for bag in Bagian.objects.filter(modul__ujian=uj, modul__jenis='listening'):
            k = naskah.kunci_listening(uj.nomor, bag.nomor)
            m = manifes.get(k)
            if not m or m['sidik'] != audio.get(k):
                if m:
                    self.stderr.write(f'{k}: audio usang (naskah berubah); jalankan ulang scripts/ielts_audio.py')
                continue
            if bag.audio.name != m['berkas'] and (media / m['berkas']).exists():
                bag.audio.name = m['berkas']
                bag.data = dict(bag.data, detik=m.get('detik'))
                bag.save(update_fields=['audio', 'data'])
                n += 1
        sidik_s = {k: s for k, s, _ in naskah.klip_speaking(u)}
        for bag in Bagian.objects.filter(modul__ujian=uj, modul__jenis='speaking'):
            klip = []
            for i in range(1, len(naskah.teks_penguji({'nomor': bag.nomor, 'data': bag.data})) + 1):
                k = naskah.kunci_speaking(uj.nomor, bag.nomor, i)
                m = manifes.get(k)
                ok = m and m['sidik'] == sidik_s.get(k) and (media / m['berkas']).exists()
                klip.append(settings.MEDIA_URL + m['berkas'] if ok else '')
            if klip != bag.data.get('audio'):
                bag.data = dict(bag.data, audio=klip)
                bag.save(update_fields=['data'])
                n += any(klip)
        for bag in Bagian.objects.filter(modul__ujian=uj, modul__jenis='writing'):
            spek = bag.data.get('grafik')
            if not grafik.perlu_gambar(spek):
                continue
            nama = f'ielts/gambar/u{uj.nomor:02d}-w{bag.nomor}-{naskah.sidik(spek)}.png'
            if bag.gambar.name == nama:
                continue
            (media / nama).parent.mkdir(parents=True, exist_ok=True)
            if not (media / nama).exists():
                (media / nama).write_bytes(grafik.png(spek))
            bag.gambar.name = nama
            bag.save(update_fields=['gambar'])
            n += 1
        return n
