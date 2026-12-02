"""Hapus / ganti latar foto (Utilitas › Gambar) dengan model segmentasi IS-Net (DIS, isnet-general-use).

Model ONNX (±170 MB) tidak disimpan di git: unduh dengan `python manage.py utilitas_unduh_model`
ke settings.UTILITAS_LATAR_MODEL (bawaan BASE_DIR/ml_models/isnet-general-use.onnx); SHA-256 diperiksa.
Pra/pasca-proses mengikuti rembg (DisSession) tanpa memakai paketnya: masukan 1024×1024, dinormalisasi
mean (0.485, 0.456, 0.406) / std 1, keluaran dinormalisasi min–max lalu diperbesar ke ukuran asli.
Dijalankan di worker Celery; satu sesi ONNX per proses worker (dimuat saat pertama dipakai).
"""
import io
from functools import lru_cache
from pathlib import Path

from django.conf import settings

MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx"
MODEL_SHA256 = "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a"
UKURAN_MODEL = 1024
MAKS_PIKSEL = 30_000_000
SISI_KELUARAN = 4000             # foto lebih besar dikecilkan dulu (hemat memori, tetap tajam)
WARNA = {"merah": "#d00000", "biru": "#1565c0", "putih": "#ffffff"}
BLUR = {"ringan": 70, "sedang": 45, "kuat": 25}    # jari-jari = sisi terpanjang / nilai ini


def model_path():
    return Path(getattr(settings, "UTILITAS_LATAR_MODEL", "") or Path(settings.BASE_DIR) / "ml_models" /
                "isnet-general-use.onnx")


def tersedia():
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        return False
    return model_path().is_file()


@lru_cache(maxsize=1)
def _sesi():
    import onnxruntime as ort
    opsi = ort.SessionOptions()
    opsi.intra_op_num_threads = 2            # beberapa worker Celery bisa jalan bersamaan
    opsi.inter_op_num_threads = 1
    return ort.InferenceSession(str(model_path()), sess_options=opsi, providers=["CPUExecutionProvider"])


def mask(im):
    """Mask latar depan (mode 'L', ukuran sama dengan im) dari foto RGB."""
    import numpy as np
    from PIL import Image
    kecil = im.convert("RGB").resize((UKURAN_MODEL, UKURAN_MODEL), Image.BILINEAR)
    x = np.asarray(kecil, dtype=np.float32)
    x = x / max(float(x.max()), 1e-6)
    x = (x - np.array([0.485, 0.456, 0.406], dtype=np.float32)) / np.array([1.0, 1.0, 1.0], dtype=np.float32)
    x = x.transpose(2, 0, 1)[None, ...]
    sesi = _sesi()
    pred = sesi.run(None, {sesi.get_inputs()[0].name: x})[0][0, 0]
    mi, ma = float(pred.min()), float(pred.max())
    pred = (pred - mi) / max(ma - mi, 1e-6)
    m = Image.fromarray((pred * 255).clip(0, 255).astype("uint8"), "L")
    return m.resize(im.size, Image.LANCZOS)


def _hex(warna):
    w = (warna or "").strip().lower()
    w = WARNA.get(w, w)
    if len(w) == 7 and w.startswith("#") and all(c in "0123456789abcdef" for c in w[1:]):
        return w
    return None


def _jpeg(im):
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=94, optimize=True, subsampling=0)
    return buf.getvalue()


def proses(im, mode, warna=None, latar=None, blur="sedang"):
    """Kembalikan (bytes, ekstensi). im: foto RGB; latar: gambar latar (PIL) untuk mode 'gambar'."""
    from PIL import Image, ImageFilter, ImageOps
    if im.width * im.height > MAKS_PIKSEL:
        raise ValueError("Foto terlalu besar (lebih dari 30 megapiksel).")
    if max(im.size) > SISI_KELUARAN:
        im = im.copy()
        im.thumbnail((SISI_KELUARAN, SISI_KELUARAN), Image.LANCZOS)
    m = mask(im)
    if mode == "transparan":
        out = im.convert("RGBA")
        out.putalpha(m)
        buf = io.BytesIO()
        out.save(buf, "PNG", compress_level=6)
        return buf.getvalue(), ".png"
    if mode == "warna":
        hexw = _hex(warna)
        if not hexw:
            raise ValueError("Warna latar tidak valid.")
        bg = Image.new("RGB", im.size, hexw)
    elif mode == "gambar":
        if latar is None:
            raise ValueError("Unggah gambar latar baru terlebih dahulu.")
        bg = ImageOps.fit(latar.convert("RGB"), im.size, Image.LANCZOS)
    elif mode == "blur":
        bg = im.convert("RGB").filter(ImageFilter.GaussianBlur(max(im.size) / BLUR.get(blur, 45)))
    else:
        raise ValueError("Pilihan latar tidak dikenal.")
    return _jpeg(Image.composite(im.convert("RGB"), bg, m)), ".jpg"
