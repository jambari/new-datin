"""Pekerjaan utilitas PDF: daftar alat, validasi unggahan, penyimpanan sementara, dan eksekusi.

Berkas pengguna disimpan di PRIVATE_MEDIA_ROOT/utilitas/<id>/ (tidak dilayani nginx), hanya bisa diunduh oleh
sesi yang mengunggahnya, dan dihapus otomatis setelah SIMPAN_MENIT (atau saat pengguna menekan Hapus).
"""
import json
import secrets
import shutil
import time
from pathlib import Path

from django.conf import settings
from django.utils.text import get_valid_filename

from . import tools

SIMPAN_MENIT = 60
MAX_BERKAS_MB = 50
MAX_TOTAL_MB = 90
MAX_ANTREAN = 20                 # pekerjaan menunggu/berjalan di seluruh server
BATAS_PER_JAM = 40               # pekerjaan per IP per jam

PDF = {"ext": (".pdf",), "label": "PDF"}
GRUP = {"pdf": "PDF", "gambar": "Gambar", "kebumian": "Kebumian", "astronomi": "Astronomi"}

# Utilitas interaktif (bukan unggah berkas): punya view sendiri, tampil di indeks/menu/sitemap bersama TOOLS.
INTERAKTIF = {
    "kalender-bulan": {
        "judul": "Kalender Bulan & Gerhana", "ikon": "bulan", "warna": "#4338ca", "grup": "astronomi",
        "url_name": "utilitas:kalender_bulan",
        "desc": "Fase Bulan harian, jadwal purnama dan bulan baru, gerhana, serta data hisab hilal untuk kota di Papua.",
        "seo_judul": "Kalender Fase Bulan, Purnama & Gerhana 2026 – Jayapura dan Kota di Papua",
        "seo_desc": "Kalender fase Bulan harian, jadwal purnama dan bulan baru (WIT), gerhana Bulan dan Matahari beserta "
                    "keterlihatannya di Jayapura dan kota lain di Papua, serta data hisab hilal awal bulan Hijriah. Gratis.",
        "seo_kata": "kalender fase bulan, jadwal purnama 2026, bulan purnama hari ini, gerhana bulan 2026, gerhana "
                    "matahari 2026, hisab hilal, ijtimak, fase bulan jayapura",
    },
    "cek-risiko-gempa": {
        "judul": "Cek Risiko Gempa", "ikon": "gempa", "warna": "#b91c1c", "grup": "kebumian",
        "url_name": "utilitas:cek_gempa",
        "desc": "Lihat sesar aktif terdekat, perkiraan guncangan, dan riwayat gempa di sekitar lokasi Anda.",
        "seo_judul": "Cek Risiko Gempa di Lokasi Saya – Sesar Aktif Terdekat & Riwayat Gempa",
        "seo_desc": "Cek gratis sesar aktif terdekat, perkiraan guncangan (skala MMI), zona megathrust, dan riwayat gempa "
                    "merusak di sekitar lokasi Anda. Data PuSGeN 2024 dan katalog Stasiun Geofisika Jayapura BMKG.",
        "seo_kata": "cek risiko gempa, sesar aktif terdekat, rawan gempa, peta sesar papua, gempa jayapura, "
                    "potensi gempa di lokasi saya, zona megathrust",
    },
}
TEKS_BEBAS = {"rentang": 200, "target_lain": 6, "warna": 7}     # opsi isian bebas (dipotong panjangnya)
TOOLS = {
    "kompres-pdf": {
        "seo_judul": "Compress PDF Gratis – Kompres & Perkecil Ukuran PDF Online",
        "seo_desc": "Kompres PDF gratis tanpa daftar dan tanpa watermark. Perkecil ukuran berkas PDF untuk email, unggah SIASN, atau WhatsApp, dengan tiga tingkat kompresi.",
        "seo_kata": "compress pdf, kompres pdf, perkecil ukuran pdf, kecilkan pdf, compress pdf gratis, kompres pdf online",
        "judul": "Compress PDF", "ikon": "kompres", "warna": "#dc2626", "fungsi": tools.kompres,
        "desc": "Perkecil ukuran berkas PDF dengan tetap menjaga keterbacaan.",
        "terima": PDF, "multi": False, "grup": "pdf",
    },
    "word-ke-pdf": {
        "seo_judul": "Word to PDF Gratis – Ubah DOCX ke PDF Online",
        "seo_desc": "Ubah dokumen Word (DOCX, DOC), ODT, atau RTF menjadi PDF secara gratis, tanpa daftar dan tanpa watermark. Tata letak dokumen tetap terjaga.",
        "seo_kata": "word to pdf, docx ke pdf, ubah word ke pdf, convert word to pdf gratis, doc to pdf",
        "judul": "Word to PDF", "ikon": "word", "warna": "#1d4ed8", "fungsi": tools.word_ke_pdf,
        "desc": "Ubah dokumen Word (.docx, .doc), .odt, atau .rtf menjadi PDF.",
        "terima": {"ext": (".docx", ".doc", ".odt", ".rtf"), "label": "DOCX, DOC, ODT, RTF"}, "multi": False,
        "butuh": "Word", "grup": "pdf",
    },
    "excel-ke-pdf": {
        "seo_judul": "Excel to PDF Gratis – Ubah XLSX ke PDF Online",
        "seo_desc": "Ubah lembar kerja Excel (XLSX, XLS) atau ODS menjadi PDF secara gratis, tanpa daftar dan tanpa watermark. Bisa satu halaman per sheet agar tabel lebar tidak terpotong.",
        "seo_kata": "excel to pdf, xlsx ke pdf, ubah excel ke pdf, convert excel to pdf gratis, xls to pdf",
        "judul": "Excel to PDF", "ikon": "excel", "warna": "#15803d", "fungsi": tools.excel_ke_pdf,
        "desc": "Ubah lembar kerja Excel (.xlsx, .xls) atau .ods menjadi PDF.",
        "terima": {"ext": (".xlsx", ".xls", ".ods"), "label": "XLSX, XLS, ODS"}, "multi": False,
        "butuh": "Excel", "grup": "pdf",
    },
    "ppt-ke-pdf": {
        "seo_judul": "PowerPoint to PDF Gratis – Ubah PPTX ke PDF Online",
        "seo_desc": "Ubah presentasi PowerPoint (PPTX, PPT) atau ODP menjadi PDF secara gratis, tanpa daftar dan tanpa watermark. Satu slide menjadi satu halaman.",
        "seo_kata": "ppt to pdf, pptx ke pdf, powerpoint to pdf, ubah ppt ke pdf gratis, convert pptx to pdf",
        "judul": "PowerPoint to PDF", "ikon": "ppt", "warna": "#c2410c", "fungsi": tools.ppt_ke_pdf,
        "desc": "Ubah presentasi PowerPoint (.pptx, .ppt) atau .odp menjadi PDF, satu slide per halaman.",
        "terima": {"ext": (".pptx", ".ppt", ".odp"), "label": "PPTX, PPT, ODP"}, "multi": False,
        "butuh": "PowerPoint", "grup": "pdf",
    },
    "gabung-pdf": {
        "seo_judul": "Combine PDF Gratis – Gabungkan Beberapa PDF Jadi Satu",
        "seo_desc": "Gabungkan hingga 30 berkas PDF menjadi satu secara gratis. Atur urutan berkas sebelum digabung, tanpa daftar dan tanpa watermark.",
        "seo_kata": "combine pdf, gabung pdf, merge pdf, menggabungkan pdf, satukan pdf gratis",
        "judul": "Combine PDF", "ikon": "gabung", "warna": "#7c3aed", "fungsi": tools.gabung,
        "desc": "Gabungkan beberapa PDF menjadi satu berkas dengan urutan yang Anda tentukan.",
        "terima": PDF, "multi": True, "min": 2, "max": 30, "grup": "pdf",
    },
    "gambar-ke-pdf": {
        "seo_judul": "JPG/PNG to PDF Gratis – Ubah Foto & Gambar ke PDF",
        "seo_desc": "Ubah foto atau hasil pindaian JPG dan PNG menjadi satu berkas PDF secara gratis. Ukuran A4 atau sesuai gambar, orientasi otomatis, tanpa watermark.",
        "seo_kata": "jpg to pdf, png to pdf, foto ke pdf, gambar ke pdf, ubah jpg ke pdf gratis",
        "judul": "JPG/PNG to PDF", "ikon": "gambar", "warna": "#d97706", "fungsi": tools.gambar_ke_pdf,
        "desc": "Ubah foto atau hasil pindaian JPG/PNG menjadi satu PDF, satu gambar per halaman.",
        "terima": {"ext": (".jpg", ".jpeg", ".png"), "label": "JPG, PNG"}, "multi": True, "min": 1, "max": 60, "grup": "pdf",
    },
    "pisah-pdf": {
        "seo_judul": "Split PDF Gratis – Pisahkan Halaman PDF Online",
        "seo_desc": "Pisahkan setiap halaman PDF atau ambil rentang halaman tertentu secara gratis, tanpa daftar dan tanpa watermark.",
        "seo_kata": "split pdf, pisah pdf, memisahkan halaman pdf, ambil halaman pdf, potong pdf gratis",
        "judul": "Split PDF", "ikon": "pisah", "warna": "#059669", "fungsi": tools.pisah,
        "desc": "Pisahkan setiap halaman, atau ambil rentang halaman tertentu dari PDF.",
        "terima": PDF, "multi": False, "grup": "pdf",
    },
    "pdf-ke-jpg": {
        "seo_judul": "PDF to JPG Gratis – Ubah Halaman PDF Menjadi Gambar JPG",
        "seo_desc": "Ubah setiap halaman PDF menjadi gambar JPG berkualitas tinggi secara gratis, tanpa daftar dan tanpa watermark. Pilih resolusi 72, 150, atau 300 dpi dan rentang halaman.",
        "seo_kata": "pdf to jpg, pdf ke jpg, ubah pdf ke gambar, convert pdf to jpg gratis, pdf ke foto",
        "judul": "PDF to JPG", "ikon": "pdfjpg", "warna": "#0891b2", "fungsi": tools.pdf_ke_jpg,
        "desc": "Ubah halaman PDF menjadi gambar JPG untuk dibagikan atau disisipkan ke dokumen lain.",
        "terima": PDF, "multi": False, "grup": "pdf",
    },
    "pdf-ke-word": {
        "seo_judul": "PDF to Word Gratis – Ubah PDF ke DOCX yang Bisa Diedit",
        "seo_desc": "Ubah PDF menjadi dokumen Word (DOCX) yang bisa diedit secara gratis. Teks, tabel, dan gambar dipertahankan, tanpa daftar dan tanpa watermark.",
        "seo_kata": "pdf to word, pdf ke word, convert pdf to docx, ubah pdf ke word gratis, pdf ke docx",
        "judul": "PDF to Word", "ikon": "pdfword", "warna": "#2563eb", "fungsi": tools.pdf_ke_word,
        "desc": "Ubah PDF menjadi dokumen Word (.docx) yang bisa diedit.",
        "terima": PDF, "multi": False, "grup": "pdf",
    },
    "kompres-foto": {
        "seo_judul": "Kompres Foto Gratis – Perkecil JPG/PNG ke 100 KB, 200 KB, 500 KB",
        "seo_desc": "Kompres foto JPG, PNG, atau WebP ke ukuran target (misalnya maks 100 KB atau 200 KB) untuk syarat unggah CPNS, SIASN, beasiswa, atau pendaftaran sekolah. Gratis, tanpa daftar, tanpa watermark.",
        "seo_kata": "kompres foto, kompres foto 100kb, kompres foto 200kb, perkecil ukuran foto, compress jpg, kompres gambar online, kecilkan foto cpns",
        "judul": "Kompres Foto", "ikon": "foto", "warna": "#db2777", "fungsi": tools.kompres_foto,
        "desc": "Perkecil foto JPG/PNG ke ukuran target, misalnya maks 100 KB atau 200 KB untuk syarat unggah.",
        "terima": {"ext": (".jpg", ".jpeg", ".png", ".webp"), "label": "JPG, PNG, WebP"}, "multi": True,
        "min": 1, "max": 30, "grup": "gambar",
    },
    "hapus-latar": {
        "seo_judul": "Hapus & Ganti Latar Foto Gratis – Background Merah, Biru, Transparan",
        "seo_desc": "Hapus latar belakang foto otomatis dengan AI, gratis tanpa daftar dan tanpa watermark. Ganti dengan warna pas foto merah, biru, putih, gambar sendiri, latar buram, atau PNG transparan.",
        "seo_kata": "hapus background foto, remove background, ganti background foto merah, background biru pas foto, foto transparan, hapus latar foto gratis",
        "judul": "Hapus & Ganti Latar", "ikon": "latar", "warna": "#7c3aed", "fungsi": tools.hapus_latar,
        "desc": "Hapus latar foto otomatis, lalu ganti dengan warna pas foto, gambar lain, latar buram, atau transparan.",
        "terima": {"ext": (".jpg", ".jpeg", ".png", ".webp"), "label": "JPG, PNG, WebP"}, "multi": False,
        "ekstra": {"latar": {"ext": (".jpg", ".jpeg", ".png", ".webp"), "label": "JPG, PNG, WebP"}},
        "butuh": "model_latar", "grup": "gambar",
    },
}

# Opsi formulir yang boleh diteruskan ke mesin konversi (nilai lain diabaikan).
OPSI = {
    "tingkat": ("rendah", "sedang", "tinggi"),
    "kualitas": ("rendah", "sedang", "tinggi"),
    "satu_halaman": ("0", "1"),
    "target": tools.TARGET_KB + ("lain",),
    "sisi": tuple(tools.SISI_MAKS),
    "mode_latar": ("transparan", "warna", "gambar", "blur"),
    "blur": ("ringan", "sedang", "kuat"),
    "mode": ("halaman", "rentang"),
    "satu": ("0", "1"),
    "ukuran": ("a4", "asli"),
    "orientasi": ("auto", "potret", "lanskap"),
    "margin": ("tanpa", "kecil", "besar"),
}


def tersedia(tool):
    butuh = TOOLS[tool].get("butuh")
    if butuh == "model_latar":
        from . import latar
        return latar.tersedia()
    return not butuh or tools.lo_tersedia(butuh)


def root():
    return Path(settings.PRIVATE_MEDIA_ROOT) / "utilitas"


def job_dir(job_id):
    if not (len(job_id) == 32 and all(c in "0123456789abcdef" for c in job_id)):
        return None
    return root() / job_id


def status(job_id):
    d = job_dir(job_id)
    try:
        return json.loads((d / "status.json").read_text()) if d else {}
    except (OSError, ValueError):
        return {}


def set_status(job_id, **fields):
    d = job_dir(job_id)
    st = status(job_id)
    st.update(fields)
    tmp = d / "status.json.tmp"
    tmp.write_text(json.dumps(st, ensure_ascii=False))
    tmp.replace(d / "status.json")
    return st


def bersihkan(umur_menit=SIMPAN_MENIT):
    """Hapus pekerjaan yang lebih tua dari umur_menit. Dipanggil tiap ada unggahan baru dan setelah proses."""
    r = root()
    if not r.is_dir():
        return 0
    batas = time.time() - umur_menit * 60
    n = 0
    for d in r.iterdir():
        try:
            if d.is_dir() and d.stat().st_mtime < batas:
                shutil.rmtree(d, ignore_errors=True)
                n += 1
        except OSError:
            pass
    return n


def antrean_penuh():
    r = root()
    if not r.is_dir():
        return False
    aktif = 0
    for d in r.iterdir():
        try:
            st = json.loads((d / "status.json").read_text())
        except (OSError, ValueError):
            continue
        aktif += st.get("state") in ("antre", "proses")
    return aktif >= MAX_ANTREAN


def _cek_isi(path, ext):
    """Periksa tanda tangan berkas agar ekstensi palsu ditolak lebih awal."""
    with open(path, "rb") as f:
        head = f.read(1024)
    if ext == ".pdf":
        return b"%PDF-" in head
    if ext in (".docx", ".odt", ".xlsx", ".ods", ".pptx", ".odp"):
        return head.startswith(b"PK\x03\x04")
    if ext in (".doc", ".xls", ".ppt"):
        return head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    if ext == ".rtf":
        return head.lstrip().startswith(b"{\\rtf")
    if ext in (".jpg", ".jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    return False


def validasi_ekstra(tool, ekstra):
    """Berkas tambahan opsional (mis. gambar latar baru): pesan kesalahan atau None."""
    for nama, up in (ekstra or {}).items():
        aturan = TOOLS[tool].get("ekstra", {}).get(nama)
        if up is None or aturan is None:
            continue
        ext = Path(up.name).suffix.lower()
        if ext not in aturan["ext"]:
            return f"{up.name}: format tidak didukung (hanya {aturan['label']})."
        if up.size > MAX_BERKAS_MB * 1048576:
            return f"{up.name}: lebih dari {MAX_BERKAS_MB} MB."
    return None


def validasi(tool, uploads):
    """Kembalikan pesan kesalahan (str) atau None."""
    spec = TOOLS[tool]
    if not uploads:
        return "Pilih berkas terlebih dahulu."
    lo, hi = (spec.get("min", 1), spec.get("max", 1)) if spec["multi"] else (1, 1)
    if len(uploads) < lo:
        return f"Pilih minimal {lo} berkas."
    if len(uploads) > hi:
        return f"Maksimal {hi} berkas." if hi > 1 else "Pilih satu berkas saja."
    total = 0
    for up in uploads:
        ext = Path(up.name).suffix.lower()
        if ext not in spec["terima"]["ext"]:
            return f"{up.name}: format tidak didukung (hanya {spec['terima']['label']})."
        if up.size > MAX_BERKAS_MB * 1048576:
            return f"{up.name}: lebih dari {MAX_BERKAS_MB} MB."
        total += up.size
    if total > MAX_TOTAL_MB * 1048576:
        return f"Total ukuran berkas lebih dari {MAX_TOTAL_MB} MB."
    return None


def buat(tool, uploads, opts, ekstra=None):
    """Simpan unggahan ke direktori pekerjaan baru; kembalikan job_id (atau melempar ValueError).
    ekstra: {nama: berkas} tambahan yang perannya berbeda (mis. 'latar' untuk Hapus Latar)."""
    bersihkan()
    job_id = secrets.token_hex(16)
    d = root() / job_id
    (d / "masuk").mkdir(parents=True)
    (d / "keluar").mkdir()
    nama = []
    for i, up in enumerate(uploads, 1):
        ext = Path(up.name).suffix.lower()
        stem = get_valid_filename(Path(up.name).stem)[:80] or "berkas"
        p = d / "masuk" / f"{i:03d}_{stem}{ext}"
        with open(p, "wb") as f:
            for chunk in up.chunks():
                f.write(chunk)
        if not _cek_isi(p, ext):
            shutil.rmtree(d, ignore_errors=True)
            raise ValueError(f"{up.name}: isi berkas tidak sesuai dengan formatnya ({ext}).")
        nama.append(p.name)
    simpan_ekstra = {}
    for kunci, up in (ekstra or {}).items():
        if up is None or kunci not in TOOLS[tool].get("ekstra", {}):
            continue
        ext = Path(up.name).suffix.lower()
        (d / "ekstra").mkdir(exist_ok=True)
        p = d / "ekstra" / f"{kunci}{ext}"
        with open(p, "wb") as f:
            for chunk in up.chunks():
                f.write(chunk)
        if not _cek_isi(p, ext):
            shutil.rmtree(d, ignore_errors=True)
            raise ValueError(f"{up.name}: isi berkas tidak sesuai dengan formatnya ({ext}).")
        simpan_ekstra[kunci] = p.name
    opts = {k: (str(v)[:TEKS_BEBAS[k]] if k in TEKS_BEBAS else v) for k, v in opts.items()
            if (k in OPSI and v in OPSI[k]) or k in TEKS_BEBAS}
    (d / "status.json").write_text(json.dumps({
        "tool": tool, "state": "antre", "opts": opts, "masuk": nama, "ekstra": simpan_ekstra,
        "dibuat": time.time(),
    }, ensure_ascii=False))
    return job_id


def _nama_asli(p):
    """'001_laporan.pdf' → Path dengan nama 'laporan.pdf' (salin ke sub-direktori agar nama hasil rapi)."""
    return p.name.split("_", 1)[1] if "_" in p.name else p.name


def run(job_id):
    d = job_dir(job_id)
    st = status(job_id)
    if not d or not st or st.get("state") != "antre":
        return None
    set_status(job_id, state="proses", mulai=time.time())
    try:
        masuk = []
        rapi = d / "rapi"
        rapi.mkdir(exist_ok=True)
        for i, n in enumerate(st["masuk"]):
            src = d / "masuk" / n
            sub = rapi / f"{i:03d}"
            sub.mkdir(exist_ok=True)
            dst = sub / _nama_asli(src)
            src.replace(dst)
            masuk.append(dst)
        opts = dict(st.get("opts", {}))
        opts["_ekstra"] = {k: d / "ekstra" / v for k, v in (st.get("ekstra") or {}).items()}
        out, info = TOOLS[st["tool"]]["fungsi"](masuk, opts, d / "keluar")
        set_status(job_id, state="siap", hasil=out.name, ukuran=out.stat().st_size, info=info, selesai=time.time())
    except tools.GagalKonversi as exc:
        set_status(job_id, state="gagal", error=str(exc), selesai=time.time())
    except Exception as exc:                                # noqa: BLE001
        set_status(job_id, state="gagal", error=f"Terjadi kesalahan saat memproses ({type(exc).__name__}).",
                   selesai=time.time())
        raise
    finally:
        shutil.rmtree(d / "rapi", ignore_errors=True)
        shutil.rmtree(d / "masuk", ignore_errors=True)
        shutil.rmtree(d / "ekstra", ignore_errors=True)
        shutil.rmtree(d / "lo-out", ignore_errors=True)
        shutil.rmtree(d / "lo-profil", ignore_errors=True)
    return job_id


def hasil_path(job_id):
    st = status(job_id)
    if st.get("state") != "siap" or not st.get("hasil"):
        return None
    p = job_dir(job_id) / "keluar" / st["hasil"]
    return p if p.is_file() else None


def hapus(job_id):
    d = job_dir(job_id)
    if d and d.is_dir():
        shutil.rmtree(d, ignore_errors=True)
