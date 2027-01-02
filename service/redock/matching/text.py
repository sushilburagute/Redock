"""Compares song names the way a person would, ignoring accents, case and packaging."""

import re
import unicodedata

_QUOTES = str.maketrans(
    {"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "…": "..."}
)
_BRACKETS = re.compile(r"[(\[]([^()\[\]]*)[)\]]")
_FEATURING = re.compile(r"\b(?:feat|ft|featuring)\b\.?\s.*$", re.I)
_ARTIST_SEPARATORS = re.compile(
    r"\s*(?:;|,|/|&|\bfeat\b\.?|\bft\b\.?|\bfeaturing\b|\sx\s|\band\b)\s*", re.I
)
_WORDS = re.compile(r"[^\w\s]")

# Words that make two songs with one name genuinely different recordings.
VERSION_WORDS = frozenset(
    "live remix mix acoustic remaster remastered instrumental demo karaoke unplugged reprise "
    "lofi slowed reverb cover edit extended unreleased rework session sessions orchestral "
    "mashup flip stripped".split()
)


# What an aside starts with when it says where a song is from, not which song it is.
_PACKAGING = frozenset(
    "feat ft featuring with from original official lyric lyrics audio video prod explicit "
    "clean bonus album single version mono stereo".split()
)


# What an aside or the end of an album's name says when it is another edition of the album.
_EDITIONS = frozenset(
    "deluxe edition expanded bonus anniversary remaster remastered version reissue special "
    "complete extended explicit clean soundtrack ost score single ep mono stereo".split()
)
_EDITION_ENDINGS = frozenset(
    "deluxe edition expanded anniversary remastered reissue special soundtrack ost ep".split()
)


def fold(text: str) -> str:
    """Case, accents, curly quotes and spacing removed. Devanagari vowel signs are kept."""
    decomposed = unicodedata.normalize("NFKD", text.translate(_QUOTES))
    plain = "".join(c for c in decomposed if not "\u0300" <= c <= "\u036f")
    return " ".join(unicodedata.normalize("NFC", plain).casefold().split())


def words(text: str) -> str:
    """`fold`, with punctuation removed too."""
    kept = _WORDS.sub(" ", fold(text).replace("lo-fi", "lofi").replace("'", ""))
    # \w leaves out Devanagari vowel signs, so text in other scripts keeps its punctuation.
    return " ".join(kept.split()) if text.isascii() or _is_latin(text) else fold(text)


def base_title(title: str) -> str:
    """The song's own name, without "(feat. …)", "[Remastered]" or "- From "Film"".

    Anything else in brackets is part of the name: "(Part 2)" isn't "(Part 1)".
    """
    text = _BRACKETS.sub(
        lambda found: " " if _is_packaging(found[1]) else found[0], title.translate(_QUOTES)
    )
    name, *asides = re.split(r"\s-\s", text)
    kept = " ".join([name, *(aside for aside in asides if not _is_packaging(aside))])
    return words(_FEATURING.sub("", kept)) or words(title)


def album_root(album: str) -> str:
    """An album's name without what names an edition: "PRISM (Deluxe)" is "prism".

    "Vol. 2" and "Live" stay, because those are albums of their own.
    """
    text = _BRACKETS.sub(
        lambda found: " " if _is_edition(found[1]) else found[0], album.translate(_QUOTES)
    )
    name, *asides = re.split(r"\s-\s", text)
    kept = words(" ".join([name, *(aside for aside in asides if not _is_edition(aside))]))
    left = kept.split()
    while len(left) > 1 and left[-1] in _EDITION_ENDINGS:
        left.pop()
    return " ".join(left) or words(album) or fold(album)


def _is_edition(aside: str) -> bool:
    return not _EDITIONS.isdisjoint(words(aside).split())


def _is_packaging(aside: str) -> bool:
    found = words(aside).split()
    return bool(found) and (found[0] in _PACKAGING or not VERSION_WORDS.isdisjoint(found))


def version(title: str) -> frozenset[str]:
    """Version words, counted only where a version is named: in brackets or after a dash.

    "Live Forever" is a song name. "Forever (Live)" is a version.
    """
    text = title.translate(_QUOTES)
    asides = [*_BRACKETS.findall(text), *re.split(r"\s-\s", text)[1:]]
    found = {word for aside in asides for word in words(aside).split()} & VERSION_WORDS
    return frozenset("remastered" if word == "remaster" else word for word in found)


def artists(text: str) -> frozenset[str]:
    return frozenset(name for part in _ARTIST_SEPARATORS.split(text) if (name := words(part)))


def _is_latin(text: str) -> bool:
    return all(
        not c.isalpha() or "LATIN" in unicodedata.name(c, "")
        for c in unicodedata.normalize("NFKC", text)
    )
