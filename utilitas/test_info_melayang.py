import datetime

from django.core.cache import cache
from django.template import Context, Template
from django.test import TestCase
from django.utils import timezone


class InfoMelayangTests(TestCase):
    def setUp(self):
        cache.clear()

    def render(self):
        return Template("{% load info_utilitas %}{% info_utilitas %}").render(Context({}))

    def test_kosong(self):
        html = self.render()
        self.assertIn("Belum ada data gempa.", html)
        self.assertIn('id="utf-doy"', html)
        self.assertIn("/peringatan-dini/", html)

    def test_gempa_terakhir_dan_dirasakan(self):
        from qc_review.models import Event
        from repository.models import FeltEarthquake
        kini = timezone.now()
        for i in range(3):
            Event.objects.create(public_id=f"bmg{i}", origin_time=kini - datetime.timedelta(hours=i), latitude=-2.5,
                                 longitude=140.7, depth_km=10 + i, magnitude=4.6 - i, region=f"Wilayah {i}")
        f = FeltEarthquake.objects.create(event_datetime=kini + datetime.timedelta(seconds=40), latitude=-2.6,
                                          longitude=140.6, magnitude=4.6, depth_km=12, wilayah="Jayapura",
                                          dirasakan="III Jayapura, II Sentani")
        html = self.render()
        self.assertIn("Wilayah 0", html)
        self.assertNotIn("Wilayah 1", html)                     # hanya satu gempa terakhir
        self.assertIn("/gempa/bmg0/", html)
        self.assertIn("III Jayapura, II Sentani", html)
        self.assertIn(f"/shakemap/{f.pk}/", html)
        self.assertIn("utf-m besar m4", html)

    def test_tidak_dirasakan(self):
        from qc_review.models import Event
        Event.objects.create(public_id="bmgx", origin_time=timezone.now(), latitude=-2.5, longitude=140.7,
                             depth_km=10, magnitude=2.4, region="Laut")
        self.assertNotIn("utf-felt", self.render())

    def test_halaman_utilitas_memuat_panel(self):
        from django.test import Client
        for url in ("/utilitas/", "/utilitas/kompres-foto/", "/utilitas/skd/", "/utilitas/ukom/", "/utilitas/ielts/"):
            r = Client().get(url)
            self.assertEqual(r.status_code, 200, url)
            self.assertContains(r, 'id="utf"', count=1)


class UtilitasLainTests(TestCase):
    """Panel kanan "Utilitas gratis lainnya": semua utilitas per kategori, yang aktif ditandai."""

    def test_panel_tampil_dengan_semua_utilitas_dan_penanda_aktif(self):
        from utilitas.views import semua_alat
        for url in ('/utilitas/', '/utilitas/kompres-foto/', '/utilitas/psikotes/', '/utilitas/skd/1/',
                    '/utilitas/ukom/', '/utilitas/ielts/'):
            html = self.client.get(url).content.decode()
            self.assertIn('id="utk"', html, url)
            self.assertEqual(html.count('class="utk-a'), len(semua_alat()), url)
        html = self.client.get('/utilitas/kompres-foto/').content.decode()
        self.assertEqual(html.count('utk-a ini'), 1)
        self.assertRegex(html, r'href="/utilitas/kompres-foto/" class="utk-a ini"')
        # halaman indeks bukan salah satu utilitas: tidak ada yang ditandai
        self.assertNotIn('utk-a ini', self.client.get('/utilitas/').content.decode())
