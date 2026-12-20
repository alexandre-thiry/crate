import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from sync import pick_candidates, relaxed_candidates, title_score, DURATION_TOLERANCE, RELAXED_TOLERANCE


def cand(title, uploader="", duration=None, source="yt", url=None):
    return {"title": title, "uploader": uploader, "duration": duration, "source": source,
            "url": url or f"https://example.com/{title}"}


# (artist, title, expected length from Spotify, length of the music video Crate downloaded)
MUSIC_VIDEO_CASES = [
    ("Maroon 5", "Payphone", 231, 279),
    ("David Guetta", "Play Hard", 201, 242),
    ("Timbaland", "The Way I Are", 179, 212),
    ("Avicii", "Wake Me Up", 247, 272),
    ("USHER", "DJ Got Us Fallin' In Love", 221, 246),
    ("Pitbull", "International Love", 227, 248),
    ("Sean Paul", "She Doesn't Mind", 228, 246),
    ("Avicii", "The Nights", 177, 191),
    ("Britney Spears", "Gimme More", 251, 241),
    ("Flo Rida", "Whistle", 225, 234),
    ("Far East Movement", "Like A G6", 217, 225),
    ("Rihanna", "We Found Love", 215, 276),
    ("Rihanna", "Don't Stop The Music", 267, 233),
    ("Icona Pop", "I Love It", 157, 180),
    ("Rihanna", "Only Girl (In The World)", 236, 252),
    ("Katy Perry", "Dark Horse", 216, 225),
    ("LMFAO", "Sorry For Party Rocking", 206, 439),
    ("LMFAO", "Party Rock Anthem", 262, 376),
    ("Drake", "Nonstop", 238, 316),
    ("Drake", "Laugh Now Cry Later", 261, 301),
]


@pytest.mark.parametrize("artist,title,expected,video_length", MUSIC_VIDEO_CASES)
def test_official_audio_beats_music_video(artist, title, expected, video_length):
    video = cand(f"{artist} - {title} (Official Music Video)", artist, video_length)
    audio = cand(title, f"{artist} - Topic", expected, source="ytmusic")
    passing, rejected = pick_candidates([video, audio], f"{artist} - {title}", expected)
    assert passing == [audio]
    assert [c for c, _ in rejected] == [video]
    assert "music video" in rejected[0][1]


@pytest.mark.parametrize("track,expected,short", [
    ("Pitbull - Give Me Everything (feat. Nayer)", 252,
     cand("Pitbull - Give Me Everything Feat Nayer Live HP Pavilion San Jose", "Pitbull", 44)),
    ("JAŸ-Z - Ni**as In Paris", 219, cand("JAŸ-Z - Ni**as In Paris (ft. Kanye West)", "JAŸ-Z", 74)),
    ("Kungs - This Girl (Kungs Vs. Cookin' On 3 Burners)", 196,
     cand("Kungs Vs. Cookin' On 3 Burners - This Girl", "Kungs", 94.5, source="sc")),
])
def test_short_sources_rejected(track, expected, short):
    passing, rejected = pick_candidates([short], track, expected)
    assert passing == []
    assert "length" in rejected[0][1]


def test_length_within_tolerance_passes():
    c = cand("Payphone", "Maroon 5 - Topic", 231 + DURATION_TOLERANCE, source="ytmusic")
    passing, _ = pick_candidates([c], "Maroon 5 - Payphone", 231)
    assert passing == [c]


def test_same_artist_wrong_song_rejected_even_with_matching_length():
    wrong = cand("The Days", "Avicii - Topic", 177, source="ytmusic")
    passing, rejected = pick_candidates([wrong], "Avicii - The Nights", 177)
    assert passing == []
    assert "title" in rejected[0][1]


def test_remix_of_original_rejected_by_title():
    remix = cand("Te Bote Remix", "Casper Magico", 276)
    passing, _ = pick_candidates([remix], "Darell - Te Boté", 276)
    assert passing == []


def test_music_video_rejected_even_at_exact_length():
    video = cand("Pitbull - Timber (Official Video)", "Pitbull", 204)
    lyrics = cand("Pitbull - Timber (Lyrics) ft. Ke$ha", "7clouds", 203)
    passing, rejected = pick_candidates([video, lyrics], "Pitbull - Timber", 204)
    assert passing == [lyrics]
    assert rejected[0][1] == "music video"


def test_topic_preferred_over_lyric_video():
    lyrics = cand("Calvin Harris & Disciples - How Deep Is Your Love (Lyrics)", "Dan Music", 212)
    topic = cand("How Deep Is Your Love", "Calvin Harris - Topic", 213)
    passing, _ = pick_candidates([lyrics, topic], "Calvin Harris - How Deep Is Your Love", 212)
    assert passing[0] is topic


def test_official_audio_preferred_over_lyric_video():
    lyrics = cand("Calvin Harris & Disciples - How Deep Is Your Love (Lyrics)", "Dan Music", 212)
    audio = cand("Calvin Harris & Disciples - How Deep Is Your Love (Audio)", "Calvin Harris", 213)
    passing, _ = pick_candidates([lyrics, audio], "Calvin Harris - How Deep Is Your Love", 212)
    assert passing[0] is audio


def test_remix_not_penalized_when_track_is_a_remix():
    remix = cand("Joys (SOSA Extended Remix)", "Roberto Surace", 300)
    other = cand("Roberto Surace - Joys (SOSA Extended Remix) (Lyrics)", "lyricsguy", 300)
    passing, _ = pick_candidates([other, remix], "Roberto Surace - Joys (SOSA Extended Remix)", 300)
    assert passing[0] is other  # no penalty for either, so original order wins


def test_live_in_song_title_not_penalized():
    c1 = cand("T.I. - Live Your Life (Lyrics)", "lyrics", 200)
    c2 = cand("Live Your Life", "T.I.", 201)
    passing, _ = pick_candidates([c1, c2], "T.I. - Live Your Life", 200)
    assert passing[0] is c1


def test_unknown_expected_length_falls_back_to_strict_title_match():
    good = cand("Maroon 5 - Payphone", "Maroon 5", 279)
    passing, _ = pick_candidates([good], "Maroon 5 - Payphone", None)
    assert passing == [good]


def test_unknown_candidate_length_rejected_when_expected_known():
    c = cand("Payphone", "Maroon 5", None)
    passing, rejected = pick_candidates([c], "Maroon 5 - Payphone", 231)
    assert passing == []
    assert "length" in rejected[0][1]


@pytest.mark.parametrize("track,returned", [
    ("Booba - Dolce Camara - Snight B Remix", "Booba - Dolce Camara (Snight B Remix)"),
    ("Florence Eve 🎶 - Sidney Charles - This jam is fresh", "Sidney Charles - This Jam Is Fresh"),
    ("Macklemore - Can't Hold Us (feat. Ray Dalton)", "Can't Hold Us - Macklemore & Ryan Lewis (feat. Ray Dalton)"),
    ("Maroon 5 - Payphone", "Payphone - Maroon 5"),
])
def test_title_score_matches_real_variants(track, returned):
    assert title_score(track, returned) >= 80


@pytest.mark.parametrize("title,uploader", [
    ("One Kiss (Tribute to Calvin Harris & Dua Lipa)", "Grant Richards - Topic"),
    ("Pompeii (By Bastille)", "Release - Topic"),
    ("Safe and Sound (Capital Cities Tribute)", "Brickbreaker - Topic"),
    ("Blame (8D Audio)", "Luke Muzzic"),
    ("monaco (sped up) - guy2bezbar", "Frenchy Bandana"),
    ("La Rvfleuze - Serrure #5 (SLOWED)", "QUADRABZEZ"),
    ("Payphone (Karaoke Version)", "Sing King"),
    ("Payphone (Cover)", "Some Singer"),
    ("Payphone - Maroon 5 cover by Jane", "Jane"),
    ("Payphone (Originally Performed by Maroon 5)", "Hit Factory"),
    ("Hello (128 BPM Instrumental Tribute To Martin Solveig feat Dragonette)", "Remix Kit - Topic"),
    ("Midnight City (Nightcore)", "nc"),
])
def test_copies_and_altered_versions_rejected(title, uploader):
    track = {
        "One Kiss": "Calvin Harris - One Kiss (with Dua Lipa)", "Pompeii": "Bastille - Pompeii",
        "Safe and Sound": "Capital Cities - Safe And Sound", "Blame": "Calvin Harris - Blame",
        "monaco": "Guy2Bezbar - Monaco", "La Rvfleuze": "La Rvfleuze - Serrure #5",
        "Payphone": "Maroon 5 - Payphone", "Hello": "Martin Solveig - Hello",
        "Midnight City": "M83 - Midnight City",
    }[next(k for k in ["One Kiss", "Pompeii", "Safe and Sound", "Blame", "monaco", "La Rvfleuze",
                       "Payphone", "Hello", "Midnight City"] if title.startswith(k))]
    c = cand(title, uploader, 200)
    passing, rejected = pick_candidates([c], track, 200)
    assert passing == []
    assert "copy/altered" in rejected[0][1]


def test_altered_version_allowed_when_requested():
    c = cand("MONEY ON THE DASH (SPED UP)", "Elley Duhé", 116)
    passing, _ = pick_candidates([c], "Elley Duhé - MONEY ON THE DASH - SPED UP", 116)
    assert passing == [c]


def test_cover_in_song_title_not_rejected():
    c = cand("Cover Me", "Bruce Springsteen - Topic", 207, source="ytmusic")
    passing, _ = pick_candidates([c], "Bruce Springsteen - Cover Me", 207)
    assert passing == [c]


def test_relaxed_tolerance_accepts_real_track_a_few_seconds_off():
    real = cand("One Kiss", "Calvin Harris", 215, source="ytmusic")
    assert pick_candidates([real], "Calvin Harris - One Kiss (with Dua Lipa)", 209)[0] == []
    assert relaxed_candidates([real], "Calvin Harris - One Kiss (with Dua Lipa)", 209) == [real]


def test_relaxed_skips_penalized_and_far_off_candidates():
    video = cand("Calvin Harris, Dua Lipa - One Kiss (Official Video)", "Calvin Harris", 215)
    far = cand("One Kiss", "Calvin Harris", 209 + RELAXED_TOLERANCE + 1, source="ytmusic")
    assert relaxed_candidates([video, far], "Calvin Harris - One Kiss (with Dua Lipa)", 209) == []


@pytest.mark.parametrize("track,returned", [
    ("La Rvfleuze - Serrure #5", "Serrure #667"),
    ("La Rvfleuze - Serrure #5", "La Rvfleuze - Serrure #667 feat. Freeze Corleone"),
    ("13 Organisé - Bande Organisée", "Bande Organisée 2 - SCH / Kofs / JuL"),
    ("Gazo - Drill FR 4", "Drill FR 3"),
    ("Gazo - Drill FR 4", "Drill FR"),
])
def test_title_score_different_numbers_are_different_songs(track, returned):
    assert title_score(track, returned) < 80


@pytest.mark.parametrize("track,returned", [
    ("La Rvfleuze - Serrure #5", "La Rvfleuze - Serrure 5 (Audio Officiel)"),
    ("Gazo - Drill FR 4", "Drill FR 4"),
    ("MK - 17", "17"),
    ("Maroon 5 - Payphone", "Payphone"),
    ("Bizarrap - Quevedo: Bzrp Music Sessions, Vol. 52/66", "QUEVEDO || BZRP Music Sessions #52"),
])
def test_title_score_same_numbers_still_match(track, returned):
    assert title_score(track, returned) >= 80


@pytest.mark.parametrize("title,uploader", [
    ("Maroon 5 - Payphone (Official Music Video)", "Maroon 5"),
    ("Maroon 5 - Payphone [Official Video]", "Maroon 5"),
    ("Maroon 5 - Payphone (Official 4K Video)", "Maroon 5"),
    ("Maroon 5 - Payphone (Official HD Video)", "Maroon 5"),
    ("Maroon 5 - Payphone (Video)", "Maroon 5"),
    ("Maroon 5 - Payphone | Music Video", "Maroon 5"),
    ("Maroon 5 - Payphone (Video Oficial)", "Maroon 5"),
    ("Maroon 5 - Payphone (Vídeo Oficial)", "Maroon 5"),
    ("Maroon 5 - Payphone (Clip Officiel)", "Maroon 5"),
    ("Maroon 5 - Payphone", "Maroon5VEVO"),
])
def test_music_videos_rejected(title, uploader):
    passing, rejected = pick_candidates([cand(title, uploader, 231)], "Maroon 5 - Payphone", 231)
    assert passing == []
    assert rejected[0][1] == "music video"


@pytest.mark.parametrize("title", [
    "Maroon 5 - Payphone (Lyric Video)",
    "Maroon 5 - Payphone (Official Lyric Video)",
    "Maroon 5 - Payphone (Official Audio)",
    "Maroon 5 - Payphone (Visualizer)",
    "Payphone",
])
def test_non_video_uploads_still_pass(title):
    passing, _ = pick_candidates([cand(title, "Maroon 5", 231)], "Maroon 5 - Payphone", 231)
    assert len(passing) == 1


def test_sc_track_key_matches_old_format():
    from sync import sc_track_from_info
    t = sc_track_from_info({"uploader": "Defected Records", "title": "Solardo - Forever", "duration": 300,
                            "artists": ["Defected Records"]})
    assert t.key == "Defected Records - Solardo - Forever"
    assert t.sc_artists == ("Defected Records",) and t.origin == "soundcloud" and t.duration == 300
    assert sc_track_from_info({"uploader": "", "title": "Solo"}).key == "Solo"


SC_INFO = {"id": "1", "uploader": "Defected Records", "title": "Solardo - Forever", "duration": 300.5,
           "artists": ["Solardo"], "formats": [{"url": "x"}], "description": "long text"}


def test_sc_cache_entry_rebuilds_the_same_track():
    from sync import sc_cache_entry, sc_track_from_info
    assert sc_track_from_info(sc_cache_entry(SC_INFO)) == sc_track_from_info(SC_INFO)
    assert sc_cache_entry({"channel": "Label", "title": "T"})["uploader"] == "Label"


def test_sc_cache_entry_needs_a_title():
    from sync import sc_cache_entry
    assert sc_cache_entry({"uploader": "Someone", "title": ""}) is None


def test_sc_tracks_from_cache_keeps_playlist_order_and_skips_unknown():
    from sync import sc_tracks_from_cache
    cache = {"1": {"uploader": "A", "title": "One", "duration": 200, "artists": []},
             "2": {"uploader": "B", "title": "Two", "duration": 210, "artists": ["B"]}}
    tracks = sc_tracks_from_cache(["2", "3", "1"], cache)
    assert [t.key for t in tracks] == ["B - Two", "A - One"]


def test_sc_cache_round_trip_and_bad_files(tmp_path):
    from sync import load_sc_cache, save_sc_cache
    path = str(tmp_path / "sc_cache.json")
    assert load_sc_cache(path) == {}
    save_sc_cache({"1": {"uploader": "Ä", "title": "T", "duration": 1, "artists": []}}, path)
    assert load_sc_cache(path)["1"]["uploader"] == "Ä"
    (tmp_path / "sc_cache.json").write_text("not json{")
    assert load_sc_cache(path) == {}
    (tmp_path / "sc_cache.json").write_text("[]")
    assert load_sc_cache(path) == {}


def test_fetch_soundcloud_only_looks_up_new_tracks(tmp_path, monkeypatch):
    import sync
    path = str(tmp_path / "sc_cache.json")
    sync.save_sc_cache({"1": {"uploader": "A", "title": "One", "duration": 200, "artists": []}}, path)
    looked_up = []

    class FakeYDL:
        def __init__(self, opts):
            self.flat = opts.get("extract_flat")
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def extract_info(self, url, download=False):
            if self.flat:
                return {"entries": [{"id": "1", "url": "u1"}, {"id": "2", "url": "u2"}, {"id": "3", "url": "u3"}]}
            looked_up.append(url)
            if url == "u3":
                raise Exception("HTTP Error 404")
            return {"uploader": "B", "title": "Two", "duration": 210}

    monkeypatch.setattr(sync.yt_dlp, "YoutubeDL", FakeYDL)
    tracks = sync.fetch_soundcloud_tracks("playlist", cache_file=path)
    assert looked_up == ["u2", "u3"]
    assert [t.key for t in tracks] == ["A - One", "B - Two"]
    assert set(sync.load_sc_cache(path)) == {"1", "2"}  # the failed one is retried next run


def test_dedup_both_playlists_keeps_sc_key_and_takes_spotify_name():
    from sync import Track, deduplicate_tracks
    sc = [Track("Solardo - Forever", 300, "soundcloud")]
    sp = [Track("Solardo - Forever", 180, "spotify", cover_url="c", spotify_name="Solardo - Forever")]
    merged = deduplicate_tracks(sp, sc)
    assert len(merged) == 1
    t = merged[0]
    assert (t.key, t.origin, t.duration) == ("Solardo - Forever", "soundcloud", 300)
    assert t.spotify_name == "Solardo - Forever" and t.cover_url == "c"


def test_dedup_keeps_unmatched_from_both():
    from sync import Track, deduplicate_tracks
    sc = [Track("Someone - Other Song", 200, "soundcloud")]
    sp = [Track("Maroon 5 - Payphone", 231, "spotify", cover_url="c", spotify_name="Maroon 5 - Payphone")]
    merged = deduplicate_tracks(sp, sc)
    assert [t.key for t in merged] == ["Someone - Other Song", "Maroon 5 - Payphone"]
    assert merged[0].spotify_name is None and merged[1].cover_url == "c"


def test_embed_cover_replaces_artwork(tmp_path):
    import subprocess
    from mutagen.id3 import ID3, APIC
    from sync import embed_cover
    mp3 = tmp_path / "t.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "1",
                    "-q:a", "9", str(mp3)], check=True)
    tags = ID3()
    tags.add(APIC(encoding=3, mime="image/png", type=3, desc="old", data=b"\x89PNGold"))
    tags.save(mp3)
    cover = tmp_path / "cover.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=640x575", "-frames:v", "1",
                    str(cover)], check=True)  # Spotify art is sometimes slightly off-square
    assert embed_cover(str(mp3), cover.as_uri())
    apics = ID3(mp3).getall("APIC")
    assert len(apics) == 1 and apics[0].mime == "image/jpeg"
    out = tmp_path / "out.jpg"
    out.write_bytes(apics[0].data)
    wh = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(out)],
                        capture_output=True, text=True).stdout.strip()
    w, h = wh.split(",")
    assert w == h and int(w) >= 574  # square (JPEG may round odd sizes down to even)


def test_embed_cover_keeps_existing_art_on_failure(tmp_path):
    import subprocess
    from mutagen.id3 import ID3, APIC
    from sync import embed_cover
    mp3 = tmp_path / "t.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "1",
                    "-q:a", "9", str(mp3)], check=True)
    tags = ID3()
    tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="yt", data=b"\xff\xd8yt"))
    tags.save(mp3)
    assert not embed_cover(str(mp3), (tmp_path / "missing.jpg").as_uri())
    assert ID3(mp3).getall("APIC")[0].data == b"\xff\xd8yt"


def test_embed_cover_warning_names_no_specific_source(tmp_path, capsys):
    import subprocess
    from sync import embed_cover
    mp3 = tmp_path / "t.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "1",
                    "-q:a", "9", str(mp3)], check=True)
    embed_cover(str(mp3), (tmp_path / "missing.jpg").as_uri())
    out = capsys.readouterr().out
    assert "could not embed the cover art" in out and "Spotify" not in out


@pytest.mark.parametrize("album_type,expected", [("album", "big"), ("single", "big"), ("compilation", None)])
def test_spotify_cover_skips_compilations(album_type, expected):
    from sync import spotify_cover
    track = {"album": {"album_type": album_type, "images": [{"url": "big"}, {"url": "small"}]}}
    assert spotify_cover(track) == expected


def test_spotify_cover_handles_missing_images():
    from sync import spotify_cover
    assert spotify_cover({"album": {"album_type": "album", "images": []}}) is None
    assert spotify_cover({}) is None


def test_ytmusic_credit_uses_official_artists_and_track():
    from sync import ytmusic_credit
    c = {**cand("We Could Be Love", "Hayden James", source="ytmusic"),
         "artists": ["Hayden James", "AR/CO"], "track": "We Could Be Love"}
    assert ytmusic_credit(c) == ("Hayden James & AR/CO", "We Could Be Love")


def test_ytmusic_credit_falls_back_to_title_without_track():
    from sync import ytmusic_credit
    c = {**cand("A Little Conversation (Franky Rizardo Remix)", source="ytmusic"), "artists": ["Nick Curly"]}
    assert ytmusic_credit(c) == ("Nick Curly", "A Little Conversation (Franky Rizardo Remix)")


@pytest.mark.parametrize("source,artists", [("ytmusic", []), ("yt", ["Nick Curly"]), ("sc", ["Nick Curly"])])
def test_ytmusic_credit_none_without_youtube_music_credit(source, artists):
    from sync import ytmusic_credit
    assert ytmusic_credit({**cand("Some Song", source=source), "artists": artists}) is None


def test_write_tags_wav_sets_id3_and_info(tmp_path):
    from mutagen.wave import WAVE
    from helpers_wav import make_wav
    from sync import write_tags
    from core.wavtags import read_info
    p = make_wav(tmp_path / "t.wav")
    write_tags(p, "Swissknife", "Memories x PIB", comment="https://soundcloud.com/x | original")
    tags = WAVE(p).tags
    assert str(tags["TIT2"]) == "Memories x PIB" and str(tags["TPE1"]) == "Swissknife"
    assert read_info(p) == {"INAM": "Memories x PIB", "IART": "Swissknife"}


def test_set_title_artist_keeps_comment(tmp_path):
    import subprocess
    from mutagen.id3 import ID3, COMM, TIT2, TPE1, TPE2
    from sync import set_title_artist
    mp3 = tmp_path / "t.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "1",
                    "-q:a", "9", str(mp3)], check=True)
    tags = ID3()
    tags.add(TIT2(encoding=3, text="Old Title"))
    tags.add(TPE1(encoding=3, text="Old Artist"))
    tags.add(TPE2(encoding=3, text="Old Artist"))
    tags.add(COMM(encoding=3, lang="eng", desc="", text=" /* Build up */"))
    tags.save(mp3)
    set_title_artist(str(mp3), "New Artist", "New Title")
    t = ID3(mp3)
    assert str(t["TIT2"]) == "New Title" and str(t["TPE1"]) == "New Artist" and str(t["TPE2"]) == "New Artist"
    assert [c.text[0] for c in t.getall("COMM")] == [" /* Build up */"]


def test_set_title_artist_wav_updates_info(tmp_path):
    from helpers_wav import make_wav
    from sync import set_title_artist
    from core.wavtags import read_info
    p = make_wav(tmp_path / "t.wav", info={"ICMT": " /* Peak Time */"})
    set_title_artist(p, "Vanco & Aya", "Ma Tnsani Yalla Habibi")
    assert read_info(p) == {"ICMT": " /* Peak Time */", "INAM": "Ma Tnsani Yalla Habibi", "IART": "Vanco & Aya"}


def test_embed_cover_wav(tmp_path):
    import subprocess
    from mutagen.wave import WAVE
    from helpers_wav import make_wav
    from sync import embed_cover
    p = make_wav(tmp_path / "t.wav")
    cover = tmp_path / "cover.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=64x64", "-frames:v", "1",
                    str(cover)], check=True)
    assert embed_cover(p, cover.as_uri())
    apics = WAVE(p).tags.getall("APIC")
    assert len(apics) == 1 and apics[0].mime == "image/jpeg"


# --- naming in the download path -------------------------------------------------------------

@pytest.fixture
def no_spotify(monkeypatch):
    import sync
    monkeypatch.setattr(sync, "spotify_track_exists", lambda artist, title: False)


def test_pick_name_spotify_name_wins(no_spotify):
    from core.naming import Name
    from sync import Track, pick_name
    t = Track("Defected Records - Solardo - Forever", 300, "soundcloud", spotify_name="Solardo - Forever",
              sc_uploader="Defected Records", sc_title="Solardo - Forever")
    c = {**cand("Forever", "Solardo - Topic", source="ytmusic"), "artists": ["Someone Else"], "track": "Forever"}
    assert pick_name(t, c) == Name("Solardo", "Forever", False)


def test_pick_name_ytmusic_credit_for_sc_track(no_spotify):
    from core.naming import Name
    from sync import Track, pick_name
    t = Track("nickcurly - A Little Conversation (Franky Rizardo Remix)", 202, "soundcloud", sc_uploader="nickcurly",
              sc_title="A Little Conversation (Franky Rizardo Remix)")
    c = {**cand("A Little Conversation (Franky Rizardo Remix)", "Nick Curly - Topic", source="ytmusic"),
         "artists": ["Nick Curly"], "track": "A Little Conversation (Franky Rizardo Remix)"}
    assert pick_name(t, c) == Name("Nick Curly", "A Little Conversation (Franky Rizardo Remix)", False)


def test_pick_name_sc_rule(no_spotify):
    from core.naming import Name
    from sync import Track, pick_name
    t = Track("Baniak69 - Doctor Y - Show me Love x Coca cola ( BNK mashup)", 125, "soundcloud",
              sc_uploader="Baniak69", sc_title="Doctor Y - Show me Love x Coca cola ( BNK mashup)")
    c = cand("Doctor Y - Show me Love x Coca cola ( BNK mashup)", "Baniak69", source="sc")
    assert pick_name(t, c) == Name("Doctor Y", "Show me Love x Coca cola ( BNK mashup)", True)


def test_pick_name_spotify_track_unchanged(no_spotify):
    from core.naming import Name
    from sync import Track, pick_name
    t = Track("Maroon 5 - Payphone", 231, "spotify", spotify_name="Maroon 5 - Payphone")
    assert pick_name(t, cand("Payphone (Official Video)", "Maroon5VEVO", source="yt")) == Name("Maroon 5", "Payphone", False)


class FakeSpotify:
    def __init__(self, items=None, error=None):
        self.items, self.error = items or [], error

    def search(self, q, type, limit):
        if self.error:
            raise self.error
        return {"tracks": {"items": self.items}}


def test_spotify_track_exists_fails_fast(monkeypatch):
    import sync
    monkeypatch.setattr(sync, "_spotify_lookup", lambda: FakeSpotify(error=Exception("429 Too Many Requests")))
    assert sync.spotify_track_exists("Solardo", "Forever") is False

    class SavedToken:
        def get_cached_token(self):
            return {"access_token": "t"}

    class FakeAuth:
        def __init__(self, **kw):
            self.cache_handler = SavedToken()

        def validate_token(self, token):
            return token

        def get_access_token(self, as_dict=False):
            return "token"
    monkeypatch.setattr(sync, "SpotifyOAuth", FakeAuth)
    client = sync.get_spotify({"spotify_client_id": "x", "spotify_client_secret": "y",
                               "spotify_redirect_uri": "http://127.0.0.1:8888/callback"}, fail_fast=True)
    assert client.retries == 0 and client.status_retries == 0


def test_spotify_track_exists_checks_artist_and_title(monkeypatch):
    import sync
    fake = FakeSpotify(items=[{"name": "Anthem", "artists": [{"name": "Gaskin"}]}])
    monkeypatch.setattr(sync, "_spotify_lookup", lambda: fake)
    assert sync.spotify_track_exists("GASKIN", "Anthem") is True
    assert sync.spotify_track_exists("Anthem", "GASKIN") is False


def test_search_query():
    from sync import Track, search_query
    both = Track("Defected Records - Solardo - Forever", 300, "soundcloud", spotify_name="Solardo - Forever")
    assert search_query(both, youtube=True) == "Solardo - Forever"
    assert search_query(both, youtube=False) == "Defected Records - Solardo - Forever"
    sc_only = Track("Pops - Talk To You x NaNaNa", 200, "soundcloud")
    assert search_query(sc_only, youtube=True) == "Pops - Talk To You x NaNaNa"


@pytest.mark.parametrize("info,expected", [
    ({"format_id": "download", "ext": "wav"}, "wav"),
    ({"format_id": "download", "ext": "aiff"}, "wav"),
    ({"format_id": "download", "ext": "aif"}, "wav"),
    ({"format_id": "download", "ext": "flac"}, "wav"),
    ({"format_id": "download", "ext": "mp3"}, "mp3"),
    ({"format_id": "download", "ext": "m4a"}, None),
    ({"format_id": "download", "ext": "zip"}, None),
    ({"format_id": "hls_aac_256k", "ext": "m4a"}, None),
    ({"format_id": "251", "ext": "webm"}, None),
    ({}, None),
])
def test_original_kind(info, expected):
    from sync import original_kind
    assert original_kind(info) == expected


def test_spotify_track_record():
    from sync import spotify_track_record
    t = spotify_track_record({"name": "Forever", "artists": [{"name": "Solardo"}], "duration_ms": 180400,
                              "album": {"album_type": "single", "images": [{"url": "c"}]}})
    assert (t.key, t.duration, t.origin, t.cover_url, t.spotify_name) == \
        ("Solardo - Forever", 180, "spotify", "c", "Solardo - Forever")
    assert spotify_track_record({"name": "", "artists": []}) is None


def test_download_all_does_not_duplicate_archive_lines(tmp_path, monkeypatch):
    import sync
    from sync import DownloadResult, Saved, Track, download_all
    monkeypatch.setattr(sync, "download_track",
                        lambda t, out_dir, use_soundcloud: DownloadResult(True, "SC", None, False,
                                                                          Saved("/x.wav", False, "original WAV")))
    monkeypatch.setattr(sync, "TRACK_DELAY", 0)
    archive, sources, failed = tmp_path / "archive.txt", tmp_path / "sources.txt", tmp_path / "failed.txt"
    archive.write_text("Swissknife_ - Memories x PIB\n")
    download_all([Track("Swissknife_ - Memories x PIB", 132, "soundcloud"), Track("New - Song", 100, "soundcloud")],
                 str(tmp_path), str(archive), str(failed), str(sources))
    assert archive.read_text().splitlines() == ["Swissknife_ - Memories x PIB", "New - Song"]
    assert sources.read_text().splitlines() == ["New - Song — SC"]


def test_candidate_with_info_uses_the_videos_own_metadata():
    from core.naming import Name
    from sync import Track, candidate_with_info, pick_name
    link = {"url": "https://www.youtube.com/watch?v=txL4NGBrTAA", "title": "Release - Topic - Feel The Power",
            "uploader": "", "source": "yt", "artists": [], "track": None}
    info = {"title": "Feel The Power", "uploader": "Release - Topic", "artists": ["IDEMI"], "track": "Feel The Power"}
    merged = candidate_with_info(link, info)
    assert (merged["title"], merged["uploader"], merged["artists"], merged["track"]) == \
        ("Feel The Power", "Release - Topic", ["IDEMI"], "Feel The Power")
    t = Track("Release - Topic - Feel The Power", 171, "youtube", url=link["url"])
    assert pick_name(t, merged) == Name("IDEMI", "Feel The Power", False)
    no_credit = candidate_with_info(link, {"title": "Feel The Power", "uploader": "Release - Topic"})
    assert pick_name(t, no_credit) == Name("Release", "Feel The Power", False)


def test_download_candidate_never_expands_playlists(monkeypatch, tmp_path):
    import sync
    from sync import Track, download_candidate
    seen = []

    class FakeYDL:
        def __init__(self, params):
            seen.append(params)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download=False):
            return {"title": "Song", "uploader": "U", "format_id": "251", "ext": "webm"}

        def process_ie_result(self, info, download=True):
            raise RuntimeError("stop here")
    monkeypatch.setattr(sync.yt_dlp, "YoutubeDL", FakeYDL)
    monkeypatch.setattr(sync, "spotify_track_exists", lambda a, t: False)
    t = Track("U - Song", 100, "youtube", url="https://www.youtube.com/watch?v=abc&list=RD1")
    assert download_candidate({"url": t.url, "title": "Song", "uploader": "U", "source": "yt"}, t, str(tmp_path), False) is None
    assert len(seen) == 2 and all(p.get("noplaylist") for p in seen)


def test_fail_fast_spotify_never_logs_in_interactively(monkeypatch):
    import sync

    class Cache:
        def get_cached_token(self):
            return None

    class FakeAuth:
        def __init__(self, **kw):
            self.cache_handler = Cache()

        def validate_token(self, token):
            return token

        def get_access_token(self, as_dict=False):
            raise AssertionError("interactive login attempted")
    monkeypatch.setattr(sync, "SpotifyOAuth", FakeAuth)
    monkeypatch.setattr(sync, "load_config", lambda: {"spotify_client_id": "x", "spotify_client_secret": "y",
                                                       "spotify_redirect_uri": "http://127.0.0.1:8888/callback"})
    monkeypatch.setattr(sync, "_lookup_client", None)
    with pytest.raises(RuntimeError):
        sync.get_spotify(sync.load_config(), fail_fast=True)
    assert sync.spotify_track_exists("Solardo", "Forever") is False


def test_failed_original_conversion_leaves_nothing_behind(monkeypatch, tmp_path):
    import sync
    from sync import Track, download_candidate

    class FakeYDL:
        def __init__(self, params):
            self.params = params

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download=False):
            return {"title": "Song", "uploader": "U", "format_id": "download", "ext": "flac"}

        def process_ie_result(self, info, download=True):
            path = self.params["outtmpl"].replace("%(ext)s", "flac")
            open(path, "wb").write(b"not really flac")
            return info
    monkeypatch.setattr(sync.yt_dlp, "YoutubeDL", FakeYDL)
    monkeypatch.setattr(sync, "spotify_track_exists", lambda a, t: False)
    t = Track("U - Song", 100, "soundcloud", sc_uploader="U", sc_title="Song", url="https://soundcloud.com/u/song")
    assert download_candidate({"url": t.url, "title": "Song", "uploader": "U", "source": "sc"}, t, str(tmp_path), True) is None
    assert os.listdir(tmp_path) == []


# --- How failures are reported: normal ones grey, real problems red with the reason ---

@pytest.mark.parametrize("message,reason", [
    ("ERROR: [soundcloud] 1582027615: This video is DRM protected", "locked on SoundCloud (DRM)"),
    ("ERROR: [youtube] abc123: Video unavailable. This video has been removed", "video unavailable"),
    ("ERROR: [youtube] abc123: Private video. Sign in if you've been granted access", "private video"),
    ("ERROR: [youtube] abc123: Sign in to confirm your age.", "age-restricted"),
    ("ERROR: [youtube] abc123: The uploader has not made this video available in your country",
     "blocked in your country"),
])
def test_normal_failures_are_expected(message, reason):
    from sync import explain_error
    assert explain_error(Exception(message)) == (reason, True)


@pytest.mark.parametrize("message,shown,hint", [
    ("ERROR: [soundcloud:search] Unable to download JSON metadata: HTTP Error 404: Not Found",
     "Unable to download JSON metadata: HTTP Error 404: Not Found", "crate update"),
    ("ERROR: [youtube] abc123: HTTP Error 403: Forbidden", "HTTP Error 403: Forbidden", "crate update"),
    ("ERROR: unable to download video data: HTTP Error 429: Too Many Requests", "HTTP Error 429", "VPN"),
    ("ERROR: Postprocessing: ffprobe and ffmpeg not found", "ffprobe and ffmpeg not found", None),
    ("ERROR: [soundcloud] x/y: Unable to download JSON metadata: HTTP Error 404: Not Found "
     "(caused by <HTTPError 404: Not Found>)", "HTTP Error 404: Not Found — try crate update", "crate update"),
])
def test_real_errors_keep_their_text_and_a_fix(message, shown, hint):
    from sync import explain_error
    reason, expected = explain_error(Exception(message))
    assert not expected and shown in reason and not reason.startswith("ERROR")
    assert (hint in reason) if hint else "—" not in reason


def test_unexpected_error_without_text_still_says_something():
    from sync import explain_error
    assert explain_error(TimeoutError()) == ("TimeoutError", False)


def _run_download_track(monkeypatch, sc_error):
    import sync
    sc_queries = []

    def fake_sc(query):
        sc_queries.append(query)
        return [], False, sc_error
    monkeypatch.setattr(sync, "search_soundcloud", fake_sc)
    monkeypatch.setattr(sync, "search_youtube_music", lambda q: iter([]))
    monkeypatch.setattr(sync, "search_youtube", lambda q: [])
    result = sync.download_track(sync.Track("Hayden James - We Could Be Love", 204, "spotify"))
    assert not result.success
    return sc_queries


def test_drm_locked_skips_the_second_soundcloud_search(monkeypatch, capsys):
    queries = _run_download_track(monkeypatch, Exception("ERROR: [soundcloud] 1: This video is DRM protected"))
    out = capsys.readouterr().out
    assert len(queries) == 1
    assert "locked on SoundCloud (DRM) — getting it from YouTube" in out and "ERROR" not in out


def test_real_soundcloud_error_still_tries_both_searches_and_says_why(monkeypatch, capsys):
    queries = _run_download_track(monkeypatch, Exception("ERROR: [soundcloud:search] x: HTTP Error 404: Not Found"))
    out = capsys.readouterr().out
    assert len(queries) == 2
    assert out.count("SoundCloud search failed: HTTP Error 404: Not Found — try crate update") == 2


def test_colours_only_on_a_terminal():
    import sync
    assert sync.red("x") == "x"  # pytest output isn't a terminal
    assert sync.paint("31", "x", on=True) == "\033[31mx\033[0m"


# --- Settings: Spotify, SoundCloud and cookies are each optional ---

def test_cookie_opts_only_when_the_file_exists(monkeypatch, tmp_path):
    import sync
    monkeypatch.setattr(sync, "COOKIES_FILE", str(tmp_path / "soundcloud.cookies"))
    assert sync.cookie_opts() == {}
    (tmp_path / "soundcloud.cookies").write_text("# Netscape HTTP Cookie File\n")
    assert sync.cookie_opts() == {"cookiefile": str(tmp_path / "soundcloud.cookies")}


def _run_sync_main(monkeypatch, tmp_path, env):
    import sync
    from core.config import load_settings
    calls = []
    monkeypatch.setattr(sync, "SETTINGS", load_settings(env))
    monkeypatch.setattr(sync, "STAGING_DIR", str(tmp_path / "staging"))
    monkeypatch.setattr(sync, "fetch_spotify_tracks", lambda config, pid: calls.append(("spotify", pid)) or [])
    monkeypatch.setattr(sync, "fetch_soundcloud_tracks", lambda url: calls.append(("soundcloud", url)) or [])
    monkeypatch.setattr(sync, "load_archive", lambda: set())
    monkeypatch.setattr(sync, "download_all", lambda *a, **k: (0, 0, 0, 0, []))
    sync.main()
    return calls


SPOTIFY_ENV = {"SPOTIFY_CLIENT_ID": "id", "SPOTIFY_CLIENT_SECRET": "secret", "SPOTIFY_PLAYLIST_ID": "pl"}


def test_sync_soundcloud_only(monkeypatch, tmp_path, capsys):
    calls = _run_sync_main(monkeypatch, tmp_path, {"SOUNDCLOUD_PLAYLIST_URL": "https://soundcloud.com/u/sets/x"})
    assert calls == [("soundcloud", "https://soundcloud.com/u/sets/x")]
    assert "Spotify: no playlist set up" in capsys.readouterr().out


def test_sync_spotify_only(monkeypatch, tmp_path, capsys):
    calls = _run_sync_main(monkeypatch, tmp_path, SPOTIFY_ENV)
    assert calls == [("spotify", "pl")]
    assert "SoundCloud: no playlist set up" in capsys.readouterr().out


def test_sync_with_nothing_set_up_says_how_to_fix_it(monkeypatch, tmp_path, capsys):
    with pytest.raises(SystemExit) as e:
        _run_sync_main(monkeypatch, tmp_path, {})
    assert e.value.code == 1 and "crate init" in capsys.readouterr().out


def test_sync_spotify_playlist_without_app_keys_stops(monkeypatch, tmp_path, capsys):
    with pytest.raises(SystemExit) as e:
        _run_sync_main(monkeypatch, tmp_path, {"SPOTIFY_PLAYLIST_ID": "pl"})
    assert e.value.code == 1 and "Spotify app keys" in capsys.readouterr().out


def test_load_config_never_exits_and_follows_settings(monkeypatch):
    import sync
    from core.config import load_settings
    monkeypatch.setattr(sync, "SETTINGS", load_settings(SPOTIFY_ENV))
    config = sync.load_config()
    assert config["spotify_client_id"] == "id" and config["spotify_playlist_id"] == "pl"
    assert config["spotify_redirect_uri"] == "http://127.0.0.1:8888/callback"
    assert config["soundcloud_playlist_url"] == ""
