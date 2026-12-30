"""Hitung D, I, F (dan H, Z, X, Y) pengamatan MinGeo dari bacaan lingkaran yang tersimpan.

Tanpa --simpan hanya menampilkan hasil. Ditulis dengan queryset.update(), jadi save() dan signal
(kabar Telegram) tidak dipanggil.
"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from magnet.models import MagneticObservation
from magnet.reduksi import komponen, reduksi_mingeo


class Command(BaseCommand):
    help = "Reduksi pengamatan absolut MinGeo (grad) menjadi D, I, F dari bacaan lingkaran yang tersimpan."

    def add_arguments(self, parser):
        parser.add_argument("--simpan", action="store_true", help="Tulis hasil ke basis data")
        parser.add_argument("--timpa", action="store_true", help="Hitung ulang juga baris yang sudah berisi D, I, F")
        parser.add_argument("--tahun", type=int, nargs="*", help="Hanya tahun tertentu")

    def handle(self, *args, **o):
        qs = MagneticObservation.objects.order_by("observation_date", "session", "pk")
        if o["tahun"]:
            qs = qs.filter(observation_date__year__in=o["tahun"])
        rows = [x for x in qs if x.is_mingeo]
        ubah, lewat, gagal = [], 0, []
        for x in rows:
            if not o["timpa"] and None not in (x.declination, x.inclination, x.total_intensity):
                lewat += 1
                continue
            h = reduksi_mingeo(x.cr_awal, x.cl_awal, x.cr_akhir, x.cl_akhir, x.deklinasi_readings,
                               x.inklinasi_readings)
            if not h:
                gagal.append(x)
                continue
            h.update(komponen(h["total_intensity"], h["declination"], h["inclination"]))
            ubah.append((x, h))
            self.stdout.write(f"{x.pk:>6} {x.observation_date} {x.session:<10} D {h['declination']:8.4f}  "
                              f"I {h['inclination']:9.4f}  F {h['total_intensity']:9.1f}")
        for x in gagal:
            self.stderr.write(self.style.WARNING(f"{x.pk} {x.observation_date} {x.session}: bacaan belum lengkap"))
        if o["simpan"]:
            with transaction.atomic():
                for x, h in ubah:
                    MagneticObservation.objects.filter(pk=x.pk).update(
                        **{k: Decimal(str(v)) for k, v in h.items()})
        self.stdout.write(self.style.SUCCESS(
            f"{len(rows)} pengamatan MinGeo: {len(ubah)} {'disimpan' if o['simpan'] else 'dihitung (belum disimpan)'}, "
            f"{lewat} sudah berisi, {len(gagal)} bacaan belum lengkap."))
