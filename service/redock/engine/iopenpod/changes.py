"""Builds the library Redock wants, and checks what the engine prepared against it."""

import hashlib
import io
import logging
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from iOpenPod.app.library_write import LibraryPreparationRequest, LibraryReview
from iOpenPod.app.media.image_pixels import rgb_image
from iOpenPod.app.models.device import ActiveIPod
from iPodDB.library import (
    ArtworkAsset,
    ArtworkPixels,
    IssueSeverity,
    LibrarySnapshot,
    Playlist,
    PlaylistEntry,
    PlaylistKind,
    PlaylistSortOrder,
    Track,
    TrackEditError,
    TrackFieldEdit,
    edit_track_metadata,
    playlist_entries,
)
from PIL import Image, ImageOps

from redock.engine.contract import (
    DeletePlaylist,
    DeviceEdit,
    DeviceTrack,
    EditPlays,
    EditRating,
    EditTags,
    EngineError,
    PutPlaylist,
    RemoveTrack,
)
from redock.engine.edits import PlannedEdits, changed_fields
from redock.engine.iopenpod.convert import device_playlists, device_track, shown
from redock.engine.iopenpod.guard import SaveCheck, UnapprovedWriteError

logger = logging.getLogger(__name__)

_FIELDS = {
    "composer": "metadata.composer",
    "disc_number": "metadata.disc_number",
    "compilation": "metadata.compilation",
}
_SORT_FIELDS = {
    "title": "metadata.sort_title",
    "artist": "metadata.sort_artist",
    "album": "metadata.sort_album",
    "album_artist": "metadata.sort_album_artist",
    "composer": "metadata.sort_composer",
}


def _pixels(image: bytes) -> ArtworkPixels:
    with Image.open(io.BytesIO(image), formats=("JPEG", "PNG")) as opened:
        picture = rgb_image(ImageOps.exif_transpose(opened))
        return ArtworkPixels(picture.width, picture.height, picture.tobytes())


def _edit_tags(track: Track, edit: EditTags) -> Track:
    values = changed_fields(edit.changes)
    fields = [TrackFieldEdit(_FIELDS.get(name, name), value) for name, value in values.items()]
    current = device_track(track)
    # The iPod sorts by these hidden copies, so an old one would keep the song
    # listed under its old name. Without one, it sorts by the visible field.
    fields.extend(
        TrackFieldEdit(hidden, "")
        for name, hidden in _SORT_FIELDS.items()
        if name in values
        and values[name] != getattr(current, name)
        and getattr(track.metadata, hidden.removeprefix("metadata."))
    )
    try:
        return edit_track_metadata(track, tuple(fields))
    except TrackEditError as error:
        logger.warning("Rejected tag edit: %s", error)
        raise EngineError(
            f"The iPod can't store the new tags for “{track.title}”. Shorten or change them."
        ) from error


def build_request(
    active: ActiveIPod, edits: Sequence[DeviceEdit], planned: PlannedEdits
) -> LibraryPreparationRequest:
    """Describe the edited library to the engine. Touches only what the edits name."""
    tracks = {track.track_id: track for track in active.library.tracks}
    playlists = {playlist.playlist_id: playlist for playlist in active.library.playlists}
    for edit in edits:
        match edit:
            case EditTags():
                tracks[edit.track_id] = _edit_tags(tracks[edit.track_id], edit)
            case EditRating():
                tracks[edit.track_id] = replace(tracks[edit.track_id], rating=edit.rating)
            case EditPlays():
                tracks[edit.track_id] = replace(
                    tracks[edit.track_id], play_count=max(0, edit.play_count)
                )
            case PutPlaylist():
                _put_playlist(playlists, edit)
            case DeletePlaylist():
                if playlists[edit.playlist_id].kind is PlaylistKind.GENIUS:
                    raise EngineError(
                        "The iPod manages its Genius playlists. Delete this one on the iPod."
                    )
                del playlists[edit.playlist_id]

    artwork: dict[str, ArtworkAsset] = {}
    for track_id, image in planned.artwork.items():
        artwork_id = 0
        if image is not None:
            digest = hashlib.sha256(image).hexdigest()
            if digest not in artwork:
                artwork[digest] = ArtworkAsset(-len(artwork) - 1, _pixels(image))
            artwork_id = artwork[digest].artwork_id
        tracks[track_id] = replace(tracks[track_id], artwork_id=artwork_id)

    removed = planned.preview.removed_track_ids
    for playlist_id, playlist in playlists.items():
        if removed.intersection(playlist.track_ids):
            kept = tuple(e for e in playlist.entries if e.track_id not in removed)
            playlists[playlist_id] = replace(playlist, entries=kept)
    return LibraryPreparationRequest(
        replace(
            active.library,
            tracks=tuple(t for key, t in tracks.items() if key not in removed),
            playlists=tuple(playlists.values()),
        ),
        active,
        0,
        0,
        # Leaving something out normally means nothing. Only these edits delete.
        delete_omissions=any(isinstance(e, RemoveTrack | DeletePlaylist) for e in edits),
        discard_removed_track_media=bool(removed),
        artwork=tuple(artwork.values()),
    )


def _put_playlist(playlists: dict[int, Playlist], edit: PutPlaylist) -> None:
    if edit.playlist_id is None:
        new_id = min((0, *playlists)) - 1
        playlists[new_id] = Playlist(
            new_id,
            edit.name,
            entries=playlist_entries(edit.track_ids),
            sort_order=PlaylistSortOrder.MANUAL,
        )
        return
    current = playlists[edit.playlist_id]
    entries: tuple[PlaylistEntry, ...] = current.entries
    order = current.sort_order
    if edit.track_ids != current.track_ids:
        entries = playlist_entries(edit.track_ids, current.entries)
        order = PlaylistSortOrder.MANUAL
    playlists[edit.playlist_id] = replace(
        current, name=edit.name, entries=entries, sort_order=order
    )


def _mismatch(what: str) -> UnapprovedWriteError:
    logger.error("Refused a prepared change: %s", what)
    return UnapprovedWriteError(
        "The prepared change doesn't match what you approved, so Redock stopped. "
        "The songs on the iPod weren't changed. Reload the iPod and try again. "
        f"({what})"
    )


def _same_song(before: Track, after: Track) -> bool:
    """Compare everything except the engine's own links between records."""
    return bool(
        replace(before, ipod=None, artwork_id=0) == replace(after, ipod=None, artwork_id=0)
        and (before.artwork_id != 0) == (after.artwork_id != 0)
    )


def _deleted_files(review: LibraryReview) -> set[str]:
    return {change.path for change in review.file_changes if change.action == "delete"}


def _hidden_playlists(snapshot: LibrarySnapshot) -> set[int]:
    return {item.playlist_id for item in snapshot.playlists if not shown(item)}


def check_edits(planned: PlannedEdits) -> SaveCheck:
    """Approve only the exact edits that were asked for."""
    want = {track.track_id: track for track in planned.result.tracks}
    touched = planned.preview.edited_track_ids
    removed = planned.preview.removed_track_ids

    def check(expected: ActiveIPod, review: LibraryReview) -> None:
        before: dict[int, Track] = {t.track_id: t for t in expected.library.tracks}
        after: dict[int, Track] = {t.track_id: t for t in _prepared(review).tracks}
        if before.keys() - after.keys() != removed or after.keys() - before.keys():
            raise _mismatch("songs removed or added")
        for track_id, track in after.items():
            asked = replace(want[track_id], pending_plays=0)
            if device_track(track) != asked:
                raise _mismatch(f"song {track_id}")
            if track_id not in touched and not _same_song(before[track_id], track):
                raise _mismatch(f"hidden details of song {track_id}")
        kept = {t.metadata.location for t in after.values()}
        allowed = {before[track_id].metadata.location for track_id in removed} - kept
        if not _deleted_files(review) <= allowed:
            raise _mismatch("files to delete")
        _check_playlists(planned, expected.library, _prepared(review))

    return check


def _check_playlists(
    planned: PlannedEdits, before: LibrarySnapshot, after: LibrarySnapshot
) -> None:
    def content(name: str, track_ids: tuple[int, ...], smart: bool) -> tuple[object, ...]:
        # Smart playlists refill themselves on every save.
        return (name, None if smart else track_ids, smart)

    want = {
        p.playlist_id: content(p.name, p.track_ids, p.smart) for p in planned.result.playlists
    }
    have = {
        p.playlist_id: content(p.name, p.track_ids, p.smart) for p in device_playlists(after)
    }
    new = Counter(value for key, value in want.items() if key < 0)
    known = {p.playlist_id for p in before.playlists}
    if Counter(value for key, value in have.items() if key not in known) != new:
        raise _mismatch("new playlists")
    saved = {p.playlist_id: p for p in device_playlists(before)}
    deleted = planned.preview.playlist_ids - want.keys()
    for playlist_id, playlist in saved.items():
        if playlist_id in deleted:
            expected = None
        else:
            # On-The-Go playlists appear when plays are merged, after planning.
            expected = want.get(
                playlist_id, content(playlist.name, playlist.track_ids, playlist.smart)
            )
        if have.get(playlist_id) != expected:
            raise _mismatch(f"playlist {playlist_id}")
    if _hidden_playlists(before) != _hidden_playlists(after):
        raise _mismatch("the iPod's own playlists")


def check_plays_only(tracks: Sequence[DeviceTrack]) -> SaveCheck:
    """Approve saving waiting plays and ratings, and nothing else."""
    want = [replace(track, pending_plays=0) for track in tracks]

    def check(_expected: ActiveIPod, review: LibraryReview) -> None:
        if [device_track(track) for track in _prepared(review).tracks] != want:
            raise _mismatch("recent plays")
        if _deleted_files(review):
            raise _mismatch("files to delete")

    return check


def check_additions(locations: dict[str, str], count: int) -> SaveCheck:
    """Approve new songs only. `locations` maps each new file to its source."""

    def check(expected: ActiveIPod, review: LibraryReview) -> None:
        before: dict[int, Track] = {t.track_id: t for t in expected.library.tracks}
        after: dict[int, Track] = {t.track_id: t for t in _prepared(review).tracks}
        new = [track for key, track in after.items() if key not in before]
        if len(new) != count or {t.metadata.location for t in new} != locations.keys():
            raise _mismatch("songs to add")
        if any(
            key not in after or not _same_song(track, after[key])
            for key, track in before.items()
        ):
            raise _mismatch("songs already on the iPod")
        if _deleted_files(review):
            raise _mismatch("files to delete")
        smart = {p.playlist_id for p in device_playlists(expected.library) if p.smart}
        was, now = (
            {
                p.playlist_id: (p.name, None if p.playlist_id in smart else p.track_ids)
                for p in device_playlists(library)
            }
            for library in (expected.library, _prepared(review))
        )
        if was != now:
            raise _mismatch("playlists")

    return check


def _prepared(review: LibraryReview) -> LibrarySnapshot:
    if review.result.prepared is None:
        raise _mismatch("nothing was prepared")
    return review.result.prepared.snapshot


def first_problem(issues: Sequence[Any]) -> str:
    """Explain the engine's first error and keep the technical details in the log."""
    errors = [issue for issue in issues if issue.severity is IssueSeverity.ERROR]
    for issue in errors:
        logger.warning("Engine: %s: %s %s", issue.code, issue.message, issue.detail)
    codes = {issue.code for issue in errors}
    if "resources.insufficient_space" in codes or any(
        "space" in issue.detail.lower() for issue in errors
    ):
        return "There isn't enough free space on the iPod. Remove some songs and try again."
    if "sync.tools_unavailable" in codes:
        return "FFmpeg is needed to add songs. Install it, restart Redock and try again."
    reason = errors[0].code if errors else "unknown"
    return f"Redock couldn't prepare the change. Reload the iPod and try again. ({reason})"
