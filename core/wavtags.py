"""
Crate — wavtags.py
Reads and writes the RIFF LIST/INFO chunk of WAV files — the tags rekordbox reads for WAVs
(INAM = title, IART = artist). rekordbox ignores the ID3 chunk inside WAVs, so it never shows WAV cover art.
Only the end of the file (from the INFO chunk on) is rewritten; the audio is never touched.
"""

import os
import struct


def _chunks(f):
    """[(id, header offset, payload size)] for every top-level chunk."""
    f.seek(0)
    riff, _, wave = struct.unpack("<4sI4s", f.read(12))
    if riff != b"RIFF" or wave != b"WAVE":
        raise ValueError("not a WAV file")
    end = os.fstat(f.fileno()).st_size
    out, pos = [], 12
    while pos + 8 <= end:
        f.seek(pos)
        cid, size = struct.unpack("<4sI", f.read(8))
        out.append((cid, pos, size))
        pos += 8 + size + (size & 1)
    return out


def _list_type(f, offset):
    f.seek(offset + 8)
    return f.read(4)


def _info_chunks(f, chs):
    return [(off, size) for cid, off, size in chs if cid == b"LIST" and _list_type(f, off) == b"INFO"]


def _parse_items(body):
    """INFO subchunks as ordered [(id, raw value bytes)] — body excludes the 'INFO' marker."""
    items, pos = [], 0
    while pos + 8 <= len(body):
        sid, ssz = struct.unpack("<4sI", body[pos:pos + 8])
        items.append((sid, body[pos + 8:pos + 8 + ssz]))
        pos += 8 + ssz + (ssz & 1)
    return items


def _build(items):
    body = b"INFO"
    for sid, val in items:
        body += struct.pack("<4sI", sid, len(val)) + val + (b"\0" if len(val) & 1 else b"")
    return struct.pack("<4sI", b"LIST", len(body)) + body


def read_info(path):
    with open(path, "rb") as f:
        infos = _info_chunks(f, _chunks(f))
        if not infos:
            return {}
        off, size = infos[0]
        f.seek(off + 12)
        items = _parse_items(f.read(size - 4))
    return {sid.decode("ascii", "replace"): val.rstrip(b"\0").decode("utf-8", "replace") for sid, val in items}


def write_info(path, values):
    """Set the given INFO subchunks (e.g. {"INAM": title, "IART": artist}), keeping every other subchunk and chunk.
    Raises ValueError (file unchanged) for 2+ INFO chunks or a file without audio data."""
    with open(path, "r+b") as f:
        chs = _chunks(f)
        infos = _info_chunks(f, chs)
        if len(infos) > 1:
            raise ValueError("several INFO chunks")
        data_off = next((off for cid, off, _ in chs if cid == b"data"), None)
        if data_off is None:
            raise ValueError("no audio data chunk")
        end = os.fstat(f.fileno()).st_size
        if infos and infos[0][0] < data_off:
            # ffmpeg-style layout (INFO before the audio): read its subchunks, turn that chunk into JUNK in place
            # (4 bytes, nothing moves) and write the merged INFO after the audio instead
            off, size = infos[0]
            f.seek(off + 12)
            items = _parse_items(f.read(size - 4))
            f.seek(off)
            f.write(b"JUNK")
            start, rest = end, b""
        elif infos:
            start = infos[0][0]
            f.seek(start)
            tail = f.read()
            size = infos[0][1]
            items = _parse_items(tail[12:8 + size])
            rest = tail[8 + size + (size & 1):]
        else:
            start, items, rest = end, [], b""
        new = {k.encode("ascii"): v.encode("utf-8") + b"\0" for k, v in values.items()}
        items = [(sid, new.pop(sid, val)) for sid, val in items] + list(new.items())
        f.seek(start)
        f.write(_build(items) + rest)
        f.truncate()
        size = f.tell()
        f.seek(4)
        f.write(struct.pack("<I", size - 8))
