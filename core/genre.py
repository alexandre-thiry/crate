"""
Crate — genre.py
Genre suggestions for staged tracks.

  1. Your history decides the clear cases for free: an artist whose tracks are all in one genre folder goes there;
     an artist whose tracks are all outside your genre folders (e.g. Classics) is a "skip".
  2. Everything else goes to Claude in groups of 20, with web search only (Beatport first), plus your history
     for each track and your preferences from genre_prefs.md. Claude answers with a folder or "skip".
"""

import os
import re
from collections import Counter

from . import claude_cli
from .config import PROJECT_DIR
from .folders import flatten, genre_folders, is_audio, list_tree, resolve
from .review import Row, name_key

PREFS_FILE = os.path.join(PROJECT_DIR, "genre_prefs.md")
BATCH = 20
MODEL = "sonnet"
WEB_TOOLS = ["WebSearch", "WebFetch"]

_SPLIT = re.compile(r"\s*,\s*|\s+&\s+|\s+(?:feat\.?|ft\.?|featuring|x|vs\.?)\s+", re.IGNORECASE)

SCHEMA = {
    "type": "object",
    "properties": {"rows": {"type": "array", "items": {
        "type": "object",
        "properties": {"file": {"type": "string"}, "target": {"type": "string"},
                       "sure": {"type": "string", "enum": ["high", "medium", "low"]}, "why": {"type": "string"}},
        "required": ["file", "target", "sure", "why"]}}},
    "required": ["rows"],
}


def split_artists(text):
    """ "A, B & C feat. D" → ["A", "B", "C", "D"] """
    return [a.strip() for a in _SPLIT.split(text or "") if a.strip()]


def track_artists(path):
    """Artists of an audio file: its artist tag, else the crate file name "Title - Artist.ext"."""
    try:
        import mutagen
        f = mutagen.File(path, easy=True)
        tag = (f.tags.get("artist") if f is not None and f.tags is not None else None) or []
        if tag:
            return split_artists(", ".join(tag))
    except Exception:
        pass
    stem = os.path.splitext(os.path.basename(path))[0]
    return split_artists(stem.rsplit(" - ", 1)[1]) if " - " in stem else []


def artist_history(settings):
    """artist (lowercase) → Counter of the folders their tracks are in, across the whole library
    (staging, grab folders, hidden folders excluded)."""
    history = {}
    for node in flatten(list_tree(settings)):
        folder = os.path.join(settings.music_dir, *node.rel.split("/"))
        try:
            names = [e.name for e in os.scandir(folder) if e.is_file() and is_audio(e.name)]
        except OSError:
            continue
        for name in names:
            for artist in track_artists(os.path.join(folder, name)):
                history.setdefault(artist.lower(), Counter())[node.rel] += 1
    return history


def _counts(artists, history):
    total = Counter()
    for a in artists:
        total.update(history.get(a.lower(), {}))
    return total


def _top_artist(artists, history, folder):
    return max(artists, key=lambda a: history.get(a.lower(), {}).get(folder, 0))


def decide(name, artists, history, folders):
    """A Row when your history makes the answer obvious, else None (Claude decides)."""
    counts = _counts(artists, history)
    if not counts:
        return None
    inside = [f for f in counts if f in folders]
    if len(inside) == 1 and len(counts) == 1:
        folder, n = inside[0], counts[inside[0]]
        artist = _top_artist(artists, history, folder)
        leaf = folder.rsplit("/", 1)[-1]
        return Row(name, folder, "high" if n > 1 else "medium",
                   f"{n} {artist} track{'s' if n > 1 else ''} in {leaf}")
    in_genre_area = [f for f in counts if any(g.lower().startswith(f.lower() + "/") for g in folders)]
    if not inside and not in_genre_area:  # (loose tracks in a ticked parent like House/ aren't "outside")
        folder = counts.most_common(1)[0][0]
        return Row(name, "skip", "high", f"your other {_top_artist(artists, history, folder)} tracks are in {folder}")
    return None


def read_prefs():
    try:
        with open(PREFS_FILE, encoding="utf-8") as f:
            return "\n".join(l for l in f.read().splitlines() if l.strip() and not l.lstrip().startswith("#"))
    except OSError:
        return ""


def build_prompt(tracks, folders, prefs):
    """tracks: [(file name, artists, Counter of folders)]"""
    lines = [
        "You sort a DJ's new tracks into their genre folders. For each track below, pick ONE folder from the list,",
        'or "skip" if it doesn\'t belong in any of them.', "",
        "Genre folders (answer with this exact text):", *[f"- {f}" for f in folders], "",
        "How to decide, in this order:",
        "1. The DJ's history (given per track): where the artist's other tracks already are.",
        "2. Look the track up on the web: Beatport's genre first (the most reliable for electronic music),",
        "   then Spotify, Discogs or the label.",
        "3. Only if the web gives nothing, use what you know.",
        "Be quick: at most 2 web searches per track. If a page won't open, use the search results' text.",
        'If it fits none of the folders (pop, rap, another genre this DJ doesn\'t sort here), answer "skip".', "",
        f"The DJ's preferences: {prefs or 'none'}", "",
        "For each track answer: file (exactly as given), target, sure (high/medium/low), and why: at most 6",
        'words naming the source, e.g. "Beatport: Afro House" or "Discogs: Garage House".',
        'File names are usually "Title - Artist".', "",
        "Tracks:",
    ]
    for i, (name, artists, counts) in enumerate(tracks, 1):
        hist = ", ".join(f"{n} in {f}" for f, n in counts.most_common()) or "none"
        lines.append(f'{i}. "{name}" — artist: {", ".join(artists) or "unknown"} — history: {hist}')
    return "\n".join(lines)


def _row_from_answer(item, folders):
    target = (item.get("target") or "").strip()
    if target.lower() == "skip":
        return Row(item["file"], "skip", item.get("sure", "low"), item.get("why", ""))
    folder = resolve(target, folders)
    if folder:
        return Row(item["file"], folder, item.get("sure", "low"), item.get("why", ""))
    return Row(item["file"], "skip", "low", f"suggested {target or 'nothing'}, not one of your genre folders")


def suggest(names, settings, history=None, progress=print):
    """Rows for these staged tracks (in the same order), and the ClaudeError that stopped it, if any.
    Tracks Claude didn't answer for are left out, so they're suggested again next time."""
    folders = genre_folders(settings)
    history = artist_history(settings) if history is None else history
    rows, pending = {}, []
    for name in names:
        artists = track_artists(os.path.join(settings.staging_dir, name))
        row = decide(name, artists, history, folders)
        if row:
            rows[name] = row
        else:
            pending.append((name, artists, _counts(artists, history)))
    error = None
    prefs = read_prefs()
    for start in range(0, len(pending), BATCH):
        chunk = pending[start:start + BATCH]
        progress(f"  asking Claude about {start + 1}–{start + len(chunk)} of {len(pending)}…")
        label = f"Claude is looking up tracks {start + 1}–{start + len(chunk)} of {len(pending)} (a few minutes)"
        try:
            answer = claude_cli.run(build_prompt(chunk, folders, prefs), SCHEMA, model=MODEL,
                                    tools=",".join(WEB_TOOLS), allowed=WEB_TOOLS, settings=settings, label=label)
        except claude_cli.ClaudeError as e:
            error = e
            break
        except KeyboardInterrupt:  # keep the groups already done; crate sort saves them
            error = claude_cli.ClaudeError("stopped with Ctrl+C")
            break
        asked = {name_key(name): name for name, _, _ in chunk}
        for item in answer.get("rows", []):
            name = asked.get(name_key(item.get("file") or ""))
            if name:  # matched even if Claude retyped the name slightly (’ → ', accents, case)
                rows[name] = _row_from_answer({**item, "file": name}, folders)
    return [rows[n] for n in names if n in rows], error
