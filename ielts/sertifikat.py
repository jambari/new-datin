"""PDF sertifikat latihan IELTS Practice (A4 mendatar), dibuat saat diunduh. Memakai pola ukom/sertifikat.py.

Hanya memuat band Listening dan Reading (dinilai otomatis). Teksnya menegaskan bahwa ini bukan Test Report Form
IELTS dan tidak berafiliasi dengan pemilik IELTS.
"""
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

from isoseismal.pdf import FONT, FONT_BOLD, _fonts
from ukom.sertifikat import PENYELENGGARA, WIT, _qr, _tengah

CATATAN = ('Practice certificate for a self-study mock test written by BMKG Jayapura in the IELTS Academic format. '
           'Bands are estimates from a raw-score conversion table.',
           'This is not an IELTS Test Report Form and is not affiliated with British Council, IDP, or Cambridge. '
           'IELTS is a trademark of its owners.')


def tanggal_en(dt):
    dt = dt.astimezone(WIT)
    return f'{dt.day} {dt:%B %Y}'


def _band(x):
    return f'{float(x):.1f}'


def buat(s, url_cek, warna='#be123c', warna_modul=None):
    _fonts()
    u, li, re_ = s.ujian, s.listening, s.reading
    warna_modul = warna_modul or {}
    buf = io.BytesIO()
    W, H = landscape(A4)
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setTitle(f'Practice Certificate {s.nomor}')
    c.setAuthor(PENYELENGGARA)
    c.setSubject(f'IELTS Academic Practice Test {u.nomor}')
    aksen = colors.HexColor(warna)
    abu = colors.HexColor('#475569')

    c.setStrokeColor(aksen)
    c.setLineWidth(4)
    c.rect(1.0 * cm, 1.0 * cm, W - 2.0 * cm, H - 2.0 * cm)
    c.setLineWidth(0.8)
    c.rect(1.35 * cm, 1.35 * cm, W - 2.7 * cm, H - 2.7 * cm)
    c.setFillColor(aksen)
    c.rect(1.35 * cm, H - 2.35 * cm, W - 2.7 * cm, 1.0 * cm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont(FONT_BOLD, 10)
    c.drawCentredString(W / 2, H - 2.0 * cm, 'ACADEMIC ENGLISH PRACTICE · IELTS FORMAT MOCK TEST')

    lebar = W - 6 * cm
    _tengah(c, 'CERTIFICATE OF PRACTICE', H - 4.3 * cm, FONT_BOLD, 28, aksen)
    _tengah(c, f'No. {s.nomor}', H - 5.1 * cm, FONT, 10, abu)
    _tengah(c, 'This is to certify that', H - 6.4 * cm, FONT, 12, abu)
    _tengah(c, s.nama, H - 7.7 * cm, FONT_BOLD, 26, colors.black, lebar)
    c.setStrokeColor(colors.HexColor('#cbd5e1'))
    c.setLineWidth(0.6)
    c.line(W / 2 - 9 * cm, H - 8.15 * cm, W / 2 + 9 * cm, H - 8.15 * cm)
    _tengah(c, f'has completed the Listening and Reading modules of Practice Test {u.nomor}: {u.judul}',
            H - 9.2 * cm, FONT, 13, colors.black, lebar)
    _tengah(c, 'timed computer-based mock test in the IELTS Academic format, scored automatically',
            H - 9.95 * cm, FONT, 11, abu, lebar)

    kolom = [('Listening', li, warna_modul.get('listening', '#0e7490')),
             ('Reading', re_, warna_modul.get('reading', '#4338ca'))]
    kw, kh = 5.6 * cm, 2.1 * cm
    x0 = W / 2 - kw * len(kolom) / 2
    y0 = H - 13.0 * cm
    for i, (label, p, w) in enumerate(kolom):
        x = x0 + i * kw
        c.setFillColor(colors.HexColor(w))
        c.rect(x + 0.15 * cm, y0, kw - 0.3 * cm, kh, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont(FONT, 9)
        c.drawCentredString(x + kw / 2, y0 + kh - 0.5 * cm, f'{label} · {p.skor}/{p.total} correct')
        c.setFont(FONT_BOLD, 22)
        c.drawCentredString(x + kw / 2, y0 + 0.45 * cm, f'Band {_band(p.band)}')
    _tengah(c, 'Writing and Speaking are self-assessed on the site and are not included.',
            y0 - 0.6 * cm, FONT, 8.5, abu)

    c.setFillColor(colors.black)
    c.setFont(FONT, 10)
    kiri = 2.6 * cm
    c.drawString(kiri, 4.1 * cm, f'Jayapura, {tanggal_en(s.waktu)}')
    c.setFont(FONT_BOLD, 11)
    c.drawString(kiri, 3.5 * cm, PENYELENGGARA)
    c.setFont(FONT, 8.5)
    c.setFillColor(abu)
    c.drawString(kiri, 3.0 * cm, 'Practice provider · stageof-jayapura.bmkg.go.id/utilitas/ielts/')

    q = 3.0 * cm
    c.drawImage(_qr(url_cek), W - 2.6 * cm - q, 2.55 * cm, q, q)
    c.setFont(FONT, 7)
    c.drawRightString(W - 2.6 * cm, 2.15 * cm, 'Scan to verify')

    c.setFont(FONT, 7)
    c.setFillColor(abu)
    c.drawCentredString(W / 2, 1.95 * cm, CATATAN[0])
    c.drawCentredString(W / 2, 1.6 * cm, CATATAN[1])
    c.showPage()
    c.save()
    return buf.getvalue()
