"""Mesin konversi utilitas PDF. Dijalankan di worker Celery (utilitas/tasks.py), bukan di gunicorn.

Setiap fungsi menerima daftar berkas masukan (sudah divalidasi dan berurutan), opsi dari formulir, dan
direktori keluaran; mengembalikan (path hasil, keterangan untuk pengguna).

Mesin:  Ghostscript (kompres), LibreOffice headless (Word → PDF), PyMuPDF (gabung, pisah, gambar → PDF),
        pdf2docx (PDF → Word, dijalankan sebagai proses terpisah agar bisa dibatasi waktunya).
"""
import re
import shutil
import subprocess
import sys
import warnings
import zipfile
from pathlib import Path

from django.conf import settings

GS_LEVEL = {"rendah": "/printer", "sedang": "/ebook", "tinggi": "/screen"}
A4 = (595.0, 842.0)
MARGIN = {"tanpa": 0, "kecil": 20, "besar": 40}
MAX_HALAMAN_WORD = 150           # PDF → Word
MAX_BAGIAN = 500                 # Pisah PDF: jumlah berkas hasil
JPG_DPI = {"rendah": 72, "sedang": 150, "tinggi": 300}
MAX_HALAMAN_JPG = 200
MAX_PIKSEL_JPG = 40_000_000      # per halaman (mis. A0 pada 300 dpi ditolak)


class GagalKonversi(Exception):
    """Pesan sudah ramah pengguna."""


def soffice_bin():
    return getattr(settings, "UTILITAS_SOFFICE", "") or shutil.which("soffice") or shutil.which("libreoffice")


# Pustaka modul LibreOffice per jenis dokumen (paket -writer/-calc/-impress-nogui terpisah di Ubuntu).
LO_MODUL = {"Word": "libswlo.so", "Excel": "libsclo.so", "PowerPoint": "libsdlo.so"}


def lo_tersedia(jenis):
    """True bila soffice ada dan modul untuk jenis dokumen ini terpasang."""
    soffice = soffice_bin()
    if not soffice:
        return False
    program = Path(soffice).resolve().parent
    if not (program / LO_MODUL["Word"]).exists():       # tata letak tak dikenal: jangan menebak
        return True
    return (program / LO_MODUL[jenis]).exists()


def gs_bin():
    return shutil.which("gs")


def ukuran(n):
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(n, 1) / 1024:.0f} KB"


def _buka_pdf(path):
    import fitz
    try:
        doc = fitz.open(path)
    except Exception as exc:                                # noqa: BLE001
        raise GagalKonversi(f"{path.name}: berkas PDF rusak atau tidak bisa dibaca.") from exc
    if doc.needs_pass:
        doc.close()
        raise GagalKonversi(f"{path.name}: PDF dilindungi kata sandi. Buka kuncinya dulu.")
    return doc


def _run(cmd, timeout, pesan, **kw):
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=timeout, **kw)
    except subprocess.TimeoutExpired as exc:
        raise GagalKonversi(f"{pesan}: waktu proses habis ({timeout} detik). Coba berkas yang lebih kecil.") from exc
    if res.returncode != 0:
        detail = (res.stderr or res.stdout or b"").decode("utf-8", "replace").strip().splitlines()[-1:] or [""]
        raise GagalKonversi(f"{pesan} (kode {res.returncode}). {detail[0][:200]}".strip())
    return res


# --- Kompres PDF ---------------------------------------------------------------------------------------

def kompres(files, opts, outdir):
    src = files[0]
    _buka_pdf(src).close()
    if not gs_bin():
        raise GagalKonversi("Ghostscript tidak tersedia di server.")
    level = GS_LEVEL.get(opts.get("tingkat"), "/ebook")
    out = outdir / f"{src.stem}-kompres.pdf"
    _run([gs_bin(), "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.5", f"-dPDFSETTINGS={level}", "-dSAFER",
          "-dNOPAUSE", "-dBATCH", "-dQUIET", "-dDetectDuplicateImages=true", "-dCompressFonts=true",
          f"-sOutputFile={out}", str(src)], 600, "Kompresi gagal")
    a, b = src.stat().st_size, out.stat().st_size
    if b >= a:
        shutil.copyfile(src, out)
        return out, f"Ukuran {ukuran(a)}: berkas sudah optimal, tidak bisa diperkecil lagi pada tingkat ini."
    return out, f"{ukuran(a)} → {ukuran(b)} (hemat {100 - b * 100 // a}%)."


# --- Word → PDF ----------------------------------------------------------------------------------------

def office_ke_pdf(files, opts, outdir, jenis="Word"):
    """Word/Excel/PowerPoint → PDF lewat LibreOffice headless.

    Excel: opsi satu_halaman=1 mencetak tiap sheet utuh pada satu halaman (filter SinglePageSheets),
    sehingga tabel lebar tidak terpotong ke banyak halaman.
    """
    soffice = soffice_bin()
    if not soffice or not lo_tersedia(jenis):
        raise GagalKonversi(f"Komponen LibreOffice untuk {jenis} belum terpasang di server; "
                            f"{jenis} → PDF belum bisa dipakai.")
    src = files[0]
    profil = outdir.parent / "lo-profil"
    work = outdir.parent / "lo-out"
    work.mkdir(exist_ok=True)
    target = "pdf"
    if jenis == "Excel" and opts.get("satu_halaman") == "1":
        target = 'pdf:calc_pdf_Export:{"SinglePageSheets":{"type":"boolean","value":"true"}}'
    _run([soffice, f"-env:UserInstallation={profil.as_uri()}", "--headless", "--norestore", "--nologo",
          "--convert-to", target, "--outdir", str(work), str(src)], 300, f"Konversi {jenis} gagal")
    hasil = work / f"{src.stem}.pdf"
    if not hasil.is_file():
        raise GagalKonversi(f"Konversi {jenis} gagal: LibreOffice tidak menghasilkan PDF. "
                            "Pastikan berkas tidak dikunci kata sandi.")
    out = outdir / hasil.name
    shutil.move(hasil, out)
    shutil.rmtree(profil, ignore_errors=True)
    import fitz
    with fitz.open(out) as d:
        n = d.page_count
    return out, f"{src.name} → PDF {n} halaman ({ukuran(out.stat().st_size)})."


def word_ke_pdf(files, opts, outdir):
    return office_ke_pdf(files, opts, outdir, "Word")


def excel_ke_pdf(files, opts, outdir):
    return office_ke_pdf(files, opts, outdir, "Excel")


def ppt_ke_pdf(files, opts, outdir):
    return office_ke_pdf(files, opts, outdir, "PowerPoint")


# --- Gabung PDF ----------------------------------------------------------------------------------------

def gabung(files, opts, outdir):
    import fitz
    out_doc = fitz.open()
    for f in files:
        with _buka_pdf(f) as d:
            out_doc.insert_pdf(d)
    out = outdir / "gabungan.pdf"
    n = out_doc.page_count
    out_doc.save(out, garbage=3, deflate=True)
    out_doc.close()
    return out, f"{len(files)} berkas digabung menjadi {n} halaman ({ukuran(out.stat().st_size)})."


# --- Pisah PDF -----------------------------------------------------------------------------------------

def parse_rentang(teks, total):
    """'1-3, 5, 8-' → [(1, 3), (5, 5), (8, total)] (1-based, inklusif). Melempar GagalKonversi bila salah."""
    hasil = []
    for bagian in re.split(r"[,;\s]+", (teks or "").strip()):
        if not bagian:
            continue
        m = re.fullmatch(r"(\d*)\s*-\s*(\d*)|(\d+)", bagian)
        if not m:
            raise GagalKonversi(f"Rentang '{bagian}' tidak dikenali. Contoh: 1-3, 5, 8-12")
        if m.group(3):
            a = b = int(m.group(3))
        else:
            if not m.group(1) and not m.group(2):
                raise GagalKonversi("Rentang '-' tidak lengkap.")
            a, b = int(m.group(1) or 1), int(m.group(2) or total)
        if a < 1 or b > total or a > b:
            raise GagalKonversi(f"Rentang {bagian} di luar halaman 1–{total}.")
        hasil.append((a, b))
    if not hasil:
        raise GagalKonversi("Isi rentang halaman, contoh: 1-3, 5, 8-12")
    return hasil


def pisah(files, opts, outdir):
    import fitz
    src = files[0]
    with _buka_pdf(src) as doc:
        total = doc.page_count
        if opts.get("mode") == "rentang":
            rentang = parse_rentang(opts.get("rentang"), total)
        else:
            rentang = [(i, i) for i in range(1, total + 1)]
        if len(rentang) > MAX_BAGIAN:
            raise GagalKonversi(f"Terlalu banyak bagian ({len(rentang)}); maksimal {MAX_BAGIAN}.")
        gabungkan = opts.get("mode") == "rentang" and opts.get("satu") == "1"
        if gabungkan:                       # semua rentang terpilih → satu PDF (ekstrak halaman)
            part = fitz.open()
            for a, b in rentang:
                part.insert_pdf(doc, from_page=a - 1, to_page=b - 1)
            out = outdir / f"{src.stem}-halaman.pdf"
            n = part.page_count
            part.save(out, garbage=3, deflate=True)
            part.close()
            return out, f"{n} halaman diambil dari {total} halaman."
        nama = []
        for a, b in rentang:
            part = fitz.open()
            part.insert_pdf(doc, from_page=a - 1, to_page=b - 1)
            p = outdir / (f"{src.stem}-hal{a}.pdf" if a == b else f"{src.stem}-hal{a}-{b}.pdf")
            part.save(p, garbage=3, deflate=True)
            part.close()
            nama.append(p)
    if len(nama) == 1:
        return nama[0], f"1 berkas dari {total} halaman."
    out = outdir / f"{src.stem}-pisah.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in nama:
            z.write(p, p.name)
            p.unlink()
    return out, f"{len(nama)} berkas PDF (dalam ZIP) dari {total} halaman."


# --- Gambar → PDF --------------------------------------------------------------------------------------

def _gambar_bytes(path):
    """(bytes, lebar px, tinggi px, dpi) setelah rotasi EXIF; transparansi diganti latar putih."""
    import io
    from PIL import Image, ImageOps
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            im = Image.open(path)
            im.load()
        except Exception as exc:                            # noqa: BLE001
            raise GagalKonversi(f"{path.name}: gambar rusak, terlalu besar, atau format tidak didukung.") from exc
    dpi = im.info.get("dpi", (96, 96))[0] or 96
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.split()[-1])
        im = bg
    elif im.mode not in ("RGB", "L"):
        im = im.convert("RGB")
    buf = io.BytesIO()
    if path.suffix.lower() == ".png":
        im.save(buf, "PNG", optimize=True)
    else:
        im.save(buf, "JPEG", quality=90)
    return buf.getvalue(), im.width, im.height, float(dpi)


def gambar_ke_pdf(files, opts, outdir):
    import fitz
    doc = fitz.open()
    ukuran_hal = opts.get("ukuran", "a4")
    orientasi = opts.get("orientasi", "auto")
    margin = MARGIN.get(opts.get("margin"), 20)
    for f in files:
        data, w, h, dpi = _gambar_bytes(f)
        if ukuran_hal == "asli":
            dpi = dpi if 50 <= dpi <= 1200 else 96
            pw, ph = w * 72 / dpi, h * 72 / dpi
            page = doc.new_page(width=pw, height=ph)
            page.insert_image(page.rect, stream=data)
            continue
        pw, ph = A4
        lanskap = (w > h) if orientasi == "auto" else orientasi == "lanskap"
        if lanskap:
            pw, ph = ph, pw
        page = doc.new_page(width=pw, height=ph)
        area = fitz.Rect(margin, margin, pw - margin, ph - margin)
        page.insert_image(area, stream=data, keep_proportion=True)
    out = outdir / ("gambar.pdf" if len(files) > 1 else f"{files[0].stem}.pdf")
    doc.save(out, garbage=3, deflate=True)
    doc.close()
    return out, f"{len(files)} gambar → PDF {len(files)} halaman ({ukuran(out.stat().st_size)})."


# --- Kompres foto --------------------------------------------------------------------------------------

TARGET_KB = ("50", "100", "200", "300", "500", "1000")
SISI_MAKS = {"asli": None, "2048": 2048, "1600": 1600, "1280": 1280, "1024": 1024, "800": 800}
SISI_MIN = 160


def _heif():
    """Daftarkan pembuka HEIC/HEIF (foto iPhone) ke Pillow bila pillow-heif terpasang."""
    try:
        import pillow_heif
    except ImportError:
        return False
    pillow_heif.register_heif_opener()
    return True


def _buka_foto(path):
    """Foto RGB setelah rotasi EXIF; transparansi diganti latar putih (hasilnya JPG). HEIC/HEIF ikut didukung."""
    from PIL import Image, ImageOps
    if path.suffix.lower() in (".heic", ".heif"):
        _heif()
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            im = Image.open(path)
            im.load()
        except Exception as exc:                            # noqa: BLE001
            raise GagalKonversi(f"{path.name}: gambar rusak, terlalu besar, atau format tidak didukung.") from exc
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.split()[-1])
        return bg
    return im.convert("RGB") if im.mode != "RGB" else im


def _jpeg(im, q):
    import io
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=q, optimize=True, progressive=True)
    return buf.getvalue()


def kompres_foto_satu(im, target_bytes):
    """JPEG terbaik (kualitas tertinggi) yang ≤ target_bytes; kecilkan dimensi bila kualitas 35 belum cukup.

    Mengembalikan (bytes, kualitas, (lebar, tinggi)). Melempar GagalKonversi bila tetap tidak muat."""
    from PIL import Image
    while True:
        lo, hi, best = 35, 92, None
        while lo <= hi:                         # cari biner kualitas tertinggi yang muat
            q = (lo + hi) // 2
            data = _jpeg(im, q)
            if len(data) <= target_bytes:
                best, lo = (data, q), q + 1
            else:
                hi = q - 1
        if best:
            return best[0], best[1], im.size
        if min(im.size) * 0.85 < SISI_MIN:
            raise GagalKonversi("Target ukuran terlalu kecil untuk foto ini. Pilih target yang lebih besar.")
        im = im.resize((max(1, int(im.width * 0.85)), max(1, int(im.height * 0.85))), Image.LANCZOS)


def kompres_foto(files, opts, outdir):
    from PIL import Image
    if opts.get("target") == "lain":
        try:
            kb = int(opts.get("target_lain") or 0)
        except ValueError:
            kb = 0
        if not 10 <= kb <= 20000:
            raise GagalKonversi("Isi target ukuran antara 10 dan 20000 KB.")
    else:
        kb = int(opts.get("target") if opts.get("target") in TARGET_KB else 200)
    sisi = SISI_MAKS.get(opts.get("sisi"), None)
    hasil, ringkas, total_a, total_b = [], [], 0, 0
    pakai = set()
    for f in files:
        im = _buka_foto(f)
        if sisi and max(im.size) > sisi:
            im.thumbnail((sisi, sisi), Image.LANCZOS)
        data, q, (w, h) = kompres_foto_satu(im, kb * 1024)
        nama = f"{f.stem}-{kb}kb.jpg"
        while nama in pakai:
            nama = f"{f.stem}-{len(pakai)}-{kb}kb.jpg"
        pakai.add(nama)
        p = outdir / nama
        p.write_bytes(data)
        hasil.append(p)
        total_a += f.stat().st_size
        total_b += len(data)
        ringkas.append(f"{w}×{h} px, kualitas {q}")
    if len(hasil) == 1:
        return hasil[0], (f"{ukuran(total_a)} → {ukuran(total_b)} (target ≤ {kb} KB; {ringkas[0]}).")
    out = outdir / f"foto-{kb}kb.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for p in hasil:
            z.write(p, p.name)
            p.unlink()
    return out, (f"{len(hasil)} foto: {ukuran(total_a)} → {ukuran(total_b)}, masing-masing ≤ {kb} KB "
                 "(dalam ZIP).")


# --- Hapus / ganti latar foto ---------------------------------------------------------------------------

def hapus_latar(files, opts, outdir):
    from . import latar
    if not latar.tersedia():
        raise GagalKonversi("Model penghapus latar belum terpasang di server.")
    src = files[0]
    im = _buka_foto(src)
    mode = opts.get("mode_latar") or "transparan"
    bg = None
    if mode == "gambar":
        p = (opts.get("_ekstra") or {}).get("latar")
        if not p:
            raise GagalKonversi("Unggah gambar latar baru terlebih dahulu.")
        bg = _buka_foto(Path(p))
    try:
        data, ext = latar.proses(im, mode, warna=opts.get("warna"), latar=bg, blur=opts.get("blur") or "sedang")
    except ValueError as exc:
        raise GagalKonversi(str(exc)) from exc
    akhiran = {"transparan": "transparan", "warna": "latar", "gambar": "latar", "blur": "blur"}[mode]
    out = outdir / f"{src.stem}-{akhiran}{ext}"
    out.write_bytes(data)
    ket = {"transparan": "latar dihapus (PNG transparan)", "warna": f"latar diganti warna {opts.get('warna')}",
           "gambar": "latar diganti gambar Anda", "blur": "latar dibuat buram"}[mode]
    return out, f"{src.name}: {ket}, {ukuran(len(data))}."


# --- PDF → JPG ----------------------------------------------------------------------------------------

def pdf_ke_jpg(files, opts, outdir):
    src = files[0]
    dpi = JPG_DPI.get(opts.get("kualitas"), 150)
    with _buka_pdf(src) as doc:
        total = doc.page_count
        if opts.get("mode") == "rentang":
            halaman = [i for a, b in parse_rentang(opts.get("rentang"), total) for i in range(a, b + 1)]
            halaman = list(dict.fromkeys(halaman))
        else:
            halaman = list(range(1, total + 1))
        if len(halaman) > MAX_HALAMAN_JPG:
            raise GagalKonversi(f"{len(halaman)} halaman; maksimal {MAX_HALAMAN_JPG} halaman sekali proses. "
                                "Pilih rentang halaman.")
        nama = []
        for i in halaman:
            page = doc[i - 1]
            w, h = page.rect.width * dpi / 72, page.rect.height * dpi / 72
            if w * h > MAX_PIKSEL_JPG:
                raise GagalKonversi(f"Halaman {i} terlalu besar untuk {dpi} dpi. Pilih kualitas yang lebih rendah.")
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            p = outdir / (f"{src.stem}.jpg" if len(halaman) == 1 else f"{src.stem}-hal{i:0{len(str(total))}d}.jpg")
            pix.save(p, jpg_quality=88)
            nama.append(p)
    if len(nama) == 1:
        return nama[0], f"Halaman {halaman[0]} → JPG {dpi} dpi ({ukuran(nama[0].stat().st_size)})."
    out = outdir / f"{src.stem}-jpg.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for p in nama:
            z.write(p, p.name)
            p.unlink()
    return out, f"{len(nama)} halaman → JPG {dpi} dpi (dalam ZIP, {ukuran(out.stat().st_size)})."


# --- PDF → Word ----------------------------------------------------------------------------------------

_PDF2DOCX = """
import sys
from pdf2docx import Converter
cv = Converter(sys.argv[1])
try:
    cv.convert(sys.argv[2], multi_processing=False)
finally:
    cv.close()
"""


def pdf_ke_word(files, opts, outdir):
    src = files[0]
    with _buka_pdf(src) as doc:
        n = doc.page_count
    if n > MAX_HALAMAN_WORD:
        raise GagalKonversi(f"PDF {n} halaman; maksimal {MAX_HALAMAN_WORD} halaman untuk PDF → Word. "
                            "Pisahkan dulu dengan Pisah PDF.")
    out = outdir / f"{src.stem}.docx"
    _run([sys.executable, "-c", _PDF2DOCX, str(src), str(out)], 840, "Konversi PDF → Word gagal",
         cwd=str(outdir.parent))
    if not out.is_file():
        raise GagalKonversi("Konversi PDF → Word gagal: berkas Word tidak terbentuk.")
    return out, (f"{n} halaman → Word ({ukuran(out.stat().st_size)}). PDF hasil pindaian (gambar) tidak "
                 "menjadi teks yang bisa diedit.")
