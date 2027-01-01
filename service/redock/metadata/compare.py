"""How sure Redock is that a recording found online is the owner's song.

Title, artist, length and album all count, and a missing or conflicting one limits the
score, however well the others fit. Only 0.8 and up is worth preselecting.
"""

import re
from dataclasses import dataclass

from redock.matching.text import VERSION_WORDS, artists, base_title, version, words
from redock.metadata.rules import without_soundtrack_suffix
from redock.songs import Song

UNSURE = 0.75
"""The most a match can score with something important missing."""
UNLIKELY = 0.5
"""The most a match can score when something important is different."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Found:
    """One recording on one release. All of its text is untrusted."""

    title: str
    note: str
    """What tells this recording apart, like "live, 2001-09-29: Osaka"."""
    artist: str
    artist_names: tuple[tuple[str, ...], ...]
    """For each credited artist, every name they are known by."""
    length_ms: int
    album: str
    album_artist: str
    kinds: frozenset[str]
    """Lowercase release types, such as "soundtrack", "compilation" or "live"."""
    official: bool
    year: int
    track_number: int
    disc_number: int
    discs: int
    release_id: str
    album_id: str
    """The same for every edition of an album."""


def sounds(text: str) -> str:
    """A key that is the same for common spellings of one Hindi word in Latin letters.

    "Tum Hee Ho" and "Tum Hi Ho", "Zindagi" and "Jindagi", "Dilwale" and "Dil Waale".
    Text in other scripts is only folded: turning Devanagari into Latin letters needs a
    dictionary to know which vowels are silent, and a guess could match the wrong song.
    """
    key = words(text)
    if not key.isascii():
        return key
    for pattern, plain in (
        (r"aa+", "a"),
        (r"ee+|ii+|ie\b", "i"),
        (r"oo+|uu+", "u"),
        (r"ph", "f"),
        (r"([bdgjkt])h", r"\1"),
        (r"w", "v"),
        (r"z", "j"),
        (r"y\b", "i"),
        (r"([^\W\d_])\1+", r"\1"),
        (r"\s", ""),
    ):
        key = re.sub(pattern, plain, key)
    return key


def same_album(a: str, b: str) -> bool:
    return words(without_soundtrack_suffix(a)) == words(without_soundtrack_suffix(b))


def judge(song: Song, found: Found) -> tuple[float, tuple[str, ...]] | None:
    """Confidence from 0 to 1 with the reasons, or None if the title is another song's."""
    reasons: list[str] = []
    limit = 1.0

    ours, theirs = base_title(song.title), base_title(found.title)
    if ours == theirs:
        title = 1.0
        reasons.append("same title")
    elif sounds(ours) == sounds(theirs):
        title = 0.7
        reasons.append("title is spelled slightly differently")
    else:
        return None

    artist, reason = _artist(song, found)
    reasons.append(reason)
    if artist <= 0.5:
        limit = UNSURE if artist else UNLIKELY

    length = 0.0
    if not song.duration_ms or not found.length_ms:
        limit = min(limit, UNSURE)
        reasons.append("length isn't known")
    else:
        apart = abs(song.duration_ms - found.length_ms)
        if apart <= 2000:
            length = 1.0
            reasons.append("same length")
        elif apart <= 4000:
            length = 0.7
            reasons.append("nearly the same length")
        else:
            length = 0.3 if apart <= 8000 else 0.0
            limit = min(limit, UNSURE if length else UNLIKELY)
            reasons.append("different length")

    album = 0.0
    if not song.album or not found.album:
        limit = min(limit, UNSURE)
        reasons.append("no album name to compare")
    elif same_album(song.album, found.album):
        album = 1.0
        reasons.append("album name matches")
    elif sounds(without_soundtrack_suffix(song.album)) == sounds(
        without_soundtrack_suffix(found.album)
    ):
        album = 0.7
        reasons.append("album name is spelled slightly differently")
    else:
        limit = min(limit, UNSURE)
        reasons.append("different album")

    if _other_version(song, found, same=album == 1.0):
        limit = min(limit, UNLIKELY)
        reasons.append("different version")

    score = 0.3 * title + 0.25 * artist + 0.25 * length + 0.2 * album
    return round(min(score, limit), 2), tuple(reasons)


def found_version(found: Found) -> frozenset[str]:
    """Version words in the title, in the note, or implied by the kind of release."""
    note = re.sub(r"[()\[\]]", " ", found.note)
    kinds = found.kinds & {"live", "remix", "demo"}
    return version(found.title) | version(f"x - {note}") | kinds


def _other_version(song: Song, found: Found, *, same: bool) -> bool:
    ours = version(song.title) | version(song.album)
    # "Live at Wembley" and "MTV Unplugged" name a version without brackets.
    album = words(song.album).split()
    if album[:1] == ["live"] or "unplugged" in album:
        ours |= VERSION_WORDS & {"live", *album}
    theirs = found_version(found) | version(found.album)
    if same:
        # On the same live album, a song's own title needn't say "live".
        implied = (found.kinds | version(found.album) | {*album}) & VERSION_WORDS
        return bool((ours ^ theirs) - implied)
    return ours != theirs


def _artist(song: Song, found: Found) -> tuple[float, str]:
    if not song.artist:
        return 0.5, "no artist name to compare"
    ours = artists(song.artist)
    if ours == artists(found.artist):
        return 1.0, "same artist"

    keys = {sounds(name) for name in ours}
    left, matched, exact = set(keys), 0, True
    for names in found.artist_names:
        known = [artists(name) for name in names]
        if hit := next((name for name in known if name and name <= ours), None):
            left -= {sounds(part) for part in hit}
        elif alike := next(
            (k for name in known if name and (k := {sounds(p) for p in name}) <= keys), None
        ):
            left -= alike
            exact = False
        else:
            continue
        matched += 1
    if matched:
        if matched == len(found.artist_names) and not left:
            if exact:
                return 0.9, "same artist, under another name"
            return 0.7, "artist is spelled slightly differently"
        return 0.7, "some of the artists match"

    others = {sounds(n) for n in artists(song.composer) | artists(song.album_artist)}
    if any(sounds(name) in others for names in found.artist_names for name in names):
        return 0.4, "only the composer or album artist matches"
    return 0.0, "different artist"
