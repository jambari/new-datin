"""Buletin Tahunan Gempa: penyaringan wilayah, data, dokumen Word, halaman."""
import datetime
import shutil
import tempfile
import zipfile
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from repository.models import FeltEarthquake, ShakemapEvent

from . import tahunan, tahunan_dokumen, wilayah
from .terbit import tanggal_id

UTC = datetime.timezone.utc


class WilayahTest(TestCase):
    def setUp(self):
        self.p = wilayah.pembagi(100)

    def test_darat_tiap_provinsi(self):
        self.assertEqual(self.p.bagi(-2.55, 140.70), ("Papua", "darat"))            # Kota Jayapura
        self.assertEqual(self.p.bagi(-4.10, 138.95), ("Papua Pegunungan", "darat"))  # Wamena
        self.assertEqual(self.p.bagi(-8.45, 140.45), ("Papua Selatan", "darat"))     # Merauke

    def test_laut_dekat_pantai_masuk(self):
        self.assertEqual(self.p.bagi(-2.20, 140.70), ("Papua", "laut"))              # utara Jayapura
        self.assertEqual(self.p.bagi(-0.70, 136.10), ("Papua", "laut"))              # utara Biak
        self.assertEqual(self.p.bagi(-9.30, 140.20), ("Papua Selatan", "laut"))      # Laut Arafura

    def test_papua_nugini(self):
        self.assertEqual(self.p.bagi(-2.68, 141.30), (wilayah.PNG, "darat"))    # Vanimo
        self.assertEqual(self.p.bagi(-6.10, 141.60), (wilayah.PNG, "darat"))    # pedalaman Western Province
        self.assertEqual(self.p.bagi(-2.30, 141.80), (wilayah.PNG, "laut"))     # laut utara Vanimo
        self.assertEqual(self.p.bagi(-2.60, 140.62), ("Papua", "darat"))        # Abepura (Jayapura) tetap Papua

    def test_di_luar_wilayah(self):
        self.assertIsNone(self.p.bagi(-0.86, 134.06))     # Manokwari (darat Papua Barat)
        self.assertIsNone(self.p.bagi(-3.37, 135.50))     # Nabire (darat Papua Tengah)
        self.assertIsNone(self.p.bagi(-3.55, 143.63))     # Wewak, PNG: di timur tepi peta buletin
        self.assertIsNone(self.p.bagi(1.80, 140.00))      # Samudra Pasifik > 100 km dari pantai
        self.assertIsNone(self.p.bagi("x", None))

    def test_jarak_laut_mengatur_cakupan(self):
        # ± 1,3° (± 145 km) di utara pantai Sarmi: masuk bila 150 km, tidak bila 100 km.
        self.assertIsNone(wilayah.pembagi(100).bagi(-0.55, 139.0))
        self.assertEqual(wilayah.pembagi(150).bagi(-0.55, 139.0), ("Papua", "laut"))

    def test_impor_shapefile(self):
        """Perintah impor menulis GeoJSON tiga provinsi dari shapefile (di sini: hasil impor sendiri)."""
        from django.contrib.gis.gdal import DataSource  # noqa: F401  (GDAL tersedia)
        from django.core.management import call_command
        from django.core.management.base import CommandError
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        with zipfile.ZipFile(tmp / "kosong.zip", "w") as z:
            z.writestr("readme.txt", "tanpa shapefile")
        with self.assertRaises(CommandError):
            call_command("impor_wilayah_buletin", str(tmp / "kosong.zip"))
        fc = wilayah.geojson_provinsi()
        self.assertEqual([f["properties"]["provinsi"] for f in fc["features"]], wilayah.PROVINSI)


def _events():
    return [
        {"lat": -2.55, "lon": 140.70, "mag": 2.4, "depth": 10, "time": "2026-01-05 01:00:00", "location": "Jayapura"},
        {"lat": -2.20, "lon": 140.70, "mag": 5.2, "depth": 75, "time": "2026-01-20 02:00:00",
         "location": "28 Km Utara Kota-Jayapura-Papua"},
        {"lat": -4.10, "lon": 138.95, "mag": 3.5, "depth": 320, "time": "2026-03-02 03:00:00", "location": "Wamena"},
        {"lat": -0.86, "lon": 134.06, "mag": 4.0, "depth": 10, "time": "2026-03-09 04:00:00", "location": "Manokwari"},
    ]


class CollectTest(TestCase):
    def setUp(self):
        FeltEarthquake.objects.create(event_datetime=datetime.datetime(2026, 1, 20, 2, 0, 0, tzinfo=UTC),
                                      latitude=-2.20, longitude=140.70, magnitude=5.2, depth_km=75,
                                      wilayah="Pusat gempa berada di laut 28 km Utara Kota Jayapura",
                                      dirasakan="IV Jayapura, III Sentani")
        FeltEarthquake.objects.create(event_datetime=datetime.datetime(2026, 3, 9, 4, 0, 0, tzinfo=UTC),
                                      latitude=-0.86, longitude=134.06, magnitude=4.0, depth_km=10,
                                      wilayah="Pusat gempa berada di darat Manokwari", dirasakan="III Manokwari")
        # Gempabumi 31 Des 2025 20:00 UTC = 1 Jan 2026 05:00 WIT: masuk tahun 2026 (tahun WIT).
        FeltEarthquake.objects.create(event_datetime=datetime.datetime(2025, 12, 31, 20, 0, 0, tzinfo=UTC),
                                      latitude=-2.55, longitude=140.70, magnitude=3.1, depth_km=10,
                                      wilayah="Pusat gempa berada di darat Kota Jayapura", dirasakan="II Jayapura")
        ShakemapEvent.objects.create(event_id="20260120090000", latitude=-2.2, longitude=140.7, magnitude=5.2,
                                     depth=75, event_time=datetime.datetime(2026, 1, 20, 2, 0, tzinfo=UTC),
                                     location_string="Jayapura", shakemap_image="shakemaps/contoh.jpg")

    def test_collect(self):
        with mock.patch.object(tahunan, "_events", return_value=_events()):
            d = tahunan.collect(2026, "qc", 100)
        self.assertEqual((d["n_sumber"], d["n"], d["darat"], d["laut"]), (4, 3, 2, 1))
        self.assertEqual(d["month"][:3], [2, 0, 1])
        self.assertEqual([p["total"] for p in d["provinsi"]], [2, 1, 0, 0])   # + Papua Nugini
        self.assertEqual(dict(d["mag_dist"]), {"M < 3,0": 1, "3,0 ≤ M < 5,0": 1, "M ≥ 5,0": 1})
        self.assertEqual([r[0] for r in d["mag_bulan"]], [1, 0, 0, 1])
        self.assertEqual([r[2] for r in d["depth_bulan"]], [0, 0, 1])
        self.assertEqual(d["biggest"]["mag"], 5.2)
        # Dirasakan: Manokwari di luar wilayah; kejadian 1 Jan WIT ikut 2026; nomor urut waktu.
        self.assertEqual(d["felt_total"], 3)
        self.assertEqual([(f["no"], f["tanggal"]) for f in d["felt"]], [(1, "1 Januari"), (2, "20 Januari")])
        self.assertEqual(d["felt_bulan"][0], 2)
        self.assertTrue(d["felt"][1]["is_shakemap"])
        self.assertEqual(d["felt_mmi_max_romawi"], "IV")
        # Per provinsi (urutan Papua, Papua Pegunungan, Papua Selatan), dirasakan ikut provinsinya.
        self.assertEqual([(p["nama"], p["n"], len(p["felt"])) for p in d["per_provinsi"]],
                         [("Papua", 2, 2), ("Papua Pegunungan", 1, 0), ("Papua Selatan", 0, 0)])
        self.assertEqual(d["per_provinsi"][1]["depth_dist"][2][1], 1)
        self.assertEqual(d["per_provinsi"][0]["biggest"]["mag"], 5.2)
        self.assertEqual(len(d["events"]), 3)
        self.assertEqual(d["dikecualikan"], [])

    def test_kejadian_dikecualikan(self):
        ev = _events() + [{"lat": -6.35, "lon": 140.83, "mag": 3.1, "depth": 10, "time": "2026-01-28 03:07:55",
                           "location": "65 Km Tenggara Bovendigoel"},
                          {"lat": -6.56, "lon": 139.31, "mag": 3.5, "depth": 10, "time": "2026-02-12 13:11:09",
                           "location": "Mappi"}]
        with mock.patch.object(tahunan, "_events", return_value=ev):
            d = tahunan.collect(2026, "qc", 100)
        # Selisih 1 detik dari daftar: dikecualikan; selisih 3 detik: tetap dihitung.
        self.assertEqual([e["time"] for e in d["dikecualikan"]], ["2026-01-28 03:07:55"])
        self.assertEqual(d["n"], 4)
        self.assertEqual(d["per_provinsi"][2]["n"], 1)

    def test_excel(self):
        from openpyxl import load_workbook
        from . import tahunan_excel
        with mock.patch.object(tahunan, "_events", return_value=_events()):
            d = tahunan.collect(2026, "qc", 100)
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        tahunan_excel.buat(d, tmp / "b.xlsx")
        wb = load_workbook(tmp / "b.xlsx")
        self.assertEqual(wb.sheetnames, ["Ringkasan", "Daftar Kejadian", "Gempabumi Dirasakan", "Statistik", "Papua",
                                         "Papua Pegunungan", "Papua Selatan"])
        daftar = wb["Daftar Kejadian"]
        self.assertEqual(daftar.max_row, 4)                                 # kepala + 3 kejadian
        self.assertEqual(daftar["J3"].value, "Papua")
        self.assertEqual(daftar["C2"].value, datetime.datetime(2026, 1, 5, 10, 0))   # WIT = UTC + 9
        self.assertEqual(wb["Gempabumi Dirasakan"].max_row, 3)
        self.assertEqual(len(wb["Statistik"]._charts), 5)
        self.assertEqual(wb["Statistik"]["B5"].value, 2)                    # Januari
        self.assertEqual(wb["Papua Pegunungan"]["B7"].value, 1)             # Maret
        self.assertEqual(len(wb["Ringkasan"]._charts), 1)


class DocxTest(TestCase):
    def setUp(self):
        FeltEarthquake.objects.create(event_datetime=datetime.datetime(2026, 1, 20, 2, 0, 0, tzinfo=UTC),
                                      latitude=-2.20, longitude=140.70, magnitude=5.2, depth_km=75,
                                      wilayah="Pusat gempa berada di laut 28 km Utara KOTA-JAYAPURA-PAPUA",
                                      dirasakan="IV Jayapura")
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def _build(self, year, **kw):
        from docx import Document
        with mock.patch.object(tahunan, "_events", return_value=[dict(e, time=f"{year}" + e["time"][4:])
                                                                for e in _events()]):
            d = tahunan.collect(year, "integrasi", 100)
        figs = {"bulan": tahunan.grafik.per_bulan(self.tmp / "per-bulan.png", d["month"]),
                "mag": tahunan.grafik.distribusi(self.tmp / "mag.png", d["mag_dist"], tahunan.grafik.WARNA_MAG)}
        tahunan.build_docx(d, figs, self.tmp, self.tmp / "b.docx", **kw)
        doc = Document(str(self.tmp / "b.docx"))
        text = "\n".join(t.text or "" for t in doc.element.body.iter(tahunan_dokumen._w("w:t")))
        return doc, text

    def test_dokumen(self):
        doc, text = self._build(2026)
        for judul in ("Gempabumi", "Tahun 2026", "KATA PENGANTAR", "DAFTAR ISI", "SUSUNAN REDAKSI",
                      "KONDISI GEOLOGI DAN TEKTONIK", "CATATAN GEMPABUMI 2026", "SEISMISITAS PER PROVINSI",
                      "PROVINSI PAPUA", "PROVINSI PAPUA PEGUNUNGAN", "PROVINSI PAPUA SELATAN", "GEMPABUMI DIRASAKAN",
                      "GEMPABUMI DALAM ANGKA", "GEMPABUMI DIRASAKAN PER BULAN", "JANUARI 2026", "DESEMBER 2026",
                      "DAFTAR ISTILAH"):
            self.assertIn(judul, text)
        self.assertIn("mencatat 3 kejadian gempabumi", text)               # Kata Pengantar dari data
        self.assertIn("kritik dan saran yang membangun", text)
        self.assertIn("Zona Sesar Wapoga", text)                           # bab geologi dari tahunan_teks
        self.assertNotIn("Waipoga", text)
        self.assertIn("Modified Mercalli Intensity", text)
        self.assertIn("Magnitudo momen, dihitung dari momen seismik", text)
        self.assertIn("Gap Azimut", text)
        self.assertNotIn("S,Si", text)
        self.assertIn("Kejadian gempabumi", text)                          # kotak angka kunci
        self.assertIn("No. 1", text)                                       # kartu gempabumi dirasakan
        self.assertIn("28 km utara Kota Jayapura (laut)", text)
        self.assertIn("IV Jayapura", text)
        self.assertIn("tidak ada gempabumi dirasakan", text)
        self.assertIn("Tidak ada gempabumi tercatat di Provinsi Papua Selatan", text)
        self.assertIn("BAB 6\nGEMPABUMI DIRASAKAN PER BULAN", text)
        self.assertIn("berlokasi 28 km utara Kota Jayapura (laut), dan dirasakan", text)
        self.assertNotIn("Tahun 2025", text)
        # Dua gambar geologi + grafik; tanpa gambar sisa template.
        images = [p for p in doc.part.package.iter_parts() if "image" in p.content_type]
        self.assertGreaterEqual(len(images), 4)
        self.assertEqual(len(doc.sections), 2)                              # sampul + isi bernomor halaman
        self.assertEqual(doc.sections[1].header.paragraphs[0].text,
                         "Buletin Gempabumi Tahunan 2026\tStasiun Geofisika Kelas I Jayapura")

    def test_redaksi_dan_daftar_isi(self):
        doc, text = self._build(2026, redaksi={"kepala": "Lidya N. Hutapea, S.Si",
                                               "editor": "Alif Muhammad Annabal, S.Tr.Inst, M.Sc",
                                               "tim": ["Rivaldo Marcelino Sihombing, S.Tr.Inst"]},
                                halaman={"kata": 1, "catatan": 12, "prov_papua-pegunungan": 13, "dirasakan": 14, 1: 21,
                                         12: 39, "istilah": 40})
        self.assertIn("Alif Muhammad Annabal", text)
        self.assertIn("Rivaldo Marcelino Sihombing", text)
        self.assertNotIn("Achmad Prasetia Budi", text)
        self.assertNotIn("Herlambang", text)
        self.assertEqual(text.count("Lidya N. Hutapea, S.Si"), 2)          # tanda tangan + redaksi
        toc = next(t for t in doc.tables if t.cell(0, 0).text == "PENDAHULUAN")
        sel = [c.text.strip() for r in toc.rows for c in r.cells]
        nomor = {}
        for k in range(len(sel) - 1):
            if sel[k] and sel[k] not in nomor:
                nomor[sel[k]] = next((v for v in sel[k + 1:k + 7] if v != sel[k]), "")
        self.assertEqual(nomor["Kata Pengantar"], "1")
        self.assertEqual(nomor["Catatan Gempabumi 2026"], "12")
        self.assertEqual(nomor["Gempabumi Dirasakan"], "14")
        self.assertEqual(nomor["3.2  Provinsi Papua Pegunungan"], "13")
        self.assertIn("Seismisitas per Provinsi", sel)
        self.assertEqual((nomor["Januari"], nomor["Desember"], nomor["Daftar Istilah"]), ("21", "39", "40"))

    def test_halaman_bagian(self):
        pages = ["", "KATA PENGANTAR", "DAFTAR ISI Kondisi Geologi dan Tektonik Januari", "BAB 1 KONDISI GEOLOGI DAN "
                 "TEKTONIK", "x", "CATATAN GEMPABUMI 2026", "SEISMISITAS PER PROVINSI 3.1 PROVINSI PAPUA",
                 "3.2 PROVINSI PAPUA PEGUNUNGAN", "3.3 PROVINSI PAPUA SELATAN", "GEMPABUMI DIRASAKAN",
                 "GEMPABUMI DALAM ANGKA", "GEMPABUMI DIRASAKAN PER BULAN JANUARI 2026 FEBRUARI 2026", "MARET 2026",
                 "DAFTAR ISTILAH"]
        with mock.patch("subprocess.run") as run:
            run.return_value.stdout = "\f".join(pages)
            h = tahunan.halaman_bagian("x.pdf", 2026)
        self.assertEqual((h["kata"], h["isi"], h["geologi"], h["catatan"], h["provinsi"]), (1, 2, 3, 5, 6))
        self.assertEqual((h["prov_papua"], h["prov_papua-pegunungan"], h["prov_papua-selatan"]), (6, 7, 8))
        self.assertEqual((h["dirasakan"], h["angka"], h["bulanan"], h[1], h[2], h[3], h["istilah"]),
                         (9, 10, 11, 11, 11, 12, 13))
        self.assertNotIn(4, h)

    def test_nama_rapi(self):
        self.assertEqual(tahunan.nama_rapi("JAMBARI, S.Tr, M.Si"), "Jambari, S.Tr, M.Si")
        self.assertEqual(tahunan.nama_rapi(" LIDYA  N. HUTAPEA "), "Lidya N. Hutapea")

    def test_lokasi_kartu(self):
        self.assertEqual(tahunan_dokumen.lokasi_kartu("38 km TimurLaut GENYEM-JAYAPURA-PAPUA"),
                         "38 km timur laut Genyem, Jayapura")

    def test_tahun_lain(self):
        _doc, text = self._build(2025)
        self.assertIn("CATATAN GEMPABUMI 2025", text)
        self.assertIn("JANUARI 2025", text)
        self.assertIn("Sepanjang tahun 2025", text)
        self.assertNotIn("2026", text.replace(f"Jayapura, {tanggal_id(datetime.date.today())}", ""))


@override_settings(PRIVATE_MEDIA_ROOT=tempfile.mkdtemp(prefix="bt-test-"))
class ViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("petugas", password="x")
        self.client.force_login(self.user)

    def tearDown(self):
        from django.conf import settings
        shutil.rmtree(Path(settings.PRIVATE_MEDIA_ROOT) / tahunan.KIND, ignore_errors=True)

    def test_login_wajib(self):
        self.client.logout()
        r = self.client.get(reverse("buletin:tahunan_index"))
        self.assertEqual(r.status_code, 302)

    def test_index_dan_menu(self):
        r = self.client.get(reverse("buletin:tahunan_index"))
        self.assertContains(r, "Sumber repositori")
        self.assertContains(r, 'name="laut_km"')
        self.assertContains(r, 'href="/lapbul/buletin-tahunan/"')        # menu samping

    def test_siapkan(self):
        url = reverse("buletin:tahunan_siapkan")
        r = self.client.post(url, {"year": 2026, "sumber": "xx", "laut_km": 100})
        self.assertRedirects(r, reverse("buletin:tahunan_index"))
        with mock.patch("buletin.tasks.build_buletin_tahunan.delay") as delay:
            r = self.client.post(url, {"year": 2026, "sumber": "qc", "laut_km": 100})
        delay.assert_called_once_with(2026, "qc", 100, None)
        self.assertRedirects(r, reverse("buletin:tahunan_pratinjau", args=[2026, "qc", 100]),
                             fetch_redirect_response=False)
        self.assertEqual(tahunan.status(2026, "qc", 100)["state"], "building")
        r = self.client.get(reverse("buletin:tahunan_pratinjau", args=[2026, "qc", 100]))
        self.assertContains(r, 'name="sumber" value="qc"')                 # halaman proses
        r = self.client.get(reverse("buletin:tahunan_unduh", args=[2026, "qc", 100, "pdf"]))
        self.assertEqual(r.status_code, 404)

    def test_redaksi_dipilih(self):
        from jadwal.models import Pegawai
        ed = Pegawai.objects.create(nama="JAMBARI, S.Tr, M.Si", jabatan="PMG Muda", urutan=1, nip="1")
        a = Pegawai.objects.create(nama="RICHARD MILHOUS PANGKALI, S.Tr.Geof", jabatan="PMG Pertama", urutan=2, nip="2")
        b = Pegawai.objects.create(nama="GREGORIUS JUAN P. P. HALAWA, S.Tr.Geof", jabatan="PMG Pertama", urutan=3, nip="3")
        r = self.client.get(reverse("buletin:tahunan_index"))
        self.assertContains(r, 'name="editor"')
        self.assertContains(r, f'value="{ed.pk}" selected')               # bawaan dari susunan redaksi 2026
        self.assertContains(r, f'value="{a.pk}" checked')                 # cocok lewat nama depan
        with mock.patch("buletin.tasks.build_buletin_tahunan.delay") as delay:
            self.client.post(reverse("buletin:tahunan_siapkan"),
                             {"year": 2026, "sumber": "qc", "laut_km": 100, "editor": a.pk, "tim": [b.pk, ed.pk]})
        redaksi = {"kepala": tahunan.REDAKSI_BAWAAN["kepala"], "editor": "Richard Milhous Pangkali, S.Tr.Geof",
                   "tim": ["Gregorius Juan P. P. Halawa, S.Tr.Geof", "Jambari, S.Tr, M.Si"]}
        delay.assert_called_once_with(2026, "qc", 100, redaksi)
        self.assertEqual(tahunan.status(2026, "qc", 100)["redaksi"], redaksi)
        r = self.client.get(reverse("buletin:tahunan_index"))
        self.assertContains(r, f'<option value="{a.pk}" selected')        # pilihan terakhir dipakai lagi
        self.assertNotContains(r, f'value="{a.pk}" checked')

    def test_pilihan_tidak_valid(self):
        for args in ([2026, "xx", 100], [2026, "qc", 75], [2019, "qc", 100]):
            self.assertEqual(self.client.get(reverse("buletin:tahunan_pratinjau", args=args)).status_code, 404)

    def test_siap_dan_unduh(self):
        out = tahunan.edisi_dir(2026, "integrasi", 50)
        out.mkdir(parents=True)
        (out / tahunan.PDF_NAME).write_bytes(b"%PDF-1.4 contoh")
        (out / tahunan.DOCX_NAME).write_bytes(b"PK contoh")
        d = {"n": 5, "n_sumber": 9, "sumber_label": "Integrasi", "darat": 3, "laut": 2, "laut_km": 50,
             "mag_min": 2.0, "mag_max": 5.1, "mag_dist": [["M < 3,0", 2]], "felt": [], "felt_total": 0,
             "felt_mmi_max": 0, "provinsi": [{"nama": "Papua", "darat": 3, "laut": 2, "total": 5}],
             "month": [5] + [0] * 11, "felt_bulan": [0] * 12}
        from . import builder
        builder.write_json(out / "data.json", d)
        tahunan.set_status(2026, "integrasi", 50, state="ready", warnings=["Catatan uji"])
        r = self.client.get(reverse("buletin:tahunan_pratinjau", args=[2026, "integrasi", 50]))
        self.assertContains(r, "Catatan uji")
        self.assertContains(r, "?inline=1")
        r = self.client.get(reverse("buletin:tahunan_unduh", args=[2026, "integrasi", 50, "pdf"]) + "?inline=1")
        self.assertEqual(r["X-Frame-Options"], "SAMEORIGIN")
        self.assertTrue(r["Content-Disposition"].startswith("inline"))
        r = self.client.get(reverse("buletin:tahunan_unduh", args=[2026, "integrasi", 50, "docx"]))
        self.assertTrue(r["Content-Disposition"].startswith("attachment"))
        r = self.client.get(reverse("buletin:tahunan_pratinjau", args=[2026, "integrasi", 50]))
        self.assertContains(r, "Berkas Excel belum ada")
        self.assertEqual(self.client.get(reverse("buletin:tahunan_unduh", args=[2026, "integrasi", 50, "xlsx"]))
                         .status_code, 404)
        (out / tahunan.XLSX_NAME).write_bytes(b"PK contoh")
        r = self.client.get(reverse("buletin:tahunan_pratinjau", args=[2026, "integrasi", 50]))
        self.assertContains(r, "Unduh Excel")
        r = self.client.get(reverse("buletin:tahunan_unduh", args=[2026, "integrasi", 50, "xlsx"]))
        self.assertIn(".xlsx", r["Content-Disposition"])
        r = self.client.get(reverse("buletin:tahunan_index"))
        self.assertContains(r, "2026 · Integrasi · laut ≤ 50 km")
