"""Turns engine records into the plain values in the contract."""

import hashlib

from iOpenPod.app.models.device import DeviceReadiness
from iPodDB.library import LibrarySnapshot, Playlist, PlaylistKind, Track

from redock.engine.contract import (
    DeviceInfo,
    DevicePlaylist,
    DeviceTrack,
    MediaKind,
)
from redock.platform.words import APPLES_APP

_PROBLEMS = {
    DeviceReadiness.UNKNOWN: "Redock can't tell which iPod this is. Unplug it and reconnect.",
    DeviceReadiness.AMBIGUOUS: (
        "Redock can't tell which iPod this is. Unplug it and reconnect."
    ),
    DeviceReadiness.CONFLICTING: (
        "This iPod reports two different models. Unplug it and reconnect."
    ),
    DeviceReadiness.RECOVERY_MODE: (
        f"This iPod is in recovery mode. Restore it with {APPLES_APP}, then reconnect it."
    ),
    DeviceReadiness.DATABASE_MISSING: (
        f"This iPod has no music library yet. Set it up in {APPLES_APP}, then reconnect it."
    ),
    DeviceReadiness.DATABASE_INITIALIZABLE: (
        f"This iPod has no music library yet. Set it up in {APPLES_APP}, then reconnect it."
    ),
    DeviceReadiness.DATABASE_UNSUPPORTED: (
        f"This iPod's library is in a format Redock can't read. Sync it once with {APPLES_APP}."
    ),
    DeviceReadiness.INSPECTION_FAILED: (
        "Redock couldn't read this iPod. Unplug it, reconnect it and try again."
    ),
    DeviceReadiness.SYNC_RECOVERY_REQUIRED: (
        "A change to this iPod was interrupted. Choose how to recover it."
    ),
}


def _strongest(identifiers: tuple[object, ...]) -> str:
    """Return the value from the most trustworthy source."""
    best = max(identifiers, key=lambda item: item.authority, default=None)  # type: ignore[attr-defined]
    return "" if best is None else str(best.value).strip()  # type: ignore[attr-defined]


def device_id(record: object) -> str:
    """Return an ID that stays the same for one iPod and hides its serial number."""
    evidence = record.device_evidence  # type: ignore[attr-defined]
    identity = (
        _strongest(evidence.transport_serials).lower().removeprefix("0x")
        or _strongest(evidence.product_serials)
        or str(record.mounted_volume.volume.id.value)  # type: ignore[attr-defined]
    )
    return hashlib.sha256(f"redock-ipod:{identity}".encode()).hexdigest()[:16]


def device_info(record: object, name: str = "") -> DeviceInfo:
    candidate = record.candidate  # type: ignore[attr-defined]
    profile = candidate.profile
    return DeviceInfo(
        device_id=device_id(record),
        name=name.strip() or candidate.display_name,
        model_number=candidate.model_number,
        generation=candidate.profile_name,
        firmware=_strongest(record.device_evidence.firmware_versions),  # type: ignore[attr-defined]
        mount_point=str(record.mounted_volume.mount_point.path),  # type: ignore[attr-defined]
        capacity_bytes=candidate.total_bytes,
        free_bytes=candidate.available_bytes,
        supported=profile is not None
        and (profile.family, profile.generation) == ("iPod Classic", "6th Gen"),
        problem=_PROBLEMS.get(candidate.readiness),
    )


def device_track(track: Track, saved_plays: int | None = None) -> DeviceTrack:
    """Convert a song. `saved_plays` is its play count without the pending ones."""
    return DeviceTrack(
        track_id=track.track_id,
        title=track.title,
        artist=track.artist,
        album=track.album,
        album_artist=track.album_artist,
        composer=track.metadata.composer,
        genre=track.genre,
        year=track.year,
        track_number=track.track_number,
        disc_number=track.metadata.disc_number,
        compilation=track.metadata.compilation,
        duration_ms=track.length_ms,
        bitrate_kbps=track.bitrate_kbps,
        size_bytes=track.size_bytes,
        play_count=track.play_count,
        pending_plays=0 if saved_plays is None else track.play_count - saved_plays,
        rating=track.rating,
        kind=MediaKind(track.media_kind.value),
        has_artwork=track.artwork_id != 0,
        location=track.metadata.location.replace("\\", "/"),
        last_played=track.metadata.last_played,
        skips=track.metadata.skip_count,
    )


def shown(playlist: Playlist) -> bool:
    """Whether the owner would recognize this as one of their playlists."""
    return not playlist.system_managed and playlist.kind is not PlaylistKind.FOLDER


def device_playlists(snapshot: LibrarySnapshot) -> tuple[DevicePlaylist, ...]:
    return tuple(
        DevicePlaylist(
            playlist_id=playlist.playlist_id,
            name=playlist.name,
            track_ids=playlist.track_ids,
            smart=playlist.kind is not PlaylistKind.PLAYLIST,
        )
        for playlist in snapshot.playlists
        if shown(playlist)
    )
