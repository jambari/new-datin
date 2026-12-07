"""Pencarian cepat di topbar dashboard: konten situs (halaman publik, utilitas, berita, siaran pers, buletin,
gempa merusak, ujian IELTS, paket uji kompetensi).

Menu dan submenu dicari di peramban dari sidebar yang sudah tampil (sudah tersaring sesuai hak akses), jadi
endpoint ini mengembalikan konten dan tab di dalam halaman dashboard (TAB). Tautan tab berakhiran #tab=<label>;
skrip topbar di halaman tujuan mengklik tombol tab berlabel sama. Setiap kata kunci harus cocok (AND), tiap grup dibatasi beberapa hasil.
"""
import operator
from functools import reduce

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.urls import NoReverseMatch, reverse
from django.views.decorators.cache import never_cache

PER_GRUP = 6

# (judul, nama URL, kata kunci tambahan): halaman publik yang tidak selalu ada di sidebar
HALAMAN = [
    ('Beranda publik', 'landing', 'home landing utama'),
    ('Daftar Gempa', 'gempa_public', 'gempabumi earthquake katalog'),
    ('Gempa Merusak', 'public_gempa_merusak', 'gempabumi merusak destructive'),
    ('Peta Sesar di Indonesia', 'public_peta_sesar', 'peta sesar aktif patahan fault pusgen megathrust'),
    ('Shakemap', 'public_shakemap_list', 'guncangan intensitas gempa'),
    ('Spectra Acceleration', 'public_spectra_list', 'spektra percepatan respons'),
    ('Skala MMI', 'public_skala_mmi', 'intensitas modified mercalli'),
    ('Peta Isoseismal', 'isoseismal:list', 'isoseismal intensitas'),
    ('Peta Isoseismal Skenario', 'isoseismal:scenario_list', 'skenario isoseismal'),
    ('Petir', 'public_petir', 'lightning sambaran nexstorm'),
    ('Absolut Magnetik', 'public_magnetbumi', 'magnet bumi geomagnet'),
    ('Indeks K dan A', 'public_magnetbumi_indices', 'k index a index geomagnet badai magnet'),
    ('Terbit Terbenam', 'public_ttm', 'matahari bulan sunrise sunset'),
    ('Berita', 'berita:list', 'news artikel'),
    ('Siaran Pers', 'public_siaranpress_list', 'press release'),
    ('Buletin', 'public_bulletin_list', 'bulletin bulanan'),
    ('Glosarium', 'public_glosarium', 'istilah kamus'),
    ('Pelayanan', 'layanan_landing', 'layanan data permintaan'),
    ('Buku Tamu', 'guests_index', 'tamu kunjungan'),
    ('Pengaduan', 'pengaduan_form', 'keluhan aduan'),
    ('Gallery kegiatan', 'our_work', 'galeri foto kegiatan'),
    ('Tentang Kami', 'public_about', 'about profil stasiun'),
    ('Utilitas', 'utilitas:index', 'alat tools'),
]

# (judul halaman, jalur menu, nama URL, [label tab persis seperti di halaman, tanpa ikon])
TAB = [
    ('Gempa', 'Lapbul dan Infografis', 'event_browser',
     ['Peta Seismisitas', 'Peta Seismisitas (GMT)', 'Peta Dirasakan', 'Statistik & Rekap', 'Monitoring Seiscomp']),
    ('Ketersediaan Data Seismo', 'Direktorat Gempa Tsunami', 'seismo_availability_query', ['SLA', 'OLA']),
    ('Ketersediaan Data Accelero', 'Direktorat Gempa Tsunami', 'accelero_availability_query', ['SLA', 'OLA']),
    ('Ketersediaan Sirine', 'Operasional', 'logbook:sirine_availability', ['SLA', 'OLA', 'Log ON/OFF']),
    ('Query NexStorm', 'Lapbul dan Infografis › Petir', 'lightning:nexstorm_query_page', ['Statistik', 'Peta Sambaran']),
    ('Grid Kerapatan Petir', 'Lapbul dan Infografis › Petir', 'lightning:lightning-grid-view',
     ['Matriks Total Kerapatan', 'Layout Peta Kota Jayapura']),
    ('Perjalanan Dinas', 'Operasional', 'perjadin:index_perjadin',
     ['Rekapitulasi Kalender', 'Ranking Lumsum', 'Daftar Perjalanan']),
]


def _kata(q):
    return [k for k in q.lower().split() if k][:6]


def _cocok_teks(teks, kata):
    t = teks.lower()
    return all(k in t for k in kata)


def _filter(qs, kata, *kolom):
    """Setiap kata harus muncul di salah satu kolom."""
    syarat = [reduce(operator.or_, (Q(**{f'{c}__icontains': k}) for c in kolom)) for k in kata]
    return qs.filter(*syarat)


def _url(nama):
    try:
        return reverse(nama)
    except NoReverseMatch:
        return None


def _halaman(kata):
    hasil = []
    for judul, nama, kunci in HALAMAN:
        url = _url(nama)
        if url and _cocok_teks(f'{judul} {kunci}', kata):
            hasil.append({'judul': judul, 'url': url})
    return hasil[:PER_GRUP]


def _tab(kata):
    from urllib.parse import quote
    hasil = []
    for halaman, jalur, nama, tab in TAB:
        url = _url(nama)
        if not url:
            continue
        for t in tab:
            if _cocok_teks(f'{t} {halaman} {jalur}', kata):
                hasil.append({'judul': t, 'url': f'{url}#tab={quote(t)}', 'ket': f'{jalur} › {halaman}'})
    return hasil[:PER_GRUP + 2]


def _utilitas(kata):
    from utilitas.views import semua_alat
    return [{'judul': a['judul'], 'url': a['url'], 'ket': a.get('desc', '')}
            for a in semua_alat() if a.get('url') and _cocok_teks(f"{a['judul']} {a.get('desc', '')}", kata)][:PER_GRUP]


def _berita(kata):
    from berita.models import Berita
    qs = _filter(Berita.objects.published(), kata, 'title')[:PER_GRUP]
    return [{'judul': b.title, 'url': b.get_absolute_url(),
             'ket': f'{b.published_at:%d %b %Y}' if b.published_at else ''} for b in qs]


def _siaran(kata):
    from repository.models import SiaranPress
    qs = _filter(SiaranPress.objects.order_by('-created_at'), kata, 'title')[:PER_GRUP]
    return [{'judul': s.title, 'url': reverse('public_siaranpress_detail', args=[s.pk]),
             'ket': f'{s.created_at:%d %b %Y}'} for s in qs]


def _buletin(kata):
    from repository.models import Bulletin
    qs = _filter(Bulletin.objects.order_by('-tahun', '-bulan'), kata, 'title', 'tahun')[:PER_GRUP]
    return [{'judul': b.title, 'url': reverse('public_bulletin_detail', args=[b.pk]),
             'ket': f'{b.bulan}/{b.tahun}'} for b in qs]


def _gempa_merusak(kata):
    from repository.models import GempaMemusak
    qs = _filter(GempaMemusak.objects.order_by('-tanggal'), kata, 'wilayah', 'provinsi', 'tanggal_text')[:PER_GRUP]
    return [{'judul': f'{g.wilayah} ({g.tanggal_text or g.tanggal})',
             'url': reverse('public_gempa_merusak_detail', args=[g.pk]), 'ket': g.provinsi or ''} for g in qs]


def _ielts(kata):
    from ielts.models import Ujian
    qs = _filter(Ujian.objects.filter(terbit=True), kata, 'judul', 'tema')[:PER_GRUP]
    return [{'judul': f'IELTS Practice Test {u.nomor}: {u.judul}', 'url': u.get_absolute_url()} for u in qs]


def _ukom(kata):
    from ukom.models import Paket
    qs = _filter(Paket.objects.filter(terbit=True), kata, 'judul', 'tema')[:PER_GRUP]
    return [{'judul': f'Uji Kompetensi Paket {p.nomor}: {p.judul}', 'url': p.get_absolute_url(),
             'ket': f'{p.get_jabatan_display()} → {p.get_jenjang_display()}'} for p in qs]


SUMBER = [
    ('Tab halaman', _tab), ('Halaman', _halaman), ('Utilitas', _utilitas), ('Berita', _berita), ('Siaran Pers', _siaran),
    ('Buletin', _buletin), ('Gempa Merusak', _gempa_merusak), ('IELTS Practice', _ielts),
    ('Uji Kompetensi', _ukom),
]


@login_required
@never_cache
def cari(request):
    kata = _kata(request.GET.get('q', '')[:80])
    if not kata or len(' '.join(kata)) < 2:
        return JsonResponse({'grup': []})
    grup = []
    for nama, fungsi in SUMBER:
        try:
            item = fungsi(kata)
        except Exception:          # satu sumber bermasalah tidak menggagalkan pencarian lain
            import logging
            logging.getLogger(__name__).exception('cari: sumber %s gagal', nama)
            continue
        if item:
            grup.append({'nama': nama, 'item': item})
    return JsonResponse({'grup': grup})
