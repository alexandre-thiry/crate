import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mutagen.id3 import ID3, TIT2, TPE1


def _tagged_mp3(path, title, artist):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "1",
                    "-q:a", "9", path], check=True)
    tags = ID3()
    tags.add(TIT2(encoding=3, text=title))
    tags.add(TPE1(encoding=3, text=artist))
    tags.save(path)


def test_rename_looks_through_the_whole_music_folder_but_skips_hidden_and_underscore_folders(
        monkeypatch, tmp_path, capsys):
    import rename
    _tagged_mp3(str(tmp_path / "Techno" / "Deep" / "track01.mp3"), "Song", "Artist")
    _tagged_mp3(str(tmp_path / "_staging" / "new.mp3"), "New", "Someone")
    _tagged_mp3(str(tmp_path / ".hidden" / "x.mp3"), "Hidden", "Someone")
    monkeypatch.setattr(rename, "MUSIC_DIR", str(tmp_path))
    monkeypatch.setattr(rename.sys, "argv", ["rename.py"])
    rename.main()
    out = capsys.readouterr().out
    assert "track01.mp3" in out and "Song - Artist.mp3" in out
    assert "new.mp3" not in out and "x.mp3" not in out
