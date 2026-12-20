"""Soal bergambar SKB (Matematika dan Fisika): bangun ruang/datar, grafik, rangkaian listrik, dan diagram gaya.

Setiap gambar adalah daftar primitif sederhana pada kanvas LEBAR × TINGGI (y ke bawah), lalu dirender menjadi:
  * SVG untuk halaman web (svg());
  * reportlab Drawing untuk PDF pembahasan (drawing()), tanpa dependensi tambahan.
Primitif: ("garis", x1, y1, x2, y2, opsi) · ("poli", [(x, y)...], opsi) · ("lingkaran", cx, cy, r, opsi) ·
("elips", cx, cy, rx, ry, opsi) · ("kotak", x, y, w, h, opsi) · ("teks", x, y, s, opsi) · ("panah", x1, y1, x2, y2, opsi)
opsi: putus (garis putus-putus), tebal, isi (warna isi), tutup (poligon tertutup), ukuran, rata (start/middle/end), warna.

Generator mengembalikan (soal, jawaban bulat, alasan, gambar, pengecoh): pengecoh adalah hasil kesalahan umum
(lupa ⅓ pada kerucut, diameter dipakai sebagai jari-jari, paralel dijumlah seperti seri, dll.); nilai yang tidak
bulat/positif diabaikan oleh pemanggil. Teks soal memuat angkanya agar unik per paket.
"""
import math
from xml.sax.saxutils import escape

LEBAR, TINGGI = 320, 200
HITAM, BIRU, MERAH = '#1e293b', '#1d4ed8', '#b91c1c'


# --- render -----------------------------------------------------------------------------------------------

def _panah(x1, y1, x2, y2, k=9):
    a = math.atan2(y2 - y1, x2 - x1)
    return [(x2, y2), (x2 - k * math.cos(a - 0.4), y2 - k * math.sin(a - 0.4)),
            (x2 - k * math.cos(a + 0.4), y2 - k * math.sin(a + 0.4))]


def svg(gambar):
    out = [f'<svg viewBox="0 0 {LEBAR} {TINGGI}" xmlns="http://www.w3.org/2000/svg" role="img" '
           f'style="width:100%;max-width:420px;height:auto;display:block;margin:6px auto" '
           f'font-family="system-ui,sans-serif">']
    for jenis, *a in gambar:
        o = a[-1] if a and isinstance(a[-1], dict) else {}
        warna = o.get('warna', HITAM)
        gaya = (f'stroke="{warna}" stroke-width="{o.get("tebal", 1.6)}" fill="{o.get("isi", "none")}"'
                + (' stroke-dasharray="5 4"' if o.get('putus') else ''))
        if jenis == 'garis':
            out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{a[2]:.1f}" y2="{a[3]:.1f}" {gaya}/>')
        elif jenis == 'poli':
            tag = 'polygon' if o.get('tutup', True) else 'polyline'
            out.append(f'<{tag} points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in a[0])}" {gaya}/>')
        elif jenis == 'lingkaran':
            out.append(f'<circle cx="{a[0]:.1f}" cy="{a[1]:.1f}" r="{a[2]:.1f}" {gaya}/>')
        elif jenis == 'elips':
            out.append(f'<ellipse cx="{a[0]:.1f}" cy="{a[1]:.1f}" rx="{a[2]:.1f}" ry="{a[3]:.1f}" {gaya}/>')
        elif jenis == 'kotak':
            out.append(f'<rect x="{a[0]:.1f}" y="{a[1]:.1f}" width="{a[2]:.1f}" height="{a[3]:.1f}" {gaya}/>')
        elif jenis == 'panah':
            out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{a[2]:.1f}" y2="{a[3]:.1f}" {gaya}/>')
            ujung = " ".join(f"{x:.1f},{y:.1f}" for x, y in _panah(*a[:4]))
            out.append(f'<polygon points="{ujung}" fill="{warna}" stroke="none"/>')
        elif jenis == 'teks':
            out.append(f'<text x="{a[0]:.1f}" y="{a[1]:.1f}" font-size="{o.get("ukuran", 13)}" fill="{warna}" '
                       f'text-anchor="{o.get("rata", "middle")}">{escape(str(a[2]))}</text>')
    return ''.join(out) + '</svg>'


def drawing(gambar, skala=0.75):
    """reportlab Drawing (flowable) dari gambar yang sama; sumbu y dibalik."""
    from reportlab.graphics.shapes import Circle, Drawing, Ellipse, Line, PolyLine, Polygon, Rect, String
    from reportlab.lib import colors

    from isoseismal.pdf import FONT, _fonts
    _fonts()
    d = Drawing(LEBAR * skala, TINGGI * skala)
    Y = lambda y: (TINGGI - y) * skala
    X = lambda x: x * skala
    for jenis, *a in gambar:
        o = a[-1] if a and isinstance(a[-1], dict) else {}
        w = colors.HexColor(o.get('warna', HITAM))
        isi = colors.HexColor(o['isi']) if o.get('isi', 'none') not in ('none', 'white') else (
            colors.white if o.get('isi') == 'white' else None)
        umum = dict(strokeColor=w, strokeWidth=o.get('tebal', 1.6) * skala,
                    strokeDashArray=[4, 3] if o.get('putus') else None)
        if jenis in ('garis', 'panah'):
            d.add(Line(X(a[0]), Y(a[1]), X(a[2]), Y(a[3]), **umum))
            if jenis == 'panah':
                d.add(Polygon([v for x, y in _panah(*a[:4]) for v in (X(x), Y(y))], fillColor=w, strokeColor=None))
        elif jenis == 'poli':
            titik = [v for x, y in a[0] for v in (X(x), Y(y))]
            if o.get('tutup', True):
                d.add(Polygon(titik, fillColor=isi, **umum))
            else:
                d.add(PolyLine(titik, **umum))
        elif jenis == 'lingkaran':
            d.add(Circle(X(a[0]), Y(a[1]), a[2] * skala, fillColor=isi, **umum))
        elif jenis == 'elips':
            d.add(Ellipse(X(a[0]), Y(a[1]), a[2] * skala, a[3] * skala, fillColor=isi, **umum))
        elif jenis == 'kotak':
            d.add(Rect(X(a[0]), Y(a[1] + a[3]), a[2] * skala, a[3] * skala, fillColor=isi, **umum))
        elif jenis == 'teks':
            d.add(String(X(a[0]), Y(a[1]), str(a[2]), fontName=FONT, fontSize=o.get('ukuran', 13) * skala,
                         fillColor=w, textAnchor=o.get('rata', 'middle')))
    return d


def _bagi(a, b):
    """a/b bila habis dibagi, selain itu None (pengecoh harus bilangan bulat)."""
    return a // b if b and a % b == 0 else None


def _busur(cx, cy, r, a1, a2, n=16):
    """Titik busur (derajat, berlawanan jarum jam di layar = y ke atas)."""
    return [(cx + r * math.cos(math.radians(a1 + (a2 - a1) * k / n)),
             cy - r * math.sin(math.radians(a1 + (a2 - a1) * k / n))) for k in range(n + 1)]


# --- Matematika -------------------------------------------------------------------------------------------

def balok(n):
    p, l, t = 4 + n % 7, 2 + n % 4, 3 + n % 5
    g = [("kotak", 40, 70, 170, 100, {}),
         ("poli", [(40, 70), (100, 25), (270, 25), (210, 70)], {}),
         ("poli", [(210, 70), (270, 25), (270, 125), (210, 170)], {}),
         ("garis", 100, 125, 40, 170, {"putus": True}), ("garis", 100, 125, 100, 25, {"putus": True}),
         ("garis", 100, 125, 270, 125, {"putus": True}),
         ("teks", 125, 190, f"{p} cm", {}), ("teks", 22, 124, f"{t} cm", {}), ("teks", 262, 160, f"{l} cm", {})]
    return (f"Balok pada gambar berukuran {p} cm × {l} cm × {t} cm. Volumenya (cm³)?", p * l * t,
            "Volume balok = panjang × lebar × tinggi.", g,
            [2 * (p * l + p * t + l * t), p * l, 4 * (p + l + t), p * l * t // 2, p * l + t])


def tabung(n):
    r, t = 7 * (1 + n % 2), 4 + n % 9
    depan = [(160 + 70 * math.cos(math.radians(a)), 165 + 18 * math.sin(math.radians(a))) for a in range(0, 181, 10)]
    g = [("elips", 160, 40, 70, 18, {}), ("elips", 160, 165, 70, 18, {"putus": True}),
         ("poli", depan, {"tutup": False}), ("garis", 90, 40, 90, 165, {}), ("garis", 230, 40, 230, 165, {}),
         ("garis", 160, 40, 230, 40, {"warna": BIRU}), ("teks", 195, 34, f"r = {r} cm", {"warna": BIRU, "ukuran": 12}),
         ("teks", 240, 108, f"t = {t} cm", {"rata": "start"})]
    return (f"Tabung pada gambar berjari-jari {r} cm dan tinggi {t} cm. Volumenya (cm³), dengan π = 22/7?",
            22 * r * r * t // 7, "Volume tabung = πr²t.", g,
            [88 * r * r * t // 7, 44 * r * t // 7, 22 * r * t // 7, 22 * r * r * t // 21, 22 * r * r // 7])


def kerucut(n):
    r, t = 7, 3 * (2 + n % 6)
    depan = [(160 + 75 * math.cos(math.radians(a)), 165 + 20 * math.sin(math.radians(a))) for a in range(0, 181, 10)]
    g = [("elips", 160, 165, 75, 20, {"putus": True}), ("poli", depan, {"tutup": False}),
         ("garis", 160, 20, 85, 165, {}), ("garis", 160, 20, 235, 165, {}),
         ("garis", 160, 20, 160, 165, {"putus": True, "warna": BIRU}), ("garis", 160, 165, 235, 165, {"warna": BIRU}),
         ("teks", 228, 92, f"t = {t} cm", {"rata": "start", "warna": BIRU}),
         ("teks", 198, 197, f"r = {r} cm", {"warna": BIRU, "ukuran": 12})]
    return (f"Kerucut pada gambar berjari-jari {r} cm dan tinggi {t} cm. Volumenya (cm³), dengan π = 22/7?",
            22 * r * r * t // 21, "Volume kerucut = ⅓πr²t.", g,
            [22 * r * r * t // 7, 88 * r * r * t // 21, 11 * r * r * t // 7, 22 * r * t // 21, 22 * r * r * t // 14])


def segitiga(n):
    a, b, c = [(3, 4, 5), (6, 8, 10), (5, 12, 13), (8, 15, 17), (9, 12, 15), (7, 24, 25), (12, 16, 20)][n % 7]
    g = [("poli", [(50, 170), (260, 170), (50, 40)], {}), ("poli", [(50, 156), (64, 156), (64, 170)], {"tutup": False}),
         ("teks", 155, 190, f"{b} cm", {}), ("teks", 40, 110, f"{a} cm", {"rata": "end"}),
         ("teks", 165, 98, "x", {"warna": MERAH, "ukuran": 15})]
    return (f"Segitiga siku-siku pada gambar memiliki sisi siku {a} cm dan {b} cm. Panjang sisi miring x (cm)?",
            c, f"Teorema Pythagoras: x = √({a}² + {b}²) = {c}.", g,
            [a + b, a * b // 2, a * a + b * b, b - a, c + 2])


def trapesium(n):
    a, b, t = 10 + 2 * (n % 5), 4 + 2 * (n % 3), 3 + n % 6
    g = [("poli", [(40, 160), (280, 160), (215, 60), (105, 60)], {}),
         ("garis", 150, 60, 150, 160, {"putus": True, "warna": BIRU}),
         ("teks", 160, 180, f"{a} cm", {}), ("teks", 160, 52, f"{b} cm", {}),
         ("teks", 157, 114, f"{t} cm", {"rata": "start", "warna": BIRU})]
    return (f"Trapesium pada gambar memiliki sisi sejajar {a} cm dan {b} cm dengan tinggi {t} cm. Luasnya (cm²)?",
            (a + b) * t // 2, "Luas trapesium = ½ × jumlah sisi sejajar × tinggi.", g,
            [(a + b) * t, a * t, b * t, (a + b) // 2 + t, a * b // 2])


def garis_lurus(n):
    m, c = 1 + n % 3, 1 + n % 4
    sx, sy, ox, oy = 26, 13, 60, 180
    P = lambda x, y: (ox + x * sx, oy - y * sy)
    g = [("garis", ox, oy, 300, oy, {}), ("garis", ox, oy, ox, 15, {}),
         ("teks", 305, oy + 4, "x", {"rata": "start"}), ("teks", ox, 12, "y", {})]
    for k in range(1, 9):
        g.append(("garis", *P(k, 0), P(k, 0)[0], P(k, 0)[1] + 4, {"tebal": 1}))
    x2 = 2
    akhir = min(8, (12 - c) / m)
    g += [("garis", *P(0, c), *P(akhir, c + m * akhir), {"warna": BIRU, "tebal": 2.2}),
          ("lingkaran", *P(0, c), 3.5, {"isi": MERAH, "warna": MERAH}),
          ("lingkaran", *P(x2, c + m * x2), 3.5, {"isi": MERAH, "warna": MERAH}),
          ("teks", P(0, c)[0] - 6, P(0, c)[1] + 4, f"(0, {c})", {"rata": "end", "ukuran": 12}),
          ("teks", P(x2, c + m * x2)[0] + 8, P(x2, c + m * x2)[1] + 4, f"({x2}, {c + m * x2})", {"rata": "start", "ukuran": 12})]
    return (f"Garis lurus pada grafik melalui titik (0, {c}) dan ({x2}, {c + m * x2}). Nilai y saat x = 5?",
            5 * m + c, f"Gradien = ({c + m * x2} − {c}) / {x2} = {m}, sehingga y = {m}x + {c}.", g,
            [5 * m, 5 + c, 5 * m - c, 5 * c + m, 5 * (m + c)])


def sudut_lingkaran(n):
    th = 40 + 20 * (n % 6)
    cx, cy, r = 160, 100, 78
    tA, tB, tC = 270 - th / 2, 270 + th / 2, 90
    pt = lambda a: (cx + r * math.cos(math.radians(a)), cy - r * math.sin(math.radians(a)))
    A, B, C = pt(tA), pt(tB), pt(tC)
    g = [("lingkaran", cx, cy, r, {}), ("garis", cx, cy, *A, {"warna": BIRU}), ("garis", cx, cy, *B, {"warna": BIRU}),
         ("garis", *C, *A, {}), ("garis", *C, *B, {}), ("lingkaran", cx, cy, 2.5, {"isi": HITAM}),
         ("poli", _busur(cx, cy, 16, tA, tB), {"tutup": False, "warna": BIRU}),
         ("teks", cx + 4, cy + 34, f"{th}°", {"warna": BIRU, "ukuran": 12}), ("teks", cx + 10, cy - 4, "O", {"ukuran": 12}),
         ("teks", A[0] - 8, A[1] + 12, "A", {}), ("teks", B[0] + 8, B[1] + 12, "B", {}), ("teks", C[0], C[1] - 6, "C", {}),
         ("teks", C[0], C[1] + 26, "?", {"warna": MERAH})]
    return (f"Pada lingkaran berpusat O, besar sudut pusat AOB = {th}°. Besar sudut keliling ACB (°)?", th // 2,
            "Sudut keliling yang menghadap busur yang sama besarnya setengah sudut pusat.", g,
            [th, 2 * th, 180 - th, 90 - th // 2, 180 - th // 2])


# --- Fisika -----------------------------------------------------------------------------------------------

def rangkaian(n):
    k, r3, i = 1 + n % 3, 1 + n % 4, 1 + n % 3
    r1 = 2 * k
    v = i * (k + r3)
    g = [("garis", 40, 40, 255, 40, {}), ("garis", 40, 170, 255, 170, {}),
         ("garis", 40, 40, 40, 96, {}), ("garis", 40, 110, 40, 170, {}),
         ("garis", 22, 96, 58, 96, {"tebal": 2.4}), ("garis", 31, 110, 49, 110, {"tebal": 4}),
         ("teks", 64, 108, f"{v} V", {"rata": "start"}),
         ("garis", 200, 40, 200, 170, {}), ("garis", 255, 40, 255, 170, {}),
         ("kotak", 94, 32, 52, 16, {"isi": "white"}), ("teks", 120, 26, f"R3 = {r3} Ω", {"ukuran": 12}),
         ("kotak", 192, 82, 16, 46, {"isi": "white"}), ("teks", 186, 101, "R1", {"rata": "end", "ukuran": 12}),
         ("teks", 186, 116, f"{r1} Ω", {"rata": "end", "ukuran": 12}),
         ("kotak", 247, 82, 16, 46, {"isi": "white"}), ("teks", 269, 101, "R2", {"rata": "start", "ukuran": 12}),
         ("teks", 269, 116, f"{r1} Ω", {"rata": "start", "ukuran": 12}),
         ("lingkaran", 200, 40, 2.5, {"isi": HITAM}), ("lingkaran", 200, 170, 2.5, {"isi": HITAM})]
    return (f"Pada rangkaian di gambar, baterai {v} V terhubung ke R3 = {r3} Ω yang diseri dengan R1 = R2 = {r1} Ω "
            f"tersusun paralel. Arus total (A)?", i,
            f"R1 ∥ R2 = {r1}/2 = {k} Ω; R total = {k} + {r3} = {k + r3} Ω; I = {v}/{k + r3} = {i} A.", g,
            [_bagi(v, 2 * r1 + r3), _bagi(v, r3), _bagi(v, r1 + r3), _bagi(v, k), v, i * 2])


def bidang_miring(n):
    th, s = [(30, 0.5), (37, 0.6), (53, 0.8)][n % 3]
    m = 2 + n % 9
    x0, y0 = 40, 170
    tinggi = min(240 * math.tan(math.radians(th)), 140)
    L = tinggi / math.tan(math.radians(th))
    puncak = (x0 + L, y0 - tinggi)
    u = (math.cos(math.radians(th)), -math.sin(math.radians(th)))       # arah sejajar bidang, naik
    nrm = (-math.sin(math.radians(th)), -math.cos(math.radians(th)))    # tegak lurus bidang, keluar
    c0 = (x0 + 0.5 * L, y0 - 0.5 * tinggi)
    w, h = 42, 26
    sudut = [(c0[0] + a * u[0] * w / 2 + b * nrm[0] * h, c0[1] + a * u[1] * w / 2 + b * nrm[1] * h)
             for a, b in ((-1, 0), (1, 0), (1, 1), (-1, 1))]
    g = [("poli", [(x0, y0), (x0 + L, y0), puncak], {}), ("poli", sudut, {"isi": "#dbeafe"}),
         ("teks", sum(p[0] for p in sudut) / 4, sum(p[1] for p in sudut) / 4 + 4, f"{m} kg", {"ukuran": 11}),
         ("poli", _busur(x0, y0, 30, 0, th), {"tutup": False}), ("teks", x0 + 40, y0 - 6, f"{th}°", {"rata": "start", "ukuran": 12}),
         ("teks", x0 + L / 2, y0 + 18, "licin", {"ukuran": 11, "warna": "#64748b"})]
    return (f"Balok {m} kg berada pada bidang miring licin bersudut {th}° seperti gambar (g = 10 m/s², "
            f"sin {th}° = {str(s).replace('.', ',')}). Besar gaya yang menarik balok sejajar bidang (N)?",
            round(m * 10 * s), f"Komponen berat sejajar bidang = m g sin θ = {m} × 10 × {str(s).replace('.', ',')}.", g,
            [10 * m, round(10 * m * math.cos(math.radians(th))), round(m * s), 20 * m * s, round(10 * m * s) + m])


def grafik_vt(n):
    v0, a, T = 2 * (n % 4), 1 + n % 3, 2 * (2 + n % 3)
    v1 = v0 + a * T
    ox, oy, sx = 50, 175, 230 / T
    sy = 140 / max(v1, 1)
    P = lambda t, v: (ox + t * sx, oy - v * sy)
    g = [("garis", ox, oy, 292, oy, {}), ("garis", ox, oy, ox, 15, {}),
         ("teks", 295, oy + 4, "t (s)", {"rata": "start", "ukuran": 11}), ("teks", ox, 12, "v (m/s)", {"ukuran": 12}),
         ("poli", [P(0, 0), P(0, v0), P(T, v1), P(T, 0)], {"isi": "#dbeafe", "warna": BIRU, "tebal": 2.2}),
         ("garis", *P(0, v1), *P(T, v1), {"putus": True, "tebal": 1}),
         ("teks", ox - 6, P(0, v1)[1] + 4, str(v1), {"rata": "end", "ukuran": 12}),
    ] + ([("teks", ox - 6, P(0, v0)[1] + 4, str(v0), {"rata": "end", "ukuran": 12})] if v0 else []) + [
         ("teks", P(T, 0)[0], oy + 16, str(T), {"ukuran": 12}), ("teks", ox, oy + 16, "0", {"ukuran": 12})]
    return (f"Grafik v–t sebuah benda: kecepatan naik beraturan dari {v0} m/s menjadi {v1} m/s dalam {T} s. "
            f"Jarak yang ditempuh (m)?", (v0 + v1) * T // 2,
            "Jarak = luas di bawah grafik v–t (trapesium) = ½ × (v₀ + v₁) × t.", g,
            [v1 * T, (v1 - v0) * T // 2, v1 * T // 2, (v0 + v1) * T, a])


def gaya_balok(n):
    m, a, f2 = 2 + n % 5, 1 + n % 4, 4 + 2 * (n % 4)
    f1 = f2 + m * a
    g = [("garis", 20, 150, 300, 150, {}), ("kotak", 125, 100, 70, 50, {"isi": "#dbeafe"}),
         ("teks", 160, 130, f"{m} kg", {}),
         ("panah", 195, 125, 285, 125, {"warna": MERAH, "tebal": 2.4}), ("teks", 245, 115, f"F₁ = {f1} N", {"warna": MERAH, "ukuran": 12}),
         ("panah", 125, 125, 50, 125, {"warna": BIRU, "tebal": 2.4}), ("teks", 85, 115, f"F₂ = {f2} N", {"warna": BIRU, "ukuran": 12}),
         ("teks", 160, 170, "lantai licin", {"ukuran": 11, "warna": "#64748b"})]
    return (f"Balok {m} kg di lantai licin ditarik F₁ = {f1} N ke kanan dan F₂ = {f2} N ke kiri seperti gambar. "
            f"Percepatan balok (m/s²)?", a, f"a = (F₁ − F₂)/m = ({f1} − {f2})/{m}.", g,
            [_bagi(f1 + f2, m), _bagi(f1, m), f1 - f2, (f1 - f2) * m])


def tuas(n):
    k, f, a = 2 + n % 3, 20 + 10 * (n % 5), 1 + n % 2
    w, b = f * k, a * k
    tot = a + b
    x = lambda d: 40 + d / tot * 240
    xt = x(a)
    g = [("garis", 40, 110, 280, 110, {"tebal": 4}), ("poli", [(xt, 112), (xt - 14, 140), (xt + 14, 140)], {"isi": "#cbd5e1"}),
         ("kotak", 30, 80, 22, 30, {"isi": "#dbeafe"}), ("teks", 41, 74, f"{w} N", {"ukuran": 12}),
         ("panah", 280, 60, 280, 106, {"warna": MERAH, "tebal": 2.2}), ("teks", 280, 52, "F = ?", {"warna": MERAH, "ukuran": 12}),
         ("garis", 41, 160, xt, 160, {"tebal": 1}), ("teks", (41 + xt) / 2, 176, f"{a} m", {"ukuran": 12}),
         ("garis", xt, 160, 280, 160, {"tebal": 1}), ("teks", (xt + 280) / 2, 176, f"{b} m", {"ukuran": 12})]
    return (f"Tuas pada gambar menahan beban {w} N yang berjarak {a} m dari titik tumpu. Gaya F berjarak {b} m dari "
            f"titik tumpu. Besar F agar tuas seimbang (N)?", f,
            f"Keseimbangan momen: {w} × {a} = F × {b}.", g,
            [w * k, w, w * a, _bagi(w * a, a + b), w - f])


def lensa(n):
    f, s, s2 = [(10, 15, 30), (10, 20, 20), (12, 18, 36), (6, 9, 18), (20, 30, 60), (8, 12, 24), (15, 30, 30), (6, 12, 12)][n % 8]
    sk = 120 / max(s, s2)
    cx, cy = 160, 110
    g = [("garis", 10, cy, 310, cy, {"tebal": 1}), ("elips", cx, cy, 7, 70, {"warna": BIRU}),
         ("panah", cx - s * sk, cy, cx - s * sk, cy - 40, {"tebal": 2.4}),
         ("lingkaran", cx - f * sk, cy, 2.5, {"isi": HITAM}), ("lingkaran", cx + f * sk, cy, 2.5, {"isi": HITAM}),
         ("teks", cx - f * sk, cy + 16, "F", {"ukuran": 12}), ("teks", cx + f * sk, cy + 16, "F", {"ukuran": 12}),
         ("teks", cx - s * sk, cy - 46, "benda", {"ukuran": 11}),
         ("teks", cx, cy + 88, f"f = {f} cm", {"warna": BIRU, "ukuran": 12})]
    return (f"Benda diletakkan {s} cm di depan lensa cembung berjarak fokus {f} cm seperti gambar. "
            f"Jarak bayangan (cm)?", s2, f"1/s' = 1/f − 1/s = 1/{f} − 1/{s} = 1/{s2}.", g,
            [_bagi(s * f, s + f), s + f, s - f, 2 * f, s])


MATEMATIKA = (balok, tabung, kerucut, segitiga, trapesium, garis_lurus, sudut_lingkaran)
FISIKA = (rangkaian, bidang_miring, grafik_vt, gaya_balok, tuas, lensa)
