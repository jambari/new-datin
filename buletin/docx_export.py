"""Versi Word (.docx) buletin dengan python-docx: isi dan urutan sama dengan PDF, tata letak mengalir
agar mudah disunting (kotak stat menjadi tabel, pita pembuka menjadi judul berwarna).

Huruf memakai Calibri (judul) dan Cambria (isi) yang tersedia di Microsoft Word; Plus Jakarta Sans /
Source Serif hanya dipakai di PDF karena belum tentu terpasang di komputer penyunting.
"""
import re

from docx import Document
from docx.enum.section import WD_ORIENT  # noqa: F401  (A4 potret)
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

from .pages import (DESAIN_SAMPUL, EMAIL, GLOSARIUM, KEPALA, MMI_TEKS, PERALATAN, PJ_DATA, REDAKSI, SEJARAH,
                    SECTIONS, d1, daftar, n0)

HEAD_FONT = "Calibri"
BODY_FONT = "Cambria"
MUTED = RGBColor(0x5E, 0x6B, 0x7A)


def rgb(hex_color):
    return RGBColor.from_string(hex_color.lstrip("#").upper())


def plain(html_text):
    """Teks bertag sederhana (<em>, &amp;) → teks biasa."""
    return re.sub(r"<[^>]+>", "", html_text).replace("&amp;", "&").replace("&gt;", ">").replace("&lt;", "<")


def shade(cell, hex_color):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color.lstrip("#"))
    tcpr.append(shd)


def field(run, instr):
    """Sisipkan field Word (PAGE, TOC) pada run."""
    for tag, attr in (("w:fldChar", "begin"), ("w:instrText", None), ("w:fldChar", "separate"),
                      ("w:t", None), ("w:fldChar", "end")):
        el = OxmlElement(tag)
        if tag == "w:fldChar":
            el.set(qn("w:fldCharType"), attr)
        elif tag == "w:instrText":
            el.set(qn("xml:space"), "preserve")
            el.text = instr
        else:
            el.text = "1" if instr.strip() == "PAGE" else "Klik kanan › Perbarui Bidang untuk menampilkan daftar isi."
        run._r.append(el)


class Doc:
    def __init__(self, d, figs, pal, imgdir):
        self.d, self.figs, self.pal, self.imgdir = d, figs, pal, imgdir
        self.doc = Document()
        self.figno = 0
        self.tabno = 0
        self._setup()

    # ---------------------------------------------------------------- dasar
    def _setup(self):
        doc = self.doc
        sec = doc.sections[0]
        sec.page_width, sec.page_height = Mm(210), Mm(297)
        sec.top_margin, sec.bottom_margin = Mm(22), Mm(20)
        sec.left_margin, sec.right_margin = Mm(20), Mm(18)
        st = doc.styles
        normal = st["Normal"]
        normal.font.name = BODY_FONT
        normal.font.size = Pt(10)
        normal.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
        normal.paragraph_format.space_after = Pt(5)
        normal.paragraph_format.line_spacing = 1.2
        for name, size in (("Heading 1", 22), ("Heading 2", 14), ("Heading 3", 11), ("Title", 26)):
            s = st[name]
            s.font.name = HEAD_FONT
            s.font.size = Pt(size)
            s.font.bold = True
            s.font.color.rgb = rgb(self.pal["base"])
            rpr = s.element.get_or_add_rPr()
            rfonts = rpr.find(qn("w:rFonts"))
            if rfonts is None:
                rfonts = OxmlElement("w:rFonts")
                rpr.append(rfonts)
            for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
                rfonts.set(qn(a), HEAD_FONT)
            for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                rfonts.attrib.pop(qn(a), None)
            s.paragraph_format.space_before = Pt(10 if name != "Heading 1" else 0)
            s.paragraph_format.space_after = Pt(6)
        hp = sec.header.paragraphs[0]
        r = hp.add_run(f"BULETIN STASIUN GEOFISIKA KELAS I JAYAPURA · EDISI {self.d['label'].upper()}")
        r.font.size, r.font.color.rgb, r.font.name = Pt(7), MUTED, HEAD_FONT
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r = fp.add_run(f"{self.d['site']} · BMKG    ")
        r.font.size, r.font.color.rgb, r.font.name = Pt(7), MUTED, HEAD_FONT
        r = fp.add_run()
        r.font.size, r.font.bold, r.font.name = Pt(9), True, HEAD_FONT
        field(r, " PAGE ")
        # Minta Word memperbarui field (daftar isi, nomor halaman) saat dokumen dibuka.
        upd = OxmlElement("w:updateFields")
        upd.set(qn("w:val"), "true")
        doc.settings.element.append(upd)

    def color(self, sec):
        return self.pal["sections"][sec]

    def page_break(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def kicker(self, text, sec="s0"):
        p = self.doc.add_paragraph()
        r = p.add_run(text.upper())
        r.font.name, r.font.size, r.font.bold = HEAD_FONT, Pt(8), True
        r.font.color.rgb = rgb(self.color(sec))
        p.paragraph_format.space_after = Pt(2)
        return p

    def heading(self, text, level=1, sec=None):
        h = self.doc.add_heading(plain(text), level=level)
        if sec:
            for r in h.runs:
                r.font.color.rgb = rgb(self.color(sec))
        return h

    def para(self, text, size=None, italic=False, color=None, bold_parts=()):
        """Paragraf; teks di antara ** ** ditebalkan."""
        p = self.doc.add_paragraph()
        for i, part in enumerate(re.split(r"\*\*", plain(text))):
            if not part:
                continue
            r = p.add_run(part)
            r.bold = i % 2 == 1
            r.italic = italic
            if size:
                r.font.size = Pt(size)
            if color:
                r.font.color.rgb = color
        return p

    def lead(self, text):
        return self.para(text, size=12)

    def note(self, text):
        p = self.para(text, size=8, color=MUTED)
        for r in p.runs:
            r.font.name = HEAD_FONT
        return p

    def figure(self, key, caption, width_mm=170):
        name = self.figs.get(key)
        if not name:
            self.note(f"[Gambar tidak tersedia: {caption}]")
            return
        try:
            self.doc.add_picture(str(self.imgdir / name), width=Mm(width_mm))
        except Exception:                         # noqa: BLE001 — gambar rusak tidak menggagalkan dokumen
            self.note(f"[Gambar tidak bisa dimuat: {caption}]")
            return
        self.doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        self.figno += 1
        self.caption(f"Gambar {self.figno}", caption)

    def caption(self, label, text):
        p = self.doc.add_paragraph()
        r = p.add_run(label + ". ")
        r.bold, r.font.size, r.font.name = True, Pt(8), HEAD_FONT
        r = p.add_run(plain(text))
        r.font.size, r.font.name, r.font.color.rgb = Pt(8), HEAD_FONT, MUTED
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def stats(self, sec, tiles):
        """Kotak stat → tabel 1 baris; sel pertama berwarna aksen bagian."""
        t = self.doc.add_table(rows=1, cols=len(tiles))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, (v, label, unit) in enumerate(tiles):
            cell = t.rows[0].cells[i]
            shade(cell, self.color(sec) if i == 0 else self.pal["tint"])
            p = cell.paragraphs[0]
            r = p.add_run(v)
            r.bold, r.font.size, r.font.name = True, Pt(16), HEAD_FONT
            r.font.color.rgb = RGBColor(255, 255, 255) if i == 0 else rgb(self.pal["base"])
            if unit:
                r = p.add_run(" " + unit)
                r.bold, r.font.size, r.font.name = True, Pt(8), HEAD_FONT
                r.font.color.rgb = RGBColor(255, 255, 255) if i == 0 else MUTED
            p2 = cell.add_paragraph()
            r = p2.add_run(plain(label))
            r.font.size, r.font.name = Pt(7.5), HEAD_FONT
            r.font.color.rgb = RGBColor(255, 255, 255) if i == 0 else MUTED
        self.doc.add_paragraph()

    def table(self, header, rows, widths=None, size=8):
        t = self.doc.add_table(rows=1, cols=len(header))
        t.style = "Table Grid"
        for i, h in enumerate(header):
            c = t.rows[0].cells[i]
            shade(c, self.pal["base"])
            r = c.paragraphs[0].add_run(h)
            r.bold, r.font.size, r.font.name = True, Pt(size - 0.5), HEAD_FONT
            r.font.color.rgb = RGBColor(255, 255, 255)
        for row in rows:
            cells = t.add_row().cells
            for i, v in enumerate(row):
                r = cells[i].paragraphs[0].add_run(str(v))
                r.font.size, r.font.name = Pt(size), HEAD_FONT
        if widths:
            for row in t.rows:
                for i, w in enumerate(widths):
                    row.cells[i].width = Mm(w)
        return t

    # ---------------------------------------------------------------- isi
    def pengantar(self):
        d = self.d
        self.kicker("Pengantar")
        self.heading("Kata Pengantar")
        self.lead(f"Puji syukur kehadirat Tuhan Yang Maha Esa atas selesainya penyusunan Buletin Bulanan Stasiun "
                  f"Geofisika Kelas I Jayapura periode {d['label']}.")
        self.para("Buletin bulanan ini disusun untuk mewadahi seluruh kegiatan operasional Stasiun Geofisika Kelas I "
                  "Jayapura. Isinya memuat hasil pengamatan, pengolahan, dan analisis data geofisika serta klimatologi "
                  "yang diperoleh dari peralatan yang terpasang dan dioperasikan di Stasiun Geofisika Kelas I Jayapura.")
        self.para("Ucapan terima kasih kami sampaikan kepada seluruh pegawai Stasiun Geofisika Kelas I Jayapura, "
                  "khususnya yang telah membantu dalam persiapan penyusunan buletin ini. Kami menyadari buletin ini "
                  "masih jauh dari sempurna. Oleh karena itu, saran dan kritik sangat kami harapkan untuk perbaikan "
                  "edisi selanjutnya. Besar harapan kami buletin ini dapat bermanfaat bagi para pembaca.")
        self.para(f"Jayapura, {d['terbit']}\nKepala Stasiun\n\n\n**{KEPALA}**")
        self.heading("Dewan Redaksi", 2)
        rows = [("Pelindung", KEPALA)] + REDAKSI + [(f"Penanggung Jawab Data {k}", v) for k, v, _s in PJ_DATA] + \
            [("Desain Sampul", DESAIN_SAMPUL)]
        self.table(["Jabatan", "Nama"], rows, widths=[60, 110], size=8.5)
        self.note(f"Stasiun Geofisika Kelas I Jayapura · Jl. Drs. Krisna Sunarya No. 26, Angkasapura, Jayapura "
                  f"99113 · {d['site']} · {EMAIL}")
        self.page_break()
        self.kicker(f"Edisi {d['label']}")
        self.doc.add_paragraph("Daftar Isi", style="Title")      # bukan Heading 1: tidak masuk daftar isi
        field(self.doc.add_paragraph().add_run(), ' TOC \\o "1-1" \\h \\z \\u ')
        self.page_break()

    def ringkasan(self):
        d, g, h, m, p = self.d, self.d["gempa"], self.d["hujan"], self.d["magnet"], self.d["petir"]
        bln = d["bulan"]
        self.kicker(f"Sekilas {d['label']}")
        self.heading("Ringkasan Bulan Ini")
        storms = m["storms"]
        mag = (f"aktivitas magnet bumi umumnya tenang kecuali pada {daftar(s['day'] for s in storms)} {bln}"
               if storms else "aktivitas magnet bumi tenang sepanjang bulan")
        self.lead(f"Sepanjang {d['label']} tercatat {n0(g['n'])} gempabumi di Papua dan sekitarnya, sementara {mag}."
                  + (f" Curah hujan tertinggi {d1(h['max'])} mm tercatat pada {h['max_day']} {bln}." if h["max"] else ""))
        self.heading("02 Gempabumi", 3, "s2")
        self.stats("s2", [(n0(g["n"]), "gempabumi tercatat", ""), (d1(g["mag_max"]), "magnitudo terbesar", "M"),
                          (str(len(g["felt"])), "gempabumi dirasakan", ""),
                          (str(g["shallow_pct"]), "gempabumi dangkal (< 60 km)", "%")])
        self.heading("03 Curah Hujan", 3, "s3")
        self.stats("s3", [(d1(h["max"]), f"hujan harian tertinggi, {h['max_day']} {bln}" if h["max"] else "tertinggi", "mm"),
                          (str(h["wet_days"]), f"hari hujan dari {h['n_data']} hari data", ""),
                          (str(h["heavy_days"]), "hari lebat–sangat lebat", ""),
                          (d1(h["dry_pct"]), "hari tanpa hujan", "%")])
        self.heading("04 Magnet Bumi", 3, "s4")
        self.stats("s4", [(d1(m["a_max"]), f"A-indeks tertinggi, {m['a_max_day']} {bln}" if m["a_max"] is not None else "A-indeks tertinggi", ""),
                          (str(len(storms)), "hari badai magnet (A ≥ 30)", ""),
                          (str(m["quiet_days"]), "hari tenang", ""),
                          (str(m["k_max"] if m["k_max"] is not None else "–"), "K-indeks tertinggi", "")])
        self.heading("05 Listrik Udara", 3, "s5")
        self.stats("s5", [(n0(p["total"]), "sambaran petir", ""), (n0(p["pos"]), "sambaran CG+", ""),
                          (n0(p["neg"]), "sambaran CG−", ""),
                          (n0(p["peak"]["total"]) if p["peak"] else "0",
                           f"hari puncak, {p['peak']['day']} {bln}" if p["peak"] else "hari puncak", "")])
        if d["kegiatan"]:
            self.heading("06 Kegiatan", 3, "s6")
            for k in d["kegiatan"]:
                self.para(f"**{k['tanggal']}** · {k['title']}", size=9)
        self.page_break()

    def section_title(self, sec, title, sub):
        no, name = SECTIONS[sec]
        self.kicker(f"{no} · {name}", sec)
        self.heading(title, 1, sec)
        self.note(sub)

    def profil(self):
        self.section_title("s1", "Profil Stasiun", "Stasiun Geofisika Kelas I Jayapura · Kode JAY")
        self.lead("Stasiun Geofisika Kelas I Jayapura merupakan salah satu dari dua stasiun geofisika di Papua dan "
                  "merupakan Unit Pelaksana Teknis (UPT) yang bertanggung jawab langsung kepada Kepala Badan "
                  "Meteorologi, Klimatologi, dan Geofisika.")
        self.para("Stasiun terletak di Jl. Drs. Krisna Sunarya No. 26, Kelurahan Angkasapura, Distrik Jayapura Utara, "
                  "Provinsi Papua. Titik dasar stasiun berada pada 02°30'52,59375\" LS dan 140°42'15,52086\" BT dengan "
                  "elevasi 444,97 meter dan gravitasi 978.105,39 mGal.")
        self.para("**Tugas:** melakukan pengamatan, pengumpulan dan penyebaran data, analisis dan pengolahan, serta "
                  "pelayanan jasa geofisika (SK Kepala BMKG Nomor 08 Tahun 2019 dan Nomor 11 Tahun 2014).")
        self.table(["Identitas", ""], [("Kode", "JAY"), ("Alamat", "Jl. Drs. Krisna Sunarya No. 26, Angkasapura, "
                                                                   "Jayapura 99113"), ("E-mail", EMAIL),
                                         ("Situs", self.d["site"]), ("Koordinat", "02°30'52,59\" LS, 140°42'15,52\" BT"),
                                         ("Ketinggian", "444,97 mdpl"), ("Batuan dasar", "Tuf"),
                                         ("STS-1 (JAMSTEC)", "1998 · very broadband, 3 komponen"),
                                         ("Trillium (CTBTO)", "2009 · broadband")], widths=[45, 125])
        self.heading("Sejarah", 2, "s1")
        for y, t in SEJARAH:
            self.para(f"**{y}** — {t}", size=9)
        self.heading("Peralatan Pengamatan", 2, "s1")
        for title, key in (("Magnet Bumi", "magnet"), ("Listrik Udara", "petir"), ("Tanda Waktu", "waktu"),
                           ("Hujan & Kualitas Udara", "hujan")):
            self.para(f"**{title}.** {PERALATAN[key]}", size=9)
        self.page_break()

    def gempa(self):
        d, g = self.d, self.d["gempa"]
        lab = d["label"]
        felt = g["felt"]
        self.section_title("s2", "Gempabumi", f"Aktivitas kegempaan Papua dan sekitarnya · {lab}")
        self.stats("s2", [(n0(g["n"]), "gempabumi tercatat", ""),
                          (f"{d1(g['mag_min'])}–{d1(g['mag_max'])}" if g["n"] else "–", "rentang magnitudo", "M"),
                          (str(len(felt)), "gempabumi dirasakan", ""),
                          (g["felt_mmi_max_romawi"] or "–", "intensitas maksimum", "MMI")])
        self.lead(f"Data dan informasi gempabumi diperoleh dari hasil analisis SeisComP di Stasiun Geofisika Kelas I "
                  f"Jayapura (Repositori Angkasa). Selama {lab} tercatat **{n0(g['n'])} gempabumi** di Papua dan "
                  f"sekitarnya" + (f"; **{len(felt)} di antaranya dirasakan** oleh masyarakat." if felt else "."))
        self.figure("peta_seismisitas", f"Peta sebaran episenter gempabumi Papua dan sekitarnya, {lab} (peta dasar "
                                        f"OpenStreetMap)." if self.figs.get("peta_seismisitas_cadangan") else
                    f"Peta seismisitas Papua dan sekitarnya, {lab}. Bintang merah: gempabumi dirasakan.")
        md, dd = g["mag_dist"], g["depth_dist"]
        big = g["biggest"]
        self.heading("Sebaran magnitudo dan kedalaman", 2, "s2")
        self.para(f"Dari {n0(g['n'])} gempabumi, **{md[0][1]}** kejadian bermagnitudo kurang dari 3,0, **{md[1][1]}** "
                  f"kejadian bermagnitudo 3,0–5,0, dan **{md[2][1]}** kejadian bermagnitudo 5,0 atau lebih. Gempabumi "
                  f"terkecil bermagnitudo M {d1(g['mag_min'])}."
                  + (f" Gempabumi terbesar bermagnitudo **M {d1(big['mag'])}** di {big['location']} pada kedalaman "
                     f"{big['depth']} km." if big else ""))
        self.para(f"Berdasarkan kedalaman, **{dd[0][1]}** kejadian ({g['shallow_pct']}%) merupakan gempabumi dangkal "
                  f"(< 60 km), **{dd[1][1]}** kejadian gempabumi menengah (60–300 km), dan **{dd[2][1]}** kejadian "
                  f"gempabumi dalam (> 300 km).")
        self.figure("gempa_mag", "Distribusi gempabumi berdasarkan magnitudo.", 110)
        self.figure("gempa_depth", "Distribusi gempabumi berdasarkan kedalaman.", 110)
        self.heading("Gempabumi dirasakan", 2, "s2")
        if not felt:
            self.para(f"Selama {lab} tidak ada laporan gempabumi yang dirasakan masyarakat di wilayah Papua.")
        else:
            st = g["felt_strongest"]
            self.para(f"Intensitas tertinggi mencapai **{g['felt_mmi_max_romawi']} MMI**. "
                      f"{MMI_TEKS.get(g['felt_mmi_max'], '')} Gempabumi terkuat yang dirasakan adalah "
                      f"**M {d1(st['mag'])}** pada {st['tanggal']}, {st['lokasi']}, kedalaman {st['depth']} km, "
                      f"dirasakan {st['dirasakan']}.")
            self.tabno += 1
            self.caption(f"Tabel {self.tabno}", f"Gempabumi dirasakan, {lab}")
            self.table(["No", "Waktu (WIT)", "Lintang", "Bujur", "Mag", "Kedl. (km)", "Lokasi episenter",
                        "Dirasakan (MMI)"],
                       [(i + 1, f"{f['tanggal']} {f['time_wit'][11:16]}", d1(f["lat"], 2), d1(f["lon"], 2),
                         d1(f["mag"]), f["depth"], f["lokasi"], f["dirasakan"]) for i, f in enumerate(felt)],
                       widths=[8, 24, 14, 14, 10, 12, 45, 43], size=7.5)
            self.doc.add_paragraph()
            for i, f in enumerate(felt):
                self.figure(f"shakemap_{i}", f"{'Shakemap' if f['is_shakemap'] else 'Peta lokasi'} gempabumi "
                                             f"{f['tanggal']} {d['year']}, M {d1(f['mag'])}, {f['lokasi']}.", 120)
        self.page_break()

    def hujan(self):
        d, h = self.d, self.d["hujan"]
        bln, lab = d["bulan"], d["label"]
        self.section_title("s3", "Curah Hujan", f"Catatan curah hujan Stasiun Geofisika Jayapura · {lab}")
        self.stats("s3", [(d1(h["max"]), f"tertinggi, {h['max_day']} {bln}" if h["max"] else "tertinggi", "mm"),
                          (str(h["wet_days"]), "hari hujan (Obs > 0 mm)", ""), (str(h["dry_days"]), "hari tanpa hujan", ""),
                          (d1(h["total"]), "total sebulan", "mm")])
        self.para(f"Curah hujan {lab} di Stasiun Geofisika Jayapura diukur dengan penakar hujan observasi setiap pukul "
                  f"07.00 WIT. Terdapat **{h['wet_days']} hari hujan** dari {h['n_data']} hari data dengan total "
                  f"{d1(h['total'])} mm; hari dengan nilai 0 mm tidak dihitung sebagai hari hujan."
                  + (f" Curah hujan harian tertinggi tercatat {d1(h['max'])} mm pada {h['max_day']} {bln}." if h["max"] else "")
                  + (f" Data tidak tersedia pada tanggal {daftar(h['missing'])}." if h["missing"] else ""))
        self.figure("hujan_harian", f"Curah hujan harian (mm), {lab}.")
        self.figure("hujan_kategori", f"Persentase hari berdasarkan kategori hujan, {lab}.", 110)
        if h["kategori"]:
            self.para("Berdasarkan kategori intensitas: " + ", ".join(f"{k.lower()} {d1(p)}%" for k, _n, p in h["kategori"]) + ".")
        self.page_break()

    def magnet(self):
        d, m = self.d, self.d["magnet"]
        bln, lab = d["bulan"], d["label"]
        self.section_title("s4", "Magnet Bumi", f"Indeks K dan A · Observatorium Magnet Bumi Jayapura · {lab}")
        self.stats("s4", [(d1(m["a_max"], 2), f"A-indeks tertinggi, {m['a_max_day']} {bln}" if m["a_max"] is not None else "A-indeks tertinggi", ""),
                          (str(len(m["storms"])), "hari badai magnet (A ≥ 30)", ""),
                          (str(m["quiet_days"]), "hari tenang", ""),
                          (str(m["k_max"] if m["k_max"] is not None else "–"), "K-indeks maksimum", "")])
        storms = m["storms"]
        kond = (f"Sepanjang {lab} aktivitas magnet bumi umumnya tenang, dengan " + "; ".join(
            f"{s['kriteria'].lower()} pada {s['day']} {bln} (A = {d1(s['a'], 2)})" for s in storms) + "."
                if storms else f"Sepanjang {lab} aktivitas magnet bumi tenang; tidak ada hari dengan A-indeks 30 atau lebih.")
        self.para("Stasiun Geofisika Jayapura mengamati kemagnetan bumi, indikator cuaca antariksa, selama 24 jam sejak "
                  "2010. Kondisi cuaca antariksa digambarkan oleh dua parameter, yaitu **K-indeks** dan **A-indeks**. "
                  + kond + (f" Data tidak tersedia pada tanggal {daftar(m['missing'])}." if m["missing"] else ""))
        self.figure("a_index", f"A-indeks harian {lab}. Garis putus-putus: ambang badai kecil (30) dan badai menengah (50).")
        self.figure("k_index", f"K-indeks per 3 jam, {lab} (UTC).")
        self.tabno += 1
        self.caption(f"Tabel {self.tabno}", "K-indeks per 3 jam (kolom = jam awal UTC) dan A-indeks harian")
        self.table(["Tgl", "00", "03", "06", "09", "12", "15", "18", "21", "A", "Kriteria"],
                   [[x["day"]] + [("–" if k is None else k) for k in x["k"]]
                    + [d1(x["a"], 2) if x["a"] is not None else "–", x["kriteria"]] for x in m["days"]],
                   widths=[9] + [9] * 8 + [14, 30], size=7.5)
        self.note("K-indeks: indeks lokal kuasi-logaritmik aktivitas magnet bumi per 3 jam. A-indeks = Σa / 8 (a = "
                  "konversi linier K: 0, 3, 7, 15, 27, 48, 80, 140, 240, 400). Kriteria: 0–30 tenang, 30–50 badai "
                  "kecil, 50–100 badai menengah, > 100 badai besar.")
        self.page_break()

    def petir(self):
        d, p = self.d, self.d["petir"]
        bln, lab = d["bulan"], d["label"]
        self.section_title("s5", "Listrik Udara", f"Sambaran petir wilayah Kota Jayapura · {lab}")
        self.stats("s5", [(n0(p["total"]), "sambaran petir", ""), (n0(p["pos"]), "sambaran CG+", ""),
                          (n0(p["neg"]), "sambaran CG−", ""), (str(p["active_days"]), "hari dengan sambaran", "")])
        pk = p["peak"]
        self.para(f"Stasiun Geofisika Jayapura mengamati listrik udara (petir) setiap hari sejak 2008. Selama {lab}, "
                  f"Lightning Detector mencatat **{n0(p['total'])} sambaran** di wilayah Kota Jayapura dan sekitarnya, "
                  f"terdiri dari {n0(p['pos'])} sambaran CG+ dan {n0(p['neg'])} sambaran CG−."
                  + (f" Sambaran terbanyak terjadi pada {pk['day']} {bln} dengan {n0(pk['pos'])} CG+ dan "
                     f"{n0(pk['neg'])} CG−." if pk else ""))
        self.figure("petir_harian", f"Jumlah sambaran petir CG− dan CG+ per hari, {lab} (WIT).")
        if self.figs.get("peta_petir"):
            self.figure("peta_petir", f"Peta kerapatan sambaran petir wilayah Kota Jayapura, {lab}.", 160)
        self.page_break()

    def kegiatan(self):
        d = self.d
        self.section_title("s6", "Kegiatan", d["label"])
        if not d["kegiatan"]:
            self.para(f"Belum ada berita kegiatan yang diterbitkan untuk {d['label']}.")
        for i, k in enumerate(d["kegiatan"]):
            self.kicker(f"Kegiatan · {k['tanggal']} {d['year']}", "s6")
            self.heading(k["title"], 2)
            if k["excerpt"]:
                self.lead(k["excerpt"])
            for kind, teks in k["blocks"]:
                if teks == k["excerpt"]:
                    continue
                if kind == "h":
                    self.heading(teks, 3, "s6")
                else:
                    self.para(("• " if kind == "li" else "") + teks.replace("**", ""))
            for j, (_p, cap) in enumerate(k["images"]):
                self.figure(f"berita_{i}_{j}", cap or k["title"], 140)
            self.note(f"Berita lengkap: {k['url']}")
        self.page_break()

    def istilah(self):
        self.kicker("Referensi", "s7")
        self.heading("Daftar Istilah")
        for g, sec, items in GLOSARIUM:
            self.heading(g, 3, sec)
            for t, dd in items:
                self.para(f"**{t}.** {dd}", size=9)
        self.page_break()

    def sesar(self):
        if not self.figs.get("peta_sesar"):
            return
        self.kicker("Lampiran · Sesar Aktif", "s7")
        self.heading("Peta Sesar Aktif Wilayah Papua")
        self.para("Sesar aktif di Papua, Papua Pegunungan, Papua Selatan, Papua Tengah, Papua Barat, dan Papua Barat "
                  "Daya. Nomor pada peta merujuk ke tabel segmen di bawah. Garis abu-abu adalah sesar di luar wilayah "
                  "Papua.", size=9)
        self.figure("peta_sesar", "Peta sesar aktif wilayah Papua. Data sesar: PuSGeN 2024, Peta Sumber dan Bahaya "
                                  "Gempa Indonesia Tahun 2024; digambar ulang oleh Stasiun Geofisika Kelas I Jayapura.")
        rows = self.d.get("sesar") or []
        if rows:
            self.tabno += 1
            self.caption(f"Tabel {self.tabno}", "Segmen sesar aktif wilayah Papua (PuSGeN 2024)")
            self.table(["No", "Sesar", "Segmen", "Tipe", "Mmax", "Slip rate (mm/th)", "Panjang (km)"],
                       [[r[0], r[1], r[2], r[3], d1(r[4]) if r[4] is not None else "–",
                         d1(r[5]) if r[5] is not None else "–", d1(r[6], 0) if r[6] is not None else "–"] for r in rows],
                       widths=[9, 36, 48, 22, 13, 20, 20], size=7.5)
        self.page_break()

    def lampiran(self):
        lp = self.d["lampiran"]
        self.kicker(f"Lampiran · Prakiraan {lp['label']}", "s7")
        self.heading("Waktu Terbit dan Terbenam Matahari & Bulan")
        self.note(f"Kota-kota di Papua dan Papua Barat. Waktu dalam WIT. Data lengkap juga tersedia di {self.d['site']}.")
        if not lp["cities"]:
            self.para(f"Data terbit dan terbenam {lp['label']} belum tersedia.")
        for i, c in enumerate(lp["cities"]):
            self.heading(f"{i + 1:02d}. {c['city']}", 3, "s7")
            self.table(["Tgl", "Matahari terbit", "Matahari terbenam", "Bulan terbit", "Bulan terbenam", "Fase bulan"],
                       c["rows"], widths=[12, 28, 28, 28, 28, 40], size=7.5)

    def build(self, path):
        self.pengantar()
        self.ringkasan()
        self.profil()
        self.gempa()
        self.hujan()
        self.magnet()
        self.petir()
        self.kegiatan()
        self.istilah()
        self.sesar()
        self.lampiran()
        part = path.with_suffix(".part.docx")
        self.doc.save(part)
        part.replace(path)


def build_docx(d, figs, pal, imgdir, path):
    Doc(d, figs, pal, imgdir).build(path)
