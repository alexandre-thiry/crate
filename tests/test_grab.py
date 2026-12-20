import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from grab import parse_link, folder_name, playlist_dir, GRAB_DIR


def test_parse_link_spotify_url():
    assert parse_link("https://open.spotify.com/playlist/0wEGGfxJMbPZK8KexciY2u") == \
        ("spotify", "0wEGGfxJMbPZK8KexciY2u", "playlist")


def test_parse_link_spotify_url_with_query_and_locale():
    assert parse_link("https://open.spotify.com/intl-fr/playlist/0wEGGfxJMbPZK8KexciY2u?si=abc123") == \
        ("spotify", "0wEGGfxJMbPZK8KexciY2u", "playlist")


def test_parse_link_spotify_uri():
    assert parse_link("spotify:playlist:0wEGGfxJMbPZK8KexciY2u") == \
        ("spotify", "0wEGGfxJMbPZK8KexciY2u", "playlist")


def test_parse_link_spotify_track():
    assert parse_link("https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC?si=x") == \
        ("spotify", "4uLU6hMCjMI75M1A2tKUQC", "track")
    assert parse_link("spotify:track:4uLU6hMCjMI75M1A2tKUQC") == ("spotify", "4uLU6hMCjMI75M1A2tKUQC", "track")


def test_parse_link_soundcloud_set():
    url = "https://soundcloud.com/ixcily/sets/dj-master-playlist?si=xyz"
    assert parse_link(url) == ("soundcloud", url, "playlist")


def test_parse_link_soundcloud_track():
    url = "https://soundcloud.com/user-109030319/memories-x-pib?si=abc"
    assert parse_link(url) == ("soundcloud", url, "track")


def test_parse_link_soundcloud_short_link():
    url = "https://on.soundcloud.com/AbCdEf"
    assert parse_link(url) == ("soundcloud", url, "unknown")


def test_parse_link_soundcloud_profile_rejected():
    assert parse_link("https://soundcloud.com/tombudinmusic") is None
    assert parse_link("https://soundcloud.com/tombudinmusic/") is None


def test_parse_link_youtube_video():
    for url in ("https://www.youtube.com/watch?v=txL4NGBrTAA", "https://youtu.be/txL4NGBrTAA",
                "https://music.youtube.com/watch?v=txL4NGBrTAA&si=x"):
        assert parse_link(url) == ("youtube", url, "track")


def test_parse_link_youtube_playlist_rejected():
    assert parse_link("https://www.youtube.com/playlist?list=abc") is None


def test_parse_link_rejects_other_links():
    assert parse_link("https://open.spotify.com/album/123") is None
    assert parse_link("not a link") is None


def test_folder_name_sanitizes():
    assert folder_name("Techno: Late / Night?") == "Techno_ Late _ Night_"


def test_folder_name_strips_whitespace_and_dots():
    assert folder_name("  Summer 26... ") == "Summer 26"


def test_folder_name_rejects_empty():
    assert folder_name("   ") is None
    assert folder_name("...") is None


def test_folder_name_allows_former_reserved_names():
    assert folder_name("house") == "house"


def test_playlist_dir_by_source():
    assert playlist_dir("spotify", "reggaeton") == os.path.join(GRAB_DIR, "Spotify", "reggaeton")
    assert playlist_dir("soundcloud", "mashups") == os.path.join(GRAB_DIR, "SoundCloud", "mashups")


def test_playlist_dir_rejects_empty_name():
    assert playlist_dir("spotify", "  ") is None


def test_grab_dir_location():
    from core import config
    assert GRAB_DIR == config.SETTINGS.grab_dir


def test_parse_args_link_only():
    from grab import parse_args
    assert parse_args(["https://open.spotify.com/playlist/abc"]) == ("https://open.spotify.com/playlist/abc", False)


def test_parse_args_no_sc_either_position():
    from grab import parse_args
    assert parse_args(["--no-sc", "https://x"]) == ("https://x", True)
    assert parse_args(["https://x", "--no-sc"]) == ("https://x", True)


def test_parse_args_rejects_bad_input():
    from grab import parse_args
    assert parse_args([]) is None
    assert parse_args(["a", "b"]) is None
    assert parse_args(["https://x", "--nope"]) is None


class FakeYDL:
    seen = []

    def __init__(self, params):
        FakeYDL.seen.append(params)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, url, download=False):
        return {"title": "Song", "uploader": "Artist - Topic", "duration": 100, "formats": [{}],
                "webpage_url": "https://www.youtube.com/watch?v=abc"}


def test_single_track_youtube_ignores_playlist(monkeypatch):
    import grab
    FakeYDL.seen = []
    monkeypatch.setattr(grab.yt_dlp, "YoutubeDL", FakeYDL)
    t = grab.single_track("youtube", "https://www.youtube.com/watch?v=abc&list=RDabc", {})
    assert t.url == "https://www.youtube.com/watch?v=abc"
    assert all(p.get("noplaylist") for p in FakeYDL.seen)


def test_short_link_is_followed_to_the_real_link(monkeypatch):
    import grab
    monkeypatch.setattr(grab, "follow_redirects", lambda url: "https://soundcloud.com/ixcily/sets/dj-master-playlist")
    assert grab.resolve_short_link("https://on.soundcloud.com/AbCdEf") == \
        ("soundcloud", "https://soundcloud.com/ixcily/sets/dj-master-playlist", "playlist")


def test_parse_link_private_soundcloud_track():
    url = "https://soundcloud.com/user-1/my-track/s-AbCdEf123"
    assert parse_link(url) == ("soundcloud", url, "track")


def test_unreadable_link_gives_a_short_error(monkeypatch, capsys):
    import pytest
    import grab
    monkeypatch.setattr(grab, "load_config", lambda: {})
    def boom(*a):
        raise Exception("HTTP Error 404: Not Found")
    monkeypatch.setattr(grab, "single_track", boom)
    with pytest.raises(SystemExit) as e:
        grab.grab_track("soundcloud", "https://soundcloud.com/u/gone", False)
    assert e.value.code == 1
    assert "couldn't read that link: HTTP Error 404: Not Found" in capsys.readouterr().out


def test_unreadable_short_link_gives_a_short_error(monkeypatch, capsys):
    import pytest
    import grab
    def boom(url):
        raise Exception("timed out")
    monkeypatch.setattr(grab, "follow_redirects", boom)
    monkeypatch.setattr(grab.sys, "argv", ["grab.py", "https://on.soundcloud.com/AbCdEf"])
    with pytest.raises(SystemExit) as e:
        grab.main()
    assert e.value.code == 1 and "couldn't read that link: timed out" in capsys.readouterr().out


def test_spotify_link_without_app_keys_says_how_to_fix_it(monkeypatch, capsys):
    import pytest
    import grab
    from core.config import load_settings
    monkeypatch.setattr(grab, "SETTINGS", load_settings({}))
    monkeypatch.setattr(grab.sys, "argv", ["grab.py", "https://open.spotify.com/track/abc123"])
    with pytest.raises(SystemExit) as e:
        grab.main()
    assert e.value.code == 1 and "Spotify app keys" in capsys.readouterr().out
