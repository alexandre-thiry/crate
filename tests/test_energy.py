import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from core import energy
from core.config import load_settings
from core.review import Row


def test_levels_follow_the_thresholds():
    assert [energy.level(s) for s in (70, 69.9, 59, 58.9)] == ["peak", "warm up", "warm up", "closing"]


def test_suggest_scores_staged_tracks(monkeypatch, tmp_path):
    fake = types.SimpleNamespace(analyze_staging=lambda progress=print: {"A.mp3": 74.0, "B.mp3": 61.5, "C.mp3": 20})
    monkeypatch.setitem(sys.modules, "analyze", fake)
    rows = energy.suggest(["A.mp3", "B.mp3", "Unreadable.mp3"], load_settings({}), progress=lambda m: None)
    assert rows == [Row("A.mp3", "peak", "", "energy 74"), Row("B.mp3", "warm up", "", "energy 61.5")]


def test_without_librosa_it_says_how_to_install_it(monkeypatch):
    monkeypatch.setitem(sys.modules, "analyze", None)  # import analyze → ImportError
    with pytest.raises(energy.EnergyUnavailable) as e:
        energy.suggest(["A.mp3"], load_settings({}), progress=lambda m: None)
    assert "requirements-energy.txt" in str(e.value)
