from celery import shared_task


@shared_task
def transcode_berita_video(job, ext):
    """Konversi video berita yang diunggah ke MP4 H.264 + poster (lihat berita/video.py)."""
    from .video import transcode
    return transcode(job, ext)
