"""Tidying tags and looking them up, through to an approved change."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from redock.library.audio import read_audio
from redock.metadata.online import MetadataError, Suggestion
from redock.metadata.rules import Style
from redock.metadata.service import Online
from redock.sample.music import make_cover, write_mp3
from redock.songs import Song
from tests.test_batches import World


class FakeLookup:
    """Answers from a dictionary, or fails."""

    def __init__(self, answers: dict[str, Suggestion], *, fail: bool = False) -> None:
        self.answers, self.fail, self.asked = answers, fail, 0

    def by_tags(self, song: Song) -> list[Suggestion]:
        self.asked += 1
        if self.fail:
            raise MetadataError("MusicBrainz isn't answering. Try again later.")
        found = self.answers.get(song.title)
        return [found] if found else []

    def by_sound(self, duration_ms: int, fingerprint: Any) -> list[Suggestion]:
        return []

    def cover(self, release_id: str) -> bytes | None:
        return make_cover(release_id)

    def close(self) -> None: ...


def suggest(confidence: float, **changes: str | int) -> Suggestion:
    return Suggestion(
        source="musicbrainz",
        confidence=confidence,
        changes=changes,
        release_id="r1",
        reasons=("same length",),
    )


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    world = World(tmp_path)
    album: dict[str, Any] = {"album": "Dil Film", "composer": "Composer"}
    for n, singer in enumerate(("Singer A", "Singer B", "Singer A"), start=1):
        write_mp3(
            world.music / "Film" / f"{n:02} - Gaana {n}.mp3",
            audio=f"film{n}",
            title=f"Gaana  {n}",
            artist=f"{singer};Guest",
            album_artist=singer,
            **album,
        )
    world.ready()
    yield world
    world.redock.close()


def apply(world: World, batch: Any) -> None:
    world.redock.batches.approve(batch.id)
    assert world.status(batch) == "applied", world.messages(batch)


def test_tidying_twice_changes_nothing_more(world: World) -> None:
    cleanup = world.redock.cleanup
    count, examples = cleanup.preview(Style())
    assert count == 3 and {f for _, c in examples for f in c} == {"title", "artist"}
    apply(world, cleanup.propose_tidy())
    song = read_audio(world.music / "Film" / "02 - Gaana 2.mp3")
    assert (song.title, song.artist, song.track_number) == ("Gaana 2", "Singer B, Guest", 2)
    with pytest.raises(ValueError, match="already follow"):
        cleanup.propose_tidy()


def test_a_split_album_offers_real_names_and_remembers_the_choice(world: World) -> None:
    cleanup = world.redock.cleanup
    (split,) = cleanup.split_albums()
    assert (split.choices.composer, split.choices.composer_songs) == ("Composer", 3)
    assert (split.choices.first_artist, split.choices.first_artist_songs) == ("Singer A", 2)
    apply(world, cleanup.choose_album_artist(split.song_ids, " Composer "))
    assert cleanup.split_albums() == []
    assert world.redock.intake._album_rules() == {"dil film": "Composer"}
    with pytest.raises(ValueError, match="Enter a name"):
        cleanup.choose_album_artist(split.song_ids, " ")
    with pytest.raises(ValueError, match="has changed"):
        cleanup.choose_album_artist([*split.song_ids, world.songs()["Both one"]], "X")


def test_style_and_services_are_remembered_and_odd_values_ignored(world: World) -> None:
    cleanup, db = world.redock.cleanup, world.redock.db
    assert cleanup.online() == Online() and cleanup.style() == Style()
    cleanup.set_style(Style(featuring="title", drop_remastered=True))
    assert cleanup.style() == Style(featuring="title", drop_remastered=True)
    db.set_setting("tag_style", '{"featuring": "sideways", "drop_remastered": true, "new": 1}')
    assert cleanup.style() == Style(drop_remastered=True)
    with pytest.raises(ValueError, match="needs an application key"):
        cleanup.set_online(Online(acoustid=True))


def test_nothing_is_sent_until_a_service_is_turned_on(world: World) -> None:
    ids = list(world.songs().values())
    with pytest.raises(ValueError, match="Turn on an online service"):
        world.redock.cleanup.look_up(ids)
    with pytest.raises(ValueError, match="Turn on an online service"):
        world.redock.cleanup.ask(ids)


def use(world: World, monkeypatch: pytest.MonkeyPatch, lookup: FakeLookup) -> None:
    world.redock.cleanup.set_online(Online(musicbrainz=True, covers=True))
    monkeypatch.setattr(world.redock.cleanup, "_service", lambda _online: lookup)


def test_only_the_chosen_fields_are_used(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    cleanup, songs = world.redock.cleanup, world.songs()
    use(
        world,
        monkeypatch,
        FakeLookup(
            {
                "Both one": suggest(0.95, year=1999, album="Better Album"),
                "Gaana  1": suggest(0.9, year=2001),
                "Gaana  2": suggest(0.5, title="Another song"),
            }
        ),
    )
    film = [songs["Gaana  1"], songs["Gaana  2"]]
    cleanup.look_up([songs["Both one"], *film, songs["Both two"]])
    found = {f.song_id: f for f in cleanup.found()}
    assert found.keys() == {songs["Both one"], *film}
    assert found[songs["Both one"]].cover is None, "it has a cover already"
    assert found[film[0]].cover, "a confident match fills in a missing cover"
    assert found[film[1]].cover is None, "an uncertain one doesn't"

    batch = cleanup.propose_found(
        {songs["Both one"]: ["year"], film[0]: ["cover", "year"], film[1]: []}
    )
    apply(world, batch)
    one = read_audio(world.music / "Both one.mp3")
    assert (one.year, one.album) == (1999, "Album")
    filled = read_audio(world.music / "Film" / "01 - Gaana 1.mp3")
    assert filled.year == 2001 and filled.artwork == make_cover("r1")
    assert [f.song_id for f in cleanup.found()] == [film[1]]
    with pytest.raises(ValueError, match="out of date"):
        cleanup.propose_found({songs["Both one"]: ["year"]})


def test_a_service_that_is_down_is_not_asked_forever(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    lookup = FakeLookup({}, fail=True)
    use(world, monkeypatch, lookup)
    with pytest.raises(Exception, match="isn't answering"):
        world.redock.cleanup.look_up(list(world.songs().values()))
    assert lookup.asked == 5
