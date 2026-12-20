#!/usr/bin/env python3
"""
Crate — grab.py
Downloads from a link:
  - a Spotify or SoundCloud playlist → <grab folder>/<Spotify|SoundCloud>/<Playlist Name>/ (GRAB_DIR, default
    ~/Desktop/Music/Downloaded Playlists),
    same SC → YT search order as sync.py; re-running the link only downloads tracks added since last time
  - a single track (SoundCloud / Spotify track, YouTube video) → the staging folder (STAGING_DIR), logged in archive.txt.
    SoundCloud and YouTube links download exactly that upload (SoundCloud with Go+: the original file if offered);
    Spotify tracks and DRM-locked SoundCloud tracks are searched like sync.

Usage:
  crate grab <link> [--no-sc]
  --no-sc  skip SoundCloud and go straight to YouTube Music / YouTube (best for mainstream
           playlists, where SoundCloud mostly has DRM blocks and re-uploads)
"""

import os
import re
import sys
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import yt_dlp

from core import guesses
from core.config import SETTINGS

from sync import (
    ARCHIVE_FILE, FAILED_FILE, SOURCES_FILE, STAGING_DIR, YTDLP_QUIET, Track, cookie_opts, download_all,
    explain_error, fetch_soundcloud_tracks, fetch_spotify_tracks, get_spotify, load_archive, load_config, red,
    sanitize_filename, sc_track_from_info, spotify_track_record,
)

GRAB_DIR = SETTINGS.grab_dir
SOURCE_FOLDERS = {"spotify": "Spotify", "soundcloud": "SoundCloud"}
ARCHIVE_NAME = ".crate-archive.txt"
FAILED_NAME = "failed.txt"


SC_LIST_PAGES = {"sets", "likes", "tracks", "albums", "reposts", "popular-tracks", "followers", "following"}


def parse_link(link):
    """(source, ref, shape) — source spotify/soundcloud/youtube, shape playlist/track/unknown — or None."""
    link = link.strip()
    m = re.fullmatch(r"spotify:(playlist|track):(\w+)", link)
    if m:
        return "spotify", m.group(2), m.group(1)

    parsed = urlparse(link)
    host, path = parsed.netloc.lower(), parsed.path
    parts = [p for p in path.split("/") if p]
    if host == "open.spotify.com":
        m = re.search(r"/(playlist|track)/(\w+)", path)
        return ("spotify", m.group(2), m.group(1)) if m else None
    if host == "on.soundcloud.com":
        return "soundcloud", link, "unknown"
    if host in ("soundcloud.com", "www.soundcloud.com", "m.soundcloud.com"):
        if len(parts) >= 3 and parts[1] == "sets":
            return "soundcloud", link, "playlist"
        if len(parts) == 2 and parts[1] not in SC_LIST_PAGES:
            return "soundcloud", link, "track"
        if len(parts) == 3 and parts[2].startswith("s-") and parts[1] not in SC_LIST_PAGES:
            return "soundcloud", link, "track"  # private track: /user/track/s-TOKEN
        return None
    if host in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"):
        return ("youtube", link, "track") if path == "/watch" and "v=" in parsed.query else None
    if host == "youtu.be":
        return ("youtube", link, "track") if parts else None
    return None


def follow_redirects(url):
    """Where a short link really points (on.soundcloud.com → soundcloud.com/...)."""
    with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=15) as response:
        return response.geturl()


def resolve_short_link(url):
    """on.soundcloud.com links hide whether they're a playlist or a track: follow them, then classify."""
    return parse_link(follow_redirects(url))


def single_track(source, ref, config):
    """Track for a single-track link, with `url` set when that exact upload can be downloaded."""
    if source == "spotify":
        return spotify_track_record(get_spotify(config).track(ref))
    opts = {**YTDLP_QUIET, "noplaylist": True}  # watch?v=…&list=… → just the video
    if source == "soundcloud":
        opts.update(cookie_opts(), ignore_no_formats_error=True)  # DRM: metadata only → search
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(ref, download=False)
    url = (info.get("webpage_url") or ref) if info.get("formats") else None
    if source == "soundcloud":
        track = sc_track_from_info(info)
        if track:
            track.url = url
        return track
    uploader, title = info.get("uploader") or info.get("channel") or "", info.get("title") or ""
    return Track(f"{uploader} - {title}" if uploader else title, info.get("duration"), "youtube", url=url)


def grab_track(source, ref, no_sc):
    config = load_config()
    try:
        track = single_track(source, ref, config)
    except Exception as e:
        print(red(f"ERROR: couldn't read that link: {explain_error(e)[0]}"))
        sys.exit(1)
    if not track:
        print(red("ERROR: couldn't read that link."))
        sys.exit(1)
    os.makedirs(STAGING_DIR, exist_ok=True)
    print(f"Track:  {track.key}")
    print(f"Folder: {STAGING_DIR}\n")
    downloaded, _, _, failed_count, guessed = download_all(
        [track], STAGING_DIR, ARCHIVE_FILE, FAILED_FILE, SOURCES_FILE, use_soundcloud=not no_sc)
    print("\nDone." if downloaded else red(f"\nFailed — see {FAILED_FILE}"))
    if guessed:
        print("\n" + guesses.report(guessed))


def folder_name(playlist_name):
    """Safe folder name for a playlist, or None if nothing usable is left."""
    name = sanitize_filename(playlist_name).strip().rstrip(".").strip()
    return name or None


def playlist_dir(kind, playlist_name):
    """Landing folder for a playlist: GRAB_DIR/<Spotify|SoundCloud>/<name>, or None if the name is unusable."""
    name = folder_name(playlist_name)
    return os.path.join(GRAB_DIR, SOURCE_FOLDERS[kind], name) if name else None


def parse_args(args):
    """Returns (link, no_sc) or None if the arguments don't make sense."""
    flags = [a for a in args if a.startswith("--")]
    links = [a for a in args if not a.startswith("--")]
    if len(links) != 1 or any(f != "--no-sc" for f in flags):
        return None
    return links[0], "--no-sc" in flags


def spotify_playlist_name(config, playlist_id):
    try:
        return get_spotify(config).playlist(playlist_id, fields="name")["name"]
    except Exception as e:
        print(red(f"ERROR: could not open Spotify playlist: {e}"))
        print(red("  Only your own, followed, or public playlists can be read."))
        sys.exit(1)


def soundcloud_playlist_name(url):
    opts = {**YTDLP_QUIET, **cookie_opts(), "extract_flat": True}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(url, download=False).get("title") or ""
    except Exception as e:
        print(red(f"ERROR: could not open SoundCloud playlist: {explain_error(e)[0]}"))
        sys.exit(1)


def main():
    parsed = parse_args(sys.argv[1:])
    if not parsed:
        print("Usage: crate grab <link> [--no-sc]   (Spotify/SoundCloud playlist or track, YouTube video)")
        sys.exit(1)
    raw_link, no_sc = parsed

    link = parse_link(raw_link)
    if not link:
        print(red("ERROR: not a Spotify/SoundCloud playlist or track, or a YouTube video link."))
        sys.exit(1)
    kind, ref, shape = link
    if shape == "unknown":
        try:
            link = resolve_short_link(ref)
        except Exception as e:
            print(red(f"ERROR: couldn't read that link: {explain_error(e)[0]}"))
            sys.exit(1)
        if not link or link[2] == "unknown":
            print(red("ERROR: that short link doesn't lead to a playlist or a track."))
            sys.exit(1)
        kind, ref, shape = link
    if kind == "spotify" and not SETTINGS.has_spotify_keys:
        print(red("ERROR: Spotify links need your Spotify app keys (Client ID and Secret). Add them with: crate init"))
        sys.exit(1)
    if shape == "track":
        grab_track(kind, ref, no_sc)
        return

    config = load_config()
    if kind == "spotify":
        playlist_name = spotify_playlist_name(config, ref)
    else:
        playlist_name = soundcloud_playlist_name(ref)

    out_dir = playlist_dir(kind, playlist_name)
    if not out_dir:
        print(red(f"ERROR: can't use playlist name {playlist_name!r} as a folder. Rename the playlist and retry."))
        sys.exit(1)

    archive_file = os.path.join(out_dir, ARCHIVE_NAME)
    failed_file = os.path.join(out_dir, FAILED_NAME)
    os.makedirs(out_dir, exist_ok=True)
    print(f"Playlist: {playlist_name}")
    print(f"Folder:   {out_dir}\n")

    print("Fetching tracks...")
    if kind == "spotify":
        tracks = fetch_spotify_tracks(config, ref)
    else:
        tracks = fetch_soundcloud_tracks(ref)
    # Same track listed twice in a playlist → download once
    unique = {}
    for item in tracks:
        unique.setdefault(item.key, item)
    tracks = list(unique.values())
    print(f"  {len(tracks)} tracks found")
    if not tracks:
        print("Nothing to download.")
        return

    archive = load_archive(archive_file)
    new_tracks = [t for t in tracks if t.key not in archive]
    skipped_count = len(tracks) - len(new_tracks)
    print(f"  {skipped_count} already downloaded, {len(new_tracks)} to download"
          f"{' (SoundCloud skipped)' if no_sc else ''}\n")

    downloaded_count, sc_count, yt_count, failed_count, guessed = download_all(
        new_tracks, out_dir, archive_file, failed_file, use_soundcloud=not no_sc)

    print(f"\nDone. {downloaded_count} downloaded ({sc_count} from SC, {yt_count} from YT), "
          f"{skipped_count} skipped, {failed_count} failed.")
    if failed_count:
        print(f"See {failed_file}")
    if guessed:
        print("\n" + guesses.report(guessed))


if __name__ == "__main__":
    main()
