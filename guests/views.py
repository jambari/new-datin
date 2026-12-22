import time

from django.shortcuts import render, redirect, get_object_or_404
from django.core.paginator import Paginator
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from .models import Guest


def index(request):
    guests = Guest.objects.all()
    paginator = Paginator(guests, 9)
    page = request.GET.get('page', 1)
    guest_list = paginator.get_page(page)
    return render(request, 'guests/index.html', {
        'guests': guest_list,
    })


# ── Perlindungan formulir publik ─────────────────────────────
# Pemindai kerentanan otomatis pernah mengirim ratusan isian sekaligus (5 Nov 2026). Formulir tetap
# terbuka untuk tamu, tetapi kini: kolom divalidasi, ada honeypot dan waktu isi minimum (token
# bertanda tangan), batas kiriman per IP, dan foto harus gambar sungguhan.
BATAS = {"nama": 100, "dari": 150, "keperluan": 150, "keterangan": 1000}
WAJIB = ("nama", "dari", "keperluan")
FOTO_MAKS = 3 * 1024 * 1024                      # byte setelah base64 di-decode
BATAS_KIRIM, JENDELA_DETIK = 10, 600             # per IP (meja tamu kantor bisa berbagi satu IP)
ISI_MIN_DETIK, ISI_MAKS_DETIK = 3, 6 * 3600
HONEYPOT = "website"
_SALT = "guests.create"


def _foto_valid(teks):
    """Kosong, atau base64 gambar JPEG/PNG/WebP/GIF maksimal FOTO_MAKS."""
    import base64
    import binascii
    if not teks:
        return True
    if len(teks) > FOTO_MAKS * 4 // 3 + 4:
        return False
    try:
        raw = base64.b64decode(teks, validate=True)
    except (binascii.Error, ValueError):
        return False
    return (raw.startswith(b"\xff\xd8\xff") or raw.startswith(b"\x89PNG\r\n\x1a\n")
            or raw[:6] in (b"GIF87a", b"GIF89a") or (raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"))


def _validasi(data):
    galat = {}
    for k, maks in BATAS.items():
        v = data[k]
        if k in WAJIB and not v:
            galat[k] = "Wajib diisi."
        elif len(v) > maks:
            galat[k] = f"Maksimal {maks} karakter."
        elif any(c in v for c in "<>{}") or "://" in v or "javascript:" in v.lower():
            galat[k] = "Mengandung karakter atau tautan yang tidak diizinkan."
    if not _foto_valid(data["foto"]):
        galat["foto"] = "Foto tidak valid (JPG/PNG/WebP, maksimal 3 MB)."
    return galat


def _form(request, data=None, galat=None, status=200):
    from django.core import signing
    return render(request, 'guests/create.html', {
        'data': data or {}, 'galat': galat or {}, 'token': signing.dumps(time.time(), salt=_SALT),
        'honeypot': HONEYPOT,
    }, status=status)


def create(request):
    from django.core import signing
    from django.core.cache import cache
    from logbook.access import client_ip
    if request.method != 'POST':
        return _form(request)
    # bot: honeypot terisi, atau dikirim terlalu cepat / tanpa token sah -> pura-pura berhasil, tidak disimpan
    try:
        dibuat = float(signing.loads(request.POST.get('t', ''), salt=_SALT, max_age=ISI_MAKS_DETIK))
    except (signing.BadSignature, TypeError, ValueError):
        dibuat = None
    if request.POST.get(HONEYPOT) or dibuat is None or time.time() - dibuat < ISI_MIN_DETIK:
        messages.success(request, 'Data berhasil ditambahkan')
        return redirect('guests_index')
    kunci = f"guests:kirim:{client_ip(request)}"
    cache.add(kunci, 0, JENDELA_DETIK)
    try:
        jumlah = cache.incr(kunci)
    except ValueError:
        jumlah = 1
    data = {k: (request.POST.get(k) or '').strip() for k in BATAS}
    data['foto'] = (request.POST.get('foto') or '').strip()
    if jumlah > BATAS_KIRIM:
        return _form(request, data, {'umum': 'Terlalu banyak kiriman dari alamat Anda. Coba lagi beberapa menit lagi.'}, 429)
    galat = _validasi(data)
    if galat:
        return _form(request, data, galat, 400)
    Guest.objects.create(**data)
    messages.success(request, 'Data berhasil ditambahkan')
    return redirect('guests_index')


def search(request):
    q = request.GET.get('q', '').strip()
    guests = Guest.objects.none()
    if q:
        guests = Guest.objects.filter(nama__icontains=q) | Guest.objects.filter(dari__icontains=q)
        if not guests.exists():
            messages.warning(request, 'Tidak ada tamu yang anda cari!')
        else:
            messages.info(request, f'Ditemukan {guests.count()} tamu')
    paginator = Paginator(guests, 9)
    page = request.GET.get('page', 1)
    return render(request, 'guests/index.html', {
        'guests': paginator.get_page(page),
        'search_query': q,
    })


# ── Dashboard CRUD ────────────────────────────────────────────

@login_required
def dashboard_list(request):
    qs = Guest.objects.all()
    paginator = Paginator(qs, 15)
    page = request.GET.get('page', 1)
    return render(request, 'guests/dashboard_list.html', {
        'guest_list': paginator.get_page(page),
    })


@login_required
def dashboard_delete(request, pk):
    guest = get_object_or_404(Guest, pk=pk)
    if request.method == 'POST':
        guest.delete()
        messages.success(request, 'Data tamu berhasil dihapus.')
        return redirect('guests_dashboard_list')
    return render(request, 'guests/dashboard_confirm_delete.html', {'guest': guest})
