"""Peta sesar aktif wilayah Papua untuk lampiran buletin (dijalankan dengan venv PyGMT terpisah).

Pemakaian:  python fault_map.py input.json output.png

input.json (dibuat buletin/sesar.py):
  title, subtitle, region [W, E, S, N], source_label
  faults     [{coords, tipe: naik|turun|geser|konteks, no, label [lon, lat]}]
  provinces  [{nama, rings, label [lon, lat]}]
  subduction path berkas .js palung subduksi
"""
import json
import sys
import tempfile
from pathlib import Path

import pygmt

SEA = "#a9d3ea"
STYLE = {  # tipe: (warna, tebal, label legenda)
    "naik": ("#d7191c", "1.3p", "Sesar naik"),
    "turun": ("#1f5fbf", "1.3p", "Sesar turun"),
    "geser": ("#1a7f37", "1.3p", "Sesar geser"),
    "konteks": ("gray45", "0.5p", "Sesar di luar wilayah Papua"),
}
SUB = "purple"
# Simbol gigi (front GMT) di sisi KIRI arah garis, seperti peta laporan bulanan (gempa/static/js/pusgen_layer.js):
# sesar naik & palung = segitiga, sesar turun = tick. Data sudah diarahkan oleh scripts/geodata/pusgen_faults_js.py.
FRONT = {"naik": "f0.42c/0.10c+l+t", "turun": "f0.30c/0.13c+l+f", "subduksi": "f0.62c/0.16c+l+t"}


def pen(tipe):
    color, width, _ = STYLE[tipe]
    return f"{width},{color}"


def load_geojson(path):
    text = Path(path).read_text()
    if not path.endswith((".json", ".geojson")):
        text = text[text.index("=") + 1:].strip().rstrip(";")
    data = json.loads(text)
    return data if isinstance(data, list) else [data]


def write_segments(lines, out):
    with open(out, "w") as f:
        for line in lines:
            f.write(">\n" + "".join(f"{x} {y}\n" for x, y in line))
    return out


def main(inp, out):
    cfg = json.loads(Path(inp).read_text())
    region = cfg["region"]
    tmp = Path(tempfile.mkdtemp(prefix="gmt_sesar_"))
    pygmt.config(MAP_FRAME_TYPE="fancy", MAP_FRAME_WIDTH="5p", FORMAT_GEO_MAP="ddd", FONT_ANNOT_PRIMARY="9p",
                 FONT_LABEL="9p", PS_MEDIA="A3")
    fig = pygmt.Figure()
    proj = "M18c"
    relief = pygmt.datasets.load_earth_relief(resolution="01m", region=region)
    pygmt.makecpt(cmap="dem2", series=[0, 5000])
    fig.grdimage(relief, region=region, projection=proj, shading="+a315+nt0.7", cmap=True,
                 frame=["WSne", "xa2f1", "ya2f1"])
    fig.coast(water=SEA, shorelines="0.25p,gray30", resolution="h")
    fig.text(position="TC", text=cfg["title"], offset="0c/1.15c", no_clip=True, font="15p,Helvetica-Bold,black",
             justify="BC")
    fig.text(position="TC", text=cfg["subtitle"], offset="0c/0.55c", no_clip=True, font="8.5p,Helvetica,gray20",
             justify="BC")

    # Batas provinsi (putus-putus) dan nama provinsi
    rings = [r for p in cfg["provinces"] for r in p["rings"]]
    if rings:
        fig.plot(data=str(write_segments(rings, tmp / "prov.gmt")), pen="0.9p,gray15,-")
    for p in cfg["provinces"]:
        fig.text(x=p["label"][0], y=p["label"][1], text=p["nama"].upper(), font="7p,Helvetica-Bold,gray10",
                 fill="white@35", clearance="1.2p/1.2p+tO")

    # Palung subduksi
    sub = []
    w, e, s, n = region
    for fc in load_geojson(cfg["subduction"]):
        for feat in fc.get("features", []):
            g = feat.get("geometry") or {}
            parts = [g["coordinates"]] if g.get("type") == "LineString" else g.get("coordinates", [])
            sub += [(line, (feat.get("properties") or {}).get("gigi")) for line in parts
                    if any(w - 1 <= x <= e + 1 and s - 1 <= y <= n + 1 for x, y in line)]
    plain = [line for line, gigi in sub if not gigi]
    teeth = [line for line, gigi in sub if gigi]
    if plain:
        fig.plot(data=str(write_segments(plain, tmp / "sub.gmt")), pen=f"2p,{SUB}")
    if teeth:
        fig.plot(data=str(write_segments(teeth, tmp / "sub_gigi.gmt")), pen=f"2p,{SUB}", style=FRONT["subduksi"],
                 fill=SUB)

    # Sesar: konteks dulu, lalu sesar Papua per tipe; naik/turun bergigi digambar dengan simbol front
    for tipe in ("konteks", "geser", "turun", "naik"):
        lines = [f["coords"] for f in cfg["faults"] if f["tipe"] == tipe and not f.get("gigi")]
        if lines:
            fig.plot(data=str(write_segments(lines, tmp / f"{tipe}.gmt")), pen=pen(tipe))
        gigi = [f["coords"] for f in cfg["faults"] if f["tipe"] == tipe and f.get("gigi")]
        if gigi:
            fig.plot(data=str(write_segments(gigi, tmp / f"{tipe}_gigi.gmt")), pen=pen(tipe), style=FRONT[tipe],
                     fill=STYLE[tipe][0])

    # Nomor segmen (lingkaran putih)
    num = [f for f in cfg["faults"] if f.get("no")]
    if num:
        fig.plot(x=[f["label"][0] for f in num], y=[f["label"][1] for f in num], style="c0.36c", fill="white",
                 pen="0.5p,black")
        fig.text(x=[f["label"][0] for f in num], y=[f["label"][1] for f in num], text=[str(f["no"]) for f in num],
                 font="5.6p,Helvetica-Bold,black")

    from pygmt.params import Box, Position
    fig.directional_rose(position=Position("TR", cstype="inside", offset=(0.5, 0.5)), width="1.4c", fancy=2,
                         labels=["B", "T", "S", "U"])
    fig.scalebar(length="200k", position=Position("BR", cstype="inside", offset=(0.5, 2.5)), fancy=True,
                 label="km", scale_loc=True, box=Box(fill="white@15", pen="0.3p,gray40", clearance="4p"))

    leg = tmp / "legend.txt"
    rows = ["H 9.5p,Helvetica-Bold Legenda", "D 0p 0.4p", "N 1"]
    rows.append(f"S 0.35c f+l+t 0.6c {STYLE['naik'][0]} {pen('naik')} 0.85c Sesar naik (gigi: sisi blok atas)")
    rows.append(f"S 0.35c f+l+f 0.6c {STYLE['turun'][0]} {pen('turun')} 0.85c Sesar turun (tick: sisi blok turun)")
    rows.append(f"S 0.35c - 0.6c - {pen('geser')} 0.85c Sesar geser")
    rows.append(f"S 0.35c f+l+t 0.6c {SUB} 2p,{SUB} 0.85c Zona subduksi (palung)")
    rows.append(f"S 0.35c - 0.6c - {pen('konteks')} 0.85c {STYLE['konteks'][2]}")
    rows.append("S 0.35c - 0.6c - 0.9p,gray15,- 0.85c Batas provinsi")
    rows.append("S 0.35c c 0.3c white 0.5p,black 0.85c Nomor segmen (lihat tabel)")
    leg.write_text("\n".join(rows) + "\n")
    fig.legend(spec=str(leg), position="jBL+o0.3c/0.3c+w6.4c", box="+gwhite@10+p0.4p,gray40+r")

    with fig.inset(position="jBR+o0.3c/0.3c+w4.4c/1.75c", box="+gwhite+p0.6p,black"):
        fig.coast(region=[94, 146, -11.5, 7], projection="M4.4c", land="gray75", water="white",
                  shorelines="0.1p,gray40", resolution="l")
        fig.plot(x=[w, e, e, w, w], y=[s, s, n, n, s], pen="0.9p,red")

    fig.text(position="BC", text=cfg["source_label"], offset="0c/-0.95c", no_clip=True, font="6.5p,Helvetica,gray25",
             justify="TC")
    fig.text(position="BC", text="Relief: GMT Earth Relief (SRTM15+, Tozer dkk., 2019)", offset="0c/-1.35c",
             no_clip=True, font="6.5p,Helvetica,gray25", justify="TC")
    fig.savefig(out, dpi=220)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
