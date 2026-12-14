"""Test helpers: tiny WAV files with optional RIFF INFO and ID3 chunks."""
import struct
import wave

from mutagen.id3 import TIT2
from mutagen.wave import WAVE


def info_chunk(values):
    body = b"INFO"
    for key, val in values.items():
        raw = val.encode("utf-8") + b"\0"
        body += struct.pack("<4sI", key.encode(), len(raw)) + raw + (b"\0" if len(raw) & 1 else b"")
    return struct.pack("<4sI", b"LIST", len(body)) + body


def append_chunk(path, chunk):
    with open(path, "r+b") as f:
        f.seek(0, 2)
        f.write(chunk)
        size = f.tell()
        f.seek(4)
        f.write(struct.pack("<I", size - 8))


def make_wav(path, info=None, id3_title=None, extra_info=None):
    """0.1 s of silence; then an INFO chunk (info), a second one (extra_info), then an ID3 chunk (id3_title)."""
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(b"\x01\x00" * 4410)
    if info is not None:
        append_chunk(path, info_chunk(info))
    if extra_info is not None:
        append_chunk(path, info_chunk(extra_info))
    if id3_title is not None:
        f = WAVE(str(path))
        f.add_tags()
        f.tags.add(TIT2(encoding=3, text=id3_title))
        f.save()
    return str(path)


def chunks(path):
    """[(chunk id, list type or None, payload bytes)] for every top-level chunk."""
    out = []
    data = open(path, "rb").read()
    pos = 12
    while pos + 8 <= len(data):
        cid, size = struct.unpack("<4sI", data[pos:pos + 8])
        payload = data[pos + 8:pos + 8 + size]
        out.append((cid, payload[:4] if cid == b"LIST" else None, payload))
        pos += 8 + size + (size & 1)
    return out


def make_wav_info_first(path, info):
    """WAV laid out the way ffmpeg writes it: fmt, LIST/INFO, then data."""
    fmt = struct.pack("<HHIIHH", 1, 1, 44100, 88200, 2, 16)
    data = b"\x01\x00" * 4410
    body = (b"WAVE" + struct.pack("<4sI", b"fmt ", len(fmt)) + fmt + info_chunk(info)
            + struct.pack("<4sI", b"data", len(data)) + data)
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", len(body)) + body)
    return str(path)
