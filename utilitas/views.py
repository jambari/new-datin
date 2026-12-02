"""Operasional › Utilitas PDF: unggah → antre (Celery) → unduh. Terbuka untuk semua pengunjung.

Perlindungan karena publik: batas ukuran/jumlah berkas, batas pekerjaan per IP per jam, batas antrean global,
pemeriksaan tanda tangan berkas, dan hasil hanya bisa diambil oleh sesi pengunggah.
"""
from django.contrib import messages
from django.core.cache import cache
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from logbook.access import client_ip

from . import jobs

SESI = "utilitas_jobs"


def _milik(request, job_id):
    if job_id not in request.session.get(SESI, []) or not jobs.status(job_id):
        raise Http404("Pekerjaan tidak ditemukan atau sudah dihapus")


def _alat(slug):
    if slug not in jobs.TOOLS:
        raise Http404
    t = dict(jobs.TOOLS[slug], slug=slug, tersedia=jobs.tersedia(slug))
    t["accept"] = ",".join(t["terima"]["ext"])
    return t


def index(request):
    return render(request, "utilitas/index.html", {
        "alat": [_alat(s) for s in jobs.TOOLS], "simpan_menit": jobs.SIMPAN_MENIT,
    })


def alat(request, slug):
    t = _alat(slug)
    if request.method != "POST":
        return render(request, "utilitas/alat.html", {
            "t": t, "alat": [_alat(s) for s in jobs.TOOLS], "max_mb": jobs.MAX_BERKAS_MB,
            "total_mb": jobs.MAX_TOTAL_MB, "simpan_menit": jobs.SIMPAN_MENIT,
        })
    return _kirim(request, t)


def _gagal(request, t, pesan, code=400):
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"error": pesan}, status=code)
    messages.error(request, pesan)
    return redirect("utilitas:alat", slug=t["slug"])


def _kirim(request, t):
    if not t["tersedia"]:
        return _gagal(request, t, f"{t['judul']} belum tersedia di server.", 503)
    uploads = request.FILES.getlist("berkas")
    pesan = jobs.validasi(t["slug"], uploads)
    if pesan:
        return _gagal(request, t, pesan)
    kunci = f"utilitas:ip:{client_ip(request)}"
    cache.add(kunci, 0, 3600)
    try:
        jumlah = cache.incr(kunci)
    except ValueError:
        jumlah = 1
    if jumlah > jobs.BATAS_PER_JAM:
        return _gagal(request, t, "Terlalu banyak permintaan dari alamat Anda. Coba lagi dalam satu jam.", 429)
    if jobs.antrean_penuh():
        return _gagal(request, t, "Server sedang sibuk memproses berkas lain. Coba lagi beberapa menit lagi.", 503)
    try:
        job_id = jobs.buat(t["slug"], uploads, {k: request.POST.get(k, "") for k in (*jobs.OPSI, "rentang")})
    except ValueError as exc:
        return _gagal(request, t, str(exc))
    daftar = [j for j in request.session.get(SESI, []) if jobs.status(j)][-19:] + [job_id]
    request.session[SESI] = daftar
    from .tasks import proses
    try:
        proses.delay(job_id)
    except Exception:                                    # noqa: BLE001 — broker (redis) mati
        jobs.hapus(job_id)
        return _gagal(request, t, "Antrean pemrosesan tidak tersedia. Coba lagi beberapa saat.", 503)
    url = reverse("utilitas:hasil", args=[job_id])
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"url": url})
    return redirect(url)


def hasil(request, job_id):
    _milik(request, job_id)
    st = jobs.status(job_id)
    return render(request, "utilitas/hasil.html", {
        "t": _alat(st["tool"]), "job_id": job_id, "st": st, "simpan_menit": jobs.SIMPAN_MENIT,
        "ukuran": jobs.tools.ukuran(st["ukuran"]) if st.get("ukuran") else "",
    })


def status(request, job_id):
    _milik(request, job_id)
    st = jobs.status(job_id)
    return JsonResponse({k: st.get(k) for k in ("state", "error", "info", "hasil")})


def unduh(request, job_id):
    _milik(request, job_id)
    path = jobs.hasil_path(job_id)
    if not path:
        raise Http404("Berkas belum siap")
    resp = FileResponse(open(path, "rb"), as_attachment=True, filename=path.name)
    resp["X-Robots-Tag"] = "noindex"
    resp["Cache-Control"] = "private, no-store"
    return resp


@require_POST
def hapus(request, job_id):
    _milik(request, job_id)
    tool = jobs.status(job_id).get("tool")
    jobs.hapus(job_id)
    request.session[SESI] = [j for j in request.session.get(SESI, []) if j != job_id]
    messages.success(request, "Berkas Anda sudah dihapus dari server.")
    return redirect("utilitas:alat", slug=tool) if tool in jobs.TOOLS else redirect("utilitas:index")
