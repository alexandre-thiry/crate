import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.config import load_settings
from core.folders import compress, flatten, genre_folders, list_tree, resolve, staged_tracks, uncovered


def _library(tmp_path):
    """House/{Afro House, Tech House}, Classics/{Party, Rap/{FR, US}}, Techno (flat), plus folders never listed."""
    files = ["House/Afro House/a.mp3", "House/Afro House/b.mp3", "House/Tech House/c.wav",
             "Classics/Party/d.mp3", "Classics/Rap/FR/e.mp3", "Classics/Rap/US/f.mp3", "Techno/g.mp3",
             "_staging/new1.mp3", "_staging/new2.wav", "_staging/notes.txt", "_staging/.hidden.mp3",
             "Downloaded Playlists/Spotify/Mix/h.mp3", "Energy/peak/i.mp3", ".Trash/j.mp3", "_reorg/k.mp3"]
    for f in files:
        p = tmp_path / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"")
    (tmp_path / "Empty").mkdir()
    return tmp_path


def _settings(tmp_path, **env):
    return load_settings({"MUSIC_DIR": str(tmp_path), **env})


def test_tree_lists_folders_with_counts_and_never_lists_staging_grab_energy_hidden(tmp_path):
    s = _settings(_library(tmp_path))
    rows = [(n.rel, n.depth, n.tracks) for n in flatten(list_tree(s))]
    assert rows == [("Classics", 0, 0), ("Classics/Party", 1, 1), ("Classics/Rap", 1, 0), ("Classics/Rap/FR", 2, 1),
                    ("Classics/Rap/US", 2, 1), ("Empty", 0, 0), ("House", 0, 0), ("House/Afro House", 1, 2),
                    ("House/Tech House", 1, 1), ("Techno", 0, 1)]


def test_a_ticked_parent_means_the_deepest_folders_inside_it(tmp_path):
    s = _settings(_library(tmp_path), GENRE_DIRS="House|Classics/Rap|Techno|Missing")
    assert genre_folders(s) == ["Classics/Rap/FR", "Classics/Rap/US", "House/Afro House", "House/Tech House", "Techno"]


def test_a_new_folder_inside_a_ticked_parent_counts_automatically(tmp_path):
    lib = _library(tmp_path)
    (lib / "House" / "Deep House").mkdir()
    assert "House/Deep House" in genre_folders(_settings(lib, GENRE_DIRS="House"))


def test_compress_keeps_the_topmost_fully_ticked_and_unticked_folders(tmp_path):
    nodes = list_tree(_settings(_library(tmp_path)))
    ticked = {"House/Afro House", "House/Tech House", "Classics/Rap/FR", "Techno"}
    dirs, skip = compress(ticked, nodes)
    assert dirs == ["Classics/Rap/FR", "House", "Techno"]
    assert skip == ["Classics/Party", "Classics/Rap/US", "Empty"]


def test_compress_round_trips_through_genre_folders(tmp_path):
    lib = _library(tmp_path)
    ticked = {"House/Afro House", "House/Tech House", "Classics/Party"}
    dirs, _ = compress(ticked, list_tree(_settings(lib)))
    assert set(genre_folders(_settings(lib, GENRE_DIRS="|".join(dirs)))) == ticked


def test_uncovered_only_mentions_folders_made_after_setup(tmp_path):
    lib = _library(tmp_path)
    env = {"GENRE_DIRS": "House", "GENRE_SKIP": "Classics|Techno|Empty"}
    assert uncovered(_settings(lib, **env)) == []
    (lib / "Disco").mkdir()
    (lib / "House" / "Deep").mkdir()  # inside a ticked parent: already covered
    assert uncovered(_settings(lib, **env)) == ["Disco"]
    assert uncovered(_settings(lib)) == []  # genre sorting not set up: no notes


def test_staged_tracks_lists_audio_files_only(tmp_path):
    s = _settings(_library(tmp_path))
    assert staged_tracks(s) == ["new1.mp3", "new2.wav"]
    assert staged_tracks(_settings(tmp_path / "nowhere")) == []


def test_resolve_a_target_by_path_or_unique_folder_name():
    folders = ["House/Tech House", "House/Afro House", "Old/Afro House"]
    assert resolve("tech house", folders) == "House/Tech House"
    assert resolve("House/Afro House/", folders) == "House/Afro House"
    assert resolve("Afro House", folders) is None  # two folders with that name
    assert resolve("Disco", folders) is None
