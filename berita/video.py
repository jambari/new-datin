"""Video di isi berita: unggah → konversi ke MP4 H.264 (ffmpeg, lewat Celery) → <video> di isi.

Status pekerjaan disimpan sebagai berkas di MEDIA_ROOT (tanpa tabel baru):

    berita/video-src/<job>.<ext>         berkas asli yang diunggah (dihapus setelah selesai)
    berita/video/<job>.mp4               hasil siap putar (faststart, sisi terpanjang ≤ 1280 px)
    berita/video/<job>.jpg               gambar poster
    berita/video/<job>.err               pesan bila konversi gagal

Kenapa dikonversi: video ponsel (MOV/HEVC iPhone) tidak bisa diputar di banyak browser.
Kenapa di Celery: konversi bisa lebih lama dari batas request gunicorn (30 detik).
"""
import logging
import os
import re
import subprocess
from pathlib import Path

from django.conf import settings
from django.core.files.storage import default_storage

logger = logging.getLogger(__name__)

MAX_VIDEO_BYTES = 100 * 1024 * 1024          # sama dengan client_max_body_size nginx .189
VIDEO_EXTS = {'.mp4', '.m4v', '.mov', '.webm', '.mkv', '.3gp'}
SRC_DIR = 'berita/video-src'
OUT_DIR = 'berita/video'
MAX_SISI = 1280
FFMPEG_TIMEOUT = 20 * 60                      # detik
JOB_RE = re.compile(r'^[0-9a-f]{32}$')


def ffmpeg_bin():
    return getattr(settings, 'FFMPEG_BIN', 'ffmpeg')


def src_name(job, ext):
    return f'{SRC_DIR}/{job}{ext}'


def out_names(job):
    return f'{OUT_DIR}/{job}.mp4', f'{OUT_DIR}/{job}.jpg', f'{OUT_DIR}/{job}.err'


def status(job):
    """{'status': 'ready'|'processing'|'error'|'unknown', ...} untuk endpoint status."""
    if not JOB_RE.match(job or ''):
        return {'status': 'unknown'}
    mp4, jpg, err = out_names(job)
    if default_storage.exists(mp4):
        out = {'status': 'ready', 'url': default_storage.url(mp4)}
        if default_storage.exists(jpg):
            out['poster'] = default_storage.url(jpg)
        return out
    if default_storage.exists(err):
        with default_storage.open(err) as f:
            return {'status': 'error', 'error': f.read().decode('utf-8', 'replace')[:300]}
    if any(default_storage.exists(src_name(job, e)) for e in VIDEO_EXTS):
        return {'status': 'processing'}
    return {'status': 'unknown'}


def _run(cmd):
    proc = subprocess.run(cmd, capture_output=True, timeout=FFMPEG_TIMEOUT)
    if proc.returncode != 0:
        tail = proc.stderr.decode('utf-8', 'replace').strip().splitlines()[-3:]
        raise RuntimeError(' / '.join(tail) or f'ffmpeg keluar dengan kode {proc.returncode}')


def transcode(job, ext):
    """Konversi berkas asli `job` ke MP4 + poster. Tidak melempar exception; gagal → berkas .err."""
    if not JOB_RE.match(job or '') or ext not in VIDEO_EXTS:
        return False
    src = default_storage.path(src_name(job, ext))
    mp4, jpg, err = (default_storage.path(n) for n in out_names(job))
    Path(mp4).parent.mkdir(parents=True, exist_ok=True)
    tmp = mp4 + '.part.mp4'
    skala = (f"scale='if(gte(iw,ih),min({MAX_SISI},iw),-2)':"
             f"'if(gte(iw,ih),-2,min({MAX_SISI},ih))'")
    try:
        _run([ffmpeg_bin(), '-hide_banner', '-loglevel', 'error', '-y', '-i', src,
              '-map', '0:v:0', '-map', '0:a:0?', '-vf', skala,
              '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '24', '-pix_fmt', 'yuv420p',
              '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', tmp])
        try:
            _run([ffmpeg_bin(), '-hide_banner', '-loglevel', 'error', '-y', '-ss', '1', '-i', tmp,
                  '-frames:v', '1', '-q:v', '4', jpg])
        except RuntimeError:                       # video < 1 detik: ambil frame pertama
            _run([ffmpeg_bin(), '-hide_banner', '-loglevel', 'error', '-y', '-i', tmp,
                  '-frames:v', '1', '-q:v', '4', jpg])
        os.replace(tmp, mp4)                      # baru "ready" setelah berkas utuh
        os.remove(src)
        return True
    except Exception as exc:                      # noqa: BLE001 — selalu catat, jangan jatuhkan worker
        logger.warning('Konversi video berita %s gagal: %s', job, exc)
        for p in (tmp,):
            if os.path.exists(p):
                os.remove(p)
        with open(err, 'w', encoding='utf-8') as f:
            f.write(f'Video tidak bisa diproses: {exc}'[:300])
        return False
