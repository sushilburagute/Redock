"""What happens when a write is cut off."""

import os
from pathlib import Path
from threading import Event

import pytest

from redock.engine.contract import (
    EditRating,
    EditTags,
    EngineError,
    Outcome,
    OutcomeStatus,
    Progress,
    TagChanges,
)
from redock.engine.errors import RecoveryNeededError
from redock.engine.gateway import IOpenPodGateway
from tests.engine.virtual_ipod import DATABASE, VirtualIPod


def unplug_while_writing(ipod: VirtualIPod, monkeypatch: pytest.MonkeyPatch) -> Outcome:
    """Pull the cable right after the new database lands on the iPod."""
    (found,) = ipod.gateway.discover()
    track = ipod.gateway.load(found.device_id).tracks[0]
    replace_file = os.replace

    def unplug(source: str | Path, target: str | Path) -> None:
        replace_file(source, target)
        if Path(target) == ipod.root / DATABASE:
            ipod.platform.disconnect(ipod.root)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", unplug)
        outcome = ipod.gateway.apply_edits(
            [EditTags(track.track_id, TagChanges(title="Half done"))], lambda _: None, Event()
        )
    ipod.platform.reconnect(ipod.root)
    return outcome


@pytest.mark.parametrize("keep_current", [False, True])
def test_an_unplugged_ipod_can_be_recovered_after_a_restart(
    ipod: VirtualIPod, monkeypatch: pytest.MonkeyPatch, keep_current: bool
) -> None:
    before = ipod.files()
    outcome = unplug_while_writing(ipod, monkeypatch)
    assert outcome.status is OutcomeStatus.NEEDS_RECOVERY, outcome.message
    assert outcome.journal is not None
    ipod.gateway.close()

    gateway = IOpenPodGateway(platform=lambda: ipod.platform, data_dir=ipod.data_dir)
    (found,) = gateway.discover()
    assert found.problem is not None
    assert found.supported
    with pytest.raises(RecoveryNeededError) as caught:
        gateway.load(found.device_id)
    assert caught.value.journal == outcome.journal

    result = gateway.recover(outcome.journal, keep_current=keep_current)

    assert result.status is (OutcomeStatus.SAVED if keep_current else OutcomeStatus.RESTORED)
    library = gateway.load(found.device_id)
    ipod.assert_signed()
    if keep_current:
        assert library.tracks[0].title == "Half done"
    else:
        assert library.tracks[0].title != "Half done"
        now = ipod.files()
        assert {name: now[name][0] for name in before} == {
            name: content for name, (content, _) in before.items()
        }
    saved = gateway.apply_edits(
        [EditRating(library.tracks[0].track_id, 20)], lambda _: None, Event()
    )
    assert saved.status is OutcomeStatus.SAVED, saved.message
    gateway.close()


def test_a_failed_save_puts_the_earlier_library_back(
    ipod: VirtualIPod, monkeypatch: pytest.MonkeyPatch
) -> None:
    (found,) = ipod.gateway.discover()
    library = ipod.gateway.load(found.device_id)
    before = {name: content for name, (content, _) in ipod.files().items()}
    replace_file = os.replace
    failures = []

    def fail_once(source: str | Path, target: str | Path) -> None:
        replace_file(source, target)
        if Path(target) == ipod.root / DATABASE and not failures:
            failures.append(target)
            raise OSError("simulated USB error")

    monkeypatch.setattr(os, "replace", fail_once)
    seen: list[Progress] = []
    outcome = ipod.gateway.apply_edits(
        [EditTags(library.tracks[0].track_id, TagChanges(title="Never"))], seen.append, Event()
    )
    assert failures
    assert seen
    assert outcome.status is OutcomeStatus.RESTORED, outcome.message
    assert {name: content for name, (content, _) in ipod.files().items()} == before
    assert ipod.gateway.load(found.device_id).tracks == library.tracks


def test_recovering_the_wrong_journal_is_explained(ipod: VirtualIPod) -> None:
    ipod.gateway.discover()
    before = ipod.files()
    for journal in ("nonsense", f".iopenpod-recovery/{'0' * 32}/transaction.json"):
        with pytest.raises(EngineError):
            ipod.gateway.recover(journal, keep_current=True)
    assert ipod.files() == before
