"""
Crate — guesses.py
The list of downloads whose name order was guessed (see naming.py), kept in guesses.txt until they're fixed
or marked ok with `crate fixname`. Numbers are stable: new guesses get the next number, numbers are never reused.
File format: first line "next <n>", then "<id>\t<path>" lines.
"""

import os

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the crate folder, not core/
GUESSES_FILE = os.path.join(PROJECT_DIR, "guesses.txt")


def load(path=None):
    """(next id, [(id, file path)])."""
    path = path or GUESSES_FILE
    if not os.path.exists(path):
        return 1, []
    lines = open(path, encoding="utf-8").read().splitlines()
    next_id = int(lines[0].split()[1]) if lines and lines[0].startswith("next ") else 1
    entries = []
    for line in lines[1:]:
        if "\t" in line:
            n, p = line.split("\t", 1)
            entries.append((int(n), p))
    return next_id, entries


def _save(next_id, entries, path):
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"next {next_id}\n")
        for n, p in entries:
            f.write(f"{n}\t{p}\n")


def add(paths, path=None):
    """Append guessed files with the next numbers; returns the new (id, path) entries."""
    path = path or GUESSES_FILE
    next_id, entries = load(path)
    new = [(next_id + i, p) for i, p in enumerate(paths)]
    _save(next_id + len(new), entries + new, path)
    return new


def remove(ids, path=None):
    path = path or GUESSES_FILE
    next_id, entries = load(path)
    _save(next_id, [(n, p) for n, p in entries if n not in set(ids)], path)


def report(entries):
    """The block printed at the end of a run and by `crate fixname show`."""
    n = len(entries)
    first = entries[0][0] if entries else 1
    lines = [f"{n} name{' was' if n == 1 else 's were'} guessed from the track's title — if one is backwards, fix it:"]
    lines += [f"  [{i}] {os.path.splitext(os.path.basename(p))[0]}" for i, p in entries]
    commands = [
        ("crate fixname show", "list guesses not dealt with yet"),
        (f"crate fixname {first}", f"swap title and artist of #{first}"),
        (f'crate fixname {first} "Track - Artist"', f"set exactly that name on #{first}"),
        ("crate fixname a", "swap all listed guesses"),
        (f"crate fixname ok {first}  /  ok a", f"name is right: remove #{first} / all from the list"),
    ]
    lines += [""] + [f"  {cmd.ljust(33)}  {desc}" for cmd, desc in commands]
    return "\n".join(lines)
