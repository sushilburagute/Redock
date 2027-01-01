"""A simulated iPod in an ordinary folder, filled the way iTunes leaves one.

It has a signed database, covers, playlists, plays and ratings, and no iOpenPod
sync history. The approach follows `build_device` in iOpenPod's own tests
(tests/iOpenPod/app/services/test_library_resources.py, GPL-3.0-or-later).
"""

import hashlib
import struct
from collections.abc import Sequence
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path

from device_registry import DEFAULT_DEVICE_REGISTRY
from iOpenPod.app.artwork_policy import (
    application_artwork_root_value,
    application_cover_formats,
)
from iPodDB.iTunesDB.writer.signature import verify_hash58
from iPodDB.library import (
    ArtworkAsset,
    ArtworkPixels,
    AudioEncoding,
    FileDependency,
    IPodLibrary,
    Playlist,
    PlaylistKind,
    PlaylistSortOrder,
    SmartField,
    SmartOperator,
    SmartPlaylist,
    SmartRule,
    SmartRuleGroup,
    Track,
    TrackMetadata,
    WriteChecksum,
    WriteResources,
    WriteTarget,
    create_empty_library,
    playlist_entries,
    prepared_audio,
)
from iPodDB.library.file_content import read_content
from storage import HardwareIdentifiers
from storage.testing import VirtualStoragePlatform

from redock.engine.fake import sample_library
from redock.engine.gateway import IOpenPodGateway

GUID = "000A270012345678"
"""Made up. Real iPods have one burned in, and it signs their database."""
DATABASE = "iPod_Control/iTunes/iTunesDB"
PLAY_COUNTS = "iPod_Control/iTunes/Play Counts"
SUPPORTED_MODEL = "MB147"
OTHER_MODEL = "MB565"


def signature_is_valid(database: bytes, firewire_guid: str) -> bool:
    """Recalculate an iPod database's HASH58 signature and compare. Reads only."""
    return bool(verify_hash58(database, bytes.fromhex(firewire_guid)))


@dataclass
class VirtualIPod:
    root: Path
    data_dir: Path
    platform: VirtualStoragePlatform
    gateway: IOpenPodGateway

    def database(self) -> bytes:
        return (self.root / DATABASE).read_bytes()

    def library(self) -> IPodLibrary:
        """Parse the files directly, without the gateway."""
        artwork = (self.root / "iPod_Control/Artwork/ArtworkDB").read_bytes()
        return IPodLibrary.parse(self.database()).with_artwork(artwork)

    def files(self) -> dict[str, tuple[bytes, int]]:
        """Record every file's content and modified time."""
        return {
            path.relative_to(self.root).as_posix(): (
                path.read_bytes(),
                path.stat().st_mtime_ns,
            )
            for path in sorted(self.root.rglob("*"))
            if path.is_file()
        }

    def media(self) -> dict[str, str]:
        return {
            name: hashlib.sha256(data).hexdigest()
            for name, (data, _) in self.files().items()
            if name.startswith("iPod_Control/Music/")
        }

    def write_play_counts(self, rows: Sequence[tuple[int, int | None]]) -> None:
        """Add waiting plays and ratings, one (plays, rating) row per song in order."""
        size = 28
        content = struct.pack("<4sIII", b"mhdp", 96, size, len(rows)).ljust(96, b"\0")
        library = self.library()
        for track, (plays, rating) in zip(library.snapshot.tracks, rows, strict=True):
            kept = track.rating if rating is None else rating
            content += struct.pack("<7I", plays, 0, 0, kept, 0, 0, 0)
        (self.root / PLAY_COUNTS).write_bytes(content)

    def change_outside(self) -> None:
        """Rename the last song behind the gateway's back, as iTunes would."""
        source = IPodLibrary.parse(self.database())
        *others, last = source.snapshot.tracks
        draft = source.begin_draft(
            replace(source.snapshot, tracks=(*others, replace(last, title="Changed outside")))
        )
        result = source.prepare(
            source.analyze(draft, _target(SUPPORTED_MODEL)),
            WriteResources(pending_playback_sidecars=False),
        )
        assert result.prepared is not None, result.issues
        (self.root / DATABASE).write_bytes(result.prepared.itunes)

    def assert_signed(self) -> None:
        assert signature_is_valid(self.database(), GUID)


def _target(model: str) -> WriteTarget:
    profile = next(p for p in DEFAULT_DEVICE_REGISTRY.profiles if p.model_number == model)
    database = profile.capabilities.database
    return WriteTarget(
        checksum=WriteChecksum(database.checksum.value),
        database_version=database.binary_version,
        firewire_guid=bytes.fromhex(GUID),
        cover_formats=application_cover_formats(profile),
        artwork_root_value=application_artwork_root_value(profile),
    )


@cache
def _contents(model: str, count: int) -> dict[str, bytes]:
    """Build the iPod's files once per model and size. Building takes a moment."""
    target = _target(model)
    created = create_empty_library("Test iPod", target, supports_podcasts=True).prepared
    source = IPodLibrary.parse(created.itunes)
    media: dict[str, bytes] = {}
    tracks = []
    for number, sample in enumerate(sample_library(count).tracks, start=1):
        location = f"iPod_Control/Music/F{number % 4:02d}/S{number:03d}.m4a"
        media[location] = f"song {number} ".encode() * 50
        tracks.append(
            Track(
                -number,
                sample.title,
                sample.artist,
                sample.album,
                sample.duration_ms,
                genre=sample.genre,
                year=sample.year,
                track_number=sample.track_number,
                size_bytes=len(media[location]),
                bitrate_kbps=sample.bitrate_kbps,
                play_count=sample.play_count,
                rating=sample.rating,
                # Every album shares one cover, and every fifth song has none.
                artwork_id=0 if number % 5 == 0 else -1 - number % 3,
                album_artist=sample.album_artist,
                metadata=TrackMetadata(
                    file_format="AAC audio file",
                    sample_rate_hz=44100,
                    location=location,
                    composer=sample.composer,
                    compilation=sample.compilation,
                    disc_number=sample.disc_number,
                    sort_artist=sample.artist.removeprefix("The "),
                    comment=f"comment {number}",
                    last_played=1_700_000_000 + number,
                ),
            )
        )
    playlists = (
        Playlist(
            -1,
            "Road trip",
            entries=playlist_entries((-1, -2, -3, -1)),
            sort_order=PlaylistSortOrder.MANUAL,
        ),
        Playlist(
            -2,
            "Five stars",
            kind=PlaylistKind.SMART,
            entries=playlist_entries(t.track_id for t in tracks if t.rating == 100),
            smart=SmartPlaylist(
                SmartRuleGroup(rules=(SmartRule(SmartField.RATING, SmartOperator.IS, 100),))
            ),
        ),
    )
    draft = source.begin_draft(
        replace(
            source.snapshot,
            tracks=tuple(tracks),
            playlists=(*source.snapshot.playlists, *playlists),
        )
    )
    colors = ((200, 40, 40), (40, 200, 40), (40, 40, 200))
    result = source.prepare(
        source.analyze(draft, target),
        WriteResources(
            media=tuple(
                prepared_audio(
                    track.track_id,
                    FileDependency(
                        track.metadata.location,
                        track.size_bytes,
                        hashlib.sha256(media[track.metadata.location]).hexdigest(),
                    ),
                    AudioEncoding.AAC,
                    audiobook=False,
                )
                for track in tracks
            ),
            artwork=tuple(
                ArtworkAsset(-1 - index, ArtworkPixels(8, 8, bytes(color) * 64))
                for index, color in enumerate(colors)
            ),
            file_inventory=(),
            pending_playback_sidecars=False,
        ),
    )
    prepared = result.prepared
    assert prepared is not None, result.issues
    return {
        DATABASE: prepared.itunes,
        "iPod_Control/Artwork/ArtworkDB": prepared.artwork,
        "iPod_Control/Device/SysInfo": (
            f"ModelNumStr: {model}\nFirewireGuid: {GUID}\nvisibleBuildID: 1.1.2\n"
        ).encode(),
        **{
            file.relative_path: read_content(file.data, 0, len(file.data))
            for file in prepared.artwork_files
        },
        **media,
    }


def build_ipod(folder: Path, *, model: str = SUPPORTED_MODEL, count: int = 12) -> VirtualIPod:
    root = folder / "ipod"
    for name, data in _contents(model, count).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    platform = VirtualStoragePlatform()
    platform.add_volume(
        root, identifiers=HardwareIdentifiers(usb_vendor_id=0x05AC, transport_serial=GUID)
    )
    data_dir = folder / "data"
    return VirtualIPod(
        root, data_dir, platform, IOpenPodGateway(platform=lambda: platform, data_dir=data_dir)
    )
