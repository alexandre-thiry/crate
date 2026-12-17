import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from update import is_newer, parse_requirements, update_pins


def test_is_newer_date_versions():
    assert is_newer("2026.8.19", "2026.3.17")
    assert not is_newer("2026.3.17", "2026.8.19")


def test_is_newer_equal():
    assert not is_newer("2026.8.19", "2026.8.19")


def test_is_newer_zero_padded_and_extra_part():
    assert not is_newer("2026.08.19", "2026.8.19")
    assert is_newer("2026.8.19.1", "2026.8.19")


def test_is_newer_numeric_not_string_compare():
    assert is_newer("0.11.0", "0.9.2")


def test_parse_requirements():
    text = "mutagen==1.47.0\n\nyt-dlp==2026.8.19\n# comment\n"
    assert parse_requirements(text) == [("mutagen", "1.47.0"), ("yt-dlp", "2026.8.19")]


def test_update_pins_only_changes_given_packages():
    text = "mutagen==1.47.0\nyt-dlp==2026.3.17\nlibrosa==0.11.0\n"
    result = update_pins(text, {"yt-dlp": "2026.8.19"})
    assert result == "mutagen==1.47.0\nyt-dlp==2026.8.19\nlibrosa==0.11.0\n"


def test_update_pins_empty():
    text = "mutagen==1.47.0\n"
    assert update_pins(text, {}) == text


def test_requirement_files_include_energy_only_when_librosa_is_installed(monkeypatch):
    import update
    monkeypatch.setattr(update, "installed_version", lambda p: None)
    assert update.requirement_files() == [update.REQUIREMENTS]
    monkeypatch.setattr(update, "installed_version", lambda p: "1.0.0" if p == "librosa" else None)
    assert update.requirement_files() == [update.REQUIREMENTS, update.ENERGY_REQUIREMENTS]


def test_save_pins_updates_whichever_file_holds_the_package(monkeypatch, tmp_path):
    import update
    core, energy = tmp_path / "requirements.txt", tmp_path / "requirements-energy.txt"
    core.write_text("yt-dlp==1\nmutagen==1\n")
    energy.write_text("librosa==1\n")
    monkeypatch.setattr(update, "requirement_files", lambda: [str(core), str(energy)])
    update.save_pins({"yt-dlp": "2", "librosa": "3"})
    assert core.read_text() == "yt-dlp==2\nmutagen==1\n" and energy.read_text() == "librosa==3\n"


def test_librosa_is_not_in_the_core_requirements():
    import update
    core = dict(parse_requirements(open(update.REQUIREMENTS).read()))
    energy = dict(parse_requirements(open(update.ENERGY_REQUIREMENTS).read()))
    assert "librosa" not in core and "librosa" in energy and "yt-dlp" in core
