import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from mutagen.wave import WAVE

from helpers_wav import chunks, make_wav
from core.wavtags import read_info, write_info


def info_count(path):
    return sum(1 for cid, kind, _ in chunks(path) if cid == b"LIST" and kind == b"INFO")


def test_updates_existing_info_in_place(tmp_path):
    p = make_wav(tmp_path / "a.wav", info={"ICMT": " /* Peak Time */", "INAM": "Old"})
    write_info(p, {"INAM": "New", "IART": "Artist"})
    assert read_info(p) == {"ICMT": " /* Peak Time */", "INAM": "New", "IART": "Artist"}
    assert info_count(p) == 1


def test_adds_info_when_missing(tmp_path):
    p = make_wav(tmp_path / "a.wav")
    write_info(p, {"INAM": "T", "IART": "A"})
    assert read_info(p) == {"INAM": "T", "IART": "A"}
    assert info_count(p) == 1


def test_audio_and_id3_untouched(tmp_path):
    p = make_wav(tmp_path / "a.wav", info={"ICMT": "x"}, id3_title="Id3 Title")
    data_before = [c for c in chunks(p) if c[0] == b"data"]
    write_info(p, {"INAM": "T", "IART": "A"})
    assert [c for c in chunks(p) if c[0] == b"data"] == data_before
    assert str(WAVE(p).tags["TIT2"]) == "Id3 Title"


def test_riff_size_matches_file(tmp_path):
    p = make_wav(tmp_path / "a.wav", info={"ICMT": "odd"}, id3_title="T")
    write_info(p, {"INAM": "Title of odd length", "IART": "A"})
    with open(p, "rb") as f:
        f.seek(4)
        assert struct.unpack("<I", f.read(4))[0] == os.path.getsize(p) - 8


def test_utf8_round_trip(tmp_path):
    p = make_wav(tmp_path / "a.wav")
    write_info(p, {"INAM": "Coraçao", "IART": "Vøn"})
    assert read_info(p) == {"INAM": "Coraçao", "IART": "Vøn"}


def test_two_info_chunks_rejected(tmp_path):
    p = make_wav(tmp_path / "a.wav", info={"INAM": "A"}, extra_info={"INAM": "B"})
    before = open(p, "rb").read()
    with pytest.raises(ValueError):
        write_info(p, {"INAM": "C"})
    assert open(p, "rb").read() == before


def test_info_before_data_is_moved_after_the_audio(tmp_path):
    from helpers_wav import make_wav_info_first
    p = make_wav_info_first(tmp_path / "a.wav", {"ICMT": " /* Build down */", "INAM": "Up Title", "ISFT": "Lavf"})
    data_before = [c for c in chunks(p) if c[0] == b"data"]
    write_info(p, {"INAM": "T", "IART": "A"})
    assert read_info(p) == {"ICMT": " /* Build down */", "INAM": "T", "ISFT": "Lavf", "IART": "A"}
    assert info_count(p) == 1
    assert [c for c in chunks(p) if c[0] == b"data"] == data_before
    with open(p, "rb") as f:
        f.seek(4)
        assert struct.unpack("<I", f.read(4))[0] == os.path.getsize(p) - 8
    assert WAVE(p).info.length > 0
