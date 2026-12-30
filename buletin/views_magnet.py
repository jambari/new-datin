"""Lapbul dan Infografis › Buletin Tahunan Magnet Bumi: pilih tahun, tanggal tanda tangan, redaksi; siapkan (Celery),
tinjau (PDF di halaman), unduh Word/PDF. Penyusunan dokumen: buletin/magbumi.py."""
import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from . import builder, magbumi, tahunan
from .petir import angka, tgl
from .views import DOCX
from .views_tahunan import KEPALA_BAWAAN, _cocok, _pegawai, _redaksi_post

FILES = {"pdf": (magbumi.PDF_NAME, "application/pdf", "PDF"), "docx": (magbumi.DOCX_NAME, DOCX, "Word")}
TITLE = "Buletin Tahunan Magnet Bumi"


def _prod():
    return {
        "title": TITLE,
        "index_url": reverse("buletin:magnet_index"),
        "siapkan_url": reverse("buletin:magnet_siapkan"),
        "proses": "indeks K dan A, pengukuran absolut, grafik, Word, PDF",
    }


def _check(year):
    if not magbumi.valid(year):
        raise Http404("Tahun buletin magnet bumi tidak valid")


@login_required
def index(request):
    today = datetime.date.today()
    default_year = today.year if today.month == 12 else today.year - 1
    editions = magbumi.list_editions()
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
        e["pratinjau_url"] = reverse("buletin:magnet_pratinjau", args=[e["year"]])
        e["unduh"] = [{"kode": fmt, "label": lab, "url": reverse("buletin:magnet_unduh", args=[e["year"], fmt])}
                      for fmt, (_f, _c, lab) in FILES.items()]
        e["ringkas"] = (f"rata-rata A {angka(e['a_rata'], 1)} · {e.get('n_absolut', 0)} pengukuran absolut"
                        if e.get("a_rata") is not None else "")
    return render(request, "buletin/magnet_index.html", {
        "prod": _prod(), "editions": editions,
        "years": range(today.year, magbumi.TAHUN_AWAL - 1, -1), "default_year": default_year,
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
        return redirect("buletin:magnet_index")
    st = magbumi.status(year)
    ttd = request.POST.get("ttd") or st.get("ttd") or datetime.date.today().isoformat()
    try:
        datetime.date.fromisoformat(ttd)
    except ValueError:
        messages.error(request, "Tanggal tanda tangan tidak valid.")
        return redirect("buletin:magnet_index")
    redaksi = _redaksi_post(request) or st.get("redaksi")
    if st.get("state") == "building" and not builder.is_stale(st, datetime.timedelta(minutes=30)):
        return redirect("buletin:magnet_pratinjau", year=year)
    magbumi.set_status(year, state="building", step="Menunggu antrean", error="", warnings=[],
                       started=timezone.now().isoformat(), by=request.user.get_username(), redaksi=redaksi, ttd=ttd)
    from . import tasks
    try:
        tasks.build_buletin_magnet.delay(year, redaksi, ttd)
    except Exception as exc:                     # noqa: BLE001 — broker (redis) mati
        magbumi.set_status(year, state="error", error=f"Antrean pekerjaan tidak tersedia: {exc}")
        messages.error(request, "Antrean pekerjaan (Celery) tidak tersedia. Coba lagi beberapa saat.")
        return redirect("buletin:magnet_index")
    return redirect("buletin:magnet_pratinjau", year=year)


@login_required
def status(request, year):
    _check(year)
    st = magbumi.status(year)
    return JsonResponse({k: st.get(k) for k in ("state", "step", "error", "warnings", "finished")})


@login_required
def pratinjau(request, year):
    _check(year)
    st = magbumi.status(year)
    outdir = magbumi.edisi_dir(year)
    d = builder.read_json(outdir / "data.json")
    fields = [("year", year)]
    if st.get("state") != "ready" or not d:
        return render(request, "buletin/proses.html", {
            "prod": _prod(), "label": str(year), "st": st,
            "status_url": reverse("buletin:magnet_status", args=[year]), "fields": fields,
        })
    unduh = [{"kode": fmt, "label": l, "url": reverse("buletin:magnet_unduh", args=[year, fmt])}
             for fmt, (f, _c, l) in FILES.items() if (outdir / f).is_file()]
    pdf = (outdir / magbumi.PDF_NAME).is_file()
    t, ab = d["tahun"], d["absolut"]
    bulan = [{"nama": b["nama"], "n": b["n_data"], "a_rata": angka(b["a_rata"], 1) if b["a_rata"] is not None else "–",
              "a_max": f"{angka(b['a_max'], 1)} ({tgl(b['a_max_tanggal'], False)})" if b["a_max"] is not None else "–",
              "k_max": b["k_max"] if b["k_max"] is not None else "–",
              "badai": sum(b["jumlah"][k] for k in magbumi.KRITERIA[1:]),
              "abs": ab["bulan"][i]["n"]} for i, b in enumerate(d["bulan"])]
    at = ab["tahun"]
    return render(request, "buletin/magnet_pratinjau.html", {
        "prod": _prod(), "label": str(year), "st": st, "d": d, "unduh": unduh, "fields": fields,
        "pdf_url": reverse("buletin:magnet_unduh", args=[year, "pdf"]) + "?inline=1" if pdf else "",
        "a_rata": angka(t["a_rata"], 1) if t["a_rata"] is not None else "–",
        "badai": sum(t["jumlah"][k] for k in magbumi.KRITERIA[1:]), "jumlah": t["jumlah"],
        "abs_n": at["n"], "abs_tolak": len(ab["tolak"]), "abs_tanpa": ab["tanpa"],
        "abs_rata": (f"D {magbumi.derajat_menit(at['D'])} · I {magbumi.derajat_menit(at['I'])} · "
                     f"F {angka(at['F'], 1)} nT") if at["n"] else "–",
        "bulan": bulan,
        "ttd": tgl(st["ttd"]) if st.get("ttd") else "",
    })


@xframe_options_sameorigin
@login_required
def unduh(request, year, fmt):
    _check(year)
    if fmt not in FILES:
        raise Http404
    fname, ctype, _lab = FILES[fmt]
    path = magbumi.edisi_dir(year) / fname
    if magbumi.status(year).get("state") != "ready" or not path.is_file():
        raise Http404("Berkas belum siap")
    inline = fmt == "pdf" and request.GET.get("inline") == "1"
    resp = FileResponse(open(path, "rb"), as_attachment=not inline, filename=f"Buletin Tahunan Magnet Bumi {year}.{fmt}",
                        content_type=ctype)
    resp["X-Robots-Tag"] = "noindex"
    return resp
