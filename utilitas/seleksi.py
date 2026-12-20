from random import Random
from django.http import Http404
from django.urls import reverse
from pathlib import Path

from django.shortcuts import render

from . import gambar_soal
from .jobs import INTERAKTIF


def sumber(slug):
    groups = {}
    for line in Path(__file__).with_name(slug + ".txt").read_text(encoding="utf8").splitlines():
        if line.startswith("#"):
            group = line[1:]
            groups[group] = []
        elif line.startswith("@"):
            options = line[1:].split("|")
        elif line:
            question, key, reason = line.split("|")
            choices = options if key == "*" else [key] + [x for x in options if x != key][:4]
            groups[group].append([question, choices, reason])
    return groups


def numerik(n):
    a, b = n + 2, n % 7 + 3
    return [
        (f"{b*5}% dari {a*40}?", 2*a*b, f"{b*5}/100 × {a*40}"),
        (f"Deret {a}, {a+b}, {a+3*b}, {a+6*b}, …", a+10*b, f"Selisihnya kelipatan {b}, tambahkan {4*b} berikutnya."),
        (f"{a} mesin menghasilkan {a*b} unit per jam. Hasil {a+2} mesin identik dalam 2 jam?", (a+2)*2*b, f"Tiap mesin menghasilkan {b} unit per jam."),
        (f"Rata-rata 4 nilai adalah {a}. Jika ditambah nilai {a+15}, berapa rata-rata baru?", a+3, "Selisih 15 dibagi rata ke lima nilai."),
        (f"Rasio A:B = {a}:{a+1}. Jika jumlahnya {(2*a+1)*b}, berapa B?", (a+1)*b, f"Satu bagian bernilai {b}. B terdiri dari {a+1} bagian."),
        (f"{a} pekerja selesai dalam {b*2} hari. Berapa hari jika jumlah pekerja dilipatgandakan dengan produktivitas tetap?", b, "Waktu berbanding terbalik dengan jumlah pekerja."),
        (f"Harga setelah diskon 20% adalah {a*8} ribu. Harga awal dalam ribuan?", 10*a, "Bagi harga akhir dengan 0,8."),
        (f"Mobil melaju {a+40} km/jam selama {b} jam. Berapa km ditempuh?", (a+40)*b, "Jarak = laju × waktu."),
        (f"Deret {a}, {2*a+1}, {4*a+3}, {8*a+7}, …", 16*a+15, "Kalikan dua kemudian tambah satu."),
        (f"Tabungan awal {a*100} ribu berbunga tunggal {b}% setahun. Bunga dua tahun dalam ribuan?", 2*a*b, "Kalikan modal dengan persentase bunga dan dua tahun."),
    ]


def matematika(n):
    a, b = n+2, n%5+2
    return [
        (f"{b}x + {a} = {a*(b+1)}. Nilai x?", a, f"Kurangi {a} lalu bagi {b}."),
        (f"Turunan x² + {b}x di x = {a}?", 2*a+b, f"Substitusi {a} ke 2x + {b}."),
        (f"Integral tentu 2x dari 1 sampai {a}?", a*a-1, "Hitung selisih x² pada batas atas dan bawah."),
        (f"Determinan matriks berbaris ({a}, 1) dan (2, {b})?", a*b-2, f"{a} × {b} − 1 × 2"),
        (f"Banyak pasangan berbeda dari {a} orang?", a*(a-1)//2, "Kombinasi dua orang adalah n(n−1)/2."),
        (f"Suku ke-{a} barisan aritmetika dengan suku awal 7 dan beda {b}?", 7+(a-1)*b, "Suku awal ditambah (n−1) kali beda."),
        (f"Akar terbesar x² − {a+2}x + {2*a} = 0?", a, f"Faktorkan menjadi (x − 2)(x − {a})."),
        (f"Luas segitiga beralas {2*a} dan tinggi {b}?", a*b, "Setengah hasil kali alas dan tinggi."),
        (f"Nilai log₂(2^{a} × 2^{b})?", a+b, "Jumlahkan eksponen karena basis sama."),
        (f"Jika f(x) = {b}x + 1, tentukan f(f({a})).", b*(b*a+1)+1, f"Hitung f({a}) = {b*a+1}, lalu terapkan f lagi."),
        (f"Gradien garis melalui (1, 3) dan (3, {2*a+3})?", a, "Bagi perubahan ordinat dengan perubahan absis."),
        (f"Jumlah bilangan bulat 1 hingga {a}?", a*(a+1)//2, "Gunakan n(n+1)/2."),
        (f"Hasil kali titik vektor ({a}, 2) dan (3, {b})?", 3*a+2*b, "Jumlahkan hasil kali komponen yang bersesuaian."),
    ]


def fisika(n):
    a, b = n+2, n%6+2
    return [
        (f"Massa {a} kg dipercepat {b} m/s². Gaya resultan (N)?", a*b, "Hukum II Newton, F = ma."),
        (f"Arus (A) pada resistor {b} ohm dengan tegangan {a*b} V?", a, "I = V/R."),
        (f"Energi kinetik (J) massa {2*a} kg pada {b} m/s?", a*b*b, "Gunakan ½mv²."),
        (f"Usaha {a*b} J dalam {b} s. Daya rata-rata (W)?", a, "P = W/t."),
        (f"Gelombang berfrekuensi {a} Hz merambat {a*b} m/s. Panjang gelombang (m)?", b, "Bagi laju dengan frekuensi."),
        (f"Gaya normal {a*b} N merata pada {b} m². Tekanan (Pa)?", a, "P = F/A."),
        (f"Kalor (J) untuk menaikkan suhu {a} kg bahan dengan kalor jenis 100 J/kg K sebesar {b} K?", 100*a*b, "Kalikan massa, kalor jenis, dan perubahan suhu."),
        (f"Benda jatuh bebas dari diam selama {a} s. Jarak (m) jika g = 10 m/s²?", 5*a*a, "Gunakan ½gt² tanpa hambatan udara."),
        (f"Muatan (C) dari arus tetap {b} A selama {a} s?", a*b, "Q = It."),
        (f"Transformator ideal memiliki {a*100} lilitan primer dan {b*100} sekunder. Jika tegangan primer {a*10} V, tegangan sekunder (V)?", 10*b, "Rasio tegangan sama dengan rasio lilitan."),
        (f"Pegas ideal berkekuatan {a*100} N/m diregangkan {b} cm. Besar gaya (N)?", a*b, "Ubah cm ke m, lalu gunakan F = kx."),
        (f"Percobaan mencatat {a*b} getaran selama {b} detik. Frekuensi (Hz)?", a, "Frekuensi adalah jumlah getaran per detik."),
        (f"Impuls (N s) dari gaya konstan {a} N selama {b} s?", a*b, "Impuls = gaya × selang waktu."),
    ]


def _langkah(v):
    """Jarak antar-pengecoh sebanding besar jawaban: 1848 tidak dikecoh dengan 1849."""
    v = abs(v)
    return 1 if v <= 20 else 2 if v <= 60 else 5 if v <= 200 else 10 if v <= 1000 else 50


def pilihan(value, keliru, rng):
    """[kunci, 4 pengecoh] sebagai teks. Pengecoh dari kesalahan umum didahulukan (bulat, positif, berbeda);
    sisanya diisi kelipatan langkah di sekitar kunci."""
    out = [value]
    for x in keliru:
        if isinstance(x, (int, float)) and x == int(x) and x > 0 and int(x) not in out and len(out) < 5:
            out.append(int(x))
    k = _langkah(value)
    cadangan = [value + d * k for d in range(-6, 8) if d and value + d * k > 0 and value + d * k not in out]
    out += rng.sample(cadangan, 5 - len(out))
    return [str(x) for x in out]


def bank(slug, nomor):
    if not 1 <= nomor <= 30:
        raise Http404
    rng = Random(f"{slug}-{nomor}")
    source = sumber(slug)
    groups = {}
    # (materi, jumlah soal, generator soal hitungan, jumlah soal tetap dari bank teks, generator soal bergambar,
    #  jumlah soal bergambar)
    for name, size, generator, tetap, bergambar, n_gambar in (
        [("TWK", 30, None, 0, (), 0), ("TIU", 35, numerik, 10, gambar_soal.FIGURAL, 10), ("TKP", 45, None, 0, (), 0)]  # SKD CAT BKN: 110
        if slug == "skd" else
        [("Matematika", 35, matematika, 5, gambar_soal.MATEMATIKA, 10),
         ("Fisika", 35, fisika, 5, gambar_soal.FISIKA, 9), ("Bahasa Inggris", 30, None, 0, (), 0)]
    ):
        pool = source[name]
        rows = rng.sample(pool, min(size, tetap if generator else len(pool)))
        for j in range(n_gambar):                 # bangun ruang, grafik, rangkaian, diagram gaya, dll.
            buat = bergambar[(j + nomor) % len(bergambar)]
            hasil = buat(nomor + j + 31 * (j // len(bergambar)))
            if len(hasil) == 4:                   # TIU figural: pilihan berupa gambar
                q, why, fig, opsi = hasil
                rows.append([q, [d for d, _ in opsi], why, fig, [g for _, g in opsi]])
            else:
                q, value, why, fig, keliru = hasil
                rows.append([q, pilihan(value, keliru, rng), why, fig])
        if generator:
            for i in range(size - len(rows)):
                variants = generator(nomor + 1 + 30 * (i // len(generator(1))))
                q, value, why = variants[i % len(variants)]
                rows.append([q, pilihan(value, (), rng), why])
        rng.shuffle(rows)
        # baris: [soal, pilihan (kunci di indeks 0), alasan, urutan tampil, gambar soal atau None,
        #         gambar tiap pilihan (urutan sama dengan pilihan) atau None]
        groups[name] = [row[:3] + [rng.sample(range(5), 5), row[3] if len(row) > 3 else None,
                                   row[4] if len(row) > 4 else None] for row in rows]
    return groups


def bank_web(slug, nomor):
    """bank() dengan gambar sudah dirender menjadi SVG untuk halaman."""
    return {name: [r[:4] + [gambar_soal.svg(r[4]) if r[4] else "",
                            [gambar_soal.svg(g, d) for d, g in zip(r[1], r[5])] if r[5] else None] for r in rows]
            for name, rows in bank(slug, nomor).items()}


# (materi, jumlah soal, nilai ambang batas) dan durasi menit. Ambang batas SKD: nilai umum seleksi CPNS
# (TWK 65, TIU 80, TKP 166), dapat berubah setiap tahun menurut keputusan Menteri PANRB.
FORMAT = {
    "skd": {"menit": 100, "materi": [("TWK", 30, 65), ("TIU", 35, 80), ("TKP", 45, 166)]},
    "skb": {"menit": 90, "materi": [("Matematika", 35, None), ("Fisika", 35, None), ("Bahasa Inggris", 30, None)]},
}


FAQ = {
    "skd": [
        ("Berapa jumlah soal dan waktu SKD CAT BKN?",
         "110 soal dalam 100 menit: 30 Tes Wawasan Kebangsaan (TWK), 35 Tes Intelegensia Umum (TIU), dan 45 Tes "
         "Karakteristik Pribadi (TKP). Tryout di sini mengikuti format yang sama."),
        ("Berapa nilai ambang batas (passing grade) SKD?",
         "Pada seleksi CPNS beberapa tahun terakhir: TWK 65, TIU 80, dan TKP 166. Ketiganya harus terpenuhi. Nilai resmi "
         "ditetapkan Kementerian PANRB setiap periode dan dapat berbeda untuk sekolah kedinasan."),
        ("Bagaimana penilaian TWK, TIU, dan TKP?",
         "Jawaban benar TWK dan TIU bernilai 5, salah atau kosong 0. Setiap pilihan TKP bernilai 1 sampai 5 sesuai "
         "ketepatan sikap yang dipilih, sehingga tidak ada pilihan bernilai 0 kecuali tidak dijawab."),
        ("Apakah ada soal TIU figural (gambar)?",
         "Ada. Setiap paket memuat 10 soal TIU figural: seri rotasi, seri jumlah sisi, ketidaksamaan, analogi gambar, "
         "pencerminan, dan seri posisi, selain soal verbal dan numerik."),
        ("Apakah tryout SKD ini gratis dan ada pembahasannya?",
         "Gratis tanpa daftar. Setelah selesai tampil nilai per materi, status ambang batas, kunci, dan pembahasan setiap "
         "soal, serta PDF pembahasan yang bisa diunduh."),
        ("Apakah soalnya soal asli BKN?",
         "Bukan. Soal disusun orisinal untuk latihan dengan format dan tingkat kesulitan yang mendekati SKD CAT BKN."),
    ],
    "skb": [
        ("Apa isi latihan SKB ini?",
         "100 soal dalam 90 menit: 35 Matematika, 35 Fisika, dan 30 Bahasa Inggris, termasuk soal bergambar seperti "
         "bangun ruang, grafik v–t, rangkaian listrik, bidang miring, tuas, dan lensa."),
        ("Apakah materi SKB sama untuk semua formasi?",
         "Tidak. SKB resmi berbeda menurut instansi dan formasi. Latihan ini mengikuti pola tes akademik umum sekolah "
         "kedinasan bidang sains dan teknik."),
        ("Apakah ada pembahasan?",
         "Ada. Setiap soal dibahas setelah latihan selesai, dan pembahasan lengkap dengan gambar dapat diunduh sebagai PDF."),
    ],
}


def _jsonld(request, slug, nomor, t):
    from .views import PENYEDIA, _abs, _ld
    akar = _abs(request, reverse(slug))
    crumbs = [("Beranda", _abs(request, "/")), ("Utilitas", _abs(request, reverse("utilitas:index"))), (t["judul"], akar)]
    if nomor:
        url = _abs(request, reverse(slug + "_paket", args=[nomor]))
        crumbs.append((f"Paket {nomor}", url))
        utama = {"@context": "https://schema.org", "@type": "Quiz", "name": f"{t['judul']} Paket {nomor}", "url": url,
                 "description": t["seo_desc"], "educationalLevel": "Umum", "inLanguage": "id",
                 "isAccessibleForFree": True, "provider": PENYEDIA,
                 "isPartOf": {"@type": "CollectionPage", "name": t["judul"], "url": akar}}
    else:
        utama = {"@context": "https://schema.org", "@type": "CollectionPage", "name": t["seo_judul"], "url": akar,
                 "description": t["seo_desc"], "inLanguage": "id", "isAccessibleForFree": True, "publisher": PENYEDIA,
                 "hasPart": [{"@type": "Quiz", "name": f"{t['judul']} Paket {i}",
                              "url": _abs(request, reverse(slug + "_paket", args=[i]))} for i in range(1, 31)]}
    return _ld(utama,
               {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                   {"@type": "ListItem", "position": i, "name": n, "item": u} for i, (n, u) in enumerate(crumbs, 1)]},
               {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
                   {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                   for q, a in FAQ[slug]]})


def index(request, slug, nomor=None):
    f = FORMAT[slug]
    if nomor is not None and not 1 <= nomor <= 30:
        raise Http404
    t = INTERAKTIF[slug]
    return render(request, "utilitas/seleksi.html", {
        "faq": FAQ[slug], "jsonld": _jsonld(request, slug, nomor, t),
        "t": t, "slug": slug, "nomor": nomor, "menit": f["menit"],
        "materi": [{"nama": m, "n": n, "maks": n * 5, "ambang": a} for m, n, a in f["materi"]],
        "jumlah": sum(n for _, n, _ in f["materi"]), "maks": sum(n for _, n, _ in f["materi"]) * 5,
        "paket": [(i, reverse(slug+"_paket", args=[i])) for i in range(1, 31)],
        "bank": bank_web(slug, nomor) if nomor is not None else {},
        "pdf": reverse(slug+"_pdf", args=[nomor]) if nomor else "",
    })


def pembahasan(request, slug, nomor):
    from reportlab.platypus import KeepTogether, Table
    from ukom.pdf_pembahasan import dokumen, gaya, respons_pdf, teks

    groups = bank(slug, nomor)
    section = request.GET.get("materi")
    if section and section not in groups:
        raise Http404
    title = f"Tryout {slug.upper()} · Paket {nomor:02d}"
    style = gaya(INTERAKTIF[slug]["warna"])
    flow = [teks(title, style["judul"])]
    number = 0
    for name, rows in groups.items():
        if section and section != name:
            continue
        for q, opts, why, order, fig, ogs in rows:
            number += 1
            block = [teks(f"{number}. {name} · {q}", style["h2"])]
            if fig:
                block.append(gambar_soal.drawing(fig))
            if ogs:                                # pilihan bergambar: satu baris lima ubin
                block.append(Table([[f"{h}." for h in "ABCDE"], [gambar_soal.drawing(ogs[k], 0.6) for k in order]],
                                   hAlign="LEFT", colWidths=[62] * 5))
                block.append(teks(f"Kunci {'ABCDE'[order.index(0)]} ({opts[0]}) · {why}", style["body"], tebal=True))
                flow.append(KeepTogether(block))
                continue
            for letter, k in zip("ABCDE", order):
                points = f" ({5-k} poin)" if name == "TKP" else ""
                block.append(teks(f"{letter}. {opts[k]}{points}", style["body"]))
            key = "ABCDE"[order.index(0)]
            block.append(teks(f"Kunci {key} · {why}", style["body"], tebal=True))
            flow.append(KeepTogether(block))
    return respons_pdf(dokumen(title, "Kunci dan pembahasan", flow, title),
                       f"{slug}-{nomor:02d}-{section or 'lengkap'}.pdf")
