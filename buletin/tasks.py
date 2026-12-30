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


@shared_task
def build_buletin_terbit(year, fmt="menit", redaksi=None, ttd=None):
    """Siapkan Buletin Terbit Terbenam Matahari (Word + PDF). Lihat buletin/terbit.py."""
    from .terbit import build
    return build(year, fmt, redaksi, ttd)


@shared_task
def build_buletin_petir(year, redaksi=None, ttd=None):
    """Siapkan Buletin Tahunan Petir (Word + PDF). Lihat buletin/petir.py."""
    from .petir import build
    return build(year, redaksi, ttd)


@shared_task
def build_buletin_magnet(year, redaksi=None, ttd=None):
    """Siapkan Buletin Tahunan Magnet Bumi (Word + PDF). Lihat buletin/magbumi.py."""
    from .magbumi import build
    return build(year, redaksi, ttd)
