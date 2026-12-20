"""
Crate — config.py
All of crate's folders and logins in one place, read from .env (written by `crate init`).
Standard library only: init.py uses it before crate's own Python environment exists.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the crate folder, not core/
ENV_FILE = os.path.join(PROJECT_DIR, ".env")
COOKIES_FILE = os.path.join(PROJECT_DIR, "soundcloud.cookies")

KEYS = (
    "MUSIC_DIR", "STAGING_DIR", "GRAB_DIR", "ENERGY_DIR",
    "SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REDIRECT_URI", "SPOTIFY_PLAYLIST_ID",
    "SOUNDCLOUD_PLAYLIST_URL",
    "SORT_MODE", "GENRE_DIRS", "GENRE_SKIP", "REVIEW", "SHEET_ID", "ANTHROPIC_API_KEY",
)
SORT_MODES = ("genre", "energy", "none")
REVIEW_MODES = ("file", "sheet")
DEFAULT_REDIRECT_URI = "http://127.0.0.1:8888/callback"

_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")


@dataclass(frozen=True)
class Settings:
    music_dir: str
    staging_dir: str
    grab_dir: str
    energy_dir: str
    spotify_client_id: str
    spotify_client_secret: str
    spotify_redirect_uri: str
    spotify_playlist_id: str
    soundcloud_playlist_url: str
    sort_mode: str            # genre | energy | none
    genre_dirs: tuple         # folders (relative to music_dir) ticked as genres; a parent covers everything inside
    genre_skip: tuple         # folders left unticked at setup: never mentioned as "new"
    review: str               # file | sheet
    sheet_id: str
    anthropic_api_key: str

    @property
    def has_spotify_keys(self):
        return bool(self.spotify_client_id and self.spotify_client_secret)

    @property
    def has_spotify(self):
        return self.has_spotify_keys and bool(self.spotify_playlist_id)

    @property
    def has_soundcloud(self):
        return bool(self.soundcloud_playlist_url)


_QUOTED = re.compile(r"""^("(?:[^"\\]|\\.)*"|'[^']*')\s*(?:#.*)?$""")


def _unquote(value):
    """A .env value as python-dotenv reads it: quotes removed, or a trailing " # comment" dropped."""
    m = _QUOTED.match(value)
    if m:
        value = m.group(1)
    else:
        value = re.sub(r"\s+#.*$", "", value)
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return re.sub(r'\\(["\\])', r"\1", value[1:-1])
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1]
    return value


def read_env(path):
    """KEY=VALUE pairs from a .env file (comments, blank lines and malformed lines ignored). Missing file → {}."""
    values = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.lstrip().startswith("#"):
                    continue
                m = _LINE.match(line)
                if m:
                    values[m.group(1)] = _unquote(m.group(2))
    except OSError:
        pass
    return values


def _quote(value):
    if value and re.fullmatch(r"[A-Za-z0-9_./:~@%+,-]+", value):
        return value
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def write_env(path, values):
    """Set these keys in the .env file: existing lines are updated in place, comments and other keys are kept,
    new keys are added at the end. The file is readable by its owner only (it holds logins)."""
    lines = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    remaining = dict(values)
    for i, line in enumerate(lines):
        m = _LINE.match(line)
        if m and not line.lstrip().startswith("#") and m.group(1) in remaining:
            key = m.group(1)
            lines[i] = f"{key}={_quote(str(remaining.pop(key)))}"
    lines += [f"{key}={_quote(str(value))}" for key, value in remaining.items()]
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(path, 0o600)


def _path(value, default):
    return os.path.expanduser(value) if value else default


def _choice(value, allowed, default):
    value = (value or "").strip().lower()
    return value if value in allowed else default


def _list(value):
    return tuple(part.strip().strip("/") for part in (value or "").split("|") if part.strip().strip("/"))


def load_settings(env):
    """Settings from a dict of .env values, with defaults that match crate's original layout."""
    get = lambda key: (env.get(key) or "").strip()
    music = _path(get("MUSIC_DIR"), os.path.expanduser("~/Desktop/Music"))
    return Settings(
        music_dir=music,
        staging_dir=_path(get("STAGING_DIR"), os.path.join(music, "_staging")),
        grab_dir=_path(get("GRAB_DIR"), os.path.join(music, "Downloaded Playlists")),
        energy_dir=_path(get("ENERGY_DIR"), os.path.join(music, "Energy")),
        spotify_client_id=get("SPOTIFY_CLIENT_ID"),
        spotify_client_secret=get("SPOTIFY_CLIENT_SECRET"),
        spotify_redirect_uri=get("SPOTIFY_REDIRECT_URI") or DEFAULT_REDIRECT_URI,
        spotify_playlist_id=get("SPOTIFY_PLAYLIST_ID"),
        soundcloud_playlist_url=get("SOUNDCLOUD_PLAYLIST_URL"),
        sort_mode=_choice(get("SORT_MODE"), SORT_MODES, "none"),
        genre_dirs=_list(get("GENRE_DIRS")),
        genre_skip=_list(get("GENRE_SKIP")),
        review=_choice(get("REVIEW"), REVIEW_MODES, "file"),
        sheet_id=get("SHEET_ID"),
        anthropic_api_key=get("ANTHROPIC_API_KEY"),
    )


def current_settings(env_file=ENV_FILE, environ=None):
    """Settings from the .env file; environment variables with the same names win."""
    environ = os.environ if environ is None else environ
    values = read_env(env_file)
    values.update({key: environ[key] for key in KEYS if key in environ})
    return load_settings(values)


SETTINGS = current_settings()
