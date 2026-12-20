"""
Crate — filing.py
The only code that moves a staged track during sorting. It moves out of staging, into a genre folder or an
energy folder, never overwrites, and gives genre-sorted tracks their genre tag (the folder's name).
"""

import os
import shutil
import unicodedata

from mutagen.id3 import ID3, TCON, ID3NoHeaderError
from mutagen.wave import WAVE

from .folders import genre_folders
from .wavtags import write_info

ENERGY_LEVELS = ("peak", "warm up", "closing")


def write_genre(path, genre):
    """Genre tag: ID3 TCON for MP3s; for WAVs the ID3 chunk plus the INFO genre (IGNR), which is what rekordbox
    reads. INFO is written first, so if it can't be, nothing has changed. Other formats are left as they are."""
    lower = path.lower()
    if lower.endswith(".wav"):
        write_info(path, {"IGNR": genre})
        f = WAVE(path)
        if f.tags is None:
            f.add_tags()
        f.tags.setall("TCON", [TCON(encoding=3, text=genre)])
        f.save()
    elif lower.endswith(".mp3"):
        try:
            tags = ID3(path)
        except ID3NoHeaderError:
            tags = ID3()
        tags.setall("TCON", [TCON(encoding=3, text=genre)])
        tags.save(path)


def _same_name(name):
    return unicodedata.normalize("NFC", name).casefold()


def _already_there(folder, name):
    """Same file on a Mac: case and the way accents are stored don't count."""
    if os.path.exists(os.path.join(folder, name)):
        return True
    try:
        return _same_name(name) in (_same_name(n) for n in os.listdir(folder))
    except OSError:
        return False


def file_track(name, target, settings):
    """Move staging/<name> into `target`: a genre folder (path relative to the music folder) or an energy
    level ("peak", "warm up", "closing"). Returns (ok, message)."""
    src = os.path.join(settings.staging_dir, name)
    if os.path.basename(name) != name or name.startswith(".") or not os.path.isfile(src):
        return False, "not in staging"
    if target in ENERGY_LEVELS:
        folder, genre = os.path.join(settings.energy_dir, target), None
        os.makedirs(folder, exist_ok=True)
    elif target in genre_folders(settings):
        folder, genre = os.path.join(settings.music_dir, *target.split("/")), target.rsplit("/", 1)[-1]
    else:
        return False, "not a sort folder"
    if _already_there(folder, name):
        return False, "already there"
    dest = os.path.join(folder, name)
    shutil.move(src, dest)
    if genre:
        try:
            write_genre(dest, genre)
        except Exception as e:
            return True, f"moved to {target}, but the genre tag couldn't be written ({e})"
    return True, f"→ {target}"
