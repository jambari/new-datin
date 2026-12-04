"""Alat PDF tambahan: atur, putar, potong, perbaiki, OCR, konversi (Excel/PowerPoint/PDF-A), nomor halaman,
watermark, sensor, bandingkan, kunci, dan buka kunci. Dijalankan di worker Celery seperti utilitas/tools.py.

Mesin: PyMuPDF untuk hampir semuanya, Tesseract (lewat PyMuPDF) untuk OCR, LibreOffice Impress untuk
PDF → PowerPoint, Ghostscript untuk PDF/A. Semua sudah ada di server; tidak ada layanan pihak ketiga.
"""
import difflib
import glob
import logging
import math
import re
import secrets
import shutil
from pathlib import Path

from .tools import GagalKonversi, _buka_pdf, _run, gs_bin, lo_tersedia, parse_rentang, soffice_bin, ukuran

logger = logging.getLogger(__name__)

MM = 72 / 25.4
MAX_HALAMAN_ATUR = 2000
MAX_HALAMAN_OCR = 50
MAX_HALAMAN_EXCEL = 150
MAX_HALAMAN_PPT = 150
MAX_HALAMAN_BANDING = 150
MAX_KATA_BANDING = 40_000
MAX_KATA_SENSOR = 50


def _simpan(doc, out, **kw):
    doc.save(out, garbage=kw.pop("garbage", 3), deflate=True, **kw)
    doc.close()


def _halaman_terpilih(opts, total):
    """Nomor halaman (1-based) dari opsi mode=semua/rentang."""
    if opts.get("mode") == "rentang":
        return sorted({i for a, b in parse_rentang(opts.get("rentang"), total) for i in range(a, b + 1)})
    return list(range(1, total + 1))


def _tegak(page):
    """Hilangkan rotasi halaman (tampilan tetap) agar koordinat sisipan sama dengan yang dilihat pengguna."""
    if page.rotation:
        page.remove_rotation()


# --- Atur halaman (urutkan / hapus) --------------------------------------------------------------------

def atur(files, opts, outdir):
    src = files[0]
    doc = _buka_pdf(src)
    total = doc.page_count
    daftar = [i for a, b in parse_rentang(opts.get("rentang"), total) for i in range(a, b + 1)]
    if opts.get("aksi") == "hapus":
        buang = set(daftar)
        sisa = [i for i in range(1, total + 1) if i not in buang]
        if not sisa:
            raise GagalKonversi("Semua halaman akan terhapus. Sisakan minimal satu halaman.")
        doc.select([i - 1 for i in sisa])
        ket = f"{len(buang)} halaman dihapus; tersisa {len(sisa)} dari {total} halaman."
    else:
        if len(daftar) > MAX_HALAMAN_ATUR:
            raise GagalKonversi(f"Hasil terlalu panjang ({len(daftar)} halaman); maksimal {MAX_HALAMAN_ATUR}.")
        doc.select([i - 1 for i in daftar])
        ket = f"PDF baru {len(daftar)} halaman disusun dari {total} halaman asli."
    out = outdir / f"{src.stem}-diatur.pdf"
    _simpan(doc, out)
    return out, ket


# --- Putar ---------------------------------------------------------------------------------------------

def putar(files, opts, outdir):
    src = files[0]
    sudut = int(opts.get("sudut") or 90)
    doc = _buka_pdf(src)
    total = doc.page_count
    hal = _halaman_terpilih(opts, total)
    for i in hal:
        p = doc[i - 1]
        p.set_rotation((p.rotation + sudut) % 360)
    out = outdir / f"{src.stem}-diputar.pdf"
    _simpan(doc, out)
    arah = {90: "90° searah jarum jam", 180: "180°", 270: "90° berlawanan arah jarum jam"}[sudut]
    return out, f"{len(hal)} dari {total} halaman diputar {arah}."


# --- Potong (crop) -------------------------------------------------------------------------------------

def _batas_isi(page):
    """Persegi yang memuat semua isi halaman (teks, gambar, garis); latar selebar halaman diabaikan."""
    import fitz
    r = page.rect
    luas = r.width * r.height
    isi = fitz.Rect()
    for _jenis, bb in page.get_bboxlog():
        b = fitz.Rect(bb) & r
        if b.is_empty or b.width * b.height > 0.95 * luas:
            continue
        isi |= b
    return isi


def potong(files, opts, outdir):
    import fitz
    src = files[0]
    mode = opts.get("potong") or "otomatis"
    doc = _buka_pdf(src)
    total, n = doc.page_count, 0
    for page in doc:
        _tegak(page)
        r = page.rect
        if mode == "otomatis":
            isi = _batas_isi(page)
            if isi.is_empty:
                continue
            baru = (isi + (-12, -12, 12, 12)) & r
        else:
            m = float(mode) * MM
            baru = fitz.Rect(r.x0 + m, r.y0 + m, r.x1 - m, r.y1 - m)
            if baru.width < 72 or baru.height < 72:
                raise GagalKonversi(f"Halaman {page.number + 1} terlalu kecil untuk dipotong {mode} mm per sisi.")
        if abs(baru.width - r.width) < 1 and abs(baru.height - r.height) < 1:
            continue
        geser = page.cropbox_position                        # cropbox lama terhadap mediabox
        page.set_cropbox(baru + (geser.x, geser.y, geser.x, geser.y))
        n += 1
    if not n:
        raise GagalKonversi("Tidak ada bagian yang bisa dipotong: isi halaman sudah memenuhi kertas.")
    out = outdir / f"{src.stem}-dipotong.pdf"
    _simpan(doc, out)
    cara = "tepi kosong dipangkas otomatis" if mode == "otomatis" else f"dipotong {mode} mm tiap sisi"
    return out, f"{n} dari {total} halaman {cara}."


# --- Perbaiki ------------------------------------------------------------------------------------------

def perbaiki(files, opts, outdir):
    import fitz
    src = files[0]
    out = outdir / f"{src.stem}-diperbaiki.pdf"
    try:
        doc = fitz.open(src)
    except Exception:                                       # noqa: BLE001 — coba Ghostscript
        doc = None
    if doc is not None:
        if doc.needs_pass:
            doc.close()
            raise GagalKonversi("PDF dilindungi kata sandi. Buka kuncinya dulu dengan Unlock PDF.")
        if doc.page_count:
            rusak = doc.is_repaired
            n = doc.page_count
            _simpan(doc, out, garbage=4, clean=True)
            if rusak:
                return out, f"Struktur PDF yang rusak berhasil dibangun ulang ({n} halaman, {ukuran(out.stat().st_size)})."
            return out, f"Tidak ditemukan kerusakan struktur; PDF disimpan ulang dan dirapikan ({n} halaman)."
        doc.close()
    if not gs_bin():
        raise GagalKonversi("PDF terlalu rusak untuk diperbaiki.")
    _run([gs_bin(), "-sDEVICE=pdfwrite", "-dSAFER", "-dNOPAUSE", "-dBATCH", "-dQUIET",
          f"-sOutputFile={out}", str(src)], 600, "Perbaikan PDF gagal")
    try:
        with fitz.open(out) as d:
            n = d.page_count
    except Exception:                                       # noqa: BLE001
        n = 0
    if not n:
        raise GagalKonversi("PDF terlalu rusak untuk diperbaiki: tidak ada halaman yang bisa diselamatkan.")
    return out, f"PDF dibangun ulang dengan Ghostscript; {n} halaman berhasil diselamatkan."


# --- OCR -----------------------------------------------------------------------------------------------

def tessdata():
    import fitz
    try:
        d = fitz.get_tessdata()
        if d:
            return d
    except Exception:                                       # noqa: BLE001
        pass
    hits = glob.glob("/usr/share/tesseract-ocr/*/tessdata")
    return hits[0] if hits else None


def ocr_tersedia():
    return bool(shutil.which("tesseract") and tessdata())


def ocr(files, opts, outdir):
    """Tambahkan lapisan teks tak terlihat di atas halaman hasil pindaian; tampilan halaman tidak berubah."""
    import fitz
    if not ocr_tersedia():
        raise GagalKonversi("Mesin OCR (Tesseract) belum terpasang di server.")
    src = files[0]
    bahasa = opts.get("bahasa") or "ind+eng"
    doc = _buka_pdf(src)
    total = doc.page_count
    if total > MAX_HALAMAN_OCR:
        raise GagalKonversi(f"PDF {total} halaman; maksimal {MAX_HALAMAN_OCR} halaman untuk OCR. "
                            "Pisahkan dulu dengan Split PDF.")
    font = fitz.Font("helv")
    dikenali = dilewati = kata = 0
    for page in doc:
        if page.get_text("text").strip():
            dilewati += 1
            continue
        _tegak(page)
        tp = page.get_textpage_ocr(dpi=300, full=True, language=bahasa, tessdata=tessdata())
        words = page.get_text("words", textpage=tp)
        for x0, y0, x1, y1, w, *_ in words:
            r = fitz.Rect(x0, y0, x1, y1)
            fs = max(r.height * 0.85, 1.0)
            sx = min(max(r.width / (font.text_length(w, fs) or 1), 0.3), 3.0)
            p = fitz.Point(x0, y1 - r.height * 0.2)
            page.insert_text(p, w, fontsize=fs, fontname="helv", render_mode=3, morph=(p, fitz.Matrix(sx, 1)))
        kata += len(words)
        dikenali += 1
    if not dikenali:
        doc.close()
        raise GagalKonversi("Semua halaman sudah berisi teks yang bisa dicari; OCR tidak diperlukan.")
    out = outdir / f"{src.stem}-ocr.pdf"
    _simpan(doc, out)
    ket = f"{dikenali} halaman dikenali ({kata} kata)."
    if dilewati:
        ket += f" {dilewati} halaman yang sudah berisi teks dilewati."
    return out, ket + " Teks kini bisa dicari, dipilih, dan disalin."


# --- PDF → Excel ---------------------------------------------------------------------------------------

_ANGKA_BULAT = re.compile(r"-?(0|[1-9]\d{0,14})")
_ANGKA_DESIMAL = re.compile(r"-?\d{1,15}\.\d+")


def _sel(nilai):
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    s = ILLEGAL_CHARACTERS_RE.sub("", str(nilai if nilai is not None else "")).strip()
    if _ANGKA_BULAT.fullmatch(s):                # nomor berawalan 0 (NIP, kode) tetap teks
        return int(s)
    if _ANGKA_DESIMAL.fullmatch(s):
        return float(s)
    return s


def pdf_ke_excel(files, opts, outdir):
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter
    src = files[0]
    doc = _buka_pdf(src)
    total = doc.page_count
    if total > MAX_HALAMAN_EXCEL:
        raise GagalKonversi(f"PDF {total} halaman; maksimal {MAX_HALAMAN_EXCEL} halaman untuk PDF → Excel.")

    def kumpulkan(strategi):
        hasil = []
        for page in doc:
            try:
                tabel = page.find_tables(strategy=strategi).tables
            except Exception:                               # noqa: BLE001 — halaman aneh: lewati
                continue
            for k, t in enumerate(tabel, 1):
                baris = [r for r in t.extract() if any((c or "").strip() for c in r)]
                if len(baris) >= 2 and max(len(r) for r in baris) >= 2:
                    hasil.append((page.number + 1, k, baris))
        return hasil

    tabel = kumpulkan("lines") or kumpulkan("text")
    doc.close()
    if not tabel:
        raise GagalKonversi("Tidak ditemukan tabel di PDF ini. PDF hasil pindaian perlu diproses OCR PDF dulu.")
    wb = Workbook()
    wb.remove(wb.active)
    for hal, k, baris in tabel:
        ws = wb.create_sheet(f"Hal {hal} Tabel {k}"[:31])
        lebar = {}
        for i, row in enumerate(baris, 1):
            for j, nilai in enumerate(row, 1):
                c = ws.cell(row=i, column=j, value=_sel(nilai))
                if isinstance(c.value, str) and c.value.startswith("="):
                    c.data_type = "s"                       # jangan jadi rumus
                lebar[j] = max(lebar.get(j, 0), min(len(str(c.value or "")), 60))
        for j, w in lebar.items():
            ws.column_dimensions[get_column_letter(j)].width = max(w + 2, 6)
    out = outdir / f"{src.stem}.xlsx"
    wb.save(out)
    return out, f"{len(tabel)} tabel dari {total} halaman → Excel, satu sheet per tabel ({ukuran(out.stat().st_size)})."


# --- PDF → PowerPoint ----------------------------------------------------------------------------------

def _grup_bawaan(cmd):
    """Jalankan cmd dengan grup utama bawaan pengguna bila proses ini memakai grup lain.

    Worker Celery berjalan dengan Group=www-data (lihat datin-celery.service). Dalam keadaan itu impor PDF
    LibreOffice 24.2 tidak menjalankan pembantunya (program/xpdfimport) dan berhenti dengan "source file
    could not be loaded", padahal konversi Word/Excel tetap normal. Dengan grup bawaan pengguna (lewat `sg`)
    impor berjalan normal. `exec` agar batas waktu _run mengenai LibreOffice sendiri, bukan pembungkusnya.
    """
    import grp
    import os
    import pwd
    import shlex
    try:
        bawaan = pwd.getpwuid(os.getuid()).pw_gid
        nama = grp.getgrgid(bawaan).gr_name
    except KeyError:
        return cmd
    if os.getgid() == bawaan or not shutil.which("sg"):
        return cmd
    return ["sg", nama, "-c", "exec " + shlex.join(cmd)]


def pdf_ke_ppt(files, opts, outdir):
    soffice = soffice_bin()
    if not soffice or not lo_tersedia("PowerPoint"):
        raise GagalKonversi("Komponen LibreOffice Impress belum terpasang di server.")
    src = files[0]
    with _buka_pdf(src) as d:
        n = d.page_count
    if n > MAX_HALAMAN_PPT:
        raise GagalKonversi(f"PDF {n} halaman; maksimal {MAX_HALAMAN_PPT} halaman untuk PDF → PowerPoint.")
    profil = outdir.parent / "lo-profil"
    work = outdir.parent / "lo-out"
    work.mkdir(exist_ok=True)
    res = _run(_grup_bawaan([soffice, f"-env:UserInstallation={profil.as_uri()}", "--headless", "--norestore",
                             "--nologo", "--infilter=impress_pdf_import", "--convert-to", "pptx",
                             "--outdir", str(work), str(src)]),
               600, "Konversi PDF → PowerPoint gagal")
    hasil = work / f"{src.stem}.pptx"
    if not hasil.is_file():
        logger.warning("PDF → PowerPoint tanpa hasil: isi=%s out=%r err=%r", sorted(x.name for x in work.iterdir()),
                       res.stdout.decode("utf-8", "replace")[-400:], res.stderr.decode("utf-8", "replace")[-400:])
        raise GagalKonversi("Konversi PDF → PowerPoint gagal: berkas PowerPoint tidak terbentuk.")
    out = outdir / hasil.name
    shutil.move(hasil, out)
    shutil.rmtree(profil, ignore_errors=True)
    return out, f"{n} halaman → {n} slide PowerPoint ({ukuran(out.stat().st_size)}). Teks menjadi kotak teks yang bisa diedit."


# --- PDF → PDF/A ---------------------------------------------------------------------------------------

def _icc_srgb():
    for p in sorted(glob.glob("/usr/share/ghostscript/*/iccprofiles/srgb.icc")) + [
            "/usr/share/color/icc/ghostscript/srgb.icc"]:
        if Path(p).is_file():
            return p
    return None


_PDFA_DEF = """%!
[/_objdef {icc_PDFA} /type /stream /OBJ pdfmark
[{icc_PDFA} << /N 3 >> /PUT pdfmark
[{icc_PDFA} (ICC_PATH) (r) file /PUT pdfmark
[/_objdef {OutputIntent_PDFA} /type /dict /OBJ pdfmark
[{OutputIntent_PDFA} << /Type /OutputIntent /S /GTS_PDFA1 /DestOutputProfile {icc_PDFA}
  /OutputConditionIdentifier (sRGB) >> /PUT pdfmark
[{Catalog} << /OutputIntents [ {OutputIntent_PDFA} ] >> /PUT pdfmark
"""


def pdfa_tersedia():
    return bool(gs_bin() and _icc_srgb())


def pdf_ke_pdfa(files, opts, outdir):
    import fitz
    if not pdfa_tersedia():
        raise GagalKonversi("Ghostscript atau profil warna sRGB belum tersedia di server.")
    src = files[0]
    _buka_pdf(src).close()
    icc = _icc_srgb()
    work = outdir.parent / "lo-out"
    work.mkdir(exist_ok=True)
    definisi = work / "pdfa_def.ps"
    definisi.write_text(_PDFA_DEF.replace("ICC_PATH", icc))
    out = outdir / f"{src.stem}-pdfa.pdf"
    _run([gs_bin(), "-dPDFA=2", "-dBATCH", "-dNOPAUSE", "-dSAFER", "-dQUIET", f"--permit-file-read={icc}",
          "-sColorConversionStrategy=RGB", "-sDEVICE=pdfwrite", "-dPDFACompatibilityPolicy=1",
          f"-sOutputFile={out}", str(definisi), str(src)], 600, "Konversi ke PDF/A gagal")
    with fitz.open(out) as d:
        n = d.page_count
    return out, f"{n} halaman → PDF/A-2b untuk arsip jangka panjang ({ukuran(out.stat().st_size)})."


# --- Nomor halaman -------------------------------------------------------------------------------------

def nomor_halaman(files, opts, outdir):
    import fitz
    src = files[0]
    try:
        mulai = int(opts.get("mulai") or 1)
    except ValueError:
        mulai = 0
    if not 0 <= mulai <= 99999:
        raise GagalKonversi("Nomor awal harus angka antara 0 dan 99999.")
    lewati = opts.get("lewati") == "1"
    posisi = opts.get("posisi") or "bawah-tengah"
    fmt = opts.get("format") or "n"
    doc = _buka_pdf(src)
    total = doc.page_count
    akhir = mulai + total - (1 if lewati else 0) - 1
    fs, m = 10, 28
    for idx, page in enumerate(doc):
        if lewati and idx == 0:
            continue
        n = mulai + idx - (1 if lewati else 0)
        teks = {"n": str(n), "n/t": f"{n} / {akhir}", "hal": f"Halaman {n} dari {akhir}"}[fmt]
        _tegak(page)
        r = page.rect
        tl = fitz.get_text_length(teks, "helv", fs)
        vert, hor = posisi.split("-")
        y = r.y1 - m if vert == "bawah" else r.y0 + m + fs * 0.7
        x = {"kiri": r.x0 + m, "kanan": r.x1 - m - tl, "tengah": (r.x0 + r.x1 - tl) / 2}[hor]
        page.insert_text((x, y), teks, fontsize=fs, fontname="helv", color=(0.2, 0.2, 0.2))
    out = outdir / f"{src.stem}-bernomor.pdf"
    _simpan(doc, out)
    jumlah = total - (1 if lewati else 0)
    return out, f"Nomor {mulai}–{akhir} ditambahkan pada {jumlah} halaman" + (" (sampul dilewati)." if lewati else ".")


# --- Watermark -----------------------------------------------------------------------------------------

WM_UKURAN = {"kecil": 0.45, "sedang": 0.7, "besar": 0.9}
WM_WARNA = {"abu": (0.45, 0.45, 0.45), "merah": (0.8, 0.1, 0.1), "biru": (0.1, 0.25, 0.7)}


def watermark(files, opts, outdir):
    import fitz
    src = files[0]
    teks = re.sub(r"\s+", " ", opts.get("teks") or "").strip()
    if not teks:
        raise GagalKonversi("Isi teks watermark.")
    faktor = WM_UKURAN.get(opts.get("ukuran_wm"), 0.7)
    warna = WM_WARNA.get(opts.get("warna_wm"), WM_WARNA["abu"])
    pekat = int(opts.get("pekat") or 30) / 100
    diagonal = opts.get("tata") != "datar"
    dasar = fitz.get_text_length(teks, "hebo", 1)
    doc = _buka_pdf(src)
    total = doc.page_count
    for page in doc:
        _tegak(page)
        r = page.rect
        c = fitz.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        sudut = math.degrees(math.atan2(r.height, r.width)) if diagonal else 0
        panjang = math.hypot(r.width, r.height) if diagonal else r.width
        fs = max(8.0, min(panjang * faktor / dasar, 220.0))
        p = fitz.Point(c.x - dasar * fs / 2, c.y + fs * 0.35)
        page.insert_text(p, teks, fontsize=fs, fontname="hebo", color=warna, fill_opacity=pekat,
                         morph=(c, fitz.Matrix(sudut)))
    out = outdir / f"{src.stem}-watermark.pdf"
    _simpan(doc, out)
    return out, f"Watermark “{teks}” ditambahkan pada {total} halaman."


# --- Sensor (redact) -----------------------------------------------------------------------------------

POLA_SENSOR = {
    "pola_nik": (r"\d{16}", "NIK"),
    "pola_nip": (r"\d{18}", "NIP"),
    "pola_email": (r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "email"),
    "pola_hp": (r"(\+?62|0)8\d{7,12}", "nomor HP"),
}


def sensor(files, opts, outdir):
    """Hitamkan teks secara permanen: teks di bawahnya benar-benar dihapus dari berkas, bukan hanya ditutup."""
    import fitz
    src = files[0]
    kata = [k.strip() for k in re.split(r"[\n,;]+", opts.get("kata") or "") if len(k.strip()) >= 2]
    if len(kata) > MAX_KATA_SENSOR:
        raise GagalKonversi(f"Maksimal {MAX_KATA_SENSOR} kata atau frasa.")
    pola = [re.compile(POLA_SENSOR[k][0]) for k in POLA_SENSOR if opts.get(k) == "1"]
    if not kata and not pola:
        raise GagalKonversi("Isi kata yang ingin disensor, atau pilih minimal satu jenis data.")
    doc = _buka_pdf(src)
    ada_teks, n = False, 0
    for page in doc:
        if not page.get_text("text").strip():
            continue
        ada_teks = True
        kotak = []
        for k in kata:
            kotak += page.search_for(k)
        if pola:
            for w in page.get_text("words"):
                token = w[4].strip(".,;:()[]{}\"'<>")
                if any(p.fullmatch(token) for p in pola):
                    kotak.append(fitz.Rect(w[:4]))
        for r in kotak:
            page.add_redact_annot(r, fill=(0, 0, 0))
        if kotak:
            page.apply_redactions()
            n += len(kotak)
    if not ada_teks:
        doc.close()
        raise GagalKonversi("PDF ini tidak berisi teks (hasil pindaian). Jalankan OCR PDF dulu, lalu sensor hasilnya.")
    if not n:
        doc.close()
        raise GagalKonversi("Tidak ditemukan teks yang cocok untuk disensor.")
    doc.set_metadata({})
    doc.del_xml_metadata()
    out = outdir / f"{src.stem}-disensor.pdf"
    _simpan(doc, out, garbage=4, clean=True)
    return out, f"{n} bagian dihitamkan dan teksnya dihapus permanen; metadata dokumen juga dibersihkan."


# --- Bandingkan ----------------------------------------------------------------------------------------

def bandingkan(files, opts, outdir):
    """Dua PDF berdampingan: kata yang hanya ada di berkas pertama ditandai merah, di berkas kedua hijau."""
    import fitz
    a, b = _buka_pdf(files[0]), _buka_pdf(files[1])
    na, nb = a.page_count, b.page_count
    if max(na, nb) > MAX_HALAMAN_BANDING:
        raise GagalKonversi(f"Maksimal {MAX_HALAMAN_BANDING} halaman per berkas untuk Compare PDF.")
    for d in (a, b):
        for p in d:
            _tegak(p)

    def kata(doc):
        return [(p.number, fitz.Rect(w[:4]), w[4]) for p in doc for w in p.get_text("words")]

    ka, kb = kata(a), kata(b)
    if not ka and not kb:
        raise GagalKonversi("Kedua PDF tidak berisi teks (hasil pindaian). Jalankan OCR PDF dulu.")
    if len(ka) + len(kb) > MAX_KATA_BANDING:
        raise GagalKonversi("Dokumen terlalu panjang untuk dibandingkan sekaligus. Pisahkan per bagian.")
    sm = difflib.SequenceMatcher(None, [w[2] for w in ka], [w[2] for w in kb], autojunk=False)
    hapus, tambah, blok = [], [], 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "equal":
            blok += 1
            hapus += ka[i1:i2]
            tambah += kb[j1:j2]

    out_doc = fitz.open()
    atas, sela = 30, 24
    geser_b = []
    for i in range(max(na, nb)):
        ra = a[i].rect if i < na else None
        rb = b[i].rect if i < nb else None
        wa = ra.width if ra else rb.width
        wb = rb.width if rb else ra.width
        h = max(ra.height if ra else 0, rb.height if rb else 0) + atas
        page = out_doc.new_page(width=wa + sela + wb, height=h)
        page.draw_rect(page.rect, color=None, fill=(0.93, 0.94, 0.96))
        if ra:
            page.show_pdf_page(fitz.Rect(0, atas, wa, atas + ra.height), a, i)
        if rb:
            page.show_pdf_page(fitz.Rect(wa + sela, atas, wa + sela + wb, atas + rb.height), b, i)
        page.insert_text((8, 19), f"Berkas 1: {files[0].name}"[:90], fontsize=9, fontname="hebo", color=(0.7, 0.1, 0.1))
        page.insert_text((wa + sela + 8, 19), f"Berkas 2: {files[1].name}"[:90], fontsize=9, fontname="hebo",
                         color=(0.05, 0.5, 0.2))
        geser_b.append(wa + sela)
    for pno, r, _ in hapus:
        out_doc[pno].draw_rect(r + (0, atas, 0, atas), color=None, fill=(1, 0.15, 0.15), fill_opacity=0.35)
    for pno, r, _ in tambah:
        dx = geser_b[pno]
        out_doc[pno].draw_rect(r + (dx, atas, dx, atas), color=None, fill=(0.1, 0.8, 0.3), fill_opacity=0.35)
    a.close()
    b.close()
    out = outdir / "perbandingan.pdf"
    _simpan(out_doc, out)
    if not blok:
        return out, "Teks kedua PDF sama persis; tidak ada perbedaan kata."
    return out, (f"{blok} perbedaan: {len(hapus)} kata hanya ada di berkas 1 (merah), "
                 f"{len(tambah)} kata hanya ada di berkas 2 (hijau).")


# --- Kunci & buka kunci --------------------------------------------------------------------------------

def kunci(files, opts, outdir):
    import fitz
    src = files[0]
    sandi = opts.get("sandi") or ""
    if len(sandi) < 4:
        raise GagalKonversi("Kata sandi minimal 4 karakter.")
    batasi = opts.get("batasi") == "1"
    semua = (fitz.PDF_PERM_ACCESSIBILITY | fitz.PDF_PERM_PRINT | fitz.PDF_PERM_MODIFY | fitz.PDF_PERM_COPY
             | fitz.PDF_PERM_ANNOTATE | fitz.PDF_PERM_FORM | fitz.PDF_PERM_ASSEMBLE | fitz.PDF_PERM_PRINT_HQ)
    izin = (fitz.PDF_PERM_ACCESSIBILITY | fitz.PDF_PERM_PRINT | fitz.PDF_PERM_PRINT_HQ) if batasi else semua
    doc = _buka_pdf(src)
    out = outdir / f"{src.stem}-terkunci.pdf"
    _simpan(doc, out, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw=sandi,
            owner_pw=secrets.token_urlsafe(24) if batasi else sandi, permissions=izin)
    ket = "PDF dikunci dengan enkripsi AES-256; kata sandi diperlukan untuk membukanya."
    if batasi:
        ket += " Penyalinan teks dan pengeditan dinonaktifkan; mencetak tetap boleh."
    return out, ket


def buka_kunci(files, opts, outdir):
    import fitz
    src = files[0]
    try:
        doc = fitz.open(src)
    except Exception as exc:                                # noqa: BLE001
        raise GagalKonversi(f"{src.name}: berkas PDF rusak atau tidak bisa dibaca.") from exc
    if not doc.is_encrypted:
        doc.close()
        raise GagalKonversi("PDF ini tidak dikunci; tidak ada yang perlu dibuka.")
    if doc.needs_pass and not doc.authenticate(opts.get("sandi") or ""):
        doc.close()
        raise GagalKonversi("Kata sandi salah. PDF ini hanya bisa dibuka dengan kata sandi yang benar."
                            if opts.get("sandi") else "PDF ini memerlukan kata sandi untuk dibuka. Isi kata sandinya.")
    out = outdir / f"{src.stem}-terbuka.pdf"
    _simpan(doc, out, encryption=fitz.PDF_ENCRYPT_NONE)
    return out, "Kata sandi dan pembatasan (cetak, salin, edit) sudah dihapus dari PDF."
