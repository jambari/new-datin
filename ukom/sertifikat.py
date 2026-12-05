"""PDF sertifikat latihan uji kompetensi (A4 mendatar), dibuat langsung saat diunduh; tidak ada berkas tersimpan.

Pola huruf mengikuti isoseismal/pdf.py (DejaVu Sans dari matplotlib). QR menuju halaman verifikasi publik.
Teks sertifikat menegaskan bahwa ini hasil latihan mandiri, bukan sertifikat uji kompetensi resmi.
"""
import io
from zoneinfo import ZoneInfo

import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from django.utils import timezone

from isoseismal.pdf import FONT, FONT_BOLD, _fonts

WIT = ZoneInfo('Asia/Jayapura')
BULAN = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober',
         'November', 'Desember']
PENYELENGGARA = 'Stasiun Geofisika Kelas I Jayapura'
CATATAN = ('Sertifikat ini menyatakan hasil latihan mandiri pada simulasi uji kompetensi berbasis komputer.',
           'Bukan sertifikat uji kompetensi resmi dan bukan rekomendasi Instansi Pembina JF MKG.')


def tanggal(dt):
    dt = dt.astimezone(WIT) if timezone.is_aware(dt) else dt
    return f'{dt.day} {BULAN[dt.month - 1]} {dt.year}'


def _angka(x):
    return f'{x:.2f}'.replace('.', ',')


def _qr(url):
    img = qrcode.make(url, box_size=8, border=1)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return ImageReader(buf)


def _tengah(c, teks, y, font, ukuran, warna=colors.black, lebar_maks=None):
    """Tulis teks di tengah; perkecil huruf bila melebihi lebar_maks."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    W = c._pagesize[0]
    if lebar_maks:
        while ukuran > 8 and stringWidth(teks, font, ukuran) > lebar_maks:
            ukuran -= 0.5
    c.setFont(font, ukuran)
    c.setFillColor(warna)
    c.drawCentredString(W / 2, y, teks)


def buat(sertifikat, url_cek, warna='#0f766e'):
    """Kembalikan bytes PDF untuk satu Sertifikat."""
    _fonts()
    s, p, c_ = sertifikat, sertifikat.paket, sertifikat.percobaan
    buf = io.BytesIO()
    W, H = landscape(A4)
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setTitle(f'Sertifikat Latihan {s.nomor}')
    c.setAuthor(PENYELENGGARA)
    c.setSubject(f'Latihan Uji Kompetensi Paket {p.nomor}')
    aksen = colors.HexColor(warna)
    abu = colors.HexColor('#475569')

    # bingkai
    c.setStrokeColor(aksen)
    c.setLineWidth(4)
    c.rect(1.0 * cm, 1.0 * cm, W - 2.0 * cm, H - 2.0 * cm)
    c.setLineWidth(0.8)
    c.rect(1.35 * cm, 1.35 * cm, W - 2.7 * cm, H - 2.7 * cm)
    c.setFillColor(aksen)
    c.rect(1.35 * cm, H - 2.35 * cm, W - 2.7 * cm, 1.0 * cm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont(FONT_BOLD, 10)
    c.drawCentredString(W / 2, H - 2.0 * cm, 'LATIHAN UJI KOMPETENSI JABATAN FUNGSIONAL BIDANG MKG')

    lebar = W - 6 * cm
    _tengah(c, 'SERTIFIKAT LATIHAN', H - 4.3 * cm, FONT_BOLD, 30, aksen)
    _tengah(c, f'Nomor {s.nomor}', H - 5.1 * cm, FONT, 10, abu)
    _tengah(c, 'diberikan kepada', H - 6.4 * cm, FONT, 12, abu)
    _tengah(c, s.nama, H - 7.7 * cm, FONT_BOLD, 26, colors.black, lebar)
    c.setStrokeColor(colors.HexColor('#cbd5e1'))
    c.setLineWidth(0.6)
    c.line(W / 2 - 9 * cm, H - 8.15 * cm, W / 2 + 9 * cm, H - 8.15 * cm)
    _tengah(c, f'yang telah menyelesaikan Paket {p.nomor}: {p.judul}', H - 9.2 * cm, FONT, 13, colors.black, lebar)
    _tengah(c, f'simulasi uji kompetensi kenaikan jenjang {p.get_jabatan_display()} ke {p.get_jenjang_display()}',
            H - 9.95 * cm, FONT, 11, abu, lebar)
    _tengah(c, f'dengan nilai akhir {_angka(c_.nilai_akhir)} dan dinyatakan memenuhi nilai minimal {c_.minimal}',
            H - 10.7 * cm, FONT_BOLD, 12, colors.black, lebar)

    # rincian nilai
    kolom = [('Teknis', c_.nilai_teknis), ('Manajerial', c_.nilai_manajerial),
             ('Sosial kultural', c_.nilai_sosial), ('Nilai akhir', c_.nilai_akhir)]
    kw, kh = 4.2 * cm, 1.55 * cm
    x0 = W / 2 - kw * len(kolom) / 2
    y0 = H - 12.9 * cm
    for i, (label, nilai) in enumerate(kolom):
        x = x0 + i * kw
        akhir = i == len(kolom) - 1
        c.setFillColor(aksen if akhir else colors.HexColor('#f1f5f9'))
        c.setStrokeColor(colors.white)
        c.rect(x + 0.1 * cm, y0, kw - 0.2 * cm, kh, stroke=0, fill=1)
        c.setFillColor(colors.white if akhir else abu)
        c.setFont(FONT, 8.5)
        c.drawCentredString(x + kw / 2, y0 + kh - 0.5 * cm, label)
        c.setFillColor(colors.white if akhir else colors.black)
        c.setFont(FONT_BOLD, 15)
        c.drawCentredString(x + kw / 2, y0 + 0.3 * cm, _angka(nilai))

    # kaki: tanggal, penyelenggara, QR
    c.setFillColor(colors.black)
    c.setFont(FONT, 10)
    kiri = 2.6 * cm
    c.drawString(kiri, 4.1 * cm, f'Jayapura, {tanggal(c_.waktu)}')
    c.setFont(FONT_BOLD, 11)
    c.drawString(kiri, 3.5 * cm, PENYELENGGARA)
    c.setFont(FONT, 8.5)
    c.setFillColor(abu)
    c.drawString(kiri, 3.0 * cm, 'Penyusun latihan · stageof-jayapura.bmkg.go.id/utilitas/ukom/')

    q = 3.0 * cm
    c.drawImage(_qr(url_cek), W - 2.6 * cm - q, 2.55 * cm, q, q)
    c.setFont(FONT, 7)
    c.drawRightString(W - 2.6 * cm, 2.15 * cm, 'Pindai untuk memeriksa keaslian')

    c.setFont(FONT, 7.5)
    c.setFillColor(abu)
    c.drawCentredString(W / 2, 1.95 * cm, CATATAN[0])
    c.drawCentredString(W / 2, 1.6 * cm, CATATAN[1])
    c.showPage()
    c.save()
    return buf.getvalue()
