import json
import os
import subprocess
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from mutagen.id3 import ID3, TPE1

from core import genre
from core.claude_cli import ClaudeError
from core.config import load_settings
from fake_claude import answer, calls, put_fake_claude
from core.review import Row

FOLDERS = ["House/Afro House", "House/Tech House"]


def _mp3(path, artist=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "0.2",
                    "-q:a", "9", str(path)], check=True)
    if artist:
        tags = ID3()
        tags.add(TPE1(encoding=3, text=artist))
        tags.save(str(path))


def test_split_artists():
    assert genre.split_artists("Prospa, Kosmo Kint & RAHH feat. X ft. Y x Z vs W") == \
        ["Prospa", "Kosmo Kint", "RAHH", "X", "Y", "Z", "W"]
    assert genre.split_artists("  ") == []


def test_history_counts_each_artist_per_folder_from_tags_or_file_names(tmp_path):
    _mp3(tmp_path / "House" / "Tech House" / "whatever.mp3", artist="Prospa")
    (tmp_path / "House" / "Tech House" / "Love Songs - Prospa & Kosmo Kint.mp3").write_bytes(b"")  # no tags
    (tmp_path / "Classics" / "White Girl").mkdir(parents=True)
    (tmp_path / "Classics" / "White Girl" / "Levitating - Dua Lipa.mp3").write_bytes(b"")
    (tmp_path / "_staging").mkdir()
    (tmp_path / "_staging" / "New - Prospa.mp3").write_bytes(b"")  # staging isn't history
    history = genre.artist_history(load_settings({"MUSIC_DIR": str(tmp_path)}))
    assert history["prospa"] == Counter({"House/Tech House": 2})
    assert history["kosmo kint"] == Counter({"House/Tech House": 1})
    assert history["dua lipa"] == Counter({"Classics/White Girl": 1})


HISTORY = {"prospa": Counter({"House/Tech House": 5}), "dua lipa": Counter({"Classics/White Girl": 3}),
           "solo": Counter({"House/Afro House": 1}), "mixed": Counter({"House/Tech House": 2, "Classics/Party": 1})}


def test_history_alone_decides_clear_cases():
    assert genre.decide("A - Prospa.mp3", ["Prospa"], HISTORY, FOLDERS) == \
        Row("A - Prospa.mp3", "House/Tech House", "high", "5 Prospa tracks in Tech House")
    assert genre.decide("B - Dua Lipa.mp3", ["Dua Lipa"], HISTORY, FOLDERS) == \
        Row("B - Dua Lipa.mp3", "skip", "high", "your other Dua Lipa tracks are in Classics/White Girl")
    assert genre.decide("C - Solo.mp3", ["Solo"], HISTORY, FOLDERS) == \
        Row("C - Solo.mp3", "House/Afro House", "medium", "1 Solo track in Afro House")  # only one to go on  # only one track to go on
    assert genre.decide("D - Mixed.mp3", ["Mixed"], HISTORY, FOLDERS) is None
    assert genre.decide("E - New.mp3", ["New"], HISTORY, FOLDERS) is None


def test_tracks_loose_in_a_ticked_parent_folder_are_not_a_skip():
    # House/ is ticked (its subfolders are the genre folders) but also holds a few loose tracks
    history = {"loose": Counter({"House": 3})}
    assert genre.decide("A - Loose.mp3", ["Loose"], history, FOLDERS) is None  # Claude decides, not "skip"


def _staging(tmp_path, names):
    for d in ("House/Afro House", "House/Tech House", "_staging"):
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
    for n in names:
        (tmp_path / "_staging" / n).write_bytes(b"")
    return load_settings({"MUSIC_DIR": str(tmp_path), "GENRE_DIRS": "House"})


def _rows(names, target="Tech House"):
    return {"rows": [{"file": n, "target": target, "sure": "high", "why": "Beatport: Tech House"} for n in names]}


def test_claude_gets_the_rest_in_groups_of_20_with_web_tools_only(tmp_path, monkeypatch):
    names = [f"Track {i:02} - New Artist {i}.mp3" for i in range(25)] + ["Hit - Prospa.mp3"]
    s = _staging(tmp_path, names)
    d = put_fake_claude(tmp_path / "bin", monkeypatch, [answer(_rows(names[:20])), answer(_rows(names[20:25]))])
    progress = []
    rows, error = genre.suggest(names, s, history=HISTORY, progress=progress.append)
    assert error is None
    assert [r.file for r in rows] == names  # staging order, history-decided one included
    assert rows[-1].why == "5 Prospa tracks in Tech House"
    assert all(r.target == "House/Tech House" for r in rows)
    assert len(calls(d)) == 2 and progress == ["  asking Claude about 1–20 of 25…", "  asking Claude about 21–25 of 25…"]
    args = calls(d)[0]["args"]
    assert args[args.index("--tools") + 1] == "WebSearch,WebFetch" and "--strict-mcp-config" in args
    assert args[args.index("--model") + 1] == "sonnet"


def test_answers_outside_the_genre_folders_become_skip(tmp_path, monkeypatch):
    names = ["A - X.mp3", "B - Y.mp3", "C - Z.mp3"]
    s = _staging(tmp_path, names)
    reply = {"rows": [{"file": "A - X.mp3", "target": "Disco", "sure": "high", "why": "Beatport: Nu Disco"},
                      {"file": "B - Y.mp3", "target": "skip", "sure": "high", "why": "pop"},
                      {"file": "not asked about.mp3", "target": "Tech House", "sure": "high", "why": "?"}]}
    put_fake_claude(tmp_path / "bin", monkeypatch, [answer(reply)])
    rows, _ = genre.suggest(names, s, history={}, progress=lambda m: None)
    assert rows == [Row("A - X.mp3", "skip", "low", "suggested Disco, not one of your genre folders"),
                    Row("B - Y.mp3", "skip", "high", "pop")]  # C got no answer: suggested again next run


def test_preferences_and_history_go_into_the_prompt(tmp_path, monkeypatch):
    s = _staging(tmp_path, ["A - Mixed.mp3"])
    prefs = tmp_path / "genre_prefs.md"
    prefs.write_text("Melodic House & Techno → Melodic-Groovy\n")
    monkeypatch.setattr(genre, "PREFS_FILE", str(prefs))
    d = put_fake_claude(tmp_path / "bin", monkeypatch, [answer({"rows": []})])
    genre.suggest(["A - Mixed.mp3"], s, history=HISTORY, progress=lambda m: None)
    prompt = calls(d)[0]["args"][1]
    assert "Melodic House & Techno → Melodic-Groovy" in prompt
    assert "House/Afro House" in prompt and "House/Tech House" in prompt and "Beatport" in prompt
    assert '"A - Mixed.mp3"' in prompt and "2 in House/Tech House, 1 in Classics/Party" in prompt


def test_a_claude_failure_keeps_what_was_already_decided(tmp_path, monkeypatch):
    names = [f"T{i:02} - A{i}.mp3" for i in range(21)] + ["Hit - Prospa.mp3"]
    s = _staging(tmp_path, names)
    put_fake_claude(tmp_path / "bin", monkeypatch,
                    [answer(_rows(names[:20])), {"type": "result", "is_error": True, "result": "usage limit"}])
    rows, error = genre.suggest(names, s, history=HISTORY, progress=lambda m: None)
    assert isinstance(error, ClaudeError) and "usage limit" in str(error)
    assert len(rows) == 21 and "T20 - A20.mp3" not in [r.file for r in rows]


def test_an_answer_with_the_name_retyped_slightly_differently_still_counts(tmp_path, monkeypatch):
    import unicodedata
    staged = unicodedata.normalize("NFD", "Don’t Stop (Café Edit) - Artist.mp3")  # curly ’, accent stored apart
    s = _staging(tmp_path, [staged])
    retyped = "don't stop (café edit) - artist.mp3"  # straight ', accent as one character, lowercase
    put_fake_claude(tmp_path / "bin", monkeypatch, [answer(_rows([retyped]))])
    rows, error = genre.suggest([staged], s, history={}, progress=lambda m: None)
    assert error is None and [r.file for r in rows] == [staged]


def test_ctrl_c_keeps_the_groups_already_done(tmp_path, monkeypatch):
    names = [f"T{i:02} - A{i}.mp3" for i in range(25)]
    s = _staging(tmp_path, names)
    calls_made = []

    def fake_run(prompt, schema, **kwargs):
        calls_made.append(1)
        if len(calls_made) == 2:
            raise KeyboardInterrupt
        return _rows(names[:20])
    monkeypatch.setattr(genre.claude_cli, "run", fake_run)
    rows, error = genre.suggest(names, s, history={}, progress=lambda m: None)
    assert len(rows) == 20 and "Ctrl+C" in str(error)
