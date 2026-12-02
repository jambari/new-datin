from celery import shared_task


@shared_task
def build_buletin(year, month):
    """Siapkan buletin satu edisi (data, grafik, peta, PDF, Word). Lihat buletin/builder.py."""
    from .builder import build
    return build(year, month)
