#!/usr/bin/env python3
"""
Crate — init.py
Sets crate up: its own Python environment and libraries, your folders, playlists and logins (.env), how new tracks
get sorted, and the `crate` command in your terminal.

  First time:  python3 init.py
  Later:       crate init   (the same screens, with your current answers filled in)
"""

import sys

MIN_PYTHON = (3, 10)


def python_message(version):
    """Why this Python can't run crate, or None. (This file stays readable by older Pythons so it can say so.)"""
    if tuple(version[:2]) >= MIN_PYTHON:
        return None
    return ("crate needs Python 3.10 or newer, but this is Python %d.%d.\n"
            "  Get a newer one from https://www.python.org/downloads/ (or: brew install python),\n"
            "  then run: python3 init.py" % (version[0], version[1]))


if __name__ == "__main__" and python_message(sys.version_info):
    print(python_message(sys.version_info))
    sys.exit(1)

import os  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402

from core import claude_cli  # noqa: E402
from core import sheet  # noqa: E402
from core import ui  # noqa: E402
from core.colors import bold, green, grey, red  # noqa: E402
from core.config import COOKIES_FILE, ENV_FILE, PROJECT_DIR, load_settings, read_env, write_env  # noqa: E402
from core.folders import compress, genre_folders, list_tree  # noqa: E402

PREFS_FILE = os.path.join(PROJECT_DIR, "genre_prefs.md")
SPOTIFY_HELP = ("  Spotify needs a free developer app: https://developer.spotify.com/dashboard → Create app,\n"
                "  add http://127.0.0.1:8888/callback as a Redirect URI, then copy its Client ID and Client Secret.")
COOKIES_HELP = ("  For SoundCloud Go+ quality: while logged in to soundcloud.com in Chrome, export its cookies with the\n"
                "  'Get cookies.txt LOCALLY' extension and save them as soundcloud.cookies in the crate folder.\n"
                "  crate works without it (lower quality on SoundCloud).")
PREFS_TEMPLATE = """\
# crate — your genre preferences, read by `crate sort` in genre mode.
# One rule per line, in your own words. Lines starting with # are ignored. Examples:
#   Beatport "Melodic House & Techno" → Melodic-Groovy
#   Afro-influenced tech house → Afro House
"""
MANAGED = ("MUSIC_DIR", "SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_PLAYLIST_ID", "SOUNDCLOUD_PLAYLIST_URL",
           "SORT_MODE", "GENRE_DIRS", "GENRE_SKIP", "REVIEW", "SHEET_ID", "ANTHROPIC_API_KEY")


# --- small pieces (tested on their own) ---------------------------------------------------------------------------

def spotify_playlist_id(text):
    text = text.strip()
    m = re.search(r"open\.spotify\.com/(?:intl-[a-z]+/)?playlist/([A-Za-z0-9]{22})", text) or \
        re.fullmatch(r"spotify:playlist:([A-Za-z0-9]{22})", text) or re.fullmatch(r"([A-Za-z0-9]{22})", text)
    return m.group(1) if m else None


def soundcloud_playlist_ok(text):
    return bool(re.search(r"(^|//|\.)soundcloud\.com/[^/]+/sets/[^/?#]+", text.strip()) or
                re.search(r"(^|//)on\.soundcloud\.com/\w+", text.strip()))


def shell_rc(shell, home):
    return os.path.join(home, ".bashrc" if os.path.basename(shell or "") == "bash" else ".zshrc")


def has_crate_function(rc):
    try:
        with open(rc, encoding="utf-8") as f:
            return bool(re.search(r"^\s*(function\s+)?crate\s*\(\)", f.read(), re.MULTILINE))
    except OSError:
        return False


def add_crate_function(rc, project_dir):
    """Add the `crate` command to the shell's startup file (backed up first). False if it's already there."""
    if has_crate_function(rc):
        return False
    if os.path.exists(rc):
        shutil.copyfile(rc, rc + ".crate-backup")
    with open(rc, "a", encoding="utf-8") as f:
        f.write(f'\n# crate — added by crate init\ncrate() {{\n'
                f'  "{project_dir}/venv/bin/python" "{project_dir}/${{1:-run}}.py" "${{@:2}}"\n}}\n')
    return True


def create_genre_folders(music_dir, text):
    rels = []
    for name in text.split(","):
        name = re.sub(r"[/\\]", "_", name.strip()).lstrip(".").strip()
        if name and name not in rels:
            os.makedirs(os.path.join(music_dir, name), exist_ok=True)
            rels.append(name)
    return rels


def setup_sheet(answers):
    """(REVIEW, SHEET_ID): a new Google Sheet through Claude, or the text file if that fails."""
    if answers.get("SHEET_ID"):
        return "sheet", answers["SHEET_ID"]
    print("Creating your Google Sheet…")
    try:
        sheet_id = sheet.create(load_settings(answers))
    except claude_cli.ClaudeError as e:
        print(red(f"  Couldn't create it ({e})."))
        print("  Using the text file instead. Connect Google in Claude (Settings → Connectors), then run crate init.")
        return "file", ""
    print(green(f"  ✓ {sheet.url(sheet_id)}"))
    return "sheet", sheet_id


def ensure_ffmpeg():
    if shutil.which("ffmpeg"):
        return True
    how = "brew install ffmpeg" if sys.platform == "darwin" else "sudo apt install ffmpeg"
    print(red(f"ffmpeg isn't installed, and crate needs it to make MP3s. Install it with: {how}"))
    return False


def venv_python():
    return os.path.join(PROJECT_DIR, "venv", "bin", "python")


def ensure_venv(energy):
    """crate's own Python environment with its libraries (+ librosa for energy sorting)."""
    if not os.path.exists(venv_python()):
        print("Creating crate's own Python environment…")
        subprocess.run([sys.executable, "-m", "venv", os.path.join(PROJECT_DIR, "venv")], check=True)
    files = ["requirements.txt"] + (["requirements-energy.txt"] if energy else [])
    print("Installing crate's libraries" + (" with energy analysis (a few minutes the first time)" if energy else "")
          + "…", end=" ", flush=True)
    args = [venv_python(), "-m", "pip", "install", "-q", "--disable-pip-version-check"]
    for name in files:
        args += ["-r", os.path.join(PROJECT_DIR, name)]
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode != 0:
        print(red("failed"))
        print("\n".join((result.stderr or result.stdout).strip().splitlines()[-5:]))
        return False
    print(green("done"))
    return True


# --- the questions ------------------------------------------------------------------------------------------------

def _yes_no(title, yes):
    return ui.choose(title, ["Yes", "No"], default=0 if yes else 1) == 0


def typed_path(text):
    """A folder typed or dragged onto the terminal: 'quoted' or with escaped spaces (My\\ Music) → the plain path."""
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1]
    return re.sub(r"\\(.)", r"\1", text)


def step_music(a):
    while True:
        path = typed_path(ui.ask_text("Where is your music folder?", a.get("MUSIC_DIR") or "~/Desktop/Music"))
        full = os.path.expanduser(path)
        if os.path.isdir(full):
            break
        if ui.choose(f"{full} doesn't exist yet.", ["Create it", "Type another folder"]) == 0:
            os.makedirs(full, exist_ok=True)
            break
    a["MUSIC_DIR"] = path


def step_spotify(a):
    if not _yes_no("Sync a Spotify playlist?", bool(a.get("SPOTIFY_PLAYLIST_ID"))):
        a["SPOTIFY_PLAYLIST_ID"] = ""
        print(grey("  (Spotify links in crate grab still work if you add the app keys later with crate init.)"))
        return
    while True:
        text = ui.ask_text("Spotify playlist link (Share → Copy link)", a.get("SPOTIFY_PLAYLIST_ID", ""), hidden=True)
        playlist = spotify_playlist_id(text)
        if playlist:
            a["SPOTIFY_PLAYLIST_ID"] = playlist
            break
        print(red("  That isn't a Spotify playlist link (it looks like https://open.spotify.com/playlist/…)."))
    if not a.get("SPOTIFY_CLIENT_ID"):
        print(SPOTIFY_HELP)
    a["SPOTIFY_CLIENT_ID"] = ui.ask_text("Spotify app Client ID", a.get("SPOTIFY_CLIENT_ID", ""), hidden=True)
    secret = ui.ask_secret("Spotify app Client Secret (hidden while you type)", bool(a.get("SPOTIFY_CLIENT_SECRET")))
    if secret:
        a["SPOTIFY_CLIENT_SECRET"] = secret


def step_soundcloud(a):
    if not _yes_no("Sync a SoundCloud playlist?", bool(a.get("SOUNDCLOUD_PLAYLIST_URL"))):
        a["SOUNDCLOUD_PLAYLIST_URL"] = ""
        return
    while True:
        text = ui.ask_text("SoundCloud playlist link", a.get("SOUNDCLOUD_PLAYLIST_URL", ""), hidden=True)
        if soundcloud_playlist_ok(text):
            a["SOUNDCLOUD_PLAYLIST_URL"] = text.strip()
            break
        print(red("  That isn't a SoundCloud playlist link (it looks like https://soundcloud.com/you/sets/…)."))
    if os.path.exists(COOKIES_FILE):
        print(green("  ✓ SoundCloud Go+ cookies found"))
    else:
        print(COOKIES_HELP)


def step_claude(a):
    default = 1 if a.get("ANTHROPIC_API_KEY") else 0 if claude_cli.available() else 2
    choice = ui.choose("Do you use Claude Code? (it can suggest a genre folder for each new track)",
                       ["Yes, logged in with my Claude account", "Yes, with an Anthropic API key", "No"], default)
    a["_claude"] = ("account", "api", "none")[choice]
    if choice == 2:
        a["ANTHROPIC_API_KEY"] = ""
        return
    if not claude_cli.available():
        print(red(f"  Claude Code isn't installed yet: {claude_cli.INSTALL_HINT}"))
    if choice == 1:
        key = ui.ask_secret("Anthropic API key (hidden while you type)", bool(a.get("ANTHROPIC_API_KEY")))
        if key:
            a["ANTHROPIC_API_KEY"] = key
        print(grey("  Genre sorting then costs API credits: about 4 cents per track Claude looks up."))
    else:
        a["ANTHROPIC_API_KEY"] = ""
        print(grey("  Genre sorting uses your Claude plan: about 4 cents of usage per track Claude looks up."))


def step_sort(a):
    modes = (["genre"] if a.get("_claude", "none") != "none" else []) + ["energy", "none"]
    labels = {"genre": "By genre: Claude suggests a folder, you approve",
              "energy": "By energy: peak / warm up / closing",
              "none": "Don't sort: I file new tracks myself"}
    current = a.get("SORT_MODE") if a.get("SORT_MODE") in modes else modes[0]
    a["SORT_MODE"] = modes[ui.choose("How should crate sort new tracks?", [labels[m] for m in modes],
                                     modes.index(current))]


def step_genres(a):
    if a.get("SORT_MODE") != "genre":
        return
    settings = load_settings(a)
    nodes = list_tree(settings)
    title = ("Which folders are genres crate can file into?\n"
             "Tick a parent to include everything inside it, even folders you add later.")
    ticked = ui.pick_tree(title, nodes, set(genre_folders(settings, nodes))) if nodes else set()
    while not ticked:
        if nodes and ui.choose("No folders ticked.", ["Tick folders", "Create new genre folders"]) == 0:
            ticked = ui.pick_tree(title, nodes, set())
            continue
        text = ui.ask_text("Type the genres you want, separated by commas (e.g. Tech House, Afro House, Techno)")
        created = create_genre_folders(settings.music_dir, text)
        if created:
            a["GENRE_DIRS"], a["GENRE_SKIP"] = "|".join(created), ""
            print(green(f"  ✓ Created: {', '.join(created)}"))
            return
    dirs, skip = compress(ticked, nodes)
    a["GENRE_DIRS"], a["GENRE_SKIP"] = "|".join(dirs), "|".join(skip)


def step_review(a):
    if a.get("SORT_MODE") not in ("genre", "energy"):
        return
    if a.get("_claude") != "account":
        a["REVIEW"] = "file"
        if a.get("_claude") == "api":
            print(grey("  The Google Sheet needs a Claude account with Google connected: using the text file."))
        return
    choice = ui.choose("How do you want to review sort suggestions?",
                       ["Google Sheet   (needs Google connected in your Claude account: Settings → Connectors)",
                        "Text file      (opens in your text editor)"],
                       0 if a.get("REVIEW") == "sheet" else 1)
    if choice == 0:
        if a.get("SHEET_ID") and ui.choose("You already have a review sheet.",
                                           [f"Keep using it ({sheet.url(a['SHEET_ID'])})",
                                            "Make a new sheet (e.g. if you deleted the old one)"]) == 1:
            a["SHEET_ID"] = ""
        a["REVIEW"], a["SHEET_ID"] = setup_sheet(a)
    else:
        a["REVIEW"] = "file"


def step_shell(a):
    rc = shell_rc(os.environ.get("SHELL", ""), os.path.expanduser("~"))
    a["_rc"] = rc
    if has_crate_function(rc):
        a["_shell"] = "set"
        print(green(f"  ✓ The crate command is already set up ({rc})."))
        return
    shown = rc.replace(os.path.expanduser("~"), "~", 1)
    a["_shell"] = "add" if _yes_no(f"Add the crate command to your terminal ({shown})?", True) else "skip"


STEPS = [step_music, step_spotify, step_soundcloud, step_claude, step_sort, step_genres, step_review, step_shell]


def summary_items(a):
    claude = {"account": "yes (Claude account)", "api": "yes (API key)", "none": "no"}.get(a.get("_claude"), "no")
    spotify = "off"  # playlist links and app keys are never shown on screen
    if a.get("SPOTIFY_PLAYLIST_ID"):
        keys = a.get("SPOTIFY_CLIENT_ID") and a.get("SPOTIFY_CLIENT_SECRET")
        spotify = "set ✓ (app keys ✓)" if keys else "set ✓ (app keys missing)"
    review = {"sheet": "Google Sheet", "file": "text file"}.get(a.get("REVIEW"), "text file")
    shell = {"set": "already set up", "add": "add it", "skip": "don't add"}.get(a.get("_shell"), "")
    return [
        ("Music folder", a.get("MUSIC_DIR", ""), [step_music]),
        ("Spotify playlist", spotify, [step_spotify]),
        ("SoundCloud playlist", "set ✓" if a.get("SOUNDCLOUD_PLAYLIST_URL") else "off", [step_soundcloud]),
        ("Claude Code", claude, [step_claude, step_sort, step_genres, step_review]),
        ("Sorting", a.get("SORT_MODE", "none"), [step_sort, step_genres, step_review]),
        ("Genre folders", (a.get("GENRE_DIRS") or "—").replace("|", ", "), [step_genres]),
        ("Review list", review, [step_review]),
        ("crate command", shell, [step_shell]),
    ]


def save(a):
    write_env(ENV_FILE, {k: a.get(k, "") for k in MANAGED})
    if os.path.exists(COOKIES_FILE):
        os.chmod(COOKIES_FILE, 0o600)
    settings = load_settings(a)
    os.makedirs(settings.staging_dir, exist_ok=True)
    if settings.sort_mode == "genre" and not os.path.exists(PREFS_FILE):
        with open(PREFS_FILE, "w", encoding="utf-8") as f:
            f.write(PREFS_TEMPLATE)
    if settings.sort_mode == "energy":
        ensure_venv(energy=True)
    added = a.get("_shell") == "add" and add_crate_function(a["_rc"], PROJECT_DIR)
    print(green("\n✓ Saved.") + grey(f" ({ENV_FILE}, readable only by you)"))
    if added:
        print(f"  The crate command was added to {a['_rc']}: open a new terminal window to use it.")
    print("  Next: crate sync" + ("  (the first time, your browser opens once to log in to Spotify)"
                                   if settings.has_spotify else ""))
    if settings.sort_mode == "genre":
        print(grey(f"  Your genre preferences for Claude go in {PREFS_FILE}"))


def run_setup():
    print(bold("crate setup") + grey("  (Ctrl+C to stop: nothing is saved until the end)"))
    ensure_ffmpeg()
    if not ensure_venv(energy=False):
        sys.exit(1)
    answers = dict(read_env(ENV_FILE))
    answers["_claude"] = "api" if answers.get("ANTHROPIC_API_KEY") else (
        "account" if answers.get("SORT_MODE") == "genre" or claude_cli.available() else "none")
    for i, step in enumerate(STEPS, 1):
        ui.STEP["text"] = f"crate setup · step {i} of {len(STEPS)}"
        step(answers)
    while True:
        ui.STEP["text"] = "crate setup · summary"
        items = summary_items(answers)
        change = ui.summary([(label, value) for label, value, _ in items])
        if change is None:
            break
        for step in items[change][2]:
            step(answers)
    save(answers)


if __name__ == "__main__":
    try:
        run_setup()
    except KeyboardInterrupt:
        print("\nSetup stopped. Nothing was saved.")
        sys.exit(1)
