"""Lapbul dan Infografis › Buletin dan › Lapbul Datin: pilih bulan, siapkan (Celery), tinjau, unduh.

Kedua produk memakai alur yang sama (status.json di builder, daftar edisi, Generate ulang, pratinjau di
tab baru); bedanya di PRODUCTS: nama berkas, task Celery, dan cara menampilkan pratinjau.
"""
import datetime
import mimetypes
import re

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

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PRODUCTS = {
    "buletin": {
        "title": "Buletin", "url": "buletin", "palette": True,
        "files": {"pdf": ("buletin.pdf", "application/pdf", "PDF"), "docx": ("buletin.docx", DOCX, "Word")},
        "nama_berkas": "Buletin Stasiun Geofisika Jayapura",
        "proses": "peta GMT, peta petir, PDF, Word",
        "desc": "Halaman isi Buletin Stasiun Geofisika Kelas I Jayapura (mulai hal. 2) disusun otomatis dari data di "
                "server: gempabumi, gempabumi dirasakan & shakemap, curah hujan, magnet bumi, petir, kegiatan (menu "
                "Berita), dan lampiran terbit/terbenam. Sampul tetap dibuat di Canva. Setiap bulan memakai skema "
                "warna yang berbeda.",
    },
    "lapbul_datin": {
        "title": "Lapbul Datin", "url": "datin", "palette": False,
        "files": {"docx": ("lapbul-datin.docx", DOCX, "Word")},
        "nama_berkas": "Bahan Datin Lapbul",
        "proses": "peta gempabumi dirasakan, shakemap, grafik, peta petir, Word",
        "desc": "Bahan Data & Informasi untuk Laporan Bulanan (bab VI Produk Geofisika, VII Pelayanan Informasi, "
                "VIII Tugas dan Kegiatan Tambahan, Lampiran 1–3) dalam format Word, disusun dari data di server. "
                "Tabel 28–30 disiapkan kosong untuk diisi manual.",
    },
}


def _name(kind, view):
    return f"buletin:{view}" if kind == "buletin" else f"buletin:datin_{view}"


def _prod(kind):
    p = dict(PRODUCTS[kind])
    p["index_url"] = reverse(_name(kind, "index"))
    p["siapkan_url"] = reverse(_name(kind, "siapkan"))
    return p


def _valid(year, month):
    if not (1 <= month <= 12 and 2010 <= year <= 2100):
        raise Http404("Bulan tidak valid")
    if datetime.date(year, month, 1) > datetime.date.today():
        raise Http404("Bulan belum berjalan")


def _file_name(kind, year, month, fmt):
    return f"{PRODUCTS[kind]['nama_berkas']} - {BULAN[month]} {year}.{fmt}"


@login_required
def index(request, kind="buletin"):
    today = datetime.date.today()
    last = today.replace(day=1) - datetime.timedelta(days=1)
    prod = _prod(kind)
    editions = builder.list_editions(kind)
    for e in editions:
        e["palette"] = palette(e["month"]) if prod["palette"] else None
        e["pratinjau_url"] = reverse(_name(kind, "pratinjau"), args=[e["year"], e["month"]])
        e["unduh"] = [{"kode": fmt, "label": label, "url": reverse(_name(kind, "unduh"), args=[e["year"], e["month"], fmt])}
                      for fmt, (_f, _c, label) in prod["files"].items()]
    return render(request, "buletin/index.html", {
        "prod": prod, "editions": editions,
        "default_year": last.year, "default_month": last.month,
        "years": range(today.year, 2019, -1),
        "months": [(i, BULAN[i]) for i in range(1, 13)],
        "palettes": [(i, BULAN[i], PALETTES[i][0], palette(i)) for i in range(1, 13)] if prod["palette"] else [],
    })


@require_POST
@login_required
def siapkan(request, kind="buletin"):
    try:
        year, month = int(request.POST.get("year")), int(request.POST.get("month"))
        _valid(year, month)
    except (TypeError, ValueError, Http404):
        messages.error(request, "Pilih bulan dan tahun yang sudah berjalan.")
        return redirect(_name(kind, "index"))
    st = builder.status(year, month, kind)
    if st.get("state") == "building" and not builder.is_stale(st):
        return redirect(_name(kind, "pratinjau"), year=year, month=month)
    builder.set_status(year, month, kind, state="building", step="Menunggu antrean", error="", warnings=[],
                       started=timezone.now().isoformat(), by=request.user.get_username())
    from . import tasks
    task = tasks.build_buletin if kind == "buletin" else tasks.build_lapbul_datin
    try:
        task.delay(year, month)
    except Exception as exc:                     # noqa: BLE001 — broker (redis) mati
        builder.set_status(year, month, kind, state="error", error=f"Antrean pekerjaan tidak tersedia: {exc}")
        messages.error(request, "Antrean pekerjaan (Celery) tidak tersedia. Coba lagi beberapa saat.")
        return redirect(_name(kind, "index"))
    return redirect(_name(kind, "pratinjau"), year=year, month=month)


@login_required
def status(request, year, month, kind="buletin"):
    _valid(year, month)
    st = builder.status(year, month, kind)
    return JsonResponse({k: st.get(k) for k in ("state", "step", "error", "warnings", "finished")})


def _preview_bar(kind, year, month, st):
    prod = PRODUCTS[kind]
    label = f"{BULAN[month]} {year}"
    links = format_html_join(
        "", '<a class="{}" href="{}">Unduh {}</a>',
        (("pdf" if fmt == "pdf" else "doc", reverse(_name(kind, "unduh"), args=[year, month, fmt]), lab)
         for fmt, (_f, _c, lab) in prod["files"].items()))
    extra = format_html("<span>Skema warna: {}</span>", st.get("palette", "")) if prod["palette"] else ""
    bar = format_html('<div class="pv-bar"><a href="{}">← {}</a><b>Pratinjau {} {}</b>{}<span class="sp"></span>{}</div>',
                      reverse(_name(kind, "index")), prod["title"], prod["title"], label, extra, links)
    warns = st.get("warnings") or []
    if warns:
        bar += format_html('<div class="pv-warn"><b>Perlu dicek:</b><ul>{}</ul></div>',
                           format_html_join("", "<li>{}</li>", ((w,) for w in warns)))
    return bar


PV_STYLE = """<style>
  .pv-bar { position: sticky; top: 0; z-index: 50; display: flex; gap: 10px; align-items: center; flex-wrap: wrap;
            padding: 10px 16px; background: #111827; color: #fff; font: 13px/1.4 system-ui, sans-serif; margin: 0 0 16px; }
  .pv-bar a { color: #fff; text-decoration: none; background: #374151; padding: 6px 12px; border-radius: 6px; font-weight: 600; }
  .pv-bar a.pdf { background: #b91c1c; } .pv-bar a.doc { background: #1d4ed8; } .pv-bar .sp { flex: 1; }
  .pv-warn { max-width: 210mm; margin: 0 auto 12px; background: #fff7d6; border: 1px solid #e0b000; padding: 10px 14px;
             font: 13px/1.5 system-ui, sans-serif; color: #5c4400; border-radius: 6px; }
  .pv-warn ul { margin: 4px 0 0 18px; }
  .pv-doc { max-width: 190mm; margin: 0 auto 40px; background: #fff; padding: 18mm 20mm; box-shadow: 0 2px 12px rgba(0,0,0,.15);
            font-family: 'Times New Roman', serif; }
  .pv-doc img { max-width: 100%; height: auto; }
  .pv-doc table { border-collapse: collapse; margin: 6px auto 12px; font-size: 12px; }
  .pv-doc td, .pv-doc th { border: 1px solid #555; padding: 2px 6px; }
  body.pv { background: #9ca3af; margin: 0; }
</style>"""


@login_required
def pratinjau(request, year, month, kind="buletin"):
    _valid(year, month)
    st = builder.status(year, month, kind)
    outdir = builder.edisi_dir(year, month, kind)
    d = builder.read_json(outdir / "data.json")
    if st.get("state") != "ready" or not d:
        return render(request, "buletin/proses.html", {
            "prod": _prod(kind), "year": year, "month": month, "label": f"{BULAN[month]} {year}", "st": st,
            "status_url": reverse(_name(kind, "status"), args=[year, month]),
        })
    if kind == "lapbul_datin":
        return _pratinjau_lapbul(year, month, st, outdir)

    def asset(name, static=False):
        return static_url(f"buletin/img/{name}") if static else reverse("buletin:gambar", args=[year, month, name])

    html = builder.render_html(d, d.get("_figs", {}), asset, static_v("buletin/buletin.css"))
    html = html.replace("<body>", "<body>" + _preview_bar(kind, year, month, st), 1)
    return _html_response(html)


def _pratinjau_lapbul(year, month, st, outdir):
    """Pratinjau Lapbul Datin: HTML hasil pandoc dari berkas Word (isi persis sama dengan .docx)."""
    from .lapbul import PREVIEW_NAME
    path = outdir / PREVIEW_NAME
    bar = _preview_bar("lapbul_datin", year, month, st)
    if not path.is_file():
        body = '<div class="pv-doc"><p>Pratinjau tidak tersedia. Unduh berkas Word untuk melihat isi.</p></div>'
        return _html_response(f"<!doctype html><html lang='id'><head><meta charset='utf-8'>{PV_STYLE}</head>"
                              f"<body class='pv'>{bar}{body}</body></html>")
    html = path.read_text(encoding="utf-8")
    html = html.replace("</head>", PV_STYLE + "</head>", 1)
    start = html.index("<body")
    open_end = html.index(">", start) + 1
    html = html[:start] + "<body class='pv'>" + bar + "<div class='pv-doc'>" + html[open_end:]
    html = html.replace("</body>", "</div></body>", 1)
    # Blok judul metadata pandoc tidak perlu tampil di atas dokumen.
    html = re.sub(r'<header id="title-block-header">.*?</header>', "", html, count=1, flags=re.S)
    return _html_response(html)


def _html_response(html):
    resp = HttpResponse(html)
    resp["X-Robots-Tag"] = "noindex"
    return resp


@login_required
def gambar(request, year, month, name, kind="buletin"):
    _valid(year, month)
    if "/" in name or "\\" in name or name.startswith("."):
        raise Http404
    path = builder.edisi_dir(year, month, kind) / "img" / name
    if not path.is_file():
        raise Http404
    return FileResponse(open(path, "rb"), content_type=mimetypes.guess_type(name)[0] or "application/octet-stream")


@login_required
def unduh(request, year, month, fmt, kind="buletin"):
    _valid(year, month)
    files = PRODUCTS[kind]["files"]
    if fmt not in files:
        raise Http404
    fname, ctype, _label = files[fmt]
    path = builder.edisi_dir(year, month, kind) / fname
    if builder.status(year, month, kind).get("state") != "ready" or not path.is_file():
        raise Http404("Berkas belum siap")
    return FileResponse(open(path, "rb"), as_attachment=True, filename=_file_name(kind, year, month, fmt),
                        content_type=ctype)
