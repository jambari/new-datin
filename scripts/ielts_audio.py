#!/usr/bin/env python3
"""Buat audio Listening dan pertanyaan penguji Speaking untuk IELTS Practice dengan Piper TTS (luring).

Dijalankan di mesin pengembang, BUKAN di produksi dan bukan dari venv aplikasi:

    python3 -m venv ~/ielts-tts/venv && ~/ielts-tts/venv/bin/pip install piper-tts imageio-ffmpeg
    # unduh model suara (.onnx + .onnx.json) dari https://huggingface.co/rhasspy/piper-voices ke ~/ielts-tts/voices:
    #   en_GB-cori-high (domain publik), en_GB-alba-medium (CC BY 4.0), en_GB-vctk-medium (CC BY 4.0),
    #   en_US-john-medium, en_US-kristin-medium, en_US-norman-medium (domain publik), en_US-joe-medium (CC0)
    ~/ielts-tts/venv/bin/python scripts/ielts_audio.py [--suara ~/ielts-tts/voices] [NOMOR ...]

Hasil: media/ielts/audio/*.mp3 dan ielts/data/audio.json (manifes, ikut di-commit). Klip yang sidik naskahnya
tidak berubah dilewati. Salin media/ielts/ ke MEDIA_ROOT produksi, lalu jalankan `manage.py muat_ielts`.

Kode suara di JSON: "cori", "alba", "john", "kristin", "norman", "joe", atau "vctk:p226" (pembicara VCTK).
"""
import argparse
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

AKAR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AKAR))
from ielts import naskah  # noqa: E402  (tanpa Django)

DATA = AKAR / 'ielts' / 'data'
KELUAR = AKAR / 'media' / 'ielts' / 'audio'
MODEL = {'cori': 'en_GB-cori-high', 'alba': 'en_GB-alba-medium', 'vctk': 'en_GB-vctk-medium',
         'john': 'en_US-john-medium', 'kristin': 'en_US-kristin-medium', 'norman': 'en_US-norman-medium',
         'joe': 'en_US-joe-medium'}
SR = 22050
JEDA_GILIRAN = 0.45     # detik antar-giliran bicara
TARGET_RMS = 0.075      # kerasnya setiap kalimat disamakan, karena tiap model suara berbeda


class Suara:
    def __init__(self, folder):
        self.folder = Path(folder).expanduser()
        self.muat = {}

    def _model(self, nama):
        if nama not in self.muat:
            from piper_tts import PiperVoice
            self.muat[nama] = PiperVoice.load(str(self.folder / f'{MODEL[nama]}.onnx'))
        return self.muat[nama]

    def ucap(self, kode, teks, laju=1.0):
        from piper_tts import SynthesisConfig
        nama, _, spk = kode.partition(':')
        v = self._model(nama)
        cfg = SynthesisConfig(speaker_id=v.config.speaker_id_map[spk] if spk else None, length_scale=laju,
                              sentence_silence=0.3)
        pot = [c.audio_int16_array for c in v.synthesize(teks, syn_config=cfg)]
        x = np.concatenate(pot).astype(np.float32) / 32768 if pot else np.zeros(1, np.float32)
        rms = float(np.sqrt(np.mean(x ** 2))) or 1.0
        return np.clip(x * (TARGET_RMS / rms), -0.97, 0.97)


def diam(detik):
    return np.zeros(int(SR * detik), np.float32)


def ffmpeg():
    from shutil import which
    if which('ffmpeg'):
        return 'ffmpeg'
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def simpan_mp3(x, tujuan):
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    tmp = tujuan.with_suffix('.wav')
    with wave.open(str(tmp), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype('<i2').tobytes())
    subprocess.run([ffmpeg(), '-y', '-loglevel', 'error', '-i', str(tmp), '-ac', '1', '-ar', str(SR),
                    '-codec:a', 'libmp3lame', '-b:a', '48k', str(tujuan)], check=True)
    tmp.unlink()
    return round(len(x) / SR)


def buat_listening(s, pembicara, baris):
    laju = {k: v.get('laju', 1.0) for k, v in pembicara.items()}
    bagian = [diam(0.6)]
    for kode, isi in baris:
        if kode == 'jeda':
            bagian.append(diam(float(isi)))
            continue
        bagian.append(s.ucap(pembicara[kode]['suara'], isi, laju[kode]))
        bagian.append(diam(JEDA_GILIRAN))
    bagian.append(diam(1.0))
    return np.concatenate(bagian)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('nomor', nargs='*', type=int, help='Hanya ujian bernomor ini.')
    ap.add_argument('--suara', default='~/ielts-tts/voices', help='Folder model suara Piper.')
    a = ap.parse_args()
    s = Suara(a.suara)
    mf = DATA / 'audio.json'
    manifes = json.loads(mf.read_text()) if mf.exists() else {}
    for f in sorted(DATA.glob('ujian-*.json')):
        u = json.loads(f.read_text())
        if a.nomor and u['nomor'] not in a.nomor:
            continue
        kerja = []
        for kunci, sidik, pembicara, baris in naskah.klip_listening(u):
            kerja.append((kunci, sidik, lambda p=pembicara, b=baris: buat_listening(s, p, b)))
        penguji = u.get('penguji', 'vctk:p226')
        for kunci, sidik, teks in naskah.klip_speaking(u):
            kerja.append((kunci, sidik, lambda t=teks: np.concatenate([diam(0.3), s.ucap(penguji, t, 1.05), diam(0.4)])))
        for kunci, sidik, buat in kerja:
            nama = f'ielts/audio/u{kunci.lower()}-{sidik}.mp3'
            lama = manifes.get(kunci)
            if lama and lama['sidik'] == sidik and (AKAR / 'media' / nama).exists():
                continue
            detik = simpan_mp3(buat(), AKAR / 'media' / nama)
            if lama and lama['berkas'] != nama:
                (AKAR / 'media' / lama['berkas']).unlink(missing_ok=True)
            manifes[kunci] = {'berkas': nama, 'sidik': sidik, 'detik': detik}
            mf.write_text(json.dumps(dict(sorted(manifes.items())), indent=1) + '\n')
            print(f'{kunci}: {detik} s → {nama}', flush=True)


if __name__ == '__main__':
    main()
