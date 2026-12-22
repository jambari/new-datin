import io
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from unittest import mock, skipUnless

import fitz
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from . import jobs, tools, tools_pdf


def pdf_bytes(pages=3, teks="Halaman"):
    doc = fitz.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f"{teks} {i + 1}")
    data = doc.tobytes()
    doc.close()
    return data


def img_bytes(fmt="PNG", size=(120, 80), mode="RGB"):
    buf = io.BytesIO()
    Image.new(mode, size, (200, 30, 30) if mode == "RGB" else (200, 30, 30, 128)).save(buf, fmt)
    return buf.getvalue()


class TempRootMixin:
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        ov = override_settings(PRIVATE_MEDIA_ROOT=self.tmp)
        ov.enable()
        self.addCleanup(ov.disable)
        cache.clear()

    def tulis(self, name, data):
        p = Path(self.tmp) / name
        p.write_bytes(data)
        return p

    def outdir(self):
        d = Path(tempfile.mkdtemp(dir=self.tmp))
        return d


class RentangTest(TestCase):
    def test_parse(self):
        self.assertEqual(tools.parse_rentang("1-3, 5 ,8-", 10), [(1, 3), (5, 5), (8, 10)])
        self.assertEqual(tools.parse_rentang("-2", 10), [(1, 2)])
        for salah in ("", "0-2", "3-1", "11", "a-b", "-"):
            with self.assertRaises(tools.GagalKonversi):
                tools.parse_rentang(salah, 10)


class ToolsTest(TempRootMixin, TestCase):
    def test_gabung_urutan(self):
        a = self.tulis("a.pdf", pdf_bytes(2, "A"))
        b = self.tulis("b.pdf", pdf_bytes(1, "B"))
        out, info = tools.gabung([b, a], {}, self.outdir())
        with fitz.open(out) as d:
            self.assertEqual(d.page_count, 3)
            self.assertIn("B 1", d[0].get_text())
            self.assertIn("A 2", d[2].get_text())

    def test_pisah_per_halaman_zip(self):
        src = self.tulis("lap.pdf", pdf_bytes(3))
        out, _ = tools.pisah([src], {"mode": "halaman"}, self.outdir())
        self.assertEqual(out.suffix, ".zip")
        with zipfile.ZipFile(out) as z:
            self.assertEqual(sorted(z.namelist()), ["lap-hal1.pdf", "lap-hal2.pdf", "lap-hal3.pdf"])

    def test_pisah_rentang_satu_pdf(self):
        src = self.tulis("lap.pdf", pdf_bytes(5))
        out, _ = tools.pisah([src], {"mode": "rentang", "rentang": "2-3,5", "satu": "1"}, self.outdir())
        with fitz.open(out) as d:
            self.assertEqual([p.get_text().strip() for p in d], ["Halaman 2", "Halaman 3", "Halaman 5"])

    def test_gambar_a4_dan_asli(self):
        a = self.tulis("a.png", img_bytes("PNG", mode="RGBA"))
        b = self.tulis("b.jpg", img_bytes("JPEG", size=(80, 120)))
        out, _ = tools.gambar_ke_pdf([a, b], {"ukuran": "a4", "orientasi": "auto", "margin": "kecil"}, self.outdir())
        with fitz.open(out) as d:
            self.assertEqual(d.page_count, 2)
            self.assertGreater(d[0].rect.width, d[0].rect.height)     # gambar lebar → lanskap
            self.assertLess(d[1].rect.width, d[1].rect.height)
        out, _ = tools.gambar_ke_pdf([b], {"ukuran": "asli"}, self.outdir())
        with fitz.open(out) as d:
            self.assertAlmostEqual(d[0].rect.width, 80 * 72 / 96, delta=1)

    def test_pdf_ke_jpg(self):
        src = self.tulis("lap.pdf", pdf_bytes(3))
        out, _ = tools.pdf_ke_jpg([src], {"kualitas": "rendah"}, self.outdir())
        with zipfile.ZipFile(out) as z:
            self.assertEqual(sorted(z.namelist()), ["lap-hal1.jpg", "lap-hal2.jpg", "lap-hal3.jpg"])
            im = Image.open(io.BytesIO(z.read("lap-hal1.jpg")))
            self.assertEqual(im.format, "JPEG")
            self.assertEqual(im.width, 595)                           # A4 lebar 595 pt pada 72 dpi
        out, _ = tools.pdf_ke_jpg([src], {"kualitas": "sedang", "mode": "rentang", "rentang": "2"}, self.outdir())
        self.assertEqual(out.name, "lap.jpg")
        self.assertEqual(Image.open(out).width, 1240)

    def test_kompres_foto_ke_target(self):
        import random
        rnd = random.Random(1)
        im = Image.new("RGB", (1600, 1200))
        im.putdata([(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)) for _ in range(1600 * 1200)])
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=95)
        a = self.tulis("foto.jpg", buf.getvalue())
        self.assertGreater(a.stat().st_size, 500 * 1024)
        out, info = tools.kompres_foto([a], {"target": "100"}, self.outdir())
        self.assertLessEqual(out.stat().st_size, 100 * 1024)
        self.assertEqual(out.name, "foto-100kb.jpg")
        # PNG transparan + target isian bebas + batas sisi, banyak berkas → ZIP
        b = self.tulis("logo.png", img_bytes("PNG", size=(900, 300), mode="RGBA"))
        out, _ = tools.kompres_foto([a, b], {"target": "lain", "target_lain": "60", "sisi": "800"}, self.outdir())
        with zipfile.ZipFile(out) as z:
            self.assertEqual(sorted(z.namelist()), ["foto-60kb.jpg", "logo-60kb.jpg"])
            for n in z.namelist():
                self.assertLessEqual(len(z.read(n)), 60 * 1024)
                self.assertLessEqual(max(Image.open(io.BytesIO(z.read(n))).size), 800)
        with self.assertRaisesRegex(tools.GagalKonversi, "antara 10"):
            tools.kompres_foto([a], {"target": "lain", "target_lain": "3"}, self.outdir())

    def test_kompres_foto_heic_iphone(self):
        if not tools._heif():
            self.skipTest("pillow-heif tidak terpasang")
        im = Image.new("RGB", (1200, 900), "navy")
        exif = Image.Exif()
        exif[0x0112] = 6                                          # orientasi kamera: putar 90°
        buf = io.BytesIO()
        im.save(buf, "HEIF", exif=exif.tobytes())
        self.assertEqual(buf.getvalue()[4:8], b"ftyp")
        a = self.tulis("IMG_0001.heic", buf.getvalue())
        self.assertTrue(jobs._cek_isi(a, ".heic"))
        self.assertFalse(jobs._cek_isi(self.tulis("palsu.heic", img_bytes("PNG")), ".heic"))
        out, _ = tools.kompres_foto([a], {"target": "100"}, self.outdir())
        hasil = Image.open(out)
        self.assertEqual((out.name, hasil.format), ("IMG_0001-100kb.jpg", "JPEG"))
        self.assertEqual(hasil.size, (900, 1200))                 # rotasi EXIF diterapkan, tidak dobel
        self.assertLessEqual(out.stat().st_size, 100 * 1024)

    @skipUnless(tools.lo_tersedia("Excel"), "LibreOffice Calc tidak ada")
    def test_excel_ke_pdf(self):
        from openpyxl import Workbook
        wb = Workbook()
        wb.active.append(["Stasiun", "Magnitudo"])
        wb.active.append(["JAY", 5.1])
        p = Path(self.tmp) / "data.xlsx"
        wb.save(p)
        for opsi in ({"satu_halaman": "0"}, {"satu_halaman": "1"}):
            out, _ = tools.excel_ke_pdf([p], opsi, self.outdir())
            with fitz.open(out) as d:
                self.assertIn("Magnitudo", d[0].get_text())

    @skipUnless(__import__("utilitas.latar", fromlist=["x"]).tersedia(), "model latar tidak ada")
    def test_hapus_latar_semua_mode(self):
        im = Image.new("RGB", (400, 300), (40, 160, 60))
        from PIL import ImageDraw
        ImageDraw.Draw(im).ellipse((140, 60, 260, 240), fill=(220, 180, 150))
        buf = io.BytesIO()
        im.save(buf, "JPEG")
        src = self.tulis("orang.jpg", buf.getvalue())
        bg = self.tulis("pantai.jpg", img_bytes("JPEG", size=(800, 600)))
        out, _ = tools.hapus_latar([src], {"mode_latar": "transparan"}, self.outdir())
        self.assertEqual(Image.open(out).mode, "RGBA")
        out, _ = tools.hapus_latar([src], {"mode_latar": "warna", "warna": "#1565c0"}, self.outdir())
        self.assertEqual(Image.open(out).size, (400, 300))
        out, _ = tools.hapus_latar([src], {"mode_latar": "gambar", "_ekstra": {"latar": bg}}, self.outdir())
        self.assertEqual(out.suffix, ".jpg")
        out, _ = tools.hapus_latar([src], {"mode_latar": "blur", "blur": "kuat"}, self.outdir())
        self.assertTrue(out.name.endswith("-blur.jpg"))
        with self.assertRaisesRegex(tools.GagalKonversi, "Warna"):
            tools.hapus_latar([src], {"mode_latar": "warna", "warna": "oranye"}, self.outdir())

    def test_pdf_terkunci_ditolak(self):
        doc = fitz.open()
        doc.new_page()
        data = doc.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
        src = self.tulis("kunci.pdf", data)
        with self.assertRaisesRegex(tools.GagalKonversi, "kata sandi"):
            tools.gabung([src, src], {}, self.outdir())

    @skipUnless(shutil.which("gs"), "Ghostscript tidak ada")
    def test_kompres(self):
        src = self.tulis("a.pdf", pdf_bytes(2))
        out, info = tools.kompres([src], {"tingkat": "sedang"}, self.outdir())
        self.assertTrue(out.read_bytes().startswith(b"%PDF"))
        self.assertTrue(info)

    def test_pdf_ke_word(self):
        src = self.tulis("surat.pdf", pdf_bytes(1, "Halo"))
        out, _ = tools.pdf_ke_word([src], {}, self.outdir())
        from docx import Document
        self.assertIn("Halo 1", "\n".join(p.text for p in Document(out).paragraphs))

    @skipUnless(tools.soffice_bin(), "LibreOffice tidak ada")
    def test_word_ke_pdf(self):
        from docx import Document
        doc = Document()
        doc.add_paragraph("Uji Word")
        p = Path(self.tmp) / "uji.docx"
        doc.save(p)
        out, _ = tools.word_ke_pdf([p], {}, self.outdir())
        with fitz.open(out) as d:
            self.assertIn("Uji Word", d[0].get_text())


def pdf_tabel_bytes():
    doc = fitz.open()
    page = doc.new_page()
    for i in range(4):
        for j in range(3):
            r = fitz.Rect(72 + j * 100, 100 + i * 20, 172 + j * 100, 120 + i * 20)
            page.draw_rect(r)
            page.insert_text((r.x0 + 4, r.y1 - 5), ["Nama", "007", "12.5"][j] if i else f"Kol{j}", fontsize=9)
    data = doc.tobytes()
    doc.close()
    return data


class ToolsPdfTest(TempRootMixin, TestCase):
    """Alat PDF tambahan (utilitas/tools_pdf.py)."""

    def teks(self, path):
        with fitz.open(path) as d:
            return [p.get_text().strip() for p in d]

    def test_atur_urut_dan_hapus(self):
        src = self.tulis("lap.pdf", pdf_bytes(4))
        out, _ = tools_pdf.atur([src], {"aksi": "urut", "rentang": "3,1,1"}, self.outdir())
        self.assertEqual(self.teks(out), ["Halaman 3", "Halaman 1", "Halaman 1"])
        out, _ = tools_pdf.atur([src], {"aksi": "hapus", "rentang": "2-3"}, self.outdir())
        self.assertEqual(self.teks(out), ["Halaman 1", "Halaman 4"])
        with self.assertRaisesRegex(tools.GagalKonversi, "minimal satu"):
            tools_pdf.atur([src], {"aksi": "hapus", "rentang": "1-4"}, self.outdir())

    def test_putar_halaman_tertentu(self):
        src = self.tulis("lap.pdf", pdf_bytes(3))
        out, _ = tools_pdf.putar([src], {"sudut": "90", "mode": "rentang", "rentang": "2"}, self.outdir())
        with fitz.open(out) as d:
            self.assertEqual([p.rotation for p in d], [0, 90, 0])

    def test_potong_otomatis_dan_mm(self):
        src = self.tulis("lap.pdf", pdf_bytes(1))
        out, _ = tools_pdf.potong([src], {"potong": "otomatis"}, self.outdir())
        with fitz.open(out) as d:
            self.assertLess(d[0].rect.width, 300)
            self.assertIn("Halaman 1", d[0].get_text())
        out, _ = tools_pdf.potong([src], {"potong": "10"}, self.outdir())
        with fitz.open(out) as d:
            self.assertAlmostEqual(d[0].rect.width, 595 - 2 * 10 * 72 / 25.4, delta=1)

    def test_perbaiki_pdf_terpotong(self):
        data = pdf_bytes(2)
        src = self.tulis("rusak.pdf", data[: data.rfind(b"xref")])          # xref & trailer hilang
        out, info = tools_pdf.perbaiki([src], {}, self.outdir())
        self.assertIn("dibangun ulang", info)
        self.assertEqual(self.teks(out), ["Halaman 1", "Halaman 2"])

    @skipUnless(tools_pdf.ocr_tersedia(), "Tesseract tidak terpasang")
    def test_ocr_pdf_pindaian(self):
        asli = fitz.open()
        asli.new_page().insert_text((72, 120), "Stasiun Geofisika Jayapura", fontsize=24)
        pix = asli[0].get_pixmap(dpi=150)
        scan = fitz.open()
        halaman = scan.new_page()
        halaman.insert_image(halaman.rect, pixmap=pix)
        src = self.tulis("scan.pdf", scan.tobytes())
        self.assertEqual(self.teks(src), [""])
        out, _ = tools_pdf.ocr([src], {"bahasa": "ind+eng"}, self.outdir())
        self.assertIn("Geofisika", self.teks(out)[0])
        with self.assertRaisesRegex(tools.GagalKonversi, "sudah berisi teks"):
            tools_pdf.ocr([out], {}, self.outdir())

    def test_pdf_ke_excel(self):
        from openpyxl import load_workbook
        src = self.tulis("tabel.pdf", pdf_tabel_bytes())
        out, _ = tools_pdf.pdf_ke_excel([src], {}, self.outdir())
        ws = load_workbook(out).active
        self.assertEqual([c.value for c in ws[1]], ["Kol0", "Kol1", "Kol2"])
        self.assertEqual([c.value for c in ws[2]], ["Nama", "007", 12.5])     # 007 tetap teks
        with self.assertRaisesRegex(tools.GagalKonversi, "Tidak ditemukan tabel"):
            tools_pdf.pdf_ke_excel([self.tulis("polos.pdf", pdf_bytes(1))], {}, self.outdir())

    def test_nomor_halaman_lewati_sampul(self):
        src = self.tulis("lap.pdf", pdf_bytes(3))
        out, _ = tools_pdf.nomor_halaman([src], {"format": "hal", "lewati": "1", "mulai": "1"}, self.outdir())
        t = self.teks(out)
        self.assertNotIn("dari", t[0])
        self.assertIn("Halaman 1 dari 2", t[1])
        self.assertIn("Halaman 2 dari 2", t[2])

    def test_watermark_semua_halaman(self):
        src = self.tulis("lap.pdf", pdf_bytes(2))
        out, _ = tools_pdf.watermark([src], {"teks": "RAHASIA", "warna_wm": "merah"}, self.outdir())
        self.assertTrue(all("RAHASIA" in t for t in self.teks(out)))

    def test_sensor_menghapus_teks(self):
        doc = fitz.open()
        doc.new_page().insert_text((72, 72), "Nama Budi Santoso NIK 9171012345678901 email budi@contoh.id")
        src = self.tulis("data.pdf", doc.tobytes())
        out, _ = tools_pdf.sensor([src], {"kata": "budi santoso", "pola_nik": "1", "pola_email": "1"},
                                  self.outdir())
        t = self.teks(out)[0]
        for rahasia in ("Budi", "9171012345678901", "contoh.id"):
            self.assertNotIn(rahasia, t)
        self.assertIn("NIK", t)
        with self.assertRaisesRegex(tools.GagalKonversi, "Tidak ditemukan"):
            tools_pdf.sensor([src], {"kata": "tidak ada"}, self.outdir())

    def test_bandingkan(self):
        a = self.tulis("lama.pdf", pdf_bytes(1, "Rapat hari Senin"))
        b = self.tulis("baru.pdf", pdf_bytes(1, "Rapat hari Selasa"))
        out, info = tools_pdf.bandingkan([a, b], {}, self.outdir())
        self.assertIn("1 perbedaan", info)
        with fitz.open(out) as d:
            self.assertGreater(d[0].rect.width, 2 * 595)
            self.assertIn("Selasa", d[0].get_text())

    def test_kunci_dan_buka_kunci(self):
        src = self.tulis("lap.pdf", pdf_bytes(1))
        terkunci, _ = tools_pdf.kunci([src], {"sandi": "rahasia1", "batasi": "1"}, self.outdir())
        with fitz.open(terkunci) as d:
            self.assertTrue(d.needs_pass)
            self.assertTrue(d.authenticate("rahasia1"))
        with self.assertRaisesRegex(tools.GagalKonversi, "salah"):
            tools_pdf.buka_kunci([terkunci], {"sandi": "keliru"}, self.outdir())
        terbuka, _ = tools_pdf.buka_kunci([terkunci], {"sandi": "rahasia1"}, self.outdir())
        with fitz.open(terbuka) as d:
            self.assertFalse(d.is_encrypted)
            self.assertIn("Halaman 1", d[0].get_text())

    @skipUnless(tools_pdf.pdfa_tersedia(), "Ghostscript/ICC tidak tersedia")
    def test_pdfa(self):
        out, _ = tools_pdf.pdf_ke_pdfa([self.tulis("lap.pdf", pdf_bytes(2))], {}, self.outdir())
        with fitz.open(out) as d:
            self.assertEqual(d.page_count, 2)
            self.assertIn("pdfaid", d.get_xml_metadata())

    def test_grup_bawaan_hanya_bila_grup_berbeda(self):
        import os
        cmd = ["soffice", "--headless", "a b.pdf"]
        with mock.patch("pwd.getpwuid", return_value=mock.Mock(pw_gid=os.getgid())):
            self.assertEqual(tools_pdf._grup_bawaan(cmd), cmd)
        with mock.patch("pwd.getpwuid", return_value=mock.Mock(pw_gid=12345)), \
                mock.patch("grp.getgrgid", return_value=mock.Mock(gr_name="sysop")), \
                mock.patch("shutil.which", return_value="/usr/bin/sg"):
            self.assertEqual(tools_pdf._grup_bawaan(cmd), ["sg", "sysop", "-c", "exec soffice --headless 'a b.pdf'"])

    @skipUnless(tools.lo_tersedia("PowerPoint"), "LibreOffice Impress tidak terpasang")
    def test_pdf_ke_ppt(self):
        out, _ = tools_pdf.pdf_ke_ppt([self.tulis("lap.pdf", pdf_bytes(2))], {}, self.outdir())
        with zipfile.ZipFile(out) as z:
            self.assertEqual(len([n for n in z.namelist() if n.startswith("ppt/slides/slide")]), 2)


@override_settings(CELERY_TASK_ALWAYS_EAGER=True)
class ViewTest(TempRootMixin, TestCase):
    def test_seo_dwibahasa_kompres_foto(self):
        r = self.client.get(reverse("utilitas:alat", args=["kompres-foto"]))
        self.assertContains(r, 'accept=".jpg,.jpeg,.png,.webp,.heic,.heif"')
        self.assertContains(r, 'lang="en"')
        self.assertContains(r, "Compress photos online for free")
        self.assertContains(r, "Bisakah mengompres foto HEIC dari iPhone?")
        html = r.content.decode()
        ld = [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
        semua = [o for x in ld for o in (x if isinstance(x, list) else [x])]
        app = next(o for o in semua if o.get("@type") == "WebApplication")
        self.assertEqual(app["inLanguage"], ["id", "en"])
        tanya = [q["name"] for o in semua if o.get("@type") == "FAQPage" for q in o["mainEntity"]]
        self.assertIn("How do I compress a photo to 100 KB?", tanya)
        self.assertIn("Bisakah mengompres foto HEIC dari iPhone?", tanya)

    def kirim(self, slug, files, **data):
        with mock.patch("utilitas.tasks.proses.delay", side_effect=lambda job_id: jobs.run(job_id)):
            return self.client.post(reverse("utilitas:alat", args=[slug]), {"berkas": files, **data},
                                    HTTP_X_REQUESTED_WITH="XMLHttpRequest")

    def test_alat_office_tanpa_modul_tampil_segera_tersedia(self):
        with mock.patch.object(tools, "lo_tersedia", side_effect=lambda jenis: jenis == "Word"):
            self.assertTrue(jobs.tersedia("word-ke-pdf"))
            self.assertFalse(jobs.tersedia("excel-ke-pdf"))
            self.assertFalse(jobs.tersedia("ppt-ke-pdf"))
            self.assertContains(self.client.get(reverse("utilitas:alat", args=["excel-ke-pdf"])), "segera tersedia")
            r = self.kirim("ppt-ke-pdf", [SimpleUploadedFile("a.pptx", b"PK\x03\x04xx")])
            self.assertEqual(r.status_code, 503)

    def test_halaman_terbuka_untuk_publik(self):
        self.assertEqual(self.client.get(reverse("utilitas:index")).status_code, 200)
        for slug in jobs.TOOLS:
            self.assertEqual(self.client.get(reverse("utilitas:alat", args=[slug])).status_code, 200)
        self.assertEqual(self.client.get("/utilitas/tidak-ada/").status_code, 404)

    def test_alur_gabung_unduh_hapus(self):
        r = self.kirim("gabung-pdf", [SimpleUploadedFile("a.pdf", pdf_bytes(1)), SimpleUploadedFile("b.pdf", pdf_bytes(2))])
        self.assertEqual(r.status_code, 200, r.content)
        url = r.json()["url"]
        job_id = url.rstrip("/").split("/")[-1]
        self.assertContains(self.client.get(url), "Selesai")
        r = self.client.get(reverse("utilitas:unduh", args=[job_id]))
        self.assertEqual(r["Content-Disposition"], 'attachment; filename="gabungan.pdf"')
        with fitz.open(stream=b"".join(r.streaming_content), filetype="pdf") as d:
            self.assertEqual(d.page_count, 3)
        # sesi lain tidak bisa mengambil
        from django.test import Client
        self.assertEqual(Client().get(reverse("utilitas:unduh", args=[job_id])).status_code, 404)
        self.client.post(reverse("utilitas:hapus", args=[job_id]))
        self.assertFalse((Path(self.tmp) / "utilitas" / job_id).exists())

    def test_kata_sandi_wajib_dan_tidak_tersimpan(self):
        r = self.kirim("kunci-pdf", [SimpleUploadedFile("a.pdf", pdf_bytes(1))], sandi="ab")
        self.assertEqual(r.status_code, 400)
        self.assertIn("minimal 4", r.json()["error"])
        r = self.kirim("kunci-pdf", [SimpleUploadedFile("a.pdf", pdf_bytes(1))], sandi="rahasia-sekali")
        self.assertEqual(r.status_code, 200, r.content)
        job_id = r.json()["url"].rstrip("/").split("/")[-1]
        st = (Path(self.tmp) / "utilitas" / job_id / "status.json").read_text()
        self.assertIn('"state": "siap"', st)
        self.assertNotIn("rahasia-sekali", st)

    def test_menu_dari_daftar_alat(self):
        html = self.client.get(reverse("utilitas:alat", args=["ocr-pdf"])).content.decode()
        for slug in ("ocr-pdf", "kunci-pdf", "bandingkan-pdf"):
            self.assertIn(reverse("utilitas:alat", args=[slug]), html)
        self.assertIn("Keamanan PDF", html)

    def test_validasi(self):
        r = self.kirim("gabung-pdf", [SimpleUploadedFile("a.pdf", pdf_bytes(1))])
        self.assertEqual(r.status_code, 400)
        self.assertIn("minimal 2", r.json()["error"])
        r = self.kirim("kompres-pdf", [SimpleUploadedFile("a.exe", b"MZ")])
        self.assertIn("format tidak didukung", r.json()["error"])
        r = self.kirim("kompres-pdf", [SimpleUploadedFile("palsu.pdf", b"bukan pdf")])
        self.assertIn("tidak sesuai", r.json()["error"])
        self.assertFalse(any((Path(self.tmp) / "utilitas").iterdir()))

    def test_gagal_konversi_tampil(self):
        r = self.kirim("pisah-pdf", [SimpleUploadedFile("a.pdf", pdf_bytes(2))], mode="rentang", rentang="5-9")
        st = jobs.status(r.json()["url"].rstrip("/").split("/")[-1])
        self.assertEqual(st["state"], "gagal")
        self.assertIn("di luar halaman", st["error"])

    def test_batas_per_ip(self):
        with mock.patch.object(jobs, "BATAS_PER_JAM", 1):
            self.assertEqual(self.kirim("pisah-pdf", [SimpleUploadedFile("a.pdf", pdf_bytes(1))]).status_code, 200)
            self.assertEqual(self.kirim("pisah-pdf", [SimpleUploadedFile("a.pdf", pdf_bytes(1))]).status_code, 429)

    def test_hapus_latar_validasi_form(self):
        with mock.patch("utilitas.latar.tersedia", return_value=True):
            r = self.kirim("hapus-latar", [SimpleUploadedFile("a.png", img_bytes())], mode_latar="gambar")
            self.assertIn("gambar latar", r.json()["error"])
            r = self.kirim("hapus-latar", [SimpleUploadedFile("a.png", img_bytes())], mode_latar="warna", warna="merah")
            self.assertIn("warna", r.json()["error"])
            r = self.kirim("hapus-latar", [SimpleUploadedFile("a.png", img_bytes())], mode_latar="gambar",
                           latar=SimpleUploadedFile("bg.exe", b"MZ"))
            self.assertIn("format tidak didukung", r.json()["error"])
        with mock.patch("utilitas.latar.tersedia", return_value=False):
            self.assertContains(self.client.get(reverse("utilitas:alat", args=["hapus-latar"])), "segera tersedia")

    def test_bersihkan(self):
        r = self.kirim("pisah-pdf", [SimpleUploadedFile("a.pdf", pdf_bytes(1))])
        self.assertEqual(r.status_code, 200)
        self.assertEqual(jobs.bersihkan(umur_menit=-1), 1)


class SeoTest(TempRootMixin, TestCase):
    def test_jsonld_dan_meta(self):
        import json
        import re
        for url in [reverse("utilitas:index")] + [reverse("utilitas:alat", args=[s]) for s in jobs.TOOLS]:
            html = self.client.get(url).content.decode()
            self.assertIn("Gratis", re.search(r"<title>(.*?)</title>", html, re.S).group(1))
            self.assertIn('content="index, follow"', html)
            data = []
            for blok in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
                d = json.loads(blok)
                data += d if isinstance(d, list) else [d]
            tipe = {d["@type"] for d in data}
            self.assertIn("FAQPage", tipe)
            self.assertIn("BreadcrumbList", tipe)
            if url != reverse("utilitas:index"):
                app = next(d for d in data if d["@type"] == "WebApplication")
                self.assertTrue(app["isAccessibleForFree"])
                self.assertEqual(app["offers"]["price"], "0")

    def test_sitemap_dan_navbar(self):
        xml = self.client.get("/sitemap.xml").content.decode()
        self.assertIn("/utilitas/pdf-ke-word/", xml)
        self.assertIn("/utilitas/</loc>", xml)
        html = self.client.get("/").content.decode()
        self.assertIn('id="ut-dock"', html)
        self.assertNotIn('id="pdf-panel"', html)          # kotak Utilitas diganti dock
        self.assertIn("pn-fly-menu", html)


class CekGempaTest(TestCase):
    def setUp(self):
        cache.clear()

    def test_ipe_aww14(self):
        from .gempa_lokasi import mmi_aww14
        self.assertAlmostEqual(mmi_aww14(6.5, 10), 7.25, delta=0.05)
        self.assertAlmostEqual(mmi_aww14(6.5, 100), 4.40, delta=0.05)
        self.assertGreater(mmi_aww14(7.5, 5), mmi_aww14(7.5, 50))

    def test_api_jayapura(self):
        import datetime
        from gempa.models import Gempa
        from repository.models import GempaMemusak
        GempaMemusak.objects.create(no=1, tanggal_text="2 Januari 2023", tanggal=None, wilayah="Jayapura",
                                    latitude=-2.53, longitude=140.74, magnitude=4.9, korban_kerusakan="Plafon runtuh")
        Gempa.objects.create(tanggal=datetime.date(2023, 1, 1), origin="10:00:00", lintang="2.48° LS", bujur=140.73,
                             magnitudo=5.8, depth=10)
        Gempa.objects.create(tanggal=datetime.date(2020, 5, 1), origin="10:00:00", lintang="-2.60", bujur=140.80,
                             magnitudo=3.1, depth=20)
        r = self.client.post(reverse("utilitas:cek_gempa_api"), data='{"lat": -2.5333, "lon": 140.7167}',
                             content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()
        self.assertEqual(d["tingkat"]["kode"], "tinggi")
        self.assertEqual(d["puncak"]["nama"], "Sesar Mamberamo")
        self.assertEqual(d["megathrust"], "Megathrust Papua")
        self.assertEqual(d["statistik"]["jumlah"], 2)
        self.assertEqual(d["statistik"]["terbesar"]["m"], 5.8)
        self.assertEqual(d["merusak"][0]["tahun"], 2023)
        self.assertEqual(r["Cache-Control"], "no-store")

    def test_nama_wilayah_seluruh_indonesia(self):
        from .gempa_lokasi import wilayah
        for lat, lon, nama in [
            (-2.5333, 140.7167, "Distrik Jayapura Utara, Kota Jayapura, Papua"),
            (-0.876, 131.255, "Distrik Sorong Kota, Kota Sorong, Papua Barat Daya"),
            (-6.1754, 106.8272, "Kec. Gambir, Kota Jakarta Pusat, DKI Jakarta"),
            (5.548, 95.323, "Kec. Baiturrahman, Kota Banda Aceh, Aceh"),
            (-8.507, 115.263, "Kec. Ubud, Kab. Gianyar, Bali"),
            (-7.7956, 110.3695, "Kec. Danurejan, Kota Yogyakarta, DI Yogyakarta"),
            (2.84, 117.365, "Kab. Bulungan, Kalimantan Utara"),          # celah kecil antarpoligon
            (-9.5, 105.0, "±282 km dari Kab. Pandeglang, Banten"),
            (-5.5, 110.5, "±28 km dari Kab. Jepara, Jawa Tengah"),       # laut
        ]:
            self.assertEqual(wilayah(lat, lon), nama)

    def test_daftar_kabkota_kembali_ke_nama_yang_sama(self):
        """Memilih tempat dari pencarian menghasilkan nama wilayah yang sama."""
        from .gempa_lokasi import di_indonesia, wilayah
        from .wilayah_indo import TERTUKAR, daftar_kabkota
        daftar = daftar_kabkota()
        self.assertEqual(len(daftar), 514)
        self.assertEqual(len({d[0] for d in daftar}), 514)
        kota = {n for n, _la, _lo in TERTUKAR.values()}
        for label, lat, lon in daftar:
            self.assertTrue(di_indonesia(lat, lon), label)
            hasil = wilayah(lat, lon)
            nama = label.split(",")[0].split(" ", 1)[1]
            if nama in kota and hasil.startswith("Sekitar"):
                self.assertEqual(hasil, f"Sekitar {nama}, Jawa Timur")
            else:
                self.assertTrue(hasil.endswith(label), (label, hasil))

    def test_nama_wilayah_jawa_timur_yang_tertukar(self):
        """Berkas batas menamai pusat Surabaya 'Bangkalan'; yang tampil harus kota yang benar."""
        from .gempa_lokasi import wilayah
        from .wilayah_indo import TERTUKAR
        for kota, lat, lon in TERTUKAR.values():
            self.assertIn(kota, wilayah(lat, lon))
            self.assertTrue(wilayah(lat, lon).endswith("Jawa Timur"))
        self.assertEqual(wilayah(-7.27, 112.68), "Sekitar Surabaya, Jawa Timur")
        self.assertEqual(wilayah(-8.17, 113.70), "Kec. Patrang, Kab. Jember, Jawa Timur")

    def test_radius_sejarah_membesar_untuk_gempa_besar(self):
        from .gempa_lokasi import RADIUS_SEJARAH, radius_sejarah
        self.assertEqual(radius_sejarah(None), RADIUS_SEJARAH)
        self.assertLess(radius_sejarah(6.0), RADIUS_SEJARAH + 10)
        self.assertAlmostEqual(radius_sejarah(9.0), 639, delta=5)
        self.assertEqual(radius_sejarah(9.9), radius_sejarah(9.5))

    def test_aceh_2004_tampil_di_banda_aceh(self):
        """Episenter M9,0 Aceh 2004 berjarak ±260 km dari Banda Aceh; gempa kecil sejarak itu tidak ikut."""
        import datetime
        from repository.models import GempaMemusak
        from .gempa_lokasi import _merusak
        GempaMemusak.objects.create(no=67, tanggal_text="26 Des 2004", tanggal=datetime.date(2004, 12, 26),
                                    wilayah="Nagan Raya", latitude=3.295, longitude=95.982, magnitude=9.0, tsunami=True)
        GempaMemusak.objects.create(no=68, tanggal_text="26 Februari 2005", tanggal=datetime.date(2005, 2, 26),
                                    wilayah="Simeulue", latitude=3.295, longitude=95.982, magnitude=6.8)
        ev = _merusak(5.548, 95.323)
        self.assertEqual([e["tahun"] for e in ev], [2004])
        self.assertTrue(ev[0]["jauh"])
        self.assertTrue(ev[0]["tsunami"])

    def test_tingkat_sesuai_romawi(self):
        from .gempa_lokasi import tingkat
        self.assertEqual(tingkat(7.6)["kode"], "tinggi")      # tampil VIII
        self.assertEqual(tingkat(7.4)["kode"], "sedang")      # tampil VII
        self.assertEqual(tingkat(5.6)["kode"], "sedang")      # tampil VI
        self.assertEqual(tingkat(5.4)["kode"], "rendah")      # tampil V

    def test_tingkat_tidak_dibulatkan_dua_kali(self):
        """Makassar: MMI 5,467 tampil V, jadi 'Rendah'; dulu 5,467 → 5,5 → 6 menjadi 'Sedang'."""
        from .gempa_lokasi import ROMAWI, cek
        d = cek(-5.1462, 119.4757)
        self.assertEqual((d["puncak"]["mmi"], d["puncak"]["mmi_romawi"], d["tingkat"]["kode"]), (5.5, "V", "rendah"))
        for f in d["sesar"]:
            self.assertEqual(ROMAWI[f["mmi_skala"]], f["mmi_romawi"])

    def test_api_validasi(self):
        url = reverse("utilitas:cek_gempa_api")
        self.assertEqual(self.client.post(url, data='{"lat": "x"}', content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post(url, data='{"lat": 51.5, "lon": -0.1}', content_type="application/json").status_code, 400)
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_dock_di_beranda(self):
        from .views import semua_alat
        r = self.client.get("/")
        self.assertContains(r, 'id="ut-dock"')
        for a in semua_alat():
            self.assertContains(r, f'class="fan-item{" off" if not a["tersedia"] else ""}" href="{a["url"]}"')
        from .views import grup_alat
        grup = [nama for nama, daftar in grup_alat() if daftar]
        self.assertContains(r, 'class="dock-grp"', count=len(grup))
        for nama in grup:
            self.assertContains(r, f'role="group" aria-label="{nama}"')
        self.assertContains(r, 'aria-label="Semua Utilitas"')

    def test_halaman_dan_menu(self):
        r = self.client.get(reverse("utilitas:cek_gempa"))
        self.assertContains(r, "Cek Risiko Gempa di Lokasi Saya")
        self.assertContains(r, 'id="cg-tempat-data"')
        for teks in ("Kota Surabaya, Jawa Timur", "Kota Banda Aceh, Aceh", "Kab. Merauke, Papua Selatan", '"Sentani"'):
            self.assertContains(r, teks)
        self.assertContains(r, "FAQPage")
        self.assertContains(self.client.get(reverse("utilitas:index")), reverse("utilitas:cek_gempa"))
        self.assertIn("/utilitas/cek-risiko-gempa/", self.client.get("/sitemap.xml").content.decode())
        self.assertContains(self.client.get("/"), reverse("utilitas:cek_gempa"))


class KalenderBulanTest(TestCase):
    def setUp(self):
        cache.clear()

    def test_gerhana_matahari_global_dan_lokal(self):
        from . import langit
        g = [x for x in langit.gerhana(2023, "Biak") if x["jenis"] == "matahari"]
        self.assertEqual([x["kode"] for x in g], ["total", "cincin"])        # 20 Apr (hibrida) & 14 Okt 2023
        self.assertEqual(g[0]["puncak"][:10], "2023-04-20")
        self.assertEqual(g[0]["lokal"]["jenis"], "total")                     # jalur totalitas melewati Biak
        self.assertEqual(g[1]["lokal"]["status"][:5], "tidak")
        kode = {x["puncak"][:10]: x["kode"] for x in langit.gerhana(2026, "Jayapura")}
        self.assertEqual(kode["2026-02-17"], "cincin")
        self.assertEqual(kode["2026-03-03"], "total")                          # gerhana Bulan total
        self.assertEqual(kode["2026-08-13"], "total")                          # 12 Agt UTC = 13 Agt WIT

    def test_hilal_ramadan_1447(self):
        from . import langit
        h = langit.hilal(2026, 2, "Jayapura")[0]
        self.assertEqual(h["ijtimak"][:10], "2026-02-17")
        self.assertFalse(h["ijtimak_sebelum_maghrib"])
        self.assertFalse(h["mabims"])
        self.assertEqual(h["bulan_hijriah"], "Ramadan 1447 H")

    def test_ikon_fase(self):
        from .langit import ikon_path
        self.assertEqual(ikon_path(0), "")
        self.assertIn(" 0 1 1 ", ikon_path(180))

    def test_halaman(self):
        r = self.client.get(reverse("utilitas:kalender_bulan"), {"tahun": 2026, "bulan": 3, "kota": "Jayapura"})
        self.assertContains(r, "Maret 2026")
        self.assertContains(r, "Gerhana Bulan Total")
        self.assertContains(r, "Kuartal Pertama")
        self.assertContains(r, "Syawal 1447 H")
        r = self.client.get(reverse("utilitas:kalender_bulan"), {"tahun": "abc", "kota": "<script>"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("/utilitas/kalender-bulan/", self.client.get("/sitemap.xml").content.decode())
