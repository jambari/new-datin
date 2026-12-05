"""Penilaian paket latihan uji kompetensi.

Bobot dan nilai minimal kelulusan mengacu pada pola SE Kepala BKN Nomor 1 Tahun 2026 (panduan uji kompetensi
JF Manajemen ASN), karena pedoman resmi uji kompetensi JF MKG belum diterbitkan. Ini latihan, bukan penilaian resmi.

  nilai teknis      = jumlah benar / jumlah soal teknis × 100
  nilai manajerial  = jumlah poin / (5 × jumlah soal) × 100     (sama untuk sosial kultural; tidak dijawab = 0)
  nilai akhir       = bobot_teknis × teknis + (1 − bobot_teknis) × gabungan manajerial & sosial kultural
"""
from .models import Soal

# persen bobot kompetensi teknis per jenjang yang dituju; sisanya manajerial dan sosial kultural
BOBOT_TEKNIS = {'mahir': 75, 'penyelia': 70, 'ahli_muda': 70, 'ahli_madya': 65, 'ahli_utama': 65}
POIN_MAKS = 5


def nilai_minimal(jenjang):
    return 80 if jenjang == 'ahli_utama' else 70


def _bulat(x):
    return round(x, 2)


def nilai(paket, jawaban):
    """jawaban: {"nomor": "huruf"}. Kembalikan ringkasan nilai dan rincian per soal (kunci + pembahasan)."""
    jawaban = jawaban if isinstance(jawaban, dict) else {}
    teknis_benar = teknis_n = 0
    poin = {Soal.MANAJERIAL: 0, Soal.SOSIAL: 0}
    jumlah = {Soal.MANAJERIAL: 0, Soal.SOSIAL: 0}
    topik = {}
    rincian = []
    for s in paket.soal.all():
        pilih = str(jawaban.get(str(s.nomor), '')).strip().upper()[:1]
        if pilih and pilih not in s.nilai and pilih not in {h for h, _ in s.opsi}:
            pilih = ''
        p = int(s.nilai.get(pilih, 0)) if pilih else 0
        if s.kompetensi == Soal.TEKNIS:
            teknis_n += 1
            teknis_benar += p
            t = topik.setdefault(s.topik, [0, 0])
            t[0] += p
            t[1] += 1
            kunci = next(iter(s.nilai), '')
            maks = 1
        else:
            jumlah[s.kompetensi] += 1
            poin[s.kompetensi] += p
            kunci = max(s.nilai, key=lambda h: s.nilai[h]) if s.nilai else ''
            maks = POIN_MAKS
        rincian.append({'n': s.nomor, 'kompetensi': s.kompetensi, 'pilih': pilih, 'kunci': kunci, 'poin': p,
                        'maks': maks, 'nilai': s.nilai if s.kompetensi != Soal.TEKNIS else {},
                        'pembahasan': s.pembahasan})

    def persen(a, b):
        return a / b * 100 if b else 0.0

    n_teknis = persen(teknis_benar, teknis_n)
    n_man = persen(poin[Soal.MANAJERIAL], POIN_MAKS * jumlah[Soal.MANAJERIAL])
    n_sos = persen(poin[Soal.SOSIAL], POIN_MAKS * jumlah[Soal.SOSIAL])
    total_ms = jumlah[Soal.MANAJERIAL] + jumlah[Soal.SOSIAL]
    n_ms = persen(poin[Soal.MANAJERIAL] + poin[Soal.SOSIAL], POIN_MAKS * total_ms)
    bobot = BOBOT_TEKNIS.get(paket.jenjang, 70)
    akhir = (bobot * n_teknis + (100 - bobot) * n_ms) / 100
    minimal = nilai_minimal(paket.jenjang)
    return {
        'teknis': {'benar': teknis_benar, 'total': teknis_n, 'nilai': _bulat(n_teknis)},
        'manajerial': {'poin': poin[Soal.MANAJERIAL], 'maks': POIN_MAKS * jumlah[Soal.MANAJERIAL], 'nilai': _bulat(n_man)},
        'sosial_kultural': {'poin': poin[Soal.SOSIAL], 'maks': POIN_MAKS * jumlah[Soal.SOSIAL], 'nilai': _bulat(n_sos)},
        'manajerial_sosial': _bulat(n_ms),
        'bobot_teknis': bobot,
        'akhir': _bulat(akhir),
        'minimal': minimal,
        'lulus': akhir >= minimal,
        'dijawab': sum(1 for r in rincian if r['pilih']),
        'topik': [{'topik': k, 'benar': v[0], 'total': v[1]} for k, v in topik.items()],
        'rincian': rincian,
    }
