"""Identitas peserta latihan: verifikasi email dengan kode, sesi, riwayat nilai, dan sertifikat latihan.

Alur: peserta mengisi nama + email -> kode 6 digit dikirim ke email -> kode benar -> id peserta disimpan di sesi.
Hasil yang dinilai sebelum verifikasi disimpan sementara di sesi (dihitung server, jadi dapat dipercaya) lalu
dipindahkan ke riwayat saat email terverifikasi. Jawaban per soal tidak pernah disimpan.

Identitas yang sama dipakai IELTS Practice: aplikasi lain memindahkan hasil tertundanya lewat sinyal
`peserta_terverifikasi` (penerima mengembalikan jumlah hasil yang disimpan).
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import get_connection, send_mail
from django.core.validators import validate_email
from django.db import transaction
from django.dispatch import Signal
from django.utils import timezone

from .models import Paket, Percobaan, Peserta, Sertifikat

SESI_PESERTA = 'ukom_peserta'       # id peserta terverifikasi
SESI_CALON = 'ukom_calon'           # {'id': ..., 'nama': ...} menunggu kode
SESI_TERTUNDA = 'ukom_tertunda'     # {nomor paket: ringkasan nilai} sebelum verifikasi
SESI_SEMUA = (SESI_PESERTA, SESI_CALON, SESI_TERTUNDA, 'ielts_tertunda')   # dibersihkan saat keluar/hapus
KODE_BERLAKU = timedelta(minutes=15)
JEDA_KIRIM = timedelta(seconds=60)
SALAH_MAKS = 5
KIRIM_PER_JAM_IP = 10
LAYANAN = {'ukom': ('latihan uji kompetensi JF MKG', '/utilitas/ukom/'),
           'ielts': ('IELTS Practice', '/utilitas/ielts/')}

peserta_terverifikasi = Signal()     # kwargs: request, peserta


def _hash(peserta, kode):
    pesan = f'{peserta.pk}:{peserta.email}:{kode}'.encode()
    return hmac.new(settings.SECRET_KEY.encode(), pesan, hashlib.sha256).hexdigest()


def peserta_sesi(request):
    pid = request.session.get(SESI_PESERTA)
    if not pid:
        return None
    p = Peserta.objects.filter(pk=pid, terverifikasi__isnull=False).first()
    if p is None:
        request.session.pop(SESI_PESERTA, None)
    return p


class Ditolak(Exception):
    def __init__(self, pesan, status=400):
        super().__init__(pesan)
        self.pesan, self.status = pesan, status


def kirim_kode(request, nama, email, ip=None, layanan='ukom'):
    """Buat atau ambil peserta, kirim kode verifikasi. Nama baru baru berlaku setelah kode benar."""
    nama = ' '.join((nama or '').split())[:120]
    email = (email or '').strip().lower()[:254]
    if len(nama) < 3:
        raise Ditolak('Isi nama lengkap (minimal 3 huruf).')
    try:
        validate_email(email)
    except ValidationError:
        raise Ditolak('Alamat email tidak valid.')
    if ip:
        kunci = f'ukom:kode:ip:{ip}'
        n = cache.get(kunci, 0)
        if n >= KIRIM_PER_JAM_IP:
            raise Ditolak('Terlalu banyak permintaan kode dari jaringan ini. Coba lagi nanti.', 429)
        cache.set(kunci, n + 1, 3600)
    p, baru = Peserta.objects.get_or_create(email=email, defaults={'nama': nama})
    kini = timezone.now()
    if p.kode_dikirim and kini - p.kode_dikirim < JEDA_KIRIM:
        detik = int((JEDA_KIRIM - (kini - p.kode_dikirim)).total_seconds()) + 1
        raise Ditolak(f'Kode baru saja dikirim. Tunggu {detik} detik sebelum meminta lagi.', 429)
    kode = f'{secrets.randbelow(10 ** 6):06d}'
    p.kode_hash, p.kode_berlaku, p.kode_dikirim, p.kode_salah = _hash(p, kode), kini + KODE_BERLAKU, kini, 0
    p.save(update_fields=['kode_hash', 'kode_berlaku', 'kode_dikirim', 'kode_salah'])
    judul, jalur = LAYANAN.get(layanan, LAYANAN['ukom'])
    dari = getattr(settings, 'UKOM_EMAIL_DARI', '') or settings.EMAIL_HOST_USER or None
    try:
        _kirim_email(judul, jalur, nama, kode, dari, email)
    except Exception:
        p.kode_hash, p.kode_berlaku, p.kode_dikirim = '', None, None     # gagal kirim: boleh langsung coba lagi
        p.save(update_fields=['kode_hash', 'kode_berlaku', 'kode_dikirim'])
        raise
    request.session[SESI_CALON] = {'id': p.pk, 'nama': nama}
    return p


def _kirim_email(judul, jalur, nama, kode, dari, email):
    send_mail(
        f'Kode verifikasi {judul}: {kode}',
        f'Halo {nama},\n\n'
        f'Kode verifikasi Anda: {kode}\n'
        f'Kode berlaku {int(KODE_BERLAKU.total_seconds() // 60)} menit.\n\n'
        f'Kode ini dipakai untuk menyimpan riwayat nilai dan sertifikat {judul} di {settings.SITE_URL}{jalur}\n'
        'Abaikan email ini bila Anda tidak memintanya.\n\n'
        'Stasiun Geofisika Kelas I Jayapura',
        dari, [email], connection=get_connection(timeout=15))


def cek_kode(request, kode):
    """Kode benar -> peserta terverifikasi dan masuk sesi; hasil tertunda dipindahkan ke riwayat."""
    calon = request.session.get(SESI_CALON) or {}
    p = Peserta.objects.filter(pk=calon.get('id')).first()
    if p is None or not p.kode_hash:
        raise Ditolak('Minta kode verifikasi terlebih dahulu.')
    if p.kode_salah >= SALAH_MAKS or not p.kode_berlaku or timezone.now() > p.kode_berlaku:
        raise Ditolak('Kode sudah tidak berlaku. Minta kode baru.')
    kode = ''.join(ch for ch in str(kode or '') if ch.isdigit())
    if not hmac.compare_digest(_hash(p, kode), p.kode_hash):
        p.kode_salah += 1
        p.save(update_fields=['kode_salah'])
        sisa = SALAH_MAKS - p.kode_salah
        raise Ditolak(f'Kode salah. Sisa {sisa} kali percobaan.' if sisa else 'Kode salah. Minta kode baru.')
    p.nama = calon.get('nama') or p.nama
    p.terverifikasi = p.terverifikasi or timezone.now()
    p.kode_hash, p.kode_berlaku, p.kode_salah = '', None, 0
    p.save(update_fields=['nama', 'terverifikasi', 'kode_hash', 'kode_berlaku', 'kode_salah'])
    request.session.cycle_key()                      # cegah session fixation
    request.session.pop(SESI_CALON, None)
    request.session[SESI_PESERTA] = p.pk
    tertunda = request.session.pop(SESI_TERTUNDA, {}) or {}
    disimpan = 0
    for nomor, r in tertunda.items():
        paket = Paket.objects.filter(nomor=int(nomor)).first()
        if paket:
            simpan(p, paket, r, waktu=datetime.fromisoformat(r['waktu']) if r.get('waktu') else None)
            disimpan += 1
    for _, n in peserta_terverifikasi.send(sender=Peserta, request=request, peserta=p):
        disimpan += n or 0
    return p, disimpan


def ringkas(hasil):
    """Bagian hasil penilaian yang disimpan (tanpa rincian jawaban)."""
    return {'teknis': hasil['teknis']['nilai'], 'manajerial': hasil['manajerial']['nilai'],
            'sosial': hasil['sosial_kultural']['nilai'], 'akhir': hasil['akhir'], 'minimal': hasil['minimal'],
            'lulus': hasil['lulus'], 'dijawab': hasil['dijawab'], 'waktu': timezone.now().isoformat()}


def tunda(request, paket, hasil):
    d = request.session.get(SESI_TERTUNDA) or {}
    d[str(paket.nomor)] = ringkas(hasil)
    request.session[SESI_TERTUNDA] = d


@transaction.atomic
def simpan(peserta, paket, r, waktu=None):
    """Simpan ringkasan nilai; terbitkan/perbarui sertifikat bila memenuhi dan lebih tinggi dari sebelumnya."""
    d = lambda x: Decimal(str(x)).quantize(Decimal('0.01'))
    c = Percobaan.objects.create(
        peserta=peserta, paket=paket, waktu=waktu or timezone.now(), nilai_teknis=d(r['teknis']),
        nilai_manajerial=d(r['manajerial']), nilai_sosial=d(r['sosial']), nilai_akhir=d(r['akhir']),
        minimal=r['minimal'], lulus=bool(r['lulus']), dijawab=r.get('dijawab', 0))
    if c.lulus:
        s = Sertifikat.objects.select_for_update().filter(peserta=peserta, paket=paket).select_related('percobaan').first()
        if s is None:
            Sertifikat.objects.create(peserta=peserta, paket=paket, percobaan=c, nama=peserta.nama,
                                      kode=secrets.token_urlsafe(9))
        elif c.nilai_akhir > s.percobaan.nilai_akhir:
            s.percobaan, s.nama = c, peserta.nama
            s.save(update_fields=['percobaan', 'nama', 'diperbarui'])
    return c
