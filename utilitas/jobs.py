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

from . import tools, tools_pdf

SIMPAN_MENIT = 60
MAX_BERKAS_MB = 50
MAX_TOTAL_MB = 90
MAX_ANTREAN = 20                 # pekerjaan menunggu/berjalan di seluruh server
BATAS_PER_JAM = 40               # pekerjaan per IP per jam

PDF = {"ext": (".pdf",), "label": "PDF"}
HEIF_MEREK = (b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"hevm", b"hevs", b"mif1", b"msf1")
GRUP = {"atur": "Atur PDF", "optimalkan": "Optimalkan PDF", "ke_pdf": "Konversi ke PDF",
        "dari_pdf": "Konversi dari PDF", "edit": "Edit PDF", "keamanan": "Keamanan PDF",
        "gambar": "Gambar", "kebumian": "Kebumian", "astronomi": "Astronomi", "belajar": "Belajar"}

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
    "skd": {
        "judul": "Tryout SKD (CAT BKN)", "ikon": "skd", "warna": "#2455ab", "grup": "belajar",
        "url_name": "skd", "desc": "30 paket tryout bersama untuk CPNS dan Sekolah Kedinasan dengan bank soal TWK, TIU, dan TKP.",
        "seo_judul": "Tryout SKD CPNS & Sekolah Kedinasan Gratis – 30 Paket CAT BKN + Pembahasan",
        "seo_desc": "Tryout SKD CAT BKN online gratis: 30 paket 110 soal (30 TWK, 35 TIU termasuk figural, 45 TKP), timer 100 menit, nilai dan status passing grade TWK 65, TIU 80, TKP 166, kunci, pembahasan, dan PDF.",
        "seo_kata": "tryout SKD, tryout SKD gratis, tryout CPNS, simulasi CAT BKN, soal TWK, soal TIU, soal TKP, TIU figural, passing grade SKD, sekolah kedinasan, tryout kedinasan",
    },
    "skb": {
        "judul": "Latihan Seleksi Kompetensi Bidang (SKB)", "ikon": "skb", "warna": "#743cac", "grup": "belajar",
        "url_name": "skb", "desc": "30 paket tryout Matematika, Fisika, dan Bahasa Inggris dengan pembahasan.",
        "seo_judul": "Latihan Soal SKB Gratis – Matematika, Fisika, Bahasa Inggris (30 Paket + Pembahasan)",
        "seo_desc": "Latihan SKB dan tes akademik sekolah kedinasan gratis: 30 paket 100 soal Matematika, Fisika, dan Bahasa Inggris dengan soal bergambar (bangun ruang, grafik, rangkaian listrik), timer 90 menit, dan pembahasan PDF.",
        "seo_kata": "latihan SKB, soal SKB, tes akademik kedinasan, soal matematika kedinasan, soal fisika, soal bahasa Inggris, tryout SKB, STMKG",
    },
    "psikotes": {
        "judul": "Latihan Psikotes & Tes Kepribadian", "ikon": "psikotes", "warna": "#0f766e", "grup": "belajar",
        "url_name": "psikotes",
        "desc": "Tes kepribadian Big Five, simulasi Kraepelin/Pauli, deret angka dan huruf, serta tes ketelitian.",
        "seo_judul": "Latihan Psikotes Online Gratis – Tes Kraepelin, Deret Angka & Tes Kepribadian",
        "seo_desc": "Latihan psikotes gratis untuk CPNS, sekolah kedinasan, dan kerja: simulasi tes Kraepelin/Pauli dengan "
                    "grafik, deret angka dan huruf, tes ketelitian, serta tes kepribadian Big Five dengan profil diri.",
        "seo_kata": "latihan psikotes, psikotes online, tes kraepelin, tes pauli, tes koran, deret angka, tes ketelitian, "
                    "tes kepribadian, big five, psikotes cpns, psikotes sekolah kedinasan",
    },
    "ielts": {
        "judul": "IELTS Practice", "ikon": "ielts", "warna": "#be123c", "grup": "belajar",
        "url_name": "ielts:index",
        "desc": "Simulasi IELTS Academic lengkap: Listening dengan audio, Reading, Writing, Speaking, kunci dan pembahasan.",
        "seo_judul": "IELTS Practice Test Gratis – Listening, Reading, Writing, Speaking + Kunci Jawaban",
        "seo_desc": "Latihan IELTS Academic gratis tanpa daftar: simulasi lengkap Listening dengan audio, Reading, Writing, "
                    "dan Speaking, timer seperti ujian asli, perkiraan band, kunci jawaban, dan pembahasan setiap soal.",
        "seo_kata": "ielts practice test, latihan ielts gratis, ielts listening practice, ielts reading practice, "
                    "ielts writing task 1, ielts speaking, simulasi ielts, kunci jawaban ielts",
    },
    "ukom": {
        "judul": "Latihan Uji Kompetensi JF MKG", "ikon": "ukom", "warna": "#0f766e", "grup": "belajar",
        "url_name": "ukom:index",
        "desc": "Simulasi CAT uji kompetensi kenaikan jenjang JF di bidang MKG: 100 soal teknis, manajerial, dan "
                "sosial kultural dengan nilai berbobot, kunci, dan pembahasan.",
        "seo_judul": "Latihan Uji Kompetensi Kenaikan Jenjang JF MKG BMKG – Soal, Kunci & Pembahasan",
        "seo_desc": "Simulasi gratis uji kompetensi kenaikan jenjang Analis Geofisika, Analis Meteorologi dan "
                    "Klimatologi, Pengelola Instrumentasi MKG, dan Pranata MKG: 100 soal per paket, 120 menit, "
                    "nilai berbobot, kunci jawaban, dan pembahasan.",
        "seo_kata": "uji kompetensi jabatan fungsional, ukom kenaikan jenjang, soal uji kompetensi bmkg, "
                    "analis geofisika, analis meteorologi dan klimatologi, pengelola instrumentasi mkg, pranata mkg, "
                    "pengamat meteorologi dan geofisika",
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
TEKS_BEBAS = {"rentang": 200, "target_lain": 6, "warna": 7,    # opsi isian bebas (dipotong panjangnya)
              "sandi": 128, "teks": 80, "kata": 2000, "mulai": 6}
RAHASIA = ("sandi",)            # dihapus dari status.json begitu pekerjaan mulai diproses
TOOLS = {
    "kompres-pdf": {
        "seo_judul": "Compress PDF Gratis – Kompres & Perkecil Ukuran PDF Online (Free)",
        "seo_desc": "Kompres PDF gratis tanpa daftar dan tanpa watermark. Perkecil ukuran berkas PDF untuk email, unggah SIASN, atau WhatsApp. Free online PDF compressor: reduce PDF file size, no sign-up.",
        "seo_kata": "compress pdf, kompres pdf, perkecil ukuran pdf, kecilkan pdf, compress pdf gratis, kompres pdf online, "
                    "kompres pdf 1mb, kompres pdf 500kb, free pdf compressor, reduce pdf size, compress pdf online free, "
                    "make pdf smaller, shrink pdf",
        "faq": [
            ("Bagaimana cara memperkecil PDF agar di bawah 1 MB atau 500 KB?",
             "Pilih tingkat kompresi Kuat. Tingkat ini menurunkan resolusi gambar di dalam PDF sehingga ukurannya "
             "turun paling banyak; teks tetap tajam. Hasil terbaik untuk PDF berisi foto atau hasil pindaian."),
        ],
        "en": {
            "judul": "Compress PDF online for free",
            "isi": "Reduce the file size of a PDF for email, WhatsApp, or online application forms. Choose one of "
                   "three compression levels; text stays sharp while embedded images are optimized. Free, no sign-up, "
                   "no watermark, and files are deleted automatically after one hour.",
            "langkah": ["Choose or drop a PDF file into the upload box.", "Pick a compression level.",
                        "Click Compress PDF and download the smaller file."],
            "faq": [
                ("Is this PDF compressor free?", "Yes. It is completely free, with no account, no daily limit, and no watermark."),
                ("How do I make a PDF smaller than 1 MB?", "Choose the strong compression level. It lowers the resolution "
                 "of images inside the PDF, which gives the largest reduction for scanned documents and photo-heavy files."),
                ("Are my files safe?", "Files are processed on the BMKG Jayapura Geophysics Station server, are not sent "
                 "to third parties, can only be downloaded from your browser, and are deleted automatically after one hour."),
            ],
        },
        "judul": "Compress PDF", "ikon": "kompres", "warna": "#dc2626", "fungsi": tools.kompres,
        "desc": "Perkecil ukuran berkas PDF dengan tetap menjaga keterbacaan.",
        "terima": PDF, "multi": False, "grup": "optimalkan", "opsi": True,
    },
    "word-ke-pdf": {
        "seo_judul": "Word to PDF Gratis – Ubah DOCX ke PDF Online",
        "seo_desc": "Ubah dokumen Word (DOCX, DOC), ODT, atau RTF menjadi PDF secara gratis, tanpa daftar dan tanpa watermark. Tata letak dokumen tetap terjaga.",
        "seo_kata": "word to pdf, docx ke pdf, ubah word ke pdf, convert word to pdf gratis, doc to pdf",
        "judul": "Word to PDF", "ikon": "word", "warna": "#1d4ed8", "fungsi": tools.word_ke_pdf,
        "desc": "Ubah dokumen Word (.docx, .doc), .odt, atau .rtf menjadi PDF.",
        "terima": {"ext": (".docx", ".doc", ".odt", ".rtf"), "label": "DOCX, DOC, ODT, RTF"}, "multi": False,
        "butuh": "Word", "grup": "ke_pdf",
    },
    "excel-ke-pdf": {
        "seo_judul": "Excel to PDF Gratis – Ubah XLSX ke PDF Online",
        "seo_desc": "Ubah lembar kerja Excel (XLSX, XLS) atau ODS menjadi PDF secara gratis, tanpa daftar dan tanpa watermark. Bisa satu halaman per sheet agar tabel lebar tidak terpotong.",
        "seo_kata": "excel to pdf, xlsx ke pdf, ubah excel ke pdf, convert excel to pdf gratis, xls to pdf",
        "judul": "Excel to PDF", "ikon": "excel", "warna": "#15803d", "fungsi": tools.excel_ke_pdf,
        "desc": "Ubah lembar kerja Excel (.xlsx, .xls) atau .ods menjadi PDF.",
        "terima": {"ext": (".xlsx", ".xls", ".ods"), "label": "XLSX, XLS, ODS"}, "multi": False,
        "butuh": "Excel", "grup": "ke_pdf", "opsi": True,
    },
    "ppt-ke-pdf": {
        "seo_judul": "PowerPoint to PDF Gratis – Ubah PPTX ke PDF Online",
        "seo_desc": "Ubah presentasi PowerPoint (PPTX, PPT) atau ODP menjadi PDF secara gratis, tanpa daftar dan tanpa watermark. Satu slide menjadi satu halaman.",
        "seo_kata": "ppt to pdf, pptx ke pdf, powerpoint to pdf, ubah ppt ke pdf gratis, convert pptx to pdf",
        "judul": "PowerPoint to PDF", "ikon": "ppt", "warna": "#c2410c", "fungsi": tools.ppt_ke_pdf,
        "desc": "Ubah presentasi PowerPoint (.pptx, .ppt) atau .odp menjadi PDF, satu slide per halaman.",
        "terima": {"ext": (".pptx", ".ppt", ".odp"), "label": "PPTX, PPT, ODP"}, "multi": False,
        "butuh": "PowerPoint", "grup": "ke_pdf",
    },
    "gabung-pdf": {
        "seo_judul": "Combine PDF Gratis – Gabungkan Beberapa PDF Jadi Satu",
        "seo_desc": "Gabungkan hingga 30 berkas PDF menjadi satu secara gratis. Atur urutan berkas sebelum digabung, tanpa daftar dan tanpa watermark.",
        "seo_kata": "combine pdf, gabung pdf, merge pdf, menggabungkan pdf, satukan pdf gratis",
        "judul": "Combine PDF", "ikon": "gabung", "warna": "#7c3aed", "fungsi": tools.gabung,
        "desc": "Gabungkan beberapa PDF menjadi satu berkas dengan urutan yang Anda tentukan.",
        "terima": PDF, "multi": True, "min": 2, "max": 30, "grup": "atur",
    },
    "gambar-ke-pdf": {
        "seo_judul": "JPG/PNG to PDF Gratis – Ubah Foto & Gambar ke PDF",
        "seo_desc": "Ubah foto atau hasil pindaian JPG dan PNG menjadi satu berkas PDF secara gratis. Ukuran A4 atau sesuai gambar, orientasi otomatis, tanpa watermark.",
        "seo_kata": "jpg to pdf, png to pdf, foto ke pdf, gambar ke pdf, ubah jpg ke pdf gratis",
        "judul": "JPG/PNG to PDF", "ikon": "gambar", "warna": "#d97706", "fungsi": tools.gambar_ke_pdf,
        "desc": "Ubah foto atau hasil pindaian JPG/PNG menjadi satu PDF, satu gambar per halaman.",
        "terima": {"ext": (".jpg", ".jpeg", ".png"), "label": "JPG, PNG"}, "multi": True, "min": 1, "max": 60, "grup": "ke_pdf", "opsi": True,
    },
    "pisah-pdf": {
        "seo_judul": "Split PDF Gratis – Pisahkan Halaman PDF Online",
        "seo_desc": "Pisahkan setiap halaman PDF atau ambil rentang halaman tertentu secara gratis, tanpa daftar dan tanpa watermark.",
        "seo_kata": "split pdf, pisah pdf, memisahkan halaman pdf, ambil halaman pdf, potong pdf gratis",
        "judul": "Split PDF", "ikon": "pisah", "warna": "#059669", "fungsi": tools.pisah,
        "desc": "Pisahkan setiap halaman, atau ambil rentang halaman tertentu dari PDF.",
        "terima": PDF, "multi": False, "grup": "atur", "opsi": True,
    },
    "pdf-ke-jpg": {
        "seo_judul": "PDF to JPG Gratis – Ubah Halaman PDF Menjadi Gambar JPG",
        "seo_desc": "Ubah setiap halaman PDF menjadi gambar JPG berkualitas tinggi secara gratis, tanpa daftar dan tanpa watermark. Pilih resolusi 72, 150, atau 300 dpi dan rentang halaman.",
        "seo_kata": "pdf to jpg, pdf ke jpg, ubah pdf ke gambar, convert pdf to jpg gratis, pdf ke foto",
        "judul": "PDF to JPG", "ikon": "pdfjpg", "warna": "#0891b2", "fungsi": tools.pdf_ke_jpg,
        "desc": "Ubah halaman PDF menjadi gambar JPG untuk dibagikan atau disisipkan ke dokumen lain.",
        "terima": PDF, "multi": False, "grup": "dari_pdf", "opsi": True,
    },
    "pdf-ke-word": {
        "seo_judul": "PDF to Word Gratis – Ubah PDF ke DOCX yang Bisa Diedit",
        "seo_desc": "Ubah PDF menjadi dokumen Word (DOCX) yang bisa diedit secara gratis. Teks, tabel, dan gambar dipertahankan, tanpa daftar dan tanpa watermark.",
        "seo_kata": "pdf to word, pdf ke word, convert pdf to docx, ubah pdf ke word gratis, pdf ke docx",
        "judul": "PDF to Word", "ikon": "pdfword", "warna": "#2563eb", "fungsi": tools.pdf_ke_word,
        "desc": "Ubah PDF menjadi dokumen Word (.docx) yang bisa diedit.",
        "terima": PDF, "multi": False, "grup": "dari_pdf",
    },
    "kompres-foto": {
        "seo_judul": "Kompres Foto Gratis (Compress Photo) – JPG, PNG, HEIC ke 100 KB, 200 KB",
        "seo_desc": "Kompres foto JPG, PNG, WebP, atau HEIC iPhone ke ukuran target (maks 100 KB, 200 KB, 500 KB) untuk syarat unggah CPNS, SIASN, beasiswa, atau sekolah. Free online photo compressor, no sign-up, no watermark.",
        "seo_kata": "kompres foto, compress foto, kompres foto 100kb, kompres foto 200kb, kompres foto 300kb, perkecil ukuran foto, "
                    "kecilkan foto cpns, kompres gambar online, kompres foto iphone, heic ke jpg, compress photo, "
                    "compress image to 100kb, compress jpg, reduce image size, compress heic, heic to jpg, "
                    "free image compressor",
        "judul": "Kompres Foto", "ikon": "foto", "warna": "#db2777", "fungsi": tools.kompres_foto,
        "desc": "Perkecil foto JPG, PNG, atau HEIC iPhone ke ukuran target, misalnya maks 100 KB atau 200 KB untuk syarat unggah.",
        "terima": {"ext": (".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"), "label": "JPG, PNG, WebP, HEIC"}, "multi": True,
        "faq": [
            ("Bisakah mengompres foto HEIC dari iPhone?",
             "Bisa. Foto HEIC/HEIF dari iPhone atau iPad langsung diterima tanpa perlu diubah dulu; hasilnya berupa JPG "
             "yang bisa diunggah ke situs pendaftaran mana pun. Arah foto (potret/lanskap) mengikuti data kamera."),
            ("Bagaimana cara mengompres foto menjadi 100 KB atau 200 KB?",
             "Pilih target ukuran 100 KB atau 200 KB (atau isi angka sendiri), lalu klik Kompres Foto. Kualitas JPG "
             "tertinggi yang masih muat dalam target dipilih otomatis; bila belum cukup, dimensi foto dikecilkan sedikit."),
            ("Berapa banyak foto yang bisa dikompres sekaligus?",
             "Hingga 30 foto sekali proses. Bila lebih dari satu foto, hasilnya diunduh dalam satu berkas ZIP."),
        ],
        "en": {
            "judul": "Compress photos online for free",
            "isi": "Reduce JPG, PNG, WebP, and iPhone HEIC photos to a target file size such as 100 KB, 200 KB, or "
                   "500 KB for job, scholarship, or school application uploads. The highest JPG quality that fits the "
                   "target is chosen automatically. Free, no sign-up, no watermark, and photos are deleted "
                   "automatically after one hour.",
            "langkah": ["Choose or drop up to 30 photos (JPG, PNG, WebP, or HEIC).",
                        "Pick a target size (for example 100 KB or 200 KB) and an optional maximum dimension.",
                        "Click Kompres Foto and download the result: a JPG, or a ZIP for several photos."],
            "faq": [
                ("How do I compress a photo to 100 KB?", "Select the 100 KB target and click Kompres Foto. The tool "
                 "finds the best JPG quality under 100 KB and only reduces the dimensions if needed."),
                ("Can I compress HEIC photos from an iPhone?", "Yes. HEIC and HEIF photos are accepted directly and "
                 "converted to JPG, so there is no need to convert them first."),
                ("Is it free and are my photos safe?", "It is completely free. Photos are processed on the BMKG "
                 "Jayapura Geophysics Station server, are not shared with third parties, and are deleted after one hour."),
            ],
        },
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
        "butuh": "model_latar", "grup": "gambar", "opsi": True,
    },
    # --- Alat PDF tambahan (utilitas/tools_pdf.py) ---------------------------------------------------
    "atur-pdf": {
        "seo_judul": "Organize PDF Gratis – Urutkan Ulang & Hapus Halaman PDF Online",
        "seo_desc": "Susun ulang urutan halaman PDF atau hapus halaman yang tidak diperlukan secara gratis, tanpa daftar dan tanpa watermark.",
        "seo_kata": "organize pdf, atur halaman pdf, urutkan halaman pdf, hapus halaman pdf, susun ulang pdf",
        "judul": "Organize PDF", "ikon": "atur", "warna": "#9333ea", "fungsi": tools_pdf.atur,
        "desc": "Urutkan ulang halaman PDF atau hapus halaman yang tidak diperlukan.",
        "terima": PDF, "multi": False, "grup": "atur", "opsi": True,
    },
    "putar-pdf": {
        "seo_judul": "Rotate PDF Gratis – Putar Halaman PDF Online",
        "seo_desc": "Putar semua atau sebagian halaman PDF 90° atau 180° secara gratis, misalnya hasil pindaian yang terbalik. Tanpa daftar dan tanpa watermark.",
        "seo_kata": "rotate pdf, putar pdf, memutar halaman pdf, pdf terbalik, rotate pdf gratis",
        "judul": "Rotate PDF", "ikon": "putar", "warna": "#0d9488", "fungsi": tools_pdf.putar,
        "desc": "Putar semua halaman atau halaman tertentu 90° atau 180°.",
        "terima": PDF, "multi": False, "grup": "atur", "opsi": True,
    },
    "potong-pdf": {
        "seo_judul": "Crop PDF Gratis – Potong Tepi & Margin PDF Online",
        "seo_desc": "Potong tepi kosong halaman PDF secara otomatis atau sejumlah milimeter tiap sisi. Gratis, tanpa daftar dan tanpa watermark.",
        "seo_kata": "crop pdf, potong pdf, potong margin pdf, hapus tepi putih pdf, crop pdf gratis",
        "judul": "Crop PDF", "ikon": "potong", "warna": "#4f46e5", "fungsi": tools_pdf.potong,
        "desc": "Pangkas tepi kosong halaman otomatis, atau potong margin sekian milimeter.",
        "terima": PDF, "multi": False, "grup": "atur", "opsi": True,
    },
    "perbaiki-pdf": {
        "seo_judul": "Repair PDF Gratis – Perbaiki PDF Rusak yang Tidak Bisa Dibuka",
        "seo_desc": "Perbaiki berkas PDF yang rusak, terpotong saat diunduh, atau gagal dibuka. Struktur PDF dibangun ulang secara gratis tanpa daftar.",
        "seo_kata": "repair pdf, perbaiki pdf, pdf rusak, pdf tidak bisa dibuka, memperbaiki file pdf",
        "judul": "Repair PDF", "ikon": "perbaiki", "warna": "#ea580c", "fungsi": tools_pdf.perbaiki,
        "desc": "Perbaiki PDF rusak atau yang gagal dibuka dengan membangun ulang strukturnya.",
        "terima": PDF, "multi": False, "grup": "optimalkan",
    },
    "ocr-pdf": {
        "seo_judul": "OCR PDF Gratis – Ubah PDF Hasil Scan Jadi Teks yang Bisa Dicari",
        "seo_desc": "Kenali teks pada PDF hasil pindaian (scan) dalam bahasa Indonesia dan Inggris, sehingga bisa dicari, dipilih, dan disalin. Gratis, tanpa daftar dan tanpa watermark.",
        "seo_kata": "ocr pdf, pdf scan ke teks, ocr bahasa indonesia, pdf bisa dicari, searchable pdf gratis",
        "judul": "OCR PDF", "ikon": "ocr", "warna": "#0f766e", "fungsi": tools_pdf.ocr,
        "desc": "Kenali teks di PDF hasil pindaian agar bisa dicari, dipilih, dan disalin.",
        "terima": PDF, "multi": False, "grup": "optimalkan", "opsi": True, "butuh": "ocr",
    },
    "pdf-ke-excel": {
        "seo_judul": "PDF to Excel Gratis – Ubah Tabel PDF ke XLSX Online",
        "seo_desc": "Ambil tabel dari PDF menjadi lembar kerja Excel (XLSX) yang bisa diolah, satu sheet per tabel. Gratis, tanpa daftar dan tanpa watermark.",
        "seo_kata": "pdf to excel, pdf ke excel, convert pdf to xlsx, tabel pdf ke excel, ubah pdf ke excel gratis",
        "judul": "PDF to Excel", "ikon": "pdfexcel", "warna": "#16a34a", "fungsi": tools_pdf.pdf_ke_excel,
        "desc": "Ambil tabel dari PDF menjadi lembar kerja Excel (.xlsx), satu sheet per tabel.",
        "terima": PDF, "multi": False, "grup": "dari_pdf",
    },
    "pdf-ke-ppt": {
        "seo_judul": "PDF to PowerPoint Gratis – Ubah PDF ke PPTX Online",
        "seo_desc": "Ubah PDF menjadi presentasi PowerPoint (PPTX), satu halaman per slide dengan teks yang bisa diedit. Gratis, tanpa daftar dan tanpa watermark.",
        "seo_kata": "pdf to ppt, pdf ke powerpoint, convert pdf to pptx, ubah pdf ke ppt gratis",
        "judul": "PDF to PowerPoint", "ikon": "pdfppt", "warna": "#dc4c1e", "fungsi": tools_pdf.pdf_ke_ppt,
        "desc": "Ubah PDF menjadi presentasi PowerPoint (.pptx), satu halaman per slide.",
        "terima": PDF, "multi": False, "grup": "dari_pdf", "butuh": "PowerPoint",
    },
    "pdf-ke-pdfa": {
        "seo_judul": "PDF to PDF/A Gratis – Ubah PDF ke Format Arsip PDF/A",
        "seo_desc": "Ubah PDF menjadi PDF/A-2b, format arsip jangka panjang yang sering disyaratkan untuk unggah dokumen resmi dan e-arsip. Gratis, tanpa daftar.",
        "seo_kata": "pdf to pdf/a, pdf ke pdfa, convert pdf a, pdf arsip, pdf/a-2b gratis",
        "judul": "PDF to PDF/A", "ikon": "pdfa", "warna": "#475569", "fungsi": tools_pdf.pdf_ke_pdfa,
        "desc": "Ubah PDF ke PDF/A-2b, format arsip jangka panjang untuk dokumen resmi.",
        "terima": PDF, "multi": False, "grup": "dari_pdf", "butuh": "pdfa",
    },
    "nomor-halaman": {
        "seo_judul": "Add Page Numbers Gratis – Tambah Nomor Halaman ke PDF",
        "seo_desc": "Tambahkan nomor halaman ke PDF secara gratis: pilih posisi, format (1, 1 / 10, Halaman 1 dari 10), nomor awal, dan lewati sampul. Tanpa daftar dan tanpa watermark.",
        "seo_kata": "page numbers pdf, nomor halaman pdf, tambah nomor halaman pdf, beri nomor pdf gratis",
        "judul": "Page Numbers", "ikon": "nomor", "warna": "#2563eb", "fungsi": tools_pdf.nomor_halaman,
        "desc": "Tambahkan nomor halaman: atur posisi, format, nomor awal, dan lewati sampul.",
        "terima": PDF, "multi": False, "grup": "edit", "opsi": True,
    },
    "watermark-pdf": {
        "seo_judul": "Watermark PDF Gratis – Tambah Tulisan Watermark ke PDF",
        "seo_desc": "Tambahkan watermark teks seperti RAHASIA, DRAF, atau SALINAN ke setiap halaman PDF. Atur warna, ukuran, transparansi, dan kemiringan. Gratis, tanpa daftar.",
        "seo_kata": "watermark pdf, tambah watermark pdf, tulisan rahasia pdf, cap draf pdf, watermark pdf gratis",
        "judul": "Watermark PDF", "ikon": "watermark", "warna": "#be185d", "fungsi": tools_pdf.watermark,
        "desc": "Tambahkan tulisan watermark seperti RAHASIA, DRAF, atau SALINAN ke setiap halaman.",
        "terima": PDF, "multi": False, "grup": "edit", "opsi": True,
        "wajib": {"teks": (1, "Isi teks watermark.")},
    },
    "sensor-pdf": {
        "seo_judul": "Redact PDF Gratis – Sensor & Hitamkan Data Pribadi di PDF",
        "seo_desc": "Sensor teks rahasia di PDF secara permanen: kata tertentu, NIK, NIP, email, dan nomor HP dihitamkan dan teksnya dihapus dari berkas. Gratis, tanpa daftar.",
        "seo_kata": "redact pdf, sensor pdf, hitamkan teks pdf, sembunyikan nik di pdf, hapus data pribadi pdf",
        "judul": "Redact PDF", "ikon": "sensor", "warna": "#9f1239", "fungsi": tools_pdf.sensor,
        "desc": "Hitamkan kata, NIK, NIP, email, atau nomor HP secara permanen sebelum PDF dibagikan.",
        "terima": PDF, "multi": False, "grup": "edit", "opsi": True,
    },
    "bandingkan-pdf": {
        "seo_judul": "Compare PDF Gratis – Bandingkan Dua PDF & Temukan Perbedaannya",
        "seo_desc": "Bandingkan dua versi dokumen PDF berdampingan; kata yang dihapus ditandai merah dan yang ditambahkan ditandai hijau. Gratis, tanpa daftar dan tanpa watermark.",
        "seo_kata": "compare pdf, bandingkan pdf, perbedaan dua pdf, cek perubahan dokumen pdf, diff pdf gratis",
        "judul": "Compare PDF", "ikon": "banding", "warna": "#0369a1", "fungsi": tools_pdf.bandingkan,
        "desc": "Bandingkan dua versi PDF berdampingan dan lihat kata yang berubah.",
        "terima": PDF, "multi": True, "min": 2, "max": 2, "grup": "edit",
    },
    "kunci-pdf": {
        "seo_judul": "Protect PDF Gratis – Kunci PDF dengan Kata Sandi (AES-256)",
        "seo_desc": "Kunci PDF dengan kata sandi berenkripsi AES-256, dan bila perlu cegah teksnya disalin atau diedit. Gratis, tanpa daftar; kata sandi tidak disimpan.",
        "seo_kata": "protect pdf, kunci pdf, password pdf, beri kata sandi pdf, enkripsi pdf gratis",
        "judul": "Protect PDF", "ikon": "kunci", "warna": "#b45309", "fungsi": tools_pdf.kunci,
        "desc": "Kunci PDF dengan kata sandi (enkripsi AES-256) agar hanya penerima yang bisa membukanya.",
        "terima": PDF, "multi": False, "grup": "keamanan", "opsi": True,
        "wajib": {"sandi": (4, "Kata sandi minimal 4 karakter.")},
    },
    "buka-kunci-pdf": {
        "seo_judul": "Unlock PDF Gratis – Hapus Kata Sandi & Pembatasan PDF",
        "seo_desc": "Hapus kata sandi dari PDF milik Anda (kata sandinya harus Anda ketahui) atau buka pembatasan cetak dan salin. Gratis, tanpa daftar; kata sandi tidak disimpan.",
        "seo_kata": "unlock pdf, buka kunci pdf, hapus password pdf, pdf tidak bisa dicetak, hilangkan sandi pdf",
        "judul": "Unlock PDF", "ikon": "bukakunci", "warna": "#65a30d", "fungsi": tools_pdf.buka_kunci,
        "desc": "Hapus kata sandi (yang Anda ketahui) dan pembatasan cetak/salin dari PDF.",
        "terima": PDF, "multi": False, "grup": "keamanan", "opsi": True,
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
    "sudut": ("90", "180", "270"),
    "aksi": ("urut", "hapus"),
    "potong": ("otomatis", "5", "10", "15", "20", "30"),
    "bahasa": ("ind+eng", "ind", "eng"),
    "posisi": ("bawah-tengah", "bawah-kanan", "bawah-kiri", "atas-tengah", "atas-kanan", "atas-kiri"),
    "format": ("n", "n/t", "hal"),
    "lewati": ("0", "1"),
    "ukuran_wm": ("kecil", "sedang", "besar"),
    "warna_wm": ("abu", "merah", "biru"),
    "pekat": ("15", "30", "50"),
    "tata": ("diagonal", "datar"),
    "pola_nik": ("1",), "pola_nip": ("1",), "pola_email": ("1",), "pola_hp": ("1",),
    "batasi": ("0", "1"),
}


def tersedia(tool):
    butuh = TOOLS[tool].get("butuh")
    if butuh == "model_latar":
        from . import latar
        return latar.tersedia()
    if butuh == "ocr":
        return tools_pdf.ocr_tersedia()
    if butuh == "pdfa":
        return tools_pdf.pdfa_tersedia()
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
    if ext in (".heic", ".heif"):                     # kotak ISO-BMFF "ftyp" dengan merek HEIF
        return head[4:8] == b"ftyp" and head[8:12] in HEIF_MEREK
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
    # Kata sandi hanya disimpan sampai pekerjaan diambil worker; berkas status tidak lagi memuatnya.
    set_status(job_id, state="proses", mulai=time.time(),
               opts={k: v for k, v in st.get("opts", {}).items() if k not in RAHASIA})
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
