# Crate

Sync your Spotify and SoundCloud playlists into a folder of DJ-ready files — the best quality
available, named `Track Name - Artist`, tagged, with square cover art, ready to import into
rekordbox. Also downloads single tracks or any playlist from a link.

## Commands

| Command | What it does |
|---|---|
| `crate sync` | Download new tracks from your Spotify + SoundCloud playlists → `~/Desktop/Music/_staging/` |
| `crate grab <link>` | One track (SoundCloud, Spotify, YouTube) → `_staging/`, or a whole playlist → `Downloaded Playlists/<name>/`. `--no-sc` skips SoundCloud |
| `crate fixname` | Swap or set names crate had to guess |
| `crate rename` | Rename hand-added files to `Track Name - Artist` from their tags (`--apply` to do it) |
| `crate analyze` | Energy score (0–100) for every track in `_staging/` → `analysis.csv` |
| `crate sort` | Sort by energy into peak / warm up / closing (`--apply` to move) |
| `crate run` | yt-dlp check → sync → analyze → sort preview (also what plain `crate` does) |
| `crate update` | Update yt-dlp (smoke-tested, with rollback) and the other dependencies |
| `crate help` | Full reference: how downloads work, quality, troubleshooting |

## How it works

- **Search order:** SoundCloud (exact, then fuzzy) → YouTube Music → YouTube. Every result is
  checked for title and length (±4s), so covers, music videos, live versions and previews are rejected.
- **Quality:** SoundCloud Go+ 256k → 320kbps MP3. When an uploader offers their original file,
  crate keeps it (lossless → WAV).
- **Names:** Spotify tracks use Spotify's name. SoundCloud uploads use SoundCloud's artist field,
  else an "Artist - Track" title (order checked against the uploader and Spotify), else the uploader.
  Real guesses are listed at the end of the run — fix them with `crate fixname`.
- **Cover art:** always square; Spotify's official cover when there is one.
- **Both playlists:** a track in both downloads once.
- **Safe to rerun:** `archive.txt` remembers what's downloaded; `failed.txt` lists what couldn't be found.

## Setup

You need macOS or Linux, Python 3, [ffmpeg](https://ffmpeg.org/download.html), a free
[Spotify developer app](https://developer.spotify.com/dashboard), and SoundCloud Go+ (for 256k and originals).

1. **Install**
   ```bash
   git clone https://github.com/alexandre-thiry/crate.git && cd crate
   python3 -m venv venv && venv/bin/pip install -r requirements.txt
   ```
2. **Spotify app:** create an app, add `http://127.0.0.1:8888/callback` as a Redirect URI,
   and copy the Client ID and Secret. The first run opens a browser to log in.
3. **`.env`** in the project folder:
   ```
   SPOTIFY_CLIENT_ID=...
   SPOTIFY_CLIENT_SECRET=...
   SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback
   SPOTIFY_PLAYLIST_ID=...          # the ID after /playlist/ in the share link
   SOUNDCLOUD_PLAYLIST_URL=https://soundcloud.com/you/sets/your-playlist
   ```
4. **SoundCloud cookies:** logged in to Go+ in Chrome, export `soundcloud.com` cookies with
   [Get cookies.txt Locally](https://chromewebstore.google.com/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc)
   to `soundcloud.cookies` in the project folder.
5. **The `crate` command:** add to `~/.zshrc` (with your own path), then open a new terminal:
   ```bash
   crate() {
     local dir="$HOME/path/to/crate"
     "$dir/venv/bin/python" "$dir/${1:-run}.py" "${@:2}"
   }
   ```
6. `mkdir -p ~/Desktop/Music/_staging`

## Typical use

- `crate sync` → new tracks land in `_staging/` → `crate fixname` if any names were guessed →
  move them into your folders → import into rekordbox.
- `crate grab <track link>` instead of downloader websites — your Go+ login gets the better file.
- Downloads failing with 403/404? `crate update`.

## License

Personal use. Not affiliated with Spotify or SoundCloud.
