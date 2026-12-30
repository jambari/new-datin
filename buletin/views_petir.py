"""Lapbul dan Infografis › Buletin Tahunan Petir: pilih tahun, tanggal tanda tangan, redaksi; siapkan (Celery), tinjau
(PDF di halaman), unduh Word/PDF. Penyusunan dokumen: buletin/petir.py."""
import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from . import builder, petir, tahunan
from .views import DOCX
from .views_tahunan import KEPALA_BAWAAN, _cocok, _pegawai, _redaksi_post

FILES = {"pdf": (petir.PDF_NAME, "application/pdf", "PDF"), "docx": (petir.DOCX_NAME, DOCX, "Word")}
TITLE = "Buletin Tahunan Petir"


def _prod():
    return {
        "title": TITLE,
        "index_url": reverse("buletin:petir_index"),
        "siapkan_url": reverse("buletin:petir_siapkan"),
        "proses": "hitung sambaran unik, 13 peta kerapatan, grafik, Word, PDF",
    }


def _check(year):
    if not petir.valid(year):
        raise Http404("Tahun buletin petir tidak valid")


def _file_name(year, fmt):
    return f"Buletin Tahunan Listrik Udara {year}.{fmt}"


@login_required
def index(request):
    today = datetime.date.today()
    default_year = today.year if today.month == 12 else today.year - 1
    editions = petir.list_editions()
    pegawai = _pegawai()
    dipakai = [e for e in editions if e.get("redaksi")]
    terakhir = (max(dipakai, key=lambda e: e.get("started") or "")["redaksi"] if dipakai
                else tahunan.REDAKSI_BAWAAN)
    editor = _cocok(terakhir.get("editor"), pegawai)
    kepala_nama = terakhir.get("kepala") or tahunan.REDAKSI_BAWAAN["kepala"]
    kepala = (None if kepala_nama == tahunan.REDAKSI_BAWAAN["kepala"]
              else next((p for p in pegawai if tahunan.nama_rapi(p.nama) == kepala_nama), None))
    tim_ids = {p.pk for p in (_cocok(n, pegawai) for n in terakhir.get("tim", [])) if p}
    for e in editions:
        e["pratinjau_url"] = reverse("buletin:petir_pratinjau", args=[e["year"]])
        e["total_teks"] = petir.angka(e["total"]) if e.get("total") is not None else None
        e["unduh"] = [{"kode": fmt, "label": lab, "url": reverse("buletin:petir_unduh", args=[e["year"], fmt])}
                      for fmt, (_f, _c, lab) in FILES.items()]
    return render(request, "buletin/petir_index.html", {
        "prod": _prod(), "editions": editions,
        "years": range(today.year, petir.TAHUN_AWAL - 1, -1), "default_year": default_year,
        "today": today.isoformat(),
        "pegawai": [(p.pk, tahunan.nama_rapi(p.nama), p.jabatan) for p in pegawai],
        "editor_id": editor.pk if editor else None, "tim_ids": tim_ids,
        "kepala_bawaan": (KEPALA_BAWAAN, tahunan.REDAKSI_BAWAAN["kepala"]), "kepala_id": kepala.pk if kepala else None,
    })


@require_POST
@login_required
def siapkan(request):
    try:
        year = int(request.POST.get("year"))
        _check(year)
    except (TypeError, ValueError, Http404):
        messages.error(request, "Pilih tahun yang tersedia.")
        return redirect("buletin:petir_index")
    st = petir.status(year)
    ttd = request.POST.get("ttd") or st.get("ttd") or datetime.date.today().isoformat()
    try:
        datetime.date.fromisoformat(ttd)
    except ValueError:
        messages.error(request, "Tanggal tanda tangan tidak valid.")
        return redirect("buletin:petir_index")
    redaksi = _redaksi_post(request) or st.get("redaksi")
    if st.get("state") == "building" and not builder.is_stale(st, datetime.timedelta(minutes=30)):
        return redirect("buletin:petir_pratinjau", year=year)
    petir.set_status(year, state="building", step="Menunggu antrean", error="", warnings=[],
                     started=timezone.now().isoformat(), by=request.user.get_username(), redaksi=redaksi, ttd=ttd)
    from . import tasks
    try:
        tasks.build_buletin_petir.delay(year, redaksi, ttd)
    except Exception as exc:                     # noqa: BLE001 — broker (redis) mati
        petir.set_status(year, state="error", error=f"Antrean pekerjaan tidak tersedia: {exc}")
        messages.error(request, "Antrean pekerjaan (Celery) tidak tersedia. Coba lagi beberapa saat.")
        return redirect("buletin:petir_index")
    return redirect("buletin:petir_pratinjau", year=year)


@login_required
def status(request, year):
    _check(year)
    st = petir.status(year)
    return JsonResponse({k: st.get(k) for k in ("state", "step", "error", "warnings", "finished")})


@login_required
def pratinjau(request, year):
    _check(year)
    st = petir.status(year)
    outdir = petir.edisi_dir(year)
    d = builder.read_json(outdir / "data.json")
    fields = [("year", year)]
    if st.get("state") != "ready" or not d:
        return render(request, "buletin/proses.html", {
            "prod": _prod(), "label": str(year), "st": st,
            "status_url": reverse("buletin:petir_status", args=[year]), "fields": fields,
        })
    unduh = [{"kode": fmt, "label": l, "url": reverse("buletin:petir_unduh", args=[year, fmt])}
             for fmt, (f, _c, l) in FILES.items() if (outdir / f).is_file()]
    pdf = (outdir / petir.PDF_NAME).is_file()
    t = d["tahun"]
    bulan = [{"nama": b["nama"], "pos": petir.angka(b["pos"]), "neg": petir.angka(b["neg"]),
              "total": petir.angka(b["total"]), "aktif": b["aktif"],
              "puncak": f"{petir.tgl(b['puncak']['tanggal'], False)} ({petir.angka(b['puncak']['n'])})"
              if b["puncak"] else "–"} for b in d["bulan"]]
    return render(request, "buletin/petir_pratinjau.html", {
        "prod": _prod(), "label": str(year), "st": st, "d": d, "unduh": unduh, "fields": fields,
        "pdf_url": reverse("buletin:petir_unduh", args=[year, "pdf"]) + "?inline=1" if pdf else "",
        "total": petir.angka(t["total"]), "pos": petir.angka(t["pos"]), "neg": petir.angka(t["neg"]),
        "mentah": petir.angka(t.get("mentah") or 0), "bulan": bulan,
        "ttd": petir.tanggal_id(datetime.date.fromisoformat(st["ttd"])) if st.get("ttd") else "",
    })


@xframe_options_sameorigin
@login_required
def unduh(request, year, fmt):
    _check(year)
    if fmt not in FILES:
        raise Http404
    fname, ctype, _lab = FILES[fmt]
    path = petir.edisi_dir(year) / fname
    if petir.status(year).get("state") != "ready" or not path.is_file():
        raise Http404("Berkas belum siap")
    inline = fmt == "pdf" and request.GET.get("inline") == "1"
    resp = FileResponse(open(path, "rb"), as_attachment=not inline, filename=_file_name(year, fmt),
                        content_type=ctype)
    resp["X-Robots-Tag"] = "noindex"
    return resp
