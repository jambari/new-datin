"""Dokumen Word Buletin Tahunan Gempa, disusun seluruhnya dari kode (tema "modern report").

Tata letak: sampul (tanpa kepala/kaki halaman), lalu bagian bernomor halaman 1 dst.: Kata Pengantar, Daftar Isi +
Susunan Redaksi, enam bab dengan halaman pembuka berpita warna (bab 3: seismisitas dan statistik per provinsi,
urutan Papua, Papua Pegunungan, Papua Selatan), dan Daftar Istilah. Huruf Noto Sans; satu warna
utama (biru) dan satu aksen (jingga); kotak angka kunci; tabel berkepala warna, baris belang tipis, tanpa garis
tegak; gempabumi dirasakan per bulan sebagai kartu shakemap tiga kolom.

Judul bab, judul halaman, dan judul bulan ditulis kapital agar halaman_bagian() dapat menemukannya di teks PDF
(entri Daftar Isi ditulis huruf biasa, jadi tidak ikut tertemukan).
"""
import datetime
import re
from pathlib import Path

from . import tahunan as T
from . import tahunan_teks as teks
from . import wilayah
from .data import BULAN
from .terbit import LOGO, TerbitDoc, _cant_split, _field, _no_borders, _repeat_header, _shade, _w, tanggal_id

FONT = "Noto Sans"
PRIMER = "0B4F8A"
GELAP = "0F2A44"
AKSEN = "F28C28"
TEKS = "1F2937"
MUTED = "6B7280"
GARIS = "D9DEE5"
MUDA = "EAF1F8"
ZEBRA = "F5F7FA"
PITA_SUB = "C9DDF0"
LEBAR = 174                                  # lebar isi halaman (mm): A4 − 2 × 18 mm
ASET = Path(__file__).resolve().parent / "static" / "buletin" / "img"
JUDUL = "Buletin Gempabumi Tahunan {y}"


def _runs(text):
    """'**tebal** dan *miring*' → [(teks, tebal, miring)]."""
    out = []
    for i, part in enumerate(text.split("**")):
        for j, sub in enumerate(part.split("*")):
            if sub:
                out.append((sub, i % 2 == 1, j % 2 == 1))
    return out


def _border(el_ppr, side, color, sz, space=4):
    from docx.oxml import OxmlElement
    bdr = el_ppr.find(_w("w:pBdr"))
    if bdr is None:
        bdr = OxmlElement("w:pBdr")
        el_ppr.append(bdr)
    e = OxmlElement(f"w:{side}")
    for k, v in (("w:val", "single"), ("w:sz", str(sz)), ("w:space", str(space)), ("w:color", color)):
        e.set(_w(k), v)
    bdr.append(e)


def _cell_borders(cell, **sides):
    """sides: top/bottom/left/right = (warna, ukuran) atau None (tanpa garis)."""
    from docx.oxml import OxmlElement
    tcpr = cell._tc.get_or_add_tcPr()
    for e in tcpr.findall(_w("w:tcBorders")):
        tcpr.remove(e)
    b = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        e = OxmlElement(f"w:{side}")
        v = sides.get(side)
        if v:
            e.set(_w("w:val"), "single")
            e.set(_w("w:sz"), str(v[1]))
            e.set(_w("w:color"), v[0])
        else:
            e.set(_w("w:val"), "nil")
        b.append(e)
    tcpr.append(b)


def _row_height(row, mm, exact=False):
    from docx.oxml import OxmlElement
    from docx.shared import Mm
    trpr = row._tr.get_or_add_trPr()
    h = OxmlElement("w:trHeight")
    h.set(_w("w:val"), str(int(Mm(mm).twips)))
    h.set(_w("w:hRule"), "exact" if exact else "atLeast")
    trpr.append(h)


def _cell_margin(table, top=0, bottom=0, left=2, right=2):
    from docx.oxml import OxmlElement
    from docx.shared import Mm
    tblpr = table._tbl.tblPr
    for e in tblpr.findall(_w("w:tblCellMar")):
        tblpr.remove(e)
    mar = OxmlElement("w:tblCellMar")
    for side, v in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        e = OxmlElement(f"w:{side}")
        e.set(_w("w:w"), str(int(Mm(v).twips)))
        e.set(_w("w:type"), "dxa")
        mar.append(e)
    tblpr.append(mar)


def lokasi_kartu(lokasi):
    """'56 km Tenggara MAMBERAMORAYA-PAPUA (laut)' → '56 km tenggara Mamberamoraya (laut)': arah huruf kecil,
    nama tempat BMKG (KAPITAL, diakhiri kode provinsi) dirapikan."""
    teks_ = T.arah_rapi(lokasi or "")

    def tempat(m):
        parts = m.group(0).split("-")
        if len(parts) > 1:
            parts = parts[:-1]                              # kode provinsi (PAPUA, PAPUABRT, ...)
        nama = " ".join(parts) if parts[0] in ("KOTA", "KAB", "KEP") else ", ".join(parts)
        return nama.title().replace("Kab ", "Kab. ").replace("Kep ", "Kep. ")

    return re.sub(r"[A-Z][A-Z.]+(?:-[A-Z][A-Z.]*)*", tempat, teks_)


class GempaDoc:
    def __init__(self, d, figs, imgdir, redaksi=None, halaman=None):
        from docx import Document
        from docx.shared import Pt
        self.d, self.figs, self.imgdir = d, figs or {}, Path(imgdir)
        self.redaksi = redaksi or T.REDAKSI_BAWAAN
        self.halaman = halaman or {}
        self.doc = Document()
        st = self.doc.styles["Normal"]
        st.font.name = FONT
        st.font.size = Pt(10)
        st.font.color.rgb = None
        st.element.rPr.rFonts.set(_w("w:eastAsia"), FONT)
        st.element.rPr.rFonts.set(_w("w:cs"), FONT)
        st.paragraph_format.space_after = Pt(0)
        st.paragraph_format.line_spacing = 1.2
        self.gambar_no = 0
        self.tabel_no = 0

    # ---------------------------------------------------------------- dasar
    def run(self, p, text, size=None, bold=False, italic=False, color=None, caps=False, spacing=None):
        from docx.shared import Pt, RGBColor
        r = p.add_run(text)
        r.bold, r.italic = bold, italic
        if size:
            r.font.size = Pt(size)
        r.font.color.rgb = RGBColor.from_string(color or TEKS)
        if caps:
            r.font.all_caps = True
        if spacing:
            rpr = r._r.get_or_add_rPr()
            from docx.oxml import OxmlElement
            sp = OxmlElement("w:spacing")
            sp.set(_w("w:val"), str(int(spacing * 20)))
            rpr.append(sp)
        return r

    def par(self, text="", size=10, bold=False, italic=False, color=None, align="l", before=0, after=6,
            keep=False, markup=True, container=None, line=None):
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Pt
        p = container.add_paragraph() if container is not None else self.doc.add_paragraph()
        for t, b, i in (_runs(text) if markup else [(text, False, False)]):
            self.run(p, t, size, bold or b, italic or i, color)
        p.alignment = {"l": WD_ALIGN_PARAGRAPH.LEFT, "c": WD_ALIGN_PARAGRAPH.CENTER,
                       "r": WD_ALIGN_PARAGRAPH.RIGHT, "j": WD_ALIGN_PARAGRAPH.JUSTIFY}[align]
        pf = p.paragraph_format
        pf.space_before, pf.space_after = Pt(before), Pt(after)
        if keep:
            pf.keep_with_next = True
        if line:
            pf.line_spacing = line
        return p

    def isi(self, text):
        return self.par(text, 10, align="j", after=7)

    def cell(self, cell, text="", size=8.5, bold=False, italic=False, color=None, align="l", before=1.5,
             after=1.5, first=True, markup=False):
        from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Pt
        p = cell.paragraphs[0] if first else cell.add_paragraph()
        p.alignment = {"l": WD_ALIGN_PARAGRAPH.LEFT, "c": WD_ALIGN_PARAGRAPH.CENTER,
                       "r": WD_ALIGN_PARAGRAPH.RIGHT}[align]
        p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(before), Pt(after)
        p.paragraph_format.line_spacing = 1.1
        if text:
            for t, b, i in (_runs(text) if markup else [(text, False, False)]):
                self.run(p, t, size, bold or b, italic or i, color)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        return p

    def widths(self, table, mm, margin=None):
        TerbitDoc.widths(self, table, mm, margin)

    def page_break(self):
        """Paragraf kecil ber-pageBreakBefore (tabel tidak bisa diberi pemisah halaman sendiri)."""
        from docx.shared import Pt
        p = self.doc.add_paragraph()
        p.paragraph_format.page_break_before = True
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = Pt(2)
        return p

    def table(self, rows, cols, mm):
        t = self.doc.add_table(rows=rows, cols=cols)
        _no_borders(t)
        self.widths(t, mm)
        return t

    # ---------------------------------------------------------------- unsur tema
    def judul_halaman(self, text, sub=None):
        """Judul halaman non-bab (Kata Pengantar, Daftar Isi, Daftar Istilah): kapital, garis aksen di bawah."""
        p = self.par(text.upper(), 20, True, color=GELAP, after=2, keep=True, markup=False)
        if sub:
            self.par(sub, 9.5, color=MUTED, after=2, keep=True, markup=False)
        bar = self.table(1, 2, [24, LEBAR - 24])
        _shade(bar.cell(0, 0), AKSEN)
        _row_height(bar.rows[0], 1.6, exact=True)
        for c in bar.rows[0].cells:
            self.cell(c, "", size=1, before=0, after=0)
        self.par("", 4, after=10)
        return p

    def bab(self, nomor, judul, sub=None):
        """Halaman pembuka bab: pita warna penuh dengan nomor bab besar."""
        self.page_break()
        t = self.table(1, 2, [34, LEBAR - 34])
        _row_height(t.rows[0], 36)
        _cell_margin(t, 0, 0, 6, 6)
        for c in t.rows[0].cells:
            _shade(c, PRIMER)
        kiri, kanan = t.rows[0].cells
        self.cell(kiri, f"{nomor:02d}", 34, True, color="8DB8E2", align="l", before=0, after=0)
        self.cell(kanan, f"BAB {nomor}", 8.5, True, color=PITA_SUB, before=4, after=1)
        self.cell(kanan, judul.upper(), 17, True, color="FFFFFF", before=0, after=1, first=False)
        if sub:
            self.cell(kanan, sub, 9, color=PITA_SUB, before=0, after=4, first=False)
        self.par("", 4, after=12)

    def subjudul(self, text, before=10):
        from docx.shared import Pt
        p = self.par(text, 12, True, color=PRIMER, before=before, after=5, keep=True, markup=False)
        _border(p._p.get_or_add_pPr(), "left", AKSEN, 24, 6)
        p.paragraph_format.left_indent = Pt(2)
        return p

    def subsubjudul(self, text):
        return self.par(text, 10.5, True, color=GELAP, before=8, after=3, keep=True, markup=False)

    def angka_kunci(self, items):
        """Kotak angka kunci: [(angka, label, keterangan kecil atau None)]."""
        n = len(items)
        jarak = 3
        lebar = (LEBAR - jarak * (n - 1)) / n
        mm = []
        for i in range(n):
            mm += [lebar] + ([jarak] if i < n - 1 else [])
        t = self.table(1, len(mm), mm)
        _cell_margin(t, 0, 0, 3, 3)
        _cant_split(t.rows[0])
        for i, (angka, label, ket) in enumerate(items):
            c = t.cell(0, 2 * i)
            _shade(c, MUDA)
            _cell_borders(c, top=(PRIMER, 18))
            self.cell(c, angka, 19, True, color=PRIMER, before=6, after=0)
            self.cell(c, label, 8, True, color=GELAP, before=1, after=0 if ket else 6, first=False)
            if ket:
                self.cell(c, ket, 7, color=MUTED, before=0, after=6, first=False)
        self.par("", 4, after=8)

    def gambar(self, key, caption, width=LEBAR, path=None):
        from docx.shared import Mm
        src = path or (self.imgdir / self.figs[key] if self.figs.get(key) else None)
        if not src or not Path(src).is_file():
            return None
        p = self.par(align="c", before=4, after=3, keep=True)
        p.add_run().add_picture(str(src), width=Mm(width))
        self.gambar_no += 1
        c = self.par(align="l", before=0, after=10)
        self.run(c, f"Gambar {self.gambar_no}  ", 8.5, True, color=PRIMER)
        for t, b, i in _runs(caption):
            self.run(c, t, 8.5, b, i, MUTED)
        return p

    def tabel(self, header, rows, mm, caption=None, total=None, align=None, size=8.5):
        """Tabel tema: kepala biru, baris belang tipis, garis datar tipis, baris jumlah tebal."""
        if caption:
            self.tabel_no += 1
            c = self.par(before=4, after=4, keep=True)
            self.run(c, f"Tabel {self.tabel_no}  ", 8.5, True, color=PRIMER)
            self.run(c, caption, 8.5, color=MUTED)
        align = align or ("l" + "r" * (len(header) - 1))
        semua = [header] + rows + ([total] if total else [])
        t = self.table(len(semua), len(header), mm)
        _cell_margin(t, 0, 0, 2.2, 2.2)
        for r_i, vals in enumerate(semua):
            row = t.rows[r_i]
            _cant_split(row)
            kepala, jumlah = r_i == 0, bool(total) and r_i == len(semua) - 1
            if kepala:
                _repeat_header(row)
            for c_i, v in enumerate(vals):
                cell = row.cells[c_i]
                if kepala:
                    _shade(cell, PRIMER)
                elif jumlah:
                    _shade(cell, MUDA)
                elif r_i % 2 == 0:
                    _shade(cell, ZEBRA)
                _cell_borders(cell, bottom=(GARIS, 4) if not kepala else None,
                              top=(PRIMER, 10) if jumlah else None)
                a = align[c_i] if not kepala else ("l" if align[c_i] == "l" else "c")
                self.cell(cell, str(v), size, kepala or jumlah, color="FFFFFF" if kepala else (GELAP if jumlah else TEKS),
                          align=a, before=2.5 if kepala else 1.6, after=2.5 if kepala else 1.6)
        self.par("", 4, after=8)
        return t

    # ---------------------------------------------------------------- kepala & kaki halaman
    def setup(self):
        from docx.shared import Mm
        s = self.doc.sections[0]
        s.page_width, s.page_height = Mm(210), Mm(297)
        s.left_margin = s.right_margin = Mm(18)
        s.top_margin, s.bottom_margin = Mm(20), Mm(18)
        s.header_distance = s.footer_distance = Mm(9)

    def header_footer(self, section):
        from docx.enum.text import WD_TAB_ALIGNMENT
        from docx.shared import Mm
        section.header.is_linked_to_previous = False
        section.footer.is_linked_to_previous = False
        from docx.shared import Inches
        hp = section.header.paragraphs[0]
        fp = section.footer.paragraphs[0]
        for par_ in (hp, fp):
            for pos in (Inches(3.25), Inches(6.5)):         # tab bawaan gaya Header/Footer
                par_.paragraph_format.tab_stops.add_tab_stop(pos, WD_TAB_ALIGNMENT.CLEAR)
            par_.paragraph_format.tab_stops.add_tab_stop(Mm(LEBAR), WD_TAB_ALIGNMENT.RIGHT)
        self.run(hp, JUDUL.format(y=self.d["year"]), 7.5, True, color=PRIMER)
        self.run(hp, "\tStasiun Geofisika Kelas I Jayapura", 7.5, color=MUTED)
        _border(hp._p.get_or_add_pPr(), "bottom", GARIS, 6, 4)
        self.run(fp, "Badan Meteorologi, Klimatologi, dan Geofisika", 7.5, color=MUTED)
        self.run(fp, "\t", 8)
        n = len(fp.runs)
        _field(fp, "PAGE", 9)
        from docx.shared import RGBColor
        for r in fp.runs[n:]:
            r.bold = True
            r.font.color.rgb = RGBColor.from_string(PRIMER)

    # ---------------------------------------------------------------- halaman depan
    def sampul(self):
        from docx.shared import Mm
        d, y = self.d, self.d["year"]
        t = self.table(1, 2, [20, LEBAR - 20])
        kiri, kanan = t.rows[0].cells
        if LOGO.is_file():
            kiri.paragraphs[0].add_run().add_picture(str(LOGO), height=Mm(16))
        self.cell(kanan, "BADAN METEOROLOGI, KLIMATOLOGI, DAN GEOFISIKA", 8, True, color=GELAP, before=4, after=0)
        self.cell(kanan, "Stasiun Geofisika Kelas I Jayapura", 9.5, color=MUTED, before=0, after=0, first=False)
        self.par("", 6, after=26)
        p = self.par("", after=2)
        self.run(p, "BULETIN TAHUNAN", 11, True, color=AKSEN, spacing=2.5)
        self.par("Gempabumi", 44, True, color=GELAP, after=0, markup=False, line=1.0)
        self.par(f"Tahun {y}", 44, True, color=PRIMER, after=6, markup=False, line=1.0)
        self.par("Provinsi Papua, Papua Pegunungan, dan Papua Selatan", 13, color=MUTED, after=10, markup=False)
        bar = self.table(1, 2, [30, LEBAR - 30])
        _shade(bar.cell(0, 0), AKSEN)
        _row_height(bar.rows[0], 2, exact=True)
        for c in bar.rows[0].cells:
            self.cell(c, "", size=1, before=0, after=0)
        self.par("", 4, after=8)
        if self.figs.get("peta"):
            p = self.par(align="c", after=8)
            p.add_run().add_picture(str(self.imgdir / self.figs["peta"]), height=Mm(118))
        md = dict(d["mag_dist"])
        pita = self.table(1, 3, [LEBAR / 3] * 3)
        _cell_margin(pita, 0, 0, 5, 5)
        for i, (angka, label) in enumerate([
                (T.ribu(d["n"]), "kejadian gempabumi"),
                (T.ribu(md.get("M ≥ 5,0", 0)), "gempabumi M ≥ 5"),
                (T.ribu(len(d["felt"])), "gempabumi dirasakan")]):
            c = pita.cell(0, i)
            _shade(c, GELAP)
            self.cell(c, angka, 22, True, color="FFFFFF", before=7, after=0)
            self.cell(c, label, 8.5, color=PITA_SUB, before=0, after=7, first=False)
        self.par(f"Sumber data: {d['sumber_desc']}; wilayah darat tiga provinsi dan laut hingga {d['laut_km']} km "
                 "dari garis pantai.", 7.5, color=MUTED, before=6, after=0, markup=False)

    def kata_pengantar(self):
        d, y = self.d, self.d["year"]
        self.judul_halaman("Kata Pengantar")
        md = dict(d["mag_dist"])
        png = (f", termasuk {T.ribu(d['png'])} kejadian di wilayah Papua Nugini dekat perbatasan"
               if d.get("png") else "")
        felt = (f"Selain itu, {T.ribu(len(d['felt']))} gempabumi dilaporkan dirasakan oleh masyarakat"
                + (f", terbanyak pada bulan {d['felt_busiest']['bulan']} ({d['felt_busiest']['n']} kejadian)."
                   if d["felt_busiest"] else "."))
        for s in (
            teks.PENGANTAR_PEMBUKA.format(y=y),
            f"Sepanjang tahun {y}, Stasiun Geofisika Kelas I Jayapura mencatat {T.ribu(d['n'])} kejadian gempabumi "
            f"di wilayah Provinsi Papua, Papua Pegunungan, dan Papua Selatan beserta perairan di sekitarnya{png}. "
            f"Gempabumi dengan magnitudo kurang dari 3 (M < 3) tercatat sebanyak {T.ribu(md.get('M < 3,0', 0))} "
            f"kejadian, magnitudo 3 hingga kurang dari 5 (3 ≤ M < 5) sebanyak {T.ribu(md.get('3,0 ≤ M < 5,0', 0))} "
            f"kejadian, dan magnitudo 5 atau lebih (M ≥ 5) sebanyak {T.ribu(md.get('M ≥ 5,0', 0))} kejadian. "
            f"{felt}",
            teks.PENGANTAR_PENUTUP,
        ):
            self.par(s, 10.5, align="j", after=9, line=1.35)
        t = self.table(1, 2, [LEBAR - 80, 80])
        kanan = t.cell(0, 1)
        self.cell(kanan, f"Jayapura, {tanggal_id(datetime.date.today())}", 10, before=22, after=0)
        self.cell(kanan, "Kepala Stasiun Geofisika Kelas I Jayapura", 10, before=0, after=48, first=False)
        self.cell(kanan, self.redaksi.get("kepala") or T.REDAKSI_BAWAAN["kepala"], 10, True, color=GELAP,
                  before=0, after=0, first=False)

    def daftar_isi(self):
        y, h = self.d["year"], self.halaman

        def hal(key):
            v = h.get(key)
            return str(v) if v else ""

        self.page_break()
        self.judul_halaman("Daftar Isi")
        baris = [("grup", "Pendahuluan"), ("item", "Kata Pengantar", hal("kata")), ("item", "Daftar Isi", hal("isi")),
                 ("grup", "Isi")]
        for no, judul, key in self.BAB:
            baris.append(("bab", f"{no:02d}", judul.format(y=y), hal(key)))
            if key == "provinsi":
                for i, nama in enumerate(wilayah.PROVINSI, 1):
                    baris.append(("sub", f"{no}.{i}", f"Provinsi {nama}", hal(f"prov_{T.slug(nama)}")))
        for m in range(1, 7):
            baris.append(("bulan", (BULAN[m], hal(m)), (BULAN[m + 6], hal(m + 6))))
        baris += [("grup", "Lampiran"), ("item", "Daftar Istilah", hal("istilah"))]
        mm = [12, 70, 16, 12, 48, 16]
        t = self.table(len(baris), 6, mm)
        _cell_margin(t, 0, 0, 1.5, 1.5)
        for r, b in enumerate(baris):
            cells = t.rows[r].cells
            if b[0] == "grup":
                c = cells[0].merge(cells[5])
                self.cell(c, b[1].upper(), 8, True, color=AKSEN, before=10 if r else 0, after=3)
                _cell_borders(c, bottom=(GARIS, 6))
                continue
            if b[0] == "bulan":
                for k, (nama, nomor) in enumerate(b[1:]):
                    a = cells[1].merge(cells[2]) if k == 0 else cells[4]
                    self.cell(cells[0] if k == 0 else cells[3], "", 9.5)
                    self.cell(a, nama, 9.5, color=TEKS, before=2, after=2)
                    self.cell(cells[3] if k == 0 else cells[5], nomor, 9.5, True, color=PRIMER, align="r",
                              before=2, after=2)
                continue
            if b[0] == "sub":
                no, judul, nomor = b[1:]
                self.cell(cells[0], "", 9.5)
                c = cells[1].merge(cells[4])
                self.cell(c, f"{no}  {judul}", 9.5, color=TEKS, before=2, after=2)
                self.cell(cells[5], nomor, 9.5, True, color=PRIMER, align="r", before=2, after=2)
                continue
            if b[0] == "bab":
                no, judul, nomor = b[1:]
                self.cell(cells[0], no, 11, True, color=PRIMER, before=4, after=4)
                c = cells[1].merge(cells[4])
                self.cell(c, judul, 10.5, True, color=GELAP, before=4, after=4)
                self.cell(cells[5], nomor, 10.5, True, color=PRIMER, align="r", before=4, after=4)
                for cc in (cells[0], c, cells[5]):
                    _cell_borders(cc, bottom=(GARIS, 4))
                continue
            c = cells[0].merge(cells[4])
            self.cell(c, b[1], 10, color=TEKS, before=3, after=3)
            self.cell(cells[5], b[2], 10, True, color=PRIMER, align="r", before=3, after=3)
            for cc in (c, cells[5]):
                _cell_borders(cc, bottom=(GARIS, 4))
        self.par("", 4, after=16)
        self.redaksi_kotak()

    def redaksi_kotak(self):
        red = self.redaksi
        p = self.par("SUSUNAN REDAKSI", 8, True, color=AKSEN, after=4, keep=True, markup=False)
        p.paragraph_format.keep_with_next = True
        rows = [("Penanggung Jawab", [(red.get("kepala") or T.REDAKSI_BAWAAN["kepala"], True),
                                      ("Kepala Stasiun Geofisika Kelas I Jayapura", False)]),
                ("Editor", [(red.get("editor") or "–", True)]),
                ("Tim Redaksi", [(n, True) for n in (red.get("tim") or ["–"])])]
        t = self.table(len(rows), 2, [46, LEBAR - 46])
        _cell_margin(t, 0, 0, 4, 4)
        for r, (label, isi) in enumerate(rows):
            kiri, kanan = t.rows[r].cells
            _cant_split(t.rows[r])
            for c in (kiri, kanan):
                _shade(c, MUDA)
            self.cell(kiri, label, 8.5, True, color=PRIMER, before=5, after=5)
            for k, (s, tebal) in enumerate(isi):
                self.cell(kanan, s, 9.5 if tebal else 8, tebal and label != "Tim Redaksi", color=TEKS if tebal else MUTED,
                          before=5 if k == 0 else 0, after=5 if k == len(isi) - 1 else 1, first=k == 0)

    # ---------------------------------------------------------------- bab
    BAB = [(1, "Kondisi Geologi dan Tektonik", "geologi"), (2, "Catatan Gempabumi {y}", "catatan"),
           (3, "Seismisitas per Provinsi", "provinsi"), (4, "Gempabumi Dirasakan", "dirasakan"),
           (5, "Gempabumi Dalam Angka", "angka"), (6, "Gempabumi Dirasakan per Bulan", "bulanan")]

    @classmethod
    def no(cls, key):
        return next(n for n, _j, k in cls.BAB if k == key)

    def geologi(self):
        self.bab(1, "Kondisi Geologi dan Tektonik", "Wilayah Papua dan sekitarnya")
        for item in teks.GEOLOGI:
            jenis = item[0]
            if jenis == "par":
                self.isi(item[1])
            elif jenis == "subjudul":
                (self.subjudul if item[1] == "Sesar Aktif di Papua" else self.subsubjudul)(item[1])
            elif jenis == "gambar":
                self.gambar(None, item[2], 150 if item[1].startswith("geologi-1") else 165, path=ASET / item[1])

    def catatan(self):
        d, y = self.d, self.d["year"]
        self.bab(self.no("catatan"), f"Catatan Gempabumi {y}", "Seismisitas dan statistik gempabumi")
        md = dict(d["mag_dist"])
        b = d["biggest"]
        self.angka_kunci([
            (T.ribu(d["n"]), "Kejadian gempabumi", f"{T.ribu(d['darat'])} darat · {T.ribu(d['laut'])} laut"),
            (T.ribu(md.get("M ≥ 5,0", 0)), "Gempabumi M ≥ 5", None),
            (f"M {T.koma(b['mag'])}" if b else "–", "Gempabumi terbesar",
             T.waktu_wit(b["time"]).split(" pukul")[0] if b else None),
            (d["busiest"]["bulan"] if d["busiest"] else "–", "Bulan teraktif",
             f"{T.ribu(d['busiest']['n'])} kejadian" if d["busiest"] else None),
        ])
        png = (f", serta wilayah Papua Nugini di sekitar perbatasan ({T.ribu(d['png'])} kejadian)"
               if d.get("png") else "")
        self.isi(f"Data dan informasi gempabumi dalam buletin ini bersumber dari {d['sumber_desc']} Stasiun Geofisika "
                 f"Kelas I Jayapura. Sepanjang tahun {y} tercatat {T.ribu(d['n'])} kejadian gempabumi di wilayah Provinsi "
                 f"Papua, Papua Pegunungan, dan Papua Selatan beserta perairan hingga {d['laut_km']} km dari garis "
                 f"pantai{png}, terdiri atas {T.ribu(d['darat'])} episenter di darat dan {T.ribu(d['laut'])} episenter "
                 f"di laut. Pada periode yang sama, {T.ribu(len(d['felt']))} gempabumi dilaporkan dirasakan oleh "
                 "masyarakat.")
        self.gambar("peta", f"Peta sebaran gempabumi di wilayah Papua, Papua Pegunungan, Papua Selatan, dan "
                            f"sekitarnya tahun {y} (daerah abu-abu: di luar tiga provinsi).", 150)
        md_l = d["mag_dist"]
        self.subjudul("Berdasarkan Magnitudo")
        if d["n"]:
            pct = [T.koma(100 * v / d["n"]) for _l, v in md_l]
            self.isi(f"Sebanyak {T.ribu(md_l[0][1])} kejadian ({pct[0]}%) bermagnitudo kurang dari 3 (M < 3), "
                     f"{T.ribu(md_l[1][1])} kejadian ({pct[1]}%) bermagnitudo 3 hingga kurang dari 5 (3 ≤ M < 5), dan "
                     f"{T.ribu(md_l[2][1])} kejadian ({pct[2]}%) bermagnitudo 5 atau lebih (M ≥ 5). Magnitudo terkecil "
                     f"yang tercatat adalah {T.koma(d['mag_min'])} dan terbesar {T.koma(d['mag_max'])}. Gempabumi "
                     f"terbesar terjadi pada {T.waktu_wit(b['time'])}, berlokasi "
                     f"{T.arah_rapi(b['location']) or b['provinsi']}, dengan kedalaman {b['depth']} km. Aktivitas "
                     f"tertinggi terjadi pada bulan {d['busiest']['bulan']} dengan {T.ribu(d['busiest']['n'])} "
                     "kejadian.")
        else:
            self.isi(f"Tidak ada gempabumi tercatat di wilayah buletin pada tahun {y} dari sumber {d['sumber_desc']}.")
        self.gambar("mag", f"Jumlah dan persentase gempabumi berdasarkan magnitudo tahun {y}.", 150)
        self.subjudul("Berdasarkan Kedalaman")
        dd = d["depth_dist"]
        if d["n"]:
            dalam = (f"{T.ribu(dd[2][1])} kejadian ({T.koma(100 * dd[2][1] / d['n'])}%) gempabumi dalam (> 300 km)"
                     if dd[2][1] else "tidak ada gempabumi dalam (> 300 km)")
            self.isi(f"Sebanyak {T.ribu(dd[0][1])} kejadian ({T.koma(100 * dd[0][1] / d['n'])}%) merupakan gempabumi "
                     f"dangkal (< 60 km), {T.ribu(dd[1][1])} kejadian ({T.koma(100 * dd[1][1] / d['n'])}%) gempabumi "
                     f"menengah (60–300 km), dan {dalam}.")
        self.gambar("depth", f"Jumlah dan persentase gempabumi berdasarkan kedalaman tahun {y}.", 150)

    def provinsi(self):
        d, y = self.d, self.d["year"]
        no = self.no("provinsi")
        self.bab(no, "Seismisitas per Provinsi", f"Peta seismisitas dan statistik gempabumi per provinsi tahun {y}")
        self.isi(f"Bab ini merinci seismisitas tahun {y} untuk setiap provinsi, berurutan Papua, Papua Pegunungan, dan "
                 f"Papua Selatan. Setiap provinsi mencakup episenter di daratan provinsi dan di laut hingga "
                 f"{d['laut_km']} km dari garis pantainya; episenter laut dicatat pada provinsi dengan garis pantai "
                 "terdekat.")
        bulan = BULAN[1:]
        for i, p in enumerate(d.get("per_provinsi", []), 1):
            nama, k = p["nama"], T.slug(p["nama"])
            if i > 1:
                self.page_break()
            judul = self.par("", before=6 if i == 1 else 0, after=8, keep=True)
            self.run(judul, f"{no}.{i}  ", 14, True, color=AKSEN)
            self.run(judul, f"PROVINSI {nama.upper()}", 14, True, color=PRIMER)
            _border(judul._p.get_or_add_pPr(), "bottom", GARIS, 6, 3)
            md = dict(p["mag_dist"])
            b = p["biggest"]
            self.angka_kunci([
                (T.ribu(p["n"]), "Kejadian gempabumi", f"{T.ribu(p['darat'])} darat · {T.ribu(p['laut'])} laut"),
                (T.ribu(md.get("M ≥ 5,0", 0)), "Gempabumi M ≥ 5", None),
                (f"M {T.koma(b['mag'])}" if b else "–", "Gempabumi terbesar",
                 T.waktu_wit(b["time"]).split(" pukul")[0] if b else None),
                (T.ribu(len(p["felt"])), "Gempabumi dirasakan", None),
            ])
            if not p["n"]:
                self.isi(f"Tidak ada gempabumi tercatat di Provinsi {nama} pada tahun {y}.")
                continue
            pct = 100 * p["n"] / d["n"] if d["n"] else 0
            md_l, dd = p["mag_dist"], p["depth_dist"]
            self.isi(f"Sepanjang tahun {y} tercatat {T.ribu(p['n'])} kejadian gempabumi di Provinsi {nama} "
                     f"({T.koma(pct)}% dari seluruh kejadian di wilayah buletin), terdiri atas {T.ribu(p['darat'])} "
                     f"episenter di darat dan {T.ribu(p['laut'])} episenter di laut. Magnitudo berkisar "
                     f"{T.koma(p['mag_min'])}–{T.koma(p['mag_max'])}: {T.ribu(md_l[0][1])} kejadian M < 3, "
                     f"{T.ribu(md_l[1][1])} kejadian 3 ≤ M < 5, dan {T.ribu(md_l[2][1])} kejadian M ≥ 5. Menurut "
                     f"kedalaman, {T.ribu(dd[0][1])} kejadian dangkal (< 60 km), {T.ribu(dd[1][1])} menengah "
                     f"(60–300 km), dan {T.ribu(dd[2][1])} dalam (> 300 km). Gempabumi terbesar bermagnitudo "
                     f"{T.koma(b['mag'])} terjadi pada {T.waktu_wit(b['time'])}, berlokasi "
                     f"{T.arah_rapi(b['location']) or nama}, dengan kedalaman {b['depth']} km. Aktivitas tertinggi "
                     f"terjadi pada bulan {p['busiest']['bulan']} ({T.ribu(p['busiest']['n'])} kejadian)"
                     + (f"; {T.ribu(len(p['felt']))} gempabumi dilaporkan dirasakan." if p["felt"] else "."))
            self.gambar(f"peta_{k}", f"Peta seismisitas Provinsi {nama} tahun {y} (daerah abu-abu: di luar "
                                     f"Provinsi {nama}).", 150)
            self.gambar(f"mag_{k}", f"Jumlah dan persentase gempabumi berdasarkan magnitudo, Provinsi {nama} "
                                    f"tahun {y}.", 140)
            self.gambar(f"depth_{k}", f"Jumlah dan persentase gempabumi berdasarkan kedalaman, Provinsi {nama} "
                                      f"tahun {y}.", 140)
            mb, db = p["mag_bulan"], p["depth_bulan"]
            self.tabel(["Bulan"] + [lab for lab, _lo, _hi in T.MAG_BULAN] + ["Dangkal", "Menengah", "Dalam",
                                                                               "Jumlah", "Dirasakan"],
                       [[bulan[m]] + [T.ribu(mb[c][m]) for c in range(len(T.MAG_BULAN))]
                        + [T.ribu(db[c][m]) for c in range(3)] + [T.ribu(p["month"][m]), p["felt_bulan"][m]]
                        for m in range(12)],
                       [24, 14, 14, 14, 14, 18, 21, 15, 17, 23],
                       f"Jumlah gempabumi per bulan berdasarkan magnitudo dan kedalaman, Provinsi {nama} tahun {y} "
                       "(dangkal < 60 km, menengah 60–300 km, dalam > 300 km).",
                       total=["Jumlah"] + [T.ribu(sum(r)) for r in mb] + [T.ribu(sum(r)) for r in db]
                       + [T.ribu(p["n"]), len(p["felt"])], size=8)
            self.gambar(f"bulan_{k}", f"Jumlah gempabumi per bulan berdasarkan magnitudo, Provinsi {nama} tahun {y}.",
                        165)

    def dirasakan(self):
        d, y = self.d, self.d["year"]
        felt = d["felt"]
        self.bab(self.no("dirasakan"), "Gempabumi Dirasakan",
                 f"Laporan gempabumi yang dirasakan masyarakat tahun {y}")
        s = d["felt_strongest"]
        self.angka_kunci([
            (T.ribu(len(felt)), "Gempabumi dirasakan", None),
            (f"{d['felt_mmi_max_romawi']} MMI" if d["felt_mmi_max"] else "–", "Intensitas tertinggi", None),
            (f"M {T.koma(s['mag'])}" if s else "–", "Dirasakan terkuat", f"{s['tanggal']} {y}" if s else None),
            (d["felt_busiest"]["bulan"] if d["felt_busiest"] else "–", "Bulan terbanyak",
             f"{d['felt_busiest']['n']} kejadian" if d["felt_busiest"] else None),
        ])
        if felt:
            mmi = (f", dengan intensitas maksimum skala {d['felt_mmi_max_romawi']} MMI" if d["felt_mmi_max"] else "")
            self.isi(f"Sepanjang tahun {y}, {T.ribu(len(felt))} gempabumi di wilayah buletin dilaporkan dirasakan oleh "
                     f"masyarakat{mmi}. Gempabumi dirasakan terkuat bermagnitudo {T.koma(s['mag'])} terjadi pada "
                     f"{s['tanggal']} {y} pukul {s['time_wit'][11:16].replace(':', '.')} WIT, berlokasi "
                     f"{lokasi_kartu(s['lokasi'])}"
                     + (f", dan dirasakan dengan intensitas {s['dirasakan']}." if s["dirasakan"] else ".")
                     + (f" Gempabumi dirasakan terbanyak terjadi pada bulan {d['felt_busiest']['bulan']} "
                        f"({d['felt_busiest']['n']} kejadian)." if d["felt_busiest"] else "")
                     + (f" Dari {d['felt_total']} gempabumi dirasakan yang tercatat di menu Shakemap tahun ini, "
                        f"{d['felt_total'] - len(felt)} kejadian lainnya berada di luar wilayah buletin."
                        if d["felt_total"] > len(felt) else ""))
        else:
            self.isi(f"Tidak ada gempabumi dirasakan di wilayah buletin pada tahun {y}.")
        self.gambar("peta_felt", f"Peta gempabumi dirasakan tahun {y}; nomor sesuai urutan pada "
                                 f"Bab {self.no('bulanan')}.", 120)
        self.gambar("felt_bulan", f"Jumlah gempabumi dirasakan per bulan tahun {y}.", 150)

    def dalam_angka(self):
        d, y = self.d, self.d["year"]
        self.bab(self.no("angka"), "Gempabumi Dalam Angka", f"Rekapitulasi bulanan dan per wilayah tahun {y}")
        bulan = BULAN[1:]
        self.tabel(["Bulan", "Jumlah gempabumi", "Dirasakan"],
                   [[bulan[i], T.ribu(d["month"][i]), d["felt_bulan"][i]] for i in range(12)],
                   [70, 52, 52], f"Jumlah kejadian gempabumi per bulan tahun {y}.",
                   total=["Jumlah", T.ribu(d["n"]), len(d["felt"])])
        self.gambar("bulan", f"Jumlah gempabumi per bulan tahun {y}; batang jingga menandai bulan teraktif.", 165)
        mb = d["mag_bulan"]
        self.tabel(["Bulan"] + [lab for lab, _lo, _hi in T.MAG_BULAN] + ["Jumlah"],
                   [[bulan[i]] + [T.ribu(mb[k][i]) for k in range(len(T.MAG_BULAN))] + [T.ribu(d["month"][i])]
                    for i in range(12)],
                   [44, 26, 26, 26, 26, 26], f"Jumlah gempabumi per bulan berdasarkan magnitudo tahun {y}.",
                   total=["Jumlah"] + [T.ribu(sum(r)) for r in mb] + [T.ribu(d["n"])])
        self.gambar("mag_bulan", f"Jumlah gempabumi per bulan berdasarkan magnitudo tahun {y}.", 165)
        db = d["depth_bulan"]
        self.tabel(["Bulan", "Dangkal (< 60 km)", "Menengah (60–300 km)", "Dalam (> 300 km)", "Jumlah"],
                   [[bulan[i]] + [T.ribu(db[k][i]) for k in range(3)] + [T.ribu(d["month"][i])] for i in range(12)],
                   [44, 34, 36, 34, 26], f"Jumlah gempabumi per bulan berdasarkan kedalaman tahun {y}.",
                   total=["Jumlah"] + [T.ribu(sum(r)) for r in db] + [T.ribu(d["n"])])
        self.gambar("depth_bulan", f"Jumlah gempabumi per bulan berdasarkan kedalaman tahun {y}.", 165)
        self.tabel(["Wilayah", "Episenter darat", f"Episenter laut (≤ {d['laut_km']} km)", "Jumlah"],
                   [[p["nama"], T.ribu(p["darat"]), T.ribu(p["laut"]), T.ribu(p["total"])] for p in d["provinsi"]],
                   [62, 36, 44, 32], f"Jumlah gempabumi per wilayah tahun {y}. Episenter laut dicatat pada wilayah "
                   f"dengan garis pantai terdekat; Papua Nugini sampai {T.koma(wilayah.PNG_BUJUR_TIMUR)}° BT.",
                   total=["Jumlah", T.ribu(d["darat"]), T.ribu(d["laut"]), T.ribu(d["n"])])

    def bulanan(self):
        from docx.shared import Mm
        d, y = self.d, self.d["year"]
        self.bab(self.no("bulanan"), "Gempabumi Dirasakan per Bulan", "Shakemap dan keterangan setiap kejadian")
        kolom, jarak = 3, 4
        lebar = (LEBAR - jarak * (kolom - 1)) / kolom
        mm = [lebar, jarak, lebar, jarak, lebar]
        for m in range(1, 13):
            rows = [f for f in d["felt"] if f["month"] == m]
            p = self.par("", after=4 if rows else 1, before=10 if m > 1 else 0, keep=True)
            self.run(p, f"{BULAN[m]} {y}".upper(), 12, True, color=PRIMER)
            self.run(p, f"   {len(rows)} gempabumi dirasakan" if rows else "   tidak ada gempabumi dirasakan",
                     8.5, color=MUTED)
            _border(p._p.get_or_add_pPr(), "bottom", GARIS, 6, 3)
            if not rows:
                continue
            for i in range(0, len(rows), kolom):
                grup = rows[i:i + kolom]
                t = self.table(1, len(mm), mm)
                _cell_margin(t, 0, 0, 2.5, 2.5)
                _cant_split(t.rows[0])
                for k, f in enumerate(grup):
                    c = t.cell(0, 2 * k)
                    _shade(c, ZEBRA)
                    gambar = self.figs.get(f"shakemap_{f['no']}")
                    p = self.cell(c, "", before=3, after=2, align="c")
                    if gambar:
                        p.add_run().add_picture(str(self.imgdir / gambar), width=Mm(lebar - 6))
                    else:
                        self.run(p, "Shakemap belum tersedia", 7.5, italic=True, color=MUTED)
                    q = self.cell(c, "", before=2, after=0, first=False)
                    self.run(q, f"No. {f['no']}  ", 8, True, color=AKSEN)
                    self.run(q, f"{f['tanggal']} {y}", 8, True, color=GELAP)
                    self.cell(c, f"{f['time_wit'][11:19].replace(':', '.')} WIT  ·  M {T.koma(f['mag'])}  ·  "
                                 f"{f['depth']} km", 7.5, color=TEKS, before=0, after=0, first=False)
                    self.cell(c, lokasi_kartu(f["lokasi"]), 7.5, color=MUTED, before=0, after=0, first=False)
                    r = self.cell(c, "", before=1, after=4, first=False)
                    self.run(r, "Dirasakan: ", 7.5, True, color=PRIMER)
                    self.run(r, f["dirasakan"] or "–", 7.5, color=TEKS)
                    if not f["is_shakemap"] and gambar:
                        self.cell(c, "(peta lokasi; shakemap belum tersedia)", 6.5, italic=True, color=MUTED,
                                  before=0, after=3, first=False)
                self.par("", 2, after=5)

    def istilah(self):
        self.page_break()
        self.judul_halaman("Daftar Istilah")
        t = self.table(len(teks.ISTILAH), 2, [44, LEBAR - 44])
        _cell_margin(t, 0, 0, 2, 2)
        for r, (_kunci, isi) in enumerate(teks.ISTILAH):
            m = re.match(r"\*\*(.+?):\*\*\s*(.*)", isi)
            istilah, arti = (m.group(1), m.group(2)) if m else ("", isi)
            kiri, kanan = t.rows[r].cells
            _cant_split(t.rows[r])
            for c in (kiri, kanan):
                _cell_borders(c, bottom=(GARIS, 4))
            self.cell(kiri, istilah, 9.5, True, color=PRIMER, before=4, after=4, markup=True)
            arti = arti[:1].upper() + arti[1:]
            self.cell(kanan, arti, 9.5, color=TEKS, before=4, after=4, markup=True)

    # ---------------------------------------------------------------- utama
    def build(self):
        from docx.enum.section import WD_SECTION
        from docx.oxml import OxmlElement
        self.setup()
        self.sampul()
        sec = self.doc.add_section(WD_SECTION.NEW_PAGE)
        pg = sec._sectPr.find(_w("w:pgNumType"))
        if pg is None:
            pg = OxmlElement("w:pgNumType")
            sec._sectPr.append(pg)
        pg.set(_w("w:start"), "1")
        self.header_footer(sec)
        first = self.doc.sections[0]
        first.header.is_linked_to_previous = False
        first.footer.is_linked_to_previous = False
        self.kata_pengantar()
        self.daftar_isi()
        self.geologi()
        self.catatan()
        self.provinsi()
        self.dirasakan()
        self.dalam_angka()
        self.bulanan()
        self.istilah()

    def save(self, path):
        self.build()
        self.doc.save(str(path))


def halaman_bagian(pdf_path, year):
    """Nomor halaman cetak tiap entri Daftar Isi dari teks PDF: halaman 'Hal' = halaman fisik − 1 (sampul).
    Judul dicari berurutan; judul ditulis kapital di badan dokumen dan huruf biasa di Daftar Isi."""
    import subprocess
    proc = subprocess.run(["pdftotext", str(pdf_path), "-"], capture_output=True, text=True, timeout=120)
    pages = [" ".join(pg.split()) for pg in proc.stdout.split("\f")]
    urutan = [("kata", "KATA PENGANTAR"), ("isi", "DAFTAR ISI")]
    for _no, judul, key in GempaDoc.BAB:
        urutan.append((key, judul.format(y=year).upper()))
        if key == "provinsi":
            urutan += [(f"prov_{T.slug(p)}", f"PROVINSI {p.upper()}") for p in wilayah.PROVINSI]
    urutan += [(m, f"{BULAN[m]} {year}".upper()) for m in range(1, 13)]
    urutan += [("istilah", "DAFTAR ISTILAH")]
    out, mulai = {}, 2
    for key, judul in urutan:
        for i in range(mulai, len(pages) + 1):
            if judul in pages[i - 1]:
                out[key] = i - 1
                mulai = i
                break
    return out
