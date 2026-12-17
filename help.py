#!/usr/bin/env python3
"""
Crate — help.py
Prints a quick reference: overview first, details after.

Usage:
  crate help
"""

HELP = """
CRATE — quick reference
=======================

COMMANDS
  crate run        full pipeline: yt-dlp check → sync → analyze → sort preview → apply? [y/n]
  crate sync       download new tracks from Spotify + SoundCloud → ~/Desktop/Music/_staging/
  crate grab <link> [--no-sc]   download from a link:
                       playlist (Spotify/SoundCloud) →
                       ~/Desktop/Music/Downloaded Playlists/<Spotify|SoundCloud>/<Playlist Name>/
                       (same search order as sync; re-run the link to fetch only new tracks)
                       Each folder keeps a hidden .crate-archive.txt — move the MP3s
                       anywhere, but leave that file or the playlist re-downloads.
                       single track (SoundCloud/Spotify track, YouTube video) → _staging/
                       SoundCloud links download that exact upload with Go+ (the uploader's
                       original WAV/MP3 when offered, else 256k); Spotify tracks are searched
                       like sync. Logged in archive.txt so sync won't fetch it again.
                       --no-sc skips SoundCloud (best for mainstream playlists)
  crate analyze    score every track in _staging/ for energy (0–100) → analysis.csv
  crate sort       preview where each track goes → writes sort_overrides.txt
  crate sort --apply   move tracks into house/peak, house/warm up, house/closing
  crate rename     fix filenames to "Track Name - Artist" from ID3 tags (--apply to rename)
  crate fixname    swap or set names that sync/grab had to guess (crate fixname show)
  crate update     check PyPI for newer yt-dlp + other dependencies
  crate help       this page

TYPICAL WORKFLOW
  House (your Spotify + SoundCloud master playlists):
    1. crate sync              → new tracks land in _staging/
    2. sort them by hand into your House genre folders, import into rekordbox
  Any other playlist:
    crate grab <link> --no-sc  → Downloaded Playlists/Spotify/<name>/, move into
                                 your folders, import into rekordbox
  One track (instead of dlmp3):
    crate grab <track link>    → _staging/, best quality your Go+ login gets

  Energy sort (crate run / crate sort --apply) still moves tracks into
  house/peak, house/warm up, house/closing — answer n at "Apply sort?" if your
  House folder is organised by genre.


─────────────────────────────────────────────────────────────────────────────
SYNC — how downloads work
─────────────────────────────────────────────────────────────────────────────
  Fetches both playlists, dedupes them (SoundCloud version wins on a ≥90% match),
  skips anything in archive.txt, then tries each new track in this order,
  stopping at the first success:

    1. exact SoundCloud search    scsearch1:"Artist - Title"   (with Go+ cookies)
    2. fuzzy SoundCloud search    scsearch1:Artist - Title
    3. YouTube Music songs        official album audio, top 5
    4. YouTube video search       ytsearch5:Artist - Title, top 5

  Each result must pass all of these before downloading:
    - song title match ≥ 80%  (artist ignored → other songs by the artist are rejected)
    - length within ±4s of Spotify/SoundCloud  (rejects music videos, live, clips)
    - artist + title match ≥ 60%  (≥ 85% if the expected length is unknown)
  Covers, tributes and altered versions (8D, slowed, sped up, karaoke, nightcore,
  instrumental) are always rejected, unless that's the version you asked for.
  Music videos (official video / video oficial / clip officiel / VEVO channels) are
  always rejected — lyric videos and official audio are fine.
  If nothing passes, one more try allows ±10s for clean results (no video/live).
  Rejected results are printed in grey with the reason; ✓ and "saved" are green.
  Red means a real problem: a track that failed, or a search/download error
  (with the fix when crate knows it, e.g. "try crate update").
  Official audio is preferred over lyric videos.
  The downloaded file's length is re-checked; if off, it's deleted.
  The comment tag records the source URL and original quality.

  Output: "Track Name - Artist.mp3" (320kbps), tagged, with square cover art
  (Spotify's official album cover when the track comes from Spotify, else the source's).
  When the uploader offers their original file on SoundCloud (Go+ "Original" download),
  crate keeps it: lossless → .wav, an original MP3 untouched. rekordbox reads WAV title/artist
  but shows no cover for WAVs.

  Names
    Spotify tracks: Spotify's artist + title. SoundCloud tracks: SoundCloud's artist field,
    else "Artist - Track" in the title (order checked against the uploader and Spotify),
    else the uploader. If the order is a pure guess the track is marked "(name guessed)" and
    listed at the end of the run — swap it with crate fixname.

  Quality
    Real quality depends on the source.
    - SoundCloud gives you whatever the uploader uploaded — often a 128–160kbps
      file, even with Go+.
    - YouTube audio is usually full-range (~20kHz) and often as good or better.
    - For tracks you'll play out on a big system, buy the lossless file
      (Beatport, Bandcamp, Traxsource).

  DRM-protected tracks
    Many label releases on SoundCloud are DRM protected and can't be downloaded
    ("locked on SoundCloud (DRM)", in grey). Sync skips the second SoundCloud search
    and gets the track from YouTube.
    Other options: buy the track, or stream it in rekordbox via SoundCloud Go+.

  Rate limiting (HTTP 429)
    SoundCloud throttles bulk requests. Sync waits 3s between tracks, 10s after
    any 429, and retries each search after 10s → 30s → 60s before falling back
    to YouTube. If every SC search is getting 429s:
      → stop the run (Ctrl+C), connect to a VPN (new IP), and rerun
      → or wait 30–60 minutes
    Back-to-back runs are what usually trigger it.

  Tracking files (project root)
    archive.txt   tracks downloaded — skipped on future runs
    failed.txt    tracks that failed all 4 strategies + reason (retried every run)
    sources.txt   where each track came from (SC or YT)
    sc_cache.json SoundCloud tracks already looked up (title, uploader, length),
                  so sync only looks up tracks newly added to the playlist.
                  Safe to delete — the next run looks everything up again.

  Failed tracks are never archived, so they're retried automatically next run.
  To force a re-download, delete the MP3 and remove its line from archive.txt.


─────────────────────────────────────────────────────────────────────────────
ANALYZE — energy score
─────────────────────────────────────────────────────────────────────────────
  energy = 0.4 × loudness (RMS) + 0.3 × brightness (spectral centroid)
         + 0.3 × percussiveness (HPSS)

  Each part is normalized against the whole library, so scores are RELATIVE —
  existing scores shift a little when new tracks are added. That's expected.
  analysis.csv is also the cache: only new tracks get analyzed.
  Slow: ~15–30 min for 300+ tracks. Keep the lid open:
    caffeinate -i venv/bin/python analyze.py


─────────────────────────────────────────────────────────────────────────────
SORT — into house folders
─────────────────────────────────────────────────────────────────────────────
  peak      energy ≥ 70
  warm up   energy 59–69
  closing   energy < 59

  crate sort           preview + write sort_overrides.txt ("file.mp3 → peak")
  (edit the file)      change any line to peak / warm up / closing
  crate sort --apply   move files, then delete sort_overrides.txt

  Thresholds live at the top of sort.py. A new preview overwrites
  sort_overrides.txt — apply your edits before running another sort.


─────────────────────────────────────────────────────────────────────────────
FIXNAME — guessed names
─────────────────────────────────────────────────────────────────────────────
  When a SoundCloud/YouTube title gives no clue whether it's "Artist - Track" or
  "Track - Artist", crate assumes "Artist - Track" and lists the track at the end of
  the run with a number. Numbers stay the same until you deal with them.

  crate fixname show                 list guesses not dealt with yet
  crate fixname 4                    swap title and artist of #4
  crate fixname 4 "Track - Artist"   set exactly that name on #4
  crate fixname a                    swap all listed guesses
  crate fixname ok 4  /  ok a        name is right: remove #4 / all from the list
  crate fixname <file> ["Track - Artist"]   any file (drag it into the terminal)

  Renames the file and fixes its title/artist tags together; never overwrites a file.
  Moved it into a House folder already? It's found by name. Fix before importing into
  rekordbox — otherwise Auto Relocate + Reload Tag.


─────────────────────────────────────────────────────────────────────────────
RENAME — fix filenames
─────────────────────────────────────────────────────────────────────────────
  For tracks you added by hand. Reads ID3 tags and renames to
  "Track Name - Artist.ext". Dry run by default; crate rename --apply to do it.
  Only looks in ~/Desktop/Music/house/ — not Classics or Downloaded Playlists.


─────────────────────────────────────────────────────────────────────────────
UPDATE — keep yt-dlp working
─────────────────────────────────────────────────────────────────────────────
  YouTube and SoundCloud change often; an old yt-dlp breaks downloads.
  crate update:
    - yt-dlp: upgraded automatically, then smoke tested (1 SC search +
      1 YouTube download). If the test fails you're asked whether to roll back.
    - other packages: asks before each upgrade (librosa may shift energy scores)
    - rewrites requirements.txt to match
  crate run also checks yt-dlp first and offers to update it.


─────────────────────────────────────────────────────────────────────────────
TROUBLESHOOTING
─────────────────────────────────────────────────────────────────────────────
  YouTube "HTTP Error 403: Forbidden"       → crate update
  SoundCloud "HTTP Error 404" on searches   → crate update
  Spotify "invalid_grant" / token expired   → normal every 6 months; crate opens
                                              the browser — click Agree. If it
                                              still fails: rm .cache in crate/
  "429 Too Many Requests" / "rate limited"  → VPN or wait 30–60 min, rerun
  "locked on SoundCloud (DRM)"              → normal, crate gets it from YouTube
  .webp / .jpg / .part files in _staging/   → leftovers from failed downloads;
                                              delete them and rerun crate sync
  SC download sounds dull / low quality     → uploader's file was low bitrate;
                                              buy the track if it matters
  Track in failed.txt                       → check the reason; retried each run
  Stopping a run                            → Ctrl+C (safe — nothing half-archived)
  SC cookies expired / Go+ not working      → re-export soundcloud.cookies from
                                              the browser (Get cookies.txt Locally)
"""


if __name__ == "__main__":
    print(HELP)
