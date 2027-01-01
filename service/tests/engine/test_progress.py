"""The real engine has to say which song it's on, in the song's own words."""

import threading
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from redock.batches import device
from redock.batches.store import Item
from redock.engine.contract import NewFile, Progress
from redock.sample.music import write_mp3
from tests.engine.test_media import VirtualIPod, load


def test_adding_says_which_song_it_is_on(ipod: VirtualIPod, tmp_path: Path) -> None:
    load(ipod)
    names = [f"Song {n}.mp3" for n in range(3)]
    for name in names:
        write_mp3(tmp_path / name, audio=name, title=name, artist="A", album="B")
    seen: list[Progress] = []
    files = [NewFile(key=name, path=tmp_path / name) for name in names]
    ipod.gateway.add_files(files, seen.append, threading.Event())
    assert {step.item for step in seen} - {""} == set(names)


def test_a_sync_only_ever_counts_forward(
    ipod: VirtualIPod, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(device, "ADD_AT_ONCE", 2)
    library = load(ipod)
    adding = []
    for n in range(5):
        write_mp3(tmp_path / f"{n}.mp3", audio=f"s{n}", title=f"Song {n}", artist="A")
        item = Item(
            id=n + 1,
            kind="ipod_add",
            title=f"Song {n}",
            artist="A",
            library_state="none",
            ipod_state="original",
        )
        adding.append((item, tmp_path / f"{n}.mp3"))
    seen: list[Progress] = []
    changes = object.__new__(device.DeviceChanges)
    changes._gateway = ipod.gateway
    monkeypatch.setattr(changes, "_copy_database", lambda _current: None, raising=False)
    monkeypatch.setattr(changes, "_checkpoint", lambda _step: None, raising=False)
    monkeypatch.setattr(changes, "_store", MagicMock(), raising=False)
    monkeypatch.setattr(changes, "_done", lambda *_: None)
    changes._add(adding, [], "changed", library, seen.append, threading.Event())
    counts = [step.done for step in seen]
    assert counts == sorted(counts)
    assert counts[-1] >= 4
    assert {step.label for step in seen} == {"Copying songs to the iPod"}
    assert {step.item for step in seen} == {f"Song {n}" for n in range(5)}
