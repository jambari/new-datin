"""Halaman latihan Uji Kompetensi JF MKG: daftar paket, ujian berbasis komputer per paket, dan penilaian.

Halaman ujian hanya memuat teks soal dan pilihan. Nilai pilihan, kunci, dan pembahasan baru dikirim oleh `selesai`
(POST) setelah peserta mengakhiri ujian. Tidak ada jawaban yang disimpan di server.
"""
import json

from django.db.models import Count, Prefetch
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from utilitas.views import _abs, _interaktif, _ld, PENYEDIA

from . import penilaian
from .models import Paket, Soal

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
         'Tidak. Jawaban hanya dikirim untuk dinilai lalu dibuang. Draf dan riwayat nilai tersimpan di peramban Anda.'),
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
    return JsonResponse(penilaian.nilai(p, isi.get('jawaban') if isinstance(isi, dict) else {}))
