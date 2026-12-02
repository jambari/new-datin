"""Bangun satu edisi buletin: data → gambar → HTML → PDF (Chrome headless) + Word (python-docx).

Berkas edisi di PRIVATE_MEDIA_ROOT/buletin/<YYYY-MM>/ (tidak disajikan nginx; pratinjau dan unduhan
lewat view yang wajib login):

    status.json     {"state": "building"|"ready"|"error", "step", "warnings", "error", ...}
    data.json       data edisi + daftar gambar (dipakai ulang untuk pratinjau)
    img/            grafik, peta, shakemap, foto kegiatan
    buletin.html    dokumen untuk Chrome (aset lewat file://)
    buletin.pdf     halaman isi (hal. 2 dst.; sampul dibuat di Canva)
    buletin.docx    versi Word yang bisa disunting
"""
import datetime
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.safestring import mark_safe

from . import data as data_mod
from . import figures
from .pages import render_pages
from .palettes import css_vars, palette

logger = logging.getLogger(__name__)

EDISI_RE = re.compile(r"^(\d{4})-(\d{2})$")
CHROME_TIMEOUT = 180


def edisi_key(year, month):
    return f"{year:04d}-{month:02d}"


# Jenis produk: folder di PRIVATE_MEDIA_ROOT. Lapbul Datin (buletin/lapbul.py) memakai penyimpanan yang sama.
KINDS = ("buletin", "lapbul_datin")


def edisi_dir(year, month, kind="buletin"):
    assert kind in KINDS
    return Path(settings.PRIVATE_MEDIA_ROOT) / kind / edisi_key(year, month)


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, obj):
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def status(year, month, kind="buletin"):
    st = read_json(edisi_dir(year, month, kind) / "status.json")
    return st or {"state": "none"}


def set_status(year, month, kind="buletin", **fields):
    d = edisi_dir(year, month, kind)
    d.mkdir(parents=True, exist_ok=True)
    st = read_json(d / "status.json", {}) or {}
    st.update(fields)
    write_json(d / "status.json", st)
    return st


def list_editions(kind="buletin"):
    root = Path(settings.PRIVATE_MEDIA_ROOT) / kind
    out = []
    if root.is_dir():
        for p in sorted(root.iterdir(), reverse=True):
            m = EDISI_RE.match(p.name)
            if m and p.is_dir():
                y, mo = int(m.group(1)), int(m.group(2))
                out.append({"year": y, "month": mo, "label": f"{data_mod.BULAN[mo]} {y}", **status(y, mo, kind)})
    return out


# --------------------------------------------------------------------- gambar
def make_figures(d, outdir, pal, warn):
    """Buat semua gambar; kegagalan satu gambar dicatat di `warn`, tidak menghentikan buletin."""
    img = outdir / "img"
    if img.exists():
        shutil.rmtree(img)
    img.mkdir(parents=True)
    s, navy, lab = pal["sections"], pal["base"], d["label"]
    figs = {}

    def run(key, label, fn, *args, **kw):
        try:
            figs[key] = fn(*args, **kw)
        except Exception as exc:                  # noqa: BLE001 — buletin tetap jadi tanpa gambar ini
            logger.warning("Buletin %s: gambar %s gagal: %s", lab, key, exc)
            warn.append(f"{label} tidak bisa dibuat: {str(exc)[:200]}")

    g, h, m, p = d["gempa"], d["hujan"], d["magnet"], d["petir"]
    try:
        figs["peta_seismisitas"] = figures.seismicity_map(img / "peta-seismisitas.png", d["year"], d["month"])
    except Exception as exc:                      # noqa: BLE001 — PyGMT gagal: pakai peta cadangan
        logger.warning("Buletin %s: peta GMT gagal: %s", lab, exc)
        run("peta_seismisitas", "Peta seismisitas (GMT maupun cadangan OSM)", figures.seismicity_map_fallback,
            img / "peta-seismisitas.png", d["year"], d["month"])
        if figs.get("peta_seismisitas"):
            figs["peta_seismisitas_cadangan"] = True
            warn.append(f"Peta GMT gagal dibuat ({str(exc)[:150]}); dipakai peta cadangan OpenStreetMap. "
                        "Siapkan ulang bila ingin peta GMT.")
    if g["n"]:
        run("gempa_mag", "Grafik magnitudo", figures.hbars, img / "gempa-magnitudo.png", g["mag_dist"], s["s2"], navy)
        run("gempa_depth", "Grafik kedalaman", figures.hbars, img / "gempa-kedalaman.png", g["depth_dist"], s["s2"],
            navy)
    for i, f in enumerate(g["felt"]):
        if f["image_path"]:
            run(f"shakemap_{i}", f"Shakemap {f['tanggal']}", figures.copy_image, f["image_path"],
                img / f"shakemap-{i + 1:02d}.jpg")
        else:
            warn.append(f"Gempabumi dirasakan {f['tanggal']} (M {f['mag']}) belum punya shakemap.")
    days = [x["day"] for x in h["days"]]
    if h["n_data"]:
        top = max(x["obs"] or 0 for x in h["days"])
        run("hujan_harian", "Grafik hujan harian", figures.daily_bars, img / "hujan-harian.png", days,
            [x["obs"] for x in h["days"]], s["s3"], navy, f"Tanggal ({lab})", label_min=0.5,
            colors=[navy if (x["obs"] or 0) == top and top > 0 else s["s3"] for x in h["days"]])
        run("hujan_kategori", "Grafik kategori hujan", figures.hbars, img / "hujan-kategori.png", h["kategori"],
            s["s3"], navy, pct=True, w=86)
    if any(x["a"] is not None for x in m["days"]):
        run("a_index", "Grafik A-indeks", figures.daily_bars, img / "a-indeks.png", [x["day"] for x in m["days"]],
            [x["a"] for x in m["days"]], s["s4"], navy, f"Tanggal ({lab})",
            ymax=max(70, (max((x["a"] or 0) for x in m["days"]) * 1.15)), label_min=30,
            colors=["#C0392B" if (x["a"] or 0) >= 50 else "#D99A00" if (x["a"] or 0) >= 30 else s["s4"]
                    for x in m["days"]],
            thresholds=[(30, "#D99A00", "Badai kecil · 30"), (50, "#C0392B", "Badai menengah · 50")], h=46)
        run("k_index", "Grafik K-indeks", figures.kindex_bars, img / "k-indeks.png", m["days"], navy,
            f"Tanggal ({lab}, UTC)")
    if p["total"]:
        run("petir_harian", "Grafik petir harian", figures.petir_bars, img / "petir-harian.png", p["days"], s["s5"],
            navy, navy, f"Tanggal ({lab}, WIT)")
    if p["has_grid"]:
        run("peta_petir", "Peta kerapatan petir", figures.petir_density_map, img / "peta-petir.png", d["year"],
            d["month"])
    else:
        warn.append("Grid bulanan petir belum tersedia, peta kerapatan tidak dimuat.")
    try:
        from . import sesar
        png, d["sesar"] = sesar.render_png()
        shutil.copyfile(png, img / "peta-sesar-papua.png")
        figs["peta_sesar"] = "peta-sesar-papua.png"
    except Exception as exc:                      # noqa: BLE001 — lampiran tanpa peta sesar
        logger.warning("Buletin %s: peta sesar gagal: %s", lab, exc)
        warn.append(f"Peta sesar aktif Papua tidak bisa dibuat: {str(exc)[:200]}")
        d.setdefault("sesar", [])
    for i, k in enumerate(d["kegiatan"]):
        for j, (path, _cap) in enumerate(k["images"]):
            run(f"berita_{i}_{j}", f"Foto kegiatan {k['tanggal']}", figures.copy_image, path,
                img / f"kegiatan-{i + 1:02d}-{j + 1}.jpg")
    return figs


# --------------------------------------------------------------------- HTML & PDF
def static_dir():
    css = finders.find("buletin/buletin.css")
    return Path(css).parent


def render_html(d, figs, asset, css_href):
    pal = palette(d["month"])
    pages, _ = render_pages(d, figs, pal, asset)
    return render_to_string("buletin/dokumen.html", {
        "title": f"Buletin Stasiun Geofisika Kelas I Jayapura · Edisi {d['label']}",
        "css_href": css_href, "css_vars": mark_safe(css_vars(pal)), "pages": mark_safe("".join(pages)),
    })


def file_asset_resolver():
    sdir = static_dir()

    def asset(name, static=False):
        return (sdir / "img" / name).as_uri() if static else f"img/{name}"
    return asset


def print_pdf(html_path, pdf_path):
    chrome = getattr(settings, "BULETIN_CHROME", "google-chrome")
    part = pdf_path.with_suffix(".part.pdf")
    with tempfile.TemporaryDirectory(prefix="buletin-chrome-") as profile:
        cmd = [chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--allow-file-access-from-files",
               "--no-first-run", "--disable-extensions", f"--user-data-dir={profile}",
               f"--print-to-pdf={part}", html_path.as_uri()]
        proc = subprocess.run(cmd, capture_output=True, timeout=CHROME_TIMEOUT, text=True)
    if proc.returncode != 0 or not part.exists() or part.stat().st_size == 0:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Chrome gagal mencetak PDF (kode {proc.returncode}): {proc.stderr[-400:]}")
    os.replace(part, pdf_path)


# --------------------------------------------------------------------- utama
def build(year, month):
    """Bangun edisi; selalu meninggalkan status.json ready/error. Mengembalikan True bila berhasil."""
    outdir = edisi_dir(year, month)
    outdir.mkdir(parents=True, exist_ok=True)
    warn = []
    try:
        set_status(year, month, state="building", step="Mengambil data", error="")
        d = data_mod.collect(year, month)
        pal = palette(month)
        set_status(year, month, step="Membuat grafik dan peta")
        figs = make_figures(d, outdir, pal, warn)
        d["_figs"] = figs
        write_json(outdir / "data.json", d)
        set_status(year, month, step="Mencetak PDF")
        html_path = outdir / "buletin.html"
        html_path.write_text(render_html(d, figs, file_asset_resolver(), (static_dir() / "buletin.css").as_uri()),
                             encoding="utf-8")
        print_pdf(html_path, outdir / "buletin.pdf")
        set_status(year, month, step="Menyusun dokumen Word")
        from .docx_export import build_docx
        build_docx(d, figs, pal, outdir / "img", outdir / "buletin.docx")
        set_status(year, month, state="ready", step="Selesai", warnings=warn,
                   finished=timezone.now().isoformat(), palette=pal["name"])
        return True
    except Exception as exc:                      # noqa: BLE001 — status error untuk halaman
        logger.exception("Buletin %s-%s gagal", year, month)
        set_status(year, month, state="error", error=str(exc)[:500], warnings=warn,
                   finished=timezone.now().isoformat())
        return False


def is_stale(st, max_age=datetime.timedelta(minutes=30)):
    """Status 'building' yang terlalu lama (worker mati di tengah jalan) boleh diulang."""
    if st.get("state") != "building":
        return False
    try:
        started = datetime.datetime.fromisoformat(st.get("started", ""))
    except ValueError:
        return True
    return timezone.now() - started > max_age
