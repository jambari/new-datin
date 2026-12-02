"""Halaman isi buletin (HTML) mengikuti template v2 (/home/sysop/buletin/template, DESIGN-SPEC.md).

`render_pages(data, figs, palette, asset)` → (daftar <section> halaman, nomor halaman per bagian).
Teks dari database selalu di-escape (`e()`); narasi disusun dari angka bulan itu.
Halaman A4 berukuran tetap, jadi isi yang panjangnya berubah-ubah dipecah di sini:
tabel gempabumi dirasakan ≤ 10 baris/halaman, shakemap 4/halaman, satu kegiatan (berita) per
halaman, lampiran 2 kota/halaman.
"""
from django.utils.html import escape

SECTIONS = {
    "s0": ("", "Pengantar"), "s1": ("01", "Profil & Sejarah"), "s2": ("02", "Gempabumi"),
    "s3": ("03", "Curah Hujan"), "s4": ("04", "Magnet Bumi"), "s5": ("05", "Listrik Udara"),
    "s6": ("06", "Kegiatan"), "s7": ("—", "Lampiran"),
}
TAB_ORDER = ["s1", "s2", "s3", "s4", "s5", "s6", "s7"]

# ---- Identitas tetap (ubah di sini bila susunan redaksi berganti) --------------------------
KEPALA = "Herlambang Hudha, S.Si, M.Si"
REDAKSI = [("Penanggung Jawab", "Jambari, S.Tr, M.Si"),
           ("Ketua Pelaksana", "Berlian Yonanda Andrianto, S.Tr.Geof, M.Si"),
           ("Editor", "Lidya Natalia Hutapea, S.Si")]
PJ_DATA = [("Gempabumi", "Jambari, S.Tr, M.Si", "s2"), ("Klimatologi", "Lidya Natalia Hutapea, S.Si", "s3"),
           ("Magnet Bumi", "Berlian Yonanda Andrianto, M.Si", "s4"),
           ("Kelistrikan Udara", "Alif Muhammad Annabal, S.Tr.Inst", "s5"),
           ("Tanda Waktu", "Rivaldo M. Sihombing, S.Tr.Inst", "s6")]
DESAIN_SAMPUL = "Lidya Natalia Hutapea, S.Si"
EMAIL = "stageof.jayapura@bmkg.go.id"
ALAMAT = "Jl. Drs. Krisna Sunarya No. 26, Angkasapura<br>Jayapura 99113"

FELT_PER_PAGE = 10
SHAKEMAP_PER_PAGE = 4
CITIES_PER_PAGE = 2
BERITA_CHARS = 1450          # batas teks kegiatan per halaman (A4 tetap); sisanya ditautkan ke berita
BERITA_CHARS_WIDE = 2900     # tanpa foto: teks dua kolom


def e(text):
    return escape(text if text is not None else "")


def n0(v):
    return "–" if v is None else f"{int(v):,}".replace(",", ".")


def d1(v, digits=1):
    if v is None:
        return "–"
    s = f"{v:,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return s[:-(digits + 1)] if s.endswith("," + "0" * digits) else s


def daftar(items):
    """['a','b','c'] → 'a, b, dan c'."""
    items = [str(i) for i in items]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + (" dan " if len(items) == 2 else ", dan ") + items[-1]


class Book:
    def __init__(self, data, figs, pal, asset):
        self.d, self.figs, self.pal, self.asset = data, figs, pal, asset
        self.pages, self.first_page, self.figno, self.tabno = [], {}, 0, 0
        self.edisi = f"Edisi {data['label']}"

    # ---------------------------------------------------------------- komponen
    def color(self, sec):
        return self.pal["sections"][sec]

    def img(self, name, style="", cls=""):
        return f'<img src="{self.asset(name)}" class="{cls}" style="{style}" alt="">'

    def static(self, name, style="", cls=""):
        return f'<img src="{self.asset(name, static=True)}" class="{cls}" style="{style}" alt="">'

    def fig(self, cap, inner):
        self.figno += 1
        return f'<figure>{inner}<figcaption><b>Gambar {self.figno}</b>{cap}</figcaption></figure>'

    def figimg(self, key, cap, style="", cls=""):
        if not self.figs.get(key):
            return f'<div class="missing">Gambar tidak tersedia: {e(cap)}</div>'
        return self.fig(cap, self.img(self.figs[key], style, cls))

    def page(self, sec, inner, opener=False):
        no = len(self.pages) + 2                      # hal. 1 = sampul (Canva)
        self.first_page.setdefault(sec, no)
        side = "even" if no % 2 == 0 else "odd"
        secno, secname = SECTIONS[sec]
        cls = f"page {side} sec{sec[1]}" + (" opener" if opener else "")
        tab_i = TAB_ORDER.index(sec) if sec in TAB_ORDER else None
        logo = self.asset("logo-bmkg.png", static=True)
        rh = (f'<div class="rh"><img src="{logo}" alt=""><span class="pub"><b>Buletin Stasiun Geofisika Kelas I '
              f'Jayapura</b> · {self.edisi}</span><span class="sec">{f"<i>{secno}</i>" if secno else ""}'
              f'{secname}</span></div>')
        rf = (f'<div class="rf"><span class="no">{no:02d}</span><span class="mid"><span class="url">'
              f'{e(self.d["site"])}</span> · BMKG</span></div>')
        tab = "" if tab_i is None else \
            f'<div class="tab" style="top:{34 + tab_i * 27}mm"><span>{secno if secno != "—" else "L"}</span></div>'
        self.pages.append(f'<section class="{cls}">{rh}{tab}{inner}{rf}</section>')
        return no

    def opener_band(self, sec, title, sub, photo=None):
        secno, secname = SECTIONS[sec]
        pic = self.static(photo) if photo else f'<div class="bignum">{secno}</div>'
        return (f'<div class="opener-band{"" if photo else " plain"}">{pic}</div><div class="opener-title">'
                f'<div class="secno"><span>{secno}</span>{secname.upper()}</div><h1>{title}</h1>'
                f'<div class="sub">{sub}</div></div>')

    @staticmethod
    def stat(v, label, unit="", hl=False):
        u = f"<small>{unit}</small>" if unit else ""
        return f'<div class="stat{" hl" if hl else ""}"><div class="v">{v}{u}</div><div class="l">{label}</div></div>'

    # ---------------------------------------------------------------- halaman
    def pengantar(self):
        d = self.d
        redaksi = "".join(
            f'<div style="margin-bottom:3.4mm"><div class="lbl">{k}</div><div class="nm">{e(v)}</div></div>'
            for k, v in REDAKSI)
        pj = "".join(
            f'<div style="margin-bottom:3mm"><div class="lbl" style="color:{self.color(c)};font-weight:700">{k}</div>'
            f'<div class="nm">{e(v)}</div></div>' for k, v, c in PJ_DATA)
        self.page("s0", f'''<div class="body"><div class="row" style="height:100%">
  <div style="flex:1.65">
    <div class="kicker">Pengantar</div>
    <h1 style="margin:2mm 0 7mm">Kata Pengantar</h1>
    <p class="lead">Puji syukur kehadirat Tuhan Yang Maha Esa atas selesainya penyusunan Buletin Bulanan Stasiun Geofisika Kelas I Jayapura periode {d["label"]}.</p>
    <p>Buletin bulanan ini disusun untuk mewadahi seluruh kegiatan operasional Stasiun Geofisika Kelas I Jayapura. Isinya memuat hasil pengamatan, pengolahan, dan analisis data geofisika serta klimatologi yang diperoleh dari peralatan yang terpasang dan dioperasikan di Stasiun Geofisika Kelas I Jayapura.</p>
    <p>Ucapan terima kasih kami sampaikan kepada seluruh pegawai Stasiun Geofisika Kelas I Jayapura, khususnya yang telah membantu dalam persiapan penyusunan buletin ini. Kami menyadari buletin ini masih jauh dari sempurna. Oleh karena itu, saran dan kritik sangat kami harapkan untuk perbaikan edisi selanjutnya. Besar harapan kami buletin ini dapat bermanfaat bagi para pembaca.</p>
    <div class="sp4"></div>
    <div class="sans small muted">Jayapura, {d["terbit"]}<br>Kepala Stasiun</div>
    <div style="height:18mm"></div>
    <div class="sans" style="font-weight:700;color:var(--navy);font-size:10pt">{e(KEPALA)}</div>
  </div>
  <aside class="redaksi sans">
    <h3 style="color:var(--navy)">Dewan Redaksi</h3>
    <div style="margin-bottom:3.4mm"><div class="lbl">Pelindung</div><div class="nm">{e(KEPALA)}</div><div class="muted" style="font-size:7pt">Kepala Stasiun Geofisika Kelas I Jayapura</div></div>
    {redaksi}
    <div class="rule"></div>
    <h3 style="color:var(--navy)">Penanggung Jawab Data</h3>
    {pj}
    <div class="rule"></div>
    <div class="lbl">Desain Sampul</div><div class="nm">{e(DESAIN_SAMPUL)}</div>
    <div class="sp3"></div>
    <div style="font-size:7pt;line-height:1.55;color:var(--muted)">Stasiun Geofisika Kelas I Jayapura<br>{ALAMAT}<br><b style="color:var(--navy)">{e(d["site"])}</b><br>{EMAIL}</div>
  </aside>
</div></div>''')

    def daftar_isi(self, toc_pages):
        d, g = self.d, self.d["gempa"]
        keg = d["kegiatan"]
        toc = [
            ("s1", "Profil & Sejarah", "Identitas stasiun, tugas dan fungsi, perjalanan sejak 1972"),
            ("s2", "Gempabumi", f"{n0(g['n'])} kejadian, {len(g['felt'])} gempabumi dirasakan"
                                + (", peta guncangan" if g["felt"] else "")),
            ("s3", "Curah Hujan", "Hujan harian dan sebaran kategori intensitas"),
            ("s4", "Magnet Bumi", "Indeks K dan A harian"),
            ("s5", "Listrik Udara", f"{n0(d['petir']['total'])} sambaran petir"
                                    + (" dan peta kerapatan" if self.figs.get("peta_petir") else "")),
            ("s6", "Kegiatan", " · ".join(e(k["title"]) for k in keg[:2]) + (" · …" if len(keg) > 2 else "")
             if keg else "Tidak ada kegiatan yang dipublikasikan bulan ini"),
            ("s7", "Daftar Istilah & Lampiran", "Glosarium · "
             + ("Peta sesar aktif wilayah Papua · " if self.figs.get("peta_sesar") else "")
             + f"Terbit-terbenam Matahari dan Bulan, {d['lampiran']['label']}"),
        ]
        rows = "".join(
            f'<a style="--c:{self.color(s)}"><span class="n">{SECTIONS[s][0] if SECTIONS[s][0] != "—" else "L"}'
            f'</span><span><div class="t">{t}</div><div class="d">{desc}</div></span>'
            f'<span class="p">{toc_pages.get(s, 0):02d}</span></a>' for s, t, desc in toc)
        self.page("s0", f'''<div class="body">
  <div class="kicker" style="color:var(--navy)">{self.edisi}</div>
  <h1 style="margin:2mm 0 9mm">Daftar Isi</h1>
  <div class="toc">
    <a><span></span><span class="t" style="font-size:10pt;color:var(--muted)">Kata Pengantar &amp; Dewan Redaksi</span><span class="p" style="color:var(--muted)">02</span></a>
    <a><span></span><span class="t" style="font-size:10pt;color:var(--muted)">Ringkasan Bulan Ini</span><span class="p" style="color:var(--muted)">04</span></a>
    {rows}
  </div>
  <div class="sp4"></div>
  <div class="note" style="max-width:120mm">Warna tiap bagian dipakai secara konsisten pada tab tepi halaman, judul, dan grafik. Skema warna edisi ini: <b>{e(self.pal["name"])}</b>.</div>
</div>''')

    def ringkasan(self, toc_pages):
        d, g, h, m, p = self.d, self.d["gempa"], self.d["hujan"], self.d["magnet"], self.d["petir"]
        bln = d["bulan"]

        def block(sec, title, tiles):
            return (f'<div style="--acc:{self.color(sec)};margin-bottom:6mm"><div class="sumhead"><span class="badge acc">'
                    f'{SECTIONS[sec][0]}</span><h4 style="margin:0">{title}</h4><span class="note" style="margin-left:auto">'
                    f'hal. {toc_pages.get(sec, 0):02d}</span></div><div class="stats">{"".join(tiles)}</div></div>')

        storms = m["storms"]
        keg_tiles = [self.stat(str(k["day"]), f'{bln[:3]} · {e(k["title"][:70])}{"…" if len(k["title"]) > 70 else ""}')
                     for k in d["kegiatan"][:4]] or [self.stat("0", "kegiatan yang dipublikasikan bulan ini")]
        self.page("s0", f'''<div class="body">
  <div class="kicker" style="color:var(--navy)">Sekilas {d["label"]}</div>
  <h1 style="margin:2mm 0 3mm">Ringkasan Bulan Ini</h1>
  <p class="lead" style="max-width:150mm;margin-bottom:7mm">{self.lead_ringkasan()}</p>
  {block("s2", "Gempabumi", [self.stat(n0(g["n"]), "gempabumi tercatat di wilayah Papua dan sekitarnya", hl=True),
                             self.stat(d1(g["mag_max"]), f"magnitudo terbesar (terkecil M {d1(g['mag_min'])})", "M"),
                             self.stat(str(len(g["felt"])), "gempabumi dirasakan" + (f", maks. {g['felt_mmi_max_romawi']} MMI" if g["felt_mmi_max"] else "")),
                             self.stat(str(g["shallow_pct"]), "gempabumi dangkal (&lt; 60 km)", "%")])}
  {block("s3", "Curah Hujan", [self.stat(d1(h["max"]), f"curah hujan harian tertinggi, {h['max_day']} {bln}" if h["max"] else "curah hujan harian tertinggi", "mm", hl=True),
                               self.stat(str(h["wet_days"]), f"hari hujan dari {h['n_data']} hari data"),
                               self.stat(str(h["heavy_days"]), "hari berkategori lebat–sangat lebat"),
                               self.stat(d1(h["dry_pct"]), "persentase hari tanpa hujan", "%")])}
  {block("s4", "Magnet Bumi", [self.stat(d1(m["a_max"]), f"A-indeks tertinggi, {m['a_max_day']} {bln} ({m['a_max_kriteria'].lower()})" if m["a_max"] is not None else "A-indeks tertinggi", hl=True),
                               self.stat(str(len(storms)), "hari badai magnet (A ≥ 30)"),
                               self.stat(str(m["quiet_days"]), "hari berkategori tenang"),
                               self.stat(str(m["k_max"] if m["k_max"] is not None else "–"), f"K-indeks tertinggi, {daftar(m['k_max_days'])} {bln}" if m["k_max_days"] else "K-indeks tertinggi")])}
  {block("s5", "Listrik Udara", [self.stat(n0(p["total"]), "sambaran petir terdeteksi", hl=True),
                                 self.stat(n0(p["pos"]), "sambaran CG+"), self.stat(n0(p["neg"]), "sambaran CG−"),
                                 self.stat(n0(p["peak"]["total"]) if p["peak"] else "0", f"sambaran pada hari puncak, {p['peak']['day']} {bln}" if p["peak"] else "tidak ada hari puncak")])}
  {block("s6", "Kegiatan", keg_tiles)}
</div>''')

    def lead_ringkasan(self):
        g, h, m = self.d["gempa"], self.d["hujan"], self.d["magnet"]
        bln = self.d["bulan"]
        storms = m["storms"]
        mag = (f"aktivitas magnet bumi umumnya tenang kecuali pada {daftar(s['day'] for s in storms)} {bln}"
               if storms else "aktivitas magnet bumi tenang sepanjang bulan")
        hujan = (f"Curah hujan tertinggi {d1(h['max'])} mm tercatat pada {h['max_day']} {bln}."
                 if h["max"] else "Tidak ada hujan yang terukur.")
        return (f"Sepanjang {self.d['label']} tercatat {n0(g['n'])} gempabumi di Papua dan sekitarnya, sementara "
                f"{mag}. {hujan}")

    def profil(self):
        d = self.d
        badges = "".join(f'<span class="badge">{x}</span>' for x in
                         ["Gempabumi &amp; tsunami", "Percepatan tanah (PGA)", "Curah hujan", "Petir / listrik udara",
                          "Kualitas udara", "Magnet bumi"])
        self.page("s1", self.opener_band("s1", "Profil Stasiun", "Stasiun Geofisika Kelas I Jayapura · Kode JAY",
                                         "aerial.jpg") + f'''
<div class="body"><div class="row">
  <div style="flex:1.25">
    <p class="lead">Stasiun Geofisika Kelas I Jayapura merupakan salah satu dari dua stasiun geofisika di Papua dan merupakan Unit Pelaksana Teknis (UPT) yang bertanggung jawab langsung kepada Kepala Badan Meteorologi, Klimatologi, dan Geofisika.</p>
    <p>Stasiun terletak di Jl. Drs. Krisna Sunarya No. 26, Kelurahan Angkasapura, Distrik Jayapura Utara, Provinsi Papua. Titik dasar stasiun berada pada 02°30'52,59375" LS dan 140°42'15,52086" BT dengan elevasi 444,97 meter dan gravitasi 978.105,39 mGal.</p>
    <div class="sp1"></div>
    <div class="box" style="--acc:var(--s1)">
      <h3>Tugas</h3>
      <p class="small" style="margin-bottom:3mm">Melakukan pengamatan, pengumpulan dan penyebaran data, analisis dan pengolahan, serta pelayanan jasa geofisika.</p>
      <h3>Fungsi · pengamatan dan analisis</h3>
      <div style="display:flex;flex-wrap:wrap;gap:1.4mm">{badges}</div>
      <div class="note" style="margin-top:3mm">SK Kepala BMKG Nomor 08 Tahun 2019 dan Nomor 11 Tahun 2014</div>
    </div>
  </div>
  <div style="flex:1">
    <h3>Identitas Stasiun</h3>
    <table class="kv">
      <tr><td>Kode</td><td>JAY</td></tr>
      <tr><td>Alamat</td><td>Jl. Drs. Krisna Sunarya No. 26, Angkasapura, Jayapura 99113</td></tr>
      <tr><td>E-mail</td><td>{EMAIL}</td></tr>
      <tr><td>Situs</td><td>{e(d["site"])}</td></tr>
      <tr><td>Koordinat</td><td>02°30'52,59" LS<br>140°42'15,52" BT</td></tr>
      <tr><td>Ketinggian</td><td>444,97 mdpl</td></tr>
      <tr><td>Batuan dasar</td><td>Tuf</td></tr>
    </table>
    <div class="sp2"></div>
    <h3>Instalasi Seismometer</h3>
    <table class="kv">
      <tr><td>STS-1 (JAMSTEC)</td><td>1998 · very broadband, 3 komponen (Z, NS, EW)</td></tr>
      <tr><td>Trillium (CTBTO)</td><td>2009 · broadband</td></tr>
    </table>
  </div>
</div></div>''', opener=True)
        tl = "".join(f'<div class="it"><span class="y">{y}</span>{t}</div>' for y, t in SEJARAH)
        self.page("s1", f'''<div class="body">
  <div class="kicker">Sejarah</div>
  <h1 style="margin:2mm 0 6mm">Lebih dari 50 tahun<br>mengamati bumi Papua</h1>
  <div class="row">
    <div style="flex:1.35"><div class="tl">{tl}</div></div>
    <div style="flex:1">
      {self.fig("Taman alat Stasiun Geofisika Kelas I Jayapura.", f'<div class="ph" style="height:58mm">{self.static("taman-alat.jpg")}</div>')}
      <div class="sp3"></div>
      {self.fig("Gedung kantor Stasiun Geofisika Kelas I Jayapura.", f'<div class="ph" style="height:58mm">{self.static("gedung.jpg")}</div>')}
    </div>
  </div>
</div>''')

        def card(sec, title, body, pic=None, h=40):
            ph = f'<div class="ph" style="height:{h}mm;margin-bottom:3mm">{self.static(pic)}</div>' if pic else ""
            return f'<div style="--acc:var(--{sec})">{ph}<h3>{title}</h3><p class="small">{body}</p></div>'
        self.page("s1", f'''<div class="body">
  <div class="kicker">Laporan Geopotensial</div>
  <h1 style="margin:2mm 0 4mm">Peralatan Pengamatan</h1>
  <p class="lead" style="max-width:150mm">Laporan geopotensial mencakup pengamatan magnet bumi, listrik udara, dan tanda waktu, ditambah pengamatan hujan dan kualitas udara.</p>
  <div class="sp2"></div>
  <div class="row">
    <div class="col">{card("s4", "Magnet Bumi", PERALATAN["magnet"], "theodolite.jpg", 52)}</div>
    <div class="col">{card("s5", "Listrik Udara", PERALATAN["petir"], "monitor-petir.jpg", 52)}</div>
  </div>
  <div class="sp2"></div>
  <div class="row">
    <div class="col box" style="--acc:var(--s6)">{card("s6", "Tanda Waktu", PERALATAN["waktu"])}</div>
    <div class="col box" style="--acc:var(--s3)">{card("s3", "Hujan &amp; Kualitas Udara", PERALATAN["hujan"])}</div>
  </div>
</div>''')

    def gempa(self):
        d, g = self.d, self.d["gempa"]
        lab = d["label"]
        felt = g["felt"]
        big = g["biggest"]
        self.page("s2", self.opener_band("s2", "Gempabumi", f"Aktivitas kegempaan Papua dan sekitarnya · {lab}") + f'''
<div class="body">
  <div class="stats" style="margin-bottom:5mm">{self.stat(n0(g["n"]), "gempabumi tercatat", hl=True)}{self.stat(f"{d1(g['mag_min'])}–{d1(g['mag_max'])}" if g["n"] else "–", "rentang magnitudo", "M")}{self.stat(str(len(felt)), "gempabumi dirasakan")}{self.stat(g["felt_mmi_max_romawi"] or "–", "intensitas maksimum", "MMI")}</div>
  <p class="lead">Data dan informasi gempabumi diperoleh dari hasil analisis SeisComP di Stasiun Geofisika Kelas I Jayapura (Repositori Angkasa). Selama {lab} tercatat <b>{n0(g["n"])} gempabumi</b> di Papua dan sekitarnya{f"; <b>{len(felt)} di antaranya dirasakan</b> oleh masyarakat" if felt else ""}.</p>
  {self.figimg("peta_seismisitas", self.peta_caption(), "height:118mm;width:auto;max-width:100%;margin:0 auto", "frame")}
</div>''', opener=True)
        md, dd = g["mag_dist"], g["depth_dist"]
        big_txt = (f" Gempabumi terbesar bermagnitudo <b>M {d1(big['mag'])}</b> di {e(big['location'])} pada kedalaman "
                   f"{big['depth']} km.") if big else ""
        felt_txt = ""
        if felt:
            st = g["felt_strongest"]
            felt_txt = (f'<p class="small">Intensitas tertinggi mencapai <b>{g["felt_mmi_max_romawi"]} MMI</b>. '
                        f'{MMI_TEKS.get(g["felt_mmi_max"], "")}</p><p class="small">Gempabumi terkuat yang dirasakan '
                        f'adalah <b>M {d1(st["mag"])}</b> pada {st["tanggal"]}, {e(st["lokasi"])}, kedalaman '
                        f'{st["depth"]} km, dirasakan {e(st["dirasakan"])}.</p>')
        self.page("s2", f'''<div class="body">
  <div class="kicker">Gempabumi · Statistik</div>
  <h2 style="margin-top:1.5mm">Sebaran magnitudo dan kedalaman</h2>
  <div class="row">
    <div class="col"><p>Dari {n0(g["n"])} gempabumi, <b>{md[0][1]}</b> kejadian bermagnitudo kurang dari 3,0, <b>{md[1][1]}</b> kejadian bermagnitudo 3,0–5,0, dan <b>{md[2][1]}</b> kejadian bermagnitudo 5,0 atau lebih. Gempabumi terkecil bermagnitudo M {d1(g["mag_min"])}.{big_txt}</p></div>
    <div class="col"><p>Berdasarkan kedalaman, <b>{dd[0][1]}</b> kejadian ({g["shallow_pct"]}%) merupakan gempabumi dangkal (&lt; 60 km), <b>{dd[1][1]}</b> kejadian gempabumi menengah (60–300 km), dan <b>{dd[2][1]}</b> kejadian gempabumi dalam (&gt; 300 km).</p></div>
  </div>
  <div class="row" style="margin-top:2mm">
    <div class="col">{self.figimg("gempa_mag", "Distribusi gempabumi berdasarkan magnitudo.")}</div>
    <div class="col">{self.figimg("gempa_depth", "Distribusi gempabumi berdasarkan kedalaman.")}</div>
  </div>
  <div class="rule" style="margin:6mm 0 5mm"></div>
  <div class="kicker">Gempabumi Dirasakan</div>
  <h2 style="margin-top:1.5mm">{f"{TERBILANG.get(len(felt), str(len(felt))).capitalize()} gempabumi dirasakan masyarakat" if felt else "Tidak ada gempabumi dirasakan"}</h2>
  {felt_txt or f'<p>Selama {lab} tidak ada laporan gempabumi yang dirasakan masyarakat di wilayah Papua.</p>'}
  {f'<p class="note">Rincian setiap kejadian disajikan pada Tabel {self.tabno + 1}, dan peta guncangan (<em>shakemap</em>) pada halaman berikutnya.</p>' if felt else ""}
</div>''')
        tno = self.next_table() if felt else None
        for i in range(0, len(felt), FELT_PER_PAGE):
            chunk = felt[i:i + FELT_PER_PAGE]
            rows = "".join(
                f'<tr><td class="c"><b>{i + j + 1}</b></td><td style="white-space:nowrap">{f["tanggal"][:-len(d["bulan"])]}'
                f'{d["bulan"][:3]} · {f["time_wit"][11:16]}<br><span class="muted">{f["time_utc"][11:]} UTC</span></td>'
                f'<td class="r">{d1(f["lat"], 2)}</td><td class="r">{d1(f["lon"], 2)}</td><td class="c"><span class="badge acc">'
                f'{d1(f["mag"])}</span></td><td class="r">{f["depth"]}</td><td>{e(f["lokasi"])}</td><td>{e(f["dirasakan"])}</td></tr>'
                for j, f in enumerate(chunk))
            last = i + FELT_PER_PAGE >= len(felt)
            mmi_box = '''<div class="sp3"></div><div class="row"><div class="col box"><h3>Membaca skala MMI</h3>
      <p class="small" style="margin:0"><b>I</b> · tidak dirasakan kecuali dalam keadaan luar biasa oleh beberapa orang.<br><b>II</b> · dirasakan beberapa orang; benda ringan yang digantung bergoyang.<br><b>III</b> · dirasakan nyata di dalam rumah, seakan-akan ada truk berlalu.<br><b>IV</b> · dirasakan banyak orang di dalam rumah; jendela dan pintu berderik.</p></div>
      <div class="col"><p class="small">Warna pada peta guncangan menunjukkan perkiraan intensitas guncangan di permukaan.</p>
      <p class="note">Sumber: SeisComP dan BMKG ShakeMap, Stasiun Geofisika Kelas I Jayapura.</p></div></div>''' if last else ""
            self.page("s2", f'''<div class="body">
  <div class="kicker">Gempabumi Dirasakan</div>
  <h2 style="margin-top:1.5mm">Tabel {tno}. Gempabumi dirasakan, {lab}{" (lanjutan)" if i else ""}</h2>
  <table>
    <tr><th class="c">No</th><th>Waktu (WIT)</th><th class="r">Lintang</th><th class="r">Bujur</th><th class="c">Mag</th><th class="r">Kedl. (km)</th><th>Lokasi episenter</th><th>Dirasakan (MMI)</th></tr>
    {rows}
  </table>
  {mmi_box}
</div>''')
        maps = [(i, f) for i, f in enumerate(felt) if self.figs.get(f"shakemap_{i}")]
        for k in range(0, len(maps), SHAKEMAP_PER_PAGE):
            part = maps[k:k + SHAKEMAP_PER_PAGE]
            cards = "".join(self.shakemap_card(i, f) for i, f in part)
            self.page("s2", f'''<div class="body">
  <div class="kicker">Gempabumi Dirasakan · Peta Guncangan {part[0][0] + 1}–{part[-1][0] + 1}</div><div class="sp2"></div>
  <div class="sm-grid">{cards}</div></div>''')

    def peta_caption(self):
        lab = self.d["label"]
        if self.figs.get("peta_seismisitas_cadangan"):
            return f"Peta sebaran episenter gempabumi Papua dan sekitarnya, {lab} (peta dasar OpenStreetMap)."
        return f"Peta seismisitas Papua dan sekitarnya, {lab}. Bintang merah: gempabumi dirasakan."

    def shakemap_card(self, i, f):
        self.figno += 1
        jenis = "Shakemap" if f["is_shakemap"] else "Peta lokasi"
        return (f'<div class="sm"><div class="hd"><span class="i">{i + 1:02d}</span><span class="t">{e(f["lokasi"])} · '
                f'{f["tanggal"]}</span></div><div class="meta"><span class="badge acc">M {d1(f["mag"])}</span>'
                f'<span class="badge">{f["depth"]} km</span><span class="badge">{e(f["dirasakan"][:40])}</span></div>'
                f'<div class="img">{self.img(self.figs[f"shakemap_{i}"])}</div><figcaption><b>Gambar {self.figno}</b>'
                f'{jenis} gempabumi {f["tanggal"]} {self.d["year"]} (WIT).</figcaption></div>')

    def hujan(self):
        d, h = self.d, self.d["hujan"]
        bln, lab = d["bulan"], d["label"]
        kat = h["kategori"]
        kat_txt = ", ".join(f"{k.lower()} {d1(p)}%" for k, _n, p in kat)
        miss = (f" Data tidak tersedia pada tanggal {daftar(h['missing'])}." if h["missing"] else "")
        self.page("s3", self.opener_band("s3", "Curah Hujan", f"Catatan curah hujan Stasiun Geofisika Jayapura · {lab}",
                                         "hujan.jpg") + f'''
<div class="body">
  <div class="stats" style="margin-bottom:5mm">{self.stat(d1(h["max"]), f"tertinggi, {h['max_day']} {bln} ({h['max_kategori'].lower()})" if h["max"] else "tertinggi", "mm", hl=True)}{self.stat(str(h["wet_days"]), "hari hujan (Obs &gt; 0 mm)")}{self.stat(str(h["dry_days"]), "hari tanpa hujan")}{self.stat(d1(h["total"]), "total curah hujan sebulan", "mm")}</div>
  <p>Curah hujan {lab} di Stasiun Geofisika Jayapura diukur dengan penakar hujan observasi setiap pukul 07.00 WIT. Terdapat <b>{h["wet_days"]} hari hujan</b> dari {h["n_data"]} hari data dengan total {d1(h["total"])} mm; hari dengan nilai 0 mm tidak dihitung sebagai hari hujan. {"Curah hujan harian tertinggi tercatat " + d1(h["max"]) + " mm pada " + str(h["max_day"]) + " " + bln + "." if h["max"] else ""}{miss}</p>
  {self.figimg("hujan_harian", f"Curah hujan harian (mm), {lab}.")}
  <div class="sp2"></div>
  <div class="row" style="align-items:center">
    <div style="flex:1.2">{self.figimg("hujan_kategori", f"Persentase hari berdasarkan kategori hujan, {lab}.")}</div>
    <div style="flex:1"><p class="small">Berdasarkan kategori intensitas: {kat_txt}.</p></div>
  </div>
</div>''', opener=True)

    def magnet(self):
        d, m = self.d, self.d["magnet"]
        bln, lab = d["bulan"], d["label"]
        storms = m["storms"]
        if storms:
            s_txt = "; ".join(f"{s['kriteria'].lower()} pada {s['day']} {bln} (A = {d1(s['a'], 2)})" for s in storms)
            kond = f"Sepanjang {lab} aktivitas magnet bumi umumnya tenang, dengan {s_txt}."
        else:
            kond = f"Sepanjang {lab} aktivitas magnet bumi tenang; tidak ada hari dengan A-indeks 30 atau lebih."
        miss = f" Data tidak tersedia pada tanggal {daftar(m['missing'])}." if m["missing"] else ""
        second = (self.stat(d1(sorted(storms, key=lambda s: -s["a"])[1]["a"], 2), f"A-indeks {sorted(storms, key=lambda s: -s['a'])[1]['day']} {bln}")
                  if len(storms) > 1 else self.stat(str(len(storms)), "hari badai magnet (A ≥ 30)"))
        self.page("s4", self.opener_band("s4", "Magnet Bumi", f"Indeks K dan A · Observatorium Magnet Bumi Jayapura · {lab}") + f'''
<div class="body">
  <div class="stats" style="margin-bottom:5mm">{self.stat(d1(m["a_max"], 2), f"A-indeks tertinggi, {m['a_max_day']} {bln} · {m['a_max_kriteria'].lower()}" if m["a_max"] is not None else "A-indeks tertinggi", hl=True)}{second}{self.stat(str(m["quiet_days"]), "hari berkategori tenang")}{self.stat(str(m["k_max"] if m["k_max"] is not None else "–"), f"K-indeks maksimum ({daftar(m['k_max_days'])} {bln})" if m["k_max_days"] else "K-indeks maksimum")}</div>
  <p>Stasiun Geofisika Jayapura mengamati kemagnetan bumi, indikator cuaca antariksa, selama 24 jam sejak 2010. Kondisi cuaca antariksa digambarkan oleh dua parameter, yaitu <b>K-indeks</b> dan <b>A-indeks</b>. {kond}{miss}</p>
  {self.figimg("a_index", f"A-indeks harian {lab}. Garis putus-putus: ambang badai kecil (30) dan badai menengah (50).")}
  <div class="sp2"></div>
  {self.figimg("k_index", f"K-indeks per 3 jam, {lab} (UTC).")}
</div>''', opener=True)
        kcol = {k: ("#F4F1FA" if k <= 3 else "#E7DFF3" if k == 4 else "#FCE7C2" if k == 5 else "#F7C7A8" if k == 6
                    else "#EFA3A3") for k in range(10)}

        def krow(x):
            cells = "".join(f'<td class="c" style="background:{kcol[k]};padding:.9mm 0">{k}</td>' if k is not None
                            else '<td class="c muted" style="padding:.9mm 0">–</td>' for k in x["k"])
            a = x["a"]
            crit = x["kriteria"]
            badge = (f'<span class="badge acc">{crit}</span>' if a is not None and a >= 30 and crit.startswith("Badai")
                     else f'<span class="badge">{crit}</span>')
            return (f'<tr><td class="c"><b>{x["day"]}</b></td>{cells}<td class="r" style="padding:.9mm 2mm"><b>'
                    f'{d1(a, 2) if a is not None else "–"}</b></td><td style="padding:.9mm 2mm">{badge}</td></tr>')
        conv = "".join(f'<td class="c" style="padding:1.2mm 0">{a}</td>' for a in [0, 3, 7, 15, 27, 48, 80, 140, 240, 400])
        crit_rows = "".join(
            f'<div class="crit"><span style="background:{c}"></span><b>{r}</b><span class="muted">{t}</span></div>'
            for c, r, t in [("var(--s4)", "0–30", "Tenang"), ("#D99A00", "30–50", "Badai kecil"),
                            ("#C0392B", "50–100", "Badai menengah"), ("#1B2430", "&gt; 100", "Badai besar")])
        self.page("s4", f'''<div class="body"><div class="row">
  <div style="flex:1.45">
    <div class="kicker">Magnet Bumi · Data</div>
    <h2 style="margin-top:1.5mm;font-size:12pt">Tabel {self.next_table()}. K-indeks per 3 jam dan A-indeks harian</h2><div class="note" style="margin:-1.5mm 0 2mm">Kolom 00–21 = jam awal setiap periode 3 jam (UTC).</div>
    <table style="font-size:6.9pt">
      <tr><th class="c">Tgl</th>{"".join(f'<th class="c" style="padding:1.4mm 0;font-size:5.8pt;letter-spacing:0">{hh}</th>' for hh in ["00", "03", "06", "09", "12", "15", "18", "21"])}<th class="r">A</th><th>Kriteria</th></tr>
      {"".join(krow(x) for x in m["days"])}
    </table>
  </div>
  <div style="flex:1" class="sans">
    <div class="sp4"></div><div class="sp3"></div>
    <div class="box"><h3>Keterangan</h3>
      <p class="small"><b>K-indeks</b> adalah indeks lokal kuasi-logaritmik aktivitas magnet bumi dalam periode 3 jam.</p>
      <p class="small"><b>A-indeks</b> dihitung dari rata-rata 8 nilai amplitudo (a-indeks) dalam 24 jam: A = Σa / 8. Nilai a adalah konversi linier dari K-indeks.</p>
    </div>
    <div class="sp3"></div>
    <h3 style="color:var(--s4)">Konversi K → a</h3>
    <table style="font-size:6.8pt"><tr><th>K</th>{"".join(f'<th class="c" style="padding:1.2mm 0">{k}</th>' for k in range(10))}</tr><tr><td><b>a</b></td>{conv}</tr></table>
    <div class="sp3"></div>
    <h3 style="color:var(--s4)">Kriteria badai magnet (A-indeks)</h3>
    {crit_rows}
  </div>
</div></div>''')

    def petir(self):
        d, p = self.d, self.d["petir"]
        bln, lab = d["bulan"], d["label"]
        pk = p["peak"]
        peak_txt = (f" Sambaran terbanyak terjadi pada {pk['day']} {bln} dengan {n0(pk['pos'])} CG+ dan {n0(pk['neg'])} CG−."
                    if pk else "")
        miss = f" Ringkasan harian tidak tersedia pada tanggal {daftar(p['missing'])}." if p["missing"] else ""
        self.page("s5", self.opener_band("s5", "Listrik Udara", f"Sambaran petir wilayah Kota Jayapura · {lab}",
                                         "monitor-petir.jpg") + f'''
<div class="body">
  <div class="stats" style="margin-bottom:5mm">{self.stat(n0(p["total"]), "sambaran petir terdeteksi", hl=True)}{self.stat(n0(p["pos"]), "sambaran CG+ (positif)")}{self.stat(n0(p["neg"]), "sambaran CG− (negatif)")}{self.stat(str(p["active_days"]), f"hari dengan sambaran dari {p['ndays']} hari")}</div>
  <div class="row">
    <div class="col"><p>Stasiun Geofisika Jayapura mengamati listrik udara (petir) setiap hari sejak 2008. Statistik ini dihitung untuk wilayah Kota Jayapura dan sekitarnya, sama dengan peta kerapatan sambaran.</p></div>
    <div class="col"><p>Selama {lab}, <em>Lightning Detector</em> mencatat <b>{n0(p["total"])} sambaran</b>, terdiri dari {n0(p["pos"])} sambaran CG+ dan {n0(p["neg"])} sambaran CG−.{peak_txt}{miss}</p></div>
  </div>
  {self.figimg("petir_harian", f"Jumlah sambaran petir CG− dan CG+ per hari, {lab} (WIT).")}
</div>''', opener=True)
        if self.figs.get("peta_petir"):
            self.page("s5", f'''<div class="body">
  <div class="kicker">Listrik Udara · Peta Kerapatan</div>
  <h2 style="margin-top:1.5mm">Kerapatan sambaran petir wilayah Kota Jayapura</h2>
  <p style="max-width:150mm">Peta menunjukkan sebaran kerapatan sambaran petir per wilayah. Kategori rendah, sedang, dan tinggi ditunjukkan dengan warna hijau, kuning, dan merah.</p>
  <div class="sp2"></div>
  {self.figimg("peta_petir", f"Peta kerapatan sambaran petir wilayah Kota Jayapura, {lab}.", "max-height:190mm;width:auto;max-width:100%;margin:0 auto", "frame")}
</div>''')

    def kegiatan(self):
        d = self.d
        if not d["kegiatan"]:
            self.page("s6", f'''<div class="body"><div class="kicker">Kegiatan · {d["label"]}</div>
  <h1 style="margin:2mm 0 4mm;font-size:24pt">Kegiatan</h1>
  <p>Belum ada berita kegiatan yang diterbitkan untuk {d["label"]}. Kegiatan diambil dari menu Berita di {e(d["site"])}.</p></div>''')
            return
        for i, k in enumerate(d["kegiatan"]):
            photos = [(f"berita_{i}_{j}", cap) for j, (_p, cap) in enumerate(k["images"]) if self.figs.get(f"berita_{i}_{j}")][:2]
            budget = BERITA_CHARS if photos else BERITA_CHARS_WIDE
            body, used, cut = [], len(k["excerpt"]), False
            for kind, teks in k["blocks"]:
                if teks == k["excerpt"]:
                    continue
                if used + len(teks) > budget:
                    cut = True
                    break
                used += len(teks)
                body.append(f"<h4>{e(teks)}</h4>" if kind == "h" else f"<p>• {e(teks)}</p>" if kind == "li"
                            else f"<p>{e(teks)}</p>")
            while body and body[-1].startswith("<h4>"):        # jangan sisakan subjudul tanpa isi
                body.pop()
            more = (f'<p class="note">Selengkapnya: {e(k["url"])}</p>' if cut else
                    f'<p class="note">Berita lengkap: {e(k["url"])}</p>')
            lead = f'<p class="lead" style="font-size:10.6pt">{e(k["excerpt"])}</p>' if k["excerpt"] else ""
            title_size = "24pt" if len(k["title"]) <= 70 else "19pt" if len(k["title"]) <= 120 else "16pt"
            if photos:
                heights = [100, 72] if len(photos) == 2 else [150]
                figs = '<div class="sp2"></div>'.join(
                    self.fig(e(cap) or e(k["title"]) + ".",
                             f'<div class="ph" style="height:{hh}mm">{self.img(self.figs[key])}</div>')
                    for (key, cap), hh in zip(photos, heights))
                content = f'<div class="row"><div style="flex:1.35">{lead}{"".join(body)}{more}</div><div style="flex:1">{figs}</div></div>'
            else:
                content = f'{lead}<div class="c2">{"".join(body)}</div>{more}'
            self.page("s6", f'''<div class="body">
  <div class="kicker">Kegiatan · {k["tanggal"]} {d["year"]}</div>
  <h1 style="margin:2mm 0 4mm;font-size:{title_size}">{e(k["title"])}</h1>
  {content}
</div>''')

    def istilah(self):
        gl = "".join(
            f'<div style="--acc:var(--{sec});break-inside:avoid"><h3>{g}</h3><dl>'
            f'{"".join(f"<dt>{t}</dt><dd>{dd}</dd>" for t, dd in items)}</dl></div>' for g, sec, items in GLOSARIUM)
        self.page("s7", f'''<div class="body">
  <div class="kicker">Referensi</div>
  <h1 style="margin:2mm 0 5mm">Daftar Istilah</h1>
  <div class="c2 gl">{gl}</div>
</div>''')

    def sesar(self):
        """Lampiran: peta sesar aktif wilayah Papua (digambar ulang dari data PuSGeN 2024) + tabel segmen."""
        if not self.figs.get("peta_sesar"):
            return
        rows = self.d.get("sesar") or []
        self.page("s7", f'''<div class="body">
  <div class="kicker">Lampiran · Sesar Aktif</div>
  <h2 style="margin-top:1.5mm">Peta Sesar Aktif Wilayah Papua</h2>
  <p class="small" style="max-width:165mm">Sesar aktif di Papua, Papua Pegunungan, Papua Selatan, Papua Tengah, Papua Barat, dan Papua Barat Daya. Nomor pada peta merujuk ke tabel segmen di halaman berikutnya. Garis abu-abu adalah sesar di luar wilayah Papua.</p>
  {self.figimg("peta_sesar", "Peta sesar aktif wilayah Papua. Data sesar: PuSGeN 2024, Peta Sumber dan Bahaya Gempa Indonesia Tahun 2024; digambar ulang oleh Stasiun Geofisika Kelas I Jayapura.", "width:100%;height:auto", "frame")}
</div>''')
        if not rows:
            return
        half = (len(rows) + 1) // 2

        def tabel(part):
            body = "".join(
                f'<tr><td class="c"><b>{r[0]}</b></td><td><b>{e(r[1])}</b><br><span class="muted">{e(r[2])}</span></td>'
                f'<td>{e(r[3]).replace("Sesar ", "")}</td><td class="r">{d1(r[4]) if r[4] is not None else "–"}</td>'
                f'<td class="r">{d1(r[5]) if r[5] is not None else "–"}</td></tr>' for r in part)
            return ('<table class="sesar"><tr><th class="c">No</th><th>Sesar · segmen</th><th>Tipe</th>'
                    '<th class="r">Mmax</th><th class="r">Slip<br>mm/th</th></tr>' + body + "</table>")
        self.page("s7", f'''<div class="body">
  <div class="kicker">Lampiran · Sesar Aktif</div>
  <h2 style="margin-top:1.5mm">Tabel {self.next_table()}. Segmen sesar aktif wilayah Papua</h2>
  <div class="ttm-grid">{tabel(rows[:half])}{tabel(rows[half:])}</div>
  <p class="note" style="margin-top:2mm">Mmax: magnitudo maksimum yang mungkin dihasilkan segmen; slip rate: laju pergeseran (mm/tahun). Sumber: PuSGeN 2024.</p>
</div>''')

    def next_table(self):
        self.tabno += 1
        return self.tabno

    def lampiran(self):
        d, lp = self.d, self.d["lampiran"]
        cities = lp["cities"]
        if not cities:
            self.page("s7", f'''<div class="body"><div class="kicker">Lampiran</div><h2>Waktu Terbit dan Terbenam Matahari &amp; Bulan</h2>
  <p>Data terbit dan terbenam {lp["label"]} belum tersedia di menu TTM.</p></div>''')
            return
        for i in range(0, len(cities), CITIES_PER_PAGE):
            head = (f'<div class="kicker">Lampiran · Prakiraan {lp["label"]}</div><h2 style="margin-top:1.5mm">'
                    f'Waktu Terbit dan Terbenam Matahari &amp; Bulan</h2><p class="small muted" style="margin-bottom:3mm">'
                    f'Kota-kota di Papua dan Papua Barat. Waktu dalam WIT. Data lengkap juga tersedia di {e(d["site"])}.</p>'
                    if i == 0 else f'<div class="kicker">Lampiran · Terbit &amp; Terbenam, {lp["label"]}</div><div class="sp1"></div>')
            blocks = "".join(self.ttm_table(i + j, c) for j, c in enumerate(cities[i:i + CITIES_PER_PAGE]))
            self.page("s7", f'<div class="body">{head}<div class="ttm-grid">{blocks}</div></div>')

    @staticmethod
    def ttm_table(idx, c):
        rows = "".join(f'<tr><td class="c">{r[0]}</td><td class="c">{r[1]}</td><td class="c">{r[2]}</td>'
                       f'<td class="c">{r[3]}</td><td class="c">{r[4]}</td><td>{r[5]}</td></tr>' for r in c["rows"])
        return (f'<div class="ttm"><h4><span class="badge acc" style="margin-right:2mm">{idx + 1:02d}</span>{e(c["city"])}</h4>'
                f'<table><tr><th class="c" rowspan="2">Tgl</th><th class="c" colspan="2">Matahari</th>'
                f'<th class="c" colspan="2">Bulan</th><th rowspan="2">Fase bulan</th></tr><tr><th class="c">Terbit</th>'
                f'<th class="c">Terbenam</th><th class="c">Terbit</th><th class="c">Terbenam</th></tr>{rows}</table></div>')

    # ---------------------------------------------------------------- susun
    def build(self, toc_pages):
        self.pengantar()
        self.daftar_isi(toc_pages)
        self.ringkasan(toc_pages)
        self.profil()
        self.gempa()
        self.hujan()
        self.magnet()
        self.petir()
        self.kegiatan()
        self.istilah()
        self.sesar()
        self.lampiran()
        return self.pages


def render_pages(data, figs, pal, asset):
    """Susun semua halaman. Dua kali: putaran pertama hanya untuk nomor halaman Daftar Isi."""
    first = Book(data, figs, pal, asset)
    first.build({})
    return Book(data, figs, pal, asset).build(first.first_page), first.first_page


# ---- Teks tetap ------------------------------------------------------------------------------
TERBILANG = {1: "satu", 2: "dua", 3: "tiga", 4: "empat", 5: "lima", 6: "enam", 7: "tujuh", 8: "delapan",
             9: "sembilan", 10: "sepuluh", 11: "sebelas", 12: "dua belas"}
MMI_TEKS = {1: "Getaran tidak dirasakan kecuali dalam keadaan luar biasa oleh beberapa orang.",
            2: "Getaran dirasakan oleh beberapa orang; benda-benda ringan yang digantung bergoyang.",
            3: "Getaran dirasakan nyata di dalam rumah, seakan-akan ada truk berlalu.",
            4: "Getaran dirasakan oleh banyak orang di dalam rumah; jendela, pintu, dan gerabah berderik.",
            5: "Getaran dirasakan hampir semua penduduk; banyak yang terbangun dan barang-barang berjatuhan."}
SEJARAH = [
    ("1972", "Mulai beroperasi di bawah Lembaga Meteorologi dan Geofisika Jakarta."),
    ("1973", "3 April: seismograf fotografik <em>Sprengnether</em> 3 komponen pertama kali dioperasikan. 9 April: diresmikan oleh Menteri Perhubungan Drs. Frans Seda."),
    ("1977", "Kerja sama Pusat Meteorologi dan Geofisika dengan UNESCO: <em>Visual Seismograph Short Period</em> SPS-1 (Kinemetrics) dan <em>Strong Motion Accelerograph</em> SMA-1 untuk deteksi gempabumi kuat."),
    ("1992", "Penambahan penakar hujan observasi, penakar hujan otomatis (Hellman), HV Sampler, dan <em>Wet &amp; Dry Automatic Rain Sampler</em>."),
    ("1998", "Instalasi seismometer STS-1 (JAMSTEC)."),
    ("2008", "Pengamatan listrik udara dimulai dengan <em>Lightning Detector</em> LD-250."),
    ("2009", "Instalasi seismometer Trillium (CTBTO)."),
    ("2010", "STS-2 dipindahkan ke Nabire; jaringan Ina-TEWS di Jayapura mengoperasikan peralatan CTBTO. Magnetometer <em>Fluxgate</em> LEMI-018 dan POS-1 <em>Proton Overhauser</em> mulai beroperasi. Tambahan seismograf portabel Taide TDV-23S."),
    ("2012", "<em>Accelerograph</em> Titan_0077 untuk pengukuran PGA. 18 Juli: instalasi MAGDAS (kerja sama BMKG–LAPAN). Pengamatan tanda waktu dimulai 1 Syawal 1433 H."),
    ("2013", "<em>Theodolite Fluxgate Magnetometer</em> dan DIM (<em>Declination Inclination Magnetometer</em>) untuk pengamatan absolut."),
    ("2014", "PPM (<em>Proton Precession Magnetometer</em>) portabel; Agustus: pengamatan absolut magnet bumi dimulai. PCI Storm Tracker untuk listrik udara."),
    ("Kini", "Stasiun Geofisika Kelas I Jayapura bertanggung jawab atas <b>29 sensor seismik</b> di Papua dan <b>32 <em>accelerograph</em></b>."),
]
PERALATAN = {
    "magnet": "Sejak 2010 mengoperasikan peralatan observasi variasi magnetik harian berupa <em>Fluxgate Magnetometer</em> LEMI-018 dan POS-1 <em>Proton Overhauser</em>, diolah dengan perangkat lunak IAGA V.20 dan Anal Magnet. MAGDAS (BMKG–LAPAN) dipasang 18 Juli 2012. Dengan tambahan <em>Theodolite Fluxgate Magnetometer</em> dan DIM (2013) serta PPM portabel (2014), sejak Agustus 2014 stasiun melakukan pengamatan absolut magnet bumi.",
    "petir": "Pengamatan listrik udara dimulai pada 2008 dengan <em>Lightning Detector</em> LD-250. Sejak Agustus 2014 stasiun mengoperasikan PCI Storm Tracker dengan perangkat lunak Lightning 2000 versi 5.4.3 dari Aninoquisi.",
    "waktu": "Pengamatan tanda waktu dimulai pada 2012, tepatnya sejak 1 Syawal 1433 H, menggunakan teropong Vixen GP.",
    "hujan": "Sejak 1992: penakar hujan observasi, penakar hujan otomatis (Hellman), HV Sampler, dan <em>Wet &amp; Dry Automatic Rain Sampler</em>. Sampel hujan dan debu dikirim ke Laboratorium Kualitas Udara; hasil analisis tersedia di www.bmkg.go.id.",
}
GLOSARIUM = [
    ("Gempabumi", "s2", [
        ("Gempabumi", "Getaran tiba-tiba akibat pelepasan energi ketika batuan yang kaku tidak lagi mampu menahan tekanan sehingga terjadi patahan, atau akibat pergeseran tiba-tiba lapisan di bawah permukaan bumi."),
        ("Origin Time (OT)", "Waktu saat terjadinya gempabumi di hiposenter."),
        ("Episenter", "Titik di permukaan bumi tepat di atas sumber gempabumi."),
        ("Magnitudo", "Ukuran kekuatan gempabumi, yaitu energi yang dipancarkan sumber gempa dalam bentuk gelombang seismik."),
    ]),
    ("Iklim & Kualitas Udara", "s3", [
        ("Curah hujan", "Ketinggian air hujan yang terkumpul di tempat datar, tidak menguap, tidak meresap, dan tidak mengalir."),
        ("Sifat hujan", "Perbandingan jumlah curah hujan dalam satu periode terhadap nilai normalnya (rata-rata 30 tahun)."),
        ("pH air hujan", "Tingkat keasaman air hujan."),
        ("SPM", "<em>Suspended Particulate Matter</em>: partikel melayang di udara dengan diameter kurang dari 100 mikrometer."),
    ]),
    ("Listrik Udara", "s5", [
        ("Petir", "Pelepasan muatan listrik akibat terpisahnya muatan di dalam awan Cumulonimbus (Cb), yang terbentuk oleh gerakan udara lembap ke atas akibat pemanasan permukaan."),
        ("Stroke", "Aktivitas kelistrikan yang teridentifikasi sebagai kejadian petir."),
        ("Flash", "Kilatan petir yang terdiri dari beberapa stroke."),
        ("Noise", "Aktivitas kelistrikan yang tidak dapat diidentifikasi sebagai kejadian petir."),
        ("Signal strength", "Kekuatan relatif kejadian petir; makin dekat jaraknya ke detektor, makin besar nilainya."),
        ("Radius akuisisi", "Jangkauan wilayah deteksi petir (km)."),
    ]),
    ("Magnet Bumi", "s4", [
        ("Medan magnet bumi", "Besaran vektor yang memiliki arah dan intensitas, dinyatakan dalam komponen horizontal dan vertikal."),
        ("Komponen H", "Komponen horizontal ke arah utara magnetik."),
        ("Komponen Z", "Komponen vertikal medan magnet bumi."),
        ("Komponen F", "Resultan komponen H dan Z (intensitas total)."),
        ("Deklinasi (D)", "Sudut antara utara geografis dan utara magnetik."),
        ("Inklinasi (I)", "Sudut antara arah medan magnet (F) dan bidang horizontal."),
        ("Baseline", "Nilai garis acuan yang diperoleh dari pengamatan absolut magnet bumi."),
    ]),
]
