"""Backing up a whole iPod and restoring it. The first tests run on both gateways."""

import contextlib
import json
import os
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import Any

import pytest
from storage import HardwareIdentifiers

from redock.engine.contract import (
    BackupInfo,
    BackupStoppedError,
    DeviceGoneError,
    DeviceLibrary,
    EditRating,
    EditTags,
    EngineError,
    Outcome,
    OutcomeStatus,
    Progress,
    RemoveTrack,
    TagChanges,
)
from redock.engine.errors import RecoveryNeededError
from redock.engine.fake import FakeGateway, sample_device, sample_library
from redock.engine.gateway import IOpenPodGateway
from tests.engine.rig import Rig
from tests.engine.virtual_ipod import DATABASE, GUID, VirtualIPod, build_ipod

OTHER_GUID = "000A270087654321"


def ignore(_progress: Progress) -> None:
    pass


def music(library: DeviceLibrary) -> tuple[object, ...]:
    return library.tracks, library.playlists


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    made = tmp_path / "backups"
    made.mkdir()
    return made


# Both gateways


def test_a_backup_brings_back_edited_and_removed_songs(rig: Rig, folder: Path) -> None:
    before = rig.gateway.load(rig.device_id)
    seen: list[Progress] = []
    made = rig.gateway.back_up(folder, seen.append, Event())
    assert seen
    assert made.complete
    assert not made.before_restore
    assert made.device_id == rig.device_id
    assert made.device_name == before.device.name
    assert made.songs == len(before.tracks)
    assert made.size_bytes > 0
    assert made.created > 1_700_000_000
    assert rig.gateway.list_backups(folder) == [made]

    first, second = before.tracks[:2]
    edits = [EditTags(first.track_id, TagChanges(title="Wrong")), RemoveTrack(second.track_id)]
    assert rig.gateway.apply_edits(edits, ignore, Event()).status is OutcomeStatus.SAVED
    edited = rig.gateway.load(rig.device_id)

    outcome = rig.gateway.restore(folder, made.backup_id, ignore, Event())
    assert outcome.status is OutcomeStatus.SAVED, outcome.message
    assert music(rig.gateway.load(rig.device_id)) == music(before)

    # The restore itself can be taken back.
    automatic = rig.gateway.list_backups(folder)[0]
    assert automatic.before_restore
    outcome = rig.gateway.restore(folder, automatic.backup_id, ignore, Event())
    assert outcome.status is OutcomeStatus.SAVED, outcome.message
    assert music(rig.gateway.load(rig.device_id)) == music(edited)


def test_an_unchanged_ipod_keeps_its_latest_backup(rig: Rig, folder: Path) -> None:
    track = rig.gateway.load(rig.device_id).tracks[0]
    first = rig.gateway.back_up(folder, ignore, Event())
    assert rig.gateway.back_up(folder, ignore, Event()) == first
    rig.gateway.apply_edits(
        [EditRating(track.track_id, 20 if track.rating != 20 else 40)], ignore, Event()
    )
    second = rig.gateway.back_up(folder, ignore, Event())
    assert rig.gateway.list_backups(folder) == [second, first]


def test_restoring_what_is_already_there_changes_nothing(rig: Rig, folder: Path) -> None:
    before = rig.gateway.load(rig.device_id)
    made = rig.gateway.back_up(folder, ignore, Event())
    outcome = rig.gateway.restore(folder, made.backup_id, ignore, Event())
    assert outcome.status is OutcomeStatus.UNCHANGED
    assert music(rig.gateway.load(rig.device_id)) == music(before)
    # The automatic copy is deleted one day, so it doesn't count as the owner's backup.
    assert not rig.gateway.back_up(folder, ignore, Event()).before_restore


def test_a_stopped_backup_leaves_nothing(rig: Rig, folder: Path) -> None:
    rig.gateway.load(rig.device_id)
    cancel = Event()
    with pytest.raises(BackupStoppedError):
        rig.gateway.back_up(folder, lambda _: cancel.set(), cancel)
    assert rig.gateway.list_backups(folder) == []


def test_a_restore_stopped_at_once_changes_nothing(rig: Rig, folder: Path) -> None:
    before = rig.gateway.load(rig.device_id)
    made = rig.gateway.back_up(folder, ignore, Event())
    cancel = Event()
    cancel.set()
    outcome = rig.gateway.restore(folder, made.backup_id, ignore, cancel)
    assert outcome.status is OutcomeStatus.UNCHANGED
    assert music(rig.gateway.load(rig.device_id)) == music(before)


def test_a_missing_folder_is_explained(rig: Rig, tmp_path: Path) -> None:
    rig.gateway.load(rig.device_id)
    missing = tmp_path / "missing"
    for action in (
        lambda: rig.gateway.back_up(missing, ignore, Event()),
        lambda: rig.gateway.list_backups(missing),
        lambda: rig.gateway.restore(missing, "any", ignore, Event()),
    ):
        with pytest.raises(EngineError, match="can't be found"):
            action()
    assert not missing.exists()


def test_an_unknown_backup_is_explained(rig: Rig, folder: Path) -> None:
    rig.gateway.load(rig.device_id)
    for backup_id in ("no-such-backup", "../../evil~x", ""):
        with pytest.raises(EngineError, match="isn't in this folder"):
            rig.gateway.restore(folder, backup_id, ignore, Event())


def test_backup_needs_a_loaded_and_connected_ipod(rig: Rig, folder: Path) -> None:
    with pytest.raises(EngineError, match="loaded"):
        rig.gateway.back_up(folder, ignore, Event())
    rig.gateway.load(rig.device_id)
    made = rig.gateway.back_up(folder, ignore, Event())
    rig.unplug()
    with pytest.raises(DeviceGoneError):
        rig.gateway.back_up(folder, ignore, Event())
    with pytest.raises(DeviceGoneError):
        rig.gateway.restore(folder, made.backup_id, ignore, Event())
    assert rig.gateway.list_backups(folder) == [made]


def test_other_models_can_be_backed_up_but_not_restored(
    unsupported_rig: Rig, folder: Path
) -> None:
    unsupported_rig.gateway.load(unsupported_rig.device_id)
    made = unsupported_rig.gateway.back_up(folder, ignore, Event())
    with pytest.raises(EngineError, match="Classic 6th gen"):
        unsupported_rig.gateway.restore(folder, made.backup_id, ignore, Event())


# Only the sample gateway


def test_the_sample_ipod_refuses_its_own_folder_and_other_backups(tmp_path: Path) -> None:
    device = sample_device()
    library = sample_library(5, device=device)
    gateway = FakeGateway(library)
    gateway.load(device.device_id)
    made = gateway.back_up(tmp_path, ignore, Event())
    other = DeviceLibrary(
        device=type(device)(
            **{
                name: getattr(device, name)
                for name in device.__dataclass_fields__
                if name not in {"device_id", "mount_point"}
            },
            device_id="other",
            mount_point=str(tmp_path / "ipod"),
        ),
        tracks=library.tracks,
        playlists=(),
        fingerprint="",
    )
    gateway.connect(other)
    gateway.load("other")
    with pytest.raises(EngineError, match="different iPod"):
        gateway.restore(tmp_path, made.backup_id, ignore, Event())
    (tmp_path / "ipod").mkdir()
    with pytest.raises(EngineError, match="on the iPod itself"):
        gateway.back_up(tmp_path / "ipod", ignore, Event())


# Only the real engine


def load(ipod: VirtualIPod) -> DeviceLibrary:
    (found,) = ipod.gateway.discover()
    return ipod.gateway.load(found.device_id)


def back_up(ipod: VirtualIPod, folder: Path) -> BackupInfo:
    return ipod.gateway.back_up(folder, ignore, Event())


def edit(ipod: VirtualIPod) -> None:
    """Rename one song and remove two, so a restore both replaces and adds files."""
    first, second, third = load(ipod).tracks[:3]
    outcome = ipod.gateway.apply_edits(
        [
            EditTags(first.track_id, TagChanges(title="Edited later")),
            RemoveTrack(second.track_id),
            RemoveTrack(third.track_id),
        ],
        ignore,
        Event(),
    )
    assert outcome.status is OutcomeStatus.SAVED, outcome.message


def same_files(ipod: VirtualIPod, expected: dict[str, tuple[bytes, int]]) -> bool:
    """Compare contents, leaving out the note a finished write may not have cleared yet."""
    return {
        name: data
        for name, (data, _) in ipod.files().items()
        if not name.startswith(".iopenpod-recovery/")
    } == {name: data for name, (data, _) in expected.items()}


def archive(folder: Path) -> dict[str, bytes]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def set_free_space(monkeypatch: pytest.MonkeyPatch, place: Path, free: int) -> None:
    real = shutil.disk_usage

    def usage(path: Any) -> Any:
        result = real(path)
        return result._replace(free=free) if Path(path).is_relative_to(place) else result

    monkeypatch.setattr(shutil, "disk_usage", usage)


def test_backing_up_never_writes_to_the_ipod(
    ipod: VirtualIPod, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ipod.write_play_counts([(1, 80)] * 12)
    folders = {p: p.stat().st_mtime_ns for p in ipod.root.rglob("*") if p.is_dir()}
    before = ipod.files()
    load(ipod)

    def refuse(*_args: object, **_options: object) -> None:
        raise AssertionError("A backup asked to write to the iPod")

    monkeypatch.setattr("redock.engine.iopenpod.guard.GuardedCoordinator.writing", refuse)
    assert back_up(ipod, folder).complete
    back_up(ipod, folder)
    assert ipod.files() == before
    assert {p: p.stat().st_mtime_ns for p in ipod.root.rglob("*") if p.is_dir()} == folders


def test_a_restore_matches_the_backup_file_for_file(ipod: VirtualIPod, folder: Path) -> None:
    ipod.write_play_counts([(2, 60)] * 12)
    extra = ipod.root / "Notes/Recipe.txt"
    extra.parent.mkdir()
    extra.write_bytes(b"flour")
    library = load(ipod)
    before = ipod.files()
    made = back_up(ipod, folder)
    edit(ipod)
    extra.unlink()
    added = ipod.root / "Notes/Later.txt"
    added.write_bytes(b"new")
    load(ipod)

    outcome = ipod.gateway.restore(folder, made.backup_id, ignore, Event())

    assert outcome.status is OutcomeStatus.SAVED, outcome.message
    assert ipod.files() == before
    restored = load(ipod)
    assert (music(restored), restored.fingerprint) == (music(library), library.fingerprint)
    ipod.assert_signed()
    saved = ipod.gateway.apply_edits(
        [EditRating(restored.tracks[0].track_id, 20)], ignore, Event()
    )
    assert saved.status is OutcomeStatus.SAVED, saved.message


def test_only_changed_files_are_copied_again(
    ipod: VirtualIPod, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    load(ipod)
    back_up(ipod, folder)
    edit(ipod)
    copied = []
    from storage import FilesystemSession

    real = FilesystemSession.copy_to_host

    def copy(self: Any, source: Any, *args: Any, **options: Any) -> Any:
        copied.append(str(source))
        return real(self, source, *args, **options)

    monkeypatch.setattr(FilesystemSession, "copy_to_host", copy)
    back_up(ipod, folder)
    assert DATABASE in copied
    assert not [name for name in copied if "/Music/" in name]


def test_backups_are_listed_after_a_restart_without_an_ipod(
    ipod: VirtualIPod, folder: Path
) -> None:
    load(ipod)
    made = back_up(ipod, folder)
    ipod.platform.disconnect(ipod.root)
    gateway = IOpenPodGateway(platform=lambda: ipod.platform, data_dir=ipod.data_dir)
    assert gateway.list_backups(folder) == [made]
    gateway.close()
    text = b"".join(data for name, data in archive(folder).items() if name.endswith(".json"))
    assert GUID.encode().lower() not in text.lower()


def link(target: Path, place: Path) -> Path:
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(place))
    else:
        place.symlink_to(target, target_is_directory=True)
    return place


def test_a_folder_on_the_ipod_is_refused(
    ipod: VirtualIPod, folder: Path, tmp_path: Path
) -> None:
    load(ipod)
    inside = ipod.root / "Backups"
    inside.mkdir()
    before = ipod.files()
    places = [ipod.root, inside, link(inside, tmp_path / "link"), tmp_path / "link2" / "deep"]
    link(ipod.root, tmp_path / "link2")
    (inside.parent / "deep").mkdir()
    for place in places:
        with pytest.raises(EngineError, match="on the iPod itself"):
            back_up(ipod, place)
        with pytest.raises(EngineError, match="on the iPod itself"):
            ipod.gateway.restore(place, "any", ignore, Event())
    assert ipod.files() == before
    assert list(inside.iterdir()) == []


def test_a_folder_on_another_partition_of_the_ipod_is_refused(
    ipod: VirtualIPod, tmp_path: Path
) -> None:
    second = tmp_path / "second-letter"
    second.mkdir()
    ipod.platform.add_volume(second, volume_id="virtual-volume-2")
    (found,) = [d for d in ipod.gateway.discover() if d.problem is None]
    ipod.gateway.load(found.device_id)
    with pytest.raises(EngineError, match="on the iPod itself"):
        back_up(ipod, second)


def test_too_little_space_is_refused_before_copying(
    ipod: VirtualIPod, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    load(ipod)
    with monkeypatch.context() as patch:
        set_free_space(patch, folder, 1_000_000)
        with pytest.raises(EngineError, match=r"needs \d+ MB free, but has 1 MB"):
            back_up(ipod, folder)
    assert archive(folder) == {}
    made = back_up(ipod, folder)
    edit(ipod)
    before = ipod.files()
    with monkeypatch.context() as patch:
        set_free_space(patch, folder, 1_000_000)
        with pytest.raises(EngineError, match="backup folder needs"):
            ipod.gateway.restore(folder, made.backup_id, ignore, Event())
    assert ipod.files() == before
    assert ipod.gateway.list_backups(folder) == [made]


@pytest.mark.parametrize("free", [0, 4096])
def test_a_restore_that_cannot_fit_is_refused(
    ipod: VirtualIPod, folder: Path, monkeypatch: pytest.MonkeyPatch, free: int
) -> None:
    """With 4 KB free only the engine's own check notices."""
    load(ipod)
    made = back_up(ipod, folder)
    edit(ipod)
    before = ipod.files()
    set_free_space(monkeypatch, ipod.root, free)
    with pytest.raises(EngineError, match="space on the iPod"):
        ipod.gateway.restore(folder, made.backup_id, ignore, Event())
    assert ipod.files() == before


@pytest.mark.parametrize("unplug", [False, True])
def test_an_interrupted_backup_leaves_earlier_ones_alone(
    ipod: VirtualIPod, folder: Path, unplug: bool
) -> None:
    load(ipod)
    made = back_up(ipod, folder)
    edit(ipod)
    before = archive(folder)
    cancel = Event()

    def interrupt(progress: Progress) -> None:
        if progress.done >= 1:
            if unplug:
                ipod.platform.disconnect(ipod.root)
            else:
                cancel.set()

    with pytest.raises(DeviceGoneError if unplug else BackupStoppedError, match="Earlier"):
        ipod.gateway.back_up(folder, interrupt, cancel)
    assert archive(folder) == before
    assert ipod.gateway.list_backups(folder) == [made]
    if unplug:
        ipod.platform.reconnect(ipod.root)
        load(ipod)
    assert back_up(ipod, folder) != made


def test_a_backup_of_another_ipod_is_refused(ipod: VirtualIPod, folder: Path) -> None:
    load(ipod)
    made = back_up(ipod, folder)
    info = ipod.root / "iPod_Control/Device/SysInfo"
    info.write_text(info.read_text().replace(GUID, OTHER_GUID))
    ipod.platform.add_volume(
        ipod.root,
        device_id="virtual-device-2",
        identifiers=HardwareIdentifiers(usb_vendor_id=0x05AC, transport_serial=OTHER_GUID),
    )
    assert load(ipod).device.device_id != made.device_id
    before = ipod.files()
    with pytest.raises(EngineError, match="different iPod"):
        ipod.gateway.restore(folder, made.backup_id, ignore, Event())
    assert ipod.files() == before


def damage_song(folder: Path, size_too: bool) -> None:
    song = b"song 2 " * 50
    (stored,) = [p for p in folder.rglob("*") if p.is_file() and p.read_bytes() == song]
    stored.write_bytes(b"x" * (len(song) - size_too))


@pytest.mark.parametrize("noticed_early", [True, False])
def test_a_damaged_backup_is_refused(
    ipod: VirtualIPod, folder: Path, noticed_early: bool
) -> None:
    load(ipod)
    made = back_up(ipod, folder)
    edit(ipod)
    damage_song(folder, size_too=noticed_early)
    before = ipod.files()
    (listed,) = ipod.gateway.list_backups(folder)
    assert listed.complete is not noticed_early
    with pytest.raises(EngineError, match="damaged"):
        ipod.gateway.restore(folder, made.backup_id, ignore, Event())
    assert ipod.files() == before


def test_a_damaged_file_list_is_shown_and_blocks_new_backups(
    ipod: VirtualIPod, folder: Path
) -> None:
    load(ipod)
    made = back_up(ipod, folder)
    (listing,) = folder.rglob("snapshots/*.json")
    document = json.loads(listing.read_bytes())
    document["device_name"] = "Changed"
    listing.write_text(json.dumps(document))
    (listed,) = ipod.gateway.list_backups(folder)
    assert (listed.backup_id, listed.complete) == (made.backup_id, False)
    assert abs(listed.created - made.created) <= 1
    with pytest.raises(EngineError, match="damaged"):
        ipod.gateway.restore(folder, made.backup_id, ignore, Event())
    with pytest.raises(EngineError, match="Choose another folder"):
        back_up(ipod, folder)


def test_restoring_never_deletes_the_backup_being_restored(
    ipod: VirtualIPod, folder: Path
) -> None:
    """The engine keeps five automatic copies and would delete the one in use."""
    track = load(ipod).tracks[0]
    made = back_up(ipod, folder)
    for number in range(6):
        edits = [EditTags(track.track_id, TagChanges(title=f"Version {number}"))]
        ipod.gateway.apply_edits(edits, ignore, Event())
        ipod.gateway.restore(folder, made.backup_id, ignore, Event())
    automatic = [b for b in ipod.gateway.list_backups(folder) if b.before_restore]
    assert len(automatic) == 4
    outcome = ipod.gateway.restore(folder, automatic[-1].backup_id, ignore, Event())
    assert outcome.status is OutcomeStatus.SAVED, outcome.message
    assert load(ipod).tracks[0].title == "Version 2"
    assert made in ipod.gateway.list_backups(folder)


def test_cancelling_a_restore_before_it_changes_anything(
    ipod: VirtualIPod, folder: Path
) -> None:
    """Cancel while copying the iPod, and again just as the restore is about to start."""
    load(ipod)
    made = back_up(ipod, folder)
    edit(ipod)
    before = ipod.files()
    for label in ("Copying", "Restoring"):
        cancel = Event()

        def stop(progress: Progress, label: str = label, cancel: Event = cancel) -> None:
            if progress.label.startswith(label):
                cancel.set()

        outcome = ipod.gateway.restore(folder, made.backup_id, stop, cancel)
        assert outcome.status is OutcomeStatus.UNCHANGED, outcome.message
        assert outcome.message.startswith("Stopped")
        assert ipod.files() == before
    assert ipod.gateway.restore(folder, made.backup_id, ignore, Event()).status is (
        OutcomeStatus.SAVED
    )


class PowerCut(BaseException):
    """Stops everything at once, as closing Redock in Task Manager would."""


def after_moves(ipod: VirtualIPod, count: int, action: Callable[[], None]) -> Any:
    """Stand in for `os.replace`, and act once `count` files have landed on the iPod."""
    move = os.replace
    landed = 0

    def replace(source: Any, target: Any, **options: Any) -> None:
        nonlocal landed
        move(source, target, **options)
        if Path(target).is_relative_to(ipod.root):
            landed += 1
            if landed == count:
                action()

    return replace


def unplug_while_restoring(
    ipod: VirtualIPod, folder: Path, backup_id: str, monkeypatch: pytest.MonkeyPatch
) -> Outcome:
    """Pull the cable right after the first restored song lands on the iPod."""
    move = os.replace

    def unplug(source: Any, target: Any, **options: Any) -> None:
        move(source, target, **options)
        if Path(target).is_relative_to(ipod.root / "iPod_Control/Music"):
            ipod.platform.disconnect(ipod.root)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", unplug)
        outcome = ipod.gateway.restore(folder, backup_id, ignore, Event())
    ipod.platform.reconnect(ipod.root)
    return outcome


@pytest.mark.parametrize("keep_current", [False, True])
def test_an_unplugged_restore_can_be_recovered_after_a_restart(
    ipod: VirtualIPod, folder: Path, monkeypatch: pytest.MonkeyPatch, keep_current: bool
) -> None:
    load(ipod)
    made = back_up(ipod, folder)
    edit(ipod)
    before = ipod.files()
    outcome = unplug_while_restoring(ipod, folder, made.backup_id, monkeypatch)
    assert outcome.status is OutcomeStatus.NEEDS_RECOVERY, outcome.message
    assert outcome.journal
    ipod.gateway.close()

    ipod.gateway = IOpenPodGateway(platform=lambda: ipod.platform, data_dir=ipod.data_dir)
    with pytest.raises(RecoveryNeededError) as caught:
        load(ipod)
    assert caught.value.journal == outcome.journal
    result = ipod.gateway.recover(outcome.journal, keep_current=keep_current)
    if keep_current:
        assert result.status is OutcomeStatus.SAVED
    else:
        assert result.status is OutcomeStatus.RESTORED
        assert ipod.files() == before
    assert load(ipod).tracks[0].title == "Edited later"

    again = ipod.gateway.restore(folder, made.backup_id, ignore, Event())
    assert again.status is OutcomeStatus.SAVED, again.message
    assert load(ipod).tracks[0].title != "Edited later"


@pytest.mark.parametrize("keep_current", [False, True])
def test_recovery_when_the_backup_drive_moved(
    ipod: VirtualIPod, folder: Path, monkeypatch: pytest.MonkeyPatch, keep_current: bool
) -> None:
    load(ipod)
    made = back_up(ipod, folder)
    edit(ipod)
    before = ipod.files()
    journal = unplug_while_restoring(ipod, folder, made.backup_id, monkeypatch).journal
    assert journal is not None
    moved = folder.rename(folder.with_name("new-letter"))
    if not keep_current:
        with pytest.raises(EngineError, match="Connect that drive"):
            ipod.gateway.recover(journal, keep_current=False)
        assert ipod.gateway.list_backups(moved)
    ipod.gateway.recover(journal, keep_current=keep_current)
    if not keep_current:
        assert ipod.files() == before
    load(ipod)
    again = ipod.gateway.restore(moved, made.backup_id, ignore, Event())
    assert again.status is OutcomeStatus.SAVED, again.message


def test_a_failed_restore_puts_the_earlier_library_back(
    ipod: VirtualIPod, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    load(ipod)
    made = back_up(ipod, folder)
    edit(ipod)
    before = ipod.files()
    move = os.replace
    failures = []

    def fail_once(source: Any, target: Any, **options: Any) -> None:
        move(source, target, **options)
        if Path(target) == ipod.root / DATABASE and not failures:
            failures.append(target)
            raise OSError("simulated USB error")

    monkeypatch.setattr(os, "replace", fail_once)
    outcome = ipod.gateway.restore(folder, made.backup_id, ignore, Event())
    assert failures
    assert outcome.status is OutcomeStatus.RESTORED, outcome.message
    assert ipod.files() == before
    assert load(ipod).tracks[0].title == "Edited later"


LAST_STEP = 12
"""How many files the restore below puts on the iPod, counting its own notes."""


@pytest.mark.parametrize("step", range(1, LAST_STEP + 2))
def test_a_restore_cut_off_at_any_step_ends_whole(
    tmp_path: Path, folder: Path, monkeypatch: pytest.MonkeyPatch, step: int
) -> None:
    ipod = build_ipod(tmp_path, count=4)
    load(ipod)
    backed_up = ipod.files()
    made = back_up(ipod, folder)
    edit(ipod)
    edited = ipod.files()

    def cut() -> None:
        raise PowerCut

    finished = False
    with monkeypatch.context() as patch, contextlib.suppress(PowerCut):
        patch.setattr(os, "replace", after_moves(ipod, step, cut))
        ipod.gateway.restore(folder, made.backup_id, ignore, Event())
        finished = True
    assert finished is (step > LAST_STEP)
    ipod.gateway.close()
    ipod.gateway = IOpenPodGateway(platform=lambda: ipod.platform, data_dir=ipod.data_dir)
    recovered = None
    try:
        load(ipod)
    except RecoveryNeededError as error:
        recovered = ipod.gateway.recover(error.journal, keep_current=False).status
        assert recovered is OutcomeStatus.RESTORED
    load(ipod)
    assert same_files(ipod, edited if recovered else backed_up)

    again = ipod.gateway.restore(folder, made.backup_id, ignore, Event())
    assert again.status in {OutcomeStatus.SAVED, OutcomeStatus.UNCHANGED}, again.message
    assert same_files(ipod, backed_up)
    ipod.gateway.close()


def test_unplugging_during_the_last_check_keeps_the_restored_library(
    ipod: VirtualIPod, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    load(ipod)
    backed_up = ipod.files()
    made = back_up(ipod, folder)
    edit(ipod)

    def unplug(*_args: object) -> None:
        ipod.platform.disconnect(ipod.root)
        raise OSError("simulated cable pull")

    with monkeypatch.context() as patch:
        patch.setattr("iOpenPod.app.backups.service._require_snapshot_matches", unplug)
        outcome = ipod.gateway.restore(folder, made.backup_id, ignore, Event())
    assert outcome.status is OutcomeStatus.NEEDS_RECOVERY
    assert outcome.journal
    ipod.platform.reconnect(ipod.root)
    assert ipod.gateway.recover(outcome.journal, keep_current=False).status is (
        OutcomeStatus.SAVED
    )
    load(ipod)
    assert ipod.files() == backed_up


def test_an_ipod_that_cannot_confirm_writes_is_refused(
    ipod: VirtualIPod, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from storage import FlushResult

    load(ipod)
    made = back_up(ipod, folder)
    edit(ipod)
    before = ipod.files()
    monkeypatch.setattr(ipod.platform, "flush", lambda _: FlushResult(False, "no"))
    with pytest.raises(EngineError, match="can't confirm"):
        ipod.gateway.restore(folder, made.backup_id, ignore, Event())
    assert ipod.files() == before
