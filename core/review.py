"""
Crate — review.py
The sort review list: one row per staged track with a suggested folder, how sure, why, and a tick.
Text-file version (sort_review.txt); the Google Sheet version lives in sheet.py and uses the same Row.
"""

import os
import re
import unicodedata
from dataclasses import dataclass, replace

from .config import PROJECT_DIR

REVIEW_FILE = os.path.join(PROJECT_DIR, "sort_review.txt")
SURE_VALUES = ("high", "medium", "low")

HEADER = """\
# crate — sort review list
# Tick a line ([x]) to file it, then run: crate sort apply
# To file a track somewhere else, change the folder after the arrow. Unticked lines wait for later.
# "skip" lines are never filed: they disappear once you move the track yourself.
"""

_ROW = re.compile(
    r"^\[ ?(?P<tick>x?) ?\]\s+(?P<file>.+?\.(?:mp3|wav|aiff|aif|flac|m4a))\s+→\s+(?P<target>.*?)"
    r"(?:\s+#\s(?P<note>.*?))?\s*$", re.IGNORECASE)


@dataclass
class Row:
    file: str             # name of the track in staging
    target: str           # genre folder (relative path or folder name), energy level, or "skip"
    sure: str = ""        # high | medium | low ("" for energy)
    why: str = ""
    ok: bool = False      # ticked: file it on the next `crate sort apply`
    problem: str = ""     # why the last apply couldn't file it
    pick: str = ""        # your own choice ("My pick" in the sheet); wins over target

    @property
    def final(self):
        return self.pick or self.target


def _note(row):
    parts = [p for p in (row.sure, row.why) if p]
    if row.problem:
        parts.append(f"⚠ {row.problem}")
    return " · ".join(parts)


def format_text(rows):
    width = max((len(r.file) for r in rows), default=0)
    lines = []
    for r in rows:
        line = f"[{'x' if r.ok else ' '}] {r.file.ljust(width)}  →  {r.final}"
        note = _note(r)
        lines.append(f"{line}   # {note}" if note else line)
    return HEADER + "\n" + "\n".join(lines) + "\n"


def parse_note(note):
    parts = [p.strip() for p in (note or "").split(" · ") if p.strip()]
    sure = parts.pop(0) if parts and parts[0] in SURE_VALUES else ""
    problem = next((p[1:].strip() for p in parts if p.startswith("⚠")), "")
    why = " · ".join(p for p in parts if not p.startswith("⚠"))
    return sure, why, problem


def parse_text(text):
    rows = []
    for line in text.splitlines():
        m = _ROW.match(line)
        if m:
            sure, why, problem = parse_note(m.group("note"))
            rows.append(Row(m.group("file"), m.group("target").strip(), sure, why,
                            ok=m.group("tick").lower() == "x", problem=problem))
    return rows


def read_file(path=REVIEW_FILE):
    try:
        with open(path, encoding="utf-8") as f:
            return parse_text(f.read())
    except OSError:
        return []


def write_file(path, rows):
    """Write the list; an empty list removes the file (nothing left to review)."""
    if not rows:
        if os.path.exists(path):
            os.remove(path)
        return
    with open(path, "w", encoding="utf-8") as f:
        f.write(format_text(rows))


_QUOTES = str.maketrans({"’": "'", "‘": "'", "´": "'", "`": "'", "“": '"', "”": '"'})


def name_key(name):
    """A file name as a match key: a name Claude or the sheet retyped (’ → ', accents stored another way,
    case) still matches the real file."""
    return " ".join(unicodedata.normalize("NFC", name).translate(_QUOTES).casefold().split())


def cleanup(rows, staged):
    """Drop rows whose track has left staging (filed, or moved by hand); give the rest the real file name."""
    real = {name_key(n): n for n in staged}
    return [replace(r, file=real[name_key(r.file)]) for r in rows if name_key(r.file) in real]


def new_files(rows, staged):
    """Staged tracks that aren't on the list yet, in staging order."""
    listed = {name_key(r.file) for r in rows}
    return [name for name in staged if name_key(name) not in listed]
