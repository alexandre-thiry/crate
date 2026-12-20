import os
import stat
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.config import current_settings, load_settings, read_env, write_env

HOME = os.path.expanduser("~")


def test_defaults_match_current_layout():
    s = load_settings({})
    assert s.music_dir == os.path.join(HOME, "Desktop", "Music")
    assert s.staging_dir == os.path.join(s.music_dir, "_staging")
    assert s.grab_dir == os.path.join(s.music_dir, "Downloaded Playlists")
    assert s.energy_dir == os.path.join(s.music_dir, "Energy")
    assert s.spotify_redirect_uri == "http://127.0.0.1:8888/callback"
    assert s.sort_mode == "none" and s.review == "file"
    assert s.genre_dirs == () and s.genre_skip == ()


def test_dirs_follow_music_dir():
    s = load_settings({"MUSIC_DIR": "~/DJ"})
    assert s.music_dir == os.path.join(HOME, "DJ")
    assert s.staging_dir == os.path.join(HOME, "DJ", "_staging")
    assert s.grab_dir == os.path.join(HOME, "DJ", "Downloaded Playlists")
    assert s.energy_dir == os.path.join(HOME, "DJ", "Energy")


def test_explicit_dirs_win():
    s = load_settings({"MUSIC_DIR": "/m", "STAGING_DIR": "/in", "GRAB_DIR": "~/g", "ENERGY_DIR": "/e"})
    assert (s.staging_dir, s.grab_dir, s.energy_dir) == ("/in", os.path.join(HOME, "g"), "/e")


def test_genre_dirs_split_on_pipe():
    s = load_settings({"GENRE_DIRS": "House| Techno/Peak |", "GENRE_SKIP": "Classics"})
    assert s.genre_dirs == ("House", "Techno/Peak")
    assert s.genre_skip == ("Classics",)


def test_bad_values_fall_back():
    s = load_settings({"SORT_MODE": " Genre ", "REVIEW": "paper"})
    assert s.sort_mode == "genre" and s.review == "file"
    assert load_settings({"SORT_MODE": "random"}).sort_mode == "none"
    assert load_settings({"REVIEW": "Sheet"}).review == "sheet"


def test_spotify_and_soundcloud_flags():
    keys = {"SPOTIFY_CLIENT_ID": "a", "SPOTIFY_CLIENT_SECRET": "b"}
    assert not load_settings({}).has_spotify_keys
    assert load_settings(keys).has_spotify_keys and not load_settings(keys).has_spotify
    assert load_settings({**keys, "SPOTIFY_PLAYLIST_ID": "p"}).has_spotify
    assert not load_settings({"SPOTIFY_PLAYLIST_ID": "p"}).has_spotify  # a playlist without keys isn't usable
    assert load_settings({"SOUNDCLOUD_PLAYLIST_URL": "u"}).has_soundcloud
    assert not load_settings({}).has_soundcloud


def test_read_env_comments_quotes(tmp_path):
    p = tmp_path / ".env"
    p.write_text('# comment\nA=1\nB = "two words"\nC=\'x=y\'\n\nexport D=4\nbad line\nE="say \\"hi\\""\n')
    assert read_env(str(p)) == {"A": "1", "B": "two words", "C": "x=y", "D": "4", "E": 'say "hi"'}
    assert read_env(str(tmp_path / "missing")) == {}


def test_read_env_drops_trailing_comments_like_python_dotenv_did(tmp_path):
    # an .env that worked before (python-dotenv) must give the same values
    p = tmp_path / ".env"
    p.write_text("SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback  # the app's redirect\n"
                 'SPOTIFY_CLIENT_SECRET="abc def" # quoted\n'
                 "SOUNDCLOUD_PLAYLIST_URL='https://soundcloud.com/me/sets/house'\t# main\n"
                 "KEPT=abc#def\n")
    assert read_env(str(p)) == {"SPOTIFY_REDIRECT_URI": "http://127.0.0.1:8888/callback",
                                "SPOTIFY_CLIENT_SECRET": "abc def",
                                "SOUNDCLOUD_PLAYLIST_URL": "https://soundcloud.com/me/sets/house",
                                "KEPT": "abc#def"}


def test_write_env_keeps_unknown_keys_and_comments(tmp_path):
    p = tmp_path / ".env"
    p.write_text("# mine\nSPOTIFY_CLIENT_ID=old\nOTHER=keep\n")
    write_env(str(p), {"SPOTIFY_CLIENT_ID": "new", "MUSIC_DIR": "~/My Music"})
    text = p.read_text()
    assert "# mine" in text and "OTHER=keep" in text and "old" not in text
    assert read_env(str(p)) == {"SPOTIFY_CLIENT_ID": "new", "OTHER": "keep", "MUSIC_DIR": "~/My Music"}


def test_write_env_round_trips_awkward_values(tmp_path):
    p = tmp_path / ".env"
    values = {"A": 'quote " and # hash', "B": "", "C": "back\\slash", "D": "Tech House|Afro House"}
    write_env(str(p), values)
    assert read_env(str(p)) == values


def test_write_env_is_owner_only(tmp_path):
    p = tmp_path / ".env"
    write_env(str(p), {"A": "1"})
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600


def test_environment_variables_override_the_file(tmp_path):
    p = tmp_path / ".env"
    p.write_text("MUSIC_DIR=/from/file\nSORT_MODE=energy\n")
    s = current_settings(str(p), {"MUSIC_DIR": "/from/env", "UNRELATED": "x"})
    assert s.music_dir == "/from/env" and s.sort_mode == "energy"
