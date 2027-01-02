"""Claude's ways to choose many songs at once, compare lists and take a proposal back."""

import os
import time
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from redock.finding import SongFilter
from redock.matching.text import album_root
from redock.sample.music import write_mp3
from tests.test_app import Rig

KATY = {"artist": "Katy Perry", "album_artist": "Katy Perry"}


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    rig = Rig(tmp_path, None, songs=12)

    def song(path: str, title: str, seconds: int = 200, days: int = 400, **tags: Any) -> None:
        file = rig.music / f"{path}.mp3"
        write_mp3(file, audio=path, title=title, duration_ms=seconds * 1000, **tags)
        os.utime(file, (time.time() - days * 86_400,) * 2)

    song("Katy/PRISM/1", "Roar", album="PRISM", genre="Pop", **KATY)
    song("Katy/PRISM/2", "Unconditionally", seconds=40, album="PRISM", genre="Dance", **KATY)
    song("Katy/Deluxe/1", "Spiritual", album="PRISM (Deluxe)", genre="Pop", **KATY)
    film = {"album": "Film", "compilation": True}
    song("Films/Film/1", "Opening", days=0, artist="Singer One", **film)
    song("Films/Film/2", "Ending", days=0, artist="Singer Two", album="film")
    for artist in ("Queen", "ABBA"):
        song(f"Hits/{artist}", "Hit", artist=artist, album="Greatest Hits")
    with rig.client:
        rig.send("PUT", "/library", {"path": str(rig.music)})
        rig.settle()
        yield rig


def titles(rig: Rig, **wanted: Any) -> set[str]:
    return {s["title"] for s in rig.tool("search_tracks", limit=200, **wanted)["songs"]}


def refused(rig: Rig, name: str, **arguments: Any) -> str:
    result = rig.claude("tools/call", name=name, arguments=arguments)
    assert result["isError"]
    return str(result["content"][0]["text"])


# --- Searching ---------------------------------------------------------------------------


def test_songs_are_found_by_length_date_and_folder(rig: Rig) -> None:
    assert titles(rig, artist="katy", max_seconds=60) == {"Unconditionally"}
    assert titles(rig, artist="katy", min_seconds=60) == {"Roar", "Spiritual"}
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    assert {"Opening", "Ending"} <= titles(rig, added_after=yesterday)
    assert "Roar" not in titles(rig, added_after=yesterday)
    assert "Roar" in titles(rig, added_before=yesterday)
    assert titles(rig, folder="katy\\prism") == {"Roar", "Unconditionally"}
    assert titles(rig, folder="/Katy/") == {"Roar", "Unconditionally", "Spiritual"}
    assert titles(rig, folder="Kat") == set()
    shortest = rig.tool("search_tracks", artist="katy", sort="shortest")["songs"]
    assert shortest[0]["title"] == "Unconditionally"
    newest = rig.tool("search_tracks", query="e", sort="newest", fields=["added"])["songs"]
    assert [s["added"] for s in newest] == sorted((s["added"] for s in newest), reverse=True)


def test_names_match_in_part_or_in_full(rig: Rig) -> None:
    assert titles(rig, album="prism") == {"Roar", "Unconditionally", "Spiritual"}
    assert titles(rig, album="prism", exact=True) == {"Roar", "Unconditionally"}
    both = titles(rig, albums=["Prism", "PRISM (deluxe)"])
    assert both == {"Roar", "Unconditionally", "Spiritual"}


def test_a_search_returns_only_the_fields_asked_for(rig: Rig) -> None:
    wanted = ["album_artist", "genre", "path", "length", "stars", "last_played"]
    [found] = rig.tool("search_tracks", query="roar", fields=wanted)["songs"]
    assert found.pop("id").startswith("m")
    assert found == {
        "album_artist": "Katy Perry",
        "genre": "Pop",
        "path": "Katy/PRISM/1.mp3",
        "length": "3:20",
        "stars": 0,
        "last_played": None,
    }


# --- Albums ------------------------------------------------------------------------------


def test_albums_come_with_what_they_may_belong_to(rig: Rig) -> None:
    found = {a["album"]: a for a in rig.tool("find_albums", query="prism")["albums"]}
    assert found["PRISM"]["songs"] == 2 and found["PRISM"]["compilation"] == "no"
    assert found["PRISM"]["similar"] == [
        {"album": "PRISM (Deluxe)", "album_artist": "Katy Perry", "songs": 1}
    ]
    [film] = rig.tool("find_albums", query="film")["albums"]
    assert film["compilation"] == "mixed" and set(film["spellings"]) == {"Film", "film"}
    assert film["artists"] == ["Singer One", "Singer Two"] or len(film["artists"]) == 2
    similar = rig.tool("find_albums", only_similar=True, limit=100)["albums"]
    assert {"PRISM", "PRISM (Deluxe)"} <= {a["album"] for a in similar}
    mixed = rig.tool("find_albums", compilation="mixed")["albums"]
    assert "film" in {a["album"].lower() for a in mixed}
    largest = rig.tool("find_albums", sort="most_songs")["albums"]
    assert largest[0]["songs"] == max(a["songs"] for a in largest)


def test_albums_with_an_ordinary_title_are_not_similar(rig: Rig) -> None:
    song = rig.music / "Hits" / "Queen two.mp3"
    write_mp3(song, audio="2", title="Two", artist="Queen", album="Greatest Hits (Deluxe)")
    write_mp3(
        rig.music / "x.mp3",
        audio="x",
        title="X",
        artist="ABBA",
        album_artist="ABBA",
        album="Greatest Hits",
    )
    rig.send("POST", "/scans/library")
    rig.settle()
    found = rig.tool("find_albums", query="greatest hits")["albums"]
    by_artist = {(a["album"], a["album_artist"]): a for a in found}
    abba = by_artist["Greatest Hits", "ABBA"]
    # Queen's and ABBA's share an album here, as neither has an album artist.
    assert [s["album"] for s in abba["similar"]] == ["Greatest Hits"]


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ("PRISM", "PRISM (Deluxe)", True),
        ("1989", "1989 (Taylor’s Version) [Deluxe Edition]", True),
        ("Dil Se", "Dil Se (Original Motion Picture Soundtrack)", True),
        ("Halo", "Halo - Single", True),
        ("Rumours", "Rumours Deluxe Edition", True),
        ("Now Vol. 1", "Now Vol. 2", False),
        ("Nevermind", "Nevermind (Live)", False),
        ("Deluxe", "Edition", False),
        ("दिल से", "दिल", False),
    ],
)
def test_editions_of_an_album(one: str, other: str, same: bool) -> None:
    assert (album_root(one) == album_root(other)) is same


# --- Editing by filter -------------------------------------------------------------------


def test_every_song_of_some_albums_gets_a_genre(rig: Rig) -> None:
    made = rig.tool(
        "propose_tag_edits_by_filter",
        title="Make it pop",
        songs={"albums": ["prism", "Film", "Nowhere"]},
        tags={"genre": "Pop"},
    )
    assert made["songs_that_fit"] == 4
    assert made["songs"] == 3  # Roar has it already
    assert dict(made["albums"]) == {"PRISM": 2, "Film": 1, "film": 1}
    assert made["albums_not_found"] == ["Nowhere"]
    shown = rig.get(f"/batches/{made['batch_id']}")
    assert shown["status"] == "proposed" and shown["source"] == "claude"
    assert {item["title"] for item in shown["contents"]} == {
        "Unconditionally",
        "Opening",
        "Ending",
    }
    assert all(item["after"] == {"genre": "Pop"} for item in shown["contents"])


def test_an_edit_matches_names_in_full_and_can_leave_songs_out(rig: Rig) -> None:
    roar = rig.tool("search_tracks", query="roar")["songs"][0]["id"]
    made = rig.tool(
        "propose_tag_edits_by_filter",
        title="x",
        songs={"album": "prism"},
        tags={"year": 2013},
        leave_out=[roar],
    )
    assert made["songs"] == 1 and made["albums"] == [["PRISM", 1]]


def test_a_filter_has_to_choose(rig: Rig) -> None:
    def edit(songs: dict[str, Any], tags: dict[str, Any]) -> str:
        return refused(rig, "propose_tag_edits_by_filter", title="x", songs=songs, tags=tags)

    for nothing in ({}, {"query": " "}, {"folder": "/"}, {"albums": [""]}, {"min_seconds": 0}):
        assert "which songs" in edit(nothing, {"genre": "Pop"})
    assert "which tags" in edit({"album": "prism"}, {})
    assert edit({"album": "prism"}, {"title": "Same for all"})
    assert edit({"albun": "prism"}, {"genre": "Pop"})
    assert "No songs" in edit({"album": "nowhere"}, {"genre": "Pop"})
    assert "already have" in edit({"album": "PRISM (Deluxe)"}, {"genre": "Pop"})
    assert rig.get("/batches") == {"batches": []}


def test_damaged_files_are_skipped_and_counted(rig: Rig) -> None:
    made = rig.tool(
        "propose_tag_edits_by_filter",
        title="x",
        songs={"where": "only_library"},
        tags={"composer": "Someone"},
    )
    assert made["cannot_be_edited"] == 1


def test_every_choice_of_a_filter_counts_as_one() -> None:
    examples: dict[str, Any] = {
        "where": "both",
        "missing": "genre",
        "min_seconds": 1,
        "max_seconds": 0,
        "added_after": date(2027, 1, 1),
        "added_before": date(2027, 1, 1),
        "albums": ["a"],
    }
    for name in SongFilter.model_fields.keys() - {"exact"}:
        assert SongFilter(**{name: examples.get(name, "a")}).chooses(), name
    assert not SongFilter(exact=False).chooses()


# --- Gaps --------------------------------------------------------------------------------


def listed(title: str, artist: str, album: str = "", seconds: int = 200) -> dict[str, Any]:
    return {"title": title, "artist": artist, "album": album, "duration_ms": seconds * 1000}


def test_missing_songs_are_grouped_by_artist_and_album(rig: Rig) -> None:
    found = rig.tool(
        "find_missing_songs",
        songs=[
            listed("Roar", "Katy Perry", "PRISM"),
            listed("Dark Horse", "Katy Perry, Juicy J", "PRISM"),
            listed("Birthday", "Katy Perry", "PRISM"),
            listed("Birthday", "Katy Perry", "PRISM"),
            listed("Firework", "Katy Perry", "Teenage Dream"),
            listed("Spiritual", "Katy Perry", seconds=90),
            listed("Chaiyya", "Sukhwinder Singh", "Dil Se"),
            listed("Jiya Jale", "Lata Mangeshkar", "Dil Se"),
            listed("One", "Queen", "Greatest Hits"),
            listed("Two", "Blur", "Greatest Hits"),
        ],
    )
    assert (found["different_songs"], found["in_library"], found["missing_count"]) == (9, 1, 7)
    assert found["missing"][0] == {
        "artist": "Katy Perry",
        "songs": 3,
        "albums": [
            {"album": "PRISM", "songs": ["Dark Horse (Katy Perry, Juicy J)", "Birthday"]},
            {"album": "Teenage Dream", "songs": ["Firework"]},
        ],
    }
    assert found["missing"][1] == {
        "artist": "Various artists",
        "songs": 2,
        "albums": [
            {
                "album": "Dil Se",
                "songs": ["Chaiyya (Sukhwinder Singh)", "Jiya Jale (Lata Mangeshkar)"],
            }
        ],
    }
    assert {group["artist"] for group in found["missing"][2:]} == {"Blur", "Queen"}
    [check] = found["to_check"]
    assert check["title"] == "Spiritual" and check["closest"].startswith("m")


# --- Taking a proposal back --------------------------------------------------------------


def test_an_assistant_takes_back_only_its_own_open_proposals(rig: Rig) -> None:
    song = rig.tool("search_tracks", query="roar")["songs"][0]["id"]
    edit = {"title": "x", "edits": [{"id": song, "genre": "Rock"}]}
    mine = rig.tool("propose_tag_edits", **edit)["batch_id"]
    assert rig.get("/status")["to_review"] == 1
    assert rig.tool("withdraw_proposal", batch_id=mine)["status"] == "withdrawn"
    assert rig.get("/status")["to_review"] == 0
    shown = rig.get(f"/batches/{mine}")
    assert shown["status"] == "rejected" and "took this proposal back" in shown["message"]
    assert rig.send("POST", f"/batches/{mine}/approve").status_code == 409
    assert "already been decided" in refused(rig, "withdraw_proposal", batch_id=mine)
    assert "no longer exists" in refused(rig, "withdraw_proposal", batch_id=999)

    body = {"title": "Mine", "song_ids": [song], "changes": {"genre": "Rock"}}
    yours = rig.send("POST", "/batches/edits", body).json()["id"]
    assert "only they" in refused(rig, "withdraw_proposal", batch_id=yours)
    assert rig.get(f"/batches/{yours}")["status"] == "proposed"

    approved = rig.tool("propose_tag_edits", **edit)["batch_id"]
    rig.send("POST", f"/batches/{approved}/approve")
    rig.settle()
    assert "already been decided" in refused(rig, "withdraw_proposal", batch_id=approved)
    assert rig.tool("get_batch", batch_id=approved)["status"] == "applied"
