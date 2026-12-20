"""Latihan Psikotes & Tes Kepribadian (/utilitas/psikotes/).

Semua tes berjalan di peramban; tidak ada jawaban atau hasil yang dikirim ke server.

* Kepribadian: 50 butir IPIP Big-Five Factor Markers (Goldberg, 1992; domain publik, ipip.ori.org), diterjemahkan.
  Hasilnya profil diri lima dimensi, bukan nilai lulus. Tes kepribadian resmi (EPPS, PAPI Kostick, dll.)
  berhak cipta dan ditafsirkan psikolog, jadi tidak ditiru.
* Kraepelin: penjumlahan angka berpasangan per kolom berwaktu; aspek kecepatan, ketelitian, keajegan, ketahanan.
* Deret angka/huruf dan ketelitian: soal dibuat acak oleh JavaScript setiap sesi.
"""
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse

from .jobs import INTERAKTIF

# (teks, dimensi, arah): arah +1 = setuju menaikkan skor dimensi, -1 = dibalik
BUTIR = [
    ("Saya menjadi pusat keceriaan dalam acara kumpul-kumpul.", "E", 1),
    ("Saya merasa sedikit peduli terhadap orang lain.", "A", -1),
    ("Saya selalu siap dan terencana.", "C", 1),
    ("Saya mudah merasa tertekan.", "N", -1),
    ("Saya memiliki perbendaharaan kata yang kaya.", "O", 1),
    ("Saya tidak banyak bicara.", "E", -1),
    ("Saya tertarik pada orang lain.", "A", 1),
    ("Saya sering meninggalkan barang-barang saya berserakan.", "C", -1),
    ("Sebagian besar waktu saya merasa santai.", "N", 1),
    ("Saya sulit memahami gagasan yang abstrak.", "O", -1),
    ("Saya merasa nyaman berada di tengah banyak orang.", "E", 1),
    ("Saya suka menyindir atau merendahkan orang lain.", "A", -1),
    ("Saya memperhatikan hal-hal detail.", "C", 1),
    ("Saya sering mengkhawatirkan banyak hal.", "N", -1),
    ("Saya memiliki daya imajinasi yang hidup.", "O", 1),
    ("Saya lebih suka berada di belakang layar.", "E", -1),
    ("Saya ikut merasakan perasaan orang lain.", "A", 1),
    ("Saya kerap membuat pekerjaan jadi berantakan.", "C", -1),
    ("Saya jarang merasa murung.", "N", 1),
    ("Saya tidak tertarik pada gagasan yang abstrak.", "O", -1),
    ("Saya yang memulai percakapan.", "E", 1),
    ("Saya tidak tertarik pada masalah orang lain.", "A", -1),
    ("Saya segera menyelesaikan pekerjaan rutin.", "C", 1),
    ("Saya mudah terganggu.", "N", -1),
    ("Saya punya ide-ide yang sangat baik.", "O", 1),
    ("Saya tidak banyak yang ingin disampaikan.", "E", -1),
    ("Saya berhati lembut.", "A", 1),
    ("Saya sering lupa mengembalikan barang ke tempatnya.", "C", -1),
    ("Saya mudah kesal.", "N", -1),
    ("Imajinasi saya kurang baik.", "O", -1),
    ("Dalam acara, saya mengobrol dengan banyak orang yang berbeda.", "E", 1),
    ("Saya sebenarnya kurang tertarik pada orang lain.", "A", -1),
    ("Saya menyukai keteraturan.", "C", 1),
    ("Suasana hati saya sering berubah.", "N", -1),
    ("Saya cepat memahami sesuatu.", "O", 1),
    ("Saya tidak suka menarik perhatian.", "E", -1),
    ("Saya meluangkan waktu untuk orang lain.", "A", 1),
    ("Saya menghindari tugas dan kewajiban saya.", "C", -1),
    ("Suasana hati saya sering naik turun.", "N", -1),
    ("Saya menggunakan kata-kata yang sulit atau teknis.", "O", 1),
    ("Saya tidak keberatan menjadi pusat perhatian.", "E", 1),
    ("Saya peka terhadap emosi orang lain.", "A", 1),
    ("Saya bekerja mengikuti jadwal.", "C", 1),
    ("Saya mudah jengkel.", "N", -1),
    ("Saya meluangkan waktu untuk merenungkan banyak hal.", "O", 1),
    ("Saya pendiam di depan orang yang belum dikenal.", "E", -1),
    ("Saya membuat orang lain merasa nyaman.", "A", 1),
    ("Saya teliti dan cermat dalam bekerja.", "C", 1),
    ("Saya sering merasa sedih.", "N", -1),
    ("Saya penuh dengan ide.", "O", 1),
]

DIMENSI = {
    "E": {"nama": "Ekstraversi", "inti": "energi dari interaksi sosial, keaktifan, dan keberanian tampil",
          "tinggi": "Mudah bergaul, aktif berbicara, dan bersemangat dalam kerja tim atau pelayanan tatap muka.",
          "rendah": "Tenang, lebih nyaman bekerja mandiri, dan berpikir dulu sebelum berbicara. Ini bukan kekurangan; "
                    "banyak tugas analitis cocok dengan gaya ini."},
    "A": {"nama": "Keramahan (Agreeableness)", "inti": "kepedulian, empati, dan kesediaan bekerja sama",
          "tinggi": "Empatik, kooperatif, dan mudah dipercaya; cocok untuk pelayanan publik dan kerja tim.",
          "rendah": "Lugas, kritis, dan tidak mudah terbawa perasaan orang lain. Latih cara menyampaikan pendapat "
                    "agar tetap santun."},
    "C": {"nama": "Kehati-hatian (Conscientiousness)", "inti": "keteraturan, disiplin, dan tanggung jawab",
          "tinggi": "Terencana, teliti, dan dapat diandalkan menyelesaikan tugas tepat waktu.",
          "rendah": "Fleksibel dan spontan, tetapi berisiko menunda atau kurang rapi. Bantu diri dengan daftar tugas "
                    "dan jadwal."},
    "N": {"nama": "Stabilitas emosi", "inti": "ketenangan menghadapi tekanan dan perubahan suasana hati",
          "tinggi": "Tenang di bawah tekanan dan cepat pulih dari situasi sulit.",
          "rendah": "Lebih peka terhadap tekanan dan mudah cemas. Kenali pemicunya; teknik relaksasi, istirahat cukup, "
                    "dan perencanaan membantu."},
    "O": {"nama": "Keterbukaan & intelektual", "inti": "rasa ingin tahu, imajinasi, dan minat pada gagasan",
          "tinggi": "Kreatif, cepat belajar, dan senang dengan gagasan atau cara kerja baru.",
          "rendah": "Praktis dan menyukai cara yang sudah terbukti. Cocok untuk pekerjaan prosedural yang konsisten."},
}

BAGIAN = {
    "kepribadian": {"judul": "Tes Kepribadian (Big Five)", "menit": "± 8 menit",
                    "desc": "50 pernyataan tentang diri Anda. Hasilnya profil lima dimensi kepribadian dengan "
                            "penjelasan, bukan nilai lulus atau gagal."},
    "kraepelin": {"judul": "Tes Kraepelin (Pauli)", "menit": "5–15 menit",
                  "desc": "Jumlahkan dua angka yang berurutan secepat dan seteliti mungkin; kolom berganti setiap "
                          "beberapa detik. Hasil: kecepatan, ketelitian, keajegan, dan ketahanan kerja."},
    "deret": {"judul": "Deret Angka & Huruf", "menit": "10 menit",
              "desc": "20 soal pola deret angka dan huruf yang dibuat acak setiap sesi, lengkap dengan pembahasan."},
    "ketelitian": {"judul": "Tes Ketelitian", "menit": "3 menit",
                   "desc": "Bandingkan pasangan data (kode, nama, alamat, angka): sama atau berbeda? Mengukur "
                           "kecepatan dan ketepatan membaca detail."},
}


def index(request, bagian=None):
    if bagian is not None and bagian not in BAGIAN:
        raise Http404
    t = INTERAKTIF["psikotes"]
    return render(request, "utilitas/psikotes.html", {
        "t": t, "bagian": bagian, "b": BAGIAN.get(bagian),
        "daftar": [(k, v, reverse("psikotes_bagian", args=[k])) for k, v in BAGIAN.items()],
        "butir": [[teks, dim, arah] for teks, dim, arah in BUTIR] if bagian == "kepribadian" else [],
        "dimensi": DIMENSI if bagian == "kepribadian" else {},
    })
