import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.review import Row, cleanup, format_text, new_files, parse_text, read_file, write_file

ROWS = [
    Row("Talking To Myself - Max Dean.mp3", "House/Tech House", "high", "Beatport: Tech House"),
    Row("Bad Habits - Ed Sheeran.mp3", "skip", "high", "pop, not house"),
    Row("Ça Va → Toi (Edit) - D'Artagnan #1.wav", "House/Afro House", "low", "Beatport: Afro / Tribal", ok=True),
    Row("Some Track - Artist.mp3", "peak", "", "energy 74", problem="already there"),
]


def test_review_text_round_trips_awkward_names():
    assert parse_text(format_text(ROWS)) == ROWS


def test_review_text_explains_itself_and_lines_up():
    text = format_text(ROWS)
    assert "crate sort apply" in text.splitlines()[1]
    lines = [l for l in text.splitlines() if l.startswith("[")]
    assert lines[0].startswith("[ ] Talking To Myself - Max Dean.mp3") and lines[2].startswith("[x] ")
    assert len({l.index("  →  ") for l in lines}) == 1  # arrows in one column
    assert "# high · Beatport: Tech House" in lines[0]
    assert lines[3].endswith("# energy 74 · ⚠ already there")


def test_ticks_and_edited_targets_are_read():
    text = ("[X] A - B.mp3  →  Afro House   # low · guess\n"
            "[x] C - D.mp3 → Tech House\n"
            "[ ] E - F.mp3  →  skip   # high · pop\n"
            "random line\n# comment\n")
    rows = parse_text(text)
    assert [(r.file, r.target, r.ok) for r in rows] == [
        ("A - B.mp3", "Afro House", True), ("C - D.mp3", "Tech House", True), ("E - F.mp3", "skip", False)]
    assert rows[0].sure == "low" and rows[0].why == "guess" and rows[1].why == ""


def test_a_tick_typed_next_to_the_space_still_counts():
    # typing x inside "[ ]" without deleting the space must not make the line vanish from the list
    text = ("[x ] A - B.mp3  →  Afro House   # low · guess\n"
            "[ x] C - D.mp3  →  Tech House\n"
            "[] E - F.mp3  →  skip\n")
    rows = parse_text(text)
    assert [(r.file, r.target, r.ok) for r in rows] == [
        ("A - B.mp3", "Afro House", True), ("C - D.mp3", "Tech House", True), ("E - F.mp3", "skip", False)]


def test_rows_for_tracks_that_left_staging_disappear():
    staged = ["Talking To Myself - Max Dean.mp3", "Some Track - Artist.mp3", "Brand New - X.mp3"]
    kept = cleanup(ROWS, staged)
    assert [r.file for r in kept] == ["Talking To Myself - Max Dean.mp3", "Some Track - Artist.mp3"]
    assert new_files(kept, staged) == ["Brand New - X.mp3"]


def test_review_file_written_read_and_removed_when_empty(tmp_path):
    path = str(tmp_path / "sort_review.txt")
    assert read_file(path) == []
    write_file(path, ROWS)
    assert read_file(path) == ROWS
    write_file(path, [])
    assert not os.path.exists(path)


def test_your_own_pick_wins_and_shows_in_the_text_file():
    row = Row("A - B.mp3", "House/Tech House", "high", "Beatport", pick="Afro House")
    assert row.final == "Afro House" and Row("A - B.mp3", "skip").final == "skip"
    assert "→  Afro House" in format_text([row])


def test_a_row_whose_name_was_retyped_slightly_differently_is_kept_with_the_real_name():
    staged = ["Don’t Stop - Artist.mp3", "Other - X.mp3"]
    rows = [Row("Don't Stop - Artist.mp3", "House/Tech House", ok=True)]  # e.g. read back from the sheet
    kept = cleanup(rows, staged)
    assert [(r.file, r.ok) for r in kept] == [("Don’t Stop - Artist.mp3", True)]
    assert new_files(kept, staged) == ["Other - X.mp3"]
    assert new_files(rows, staged) == ["Other - X.mp3"]  # not listed again either
