"""Lapbul dan Infografis › Buletin Tahunan Gempa: pilih tahun, sumber repositori, jarak laut; siapkan (Celery),
tinjau (PDF di halaman), unduh Word/PDF. Penyusunan dokumen: buletin/tahunan.py."""
import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from . import builder, tahunan, wilayah
from .views import DOCX

FILES = {"pdf": (tahunan.PDF_NAME, "application/pdf", "PDF"), "docx": (tahunan.DOCX_NAME, DOCX, "Word")}
TITLE = "Buletin Tahunan Gempa"


def _prod():
    return {
        "title": TITLE,
        "index_url": reverse("buletin:tahunan_index"),
        "siapkan_url": reverse("buletin:tahunan_siapkan"),
        "proses": "penyaringan wilayah, peta GMT, grafik, shakemap, Word, PDF",
    }


def _check(year, sumber, laut):
    if not tahunan.valid(year, sumber, laut):
        raise Http404("Pilihan buletin tahunan tidak valid")


def _args(year, sumber, laut):
    return [year, sumber, laut]


def _file_name(year, sumber, laut, fmt):
    return f"Buletin Gempabumi Tahunan {year} - {tahunan.SUMBER[sumber]} - laut {laut} km.{fmt}"


@login_required
def index(request):
    today = datetime.date.today()
    default_year = today.year if today.month == 12 else today.year - 1
    editions = tahunan.list_editions()
    for e in editions:
        a = _args(e["year"], e["sumber"], e["laut_km"])
        e["pratinjau_url"] = reverse("buletin:tahunan_pratinjau", args=a)
        e["unduh"] = [{"kode": fmt, "label": lab, "url": reverse("buletin:tahunan_unduh", args=a + [fmt])}
                      for fmt, (_f, _c, lab) in FILES.items()]
    return render(request, "buletin/tahunan_index.html", {
        "prod": _prod(), "editions": editions,
        "years": range(today.year, tahunan.TAHUN_AWAL - 1, -1), "default_year": max(default_year, tahunan.TAHUN_AWAL),
        "sumber": list(tahunan.SUMBER_DESC.items()), "default_sumber": "qc",
        "laut_pilihan": wilayah.LAUT_KM_PILIHAN, "default_laut": wilayah.LAUT_KM_BAWAAN,
        "provinsi": wilayah.PROVINSI,
    })


@require_POST
@login_required
def siapkan(request):
    try:
        year, laut = int(request.POST.get("year")), int(request.POST.get("laut_km"))
        sumber = request.POST.get("sumber", "")
        _check(year, sumber, laut)
    except (TypeError, ValueError, Http404):
        messages.error(request, "Pilih tahun, sumber repositori, dan jarak laut yang tersedia.")
        return redirect("buletin:tahunan_index")
    st = tahunan.status(year, sumber, laut)
    if st.get("state") == "building" and not builder.is_stale(st, datetime.timedelta(minutes=45)):
        return redirect("buletin:tahunan_pratinjau", year=year, sumber=sumber, laut=laut)
    tahunan.set_status(year, sumber, laut, state="building", step="Menunggu antrean", error="", warnings=[],
                       started=timezone.now().isoformat(), by=request.user.get_username())
    from . import tasks
    try:
        tasks.build_buletin_tahunan.delay(year, sumber, laut)
    except Exception as exc:                     # noqa: BLE001 — broker (redis) mati
        tahunan.set_status(year, sumber, laut, state="error", error=f"Antrean pekerjaan tidak tersedia: {exc}")
        messages.error(request, "Antrean pekerjaan (Celery) tidak tersedia. Coba lagi beberapa saat.")
        return redirect("buletin:tahunan_index")
    return redirect("buletin:tahunan_pratinjau", year=year, sumber=sumber, laut=laut)


@login_required
def status(request, year, sumber, laut):
    _check(year, sumber, laut)
    st = tahunan.status(year, sumber, laut)
    return JsonResponse({k: st.get(k) for k in ("state", "step", "error", "warnings", "finished")})


@login_required
def pratinjau(request, year, sumber, laut):
    _check(year, sumber, laut)
    st = tahunan.status(year, sumber, laut)
    lab = tahunan.label(year, sumber, laut)
    outdir = tahunan.edisi_dir(year, sumber, laut)
    d = builder.read_json(outdir / "data.json")
    a = _args(year, sumber, laut)
    if st.get("state") != "ready" or not d:
        return render(request, "buletin/proses.html", {
            "prod": _prod(), "label": lab, "st": st,
            "status_url": reverse("buletin:tahunan_status", args=a),
            "fields": [("year", year), ("sumber", sumber), ("laut_km", laut)],
        })
    unduh = [{"kode": fmt, "label": l, "url": reverse("buletin:tahunan_unduh", args=a + [fmt])}
             for fmt, (f, _c, l) in FILES.items() if (outdir / f).is_file()]
    pdf = (outdir / tahunan.PDF_NAME).is_file()
    return render(request, "buletin/tahunan_pratinjau.html", {
        "prod": _prod(), "label": lab, "st": st, "d": d, "unduh": unduh,
        "pdf_url": reverse("buletin:tahunan_unduh", args=a + ["pdf"]) + "?inline=1" if pdf else "",
        "fields": [("year", year), ("sumber", sumber), ("laut_km", laut)],
        "bulan": list(zip(tahunan.BULAN[1:], d["month"], d["felt_bulan"])),
    })


@xframe_options_sameorigin
@login_required
def unduh(request, year, sumber, laut, fmt):
    _check(year, sumber, laut)
    if fmt not in FILES:
        raise Http404
    fname, ctype, _lab = FILES[fmt]
    path = tahunan.edisi_dir(year, sumber, laut) / fname
    if tahunan.status(year, sumber, laut).get("state") != "ready" or not path.is_file():
        raise Http404("Berkas belum siap")
    inline = fmt == "pdf" and request.GET.get("inline") == "1"
    resp = FileResponse(open(path, "rb"), as_attachment=not inline, filename=_file_name(year, sumber, laut, fmt),
                        content_type=ctype)
    resp["X-Robots-Tag"] = "noindex"
    return resp
