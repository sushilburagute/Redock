"""Adds an exact list of approved files, using the engine's sync without its choices."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from threading import Event
from typing import Any

from iOpenPod.app.host_media_fingerprint import FpcalcError
from iOpenPod.app.host_media_library import (
    HostArtworkKind,
    HostMediaFileKind,
    HostMediaLibrary,
    HostMediaScanner,
)
from iOpenPod.app.library_sync_helper import LibrarySyncHelperError, read_sync_history
from iOpenPod.app.library_write import LibraryPreparationRequest, PreparationCancelledError
from iOpenPod.app.models.device import ActiveIPod
from iOpenPod.app.sync_execution import (
    SyncExecutionRequest,
    SyncExecutionResult,
    SyncExecutor,
    SyncOptions,
)
from iOpenPod.app.sync_plan import (
    SyncPlan,
    SyncPlanAction,
    SyncPlanBasis,
    SyncPlanItem,
    host_path_identity,
    prepare_sync_plan,
)
from iOpenPod.app.track_conversion import reclassify_track
from iPodDB.library import MediaType, Track
from storage import HostPath, StorageError
from storage.host_input import resolve_host_selection

from redock.engine.contract import EngineError, MediaKind, NewFile, VideoDetails
from redock.engine.iopenpod.guard import GuardedCoordinator

FindTool = Callable[[str], Any]

_VIDEO_TYPES = {
    MediaKind.MOVIE: MediaType.VIDEO,
    MediaKind.TV_SHOW: MediaType.TV_SHOW,
    MediaKind.MUSIC_VIDEO: MediaType.MUSIC_VIDEO,
}


class _NoFingerprint:
    """Skips audio fingerprints. Redock has already decided which files to add."""

    def fingerprint(self, _path: HostPath, **_options: Any) -> str:
        raise FpcalcError("not needed")


@dataclass(slots=True)
class Addition:
    """One approved batch of files on its way to the iPod."""

    keys: dict[str, str]
    """Path identity of each file, and the key the caller gave it."""
    names: dict[str, str]
    host: HostMediaLibrary
    locations: dict[str, str] = field(default_factory=dict)
    """Where each prepared file goes on the iPod, and the path identity it came from."""

    def keep_only_new_songs(
        self, request: LibraryPreparationRequest
    ) -> LibraryPreparationRequest:
        """Drop the engine's own improvements to songs already on the iPod.

        Its sync also resets playback settings on existing videos and adds missing
        podcast covers, which nobody approved.
        """
        source = request.source.library
        known = {track.track_id for track in source.tracks}
        new = tuple(t for t in request.snapshot.tracks if t.track_id not in known)
        used = {track.artwork_id for track in new}
        self.locations.clear()
        self.locations.update(
            (item.media.file.relative_path, host_path_identity(item.display_path))
            for item in request.media
        )
        return replace(
            request,
            snapshot=replace(source, tracks=(*source.tracks, *new)),
            delete_omissions=False,
            artwork=tuple(asset for asset in request.artwork if asset.artwork_id in used),
            artwork_dependencies=(),
            normalize_podcasts=False,
        )

    def song_named(self, shown: str) -> str:
        """The file's own name, for what the engine calls it: a name, or a place on the iPod."""
        place = shown.replace("\\", "/")
        identity = self.locations.get(place) or next(
            (i for where, i in self.locations.items() if place and where.endswith(place)), ""
        )
        return self.names.get(identity, "")

    def missing(self) -> list[str]:
        """Name the files the engine failed to prepare."""
        ready = set(self.locations.values())
        return [name for identity, name in self.names.items() if identity not in ready]


def _with_video_details(track: Track, video: VideoDetails) -> Track:
    try:
        track = reclassify_track(track, _VIDEO_TYPES[video.kind])
    except (KeyError, ValueError) as error:
        raise EngineError(
            f"“{track.title}” can't be added as that kind of video. Choose another kind."
        ) from error
    return replace(
        track,
        show=video.show or track.show,
        season_number=video.season or track.season_number,
        episode_number=video.episode or track.episode_number,
    )


def read_files(files: Sequence[NewFile], cancel: Event, find_tool: FindTool) -> Addition:
    """Read tags from exactly these files. Folders are never searched for more songs."""

    def checkpoint() -> None:
        if cancel.is_set():
            raise PreparationCancelledError

    paths: dict[str, HostPath] = {}
    keys: dict[str, str] = {}
    videos: dict[str, VideoDetails] = {}
    for item in files:
        try:
            if not item.path.is_file():
                raise FileNotFoundError(item.path)
            resolved = resolve_host_selection(HostPath(item.path.absolute()))
        except (OSError, StorageError) as error:
            raise EngineError(
                f"“{item.path.name}” can't be found. Check that it still exists."
            ) from error
        identity = host_path_identity(str(resolved))
        if identity in keys or item.key in keys.values():
            raise EngineError("The same file is listed twice. Add each file once.")
        paths[identity], keys[identity] = resolved, item.key
        if item.video is not None:
            videos[identity] = item.video

    scanner = HostMediaScanner(fingerprinter=_NoFingerprint(), find_tool=find_tool)
    pending = scanner.scan((), files=tuple(paths.values()), checkpoint=checkpoint)
    host = scanner.complete(pending, frozenset(), checkpoint=checkpoint)
    found = {
        host_path_identity(str(source.path))
        for source in host.sources
        if source.kind in (HostMediaFileKind.AUDIO, HostMediaFileKind.VIDEO)
    }
    names = {identity: Path(str(path)).name for identity, path in paths.items()}
    for identity, name in names.items():
        if identity not in found:
            raise EngineError(f"“{name}” can't be played on an iPod. Use MP3 or M4A.")

    # A cover.jpg beside a song may belong to another album, so only use covers
    # stored inside the files.
    embedded = {
        source.artwork_id
        for source in host.artwork_sources
        if source.kind is HostArtworkKind.EMBEDDED
    }
    tracks = []
    for original in host.snapshot.tracks:
        track = original
        if track.artwork_id not in embedded:
            track = replace(track, artwork_id=0)
        video = videos.get(host_path_identity(track.metadata.location))
        if video is not None:
            track = _with_video_details(track, video)
        tracks.append(track)
    host = replace(host, snapshot=replace(host.snapshot, tracks=tuple(tracks)))
    return Addition(keys, names, host)


def _plan(addition: Addition, active: ActiveIPod, history: Any) -> SyncPlan:
    """Plan to add every file, and nothing else.

    Never uses the engine's `select_sync_plan`, which turns songs that weren't
    selected into removals.
    """
    comparison = prepare_sync_plan(addition.host, history, active.library)
    items: list[SyncPlanItem] = []
    for item in comparison.items:
        if item.host_path is None:
            continue
        if item.ipod_id is not None:
            raise EngineError(
                f"“{Path(item.host_path).name}” is already on the iPod. "
                "Remove it from the iPod first to add it again."
            )
        items.append(replace(item, action=SyncPlanAction.ADD, basis=SyncPlanBasis.HOST_ONLY))
    return SyncPlan(tuple(items))


def add(
    coordinator: GuardedCoordinator,
    active: ActiveIPod,
    addition: Addition,
    find_tool: FindTool,
    progress: Callable[[Any], None],
    cancel: Event,
) -> SyncExecutionResult:
    try:
        with coordinator.sync_session(active) as session:
            history = read_sync_history(session, active.library)
    except LibrarySyncHelperError as error:
        raise EngineError(
            "iOpenPod's sync history on this iPod is damaged. "
            "Open the iPod once in iOpenPod to repair it, then try again."
        ) from error
    request = SyncExecutionRequest(
        _plan(addition, active, history),
        addition.host,
        history,
        active,
        0,
        0,
        options=SyncOptions(analyze_for_genius=False, scrobble=False),
        reconcile_playlists=False,
    )
    executor = SyncExecutor(coordinator, find_tool=find_tool)
    return executor.execute(request, progress, cancel)
