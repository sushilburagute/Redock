"""Formatting rules that work offline. They tidy what the tags say and never look things up.

Splitting artists is the risky part: "Arijit Singh & Shreya Ghoshal" is two people, and
"Simon & Garfunkel" is one act. Nothing in the text tells them apart for certain, so a name
is only split when:

- it is at a semicolon, which no act uses in its name, or
- it is at a comma, "&" or spaced "/", and every part is either a full name (two words or
  more) or a well-known one-word artist, and no part looks like the rest of a band name
  ("The Machine", "His Comets", "E Street Band").

Otherwise the credit stays as it is. "+", "and", "x", "with" and an unspaced "/" never split.
Acts whose parts do look like full names are listed in `_ACTS`.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

from redock.matching.text import artists, fold, words
from redock.songs import Song


@dataclass(frozen=True, slots=True, kw_only=True)
class Style:
    """How the owner likes tags written."""

    artist_separator: Literal[", ", "; ", " & "] = ", "
    featuring: Literal["title", "artist", "leave"] = "leave"
    """Where "feat. X" belongs."""
    drop_remastered: bool = False
    drop_soundtrack_suffix: bool = False
    """Drop "(Original Motion Picture Soundtrack)" and its variants."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AlbumChoices:
    """Names one album artist could be, for the owner to choose from."""

    composer: str
    """Empty if no song names one."""
    composer_songs: int
    """How many songs name this composer."""
    first_artist: str
    """The artist most songs name first. Empty if no song has an artist."""
    first_artist_songs: int
    songs: int


_ACTS = frozenset(
    "simon & garfunkel|earth, wind & fire|tyler, the creator|hall & oates|"
    "daryl hall & john oates|crosby, stills & nash|crosby, stills, nash & young|"
    "emerson, lake & palmer|peter, paul & mary|blood, sweat & tears|mumford & sons|"
    "kool & the gang|macklemore & ryan lewis|dimitri vegas & like mike|brooks & dunn|"
    "above & beyond|chase & status|sonny & cher|ike & tina turner|"
    "angus & julia stone|iron & wine|belle & sebastian|medeski, martin & wood".split("|")
)
_ONE_WORD = frozenset(
    "pritam kk shaan mika badshah raftaar ikka divine krsna naezy mithoon anirudh papon".split()
)
_BAND_STARTS = frozenset("the his her their los las les die friends company co".split())
_BAND_ENDS = frozenset(
    "band orchestra sons friends company co crew gang choir chorus ensemble trio quartet "
    "quintet symphony philharmonic family machine jr sr ii iii iv".split()
)
_WEAK_SEPARATOR = re.compile(r"\s*,\s*|\s+[&/]\s+")
_MAX_PASSES = 6
_NUMBER_WORDS = "one|two|three|four|five|six|seven|eight|nine|ten|hundred"
_FEAT = re.compile(
    r"(?<!\w)(?P<word>featuring|feat|ft)(?:(?P<dot>\.)|(?!\w))(?P<gap>\s*)(?=[^\s.,;&)\]])",
    re.I,
)
_AFTER_NUMBER = re.compile(rf"(?:\d|\b(?:{_NUMBER_WORDS}))\s*$", re.I)
_CREDIT_END = re.compile(r"[()\[\]]|\s-\s")
_ASIDE = re.compile(r"\s*[(\[]([^()\[\]]*)[)\]]")
_DASHED = re.compile(r"(?:\s+[-–—]\s+|\s*:\s+)([^()\[\]:]*?)$")
_REMASTER_WORDS = frozenset("remaster remastered digital digitally version edition".split())
_SOUNDTRACK_WORDS = frozenset(
    "original motion picture film movie soundtrack soundtracks ost music songs from the and "
    "inspired by tv television series hindi".split()
)
_SOUNDTRACK_END = re.compile(
    r"\s+(?:original\s+(?:(?:motion\s+picture|film|movie|tv|television)\s+)?soundtrack|ost)$",
    re.I,
)
_TRACK_PREFIX = re.compile(
    r"(?:(?P<disc>\d)-(?P<on_disc>\d{2})(?:\s*-\s+|\.\s+|\s+)"
    r"|(?P<number>\d{1,2})(?:\s*-\s+|\.\s+|\)\s*|\.(?=\D)|_+)"
    r"|(?P<padded>0\d)\s+)(?=\S)"
)


def tidy(song: Song, style: Style) -> dict[str, str]:
    """The tags that would change, with their new text. A second run changes nothing."""
    before = {
        "title": song.title,
        "artist": song.artist,
        "album": song.album,
        "album_artist": song.album_artist,
        "composer": song.composer,
        "genre": song.genre,
    }
    tags = before
    for _ in range(_MAX_PASSES):
        tidied = _tidy_once(tags, style)
        if tidied == tags:
            break
        tags = tidied
    else:
        # Tags so odd that the rules never settle are left for the owner.
        return {}
    return {name: text for name, text in tags.items() if text != before[name]}


def _tidy_once(before: dict[str, str], style: Style) -> dict[str, str]:
    tags = {name: " ".join(text.split()) for name, text in before.items()}
    # A song always keeps a title, even one made only of spaces.
    tags["title"] = tags["title"] or before["title"]
    for name in ("title", "album"):
        tags[name] = _spell_featuring(tags[name])
        if style.drop_remastered:
            tags[name] = _drop_asides(tags[name], _is_remaster)
        if style.drop_soundtrack_suffix:
            tags[name] = _drop_soundtrack(tags[name], unmarked=name == "album")
    for name in ("artist", "album_artist", "composer"):
        tags[name] = _tidy_credit(tags[name], style.artist_separator)
    if style.featuring != "leave":
        _move_featuring(tags, style)
    return tags


def split_artists(text: str, known: Collection[str] = ()) -> list[str]:
    """The separate artists in a credit, or the whole credit when that isn't certain.

    `known` holds folded names that are certainly one artist.
    """
    lead, guests = _split_featuring(" ".join(text.split()))
    return [
        name
        for credit in (lead, guests)
        for part in credit.split(";")
        if part.strip()
        for name in _split_weak(part.strip(), known)
    ]


def without_soundtrack_suffix(album: str) -> str:
    return _drop_soundtrack(" ".join(album.split()), unmarked=True)


def album_choices(songs: Sequence[Song]) -> AlbumChoices:
    """What one split album's artist could be. It never picks between the two."""
    ordered = sorted(songs, key=lambda song: (song.disc_number, song.track_number))
    # Someone credited alone on one song is one artist on the others too.
    known = {
        fold(song.artist)
        for song in ordered
        if not re.search(r"[;,&/]|\bf(?:ea)?t", song.artist)
    }
    composers: list[list[str]] = []
    for song in ordered:
        whole = " ".join(song.composer.split())
        # A team credited together everywhere should stay a team, so it is listed first.
        composers.append([whole, *split_artists(whole, known)] if whole else [])
    leads = [names[:1] for song in ordered if (names := split_artists(song.artist, known))]
    composer, composer_songs = _most_common(composers)
    first_artist, first_artist_songs = _most_common(leads)
    return AlbumChoices(
        composer=composer,
        composer_songs=composer_songs,
        first_artist=first_artist,
        first_artist_songs=first_artist_songs,
        songs=len(songs),
    )


def track_numbers(songs: Sequence[Song]) -> dict[str, int]:
    """Numbers for one album's unnumbered songs, from file names like "03 - Song.mp3".

    All or nothing: if one name is unclear, or a number would be used twice on a disc,
    the file names don't describe this album and the result is empty.
    """
    found: dict[str, int] = {}
    used: set[tuple[int, int]] = set()
    for song in songs:
        number = song.track_number
        named = _number_in_name(song)
        if named:
            disc, in_name = named
            wrong_disc = disc and song.disc_number and disc != song.disc_number
            if wrong_disc or (number and number != in_name):
                return {}
        if not number:
            if not named:
                return {}
            number = found[song.id] = named[1]
        place = (song.disc_number or 1, number)
        if place in used:
            return {}
        used.add(place)
    return found


def _number_in_name(song: Song) -> tuple[int, int] | None:
    """The disc (0 if not named) and track number at the start of the file name."""
    name = re.split(r"[\\/]", song.path)[-1].rpartition(".")[0]
    match = _TRACK_PREFIX.match(name)
    if match is None:
        return None
    # "7. Rings" is a track number unless the song itself is called that.
    title = words(song.title)
    if title and words(name) == title:
        return None
    number = int(match["on_disc"] or match["number"] or match["padded"])
    return (int(match["disc"] or 0), number) if number else None


def _most_common(songs: Iterable[Iterable[str]]) -> tuple[str, int]:
    """The name on the most songs, in its usual spelling. The earliest wins a tie."""
    counts: Counter[str] = Counter()
    spellings: dict[str, Counter[str]] = defaultdict(Counter)
    for names in songs:
        for key, name in {fold(name): name for name in names}.items():
            counts[key] += 1
            spellings[key][name] += 1
    if not counts:
        return "", 0
    key, count = counts.most_common(1)[0]
    return spellings[key].most_common(1)[0][0], count


def _split_weak(text: str, known: Collection[str] = ()) -> list[str]:
    pieces = _WEAK_SEPARATOR.split(text)
    marks = _WEAK_SEPARATOR.findall(text)
    if len(pieces) == 1:
        return [text]
    names: list[str] = []
    start = 0
    while start < len(pieces):
        # The longest known act starting here, if any.
        for end in range(len(pieces), start, -1):
            whole = pieces[start] + "".join(
                mark + piece
                for mark, piece in zip(
                    marks[start : end - 1], pieces[start + 1 : end], strict=True
                )
            )
            is_act = end - start > 1 and fold(whole) in _ACTS
            if is_act or (end - start == 1 and _is_name(whole, known, first=start == 0)):
                names.append(whole)
                start = end
                break
        else:
            return [text]
    return names


def _is_name(text: str, known: Collection[str], *, first: bool) -> bool:
    folded = fold(text)
    if folded in _ONE_WORD or folded in known:
        return True
    parts = folded.replace("-", " ").replace("–", " ").split()
    return (
        len(parts) > 1
        and any(len(part.strip(".")) > 1 and "." not in part[:-1] for part in parts)
        and (first or parts[0] not in _BAND_STARTS)
        and parts[-1].strip(".") not in _BAND_ENDS
    )


def _tidy_credit(text: str, separator: str) -> str:
    lead, guests = _split_featuring(text)
    lead = _join(lead, separator)
    return f"{lead} feat. {_join(guests, separator)}" if guests else lead


def _join(text: str, separator: str) -> str:
    parts = [part.strip() for part in text.split(";") if part.strip()]
    names = [name for part in parts for name in _split_weak(part)]
    if not names:
        return text
    # Joining "Tyler, The Creator" to others with commas would lose where a name ends.
    mark = separator.strip()
    if len(names) > 1 and any(mark in name for name in names):
        return "; ".join(parts)
    return separator.join(names)


def _featuring(text: str) -> Iterable[re.Match[str]]:
    """Every "feat." that credits someone, leaving "Little Feat" and "Six Ft. Under" alone."""
    for match in _FEAT.finditer(text):
        following = text[match.end()]
        if not match["dot"] and not match["gap"]:
            continue
        if _AFTER_NUMBER.search(text[: match.start()]):
            continue
        is_noun = not match["dot"] and match["word"] == "Feat"
        bracketed = text[: match.start()].endswith(("(", "["))
        if following.islower() and not match["dot"] and not bracketed:
            continue
        if is_noun and (not bracketed or fold(text[match.end() :]).startswith("of ")):
            continue
        if match.start() > 0:
            yield match


def _spell_featuring(text: str) -> str:
    for match in reversed(list(_featuring(text))):
        text = f"{text[: match.start()]}feat. {text[match.end() :]}"
    return text


def _split_featuring(text: str) -> tuple[str, str]:
    """A credit's own artists and its guests: "A (ft. B)" is "A" and "B"."""
    rest, guests = _take_featuring(text)
    return (rest, guests) if guests and text.startswith(rest) else (_spell_featuring(text), "")


def _take_featuring(text: str) -> tuple[str, str]:
    """Take "feat. X" out of a name. The guests are empty if it can't be done cleanly."""
    found = list(_featuring(text))
    if len(found) != 1:
        return text, ""
    match = found[0]
    before, after = text[: match.start()].rstrip(), text[match.end() :]
    end = _CREDIT_END.search(after)
    guests, rest = (after[: end.start()], after[end.start() :]) if end else (after, "")
    if before.endswith(("(", "[")):
        if not rest or rest[0] not in ")]":
            return text, ""
        before, rest = before[:-1], rest[1:]
    elif before.count("(") + before.count("[") != before.count(")") + before.count("]"):
        return text, ""
    before, rest, guests = before.rstrip(), rest.strip(), guests.strip()
    if not before or not guests or (rest and not rest.startswith(("(", "[", "- "))):
        return text, ""
    return f"{before} {rest}".rstrip(), guests


def _move_featuring(tags: dict[str, str], style: Style) -> None:
    title, in_title = _take_featuring(tags["title"])
    artist, in_artist = _split_featuring(tags["artist"])
    if style.featuring == "artist" and in_title and artist:
        if in_artist:
            if artists(in_title) <= artists(in_artist):
                tags["title"] = title
        elif artists(in_title) <= artists(artist):
            tags["title"] = title
        else:
            tags["title"] = title
            tags["artist"] = f"{artist} feat. {_join(in_title, style.artist_separator)}"
    elif style.featuring == "title" and in_artist and tags["title"]:
        if in_title:
            if artists(in_artist) <= artists(in_title):
                tags["artist"] = artist
        elif not list(_featuring(tags["title"])) and not re.search(r"[()\[\]]", in_artist):
            tags["title"] = f"{tags['title']} (feat. {in_artist})"
            tags["artist"] = artist


def _is_remaster(aside: str) -> bool:
    found = {word for word in words(aside).split() if not re.fullmatch(r"(19|20)\d\d", word)}
    return bool(found & {"remaster", "remastered"}) and found <= _REMASTER_WORDS


def _is_soundtrack(aside: str) -> bool:
    found = words(aside).split()
    named = not {"soundtrack", "soundtracks", "ost"}.isdisjoint(found)
    return (named or found[:2] == ["music", "from"]) and set(found) <= _SOUNDTRACK_WORDS


def _drop_soundtrack(text: str, *, unmarked: bool) -> str:
    while True:
        shorter = _drop_asides(text, _is_soundtrack)
        if unmarked:
            shorter = _SOUNDTRACK_END.sub("", shorter).rstrip(" -–—:") or shorter
        if shorter == text:
            return text
        text = shorter


def _drop_asides(text: str, unwanted: Callable[[str], bool]) -> str:
    """Remove "(…)", "[…]" and "- …" asides, but never the whole name."""
    while True:
        shorter = _ASIDE.sub(lambda m: "" if unwanted(m[1]) else m[0], text).strip()
        if (dashed := _DASHED.search(shorter)) and unwanted(dashed[1]):
            shorter = shorter[: dashed.start()].strip()
        if not words(shorter) or shorter == text:
            return text
        text = shorter
