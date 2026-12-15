"""PDF kunci jawaban dan pembahasan IELTS Listening/Reading (lihat ukom/pdf_pembahasan.py untuk token dan gaya).

Isi: skor dan perkiraan band, lalu per part/passage setiap kelompok soal (instruksi, konten isian, pilihan)
dengan jawaban peserta, kunci, alasan, dan bukti; Listening ditutup dengan transkrip audio.
"""
import re
from xml.sax.saxutils import escape

from reportlab.platypus import KeepTogether, Paragraph, Spacer

from ukom import pdf_pembahasan as u

from .models import Kelompok

SALT = 'ielts-pembahasan-pdf'
NAMA_BAGIAN = {'listening': 'Part', 'reading': 'Passage'}


def _isi(s):
    """Escape teks lalu ganti {n} dengan tempat jawaban bernomor."""
    return re.sub(r'\{(\d+)\}', r'<b>(\1) ________</b>', escape(str(s or '')))


def _konten(kel, st):
    out, tabel = [], []

    def tutup():
        if tabel:
            lebar = max(len(r) for r in tabel)
            baris = [[Paragraph(_isi(c), st['sel']) for c in r] + [''] * (lebar - len(r)) for r in tabel]
            out.append(u.tabel(baris, [1] * lebar, st))
            out.append(Spacer(1, 4))
            tabel.clear()

    for b in (kel.konten or '').splitlines():
        b = b.rstrip()
        if '|' in b:
            tabel.append([c.strip() for c in b.split('|')])
            continue
        tutup()
        if b.startswith('# '):
            out.append(Paragraph(_isi(b[2:]), st['h2']))
        elif b.startswith('- '):
            out.append(Paragraph('• ' + _isi(b[2:]), st['opsi']))
        elif b.strip():
            out.append(Paragraph(_isi(b), st['body']))
    tutup()
    return out


def _hasil_soal(r, st):
    if r['benar']:
        status = 'Benar'
    else:
        status = f'Salah · jawaban Anda: {r["isian"]}' if r['isian'] else 'Tidak dijawab'
    alur = [u.kepala_soal(f'Q{r["n"]}', f'{status} · kunci: {r["kunci"]}', 'ok' if r['benar'] else 'no', st)]
    return alur


def _bahas(r, st):
    alur = [Paragraph(f'<b>Pembahasan.</b> {escape(r["alasan"] or "")}', st['bahas'])]
    if r.get('bukti'):
        alur.append(Paragraph(f'Bukti: <i>“{escape(r["bukti"])}”</i>', st['bukti']))
    return alur


def buat(modul, hasil, d, naskah=None, nama=None, aksen='#4338ca'):
    st = u.gaya(aksen)
    per = {r['n']: r for r in hasil['rincian']}
    jenis = modul.jenis
    nm = modul.get_jenis_display()
    alur = [
        u.teks(f'IELTS {nm} Practice Test {modul.ujian.nomor} · Answer Key & Explanations', st['judul']),
        u.teks(f'{modul.ujian.judul}{" · " + nama if nama else ""} · dikerjakan {u.waktu_token(d)}', st['meta']),
    ]
    benar_bagian = []
    for bag in modul.bagian.all():
        no = [s.nomor for k in bag.kelompok.all() for s in k.soal.all()]
        benar_bagian.append([f'{NAMA_BAGIAN[jenis]} {bag.nomor}', f'{sum(per[n]["benar"] for n in no if n in per)} / {len(no)}'])
    alur.append(u.tabel([['Bagian', 'Benar']] + benar_bagian +
                        [[u.teks('Total', st['sel'], tebal=True),
                          u.teks(f'{hasil["skor"]} / {hasil["total"]} · perkiraan band {hasil["band"]}', st['sel'], tebal=True)]],
                        [6, 6], st))
    alur.append(u.teks('Band diperkirakan dari tabel konversi skor IELTS Academic yang umum dipublikasikan; batas sebenarnya '
                       'sedikit berbeda antar-versi ujian.', st['catatan']))

    for bag in modul.bagian.all():
        alur.append(u.teks(f'{NAMA_BAGIAN[jenis]} {bag.nomor}{": " + bag.judul if bag.judul else ""}', st['h']))
        if bag.konteks:
            alur.append(u.teks(bag.konteks, st['catatan']))
        for kel in bag.kelompok.all():
            soal = list(kel.soal.all())
            if not soal:
                continue
            rentang = f'{soal[0].nomor}–{soal[-1].nomor}' if len(soal) > 1 else str(soal[0].nomor)
            alur.append(u.teks(f'Questions {rentang}', st['h2']))
            alur.append(u.teks(kel.instruksi, st['body']))
            if kel.judul:
                alur.append(u.teks(kel.judul, st['body'], tebal=True))
            if kel.konten:
                alur += _konten(kel, st)
            if kel.opsi:
                alur += [Paragraph(f'<b>{escape(str(h))}</b>  {escape(str(t))}', st['opsi']) for h, t in kel.opsi]
            if kel.tipe == Kelompok.PG_MULTI:
                for s in soal:
                    if s.nomor in per:
                        alur.append(KeepTogether(_hasil_soal(per[s.nomor], st) + _bahas(per[s.nomor], st)))
                continue
            for s in soal:
                r = per.get(s.nomor)
                if r is None:
                    continue
                item = _hasil_soal(r, st)
                if s.teks:
                    item.append(Paragraph(_isi(s.teks), st['body']))
                if s.opsi:
                    kunci = {k.strip().upper() for k in r['kunci'].split(' / ')}
                    for h, t in s.opsi:
                        isi = f'<b>{escape(str(h))}.</b> {escape(str(t))}'
                        if str(h).upper() in kunci:
                            isi = f'<font color="#15803d">{isi} <b>✓</b></font>'
                        elif str(h).upper() == r['isian'].strip().upper():
                            isi = f'<font color="#b91c1c">{isi} <b>← jawaban Anda</b></font>'
                        item.append(Paragraph(isi, st['opsi']))
                alur.append(KeepTogether(item + _bahas(r, st)))

    if naskah:
        alur.append(u.teks('Transkrip audio', st['h']))
        for bag in naskah:
            alur.append(u.teks(f'Part {bag["nomor"]}', st['h2']))
            if bag.get('konteks'):
                alur.append(u.teks(bag['konteks'], st['catatan']))
            for b in bag['baris']:
                alur.append(Paragraph(f'<b>{escape(b["nama"])}:</b> {escape(b["teks"])}', st['body']))

    alur += [Spacer(1, 10), u.teks('Latihan tidak resmi dari Stasiun Geofisika Kelas I Jayapura, tidak berafiliasi dengan '
                                   'British Council, IDP, atau Cambridge. Unduh ulang PDF ini dari tautan yang sama.', st['catatan'])]
    return u.dokumen(f'IELTS {nm} Practice Test {modul.ujian.nomor} – Answer Key', 'Kunci jawaban dan pembahasan', alur,
                     f'IELTS Practice · {nm} Test {modul.ujian.nomor} · stageof-jayapura.bmkg.go.id/utilitas/ielts/')
