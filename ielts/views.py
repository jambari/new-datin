"""Halaman IELTS Practice: daftar ujian, ringkasan satu ujian, halaman ujian per modul, dan penilaian.

Halaman ujian tidak memuat kunci, alasan, naskah Listening, maupun jawaban model. Semuanya baru dikirim oleh
`selesai` (POST) setelah peserta menyelesaikan modul, lalu ditampilkan di bawah setiap soal oleh JavaScript.
"""
import json
import re

from django.conf import settings
from django.db.models import Prefetch
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from berita.sanitize import clean_html
from ukom import peserta as akun
from ukom import sertifikat as srt_ukom
from utilitas.views import _abs, _interaktif, _ld, PENYEDIA

from . import pdf_pembahasan as pdfb, penilaian, peserta as psr, sertifikat as srt
from ukom import pdf_pembahasan as pdf_umum
from .models import Bagian, Kelompok, Modul, Percobaan, Sertifikat, Soal, Ujian

SUMBER_RESMI = [
    ('IELTS.org – Sample test questions', 'https://ielts.org/take-a-test/preparation-resources/sample-test-questions',
     'Contoh soal resmi keempat modul dari pemilik IELTS (British Council, IDP, Cambridge).'),
    ('British Council – Free practice tests', 'https://takeielts.britishcouncil.org/take-ielts/prepare',
     'Tes latihan gratis, kursus persiapan, dan webinar dari British Council.'),
    ('IDP IELTS – Prepare', 'https://ielts.idp.com/prepare',
     'Tes latihan, video tips, dan materi persiapan gratis dari IDP.'),
    ('Cambridge English – IELTS preparation', 'https://www.cambridgeenglish.org/exams-and-tests/ielts/preparation/',
     'Materi persiapan dan contoh soal dari Cambridge University Press & Assessment.'),
]
NAMA_BAGIAN = {'listening': 'Part', 'reading': 'Passage', 'writing': 'Task', 'speaking': 'Part'}
WARNA = {'listening': '#0e7490', 'reading': '#4338ca', 'writing': '#b45309', 'speaking': '#be185d'}
DESKRIPSI = {
    'listening': '4 part · 40 soal · ±30 menit audio',
    'reading': '3 bacaan Academic · 40 soal · 60 menit',
    'writing': 'Task 1 grafik + Task 2 esai · 60 menit',
    'speaking': 'Part 1–3 · ±14 menit · rekam suara Anda',
}


def _t():
    return _interaktif('ielts')


def faq_ielts():
    return [
        ('Apakah IELTS Practice ini gratis?',
         'Ya, gratis tanpa daftar. Semua soal, audio, kunci jawaban, dan pembahasan bisa dipakai sepuasnya.'),
        ('Apakah soalnya sama dengan ujian IELTS asli?',
         'Tidak. Soal ditulis sendiri mengikuti format IELTS Academic yang berlaku (jumlah soal, tipe soal, dan '
         'durasi sama), bukan soal resmi. Untuk contoh soal resmi, gunakan tautan sumber resmi di halaman ini.'),
        ('Seberapa akurat perkiraan band-nya?',
         'Band Listening dan Reading dihitung dari tabel konversi skor yang umum dipakai IELTS Academic, jadi '
         'hanya perkiraan. Writing dan Speaking dinilai sendiri dengan panduan kriteria dan jawaban model.'),
        ('Apakah jawaban dan rekaman saya disimpan?',
         'Jawaban hanya dikirim untuk dinilai lalu dibuang; draf tulisan tersimpan di peramban Anda sendiri dan '
         'rekaman Speaking tidak pernah meninggalkan perangkat Anda. Bila Anda memverifikasi nama dan email, '
         'hanya skor dan band Listening/Reading yang disimpan sebagai riwayat. Data itu dapat dihapus kapan saja.'),
        ('Bagaimana mendapatkan sertifikat latihan?',
         'Isi nama lengkap dan email, lalu masukkan kode verifikasi yang dikirim ke email. Setelah Listening dan '
         'Reading satu Practice Test selesai, sertifikat latihan PDF dengan band terbaik Anda bisa diunduh dari '
         'halaman Riwayat. Ini sertifikat latihan, bukan Test Report Form IELTS.'),
        ('Audionya memakai suara siapa?',
         'Audio dibuat dengan mesin text-to-speech Piper (sumber terbuka) dari model suara berlisensi bebas, dengan '
         'logat Inggris, Skotlandia, Irlandia, Australia, dan Amerika seperti pada ujian asli.'),
    ]


def _jsonld(request, judul, url, desc, faq=None):
    crumbs = [{'@type': 'ListItem', 'position': 1, 'name': 'Beranda', 'item': _abs(request, '/')},
              {'@type': 'ListItem', 'position': 2, 'name': 'Utilitas', 'item': _abs(request, reverse('utilitas:index'))},
              {'@type': 'ListItem', 'position': 3, 'name': 'IELTS Practice', 'item': _abs(request, reverse('ielts:index'))}]
    if url != reverse('ielts:index'):
        crumbs.append({'@type': 'ListItem', 'position': 4, 'name': judul, 'item': _abs(request, url)})
    obj = [{'@context': 'https://schema.org', '@type': 'LearningResource', 'name': judul, 'url': _abs(request, url),
            'description': desc, 'educationalLevel': 'IELTS Academic', 'inLanguage': 'en', 'isAccessibleForFree': True,
            'learningResourceType': 'Practice test', 'provider': PENYEDIA},
           {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': crumbs}]
    if faq:
        obj.append({'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [
            {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in faq]})
    return _ld(*obj)


def index(request):
    t = _t()
    ujian = Ujian.objects.filter(terbit=True)
    faq = faq_ielts()
    return render(request, 'ielts/index.html', {
        't': t, 'ujian': ujian, 'faq': faq, 'sumber': SUMBER_RESMI, 'warna': WARNA, 'org': akun.peserta_sesi(request),
        'modul': [(j, n, DESKRIPSI[j], WARNA[j]) for j, n in Modul.JENIS],
        'jsonld': _jsonld(request, t['judul'], reverse('ielts:index'), t['seo_desc'], faq),
    })


def ujian(request, nomor):
    u = get_object_or_404(Ujian, nomor=nomor, terbit=True)
    modul = [(m, DESKRIPSI[m.jenis], WARNA[m.jenis]) for m in u.modul.all()]
    desc = (f'IELTS Academic Practice Test {u.nomor} gratis: Listening dengan audio, Reading, Writing, dan Speaking, '
            f'lengkap dengan kunci jawaban dan pembahasan setiap soal.')
    return render(request, 'ielts/ujian.html', {
        't': _t(), 'u': u, 'modul': modul, 'desc': desc, 'org': akun.peserta_sesi(request),
        'sebelum': Ujian.objects.filter(terbit=True, nomor__lt=nomor).order_by('-nomor').first(),
        'sesudah': Ujian.objects.filter(terbit=True, nomor__gt=nomor).order_by('nomor').first(),
        'jsonld': _jsonld(request, f'IELTS Practice Test {u.nomor}', u.get_absolute_url(), desc),
    })


def _modul(nomor, jenis):
    if jenis not in dict(Modul.JENIS):
        raise Http404
    soal = Soal.objects.only('id', 'kelompok_id', 'nomor', 'teks', 'opsi')     # tanpa jawaban/alasan
    return get_object_or_404(
        Modul.objects.select_related('ujian').prefetch_related(
            Prefetch('bagian', queryset=Bagian.objects.order_by('nomor')),
            Prefetch('bagian__kelompok', queryset=Kelompok.objects.order_by('urutan')),
            Prefetch('bagian__kelompok__soal', queryset=soal.order_by('nomor'))),
        ujian__nomor=nomor, ujian__terbit=True, jenis=jenis)


# --- tampilan soal ---------------------------------------------------------------------------------------

def _isian(n, kel):
    if kel.tipe == Kelompok.PILIH_KATA:
        pilihan = ''.join(format_html('<option value="{}">{}</option>', h, h) for h, _ in kel.opsi)
        return format_html('<span class="q-gap" data-n="{}"><b>{}</b><select name="q{}" class="q-in" '
                           'aria-label="Question {}"><option value=""></option>{}</select></span>',
                           n, n, n, n, mark_safe(pilihan))
    return format_html('<span class="q-gap" data-n="{}"><b>{}</b><input name="q{}" class="q-in" autocomplete="off" '
                       'spellcheck="false" aria-label="Question {}"></span>', n, n, n, n)


def _ganti_tempat(teks, kel):
    """teks sudah di-escape; ganti {n} dengan kotak isian/pilihan soal n."""
    return re.sub(r'\{(\d+)\}', lambda m: str(_isian(int(m.group(1)), kel)), teks)


def konten_html(kel):
    """Ubah konten isian (baris teks dengan {n}) menjadi HTML berformulir; teks di-escape lebih dulu."""
    out, tabel, daftar = [], [], []

    def tutup():
        if daftar:
            out.append('<ul>' + ''.join(f'<li>{x}</li>' for x in daftar) + '</ul>')
            daftar.clear()
        if tabel:
            kepala, *isi = tabel
            out.append('<div class="q-tbl"><table><thead><tr>' + ''.join(f'<th>{c}</th>' for c in kepala) +
                       '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in r) + '</tr>' for r in isi) +
                       '</tbody></table></div>')
            tabel.clear()

    for baris in kel.konten.splitlines():
        b = _ganti_tempat(str(escape(baris.rstrip())), kel)
        if '|' in baris:
            if daftar:
                tutup()
            tabel.append([c.strip() for c in b.split('|')])
            continue
        if baris.startswith('- '):
            if tabel:
                tutup()
            daftar.append(b[2:])
            continue
        tutup()
        if baris.startswith('# '):
            out.append(f'<h4>{b[2:]}</h4>')
        elif baris.strip():
            out.append(f'<p>{b}</p>')
    tutup()
    return mark_safe('\n'.join(out))


def _soal_html(kel, s):
    teks = str(escape(s.teks))
    if kel.tipe == Kelompok.ISIAN and '{' in teks:
        return mark_safe(_ganti_tempat(teks, kel))
    return mark_safe(teks)


def _kelompok(kel):
    soal = list(kel.soal.all())
    nomor = [s.nomor for s in soal]
    return {
        'id': kel.id, 'tipe': kel.tipe, 'instruksi': kel.instruksi, 'judul': kel.judul, 'opsi': kel.opsi,
        'rentang': f'{min(nomor)}–{max(nomor)}' if len(nomor) > 1 else str(nomor[0]) if nomor else '',
        'nomor_csv': ','.join(map(str, nomor)), 'jumlah': len(nomor),
        'konten': konten_html(kel) if kel.konten else '',
        'pilihan': penilaian.PILIHAN_TETAP.get(kel.tipe) or [(h, h) for h, _ in kel.opsi],
        'soal': [{'n': s.nomor, 'html': _soal_html(kel, s), 'opsi': s.opsi} for s in soal],
    }


def _bagian(b, jenis):
    d = {'nomor': b.nomor, 'judul': b.judul, 'konteks': b.konteks, 'nama': f'{NAMA_BAGIAN[jenis]} {b.nomor}'}
    if jenis in ('listening', 'reading'):
        d['kelompok'] = [_kelompok(k) for k in b.kelompok.all()]
        nomor = [s['n'] for k in d['kelompok'] for s in k['soal']]
        d['nomor'] = b.nomor
        d['soal_n'] = nomor
        d['rentang'] = f'{min(nomor)}–{max(nomor)}' if nomor else ''
    if jenis == 'listening':
        d['audio'] = b.audio.url if b.audio else ''
        d['detik'] = b.data.get('detik')
    elif jenis == 'reading':
        d['teks'] = mark_safe(clean_html(b.teks))
    elif jenis == 'writing':
        d['gambar'] = b.gambar.url if b.gambar else ''
        g = b.data.get('grafik') or {}
        d['tabel'] = g if g.get('jenis') == 'tabel' else None
        d['minimal'] = 150 if b.nomor == 1 else 250
        d['menit'] = 20 if b.nomor == 1 else 40
    elif jenis == 'speaking':
        audio = b.data.get('audio') or []
        d['pertanyaan'] = [{'q': q['q'], 'audio': audio[i] if i < len(audio) else ''}
                           for i, q in enumerate(b.data.get('pertanyaan', []))]
        d['kartu'] = b.data.get('kartu')
        d['audio_kartu'] = audio[0] if b.nomor == 2 and audio else ''
    return d


def modul(request, nomor, jenis):
    m = _modul(nomor, jenis)
    bagian = [_bagian(b, jenis) for b in m.bagian.all()]
    nama = m.get_jenis_display()
    judul = f'IELTS {nama} Practice Test {nomor}'
    desc = {
        'listening': f'Latihan IELTS Listening gratis dengan audio: 4 part, 40 soal, kunci jawaban, transkrip, dan '
                     f'pembahasan setiap soal (Practice Test {nomor}).',
        'reading': f'Latihan IELTS Academic Reading gratis: 3 bacaan, 40 soal, timer 60 menit, kunci jawaban, dan '
                   f'pembahasan setiap soal (Practice Test {nomor}).',
        'writing': f'Latihan IELTS Academic Writing Task 1 dan Task 2 dengan timer, penghitung kata, jawaban model '
                   f'band 9, dan panduan penilaian (Practice Test {nomor}).',
        'speaking': f'Latihan IELTS Speaking Part 1–3 dengan suara penguji, rekam jawaban Anda, dan jawaban model '
                    f'(Practice Test {nomor}).',
    }[jenis]
    return render(request, f'ielts/{jenis}.html', {
        't': _t(), 'm': m, 'u': m.ujian, 'bagian': bagian, 'judul': judul, 'desc': desc, 'warna': WARNA[jenis],
        'jumlah_soal': sum(len(b.get('soal_n', [])) for b in bagian),
        'url_selesai': reverse('ielts:selesai', args=[nomor, jenis]),
        'modul_lain': [(j, n) for j, n in Modul.JENIS if j != jenis],
        'jsonld': _jsonld(request, judul, m.get_absolute_url(), desc),
    })


def _naskah(b):
    nama = {k: v.get('nama', k) for k, v in b.pembicara.items()}
    return [{'nama': nama.get(p, p), 'teks': t} for p, t in b.naskah if p != 'jeda' and p != 'N']


@require_POST
def selesai(request, nomor, jenis):
    """Kembalikan penilaian (Listening/Reading) atau jawaban model (Writing/Speaking).

    Listening/Reading: ringkasan skor masuk riwayat peserta terverifikasi, atau disimpan sementara di sesi.
    """
    if len(request.body) > 64 * 1024:
        return JsonResponse({'error': 'Data terlalu besar.'}, status=413)
    try:
        isi = json.loads(request.body or b'{}')
    except ValueError:
        return JsonResponse({'error': 'Format tidak valid.'}, status=400)
    m = get_object_or_404(Modul.objects.select_related('ujian').prefetch_related('bagian__kelompok__soal'),
                          ujian__nomor=nomor, ujian__terbit=True, jenis=jenis)
    bagian = list(m.bagian.all())
    if jenis in ('listening', 'reading'):
        hasil = penilaian.nilai(m, isi.get('jawaban') if isinstance(isi, dict) else {})
        org = akun.peserta_sesi(request)
        if hasil['band'] is not None:
            if org:
                psr.simpan(org, m, psr.ringkas(hasil))
            else:
                psr.tunda(request, m, hasil)
        hasil['peserta'] = psr.info(org, m.ujian) if org else None
        if jenis == 'listening':
            hasil['naskah'] = [{'nomor': b.nomor, 'konteks': b.konteks, 'baris': _naskah(b)} for b in bagian]
        isian = {str(r['n']): r['isian'] for r in hasil['rincian'] if r['isian']}
        hasil['pdf'] = (reverse('ielts:pembahasan_pdf', args=[nomor, jenis]) + '?t=' +
                        pdf_umum.buat_token(pdfb.SALT, nomor, isian, {'m': jenis}))
        return JsonResponse(hasil)
    if jenis == 'writing':
        return JsonResponse({'tugas': [{'nomor': b.nomor, 'model': b.teks, 'poin': b.data.get('poin', []),
                                        'kosakata': b.data.get('kosakata', [])} for b in bagian]})
    return JsonResponse({'bagian': [{'nomor': b.nomor, 'pertanyaan': b.data.get('pertanyaan', []),
                                     'model': b.teks, 'kosakata': b.data.get('kosakata', []),
                                     'tips': b.data.get('tips', [])} for b in bagian]})


def pembahasan_pdf(request, nomor, jenis):
    """PDF skor, kunci, dan pembahasan Listening/Reading dari jawaban di token `t`. Tidak menyimpan apa pun."""
    if jenis not in ('listening', 'reading'):
        raise Http404
    d = pdf_umum.baca_token(pdfb.SALT, request.GET.get('t'), nomor, m=jenis)
    if d is None:
        raise Http404('Tautan PDF tidak sah atau kedaluwarsa.')
    m = get_object_or_404(Modul.objects.select_related('ujian').prefetch_related(
        Prefetch('bagian', queryset=Bagian.objects.order_by('nomor')),
        Prefetch('bagian__kelompok', queryset=Kelompok.objects.order_by('urutan')),
        Prefetch('bagian__kelompok__soal', queryset=Soal.objects.order_by('nomor'))),
        ujian__nomor=nomor, ujian__terbit=True, jenis=jenis)
    naskah = ([{'nomor': b.nomor, 'konteks': b.konteks, 'baris': _naskah(b)} for b in m.bagian.all()]
              if jenis == 'listening' else None)
    org = akun.peserta_sesi(request)
    pdf = pdfb.buat(m, penilaian.nilai(m, d['j']), d, naskah=naskah, nama=org.nama if org else None, aksen=WARNA[jenis])
    return pdf_umum.respons_pdf(pdf, f'ielts-{jenis}-test-{nomor:02d}-answer-key.pdf')


# --- peserta: riwayat dan sertifikat latihan -------------------------------------------------------------

@never_cache
def status_peserta(request, nomor):
    """Info peserta untuk halaman hasil (dipanggil setelah verifikasi email)."""
    org = akun.peserta_sesi(request)
    u = get_object_or_404(Ujian, nomor=nomor, terbit=True)
    return JsonResponse({'peserta': psr.info(org, u) if org else None})


@never_cache
def saya(request):
    org = akun.peserta_sesi(request)
    ctx = {'t': _t(), 'org': org}
    if org:
        percobaan = list(Percobaan.objects.filter(peserta=org).select_related('modul__ujian'))
        terbaik = {}
        for c in percobaan:
            baris = terbaik.setdefault(c.modul.ujian_id, {'u': c.modul.ujian})
            lama = baris.get(c.modul.jenis)
            if lama is None or (c.band, c.skor) > (lama.band, lama.skor):
                baris[c.modul.jenis] = c
        ctx.update({
            'percobaan': percobaan,
            'terbaik': sorted(terbaik.values(), key=lambda b: b['u'].nomor),
            'sertifikat': list(Sertifikat.objects.filter(peserta=org)
                               .select_related('ujian', 'listening', 'reading').order_by('ujian__nomor')),
            'n_ujian': Ujian.objects.filter(terbit=True).count(),
            'warna': WARNA,
        })
    resp = render(request, 'ielts/saya.html', ctx)
    resp['X-Robots-Tag'] = 'noindex'
    return resp


@never_cache
def unduh_sertifikat(request, kode):
    org = akun.peserta_sesi(request)
    s = Sertifikat.objects.filter(kode=kode).select_related('ujian', 'listening', 'reading').first()
    if s is None or org is None or s.peserta_id != org.pk:
        raise Http404
    pdf = srt.buat(s, _abs(request, s.get_absolute_url()), warna_modul=WARNA)
    resp = HttpResponse(pdf, content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="ielts-practice-certificate-test-{s.ujian.nomor:02d}.pdf"'
    return resp


def cek_sertifikat(request, kode):
    s = Sertifikat.objects.filter(kode=kode).select_related('ujian', 'listening', 'reading').first()
    ctx = {'t': _t(), 's': s, 'warna': WARNA}
    if s:
        ctx['tanggal'] = srt_ukom.tanggal(s.waktu)
    resp = render(request, 'ielts/cek.html', ctx, status=200 if s else 404)
    resp['X-Robots-Tag'] = 'noindex'
    return resp
