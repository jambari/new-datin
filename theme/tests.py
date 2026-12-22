import datetime
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice

from theme.views import bartington_form_open


def _code(device):
    device.refresh_from_db()
    return format(totp(device.bin_key, device.step, device.t0,
                       device.digits, device.drift), '06d')


class LoginOTPTest(TestCase):
    """/accounts/login/: users with a confirmed OTP device must enter a code."""

    def setUp(self):
        self.user = User.objects.create_user('pegawai', password='rahasiaku123')

    def _login(self, **extra):
        return self.client.post('/accounts/login/' + extra.pop('qs', ''),
                                {'username': 'pegawai', 'password': 'rahasiaku123', **extra})

    def _is_logged_in(self):
        return '_auth_user_id' in self.client.session

    def test_user_without_otp_goes_straight_in(self):
        resp = self._login()
        self.assertEqual(resp['Location'], '/post-login/')
        self.assertTrue(self._is_logged_in())

    def test_unconfirmed_device_does_not_ask_for_otp(self):
        TOTPDevice.objects.create(user=self.user, name='default', confirmed=False)
        self.assertEqual(self._login()['Location'], '/post-login/')

    def test_user_with_otp_is_asked_for_a_code_and_not_logged_in_yet(self):
        TOTPDevice.objects.create(user=self.user, name='default', confirmed=True)
        resp = self._login()
        self.assertEqual(resp['Location'], '/accounts/otp-verify/')
        self.assertFalse(self._is_logged_in())
        # Skipping the OTP page must not give access
        resp = self.client.get('/dashboard/')
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/accounts/login/', resp['Location'])
        page = self.client.get('/accounts/otp-verify/')
        self.assertContains(page, 'pegawai')

    def test_correct_code_logs_in_verified_and_keeps_next(self):
        device = TOTPDevice.objects.create(user=self.user, name='default', confirmed=True)
        self._login(qs='?next=/logbook/', next='/logbook/')
        resp = self.client.post('/accounts/otp-verify/', {'otp_token': _code(device)})
        self.assertEqual(resp['Location'], '/logbook/')
        self.assertTrue(self._is_logged_in())
        self.assertIn('otp_device_id', self.client.session)
        self.assertNotIn('pre_otp', self.client.session)

    def test_verified_session_opens_admin_without_second_otp(self):
        self.user.is_staff = self.user.is_superuser = True
        self.user.save()
        device = TOTPDevice.objects.create(user=self.user, name='default', confirmed=True)
        self._login()
        self.client.post('/accounts/otp-verify/', {'otp_token': _code(device)})
        self.assertEqual(self.client.get('/admin/').status_code, 200)

    def test_wrong_code_is_rejected(self):
        TOTPDevice.objects.create(user=self.user, name='default', confirmed=True)
        self._login()
        resp = self.client.post('/accounts/otp-verify/', {'otp_token': '000000'})
        self.assertContains(resp, 'Kode OTP tidak valid')
        self.assertFalse(self._is_logged_in())

    def test_too_many_wrong_codes_restart_the_login(self):
        TOTPDevice.objects.create(user=self.user, name='default', confirmed=True)
        self._login()
        with mock.patch('theme.views.match_token', return_value=None):
            for _ in range(4):
                self.client.post('/accounts/otp-verify/', {'otp_token': '000000'})
            resp = self.client.post('/accounts/otp-verify/', {'otp_token': '000000'})
        self.assertEqual(resp['Location'], '/accounts/login/')
        self.assertNotIn('pre_otp', self.client.session)

    def test_otp_step_expires(self):
        TOTPDevice.objects.create(user=self.user, name='default', confirmed=True)
        with mock.patch('theme.views.time.time', return_value=1_000_000):
            self._login()
        with mock.patch('theme.views.time.time', return_value=1_000_000 + 301):
            resp = self.client.get('/accounts/otp-verify/')
        self.assertEqual(resp['Location'], '/accounts/login/')

    def test_otp_page_without_password_step_goes_to_login(self):
        self.assertEqual(self.client.get('/accounts/otp-verify/')['Location'], '/accounts/login/')

    def test_external_next_is_ignored(self):
        resp = self._login(qs='?next=https://evil.example/', next='https://evil.example/')
        self.assertEqual(resp['Location'], '/post-login/')


class BartingtonButtonTest(TestCase):
    """Tombol formulir Bartington hanya tampil Rabu & Jumat menurut WIT (UTC+9)."""

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('operator', password='rahasia12345')

    # ── logika hari (tanpa database) ────────────────────────────────────────
    def test_tampil_pada_rabu_dan_jumat_wit(self):
        self.assertTrue(bartington_form_open(datetime.datetime(2026, 11, 4, 3, 0, tzinfo=datetime.timezone.utc)))   # Rabu
        self.assertTrue(bartington_form_open(datetime.datetime(2026, 11, 6, 3, 0, tzinfo=datetime.timezone.utc)))   # Jumat

    def test_tidak_tampil_pada_hari_lain(self):
        for day in (1, 2, 3, 5, 7, 8):        # Sen, Sel, Kam, Sab, Min, Sen
            with self.subTest(day=day):
                self.assertFalse(bartington_form_open(
                    datetime.datetime(2026, 11, day, 3, 0, tzinfo=datetime.timezone.utc)))

    def test_patokan_hari_memakai_wit_bukan_utc(self):
        # Kamis 16:00 UTC == Jumat 01:00 WIT → tombol sudah tampil
        self.assertTrue(bartington_form_open(datetime.datetime(2026, 11, 5, 16, 0, tzinfo=datetime.timezone.utc)))
        # Rabu 16:00 UTC == Kamis 01:00 WIT → sudah tidak tampil
        self.assertFalse(bartington_form_open(datetime.datetime(2026, 11, 4, 16, 0, tzinfo=datetime.timezone.utc)))
        # Selasa 20:00 UTC == Rabu 05:00 WIT → tampil
        self.assertTrue(bartington_form_open(datetime.datetime(2026, 11, 3, 20, 0, tzinfo=datetime.timezone.utc)))

    # ── pemasangan di template dashboard ────────────────────────────────────
    @mock.patch('theme.views.bartington_form_open', return_value=True)
    def test_dashboard_menampilkan_tombol(self, _patched):
        self.client.force_login(self.user)
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Formulir Bartington')
        self.assertContains(resp, reverse('observation_bartington'))

    @mock.patch('theme.views.bartington_form_open', return_value=False)
    def test_dashboard_menyembunyikan_tombol(self, _patched):
        self.client.force_login(self.user)
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'Formulir Bartington')
        self.assertNotContains(resp, reverse('observation_bartington'))


@mock.patch('django.conf.settings.SECURE_SSL_REDIRECT', False)
class SeoTest(TestCase):
    """Alamat IP di-301 ke domain resmi; favicon, manifest, robots, dan sitemap tersedia."""
    from django.test import override_settings as _ovr
    SITE = 'https://stageof-jayapura.bmkg.go.id'

    def _get(self, path, host, method='get', **kw):
        return getattr(self.client, method)(path, HTTP_HOST=host, **kw)

    @_ovr(SITE_URL=SITE, ALLOWED_HOSTS=['36.91.166.189', 'stageof-jayapura.bmkg.go.id', 'testserver'])
    def test_ip_host_redirects_pages_to_domain(self):
        r = self._get('/tentang/?a=1', '36.91.166.189')
        self.assertEqual(r.status_code, 301)
        self.assertEqual(r['Location'], self.SITE + '/tentang/?a=1')
        self.assertEqual(self._get('/tentang/', 'stageof-jayapura.bmkg.go.id').status_code, 200)

    @_ovr(SITE_URL=SITE, ALLOWED_HOSTS=['36.91.166.189', 'testserver'])
    def test_ip_host_keeps_api_and_posts(self):
        r = self._get('/api/gempa/create/', '36.91.166.189', method='post')
        self.assertNotEqual(r.status_code, 301)
        self.assertEqual(r['X-Robots-Tag'], 'noindex, nofollow')
        r = self._get('/magnet/api/lemi/raw/', '36.91.166.189')
        self.assertNotEqual(r.status_code, 301)

    @_ovr(SITE_URL=SITE)
    def test_canonical_and_favicon_on_pages(self):
        html = self.client.get('/tentang/').content.decode()
        self.assertIn(f'<link rel="canonical"    href="{self.SITE}/tentang/">', html)
        self.assertIn('theme/favicon/favicon.ico', html)
        self.assertIn('Stasiun Geofisika Jayapura', html)
        mmi = self.client.get('/skala-mmi/').content.decode()
        self.assertIn('theme/favicon/favicon-48.png', mmi)

    @_ovr(SITE_URL=SITE)
    def test_landing_enam_provinsi(self):
        import json, re
        html = self.client.get('/').content.decode()
        self.assertEqual(len(re.findall(r'<h1[ >]', html)), 1)
        self.assertRegex(html, r'<title>BMKG Papua ')
        self.assertIn('<meta name="google-site-verification" content="crkf_-9RUsSJIOL-JaHqe4PvArgwD5mQmqGd4P3bbS8">', html.split('</head>')[0])
        self.assertIn(f'<link rel="canonical"    href="{self.SITE}/">', html)
        provinsi = ['Papua', 'Papua Barat', 'Papua Barat Daya', 'Papua Tengah', 'Papua Pegunungan', 'Papua Selatan']
        for nama in provinsi:
            self.assertIn(f'<strong>BMKG {nama}</strong>', html)
        ld = [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
        self.assertEqual([a['name'] for a in ld[0]['areaServed']], provinsi)

    def test_root_files(self):
        r = self.client.get('/favicon.ico')
        self.assertEqual(r.status_code, 301)
        self.assertIn('theme/favicon/favicon', r['Location'])
        m = self.client.get('/site.webmanifest').json()
        self.assertEqual(m['short_name'], 'BMKG Jayapura')
        self.assertEqual(len(m['icons']), 3)
        robots = self.client.get('/robots.txt').content.decode()
        self.assertIn('Sitemap: ', robots)

    @_ovr(SITE_URL=SITE)
    def test_sitemap(self):
        from repository.models import FeltEarthquake
        fe = FeltEarthquake.objects.create(event_datetime=timezone.now(), latitude=-2.5, longitude=140.7,
                                           magnitude=5.1, depth_km=10, wilayah='Jayapura')
        r = self.client.get('/sitemap.xml')
        self.assertEqual(r.status_code, 200)
        body = r.content.decode()
        for path in ('/peta-isoseismal/', '/peta-isoseismal-skenario/', '/berita/', f'/shakemap/{fe.pk}/'):
            self.assertIn(path + '</loc>', body)
        self.assertEqual(self.client.get(f'/shakemap/{fe.pk}/').status_code, 200)

    @_ovr(SITE_URL=SITE)
    def test_sitemap_latihan(self):
        from ielts.models import Modul, Ujian
        from ukom.models import Paket
        u = Ujian.objects.create(nomor=98, judul='Uji')
        Modul.objects.create(ujian=u, jenis='reading', durasi=60)
        Ujian.objects.create(nomor=97, judul='Draf', terbit=False)
        p = Paket.objects.create(nomor=98, judul='Uji', jabatan=Paket.JABATAN[0][0], jenjang=Paket.JENJANG[0][0])
        body = self.client.get('/sitemap.xml').content.decode()
        for path in (u.get_absolute_url(), '/utilitas/ielts/98/reading/', p.get_absolute_url()):
            self.assertIn(path + '</loc>', body)
        self.assertNotIn('/utilitas/ielts/97/', body)
        robots = self.client.get('/robots.txt').content.decode()
        self.assertIn('Disallow: /utilitas/ukom/saya/', robots)


class GempaPublicCsvTest(TestCase):
    """Tombol Export CSV di /gempa/ mengunduh gempa pada rentang tanggal yang sama dengan tabel."""

    def setUp(self):
        import datetime as dt
        from qc_review.models import Event
        utc = dt.timezone.utc
        self.today = timezone.now().date()
        hari = lambda n: dt.datetime.combine(self.today - dt.timedelta(days=n), dt.time(15, 30), tzinfo=utc)
        Event.objects.create(public_id='bmg_baru', origin_time=hari(1), latitude=-2.5, longitude=140.7,
                             depth_km=10, magnitude=4.23, magnitude_type='M', region='Jayapura, "Papua"')
        Event.objects.create(public_id='bmg_lama', origin_time=hari(10), latitude=-3.1, longitude=139.0,
                             depth_km=35.0, magnitude=None, region=None)

    def _csv(self, **params):
        import csv, io
        from urllib.parse import urlencode
        minta = self.client.post(reverse('gempa_public_csv_minta'),
                                 {'email': 'Pengguna@Contoh.com', 'qs': urlencode(params)})
        self.assertEqual(minta.status_code, 303)
        resp = self.client.get(minta['Location'])
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp['Content-Type'].startswith('text/csv'))
        teks = resp.content.decode('utf-8-sig')
        return resp, list(csv.reader(io.StringIO(teks)))

    def test_default_range_all_events(self):
        resp, rows = self._csv()
        self.assertEqual(rows[0][:3], ['event_id', 'waktu_utc', 'waktu_wit'])
        self.assertEqual([r[0] for r in rows[1:]], ['bmg_baru', 'bmg_lama'])
        baru = rows[1]
        self.assertTrue(baru[1].endswith('15:30:00'))
        self.assertTrue(baru[2].endswith('00:30:00'))          # UTC+9
        self.assertEqual((baru[6], baru[8]), ('4.2', 'Jayapura, "Papua"'))
        self.assertEqual(rows[2][6], '')                         # magnitudo kosong

    def test_follows_query_dates(self):
        import datetime as dt
        d = (self.today - dt.timedelta(days=2)).isoformat()
        resp, rows = self._csv(start=d, end=self.today.isoformat())
        self.assertEqual([r[0] for r in rows[1:]], ['bmg_baru'])
        self.assertIn(f'gempa-{d.replace("-", "")}-', resp['Content-Disposition'])

    def test_button_on_page_keeps_dates(self):
        page = self.client.get(reverse('gempa_public'), {'start': '2026-11-01', 'end': '2026-11-20'})
        self.assertContains(page, 'name="qs" value="start=2026-11-01&amp;end=2026-11-20"')
        self.assertContains(page, 'Export CSV')


class GempaPublicRangeAlertTest(TestCase):
    """Popup 'melebihi batas maksimal queri data 31 hari' di /gempa/."""

    PESAN = 'Anda melebihi batas maksimal queri data 31 hari, silahkan ubah rentang waktu'

    def test_popup_markup_always_present(self):
        page = self.client.get(reverse('gempa_public'))
        self.assertContains(page, self.PESAN)
        self.assertNotContains(page, "showRangeAlert();\n})();")    # tidak terbuka otomatis
        self.assertFalse(page.context['melebihi_batas'])

    def test_url_over_31_days_opens_popup(self):
        page = self.client.get(reverse('gempa_public'), {'start': '2026-09-01', 'end': '2026-11-20'})
        self.assertTrue(page.context['melebihi_batas'])
        self.assertContains(page, "showRangeAlert();\n})();")

    def test_31_days_inclusive_is_allowed(self):
        page = self.client.get(reverse('gempa_public'), {'start': '2026-10-20', 'end': '2026-11-19'})
        self.assertFalse(page.context['melebihi_batas'])
        page = self.client.get(reverse('gempa_public'), {'start': '2026-10-19', 'end': '2026-11-19'})
        self.assertTrue(page.context['melebihi_batas'])


class LandingNewsIslandTest(TestCase):
    """Berita Terbaru tampil sebagai 'dynamic island' di atas tengah, dengan thumbnail sampul."""

    def test_island_with_thumbnail_and_fallback(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        import tempfile
        from berita.models import Berita
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            gif = (b'GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04'
                   b'\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;')
            Berita.objects.create(title='Tanpa sampul', content='x', status='published',
                                  published_at=timezone.now() - datetime.timedelta(days=1))
            b = Berita.objects.create(title='Dengan sampul', content='x', status='published',
                                      cover=SimpleUploadedFile('c.gif', gif, content_type='image/gif'))
            page = self.client.get(reverse('landing'))
        self.assertContains(page, 'id="news-island"')
        self.assertNotContains(page, 'id="berita-panel"')
        self.assertContains(page, f'data-cover="{b.cover.url}"')
        self.assertContains(page, '<span class="ni-title" id="ni-title" style="display:block;">Dengan sampul</span>')
        self.assertContains(page, 'data-title="Tanpa sampul" data-cover=""')

    def test_no_island_without_news(self):
        self.assertNotContains(self.client.get(reverse('landing')), 'id="news-island"')


class CariDashboardTest(TestCase):
    """Pencarian cepat di topbar dashboard (menu dari sidebar di peramban, konten dari dashboard/cari/)."""

    def setUp(self):
        self.user = User.objects.create_user('pencari', password='rahasia12345')

    def test_butuh_login(self):
        resp = self.client.get(reverse('dashboard_cari'), {'q': 'gempa'})
        self.assertEqual(resp.status_code, 302)

    def test_hasil_konten(self):
        from berita.models import Berita
        from repository.models import SiaranPress
        Berita.objects.create(title='Sosialisasi Gempabumi di Sentani', status=Berita.STATUS_PUBLISHED)
        Berita.objects.create(title='Draf Gempabumi Rahasia', status='draft')
        SiaranPress.objects.create(title='Siaran pers gempabumi Jayapura')
        self.client.force_login(self.user)
        j = self.client.get(reverse('dashboard_cari'), {'q': 'gempabumi sentani'}).json()
        grup = {g['nama']: g['item'] for g in j['grup']}
        self.assertEqual([b['judul'] for b in grup['Berita']], ['Sosialisasi Gempabumi di Sentani'])
        self.assertNotIn('Siaran Pers', grup)                       # semua kata harus cocok
        j = self.client.get(reverse('dashboard_cari'), {'q': 'gempabumi'}).json()
        grup = {g['nama']: g['item'] for g in j['grup']}
        self.assertNotIn('Draf Gempabumi Rahasia', [b['judul'] for b in grup['Berita']])
        self.assertIn('Siaran Pers', grup)
        self.assertIn('Halaman', grup)                              # Daftar Gempa, Gempa Merusak
        j = self.client.get(reverse('dashboard_cari'), {'q': 'ielts'}).json()
        self.assertIn('Utilitas', {g['nama'] for g in j['grup']})
        self.assertEqual(self.client.get(reverse('dashboard_cari'), {'q': 'a'}).json(), {'grup': []})

    def test_tab_halaman(self):
        self.client.force_login(self.user)
        j = self.client.get(reverse('dashboard_cari'), {'q': 'monitoring seiscomp'}).json()
        tab = {g['nama']: g['item'] for g in j['grup']}['Tab halaman']
        self.assertEqual(tab[0]['judul'], 'Monitoring Seiscomp')
        self.assertEqual(tab[0]['url'], reverse('event_browser') + '#tab=Monitoring%20Seiscomp')
        self.assertIn('Lapbul dan Infografis', tab[0]['ket'])

    def test_topbar_memuat_pencarian(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse('dashboard'))
        self.assertContains(resp, 'id="tb-cari-in"')
        self.assertContains(resp, reverse('dashboard_cari'))


class PrakiraanCuacaProxyTest(TestCase):
    """Widget cuaca halaman depan memakai proksi server (api.bmkg.go.id tanpa header CORS)."""

    def setUp(self):
        cache.clear()

    def _resp(self, data):
        r = mock.Mock()
        r.json.return_value = data
        r.raise_for_status.return_value = None
        return r

    def test_ambil_cache_dan_cadangan(self):
        cuaca = [[{'datetime': '2026-12-05T12:00:00Z', 't': 29, 'weather': 1}]]
        url = reverse('public_prakiraan_cuaca_data')
        with mock.patch('requests.get', return_value=self._resp({'data': [{'cuaca': cuaca}]})) as get:
            self.assertEqual(self.client.get(url).json(), {'cuaca': cuaca})
            self.client.get(url)
            self.assertEqual(get.call_count, 1)                       # kedua dari cache
            self.assertIn('DatinGeofisikaJayapura', get.call_args.kwargs['headers']['User-Agent'])   # tanpa ini 403
        cache.delete('prakiraan_cuaca_91.71.01.1002')
        with mock.patch('requests.get', side_effect=OSError('putus')):
            self.assertEqual(self.client.get(url).json(), {'cuaca': cuaca})   # salinan terakhir
            cache.clear()
            self.assertEqual(self.client.get(url).status_code, 503)

    def test_landing_memakai_proksi(self):
        with mock.patch('requests.get', side_effect=OSError('x')):
            resp = self.client.get(reverse('landing'))
        self.assertNotContains(resp, 'api.bmkg.go.id/publik/prakiraan-cuaca')
        self.assertContains(resp, reverse('public_prakiraan_cuaca_data'))


class DashboardPdfMenuTest(TestCase):
    def test_semua_alat_pdf_di_dropdown(self):
        from utilitas.jobs import TOOLS
        from theme.views import PDF_GRUP
        user = User.objects.create_user('pdfmenu', password='rahasia12345')
        self.client.force_login(user)
        resp = self.client.get(reverse('dashboard'))
        pdf = [s for s, t in TOOLS.items() if t['grup'] in PDF_GRUP]
        self.assertGreaterEqual(len(pdf), 20)
        for s in pdf:
            self.assertContains(resp, reverse('utilitas:alat', args=[s]))
        self.assertNotContains(resp, reverse('utilitas:alat', args=['kompres-foto']))   # grup Gambar



class ShakemapDateRangeTest(TestCase):
    def setUp(self):
        from repository.models import FeltEarthquake
        mk = lambda d, w: FeltEarthquake.objects.create(
            event_datetime=datetime.datetime(*d, tzinfo=datetime.timezone.utc), latitude=-2.5, longitude=140.7,
            magnitude=5.0, depth_km=10, wilayah=w)
        mk((2026, 1, 10, 23, 30), 'Januari')
        mk((2026, 6, 1, 0, 10), 'Juni')
        mk((2026, 11, 30, 12, 0), 'November')

    def wilayah(self, **q):
        r = self.client.get(reverse('public_shakemap_list'), q)
        self.assertEqual(r.status_code, 200)
        return [e.wilayah for e in r.context['shakemap_list']]

    def test_rentang(self):
        self.assertEqual(self.wilayah(), ['November', 'Juni', 'Januari'])
        self.assertEqual(self.wilayah(dari='2026-01-10', sampai='2026-06-01'), ['Juni', 'Januari'])   # inklusif
        self.assertEqual(self.wilayah(dari='2026-06-02'), ['November'])
        self.assertEqual(self.wilayah(sampai='2026-01-10'), ['Januari'])
        self.assertEqual(self.wilayah(dari='2026-12-31', sampai='2026-06-01'), ['November', 'Juni'])  # ditukar
        self.assertEqual(self.wilayah(dari='bukan-tanggal'), ['November', 'Juni', 'Januari'])

    def test_paginasi_membawa_filter(self):
        r = self.client.get(reverse('public_shakemap_list'), {'dari': '2026-01-01'})
        self.assertEqual(r.context['filter_qs'], 'dari=2026-01-01&')
        self.assertContains(r, 'name="dari" value="2026-01-01"')

    def test_urutan(self):
        self.assertEqual(self.wilayah(urut='lama'), ['Januari', 'Juni', 'November'])
        self.assertEqual(self.wilayah(urut='baru'), ['November', 'Juni', 'Januari'])
        self.assertEqual(self.wilayah(urut='aneh'), ['November', 'Juni', 'Januari'])
        self.assertEqual(self.wilayah(urut='lama', dari='2026-06-01'), ['Juni', 'November'])
        r = self.client.get(reverse('public_shakemap_list'), {'urut': 'lama', 'dari': '2026-06-01'})
        self.assertEqual(r.context['filter_qs'], 'dari=2026-06-01&urut=lama&')
        self.assertEqual(r.context['urut_balik_qs'], 'dari=2026-06-01&urut=baru')
        self.assertContains(r, 'aria-sort="ascending"')


class GempaPublicSaringUrutTest(TestCase):
    """Filter magnitudo/kedalaman dan urutan kolom di /gempa/ (tabel, peta, CSV)."""

    def setUp(self):
        import datetime as dt
        from qc_review.models import Event
        utc = dt.timezone.utc
        today = timezone.now().date()
        hari = lambda n: dt.datetime.combine(today - dt.timedelta(days=n), dt.time(6, 0), tzinfo=utc)
        for pid, n, mag, dalam in (('e_a', 1, 2.5, 10), ('e_b', 2, 5.4, 120), ('e_c', 3, 3.8, 35),
                                   ('e_d', 4, None, 400)):
            Event.objects.create(public_id=pid, origin_time=hari(n), latitude=-2.5, longitude=140.7,
                                 depth_km=dalam, magnitude=mag, region='Papua')

    def ids(self, **q):
        r = self.client.get(reverse('gempa_public'), q)
        self.assertEqual(r.status_code, 200)
        return [e.public_id for e in r.context['page_obj']]

    def test_saring(self):
        self.assertEqual(self.ids(), ['e_a', 'e_b', 'e_c', 'e_d'])
        self.assertEqual(self.ids(mag_min='3'), ['e_b', 'e_c'])
        self.assertEqual(self.ids(mag_min='3', mag_max='5'), ['e_c'])
        self.assertEqual(self.ids(mag_min='5', mag_max='3'), ['e_c'])            # ditukar
        self.assertEqual(self.ids(mag_min='3,5'), ['e_b', 'e_c'])                 # koma desimal
        self.assertEqual(self.ids(dalam_max='60'), ['e_a', 'e_c'])
        self.assertEqual(self.ids(dalam_min='100', mag_min='5'), ['e_b'])
        self.assertEqual(self.ids(mag_min='abc', dalam_max='9999'), ['e_a', 'e_b', 'e_c', 'e_d'])  # diabaikan

    def test_urut(self):
        self.assertEqual(self.ids(urut='waktu'), ['e_d', 'e_c', 'e_b', 'e_a'])
        self.assertEqual(self.ids(urut='-mag'), ['e_b', 'e_c', 'e_a', 'e_d'])   # tanpa magnitudo di akhir
        self.assertEqual(self.ids(urut='mag'), ['e_a', 'e_c', 'e_b', 'e_d'])
        self.assertEqual(self.ids(urut='-dalam'), ['e_d', 'e_b', 'e_c', 'e_a'])
        self.assertEqual(self.ids(urut='dalam'), ['e_a', 'e_c', 'e_b', 'e_d'])
        self.assertEqual(self.ids(urut='aneh'), ['e_a', 'e_b', 'e_c', 'e_d'])

    def test_tautan_peta_csv_membawa_filter(self):
        import csv, io, json
        r = self.client.get(reverse('gempa_public'), {'mag_min': '3', 'urut': '-mag'})
        self.assertEqual([e['id'] for e in json.loads(r.context['events_json'])], ['e_b', 'e_c'])
        self.assertIn('mag_min=3', r.context['csv_qs'])
        self.assertIn('urut=-mag', r.context['pager_qs'])
        self.assertIn('urut=mag', r.context['urut_link']['mag'])                 # klik lagi membalik
        self.assertIn('urut=-dalam', r.context['urut_link']['dalam'])
        self.assertContains(r, 'aria-sort="descending"')
        minta = self.client.post(reverse('gempa_public_csv_minta'), {'email': 'a@b.co', 'qs': r.context['csv_qs']})
        resp = self.client.get(minta['Location'])
        rows = list(csv.reader(io.StringIO(resp.content.decode('utf-8-sig'))))
        self.assertEqual([x[0] for x in rows[1:]], ['e_b', 'e_c'])



class GempaCsvEmailTest(TestCase):
    """Export CSV /gempa/ hanya setelah email diisi di pop-up; unduhan tercatat."""

    def test_tanpa_token_kembali_ke_popup(self):
        r = self.client.get(reverse('gempa_public_csv'), {'start': '2026-11-01', 'end': '2026-11-20'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], reverse('gempa_public') + '?start=2026-11-01&end=2026-11-20&unduh=1')
        r = self.client.get(reverse('gempa_public_csv'), {'t': 'palsu'})
        self.assertIn('unduh=1', r['Location'])
        page = self.client.get(r['Location'])
        self.assertContains(page, 'id="csv-email"')
        self.assertContains(page, 'bukaCsvEmail();')

    def test_email_tercatat_dan_unduh(self):
        from theme.models import GempaCsvUnduhan
        qs = 'start=2026-11-01&end=2026-11-20&mag_min=4&urut=-mag'
        r = self.client.post(reverse('gempa_public_csv_minta'), {'email': ' Ani@Contoh.COM ', 'qs': qs})
        self.assertEqual(r.status_code, 303)
        u = GempaCsvUnduhan.objects.get()
        self.assertEqual((u.email, str(u.tanggal_mulai), str(u.tanggal_akhir)), ('ani@contoh.com', '2026-11-01', '2026-11-20'))
        self.assertEqual(u.filter, 'mag_min=4&urut=-mag')
        csv = self.client.get(r['Location'])
        self.assertEqual(csv.status_code, 200)
        self.assertTrue(csv['Content-Type'].startswith('text/csv'))

    def test_email_tidak_valid(self):
        from theme.models import GempaCsvUnduhan
        r = self.client.post(reverse('gempa_public_csv_minta'), {'email': 'bukan-email', 'qs': 'start=2026-11-01'})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r['Location'].endswith('start=2026-11-01&unduh=email'))
        self.assertEqual(GempaCsvUnduhan.objects.count(), 0)
        self.assertContains(self.client.get(r['Location']), 'Alamat email tidak valid')

    def test_token_kedaluwarsa(self):
        from unittest import mock
        r = self.client.post(reverse('gempa_public_csv_minta'), {'email': 'a@b.co', 'qs': ''})
        with mock.patch('theme.views.GEMPA_CSV_TOKEN_DETIK', -1):
            self.assertEqual(self.client.get(r['Location']).status_code, 302)


class PetaSesarTest(TestCase):
    """Halaman publik /peta-sesar/: data per sesar, gempa merusak di sekitar, menu, sitemap."""

    def setUp(self):
        from django.core.cache import cache
        from repository.models import GempaMemusak
        cache.delete('theme:peta_sesar:v1')
        from gempa import faults as F
        props, segs = F._lines()
        self.i = next(i for i, p in enumerate(props) if p['nama'] == 'Sorong Fault')
        x1, y1, *_ = next(s for s in segs if s[4] == self.i)
        GempaMemusak.objects.create(no=9001, tanggal_text='1 Januari 2000', wilayah='Uji <dekat>', latitude=y1,
                                    longitude=x1, depth_km=10, magnitude=6.5, tsunami=False,
                                    korban_kerusakan='Rumah rusak')
        GempaMemusak.objects.create(no=9002, tanggal_text='2 Januari 2000', wilayah='Uji dalam', latitude=y1,
                                    longitude=x1, depth_km=150, magnitude=6.0)
        self.dekat = GempaMemusak.objects.get(no=9001).pk
        self.dalam = GempaMemusak.objects.get(no=9002).pk

    def test_hitung(self):
        from theme.peta_sesar import hitung
        d = hitung()
        s = d['sesar'][self.i]
        self.assertEqual(s['n'], 'Sesar Sorong')
        self.assertIn([self.dekat, 0], s['g'])
        self.assertNotIn(self.dalam, [pk for pk, _ in s['g']])            # kedalaman ≥ 60 km
        self.assertEqual([x['km'] for x in s['mmi']], [0, 25, 50])
        self.assertIn(self.dekat, d['gempa'])
        self.assertEqual(len(d['mega']['features']), 14)

    def test_halaman(self):
        r = self.client.get(reverse('public_peta_sesar'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'id="ps-info"')
        self.assertContains(r, 'Sesar Sorong')
        self.assertNotContains(r, 'Uji <dekat>')                          # di-escape oleh json_script
        self.assertContains(r, 'gjson/indofaults.js')
        self.assertContains(self.client.get(reverse('landing')), reverse('public_peta_sesar'))
        self.assertIn('/peta-sesar/', self.client.get('/sitemap.xml').content.decode())


class PeringatanDiniFetchTests(TestCase):
    """Feed nowcast BMKG: wajib kirim User-Agent jujur (tanpa itu BMKG membalas 403 JSON),
    dan kegagalan dilaporkan sebagai error, bukan 'tidak ada peringatan'."""

    RSS = b'''<?xml version="1.0"?><rss><channel>
      <item><title>Hujan Lebat di Papua</title><pubDate>%s</pubDate>
      <description>uji</description><link>https://x/1</link></item>
      <item><title>Angin Kencang di Jawa Barat</title><pubDate>%s</pubDate></item>
    </channel></rss>'''

    def setUp(self):
        from django.core.cache import cache
        cache.delete('peringatan_dini_papua')

    def _get(self, resp):
        from unittest import mock
        with mock.patch('requests.get', return_value=resp) as m:
            data = self.client.get('/peringatan-dini/').json()
        return data, m

    def test_kirim_user_agent_dan_ambil_item_papua(self):
        from unittest import mock
        from email.utils import format_datetime
        import datetime as dt_
        now = format_datetime(dt_.datetime.now(dt_.timezone.utc)).encode()
        resp = mock.Mock(status_code=200, content=self.RSS % (now, now))
        resp.raise_for_status.return_value = None
        data, m = self._get(resp)
        ua = m.call_args.kwargs['headers']['User-Agent']
        self.assertIn('DatinGeofisikaJayapura', ua)
        self.assertEqual([i['province'] for i in data['items']], ['Papua'])
        self.assertNotIn('error', data)

    def test_403_dilaporkan_sebagai_error(self):
        import requests
        from unittest import mock
        resp = mock.Mock(status_code=403, content=b'{"status": 403}')
        resp.raise_for_status.side_effect = requests.HTTPError('403 Forbidden')
        data, _ = self._get(resp)
        self.assertEqual(data['items'], [])
        self.assertIn('403', data['error'])


class GempaMerusakRingkasTests(TestCase):
    """Detail ringkas untuk popup peta katalog gempa merusak."""

    def test_ringkas_memuat_detail_dan_tautan(self):
        from repository.models import GempaMemusak, GempaMemusakMedia
        e = GempaMemusak.objects.create(
            no=9001, tanggal_text='15 Agustus 2026', wilayah='Laut Flores', provinsi='Nusa Tenggara Timur',
            latitude=-8.31, longitude=121.35, depth_km=10, magnitude=7.7, lokasi='Laut', tsunami=True,
            origin_time=datetime.time(9, 3, 5), wilayah_merasakan='NTT <b>dan</b> Sulsel',
            korban_kerusakan='Meninggal 135 jiwa', strike=80, dip=40, rake=90, tensor_source='USGS')
        GempaMemusakMedia.objects.create(event=e, file='gempa_merusak/x.jpg', media_type='image', caption='rumah')
        GempaMemusakMedia.objects.create(event=e, file='gempa_merusak/v.mp4', media_type='video')
        d = self.client.get(reverse('public_gempa_merusak_ringkas', args=[e.pk])).json()
        self.assertEqual((d['jam'], d['lokasi'], d['tsunami'], d['jumlah_foto']), ('09:03:05', 'Laut', True, 1))
        self.assertEqual(d['mekanisme']['sumber'], 'USGS')
        self.assertEqual(d['merasakan'], 'NTT <b>dan</b> Sulsel')     # di-escape di sisi klien (esc())
        self.assertFalse(d['simulasi'])
        self.assertEqual(d['url'], reverse('public_gempa_merusak_detail', args=[e.pk]))
        self.assertEqual(self.client.get(reverse('public_gempa_merusak_ringkas', args=[99999])).status_code, 404)
        # peta katalog membawa id untuk memuat detail
        self.assertContains(self.client.get(reverse('public_gempa_merusak')), '"id": %d' % e.pk)


class PengunjungTests(TestCase):
    """Penghitung pengunjung unik harian per negara (panel Pengunjung beranda)."""
    UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36'

    def setUp(self):
        cache.clear()

    def _get(self, url='/gempa-merusak/', ua=UA, negara='ID', ip='203.0.113.5', **extra):
        return self.client.get(url, HTTP_USER_AGENT=ua, HTTP_CF_IPCOUNTRY=negara, REMOTE_ADDR=ip, **extra)

    def _jumlah(self):
        from theme.models import KunjunganHarian
        return dict(KunjunganHarian.objects.values_list('negara', 'jumlah'))

    def test_unik_per_hari_per_pengunjung_dan_negara(self):
        self._get(); self._get(); self._get('/buku-tamu/')            # orang yang sama: sekali
        self._get(negara='US', ip='198.51.100.7')
        self._get(negara='', ip='198.51.100.8')                      # tanpa header -> XX
        self._get(negara='<script>', ip='198.51.100.9')              # header aneh -> XX
        self.assertEqual(self._jumlah(), {'ID': 1, 'US': 1, 'XX': 2})

    def test_bot_api_dan_non_html_tidak_dihitung(self):
        self._get(ua='Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)')
        self._get(ua='')
        self._get(ua='python-requests/2.32')
        self._get('/peringatan-dini/', ip='198.51.100.10')            # JSON
        self._get('/halaman-tidak-ada/', ip='198.51.100.11')          # 404
        self._get(ip='198.51.100.12', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self._get(ip='198.51.100.13', HTTP_SEC_PURPOSE='prefetch')
        self.assertEqual(self._jumlah(), {})

    def test_tidak_ada_ip_tersimpan_dan_panel_beranda(self):
        from theme.models import KunjunganHarian
        self.assertEqual({f.name for f in KunjunganHarian._meta.fields}, {'id', 'tanggal', 'negara', 'jumlah'})
        self._get(negara='JP', ip='198.51.100.20')
        self._get(negara='JP', ip='198.51.100.21')
        self._get(negara='SG', ip='198.51.100.22')
        cache.delete('kunjungan:statistik:v1')
        html = self._get('/', ip='198.51.100.23').content.decode()
        self.assertIn('id="visitor-panel"', html)
        self.assertIn('Pengunjung · 2 negara', html)
        self.assertLess(html.index('data-kode="JP"'), html.index('data-kode="SG"'))   # urut terbanyak


class ImporKunjunganAwalTests(TestCase):
    def test_impor_idempoten_dan_tidak_mengubah_hari_ini(self):
        from io import StringIO
        from django.core.management import call_command
        from theme.middleware import statistik_kunjungan
        from theme.models import KunjunganHarian
        for _ in range(2):
            call_command('impor_kunjungan_awal', stdout=StringIO())
        self.assertEqual(KunjunganHarian.objects.count(), 40)
        s = statistik_kunjungan()
        self.assertEqual((s['total'], s['hari_ini'], s['negara'][0]), (8828, 0, ('ID', 8022)))
        self.assertEqual(str(s['sejak']), '2026-11-01')
