import ast
import os
import stat
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

import init
from core.claude_cli import ClaudeError
from core.config import read_env

INIT_PY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "init.py")


def test_init_still_parses_on_python_39_so_it_can_say_what_is_wrong():
    with open(INIT_PY) as f:
        ast.parse(f.read(), feature_version=(3, 9))
    msg = init.python_message((3, 9, 6))
    assert "3.10" in msg and "3.9" in msg and "python.org" in msg
    assert init.python_message((3, 12, 0)) is None


@pytest.mark.parametrize("text,expected", [
    ("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=abc", "37i9dQZF1DXcBWIGoYBM5M"),
    ("spotify:playlist:37i9dQZF1DXcBWIGoYBM5M", "37i9dQZF1DXcBWIGoYBM5M"),
    ("37i9dQZF1DXcBWIGoYBM5M", "37i9dQZF1DXcBWIGoYBM5M"),
    ("https://open.spotify.com/album/37i9dQZF1DXcBWIGoYBM5M", None),
    ("hello", None),
])
def test_spotify_playlist_links(text, expected):
    assert init.spotify_playlist_id(text) == expected


@pytest.mark.parametrize("text,ok", [
    ("https://soundcloud.com/ixcily/sets/dj-master-playlist/s-MQ1zxknucbN?si=4", True),
    ("soundcloud.com/user/sets/house", True),
    ("https://on.soundcloud.com/AbCdEf", True),
    ("https://soundcloud.com/user/a-track", False),
    ("https://example.com/sets/x", False),
])
def test_soundcloud_playlist_links(text, ok):
    assert init.soundcloud_playlist_ok(text) == ok


def test_the_crate_command_is_added_once_with_a_backup(tmp_path):
    rc = tmp_path / ".zshrc"
    rc.write_text("alias ll='ls -l'\n")
    assert init.add_crate_function(str(rc), "/path/to/crate")
    text = rc.read_text()
    assert "alias ll='ls -l'" in text and 'crate() {' in text and '"/path/to/crate/venv/bin/python"' in text
    assert (tmp_path / ".zshrc.crate-backup").read_text() == "alias ll='ls -l'\n"
    assert not init.add_crate_function(str(rc), "/path/to/crate")
    assert rc.read_text() == text


def test_an_existing_crate_function_is_left_alone(tmp_path):
    rc = tmp_path / ".zshrc"
    rc.write_text('crate() {\n  local script="${1:-run}"\n}\n')
    assert not init.add_crate_function(str(rc), "/x") and init.has_crate_function(str(rc))


def test_shell_rc(tmp_path):
    assert init.shell_rc("/bin/zsh", str(tmp_path)) == str(tmp_path / ".zshrc")
    assert init.shell_rc("/bin/bash", str(tmp_path)) == str(tmp_path / ".bashrc")
    assert init.shell_rc("", str(tmp_path)) == str(tmp_path / ".zshrc")


def test_typed_genres_become_folders(tmp_path):
    rels = init.create_genre_folders(str(tmp_path), "Tech House, Afro House , ,Techno/Peak Time, ../escape")
    assert rels == ["Tech House", "Afro House", "Techno_Peak Time", "_escape"]
    assert all((tmp_path / r).is_dir() for r in rels)


@pytest.mark.parametrize("typed", ["{}/My\\ Music ", "'{}/My Music'", '"{}/My Music"'])
def test_a_music_folder_dragged_into_the_terminal_is_understood(tmp_path, monkeypatch, typed):
    # dragging a folder onto Terminal pastes it with escaped spaces (or quotes): that's the existing folder
    (tmp_path / "My Music").mkdir()
    answers = iter([typed.format(tmp_path), "1"])
    monkeypatch.setattr(init.ui, "interactive", lambda: False)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    a = {}
    init.step_music(a)
    assert a["MUSIC_DIR"] == str(tmp_path / "My Music")
    assert sorted(os.listdir(tmp_path)) == ["My Music"]  # no stray "My\ Music" folder made


def test_the_sheet_falls_back_to_the_text_file_when_google_is_not_connected(monkeypatch, capsys):
    def boom(settings):
        raise ClaudeError("Claude Code: no Google tools")
    monkeypatch.setattr(init.sheet, "create", boom)
    assert init.setup_sheet({"REVIEW": "sheet"}) == ("file", "")
    assert "text file" in capsys.readouterr().out
    monkeypatch.setattr(init.sheet, "create", lambda settings: "new-id")
    assert init.setup_sheet({"REVIEW": "sheet"}) == ("sheet", "new-id")
    assert init.setup_sheet({"REVIEW": "sheet", "SHEET_ID": "kept"}) == ("sheet", "kept")


def test_a_full_setup_with_typed_answers(tmp_path, monkeypatch):
    music = tmp_path / "Music"
    for d in ("House/Afro House", "House/Tech House", "Classics/Party"):
        (music / d).mkdir(parents=True)
    (tmp_path / "home").mkdir()
    (tmp_path / "project").mkdir()
    env_file = tmp_path / "project" / ".env"
    env_file.write_text("SOUNDCLOUD_PLAYLIST_URL=https://soundcloud.com/u/sets/old\nCUSTOM=keep\n")
    monkeypatch.setattr(init, "ENV_FILE", str(env_file))
    monkeypatch.setattr(init, "PROJECT_DIR", str(tmp_path / "project"))
    monkeypatch.setattr(init, "PREFS_FILE", str(tmp_path / "project" / "genre_prefs.md"))
    monkeypatch.setattr(init, "COOKIES_FILE", str(tmp_path / "project" / "soundcloud.cookies"))
    monkeypatch.setattr(init, "ensure_venv", lambda energy: True)
    monkeypatch.setattr(init, "ensure_ffmpeg", lambda: True)
    monkeypatch.setattr(init.claude_cli, "available", lambda: True)
    monkeypatch.setattr(init.sheet, "create", lambda settings: "sheet-123")
    monkeypatch.setattr(init.ui, "interactive", lambda: False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SHELL", "/bin/zsh")
    answers = iter([
        str(music),                                              # music folder
        "1", "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M", "my-client-id",  # Spotify
        "1", "",                                                 # SoundCloud: yes, keep the current link
        "1",                                                     # Claude Code: logged in
        "1",                                                     # sort mode: genre
        "1",                                                     # review: Google Sheet
        "1",                                                     # add the crate command
        "",                                                      # summary: save
    ])
    tree_rows = iter(["3"])  # the picker lists 1 Classics, 2 Party, 3 House, 4 Afro House, 5 Tech House
    monkeypatch.setattr("builtins.input", lambda prompt="": next(tree_rows) if "Numbers to tick" in prompt
                        else next(answers))
    monkeypatch.setattr(init.ui.getpass, "getpass", lambda prompt="": "my-secret")
    init.run_setup()
    env = read_env(str(env_file))
    assert env["MUSIC_DIR"] == str(music) and env["CUSTOM"] == "keep"
    assert env["SPOTIFY_PLAYLIST_ID"] == "37i9dQZF1DXcBWIGoYBM5M" and env["SPOTIFY_CLIENT_SECRET"] == "my-secret"
    assert env["SOUNDCLOUD_PLAYLIST_URL"] == "https://soundcloud.com/u/sets/old"
    assert env["SORT_MODE"] == "genre" and env["GENRE_DIRS"] == "House" and env["GENRE_SKIP"] == "Classics"
    assert env["REVIEW"] == "sheet" and env["SHEET_ID"] == "sheet-123"
    assert stat.S_IMODE(os.stat(env_file).st_mode) == 0o600
    assert "crate() {" in (tmp_path / "home" / ".zshrc").read_text()
    assert (tmp_path / "project" / "genre_prefs.md").exists()


def test_choosing_the_sheet_again_can_make_a_new_one(monkeypatch):
    monkeypatch.setattr(init.sheet, "create", lambda settings: "brand-new")
    picks = iter([0, 1])  # Google Sheet, then "Make a new sheet"
    monkeypatch.setattr(init.ui, "choose", lambda title, options, default=0: next(picks))
    a = {"SORT_MODE": "genre", "_claude": "account", "REVIEW": "sheet", "SHEET_ID": "old-deleted"}
    init.step_review(a)
    assert (a["REVIEW"], a["SHEET_ID"]) == ("sheet", "brand-new")
    picks = iter([0, 0])  # Google Sheet, then "Keep using it"
    init.step_review(a)
    assert a["SHEET_ID"] == "brand-new"


PRIVATE = {"SPOTIFY_PLAYLIST_ID": "37i9dQZF1DXcBWIGoYBM5M", "SPOTIFY_CLIENT_ID": "clientid123456",
           "SPOTIFY_CLIENT_SECRET": "secret987", "SOUNDCLOUD_PLAYLIST_URL": "https://soundcloud.com/me/sets/x/s-PRIVATE"}


def test_saved_playlists_and_app_keys_never_appear_on_screen(monkeypatch, capsys):
    shown = []
    monkeypatch.setattr(init.ui, "interactive", lambda: False)
    monkeypatch.setattr("builtins.input", lambda prompt="": shown.append(prompt) or ("1" if "Choose" in prompt else ""))
    monkeypatch.setattr(init.ui.getpass, "getpass", lambda prompt="": shown.append(prompt) or "")
    a = dict(PRIVATE)
    init.step_spotify(a)
    init.step_soundcloud(a)
    items = init.summary_items({**a, "MUSIC_DIR": "~/Desktop/Music", "_claude": "account"})
    screen = "\n".join(shown) + capsys.readouterr().out + "\n".join(f"{l}: {v}" for l, v, _ in items)
    for value in PRIVATE.values():
        assert value not in screen
    assert {k: a[k] for k in PRIVATE} == PRIVATE  # Enter kept every saved value
    assert "~/Desktop/Music" in screen  # the music folder is just a path: still shown
