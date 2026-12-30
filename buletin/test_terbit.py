"""Uji Buletin Terbit Terbenam Matahari (buletin/terbit.py, views_terbit.py)."""
import datetime
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from gempa.models import City

from . import builder, terbit

ADA_EFEMERIS = terbit.EPHEMERIS.is_file()


def _kota(*keys):
    titik = {"KOTA-JAYAPURA-PAPUA": (-2.5148611, 140.7046667),       # titik buletin 2024: 2°30'53,5" LS 140°42'16,8" BT
             "MERAUKE-PAPUA SELATAN": (-8.508570, 140.409595),
             "RAJAAMPAT-PAPUABRTDY": (-0.417439, 130.833956)}
    for k in keys:
        City.objects.create(name=k, latitude=titik[k][0], longitude=titik[k][1])


class FormatTest(TestCase):
    def test_jam(self):
        self.assertEqual(terbit.jam(5 * 3600 + 32 * 60 + 17), "05:32")
        self.assertEqual(terbit.jam(5 * 3600 + 38 * 60 + 32), "05:39")            # dibulatkan, bukan dipotong
        self.assertEqual(terbit.jam(5 * 3600 + 38 * 60 + 32.4, "detik"), "05:38:32")
        self.assertEqual(terbit.jam(None), "–")

    def test_dms(self):
        self.assertEqual(terbit.dms(-2.5148611, "LU", "LS"), "2°30'53,5\" LS")
        self.assertEqual(terbit.dms(140.7046667, "BT", "BB"), "140°42'16,8\" BT")
        self.assertEqual(terbit.dms(-0.99999999, "LU", "LS"), "1°00'00,0\" LS")   # pembulatan detik ke menit

    def test_lokasi_lengkap(self):
        self.assertEqual(len(terbit.LOKASI), 42)
        self.assertEqual(len({k for k, _n, _p in terbit.LOKASI}), 42)
        self.assertEqual({p for _k, _n, p in terbit.LOKASI}, set(terbit.PROVINSI))


@unittest.skipUnless(ADA_EFEMERIS, "de421.bsp tidak ada")
class PeristiwaTest(TestCase):
    def test_peristiwa_2027(self):
        _kota("KOTA-JAYAPURA-PAPUA", "MERAUKE-PAPUA SELATAN")
        lok = terbit.lokasi()
        p = terbit.peristiwa(2027, lok)
        self.assertEqual([m["nama"] for m in p["musim"]], terbit.MUSIM)
        self.assertTrue(p["musim"][0]["waktu"].startswith("2027-03-21"))
        ger = {g["puncak"][:10]: g for g in p["gerhana"]}
        self.assertEqual(ger["2027-02-07"]["kode"], "cincin")
        self.assertEqual(ger["2027-08-02"]["kode"], "total")
        self.assertEqual(ger["2027-07-19"]["lokal"][0]["status"], "terlihat")       # Bulan penumbra, malam di Papua
        self.assertEqual(len(ger["2027-07-19"]["lokal"]), 2)
        hijri = [h["bulan_hijriah"] for h in p["hilal"]]
        self.assertEqual(len(hijri), len(set(hijri)))                               # tidak ada nama bulan dobel
        ramadan = next(h for h in p["hilal"] if h["bulan_hijriah"] == "Ramadan 1448 H")
        self.assertTrue(ramadan["ijtimak"].startswith("2027-02-07T00:56"))
        jpr = ramadan["lokasi"][0]
        self.assertTrue(jpr["mabims"])
        self.assertAlmostEqual(jpr["tinggi"], 5.5, delta=0.2)
        self.assertGreater(jpr["lama_menit"], 20)
        terbit.hari_tanpa_bayangan(2027, lok)
        self.assertEqual([h["waktu"][:10] for h in lok[0]["htb"]], ["2027-03-14", "2027-09-30"])
        self.assertEqual([h["waktu"][:10] for h in lok[1]["htb"]], ["2027-02-27", "2027-10-15"])


class LokasiTest(TestCase):
    def test_dari_tabel_kota(self):
        _kota("KOTA-JAYAPURA-PAPUA", "MERAUKE-PAPUA SELATAN")
        City.objects.create(name="SARMI-PAPUA", latitude=95.6, longitude=138.75)          # salah isi
        City.objects.create(name="SUPIORI-PAPUA", latitude=-8.508570, longitude=135.73)   # lintang kembar
        warn = []
        lok = terbit.lokasi(warn)
        self.assertEqual([x["nama"] for x in lok], ["Kota Jayapura", "Kabupaten Supiori", "Kabupaten Merauke"])
        self.assertEqual([x["no"] for x in lok], [1, 2, 3])
        teks = " ".join(warn)
        self.assertIn("Kabupaten Sarmi: koordinat 95.6", teks)
        self.assertIn("Kabupaten Keerom: titik 'KEEROM-PAPUA' tidak ada", teks)
        self.assertIn("Kabupaten Merauke: lintang sama persis dengan Kabupaten Supiori", teks)


@unittest.skipUnless(ADA_EFEMERIS, "de421.bsp tidak ada")
class HitungTest(TestCase):
    def test_sama_dengan_buletin_2024(self):
        """Kota Jayapura pada koordinat buletin 2024: hasil dibulatkan sama dengan tabel buletin 2024."""
        _kota("KOTA-JAYAPURA-PAPUA")
        x = terbit.hitung(2024, terbit.lokasi())[0]
        self.assertEqual(len(x["terbit"]), 366)
        hari = {datetime.date(2024, 1, 1): ("05:32", "17:48"), datetime.date(2024, 4, 1): ("05:39", "17:43"),
                datetime.date(2024, 7, 1): ("05:42", "17:40"), datetime.date(2024, 10, 1): ("05:23", "17:31")}
        for d, (a, b) in hari.items():
            i = (d - datetime.date(2024, 1, 1)).days
            self.assertEqual((terbit.jam(x["terbit"][i]), terbit.jam(x["terbenam"][i])), (a, b), d)
        s = terbit.ringkasan(2024, x)
        self.assertIn("Desember", s["siang_max"][1])                     # belahan selatan: siang terpanjang Desember
        self.assertIn("Juni", s["siang_min"][1])


@unittest.skipUnless(ADA_EFEMERIS, "de421.bsp tidak ada")
class DokumenTest(TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bterbit-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_docx(self):
        from docx import Document
        _kota("KOTA-JAYAPURA-PAPUA", "RAJAAMPAT-PAPUABRTDY")
        d = terbit.collect(2027, [])
        self.assertEqual(d["provinsi"], ["Papua", "Papua Barat Daya"])
        redaksi = {"kepala": "Lidya, S.Si", "editor": "Jambari, S.Tr, M.Si", "tim": ["Richard M Pangkali"]}
        halaman = {"kata": 1, "isi": 2, "metode": 3, "Kota Jayapura": 6, "Kabupaten Raja Ampat": 8}
        terbit.build_docx(d, {}, self.tmp, self.tmp / "b.docx", "menit", redaksi, datetime.date(2026, 12, 30),
                          halaman)
        doc = Document(str(self.tmp / "b.docx"))
        text = "\n".join(t.text or "" for t in doc.element.body.iter(terbit._w("w:t")))
        self.assertIn("TERBIT DAN TERBENAM MATAHARI", text)
        self.assertIn("TAHUN 2027", text)
        self.assertIn("di 2 ibu kota kabupaten/kota di Provinsi Papua dan Papua Barat Daya", text)
        self.assertIn("Jayapura, 30 Desember 2026", text)
        self.assertIn("Lidya, S.Si", text)
        self.assertIn("KOTA JAYAPURA", text)
        self.assertIn("KABUPATEN RAJA AMPAT", text)
        self.assertIn("Januari – Juni 2027", text)
        self.assertIn("Juli – Desember 2027", text)
        self.assertIn("Sepanjang tahun 2027, Matahari terbit paling awal", text)
        self.assertIn("Kab. Raja Ampat", text)                           # Daftar Isi
        self.assertIn("\n8\n", text)                                     # nomor halaman Daftar Isi
        header = doc.sections[1].header.paragraphs[0].text
        self.assertEqual(header, "Buletin Terbit dan Terbenam Matahari Tahun 2027")
        self.assertEqual(doc.sections[0].header.paragraphs[0].text, "")    # sampul tanpa kepala halaman
        # 2 lokasi × 2 semester tabel harian + tabel lokasi + daftar isi + redaksi + tanda tangan
        harian = [t for t in doc.tables if len(t.rows) == 34]
        self.assertEqual(len(harian), 4)
        self.assertIn("Koordinat perhitungan (No. 1 pada Tabel 1):  2°30'53,5\" LS  140°42'16,8\" BT", text)
        self.assertIn("(−2,514861°; 140,704667°)", text)                  # baris koordinat di tabel harian
        self.assertEqual(harian[0].cell(3, 0).text, "1")
        self.assertRegex(harian[0].cell(3, 1).text, r"^0[56]:\d\d$")
        self.assertEqual(harian[0].cell(33, 3).text, "")                  # 31 Februari kosong
        # peristiwa astronomis
        for judul in ("PERISTIWA ASTRONOMIS TAHUN 2027", "Ekuinoks dan Solstis", "Fase Bulan", "Gerhana",
                      "HARI TANPA BAYANGAN", "HISAB HILAL AWAL BULAN HIJRIAH", "HILAL AWAL RAMADAN 1448 H",
                      "Gerhana Matahari Total", "Gerhana Bulan Penumbra"):
            self.assertIn(judul, text)
        self.assertIn("Ijtimak: 7 Februari 2027 pukul 00.56.07 WIT", text)
        self.assertIn("Hari Tanpa Bayangan terjadi pada 14 Maret dan 30 September", text)   # Kota Jayapura


@override_settings(PRIVATE_MEDIA_ROOT=tempfile.mkdtemp(prefix="bterbit-view-"))
class ViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("petugas", password="x")
        self.client.force_login(self.user)

    def tearDown(self):
        from django.conf import settings
        shutil.rmtree(Path(settings.PRIVATE_MEDIA_ROOT) / terbit.KIND, ignore_errors=True)

    def test_login_wajib(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("buletin:terbit_index")).status_code, 302)

    def test_index_dan_menu(self):
        r = self.client.get(reverse("buletin:terbit_index"))
        self.assertContains(r, 'name="fmt"')
        self.assertContains(r, 'name="ttd"')
        self.assertContains(r, 'name="kepala"')
        self.assertContains(r, 'href="/lapbul/buletin-terbit-terbenam/"')        # menu samping

    def test_siapkan(self):
        url = reverse("buletin:terbit_siapkan")
        r = self.client.post(url, {"year": 2010})
        self.assertRedirects(r, reverse("buletin:terbit_index"))
        with mock.patch("buletin.tasks.build_buletin_terbit.delay") as delay:
            r = self.client.post(url, {"year": 2027, "fmt": "detik", "ttd": "2026-12-30"})
        delay.assert_called_once_with(2027, "detik", None, "2026-12-30")
        self.assertRedirects(r, reverse("buletin:terbit_pratinjau", args=[2027]), fetch_redirect_response=False)
        st = terbit.status(2027)
        self.assertEqual((st["state"], st["fmt"], st["ttd"]), ("building", "detik", "2026-12-30"))
        r = self.client.get(reverse("buletin:terbit_pratinjau", args=[2027]))
        self.assertContains(r, 'name="year" value="2027"')                         # halaman proses
        self.assertEqual(self.client.get(reverse("buletin:terbit_unduh", args=[2027, "pdf"])).status_code, 404)

    def test_tanggal_tidak_valid(self):
        with mock.patch("buletin.tasks.build_buletin_terbit.delay") as delay:
            r = self.client.post(reverse("buletin:terbit_siapkan"), {"year": 2027, "ttd": "30-12-2026"})
        delay.assert_not_called()
        self.assertRedirects(r, reverse("buletin:terbit_index"))

    def test_siap_dan_unduh(self):
        out = terbit.edisi_dir(2027)
        out.mkdir(parents=True)
        (out / terbit.PDF_NAME).write_bytes(b"%PDF-1.4 contoh")
        (out / terbit.DOCX_NAME).write_bytes(b"PK contoh")
        hari = 365
        builder.write_json(out / "data.json", {
            "year": 2027, "n": 1, "provinsi": ["Papua"], "fmt": "menit",
            "lokasi": [{"nama": "Kota Jayapura", "provinsi": "Papua", "lat": -2.56, "lon": 140.69, "no": 1,
                        "terbit": [19950.0] * hari, "terbenam": [64100.0] * hari}]})
        terbit.set_status(2027, state="ready", warnings=["Catatan uji"], ttd="2026-12-30", n=1, fmt="menit",
                          redaksi={"kepala": "Herlambang Hudha, S.Si, M.Si"})
        r = self.client.get(reverse("buletin:terbit_pratinjau", args=[2027]))
        self.assertContains(r, "Catatan uji")
        self.assertContains(r, "?inline=1")
        self.assertContains(r, "05:33")                                            # 19950 detik = 05:32:30 → 05:33
        self.assertContains(r, "30 Desember 2026")
        r = self.client.get(reverse("buletin:terbit_unduh", args=[2027, "pdf"]) + "?inline=1")
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertIn("inline", r["Content-Disposition"])
        r = self.client.get(reverse("buletin:terbit_index"))
        self.assertContains(r, "Tahun 2027")
        self.assertContains(r, "1 lokasi")
