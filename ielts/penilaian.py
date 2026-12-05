"""Penilaian Listening/Reading: cocokkan jawaban, hitung skor mentah, dan perkirakan band.

Tabel konversi skor mentah → band adalah perkiraan umum yang dipublikasikan untuk IELTS Academic; batas
sebenarnya sedikit berbeda antar-versi ujian, jadi hasilnya ditampilkan sebagai perkiraan.
"""
import re
import unicodedata

from .models import Kelompok

# (skor minimal, band), urut menurun
BAND_LISTENING = [(39, 9), (37, 8.5), (35, 8), (32, 7.5), (30, 7), (26, 6.5), (23, 6), (18, 5.5), (16, 5),
                  (13, 4.5), (10, 4), (8, 3.5), (6, 3), (4, 2.5), (2, 2), (1, 1)]
BAND_READING = [(39, 9), (37, 8.5), (35, 8), (33, 7.5), (30, 7), (27, 6.5), (23, 6), (19, 5.5), (15, 5),
                (13, 4.5), (10, 4), (8, 3.5), (6, 3), (4, 2.5), (2, 2), (1, 1)]
MAKS_PANJANG = 120

PILIHAN_TETAP = {
    Kelompok.TFNG: [('TRUE', 'TRUE'), ('FALSE', 'FALSE'), ('NOT GIVEN', 'NOT GIVEN')],
    Kelompok.YNNG: [('YES', 'YES'), ('NO', 'NO'), ('NOT GIVEN', 'NOT GIVEN')],
}


def band(skor, jenis):
    for batas, b in (BAND_LISTENING if jenis == 'listening' else BAND_READING):
        if skor >= batas:
            return b
    return 0


def normal(teks):
    """Bentuk baku jawaban isian: huruf kecil, tanpa tanda baca tepi, spasi tunggal, angka tanpa pemisah ribuan."""
    t = unicodedata.normalize('NFKC', str(teks or ''))[:MAKS_PANJANG].lower()
    t = t.replace('’', "'").replace('‘', "'")
    t = re.sub(r'(?<=\d),(?=\d{3}\b)', '', t)           # 1,500 → 1500
    t = re.sub(r'[£$€]', '', t)
    t = re.sub(r'[-–—/]', ' ', t)                        # part-time = part time
    t = re.sub(r"[^\w\s'.:]", ' ', t)
    t = re.sub(r'\s+', ' ', t).strip(" .'")
    if re.fullmatch(r'[\d ]+', t):                         # 0412 558 931 = 0412558931
        t = t.replace(' ', '')
    return t


def _cocok(kel, soal, isian):
    if kel.tipe == Kelompok.ISIAN:
        return normal(isian) in {normal(j) for j in soal.jawaban}
    return str(isian or '').strip().upper() in {str(j).upper() for j in soal.jawaban}


def nilai(modul, jawaban):
    """jawaban: {"nomor": "isian"} (pg_multi: {"21": "B", "22": "D"}; urutan tidak penting).

    Mengembalikan skor, band, dan rincian per soal lengkap dengan kunci, alasan, dan bukti.
    """
    jawaban = {str(k): v for k, v in (jawaban or {}).items()} if isinstance(jawaban, dict) else {}
    rincian = []
    for bag in modul.bagian.all():
        for kel in bag.kelompok.all():
            soal = list(kel.soal.all())
            if kel.tipe == Kelompok.PG_MULTI:
                kunci = {str(j).upper() for s in soal for j in s.jawaban}
                dipilih = []
                for s in soal:
                    v = str(jawaban.get(str(s.nomor)) or '').strip().upper()
                    if v and v not in dipilih:
                        dipilih.append(v)
                tepat = sorted(v for v in dipilih if v in kunci)
                salah = sorted(v for v in dipilih if v not in kunci)
                for s in soal:
                    pilih = tepat.pop(0) if tepat else (salah.pop(0) if salah else '')
                    alasan = next((x.alasan for x in soal if pilih and pilih in {str(j).upper() for j in x.jawaban}),
                                  s.alasan)
                    rincian.append({'n': s.nomor, 'isian': pilih, 'benar': pilih in kunci,
                                    'kunci': ' & '.join(sorted(kunci)), 'alasan': alasan, 'bukti': s.bukti})
                continue
            for s in soal:
                isian = str(jawaban.get(str(s.nomor)) or '')[:MAKS_PANJANG]
                rincian.append({'n': s.nomor, 'isian': isian, 'benar': bool(isian.strip()) and _cocok(kel, s, isian),
                                'kunci': ' / '.join(str(j) for j in s.jawaban), 'alasan': s.alasan, 'bukti': s.bukti})
    rincian.sort(key=lambda r: r['n'])
    skor = sum(r['benar'] for r in rincian)
    return {'skor': skor, 'total': len(rincian), 'band': band(round(skor * 40 / len(rincian)), modul.jenis) if rincian else None,
            'rincian': rincian}
