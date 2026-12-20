import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from core import sheet
from core.claude_cli import ClaudeError
from core.config import load_settings
from fake_claude import answer, calls, put_fake_claude
from core.review import Row

S = load_settings({"REVIEW": "sheet", "SHEET_ID": "abc123"})


def _args(d, n=0):
    return calls(d)[n]["args"]


def test_create_makes_the_sheet_through_drive_and_returns_its_id(tmp_path, monkeypatch):
    d = put_fake_claude(tmp_path / "bin", monkeypatch, [answer({"id": "new-id", "url": "u", "checkboxes": True})])
    assert sheet.create(load_settings({})) == "new-id"
    args = _args(d)
    allowed = args[args.index("--allowedTools") + 1:]
    assert "mcp__claude_ai_Google_Drive__create_file" in allowed and "mcp__claude_ai_Google_Sheets" in allowed
    assert args[args.index("--model") + 1] == "haiku" and "--strict-mcp-config" not in args
    assert "crate — sort review" in args[1] and "File, Suggested, Sure, Why, My pick, OK" in args[1]


def test_read_gets_ticks_and_your_picks_and_ignores_the_header(tmp_path, monkeypatch):
    rows = [["File", "Suggested", "Sure", "Why", "My pick", "OK"],
            ["A - X.mp3", "House/Tech House", "high", "Beatport: Tech House", "", "TRUE"],
            ["B - Y.mp3", "skip", "high", "pop", "Afro House", "x"],
            ["C - Z.mp3", "peak", "", "energy 74 · ⚠ already there", "", "FALSE"],
            ["", "", "", "", "", ""],
            ["D - W.mp3", "House/Afro House"]]
    put_fake_claude(tmp_path / "bin", monkeypatch, [answer({"rows": rows})])
    assert sheet.read(S) == [
        Row("A - X.mp3", "House/Tech House", "high", "Beatport: Tech House", ok=True),
        Row("B - Y.mp3", "skip", "high", "pop", ok=True, pick="Afro House"),
        Row("C - Z.mp3", "peak", "", "energy 74", problem="already there"),
        Row("D - W.mp3", "House/Afro House"),
    ]


def test_write_replaces_the_rows_keeping_picks_ticks_and_problems(tmp_path, monkeypatch):
    d = put_fake_claude(tmp_path / "bin", monkeypatch, [answer({"written": 2})])
    sheet.write(S, [Row("A - X.mp3", "House/Tech House", "high", "Beatport", ok=True, pick="Afro House"),
                    Row("C - Z.mp3", "peak", "", "energy 74", problem="already there")])
    prompt = _args(d)[1]
    assert "abc123" in prompt and "A2:F2000" in prompt
    payload = json.loads(prompt[prompt.index("[["):prompt.index("]]") + 2])
    assert payload == [["A - X.mp3", "House/Tech House", "high", "Beatport", "Afro House", True],
                       ["C - Z.mp3", "peak", "", "energy 74 · ⚠ already there", "", False]]


def test_a_partly_written_sheet_is_an_error(tmp_path, monkeypatch):
    put_fake_claude(tmp_path / "bin", monkeypatch, [answer({"written": 1})])
    with pytest.raises(ClaudeError):
        sheet.write(S, [Row("A.mp3", "peak"), Row("B.mp3", "peak")])


def test_link():
    assert sheet.url("abc123") == "https://docs.google.com/spreadsheets/d/abc123/edit"


def test_reading_only_asks_for_rows_with_a_file_name_and_has_a_short_time_limit(tmp_path, monkeypatch):
    d = put_fake_claude(tmp_path / "bin", monkeypatch, [answer({"rows": []})])
    seen = {}
    real_run = sheet.claude_cli.run
    monkeypatch.setattr(sheet.claude_cli, "run", lambda *a, **k: seen.update(k) or real_run(*a, **k))
    sheet.read(S)
    prompt = _args(d)[1]
    assert "File (column A) is empty" in prompt
    assert seen["timeout"] == sheet.TIMEOUT <= 180 and seen["label"] == "Reading your review sheet"


def test_empty_tick_box_rows_are_ignored(tmp_path, monkeypatch):
    rows = [["", "", "", "", "", "FALSE"]] * 500 + [["A - X.mp3", "House/Tech House", "high", "why", "", "TRUE"]]
    put_fake_claude(tmp_path / "bin", monkeypatch, [answer({"rows": rows})])
    assert [r.file for r in sheet.read(S)] == ["A - X.mp3"]
