from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Guest


class GuestDashboardAccessTest(TestCase):
    def setUp(self):
        self.guest = Guest.objects.create(nama="Tamu", dari="Uncen", keperluan="Kunjungan")

    def test_dashboard_requires_login(self):
        for url in (reverse("guests_dashboard_list"), reverse("guests_dashboard_delete", args=[self.guest.pk])):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302, url)
            self.assertIn("/accounts/login/", resp["Location"])

    def test_anonymous_cannot_delete(self):
        self.client.post(reverse("guests_dashboard_delete", args=[self.guest.pk]))
        self.assertTrue(Guest.objects.filter(pk=self.guest.pk).exists())

    def test_staff_can_open_dashboard(self):
        self.client.force_login(User.objects.create_user("petugas", password="x"))
        self.assertEqual(self.client.get(reverse("guests_dashboard_list")).status_code, 200)

    def test_public_guest_book_stays_open(self):
        self.assertEqual(self.client.get(reverse("guests_index")).status_code, 200)


class GuestCreateProtectionTest(TestCase):
    """Formulir publik buku tamu: validasi, honeypot, waktu isi minimum, batas per IP, foto sah."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def _token(self, umur=10):
        import time
        from django.core import signing
        from guests import views
        return signing.dumps(time.time() - umur, salt=views._SALT)

    def _post(self, **kw):
        data = {"nama": "Budi", "dari": "Uncen", "keperluan": "Kunjungan", "keterangan": "", "foto": "",
                "t": self._token()}
        data.update(kw)
        return self.client.post(reverse("guests_create"), data)

    def test_isian_sah_tersimpan(self):
        import base64
        png = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 20).decode()
        resp = self._post(foto=png)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Guest.objects.get().nama, "Budi")

    def test_form_membawa_token_dan_honeypot(self):
        html = self.client.get(reverse("guests_create")).content.decode()
        self.assertIn('name="t"', html)
        self.assertIn('name="website"', html)

    def test_payload_pemindai_ditolak(self):
        for nama in ("1<img src=x onerror=alert(1)>", "<a href=http://xss.bxss.me></a>", "1}body{zzz:x}"):
            self.assertEqual(self._post(nama=nama).status_code, 400, nama)
        self.assertEqual(self._post(foto="01/01/1967").status_code, 400)
        self.assertEqual(self._post(nama="x" * 101).status_code, 400)
        self.assertEqual(self._post(dari="").status_code, 400)
        self.assertFalse(Guest.objects.exists())

    def test_bot_diam_diam_tidak_disimpan(self):
        self.assertEqual(self._post(website="http://spam").status_code, 302)   # honeypot
        self.assertEqual(self._post(t="").status_code, 302)                    # tanpa token
        self.assertEqual(self._post(t=self._token(umur=0)).status_code, 302)   # terlalu cepat
        self.assertFalse(Guest.objects.exists())

    def test_batas_kiriman_per_ip(self):
        from guests import views
        for i in range(views.BATAS_KIRIM):
            self.assertEqual(self._post(nama=f"Tamu {i}").status_code, 302)
        self.assertEqual(self._post(nama="Lagi").status_code, 429)
        self.assertEqual(Guest.objects.count(), views.BATAS_KIRIM)

    def test_galat_ditampilkan_dan_isian_dipertahankan(self):
        resp = self._post(nama="<b>", dari="Uncen")
        self.assertContains(resp, "tidak diizinkan", status_code=400)
        self.assertContains(resp, 'value="Uncen"', status_code=400)
