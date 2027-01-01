"""Works out what a list of edits means for a library, without touching an iPod.

Both gateways use this, so the fake and the real one agree on what is allowed
and on what an edit touches.
"""

import io
from collections.abc import Sequence
from dataclasses import dataclass, fields, replace
from typing import assert_never

from PIL import Image

from redock.engine.contract import (
    DeletePlaylist,
    DeviceEdit,
    DeviceLibrary,
    DevicePlaylist,
    DeviceTrack,
    EditArtwork,
    EditPlays,
    EditPreview,
    EditRating,
    EditTags,
    PutPlaylist,
    RemoveTrack,
    TagChanges,
)

MAX_IMAGE_BYTES = 32 * 1024 * 1024
MAX_IMAGE_SIDE = 8192
MAX_IMAGE_PIXELS = 32 * 1024 * 1024
_NUMBER_LIMITS = {"year": 9999, "track_number": 9999, "disc_number": 999}


@dataclass(frozen=True, slots=True)
class PlannedEdits:
    preview: EditPreview
    """What changes. An edit that asks for what is already there isn't listed.

    Ordinary playlists that lose a removed song are listed. Smart playlists that
    update themselves and new playlists, which have no ID yet, aren't.
    """
    result: DeviceLibrary
    """The library as it should be afterwards. New playlists have negative IDs."""
    artwork: dict[int, bytes | None]
    """New cover for each song that gets one. None removes it."""


def changed_fields(changes: TagChanges) -> dict[str, str | int | bool]:
    """Return only the fields the caller asked to change."""
    values = {item.name: getattr(changes, item.name) for item in fields(changes)}
    return {name: value for name, value in values.items() if value is not None}


def image_problem(image: bytes) -> str | None:
    """Explain why an image can't be a cover, or return None if it can."""
    if len(image) > MAX_IMAGE_BYTES:
        return "The cover image is too large. Choose one under 32 MB."
    try:
        with Image.open(io.BytesIO(image), formats=("JPEG", "PNG")) as opened:
            width, height = opened.size
            too_big = max(width, height) > MAX_IMAGE_SIDE or width * height > MAX_IMAGE_PIXELS
            if not too_big:
                opened.load()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return "The cover image can't be read. Choose a JPEG or PNG file."
    if too_big:
        return "The cover image has too many pixels. Choose a smaller one."
    return None


def _tag_problem(title: str, values: dict[str, str | int | bool]) -> str | None:
    for name, limit in _NUMBER_LIMITS.items():
        value = values.get(name, 0)
        if not isinstance(value, int) or not 0 <= value <= limit:
            label = name.replace("_", " ")
            return f"The {label} for “{title}” must be between 0 and {limit}."
    if "title" in values and not str(values["title"]).strip():
        return f"“{title}” needs a title. Enter one and try again."
    if any(isinstance(value, str) and "\0" in value for value in values.values()):
        return f"A new tag for “{title}” contains a character the iPod can't store."
    return None


def plan_edits(library: DeviceLibrary, edits: Sequence[DeviceEdit]) -> PlannedEdits:
    """Apply edits to a copy of the library and describe the difference."""
    before = {track.track_id: track for track in library.tracks}
    tracks = dict(before)
    lists_before = {item.playlist_id: item for item in library.playlists}
    playlists = dict(lists_before)
    artwork: dict[int, bytes | None] = {}
    removed: set[int] = set()
    edited: set[int] = set()
    problems: list[str] = []

    def find(track_id: int) -> DeviceTrack | None:
        found = tracks.get(track_id)
        if found is None:
            problems.append("A song in this change is no longer on the iPod. Reload the iPod.")
        return found

    for edit in edits:
        match edit:
            case EditTags(track_id, changes):
                edited.add(track_id)
                if track := find(track_id):
                    values = changed_fields(changes)
                    if problem := _tag_problem(track.title, values):
                        problems.append(problem)
                    else:
                        tracks[track_id] = replace(track, **values)  # type: ignore[arg-type]
            case EditRating(track_id, rating):
                edited.add(track_id)
                if track := find(track_id):
                    if 0 <= rating <= 100:
                        tracks[track_id] = replace(track, rating=rating)
                    else:
                        problems.append(
                            f"The rating for “{track.title}” must be from 0 to 5 stars."
                        )
            case EditPlays(track_id, play_count):
                edited.add(track_id)
                if track := find(track_id):
                    tracks[track_id] = replace(track, play_count=max(0, play_count))
            case EditArtwork(track_id, image):
                edited.add(track_id)
                if track := find(track_id):
                    if image is not None and (problem := image_problem(image)):
                        problems.append(f"“{track.title}”: {problem}")
                    else:
                        tracks[track_id] = replace(track, has_artwork=image is not None)
                        artwork[track_id] = image
            case RemoveTrack(track_id):
                find(track_id)
                removed.add(track_id)
            case PutPlaylist():
                _put_playlist(edit, playlists, before, problems)
            case DeletePlaylist(playlist_id):
                if playlists.pop(playlist_id, None) is None:
                    problems.append(
                        "A playlist in this change is no longer on the iPod. Reload the iPod."
                    )
            case _:
                assert_never(edit)

    problems.extend(
        f"“{before[track_id].title}” is both edited and removed. Choose one."
        for track_id in sorted(edited & removed & before.keys())
    )
    asked_lists = [edit for edit in edits if isinstance(edit, PutPlaylist)]
    if any(removed & set(edit.track_ids) for edit in asked_lists):
        problems.append("A playlist includes a song that is being removed. Choose one.")

    for track_id in removed:
        tracks.pop(track_id, None)
        artwork.pop(track_id, None)
    playlists = {
        key: replace(item, track_ids=tuple(t for t in item.track_ids if t not in removed))
        for key, item in playlists.items()
    }
    artwork = {
        key: image
        for key, image in artwork.items()
        if image is not None or before[key].has_artwork
    }
    return PlannedEdits(
        preview=EditPreview(
            edited_track_ids=frozenset(
                key for key, track in tracks.items() if track != before[key]
            )
            | artwork.keys(),
            removed_track_ids=frozenset(removed & before.keys()),
            playlist_ids=frozenset(
                key
                for key, item in lists_before.items()
                if playlists.get(key) != item and not (item.smart and key in playlists)
            ),
            problems=tuple(dict.fromkeys(problems)),
        ),
        result=replace(
            library, tracks=tuple(tracks.values()), playlists=tuple(playlists.values())
        ),
        artwork=artwork,
    )


def _put_playlist(
    edit: PutPlaylist,
    playlists: dict[int, DevicePlaylist],
    tracks: dict[int, DeviceTrack],
    problems: list[str],
) -> None:
    if not edit.name.strip() or "\0" in edit.name:
        problems.append("A playlist needs a name. Enter one and try again.")
        return
    if any(track_id not in tracks for track_id in edit.track_ids):
        problems.append(
            f"The playlist “{edit.name}” includes a song that isn't on the iPod. "
            "Add the song first."
        )
        return
    if edit.playlist_id is None:
        new_id = min((0, *playlists)) - 1
        playlists[new_id] = DevicePlaylist(
            playlist_id=new_id, name=edit.name, track_ids=edit.track_ids
        )
        return
    current = playlists.get(edit.playlist_id)
    if current is None:
        problems.append("A playlist in this change is no longer on the iPod. Reload the iPod.")
    elif current.smart:
        problems.append(
            f"“{current.name}” is a smart playlist, which updates itself. "
            "Make an ordinary playlist instead."
        )
    else:
        playlists[edit.playlist_id] = replace(current, name=edit.name, track_ids=edit.track_ids)
