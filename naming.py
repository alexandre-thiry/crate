"""
Crate — naming.py
Works out "artist" and "title" for tracks whose metadata is messy: SoundCloud uploads (where the account is
often a label or reposter) and YouTube links. Pure functions; the Spotify lookup is passed in as `exists`.
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import Callable, Optional

from thefuzz import fuzz

Exists = Optional[Callable[[str, str], bool]]

VERSION_WORDS = r"(mix|remix|edit|dub|rework|version|vip|bootleg|instrumental|mashup|flip)"
BRACKETS = re.compile(r"[\(\[][^\(\)\[\]]*[\)\]]")
YT_JUNK = re.compile(r"\s*[\(\[](official( music)? video|official audio|audio|lyrics?( video)?|visuali[sz]er|hd|hq|4k)"
                     r"[\)\]]", re.I)


@dataclass(frozen=True)
class Name:
    artist: str
    title: str
    guessed: bool = False


def _norm(s):
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = re.sub(r"\b(feat|ft|featuring)\b\.?", " ", s)
    return " ".join(re.sub(r"[\W_]+", " ", s).split())


def same_artist(a, b):
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return False
    return fuzz.token_set_ratio(a, b) >= 90 or fuzz.ratio(a.replace(" ", ""), b.replace(" ", "")) >= 90


def same_title(a, b):
    a, b = _norm(BRACKETS.sub("", a or "")), _norm(BRACKETS.sub("", b or ""))
    if not a or not b:
        return False
    return fuzz.token_sort_ratio(a, b) >= 85 or a in b or b in a


def clean_title(title):
    """En/em dashes as separators, no 'PREMIÈRE:' prefix, no free-download junk."""
    s = re.sub(r"\s+[–—]\s+", " - ", title or "")
    s = re.sub(r"^\s*premi[eè]re\s*[:|]\s*", "", s, flags=re.I)
    s = re.sub(r"[\*\[\(]\s*free\s*(download|dl)\s*[\*\]\)]", "", s, flags=re.I)
    return re.sub(r"\s{2,}", " ", s).strip()


def is_version_label(s):
    """'Extended Mix', 'Franky Rizardo Remix', '(Original Mix)' — a version name, not an artist or a title."""
    s = (s or "").strip()
    if " - " in s or len(s.split()) > 5:
        return False
    return re.fullmatch(r"[\(\[]?[^\(\)\[\]]*\b" + VERSION_WORDS + r"[\)\]]?", s, re.I) is not None


def strip_artist(title, artist):
    """Drop the artist from the title: 'Artist - Song', "Artist 'Song'" (Defected style) or 'Song - Artist' → 'Song'."""
    if " - " in title:
        left, right = title.split(" - ", 1)
        if same_artist(left, artist):
            return right
        front, back = title.rsplit(" - ", 1)
        if same_artist(back, artist) and not is_version_label(back):  # keep "- SILVA Extended Mashup"
            return front
    m = re.match(r"^(.+?)\s+['‘’\"“](.+)['’\"”]$", title)
    if m and same_artist(m.group(1), artist):
        return m.group(2)
    return title


def unique_artists(artists):
    """SoundCloud's artist field, comma-split, repeats removed, order kept."""
    seen, out = set(), []
    for entry in artists or []:
        for name in entry.split(", "):
            name = name.strip()
            if name and name.lower() not in seen:
                seen.add(name.lower())
                out.append(name)
    return out


def _safe(exists, artist, title):
    if not exists:
        return False
    try:
        return bool(exists(artist, title))
    except Exception:
        return False


def _bare(s):
    return BRACKETS.sub("", s).strip()


def _credits(part, who):
    """Does a bracket group in `part` credit `who` (e.g. "(Tom Budin x NINETEEN.92 Edit)")?"""
    return any(same_artist(b.strip("()[] "), who) for b in BRACKETS.findall(part))


def _from_dash(title, uploader, field, exists):
    """Name from an 'A - B' title, or None if the title has no usable dash."""
    parts = title.split(" - ")
    if len(parts) < 2 or (len(parts) == 2 and is_version_label(parts[1])):
        return None
    left, rest = parts[0].strip(), " - ".join(parts[1:]).strip()
    last, front = parts[-1].strip(), " - ".join(parts[:-1]).strip()
    if same_artist(_bare(left), uploader) or (field and same_artist(_bare(left), field)):
        return Name(left, rest)
    if same_artist(_bare(last), uploader):
        return Name(last, front)
    # "Song (Uploader Edit) - Artist": the uploader's own edit/remix credit sits on the track side
    in_left, in_last = _credits(left, uploader), _credits(last, uploader)
    if in_left and not in_last:
        return Name(last, front)
    if in_last and not in_left:
        return Name(left, rest)
    fwd, rev = _safe(exists, left, rest), _safe(exists, last, front)
    if fwd and not rev:
        return Name(left, rest)
    if rev and not fwd:
        return Name(last, front)
    return Name(left, rest, guessed=True)


def sc_name(uploader, title, artists, exists: Exists = None):
    """SoundCloud: artist field (if it names someone else) → 'A - B' in the title (order checked) → uploader."""
    t = clean_title(title)
    field = ", ".join(unique_artists(artists))
    if field and not same_artist(field, uploader):
        return Name(field, strip_artist(t, field))
    named = _from_dash(t, uploader, field, exists)
    if named:
        return named
    default = field or uploader
    return Name(default, strip_artist(t, default))


def yt_name(info, exists: Exists = None):
    """YouTube: music credit → 'Artist - Title' in the video title (order checked) → channel."""
    artists, track = info.get("artists") or [], info.get("track")
    if artists and track:
        return Name(" & ".join(artists), track)
    channel = re.sub(r"\s*-\s*Topic$", "", info.get("uploader") or "")
    channel = re.sub(r"VEVO$", "", channel).strip()
    title = YT_JUNK.sub("", clean_title(info.get("title") or "")).strip()
    return _from_dash(title, channel, "", exists) or Name(channel, title)


def swap_parts(artist, title):
    """Swap artist and title; a bracket group ending the old title ('(DJ Pops Mashup)') stays with the title."""
    m = re.match(r"^(.*?)\s*([\(\[][^\(\)\[\]]*[\)\]])$", title)
    if m and m.group(1):
        return m.group(1), f"{artist} {m.group(2)}"
    return title, artist
