"""Riwayat band dan sertifikat latihan IELTS untuk peserta terverifikasi (identitas dari ukom.peserta).

Hanya ringkasan Listening/Reading yang disimpan (skor, jumlah soal, band), tidak ada jawaban per soal.
Hasil yang dinilai sebelum verifikasi disimpan sementara di sesi dan dipindahkan lewat sinyal
ukom.peserta.peserta_terverifikasi.
"""
import secrets
from datetime import datetime
from decimal import Decimal

from django.db import transaction
from django.dispatch import receiver
from django.urls import reverse
from django.utils import timezone

from ukom.peserta import peserta_terverifikasi

from .models import Modul, Percobaan, Sertifikat

SESI_TERTUNDA = 'ielts_tertunda'          # {"nomor:jenis": ringkasan}
DINILAI = (Modul.LISTENING, Modul.READING)


def ringkas(hasil):
    return {'skor': hasil['skor'], 'total': hasil['total'], 'band': hasil['band'], 'waktu': timezone.now().isoformat()}


def tunda(request, modul, hasil):
    d = request.session.get(SESI_TERTUNDA) or {}
    d[f'{modul.ujian.nomor}:{modul.jenis}'] = ringkas(hasil)
    request.session[SESI_TERTUNDA] = d


def _terbaik(peserta, ujian, jenis):
    return (Percobaan.objects.filter(peserta=peserta, modul__ujian=ujian, modul__jenis=jenis)
            .order_by('-band', '-skor', 'waktu').first())


@transaction.atomic
def simpan(peserta, modul, r, waktu=None):
    """Simpan satu percobaan; terbitkan/perbarui sertifikat ujian bila Listening dan Reading sudah ada."""
    if modul.jenis not in DINILAI or r.get('band') is None:
        return None
    c = Percobaan.objects.create(peserta=peserta, modul=modul, waktu=waktu or timezone.now(), skor=r['skor'],
                                 total=r['total'], band=Decimal(str(r['band'])))
    ujian = modul.ujian
    li, re_ = _terbaik(peserta, ujian, Modul.LISTENING), _terbaik(peserta, ujian, Modul.READING)
    if li and re_:
        s = Sertifikat.objects.select_for_update().filter(peserta=peserta, ujian=ujian).first()
        if s is None:
            Sertifikat.objects.create(peserta=peserta, ujian=ujian, listening=li, reading=re_, nama=peserta.nama,
                                      kode=secrets.token_urlsafe(9))
        elif (s.listening_id, s.reading_id) != (li.pk, re_.pk):
            s.listening, s.reading, s.nama = li, re_, peserta.nama
            s.save(update_fields=['listening', 'reading', 'nama', 'diperbarui'])
    return c


@receiver(peserta_terverifikasi, dispatch_uid='ielts_pindahkan_tertunda')
def pindahkan_tertunda(sender, request, peserta, **kwargs):
    tertunda = request.session.pop(SESI_TERTUNDA, {}) or {}
    n = 0
    for kunci, r in tertunda.items():
        nomor, _, jenis = kunci.partition(':')
        m = Modul.objects.filter(ujian__nomor=int(nomor), jenis=jenis).select_related('ujian').first() \
            if nomor.isdigit() else None
        if m and simpan(peserta, m, r, waktu=datetime.fromisoformat(r['waktu']) if r.get('waktu') else None):
            n += 1
    return n


def info(org, ujian=None):
    """Data peserta untuk JS: nama, email, tautan riwayat, dan status sertifikat ujian ini."""
    d = {'nama': org.nama, 'email': org.email, 'riwayat': reverse('ielts:saya')}
    if ujian is not None:
        s = Sertifikat.objects.filter(peserta=org, ujian=ujian).select_related('listening', 'reading').first()
        d['sertifikat'] = ({'url': reverse('ielts:unduh_sertifikat', args=[s.kode]), 'nomor': s.nomor,
                            'listening': float(s.listening.band), 'reading': float(s.reading.band)} if s else None)
        sudah = set(Percobaan.objects.filter(peserta=org, modul__ujian=ujian).values_list('modul__jenis', flat=True))
        d['kurang'] = [j for j in DINILAI if j not in sudah]
    return d
