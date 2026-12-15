"""PDF kunci jawaban dan pembahasan setelah ujian latihan (ukom, juga dipakai IELTS Practice).

Jawaban per soal tetap tidak disimpan di server: `selesai` mengembalikan URL PDF yang memuat jawaban peserta
dalam token bertanda tangan (django.core.signing). PDF dibuat ulang dari token itu setiap kali diunduh, jadi
peserta yang tidak sengaja memuat ulang halaman cukup membuka URL yang disimpan peramban (localStorage).
"""
import io
from datetime import datetime, timezone as dt_timezone
from xml.sax.saxutils import escape

from django.core import signing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from isoseismal.pdf import FONT, FONT_BOLD, _fonts

from .sertifikat import WIT, tanggal

UMUR_TOKEN = 365 * 86400
LEBAR = A4[0] - 3.6 * cm
ABU = colors.HexColor('#64748b')
HIJAU, MERAH, KUNING = colors.HexColor('#15803d'), colors.HexColor('#b91c1c'), colors.HexColor('#a16207')
LATAR = {'ok': colors.HexColor('#dcfce7'), 'no': colors.HexColor('#fee2e2'), 'sebagian': colors.HexColor('#fef3c7')}
SALT_UKOM = 'ukom-pembahasan-pdf'


# --- token -----------------------------------------------------------------------------------------------

def buat_token(salt, nomor, jawaban, extra=None):
    d = {'n': nomor, 'j': jawaban if isinstance(jawaban, dict) else {}, 'w': int(datetime.now(dt_timezone.utc).timestamp())}
    d.update(extra or {})
    return signing.dumps(d, salt=salt, compress=True)


def baca_token(salt, token, nomor, **cocok):
    """Isi token bila sah dan untuk ujian yang sama; selain itu None."""
    try:
        d = signing.loads(token or '', salt=salt, max_age=UMUR_TOKEN)
    except signing.BadSignature:
        return None
    if not isinstance(d, dict) or d.get('n') != nomor or any(d.get(k) != v for k, v in cocok.items()):
        return None
    return d


def waktu_token(d):
    w = datetime.fromtimestamp(int(d.get('w') or 0), dt_timezone.utc).astimezone(WIT)
    return f'{tanggal(w)}, {w:%H:%M} WIT'


# --- gaya dan alat bantu ---------------------------------------------------------------------------------

def gaya(aksen='#0f766e'):
    _fonts()
    a = colors.HexColor(aksen)
    body = ParagraphStyle('body', fontName=FONT, fontSize=9, leading=12.5, spaceAfter=3)
    return {
        'aksen': a,
        'judul': ParagraphStyle('judul', parent=body, fontName=FONT_BOLD, fontSize=15, leading=19, textColor=a, spaceAfter=2),
        'meta': ParagraphStyle('meta', parent=body, fontSize=8.5, textColor=ABU, spaceAfter=8),
        'h': ParagraphStyle('h', parent=body, fontName=FONT_BOLD, fontSize=11.5, leading=15, textColor=a,
                            spaceBefore=10, spaceAfter=4),
        'h2': ParagraphStyle('h2', parent=body, fontName=FONT_BOLD, fontSize=9.5, leading=13, spaceBefore=6),
        'body': body,
        'kepala': ParagraphStyle('kepala', parent=body, fontName=FONT_BOLD, fontSize=9, leading=12, borderPadding=(3, 5, 3, 5),
                                 spaceBefore=9, spaceAfter=5),
        'opsi': ParagraphStyle('opsi', parent=body, leftIndent=24, firstLineIndent=-14, spaceAfter=1.5),
        'bahas': ParagraphStyle('bahas', parent=body, fontSize=8.6, leading=12, leftIndent=10, backColor=colors.HexColor('#f8fafc'),
                                borderColor=colors.HexColor('#e2e8f0'), borderWidth=0.5, borderPadding=5, spaceBefore=4, spaceAfter=4),
        'bukti': ParagraphStyle('bukti', parent=body, fontSize=8.4, leading=11.5, leftIndent=10, textColor=colors.HexColor('#475569')),
        'catatan': ParagraphStyle('catatan', parent=body, fontSize=7.8, leading=10.5, textColor=ABU),
        'sel': ParagraphStyle('sel', parent=body, fontSize=8.5, leading=11, spaceAfter=0),
    }


def teks(s, st, tebal=False, warna=None):
    """Paragraph dari teks biasa (di-escape); baris baru dipertahankan."""
    t = escape(str(s or '')).replace('\n', '<br/>')
    if tebal:
        t = f'<b>{t}</b>'
    if warna:
        t = f'<font color="{warna}">{t}</font>'
    return Paragraph(t, st)


def kepala_soal(label, status, kelas, st):
    warna = {'ok': '#15803d', 'no': '#b91c1c', 'sebagian': '#a16207'}[kelas]
    p = ParagraphStyle('k' + kelas, parent=st['kepala'], backColor=LATAR[kelas])
    return Paragraph(f'{escape(label)} <font color="{warna}">· {escape(status)}</font>', p)


def tabel(baris, lebar, st, kepala=True):
    data = [[c if not isinstance(c, str) else Paragraph(escape(c), st['sel']) for c in r] for r in baris]
    skala = LEBAR / sum(lebar)
    t = Table(data, colWidths=[w * skala for w in lebar], repeatRows=1 if kepala else 0)
    gaya_t = [('LINEBELOW', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
              ('TOPPADDING', (0, 0), (-1, -1), 3), ('BOTTOMPADDING', (0, 0), (-1, -1), 3)]
    if kepala:
        gaya_t.append(('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e2e8f0')))
    t.setStyle(TableStyle(gaya_t))
    return t


def dokumen(judul, subjek, alur, kaki):
    """Bangun PDF A4 tegak; `kaki` tampil di kiri bawah setiap halaman bersama nomor halaman."""
    buf = io.BytesIO()

    def halaman(c, doc):
        c.saveState()
        c.setFont(FONT, 7)
        c.setFillColor(ABU)
        c.drawString(1.8 * cm, 1.1 * cm, kaki)
        c.drawRightString(A4[0] - 1.8 * cm, 1.1 * cm, f'Halaman {doc.page}')
        c.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.6 * cm,
                            bottomMargin=1.7 * cm, title=judul, subject=subjek, author='Stasiun Geofisika Kelas I Jayapura')
    doc.build(alur, onFirstPage=halaman, onLaterPages=halaman)
    return buf.getvalue()


def respons_pdf(pdf, nama_berkas):
    from django.http import HttpResponse
    r = HttpResponse(pdf, content_type='application/pdf')
    r['Content-Disposition'] = f'attachment; filename="{nama_berkas}"'
    r['X-Robots-Tag'] = 'noindex'
    r['Cache-Control'] = 'private, max-age=0'
    return r


def _angka(x):
    return f'{x:.1f}'.replace('.', ',')


# --- uji kompetensi --------------------------------------------------------------------------------------

def buat_ukom(paket, hasil, d, nama=None, aksen='#0f766e'):
    """PDF nilai, kunci, dan pembahasan satu paket ukom. `hasil` dari penilaian.nilai()."""
    from .models import Soal
    st = gaya(aksen)
    soal = {s.nomor: s for s in paket.soal.all()}
    komp = dict(Soal.KOMPETENSI)
    alur = [
        teks(f'Kunci Jawaban dan Pembahasan · Paket {paket.nomor}', st['judul']),
        teks(f'{paket.judul}', st['h2']),
        teks(f'Latihan uji kompetensi kenaikan jenjang {paket.get_jabatan_display()} ke {paket.get_jenjang_display()}'
             f'{" · " + nama if nama else ""} · dikerjakan {waktu_token(d)}', st['meta']),
    ]
    status = 'Memenuhi' if hasil['lulus'] else 'Belum memenuhi'
    alur.append(tabel([
        ['Komponen', 'Perolehan', 'Nilai'],
        [f'Teknis (bobot {hasil["bobot_teknis"]}%)', f'{hasil["teknis"]["benar"]} dari {hasil["teknis"]["total"]} benar',
         _angka(hasil['teknis']['nilai'])],
        ['Manajerial', f'{hasil["manajerial"]["poin"]} dari {hasil["manajerial"]["maks"]} poin', _angka(hasil['manajerial']['nilai'])],
        ['Sosial kultural', f'{hasil["sosial_kultural"]["poin"]} dari {hasil["sosial_kultural"]["maks"]} poin',
         _angka(hasil['sosial_kultural']['nilai'])],
        [teks('Nilai akhir', st['sel'], tebal=True), teks(f'{status} nilai minimal {hasil["minimal"]}', st['sel'], tebal=True,
                                                         warna='#15803d' if hasil['lulus'] else '#b91c1c'),
         teks(_angka(hasil['akhir']), st['sel'], tebal=True)],
    ], [5, 6, 2], st))
    alur.append(teks(f'Dijawab {hasil["dijawab"]} dari {len(hasil["rincian"])} soal. Nilai akhir = {hasil["bobot_teknis"]}% × teknis + '
                     f'{100 - hasil["bobot_teknis"]}% × gabungan manajerial dan sosial kultural '
                     f'({_angka(hasil["manajerial_sosial"])}).', st['catatan']))
    if hasil['topik']:
        alur.append(teks('Nilai teknis per topik', st['h2']))
        alur.append(tabel([['Topik', 'Benar']] + [[t['topik'], f'{t["benar"]} / {t["total"]}']
                                                  for t in sorted(hasil['topik'], key=lambda t: t['benar'] / t['total'])],
                          [10, 2], st))

    bagian = None
    for r in hasil['rincian']:
        s = soal.get(r['n'])
        if s is None:
            continue
        if r['kompetensi'] != bagian:
            bagian = r['kompetensi']
            alur.append(teks(f'Soal {komp.get(bagian, bagian)}', st['h']))
        teknis = r['kompetensi'] == Soal.TEKNIS
        if teknis:
            kelas = 'ok' if r['poin'] else 'no'
            stt = ('Benar' if r['poin'] else f'Salah · jawaban Anda {r["pilih"]}') if r['pilih'] else 'Tidak dijawab'
            stt += f' · kunci {r["kunci"]}'
        else:
            kelas = 'ok' if r['poin'] == r['maks'] else ('sebagian' if r['poin'] else 'no')
            stt = (f'Pilihan Anda {r["pilih"]} · {r["poin"]} dari {r["maks"]} poin' if r['pilih'] else 'Tidak dijawab · 0 poin')
            stt += f' · terbaik {r["kunci"]}'
        item = [kepala_soal(f'Soal {r["n"]}', stt, kelas, st), teks(s.teks, st['body'])]
        for h, isi in s.opsi:
            tanda, warna = '', None
            if h == r['kunci']:
                tanda, warna = '  ✓ kunci' if teknis else '  ✓ terbaik', '#15803d'
            elif h == r['pilih']:
                warna = '#b91c1c'
            if h == r['pilih']:
                tanda += '  ← jawaban Anda'
            poin = '' if teknis else f'  [{r["nilai"].get(h, 0)} poin]'
            t = f'<b>{escape(h)}.</b> {escape(str(isi))}{escape(poin)}'
            if tanda:
                t += f'<b>{escape(tanda)}</b>'
            item.append(Paragraph(f'<font color="{warna}">{t}</font>' if warna else t, st['opsi']))
        item.append(Paragraph(f'<b>Pembahasan.</b> {escape(r["pembahasan"] or "")}'.replace('\n', '<br/>'), st['bahas']))
        alur.append(KeepTogether(item))              # kepala soal tidak terpisah dari isinya di akhir halaman

    alur += [Spacer(1, 10), teks('Latihan tidak resmi dari Stasiun Geofisika Kelas I Jayapura. Soal resmi uji kompetensi JF MKG '
                                 'disusun dan diselenggarakan Pusbin JF MKG. Unduh ulang PDF ini dari tautan yang sama.', st['catatan'])]
    return dokumen(f'Pembahasan Latihan Uji Kompetensi Paket {paket.nomor}', paket.judul, alur,
                   f'Latihan Uji Kompetensi · Paket {paket.nomor} · stageof-jayapura.bmkg.go.id/utilitas/ukom/')
