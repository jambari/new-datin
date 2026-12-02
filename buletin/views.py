"""Lapbul dan Infografis › Buletin: pilih bulan, siapkan (Celery), tinjau, unduh PDF / Word."""
import datetime
import mimetypes

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.templatetags.static import static as static_url
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html, format_html_join
from django.views.decorators.http import require_POST

from gempa.templatetags.static_v import static_v

from . import builder
from .data import BULAN
from .palettes import PALETTES, palette

FILES = {"pdf": ("buletin.pdf", "application/pdf"),
         "docx": ("buletin.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}


def _valid(year, month):
    if not (1 <= month <= 12 and 2010 <= year <= 2100):
        raise Http404("Bulan tidak valid")
    if datetime.date(year, month, 1) > datetime.date.today():
        raise Http404("Bulan belum berjalan")


def _file_name(year, month, fmt):
    return f"Buletin Stasiun Geofisika Jayapura - {BULAN[month]} {year}.{fmt}"


@login_required
def index(request):
    today = datetime.date.today()
    last = today.replace(day=1) - datetime.timedelta(days=1)
    editions = builder.list_editions()
    for e in editions:
        e["palette"] = palette(e["month"])
    return render(request, "buletin/index.html", {
        "editions": editions,
        "default_year": last.year, "default_month": last.month,
        "years": range(today.year, 2019, -1),
        "months": [(i, BULAN[i]) for i in range(1, 13)],
        "palettes": [(i, BULAN[i], PALETTES[i][0], palette(i)) for i in range(1, 13)],
    })


@require_POST
@login_required
def siapkan(request):
    try:
        year, month = int(request.POST.get("year")), int(request.POST.get("month"))
        _valid(year, month)
    except (TypeError, ValueError, Http404):
        messages.error(request, "Pilih bulan dan tahun yang sudah berjalan.")
        return redirect("buletin:index")
    st = builder.status(year, month)
    if st.get("state") == "building" and not builder.is_stale(st):
        return redirect("buletin:pratinjau", year=year, month=month)
    builder.set_status(year, month, state="building", step="Menunggu antrean", error="", warnings=[],
                       started=timezone.now().isoformat(), by=request.user.get_username())
    from .tasks import build_buletin
    try:
        build_buletin.delay(year, month)
    except Exception as exc:                     # noqa: BLE001 — broker (redis) mati
        builder.set_status(year, month, state="error", error=f"Antrean pekerjaan tidak tersedia: {exc}")
        messages.error(request, "Antrean pekerjaan (Celery) tidak tersedia. Coba lagi beberapa saat.")
        return redirect("buletin:index")
    return redirect("buletin:pratinjau", year=year, month=month)


@login_required
def status(request, year, month):
    _valid(year, month)
    st = builder.status(year, month)
    return JsonResponse({k: st.get(k) for k in ("state", "step", "error", "warnings", "finished")})


def _preview_bar(year, month, st):
    label = f"{BULAN[month]} {year}"
    bar = format_html(
        '<div class="pv-bar"><a href="{}">← Buletin</a><b>Pratinjau Buletin {}</b><span>Skema warna: {}</span>'
        '<span class="sp"></span><a class="pdf" href="{}">Unduh PDF</a><a class="doc" href="{}">Unduh Word</a></div>',
        reverse("buletin:index"), label, st.get("palette", ""),
        reverse("buletin:unduh", args=[year, month, "pdf"]), reverse("buletin:unduh", args=[year, month, "docx"]))
    warns = st.get("warnings") or []
    if warns:
        bar += format_html('<div class="pv-warn"><b>Perlu dicek sebelum terbit:</b><ul>{}</ul></div>',
                           format_html_join("", "<li>{}</li>", ((w,) for w in warns)))
    return bar


@login_required
def pratinjau(request, year, month):
    _valid(year, month)
    st = builder.status(year, month)
    d = builder.read_json(builder.edisi_dir(year, month) / "data.json")
    if st.get("state") != "ready" or not d:
        return render(request, "buletin/proses.html", {
            "year": year, "month": month, "label": f"{BULAN[month]} {year}", "st": st,
            "status_url": reverse("buletin:status", args=[year, month]),
        })

    def asset(name, static=False):
        return static_url(f"buletin/img/{name}") if static else reverse("buletin:gambar", args=[year, month, name])

    html = builder.render_html(d, d.get("_figs", {}), asset, static_v("buletin/buletin.css"))
    html = html.replace("<body>", "<body>" + _preview_bar(year, month, st), 1)
    return _html_response(html)


def _html_response(html):
    resp = HttpResponse(html)
    resp["X-Robots-Tag"] = "noindex"
    return resp


@login_required
def gambar(request, year, month, name):
    _valid(year, month)
    if "/" in name or "\\" in name or name.startswith("."):
        raise Http404
    path = builder.edisi_dir(year, month) / "img" / name
    if not path.is_file():
        raise Http404
    return FileResponse(open(path, "rb"), content_type=mimetypes.guess_type(name)[0] or "application/octet-stream")


@login_required
def unduh(request, year, month, fmt):
    _valid(year, month)
    if fmt not in FILES:
        raise Http404
    fname, ctype = FILES[fmt]
    path = builder.edisi_dir(year, month) / fname
    if builder.status(year, month).get("state") != "ready" or not path.is_file():
        raise Http404("Buletin belum siap")
    return FileResponse(open(path, "rb"), as_attachment=True, filename=_file_name(year, month, fmt),
                        content_type=ctype)

