"""
Crate — folders.py
Which folders in the music folder are genres, for any library layout. Standard library only (init.py uses it).

  - A ticked folder means the deepest folders inside it (a ticked House/ → House/Afro House, House/Tech House…,
    including ones made later). A ticked folder with nothing inside is a genre itself.
  - Never listed: names starting with "." or "_" (_staging, hidden folders), the grab folder, the energy folder.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

AUDIO_EXTS = (".mp3", ".wav", ".aiff", ".aif", ".flac", ".m4a")


@dataclass
class Node:
    rel: str                  # path relative to the music folder, "/"-separated
    depth: int
    tracks: int               # audio files directly inside
    children: list = field(default_factory=list)


def is_audio(name):
    return name.lower().endswith(AUDIO_EXTS) and not name.startswith(".")


def _never_listed(path, name, settings):
    if name.startswith((".", "_")):
        return True
    path = os.path.normpath(path)
    return any(path == os.path.normpath(d) for d in (settings.staging_dir, settings.grab_dir, settings.energy_dir))


def _scan(path, rel, depth, settings):
    nodes = []
    try:
        entries = sorted(os.scandir(path), key=lambda e: e.name.lower())
    except OSError:
        return nodes
    for entry in entries:
        if not entry.is_dir() or _never_listed(entry.path, entry.name, settings):
            continue
        child_rel = f"{rel}/{entry.name}" if rel else entry.name
        try:
            tracks = sum(1 for e in os.scandir(entry.path) if e.is_file() and is_audio(e.name))
        except OSError:
            tracks = 0
        nodes.append(Node(child_rel, depth, tracks, _scan(entry.path, child_rel, depth + 1, settings)))
    return nodes


def list_tree(settings):
    """Every folder in the music folder (any depth) that could be a genre, with its track count."""
    return _scan(settings.music_dir, "", 0, settings)


def flatten(nodes):
    """Nodes in display order (parents before their children)."""
    out = []
    for n in nodes:
        out.append(n)
        out += flatten(n.children)
    return out


def leaves(node):
    """The deepest folders inside a node (the node itself when it has none)."""
    return _leaves(node)


def _leaves(node):
    return [node] if not node.children else [leaf for c in node.children for leaf in _leaves(c)]


def _find(nodes, rel):
    for n in flatten(nodes):
        if n.rel.lower() == rel.lower():
            return n
    return None


def genre_folders(settings, nodes=None):
    """The folders tracks can be filed into: the deepest folders inside each ticked folder (sorted)."""
    nodes = list_tree(settings) if nodes is None else nodes
    found = set()
    for rel in settings.genre_dirs:
        node = _find(nodes, rel)
        if node:
            found.update(leaf.rel for leaf in _leaves(node))
    return sorted(found, key=str.lower)


def compress(ticked, nodes):
    """Picker result → (GENRE_DIRS, GENRE_SKIP): the topmost fully ticked and fully unticked folders.
    `ticked` holds the ticked deepest folders."""
    dirs, skip = [], []

    def visit(node):
        leaves = {leaf.rel for leaf in _leaves(node)}
        if leaves <= ticked:
            dirs.append(node.rel)
        elif not leaves & ticked:
            skip.append(node.rel)
        else:
            for child in node.children:
                visit(child)

    for n in nodes:
        visit(n)
    return sorted(dirs, key=str.lower), sorted(skip, key=str.lower)


def _under(rel, parents):
    rel = rel.lower()
    return any(rel == p.lower() or rel.startswith(p.lower() + "/") for p in parents)


def uncovered(settings, nodes=None):
    """Folders made since setup that genre sorting doesn't use (neither ticked nor left unticked)."""
    if not settings.genre_dirs:
        return []
    nodes = list_tree(settings) if nodes is None else nodes
    leaves = [leaf.rel for n in nodes for leaf in _leaves(n)]
    return [rel for rel in leaves if not _under(rel, settings.genre_dirs + settings.genre_skip)]


def staged_tracks(settings):
    """Audio files waiting in the staging folder (names, sorted)."""
    try:
        return sorted((e.name for e in os.scandir(settings.staging_dir) if e.is_file() and is_audio(e.name)),
                      key=str.lower)
    except OSError:
        return []


def resolve(target, folders):
    """A review-list target → one of `folders`: its path, or its folder name when only one folder has it."""
    target = target.strip().strip("/").lower()
    for rel in folders:
        if rel.lower() == target:
            return rel
    named = [rel for rel in folders if rel.rsplit("/", 1)[-1].lower() == target]
    return named[0] if len(named) == 1 else None
