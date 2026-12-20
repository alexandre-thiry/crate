import os
import subprocess
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mutagen.id3 import ID3
from mutagen.wave import WAVE

from core.config import load_settings
from core.filing import file_track
from helpers_wav import make_wav
from core.wavtags import read_info


def _mp3(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "1",
                    "-q:a", "9", path], check=True)


def _setup(tmp_path):
    (tmp_path / "House" / "Tech House").mkdir(parents=True)
    (tmp_path / "_staging").mkdir()
    return load_settings({"MUSIC_DIR": str(tmp_path), "GENRE_DIRS": "House"})


def test_mp3_is_moved_and_gets_the_folder_name_as_genre(tmp_path):
    s = _setup(tmp_path)
    _mp3(str(tmp_path / "_staging" / "Song - Artist.mp3"))
    ok, msg = file_track("Song - Artist.mp3", "House/Tech House", s)
    dest = tmp_path / "House" / "Tech House" / "Song - Artist.mp3"
    assert ok and dest.exists() and not (tmp_path / "_staging" / "Song - Artist.mp3").exists()
    assert str(ID3(str(dest))["TCON"]) == "Tech House"
    assert "Tech House" in msg


def test_wav_gets_both_genre_tags_rekordbox_reads_info(tmp_path):
    s = _setup(tmp_path)
    make_wav(str(tmp_path / "_staging" / "Song - Artist.wav"), info={"INAM": "Song", "IART": "Artist"})
    ok, _ = file_track("Song - Artist.wav", "House/Tech House", s)
    dest = str(tmp_path / "House" / "Tech House" / "Song - Artist.wav")
    assert ok
    assert read_info(dest)["IGNR"] == "Tech House" and read_info(dest)["INAM"] == "Song"
    assert str(WAVE(dest).tags["TCON"]) == "Tech House"


def test_never_overwrites_a_file_already_there(tmp_path):
    s = _setup(tmp_path)
    _mp3(str(tmp_path / "_staging" / "Song - Artist.mp3"))
    existing = tmp_path / "House" / "Tech House" / "song - artist.mp3"  # same name, different case
    existing.write_bytes(b"keep me")
    ok, msg = file_track("Song - Artist.mp3", "House/Tech House", s)
    assert not ok and msg == "already there"
    assert (tmp_path / "_staging" / "Song - Artist.mp3").exists() and existing.read_bytes() == b"keep me"


def test_never_overwrites_a_file_whose_accents_are_stored_differently(tmp_path):
    # macOS treats "é" written as one character and as "e" + accent as the same file name
    s = _setup(tmp_path)
    staged = unicodedata.normalize("NFC", "Café - Artist.mp3")
    (tmp_path / "_staging" / staged).write_bytes(b"new")
    existing = tmp_path / "House" / "Tech House" / unicodedata.normalize("NFD", "Café - Artist.mp3")
    existing.write_bytes(b"keep me")
    ok, msg = file_track(staged, "House/Tech House", s)
    assert not ok and msg == "already there"
    assert (tmp_path / "_staging" / staged).read_bytes() == b"new" and existing.read_bytes() == b"keep me"


def test_only_moves_files_that_are_in_staging(tmp_path):
    s = _setup(tmp_path)
    assert file_track("Missing.mp3", "House/Tech House", s) == (False, "not in staging")
    assert file_track("../House/x.mp3", "House/Tech House", s) == (False, "not in staging")


def test_refuses_folders_that_are_not_sort_folders(tmp_path):
    s = _setup(tmp_path)
    _mp3(str(tmp_path / "_staging" / "Song - Artist.mp3"))
    (tmp_path / "Classics").mkdir()
    assert file_track("Song - Artist.mp3", "Classics", s) == (False, "not a sort folder")
    assert file_track("Song - Artist.mp3", "../../etc", s) == (False, "not a sort folder")
    assert (tmp_path / "_staging" / "Song - Artist.mp3").exists()


def test_energy_folders_are_created_and_tracks_keep_their_genre_tag(tmp_path):
    s = _setup(tmp_path)
    _mp3(str(tmp_path / "_staging" / "Song - Artist.mp3"))
    ok, _ = file_track("Song - Artist.mp3", "peak", s)
    dest = tmp_path / "Energy" / "peak" / "Song - Artist.mp3"
    assert ok and dest.exists()
    assert "TCON" not in ID3(str(dest))
