"""Isi awal panel Pengunjung dari ekspor Google Analytics (theme/data/kunjungan_awal_ga.json).

Angka GA (pengguna aktif per negara selama periode ekspor) disimpan sebagai satu baris per negara
pada tanggal awal periode, sehingga ikut dalam Total dan daftar negara tetapi tidak mengubah
"Hari ini". Idempoten: menjalankan ulang menimpa baris tanggal itu dengan angka yang sama.
"""
import datetime
import json
from pathlib import Path

from django.core.cache import cache
from django.core.management.base import BaseCommand
from django.db import transaction

from theme.middleware import STATISTIK_KUNCI
from theme.models import KunjunganHarian

BERKAS = Path(__file__).resolve().parents[2] / 'data' / 'kunjungan_awal_ga.json'


class Command(BaseCommand):
    help = 'Impor jumlah pengunjung awal per negara dari ekspor Google Analytics.'

    def add_arguments(self, parser):
        parser.add_argument('--berkas', default=str(BERKAS))

    def handle(self, *args, **opt):
        data = json.loads(Path(opt['berkas']).read_text())
        tanggal = datetime.date.fromisoformat(data['tanggal'])
        with transaction.atomic():
            for negara, jumlah in data['negara'].items():
                KunjunganHarian.objects.update_or_create(tanggal=tanggal, negara=negara,
                                                         defaults={'jumlah': jumlah})
        cache.delete(STATISTIK_KUNCI)
        self.stdout.write(f"{len(data['negara'])} negara, {sum(data['negara'].values())} pengunjung "
                          f"pada {tanggal} ({data['sumber']})")
