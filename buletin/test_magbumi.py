"""Uji Buletin Tahunan Magnet Bumi (buletin/magbumi.py, views_magnet.py)."""
import datetime
import shutil
import tempfile
from decimal import Decimal
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from magnet.models import KIndexDaily, MagneticObservation

from . import builder, magbumi


def _obs(tanggal, sesi, d, i, f, pk=0):
    import math
    h = f * math.cos(math.radians(i))
    z = f * math.sin(math.radians(i))
    return {"pk": pk, "tanggal": tanggal, "sesi": sesi, "jenis": "legacy", "declination": d, "inclination": i,
            "total_intensity": f, "horizontal_intensity": h, "vertical_intensity": z,
            "north_component": h * math.cos(math.radians(d)), "east_component": h * math.sin(math.radians(d))}


def _raw(year=2025):
    k = []
    awal = datetime.date(year, 1, 1)
    for n in range(365):
        t = awal + datetime.timedelta(days=n)
        if t.month == 1 and t.day in (18, 19):
            continue                                           # tanpa data
        kv = [2, 2, 2, 2, 2, 2, 2, 2]
        if t == datetime.date(year, 1, 1):
            kv = [6, 6, 6, 7, 7, 8, 6, 4]                      # badai besar, A = 108,375
        elif t == datetime.date(year, 3, 10):
            kv = [4, 5, 5, 5, 4, 4, 3, 3]                      # badai kecil
        elif t == datetime.date(year, 1, 20):
            kv = [3, 3, 3, 3, None, None, None, None]          # data kurang
        a = sum(magbumi.K_TO_A[v] for v in kv if v is not None) / 8 if None not in kv else None
        k.append({"tanggal": t.isoformat(), "k": kv, "cov": [100] * 8, "a": a, "sumber": "lokal", "ket": ""})
    ab = [_obs(f"{year}-{m:02d}-1{s}", f"Session {s}", 2.90 + 0.01 * s, -21.99, 39280 + s, pk=m * 10 + s)
          for m in range(1, 13) for s in (1, 2)]
    ab.append(_obs(f"{year}-08-13", "Session 3", 47.86, -21.98, 39215, pk=999))      # salah catat D
    ab.append(_obs(f"{year}-11-26", "Session 3", 2.94, -22.03, 36737.6, pk=998))     # salah catat F
    ab.append({"pk": 997, "tanggal": f"{year}-09-03", "sesi": "Session 1", "jenis": "mingeo",
               **{f: None for f, _s in magbumi.KOMPONEN}})                           # belum direduksi
    lalu = [_obs(f"{year - 1}-{m:02d}-15", "Session 1", 3.0, -22.0, 39320) for m in range(1, 13)]
    return {"k": k, "abs": ab, "k_lalu": [], "abs_lalu": lalu}


class FormatTest(TestCase):
    def test_format(self):
        self.assertEqual(magbumi.derajat_menit(2.9123), "2°54,7′")
        self.assertEqual(magbumi.derajat_menit(-21.9878), "−21°59,3′")
        self.assertEqual(magbumi.derajat_menit(2.0), "2°00,0′")
        self.assertEqual(magbumi.kriteria(29.9), "Tenang")
        self.assertEqual(magbumi.kriteria(30), "Badai Kecil")
        self.assertEqual(magbumi.kriteria(99), "Badai Menengah")
        self.assertEqual(magbumi.kriteria(100), "Badai Besar")
        self.assertEqual(magbumi.kriteria(40, 5), "Data kurang")
        self.assertEqual(magbumi.kriteria(None, 0), "Tidak ada data")


class AgregatTest(TestCase):
    def test_dari_basis_data(self):
        KIndexDaily.objects.create(tanggal=datetime.date(2025, 1, 1), k_values=[6, 6, 6, 7, 7, 8, 6, 4],
                                   k_coverage=[100] * 8, a_index=108.375, sumber="lokal")
        KIndexDaily.objects.create(tanggal=datetime.date(2024, 12, 31), k_values=[1] * 8, a_index=3)
        MagneticObservation.objects.bulk_create([             # baris impor lama: save() model tidak dipanggil
            MagneticObservation(observation_date=datetime.date(2025, 2, 3), observer="X", session="Session 1",
                                deklinasi_readings={"is_legacy": True}, declination=Decimal("2.9"),
                                inclination=Decimal("-22.0"), total_intensity=Decimal("39280"),
                                horizontal_intensity=Decimal("36419.6")),
            MagneticObservation(observation_date=datetime.date(2025, 2, 3), observer="X", session="Session 2",
                                deklinasi_readings={"WU": {"circ": "302.6"}}, inklinasi_readings={})])
        raw = magbumi.agregat(2025)
        self.assertEqual([r["tanggal"] for r in raw["k"]], ["2025-01-01"])
        self.assertEqual([r["tanggal"] for r in raw["k_lalu"]], ["2024-12-31"])
        self.assertEqual([(r["jenis"], r["declination"]) for r in raw["abs"]], [("legacy", 2.9), ("mingeo", None)])
        self.assertEqual(raw["abs"][0]["horizontal_intensity"], 36419.6)


class OlahTest(TestCase):
    def setUp(self):
        self.warn = []
        self.d = magbumi.olah(2025, _raw(), self.warn)

    def test_indeks(self):
        t = self.d["tahun"]
        self.assertEqual(t["n_data"], 363)
        self.assertEqual(t["kosong"], ["2025-01-18", "2025-01-19"])
        self.assertEqual(t["kurang"], ["2025-01-20"])
        self.assertEqual(t["jumlah"], {"Tenang": 360, "Badai Kecil": 1, "Badai Menengah": 0, "Badai Besar": 1})
        self.assertEqual((t["a_max"], t["a_max_tanggal"], t["k_max"]), (108.38, "2025-01-01", 8))
        self.assertEqual(t["top"][0]["tanggal"], "2025-01-01")
        self.assertEqual(sum(t["dist"]), 363 * 8 - 4)
        self.assertEqual(self.d["bulan"][0]["jumlah"]["Badai Besar"], 1)
        self.assertIn("Indeks K tidak tersedia pada 2 hari", self.warn[0])

    def test_absolut(self):
        ab = self.d["absolut"]
        self.assertEqual(len(ab["pakai"]), 24)
        self.assertEqual(ab["tanpa"], 1)
        self.assertEqual(sorted(o["pk"] for o in ab["tolak"]), [998, 999])
        self.assertIn("D naik 44,94° dari median", next(o for o in ab["tolak"] if o["pk"] == 999)["alasan"])
        self.assertIn("F turun 2.543 nT dari median", next(o for o in ab["tolak"] if o["pk"] == 998)["alasan"])
        self.assertAlmostEqual(ab["tahun"]["D"], 2.915)
        self.assertAlmostEqual(ab["tahun"]["F"], 39281.5)
        self.assertEqual(ab["bulan"][7]["tolak"], 1)
        self.assertEqual(ab["bulan"][8]["tanpa"], 1)
        self.assertEqual(ab["lalu"]["n"], 12)
        self.assertTrue(any("belum punya hasil reduksi" in w for w in self.warn))
        self.assertTrue(any("menyimpang jauh" in w for w in self.warn))

    def test_teks_bulan(self):
        jan = magbumi.teks_bulan_k(self.d["bulan"][0], 2025)
        self.assertIn("indeks K tersedia pada 29 dari 31 hari", jan)
        self.assertIn("27 hari tenang dan 1 hari badai besar", jan)
        self.assertIn("tanggal 1 Januari 2025, yaitu 108,4 (badai besar), dengan indeks K maksimum 8", jan)
        self.assertIn("tidak tersedia pada tanggal 18–19", jan)
        self.assertIn("Pada tanggal 20 data kurang dari 6 selang", jan)
        feb = magbumi.teks_bulan_k(self.d["bulan"][1], 2025)
        self.assertIn("tidak ada hari badai magnet", feb)


class DokumenTest(TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bmagnet-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_docx(self):
        from docx import Document
        d = magbumi.olah(2025, _raw(), [])
        figs = magbumi.figures_semua(d, self.tmp, [])
        self.assertEqual(set(figs), {"a", "bulanan", "dist", "kalender", "absolut"})
        magbumi.build_docx(d, figs, self.tmp, self.tmp / "b.docx", None, datetime.date(2026, 12, 30),
                           {"kata": 1, "isi": 2, "b1": 8})
        doc = Document(str(self.tmp / "b.docx"))
        teks = "\n".join(p.text for p in doc.paragraphs)
        self.assertEqual(doc.paragraphs[0].text, "KATA PENGANTAR")                  # tanpa sampul
        self.assertEqual(len(doc.sections), 1)
        sel = "\n".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
        for judul in ("KATA PENGANTAR", "DAFTAR ISI", "BAB I  PENDAHULUAN", "BAB II  DATA DAN METODE",
                      "BAB III  AKTIVITAS MAGNET BUMI TAHUN 2025", "BAB IV  INDEKS K DAN A BULANAN",
                      "4.1  JANUARI 2025", "4.12  DESEMBER 2025", "BAB V  PENGUKURAN ABSOLUT", "DAFTAR ISTILAH"):
            self.assertIn(judul, teks)
        self.assertIn("Jayapura, 30 Desember 2026", sel)
        self.assertIn("Dibandingkan rata-rata tahun 2024 (12 pengukuran)", teks)
        self.assertIn("1 pengamatan belum memiliki hasil reduksi", teks)
        self.assertIn("2 hasil menyimpang jauh dari median tahunan", teks)
        self.assertIn("Badai Besar", sel)
        self.assertIn("Rata-rata 2025", sel)
        self.assertIn("D naik 44,94° dari median", sel)
        self.assertIn("−14.708,8", sel)
        self.assertNotIn("variasi harian", teks.lower())
        self.assertEqual(doc.sections[0].header.paragraphs[0].text, "Buletin Tahunan Magnet Bumi Tahun 2025")
        k_tabel = [t for t in doc.tables if t.rows[0].cells[0].text == "Tgl"]
        self.assertEqual(len(k_tabel), 12)
        self.assertEqual(len(k_tabel[0].rows), 32)                    # judul + 31 hari
        self.assertEqual([c.text for c in k_tabel[0].rows[1].cells][:9], ["1", "6", "6", "6", "7", "7", "8", "6", "4"])


    def test_bulan_kosong_dan_mingeo(self):
        from docx import Document
        raw = _raw()
        raw["abs"] = [o for o in raw["abs"] if o["tanggal"][5:7] not in ("05", "06")]
        mg = _obs("2025-07-11", "Session 1", 2.87, -21.98, 39300, pk=500)      # sesi ganda: impor lama dipakai
        raw["abs"].append({**mg, "jenis": "mingeo"})
        raw["abs"].append({**_obs("2025-07-20", "Session 1", 2.87, -21.98, 39300, pk=501), "jenis": "mingeo"})
        raw["abs"].append({**_obs("2025-08-13", "Session 3", 2.87, -21.98, 39300, pk=502), "jenis": "mingeo"})  # pk 999 menyimpang
        with mock.patch.dict(magbumi.KETERANGAN_ABSOLUT, {"2025-06": "Peralihan alat uji."}):
            d = magbumi.olah(2025, raw, [])
            self.assertNotIn(500, [o["pk"] for o in d["absolut"]["pakai"]])
            self.assertIn(501, [o["pk"] for o in d["absolut"]["pakai"]])
            self.assertIn(502, [o["pk"] for o in d["absolut"]["pakai"]])
            self.assertIn("sesi ini memakai hasil reduksi MinGeo",
                          next(o for o in d["absolut"]["tolak"] if o["pk"] == 999)["alasan"])
            self.assertEqual(d["absolut"]["bulan"][5]["ket"], "Peralihan alat uji.")
            figs = magbumi.figures_semua(d, self.tmp, [])
            magbumi.build_docx(d, figs, self.tmp, self.tmp / "b.docx", None, datetime.date(2026, 12, 30), {})
        doc = Document(str(self.tmp / "b.docx"))
        teks = "\n".join(p.text for p in doc.paragraphs)
        sel = "\n".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
        self.assertIn("Pada bulan Mei 2025 tidak ada pengukuran absolut.", teks)
        self.assertIn("Pada bulan Juni 2025 tidak ada pengukuran absolut. Peralihan alat uji.", teks)
        self.assertIn("* Juni 2025: Peralihan alat uji.", teks)
        self.assertIn("Juni*", sel)
        self.assertIn("theodolit MinGeo (skala grad) direduksi dari bacaan lingkaran", teks)
        self.assertIn("98°45′31″", teks)


@override_settings(PRIVATE_MEDIA_ROOT=tempfile.mkdtemp(prefix="bmagnet-view-"))
class ViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("petugas", password="x")
        self.client.force_login(self.user)

    def tearDown(self):
        from django.conf import settings
        shutil.rmtree(Path(settings.PRIVATE_MEDIA_ROOT) / magbumi.KIND, ignore_errors=True)

    def test_login_wajib(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("buletin:magnet_index")).status_code, 302)

    def test_index_dan_menu(self):
        r = self.client.get(reverse("buletin:magnet_index"))
        self.assertContains(r, 'name="ttd"')
        self.assertContains(r, 'name="kepala"')
        self.assertContains(r, 'href="/lapbul/buletin-magnet/"')                     # menu samping

    def test_siapkan(self):
        url = reverse("buletin:magnet_siapkan")
        r = self.client.post(url, {"year": 2010})
        self.assertRedirects(r, reverse("buletin:magnet_index"))
        with mock.patch("buletin.tasks.build_buletin_magnet.delay") as delay:
            r = self.client.post(url, {"year": 2025, "ttd": "2026-12-30"})
        delay.assert_called_once_with(2025, None, "2026-12-30")
        self.assertRedirects(r, reverse("buletin:magnet_pratinjau", args=[2025]), fetch_redirect_response=False)
        r = self.client.get(reverse("buletin:magnet_pratinjau", args=[2025]))
        self.assertContains(r, 'name="year" value="2025"')
        self.assertEqual(self.client.get(reverse("buletin:magnet_unduh", args=[2025, "pdf"])).status_code, 404)

    def test_siap_dan_unduh(self):
        out = magbumi.edisi_dir(2025)
        out.mkdir(parents=True)
        (out / magbumi.PDF_NAME).write_bytes(b"%PDF-1.4 contoh")
        (out / magbumi.DOCX_NAME).write_bytes(b"PK contoh")
        d = magbumi.olah(2025, _raw(), [])
        builder.write_json(out / "data.json", {**d, "figs": {}})
        magbumi.set_status(2025, state="ready", warnings=["Catatan uji"], ttd="2026-12-30", a_rata=d["tahun"]["a_rata"],
                           n_absolut=24, redaksi={"kepala": "Herlambang Hudha, S.Si, M.Si"})
        r = self.client.get(reverse("buletin:magnet_pratinjau", args=[2025]))
        self.assertContains(r, "Catatan uji")
        self.assertContains(r, "?inline=1")
        self.assertContains(r, "108,4 (1 Januari)")
        self.assertContains(r, "2 menyimpang · 1 belum direduksi")
        self.assertContains(r, "30 Desember 2026")
        r = self.client.get(reverse("buletin:magnet_unduh", args=[2025, "docx"]))
        self.assertIn("Buletin Tahunan Magnet Bumi 2025.docx", r["Content-Disposition"])
        r = self.client.get(reverse("buletin:magnet_index"))
        self.assertContains(r, "24 pengukuran absolut")
