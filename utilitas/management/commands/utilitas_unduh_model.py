"""Unduh model penghapus latar (IS-Net, ±170 MB) ke settings.UTILITAS_LATAR_MODEL dan periksa SHA-256."""
import hashlib
import shutil
import tempfile
import urllib.request

from django.core.management.base import BaseCommand, CommandError

from utilitas import latar


class Command(BaseCommand):
    help = "Unduh model ONNX penghapus latar foto (Utilitas › Hapus & Ganti Latar)."

    def handle(self, *args, **opts):
        tujuan = latar.model_path()
        if tujuan.is_file() and self._sha(tujuan) == latar.MODEL_SHA256:
            self.stdout.write(f"Model sudah ada dan cocok: {tujuan}")
            return
        tujuan.parent.mkdir(parents=True, exist_ok=True)
        self.stdout.write(f"Mengunduh {latar.MODEL_URL} …")
        with tempfile.NamedTemporaryFile(dir=tujuan.parent, delete=False) as tmp:
            with urllib.request.urlopen(latar.MODEL_URL, timeout=60) as resp:
                shutil.copyfileobj(resp, tmp, 1 << 20)
        sha = self._sha(tmp.name)
        if sha != latar.MODEL_SHA256:
            shutil.os.unlink(tmp.name)
            raise CommandError(f"SHA-256 tidak cocok ({sha}); berkas dibuang.")
        shutil.os.replace(tmp.name, tujuan)
        self.stdout.write(self.style.SUCCESS(f"Model tersimpan: {tujuan}"))

    @staticmethod
    def _sha(path):
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for blok in iter(lambda: f.read(1 << 20), b""):
                h.update(blok)
        return h.hexdigest()
