# Crate

Automatically sync and download your Spotify and SoundCloud playlists — or single tracks from a link — as high-quality MP3s (or the uploader's original WAV when SoundCloud offers it), named, tagged and ready to import into rekordbox. Includes energy analysis, playlist sorting, file renaming, name fixing, dependency updates, and a built-in quick reference.

---

## What It Does

Crate is nine tools in one:

**`sync.py` — Download your music**
Pulls your master playlists from Spotify and SoundCloud, merges them into one deduplicated list, and downloads every track you don't already have — in the best quality available. Files land in a staging folder, named and tagged correctly, ready for rekordbox.

**`grab.py` — Download any playlist or track**
Give it a Spotify or SoundCloud playlist link and it downloads every track into `~/Desktop/Music/Downloaded Playlists/<Spotify|SoundCloud>/<Playlist Name>/`, using the same SoundCloud → YouTube search as sync. Re-running the same link only downloads tracks added since last time. Give it a single track (SoundCloud or Spotify track, YouTube video) and it lands in your staging folder — SoundCloud links are downloaded exactly, with your Go+ login, so you get the best file that exists.

**`analyze.py` — Score your tracks by energy**
Scans your staging folder and gives every track a composite energy score (0–100) based on three audio characteristics: loudness, brightness, and how percussive it sounds. Already-analyzed tracks are cached so only new tracks are processed on subsequent runs.

**`sort.py` — Sort into playlists**
Reads the energy scores and automatically moves tracks from staging into `peak`, `warm up`, and `closing` folders based on configurable thresholds.

**`fixname.py` — Fix guessed names**
When a SoundCloud title doesn't say whether it's "Artist - Track" or "Track - Artist", Crate takes its best guess and lists the track at the end of the run. `crate fixname` swaps or sets those names — file name and tags together.

**`rename.py` — Fix file naming**
Renames any audio file to the correct `Track Name - Artist.ext` convention by reading its ID3 tags. Useful for tracks added manually outside the pipeline. Dry-run by default.

**`run.py` — Run everything at once**
Runs the full pipeline in one command: sync → analyze → sort. Checks first whether yt-dlp is out of date and offers to update it. Pauses before moving files so you can review and edit the sort assignments first.

**`update.py` — Keep dependencies current**
Checks every package in `requirements.txt` against PyPI. yt-dlp is upgraded automatically (an outdated yt-dlp is the most common cause of download failures) and smoke-tested, with a rollback prompt if the test fails. Other packages are upgraded only if you say yes.

**`help.py` — Quick reference**
Prints an overview of every command followed by details: download fallback order, quality, DRM, rate limiting, and troubleshooting.

---

## Requirements

- Python 3.x
- [ffmpeg](https://ffmpeg.org/download.html) installed and available in your PATH
- A [Spotify Developer App](https://developer.spotify.com/dashboard) (free)
- A SoundCloud Go+ subscription (for high-quality downloads)
- Your SoundCloud session cookies exported to a file

---

## Installation

**1. Clone the repo**
```bash
git clone https://github.com/alexandre-thiry/crate.git
cd crate
```

**2. Create and activate a virtual environment**
```bash
python3 -m venv venv
source venv/bin/activate
```

**3. Install dependencies**
```bash
pip install -r requirements.txt
```

**4. Create your `.env` file**

Create a file named `.env` in the project root:
```
SPOTIFY_CLIENT_ID=your_client_id_here
SPOTIFY_CLIENT_SECRET=your_client_secret_here
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback
SPOTIFY_PLAYLIST_ID=your_playlist_id_here
SOUNDCLOUD_PLAYLIST_URL=https://soundcloud.com/yourprofile/sets/your-playlist
```

**5. Export your SoundCloud cookies**

You need to be logged in to SoundCloud Go+ in your browser, then export your cookies to a file named `soundcloud.cookies` in the project root. The recommended way is the [Get cookies.txt Locally](https://chromewebstore.google.com/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc) Chrome extension — export for `soundcloud.com` in Netscape format.

**6. Create your output folders**
```bash
mkdir -p ~/Desktop/Music/_staging
mkdir -p ~/Desktop/Music/Unsorted
mkdir -p ~/Desktop/Music/house/peak
mkdir -p ~/Desktop/Music/house/"warm up"
mkdir -p ~/Desktop/Music/house/closing
```

---

## Spotify Setup

1. Go to [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard)
2. Create a new app
3. Add `http://127.0.0.1:8888/callback` as a Redirect URI in the app settings
4. Copy your Client ID and Client Secret into `.env`
5. Find your playlist ID: open the playlist in Spotify, click Share → Copy link. The ID is the string after `/playlist/` and before `?`

On first run, a browser window will open asking you to authorize the app. After that, credentials are cached automatically.

---

## Syncing Your Music

```bash
source venv/bin/activate
python3 sync.py
```

Run this whenever you want to sync new tracks. Already-downloaded tracks are skipped automatically — it's safe to run as many times as you want.

**Example output:**
```
Fetching Spotify tracks...
  312 tracks found
Fetching SoundCloud tracks...
  248 tracks found
Merging and deduplicating...
  423 unique tracks total
  398 already in archive, 25 to download

[1/25] Fisher - Crowd Control
  → exact SC... ✓
[2/25] Prospa - Don't Stop
  → exact SC... ✓
[3/25] Riordan - Strong Rhyme
  → exact SC... ✗
  → fuzzy SC... ✓
...

Done. 24 downloaded (21 from SC, 3 from YT), 398 skipped, 1 failed.
```

### How downloads work

For every track, Crate tries four strategies in order and stops at the first success:

1. **Exact search on SoundCloud** — best quality (256kbps AAC via SC Go+, encoded to 320kbps MP3 — or the uploader's original file when they allow downloads)
2. **Fuzzy search on SoundCloud** — if the exact title isn't found
3. **YouTube Music songs** — official album audio, checked one result at a time (top 5)
4. **YouTube video search** — last resort, top 5 results

Before accepting any result, Crate verifies it actually matches the track you asked for — see [Verification](#how-verification-works) below.

### Output files

| File | What's in it |
|------|-------------|
| `~/Desktop/Music/_staging/` | Downloaded tracks, named `Track Name - Artist.mp3` (or `.wav` for originals) |
| `archive.txt` | Every successfully downloaded track (used to skip on next run) |
| `sources.txt` | Where each track came from (SC or YT) |
| `failed.txt` | Tracks that couldn't be found — `Artist - Title — reason` |
| `guesses.txt` | Tracks whose name order was guessed, until you fix them (see [Fixing Guessed Names](#fixing-guessed-names)) |

**File naming:** `Track Name - Artist.mp3`
Example: `Crowd Control - Fisher.mp3`

**Where the name comes from:**
- **Spotify tracks** — Spotify's artist and title, always clean.
- **SoundCloud tracks** — the account that uploaded a track is often a label or a reposter, so Crate uses, in order: SoundCloud's own artist field (when it names someone other than the uploader) → an "Artist - Track" title, with the order checked against the uploader's name, edit/remix credits in brackets, and Spotify → the uploader. Tracks that also sit in your Spotify playlist take Spotify's name.
- **Tracks found on YouTube Music** — the official artist credit.

Benchmarked on 155 SoundCloud tracks from a real library: no swapped names. When the order really can't be told, the track is marked `(name guessed)` and listed at the end of the run.

**Original files:** when a SoundCloud uploader allows downloads, Crate keeps their original file instead of re-encoding: a lossless original is saved as WAV, an original MP3 is kept untouched. Everything else becomes a 320kbps MP3.

**Tags written:** Title and Artist — readable by rekordbox on import. Cover art is embedded automatically. WAVs also get Title and Artist in the WAV "INFO" section, which is the part rekordbox reads (rekordbox doesn't show cover art for WAVs).

---

## Grabbing Any Playlist or Track

```bash
venv/bin/python grab.py <link>
```

### A single track

```bash
venv/bin/python grab.py https://soundcloud.com/artist/track
```

Works with SoundCloud tracks (including private `…/s-…` links and `on.soundcloud.com` short links), Spotify tracks and YouTube videos. The track lands in `~/Desktop/Music/_staging/` and is logged in `archive.txt`, so a later sync won't download it again.

- **SoundCloud / YouTube links** download exactly that upload. With your Go+ login that means the uploader's original file when they offer it, otherwise the 256k stream — better than downloader sites, which only get the free 160k stream.
- **Spotify tracks** (and SoundCloud tracks that can't be downloaded because of DRM) are searched SoundCloud → YouTube, like sync.
- Running the same link again says `already there` instead of downloading twice.

### A playlist

Downloads a playlist that isn't your master playlist (a friend's, a genre outside house, etc.) into `~/Desktop/Music/Downloaded Playlists/<Spotify|SoundCloud>/<Playlist Name>/`. Same search order, verification, 320kbps MP3s, naming and tags as sync. Each folder keeps its own hidden `.crate-archive.txt`, so re-running the link only fetches new tracks, and a `failed.txt` for tracks that couldn't be found. These tracks don't touch `archive.txt` and don't go through analyze or sort.

Add `--no-sc` to skip SoundCloud and go straight to YouTube Music / YouTube — best for mainstream playlists, where official releases are DRM-blocked on SoundCloud and what's left is mostly re-uploads.

You can drag the downloaded MP3s anywhere — just leave the hidden `.crate-archive.txt` in place, or the next run re-downloads the whole playlist.

Spotify can only read your own playlists, ones you follow, and public ones.

---

## Analyzing Track Energy

Once your tracks are in `_staging/`, you can score them all by energy:

```bash
source venv/bin/activate
python3 analyze.py
```

This scans every MP3 in `_staging/`, analyzes each one, and writes `analysis.csv` to the project root. The CSV is sorted by energy score descending — highest energy tracks at the top.

**Example output:**
```
Analyzing 368 tracks in /Users/you/Desktop/Music/_staging/

[1/368] Crowd Control - Fisher.mp3
[2/368] Don't Stop - Prospa.mp3
...

Done. Results written to /Users/you/Desktop/Programming/Projects/crate/analysis.csv
```

### What the energy score measures

Each track gets a score from 0 to 100 based on three things:

| Component | Weight | What it captures |
|-----------|--------|-----------------|
| RMS loudness | 40% | How loud the track is on average — louder = more energy |
| Spectral brightness | 30% | How bright or dark the sound is — bright, cutting tracks score higher than deep, warm ones |
| Percussive content | 30% | How much of the track is drums/percussion vs. pads and chords — more percussion = more energy |

All three are computed locally using [librosa](https://librosa.org/) — no internet connection required, no API calls. Analysis on a full library of 300+ tracks takes roughly 15–30 minutes depending on your machine.

**Important:** scores are relative to the batch you analyze. The loudest/most energetic track in your set anchors at the top and everything else is ranked below it. To compare tracks across different folders, run them all together in one batch.

### Using the CSV

Open `analysis.csv` in Excel, Numbers, or any spreadsheet app. You'll see two columns: filename and energy score. Use it as a starting point to sort tracks into playlists — the scores give you a data-driven first pass, but trust your ears for the final call.

Default thresholds (configurable at the top of `sort.py`):

| Playlist | Energy range |
|----------|-------------|
| Peak | 70+ |
| Warm up | 59–69 |
| Closing | below 59 |

---

## How Verification Works

Crate doesn't blindly download the first search result. Before accepting any result, it checks whether it actually matches the track you asked for.

**A result must pass all of these:**

1. **Song title match ≥ 80%** — comparing only the song title, not the artist, so another song by the same artist is rejected. Noise like `(Extended Mix)`, `feat. Someone`, and collab notation (`x ArtistName`) is stripped before comparing.

2. **Length within ±4 seconds** of the Spotify/SoundCloud length. This is what rejects music videos (intros, skits, different endings), live versions, and short clips or previews.

3. **Artist + title match ≥ 60%** (or ≥ 85% if the expected length is unknown).

**Covers, tributes and altered versions are always rejected** — titles marked tribute, cover, "originally by", "in the style of", "(By Artist)", karaoke, 8D, slowed, sped up, nightcore or instrumental — unless the track you asked for is that version (e.g. a "Sped Up" track in your playlist).

**Music videos are always rejected** — titles marked official video, music video, video oficial, clip officiel or "(Video)", and any VEVO channel — even at the right length, because videos often add intros, outros or sound effects. Lyric videos and "(Official Audio)" uploads are fine.

**Second try:** if nothing passes, Crate tries the results it already found once more with a ±10s length limit, accepting only clean results (no official video / live / visualizer / remix markers). This catches real tracks that are a few seconds off on YouTube without letting music videos back in.

When several results pass, Crate prefers official audio (YouTube Music, "Artist - Topic" channels, "(Audio)") over lyric videos, and avoids titles marked official/music video, live, visualizer or remix. Every rejected result is printed with the reason. After downloading, the file's real length is checked again — if it's off, the file is deleted and the next result is tried.

**Cover art** is always square so it renders in rekordbox. Tracks from a Spotify playlist get Spotify's official album cover (640×640); compilations keep the source's artwork instead, since a compilation cover isn't the song's own. Everything else gets the YouTube/SoundCloud artwork cropped to a square.

Each MP3's comment tag records where it came from and the original quality, e.g. `https://www.youtube.com/watch?v=… | opus 133kbps`.

---

## How Deduplication Works

Both Spotify and SoundCloud playlists are fetched separately. Before downloading, they are merged:

- SoundCloud tracks form the base list (preferred — Go+ quality)
- Each Spotify track is compared against the merged list using fuzzy matching
- If similarity ≥ 90%, it's treated as the same track and skipped
- If no match found, it's added to the download list

This means if you have a track in both playlists, Crate downloads the SoundCloud version — but names and tags it with Spotify's clean artist, title and cover.

---

## SoundCloud Rate Limiting

SoundCloud throttles bulk requests. Crate handles this automatically:

- **3 second delay** between each track download by default
- **Adaptive delay** — if SoundCloud returns a rate limit error at any point, the delay automatically increases to 10 seconds for all remaining tracks
- **Automatic retry** — on a rate limit error, Crate waits 10s, then 30s, then 60s before giving up on SoundCloud and falling back to YouTube

If you're consistently seeing many YouTube fallbacks on long runs, increase `TRACK_DELAY` at the top of `sync.py`. If every SoundCloud search is being rate limited (usually after back-to-back runs), stop the run, connect to a VPN to get a new IP, and rerun — or wait 30–60 minutes.

---

## Configuration

All tunable settings are at the top of `sync.py`:

```python
# Matching
DEDUP_THRESHOLD    = 90   # % similarity to treat two tracks as duplicates
TITLE_THRESHOLD    = 80   # min song-title match (artist ignored) — rejects other songs by the same artist
DURATION_THRESHOLD = 60   # min artist + title match when the length matches
VERIFY_THRESHOLD   = 85   # min artist + title match when the expected length is unknown
DURATION_TOLERANCE = 4    # seconds — candidates further than this from the expected length are rejected
RELAXED_TOLERANCE  = 10   # seconds — second try when nothing passes, clean results only
SEARCH_RESULTS     = 5    # candidates checked per YouTube search

# Rate limiting
TRACK_DELAY           = 3    # seconds between tracks (normal)
TRACK_DELAY_AFTER_429 = 10   # seconds between tracks after a rate limit is hit
SC_RETRY_WAITS        = [10, 30, 60]  # backoff sequence on rate limit errors
```

---

## Fixing Guessed Names

At the end of a sync or grab, any guessed names are listed with a number and the commands to fix them:

```
1 name was guessed from the track's title — if one is backwards, fix it:
  [4] ANOTR X 54 Ultra vs Peggy Gou (DJ Pops Mashup) - Talk To You x NaNaNa

  crate fixname show                 list guesses not dealt with yet
  crate fixname 4                    swap title and artist of #4
  crate fixname 4 "Track - Artist"   set exactly that name on #4
  crate fixname a                    swap all listed guesses
  crate fixname ok 4  /  ok a        name is right: remove #4 / all from the list
```

Numbers stay the same until you deal with them, across runs. A fix renames the file and rewrites its title/artist tags together; it never touches the audio or your rekordbox comments, and never overwrites another file. If you've already moved the track into one of your folders, it's found by name. You can also fix any MP3/WAV directly: `crate fixname <file> ["Track - Artist"]`.

Fix names before importing into rekordbox — otherwise use Auto Relocate and Reload Tag afterwards.

---

## Fixing File Naming

If you add tracks manually that don't follow the `Track Name - Artist.ext` convention, `rename.py` will fix them using the ID3 tags embedded in each file.

**Preview what would change (no files touched):**
```bash
venv/bin/python rename.py
```

**Apply the renames:**
```bash
venv/bin/python rename.py --apply
```

Tracks downloaded through `sync.py` are always named correctly — this is only needed for manually added files.

---

## Updating Dependencies

```bash
venv/bin/python update.py
```

- **yt-dlp** is upgraded automatically, then smoke-tested with one SoundCloud search and one YouTube download. If the test fails (even after one retry) you're asked whether to roll back.
- **Other packages** are listed with their latest version and upgraded only if you confirm. Upgrading `librosa` may shift energy scores relative to the ones cached in `analysis.csv`.
- `requirements.txt` is rewritten to match what's installed.

`run.py` performs the yt-dlp check automatically before every sync. If you see `HTTP Error 403` from YouTube or `HTTP Error 404` from SoundCloud searches, an outdated yt-dlp is the likely cause.

---

## Quick Reference

```bash
venv/bin/python help.py
```

Prints a one-screen overview of every command, then details and a troubleshooting table.

---

## Project Structure

```
crate/
├── run.py               # Run full pipeline in one command
├── sync.py              # Download script
├── grab.py              # Download any playlist or single track from a link
├── fixname.py           # Swap/set names that sync/grab had to guess
├── naming.py            # Naming rules for SoundCloud/YouTube uploads
├── wavtags.py           # WAV title/artist where rekordbox reads them
├── guesses.py           # The list of guessed names (guesses.txt)
├── analyze.py           # Energy analysis — scores tracks, caches results
├── sort.py              # Sorts tracks into peak / warm up / closing folders
├── rename.py            # Fixes file naming using ID3 tags
├── update.py            # Checks/upgrades dependencies, smoke-tests yt-dlp
├── help.py              # Prints the quick reference
├── requirements.txt     # Python dependencies
├── tests/
│   ├── test_analyze.py  # Unit tests for analyze.py
│   ├── test_fixname.py  # Unit tests for fixname.py + the guess list
│   ├── test_grab.py     # Unit tests for grab.py
│   ├── test_naming.py   # Unit tests for the naming rules
│   ├── test_sync.py     # Unit tests for search-result selection, naming precedence, originals
│   ├── test_update.py   # Unit tests for update.py
│   ├── test_wavtags.py  # Unit tests for WAV INFO tags
│   └── helpers_wav.py   # Tiny WAV files for the tests
├── .env                 # Credentials (never committed)
├── soundcloud.cookies   # SC session cookies (never committed)
├── archive.txt          # Downloaded track log (never committed)
├── failed.txt           # Failed track log (never committed)
├── guesses.txt          # Guessed names not fixed yet (never committed)
├── venv/                # Python virtual environment
└── README.md
```

---

## License

Personal use. Not affiliated with Spotify or SoundCloud.
