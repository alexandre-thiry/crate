# crate

[![tests](https://github.com/alexandre-thiry/crate/actions/workflows/tests.yml/badge.svg)](https://github.com/alexandre-thiry/crate/actions/workflows/tests.yml)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![platform](https://img.shields.io/badge/platform-macOS%20%7C%20Linux-lightgrey)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Turn your Spotify and SoundCloud playlists into a folder of DJ-ready files, then sort them into your genre folders.**

crate downloads every new track from your playlists in the best quality it can find. Each file is named
`Track Name - Artist`, tagged, and given a square cover, ready to import into rekordbox. It can then suggest which of your
genre folders each new track belongs in. You approve the suggestions in a Google Sheet or a text file, and crate files them.

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Commands](#commands)
- [How it works](#how-it-works)
- [Configuration](#configuration)
- [Project structure](#project-structure)
- [Development](#development)
- [Troubleshooting](#troubleshooting)
- [Privacy and costs](#privacy-and-costs)
- [License](#license)

## Features

- **Playlist sync.** Downloads new tracks from a Spotify playlist, a SoundCloud playlist, or both. A track that's on both is downloaded once.
- **Careful matching.** Every search result is checked for song title and length (±4 s), so covers, music videos, live versions and previews are rejected.
- **Best available quality.** SoundCloud Go+ (256k) first, otherwise YouTube Music or YouTube, saved as a 320kbps MP3. When an uploader offers their original file, crate keeps it (lossless is kept as WAV).
- **Clean files.** Each file is named `Track Name - Artist`, with title and artist tags and Spotify's official square cover. Names crate had to guess are listed, and you fix them with `crate fixname`.
- **Download from a link.** `crate grab` takes any track or playlist link from Spotify, SoundCloud or YouTube.
- **Genre sorting with you in control.** Your own library decides the obvious cases for free. Claude Code looks up the rest on the web (Beatport first), and you approve every suggestion before anything moves.
- **Energy sorting.** Tracks are scored peak, warm up or closing from loudness, brightness and percussion. No Claude needed.
- **Guided setup.** `python3 init.py` asks a few questions with arrow-key menus and sets everything up.

## Requirements

| | Needed for |
|---|---|
| macOS or Linux, Python 3.10+, [ffmpeg](https://ffmpeg.org/download.html) | everything (`brew install ffmpeg`) |
| A free [Spotify developer app](https://developer.spotify.com/dashboard) | syncing a Spotify playlist, grabbing Spotify links |
| SoundCloud Go+ (optional) | the best SoundCloud quality and uploaders' original files |
| [Claude Code](https://code.claude.com), logged in or with an Anthropic API key (optional) | genre sorting |
| Google connected in your Claude account (optional) | reviewing suggestions in a Google Sheet |

## Installation

```bash
git clone https://github.com/alexandre-thiry/crate.git
cd crate
python3 init.py
```

`init.py` creates crate's own Python environment, installs its libraries, and then asks you:

1. where your music folder is;
2. which Spotify and/or SoundCloud playlist to sync (each is optional);
3. whether you use Claude Code, and how crate should sort new tracks (by genre, by energy, or not at all);
4. which folders are your genres, by ticking them in a tree (tick a parent folder to include everything inside it);
5. whether to review suggestions in a Google Sheet or a text file;
6. whether to add the `crate` command to your terminal.

Run `crate init` at any time to change an answer.

<details>
<summary><b>Setting up the Spotify app</b></summary>

Create an app at <https://developer.spotify.com/dashboard>, add `http://127.0.0.1:8888/callback` as a Redirect URI,
and paste its Client ID and Client Secret into the setup. The first `crate sync` opens your browser once to log in.
</details>

<details>
<summary><b>SoundCloud Go+ cookies (optional)</b></summary>

While logged in to soundcloud.com in Chrome, export its cookies with
[Get cookies.txt Locally](https://chromewebstore.google.com/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc)
and save them as `soundcloud.cookies` in the crate folder. Without the file, SoundCloud still works, just without Go+ quality.
</details>

## Quick start

```bash
crate sync          # download new tracks into your staging folder
crate sort          # suggest a folder for each new track → your review list
                    # tick the suggestions you agree with (change the folder where you don't)
crate sort apply    # file the ticked tracks into your folders
```

Then import the new tracks into rekordbox. `crate run` does `sync` and `sort` in one go, after checking for a yt-dlp update.

## Commands

| Command | What it does |
|---|---|
| `crate init` | Set up or change crate: music folder, playlists, logins, sorting |
| `crate sync` | Download new tracks from your Spotify and/or SoundCloud playlist into the staging folder |
| `crate grab <link>` | One track (SoundCloud, Spotify, YouTube) → staging, or a whole playlist → `Downloaded Playlists/<name>/`. Add `--no-sc` to skip SoundCloud |
| `crate sort` | Suggest a folder for every new staged track → your review list |
| `crate sort apply` | File the rows you ticked (only those) |
| `crate sort genre` / `crate sort energy` | Use that sort mode just this once (add `apply` to file) |
| `crate fixname` | Swap or set names crate had to guess (`crate fixname show` lists them) |
| `crate rename` | Rename hand-added files to `Track Name - Artist` from their tags (`--apply` to do it) |
| `crate analyze` | Energy score (0–100) for every staged track → `analysis.csv` |
| `crate run` | yt-dlp check → sync → sort suggestions. Plain `crate` does the same |
| `crate update` | Update yt-dlp (smoke-tested, with rollback) and the other dependencies |
| `crate help` | Full reference: how downloads and sorting work, troubleshooting |

## How it works

### Downloading

For each new track, crate tries these sources in order, stopping at the first result that passes every check:

1. SoundCloud, exact search (with your Go+ login)
2. SoundCloud, fuzzy search
3. YouTube Music songs
4. YouTube videos

A result must match the song title (other songs by the same artist are rejected) and be within ±4 seconds of the expected
length. Covers, tributes, slowed or sped-up versions, karaoke and music videos are always rejected. After downloading,
the real length is checked again. `archive.txt` remembers every download, so re-running never downloads anything twice.

### Sorting

```
crate sort  →  review list  →  you tick  →  crate sort apply
```

- **Genre mode:**
  - If all of an artist's tracks in your library are in one genre folder, a new track by them goes there too. This costs nothing.
  - If all their tracks are outside your genre folders, the track is marked "skip".
  - Everything else goes to Claude Code, which looks it up on the web (Beatport first) and only has web access.
  - Your own rules go in `genre_prefs.md`, e.g. "Melodic House & Techno → Melodic-Groovy".
- **Energy mode:** each track is scored and placed in `<music>/Energy/peak`, `warm up` or `closing`.
- **The review list** is a Google Sheet (File | Suggested | Sure | Why | My pick | OK), or `sort_review.txt`:
  ```
  [x] Talking To Myself - Max Dean.mp3  →  House/Tech House   # high · Beatport: Tech House
  [ ] Bad Habits - Ed Sheeran.mp3       →  skip               # high · pop, not house
  ```
- **`crate sort apply`** files only the ticked rows. It moves each file out of staging into the chosen folder, never
  overwriting a file, and sets the folder's name as the genre tag. Unticked rows wait for later, and "skip" rows stay in
  staging for you to file by hand.

## Configuration

`crate init` writes your answers to `.env` in the crate folder. You don't need to edit it by hand.

| Key | Meaning |
|---|---|
| `MUSIC_DIR` | Your music folder (default `~/Desktop/Music`) |
| `STAGING_DIR`, `GRAB_DIR`, `ENERGY_DIR` | Optional overrides. Defaults: `_staging`, `Downloaded Playlists` and `Energy` inside the music folder |
| `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `SPOTIFY_PLAYLIST_ID` | Your Spotify app and playlist |
| `SOUNDCLOUD_PLAYLIST_URL` | Your SoundCloud playlist |
| `SORT_MODE` | `genre`, `energy` or `none` |
| `GENRE_DIRS`, `GENRE_SKIP` | The folders you ticked and left unticked in the setup tree |
| `REVIEW`, `SHEET_ID` | `sheet` or `file`, and the Google Sheet's ID |
| `ANTHROPIC_API_KEY` | Optional: Claude via API credits instead of your Claude plan |

Other files crate keeps in its folder, none of them shared through git:

| File | Purpose |
|---|---|
| `archive.txt`, `sources.txt`, `failed.txt` | Tracks downloaded, where each came from, and what couldn't be found |
| `sc_cache.json` | SoundCloud tracks already looked up, so sync only looks up new ones |
| `guesses.txt` | Names crate had to guess (see `crate fixname`) |
| `sort_review.txt`, `genre_prefs.md` | The text review list and your genre rules for Claude |
| `analysis.csv` | Energy scores (also a cache) |
| `soundcloud.cookies`, `.cache` | Your SoundCloud Go+ login and your Spotify login |

## Project structure

```
crate/
├── init.py              # interactive setup (python3 init.py / crate init)
├── run.py               # crate run: update check → sync → sort
├── sync.py              # crate sync: fetch playlists, search, verify, download, tag
├── grab.py              # crate grab: download a track or playlist from a link
├── sort.py              # crate sort / crate sort apply
├── analyze.py           # energy analysis (energy mode)
├── fixname.py           # crate fixname: fix guessed names
├── rename.py            # crate rename: rename files from their tags
├── update.py            # crate update: dependency updates + yt-dlp smoke test
├── help.py              # crate help: the full reference
│
├── config.py            # settings from .env
├── folders.py           # finds genre folders in any library layout
├── genre.py             # genre suggestions (your history, then Claude)
├── energy.py            # energy suggestions
├── review.py            # the review list (text file)
├── sheet.py             # the review list as a Google Sheet
├── filing.py            # moves ticked tracks and writes their genre tag
├── claude_cli.py        # runs Claude Code with only the tools each step needs
├── naming.py            # file naming rules
├── wavtags.py           # WAV tags that rekordbox reads
├── guesses.py           # the guessed-names list
├── ui.py                # setup menus and the folder tree picker
├── colors.py            # terminal colours
├── spinner.py           # spinner with a timer for slow steps
│
├── requirements.txt         # core libraries
├── requirements-energy.txt  # librosa, only for energy mode
├── tests/                   # pytest suite (fake_claude.py stands in for Claude Code)
└── .github/workflows/       # runs the tests on every push
```

## Development

```bash
venv/bin/python -m pip install pytest
venv/bin/python -m pytest -q
```

Tests run offline. Claude Code is replaced by a stand-in (`tests/fake_claude.py`), and ffmpeg is used to create test
audio. GitHub runs the same suite on every push.

## Troubleshooting

| Problem | Fix |
|---|---|
| Downloads fail with `HTTP Error 403` / `404` | `crate update` (yt-dlp needs updating) |
| `429 Too Many Requests` on SoundCloud | Wait 30–60 minutes or use a VPN |
| "no playlist to sync" / missing Spotify app keys | `crate init` |
| "Claude Code isn't installed" | Install it from [code.claude.com](https://code.claude.com), or choose energy or no sorting in `crate init` |
| "Couldn't read the review sheet" | Log in to Claude Code (`claude`, then `/login`) and check Google is connected, or switch to the text file in `crate init` |
| Tracks show as missing in rekordbox after sorting | They were imported from staging before being filed. Run rekordbox's Auto Relocate right after `crate sort apply` |

More in `crate help`.

## Privacy and costs

- `.env` holds your logins. It's readable only by you, never shared through git, and setup never shows saved links or keys on screen.
- In genre mode, Claude Code gets web search only and never touches your files. Only crate's own code moves files.
- Genre sorting uses your Claude plan, or API credits with an API key: about 4 cents per track Claude looks up.
  Tracks your history decides are free. Each run shows its usage at the end.

## License

MIT. See [LICENSE](LICENSE).

Only use crate for music you're allowed to download. Downloading from YouTube or SoundCloud may go against their terms,
and artists deserve to be paid, so buy the tracks you play out. crate isn't affiliated with Spotify, SoundCloud,
YouTube or Anthropic.
