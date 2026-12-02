"""Lapbul Datin: bahan Data & Informasi untuk Laporan Bulanan (bab VI–VIII dan Lampiran 1–3), format Word.

Susunan dan gaya mengikuti "Bahan Datin_Lapbul Oktober 2026 fix.docx". Template
buletin/docx_templates/lapbul_datin.docx berisi gaya dokumen itu dan Lampiran 1–3 (isi tetap:
daftar stasiun seismik, skala MMI, skala SIG BMKG); bab VI–VIII disusun dari data situs.

Data sama dengan buletin (buletin/data.py); gambar memakai pembuat yang sama dengan menu Lapbul:
peta gempabumi dirasakan (PyGMT, Lapbul › Gempa), shakemap, grafik K/A-indeks, layout kerapatan
petir (Lapbul › Petir). Tabel 28–30 (pelayanan informasi, tugas & kegiatan tambahan) disiapkan
kosong untuk diisi manual; nomor 28–30 mengikuti penomoran Lapbul induk.

Berkas edisi di PRIVATE_MEDIA_ROOT/lapbul_datin/<YYYY-MM>/: status.json, data.json, img/,
lapbul-datin.docx, pratinjau.html (pandoc dari .docx, jadi isinya persis sama).
"""
import calendar
import datetime
import logging
import shutil
import subprocess
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

from . import builder
from . import data as data_mod
from . import figures

logger = logging.getLogger(__name__)

KIND = "lapbul_datin"
TEMPLATE = Path(__file__).resolve().parent / "docx_templates" / "lapbul_datin.docx"
FONT = "Times New Roman"
DOCX_NAME = "lapbul-datin.docx"
PREVIEW_NAME = "pratinjau.html"
MAG_COLORS = ["#2E9E4F", "#E8B21C", "#D7263D"]
DEPTH_COLORS = ["#D7263D", "#E8B21C", "#2E9E4F"]
HEADER_FILL = "D9E2F3"
KCOL = {k: ("FFFFFF" if k <= 3 else "FFF2CC" if k == 4 else "FCE4D6" if k <= 6 else "F4B6B6") for k in range(10)}
K_TO_A = [0, 3, 7, 15, 27, 48, 80, 140, 240, 400]


def ribu(v):
    return f"{int(v):,}".replace(",", ".")


def koma(v, digits=2):
    return f"{v:.{digits}f}".replace(".", ",")


# --------------------------------------------------------------------- gambar
def make_figures(d, outdir, warn):
    img = outdir / "img"
    if img.exists():
        shutil.rmtree(img)
    img.mkdir(parents=True)
    figs = {}
    lab, navy = d["label"], "#1F2937"
    g, m, p = d["gempa"], d["magnet"], d["petir"]

    def run(key, label, fn, *args, **kw):
        try:
            figs[key] = fn(*args, **kw)
        except Exception as exc:                  # noqa: BLE001 — dokumen tetap jadi tanpa gambar ini
            logger.warning("Lapbul Datin %s: gambar %s gagal: %s", lab, key, exc)
            warn.append(f"{label} tidak bisa dibuat: {str(exc)[:200]}")

    def felt_map(path):
        from repository.views import gmt_seismicity_png
        start = datetime.date(d["year"], d["month"], 1)
        end = datetime.date(d["year"], d["month"], calendar.monthrange(d["year"], d["month"])[1])
        shutil.copyfile(gmt_seismicity_png(start, end, timeout=180, felt_only=True), path)
        return path.name

    if g["felt"]:
        run("peta_dirasakan", "Peta gempabumi dirasakan (GMT)", felt_map, img / "peta-dirasakan.png")
    if g["n"]:
        run("hist_mag", "Grafik magnitudo", figures.hist_pie, img / "histogram-magnitudo.png", g["mag_dist"],
            MAG_COLORS, navy, "Distribusi Magnitudo")
        run("hist_depth", "Grafik kedalaman", figures.hist_pie, img / "histogram-kedalaman.png", g["depth_dist"],
            DEPTH_COLORS, navy, "Distribusi Kedalaman")
    for i, f in enumerate(g["felt"]):
        if f["image_path"]:
            run(f"shakemap_{i}", f"Shakemap {f['tanggal']}", figures.copy_image, f["image_path"],
                img / f"shakemap-{i + 1:02d}.jpg")
        else:
            warn.append(f"Gempabumi dirasakan {f['tanggal']} (M {f['mag']}) belum punya shakemap.")
    if any(x["a"] is not None for x in m["days"]):
        run("k_index", "Grafik K-indeks", figures.kindex_bars, img / "k-indeks.png", m["days"], navy,
            f"Tanggal ({lab}, UTC)")
        run("a_index", "Grafik A-indeks", figures.daily_bars, img / "a-indeks.png", [x["day"] for x in m["days"]],
            [x["a"] for x in m["days"]], "#1F4E79", navy, f"Tanggal ({lab})",
            ymax=max(70, max((x["a"] or 0) for x in m["days"]) * 1.15), label_min=30,
            colors=["#C0392B" if (x["a"] or 0) >= 50 else "#E8A317" if (x["a"] or 0) >= 30 else "#1F4E79"
                    for x in m["days"]],
            thresholds=[(30, "#E8A317", "Badai kecil · 30"), (50, "#C0392B", "Badai menengah · 50")], h=50)
    if p["has_grid"]:
        run("peta_petir", "Peta kerapatan petir", figures.petir_density_map, img / "peta-petir.png", d["year"],
            d["month"])
    else:
        warn.append("Grid bulanan petir belum tersedia, peta kerapatan tidak dimuat.")
    if p["total"]:
        run("petir_harian", "Grafik petir harian", figures.petir_bars, img / "petir-harian.png", p["days"],
            "#C0392B", "#1F4E79", navy, f"Tanggal ({lab}, WIT)")
    return figs


# --------------------------------------------------------------------- Word
class LapbulDoc:
    def __init__(self, d, figs, imgdir):
        self.d, self.figs, self.imgdir = d, figs, imgdir
        self.doc = Document(str(TEMPLATE))
        body = self.doc.element.body
        # Lampiran 1–3 dari template disisihkan dulu, dipasang lagi di akhir.
        self.lampiran = [el for el in body.iterchildren() if el.tag != qn("w:sectPr")]
        for el in self.lampiran:
            body.remove(el)
        self.fig_no = 0

    # ---------------------------------------------------------------- dasar
    @staticmethod
    def _font(run, size=12, bold=None, italic=None, color=None):
        run.font.name = FONT
        run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), FONT)
        run.font.size = Pt(size)
        if bold is not None:
            run.bold = bold
        if italic is not None:
            run.italic = italic
        if color:
            run.font.color.rgb = RGBColor.from_string(color)
        return run

    def para(self, text="", size=12, bold=None, align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent=True, spacing=1.5,
             style="No Spacing", after=0):
        p = self.doc.add_paragraph(style=style)
        p.alignment = align
        pf = p.paragraph_format
        pf.line_spacing = spacing
        pf.space_after = Pt(after)
        if indent:
            pf.first_line_indent = Mm(12.7)
        if text:
            self._font(p.add_run(text), size, bold)
        return p

    def heading(self, text, level=1):
        p = self.doc.add_paragraph(style=f"Heading {level}")
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if level == 1 else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(6)
        self._font(p.add_run(text), 12, True, italic=False, color="000000")
        return p

    def caption(self, text, size=11):
        p = self.para(text, size=size, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, spacing=1.15, after=3)
        return p

    def page_break(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def figure(self, key, caption, width_mm=160):
        name = self.figs.get(key)
        if not name:
            self.caption(f"[Gambar tidak tersedia: {caption}]", 10)
            return
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        try:
            p.add_run().add_picture(str(self.imgdir / name), width=Mm(width_mm))
        except Exception:                         # noqa: BLE001
            self.caption(f"[Gambar tidak bisa dimuat: {caption}]", 10)
            return
        self.fig_no += 1
        self.caption(f"Gambar {self.fig_no}. {caption}", 11)
        self.para(after=4, indent=False, spacing=1.0)

    @staticmethod
    def _shade(cell, fill):
        tcpr = cell._tc.get_or_add_tcPr()
        for old in tcpr.findall(qn("w:shd")):
            tcpr.remove(old)
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), fill)
        tcpr.append(shd)

    def cell(self, cell, text, size=9, bold=False, align=WD_ALIGN_PARAGRAPH.CENTER, fill=None):
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = align
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        self._font(p.add_run(str(text)), size, bold)
        if fill:
            self._shade(cell, fill)

    def table(self, header, rows, widths, size=9, header_rows=None, align=None):
        """Tabel bergaris; `header_rows`: daftar baris header (sel None = gabung dengan kiri)."""
        hdr = header_rows or [header]
        t = self.doc.add_table(rows=len(hdr), cols=len(widths))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for r, row in enumerate(hdr):
            for c, text in enumerate(row):
                if text is None:
                    continue
                self.cell(t.cell(r, c), text, size, True, fill=HEADER_FILL)
        for r, row in enumerate(hdr):                    # gabung sel header
            c = 0
            while c < len(row):
                span = c
                while span + 1 < len(row) and row[span + 1] is None:
                    span += 1
                if span > c:                             # isi ulang: merge menggabung paragraf kosong
                    self.cell(t.cell(r, c).merge(t.cell(r, span)), row[c], size, True, fill=HEADER_FILL)
                c = span + 1
        if header_rows and len(hdr) > 1:                 # gabung vertikal: teks hanya di baris pertama
            for c in range(len(widths)):
                if hdr[1][c] == "":
                    t.cell(0, c).merge(t.cell(1, c))
                    self.cell(t.cell(0, c), hdr[0][c], size, True, fill=HEADER_FILL)
        for row in rows:
            cells = t.add_row().cells
            for c, v in enumerate(row):
                fill = None
                if isinstance(v, tuple):
                    v, fill = v
                a = (align or {}).get(c, WD_ALIGN_PARAGRAPH.CENTER)
                self.cell(cells[c], v, size, fill=fill, align=a)
        self.fix_widths(t, widths)
        self.para(after=2, indent=False, spacing=1.0)
        return t

    @staticmethod
    def fix_widths(t, widths):
        """Lebar kolom tetap (Word & LibreOffice): tblLayout fixed + tblGrid + lebar tiap sel."""
        t.autofit = False
        tblpr = t._tbl.tblPr
        layout = tblpr.find(qn("w:tblLayout"))
        if layout is None:
            layout = OxmlElement("w:tblLayout")
            tblpr.append(layout)
        layout.set(qn("w:type"), "fixed")
        for col, w in zip(t.columns, widths):
            col.width = Mm(w)
        for row in t.rows:
            for c, w in enumerate(widths):
                if c < len(row.cells):
                    row.cells[c].width = Mm(w)

    # ---------------------------------------------------------------- isi
    def bab_vi(self):
        d, g, m, p = self.d, self.d["gempa"], self.d["magnet"], self.d["petir"]
        lab = d["label"]
        md, dd = g["mag_dist"], g["depth_dist"]
        self.heading("VI. PRODUK GEOFISIKA", 1)
        self.para("Hasil akhir dari keseluruhan proses peralatan, pengamatan dan pengolahan adalah produk layanan berupa "
                  "data dan informasi. Produk dan layanan berupa data dan informasi geofisika yang ada di Stasiun "
                  "Geofisika Kelas I Jayapura adalah informasi gempabumi, informasi badai magnet bumi, dan informasi "
                  "sebaran petir wilayah Kota Jayapura dan sekitarnya.")
        dalam = f"{dd[2][1]} kejadian gempabumi dalam" if dd[2][1] else "tidak ada kejadian gempabumi dalam"
        self.para(f"Produk layanan data dan informasi gempabumi diperoleh dari hasil analisis SeisComP di Stasiun "
                  f"Geofisika Kelas I Jayapura. Berdasarkan hasil monitoring selama bulan {lab} tercatat "
                  f"{len(g['felt'])} kali kejadian gempabumi dirasakan di wilayah Pulau Papua. Dari hasil pengamatan "
                  f"tercatat {ribu(g['n'])} gempabumi yang terdiri dari {md[0][1]} kejadian dengan magnitudo kurang "
                  f"dari 3,0 (M < 3,0), {md[1][1]} kejadian dengan magnitudo 3,0–5,0 (3,0 ≤ M < 5,0) dan {md[2][1]} "
                  f"kejadian dengan magnitudo 5,0 atau lebih (M ≥ 5,0). Berdasarkan kedalaman, terdapat {dd[0][1]} "
                  f"kejadian gempabumi dangkal (< 60 km), {dd[1][1]} kejadian gempabumi menengah (60–300 km) dan "
                  f"{dalam} (> 300 km).")
        self.para(self.kalimat_magnet())
        self.para(self.kalimat_petir(awal="Informasi sebaran petir di Kota Jayapura dan sekitarnya diperoleh dari hasil "
                                          "pengolahan data Lightning Detector di Stasiun Geofisika Kelas I Jayapura, "
                                          "berupa"))

        # A. Gempabumi
        self.heading("A. Data dan Informasi Gempabumi", 2)
        self.caption(f"Tabel 1 Data gempabumi dirasakan bulan {lab}")
        if g["felt"]:
            left = {6: WD_ALIGN_PARAGRAPH.LEFT, 7: WD_ALIGN_PARAGRAPH.LEFT}
            self.table(["No", "Waktu Kejadian (UTC)", "Lintang", "Bujur", "Mag", "Kedalaman (km)",
                        "Keterangan / Lokasi", "Intensitas (MMI)"],
                       [[i + 1, f["time_utc"], koma(f["lat"]), koma(f["lon"]), koma(f["mag"], 1), f["depth"],
                         f["lokasi"], f["dirasakan"]] for i, f in enumerate(g["felt"])],
                       [8, 26, 14, 14, 10, 16, 44, 32], size=8, align=left)
            self.figure("peta_dirasakan", f"Peta Gempabumi Dirasakan Bulan {lab}", 160)
        else:
            self.para(f"Tidak ada gempabumi dirasakan di wilayah Papua selama bulan {lab}.", indent=False)

        # B. Rekap magnitudo & kedalaman
        self.heading("B. Rekapitulasi Gempabumi Berdasarkan Magnitudo dan Kedalaman", 2)
        self.caption(f"Tabel 2 Rekapitulasi Gempabumi Berdasarkan Magnitudo dan Kedalaman Bulan {lab}")
        rows = [[i + 1, f"{d['year']}-{d['month']:02d}-{day:02d}"] + vals for i, (day, *vals) in enumerate(g["daily"])]
        tot = [sum(r[k] for r in g["daily"]) for k in range(1, 8)]
        rows.append([("", HEADER_FILL), ("Total", HEADER_FILL)] + [(v, HEADER_FILL) for v in tot])
        self.table(None, rows, [10, 26, 14, 16, 16, 16, 16, 18, 16], size=8,
                   header_rows=[["No", "Tanggal", "Tot", "Magnitudo", None, None, "Kedalaman (km)", None, None],
                                ["", "", "", "M < 3", "3–5", "≥ 5", "< 60", "60–300", "> 300"]])
        self.figure("hist_mag", f"Histogram dan Diagram Lingkaran Gempabumi Berdasarkan Magnitudo Bulan {lab}", 150)
        self.figure("hist_depth", f"Histogram dan Diagram Lingkaran Gempabumi Berdasarkan Kedalaman Bulan {lab}", 150)

        # C. Seismologi teknik (shakemap)
        self.heading("C. Data dan Informasi Seismologi Teknik", 2)
        maps = [(i, f) for i, f in enumerate(g["felt"]) if self.figs.get(f"shakemap_{i}")]
        if maps:
            self.para(f"Shakemap gempabumi dirasakan bulan {lab}.", indent=False)
            t = self.doc.add_table(rows=(len(maps) + 1) // 2, cols=2)
            t.style = "Table Grid"
            t.alignment = WD_TABLE_ALIGNMENT.CENTER
            self.fix_widths(t, [82, 82])
            for k, (i, f) in enumerate(maps):
                c = t.cell(k // 2, k % 2)
                c.width = Mm(80)
                pp = c.paragraphs[0]
                pp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                pp.add_run().add_picture(str(self.imgdir / self.figs[f"shakemap_{i}"]), width=Mm(76))
                cap = c.add_paragraph()
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                self._font(cap.add_run(f"{i + 1}. {f['tanggal']} {d['year']} · M {koma(f['mag'], 1)} · "
                                       f"{f['lokasi']}"), 8)
            self.para(after=2, indent=False, spacing=1.0)
        else:
            self.para(f"Tidak ada shakemap gempabumi dirasakan untuk bulan {lab}.", indent=False)

        # D. Magnet bumi
        self.heading("D. Data dan Informasi Magnet Bumi", 2)
        self.para(self.kalimat_magnet(awal="Analisis data magnet bumi di Stasiun Geofisika Kelas I Jayapura bulan "
                                           f"{lab}"))
        self.figure("k_index", f"K-Indeks Magnet Bumi Observatorium {lab} Stasiun Geofisika Kelas I Jayapura", 160)
        self.figure("a_index", f"A-Indeks Magnet Bumi Observatorium {lab} Stasiun Geofisika Kelas I Jayapura", 160)
        self.caption(f"Tabel 3 Analisis Data Magnet Bumi Stasiun Geofisika Kelas I Jayapura Bulan {lab}")
        krows = []
        for x in m["days"]:
            krows.append([x["day"]] + [("–" if k is None else (k, KCOL.get(k))) for k in x["k"]]
                         + [koma(x["a"]) if x["a"] is not None else "–", x["kriteria"]])
        self.table(["Tgl", "00", "03", "06", "09", "12", "15", "18", "21", "A", "Kriteria"], krows,
                   [10, 9, 9, 9, 9, 9, 9, 9, 9, 15, 30], size=8)
        self.para("Keterangan:", indent=False, bold=True)
        self.para("a. K-indeks adalah indeks lokal kuasi-logaritmik aktivitas magnet bumi dalam periode 3 jam.",
                  indent=False)
        self.para("b. A-indeks adalah indeks harian aktivitas magnet bumi, dihitung dari rata-rata 8 nilai amplitudo "
                  "(a-indeks) dalam 24 jam: A-indeks = Σ (a-indeks) / 8.", indent=False)
        self.para("c. a-indeks adalah konversi linier dari K-indeks dalam periode 3 jam, dengan nilai konversi sebagai "
                  "berikut:", indent=False)
        self.table(["K"] + [str(k) for k in range(10)], [["a"] + K_TO_A], [12] + [11] * 10, size=8)
        self.para("d. Kriteria badai magnet bumi ditentukan berdasarkan A-indeks sebagai berikut:", indent=False)
        # Istilah sama dengan magnet.models.a_index_criteria (kolom Kriteria Tabel 3, menu Magnet, buletin).
        self.table(["A-indeks", "Kriteria"], [["0 ≤ A < 30", "Tenang"], ["30 ≤ A < 50", "Badai kecil"],
                                              ["50 ≤ A < 100", "Badai menengah"], ["A ≥ 100", "Badai besar"]],
                   [40, 50], size=9)

        # E. Petir
        self.heading("E. Data dan Informasi Petir", 2)
        self.para(self.kalimat_petir(awal=f"Analisis data listrik udara di Stasiun Geofisika Kelas I Jayapura bulan "
                                          f"{lab}. Informasi"))
        self.caption(f"Tabel 4 Sambaran Petir Stasiun Geofisika Kelas I Jayapura Bulan {lab}")
        prow = [[i + 1, f"{d['year']}-{d['month']:02d}-{x['day']:02d}" + ("" if x["has"] else " *"),
                 ribu(x["pos"]), ribu(x["neg"]), ribu(x["total"])] for i, x in enumerate(p["days"])]
        nd = len(p["days"]) or 1
        prow.append([("", HEADER_FILL), ("TOTAL", HEADER_FILL), (ribu(p["pos"]), HEADER_FILL),
                     (ribu(p["neg"]), HEADER_FILL), (ribu(p["total"]), HEADER_FILL)])
        prow.append([("", HEADER_FILL), ("RATA-RATA PER HARI", HEADER_FILL), (koma(p["pos"] / nd, 1), HEADER_FILL),
                     (koma(p["neg"] / nd, 1), HEADER_FILL), (koma(p["total"] / nd, 1), HEADER_FILL)])
        self.table(["NO", "TANGGAL", "CG+", "CG−", "TOTAL"], prow, [12, 42, 28, 28, 28], size=8)
        if p["missing"]:
            self.para("* Ringkasan harian tidak tersedia pada tanggal tersebut.", size=9, indent=False)
        self.figure("peta_petir", f"Kerapatan Petir Bulan {lab}", 160)
        self.figure("petir_harian", f"Grafik Sambaran Petir Bulan {lab}", 160)

    def kalimat_magnet(self, awal=None):
        d, m = self.d, self.d["magnet"]
        lab, bln = d["label"], d["bulan"]
        awal = awal or ("Produk layanan data dan informasi magnet bumi diperoleh dari hasil analisis data LEMI-018 di "
                        f"Stasiun Geofisika Kelas I Jayapura. Analisis A-indeks selama bulan {lab}")
        if m["a_max"] is None:
            return f"{awal}: data A-indeks belum tersedia."
        kalimat = (f"{awal}, nilai A-indeks tertinggi terjadi pada tanggal {m['a_max_day']} {lab} dengan nilai "
                   f"{koma(m['a_max'])} ({m['a_max_kriteria'].lower()}).")
        storms = m["storms"]
        if storms:
            kalimat += (f" Badai magnet bumi terjadi pada {len(storms)} hari, yaitu "
                        + data_daftar([f"{s['day']} {bln} ({s['kriteria'].lower()})" for s in storms])
                        + (f"; {m['quiet_days']} hari lainnya tenang." if m["quiet_days"] else "."))
        else:
            kalimat += " Aktivitas magnet bumi secara keseluruhan tenang."
        return kalimat

    def kalimat_petir(self, awal):
        p, lab = self.d["petir"], self.d["label"]
        kal = (f"{awal} sambaran petir CG+ sebanyak {ribu(p['pos'])} kali dan sambaran petir CG− sebanyak "
               f"{ribu(p['neg'])} kali")
        if p["peak"]:
            pk = p["peak"]
            kal += (f", dengan jumlah sambaran terbesar terjadi pada tanggal {pk['day']} {lab}, yaitu "
                    f"{ribu(pk['pos'])} sambaran petir CG+ dan {ribu(pk['neg'])} sambaran petir CG−")
        return kal + "."

    def bab_vii_viii(self):
        lab = self.d["label"]
        self.page_break()
        self.heading("VII. PELAYANAN INFORMASI GEOFISIKA", 1)
        self.caption("Tabel 28. Pelayanan Informasi Geofisika")
        self.caption(f"Stasiun Geofisika Kelas I Jayapura Bulan {lab}")
        self.table(["NO", "TANGGAL", "JENIS INFORMASI", "PENGGUNA", "SIFAT PELAYANAN INFORMASI DAN JASA "
                    "(Publik/Khusus)", "KETERANGAN"],
                   [[str(i) for i in range(1, 7)], ["1", "", "", "", "", ""]], [10, 24, 40, 30, 34, 26], size=9)
        self.page_break()
        self.heading("VIII. TUGAS DAN KEGIATAN TAMBAHAN", 1)
        self.heading("A. Tugas Tambahan", 2)
        self.caption("Tabel 29. Daftar Tugas Tambahan Stasiun")
        self.table(["NO", "TANGGAL", "URAIAN TUGAS", "PELAKSANA TUGAS", "KETERANGAN"],
                   [[str(i) for i in range(1, 6)], ["1", "", "", "", ""]], [10, 28, 55, 45, 26], size=9)
        self.heading("B. Kegiatan Tambahan", 2)
        self.caption("Tabel 30. Daftar Kegiatan Tambahan Stasiun")
        self.table(["NO", "TANGGAL", "NAMA KEGIATAN", "TIM PELAKSANA", "INSTANSI YANG DITUJU", "KETERANGAN"],
                   [[str(i) for i in range(1, 7)], ["1", "", "", "", "", ""]], [10, 26, 40, 40, 26, 22], size=9)

    def tabel_stasiun(self):
        """Elemen XML tabel metadata stasiun (Lampiran 1), disusun di akhir lalu dipindah ke lampiran."""
        rows = self.d.get("stasiun") or []
        body = self.doc.element.body
        before = len(list(body.iterchildren()))
        self.caption(f"Tabel L1. Metadata {len(rows)} stasiun seismik tanggung jawab Stasiun Geofisika Kelas I "
                     f"Jayapura", 10)
        left = {k: WD_ALIGN_PARAGRAPH.LEFT for k in (2, 3, 6, 7, 8)}
        self.table(["No", "Kode", "Lokasi", "Provinsi", "Lintang", "Bujur", "Digitizer", "Sensor broadband",
                    "Akselerometer"],
                   [[i + 1, f"{r['net']}.{r['sta']}", r["lokasi"], r["provinsi"], koma(r["lat"], 4),
                     koma(r["lon"], 4), r["digitizer"], r["broadband"], r["akselero"]] for i, r in enumerate(rows)],
                   [7, 18, 25, 18, 14, 15, 22, 25, 22], size=7, align=left)
        sumber = ("SISMON WRS BMKG (UPT Stageof-Jayapura)" if self.d.get("stasiun_sumber") == "langsung"
                  else "salinan data SISMON WRS BMKG (UPT Stageof-Jayapura)")
        self.para(f"Sumber: {sumber}; provinsi ditentukan dari koordinat stasiun.", size=9, indent=False,
                  spacing=1.0, after=6)
        self.para("Rincian stasiun yang digunakan untuk analisis:", indent=False, spacing=1.15, after=4)
        kids = [el for el in body.iterchildren() if el.tag != qn("w:sectPr")]
        new = kids[before - 1:] if body[-1].tag == qn("w:sectPr") else kids[before:]
        for el in new:
            body.remove(el)
        return new

    def build(self, path):
        self.bab_vi()
        self.bab_vii_viii()
        self.page_break()
        body = self.doc.element.body
        lampiran = list(self.lampiran)
        if self.d.get("stasiun"):
            # sisipkan setelah kalimat pembuka Lampiran 1 ("Daftar stasiun seismik yang menjadi tanggung jawab ...")
            pos = next((i for i, el in enumerate(lampiran)
                        if "".join(t.text or "" for t in el.iter(qn("w:t"))).strip().startswith("Daftar stasiun")), 1)
            lampiran[pos + 1:pos + 1] = self.tabel_stasiun()
        sect = body.find(qn("w:sectPr"))
        for el in lampiran:
            sect.addprevious(el)
        self.doc.core_properties.title = f"Bahan Datin Lapbul {self.d['label']}"
        self.doc.core_properties.author = "Stasiun Geofisika Kelas I Jayapura"
        part = path.with_suffix(".part.docx")
        self.doc.save(str(part))
        part.replace(path)


def data_daftar(items):
    from .pages import daftar
    return daftar(items)


# --------------------------------------------------------------------- pratinjau & utama
def preview_html(docx_path, out_path):
    """Pratinjau HTML dari .docx dengan pandoc (gambar disisipkan), jadi isinya persis sama dengan Word."""
    pandoc = getattr(settings, "PANDOC_BIN", "pandoc")
    part = out_path.with_suffix(".part.html")
    proc = subprocess.run([pandoc, str(docx_path), "-f", "docx", "-t", "html5", "-s", "--embed-resources",
                           "--metadata", "title=Pratinjau Lapbul Datin", "-o", str(part)],
                          capture_output=True, text=True, timeout=120)
    if proc.returncode != 0 or not part.exists():
        part.unlink(missing_ok=True)
        raise RuntimeError(f"pandoc gagal (kode {proc.returncode}): {proc.stderr[-300:]}")
    part.replace(out_path)


def build(year, month):
    outdir = builder.edisi_dir(year, month, KIND)
    outdir.mkdir(parents=True, exist_ok=True)
    warn = []
    try:
        builder.set_status(year, month, KIND, state="building", step="Mengambil data", error="")
        d = data_mod.collect(year, month)
        builder.set_status(year, month, KIND, step="Mengambil daftar stasiun (SISMON)")
        from . import stasiun
        d["stasiun"], d["stasiun_sumber"] = stasiun.daftar(warn)
        builder.set_status(year, month, KIND, step="Membuat grafik dan peta")
        figs = make_figures(d, outdir, warn)
        d["_figs"] = figs
        builder.write_json(outdir / "data.json", d)
        builder.set_status(year, month, KIND, step="Menyusun dokumen Word")
        LapbulDoc(d, figs, outdir / "img").build(outdir / DOCX_NAME)
        builder.set_status(year, month, KIND, step="Menyiapkan pratinjau")
        try:
            preview_html(outdir / DOCX_NAME, outdir / PREVIEW_NAME)
        except (OSError, subprocess.TimeoutExpired, RuntimeError) as exc:
            (outdir / PREVIEW_NAME).unlink(missing_ok=True)
            warn.append(f"Pratinjau tidak bisa dibuat ({str(exc)[:150]}); unduh berkas Word untuk melihat isi.")
        builder.set_status(year, month, KIND, state="ready", step="Selesai", warnings=warn,
                           finished=timezone.now().isoformat())
        return True
    except Exception as exc:                      # noqa: BLE001
        logger.exception("Lapbul Datin %s-%s gagal", year, month)
        builder.set_status(year, month, KIND, state="error", error=str(exc)[:500], warnings=warn,
                           finished=timezone.now().isoformat())
        return False

