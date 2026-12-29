"""Buletin Tahunan Gempa (Lapbul dan Infografis › Buletin Tahunan Gempa): Word + PDF satu tahun.

Pilihan: tahun, sumber repositori (Repositori Angkasa = qc_review, atau Integrasi = EventBrowser), dan
jarak laut dari garis pantai. Kejadian disaring ke wilayah Papua, Papua Pegunungan, dan Papua Selatan
beserta lautnya (buletin/wilayah.py); gempabumi dirasakan diambil dari menu Shakemap (FeltEarthquake +
gambar ShakemapEvent) dengan saringan wilayah yang sama, lalu shakemap tiap kejadian dimuat per bulan.

Dokumen Word disusun dari buletin/docx_templates/buletin_tahunan.docx ("BULETIN GEMPABUMI TAHUNAN
2026.docx"): halaman depan sampai Kondisi Geologi dan Tektonik dipakai apa adanya (tahun dan angka
Kata Pengantar diperbarui); mulai kotak "Catatan Gempabumi" isinya disusun ulang dari data. PDF dibuat
LibreOffice dari berkas Word itu, jadi pratinjau sama persis dengan unduhan.

Berkas edisi di PRIVATE_MEDIA_ROOT/buletin_tahunan/<tahun>-<sumber>-<laut>km/:
status.json, data.json, img/, buletin-tahunan.docx, buletin-tahunan.pdf.
"""
import copy
import datetime
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone

from . import builder, figures, wilayah
from .data import BULAN, MAG_CLASSES, DEPTH_CLASSES, felt_entries, rapikan_region, romawi

logger = logging.getLogger(__name__)

KIND = "buletin_tahunan"
SUMBER = {"qc": "Repositori Angkasa", "integrasi": "Integrasi"}
SUMBER_DESC = {"qc": "Repositori Angkasa (hasil analisis SeisComP, menu QC)",
               "integrasi": "Integrasi (Event Browser)"}
TAHUN_AWAL = 2025
TEMPLATE = Path(__file__).resolve().parent / "docx_templates" / "buletin_tahunan.docx"
TEMPLATE_YEAR = 2026
DOCX_NAME = "buletin-tahunan.docx"
PDF_NAME = "buletin-tahunan.pdf"
WIT = ZoneInfo("Asia/Jayapura")
# Kelas magnitudo per bulan (Tabel 2, sama dengan buletin cetak): < 3, 3–3,9, 4–4,9, ≥ 5.
MAG_BULAN = [("M < 3", None, 3.0), ("3 – 3,9", 3.0, 4.0), ("4 – 4,9", 4.0, 5.0), ("M ≥ 5", 5.0, None)]
MAG_COLORS = ["#2E86C1", "#F39C12", "#27AE60"]
MAG_BULAN_COLORS = ["#5DADE2", "#F5B041", "#58D68D", "#EC7063"]
DEPTH_COLORS = ["#C0392B", "#F1C40F", "#27AE60"]
NAVY = "#1F3864"
PETA_REGION = [133.0, 142.6, -10.6, 2.2]          # W, E, S, N: tiga provinsi + laut ± 100 km
GMT_TIMEOUT = 300
SOFFICE_TIMEOUT = 420


def edisi_key(year, sumber, laut_km):
    return f"{year:04d}-{sumber}-{int(laut_km)}km"


EDISI_RE = re.compile(r"^(\d{4})-(qc|integrasi)-(\d+)km$")


def edisi_dir(year, sumber, laut_km):
    return Path(settings.PRIVATE_MEDIA_ROOT) / KIND / edisi_key(year, sumber, laut_km)


def valid(year, sumber, laut_km):
    """True bila pilihan sah (tahun berjalan/lampau, sumber dan jarak laut dikenal)."""
    return (TAHUN_AWAL <= year <= datetime.date.today().year and sumber in SUMBER
            and laut_km in wilayah.LAUT_KM_PILIHAN)


def label(year, sumber, laut_km):
    return f"{year} · {SUMBER[sumber]} · laut ≤ {laut_km} km"


def status(year, sumber, laut_km):
    return builder.read_json(edisi_dir(year, sumber, laut_km) / "status.json") or {"state": "none"}


def set_status(year, sumber, laut_km, **fields):
    d = edisi_dir(year, sumber, laut_km)
    d.mkdir(parents=True, exist_ok=True)
    st = builder.read_json(d / "status.json", {}) or {}
    st.update(fields)
    builder.write_json(d / "status.json", st)
    return st


def list_editions():
    root = Path(settings.PRIVATE_MEDIA_ROOT) / KIND
    out = []
    if root.is_dir():
        for p in sorted(root.iterdir(), reverse=True):
            m = EDISI_RE.match(p.name)
            if m and p.is_dir():
                y, s, km = int(m.group(1)), m.group(2), int(m.group(3))
                out.append({"year": y, "sumber": s, "laut_km": km, "label": label(y, s, km),
                            **status(y, s, km)})
    return out


def ribu(v):
    return f"{int(v):,}".replace(",", ".")


def koma(v, digits=1):
    return f"{v:.{digits}f}".replace(".", ",")


# --------------------------------------------------------------------- data
def _events(year, sumber):
    """Kejadian satu tahun (tanggal UTC, sama dengan Event Browser): dict lat, lon, mag, depth, time, location."""
    start, end = datetime.date(year, 1, 1), datetime.date(year, 12, 31)
    if sumber == "qc":
        from repository.views import _qc_map_entries_by_date
        return [{"lat": e["latitude"], "lon": e["longitude"], "mag": e["magnitude"], "depth": e["depth"],
                 "time": e["time"][:19], "location": e["location"]}
                for e in _qc_map_entries_by_date(start, end)]
    from repository.models import EventBrowser
    return [{"lat": float(r["latitude"]), "lon": float(r["longitude"]), "mag": float(r["magnitude"]),
             "depth": float(r["depth_km"]), "time": r["origin_time"].astimezone(datetime.timezone.utc)
             .strftime("%Y-%m-%d %H:%M:%S"), "location": r["location"] or ""}
            for r in EventBrowser.objects.filter(origin_time__date__gte=start, origin_time__date__lte=end)
            .values("latitude", "longitude", "magnitude", "depth_km", "origin_time", "location")]


def _in(v, lo, hi):
    return (lo is None or v >= lo) and (hi is None or v < hi)


def _felt(year, laut_km):
    """Gempabumi dirasakan (menu Shakemap) tahun WIT `year` di wilayah buletin, bernomor urut waktu."""
    from repository.models import FeltEarthquake, ShakemapEvent
    start = datetime.datetime(year, 1, 1, tzinfo=WIT)
    end = datetime.datetime(year + 1, 1, 1, tzinfo=WIT)
    pad = datetime.timedelta(days=1)
    rows = felt_entries(FeltEarthquake.objects.filter(event_datetime__gte=start, event_datetime__lt=end),
                        ShakemapEvent.objects.filter(event_time__gte=start - pad, event_time__lt=end + pad))
    total = len(rows)
    rows = wilayah.saring(rows, laut_km, lat="lat", lon="lon")
    for i, f in enumerate(rows, 1):
        f["no"] = i
    return rows, total


def collect(year, sumber, laut_km):
    semua = _events(year, sumber)
    events = wilayah.saring(semua, laut_km, lat="lat", lon="lon")
    mags = [e["mag"] for e in events]
    n = len(events)
    month = [0] * 12
    mag_bulan = [[0] * 12 for _ in MAG_BULAN]
    depth_bulan = [[0] * 12 for _ in DEPTH_CLASSES]
    for e in events:
        m = int(e["time"][5:7]) - 1
        month[m] += 1
        mag_bulan[next(i for i, (_l, lo, hi) in enumerate(MAG_BULAN) if _in(e["mag"], lo, hi))][m] += 1
        depth_bulan[next(i for i, (_l, lo, hi) in enumerate(DEPTH_CLASSES) if _in(e["depth"], lo, hi))][m] += 1
    provinsi = []
    for p in wilayah.PROVINSI:
        darat = sum(1 for e in events if e["provinsi"] == p and e["zona"] == "darat")
        laut = sum(1 for e in events if e["provinsi"] == p and e["zona"] == "laut")
        provinsi.append({"nama": p, "darat": darat, "laut": laut, "total": darat + laut})
    biggest = max(events, key=lambda e: e["mag"]) if events else None
    felt, felt_total = _felt(year, laut_km)
    felt_bulan = [sum(1 for f in felt if f["month"] == m) for m in range(1, 13)]
    mmi = max((f["mmi"] for f in felt), default=0)
    busiest = max(range(12), key=lambda i: month[i]) if n else None
    felt_busiest = max(range(12), key=lambda i: felt_bulan[i]) if felt else None
    return {
        "year": year, "sumber": sumber, "sumber_label": SUMBER[sumber], "sumber_desc": SUMBER_DESC[sumber],
        "laut_km": laut_km, "label": label(year, sumber, laut_km),
        "n_sumber": len(semua), "n": n,
        "darat": sum(1 for e in events if e["zona"] == "darat"), "laut": sum(1 for e in events if e["zona"] == "laut"),
        "provinsi": provinsi,
        "month": month, "mag_bulan": mag_bulan, "depth_bulan": depth_bulan,
        "busiest": {"bulan": BULAN[busiest + 1], "n": month[busiest]} if busiest is not None else None,
        "mag_dist": [[lab, sum(1 for m in mags if _in(m, lo, hi))] for lab, lo, hi in MAG_CLASSES],
        "depth_dist": [[lab, sum(1 for e in events if _in(e["depth"], lo, hi))] for lab, lo, hi in DEPTH_CLASSES],
        "mag_min": round(min(mags), 1) if mags else None, "mag_max": round(max(mags), 1) if mags else None,
        "biggest": {"mag": round(biggest["mag"], 1), "depth": round(biggest["depth"]),
                    "location": rapikan_region(biggest["location"]), "time": biggest["time"],
                    "provinsi": biggest["provinsi"], "zona": biggest["zona"]} if biggest else None,
        "events_map": [{"lon": round(e["lon"], 3), "lat": round(e["lat"], 3), "depth": e["depth"], "mag": e["mag"]}
                       for e in events],
        "felt": felt, "felt_total": felt_total, "felt_bulan": felt_bulan,
        "felt_busiest": {"bulan": BULAN[felt_busiest + 1], "n": felt_bulan[felt_busiest]}
        if felt_busiest is not None else None,
        "felt_mmi_max": mmi, "felt_mmi_max_romawi": romawi(mmi),
        "felt_strongest": max(felt, key=lambda f: f["mag"]) if felt else None,
    }


# --------------------------------------------------------------------- gambar
def _gmt(path, cfg):
    from repository.views import gmt_render
    for attempt in (1, 2):                      # PyGMT kadang gagal sesaat (unduhan relief): coba sekali lagi
        try:
            shutil.copyfile(gmt_render(cfg, timeout=GMT_TIMEOUT), path)
            return path.name
        except RuntimeError:
            if attempt == 2:
                raise


def _map_cfg(d, felt_only=False):
    js = Path(settings.BASE_DIR) / "repository" / "static" / "repository" / "js"
    prov = "PAPUA, PAPUA PEGUNUNGAN, DAN PAPUA SELATAN"
    cfg = {
        "title": f"PETA GEMPABUMI DIRASAKAN TAHUN {d['year']}" if felt_only else f"PETA SEISMISITAS {prov}",
        "subtitle": f"TAHUN {d['year']}",
        "region": PETA_REGION,
        "events": [] if felt_only else d["events_map"],
        "felt": [{"lon": f["lon"], "lat": f["lat"], "mag": f["mag"], "no": f["no"]} for f in d["felt"]],
        "faults": str(js / "indofaults.js"), "subduction": str(js / "subduksi.js"),
        "boundaries": str(wilayah.DATA), "boundaries_label": "Batas tiga provinsi",
        "source_label": (f"Data gempabumi: {d['sumber_desc']}, Stasiun Geofisika Kelas I Jayapura; "
                         f"episenter darat tiga provinsi dan laut hingga {d['laut_km']} km dari garis pantai"),
    }
    if felt_only:
        cfg["felt_only"] = True
        cfg["source_label"] = ("Data gempabumi dirasakan: menu Shakemap, Stasiun Geofisika Kelas I Jayapura; "
                               f"laut hingga {d['laut_km']} km dari garis pantai")
    return cfg


def _map_fallback(path, d):
    """Cadangan bila PyGMT gagal: peta episenter matplotlib + OpenStreetMap (sama dengan buletin bulanan)."""
    import base64
    from reporting.builders.gempabumi import _depth_class, _map
    events = []
    for e in d["events_map"]:
        dclass, dcolor = _depth_class(e["depth"])
        events.append({**e, "depth_class": dclass, "depth_color": dcolor})
    if not events:
        raise RuntimeError("tidak ada gempabumi untuk dipetakan")
    uri = _map(events)
    Path(path).write_bytes(base64.b64decode(uri.split(",", 1)[1]))
    return path.name


def make_figures(d, outdir, warn, on_step=None):
    img = outdir / "img"
    if img.exists():
        shutil.rmtree(img)
    img.mkdir(parents=True)
    figs = {}

    def run(key, lab, fn, *args, **kw):
        try:
            figs[key] = fn(*args, **kw)
        except Exception as exc:                  # noqa: BLE001 — buletin tetap jadi tanpa gambar ini
            logger.warning("Buletin tahunan %s: gambar %s gagal: %s", d["label"], key, exc)
            warn.append(f"{lab} tidak bisa dibuat: {str(exc)[:200]}")

    if d["n"]:
        try:
            figs["peta"] = _gmt(img / "peta-seismisitas.png", _map_cfg(d))
        except Exception as exc:                  # noqa: BLE001 — PyGMT gagal: peta cadangan
            logger.warning("Buletin tahunan %s: peta GMT gagal: %s", d["label"], exc)
            run("peta", "Peta seismisitas (GMT maupun cadangan OSM)", _map_fallback, img / "peta-seismisitas.png", d)
            if figs.get("peta"):
                warn.append(f"Peta GMT gagal dibuat ({str(exc)[:150]}); dipakai peta cadangan OpenStreetMap.")
        run("mag", "Grafik magnitudo", figures.hist_pie, img / "magnitudo.png", d["mag_dist"], MAG_COLORS, NAVY,
            "Distribusi Magnitudo")
        run("depth", "Grafik kedalaman", figures.hist_pie, img / "kedalaman.png", d["depth_dist"], DEPTH_COLORS,
            NAVY, "Distribusi Kedalaman")
        run("bulan", "Grafik jumlah per bulan", figures.month_bars, img / "per-bulan.png", d["month"], "#8EA9C9",
            NAVY)
        run("mag_bulan", "Grafik magnitudo per bulan", figures.grouped_month_bars, img / "magnitudo-bulan.png",
            [(lab, vals, c) for (lab, _lo, _hi), vals, c in zip(MAG_BULAN, d["mag_bulan"], MAG_BULAN_COLORS)], NAVY)
        run("depth_bulan", "Grafik kedalaman per bulan", figures.grouped_month_bars, img / "kedalaman-bulan.png",
            [(lab, vals, c) for (lab, _lo, _hi), vals, c in zip(DEPTH_CLASSES, d["depth_bulan"], DEPTH_COLORS)],
            NAVY)
    if d["felt"]:
        if on_step:
            on_step("Membuat peta gempabumi dirasakan")
        run("peta_felt", "Peta gempabumi dirasakan (GMT)", _gmt, img / "peta-dirasakan.png", _map_cfg(d, True))
        run("felt_bulan", "Grafik gempabumi dirasakan per bulan", figures.month_bars, img / "dirasakan-bulan.png",
            d["felt_bulan"], "#E67E22", NAVY, "Jumlah gempabumi dirasakan")
    for f in d["felt"]:
        if f["image_path"]:
            run(f"shakemap_{f['no']}", f"Shakemap {f['tanggal']}", figures.copy_image, f["image_path"],
                img / f"shakemap-{f['no']:03d}.jpg")
        else:
            warn.append(f"Gempabumi dirasakan {f['tanggal']} (M {koma(f['mag'])}) belum punya shakemap.")
    return figs


# --------------------------------------------------------------------- Word
def _w(tag):
    from docx.oxml.ns import qn
    return qn(tag)


def _text(el):
    return "".join(t.text or "" for t in el.iter(_w("w:t")))


def _set_par_text(p_el, text):
    """Isi paragraf (elemen w:p) dengan satu teks, memakai format run pertama."""
    runs = p_el.findall(_w("w:r"))
    if not runs:
        return
    for r in runs[1:]:
        p_el.remove(r)
    ts = runs[0].findall(_w("w:t"))
    for t in ts[1:]:
        runs[0].remove(t)
    t = ts[0] if ts else runs[0].makeelement(_w("w:t"), {})
    if not ts:
        runs[0].append(t)
    t.text = text
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    col = runs[0].find(_w("w:rPr") + "/" + _w("w:color"))
    if col is not None and col.get(_w("w:val"), "").upper() in ("EE0000", "FF0000", "C00000"):
        col.getparent().remove(col)


class TahunanDoc:
    """Dokumen Word dari template: halaman depan dipertahankan, bagian data disusun ulang."""

    FONT = "Calibri"

    def __init__(self, d, figs, imgdir):
        from docx import Document
        self.d, self.figs, self.imgdir = d, figs, imgdir
        self.doc = Document(str(TEMPLATE))
        self.body = self.doc.element.body
        self.sect = self.body.find(_w("w:sectPr"))
        kids = [el for el in self.body.iterchildren() if el is not self.sect]
        start = next(i for i, el in enumerate(kids)
                     if el.tag == _w("w:tbl") and _text(el).startswith("Catatan") and "Gempabumi" in _text(el))
        dalam = next(i for i, el in enumerate(kids) if _text(el).strip() == "Dalam Angka")
        self.title_box = copy.deepcopy(kids[start])
        self.angka_title = [copy.deepcopy(el) for el in kids[dalam - 1:dalam + 3]]
        self.front = kids[:start]
        for el in kids[start:]:
            self.body.remove(el)
        self.fig_no = 0
        self.tab_no = 0

    # ---------------------------------------------------------------- dasar
    def _append(self, el):
        self.sect.addprevious(el)
        return el

    def _font(self, run, size=11, bold=None, italic=None, color=None):
        from docx.shared import Pt, RGBColor
        run.font.name = self.FONT
        run._element.get_or_add_rPr().get_or_add_rFonts().set(_w("w:eastAsia"), self.FONT)
        run.font.size = Pt(size)
        if bold is not None:
            run.bold = bold
        if italic is not None:
            run.italic = italic
        if color:
            run.font.color.rgb = RGBColor.from_string(color.lstrip("#"))
        return run

    def para(self, text="", size=11, bold=None, align="justify", after=6, color=None, italic=None):
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Pt
        p = self.doc.add_paragraph()
        p.alignment = {"justify": WD_ALIGN_PARAGRAPH.JUSTIFY, "center": WD_ALIGN_PARAGRAPH.CENTER,
                       "left": WD_ALIGN_PARAGRAPH.LEFT}[align]
        p.paragraph_format.space_after = Pt(after)
        p.paragraph_format.line_spacing = 1.15
        if text:
            self._font(p.add_run(text), size, bold, italic, color)
        return p

    def page_break(self):
        from docx.enum.text import WD_BREAK
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def heading(self, text, size=16, color=NAVY, fill=None):
        from docx.oxml import OxmlElement
        p = self.para("", align="left", after=8)
        self._font(p.add_run(text), size, True, color="FFFFFF" if fill else color)
        ppr = p._p.get_or_add_pPr()
        if fill:
            shd = OxmlElement("w:shd")
            shd.set(_w("w:val"), "clear")
            shd.set(_w("w:fill"), fill)
            ppr.append(shd)
        else:
            bdr = OxmlElement("w:pBdr")
            bottom = OxmlElement("w:bottom")
            for k, v in (("w:val", "single"), ("w:sz", "12"), ("w:space", "2"), ("w:color", "8EAADB")):
                bottom.set(_w(k), v)
            bdr.append(bottom)
            ppr.append(bdr)
        return p

    def figure(self, key, caption, width_mm=175):
        from docx.shared import Mm
        name = self.figs.get(key)
        if not name:
            return
        p = self.para("", align="center", after=2)
        p.add_run().add_picture(str(self.imgdir / name), width=Mm(width_mm))
        self.fig_no += 1
        self.para(f"Gambar {self.fig_no}. {caption}", size=10, align="center", after=12, italic=True)

    @staticmethod
    def fix_widths(t, widths_mm):
        """Lebar kolom tetap (LibreOffice mengabaikan lebar sel bila tabel autofit)."""
        from docx.oxml import OxmlElement
        from docx.shared import Mm
        t.autofit = False
        tblpr = t._tbl.tblPr
        layout = OxmlElement("w:tblLayout")
        layout.set(_w("w:type"), "fixed")
        tblpr.append(layout)
        tblw = tblpr.find(_w("w:tblW"))
        if tblw is None:
            tblw = OxmlElement("w:tblW")
            tblpr.append(tblw)
        tblw.set(_w("w:type"), "dxa")
        tblw.set(_w("w:w"), str(int(sum(widths_mm) * 56.7)))
        for col, w in zip(t._tbl.tblGrid.findall(_w("w:gridCol")), widths_mm):
            col.set(_w("w:w"), str(int(w * 56.7)))
        for row in t.rows:
            for cell, w in zip(row.cells, widths_mm):
                cell.width = Mm(w)

    def table(self, header, rows, widths_mm, caption=None, total=None, header_fill="336666", band="EAF1F1",
              size=10, align_left=()):
        from docx.enum.table import WD_TABLE_ALIGNMENT
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml import OxmlElement
        from docx.shared import Mm, Pt
        if caption:
            self.tab_no += 1
            self.para(f"Tabel {self.tab_no}. {caption}", size=10, align="center", after=4, bold=True)
        all_rows = [header] + rows + ([total] if total else [])
        t = self.doc.add_table(rows=len(all_rows), cols=len(header))
        t.style = self.doc.styles["Table Grid"] if "Table Grid" in [s.name for s in self.doc.styles] else None
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for r_i, row in enumerate(all_rows):
            head = r_i == 0
            foot = total is not None and r_i == len(all_rows) - 1
            fill = header_fill if head else ("D9E2F3" if foot else (band if r_i % 2 == 0 else "FFFFFF"))
            for c_i, val in enumerate(row):
                cell = t.cell(r_i, c_i)
                cell.width = Mm(widths_mm[c_i])
                tcpr = cell._tc.get_or_add_tcPr()
                shd = OxmlElement("w:shd")
                shd.set(_w("w:val"), "clear")
                shd.set(_w("w:fill"), fill)
                tcpr.append(shd)
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                p.alignment = (WD_ALIGN_PARAGRAPH.LEFT if (c_i in align_left and not head)
                               else WD_ALIGN_PARAGRAPH.CENTER)
                self._font(p.add_run(str(val)), size, bold=head or foot, color="FFFFFF" if head else "000000")
        tblpr = t._tbl.tblPr
        if t.style is None:
            borders = OxmlElement("w:tblBorders")
            for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
                b = OxmlElement(f"w:{side}")
                for k, v in (("w:val", "single"), ("w:sz", "4"), ("w:space", "0"), ("w:color", "7F7F7F")):
                    b.set(_w(k), v)
                borders.append(b)
            tblpr.append(borders)
        self.fix_widths(t, widths_mm)
        self.para("", after=6)
        return t

    # ---------------------------------------------------------------- halaman depan
    def front_matter(self):
        d, y = self.d, self.d["year"]
        if y != TEMPLATE_YEAR:
            for el in self.front:
                for t in el.iter(_w("w:t")):
                    if t.text and re.search(r"\b20(2[6-7])\b", t.text):
                        t.text = re.sub(r"\b(2026|2027)\b", lambda m: str(y + int(m.group(1)) - TEMPLATE_YEAR),
                                        t.text)
        md = dict(d["mag_dist"])
        felt_part = (f"Selain itu, sebanyak {ribu(len(d['felt']))} gempabumi dirasakan masyarakat"
                     + (f", terbanyak pada bulan {d['felt_busiest']['bulan']} ({d['felt_busiest']['n']} kejadian)."
                        if d["felt_busiest"] else "."))
        kata = (f"Selama tahun {y}, Stasiun Geofisika Jayapura mencatat sebanyak {ribu(d['n'])} kejadian gempabumi "
                f"di wilayah Provinsi Papua, Papua Pegunungan, dan Papua Selatan beserta laut di sekitarnya. Dari jumlah "
                f"tersebut, gempabumi dengan magnitudo < 3 tercatat sebanyak {ribu(md.get('M < 3,0', 0))} kejadian, "
                f"magnitudo 3 ≤ M < 5 sebanyak {ribu(md.get('3,0 ≤ M < 5,0', 0))} kejadian, dan magnitudo ≥ 5 "
                f"sebanyak {ribu(md.get('M ≥ 5,0', 0))} kejadian. {felt_part}")
        for el in self.front:
            for p in el.iter(_w("w:p")):
                if _text(p).strip().startswith(f"Selama tahun {y}") or _text(p).strip().startswith("Selama tahun 20"):
                    _set_par_text(p, kata)
                    break
        # Nomor halaman Daftar Isi tidak bisa dihitung di sini: dikosongkan untuk bagian yang disusun ulang.
        for el in self.front:
            if el.tag != _w("w:tbl"):
                continue
            rows = el.findall(_w("w:tr"))
            if not any(_text(r).startswith(("3Catatan", "Catatan")) or "Catatan Gempabumi" in _text(r) for r in rows):
                continue
            for r in rows:
                cells = r.findall(_w("w:tc"))
                if len(cells) >= 2 and re.fullmatch(r"\s*\d*\s*", _text(cells[0]) or ""):
                    for t in cells[0].iter(_w("w:t")):
                        t.text = ""

    # ---------------------------------------------------------------- isi
    def catatan(self):
        d, y = self.d, self.d["year"]
        box = self.title_box
        # Peta seismisitas lama (gambar inline) di kotak judul diganti peta baru di bawah kotak.
        for dr in list(box.iter(_w("w:drawing"))):
            if dr.find(_w("wp:inline")) is not None:
                run = dr.getparent()
                run.getparent().remove(run)
        for p in box.iter(_w("w:p")):
            tx = _text(p)
            if re.search(r"Gempabumi\s+20\d\d", tx):
                for t in p.iter(_w("w:t")):
                    t.text = re.sub(r"20\d\d", str(y), t.text or "")
            elif tx.startswith("Data dan informasi"):
                _set_par_text(p, (
                    f"Data dan informasi gempabumi diperoleh dari {d['sumber_desc']} di Stasiun Geofisika Kelas I "
                    f"Jayapura. Berdasarkan hasil monitoring selama Tahun {y}, tercatat {ribu(d['n'])} kejadian "
                    f"gempabumi di wilayah Provinsi Papua, Papua Pegunungan, dan Papua Selatan, terdiri dari "
                    f"{ribu(d['darat'])} episenter di darat dan {ribu(d['laut'])} episenter di laut (hingga "
                    f"{d['laut_km']} km dari garis pantai). Selama periode tersebut, {ribu(len(d['felt']))} gempabumi "
                    f"dilaporkan dirasakan oleh masyarakat."))
        self.page_break()
        self._append(box)
        self.para("", after=4)
        self.figure("peta", f"Peta sebaran gempabumi di wilayah Papua, Papua Pegunungan, dan Papua Selatan tahun {y}.")
        md = d["mag_dist"]
        if d["n"]:
            b = d["biggest"]
            self.para(
                f"Berdasarkan hasil pengamatan, tercatat {ribu(d['n'])} kejadian gempabumi yang terdiri dari "
                f"{ribu(md[0][1])} kejadian dengan magnitudo kurang dari 3 (M < 3), {ribu(md[1][1])} kejadian dengan "
                f"magnitudo antara 3 hingga kurang dari 5 (3 ≤ M < 5), dan {ribu(md[2][1])} kejadian gempabumi dengan "
                f"magnitudo 5 atau lebih (M ≥ 5). Magnitudo terkecil {koma(d['mag_min'])} dan terbesar "
                f"{koma(d['mag_max'])}; gempabumi terbesar terjadi pada {b['time'][:10]} pukul {b['time'][11:19]} UTC "
                f"di {b['location'] or b['provinsi']} dengan kedalaman {b['depth']} km. Jumlah kejadian terbanyak "
                f"tercatat pada bulan {d['busiest']['bulan']} ({ribu(d['busiest']['n'])} kejadian).")
        else:
            self.para(f"Tidak ada gempabumi tercatat di wilayah buletin pada tahun {y} dari sumber {d['sumber_desc']}.")
        self.figure("mag", f"Grafik distribusi dan persentase gempabumi berdasarkan magnitudo tahun {y}.", 165)
        dd = d["depth_dist"]
        if d["n"]:
            self.para(
                f"Berdasarkan kedalamannya, {ribu(dd[0][1])} kejadian ({koma(100 * dd[0][1] / d['n'])}%) merupakan "
                f"gempabumi dangkal (< 60 km), {ribu(dd[1][1])} kejadian menengah (60–300 km), dan {ribu(dd[2][1])} "
                f"kejadian dalam (> 300 km).")
        self.figure("depth", f"Grafik distribusi dan persentase gempabumi berdasarkan kedalaman tahun {y}.", 165)

    def dirasakan(self):
        d, y = self.d, self.d["year"]
        self.page_break()
        self.heading("GEMPABUMI DIRASAKAN", 15, fill="4472C4")
        felt = d["felt"]
        self.figure("peta_felt", f"Peta gempabumi dirasakan tahun {y} (nomor sesuai urutan pada daftar bulanan).")
        if felt:
            s = d["felt_strongest"]
            mmi = (f", dengan intensitas maksimum skala {d['felt_mmi_max_romawi']} MMI"
                   if d["felt_mmi_max"] else "")
            self.para(
                f"Jumlah gempabumi yang dirasakan oleh masyarakat di wilayah buletin sebanyak {ribu(len(felt))} "
                f"kejadian{mmi}. Gempabumi dirasakan terkuat berkekuatan M{koma(s['mag'])} pada {s['tanggal']} {y} "
                f"pukul {s['time_wit'][11:16]} WIT, berlokasi {s['lokasi']}"
                + (f", dirasakan {s['dirasakan']}." if s["dirasakan"] else ".")
                + (f" Gempabumi dirasakan terbanyak terjadi pada bulan {d['felt_busiest']['bulan']} "
                   f"({d['felt_busiest']['n']} kejadian)." if d["felt_busiest"] else "")
                + (f" Seluruh data dirasakan di menu Shakemap tahun ini: {d['felt_total']} kejadian; yang lain berada "
                   f"di luar wilayah buletin." if d["felt_total"] > len(felt) else ""))
        else:
            self.para(f"Tidak ada gempabumi dirasakan di wilayah buletin pada tahun {y}.")
        self.figure("felt_bulan", f"Grafik jumlah gempabumi dirasakan per bulan tahun {y}.", 165)

    def dalam_angka(self):
        d, y = self.d, self.d["year"]
        self.page_break()
        for el in self.angka_title:
            for t in el.iter(_w("w:t")):
                t.text = re.sub(r"\b20\d\d\b", str(y), t.text or "")
            self._append(el)
        self.para("", after=6)
        bulan = BULAN[1:]
        self.table(["No", "Bulan", "Jumlah", "Dirasakan"],
                   [[i + 1, bulan[i], ribu(d["month"][i]), d["felt_bulan"][i]] for i in range(12)],
                   [12, 40, 30, 30], f"Jumlah kejadian gempabumi per bulan tahun {y}",
                   total=["", "Jumlah", ribu(d["n"]), len(d["felt"])], align_left=(1,))
        self.figure("bulan", f"Grafik jumlah gempabumi per bulan tahun {y}.", 165)
        self.page_break()
        mb = d["mag_bulan"]
        self.table(["No", "Bulan"] + [lab for lab, _lo, _hi in MAG_BULAN] + ["Jumlah"],
                   [[i + 1, bulan[i]] + [ribu(mb[k][i]) for k in range(len(MAG_BULAN))] + [ribu(d["month"][i])]
                    for i in range(12)],
                   [12, 34, 24, 24, 24, 24, 24], "Jumlah kejadian gempabumi per bulan berdasarkan magnitudo",
                   total=["", "Jumlah"] + [ribu(sum(r)) for r in mb] + [ribu(d["n"])], align_left=(1,))
        self.figure("mag_bulan", "Histogram jumlah gempabumi per bulan berdasarkan magnitudo.", 165)
        self.page_break()
        db = d["depth_bulan"]
        self.table(["No", "Bulan", "Dangkal (< 60 km)", "Menengah (60–300 km)", "Dalam (> 300 km)", "Jumlah"],
                   [[i + 1, bulan[i]] + [ribu(db[k][i]) for k in range(3)] + [ribu(d["month"][i])] for i in range(12)],
                   [12, 34, 32, 34, 32, 24], "Jumlah gempabumi per bulan berdasarkan kedalaman",
                   total=["", "Jumlah"] + [ribu(sum(r)) for r in db] + [ribu(d["n"])], align_left=(1,),
                   header_fill="BF8F00", band="FFF2CC")
        self.figure("depth_bulan", "Histogram jumlah gempabumi per bulan berdasarkan kedalaman.", 165)
        self.table(["Provinsi", "Episenter darat", f"Episenter laut (≤ {d['laut_km']} km)", "Jumlah"],
                   [[p["nama"], ribu(p["darat"]), ribu(p["laut"]), ribu(p["total"])] for p in d["provinsi"]],
                   [50, 36, 44, 30], f"Jumlah gempabumi per provinsi tahun {y} (episenter laut dicatat pada provinsi "
                   f"dengan garis pantai terdekat)",
                   total=["Jumlah", ribu(d["darat"]), ribu(d["laut"]), ribu(d["n"])], align_left=(0,))

    def bulanan(self):
        """Gempabumi dirasakan per bulan: tabel + shakemap tiap kejadian."""
        from docx.enum.table import WD_TABLE_ALIGNMENT
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Mm, Pt
        d, y = self.d, self.d["year"]
        for m in range(1, 13):
            rows = [f for f in d["felt"] if f["month"] == m]
            if rows:
                self.page_break()
            self.heading(f"{BULAN[m]} {y}", 18)
            if not rows:
                self.para(f"Tidak ada gempabumi dirasakan di wilayah buletin pada bulan {BULAN[m]} {y}.", after=14)
                continue
            self.para(f"Gempabumi dirasakan bulan {BULAN[m]} {y}: {len(rows)} kejadian.", after=4)
            self.table(["No", "Waktu (WIT)", "Lintang", "Bujur", "M", "Kedalaman (km)", "Lokasi",
                        "Dirasakan (MMI)"],
                       [[f["no"], f"{f['time_wit'][8:10]}-{f['time_wit'][5:7]} {f['time_wit'][11:19]}",
                         f"{koma(abs(f['lat']), 2)}° {'LS' if f['lat'] < 0 else 'LU'}", f"{koma(f['lon'], 2)}° BT",
                         koma(f["mag"]), f["depth"], f["lokasi"], f["dirasakan"] or "–"] for f in rows],
                       [9, 22, 17, 18, 9, 16, 44, 49], size=8, align_left=(6, 7))
            imgs = [f for f in rows if self.figs.get(f"shakemap_{f['no']}")]
            for i in range(0, len(imgs), 2):
                pair = imgs[i:i + 2]
                t = self.doc.add_table(rows=1, cols=2)
                t.alignment = WD_TABLE_ALIGNMENT.CENTER
                self.fix_widths(t, [91, 91])
                for c_i in range(2):
                    cell = t.cell(0, c_i)
                    cell.width = Mm(91)
                    p = cell.paragraphs[0]
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    if c_i >= len(pair):
                        continue
                    f = pair[c_i]
                    p.add_run().add_picture(str(self.imgdir / self.figs[f"shakemap_{f['no']}"]), width=Mm(86))
                    self.fig_no += 1
                    cap = cell.add_paragraph()
                    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    cap.paragraph_format.space_after = Pt(8)
                    jenis = "Shakemap" if f["is_shakemap"] else "Peta lokasi"
                    self._font(cap.add_run(f"Gambar {self.fig_no}. {jenis} gempabumi {f['tanggal']} {y} "
                                           f"M{koma(f['mag'])} (no. {f['no']})"), 8.5, italic=True)
            self.para("", after=6)

    def _drop_orphan_images(self):
        """Gambar template yang tidak dipakai lagi (grafik lama) dibuang dari paket Word."""
        xml = self.doc.element.xml
        part = self.doc.part
        for rid, rel in list(part.rels.items()):
            if "image" in rel.reltype and f'"{rid}"' not in xml:
                del part.rels[rid]

    def save(self, path):
        self.front_matter()
        self.catatan()
        self.dirasakan()
        self.dalam_angka()
        self.bulanan()
        self._drop_orphan_images()
        self.doc.save(str(path))


def build_docx(d, figs, imgdir, path):
    TahunanDoc(d, figs, imgdir).save(path)


def docx_to_pdf(docx_path, pdf_path):
    """PDF dari berkas Word lewat LibreOffice (profil sementara agar bisa berjalan bersamaan)."""
    soffice = getattr(settings, "BULETIN_SOFFICE", "soffice")
    with tempfile.TemporaryDirectory(prefix="buletin-soffice-") as tmp:
        cmd = [soffice, f"-env:UserInstallation=file://{tmp}/profil", "--headless", "--norestore",
               "--convert-to", "pdf", "--outdir", tmp, str(docx_path)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=SOFFICE_TIMEOUT)
        out = Path(tmp) / (Path(docx_path).stem + ".pdf")
        if proc.returncode != 0 or not out.exists() or out.stat().st_size == 0:
            raise RuntimeError(f"LibreOffice gagal membuat PDF (kode {proc.returncode}): "
                               f"{(proc.stderr or proc.stdout)[-400:]}")
        part = Path(pdf_path).with_suffix(".part.pdf")
        shutil.copyfile(out, part)
        os.replace(part, pdf_path)


# --------------------------------------------------------------------- utama
def build(year, sumber, laut_km):
    """Bangun edisi; selalu meninggalkan status.json ready/error. Mengembalikan True bila berhasil."""
    outdir = edisi_dir(year, sumber, laut_km)
    outdir.mkdir(parents=True, exist_ok=True)
    warn = []

    def step(text):
        set_status(year, sumber, laut_km, step=text)

    try:
        set_status(year, sumber, laut_km, state="building", step="Mengambil dan menyaring data", error="")
        d = collect(year, sumber, laut_km)
        step("Membuat peta dan grafik")
        figs = make_figures(d, outdir, warn, on_step=step)
        if year == datetime.date.today().year:
            warn.append(f"Tahun {year} belum berakhir: data sampai {datetime.date.today():%d-%m-%Y}.")
        warn.append("Nomor halaman Daftar Isi untuk bagian data dikosongkan; isi setelah penyuntingan akhir.")
        d["_figs"] = figs
        builder.write_json(outdir / "data.json", {k: v for k, v in d.items() if k != "events_map"})
        step("Menyusun dokumen Word")
        build_docx(d, figs, outdir / "img", outdir / DOCX_NAME)
        step("Mencetak PDF")
        try:
            docx_to_pdf(outdir / DOCX_NAME, outdir / PDF_NAME)
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            logger.warning("Buletin tahunan %s: PDF gagal: %s", d["label"], exc)
            (outdir / PDF_NAME).unlink(missing_ok=True)
            warn.append(f"PDF tidak bisa dibuat ({str(exc)[:200]}); unduh versi Word.")
        set_status(year, sumber, laut_km, state="ready", step="Selesai", warnings=warn,
                   finished=timezone.now().isoformat(), n=d["n"], felt=len(d["felt"]))
        return True
    except Exception as exc:                      # noqa: BLE001 — status error untuk halaman
        logger.exception("Buletin tahunan %s gagal", edisi_key(year, sumber, laut_km))
        set_status(year, sumber, laut_km, state="error", error=str(exc)[:500], warnings=warn,
                   finished=timezone.now().isoformat())
        return False
