from celery import shared_task


@shared_task(soft_time_limit=900, time_limit=960)
def proses(job_id):
    """Jalankan satu pekerjaan utilitas PDF (lihat utilitas/jobs.py)."""
    from .jobs import run
    return run(job_id)
