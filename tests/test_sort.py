import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from core import claude_cli
from core import review
import sort
from core.claude_cli import ClaudeError
from core.config import load_settings
from core.review import Row


def test_parse_args():
    assert sort.parse_args([], "genre") == ("genre", False)
    assert sort.parse_args(["apply"], "genre") == ("genre", True)
    assert sort.parse_args(["energy", "apply"], "genre") == ("energy", True)
    assert sort.parse_args(["Genre"], "energy") == ("genre", False)
    assert sort.parse_args(["--apply"], "none") == ("none", True)
    with pytest.raises(ValueError):
        sort.parse_args(["bogus"], "genre")


@pytest.fixture
def lib(tmp_path, monkeypatch):
    """A library with House/{Tech House, Afro House}, staging with A–F (.m4a: moved without tags), review file in tmp."""
    for d in ("House/Tech House", "House/Afro House", "Classics/Party", "_staging"):
        (tmp_path / d).mkdir(parents=True)
    for n in "ABCDEF":
        (tmp_path / "_staging" / f"{n}.m4a").write_bytes(b"audio")
    monkeypatch.setattr(review, "REVIEW_FILE", str(tmp_path / "sort_review.txt"))
    monkeypatch.setattr(sort, "COST_NOTED", str(tmp_path / ".crate-cost-noted"))
    monkeypatch.setattr(sort, "open_file", lambda path: None)
    monkeypatch.setattr(claude_cli, "available", lambda: True)
    return tmp_path


def _settings(lib, **env):
    return load_settings({"MUSIC_DIR": str(lib), "GENRE_DIRS": "House", "GENRE_SKIP": "Classics",
                          "SORT_MODE": "genre", **env})


def _fake_genre(monkeypatch, error=None):
    asked = []

    def suggest(names, settings, progress=print):
        asked.append(list(names))
        return [Row(n, "House/Tech House", "high", "Beatport: Tech House") for n in names], error
    monkeypatch.setattr(sort.genre, "suggest", suggest)
    return asked


def test_sorting_off_says_how_to_turn_it_on(lib, capsys):
    assert sort.suggest_flow("none", _settings(lib, SORT_MODE="none")) == 0
    assert "crate init" in capsys.readouterr().out
    assert not os.path.exists(review.REVIEW_FILE)


def test_suggest_adds_only_new_tracks_and_keeps_your_ticks(lib, monkeypatch):
    review.write_file(review.REVIEW_FILE, [Row("A.m4a", "House/Afro House", "high", "history", ok=True),
                                           Row("Gone.m4a", "skip", "high", "pop")])  # Gone: moved by hand
    asked = _fake_genre(monkeypatch)
    assert sort.suggest_flow("genre", _settings(lib)) == 0
    assert asked == [["B.m4a", "C.m4a", "D.m4a", "E.m4a", "F.m4a"]]
    rows = review.read_file(review.REVIEW_FILE)
    assert [r.file for r in rows] == ["A.m4a", "B.m4a", "C.m4a", "D.m4a", "E.m4a", "F.m4a"]
    assert rows[0].ok and rows[0].target == "House/Afro House"


def test_nothing_new_says_what_is_waiting(lib, monkeypatch, capsys):
    review.write_file(review.REVIEW_FILE, [Row(f"{n}.m4a", "House/Tech House") for n in "ABCDEF"])
    asked = _fake_genre(monkeypatch)
    sort.suggest_flow("genre", _settings(lib))
    assert asked == [] and "6 waiting for review" in capsys.readouterr().out


def test_genre_mode_needs_claude_and_genre_folders(lib, monkeypatch, capsys):
    monkeypatch.setattr(claude_cli, "available", lambda: False)
    assert sort.suggest_flow("genre", _settings(lib)) == 1
    assert "Claude Code isn't installed" in capsys.readouterr().out
    monkeypatch.setattr(claude_cli, "available", lambda: True)
    assert sort.suggest_flow("genre", _settings(lib, GENRE_DIRS="")) == 1
    assert "crate init" in capsys.readouterr().out


def test_claude_stopping_early_keeps_what_was_done(lib, monkeypatch, capsys):
    _fake_genre(monkeypatch, error=ClaudeError("Claude Code: usage limit reached"))
    assert sort.suggest_flow("genre", _settings(lib)) == 1
    assert len(review.read_file(review.REVIEW_FILE)) == 6
    out = capsys.readouterr().out
    assert "usage limit reached" in out and "crate sort" in out


def test_the_cost_note_shows_once(lib, monkeypatch, capsys):
    _fake_genre(monkeypatch)
    sort.suggest_flow("genre", _settings(lib))
    assert "Claude usage" in capsys.readouterr().out
    (lib / "_staging" / "G.m4a").write_bytes(b"audio")
    sort.suggest_flow("genre", _settings(lib))
    assert "uses your Claude" not in capsys.readouterr().out


def test_new_folders_get_a_one_line_note(lib, monkeypatch, capsys):
    _fake_genre(monkeypatch)
    (lib / "Disco").mkdir()
    sort.suggest_flow("genre", _settings(lib))
    assert 'Note: "Disco" isn\'t used for genre sorting yet. Run crate init to add it.' in capsys.readouterr().out


def test_energy_mode_uses_the_energy_suggestions(lib, monkeypatch):
    monkeypatch.setattr(sort.energy, "suggest", lambda names, settings, progress=print:
                        [Row(n, "peak", "", "energy 80") for n in names])
    assert sort.suggest_flow("energy", _settings(lib, SORT_MODE="energy")) == 0
    assert {r.target for r in review.read_file(review.REVIEW_FILE)} == {"peak"}


def test_apply_files_ticked_rows_and_keeps_the_rest(lib, capsys):
    (lib / "House" / "Tech House" / "E.m4a").write_bytes(b"older copy")
    review.write_file(review.REVIEW_FILE, [
        Row("A.m4a", "House/Tech House", "high", "Beatport", ok=True),
        Row("B.m4a", "House/Tech House", "low", "guess"),
        Row("C.m4a", "skip", "high", "pop", ok=True),
        Row("D.m4a", "Disco", "low", "?", ok=True),
        Row("E.m4a", "tech house", "high", "Beatport", ok=True),
        Row("F.m4a", "peak", "", "energy 80", ok=True),
        Row("Gone.m4a", "House/Tech House", ok=True),
    ])
    assert sort.apply_flow(_settings(lib)) == 0
    assert (lib / "House" / "Tech House" / "A.m4a").exists() and (lib / "Energy" / "peak" / "F.m4a").exists()
    assert (lib / "House" / "Tech House" / "E.m4a").read_bytes() == b"older copy"
    left = {r.file: r for r in review.read_file(review.REVIEW_FILE)}
    assert set(left) == {"B.m4a", "C.m4a", "D.m4a", "E.m4a"}
    assert not left["B.m4a"].ok and not left["C.m4a"].ok
    assert left["D.m4a"].problem == '"Disco" isn\'t one of your sort folders' and not left["D.m4a"].ok
    assert left["E.m4a"].problem == "already there"
    out = capsys.readouterr().out
    assert "Filed 2" in out and "2 need a look" in out


def test_a_missing_staging_folder_never_empties_the_review_list(lib, monkeypatch, capsys):
    # music on an external drive that isn't plugged in: staging "looks empty", but nothing was filed
    rows = [Row("A.m4a", "House/Tech House", "high", "Beatport", ok=True), Row("B.m4a", "peak", "", "energy 80")]
    review.write_file(review.REVIEW_FILE, rows)
    unplugged = _settings(lib, MUSIC_DIR=str(lib / "unplugged drive"))
    monkeypatch.setattr(sort.energy, "suggest", lambda names, settings, progress=print: [])
    assert sort.apply_flow(unplugged) == 1
    assert sort.suggest_flow("energy", unplugged) == 1
    assert review.read_file(review.REVIEW_FILE) == rows
    assert "unplugged drive" in capsys.readouterr().out


def test_apply_in_sheet_mode_reads_and_writes_the_sheet(lib, monkeypatch):
    saved = []
    monkeypatch.setattr(sort.sheet, "read", lambda s: [Row("A.m4a", "House/Tech House", ok=True),
                                                       Row("B.m4a", "skip", pick="Afro House", ok=True)])
    monkeypatch.setattr(sort.sheet, "write", lambda s, rows: saved.append(rows))
    assert sort.apply_flow(_settings(lib, REVIEW="sheet", SHEET_ID="abc")) == 0
    assert (lib / "House" / "Tech House" / "A.m4a").exists()
    assert (lib / "House" / "Afro House" / "B.m4a").exists()  # your pick wins over "skip"
    assert saved == [[]]


def test_an_unreachable_sheet_changes_nothing(lib, monkeypatch, capsys):
    def boom(s):
        raise ClaudeError("Claude Code: Not logged in")
    monkeypatch.setattr(sort.sheet, "read", boom)
    assert sort.apply_flow(_settings(lib, REVIEW="sheet", SHEET_ID="abc")) == 1
    assert "Not logged in" in capsys.readouterr().out
    assert len(os.listdir(lib / "_staging")) == 6


def test_crate_run_sorts_only_when_sorting_is_on(monkeypatch):
    import run
    steps = []
    monkeypatch.setattr(run, "prompt_ytdlp_update", lambda: None)
    monkeypatch.setattr(run, "run_step", lambda label, script: steps.append(script))
    monkeypatch.setattr(run, "SETTINGS", load_settings({"SORT_MODE": "none"}))
    run.main()
    assert steps == ["sync.py"]
    monkeypatch.setattr(run, "SETTINGS", load_settings({"SORT_MODE": "genre"}))
    run.main()
    assert steps == ["sync.py", "sync.py", "sort.py"]


def test_apply_files_a_ticked_row_whose_name_the_sheet_retyped(lib, monkeypatch):
    (lib / "_staging" / "Don’t Stop.m4a").write_bytes(b"audio")
    saved = []
    monkeypatch.setattr(sort.sheet, "read", lambda s: [Row("don't stop.m4a", "House/Tech House", ok=True)])
    monkeypatch.setattr(sort.sheet, "write", lambda s, rows: saved.append(rows))
    assert sort.apply_flow(_settings(lib, REVIEW="sheet", SHEET_ID="abc")) == 0
    assert (lib / "House" / "Tech House" / "Don’t Stop.m4a").exists()


def test_ctrl_c_during_suggestions_still_saves_what_was_done(lib, monkeypatch, capsys):
    _fake_genre(monkeypatch, error=ClaudeError("stopped with Ctrl+C"))
    assert sort.suggest_flow("genre", _settings(lib)) == 1
    assert len(review.read_file(review.REVIEW_FILE)) == 6
    assert "stopped with Ctrl+C" in capsys.readouterr().out
