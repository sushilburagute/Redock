"""Looks songs up in MusicBrainz, AcoustID and Cover Art Archive, and suggests tags.

Nothing here changes a song, and everything that comes back is untrusted text.
"""

import base64
import hashlib
import json
import re
import time
import unicodedata
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Any, Literal, Self

import httpx

from redock.engine.edits import MAX_IMAGE_BYTES, image_problem
from redock.matching.fingerprint import Fingerprint
from redock.matching.text import artists, base_title
from redock.metadata.compare import (
    UNLIKELY,
    UNSURE,
    Found,
    found_version,
    judge,
    sounds,
)
from redock.metadata.rules import split_artists, without_soundtrack_suffix
from redock.metadata.web import Cache, Limiter, MetadataError, Service, TooLargeError, Web
from redock.songs import Song

__all__ = ["Lookup", "MetadataError", "Suggestion", "encode_fingerprint"]

MAX_ANSWER_BYTES = 4 * 1024 * 1024
MAX_SUGGESTIONS = 5
MAX_TEXT = 300
GOOD_ENOUGH = 0.8
LENGTH_RANGE_MS = 5000
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_LUCENE = re.compile(r'([+\-!(){}\[\]^"~*?:\\/&|])')
_ASIDES = re.compile(r"\s*[(\[][^()\[\]]*[)\]]|\s-\s.*$|\s(?:feat|ft)\.?\s.*$", re.I)


@dataclass(frozen=True, slots=True, kw_only=True)
class Suggestion:
    source: Literal["musicbrainz", "acoustid"]
    confidence: float
    """0 to 1. Below 0.8, never preselect it."""
    changes: dict[str, str | int]
    """From `by_tags`, only what differs: empty if the song's tags are already right.
    From `by_sound`, everything found, because it isn't told the song's tags.
    Never a genre, which isn't reliable enough on MusicBrainz, or the album artist of a
    soundtrack or compilation, which the owner chooses.
    """
    release_id: str
    reasons: tuple[str, ...]


class Lookup:
    """Make one and share it. Each has its own request limits."""

    def __init__(
        self,
        cache_dir: Path,
        *,
        acoustid_key: str = "",
        acoustid_user_key: str = "",
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._cache = Cache(cache_dir)
        self._key = acoustid_key
        self._user_key = acoustid_user_key
        self._web = Web(transport, clock)
        # Over 1 request a second, MusicBrainz refuses all of them, not just the extra ones.
        # The margin covers requests that start a second apart but arrive closer together.
        # https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting
        self._musicbrainz = Service(
            "MusicBrainz", "musicbrainz.org", Limiter(1.1, clock, sleep)
        )
        # 3 a second for each user. https://acoustid.org/webservice#rate-limiting
        self._acoustid = Service("AcoustID", "api.acoustid.org", Limiter(0.4, clock, sleep))
        # No limit today, and every cover is a redirect to archive.org.
        # https://musicbrainz.org/doc/Cover_Art_Archive/API
        self._covers = Service(
            "Cover Art Archive",
            "coverartarchive.org",
            Limiter(0.5, clock, sleep),
            redirects_to="archive.org",
        )

    def close(self) -> None:
        self._web.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()

    def by_tags(self, song: Song) -> list[Suggestion]:
        """Best first. Empty if nothing fits, or the tags say too little to search with.

        Takes one MusicBrainz request, or two when the first finds nothing convincing.
        """
        best: list[Suggestion] = []
        for query in _queries(song):
            judged = [
                (*result, found, _changes(song, found))
                for found in _recordings(self._search(query))
                if (result := judge(song, found))
            ]
            # Of equally good editions, the one written most like the song's own tags.
            judged.sort(
                key=lambda item: (
                    -item[0],
                    len({"title", "artist", "album"} & item[3].keys()),
                    *_preference(song, item[2]),
                )
            )
            best += [
                Suggestion(
                    source="musicbrainz",
                    confidence=confidence,
                    changes=changes,
                    release_id=found.release_id,
                    reasons=reasons,
                )
                for confidence, reasons, found, changes in judged
            ]
            if best and best[0].confidence >= GOOD_ENOUGH:
                break
        return _distinct(best)

    def by_sound(self, duration_ms: int, fingerprint: Fingerprint) -> list[Suggestion]:
        """Best first. Only needs the fingerprint Redock already stores.

        One recording is often on several albums, and the sound can't tell which one the
        owner has, so those never score 0.8.
        """
        if not self._key:
            raise MetadataError(
                "Finding songs by sound needs an AcoustID application key. "
                "Get a free one at acoustid.org and add it in settings."
            )
        seconds = round(duration_ms / 1000)
        if seconds <= 0 or not len(fingerprint):
            return []
        results = [
            (score, found)
            for score, found in _heard(self._listen(seconds, encode_fingerprint(fingerprint)))
            if score >= 0.5
        ]
        songs = {(sounds(base_title(f.title)), found_version(f)) for _, f in results}
        albums = {found.album_id for _, found in results}
        suggestions: list[tuple[float, Found, tuple[str, ...]]] = []
        for score, found in results:
            limit, reasons = 0.95, ["sounds the same"]
            apart = abs(duration_ms - found.length_ms)
            if not found.length_ms:
                limit = UNSURE
                reasons.append("length isn't known")
            elif apart <= 3000:
                reasons.append("same length")
            else:
                limit = UNSURE if apart <= 8000 else UNLIKELY
                reasons.append("different length")
            if len(songs) > 1:
                limit = min(limit, UNSURE)
                reasons.append("more than one song has this sound")
            if len(albums) > 1 or not found.album:
                limit = min(limit, UNSURE)
                reasons.append("the album isn't certain")
            suggestions.append((round(min(score, limit), 2), found, tuple(reasons)))
        suggestions.sort(key=lambda item: (-item[0], *_preference(None, item[1])))
        return _distinct(
            [
                Suggestion(
                    source="acoustid",
                    confidence=confidence,
                    changes=_changes(None, found),
                    release_id=found.release_id,
                    reasons=reasons,
                )
                for confidence, found, reasons in suggestions
            ]
        )

    def cover(self, release_id: str) -> bytes | None:
        """A release's front cover, as a JPEG or PNG that Redock can use."""
        release = release_id.lower()
        if not _UUID.fullmatch(release):
            raise MetadataError("This album's ID isn't valid. Look the song up again.")
        question = f"cover {release}"
        saved = self._cache.read(question)
        if saved is not None and (not saved or image_problem(saved) is None):
            return saved or None
        image = self._download_cover(release)
        self._cache.write(question, image)
        return image or None

    def _download_cover(self, release: str) -> bytes:
        """The cover, or nothing if there isn't one that Redock can use."""
        # Not every cover has the 1200 pixel copy. That shows as a 404 after the redirect.
        for size in ("front-1200", "front"):
            try:
                answer = self._web.send(
                    self._covers,
                    f"https://coverartarchive.org/release/{release}/{size}",
                    max_bytes=MAX_IMAGE_BYTES,
                    headers={"Accept-Encoding": "identity"},
                )
            except TooLargeError:
                return b""
            if answer.status == 200:
                return b"" if image_problem(answer.body) else answer.body
            if answer.status != 404:
                raise _unexpected(self._covers)
            if answer.host == self._covers.host:
                break
        return b""

    def _search(self, query: str) -> dict[str, Any]:
        question = f"musicbrainz recording {query}"
        if (saved := self._saved(question)) is not None:
            return saved
        answer = self._send(
            self._musicbrainz,
            "https://musicbrainz.org/ws/2/recording",
            params={"query": query, "fmt": "json", "limit": "25"},
        )
        if answer.status != 200:
            raise _unexpected(self._musicbrainz)
        data = _parse(answer.body)
        if data is None or not isinstance(data.get("recordings"), list):
            raise _unexpected(self._musicbrainz)
        self._cache.write(question, answer.body if data["recordings"] else b"")
        return data

    def _listen(self, seconds: int, fingerprint: str) -> dict[str, Any]:
        question = f"acoustid {seconds} {hashlib.sha256(fingerprint.encode()).hexdigest()}"
        if (saved := self._saved(question)) is not None:
            return saved
        # Keys go in headers, which servers and proxies don't log.
        headers = {"Acoustid-App-Key": self._key}
        if self._user_key:
            headers["Acoustid-User-Key"] = self._user_key
        answer = self._send(
            self._acoustid,
            "https://api.acoustid.org/v2/lookup",
            form={
                "format": "json",
                "meta": "recordings releasegroups releases tracks compress",
                "duration": str(seconds),
                "fingerprint": fingerprint,
            },
            headers=headers,
        )
        data = _parse(answer.body)
        if data is not None and data.get("status") == "error":
            raise _acoustid_problem(_number(_dict(data.get("error")).get("code")))
        if answer.status != 200 or data is None or not isinstance(data.get("results"), list):
            raise _unexpected(self._acoustid)
        self._cache.write(question, answer.body if data["results"] else b"")
        return data

    def _send(self, service: Service, url: str, **request: Any) -> Any:
        try:
            return self._web.send(service, url, max_bytes=MAX_ANSWER_BYTES, **request)
        except TooLargeError:
            raise _unexpected(service) from None

    def _saved(self, question: str) -> dict[str, Any] | None:
        saved = self._cache.read(question)
        return saved if saved is None else {} if not saved else _parse(saved)


def encode_fingerprint(values: Fingerprint) -> str:
    """Chromaprint's compressed text form, which AcoustID needs, from the raw values.

    Each value is stored as the gaps between the bits that changed since the last one:
    3 bits a gap, with 5 more for gaps of 7 and up. It gives exactly what `fpcalc` prints
    without `-raw`. The leading 1 is `fpcalc`'s default algorithm, the one Redock uses.
    https://github.com/acoustid/chromaprint/blob/master/src/fingerprint_compressor.cpp
    """
    gaps: list[int] = []
    large: list[int] = []
    previous = 0
    for value in values.tolist():
        changed, last = value ^ previous, 0
        previous = value
        while changed:
            place = (changed & -changed).bit_length()
            changed &= changed - 1
            gap, last = place - last, place
            gaps.append(min(gap, 7))
            if gap >= 7:
                large.append(gap - 7)
        gaps.append(0)
    data = b"\x01" + len(values).to_bytes(3, "big") + _pack(gaps, 3) + _pack(large, 5)
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _pack(values: list[int], width: int) -> bytes:
    packed, held, bits = bytearray(), 0, 0
    for value in values:
        held |= value << bits
        bits += width
        while bits >= 8:
            packed.append(held & 255)
            held >>= 8
            bits -= 8
    if bits:
        packed.append(held)
    return bytes(packed)


def _queries(song: Song) -> Iterator[str]:
    """MusicBrainz searches, most telling first. Nothing if the tags say too little.

    A title alone would match any song with that name, so each needs something more.
    """
    title = _ASIDES.sub("", song.title).strip() or song.title.strip()
    if not title:
        return
    names = split_artists(song.artist)
    album = without_soundtrack_suffix(song.album)
    artist = f'artist:"{_escape(names[0])}"' if names else ""
    recording = f'recording:"{_escape(title)}"'
    if album:
        # The artist isn't required here: soundtracks are often credited differently.
        yield f'+{recording} +release:"{_escape(album)}" {artist}'.strip()
    if artist and song.duration_ms > 0:
        # The title only ranks the artist's songs of this length, so that other spellings
        # of a Hindi title are found too. `judge` still has to recognize it.
        low = max(0, song.duration_ms - LENGTH_RANGE_MS)
        length = f"+dur:[{low} TO {song.duration_ms + LENGTH_RANGE_MS}]"
        # Outside quotes, AND, OR and NOT are commands unless they are lowercase.
        ranked = f"recording:({_escape(title).lower()})"
        yield f"{recording} {ranked} +{artist} {length}"
    elif artist:
        yield f"+{recording} +{artist}"


def _escape(text: str) -> str:
    """Make text literal in a Lucene query."""
    return _LUCENE.sub(r"\\\1", _clean(text))


def _recordings(data: dict[str, Any]) -> Iterator[Found]:
    """Each recording in a MusicBrainz search, once for every release it is on."""
    recordings = _dicts(data.get("recordings"))
    # The first edition of each album, which may be listed under another recording.
    years: dict[str, int] = {}
    for recording in recordings:
        for release in _dicts(recording.get("releases")):
            album_id = _id(_dict(release.get("release-group")).get("id"))
            if year := _year(release.get("date")):
                years[album_id] = min(year, years.get(album_id, year))
    for recording in recordings:
        title = _clean(recording.get("title"))
        credit, names = _credit(recording.get("artist-credit"))
        if not title or not credit or recording.get("video") is True:
            continue
        for release in _dicts(recording.get("releases")):
            group = _dict(release.get("release-group"))
            album_id = _id(group.get("id"))
            medium = next(iter(_dicts(release.get("media"))), {})
            has_track = bool(_dicts(medium.get("track")))
            found = Found(
                title=title,
                note=_clean(recording.get("disambiguation")),
                artist=credit,
                artist_names=names,
                length_ms=_number(recording.get("length")),
                album=_clean(release.get("title")),
                album_artist=_credit(release.get("artist-credit"))[0],
                kinds=_kinds(group.get("secondary-types")),
                official=release.get("status") == "Official",
                year=years.get(album_id, 0) if album_id else _year(release.get("date")),
                # "number" can be "A4" on vinyl. The offset counts from the disc's start.
                track_number=_number(medium.get("track-offset")) + 1 if has_track else 0,
                disc_number=_number(medium.get("position")),
                discs=_number(release.get("count")),
                release_id=_id(release.get("id")),
                album_id=album_id or _id(release.get("id")),
            )
            if found.release_id:
                yield found


def _heard(data: dict[str, Any]) -> Iterator[tuple[float, Found]]:
    """Each recording AcoustID knows for a sound, with the score.

    With "compress", a release leaves out what is the same as its group.
    """
    for result in _dicts(data.get("results")):
        score = result.get("score")
        if isinstance(score, bool) or not isinstance(score, int | float):
            continue
        for recording in _dicts(result.get("recordings")):
            title = _clean(recording.get("title"))
            credit, names = _credit(recording.get("artists"))
            if not title or not credit:
                continue
            seconds = recording.get("duration")
            known = isinstance(seconds, int | float) and 0 < seconds < 1e6
            length = round(float(seconds or 0) * 1000) if known else 0
            for group in _dicts(recording.get("releasegroups")):
                releases = _dicts(group.get("releases"))
                years = [
                    year
                    for release in releases
                    if (year := _year(_dict(release.get("date")).get("year")))
                ]
                for release in releases:
                    medium = next(iter(_dicts(release.get("mediums"))), {})
                    track = next(iter(_dicts(medium.get("tracks"))), {})
                    found = Found(
                        title=title,
                        note="",
                        artist=credit,
                        artist_names=names,
                        length_ms=length,
                        album=_clean(release.get("title") or group.get("title")),
                        album_artist=_credit(release.get("artists") or group.get("artists"))[0],
                        kinds=_kinds(group.get("secondarytypes")),
                        official=True,
                        year=min(years, default=0),
                        track_number=_number(track.get("position")),
                        disc_number=_number(medium.get("position")),
                        discs=_number(release.get("medium_count")),
                        release_id=_id(release.get("id")),
                        album_id=_id(group.get("id")) or _id(release.get("id")),
                    )
                    if found.release_id:
                        yield min(max(float(score), 0.0), 1.0), found


def _preference(song: Song | None, found: Found) -> tuple[bool, bool, bool, int, str]:
    """Orders equally good matches. The edition that agrees with the song comes first."""
    agrees = song is not None and song.track_number in (0, found.track_number)
    return (
        not found.official,
        bool(found.kinds & {"compilation", "live"}),
        not agrees,
        found.year or 9999,
        found.release_id,
    )


def _distinct(suggestions: list[Suggestion]) -> list[Suggestion]:
    """One for each different set of changes, best first."""
    kept: dict[tuple[tuple[str, str | int], ...], Suggestion] = {}
    for suggestion in sorted(suggestions, key=lambda item: -item.confidence):
        kept.setdefault(tuple(sorted(suggestion.changes.items())), suggestion)
    return list(kept.values())[:MAX_SUGGESTIONS]


def _changes(song: Song | None, found: Found) -> dict[str, str | int]:
    """What the match would change. For a known song, leaves out differences in style."""
    texts = {
        "title": found.title,
        "artist": found.artist,
        "album": found.album,
        "album_artist": found.album_artist,
    }
    # Who a shared album is filed under is the owner's choice, made once for all its songs.
    if found.kinds & {"soundtrack", "compilation"}:
        del texts["album_artist"]
    numbers = {"year": found.year, "track_number": found.track_number}
    if found.discs > 1 or (song and song.disc_number):
        numbers["disc_number"] = found.disc_number
    if song is None:
        wanted: dict[str, str | int] = {**texts, **numbers}
        return {name: value for name, value in wanted.items() if value}

    changes: dict[str, str | int] = {}
    for name, text in texts.items():
        current = str(getattr(song, name))
        if text and _plain(text) != _plain(current) and _same_script(current, text):
            changes[name] = text
    if "title" in changes and _only_an_aside(song.title, found.title):
        del changes["title"]
    if "artist" in changes and (
        # The same people with other separators, or fewer people than the song names now.
        _people(found.artist) == _people(song.artist)
        or artists(found.artist) < artists(song.artist)
    ):
        del changes["artist"]
    if "album" in changes and _plain(without_soundtrack_suffix(song.album)) == _plain(
        without_soundtrack_suffix(found.album)
    ):
        del changes["album"]
    for name, number in numbers.items():
        current_number = int(getattr(song, name))
        # A later year is usually a reissue.
        later = name == "year" and 0 < current_number < number
        if number and number != current_number and not later:
            changes[name] = number
    return changes


def _plain(text: str) -> str:
    """Text without differences that aren't worth a change: quotes, dashes and spacing."""
    straight = text.translate(
        str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "‐": "-"})
    )
    return " ".join(unicodedata.normalize("NFC", straight).replace("…", "...").split())


def _only_an_aside(ours: str, theirs: str) -> bool:
    """Whether the titles differ only in an aside such as "(From "Film")"."""
    return _plain(_ASIDES.sub("", ours)) == _plain(_ASIDES.sub("", theirs))


def _people(credit: str) -> frozenset[str]:
    parts = re.split(r"\s*(?:[;,/&]|\s(?:and|feat\.?|ft\.?|featuring|x)\s)\s*", _plain(credit))
    return frozenset(part for part in parts if part)


def _same_script(current: str, new: str) -> bool:
    """A Hindi name isn't replaced with its Latin spelling, or the other way around."""
    return not current.strip() or _is_latin(current) == _is_latin(new)


def _is_latin(text: str) -> bool:
    return all("LATIN" in unicodedata.name(c, "") for c in text if c.isalpha())


def _credit(value: object) -> tuple[str, tuple[tuple[str, ...], ...]]:
    """A full artist credit, and the names each artist in it goes by."""
    text = ""
    names: list[tuple[str, ...]] = []
    for part in _dicts(value)[:50]:
        artist = _dict(part.get("artist"))
        name = _clean(part.get("name")) or _clean(artist.get("name"))
        if not name:
            continue
        joined = part.get("joinphrase")
        text += name + (joined if isinstance(joined, str) else "")
        # A "search hint" is a common mistake or a loose association, not a name.
        aliases = [
            _clean(alias.get("name"))
            for alias in _dicts(artist.get("aliases"))[:100]
            if alias.get("type") != "Search hint"
        ]
        names.append(
            tuple(dict.fromkeys(filter(None, [name, _clean(artist.get("name")), *aliases])))
        )
    return _clean(text), tuple(names)


def _clean(value: object) -> str:
    """Text safe to store: one line, no control or direction-changing characters, not huge."""
    if not isinstance(value, str):
        return ""
    # Joiners (ZWJ and ZWNJ) shape Hindi letters, so they stay.
    kept = "".join(
        " " if unicodedata.category(c) in ("Cc", "Zl", "Zp") else c
        for c in value[: MAX_TEXT * 4]
        if c in "\u200c\u200d" or unicodedata.category(c) not in ("Cf", "Cs", "Co", "Cn")
    )
    return " ".join(kept.split())[:MAX_TEXT].rstrip()


def _year(value: object) -> int:
    if isinstance(value, str):
        value = int(value[:4]) if re.match(r"[0-9]{4}(-|$)", value) else 0
    year = _number(value)
    return year if 1860 <= year <= 2100 else 0


def _number(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return 0
    return value if 0 <= value < 100_000_000 else 0


def _id(value: object) -> str:
    return value if isinstance(value, str) and _UUID.fullmatch(value) else ""


def _kinds(value: object) -> frozenset[str]:
    return frozenset(k.casefold() for k in _list(value) if isinstance(k, str))


def _dict(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: object) -> list[Any]:
    return value if isinstance(value, list) else []


def _dicts(value: object) -> list[dict[str, Any]]:
    return [item for item in _list(value) if isinstance(item, dict)]


def _parse(body: bytes) -> dict[str, Any] | None:
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def _unexpected(service: Service) -> MetadataError:
    return MetadataError(
        f"{service.name} sent an answer that Redock can't use. Try again later."
    )


def _acoustid_problem(code: int) -> MetadataError:
    """The codes an owner can do something about. https://acoustid.org/webservice"""
    if code == 4:
        return MetadataError(
            "AcoustID doesn't accept the application key. Check it in settings."
        )
    if code == 6:
        return MetadataError("AcoustID doesn't accept the user key. Check it in settings.")
    if code == 21:
        return MetadataError(
            "AcoustID now needs a user key as well. "
            "Sign in at acoustid.org, copy your API key and add it in settings."
        )
    return MetadataError("AcoustID couldn't look up this song. Try again later.")
