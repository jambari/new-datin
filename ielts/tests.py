import json
import tempfile
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from . import penilaian
from .models import Bagian, Kelompok, Modul, Soal, Ujian
from .views import konten_html


class NormalTest(TestCase):
    def test_bentuk_baku(self):
        self.assertEqual(penilaian.normal('  The  Boat-House. '), 'the boat house')
        self.assertEqual(penilaian.normal('0412 558 931'), '0412558931')
        self.assertEqual(penilaian.normal('1,500'), '1500')
        self.assertEqual(penilaian.normal('£45'), '45')
        self.assertEqual(penilaian.normal('Twenty-five'), 'twenty five')

    def test_band(self):
        self.assertEqual(penilaian.band(40, 'listening'), 9)
        self.assertEqual(penilaian.band(30, 'listening'), 7)
        self.assertEqual(penilaian.band(30, 'reading'), 7)
        self.assertEqual(penilaian.band(29, 'reading'), 6.5)
        self.assertEqual(penilaian.band(0, 'reading'), 0)


def buat_modul(jenis='listening'):
    u = Ujian.objects.create(nomor=99, judul='Uji')
    m = Modul.objects.create(ujian=u, jenis=jenis, durasi=30)
    b = Bagian.objects.create(modul=m, nomor=1, naskah=[['A', 'The answer is Davenport.']],
                              pembicara={'A': {'nama': 'Agent', 'suara': 'cori'}})
    k1 = Kelompok.objects.create(bagian=b, urutan=1, tipe='isian', instruksi='Write ONE WORD.',
                                 konten='Name: Rachel {1}\nPeople: {2}')
    Soal.objects.create(kelompok=k1, nomor=1, jawaban=['Davenport'], alasan='RAHASIA-ALASAN-1', bukti='Davenport')
    Soal.objects.create(kelompok=k1, nomor=2, jawaban=['3', 'three'], alasan='alasan 2')
    k2 = Kelompok.objects.create(bagian=b, urutan=2, tipe='pg_multi', instruksi='Choose TWO.',
                                 opsi=[['A', 'a'], ['B', 'b'], ['C', 'c'], ['D', 'd']])
    Soal.objects.create(kelompok=k2, nomor=3, jawaban=['B'], alasan='karena B')
    Soal.objects.create(kelompok=k2, nomor=4, jawaban=['D'], alasan='karena D')
    k3 = Kelompok.objects.create(bagian=b, urutan=3, tipe='tfng', instruksi='TFNG')
    Soal.objects.create(kelompok=k3, nomor=5, teks='Pernyataan', jawaban=['NOT GIVEN'], alasan='tidak disebut')
    return u, m


class NilaiTest(TestCase):
    def test_penilaian_dan_pg_multi(self):
        _, m = buat_modul()
        h = penilaian.nilai(m, {'1': ' davenport ', '2': 'Three', '3': 'D', '4': 'A', '5': 'not given'})
        hasil = {r['n']: r['benar'] for r in h['rincian']}
        self.assertEqual(hasil, {1: True, 2: True, 3: True, 4: False, 5: True})
        self.assertEqual(h['skor'], 4)
        self.assertEqual(h['total'], 5)
        r3 = next(r for r in h['rincian'] if r['n'] == 3)
        self.assertEqual((r3['isian'], r3['kunci'], r3['alasan']), ('D', 'B & D', 'karena D'))

    def test_pg_multi_tidak_dobel(self):
        _, m = buat_modul()
        h = penilaian.nilai(m, {'3': 'B', '4': 'B'})          # huruf sama dua kali hanya dihitung sekali
        self.assertEqual(sum(r['benar'] for r in h['rincian'] if r['n'] in (3, 4)), 1)

    def test_masukan_aneh(self):
        _, m = buat_modul()
        self.assertEqual(penilaian.nilai(m, ['bukan', 'dict'])['skor'], 0)
        self.assertEqual(penilaian.nilai(m, {'1': 'x' * 10000})['skor'], 0)


@override_settings(SECURE_SSL_REDIRECT=False)
class ViewTest(TestCase):
    def test_konten_di_escape(self):
        k = Kelompok(tipe='isian', konten='# <b>Judul</b>\n- a {7} b\nKol 1 | Kol 2\n<script>x</script> | {8}')
        html = konten_html(k)
        self.assertIn('&lt;b&gt;Judul&lt;/b&gt;', html)
        self.assertNotIn('<script>', html)
        self.assertIn('name="q7"', html)
        self.assertIn('<table>', html)

    def test_halaman_tidak_membocorkan_kunci(self):
        u, m = buat_modul()
        for jenis, _ in Modul.JENIS[1:]:
            Modul.objects.create(ujian=u, jenis=jenis, durasi=60)
        r = self.client.get(reverse('ielts:modul', args=[99, 'listening']))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn('name="q1"', html)
        for rahasia in ('RAHASIA-ALASAN-1', 'Davenport', 'NOT GIVEN"]', 'karena B'):
            self.assertNotIn(rahasia, html)
        self.assertEqual(self.client.get(reverse('ielts:index')).status_code, 200)
        self.assertEqual(self.client.get(reverse('ielts:ujian', args=[99])).status_code, 200)
        self.assertEqual(self.client.get(reverse('ielts:modul', args=[99, 'salah'])).status_code, 404)

    def test_selesai(self):
        buat_modul()
        url = reverse('ielts:selesai', args=[99, 'listening'])
        self.assertEqual(self.client.get(url).status_code, 405)
        r = self.client.post(url, json.dumps({'jawaban': {'1': 'Davenport'}}), content_type='application/json')
        d = r.json()
        self.assertEqual(d['skor'], 1)
        self.assertEqual(d['rincian'][0]['alasan'], 'RAHASIA-ALASAN-1')
        self.assertEqual(d['naskah'][0]['baris'], [{'nama': 'Agent', 'teks': 'The answer is Davenport.'}])
        self.assertEqual(self.client.post(url, 'bukan json', content_type='application/json').status_code, 400)

    def test_tidak_terbit_404(self):
        u, _ = buat_modul()
        u.terbit = False
        u.save()
        self.assertEqual(self.client.get(reverse('ielts:ujian', args=[99])).status_code, 404)
        self.assertEqual(self.client.get(reverse('ielts:modul', args=[99, 'listening'])).status_code, 404)

    def test_menu_utilitas(self):
        r = self.client.get(reverse('utilitas:index'))
        self.assertContains(r, reverse('ielts:index'))


@override_settings(SECURE_SSL_REDIRECT=False, MEDIA_ROOT=tempfile.mkdtemp())
class MuatTest(TestCase):
    def test_muat_semua_ujian_json(self):
        out = StringIO()
        call_command('muat_ielts', stdout=out, stderr=StringIO())
        n = Ujian.objects.count()
        self.assertGreater(n, 0)
        for u in Ujian.objects.all():
            for jenis in ('listening', 'reading'):
                m = u.modul.get(jenis=jenis)
                nomor = sorted(Soal.objects.filter(kelompok__bagian__modul=m).values_list('nomor', flat=True))
                self.assertEqual(nomor, list(range(1, 41)))
            self.assertEqual(u.modul.count(), 4)
        call_command('muat_ielts', stdout=out, stderr=StringIO())          # kedua kali: tidak menggandakan
        self.assertEqual(Ujian.objects.count(), n)
        for u in Ujian.objects.all():
            for jenis, _ in Modul.JENIS:
                self.assertEqual(self.client.get(reverse('ielts:modul', args=[u.nomor, jenis])).status_code, 200)
            r = self.client.post(reverse('ielts:selesai', args=[u.nomor, 'reading']), '{}',
                                 content_type='application/json')
            self.assertEqual(r.json()['total'], 40)
