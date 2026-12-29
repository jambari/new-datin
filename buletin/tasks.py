from celery import shared_task


@shared_task
def build_buletin(year, month):
    """Siapkan buletin satu edisi (data, grafik, peta, PDF, Word). Lihat buletin/builder.py."""
    from .builder import build
    return build(year, month)


@shared_task
def build_lapbul_datin(year, month):
    """Siapkan bahan Lapbul Datin (Word) satu bulan. Lihat buletin/lapbul.py."""
    from .lapbul import build
    return build(year, month)


@shared_task
def build_buletin_tahunan(year, sumber, laut_km, redaksi=None):
    """Siapkan Buletin Tahunan Gempa (Word + PDF). Lihat buletin/tahunan.py."""
    from .tahunan import build
    return build(year, sumber, laut_km, redaksi)
