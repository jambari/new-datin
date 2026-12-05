"""Kunci audio dan sidik naskah, dipakai bersama oleh `muat_ielts` dan scripts/ielts_audio.py.

Sengaja tanpa impor Django: skrip audio berjalan di virtualenv Piper terpisah, bukan di venv aplikasi.
"""
import hashlib
import json


def sidik(*isi):
    """Sidik 10 karakter dari isi naskah: berubah bila teks/suara berubah, jadi audio lama terdeteksi usang."""
    return hashlib.sha1(json.dumps(isi, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:10]


def kunci_listening(nomor, part):
    return f'{nomor:02d}-L{part}'


def kunci_speaking(nomor, part, ke):
    return f'{nomor:02d}-S{part}-{ke}'


def klip_listening(ujian):
    """[(kunci, sidik, pembicara, naskah)] untuk setiap Part Listening dalam data JSON satu ujian."""
    return [(kunci_listening(ujian['nomor'], p['nomor']), sidik(p['pembicara'], p['naskah']), p['pembicara'], p['naskah'])
            for p in ujian.get('listening', [])]


def klip_speaking(ujian):
    """[(kunci, sidik, teks)] untuk setiap pertanyaan penguji Speaking (dibacakan satu suara penguji)."""
    out = []
    for p in ujian.get('speaking', []):
        for i, teks in enumerate(teks_penguji(p), 1):
            out.append((kunci_speaking(ujian['nomor'], p['nomor'], i), sidik(teks), teks))
    return out


def teks_penguji(part):
    """Kalimat yang diucapkan penguji di satu Part Speaking, berurutan."""
    data = part.get('data', {})
    if part['nomor'] == 2:
        k = data['kartu']
        return [f"Now, I'm going to give you a topic, and I'd like you to talk about it for one to two minutes. "
                f"Before you talk, you'll have one minute to think about what you're going to say. "
                f"Your topic is: {k['topik']}"]
    return [q['q'] for q in data.get('pertanyaan', [])]
