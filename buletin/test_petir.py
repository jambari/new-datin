"""Uji Buletin Tahunan Petir (buletin/petir.py, views_petir.py)."""
import datetime
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from lightning.models import Strike

from . import builder, petir

WIT = datetime.timezone(datetime.timedelta(hours=9))


def _strike(waktu, lat=-2.55, lon=140.70, jenis=0, ms=0):
    epoch = int(waktu.timestamp() * 1000) + ms
    return Strike(epoch_ms=epoch, timestamp=waktu + datetime.timedelta(milliseconds=ms), latitude=lat, longitude=lon,
                  strike_type=jenis)


def _raw(year=2025):
    """Hitungan mentah kecil: sambaran di Jayapura Utara (sel 48, 50) dan Muara Tami (sel 36, 64)."""
    jam = [(f"{year}-01-05", 15, 0, 300), (f"{year}-01-05", 15, 1, 500), (f"{year}-01-18", 2, 1, 900),
           (f"{year}-01-18", 3, 0, 100), (f"{year}-03-04", 16, 0, 40), (f"{year}-03-04", 16, 1, 60)]
    grid = [(1, 48, 50, 0, 200), (1, 48, 50, 1, 900), (1, 36, 64, 0, 200), (1, 36, 64, 1, 500), (1, 40, 60, 1, 0),
            (1, 49, 51, 0, 1), (3, 48, 50, 0, 40), (3, 48, 50, 1, 60), (3, 35, 65, 1, 1), (3, 45, 45, 0, 1)]
    ada = sorted({(datetime.date(year, 1, 1) + datetime.timedelta(days=i)).isoformat() for i in range(365)}
                 - {f"{year}-04-09", f"{year}-04-10", f"{year}-04-12"})
    return {"jam": jam, "grid": grid, "mentah": 2600, "hari_ada": ada}


class FormatTest(TestCase):
    def test_format(self):
        self.assertEqual(petir.angka(1164920), "1.164.920")
        self.assertEqual(petir.angka(1529.83, 1), "1.529,8")
        self.assertEqual(petir.persen(1, 3), "33,3")
        self.assertEqual(petir.rentang_hari([9, 10, 12, 3]), "3, 9–10, dan 12")
        self.assertEqual(petir.rentang_hari([20, 22]), "20 dan 22")
        self.assertEqual(petir.tgl("2025-01-05"), "5 Januari 2025")

    def test_ambang(self):
        self.assertEqual(petir.bulat_rapi(4.1), 5)
        self.assertEqual(petir.bulat_rapi(23), 20)
        self.assertEqual(petir.bulat_rapi(247), 200)
        self.assertEqual(petir.bulat_rapi(0.3), 1)
        self.assertEqual(petir.naik_rapi(5), 10)


class AgregatTest(TestCase):
    def test_rekaman_kembar_dan_batas(self):
        t = datetime.datetime(2025, 1, 5, 15, 30, tzinfo=WIT)
        rows = [_strike(t), _strike(t), _strike(t),                       # satu sambaran, terimpor tiga kali
                _strike(t, ms=5), _strike(t, jenis=1, ms=9),               # sambaran lain (CG+, CG−)
                _strike(t, jenis=2, ms=11),                                # IC: tidak dihitung
                _strike(t, lat=-1.5, ms=13),                               # di luar kotak, tetapi tanda ada data
                _strike(datetime.datetime(2025, 1, 5, 23, 59, 59, tzinfo=WIT), jenis=1),
                _strike(datetime.datetime(2025, 1, 6, 0, 0, 1, tzinfo=WIT), jenis=1),     # tanggal WIT berikutnya
                _strike(datetime.datetime(2026, 1, 1, 0, 0, 1, tzinfo=WIT))]              # tahun lain
        Strike.objects.bulk_create(rows)
        raw = petir.agregat(2025)
        hari = {}
        for iso, _h, t_, c in raw["jam"]:
            hari[(iso, t_)] = hari.get((iso, t_), 0) + c
        self.assertEqual(hari, {("2025-01-05", 0): 2, ("2025-01-05", 1): 2, ("2025-01-06", 1): 1})
        self.assertEqual(raw["mentah"], 7)
        self.assertEqual(raw["hari_ada"], ["2025-01-05", "2025-01-06"])
        self.assertEqual(sum(c for *_x, c in raw["grid"]), 5)
        self.assertIn((1, 46, 49, 0, 2), [tuple(r) for r in raw["grid"]])     # −2,55 / 140,70 → sel (46, 49)


class OlahTest(TestCase):
    def setUp(self):
        self.warn = []
        self.d = petir.olah(2025, _raw(), self.warn)

    def test_rekap(self):
        d = self.d
        jan = d["bulan"][0]
        self.assertEqual((jan["pos"], jan["neg"], jan["total"], jan["aktif"]), (400, 1400, 1800, 2))
        self.assertEqual(jan["puncak"], {"tanggal": "2025-01-18", "n": 1000})
        self.assertEqual(jan["puncak_pos"], {"tanggal": "2025-01-05", "n": 300})
        self.assertEqual(jan["jam_puncak"], 2)
        self.assertEqual(d["tahun"]["total"], 1900)
        self.assertEqual((d["tahun"]["bulan_maks"], d["tahun"]["bulan_min"]), (1, 3))
        self.assertEqual(d["bulan"][3]["kosong"], ["2025-04-09", "2025-04-10", "2025-04-12"])
        self.assertIn("Tidak ada data sensor pada 3 hari", self.warn[0])
        self.assertAlmostEqual(d["bulan"][3]["rata"], 0)

    def test_distrik(self):
        p = self.d["bulan"][0]["peta"]
        nama = {x["nama"]: x for x in p["distrik"]}
        self.assertEqual(nama["Jayapura Utara"]["total"], 1101)
        self.assertEqual(nama["Muara Tami"]["total"], 700)
        self.assertEqual(p["kota"], 1801)
        self.assertEqual(p["distrik"][0]["nama"], "Jayapura Utara")
        self.assertTrue(p["batas"][0] < p["batas"][1])
        teks = petir.teks_distrik(p)
        self.assertIn("Sambaran terbanyak terjadi di Distrik Jayapura Utara (1.101 kali), yang sekaligus", teks)

    def test_teks_bulan(self):
        jan = self.d["bulan"][0]
        p1, p2, p3 = petir.teks_bulan(jan, 2025, 5, 6, 3)
        self.assertIn("tercatat 1.800 sambaran petir awan ke tanah", p1)
        self.assertIn("400 sambaran CG+ (22,2%)", p1)
        self.assertIn("pada 2 dari 31 hari", p1)
        self.assertIn("tertinggi terjadi pada tanggal 18 Januari 2025, yaitu 1.000 kali", p2)
        self.assertIn("CG+ terbanyak terjadi pada tanggal 5 Januari 2025, yaitu 300 kali, sedangkan CG− terbanyak pada "
                      "tanggal 18 Januari 2025, yaitu 900 kali (Gambar 5)", p2)
        self.assertIn("pukul 02.00–02.59 WIT", p2)
        self.assertIn("(Gambar 6)", p3)
        self.assertIn("disajikan pada Tabel 3", p3)
        apr = petir.teks_bulan(self.d["bulan"][3], 2025, 1, None, 1)
        self.assertIn("tidak tercatat sambaran", apr[0])
        self.assertIn("Data tidak tersedia pada tanggal 9–10 dan 12 April 2025", apr[1])
        mar = petir.teks_bulan(self.d["bulan"][2], 2025, 1, None, 1, self.d["bulan"][1])
        self.assertIn("sama-sama terjadi pada tanggal tersebut", mar[1])

    def test_tahun_belum_lengkap(self):
        raw = _raw(2026)
        raw["hari_ada"] = [x for x in raw["hari_ada"] if x <= "2026-12-29"]
        warn = []
        with mock.patch("buletin.petir.datetime") as dt:
            dt.date.side_effect = datetime.date
            dt.date.today.return_value = datetime.date(2026, 12, 30)
            dt.date.fromisoformat = datetime.date.fromisoformat
            dt.timedelta = datetime.timedelta
            dt.timezone = datetime.timezone
            d = petir.olah(2026, raw, warn)
        self.assertEqual(d["akhir_data"], "2026-12-29")
        self.assertIn("Tahun 2026 belum lengkap: data baru sampai 29 Desember 2026.", warn)


class DokumenTest(TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bpetir-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_docx(self):
        from docx import Document
        d = petir.olah(2025, _raw(), [])
        figs = {"bulanan": petir.grafik_bulanan(self.tmp / "bulanan.png", d),
                "harian1": petir.grafik_harian(self.tmp / "harian-01.png", d["bulan"][0])}
        petir.build_docx(d, figs, self.tmp, self.tmp / "b.docx", None, datetime.date(2026, 12, 30),
                         {"kata": 1, "isi": 2, "b1": 8})
        doc = Document(str(self.tmp / "b.docx"))
        teks = "\n".join(p.text for p in doc.paragraphs)
        self.assertEqual(doc.paragraphs[0].text, "KATA PENGANTAR")                  # tanpa sampul
        self.assertEqual(len(doc.sections), 1)
        sel = "\n".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
        for judul in ("KATA PENGANTAR", "DAFTAR ISI", "BAB I  PENDAHULUAN", "BAB II  DATA DAN METODE",
                      "BAB III  ANALISIS SAMBARAN PETIR TAHUN 2025", "BAB IV  ANALISIS BULANAN", "4.1  JANUARI 2025",
                      "4.12  DESEMBER 2025", "TIPS MENGHINDARI RISIKO TERSAMBAR PETIR", "DAFTAR ISTILAH"):
            self.assertIn(judul, teks)
        self.assertIn("Jayapura, 30 Desember 2026", sel)
        self.assertIn("2,01°–3,01° LS dan 140,20°–141,20° BT", teks)
        self.assertIn("Rekaman kembar", teks)
        self.assertIn("4.1  Januari 2025", sel)                       # Daftar Isi
        self.assertIn("1.800", sel)                                    # tabel rekap / harian
        self.assertIn("Rata-rata per hari", sel)
        self.assertEqual(doc.sections[0].header.paragraphs[0].text, "Buletin Tahunan Listrik Udara Tahun 2025")
        # tabel harian: judul + 31 hari + jumlah + rata-rata
        harian = [t for t in doc.tables if t.rows[0].cells[0].text == "No" and len(t.columns) == 5]
        self.assertEqual(len(harian), 12)
        self.assertEqual(len(harian[0].rows), 34)
        for salah in ("Resiko", "dirubah", "sendal", "tundukan", "Inter Cloud", "diatas"):
            self.assertNotIn(salah, teks)


@override_settings(PRIVATE_MEDIA_ROOT=tempfile.mkdtemp(prefix="bpetir-view-"))
class ViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("petugas", password="x")
        self.client.force_login(self.user)

    def tearDown(self):
        from django.conf import settings
        shutil.rmtree(Path(settings.PRIVATE_MEDIA_ROOT) / petir.KIND, ignore_errors=True)

    def test_login_wajib(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("buletin:petir_index")).status_code, 302)

    def test_index_dan_menu(self):
        r = self.client.get(reverse("buletin:petir_index"))
        self.assertContains(r, 'name="ttd"')
        self.assertContains(r, 'name="kepala"')
        self.assertNotContains(r, 'name="fmt"')
        self.assertContains(r, 'href="/lapbul/buletin-petir/"')                     # menu samping

    def test_siapkan(self):
        url = reverse("buletin:petir_siapkan")
        r = self.client.post(url, {"year": 2010})
        self.assertRedirects(r, reverse("buletin:petir_index"))
        r = self.client.post(url, {"year": datetime.date.today().year + 1})            # tahun mendatang ditolak
        self.assertRedirects(r, reverse("buletin:petir_index"))
        with mock.patch("buletin.tasks.build_buletin_petir.delay") as delay:
            r = self.client.post(url, {"year": 2025, "ttd": "2026-12-30"})
        delay.assert_called_once_with(2025, None, "2026-12-30")
        self.assertRedirects(r, reverse("buletin:petir_pratinjau", args=[2025]), fetch_redirect_response=False)
        self.assertEqual(petir.status(2025)["state"], "building")
        r = self.client.get(reverse("buletin:petir_pratinjau", args=[2025]))
        self.assertContains(r, 'name="year" value="2025"')                           # halaman proses
        self.assertEqual(self.client.get(reverse("buletin:petir_unduh", args=[2025, "pdf"])).status_code, 404)

    def test_siap_dan_unduh(self):
        out = petir.edisi_dir(2025)
        out.mkdir(parents=True)
        (out / petir.PDF_NAME).write_bytes(b"%PDF-1.4 contoh")
        (out / petir.DOCX_NAME).write_bytes(b"PK contoh")
        d = petir.olah(2025, _raw(), [])
        builder.write_json(out / "data.json", {**petir.untuk_json(d), "figs": {}})
        petir.set_status(2025, state="ready", warnings=["Catatan uji"], ttd="2026-12-30", total=1900,
                         redaksi={"kepala": "Herlambang Hudha, S.Si, M.Si"}, akhir_data="2025-12-31")
        r = self.client.get(reverse("buletin:petir_pratinjau", args=[2025]))
        self.assertContains(r, "Catatan uji")
        self.assertContains(r, "?inline=1")
        self.assertContains(r, "1.900")
        self.assertContains(r, "18 Januari (1.000)")
        self.assertContains(r, "30 Desember 2026")
        r = self.client.get(reverse("buletin:petir_unduh", args=[2025, "docx"]))
        self.assertIn("Buletin Tahunan Listrik Udara 2025.docx", r["Content-Disposition"])
        r = self.client.get(reverse("buletin:petir_index"))
        self.assertContains(r, "Tahun 2025")
        self.assertContains(r, "1.900 sambaran CG")
