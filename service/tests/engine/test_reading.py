"""Opening an iPod never changes it."""

from pathlib import Path
from threading import Event

import pytest
from iOpenPod.app.services.device_coordinator import DeviceCoordinator
from storage import AccessMode, FilesystemSession

from redock.engine.contract import EditRating, EngineError
from redock.engine.gateway import IOpenPodGateway
from redock.engine.iopenpod.guard import UnapprovedWriteError
from redock.platform.words import APPLES_APP
from tests.engine.virtual_ipod import GUID, VirtualIPod


def load(ipod: VirtualIPod):  # type: ignore[no-untyped-def]
    (found,) = ipod.gateway.discover()
    return ipod.gateway.load(found.device_id)


def test_reading_repeatedly_writes_nothing(
    ipod: VirtualIPod, monkeypatch: pytest.MonkeyPatch
) -> None:
    ipod.write_play_counts([(2, 80)] + [(0, None)] * 11)
    before = ipod.files()

    def forbidden(*_args: object, **_options: object) -> None:
        raise AssertionError("reading started a write")

    for name in (
        "execute_transaction",
        "validate_transaction",
        "atomic_write",
        "replace_with_recovery",
        "create_directory",
        "delete_unrecoverably",
        "set_volume_label",
        "_writer_lease",
    ):
        assert hasattr(FilesystemSession, name)
        monkeypatch.setattr(FilesystemSession, name, forbidden)
    monkeypatch.setattr(DeviceCoordinator, "save_library", forbidden)

    for _ in range(3):
        library = load(ipod)
        ipod.gateway.artwork(library.tracks[0].track_id)
        ipod.gateway.preview_edits([EditRating(library.tracks[1].track_id, 20)])
    assert ipod.files() == before
    assert not (ipod.data_dir / "recovery").exists()


def test_the_engine_cannot_write_while_reading(ipod: VirtualIPod) -> None:
    load(ipod)
    coordinator = ipod.gateway._coordinator()
    mounted = coordinator.records()[0].mounted_volume
    with pytest.raises(UnapprovedWriteError):
        coordinator._storage.open_session(mounted, access=AccessMode.READ_WRITE)
    with pytest.raises(UnapprovedWriteError):
        coordinator.save_library(None, None, None, Event())


def test_engine_defaults_that_write_are_overridden(ipod: VirtualIPod) -> None:
    """Ask for the engine's own defaults, as its recovery code does."""
    ipod.write_play_counts([(1, None)] * 12)
    before = ipod.files()
    load(ipod)
    coordinator = ipod.gateway._coordinator()
    coordinator.select_device(
        coordinator.records()[0].candidate.id,
        reconcile_metadata=True,
        reconcile_sidecars=True,
        initialize_missing=True,
    )
    assert ipod.files() == before


def test_waiting_plays_and_ratings_are_shown(ipod: VirtualIPod) -> None:
    saved = load(ipod)
    ipod.write_play_counts([(3, 80), (0, None)] + [(1, None)] * 10)
    shown = load(ipod)
    first, second, third = shown.tracks[:3]
    assert (first.play_count, first.pending_plays, first.rating) == (
        saved.tracks[0].play_count + 3,
        3,
        80,
    )
    assert second == saved.tracks[1]
    assert third.pending_plays == 1
    assert shown.fingerprint != saved.fingerprint


def test_the_device_id_hides_the_serial_number(ipod: VirtualIPod) -> None:
    device = load(ipod).device
    assert GUID.lower() not in repr(device).lower()
    assert device.name == "Test iPod"
    assert (device.model_number, device.firmware) == ("MB147", "1.1.2")


def test_artwork_is_read_from_the_ipod(ipod: VirtualIPod) -> None:
    library = load(ipod)
    with_cover = next(track for track in library.tracks if track.has_artwork)
    without = next(track for track in library.tracks if not track.has_artwork)
    cover = ipod.gateway.artwork(with_cover.track_id)
    assert cover is not None
    assert cover.startswith(b"\xff\xd8")
    assert ipod.gateway.artwork(without.track_id) is None


def test_an_ipod_without_a_library_explains_itself(ipod: VirtualIPod) -> None:
    (ipod.root / "iPod_Control/iTunes/iTunesDB").unlink()
    before = ipod.files()
    (found,) = ipod.gateway.discover()
    assert found.problem is not None
    assert APPLES_APP in found.problem
    with pytest.raises(EngineError, match=APPLES_APP):
        ipod.gateway.load(found.device_id)
    assert ipod.files() == before


def test_a_damaged_library_is_explained(ipod: VirtualIPod) -> None:
    (ipod.root / "iPod_Control/iTunes/iTunesDB").write_bytes(b"mhbd" + b"\0" * 400)
    (found,) = ipod.gateway.discover()
    with pytest.raises(EngineError, match="can't be read"):
        ipod.gateway.load(found.device_id)


def test_creating_the_gateway_does_not_look_at_any_drive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden() -> None:
        raise AssertionError("looked at this PC's drives")

    monkeypatch.setattr("storage.platform.native.native_platform_adapter", forbidden)
    gateway = IOpenPodGateway.create(tmp_path / "data")
    with pytest.raises(EngineError, match="No iPod is loaded"):
        gateway.preview_edits([])
    gateway.close()
    assert not (tmp_path / "data").exists()
