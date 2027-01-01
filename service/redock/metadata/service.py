"""Better tags, from rules and from online services, for the owner to approve."""

import json
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any, get_args, get_type_hints

from redock.batches.images import Images
from redock.batches.propose import Proposals
from redock.batches.store import Batch
from redock.db.database import Database
from redock.jobs.runner import Job, JobContext, JobFailedError, JobRunner
from redock.library.recognize import Recognizer
from redock.matching.text import fold
from redock.metadata.online import Lookup, MetadataError, Suggestion
from redock.metadata.rules import AlbumChoices, Style, album_choices, tidy, track_numbers
from redock.songs import Song, Songs, tag_problems

STYLE, ONLINE = "tag_style", "online_services"
CONFIDENT = 0.8
MAX_LOOKUP = 300
GIVE_UP_AFTER = 5
"""Failures in a row before a lookup stops. The service is probably down."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Online:
    """Each service is off until the owner turns it on. Names of songs are sent to it."""

    musicbrainz: bool = False
    covers: bool = False
    acoustid: bool = False
    acoustid_key: str = ""
    acoustid_user_key: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class SplitAlbum:
    album: str
    song_ids: list[str]
    names: list[str]
    choices: AlbumChoices


@dataclass(frozen=True, slots=True, kw_only=True)
class Found:
    """What a lookup found for one song."""

    song_id: str
    suggestion: Suggestion
    cover: str | None
    """An image ID, when the song has no cover and a confident match does."""


class Cleanup:
    def __init__(
        self,
        database: Database,
        songs: Songs,
        recognizer: Recognizer,
        propose: Proposals,
        images: Images,
        jobs: JobRunner,
        cache: Path,
    ) -> None:
        self._db = database
        self._songs = songs
        self._recognizer = recognizer
        self._propose = propose
        self._images = images
        self._jobs = jobs
        self._cache = cache
        self._lock = threading.Lock()
        self._lookup: tuple[Online, Lookup] | None = None
        self._found: dict[str, Found] = {}
        self._looked_up = 0

    def close(self) -> None:
        with self._lock:
            if self._lookup:
                self._lookup[1].close()
                self._lookup = None

    # --- Rules --------------------------------------------------------------------

    def style(self) -> Style:
        return _load(Style, self._db.setting(STYLE))

    def set_style(self, style: Style) -> None:
        self._db.set_setting(STYLE, json.dumps(asdict(style)))

    def preview(
        self, style: Style, limit: int = 8
    ) -> tuple[int, list[tuple[Song, dict[str, str]]]]:
        """How many songs a style would change, and a few varied examples."""
        changed = [(song, found) for song in self._library() if (found := tidy(song, style))]
        examples: dict[frozenset[str], list[tuple[Song, dict[str, str]]]] = {}
        for song, found in changed:
            examples.setdefault(frozenset(found), []).append((song, found))
        shown = [
            group[i] for i in range(limit) for group in examples.values() if i < len(group)
        ]
        return len(changed), shown[:limit]

    def propose_tidy(self) -> Batch:
        style, songs = self.style(), self._library()
        edits: dict[str, dict[str, Any]] = {s.id: dict(tidy(s, style)) for s in songs}
        albums: dict[tuple[str, str], list[Song]] = {}
        for song in songs:
            albums.setdefault((song.path.rpartition("/")[0], fold(song.album)), []).append(song)
        for group in albums.values():
            if any(not song.track_number for song in group):
                for song_id, number in track_numbers(group).items():
                    edits[song_id]["track_number"] = number
        edits = {song_id: changes for song_id, changes in edits.items() if changes}
        if not edits:
            raise ValueError("Your tags already follow these rules.")
        count = f"{len(edits):,} song{'' if len(edits) == 1 else 's'}"
        return self._propose.edit_songs(f"Tidy the tags of {count}", "you", edits)

    # --- Split albums ---------------------------------------------------------------

    def split_albums(self) -> list[SplitAlbum]:
        songs = self._songs.all()
        by_id = {song.id: song for song in songs}
        return [
            SplitAlbum(
                album=problem.subject,
                song_ids=problem.song_ids,
                names=problem.values,
                choices=album_choices([by_id[song_id] for song_id in problem.song_ids]),
            )
            for problem in tag_problems(songs)
            if problem.kind == "split_album"
        ]

    def choose_album_artist(self, song_ids: Sequence[str], album_artist: str) -> Batch:
        """Give a whole album one album artist, and remember it for songs added later."""
        by_id = {song.id: song for song in self._library()}
        songs = [by_id[song_id] for song_id in song_ids if song_id in by_id]
        albums = {fold(song.album) for song in songs}
        name = " ".join(album_artist.split())
        if len(songs) != len(song_ids) or len(albums) != 1:
            raise ValueError("That album has changed. Look at it again.")
        if not name:
            raise ValueError("Enter a name for the album artist.")
        batch = self._propose.edit_songs(
            f"File {songs[0].album} under {name}",
            "you",
            {song.id: {"album_artist": name} for song in songs},
        )
        with self._db.write() as db:
            db.execute(
                "INSERT INTO album_rule (album, album_artist) VALUES (?, ?) "
                "ON CONFLICT (album) DO UPDATE SET album_artist = excluded.album_artist",
                (albums.pop(), name),
            )
        return batch

    # --- Online -----------------------------------------------------------------------

    def online(self) -> Online:
        return _load(Online, self._db.setting(ONLINE))

    def set_online(self, online: Online) -> None:
        if online.acoustid and not online.acoustid_key.strip():
            raise ValueError("AcoustID needs an application key. You can get one free.")
        self._db.set_setting(ONLINE, json.dumps(asdict(online)))

    def look_up(self, song_ids: Sequence[str]) -> Job:
        """Ask the services that are on about these songs. Takes a second or two each."""
        online = self._require_online()
        by_id = {song.id: song for song in self._library()}
        songs = [by_id[song_id] for song_id in dict.fromkeys(song_ids) if song_id in by_id]
        if not songs:
            raise ValueError("Choose songs from your library first.")
        if len(songs) > MAX_LOOKUP:
            raise ValueError(f"Look up at most {MAX_LOOKUP} songs at a time.")

        def work(job: JobContext) -> str:
            sounds = self._recognizer.fingerprints() if online.acoustid else {}
            found: dict[str, Found] = {}
            failures = 0
            with self._lock:
                self._found, self._looked_up = {}, 0
            for number, song in enumerate(songs):
                job.check()
                job.report(number, len(songs), "Looking up songs")
                try:
                    best = self._ask(online, song, sounds.get(int(song.id[1:])))
                    if best:
                        found[song.id] = Found(
                            song_id=song.id,
                            suggestion=best,
                            cover=self._cover(online, song, best),
                        )
                    failures = 0
                except MetadataError as error:
                    failures += 1
                    if failures == GIVE_UP_AFTER:
                        raise JobFailedError(str(error)) from error
                with self._lock:
                    self._found = {k: f for k, f in found.items() if _useful(f)}
                    self._looked_up = int(time.time())
            return f"Found better tags for {len(self._found):,} of {len(songs):,} songs."

        return self._jobs.start("lookup", work, always_new=True)

    def ask(self, song_ids: Sequence[str]) -> dict[str, list[Suggestion]]:
        """Everything found for a few songs, for Claude to weigh up."""
        online = self._require_online()
        by_id = {song.id: song for song in self._library()}
        answers: dict[str, list[Suggestion]] = {}
        for song_id in song_ids:
            if song := by_id.get(song_id):
                answers[song_id] = (
                    self._service(online).by_tags(song) if online.musicbrainz else []
                )
        return answers

    def found(self) -> list[Found]:
        with self._lock:
            return list(self._found.values())

    def propose_found(self, choices: Mapping[str, Sequence[str]]) -> Batch:
        """Propose the chosen fields of what was found, by song."""
        with self._lock:
            found = dict(self._found)
        edits: dict[str, dict[str, Any]] = {}
        for song_id, names in choices.items():
            if song_id not in found:
                raise ValueError("That list is out of date. Look the songs up again.")
            offered: dict[str, Any] = dict(found[song_id].suggestion.changes)
            if cover := found[song_id].cover:
                offered["cover"] = cover
            edits[song_id] = {name: offered[name] for name in names if name in offered}
        edits = {song_id: changes for song_id, changes in edits.items() if changes}
        if not edits:
            raise ValueError("Tick at least one change.")
        count = f"{len(edits):,} song{'' if len(edits) == 1 else 's'}"
        batch = self._propose.edit_songs(f"Use tags found online for {count}", "you", edits)
        with self._lock:
            self._found = {k: f for k, f in self._found.items() if k not in edits}
        return batch

    def _ask(self, online: Online, song: Song, sound: Any) -> Suggestion | None:
        service = self._service(online)
        found = service.by_tags(song) if online.musicbrainz else []
        if (
            sound is not None
            and len(sound)
            and not any(s.confidence >= CONFIDENT for s in found)
        ):
            found += [
                replace(heard, changes=_differing(song, heard.changes))
                for heard in service.by_sound(song.duration_ms, sound)
            ]
        return max(found, key=lambda s: s.confidence, default=None)

    def _cover(self, online: Online, song: Song, best: Suggestion) -> str | None:
        if song.has_artwork or not online.covers or best.confidence < CONFIDENT:
            return None
        image = self._service(online).cover(best.release_id)
        return self._images.add(image) if image else None

    def _require_online(self) -> Online:
        online = self.online()
        if not (online.musicbrainz or online.acoustid):
            raise ValueError("Turn on an online service in Settings first.")
        return online

    def _service(self, online: Online) -> Lookup:
        """One for everything, because each keeps its own count of requests."""
        with self._lock:
            if self._lookup is None or self._lookup[0] != online:
                if self._lookup:
                    self._lookup[1].close()
                lookup = Lookup(
                    self._cache,
                    acoustid_key=online.acoustid_key.strip(),
                    acoustid_user_key=online.acoustid_user_key.strip(),
                )
                self._lookup = (online, lookup)
            return self._lookup[1]

    def _library(self) -> list[Song]:
        return [s for s in self._songs.all() if s.in_library and s.problem is None]


def _useful(found: Found) -> bool:
    return bool(found.suggestion.changes or found.cover)


def _differing(song: Song, changes: Mapping[str, str | int]) -> dict[str, str | int]:
    return {name: value for name, value in changes.items() if getattr(song, name) != value}


def _load[T: (Style, Online)](kind: type[T], saved: str | None) -> T:
    """Read saved choices, ignoring any this version doesn't know."""
    values = json.loads(saved) if saved else {}
    hints = get_type_hints(kind)
    known = {
        f.name: values[f.name]
        for f in fields(kind)
        if f.name in values
        and (
            values[f.name] in get_args(hints[f.name])
            if get_args(hints[f.name])
            else isinstance(values[f.name], hints[f.name])
        )
    }
    return kind(**known)
