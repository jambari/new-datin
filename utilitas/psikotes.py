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

# (teks, dimensi, arah): arah +1 = setuju menaikkan skor dimensi, -1 = dibalik. Urutan dan kunci mengikuti
# IPIP 50-item Big-Five Factor Markers (butir asli di komentar). N diskor sebagai stabilitas emosi.
BUTIR = [
    ("Saya menjadi sumber keceriaan dalam sebuah acara atau pertemuan.", "E", 1),       # Am the life of the party
    ("Saya kurang peduli terhadap keadaan orang lain.", "A", -1),                       # Feel little concern for others
    ("Saya selalu siap dan terencana.", "C", 1),                                        # Am always prepared
    ("Saya mudah merasa stres.", "N", -1),                                              # Get stressed out easily
    ("Saya memiliki perbendaharaan kata yang luas.", "O", 1),                           # Have a rich vocabulary
    ("Saya tidak banyak bicara.", "E", -1),                                             # Don't talk a lot
    ("Saya tertarik untuk mengenal orang lain.", "A", 1),                               # Am interested in people
    ("Saya sering meninggalkan barang-barang saya berserakan.", "C", -1),               # Leave my belongings around
    ("Sebagian besar waktu saya merasa tenang dan santai.", "N", 1),                    # Am relaxed most of the time
    ("Saya kesulitan memahami gagasan yang abstrak.", "O", -1),                         # Have difficulty understanding abstract ideas
    ("Saya merasa nyaman berada di antara orang lain.", "E", 1),                        # Feel comfortable around people
    ("Saya suka merendahkan orang lain dengan kata-kata.", "A", -1),                    # Insult people
    ("Saya memperhatikan hal-hal yang detail.", "C", 1),                                # Pay attention to details
    ("Saya sering mencemaskan berbagai hal.", "N", -1),                                 # Worry about things
    ("Saya memiliki imajinasi yang hidup.", "O", 1),                                    # Have a vivid imagination
    ("Saya lebih suka berada di belakang layar.", "E", -1),                             # Keep in the background
    ("Saya ikut bersimpati terhadap perasaan orang lain.", "A", 1),                     # Sympathize with others' feelings
    ("Saya sering membuat urusan menjadi kacau.", "C", -1),                             # Make a mess of things
    ("Saya jarang merasa murung.", "N", 1),                                             # Seldom feel blue
    ("Saya tidak tertarik pada gagasan yang abstrak.", "O", -1),                        # Am not interested in abstract ideas
    ("Saya biasanya yang lebih dulu memulai percakapan.", "E", 1),                      # Start conversations
    ("Saya tidak tertarik pada masalah orang lain.", "A", -1),                          # Am not interested in other people's problems
    ("Saya langsung mengerjakan tugas rutin tanpa menunda.", "C", 1),                   # Get chores done right away
    ("Saya mudah terusik oleh hal-hal kecil.", "N", -1),                                # Am easily disturbed
    ("Saya sering mendapat ide yang sangat bagus.", "O", 1),                            # Have excellent ideas
    ("Saya jarang punya banyak hal untuk dibicarakan.", "E", -1),                       # Have little to say
    ("Saya berhati lembut.", "A", 1),                                                   # Have a soft heart
    ("Saya sering lupa mengembalikan barang ke tempatnya.", "C", -1),                   # Often forget to put things back
    ("Saya mudah merasa kesal.", "N", -1),                                              # Get upset easily
    ("Daya imajinasi saya kurang baik.", "O", -1),                                      # Do not have a good imagination
    ("Dalam suatu acara, saya mengobrol dengan banyak orang yang berbeda.", "E", 1),    # Talk to a lot of different people at parties
    ("Sebenarnya saya kurang tertarik pada orang lain.", "A", -1),                      # Am not really interested in others
    ("Saya menyukai keteraturan.", "C", 1),                                             # Like order
    ("Suasana hati saya mudah berubah.", "N", -1),                                      # Change my mood a lot
    ("Saya cepat memahami sesuatu.", "O", 1),                                           # Am quick to understand things
    ("Saya tidak suka menarik perhatian orang kepada diri saya.", "E", -1),             # Don't like to draw attention to myself
    ("Saya menyempatkan waktu untuk membantu orang lain.", "A", 1),                     # Take time out for others
    ("Saya sering melalaikan tugas dan kewajiban saya.", "C", -1),                      # Shirk my duties
    ("Saya sering mengalami naik-turun emosi yang tajam.", "N", -1),                    # Have frequent mood swings
    ("Saya terbiasa memakai kata-kata yang sulit atau jarang dipakai.", "O", 1),        # Use difficult words
    ("Saya tidak keberatan menjadi pusat perhatian.", "E", 1),                          # Don't mind being the center of attention
    ("Saya dapat ikut merasakan emosi orang lain.", "A", 1),                            # Feel others' emotions
    ("Saya bekerja mengikuti jadwal.", "C", 1),                                         # Follow a schedule
    ("Saya mudah jengkel.", "N", -1),                                                   # Get irritated easily
    ("Saya meluangkan waktu untuk merenungkan berbagai hal.", "O", 1),                  # Spend time reflecting on things
    ("Saya cenderung pendiam di hadapan orang yang belum saya kenal.", "E", -1),        # Am quiet around strangers
    ("Saya membuat orang lain merasa nyaman di dekat saya.", "A", 1),                   # Make people feel at ease
    ("Saya menuntut ketelitian tinggi dalam pekerjaan saya.", "C", 1),                  # Am exacting in my work
    ("Saya sering merasa sedih.", "N", -1),                                             # Often feel blue
    ("Saya selalu punya banyak ide.", "O", 1),                                          # Am full of ideas
]

DIMENSI = {
    "O": {"nama": "Keterbukaan", "pendek": "Keterbukaan", "en": "Openness / Intellect", "inti": "rasa ingin tahu, imajinasi, dan minat pada gagasan",
          "tinggi": "Kreatif, cepat belajar, dan senang dengan gagasan atau cara kerja baru.",
          "rendah": "Praktis, membumi, dan menyukai cara yang sudah terbukti; cocok untuk pekerjaan prosedural yang konsisten.",
          "saran_tinggi": "Salurkan ide ke rencana yang bisa dikerjakan; pilih satu gagasan dan tuntaskan sebelum pindah ke yang lain.",
          "saran_rendah": "Coba satu hal baru setiap minggu: bacaan di luar bidang, rute berbeda, atau cara kerja alternatif."},
    "C": {"nama": "Kehati-hatian", "pendek": "Kehati-hatian", "en": "Conscientiousness", "inti": "keteraturan, disiplin, dan tanggung jawab",
          "tinggi": "Terencana, teliti, dan dapat diandalkan menyelesaikan tugas tepat waktu.",
          "rendah": "Fleksibel dan spontan, tetapi berisiko menunda pekerjaan atau kurang rapi.",
          "saran_tinggi": "Jaga agar standar tinggi tidak berubah menjadi perfeksionisme; tentukan kapan hasil sudah cukup baik.",
          "saran_rendah": "Pakai daftar tugas harian, pecah pekerjaan besar menjadi langkah kecil, dan tetapkan tenggat sendiri."},
    "E": {"nama": "Ekstraversi", "pendek": "Ekstraversi", "en": "Extraversion", "inti": "energi dari interaksi sosial, keaktifan, dan keberanian tampil",
          "tinggi": "Mudah bergaul, aktif berbicara, dan bersemangat dalam kerja tim atau pelayanan tatap muka.",
          "rendah": "Tenang, nyaman bekerja mandiri, dan berpikir dulu sebelum berbicara. Ini bukan kekurangan; banyak tugas "
                    "analitis cocok dengan gaya ini.",
          "saran_tinggi": "Beri ruang bagi orang lain untuk berbicara, dan latih mendengar sampai tuntas sebelum menanggapi.",
          "saran_rendah": "Siapkan poin pembicaraan sebelum rapat atau wawancara agar pendapat Anda tetap tersampaikan."},
    "A": {"nama": "Keramahan", "pendek": "Keramahan", "en": "Agreeableness", "inti": "kepedulian, empati, dan kesediaan bekerja sama",
          "tinggi": "Empatik, kooperatif, dan mudah dipercaya; cocok untuk pelayanan publik dan kerja tim.",
          "rendah": "Lugas, kritis, dan tidak mudah terbawa perasaan orang lain; berguna saat menilai secara objektif.",
          "saran_tinggi": "Belajar berkata tidak dengan santun; kepedulian tetap perlu batas agar tugas sendiri tidak terbengkalai.",
          "saran_rendah": "Sampaikan kritik dengan menyebut hal baik lebih dulu, dan tanyakan sudut pandang orang lain."},
    "N": {"nama": "Stabilitas emosi", "pendek": "Stabilitas", "en": "Emotional stability", "inti": "ketenangan menghadapi tekanan dan perubahan suasana hati",
          "tinggi": "Tenang di bawah tekanan dan cepat pulih dari situasi sulit.",
          "rendah": "Lebih peka terhadap tekanan dan mudah cemas; kepekaan ini juga membuat Anda waspada terhadap risiko.",
          "saran_tinggi": "Tetap peka terhadap tekanan yang dirasakan rekan kerja, walaupun Anda sendiri tenang.",
          "saran_rendah": "Kenali pemicu stres; tidur cukup, napas dalam, olahraga ringan, dan perencanaan membantu menjaga ketenangan."},
}

BAGIAN = {
    "kepribadian": {
        "judul": "Tes Kepribadian (Big Five)", "singkat": "Kepribadian", "menit": "± 8 menit", "jumlah": "50 pernyataan",
        "ikon": "🧭",
        "desc": "50 pernyataan tentang diri Anda. Hasilnya profil lima dimensi kepribadian dengan penjelasan dan saran "
                "pengembangan, bukan nilai lulus atau gagal.",
        "seo_judul": "Tes Kepribadian Big Five Online Gratis – 50 Soal + Hasil Profil Diri",
        "seo_desc": "Tes kepribadian Big Five (OCEAN) gratis tanpa daftar: 50 pernyataan IPIP berbahasa Indonesia, hasil "
                    "langsung berupa grafik lima dimensi (keterbukaan, kehati-hatian, ekstraversi, keramahan, stabilitas "
                    "emosi) dengan penjelasan dan saran.",
        "seo_kata": "tes kepribadian, tes kepribadian online, big five, OCEAN, IPIP, tes psikologi gratis, "
                    "tes kepribadian CPNS, tes kepribadian kerja",
        "faq": [
            ("Apakah ada jawaban benar pada tes kepribadian?",
             "Tidak. Setiap pilihan menggambarkan kecenderungan, bukan benar atau salah. Jawablah sesuai diri Anda "
             "sehari-hari; jawaban yang dibuat-buat biasanya tidak konsisten dan justru mudah dikenali pada tes resmi."),
            ("Apa itu Big Five?",
             "Model kepribadian lima dimensi yang paling banyak diteliti dalam psikologi: keterbukaan, kehati-hatian, "
             "ekstraversi, keramahan, dan stabilitas emosi (sering disingkat OCEAN)."),
            ("Apakah tes ini sama dengan psikotes CPNS atau sekolah kedinasan?",
             "Tidak sama. Tes resmi (misalnya EPPS, PAPI Kostick, atau MMPI) berhak cipta dan ditafsirkan psikolog. "
             "Latihan ini membantu Anda terbiasa dengan format pernyataan dan mengenal diri sebelum tes sebenarnya."),
            ("Apakah jawaban saya disimpan?",
             "Tidak dikirim ke server. Jawaban hanya disimpan sementara di peramban Anda agar tidak hilang bila halaman "
             "termuat ulang, dan dihapus saat Anda mengulang tes."),
        ],
    },
    "kraepelin": {
        "judul": "Tes Kraepelin (Pauli)", "singkat": "Kraepelin", "menit": "3–20 menit", "jumlah": "10–40 kolom",
        "ikon": "➕",
        "desc": "Jumlahkan dua angka berurutan secepat dan seteliti mungkin; kolom berganti setiap beberapa detik. "
                "Hasil: kecepatan, ketelitian, keajegan, dan ketahanan kerja dengan grafik.",
        "seo_judul": "Latihan Tes Kraepelin Online Gratis – Simulasi Tes Koran/Pauli + Grafik Hasil",
        "seo_desc": "Simulasi tes Kraepelin (tes koran/Pauli) online gratis: 10–40 kolom dengan aba-aba PINDAH, papan angka "
                    "untuk HP, dan hasil grafik kecepatan, ketelitian, keajegan, serta ketahanan kerja.",
        "seo_kata": "tes kraepelin, tes kraepelin online, tes koran, tes pauli, latihan kraepelin, psikotes kraepelin, "
                    "psikotes CPNS, psikotes polri, psikotes kedinasan",
        "faq": [
            ("Bagaimana cara mengerjakan tes Kraepelin?",
             "Jumlahkan dua angka yang berdekatan dan tulis angka satuannya saja. Contoh 7 + 8 = 15, tulis 5. Kerjakan "
             "terus ke atas sampai ada aba-aba pindah, lalu lanjut di kolom berikutnya."),
            ("Apa yang dinilai pada tes Kraepelin?",
             "Kecepatan (jumlah yang dikerjakan), ketelitian (jumlah salah), keajegan (stabilitas jumlah antarkolom), "
             "dan ketahanan (apakah hasil menurun di kolom-kolom akhir)."),
            ("Bagaimana tips mengerjakan tes Kraepelin?",
             "Jaga ritme stabil sejak awal daripada sangat cepat lalu menurun, jangan berhenti untuk memperbaiki jawaban, "
             "dan latih penjumlahan satu digit sampai otomatis. Hasil yang naik-turun tajam lebih merugikan daripada "
             "kecepatan sedang yang konsisten."),
            ("Berapa lama tes Kraepelin asli?",
             "Umumnya 40–50 kolom dengan waktu 15–30 detik per kolom, sekitar 15–25 menit. Di sini Anda bisa memilih "
             "10, 20, atau 40 kolom."),
        ],
    },
    "deret": {
        "judul": "Deret Angka & Huruf", "singkat": "Deret", "menit": "10 menit", "jumlah": "20 soal",
        "ikon": "🔢",
        "desc": "20 soal pola deret angka dan huruf yang dibuat acak setiap sesi, lengkap dengan pembahasan polanya.",
        "seo_judul": "Latihan Soal Deret Angka dan Huruf Online + Pembahasan – Psikotes & TIU",
        "seo_desc": "Latihan soal deret angka dan deret huruf psikotes/TIU gratis: 20 soal acak setiap sesi (aritmetika, "
                    "geometri, bertingkat, berselang, Fibonacci) dengan timer 10 menit dan pembahasan pola.",
        "seo_kata": "deret angka, deret huruf, soal deret, psikotes deret angka, TIU numerik, latihan psikotes",
        "faq": [
            ("Pola apa saja yang sering muncul pada soal deret?",
             "Penambahan atau perkalian tetap, selisih yang bertambah (deret bertingkat), dua deret berselang-seling, "
             "Fibonacci, bilangan kuadrat, dan lompatan huruf pada alfabet."),
            ("Bagaimana cara cepat menyelesaikan soal deret?",
             "Tulis selisih antarsuku lebih dulu. Bila selisihnya tidak tetap, periksa selisih tingkat kedua, rasio, "
             "atau pisahkan suku ganjil dan genap."),
            ("Apakah soalnya selalu sama?",
             "Tidak. Soal dibuat acak setiap kali Anda memulai, sehingga bisa dipakai berlatih berulang kali."),
        ],
    },
    "ketelitian": {
        "judul": "Tes Ketelitian", "singkat": "Ketelitian", "menit": "3 menit", "jumlah": "sebanyak mungkin",
        "ikon": "🔍",
        "desc": "Bandingkan pasangan data (NIP, nama, alamat, nomor telepon, kode): sama atau berbeda? Mengukur kecepatan "
                "dan ketepatan membaca detail.",
        "seo_judul": "Tes Ketelitian Online Gratis – Latihan Psikotes Membandingkan Data",
        "seo_desc": "Latihan tes ketelitian psikotes gratis: bandingkan pasangan NIP, nama, alamat, nomor telepon, dan kode "
                    "dalam 3 menit. Hasil kecepatan, persentase benar, dan daftar pasangan yang terlewat.",
        "seo_kata": "tes ketelitian, psikotes ketelitian, tes administrasi, tes kecermatan, latihan psikotes kerja",
        "faq": [
            ("Apa yang biasanya membuat salah pada tes ketelitian?",
             "Karakter yang mirip (0 dan O, 1 dan l, 5 dan S, 8 dan B, m dan n) serta dua huruf yang tertukar urutannya."),
            ("Bagaimana tips tes ketelitian?",
             "Baca per kelompok karakter, bukan sekaligus satu baris; bandingkan dari awal sampai akhir dengan ritme "
             "tetap, dan jangan menebak bila belum yakin."),
        ],
    },
}

FAQ_INDEX = [
    ("Apa saja jenis psikotes yang bisa dilatih di sini?",
     "Empat jenis: tes kepribadian Big Five, tes Kraepelin/Pauli (tes koran), deret angka dan huruf, serta tes "
     "ketelitian. Semuanya gratis dan berjalan langsung di peramban, juga di HP."),
    ("Apakah psikotes bisa dilatih?",
     "Tes kemampuan seperti Kraepelin, deret, dan ketelitian bisa dilatih: terbiasa dengan format dan ritme membuat "
     "hasil lebih stabil. Tes kepribadian tidak dilatih untuk mencari jawaban aman, tetapi untuk mengenal diri dan "
     "terbiasa dengan formatnya."),
    ("Apakah latihan ini dipakai untuk seleksi resmi?",
     "Tidak. Ini latihan mandiri dan bukan alat diagnosis psikologis. Psikotes resmi CPNS, sekolah kedinasan, TNI/Polri, "
     "atau perusahaan diselenggarakan dan ditafsirkan oleh psikolog."),
    ("Apakah perlu mendaftar?",
     "Tidak perlu. Tanpa daftar dan tanpa iklan. Jawaban tidak dikirim ke server."),
]


def _ld_halaman(request, bagian):
    from .views import PENYEDIA, _abs, _ld
    t = INTERAKTIF["psikotes"]
    akar = _abs(request, reverse("psikotes"))
    crumbs = [("Beranda", _abs(request, "/")), ("Utilitas", _abs(request, reverse("utilitas:index"))),
              (t["judul"], akar)]
    b = BAGIAN.get(bagian)
    if b:
        url = _abs(request, reverse("psikotes_bagian", args=[bagian]))
        crumbs.append((b["judul"], url))
        app = {"@context": "https://schema.org", "@type": "WebApplication", "name": b["judul"], "url": url,
               "description": b["seo_desc"], "applicationCategory": "EducationalApplication",
               "operatingSystem": "Semua (berbasis peramban)", "browserRequirements": "Requires JavaScript",
               "isAccessibleForFree": True, "inLanguage": "id", "provider": PENYEDIA,
               "offers": {"@type": "Offer", "price": "0", "priceCurrency": "IDR"},
               "isPartOf": {"@type": "CollectionPage", "name": t["judul"], "url": akar}}
        tanya = b["faq"]
    else:
        app = {"@context": "https://schema.org", "@type": "CollectionPage", "name": t["seo_judul"], "url": akar,
               "description": t["seo_desc"], "isAccessibleForFree": True, "inLanguage": "id", "publisher": PENYEDIA,
               "hasPart": [{"@type": "WebApplication", "name": v["judul"],
                            "url": _abs(request, reverse("psikotes_bagian", args=[k]))} for k, v in BAGIAN.items()]}
        tanya = FAQ_INDEX
    return _ld(app,
               {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                   {"@type": "ListItem", "position": i, "name": n, "item": u} for i, (n, u) in enumerate(crumbs, 1)]},
               {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
                   {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in tanya]})


def index(request, bagian=None):
    if bagian is not None and bagian not in BAGIAN:
        raise Http404
    t = INTERAKTIF["psikotes"]
    b = BAGIAN.get(bagian)
    return render(request, "utilitas/psikotes.html", {
        "t": t, "bagian": bagian, "b": b, "faq": b["faq"] if b else FAQ_INDEX, "jsonld": _ld_halaman(request, bagian),
        "daftar": [(k, v, reverse("psikotes_bagian", args=[k])) for k, v in BAGIAN.items()],
        "butir": [[teks, dim, arah] for teks, dim, arah in BUTIR] if bagian == "kepribadian" else [],
        "dimensi": DIMENSI if bagian == "kepribadian" else {},
    })
