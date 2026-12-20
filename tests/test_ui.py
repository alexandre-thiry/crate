import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from core import ui
from core.folders import Node


def _tree():
    return [Node("Classics", 0, 0, [Node("Classics/Party", 1, 122), Node("Classics/Rap", 1, 21)]),
            Node("House", 0, 0, [Node("House/Afro House", 1, 36), Node("House/Tech House", 1, 282)]),
            Node("Techno", 0, 90)]


def test_ticking_a_parent_ticks_everything_inside_and_partial_shows_a_dash():
    t = ui.TreeState(_tree(), {"Classics/Rap"})
    assert [t.mark(n) for n in t.rows] == ["-", " ", "x", " ", " ", " ", " "]
    t.cursor = 3  # House
    t.toggle()
    assert t.result() == {"Classics/Rap", "House/Afro House", "House/Tech House"}
    assert t.mark(t.rows[3]) == "x"
    t.toggle()
    assert t.result() == {"Classics/Rap"}
    t.cursor = 0  # Classics, partly ticked → ticks all
    t.toggle()
    assert t.result() == {"Classics/Party", "Classics/Rap"}


def test_tree_lines_show_cursor_boxes_indent_and_counts():
    t = ui.TreeState(_tree(), {"House/Tech House"})
    t.move(+5)
    lines = t.lines()
    assert lines[0].startswith("  [ ] Classics/")
    assert lines[5].startswith("❯ [x]   Tech House") and lines[5].rstrip().endswith("282")
    assert lines[3].startswith("  [-] House/")
    t.move(+10)
    assert t.cursor == 6 and t.move(-100) is None and t.cursor == 0


def test_parse_numbers():
    assert ui.parse_numbers("1, 3-5,7") == [1, 3, 4, 5, 7]
    with pytest.raises(ValueError):
        ui.parse_numbers("2-x")


def _answers(monkeypatch, *answers):
    it = iter(answers)

    def fake_input(prompt=""):
        try:
            return next(it)
        except StopIteration:
            raise EOFError
    monkeypatch.setattr("builtins.input", fake_input)


def test_plain_choose(monkeypatch, capsys):
    monkeypatch.setattr(ui, "interactive", lambda: False)
    _answers(monkeypatch, "9", "2")
    assert ui.choose("Review list?", ["Google Sheet", "Text file"], default=1) == 1
    _answers(monkeypatch, "")
    assert ui.choose("Review list?", ["Google Sheet", "Text file"], default=1) == 1
    _answers(monkeypatch)  # no input at all (piped): the default
    assert ui.choose("Review list?", ["Google Sheet", "Text file"], default=0) == 0
    assert "1) Google Sheet" in capsys.readouterr().out


def test_plain_tree_picker(monkeypatch):
    monkeypatch.setattr(ui, "interactive", lambda: False)
    _answers(monkeypatch, "4,7")
    assert ui.pick_tree("Genres?", _tree(), set()) == {"House/Afro House", "House/Tech House", "Techno"}
    _answers(monkeypatch, "")
    assert ui.pick_tree("Genres?", _tree(), {"Techno"}) == {"Techno"}


def test_text_and_secret_answers(monkeypatch):
    _answers(monkeypatch, "", "  ~/DJ  ")
    assert ui.ask_text("Music folder?", "~/Desktop/Music") == "~/Desktop/Music"
    assert ui.ask_text("Music folder?", "~/Desktop/Music") == "~/DJ"
    secrets = iter(["", "s3cret"])
    monkeypatch.setattr(ui.getpass, "getpass", lambda prompt="": next(secrets))
    assert ui.ask_secret("Client Secret?", has_value=True) is None  # Enter keeps the saved one
    assert ui.ask_secret("Client Secret?", has_value=True) == "s3cret"


def test_plain_summary(monkeypatch):
    monkeypatch.setattr(ui, "interactive", lambda: False)
    items = [("Music folder", "~/Desktop/Music"), ("Spotify secret", "••••••")]
    _answers(monkeypatch, "")
    assert ui.summary(items) is None
    _answers(monkeypatch, "3")
    assert ui.summary(items) == 1


def test_a_hidden_saved_answer_is_not_shown_but_enter_keeps_it(monkeypatch):
    prompts = []
    monkeypatch.setattr("builtins.input", lambda prompt="": prompts.append(prompt) or "")
    assert ui.ask_text("Spotify playlist link", "37i9dQZF1DXcBWIGoYBM5M", hidden=True) == "37i9dQZF1DXcBWIGoYBM5M"
    assert "37i9dQZF1DXcBWIGoYBM5M" not in prompts[0] and "saved" in prompts[0]


@pytest.mark.parametrize("typed,key", [("\x1b[A", "up"), ("\x1bOA", "up"), ("\x1b[B", "down"), ("\x1bOB", "down"),
                                       ("k", "up"), ("j", "down"), (" ", "space"), ("\r", "enter"), ("\n", "enter"),
                                       ("\x1b", None), ("q", None)])
def test_keys_in_both_terminal_modes(typed, key):
    chars = iter(typed)
    assert ui.parse_key(lambda: next(chars, "")) == key


def test_long_lists_show_a_window_that_follows_the_cursor():
    assert ui.window(5, 3, 15) == (0, 5)
    assert ui.window(50, 0, 10) == (0, 10)
    assert ui.window(50, 25, 10) == (20, 30)
    assert ui.window(50, 49, 10) == (40, 50)


def _run(keys, fn, *args):
    import io
    out = io.StringIO()
    it = iter(keys)
    result = fn(*args, read_key=lambda: next(it), out=out, width=60, height=20)
    return result, out.getvalue()


def test_a_choice_menu_runs_inline_and_collapses_to_one_line():
    result, screen = _run(["down", "down", "up", "enter"], ui._choose_inline,
                          "How should crate sort new tracks?", ["By genre", "By energy", "Don't sort"], 0)
    assert result == 1
    assert "\033[?1049h" not in screen  # no full-screen mode
    last = screen.rstrip("\n").split("\n")[-1]
    assert "How should crate sort new tracks?" in last and last.rstrip().endswith("By energy")


def test_the_tree_picker_runs_inline():
    result, screen = _run(["down", "down", "down", "space", "enter"], ui._pick_tree_inline,
                          "Which folders are genres?", _tree(), set())
    assert result == {"House/Afro House", "House/Tech House"}
    assert screen.rstrip("\n").split("\n")[-1].rstrip().endswith("2 folders ticked")


def test_menu_lines_never_wrap():
    result, screen = _run(["enter"], ui._choose_inline, "Pick", ["x" * 200], 0)
    assert all(len(line) <= 60 + 30 for line in screen.split("\n"))  # 60 columns + colour codes
