#!/usr/bin/env python3
"""
Crate — fixname.py
Fixes names that sync/grab had to guess (listed in guesses.txt), or any file you pass.

Usage:
  crate fixname show                 list guesses not dealt with yet (also: crate fixname)
  crate fixname 4                    swap title and artist of #4
  crate fixname 4 "Track - Artist"   set exactly that name on #4
  crate fixname a                    swap all listed guesses
  crate fixname ok 4  /  ok a        name is right: remove #4 / all from the list
  crate fixname <file> ["Track - Artist"]   same, for any file (drag it into the terminal)

A fix renames the file to "Track - Artist.ext" and rewrites its title/artist tags (also the INFO chunk
rekordbox reads for WAVs). Audio, comments, cover and archive.txt are never touched; nothing is overwritten.
"""

import os
import sys
import unicodedata

import mutagen

from core import guesses
from core.config import SETTINGS
from core.naming import swap_parts
from sync import sanitize_filename, set_title_artist

MUSIC_DIR = SETTINGS.music_dir
USAGE = __doc__[__doc__.index("Usage:"):__doc__.index("A fix renames")].rstrip()


def parse(args):
    """→ ("show",) | ("swap", id|path) | ("set", id|path, "Track - Artist") | ("swap_all",) | ("ok", [ids]|"all") | None."""
    if not args or args == ["show"]:
        return ("show",)
    if args == ["a"]:
        return ("swap_all",)
    if args[0] == "ok":
        if len(args) != 2:
            return None
        if args[1] == "a":
            return ("ok", "all")
        return ("ok", [int(args[1])]) if args[1].isdigit() else None
    if len(args) > 2:
        return None
    ref = int(args[0]) if args[0].isdigit() else args[0]
    if isinstance(ref, str) and not os.path.isfile(ref):
        return None
    return ("set", ref, args[1]) if len(args) == 2 else ("swap", ref)


def _nfc(s):
    return unicodedata.normalize("NFC", s)


def locate(path, music_dir=None):
    """The file itself, or — if it was moved — the one file with that name in the Music folders. None if 0 or 2+."""
    if os.path.isfile(path):
        return path
    name = _nfc(os.path.basename(path))
    hits = []
    for root, dirs, files in os.walk(music_dir or MUSIC_DIR):
        dirs[:] = [d for d in dirs if d != "_reorg"]
        hits += [os.path.join(root, f) for f in files if _nfc(f) == name]
    return hits[0] if len(hits) == 1 else None


def current_name(path):
    """(artist, title) from the tags, else from the 'Title - Artist' file name."""
    try:
        tags = mutagen.File(path).tags
        artist, title = str(tags.get("TPE1") or ""), str(tags.get("TIT2") or "")
        if artist and title:
            return artist, title
    except Exception:
        pass
    base = os.path.splitext(os.path.basename(path))[0]
    title, _, artist = base.rpartition(" - ")
    return (artist, title) if title else ("", base)


def rename_track(path, artist, title):
    """Retag + rename to 'Title - Artist.ext' in the same folder. FileExistsError if that name is taken."""
    ext = os.path.splitext(path)[1]
    target = os.path.join(os.path.dirname(path), sanitize_filename(f"{title} - {artist}") + ext)
    if os.path.exists(target) and not os.path.samefile(target, path):
        raise FileExistsError(target)
    set_title_artist(path, artist, title)
    os.rename(path, target)
    return target


def fix(path, new_name=None, entry_id=None):
    """Swap (no new_name) or set 'Track - Artist'. Returns True when done; prints why not otherwise."""
    label = f"#{entry_id} " if entry_id else ""
    if os.path.splitext(path)[1].lower() not in (".mp3", ".wav"):
        print(f"{label}{os.path.basename(path)}: only MP3 and WAV files can be fixed — skipped")
        return False
    found = locate(path)
    if not found:
        print(f"{label}{os.path.basename(path)}: moved and not found (or found twice) — "
              f"pass the file instead: crate fixname <file>")
        return False
    if new_name:
        if " - " not in new_name:
            print(f'{label}name must look like "Track - Artist"')
            return False
        title, artist = (s.strip() for s in new_name.rsplit(" - ", 1))
    else:
        artist, title = swap_parts(*current_name(found))
    if not artist.strip() or not title.strip():
        print(f'{label}{os.path.basename(found)}: no "Track - Artist" to work with — set it: '
              f'crate fixname <file> "Track - Artist"')
        return False
    try:
        new_path = rename_track(found, artist, title)
    except FileExistsError as e:
        print(f"{label}{os.path.basename(str(e))} already exists — skipped (delete the duplicate first)")
        return False
    except Exception as e:
        print(f"{label}{os.path.basename(found)}: couldn't retag it ({e}) — skipped, nothing changed")
        return False
    print(f"{label}{os.path.basename(found)}  →  {os.path.basename(new_path)}")
    return True


def main(args):
    action = parse(args)
    if action is None:
        print(USAGE)
        return 1
    _, entries = guesses.load()
    by_id = dict(entries)
    kind = action[0]

    if kind == "ok":
        ids = list(by_id) if action[1] == "all" else [i for i in action[1] if i in by_id]
        guesses.remove(ids)
        print("Marked ok: " + (", ".join(f"#{i}" for i in ids) or "nothing"))
    elif kind == "swap_all":
        guesses.remove([i for i, p in entries if fix(p, entry_id=i)])
    elif kind in ("swap", "set"):
        ref, new_name = action[1], action[2] if kind == "set" else None
        if isinstance(ref, int):
            if ref not in by_id:
                print(f"No guess #{ref} in the list.")
                return 1
            if fix(by_id[ref], new_name, entry_id=ref):
                guesses.remove([ref])
        elif fix(ref, new_name):
            guesses.remove([i for i, p in entries if _nfc(p) == _nfc(os.path.abspath(ref))])

    _, left = guesses.load()
    print(("\n" if kind != "show" else "") + (guesses.report(left) if left else "No guessed names left."))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
