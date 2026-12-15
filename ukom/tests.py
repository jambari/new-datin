import json
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse

from . import penilaian
from .management.commands.muat_ukom import periksa, susun
from .models import Paket, Soal


def buat_paket(jenjang='ahli_muda', nomor=99):
    p = Paket.objects.create(nomor=nomor, judul='Uji', jabatan='analis_geofisika', jenjang=jenjang)
    opsi = [[h, f'pilihan {h}'] for h in 'ABCDE']
    Soal.objects.create(paket=p, nomor=1, kompetensi=Soal.TEKNIS, topik='Magnitudo', teks='T1', opsi=opsi,
                        nilai={'C': 1}, pembahasan='RAHASIA-PEMBAHASAN-1')
    Soal.objects.create(paket=p, nomor=2, kompetensi=Soal.TEKNIS, topik='Tsunami', teks='T2', opsi=opsi,
                        nilai={'A': 1}, pembahasan='p2')
    Soal.objects.create(paket=p, nomor=3, kompetensi=Soal.MANAJERIAL, topik='Integritas', teks='M1', opsi=opsi,
                        nilai={'A': 3, 'B': 5, 'C': 1, 'D': 2, 'E': 4}, pembahasan='p3')
    Soal.objects.create(paket=p, nomor=4, kompetensi=Soal.SOSIAL, topik='Perekat Bangsa', teks='S1', opsi=opsi,
                        nilai={'A': 1, 'B': 2, 'C': 3, 'D': 4, 'E': 5}, pembahasan='p4')
    return p


class NilaiTest(TestCase):
    def test_nilai_berbobot(self):
        p = buat_paket()
        h = penilaian.nilai(p, {'1': 'c', '2': 'B', '3': 'E', '4': 'E'})
        self.assertEqual(h['teknis'], {'benar': 1, 'total': 2, 'nilai': 50.0})
        self.assertEqual(h['manajerial'], {'poin': 4, 'maks': 5, 'nilai': 80.0})
        self.assertEqual(h['sosial_kultural'], {'poin': 5, 'maks': 5, 'nilai': 100.0})
        self.assertEqual(h['manajerial_sosial'], 90.0)
        self.assertEqual(h['akhir'], 62.0)                         # 0,7 × 50 + 0,3 × 90
        self.assertFalse(h['lulus'])
        r = {x['n']: x for x in h['rincian']}
        self.assertEqual((r[1]['kunci'], r[1]['pembahasan'], r[1]['nilai']), ('C', 'RAHASIA-PEMBAHASAN-1', {}))
        self.assertEqual((r[3]['kunci'], r[3]['poin'], r[3]['maks']), ('B', 4, 5))
        self.assertEqual({t['topik']: t['benar'] for t in h['topik']}, {'Magnitudo': 1, 'Tsunami': 0})

    def test_bobot_per_jenjang(self):
        p = buat_paket('ahli_utama')
        h = penilaian.nilai(p, {'1': 'C', '2': 'A', '3': 'B', '4': 'E'})
        self.assertEqual((h['akhir'], h['minimal'], h['lulus'], h['bobot_teknis']), (100.0, 80, True, 65))
        self.assertEqual(penilaian.nilai_minimal('mahir'), 70)

    def test_masukan_aneh(self):
        p = buat_paket()
        for j in (None, [], 'x', {'1': 'Z', '2': 123, '3': '', '99': 'A'}):
            h = penilaian.nilai(p, j)
            self.assertEqual((h['akhir'], h['dijawab']), (0.0, 0))


SOAL_JSON = {'k': 'T', 't': 'Topik', 'q': 'Soal {}', 'o': ['benar', 'salah', 'tidak', 'bukan', 'galat'],
             'p': 'Pembahasan.'}


def paket_json(**ubah):
    soal = []
    for k, n in (('T', 60), ('M', 25), ('S', 15)):
        for i in range(n):
            s = dict(SOAL_JSON, k=k, q=f'Soal {k}{i}')
            s['t'] = {'T': 'Topik', 'M': 'Integritas', 'S': 'Perekat Bangsa'}[k]
            soal.append(s)
    p = {'nomor': 1, 'judul': 'Uji', 'jabatan': 'analis_geofisika', 'jenjang': 'ahli_muda', 'tema': '', 'soal': soal}
    p.update(ubah)
    return p


class MuatTest(TestCase):
    def test_periksa(self):
        self.assertEqual(periksa(paket_json(), 'x'), [])
        self.assertTrue(periksa(paket_json(jenjang='mahir'), 'x'))           # analis tidak berjenjang mahir
        p = paket_json()
        p['soal'][0]['p'] = 'Lihat pilihan C sebelumnya.'
        p['soal'][1]['q'] = p['soal'][2]['q']
        p['soal'][60]['t'] = 'Kepemimpinan'
        m = ' '.join(periksa(p, 'x'))
        for kata in ('huruf pilihan', 'ganda', 'manajerial tidak dikenal'):
            self.assertIn(kata, m)
        p = paket_json()
        del p['soal'][0]
        self.assertIn('komposisi', ' '.join(periksa(p, 'x')))

    def test_jawaban_terpanjang_ditolak(self):
        p = paket_json()
        for s in p['soal'][:60]:
            s['o'] = ['jawaban benar yang sangat panjang sekali', 'b', 'c', 'd', 'e']
        self.assertIn('terpanjang', ' '.join(periksa(p, 'x')))

    def test_susun_tetap_dan_kunci_benar(self):
        s = dict(SOAL_JSON)
        o1, v1 = susun(3, 7, s)
        self.assertEqual(susun(3, 7, s), (o1, v1))
        self.assertEqual(dict(o1)[next(iter(v1))], 'benar')
        m = dict(SOAL_JSON, k='M')
        o, v = susun(3, 8, m)
        self.assertEqual(sorted(v.values()), [1, 2, 3, 4, 5])
        self.assertEqual(dict(o)[max(v, key=v.get)], 'benar')

    @override_settings(SECURE_SSL_REDIRECT=False)
    def test_muat_semua_paket_json(self):
        call_command('muat_ukom', stdout=StringIO())
        n = Paket.objects.count()
        self.assertGreater(n, 0)
        for p in Paket.objects.all():
            self.assertEqual(list(p.soal.values_list('nomor', flat=True)), list(range(1, 101)))
            self.assertEqual([p.soal.filter(kompetensi=k).count() for k, _ in Soal.KOMPETENSI], [60, 25, 15])
            kunci = p.soal.filter(kompetensi=Soal.TEKNIS).values_list('nilai', flat=True)
            self.assertGreater(len({next(iter(v)) for v in kunci}), 3)         # kunci tersebar
        call_command('muat_ukom', stdout=StringIO())                         # kedua kali: tidak menggandakan
        self.assertEqual(Paket.objects.count(), n)
        for p in Paket.objects.all():
            self.assertEqual(self.client.get(p.get_absolute_url()).status_code, 200)
            r = self.client.post(reverse('ukom:selesai', args=[p.nomor]), '{}', content_type='application/json')
            self.assertEqual(r.json()['teknis']['total'], 60)

    def test_periksa_tanpa_menulis(self):
        call_command('muat_ukom', '--periksa', stdout=StringIO())
        self.assertEqual(Paket.objects.count(), 0)


@override_settings(SECURE_SSL_REDIRECT=False)
class ViewTest(TestCase):
    def test_halaman_tidak_membocorkan_kunci(self):
        buat_paket()
        r = self.client.get(reverse('ukom:paket', args=[99]))
        self.assertContains(r, 'T1')
        self.assertNotContains(r, 'RAHASIA-PEMBAHASAN-1')
        self.assertNotContains(r, '"nilai"')

    def test_index(self):
        buat_paket()
        buat_paket(nomor=7)
        buat_paket(nomor=3)
        r = self.client.get(reverse('ukom:index'))
        self.assertContains(r, reverse('ukom:paket', args=[99]))
        self.assertContains(r, 'bukan soal resmi')
        self.assertEqual([p.nomor for p in r.context['paket']], [3, 7, 99])

    def test_selesai(self):
        buat_paket()
        url = reverse('ukom:selesai', args=[99])
        self.assertEqual(self.client.get(url).status_code, 405)
        r = self.client.post(url, json.dumps({'jawaban': {'1': 'C'}}), content_type='application/json')
        d = r.json()
        self.assertEqual(d['teknis']['benar'], 1)
        self.assertEqual(d['rincian'][0]['pembahasan'], 'RAHASIA-PEMBAHASAN-1')
        self.assertEqual(self.client.post(url, 'bukan json', content_type='application/json').status_code, 400)
        self.assertEqual(self.client.post(url, json.dumps({'x': 'a' * 40000}),
                                          content_type='application/json').status_code, 413)

    def test_pdf_pembahasan(self):
        buat_paket()
        buat_paket(nomor=7)
        d = self.client.post(reverse('ukom:selesai', args=[99]), json.dumps({'jawaban': {'1': 'C', '3': 'Z', '4': 'B'}}),
                             content_type='application/json').json()
        self.assertTrue(d['pdf'].startswith(reverse('ukom:pembahasan_pdf', args=[99]) + '?t='))
        r = self.client.get(d['pdf'])               # tanpa sesi/cookie apa pun: cukup token di URL
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertIn('attachment', r['Content-Disposition'])
        self.assertTrue(r.content.startswith(b'%PDF'))
        from . import pdf_pembahasan as pdfb
        t = d['pdf'].split('?t=')[1]
        self.assertEqual(pdfb.baca_token(pdfb.SALT_UKOM, t, 99)['j'], {'1': 'C', '4': 'B'})   # pilihan tak sah dibuang
        self.assertEqual(self.client.get(d['pdf'] + 'x').status_code, 404)                    # token diubah
        self.assertEqual(self.client.get(reverse('ukom:pembahasan_pdf', args=[7]) + '?t=' + t).status_code, 404)
        self.assertEqual(self.client.get(reverse('ukom:pembahasan_pdf', args=[99])).status_code, 404)

    def test_tidak_terbit_404(self):
        p = buat_paket()
        p.terbit = False
        p.save()
        self.assertEqual(self.client.get(reverse('ukom:paket', args=[99])).status_code, 404)
        self.assertEqual(self.client.post(reverse('ukom:selesai', args=[99]), '{}',
                                          content_type='application/json').status_code, 404)

    def test_menu_utilitas(self):
        r = self.client.get(reverse('utilitas:index'))
        self.assertContains(r, reverse('ukom:index'))


class MuatGagalTest(TestCase):
    def test_json_tidak_valid_tidak_menulis(self):
        from unittest import mock
        from ukom.management.commands import muat_ukom
        with mock.patch.object(muat_ukom, 'periksa', return_value=['rusak']):
            with self.assertRaises(CommandError):
                call_command('muat_ukom', stdout=StringIO())
        self.assertEqual(Paket.objects.count(), 0)


BENAR = {'1': 'C', '2': 'A', '3': 'B', '4': 'E'}       # semua benar/5 poin pada buat_paket -> nilai 100


@override_settings(SECURE_SSL_REDIRECT=False, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                   CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'ukom-uji'}})
class PesertaTest(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.p = buat_paket()

    def post(self, name, data, client=None, args=None, qs=''):
        return (client or self.client).post(reverse(name, args=args) + qs, json.dumps(data), content_type='application/json')

    def selesai(self, jawaban, client=None):
        return self.post('ukom:selesai', {'jawaban': jawaban}, client=client, args=[self.p.nomor]).json()

    def masuk(self, email='ani@example.com', nama='Ani Wulandari', client=None):
        from django.core import mail
        import re
        n = len(mail.outbox)
        r = self.post('ukom:masuk', {'nama': nama, 'email': email, 'setuju': True}, client=client)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(len(mail.outbox), n + 1)
        self.assertEqual(mail.outbox[-1].to, [email])
        return re.search(r'\b(\d{6})\b', mail.outbox[-1].body).group(1)

    def test_hasil_tertunda_disimpan_setelah_verifikasi(self):
        from .models import Percobaan, Sertifikat
        h = self.selesai(BENAR)
        self.assertIsNone(h['peserta'])
        self.assertTrue(h['lulus'])
        self.assertEqual(self.post('ukom:masuk', {'nama': 'Ani', 'email': 'ani@example.com'}).status_code, 400)  # tanpa setuju
        self.assertEqual(self.post('ukom:masuk', {'nama': 'Ani W', 'email': 'bukan-email', 'setuju': 1}).status_code, 400)
        kode = self.masuk()
        salah = '000000' if kode != '000000' else '111111'
        self.assertEqual(self.post('ukom:verifikasi', {'kode': salah}).status_code, 400)
        r = self.post('ukom:verifikasi', {'kode': kode}, qs='?paket=99').json()
        self.assertEqual(r['disimpan'], 1)
        self.assertEqual(r['peserta']['nama'], 'Ani Wulandari')
        self.assertIsNotNone(r['peserta']['sertifikat'])
        self.assertEqual(Percobaan.objects.count(), 1)
        s = Sertifikat.objects.get()
        self.assertTrue(s.nomor.startswith('UKOM-'))
        self.assertEqual(s.nama, 'Ani Wulandari')

    def test_percobaan_dan_sertifikat_nilai_tertinggi(self):
        from .models import Percobaan, Sertifikat
        self.post('ukom:verifikasi', {'kode': self.masuk()})
        h = self.selesai({'1': 'C', '2': 'B', '3': 'B', '4': 'E'})          # 0,7×50 + 0,3×100 = 65 -> belum
        self.assertFalse(h['lulus'])
        self.assertIsNone(h['peserta']['sertifikat'])
        self.assertEqual(Sertifikat.objects.count(), 0)
        h = self.selesai({'1': 'C', '2': 'A', '3': 'A', '4': 'E'})          # 70 + 0,3×80 = 94
        self.assertAlmostEqual(h['peserta']['sertifikat']['nilai'], 94.0)
        nomor = h['peserta']['sertifikat']['nomor']
        h = self.selesai(BENAR)                                              # 100 -> sertifikat diperbarui
        self.assertEqual(h['peserta']['sertifikat']['nomor'], nomor)
        self.assertAlmostEqual(h['peserta']['sertifikat']['nilai'], 100.0)
        h = self.selesai({'1': 'C', '2': 'A', '3': 'A', '4': 'E'})          # lebih rendah -> tetap 100
        self.assertAlmostEqual(h['peserta']['sertifikat']['nilai'], 100.0)
        self.assertEqual(Percobaan.objects.count(), 4)
        self.assertEqual(Sertifikat.objects.count(), 1)

    def test_unduh_hanya_pemilik_dan_cek_publik(self):
        from django.test import Client
        from .models import Sertifikat
        self.post('ukom:verifikasi', {'kode': self.masuk()})
        self.selesai(BENAR)
        s = Sertifikat.objects.get()
        r = self.client.get(reverse('ukom:unduh_sertifikat', args=[s.kode]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertTrue(r.content.startswith(b'%PDF'))
        lain = Client()
        self.assertEqual(lain.get(reverse('ukom:unduh_sertifikat', args=[s.kode])).status_code, 404)
        r = lain.get(reverse('ukom:cek_sertifikat', args=[s.kode]))
        self.assertContains(r, 'Ani Wulandari')
        self.assertContains(r, s.nomor)
        self.assertNotContains(r, 'ani@example.com')
        self.assertEqual(lain.get(reverse('ukom:cek_sertifikat', args=['tidakada'])).status_code, 404)

    def test_halaman_riwayat_dan_hapus(self):
        from .models import Peserta, Sertifikat
        r = self.client.get(reverse('ukom:saya'))
        self.assertContains(r, 'data-uk-masuk')
        self.post('ukom:verifikasi', {'kode': self.masuk()})
        self.selesai(BENAR)
        r = self.client.get(reverse('ukom:saya'))
        self.assertContains(r, 'Ani Wulandari')
        self.assertContains(r, 'Unduh PDF')
        self.assertContains(self.client.get(reverse('ukom:index')), 'Masuk sebagai')
        self.assertContains(self.client.get(reverse('ukom:paket', args=[99])), 'Masuk sebagai')
        self.client.post(reverse('ukom:hapus_data'), {'konfirmasi': 'orang@lain.com'})
        self.assertEqual(Peserta.objects.count(), 1)
        r = self.client.post(reverse('ukom:hapus_data'), {'konfirmasi': 'ani@example.com'})
        self.assertRedirects(r, reverse('ukom:index') + '?dihapus=1', fetch_redirect_response=False)
        self.assertEqual((Peserta.objects.count(), Sertifikat.objects.count()), (0, 0))
        self.assertContains(self.client.get(reverse('ukom:saya')), 'data-uk-masuk')

    def test_batas_kirim_dan_salah_kode(self):
        from datetime import timedelta
        from .models import Peserta
        self.masuk()
        r = self.post('ukom:masuk', {'nama': 'Ani W', 'email': 'ani@example.com', 'setuju': True})
        self.assertEqual(r.status_code, 429)                                 # jeda 60 detik
        for _ in range(5):
            self.post('ukom:verifikasi', {'kode': 'x'})
        Peserta.objects.update(kode_dikirim=None)
        kode = self.masuk()
        Peserta.objects.update(kode_salah=5)
        self.assertEqual(self.post('ukom:verifikasi', {'kode': kode}).status_code, 400)   # terlalu banyak salah
        Peserta.objects.update(kode_dikirim=None)
        kode = self.masuk()
        from django.utils import timezone
        Peserta.objects.update(kode_berlaku=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.post('ukom:verifikasi', {'kode': kode}).status_code, 400)   # kedaluwarsa

    def test_keluar(self):
        self.post('ukom:verifikasi', {'kode': self.masuk()})
        self.client.post(reverse('ukom:keluar'))
        self.assertIsNone(self.selesai(BENAR)['peserta'])


@override_settings(SECURE_SSL_REDIRECT=False,
                   CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'ukom-uji2'}})
class KirimGagalTest(TestCase):
    def test_smtp_gagal_503_dan_boleh_ulang(self):
        from unittest import mock
        from .models import Peserta
        data = json.dumps({'nama': 'Ani W', 'email': 'ani@example.com', 'setuju': True})
        with mock.patch('ukom.peserta.send_mail', side_effect=OSError('smtp')):
            r = self.client.post(reverse('ukom:masuk'), data, content_type='application/json')
        self.assertEqual(r.status_code, 503)
        self.assertIn('gagal dikirim', r.json()['error'])
        p = Peserta.objects.get()
        self.assertIsNone(p.kode_dikirim)
        self.assertEqual(p.kode_hash, '')
