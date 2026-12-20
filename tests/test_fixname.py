import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import guesses


def test_add_numbers_from_one(tmp_path):
    f = str(tmp_path / "guesses.txt")
    assert guesses.add(["/a.mp3", "/b.mp3"], path=f) == [(1, "/a.mp3"), (2, "/b.mp3")]
    assert guesses.load(path=f) == (3, [(1, "/a.mp3"), (2, "/b.mp3")])


def test_load_missing_file(tmp_path):
    assert guesses.load(path=str(tmp_path / "none.txt")) == (1, [])


def test_numbers_never_reused(tmp_path):
    f = str(tmp_path / "guesses.txt")
    guesses.add(["/a.mp3", "/b.mp3"], path=f)
    guesses.remove([2], path=f)
    assert guesses.add(["/c.mp3"], path=f) == [(3, "/c.mp3")]
    guesses.remove([1, 3], path=f)
    assert guesses.add(["/d.mp3"], path=f) == [(4, "/d.mp3")]
    assert guesses.load(path=f) == (5, [(4, "/d.mp3")])


def test_report_lists_and_shows_commands():
    text = guesses.report([(4, "/x/ANOTR X - Talk To You.mp3")])
    assert "1 name was guessed from the track's title — if one is backwards, fix it:" in text
    assert "  [4] ANOTR X - Talk To You" in text
    assert "crate fixname 4                    swap title and artist of #4" in text
    assert "crate fixname ok 4  /  ok a        name is right: remove #4 / all from the list" in text


def test_report_plural():
    text = guesses.report([(1, "/a.mp3"), (2, "/b.mp3")])
    assert text.startswith("2 names were guessed from the track's title")


# --- crate fixname ----------------------------------------------------------------------------

import subprocess

import pytest
from mutagen.id3 import ID3, COMM, TIT2, TPE1

from helpers_wav import make_wav
from core.wavtags import read_info

POPS_TITLE = "ANOTR X 54 Ultra vs Peggy Gou (DJ Pops Mashup)"
POPS_ARTIST = "Talk To You x NaNaNa"
POPS_FILE = f"{POPS_TITLE} - {POPS_ARTIST}"


@pytest.fixture
def env(tmp_path, monkeypatch):
    import fixname
    music = tmp_path / "Music"
    (music / "_staging").mkdir(parents=True)
    monkeypatch.setattr(guesses, "GUESSES_FILE", str(tmp_path / "guesses.txt"))
    monkeypatch.setattr(fixname, "MUSIC_DIR", str(music))
    return music


def make_mp3(path, title, artist, comment=None):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "1",
                    "-q:a", "9", str(path)], check=True)
    tags = ID3()
    tags.add(TIT2(encoding=3, text=title))
    tags.add(TPE1(encoding=3, text=artist))
    if comment:
        tags.add(COMM(encoding=3, lang="eng", desc="", text=comment))
    tags.save(str(path))
    return str(path)


@pytest.mark.parametrize("args,expected", [
    ([], ("show",)),
    (["show"], ("show",)),
    (["4"], ("swap", 4)),
    (["4", "T - A"], ("set", 4, "T - A")),
    (["a"], ("swap_all",)),
    (["ok", "4"], ("ok", [4])),
    (["ok", "a"], ("ok", "all")),
    (["ok"], None),
    (["nonsense"], None),
])
def test_parse(args, expected):
    from fixname import parse
    assert parse(args) == expected


def test_parse_file_paths(tmp_path):
    from fixname import parse
    f = tmp_path / "x.mp3"
    f.write_bytes(b"")
    assert parse([str(f)]) == ("swap", str(f))
    assert parse([str(f), "T - A"]) == ("set", str(f), "T - A")


def test_swap_mp3_renames_and_retags(env):
    from fixname import main
    p = make_mp3(env / "_staging" / f"{POPS_FILE}.mp3", POPS_TITLE, POPS_ARTIST, comment=" /* Build up */")
    guesses.add([p])
    main(["1"])
    new = env / "_staging" / "Talk To You x NaNaNa (DJ Pops Mashup) - ANOTR X 54 Ultra vs Peggy Gou.mp3"
    assert new.exists() and not os.path.exists(p)
    t = ID3(str(new))
    assert str(t["TIT2"]) == "Talk To You x NaNaNa (DJ Pops Mashup)" and str(t["TPE1"]) == "ANOTR X 54 Ultra vs Peggy Gou"
    assert [c.text[0] for c in t.getall("COMM")] == [" /* Build up */"]
    assert guesses.load()[1] == []


def test_swap_wav_updates_info(env):
    from fixname import main
    from sync import set_title_artist
    p = make_wav(env / "_staging" / "GASKIN - Anthem.wav", info={"ICMT": " /* Peak Time */"})
    set_title_artist(p, "Anthem", "GASKIN")
    guesses.add([p])
    main(["1"])
    new = env / "_staging" / "Anthem - GASKIN.wav"
    assert new.exists()
    assert read_info(str(new)) == {"ICMT": " /* Peak Time */", "INAM": "Anthem", "IART": "GASKIN"}


def test_set_exact_name(env):
    from fixname import main
    p = make_mp3(env / "_staging" / f"{POPS_FILE}.mp3", POPS_TITLE, POPS_ARTIST)
    guesses.add([p])
    main(["1", "Talk To You x NaNaNa (DJ Pops Mashup) - ANOTR, 54 Ultra, Peggy Gou"])
    new = env / "_staging" / "Talk To You x NaNaNa (DJ Pops Mashup) - ANOTR, 54 Ultra, Peggy Gou.mp3"
    assert new.exists()
    t = ID3(str(new))
    assert str(t["TIT2"]) == "Talk To You x NaNaNa (DJ Pops Mashup)" and str(t["TPE1"]) == "ANOTR, 54 Ultra, Peggy Gou"


def test_never_overwrites(env):
    from fixname import main
    p = make_mp3(env / "_staging" / f"{POPS_FILE}.mp3", POPS_TITLE, POPS_ARTIST)
    taken = env / "_staging" / "Talk To You x NaNaNa (DJ Pops Mashup) - ANOTR X 54 Ultra vs Peggy Gou.mp3"
    taken.write_bytes(b"keep me")
    guesses.add([p])
    main(["1"])
    assert os.path.exists(p) and taken.read_bytes() == b"keep me"
    assert [n for n, _ in guesses.load()[1]] == [1]


def test_moved_file_found(env):
    from fixname import main
    old = str(env / "_staging" / f"{POPS_FILE}.mp3")
    (env / "House" / "Tech House").mkdir(parents=True)
    make_mp3(env / "House" / "Tech House" / f"{POPS_FILE}.mp3", POPS_TITLE, POPS_ARTIST)
    guesses.add([old])
    main(["1"])
    assert (env / "House" / "Tech House" / "Talk To You x NaNaNa (DJ Pops Mashup) - ANOTR X 54 Ultra vs Peggy Gou.mp3").exists()
    assert guesses.load()[1] == []


def test_moved_file_ambiguous(env):
    from fixname import main
    old = str(env / "_staging" / f"{POPS_FILE}.mp3")
    for folder in ("Tech House", "Afro House"):
        (env / "House" / folder).mkdir(parents=True)
        make_mp3(env / "House" / folder / f"{POPS_FILE}.mp3", POPS_TITLE, POPS_ARTIST)
    guesses.add([old])
    main(["1"])
    for folder in ("Tech House", "Afro House"):
        assert (env / "House" / folder / f"{POPS_FILE}.mp3").exists()
    assert [n for n, _ in guesses.load()[1]] == [1]


def test_ok_all_clears_without_touching_files(env):
    from fixname import main
    p = make_mp3(env / "_staging" / f"{POPS_FILE}.mp3", POPS_TITLE, POPS_ARTIST)
    guesses.add([p, p])
    main(["ok", "a"])
    assert os.path.exists(p) and guesses.load()[1] == []


def test_wav_that_cant_be_tagged_is_left_alone(env):
    from mutagen.wave import WAVE
    from fixname import main
    p = make_wav(env / "_staging" / "GASKIN - Anthem.wav", info={"INAM": "A"}, extra_info={"INAM": "B"},
                 id3_title="GASKIN")
    guesses.add([p])
    main(["1"])
    assert os.path.exists(p) and str(WAVE(p).tags["TIT2"]) == "GASKIN"
    assert [n for n, _ in guesses.load()[1]] == [1]


def test_refuses_formats_it_cant_tag(env):
    from fixname import main
    m4a = env / "_staging" / "Song - Artist.m4a"
    m4a.write_bytes(b"\x00\x00\x00\x18ftypM4A ")
    main([str(m4a)])
    assert m4a.read_bytes() == b"\x00\x00\x00\x18ftypM4A "


def test_refuses_empty_track_or_artist(env):
    from fixname import main
    p = env / "_staging" / "Memories x PIB.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "1",
                    "-q:a", "9", "-map_metadata", "-1", str(p)], check=True)
    main([str(p)])
    assert p.exists() and sorted(os.listdir(env / "_staging")) == ["Memories x PIB.mp3"]


def test_guesses_saved_as_each_track_finishes(env, monkeypatch):
    import sync
    from sync import DownloadResult, Saved, Track, download_all
    calls = iter([DownloadResult(True, "SC", None, False, Saved("/staging/a.mp3", True, "x")), KeyboardInterrupt()])

    def fake(t, out_dir, use_soundcloud):
        r = next(calls)
        if isinstance(r, BaseException):
            raise r
        return r
    monkeypatch.setattr(sync, "download_track", fake)
    monkeypatch.setattr(sync, "TRACK_DELAY", 0)
    tracks = [Track("A - a", 100, "soundcloud"), Track("B - b", 100, "soundcloud")]
    with pytest.raises(KeyboardInterrupt):
        download_all(tracks, str(env), str(env / "arch.txt"), str(env / "failed.txt"))
    assert guesses.load()[1] == [(1, "/staging/a.mp3")]


def test_download_all_returns_numbered_guesses(env, monkeypatch):
    import sync
    from sync import DownloadResult, Saved, Track, download_all
    monkeypatch.setattr(sync, "download_track", lambda t, out_dir, use_soundcloud:
                        DownloadResult(True, "SC", None, False, Saved("/staging/a.mp3", True, "x")))
    result = download_all([Track("A - a", 100, "soundcloud")], str(env), str(env / "arch.txt"), str(env / "failed.txt"))
    assert result[4] == [(1, "/staging/a.mp3")]
