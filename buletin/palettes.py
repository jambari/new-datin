"""Skema warna buletin: satu skema per bulan (Januari–Desember), hanya untuk halaman isi.

Tiap skema punya warna dasar (`base`, pengganti navy: judul, header tabel, nomor halaman)
dan satu warna aksen per bagian (s1–s6). Lampiran (s7) selalu abu-abu netral.
Semua aksen cukup gelap untuk teks putih (kotak stat, badge, tab tepi).
"""

SECTION_KEYS = ("s1", "s2", "s3", "s4", "s5", "s6")

PALETTES = {
    1: ("Teluk Yos Sudarso", "#0F2C4C", ("#2F5D8C", "#D2561F", "#1C86C2", "#6A4C9C", "#C98A00", "#2E8B57")),
    2: ("Anggrek Hutan", "#3B1E4A", ("#7A3E8E", "#C2410C", "#0E7490", "#9D174D", "#B45309", "#15803D")),
    3: ("Cycloop", "#12372A", ("#2D6A4F", "#B23A48", "#1D6FA3", "#5B4B8A", "#B7791F", "#3F8F5F")),
    4: ("Senja Sentani", "#4A1D1F", ("#9C3D2E", "#D9480F", "#2B6CB0", "#6B46C1", "#B7791F", "#2F855A")),
    5: ("Terumbu Karang", "#0B3B4A", ("#127A8A", "#D9572F", "#2563EB", "#7C3AED", "#B7860B", "#0F8A4F")),
    6: ("Batu Vulkanik", "#22252B", ("#4B5563", "#DC2626", "#0284C7", "#7E22CE", "#D97706", "#16A34A")),
    7: ("Cenderawasih", "#3D2A0A", ("#8A5A13", "#C2410C", "#0369A1", "#86198F", "#B8860B", "#4D7C0F")),
    8: ("Merah Putih", "#3A0D12", ("#7F1D1D", "#DC2626", "#1E40AF", "#6D28D9", "#D97706", "#047857")),
    9: ("Danau Paniai", "#0C2D48", ("#145DA0", "#E4572E", "#1789A0", "#5E548E", "#C9971A", "#2A9D8F")),
    10: ("Kopi Wamena", "#2B1B12", ("#6F4E37", "#C8553D", "#3A7CA5", "#7B5EA7", "#C78400", "#588157")),
    11: ("Badai Tropis", "#1E2A44", ("#3F51B5", "#F4511E", "#0288D1", "#8E24AA", "#C99700", "#43A047")),
    12: ("Natal Papua", "#0E3B2E", ("#5D4037", "#C62828", "#1565C0", "#6A1B9A", "#B8860B", "#2E7D32")),
}
LAMPIRAN = "#5E6B7A"


def _mix(hex_color, other, t):
    """Campur dua warna hex: t=0 → hex_color, t=1 → other."""
    a = [int(hex_color[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(other[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(a, b))


def palette(month):
    """Skema warna bulan `month` sebagai dict siap pakai (CSS, grafik, Word)."""
    name, base, accents = PALETTES[month]
    colors = dict(zip(SECTION_KEYS, accents))
    colors["s7"] = LAMPIRAN
    colors["s0"] = base
    return {
        "name": name,
        "base": base,
        "ink": _mix(base, "#1B2430", 0.7),
        "tint": _mix(base, "#FFFFFF", 0.94),
        "line": _mix(base, "#FFFFFF", 0.84),
        "sections": colors,
    }


def css_vars(pal):
    """Deklarasi :root untuk style.css buletin."""
    s = pal["sections"]
    items = [("--navy", pal["base"]), ("--ink", pal["ink"]), ("--tint", pal["tint"]), ("--line", pal["line"])]
    items += [(f"--{k}", s[k]) for k in ("s1", "s2", "s3", "s4", "s5", "s6", "s7")]
    return ":root{" + "".join(f"{k}:{v};" for k, v in items) + "}"
