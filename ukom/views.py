"""Halaman latihan Uji Kompetensi JF MKG: daftar paket, ujian berbasis komputer per paket, dan penilaian.

Halaman ujian hanya memuat teks soal dan pilihan. Nilai pilihan, kunci, dan pembahasan baru dikirim oleh `selesai`
(POST) setelah peserta mengakhiri ujian. Jawaban per soal tidak disimpan; bila peserta sudah memverifikasi email,
ringkasan nilainya masuk riwayat dan sertifikat latihan diterbitkan untuk paket yang memenuhi (lihat peserta.py).
"""
import json

from django.db.models import Count, Prefetch
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from logbook.access import client_ip
from utilitas.views import _abs, _interaktif, _ld, PENYEDIA

from . import pdf_pembahasan as pdfb, penilaian, peserta as psr, sertifikat as srt
from .models import Paket, Percobaan, Sertifikat, Soal

WARNA_JABATAN = {'analis_geofisika': '#b91c1c', 'analis_mk': '#0369a1', 'instrumentasi': '#7c3aed', 'pranata': '#0f766e'}
NAMA_KOMP = dict(Soal.KOMPETENSI)

REGULASI = [
    ('PermenPANRB No. 1 Tahun 2023', 'Jabatan Fungsional',
     'Kenaikan jenjang mensyaratkan angka kredit kumulatif, lulus uji kompetensi, dan predikat kinerja minimal Baik '
     'dalam 1 tahun terakhir. Uji kompetensi diikuti setelah angka kredit kumulatif terpenuhi.',
     'https://apps-denpasar.bkn.go.id/kms/law:permen_panrb_nomor_1_tahun_2023'),
    ('Peraturan BKN No. 3 Tahun 2023', 'Angka Kredit, Kenaikan Pangkat, dan Jenjang JF',
     'Uji kompetensi mengukur kompetensi teknis, manajerial, dan sosial kultural. PPK mengusulkan, Instansi Pembina '
     'memverifikasi, menyelenggarakan, dan menerbitkan rekomendasi hasil.',
     'https://www.bkn.go.id/wp-content/uploads/2023/07/Peraturan-BKN-Nomor-3-Tahun-2023-tentang-AK-Kenaikan-Pagkat-Jenjang-JF.pdf'),
    ('PermenPANRB No. 23 Tahun 2023', 'Jabatan Fungsional di Bidang MKG',
     'JF PMG disesuaikan menjadi Analis Meteorologi dan Klimatologi, Analis Geofisika, Pengelola Instrumentasi MKG, '
     'dan Pranata MKG. Uji kompetensi mengikuti standar kompetensi yang disusun Kepala BMKG dan diselenggarakan '
     'Pusbin JF MKG (Pasal 16 dan 22). Ahli Madya dan Ahli Utama wajib berijazah magister.',
     'https://jdih.bmkg.go.id/storage/common/dokumen/2023permenpanrb23.pdf'),
    ('PermenPANRB No. 38 Tahun 2017', 'Standar Kompetensi Jabatan ASN',
     'Kamus kompetensi manajerial (Integritas, Kerjasama, Komunikasi, Orientasi pada Hasil, Pelayanan Publik, '
     'Pengembangan Diri dan Orang Lain, Mengelola Perubahan, Pengambilan Keputusan) dan sosial kultural (Perekat Bangsa).',
     'https://peraturan.go.id/id/permenpanrb-no-38-tahun-2017'),
    ('SE Kepala BKN No. 1 Tahun 2026', 'Panduan Uji Kompetensi JF Manajemen ASN',
     'Contoh panduan terbaru: metode tertulis/lisan/portofolio, bobot teknis 65–75%, nilai lulus 70 (80 untuk Ahli '
     'Utama), sertifikat berlaku 2 tahun. Dipakai sebagai acuan penilaian latihan ini.',
     'https://jdih.bkn.go.id/common/dokumen/2026peraturanlembagapemerintahnonkementerian1-2634.pdf'),
]


def _t():
    return _interaktif('ukom')


def faq_ukom():
    return [
        ('Apakah ini soal resmi uji kompetensi BMKG?',
         'Bukan. Pedoman, kisi-kisi, dan bank soal resmi uji kompetensi JF MKG masih disiapkan oleh Pusbin JF MKG. '
         'Paket di sini ditulis sendiri sebagai latihan, berdasarkan tugas jabatan dalam PermenPANRB 23/2023 dan '
         'kamus kompetensi PermenPANRB 38/2017.'),
        ('Bagaimana nilainya dihitung?',
         'Soal teknis bernilai 1 bila benar. Soal manajerial dan sosial kultural bernilai 1–5 menurut kesesuaian sikap '
         'dengan kompetensi yang diukur. Nilai akhir memakai bobot teknis 65–75% sesuai jenjang, dan dinyatakan '
         'memenuhi bila mencapai 70 (80 untuk Ahli Utama), mengikuti pola SE Kepala BKN 1/2026.'),
        ('Apakah jawaban saya disimpan?',
         'Jawaban per soal tidak disimpan: hanya dikirim untuk dinilai lalu dibuang, dan drafnya ada di peramban Anda. '
         'Bila Anda mengisi nama dan memverifikasi email, ringkasan nilai setiap paket (nilai teknis, manajerial, sosial '
         'kultural, dan nilai akhir) disimpan sebagai riwayat latihan. Data dapat dihapus kapan saja dari halaman Riwayat.'),
        ('Bagaimana mendapatkan sertifikat latihan?',
         'Isi nama lengkap dan email, lalu masukkan kode verifikasi yang dikirim ke email. Setiap paket yang nilainya '
         'memenuhi nilai minimal mendapat sertifikat latihan PDF berisi nilai dan kode QR untuk memeriksa keasliannya. '
         'Bila mengulang paket dengan nilai lebih tinggi, sertifikat memakai nilai tertinggi. Sertifikat ini bukti '
         'latihan mandiri, bukan sertifikat uji kompetensi resmi.'),
        ('Siapa yang boleh mengikuti uji kompetensi kenaikan jenjang yang sebenarnya?',
         'Pejabat fungsional yang sudah memenuhi angka kredit kumulatif untuk jenjang berikutnya, memiliki predikat '
         'kinerja minimal Baik dalam 1 tahun terakhir, dan diusulkan PPK kepada instansi pembina.'),
    ]


def _jsonld(request, judul, url, desc, faq=None):
    crumbs = [{'@type': 'ListItem', 'position': 1, 'name': 'Beranda', 'item': _abs(request, '/')},
              {'@type': 'ListItem', 'position': 2, 'name': 'Utilitas', 'item': _abs(request, reverse('utilitas:index'))},
              {'@type': 'ListItem', 'position': 3, 'name': 'Latihan Uji Kompetensi', 'item': _abs(request, reverse('ukom:index'))}]
    if url != reverse('ukom:index'):
        crumbs.append({'@type': 'ListItem', 'position': 4, 'name': judul, 'item': _abs(request, url)})
    obj = [{'@context': 'https://schema.org', '@type': 'LearningResource', 'name': judul, 'url': _abs(request, url),
            'description': desc, 'inLanguage': 'id', 'isAccessibleForFree': True,
            'learningResourceType': 'Practice test', 'provider': PENYEDIA},
           {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': crumbs}]
    if faq:
        obj.append({'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [
            {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in faq]})
    return _ld(*obj)


def index(request):
    t = _t()
    # order_by eksplisit: Meta.ordering tidak berlaku pada kueri ber-GROUP BY (annotate Count)
    paket = list(Paket.objects.filter(terbit=True).annotate(n_soal=Count('soal')).order_by('nomor'))
    for p in paket:
        p.warna = WARNA_JABATAN[p.jabatan]
    faq = faq_ukom()
    jabatan = [(k, n, WARNA_JABATAN[k], sum(1 for p in paket if p.jabatan == k)) for k, n in Paket.JABATAN]
    return render(request, 'ukom/index.html', {
        't': t, 'paket': paket, 'faq': faq, 'regulasi': REGULASI, 'jabatan': jabatan,
        'org': psr.peserta_sesi(request),
        'bobot': [(dict(Paket.JENJANG)[j], b, 100 - b, penilaian.nilai_minimal(j)) for j, b in penilaian.BOBOT_TEKNIS.items()],
        'jsonld': _jsonld(request, t['judul'], reverse('ukom:index'), t['seo_desc'], faq),
    })


def paket(request, nomor):
    p = get_object_or_404(
        Paket.objects.prefetch_related(Prefetch('soal', queryset=Soal.objects.only(
            'id', 'paket_id', 'nomor', 'kompetensi', 'teks', 'opsi').order_by('nomor'))),   # tanpa nilai/pembahasan
        nomor=nomor, terbit=True)
    soal = list(p.soal.all())
    komposisi = [(NAMA_KOMP[k], sum(1 for s in soal if s.kompetensi == k)) for k, _ in Soal.KOMPETENSI]
    bobot = penilaian.BOBOT_TEKNIS.get(p.jenjang, 70)
    judul = f'Latihan Uji Kompetensi {p.get_jabatan_display()} – Paket {p.nomor}'
    desc = (f'Simulasi uji kompetensi kenaikan jenjang {p.get_jabatan_display()} ke {p.get_jenjang_display()}: '
            f'{len(soal)} soal teknis, manajerial, dan sosial kultural, {p.durasi} menit, lengkap dengan kunci dan pembahasan.')
    return render(request, 'ukom/paket.html', {
        't': _t(), 'p': p, 'soal': soal, 'komposisi': komposisi, 'judul': judul, 'desc': desc,
        'warna': WARNA_JABATAN[p.jabatan], 'bobot': bobot, 'bobot_ms': 100 - bobot,
        'minimal': penilaian.nilai_minimal(p.jenjang), 'nama_komp': NAMA_KOMP,
        'url_selesai': reverse('ukom:selesai', args=[p.nomor]),
        'org': psr.peserta_sesi(request),
        'sebelum': Paket.objects.filter(terbit=True, nomor__lt=nomor).order_by('-nomor').first(),
        'sesudah': Paket.objects.filter(terbit=True, nomor__gt=nomor).order_by('nomor').first(),
        'jsonld': _jsonld(request, judul, p.get_absolute_url(), desc),
    })


@require_POST
def selesai(request, nomor):
    """Kembalikan nilai, kunci, dan pembahasan. Tidak menyimpan apa pun."""
    if len(request.body) > 32 * 1024:
        return JsonResponse({'error': 'Data terlalu besar.'}, status=413)
    try:
        isi = json.loads(request.body or b'{}')
    except ValueError:
        return JsonResponse({'error': 'Format tidak valid.'}, status=400)
    p = get_object_or_404(Paket.objects.prefetch_related('soal'), nomor=nomor, terbit=True)
    jawaban = isi.get('jawaban') if isinstance(isi, dict) else {}
    hasil = penilaian.nilai(p, jawaban)
    org = psr.peserta_sesi(request)
    if org:
        psr.simpan(org, p, psr.ringkas(hasil))
        hasil['peserta'] = _info_peserta(org, p)
    else:
        psr.tunda(request, p, hasil)
        hasil['peserta'] = None
    pilihan = {str(r['n']): r['pilih'] for r in hasil['rincian'] if r['pilih']}    # jawaban yang sudah dibersihkan
    hasil['pdf'] = reverse('ukom:pembahasan_pdf', args=[p.nomor]) + '?t=' + pdfb.buat_token(pdfb.SALT_UKOM, p.nomor, pilihan)
    return JsonResponse(hasil)


def pembahasan_pdf(request, nomor):
    """PDF nilai, kunci, dan pembahasan dari jawaban di token `t` (dibuat `selesai`). Tidak menyimpan apa pun."""
    d = pdfb.baca_token(pdfb.SALT_UKOM, request.GET.get('t'), nomor)
    if d is None:
        raise Http404('Tautan PDF tidak sah atau kedaluwarsa.')
    p = get_object_or_404(Paket.objects.prefetch_related('soal'), nomor=nomor, terbit=True)
    org = psr.peserta_sesi(request)
    pdf = pdfb.buat_ukom(p, penilaian.nilai(p, d['j']), d, nama=org.nama if org else None, aksen=WARNA_JABATAN[p.jabatan])
    return pdfb.respons_pdf(pdf, f'pembahasan-ukom-paket-{p.nomor:02d}.pdf')


def _info_peserta(org, paket=None):
    """Data peserta untuk JS: nama, email, tautan riwayat, dan sertifikat paket ini (bila ada)."""
    d = {'nama': org.nama, 'email': org.email, 'riwayat': reverse('ukom:saya')}
    if paket is not None:
        s = Sertifikat.objects.filter(peserta=org, paket=paket).select_related('percobaan').first()
        d['sertifikat'] = ({'url': reverse('ukom:unduh_sertifikat', args=[s.kode]), 'nomor': s.nomor,
                            'nilai': float(s.percobaan.nilai_akhir)} if s else None)
    return d


def _json(request):
    if len(request.body) > 4 * 1024:
        raise psr.Ditolak('Data terlalu besar.', 413)
    try:
        isi = json.loads(request.body or b'{}')
    except ValueError:
        raise psr.Ditolak('Format tidak valid.')
    return isi if isinstance(isi, dict) else {}


@require_POST
def masuk(request):
    """Terima nama + email + persetujuan, kirim kode verifikasi."""
    try:
        isi = _json(request)
        if not isi.get('setuju'):
            raise psr.Ditolak('Centang persetujuan penyimpanan data terlebih dahulu.')
        ip = client_ip(request)
        org = psr.kirim_kode(request, isi.get('nama'), isi.get('email'), ip=str(ip) if ip else None,
                             layanan=isi.get('layanan') if isi.get('layanan') in psr.LAYANAN else 'ukom')
    except psr.Ditolak as e:
        return JsonResponse({'error': e.pesan}, status=e.status)
    except Exception:  # SMTP gagal
        import logging
        logging.getLogger(__name__).exception('ukom: gagal mengirim kode verifikasi')
        # 503, bukan 502: Cloudflare mengganti isi respons 502 dengan halamannya sendiri
        return JsonResponse({'error': 'Email kode verifikasi gagal dikirim. Coba lagi beberapa saat.'}, status=503)
    return JsonResponse({'ok': True, 'email': org.email})


@require_POST
def verifikasi(request):
    try:
        org, disimpan = psr.cek_kode(request, _json(request).get('kode'))
    except psr.Ditolak as e:
        return JsonResponse({'error': e.pesan}, status=e.status)
    nomor = request.GET.get('paket', '')
    paket = Paket.objects.filter(nomor=int(nomor)).first() if nomor.isdigit() else None
    return JsonResponse({'ok': True, 'disimpan': disimpan, 'peserta': _info_peserta(org, paket)})


def _kembali(request, nama):
    """Halaman tujuan setelah keluar/hapus: ukom (bawaan) atau ielts, bukan URL bebas."""
    app = 'ielts' if request.POST.get('kembali') == 'ielts' else 'ukom'
    return reverse(f'{app}:{nama}')


@require_POST
def keluar(request):
    for k in psr.SESI_SEMUA:
        request.session.pop(k, None)
    return redirect(_kembali(request, 'index'))


@never_cache
def saya(request):
    """Riwayat latihan dan daftar sertifikat milik peserta terverifikasi."""
    org = psr.peserta_sesi(request)
    ctx = {'t': _t(), 'org': org}
    if org:
        percobaan = list(Percobaan.objects.filter(peserta=org).select_related('paket'))
        terbaik = {}
        for c in percobaan:
            if c.paket_id not in terbaik or c.nilai_akhir > terbaik[c.paket_id].nilai_akhir:
                terbaik[c.paket_id] = c
        sert = list(Sertifikat.objects.filter(peserta=org).select_related('paket', 'percobaan').order_by('paket__nomor'))
        for x in sert:
            x.warna = WARNA_JABATAN[x.paket.jabatan]
        ctx.update({
            'percobaan': percobaan,
            'terbaik': sorted(terbaik.values(), key=lambda c: c.paket.nomor),
            'sertifikat': sert,
            'n_paket': Paket.objects.filter(terbit=True).count(),
        })
    resp = render(request, 'ukom/saya.html', ctx)
    resp['X-Robots-Tag'] = 'noindex'
    return resp


@require_POST
def hapus_data(request):
    """Hapus peserta beserta seluruh riwayat dan sertifikatnya, termasuk IELTS (hak subjek data, UU PDP)."""
    org = psr.peserta_sesi(request)
    if org and request.POST.get('konfirmasi') == org.email:
        org.delete()
        for k in psr.SESI_SEMUA:
            request.session.pop(k, None)
        return redirect(_kembali(request, 'index') + '?dihapus=1')
    return redirect(_kembali(request, 'saya') + '?gagal=1')


@never_cache
def unduh_sertifikat(request, kode):
    """PDF hanya untuk pemiliknya (sesi terverifikasi)."""
    org = psr.peserta_sesi(request)
    s = Sertifikat.objects.filter(kode=kode).select_related('paket', 'percobaan', 'peserta').first()
    if s is None or org is None or s.peserta_id != org.pk:
        raise Http404
    pdf = srt.buat(s, _abs(request, s.get_absolute_url()), WARNA_JABATAN[s.paket.jabatan])
    resp = HttpResponse(pdf, content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="sertifikat-latihan-ukom-paket-{s.paket.nomor:02d}.pdf"'
    return resp


def cek_sertifikat(request, kode):
    """Halaman publik pemeriksaan keaslian (tujuan kode QR)."""
    s = Sertifikat.objects.filter(kode=kode).select_related('paket', 'percobaan').first()
    if s is None:
        resp = render(request, 'ukom/cek.html', {'t': _t(), 's': None}, status=404)
    else:
        resp = render(request, 'ukom/cek.html', {'t': _t(), 's': s, 'warna': WARNA_JABATAN[s.paket.jabatan],
                                                 'tanggal': srt.tanggal(s.percobaan.waktu)})
    resp['X-Robots-Tag'] = 'noindex'
    return resp
