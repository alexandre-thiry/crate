import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from analyze import normalize_energy


def test_normalize_energy_empty():
    assert normalize_energy([]) == []


def test_normalize_energy_single():
    result = normalize_energy([0.5])
    assert result == [100.0]


def test_normalize_energy_scales_relative_to_max():
    result = normalize_energy([0.5, 0.25, 0.1])
    assert result[0] == 100.0
    assert abs(result[1] - 50.0) < 0.01
    assert abs(result[2] - 20.0) < 0.01


def test_normalize_energy_all_zero():
    result = normalize_energy([0.0, 0.0, 0.0])
    assert result == [0.0, 0.0, 0.0]


def test_analyze_staging_scores_every_staged_track_and_caches_them(monkeypatch, tmp_path):
    import analyze
    for name in ("a.mp3", "b.wav", "notes.txt"):
        (tmp_path / name).write_bytes(b"")
    seen = []
    fake = {"a.mp3": (2.0, 1000.0, 0.5), "b.wav": (1.0, 2000.0, 1.0)}
    monkeypatch.setattr(analyze, "STAGING_DIR", str(tmp_path))
    monkeypatch.setattr(analyze, "OUTPUT_CSV", str(tmp_path / "analysis.csv"))
    monkeypatch.setattr(analyze, "analyze_track", lambda p: seen.append(os.path.basename(p)) or fake[os.path.basename(p)])
    scores = analyze.analyze_staging(progress=lambda m: None)
    assert set(scores) == {"a.mp3", "b.wav"} and scores["a.mp3"] == 70.0 and scores["b.wav"] == 80.0
    analyze.analyze_staging(progress=lambda m: None)
    assert sorted(seen) == ["a.mp3", "b.wav"]  # second run: everything from the cache
