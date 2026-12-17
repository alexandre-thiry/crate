#!/usr/bin/env python3
"""
Crate — sync.py
Fetches tracks from Spotify and SoundCloud playlists, deduplicates,
and downloads new tracks to ~/Desktop/Music/_staging/
"""

import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import NamedTuple

import mutagen
from mutagen.id3 import ID3, TIT2, TPE1, TPE2, COMM, APIC, ID3NoHeaderError, TALB
from mutagen.mp3 import MP3
from mutagen.wave import WAVE
from urllib.parse import quote
from urllib.request import urlopen
import spotipy
from spotipy.oauth2 import SpotifyOAuth, SpotifyOauthError
import yt_dlp
from thefuzz import fuzz

import guesses
from config import COOKIES_FILE, SETTINGS
from naming import BRACKETS, Name, same_artist, same_title, sc_name, yt_name
from wavtags import write_info

# --- Paths ---
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
STAGING_DIR = SETTINGS.staging_dir
ARCHIVE_FILE = os.path.join(PROJECT_DIR, "archive.txt")
FAILED_FILE = os.path.join(PROJECT_DIR, "failed.txt")
SOURCES_FILE = os.path.join(PROJECT_DIR, "sources.txt")
SPOTIFY_CACHE = os.path.join(PROJECT_DIR, ".cache")
SC_CACHE_FILE = os.path.join(PROJECT_DIR, "sc_cache.json")  # SoundCloud track ID → title/uploader/length/artists

# --- Thresholds ---
DEDUP_THRESHOLD    = 90   # min similarity to treat two tracks as duplicates
TITLE_THRESHOLD    = 80   # min song-title match (artist ignored) — rejects other songs by the same artist
DURATION_THRESHOLD = 60   # min artist + title match when the length matches
VERIFY_THRESHOLD   = 85   # min artist + title match when the expected length is unknown
DURATION_TOLERANCE = 4    # seconds — candidates further than this from the expected length are rejected
RELAXED_TOLERANCE  = 10   # seconds — second try when nothing passes, clean results only (no video/live/remix markers)
SEARCH_RESULTS     = 5    # candidates checked per YouTube search

# --- Rate limiting ---
TRACK_DELAY         = 3     # seconds between each track download (avoids SC throttling)
TRACK_DELAY_AFTER_429 = 10  # seconds between tracks after a 429 has been hit
SC_RETRY_WAITS      = [10, 30, 60]  # exponential backoff for SC 429 retries


# --- Output ---
COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def paint(code, text, on=None):
    """ANSI colour, only when printing to a terminal (logs and pipes stay plain)."""
    return f"\033[{code}m{text}\033[0m" if (COLOR if on is None else on) else text


def grey(text):   # normal skips: rejected results, DRM-locked uploads
    return paint("90", text)


def green(text):  # what got downloaded
    return paint("32", text)


def red(text):    # real problems: a track that failed, a broken search, a tool error
    return paint("31", text)


class _Silent:
    """yt-dlp logger that drops its own messages ("ERROR: [soundcloud] 123: …"): crate prints its own line."""
    def debug(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


YTDLP_QUIET = {"quiet": True, "no_warnings": True, "logger": _Silent()}

# yt-dlp error text → short reason. These are normal (crate moves on to the next result), shown grey.
EXPECTED_ERRORS = [
    ("drm protected", "locked on SoundCloud (DRM)"),
    ("private video", "private video"),
    ("video unavailable", "video unavailable"),
    ("confirm your age", "age-restricted"),
    ("available in your country", "blocked in your country"),
]
# Real errors keep yt-dlp's text; these get a fix added.
ERROR_FIXES = [
    ("http error 403", "try crate update"),
    ("http error 404", "try crate update"),
    ("http error 429", "rate limited: VPN or wait 30–60 min"),
]


def explain_error(e):
    """(short reason, expected) for a failed yt-dlp call. expected = a normal skip (DRM, removed video…);
    otherwise it's a real problem, shown with yt-dlp's own text (minus its "ERROR: [site] id:" prefix)."""
    text = str(e).strip()
    low = text.lower()
    for marker, reason in EXPECTED_ERRORS:
        if marker in low:
            return reason, True
    lines = text.splitlines()
    short = re.sub(r"^ERROR:\s*", "", lines[0]) if lines else ""
    short = re.sub(r"^\[[^\]]+\]\s*(\S+:\s+)?", "", short)
    short = re.sub(r"\s*\(caused by .*\)$", "", short) or type(e).__name__
    fix = next((fix for marker, fix in ERROR_FIXES if marker in low), None)
    return (f"{short} — {fix}" if fix else short), False


def report_error(e, what, label=None):
    """One indented ✗ line for a failed yt-dlp call: grey when it's normal, red when something's wrong."""
    reason, expected = explain_error(e)
    if expected:
        print(grey(f"    ✗ {label} — {reason}" if label else f"    ✗ {reason}"))
    else:
        print(red(f"    ✗ {what} failed: {reason}"))


@dataclass
class Track:
    """One track to download. `key` is the archive/sources/failed line and never changes format:
    Spotify "Artist - Title", SoundCloud "uploader - title"."""
    key: str
    duration: int | None
    origin: str                       # "spotify" | "soundcloud" | "youtube"
    cover_url: str | None = None      # Spotify cover
    spotify_name: str | None = None   # "Artist - Title" from Spotify (Spotify tracks, or SC tracks also on Spotify)
    sc_uploader: str = ""
    sc_title: str = ""
    sc_artists: tuple = ()
    url: str | None = None            # exact link to download first (single-track grab); None = search


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def load_config():
    """Spotify/SoundCloud settings from .env (see config.py) — "" for anything not set up."""
    s = SETTINGS
    return {
        "spotify_client_id":       s.spotify_client_id,
        "spotify_client_secret":   s.spotify_client_secret,
        "spotify_redirect_uri":    s.spotify_redirect_uri,
        "spotify_playlist_id":     s.spotify_playlist_id,
        "soundcloud_playlist_url": s.soundcloud_playlist_url,
    }


def cookie_opts():
    """yt-dlp's cookie option when soundcloud.cookies exists (Go+ quality). Without it SoundCloud still works."""
    return {"cookiefile": COOKIES_FILE} if os.path.exists(COOKIES_FILE) else {}


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------

def get_spotify(config, fail_fast=False):
    """Log in to Spotify. Spotify refresh tokens expire after 6 months —
    when that happens, discard the cached token and redo the browser login.
    fail_fast: only the saved login, no browser, no retries, 10s timeouts — raises instead of waiting
    (spotipy otherwise sleeps silently for minutes on a 429, or waits for a browser login)."""
    if not (config.get("spotify_client_id") and config.get("spotify_client_secret")):
        raise RuntimeError("no Spotify app keys (run crate init)")
    auth = SpotifyOAuth(
        client_id=config["spotify_client_id"],
        client_secret=config["spotify_client_secret"],
        redirect_uri=config["spotify_redirect_uri"],
        scope="playlist-read-private",
        cache_path=SPOTIFY_CACHE,
        open_browser=not fail_fast,
        **({"requests_timeout": 10} if fail_fast else {}),
    )
    if fail_fast:
        if not auth.validate_token(auth.cache_handler.get_cached_token()):
            raise RuntimeError("no saved Spotify login")
        return spotipy.Spotify(auth_manager=auth, retries=0, status_retries=0, requests_timeout=10)
    try:
        auth.get_access_token(as_dict=False)
    except SpotifyOauthError as e:
        if "invalid_grant" not in str(e):
            raise
        print("  Spotify login expired (6-month limit). Opening browser to log in again...")
        if os.path.exists(SPOTIFY_CACHE):
            os.remove(SPOTIFY_CACHE)
        auth.get_access_token(as_dict=False)
    return spotipy.Spotify(auth_manager=auth)


def spotify_cover(track):
    """Official square cover (largest image, usually 640x640) of the track's album or single.
    None for compilations — their art isn't the song's own cover, so the YouTube/SC artwork is kept."""
    album = track.get("album") or {}
    images = album.get("images") or []
    if not images or album.get("album_type") == "compilation":
        return None
    return images[0]["url"]


def fetch_spotify_tracks(config, playlist_id):
    # Any Spotify failure stops the run — continuing would silently skip every Spotify track
    try:
        sp = get_spotify(config)
        results = sp.playlist_tracks(playlist_id)
    except Exception as e:
        print(red(f"  ERROR: Spotify failed: {e}"))
        print(red("  Stopping so Spotify tracks aren't silently skipped. See: crate help"))
        sys.exit(1)

    if not results:
        print(red("  ERROR: playlist_tracks returned None"))
        sys.exit(1)

    print(f"  total tracks reported by Spotify: {results.get('total', 'unknown')}")

    tracks = []
    page = 1
    while results:
        items = results.get("items") or []
        print(f"  page {page}: {len(items)} items")
        for item in items:
            track = item.get("track") or item.get("item")
            if not track:
                print(f"    WARNING: item with no track field: {item}")
                continue
            record = spotify_track_record(track)
            if record:
                tracks.append(record)
            else:
                print(f"    WARNING: missing artist or title — {track.get('name')!r}")
        results = sp.next(results) if results.get("next") else None
        page += 1

    return tracks


def spotify_track_record(track):
    """Track from a Spotify API track object (first artist + name); None if either is missing."""
    artist = track["artists"][0]["name"] if track.get("artists") else ""
    title = track.get("name", "")
    if not (artist and title):
        return None
    duration_ms = track.get("duration_ms")
    key = f"{artist} - {title}"
    return Track(key, round(duration_ms / 1000) if duration_ms else None, "spotify",
                 cover_url=spotify_cover(track), spotify_name=key)


def fetch_soundcloud_tracks(url, cache_file=SC_CACHE_FILE):
    """The playlist's tracks, in playlist order. Only tracks missing from the cache are looked up one by one:
    the playlist itself gives just IDs + links, and title/uploader/length never change for an ID."""
    print(f"  URL: {url}")

    flat_opts = {
        **YTDLP_QUIET,
        **cookie_opts(),
        "extract_flat": True,
    }

    # Step 1: Get the list of track IDs + URLs from the playlist (flat, one quick request)
    entries = []
    with yt_dlp.YoutubeDL(flat_opts) as ydl:
        try:
            info = ydl.extract_info(url, download=False)
        except Exception as e:
            print(red(f"  ERROR fetching SoundCloud playlist: {explain_error(e)[0]}"))
            return []

        if not info:
            print(red("  ERROR: yt-dlp returned no info for the SoundCloud URL"))
            return []

        if "entries" not in info:
            print(red(f"  ERROR: no 'entries' in response. Keys: {list(info.keys())}"))
            return []

        for entry in info["entries"]:
            if not entry:
                continue
            entry_url = entry.get("url") or entry.get("webpage_url")
            if entry_url:
                entries.append((str(entry.get("id") or entry_url), entry_url))

    cache = load_sc_cache(cache_file)
    new = [(track_id, track_url) for track_id, track_url in entries if track_id not in cache]
    print(f"  {len(entries)} tracks: {len(entries) - len(new)} known, {len(new)} new"
          + (" — looking them up..." if new else ""))

    # Step 2: Look up each new track individually to get full title + uploader + duration
    meta_opts = {
        **YTDLP_QUIET,
        **cookie_opts(),
        # DRM-protected tracks have no downloadable formats, but their metadata is still needed
        # so download_track() can fall back to YouTube — without this they're silently dropped
        "ignore_no_formats_error": True,
    }

    with yt_dlp.YoutubeDL(meta_opts) as ydl:
        for i, (track_id, track_url) in enumerate(new, 1):
            track_info = None
            for attempt in range(3):
                try:
                    track_info = ydl.extract_info(track_url, download=False)
                    break
                except Exception as e:
                    if "429" in str(e) and attempt < 2:
                        wait = (attempt + 1) * 3
                        print(f"  rate limited, retrying in {wait}s...")
                        time.sleep(wait)
                    else:
                        print(red(f"  ✗ couldn't look up {track_url}: {explain_error(e)[0]} — retried next run"))
                        break
            if not track_info:
                continue

            meta = sc_cache_entry(track_info)
            if not meta:
                print(red(f"  ✗ no title for {track_url}, skipping"))
                continue
            cache[track_id] = meta
            save_sc_cache(cache, cache_file)  # after each track, so Ctrl+C keeps what's done
            print(f"  [{i}/{len(new)}] {sc_track_from_info(meta).key}")

    return sc_tracks_from_cache([track_id for track_id, _ in entries], cache)


def load_sc_cache(path=SC_CACHE_FILE):
    """SoundCloud track ID → {uploader, title, duration, artists}. Missing or unreadable file = empty cache."""
    try:
        with open(path, encoding="utf-8") as f:
            cache = json.load(f)
    except (OSError, ValueError):
        return {}
    return cache if isinstance(cache, dict) else {}


def save_sc_cache(cache, path=SC_CACHE_FILE):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)  # never leaves a half-written cache


def sc_cache_entry(info):
    """The part of yt-dlp's SoundCloud metadata that sc_track_from_info() reads; None without a title."""
    if not info.get("title"):
        return None
    return {"uploader": info.get("uploader") or info.get("channel") or "", "title": info["title"],
            "duration": info.get("duration"), "artists": list(info.get("artists") or [])}


def sc_tracks_from_cache(track_ids, cache):
    """Tracks for these IDs in this order; IDs not in the cache (lookup failed) are left out."""
    return [sc_track_from_info(cache[track_id]) for track_id in track_ids if track_id in cache]


def sc_track_from_info(info):
    """Track from yt-dlp SoundCloud metadata; None without a title. Key stays "uploader - title" as always."""
    title = info.get("title") or ""
    if not title:
        return None
    uploader = info.get("uploader") or info.get("channel") or ""
    key = f"{uploader} - {title}" if uploader else title
    return Track(key, info.get("duration"), "soundcloud", sc_uploader=uploader, sc_title=title,
                 sc_artists=tuple(info.get("artists") or []))


# ---------------------------------------------------------------------------
# Deduplication
# ---------------------------------------------------------------------------

def deduplicate_tracks(spotify_tracks, sc_tracks):
    """
    SC tracks are preferred (downloaded SoundCloud-first, archive key unchanged); a Spotify track matching one
    (≥ DEDUP_THRESHOLD) is dropped, but its clean name and cover are attached to that SC track.
    Spotify tracks with no match are added.
    """
    merged = list(sc_tracks)
    for sp in spotify_tracks:
        dup = next((t for t in merged if fuzz.ratio(sp.key.lower(), t.key.lower()) >= DEDUP_THRESHOLD), None)
        if dup is None:
            merged.append(sp)
        elif dup.origin == "soundcloud" and not dup.spotify_name:
            dup.spotify_name, dup.cover_url = sp.spotify_name, sp.cover_url
    return merged


# ---------------------------------------------------------------------------
# Archive
# ---------------------------------------------------------------------------

def load_archive(archive_file=ARCHIVE_FILE):
    if not os.path.exists(archive_file):
        return set()
    with open(archive_file, "r", encoding="utf-8") as f:
        return {line.strip() for line in f if line.strip()}


def load_failed(failed_file=FAILED_FILE):
    if not os.path.exists(failed_file):
        return set()
    with open(failed_file, "r", encoding="utf-8") as f:
        tracks = set()
        for line in f:
            line = line.strip()
            if line:
                tracks.add(line.split(" — ")[0])
        return tracks


def remove_from_failed(track, failed_file=FAILED_FILE):
    if not os.path.exists(failed_file):
        return
    with open(failed_file, "r", encoding="utf-8") as f:
        lines = f.readlines()
    kept = [l for l in lines if not l.strip().startswith(track + " —") and l.strip() != track]
    with open(failed_file, "w", encoding="utf-8") as f:
        f.writelines(kept)


# ---------------------------------------------------------------------------
# Downloading
# ---------------------------------------------------------------------------

def sanitize_filename(name):
    return re.sub(r'[<>:"/\\|?*]', "_", name)


def split_artist_title(intended_track):
    """Split 'Artist - Title' into (artist, title). Returns (intended_track, '') if no separator."""
    if ' - ' in intended_track:
        artist, title = intended_track.split(' - ', 1)
        return artist.strip(), title.strip()
    return intended_track.strip(), ''


def is_wav(path):
    return path.lower().endswith(".wav")


def _load_tags(filepath):
    """(ID3 tags, save function) for an MP3, or for the ID3 chunk inside a WAV."""
    if is_wav(filepath):
        f = WAVE(filepath)
        if f.tags is None:
            f.add_tags()
        return f.tags, f.save
    if not filepath.lower().endswith(".mp3"):
        raise ValueError("only MP3 and WAV files are tagged")  # an ID3 header would corrupt AIFF/M4A/FLAC
    try:
        tags = ID3(filepath)
    except ID3NoHeaderError:
        tags = ID3()
    return tags, lambda: tags.save(filepath)


def write_tags(filepath, artist, title, comment=None):
    """Title/artist/source comment for a new download. WAVs also get the INFO chunk rekordbox reads."""
    try:
        tags, save = _load_tags(filepath)
        tags['TIT2'] = TIT2(encoding=3, text=title)
        tags['TPE1'] = TPE1(encoding=3, text=artist)
        tags['TPE2'] = TPE2(encoding=3, text=artist)
        tags.delall('TALB')
        if comment:
            tags.delall('COMM')
            tags.add(COMM(encoding=3, lang='eng', desc='', text=comment))
        save()
        if is_wav(filepath):
            write_info(filepath, {"INAM": title, "IART": artist})
    except Exception as e:
        print(red(f"  WARNING: could not write tags: {e}"))


def set_title_artist(path, artist, title):
    """Change only title + artist (album artist too if it was the old artist) — comments, cover, album untouched.
    For WAVs the INFO chunk is written first: if it can't be, nothing has changed."""
    if is_wav(path):
        write_info(path, {"INAM": title, "IART": artist})
    tags, save = _load_tags(path)
    old_artist = str(tags.get("TPE1") or "")
    tags.setall("TIT2", [TIT2(encoding=3, text=title)])
    tags.setall("TPE1", [TPE1(encoding=3, text=artist)])
    if not tags.get("TPE2") or str(tags.get("TPE2")) == old_artist:
        tags.setall("TPE2", [TPE2(encoding=3, text=artist)])
    save()


def audio_length(path):
    return mutagen.File(path).info.length


def clean_for_compare(s):
    """Strip noise added by platforms before fuzzy comparison — only used for matching, never for file naming."""
    # Remove version/edit suffixes in parentheses or brackets
    s = re.sub(r'\s*\([^)]*\)', '', s)
    s = re.sub(r'\s*\[[^\]]*\]', '', s)
    # Remove feat./ft./featuring clauses
    s = re.sub(r'\s+(?:feat\.?|ft\.?|featuring)\s+[^-]+', '', s, flags=re.IGNORECASE)
    # Remove collab notation " x Collab" or " X Collab" only when it appears before " - "
    # (leaves legitimate "&" in artist names like "Oden & Fatzo" untouched)
    s = re.sub(r'\s+[xX]\s+[^-]+(?=\s+-\s+)', '', s)
    return re.sub(r'\s+', ' ', s).strip()


def _segments(s):
    """'Artist - Title (Mix)' → ['artist', 'title'] after cleaning, for per-part matching."""
    return [p.strip() for p in clean_for_compare(s).lower().split(" - ") if p.strip()]


def title_score(intended_track, returned_title):
    """Best fuzz.ratio between the intended song title and any ' - ' part of the returned title.
    Ignores the artist so a different song by the same artist scores low."""
    _, title = split_artist_title(intended_track)
    wanted = _segments(title or intended_track)
    got = _segments(returned_title)
    if not wanted or not got:
        return 0

    def score(w, g):
        # A number the intended title doesn't have means a different song ("Serrure #5" vs
        # "Serrure #667", "Bande Organisée 2"), and so does losing the number ("Drill FR 4" vs
        # "Drill FR"). A subset is fine: "Vol. 52/66" vs "#52"
        w_nums, g_nums = set(re.findall(r"\d+", w)), set(re.findall(r"\d+", g))
        if g_nums - w_nums or (w_nums and not g_nums):
            return 0
        return fuzz.ratio(w, g)
    return max(score(w, g) for w in wanted for g in got)


def full_score(intended_track, candidate):
    """Artist + title match: intended track vs returned title, and vs 'uploader - title'."""
    query = clean_for_compare(intended_track).lower()
    title = candidate.get("title") or ""
    uploader = candidate.get("uploader") or ""
    scores = [fuzz.partial_ratio(query, clean_for_compare(title).lower())]
    if uploader:
        scores.append(fuzz.partial_ratio(query, clean_for_compare(f"{uploader} - {title}").lower()))
    return max(scores)


PENALTY_PATTERNS = [r"\blive\b", r"visuali[sz]er", r"\bremix\b"]

# Music videos often add intros, outros or sound effects, even at the right length — always rejected.
# Lyric videos and "(Official Audio)" are fine: they carry the studio track.
VIDEO_PATTERNS = [
    r"official\s+(hd\s+|4k\s+)?(music\s+)?video",
    r"music\s+video",
    r"v[ií]deo\s+oficial",
    r"clip\s+officiel",
    r"[(\[]\s*(official\s+)?video\s*[)\]]",
]


def is_music_video(candidate, intended_track):
    """True for music-video uploads: video markers in the title, or a VEVO channel."""
    title = candidate.get("title") or ""
    if re.search(r"vevo$", (candidate.get("uploader") or "").strip(), re.I):
        return True
    return any(re.search(p, title, re.I) and not re.search(p, intended_track, re.I) for p in VIDEO_PATTERNS)


def penalty(candidate, intended_track):
    """Number of video/live/visualizer/remix markers inside the candidate title's brackets."""
    bracketed = " ".join(re.findall(r"[(\[]([^)\]]*)[)\]]", candidate.get("title") or "")).lower()
    patterns = PENALTY_PATTERNS
    if "remix" in intended_track.lower():
        patterns = [p for p in patterns if "remix" not in p]
    return sum(1 for p in patterns if re.search(p, bracketed))


# Not the track asked for: someone else's recording, or the audio was altered.
# Rejected outright unless the intended track itself carries the same marker (e.g. "… - SPED UP").
COPY_PATTERNS = {
    "tribute": r"\btribute\b",
    "cover": r"[(\[][^)\]]*\bcover\b[^)\]]*[)\]]|\bcover\s+(by|version)\b",
    "originally by": r"originally\s+(performed\s+)?by",
    "in the style of": r"in\s+the\s+style\s+of",
    "(by artist)": r"[(\[]\s*by\s+[^)\]]+[)\]]",
    "karaoke": r"karaoke",
    "8D": r"\b8d\b",
    "slowed": r"\bslowed\b",
    "sped up": r"sped[\s-]*up",
    "nightcore": r"nightcore",
    "instrumental": r"\binstrumental\b",
}


def copy_marker(candidate, intended_track):
    """Name of the first cover/altered-version marker in the candidate title, or None."""
    title = candidate.get("title") or ""
    for label, pattern in COPY_PATTERNS.items():
        if re.search(pattern, title, re.I) and not re.search(pattern, intended_track, re.I):
            return label
    return None


def is_preferred(candidate):
    """Official audio: YouTube Music result, 'Artist - Topic' channel, or '(Audio)' in the title."""
    uploader = (candidate.get("uploader") or "").lower()
    bracketed = " ".join(re.findall(r"[(\[]([^)\]]*)[)\]]", candidate.get("title") or "")).lower()
    return candidate.get("source") == "ytmusic" or uploader.endswith("- topic") or "audio" in bracketed


def pick_candidates(candidates, intended_track, expected_duration, tolerance=DURATION_TOLERANCE):
    """
    Checks search results against the intended track.
    Returns (passing, rejected): passing is best-first, rejected is [(candidate, reason)].

    Covers, tributes and altered versions (COPY_PATTERNS) and music videos (VIDEO_PATTERNS, VEVO
    channels) are always rejected.
    Otherwise a candidate passes when its song title matches ≥ TITLE_THRESHOLD and either:
      - its length is within `tolerance` of expected_duration and artist + title ≥ DURATION_THRESHOLD, or
      - the expected length is unknown and artist + title ≥ VERIFY_THRESHOLD.
    Passing candidates are ranked: fewest penalties, then official audio, then closest length, then search order.
    """
    passing, rejected = [], []
    for c in candidates:
        t = title_score(intended_track, c.get("title") or "")
        full = full_score(intended_track, c)
        dur = c.get("duration")
        marker = copy_marker(c, intended_track)
        if marker:
            rejected.append((c, f"copy/altered: {marker}"))
        elif is_music_video(c, intended_track):
            rejected.append((c, "music video"))
        elif t < TITLE_THRESHOLD:
            rejected.append((c, f"title match {t}%"))
        elif expected_duration is None:
            if full < VERIFY_THRESHOLD:
                rejected.append((c, f"match {full}% (length unknown, needs {VERIFY_THRESHOLD}%)"))
            else:
                passing.append(c)
        elif dur is None:
            rejected.append((c, "length unknown"))
        elif abs(dur - expected_duration) > tolerance:
            rejected.append((c, f"length {dur - expected_duration:+.0f}s"))
        elif full < DURATION_THRESHOLD:
            rejected.append((c, f"match {full}%"))
        else:
            passing.append(c)

    def rank(c):
        diff = abs(c["duration"] - expected_duration) if expected_duration is not None else 0
        return (penalty(c, intended_track), not is_preferred(c), diff)
    passing.sort(key=rank)  # stable: ties keep search order
    return passing, rejected


def relaxed_candidates(candidates, intended_track, expected_duration):
    """Second try when nothing passed: allow up to RELAXED_TOLERANCE off, but only clean candidates
    (no official video / live / visualizer / remix markers) so music videos stay out."""
    passing, _ = pick_candidates(candidates, intended_track, expected_duration, tolerance=RELAXED_TOLERANCE)
    return [c for c in passing if penalty(c, intended_track) == 0]


def describe(candidate):
    dur = candidate.get("duration")
    dur_str = f"{int(dur) // 60}:{int(dur) % 60:02d}" if dur is not None else "?:??"
    return f"\"{candidate.get('title')}\" ({candidate.get('uploader') or '?'}) {dur_str}"


def _to_candidate(entry, source):
    return {
        "title": entry.get("title") or "",
        "uploader": entry.get("uploader") or entry.get("channel") or "",
        "duration": entry.get("duration"),
        "url": entry.get("webpage_url") or entry.get("url"),
        "source": source,
        "artists": entry.get("artists") or [],
        "track": entry.get("track"),
    }


def ytmusic_credit(candidate):
    """(artist, title) from a YouTube Music result's official release credit, or None.
    SC playlist tracks are named after the SC account, which is often a label or reposter —
    when one is downloaded from YT Music, this gives it the real artist instead."""
    if candidate.get("source") != "ytmusic" or not candidate.get("artists"):
        return None
    return " & ".join(candidate["artists"]), candidate.get("track") or candidate["title"]


def search_soundcloud(query):
    """Top SoundCloud result for query as a candidate list (with Go+ cookies, backoff on 429).
    Returns (candidates, hit_429, error): error is the exception when the search failed (DRM-locked top
    result, outdated yt-dlp…), else None."""
    opts = {**YTDLP_QUIET, **cookie_opts()}
    hit_429 = False
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = None
        for wait in SC_RETRY_WAITS + [None]:
            try:
                info = ydl.extract_info(query, download=False)
                break
            except Exception as e:
                if "429" in str(e) and wait is not None:
                    hit_429 = True
                    print(f"    SC rate limited, waiting {wait}s...", flush=True)
                    time.sleep(wait)
                else:
                    return [], hit_429, e
        if not info:
            return [], hit_429, None
        entries = [e for e in info.get("entries", [info]) if e]
        candidates = []
        for e in entries[:1]:
            # A bare URL reference with no title needs resolving
            if not e.get("title") and e.get("url"):
                try:
                    e = ydl.extract_info(e["url"], download=False)
                except Exception:
                    continue
            candidates.append(_to_candidate(e, "sc"))
    return candidates, hit_429, None


def search_youtube(track):
    """Top SEARCH_RESULTS YouTube video results — flat search already includes title, channel and length."""
    opts = {**YTDLP_QUIET, "extract_flat": True}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch{SEARCH_RESULTS}:{track}", download=False)
    except Exception as e:
        report_error(e, "YouTube search")
        return []
    return [_to_candidate(e, "yt") for e in (info or {}).get("entries") or [] if e]


def search_youtube_music(track):
    """Yields YouTube Music 'Songs' results one at a time. The flat search has no lengths,
    so each result is resolved individually (~2s) — the caller stops at the first that works."""
    url = "https://music.youtube.com/search?q=" + quote(track.replace(" - ", " ")) + "#songs"
    opts = YTDLP_QUIET
    try:
        with yt_dlp.YoutubeDL({**opts, "extract_flat": True, "playlistend": SEARCH_RESULTS}) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as err:
        report_error(err, "YouTube Music search")
        return
    with yt_dlp.YoutubeDL(opts) as ydl:
        for e in ((info or {}).get("entries") or [])[:SEARCH_RESULTS]:
            if not e or not e.get("url"):
                continue
            try:
                yield _to_candidate(ydl.extract_info(e["url"], download=False), "ytmusic")
            except Exception as err:
                report_error(err, "YouTube Music lookup", label=e.get("title"))
                continue


def embed_cover(filepath, cover_url):
    """Replace the embedded artwork with the image at cover_url (Spotify's official square cover).
    Returns False and keeps the existing artwork if the image can't be fetched."""
    try:
        data = urlopen(cover_url, timeout=15).read()
        # Some Spotify art is slightly off-square (e.g. 640x575) — crop the centre square, as JPEG
        data = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", "pipe:0", "-vf", "crop='min(iw,ih)':'min(iw,ih)'",
             "-frames:v", "1", "-f", "mjpeg", "pipe:1"],
            input=data, capture_output=True, check=True).stdout
        tags, save = _load_tags(filepath)
        tags.delall("APIC")
        tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=data))
        save()
        return True
    except Exception as e:
        print(red(f"    WARNING: could not embed the cover art, keeping the original artwork: {e}"))
        return False


class Saved(NamedTuple):
    path: str
    guessed: bool   # name order guessed from a SoundCloud/YouTube title (no artist field, uploader or Spotify clue)
    quality: str    # e.g. "aac 256kbps → MP3 320"


class DownloadResult(NamedTuple):
    success: bool
    source: str | None   # "SC" / "YT" on success
    reason: str | None   # why it failed
    hit_429: bool
    saved: Saved | None


_lookup_client = None


def _spotify_lookup():
    """One fail-fast Spotify client per run, only created when a name actually needs checking.
    If it can't be created (no saved login, network), later checks don't retry it this run."""
    global _lookup_client
    if _lookup_client is False:
        raise RuntimeError("Spotify lookup unavailable")
    if _lookup_client is None:
        try:
            _lookup_client = get_spotify(load_config(), fail_fast=True)
        except Exception:
            _lookup_client = False
            raise
    return _lookup_client


def spotify_track_exists(artist, title):
    """Does Spotify have this exact artist + title? Any error (no login, 429, timeout) counts as no."""
    try:
        a = BRACKETS.sub("", artist).replace('"', "").strip()[:80]
        t = BRACKETS.sub("", title).replace('"', "").strip()[:80]
        items = _spotify_lookup().search(q=f'artist:"{a}" track:"{t}"', type="track", limit=5)["tracks"]["items"]
        return any(any(same_artist(x["name"], artist) for x in it.get("artists") or []) and same_title(it["name"], title)
                   for it in items)
    except Exception:
        return False


def pick_name(track, candidate):
    """Spotify name → YouTube Music credit → SoundCloud/YouTube naming rule → the track key."""
    if track.spotify_name:
        return Name(*split_artist_title(track.spotify_name))
    if track.origin in ("soundcloud", "youtube"):
        credit = ytmusic_credit(candidate)
        if credit:
            return Name(*credit)
    if track.origin == "soundcloud":
        return sc_name(track.sc_uploader, track.sc_title, list(track.sc_artists), exists=spotify_track_exists)
    if track.origin == "youtube":
        return yt_name(candidate, exists=spotify_track_exists)
    return Name(*split_artist_title(track.key))


def search_query(track, youtube):
    """SoundCloud is searched with the track's own key; YouTube with Spotify's clean name when there is one."""
    return (track.spotify_name or track.key) if youtube else track.key


def original_kind(info):
    """The uploader's own file (SoundCloud's "download" format): "wav" for lossless, "mp3" for an MP3, else None."""
    if info.get("format_id") != "download":
        return None
    ext = (info.get("ext") or "").lower()
    if ext in ("wav", "aif", "aiff", "flac"):
        return "wav"
    return "mp3" if ext == "mp3" else None


MP3_POSTPROCESSING = {
    "writethumbnail": True,
    "postprocessors": [
        {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320"},
        {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"},
        {"key": "EmbedThumbnail", "already_have_thumbnail": False},
    ],
    # YouTube thumbnails are 16:9 with the square cover centred — crop the centre square
    # so rekordbox shows it (SC artwork is already square, so the crop is a no-op there)
    "postprocessor_args": {
        "thumbnailsconvertor+ffmpeg_o": ["-c:v", "mjpeg", "-vf", "crop='min(iw,ih)':'min(iw,ih)'"],
    },
}


def candidate_with_info(candidate, info):
    """The candidate with the upload's own title / uploader / music credit from its full metadata
    (an exact link's candidate only knows the track key)."""
    return {**candidate,
            "title": info.get("title") or candidate.get("title"),
            "uploader": info.get("uploader") or info.get("channel") or candidate.get("uploader"),
            "artists": info.get("artists") or candidate.get("artists") or [],
            "track": info.get("track") or candidate.get("track")}


def download_candidate(candidate, track, out_dir, use_cookies, tolerance=DURATION_TOLERANCE):
    """
    Downloads one verified candidate to out_dir as 'Title - Artist.ext' (name from pick_name(), tagged, cover art,
    source URL + original codec/bitrate in the comment tag):
      - the uploader's original file when SoundCloud offers it: lossless → .wav, MP3 → kept as-is
      - anything else → 320kbps MP3
    Deletes the file and returns None if its real length is off by more than `tolerance`.
    track.cover_url (Spotify album art) replaces the YouTube/SC thumbnail.
    Returns Saved, or None; an existing file with the same name is left alone and reported as "already there".
    """
    base_opts = {**YTDLP_QUIET, "format": "bestaudio/best", "noplaylist": True}
    if use_cookies:
        base_opts.update(cookie_opts())
    with yt_dlp.YoutubeDL(base_opts) as ydl:
        try:
            info = ydl.extract_info(candidate["url"], download=False)
        except Exception as e:
            report_error(e, "download")
            return None

    kind = original_kind(info)
    name = pick_name(track, candidate_with_info(candidate, info))
    title = name.title or track.key
    safe_name = sanitize_filename(f"{title} - {name.artist}" if name.artist and name.title else title)
    for ext in ("mp3", "wav"):
        existing = os.path.join(out_dir, f"{safe_name}.{ext}")
        if os.path.exists(existing):
            return Saved(existing, False, "already there")

    opts = {**base_opts, "outtmpl": os.path.join(out_dir, f"{safe_name}.%(ext)s")}
    if kind is None:
        opts.update(MP3_POSTPROCESSING)
    with yt_dlp.YoutubeDL(opts) as ydl:
        try:
            info = ydl.process_ie_result(info, download=True)
        except Exception as e:
            report_error(e, "download")
            return None

    src_ext = (info.get("ext") or "").lower()
    output = os.path.join(out_dir, f"{safe_name}.{'wav' if kind == 'wav' else 'mp3'}")
    if kind == "wav" and src_ext != "wav":
        source_file = os.path.join(out_dir, f"{safe_name}.{src_ext}")
        try:  # AIFF/FLAC → WAV, lossless (24-bit holds 16- and 24-bit sources)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", source_file, "-c:a", "pcm_s24le", output],
                           check=True, capture_output=True)
        except Exception:
            print(red("    ✗ couldn't convert the original to WAV — skipped"))
            for leftover in (source_file, output):
                if os.path.exists(leftover):
                    os.remove(leftover)
            return None
        os.remove(source_file)
    if not os.path.exists(output):
        # Fallback: rename if postprocessor produced a different extension
        for ext in ["m4a", "aac", "mp4", "webm", "opus", "ogg"]:
            candidate_file = os.path.join(out_dir, f"{safe_name}.{ext}")
            if os.path.exists(candidate_file):
                os.rename(candidate_file, output)
                break
        else:
            return None

    if track.duration is not None:
        actual = audio_length(output)
        if abs(actual - track.duration) > tolerance:
            print(grey(f"    ✗ downloaded file is {actual - track.duration:+.0f}s off — deleted"))
            os.remove(output)
            return None

    if kind:
        codec, quality = f"original {src_ext}", f"original {kind.upper()}"
    else:
        abr = info.get("abr")
        codec = f"{info.get('acodec') or '?'} {round(abr) if abr else '?'}kbps"
        quality = f"{codec} → MP3 320"
    write_tags(output, name.artist, title, comment=f"{info.get('webpage_url') or candidate['url']} | {codec}")
    cover = track.cover_url or (info.get("thumbnail") if kind else None)
    if cover:
        embed_cover(output, cover)
    return Saved(output, name.guessed, quality)


def try_candidates(candidates, track, query, out_dir, use_cookies):
    """Verifies candidates against `query`, logs every rejection, downloads the best passing one.
    Falls through to the next passing candidate if a download fails its length check."""
    passing, rejected = pick_candidates(candidates, query, track.duration)
    for c, reason in rejected:
        print(grey(f"    ✗ {describe(c)} — {reason}"))
    for c in passing:
        print(green(f"    ✓ {describe(c)}"))
        saved = download_candidate(c, track, out_dir, use_cookies)
        if saved:
            return saved
    return None


def download_track(track, out_dir=STAGING_DIR, use_soundcloud=True):
    """
    Tries each source in priority order, stopping at the first verified download:
      0. the track's exact link, if it has one (single-track grab)
      1. exact SoundCloud   2. fuzzy SoundCloud   3. YouTube Music songs (top 5)   4. YouTube videos (top 5)
    If nothing passes, one more try over everything seen with RELAXED_TOLERANCE (clean results only).
    Returns a DownloadResult; source is 'SC' or 'YT' on success.
    """
    ever_429 = False
    seen = []
    sc_query, yt_query = search_query(track, youtube=False), search_query(track, youtube=True)

    if track.url:
        print("  → exact link")
        is_sc = track.origin == "soundcloud"
        link = {"url": track.url, "title": track.sc_title or track.key, "uploader": track.sc_uploader,
                "duration": track.duration, "source": "sc" if is_sc else "yt", "artists": [], "track": None}
        saved = download_candidate(link, track, out_dir, use_cookies=is_sc)
        if saved:
            return DownloadResult(True, "SC" if is_sc else "YT", None, False, saved)

    if use_soundcloud:
        for query, label in [(f'scsearch1:"{sc_query}"', "exact SC"), (f"scsearch1:{sc_query}", "fuzzy SC")]:
            print(f"  → {label}")
            candidates, hit_429, error = search_soundcloud(query)
            ever_429 = ever_429 or hit_429
            if error and explain_error(error)[1]:
                # Locked top result: the fuzzy search finds the same upload, so go straight to YouTube
                print(grey(f"    ✗ {explain_error(error)[0]} — getting it from YouTube"))
                break
            if error:
                report_error(error, "SoundCloud search")
            seen += candidates
            saved = try_candidates(candidates, track, sc_query, out_dir, use_cookies=True)
            if saved:
                return DownloadResult(True, "SC", None, ever_429, saved)

    print("  → YT Music")
    for c in search_youtube_music(yt_query):
        seen.append(c)
        saved = try_candidates([c], track, yt_query, out_dir, use_cookies=False)
        if saved:
            return DownloadResult(True, "YT", None, ever_429, saved)

    print("  → YT search")
    candidates = search_youtube(yt_query)
    seen += candidates
    saved = try_candidates(candidates, track, yt_query, out_dir, use_cookies=False)
    if saved:
        return DownloadResult(True, "YT", None, ever_429, saved)

    if track.duration is not None:
        relaxed = (relaxed_candidates([c for c in seen if c["source"] == "sc"], sc_query, track.duration) +
                   relaxed_candidates([c for c in seen if c["source"] != "sc"], yt_query, track.duration))
        if relaxed:
            print(f"  → second try (±{RELAXED_TOLERANCE}s, clean results only)")
        for c in relaxed:
            print(green(f"    ✓ {describe(c)}"))
            saved = download_candidate(c, track, out_dir, use_cookies=c["source"] == "sc", tolerance=RELAXED_TOLERANCE)
            if saved:
                return DownloadResult(True, "SC" if c["source"] == "sc" else "YT", None, ever_429, saved)

    return DownloadResult(False, None, "no result passed title + length checks", ever_429, None)


def download_all(tracks, out_dir, archive_file, failed_file, sources_file=None, use_soundcloud=True):
    """
    Downloads each Track into out_dir, logging successes (by Track.key) to archive_file
    (and sources_file if given) and failures to failed_file.
    Returns (downloaded, sc_count, yt_count, failed_count, guessed) — guessed = [(number, path)] added to the
    guess list as each track finishes (so Ctrl+C mid-run doesn't lose them).
    """
    failed = load_failed(failed_file)
    archived = load_archive(archive_file)  # a re-grabbed link (e.g. for the original WAV) isn't logged twice
    downloaded_count = 0
    failed_count = 0
    sc_count = 0
    yt_count = 0
    guessed = []
    current_delay = TRACK_DELAY

    for i, t in enumerate(tracks, 1):
        track = t.key
        if i > 1:
            time.sleep(current_delay)
        print(f"[{i}/{len(tracks)}] {track}")
        result = download_track(t, out_dir=out_dir, use_soundcloud=use_soundcloud)
        success, source, reason = result.success, result.source, result.reason

        if result.hit_429 and current_delay < TRACK_DELAY_AFTER_429:
            current_delay = TRACK_DELAY_AFTER_429
            print(f"  SC throttling detected — increasing track delay to {current_delay}s for remaining downloads")

        if success:
            saved = result.saved
            print(green(f"    saved: {os.path.basename(saved.path)} ({saved.quality})"
                        + ("   (name guessed)" if saved.guessed else "")))
            if saved.guessed:
                guessed += guesses.add([saved.path])
            if track not in archived:
                with open(archive_file, "a", encoding="utf-8") as f:
                    f.write(f"{track}\n")
                if sources_file:
                    with open(sources_file, "a", encoding="utf-8") as f:
                        f.write(f"{track} — {source}\n")
                archived.add(track)
            if track in failed:
                remove_from_failed(track, failed_file)
                failed.discard(track)
            downloaded_count += 1
            if source == "SC":
                sc_count += 1
            else:
                yt_count += 1
        else:
            print(red(f"    ✗ failed: {reason} — logged in {os.path.basename(failed_file)}"))
            if track not in failed:
                with open(failed_file, "a", encoding="utf-8") as f:
                    f.write(f"{track} — {reason}\n")
                failed.add(track)
            failed_count += 1

    return downloaded_count, sc_count, yt_count, failed_count, guessed


def main():
    settings = SETTINGS
    if settings.spotify_playlist_id and not settings.has_spotify_keys:
        print(red("ERROR: a Spotify playlist is set, but the Spotify app keys aren't (Client ID and Secret)."))
        print(red("  Add them with: crate init"))
        sys.exit(1)
    if not settings.has_spotify and not settings.has_soundcloud:
        print(red("ERROR: no playlist to sync. Add a Spotify or SoundCloud playlist with: crate init"))
        sys.exit(1)
    config = load_config()
    os.makedirs(STAGING_DIR, exist_ok=True)

    spotify_tracks, sc_tracks = [], []
    if settings.has_spotify:
        print("Fetching Spotify tracks...")
        spotify_tracks = fetch_spotify_tracks(config, config["spotify_playlist_id"])
        print(f"  {len(spotify_tracks)} tracks found")
    else:
        print(grey("Spotify: no playlist set up (add one with crate init)"))

    if settings.has_soundcloud:
        print("Fetching SoundCloud tracks...")
        sc_tracks = fetch_soundcloud_tracks(config["soundcloud_playlist_url"])
        print(f"  {len(sc_tracks)} tracks found")
    else:
        print(grey("SoundCloud: no playlist set up (add one with crate init)"))

    print("Merging and deduplicating...")
    all_tracks = deduplicate_tracks(spotify_tracks, sc_tracks)
    print(f"  {len(all_tracks)} unique tracks total")

    archive = load_archive()
    new_tracks = [t for t in all_tracks if t.key not in archive]
    skipped_count = len(all_tracks) - len(new_tracks)
    print(f"  {skipped_count} already in archive, {len(new_tracks)} to download\n")

    downloaded_count, sc_count, yt_count, failed_count, guessed = download_all(
        new_tracks, STAGING_DIR, ARCHIVE_FILE, FAILED_FILE, SOURCES_FILE)

    print(f"\nDone. {downloaded_count} downloaded ({sc_count} from SC, {yt_count} from YT), "
          f"{skipped_count} skipped, {failed_count} failed.")
    if guessed:
        print("\n" + guesses.report(guessed))


if __name__ == "__main__":
    main()
