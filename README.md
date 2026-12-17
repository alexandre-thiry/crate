# Crate

Sync your Spotify and SoundCloud playlists into a folder of DJ-ready files: the best quality
available, named `Track Name - Artist`, tagged, with square cover art, ready to import into
rekordbox. Then let crate suggest which genre folder each new track belongs in, and approve
the suggestions in a Google Sheet or a text file. Also downloads single tracks or any playlist
from a link.

## Commands

| Command | What it does |
|---|---|
| `crate init` | Set up or change crate: music folder, playlists, logins, sorting |
| `crate sync` | Download new tracks from your Spotify and/or SoundCloud playlist into your staging folder |
| `crate grab <link>` | One track (SoundCloud, Spotify, YouTube) → staging, or a whole playlist → `Downloaded Playlists/<name>/`. `--no-sc` skips SoundCloud |
| `crate sort` | Suggest a folder for every new staged track (genre with Claude, or energy) → your review list |
| `crate sort apply` | File the rows you ticked |
| `crate sort energy` / `crate sort genre` | Use that sort mode just this once (add `apply` to file) |
| `crate fixname` | Swap or set names crate had to guess |
| `crate rename` | Rename hand-added files to `Track Name - Artist` from their tags (`--apply` to do it) |
| `crate run` | yt-dlp check → sync → sort suggestions (also what plain `crate` does) |
| `crate update` | Update yt-dlp (smoke-tested, with rollback) and the other dependencies |
| `crate help` | Full reference: how downloads and sorting work, troubleshooting |

## How it works

- **Search order:** SoundCloud (exact, then fuzzy) → YouTube Music → YouTube. Every result is
  checked for title and length (±4s), so covers, music videos, live versions and previews are rejected.
- **Quality:** with SoundCloud Go+, 256k → 320kbps MP3. When an uploader offers their original file,
  crate keeps it (lossless → WAV). Without Go+, SoundCloud still works at lower quality.
- **Names:** Spotify tracks use Spotify's name. SoundCloud uploads use SoundCloud's artist field,
  else an "Artist - Track" title (order checked against the uploader and Spotify), else the uploader.
  Real guesses are listed at the end of the run. Fix them with `crate fixname`.
- **Cover art:** always square; Spotify's official cover when there is one.
- **Both playlists:** a track in both downloads once. Either one alone works too.
- **Sorting by genre:** your own library decides first (an artist whose tracks are all in one
  genre folder goes there, for free). Claude Code looks the rest up on the web, Beatport
  first, at about 4 cents of Claude usage per track. You tick what you agree with and run
  `crate sort apply`. Only crate itself moves files, never overwriting, and the folder's name
  becomes the genre tag. Your genre folders are whatever folders you tick in `crate init`.
- **Sorting by energy:** peak / warm up / closing from loudness, brightness and percussion. No Claude needed.
- **Safe to rerun:** `archive.txt` remembers what's downloaded; `failed.txt` lists what couldn't be found.

## Setup

You need macOS or Linux, Python 3.10+, and [ffmpeg](https://ffmpeg.org/download.html)
(`brew install ffmpeg`). Optional: a free [Spotify developer app](https://developer.spotify.com/dashboard)
for Spotify playlists, SoundCloud Go+ for the best SoundCloud quality, and
[Claude Code](https://code.claude.com) for genre sorting.

```bash
git clone https://github.com/alexandre-thiry/crate.git && cd crate
python3 init.py
```

`init.py` creates crate's own Python environment, then asks a few questions with arrow-key
menus: your music folder, your playlists and app keys, whether you use Claude Code, how to sort,
which folders are genres (a tree you tick), and Google Sheet or text file for reviewing. It
can add the `crate` command to your terminal for you. Run `crate init` any time to change an answer.

- **Spotify app:** create one, add `http://127.0.0.1:8888/callback` as a Redirect URI, and paste
  its Client ID and Secret into the setup. The first sync opens a browser once to log in.
- **SoundCloud Go+ cookies (optional):** logged in to soundcloud.com in Chrome, export its cookies with
  [Get cookies.txt Locally](https://chromewebstore.google.com/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc)
  to `soundcloud.cookies` in the crate folder.
- **Google Sheet (optional):** connect Google in Claude (Settings → Connectors) before choosing it.

Your answers are saved in `.env` in the crate folder, readable only by you and never shared through git.

## Typical use

- `crate sync` → new tracks land in staging → `crate sort` → tick the suggestions you agree
  with → `crate sort apply` → import into rekordbox.
- `crate grab <track link>` instead of downloader websites. Your Go+ login gets the better file.
- Downloads failing with 403/404? `crate update`.

## License

MIT, see [LICENSE](LICENSE). Only use crate for music you're allowed to download: downloading from
YouTube or SoundCloud may go against their terms, and artists deserve to be paid, so buy the
tracks you play out. Not affiliated with Spotify, SoundCloud, YouTube or Anthropic.
