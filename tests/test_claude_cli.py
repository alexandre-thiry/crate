import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from core import claude_cli
from core.claude_cli import ClaudeError, available, run
from core.config import load_settings
from fake_claude import answer, calls, put_fake_claude

SCHEMA = {"type": "object", "properties": {"ok": {"type": "string"}}, "required": ["ok"]}


def test_run_returns_the_structured_answer_and_only_gives_the_tools_asked_for(tmp_path, monkeypatch):
    d = put_fake_claude(tmp_path / "bin", monkeypatch, [answer({"ok": "yes"})])
    out = run("hello", SCHEMA, model="sonnet", tools="WebSearch,WebFetch", allowed=["WebSearch", "WebFetch"],
              settings=load_settings({}))
    assert out == {"ok": "yes"}
    args = calls(d)[0]["args"]
    assert args[:2] == ["-p", "hello"]
    assert args[args.index("--model") + 1] == "sonnet"
    assert args[args.index("--tools") + 1] == "WebSearch,WebFetch"
    assert args[args.index("--output-format") + 1] == "json"
    assert "--json-schema" in args and "--strict-mcp-config" in args
    assert calls(d)[0]["cwd"] != claude_cli.PROJECT_DIR  # the project's own CLAUDE.md isn't loaded


def test_sheet_calls_keep_the_connectors(tmp_path, monkeypatch):
    d = put_fake_claude(tmp_path / "bin", monkeypatch, [answer({"ok": "yes"})])
    run("x", SCHEMA, model="haiku", tools="ToolSearch", strict_mcp=False, settings=load_settings({}))
    assert "--strict-mcp-config" not in calls(d)[0]["args"]


def test_not_logged_in_is_one_clear_error(tmp_path, monkeypatch):
    put_fake_claude(tmp_path / "bin", monkeypatch,
                    [{"type": "result", "is_error": True, "result": "Not logged in · Please run /login"}])
    with pytest.raises(ClaudeError) as e:
        run("x", SCHEMA, model="haiku", tools="", settings=load_settings({}))
    assert "Not logged in" in str(e.value)


@pytest.mark.parametrize("reply", ["this is not json", {"type": "result", "is_error": False, "result": "hi"}])
def test_an_unreadable_or_incomplete_answer_is_an_error(tmp_path, monkeypatch, reply):
    put_fake_claude(tmp_path / "bin", monkeypatch, [reply])
    with pytest.raises(ClaudeError):
        run("x", SCHEMA, model="haiku", tools="", settings=load_settings({}))


@pytest.mark.parametrize("reply", ["null", "[]", '"text"'])
def test_json_that_is_not_an_answer_is_an_error_not_a_crash(tmp_path, monkeypatch, reply):
    put_fake_claude(tmp_path / "bin", monkeypatch, [reply])
    with pytest.raises(ClaudeError):
        run("x", SCHEMA, model="haiku", tools="", settings=load_settings({}))


def test_a_crash_is_an_error(tmp_path, monkeypatch):
    put_fake_claude(tmp_path / "bin", monkeypatch, [""])
    monkeypatch.setenv("FAKE_CLAUDE_EXIT", "1")
    with pytest.raises(ClaudeError):
        run("x", SCHEMA, model="haiku", tools="", settings=load_settings({}))


def test_not_installed(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert not available()
    with pytest.raises(ClaudeError) as e:
        run("x", SCHEMA, model="haiku", tools="", settings=load_settings({}))
    assert "isn't installed" in str(e.value)


def test_api_key_from_settings_is_passed_to_claude(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    d = put_fake_claude(tmp_path / "bin", monkeypatch, [answer({"ok": "yes"})])
    run("x", SCHEMA, model="haiku", tools="", settings=load_settings({"ANTHROPIC_API_KEY": "sk-test"}))
    run("x", SCHEMA, model="haiku", tools="", settings=load_settings({}))
    assert [c["api_key"] for c in calls(d)] == ["sk-test", None]


def test_cost_is_added_up(tmp_path, monkeypatch):
    put_fake_claude(tmp_path / "bin", monkeypatch, [answer({"ok": "a"}, cost=0.25), answer({"ok": "b"}, cost=0.5)])
    monkeypatch.setattr(claude_cli, "spent", 0.0)
    run("x", SCHEMA, model="haiku", tools="", settings=load_settings({}))
    run("x", SCHEMA, model="haiku", tools="", settings=load_settings({}))
    assert claude_cli.spent == pytest.approx(0.75)


def test_claude_is_told_there_is_no_input_so_it_never_waits_for_it(tmp_path, monkeypatch):
    put_fake_claude(tmp_path / "bin", monkeypatch, [answer({"ok": "yes"})])
    seen = {}
    real = claude_cli.subprocess.run
    monkeypatch.setattr(claude_cli.subprocess, "run", lambda *a, **k: seen.update(k) or real(*a, **k))
    run("x", SCHEMA, model="haiku", tools="", settings=load_settings({}))
    assert seen.get("stdin") == claude_cli.subprocess.DEVNULL


def test_a_call_that_takes_too_long_stops_with_a_clear_message(tmp_path, monkeypatch):
    put_fake_claude(tmp_path / "bin", monkeypatch, [answer({"ok": "yes"})])
    monkeypatch.setenv("FAKE_CLAUDE_SLEEP", "3")
    with pytest.raises(ClaudeError) as e:
        run("x", SCHEMA, model="haiku", tools="", settings=load_settings({}), timeout=1, label="Reading your review sheet")
    assert "Reading your review sheet took too long" in str(e.value)


def test_the_spinner_shows_a_timer_and_ends_with_a_tick():
    import io
    from core.spinner import spinner
    out = io.StringIO()
    with spinner("Reading your review sheet", stream=out, enabled=True, interval=0.01):
        import time
        time.sleep(0.05)
    text = out.getvalue()
    assert "Reading your review sheet" in text and "0:00" in text
    assert text.rstrip().endswith("✓ Reading your review sheet (0:00)")
    quiet = io.StringIO()
    with spinner("x", stream=quiet, enabled=False):
        pass
    assert quiet.getvalue() == ""
