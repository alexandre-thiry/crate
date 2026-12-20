import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from core.naming import Name, sc_name, swap_parts, yt_name


def stub(pairs):
    """exists() stub: True only for the given (artist, title) pairs."""
    return lambda artist, title: (artist, title) in pairs


# Real cases from the 2026-12-14 benchmark on the library's SoundCloud downloads
SC_CASES = [
    ("Defected Records", "Solardo - Forever", ["Defected Records"], {("Solardo", "Forever")},
     Name("Solardo", "Forever", False)),
    ("PURISM", "What U Want (Chris Stussy & Djoko aka Kolter Remix) [PURISMW18]", ["Enrico Mantini"], set(),
     Name("Enrico Mantini", "What U Want (Chris Stussy & Djoko aka Kolter Remix) [PURISMW18]", False)),
    ("!K7 Records", "Callin'", ["Huxley"], set(), Name("Huxley", "Callin'", False)),
    ("nickcurly", "A Little Conversation (Franky Rizardo Remix)", ["Nick Curly"], set(),
     Name("Nick Curly", "A Little Conversation (Franky Rizardo Remix)", False)),
    ("Swissknife_", "Memories x PIB", ["Swissknife"], set(), Name("Swissknife", "Memories x PIB", False)),
    ("Gaskin", "Gaskin - Quarter Past Midnight", [], set(), Name("Gaskin", "Quarter Past Midnight", False)),
    ("_THOM_L", "The Rapture Pt3 X Nathalie Cardone - Hasta siempre - Thom.L", ["_THOM_L"], set(),
     Name("Thom.L", "The Rapture Pt3 X Nathalie Cardone - Hasta siempre", False)),
    ("Jonathan Day", "Anthem - GASKIN", [], {("GASKIN", "Anthem")}, Name("GASKIN", "Anthem", False)),
    ("Baniak69", "Doctor Y - Show me Love x Coca cola ( BNK mashup)", [], set(),
     Name("Doctor Y", "Show me Love x Coca cola ( BNK mashup)", True)),
    ("Solardo", "Forever - Extended Mix", [], set(), Name("Solardo", "Forever - Extended Mix", False)),
    ("Mall Grab", "EVERYTHING", ["Mall Grab"], set(), Name("Mall Grab", "EVERYTHING", False)),
    ("Defected Records", "Grigoré & Serve Cold x Jaguar Jaguar – Dancing (Samm Remix)",
     ["Grigoré & Serve Cold x Jaguar Jaguar"], set(),
     Name("Grigoré & Serve Cold x Jaguar Jaguar", "Dancing (Samm Remix)", False)),
    ("Defected Records", "Endor 'Pump It Up'", ["Endor"], set(), Name("Endor", "Pump It Up", False)),
    ("EELF", "PREMIÈRE: Lemtom - Namerakana", [], set(), Name("Lemtom", "Namerakana", True)),
    ("Tamango Records", "TMNGTOOLS #17 | Simes, Fero Duman - Bangkok *FREE DOWNLOAD*", ["Simes, Fero Duman"], set(),
     Name("Simes, Fero Duman", "Bangkok", False)),
]


@pytest.mark.parametrize("uploader,title,artists,exists_true,expected", SC_CASES)
def test_sc_name(uploader, title, artists, exists_true, expected):
    assert sc_name(uploader, title, artists, exists=stub(exists_true)) == expected


def test_sc_name_exists_error_is_a_guess():
    def boom(artist, title):
        raise Exception("Spotify down")
    assert sc_name("Baniak69", "Doctor Y - Show me Love x Coca cola ( BNK mashup)", [], exists=boom) == \
        Name("Doctor Y", "Show me Love x Coca cola ( BNK mashup)", True)


def test_sc_name_without_exists_guesses():
    assert sc_name("Defected Records", "Solardo - Forever", ["Defected Records"], exists=None) == \
        Name("Solardo", "Forever", True)


def test_yt_name_music_credit():
    info = {"artists": ["Nick Curly"], "track": "A Little Conversation (Franky Rizardo Remix)", "title": "x",
            "uploader": "Nick Curly - Topic"}
    assert yt_name(info) == Name("Nick Curly", "A Little Conversation (Franky Rizardo Remix)", False)


def test_yt_name_title_junk():
    info = {"title": "Dom Dolla - San Frandisco (Official Audio)", "uploader": "Spinnin' Records"}
    assert yt_name(info, exists=stub({("Dom Dolla", "San Frandisco")})) == Name("Dom Dolla", "San Frandisco", False)


def test_yt_name_topic_channel():
    assert yt_name({"title": "Miracle Maker", "uploader": "Dom Dolla - Topic"}) == Name("Dom Dolla", "Miracle Maker", False)
    assert yt_name({"title": "Some Song", "uploader": "ArtistVEVO"}) == Name("Artist", "Some Song", False)


def test_swap_parts_keeps_bracket_on_title():
    assert swap_parts("Talk To You x NaNaNa", "ANOTR X 54 Ultra vs Peggy Gou (DJ Pops Mashup)") == \
        ("ANOTR X 54 Ultra vs Peggy Gou", "Talk To You x NaNaNa (DJ Pops Mashup)")
    assert swap_parts("Anthem", "GASKIN") == ("GASKIN", "Anthem")


@pytest.mark.parametrize("uploader,title,expected", [
    ("Tom Budin", "On 2nite x Shinjuku (Tom Budin x NINETEEN.92 Edit) - Franky Rizardo vs Silva Bumpa",
     Name("Franky Rizardo vs Silva Bumpa", "On 2nite x Shinjuku (Tom Budin x NINETEEN.92 Edit)", False)),
    ("Tom Budin", "Franky Rizardo vs Silva Bumpa - On 2nite x Shinjuku (Tom Budin x NINETEEN.92 Edit)",
     Name("Franky Rizardo vs Silva Bumpa", "On 2nite x Shinjuku (Tom Budin x NINETEEN.92 Edit)", False)),
    ("SILVA", "Show Me Love x Free Your Mind (SILVA Extended Mashup) - Robin S",
     Name("Robin S", "Show Me Love x Free Your Mind (SILVA Extended Mashup)", False)),
])
def test_uploader_credit_in_brackets_marks_the_track_side(uploader, title, expected):
    assert sc_name(uploader, title, [], exists=stub(set())) == expected


def test_mashup_and_flip_are_version_labels():
    from core.naming import is_version_label
    assert is_version_label("SILVA Extended Mashup") and is_version_label("Tom Flip")
    assert sc_name("SILVA", "Show Me Love x Free Your Mind - SILVA Extended Mashup", [], exists=stub(set())) == \
        Name("SILVA", "Show Me Love x Free Your Mind - SILVA Extended Mashup", False)


def test_trailing_artist_removed_when_artist_field_names_them():
    assert sc_name("Some Label", "Song (Extended Mix) - Artist X", ["Artist X"]) == Name("Artist X", "Song (Extended Mix)", False)


@pytest.mark.parametrize("artists", [["WITH U", "Merlin", "WITH U", "Merlin"], ["WITH U, Merlin", "WITH U, Merlin"]])
def test_repeated_names_in_artist_field(artists):
    assert sc_name("Label", "How Deep Is Your Love", artists).artist == "WITH U, Merlin"
