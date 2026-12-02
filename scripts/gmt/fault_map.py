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
STYLE = {  # tipe: (pena, label legenda)
    "naik": ("1.3p,#d7191c", "Sesar naik"),
    "turun": ("1.3p,#1f5fbf", "Sesar turun"),
    "geser": ("1.3p,#1a7f37", "Sesar geser"),
    "konteks": ("0.5p,gray45", "Sesar di luar wilayah Papua"),
}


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
            sub += [line for line in parts if any(w - 1 <= x <= e + 1 and s - 1 <= y <= n + 1 for x, y in line)]
    if sub:
        fig.plot(data=str(write_segments(sub, tmp / "sub.gmt")), pen="2p,purple")

    # Sesar: konteks dulu, lalu sesar Papua per tipe
    for tipe in ("konteks", "geser", "turun", "naik"):
        lines = [f["coords"] for f in cfg["faults"] if f["tipe"] == tipe]
        if lines:
            fig.plot(data=str(write_segments(lines, tmp / f"{tipe}.gmt")), pen=STYLE[tipe][0])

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
    for tipe in ("naik", "turun", "geser"):
        rows.append(f"S 0.3c - 0.55c - {STYLE[tipe][0]} 0.75c {STYLE[tipe][1]}")
    rows.append("S 0.3c - 0.55c - 2p,purple 0.75c Zona subduksi (palung)")
    rows.append(f"S 0.3c - 0.55c - {STYLE['konteks'][0]} 0.75c {STYLE['konteks'][1]}")
    rows.append("S 0.3c - 0.55c - 0.9p,gray15,- 0.75c Batas provinsi")
    rows.append("S 0.3c c 0.3c white 0.5p,black 0.75c Nomor segmen (lihat tabel)")
    leg.write_text("\n".join(rows) + "\n")
    fig.legend(spec=str(leg), position="jBL+o0.3c/0.3c+w5.6c", box="+gwhite@10+p0.4p,gray40+r")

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
