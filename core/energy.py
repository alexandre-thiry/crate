"""
Crate — energy.py
Energy suggestions for staged tracks: the analysis in analyze.py (needs librosa, see requirements-energy.txt)
scores each track 0–100 → peak (≥ 70), warm up (59–69) or closing (< 59).
"""

from .review import Row

PEAK_THRESHOLD = 70.0
CLOSING_THRESHOLD = 59.0
INSTALL_HINT = ("energy mode needs librosa: venv/bin/pip install -r requirements-energy.txt "
                "(or run crate init and choose energy)")


class EnergyUnavailable(Exception):
    pass


def level(score):
    if score >= PEAK_THRESHOLD:
        return "peak"
    return "warm up" if score >= CLOSING_THRESHOLD else "closing"


def suggest(names, settings, progress=print):
    """Rows for these staged tracks; tracks that couldn't be analyzed are left out (tried again next time)."""
    try:
        import analyze
    except ImportError:
        raise EnergyUnavailable(INSTALL_HINT)
    scores = analyze.analyze_staging(progress=progress)
    return [Row(n, level(scores[n]), "", f"energy {scores[n]:g}") for n in names if n in scores]
