"""Berkas Excel Buletin Tahunan Gempa: daftar kejadian dan statistik beserta grafik (openpyxl).

Lembar:
  Ringkasan            angka kunci, jumlah per wilayah, kejadian yang dikecualikan
  Daftar Kejadian      seluruh kejadian di wilayah buletin (UTC dan WIT, provinsi, darat/laut, kelas kedalaman)
  Gempabumi Dirasakan  daftar gempabumi dirasakan (menu Shakemap)
  Statistik            tiga provinsi: per bulan, per bulan × magnitudo, per bulan × kedalaman, distribusi
                       magnitudo dan kedalaman, per wilayah; tiap tabel dengan grafik batang
  Papua, Papua Pegunungan, Papua Selatan   statistik yang sama untuk tiap provinsi

Angka sama dengan dokumen Word/PDF karena dihitung dari data yang sama (tahunan.collect).
"""
import datetime

from .data import BULAN, DEPTH_CLASSES
from .tahunan import MAG_BULAN, WIT

KEPALA = "0B4F8A"
MUDA = "EAF1F8"
WARNA_MAG_BULAN = ["C9DDF0", "8DB8E2", "3B7DC4", "0F2A44"]
WARNA_KEDALAMAN = ["D64545", "F2B632", "2E9E6A"]
BULAN_SINGKAT = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def _gaya():
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    tipis = Side(style="thin", color="D9DEE5")
    return {
        "kepala_font": Font(bold=True, color="FFFFFF"), "kepala_isi": PatternFill("solid", fgColor=KEPALA),
        "jumlah_font": Font(bold=True), "jumlah_isi": PatternFill("solid", fgColor=MUDA),
        "judul": Font(bold=True, size=13, color=KEPALA), "sub": Font(bold=True, size=11, color="0F2A44"),
        "catatan": Font(italic=True, size=9, color="6B7280"),
        "garis": Border(bottom=tipis), "tengah": Alignment(horizontal="center", vertical="center", wrap_text=True),
    }


def _tabel(ws, row, col, header, rows, total=None, g=None):
    """Tulis tabel mulai (row, col); kembalikan baris pertama sesudah tabel."""
    for j, h in enumerate(header):
        c = ws.cell(row=row, column=col + j, value=h)
        c.font, c.fill, c.alignment = g["kepala_font"], g["kepala_isi"], g["tengah"]
    for i, vals in enumerate(rows, 1):
        for j, v in enumerate(vals):
            ws.cell(row=row + i, column=col + j, value=v).border = g["garis"]
    end = row + len(rows)
    if total:
        end += 1
        for j, v in enumerate(total):
            c = ws.cell(row=end, column=col + j, value=v)
            c.font, c.fill = g["jumlah_font"], g["jumlah_isi"]
    return end + 1


def _grafik(ws, anchor, title, data_ref, cats_ref, colors, stacked=False, horizontal=False, y_title="Jumlah kejadian",
            width=17, height=7.5):
    from openpyxl.chart import BarChart
    ch = BarChart()
    ch.type = "bar" if horizontal else "col"
    ch.title = title
    ch.y_axis.title = y_title
    ch.y_axis.majorGridlines = None
    ch.width, ch.height = width, height
    if stacked:
        ch.grouping, ch.overlap = "stacked", 100
    ch.add_data(data_ref, titles_from_data=True)
    ch.set_categories(cats_ref)
    for s, c in zip(ch.series, colors):
        s.graphicalProperties.solidFill = c
        s.graphicalProperties.line.solidFill = c
    if len(ch.series) == 1:
        ch.legend = None
    ch.x_axis.delete = False
    ch.y_axis.delete = False
    ws.add_chart(ch, anchor)


def _statistik(ws, s, judul, g):
    """Tabel dan grafik statistik satu kumpulan kejadian (`s`: hasil tahunan.statistik + _felt_stat)."""
    from openpyxl.chart import Reference
    ws["A1"] = judul
    ws["A1"].font = g["judul"]
    ws.column_dimensions["A"].width = 16
    for col in "BCDEFGH":
        ws.column_dimensions[col].width = 14
    r = 3

    # 1. Per bulan: jumlah dan dirasakan
    ws.cell(row=r, column=1, value="Jumlah gempabumi per bulan").font = g["sub"]
    awal = r + 1
    r = _tabel(ws, awal, 1, ["Bulan", "Jumlah gempabumi", "Dirasakan"],
               [[BULAN_SINGKAT[m], s["month"][m], s["felt_bulan"][m]] for m in range(12)],
               ["Jumlah", s["n"], len(s["felt"])], g)
    _grafik(ws, f"J{awal}", "Jumlah gempabumi per bulan",
            Reference(ws, min_col=2, min_row=awal, max_row=awal + 12),
            Reference(ws, min_col=1, min_row=awal + 1, max_row=awal + 12), [KEPALA])
    r = max(r, awal + 16) + 1

    # 2. Per bulan × magnitudo
    ws.cell(row=r, column=1, value="Jumlah gempabumi per bulan berdasarkan magnitudo").font = g["sub"]
    awal = r + 1
    mb = s["mag_bulan"]
    r = _tabel(ws, awal, 1, ["Bulan"] + [lab for lab, _lo, _hi in MAG_BULAN] + ["Jumlah"],
               [[BULAN_SINGKAT[m]] + [mb[k][m] for k in range(len(MAG_BULAN))] + [s["month"][m]] for m in range(12)],
               ["Jumlah"] + [sum(x) for x in mb] + [s["n"]], g)
    _grafik(ws, f"J{awal}", "Per bulan berdasarkan magnitudo",
            Reference(ws, min_col=2, max_col=1 + len(MAG_BULAN), min_row=awal, max_row=awal + 12),
            Reference(ws, min_col=1, min_row=awal + 1, max_row=awal + 12), WARNA_MAG_BULAN, stacked=True)
    r = max(r, awal + 16) + 1

    # 3. Per bulan × kedalaman
    ws.cell(row=r, column=1, value="Jumlah gempabumi per bulan berdasarkan kedalaman").font = g["sub"]
    awal = r + 1
    db = s["depth_bulan"]
    r = _tabel(ws, awal, 1, ["Bulan"] + [lab for lab, _lo, _hi in DEPTH_CLASSES] + ["Jumlah"],
               [[BULAN_SINGKAT[m]] + [db[k][m] for k in range(len(DEPTH_CLASSES))] + [s["month"][m]]
                for m in range(12)],
               ["Jumlah"] + [sum(x) for x in db] + [s["n"]], g)
    _grafik(ws, f"J{awal}", "Per bulan berdasarkan kedalaman",
            Reference(ws, min_col=2, max_col=1 + len(DEPTH_CLASSES), min_row=awal, max_row=awal + 12),
            Reference(ws, min_col=1, min_row=awal + 1, max_row=awal + 12), WARNA_KEDALAMAN, stacked=True)
    r = max(r, awal + 16) + 1

    # 4. Distribusi magnitudo dan kedalaman
    for nama, dist, warna in (("magnitudo", s["mag_dist"], ["3B7DC4"]), ("kedalaman", s["depth_dist"], ["D64545"])):
        ws.cell(row=r, column=1, value=f"Distribusi gempabumi berdasarkan {nama}").font = g["sub"]
        awal = r + 1
        n = s["n"] or 1
        r = _tabel(ws, awal, 1, ["Kelas", "Jumlah", "Persen (%)"],
                   [[lab, v, round(100 * v / n, 1)] for lab, v in dist], ["Jumlah", s["n"], 100.0 if s["n"] else 0], g)
        _grafik(ws, f"J{awal}", f"Berdasarkan {nama}", Reference(ws, min_col=2, min_row=awal, max_row=awal + len(dist)),
                Reference(ws, min_col=1, min_row=awal + 1, max_row=awal + len(dist)), warna, horizontal=True,
                height=5.5)
        r = max(r, awal + 12) + 1
    return r


def _ringkasan(ws, d, g):
    ws["A1"] = f"Buletin Gempabumi Tahunan {d['year']} — Stasiun Geofisika Kelas I Jayapura"
    ws["A1"].font = g["judul"]
    ws["A2"] = (f"Sumber: {d['sumber_desc']}; wilayah Provinsi Papua, Papua Pegunungan, Papua Selatan beserta laut "
                f"hingga {d['laut_km']} km dari garis pantai, serta Papua Nugini di sekitar perbatasan.")
    ws["A2"].font = g["catatan"]
    ws["A3"] = f"Dibuat {datetime.datetime.now(WIT):%d-%m-%Y %H:%M} WIT"
    ws["A3"].font = g["catatan"]
    ws.column_dimensions["A"].width = 34
    for col in "BCDE":
        ws.column_dimensions[col].width = 18
    ws.column_dimensions["F"].width = 44
    b = d["biggest"]
    rows = [["Jumlah gempabumi", d["n"]], ["Episenter darat", d["darat"]], ["Episenter laut", d["laut"]],
            ["Gempabumi M ≥ 5", dict(d["mag_dist"]).get("M ≥ 5,0", 0)],
            ["Magnitudo terkecil", d["mag_min"]], ["Magnitudo terbesar", d["mag_max"]],
            ["Gempabumi terbesar (UTC)", f"{b['time']} · M {b['mag']} · {b['location']}" if b else "–"],
            ["Bulan teraktif", f"{d['busiest']['bulan']} ({d['busiest']['n']} kejadian)" if d["busiest"] else "–"],
            ["Gempabumi dirasakan", len(d["felt"])]]
    r = _tabel(ws, 5, 1, ["Uraian", "Nilai"], rows, g=g) + 1
    ws.cell(row=r, column=1, value="Jumlah gempabumi per wilayah").font = g["sub"]
    awal = r + 1
    r = _tabel(ws, awal, 1, ["Wilayah", "Darat", f"Laut (≤ {d['laut_km']} km)", "Jumlah"],
               [[p["nama"], p["darat"], p["laut"], p["total"]] for p in d["provinsi"]],
               ["Jumlah", d["darat"], d["laut"], d["n"]], g)
    from openpyxl.chart import Reference
    _grafik(ws, f"G{awal}", "Gempabumi per wilayah (darat dan laut)",
            Reference(ws, min_col=2, max_col=3, min_row=awal, max_row=awal + len(d["provinsi"])),
            Reference(ws, min_col=1, min_row=awal + 1, max_row=awal + len(d["provinsi"])), ["8B5E34", "3B7DC4"],
            height=6.5)
    r = max(r, awal + 13) + 1
    if d.get("dikecualikan"):
        ws.cell(row=r, column=1, value="Kejadian yang dikecualikan dari buletin").font = g["sub"]
        _tabel(ws, r + 1, 1, ["Waktu (UTC)", "Magnitudo", "Kedalaman (km)", "Lintang", "Bujur", "Lokasi"],
               [[e["time"], e["mag"], e["depth"], e["lat"], e["lon"], e["location"]] for e in d["dikecualikan"]], g=g)


def _kelas_kedalaman(depth):
    return next((lab for lab, lo, hi in DEPTH_CLASSES if (lo is None or depth >= lo) and (hi is None or depth < hi)),
                "")


def _daftar(ws, d, g):
    header = ["No", "Waktu (UTC)", "Waktu (WIT)", "Lintang", "Bujur", "Magnitudo", "Kedalaman (km)",
              "Kelas kedalaman", "Lokasi", "Wilayah", "Darat/Laut"]
    rows = []
    for i, e in enumerate(d["events"], 1):
        utc = datetime.datetime.fromisoformat(str(e["time"])[:19]).replace(tzinfo=datetime.timezone.utc)
        rows.append([i, utc.replace(tzinfo=None), utc.astimezone(WIT).replace(tzinfo=None), round(e["lat"], 3),
                     round(e["lon"], 3), round(e["mag"], 1), round(e["depth"], 1), _kelas_kedalaman(e["depth"]),
                     e["location"], e["provinsi"], e["zona"]])
    _tabel(ws, 1, 1, header, rows, g=g)
    for r in range(2, len(rows) + 2):
        for col in (2, 3):
            ws.cell(row=r, column=col).number_format = "yyyy-mm-dd hh:mm:ss"
    for col, w in zip("ABCDEFGHIJK", (6, 20, 20, 9, 9, 11, 14, 20, 44, 18, 11)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = f"A1:K{len(rows) + 1}"


def _dirasakan(ws, d, g):
    header = ["No", "Tanggal", "Waktu (WIT)", "Lintang", "Bujur", "Magnitudo", "Kedalaman (km)", "Lokasi",
              "Dirasakan (MMI)", "Wilayah", "Shakemap"]
    rows = [[f["no"], f"{f['tanggal']} {d['year']}", f["time_wit"][11:19], f["lat"], f["lon"], f["mag"], f["depth"],
             f["lokasi"], f["dirasakan"] or "", f.get("provinsi", ""), "ada" if f.get("is_shakemap") else "belum"]
            for f in d["felt"]]
    _tabel(ws, 1, 1, header, rows, g=g)
    for col, w in zip("ABCDEFGHIJK", (5, 18, 12, 9, 9, 11, 14, 46, 40, 18, 10)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"


def buat(d, path):
    """Tulis berkas Excel edisi ke `path`."""
    from openpyxl import Workbook
    g = _gaya()
    wb = Workbook()
    wb.active.title = "Ringkasan"                 # nama lembar sebelum grafik: rujukan data memakai nama ini
    _ringkasan(wb.active, d, g)
    _daftar(wb.create_sheet("Daftar Kejadian"), d, g)
    _dirasakan(wb.create_sheet("Gempabumi Dirasakan"), d, g)
    _statistik(wb.create_sheet("Statistik"), d,
               f"Statistik gempabumi Papua, Papua Pegunungan, dan Papua Selatan tahun {d['year']}", g)
    for p in d.get("per_provinsi", []):
        _statistik(wb.create_sheet(p["nama"][:31]), p, f"Statistik gempabumi Provinsi {p['nama']} tahun {d['year']}",
                   g)
    for ws in wb.worksheets:                      # cetak: selebar satu halaman, mendatar
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
    part = path.with_suffix(".part.xlsx")
    wb.save(str(part))
    part.replace(path)
