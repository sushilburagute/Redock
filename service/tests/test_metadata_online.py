import io
import json
import os
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
from PIL import Image

from redock import __version__
from redock.metadata.compare import sounds
from redock.metadata.online import (
    Lookup,
    MetadataError,
    Suggestion,
    _clean,
    _escape,
    encode_fingerprint,
)
from redock.metadata.web import DAY, KEEP_FOUND, KEEP_NOTHING
from redock.songs import Song
from tests.test_metadata_rules import song

DATA = Path(__file__).parent / "data" / "metadata"
RELEASE = "00000000-0000-4000-8000-000000000006"
SOUND = np.array([1, 2, 3, 4], dtype=np.uint32)
Handler = Callable[[httpx.Request], httpx.Response]


def saved(name: str) -> Any:
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


class FakeTime:
    def __init__(self) -> None:
        self.now = 1000.0
        self.lock = threading.Lock()

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        with self.lock:
            self.now += seconds


class Server:
    """Answers requests with `handler`, and remembers them with the time they came."""

    def __init__(self, folder: Path, handler: Handler, **keys: str) -> None:
        self.time = FakeTime()
        self.requests: list[httpx.Request] = []
        self.times: list[float] = []
        self._handler = handler
        self._folder = folder
        self._keys = keys
        self.lookup = self.restart()

    def restart(self) -> Lookup:
        return Lookup(
            self._folder / "cache",
            transport=httpx.MockTransport(self._answer),
            clock=self.time.clock,
            sleep=self.time.sleep,
            **self._keys,
        )

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        self.times.append(self.time.now)
        return self._handler(request)


def always(data: Any, status: int = 200) -> Handler:
    return lambda request: httpx.Response(status, json=data)


def refuse(request: httpx.Request) -> httpx.Response:
    raise AssertionError(f"Unexpected request to {request.url.host}")


def found(
    title: str = "Example Song",
    *,
    artist: str = "First Singer",
    length: int | None = 200_000,
    album: str = "Example Album",
    note: str = "",
    kinds: tuple[str, ...] = (),
    aliases: tuple[tuple[str, str], ...] = (),
    **release: Any,
) -> dict[str, Any]:
    """A MusicBrainz search answer with one recording."""
    names = [{"name": name, "type": kind} for name, kind in aliases]
    credit = [{"name": artist, "artist": {"name": artist, "aliases": names}}]
    return {
        "recordings": [
            {
                "title": title,
                "length": length,
                "disambiguation": note,
                "artist-credit": credit,
                "releases": [
                    {
                        "id": RELEASE,
                        "title": album,
                        "status": "Official",
                        "date": "2009-01-02",
                        "count": 1,
                        "artist-credit": credit,
                        "release-group": {
                            "id": RELEASE.replace("6", "5"),
                            "secondary-types": list(kinds),
                        },
                        "media": [
                            {"position": 1, "track-offset": 2, "track": [{"number": "A3"}]}
                        ],
                        **release,
                    }
                ],
            }
        ]
    }


def mine(**tags: Any) -> Song:
    values = {
        "title": "Example Song",
        "artist": "First Singer",
        "album": "Example Album",
        "duration_ms": 200_500,
    }
    return song(**(values | tags))


def ask(folder: Path, answer: Any, **tags: Any) -> list[Suggestion]:
    return Server(folder, always(answer)).lookup.by_tags(mine(**tags))


# Scoring


def test_a_real_match_gets_every_tag(tmp_path: Path) -> None:
    server = Server(tmp_path, always(saved("karma_police")))
    best = server.lookup.by_tags(
        song(title="karma police", artist="Radiohead", album="OK Computer", duration_ms=262_000)
    )[0]
    assert best.source == "musicbrainz"
    assert best.confidence >= 0.95
    assert best.changes["title"] == "Karma Police"
    assert best.changes["album_artist"] == "Radiohead"
    assert best.reasons == ("same title", "same artist", "same length", "album name matches")
    assert len(server.requests) == 1


def test_other_acts_covering_the_song_score_low(tmp_path: Path) -> None:
    data = saved("karma_police")
    data["recordings"] = [
        r for r in data["recordings"] if r["artist-credit"][0]["name"] != "Radiohead"
    ]
    suggestions = ask(
        tmp_path,
        data,
        title="Karma Police",
        artist="Radiohead",
        album="OK Computer",
        duration_ms=262_000,
    )
    assert suggestions
    assert all(s.confidence <= 0.5 for s in suggestions)


def test_hindi_soundtrack(tmp_path: Path) -> None:
    tags: dict[str, Any] = {
        "title": 'Tum Hi Ho (From "Aashiqui 2")',
        "artist": "Arijit Singh",
        "album": "Aashiqui 2 (Original Motion Picture Soundtrack)",
        "duration_ms": 262_000,
    }
    suggestions = ask(tmp_path, saved("tum_hi_ho"), **tags)
    # The same song's remix is on the same album, and must not win.
    assert suggestions[0].confidence >= 0.8
    assert all(s.confidence <= 0.5 for s in suggestions if "Remix" in str(s.changes))
    # Style is for the rules, and the album artist of a soundtrack is the owner's choice.
    assert not {"title", "album", "artist", "album_artist"} & suggestions[0].changes.keys()


def test_hindi_spelling_differences_still_match(tmp_path: Path) -> None:
    suggestions = ask(
        tmp_path,
        saved("kabira"),
        title="Kabeera",
        artist="Tochi Raina, Rekha Bhardwaj",
        album="Yeh Jawani Hai Deewani",
        duration_ms=224_500,
    )
    assert suggestions[0].confidence >= 0.8
    assert suggestions[0].changes["album"] == "Yeh Jawaani Hai Deewani"
    assert "title is spelled slightly differently" in suggestions[0].reasons
    # "Kabira (encore)" is another song, so it isn't offered at all.
    assert all("encore" not in str(s.changes) for s in suggestions)


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        ("Tum Hee Ho", "Tum Hi Ho", True),
        ("Jindagi", "Zindagi", True),
        ("Dil Waale", "Dilwale", True),
        ("Kabhi Kabhie", "Kabhi Kabhi", True),
        ("Shaam", "Saam", False),
        ("Main", "Mein", False),
        ("Tum Hi Ho", "Tum Ho", False),
        ("दिल", "दल", False),
    ],
)
def test_spelling_key(a: str, b: str, same: bool) -> None:
    assert (sounds(a) == sounds(b)) is same


@pytest.mark.parametrize(
    ("ours", "answer"),
    [
        ({}, found("Example Song (Live)")),
        ({}, found("Example Song (Remix)")),
        ({}, found("Example Song (2011 Remaster)")),
        ({}, found(note="live, 2001-09-29: Example Hall")),
        ({}, found(note="acoustic version")),
        ({}, found(album="Another Album", kinds=("Live",))),
        ({"title": "Example Song (Live)"}, found()),
        ({"title": "Example Song (Remastered)"}, found()),
        ({"title": "Example Song (Remix)"}, found("Example Song (Live)")),
    ],
)
def test_other_versions_never_score_high(
    tmp_path: Path, ours: dict[str, Any], answer: Any
) -> None:
    best = ask(tmp_path, answer, **ours)[0]
    assert best.confidence <= 0.5
    assert "different version" in best.reasons


def test_the_same_live_album_is_a_match(tmp_path: Path) -> None:
    answer = found(album="Live at Example Hall", note="live", kinds=("Live",))
    assert ask(tmp_path, answer, album="Live at Example Hall")[0].confidence >= 0.8


@pytest.mark.parametrize(
    ("ours", "answer", "reason"),
    [
        ({}, found(length=207_000), "different length"),
        ({}, found(length=None), "length isn't known"),
        ({"duration_ms": 0}, found(), "length isn't known"),
        ({"artist": ""}, found(), "no artist name to compare"),
        ({"artist": "Someone Else"}, found(), "different artist"),
        ({"album": ""}, found(), "no album name to compare"),
        ({"album": "Greatest Hits"}, found(), "different album"),
        (
            {"artist": "A Singer", "composer": "First Singer"},
            found(),
            "only the composer or album artist matches",
        ),
    ],
)
def test_one_missing_or_different_fact_means_low_confidence(
    tmp_path: Path, ours: dict[str, Any], answer: Any, reason: str
) -> None:
    best = ask(tmp_path, answer, **ours)[0]
    assert best.confidence < 0.8
    assert reason in best.reasons


def test_another_title_is_never_suggested(tmp_path: Path) -> None:
    assert ask(tmp_path, found("Example Song, Part 2")) == []


# Changes


def test_right_tags_give_no_changes_but_keep_the_release(tmp_path: Path) -> None:
    tags = {"album_artist": "First Singer", "year": 2009, "track_number": 3}
    (only,) = ask(tmp_path, found(), **tags)
    assert only.changes == {}
    assert only.release_id == RELEASE


def test_small_differences_are_left_to_the_rules(tmp_path: Path) -> None:
    quoted = found("Don’t Go", album="It’s Here")
    best = ask(tmp_path, quoted, title="Don't Go (feat. KK)", album="It's Here")[0]
    assert not {"title", "album"} & best.changes.keys()


def test_the_edition_written_like_the_song_comes_first(tmp_path: Path) -> None:
    answer = found()
    releases = answer["recordings"][0]["releases"]
    shouting = {**releases[0], "id": RELEASE.replace("6", "1"), "title": "EXAMPLE ALBUM"}
    releases.insert(0, shouting)
    best, other = ask(tmp_path, answer)
    assert "album" not in best.changes
    assert other.changes["album"] == "EXAMPLE ALBUM"


def test_singers_are_not_lost_and_later_years_are_ignored(tmp_path: Path) -> None:
    best = ask(tmp_path, found(), artist="First Singer, Second Singer", year=1999)[0]
    assert not {"artist", "year"} & best.changes.keys()


def test_a_hindi_name_is_matched_but_not_replaced(tmp_path: Path) -> None:
    alias = (("अरिजीत सिंह", "Artist name"),)
    best = ask(tmp_path, found(artist="Arijit Singh", aliases=alias), artist="अरिजीत सिंह")[0]
    assert best.confidence >= 0.8
    assert "artist" not in best.changes
    hint = (("अरिजीत सिंह", "Search hint"),)
    other = ask(tmp_path / "b", found(artist="Arijit Singh", aliases=hint), artist="अरिजीत सिंह")
    assert other[0].confidence <= 0.5


def test_returned_text_is_cleaned() -> None:
    assert _clean("A\x00B\n\u202eevil\u202c  C") == "A B evil C"
    assert _clean("क्\u200dया") == "क्\u200dया"
    assert len(_clean("x" * 100_000)) == 300
    assert _clean(["not text"]) == ""


@pytest.mark.parametrize(
    "answer",
    [
        {"recordings": [None, 3, {"title": 5}, {"title": "Example Song"}]},
        {"recordings": [{**found()["recordings"][0], "releases": [None, {"id": "../../x"}]}]},
        {"recordings": [{**found()["recordings"][0], "releases": "none"}]},
    ],
)
def test_odd_answers_are_ignored(tmp_path: Path, answer: Any) -> None:
    assert ask(tmp_path, answer) == []


def test_out_of_range_numbers_are_dropped(tmp_path: Path) -> None:
    odd = [{"position": -1, "track-offset": 10**30, "track": [{}]}]
    best = ask(tmp_path, found(media=odd, date="0000", count=True))[0]
    assert not {"year", "disc_number"} & best.changes.keys()


# Searching


def test_search_text_is_escaped() -> None:
    assert _escape('AC/DC: "Hi" (x) && *') == (r"AC\/DC\: \"Hi\" \(x\) \&\& \*")


def test_queries_and_identity(tmp_path: Path) -> None:
    server = Server(tmp_path, always({"recordings": []}))
    tags = {"title": 'Say "Hi" (Live)', "artist": "AC/DC", "album": "Film [OST]"}
    assert server.lookup.by_tags(mine(**tags)) == []
    first, second = (request.url.params["query"] for request in server.requests)
    assert first == r'+recording:"Say \"Hi\"" +release:"Film" artist:"AC\/DC"'
    assert second == (
        r'recording:"Say \"Hi\"" recording:(say \"hi\") +artist:"AC\/DC" '
        r"+dur:[195500 TO 205500]"
    )
    for request in server.requests:
        assert request.url.scheme == "https"
        assert request.headers["User-Agent"] == f"Redock/{__version__}"


def test_titles_are_never_search_commands(tmp_path: Path) -> None:
    server = Server(tmp_path, always({"recordings": []}))
    server.lookup.by_tags(mine(title="NOT THIS OR THAT", album=""))
    assert "recording:(not this or that)" in server.requests[0].url.params["query"]


def test_too_little_to_search_with_asks_nothing(tmp_path: Path) -> None:
    lookup = Server(tmp_path, refuse).lookup
    assert lookup.by_tags(song(artist="A B", album="C")) == []
    assert lookup.by_tags(song(title="Intro")) == []


# Being a good guest


def test_one_request_a_second_across_threads(tmp_path: Path) -> None:
    server = Server(tmp_path, always({"recordings": []}))
    songs = [mine(title=f"Song {n}", album="") for n in range(12)]
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(server.lookup.by_tags, songs))
    assert len(server.requests) == 12
    # Threads share the fake clock, so a request can be stamped late but never early.
    assert server.time.now - 1000 >= 11 * 1.1 - 0.01


def test_requests_in_a_row_are_spaced_out(tmp_path: Path) -> None:
    server = Server(tmp_path, always({"recordings": []}))
    for n in range(4):
        server.lookup.by_tags(mine(title=f"Song {n}"))
    gaps = np.diff(server.times)
    assert len(gaps) == 7
    assert gaps.min() >= 1.0


def test_busy_service_is_given_time(tmp_path: Path) -> None:
    answers = [
        httpx.Response(503, headers={"Retry-After": "30"}),
        httpx.Response(503, headers={"Retry-After": "1"}),
        httpx.Response(200, json=found()),
    ]
    server = Server(tmp_path, lambda request: answers.pop(0))
    assert server.lookup.by_tags(mine())
    assert server.times[1] - server.times[0] >= 30
    # A second refusal waits longer than the 1 second MusicBrainz always asks for.
    assert server.times[2] - server.times[1] >= 4


def test_retries_are_bounded(tmp_path: Path) -> None:
    server = Server(tmp_path, always({}, 503))
    with pytest.raises(MetadataError, match="MusicBrainz is busy"):
        server.lookup.by_tags(mine())
    assert len(server.requests) == 5
    assert server.time.now - 1000 < 60

    patient = Server(
        tmp_path, lambda request: httpx.Response(503, headers={"Retry-After": "3600"})
    )
    with pytest.raises(MetadataError, match="few minutes"):
        patient.lookup.by_tags(mine())
    assert len(patient.requests) == 1


def test_no_connection_is_explained_without_song_names(tmp_path: Path) -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout(f"no route for {request.url}", request=request)

    server = Server(tmp_path, fail)
    with pytest.raises(MetadataError, match="Check your internet connection") as caught:
        server.lookup.by_tags(mine())
    assert "Example" not in str(caught.value)
    assert len(server.requests) == 5


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html>"),
        httpx.Response(200, text="[" * 100_000),
        httpx.Response(200, json={"error": "x"}),
        httpx.Response(200, content=b" " * (5 * 1024 * 1024)),
        httpx.Response(400, json={"recordings": []}),
    ],
)
def test_unusable_answers_are_errors_and_not_saved(
    tmp_path: Path, response: httpx.Response
) -> None:
    server = Server(tmp_path, lambda request: response)
    with pytest.raises(MetadataError, match="can't use"):
        server.lookup.by_tags(mine())
    assert not list(tmp_path.rglob("*.*"))
    assert not [path for path in tmp_path.rglob("*") if path.is_file()]


def test_musicbrainz_may_not_redirect(tmp_path: Path) -> None:
    server = Server(
        tmp_path, lambda request: httpx.Response(302, headers={"Location": "https://a.test/"})
    )
    with pytest.raises(MetadataError, match="doesn't trust"):
        server.lookup.by_tags(mine())
    assert len(server.requests) == 1


# Saved answers


def age(folder: Path, seconds: float) -> None:
    for path in (folder / "cache").iterdir():
        os.utime(path, (time.time() - seconds,) * 2)


def test_answers_are_saved_until_they_expire(tmp_path: Path) -> None:
    server = Server(tmp_path, always(found()))
    first = server.lookup.by_tags(mine())
    assert server.restart().by_tags(mine()) == first
    assert len(server.requests) == 1
    age(tmp_path, KEEP_FOUND - DAY)
    assert server.lookup.by_tags(mine()) == first
    assert len(server.requests) == 1
    age(tmp_path, KEEP_FOUND + DAY)
    assert server.lookup.by_tags(mine()) == first
    assert len(server.requests) == 2


def test_nothing_found_is_saved_for_less_time(tmp_path: Path) -> None:
    server = Server(tmp_path, always({"recordings": []}))
    for _ in range(2):
        assert server.lookup.by_tags(mine()) == []
    assert len(server.requests) == 2
    age(tmp_path, KEEP_NOTHING + DAY)
    assert server.lookup.by_tags(mine()) == []
    assert len(server.requests) == 4


def test_a_damaged_saved_answer_is_asked_again(tmp_path: Path) -> None:
    server = Server(tmp_path, always(found()))
    first = server.lookup.by_tags(mine())
    for path in (tmp_path / "cache").iterdir():
        path.write_bytes(b"\x1f\x8bdamaged")
    assert server.lookup.by_tags(mine()) == first
    assert len(server.requests) == 2


def test_lookups_work_when_nothing_can_be_saved(tmp_path: Path) -> None:
    (tmp_path / "cache").write_text("a file where the folder should be")
    assert ask(tmp_path, found())


# By sound


def test_fingerprints_are_encoded_like_fpcalc() -> None:
    """Checked against what fpcalc printed with and without -raw for one made-up sound."""
    example = saved("fingerprint")
    raw = np.array(example["raw"], dtype=np.uint32)
    assert encode_fingerprint(raw) == example["compressed"]
    assert encode_fingerprint(np.array([1], dtype=np.uint32)) == "AQAAAQE"


def listen(folder: Path, answer: Any, duration_ms: int = 200_000) -> list[Suggestion]:
    server = Server(folder, always(answer), acoustid_key="app")
    return server.lookup.by_sound(duration_ms, SOUND)


def test_by_sound(tmp_path: Path) -> None:
    server = Server(
        tmp_path,
        always(saved("acoustid")),
        acoustid_key="app-key",
        acoustid_user_key="user-key",
    )
    best = server.lookup.by_sound(200_000, SOUND)[0]
    assert best.source == "acoustid"
    assert best.confidence >= 0.8
    assert best.release_id == RELEASE
    assert best.changes == {
        "title": "Example Song",
        "artist": "First Singer & Second Singer",
        "album": "Example Album",
        "album_artist": "First Singer",
        "year": 2009,
        "track_number": 4,
        "disc_number": 2,
    }
    (request,) = server.requests
    assert request.method == "POST"
    assert request.url == "https://api.acoustid.org/v2/lookup"
    assert request.headers["Acoustid-App-Key"] == "app-key"
    assert request.headers["Acoustid-User-Key"] == "user-key"
    form = httpx.QueryParams(request.content.decode())
    assert form["duration"] == "200"
    assert form["fingerprint"] == encode_fingerprint(SOUND)
    assert "key" not in request.content.decode()

    assert server.restart().by_sound(200_000, SOUND)[0] == best
    assert len(server.requests) == 1


def test_an_uncertain_sound_scores_low(tmp_path: Path) -> None:
    two_albums = saved("acoustid")
    groups = two_albums["results"][0]["recordings"][0]["releasegroups"]
    other = {**groups[0], "id": RELEASE.replace("6", "a"), "title": "Hits"}
    groups.append(other)
    suggestions = listen(tmp_path / "a", two_albums)
    assert len(suggestions) == 2
    assert all(s.confidence < 0.8 for s in suggestions)
    assert "the album isn't certain" in suggestions[0].reasons

    two_songs = saved("acoustid")
    recordings = two_songs["results"][0]["recordings"]
    recordings.append({**recordings[0], "title": "Example Song (Live)"})
    assert all(s.confidence < 0.8 for s in listen(tmp_path / "b", two_songs))

    assert all(s.confidence < 0.8 for s in listen(tmp_path / "c", saved("acoustid"), 206_000))
    assert all(s.confidence <= 0.5 for s in listen(tmp_path / "d", saved("acoustid"), 260_000))
    weak = saved("acoustid")
    weak["results"][0]["score"] = 0.4
    assert listen(tmp_path / "e", weak) == []


@pytest.mark.parametrize(
    ("code", "message"),
    [
        (4, "application key"),
        (6, "user key. Check"),
        (21, "needs a user key as well"),
        (3, "couldn't look up"),
    ],
)
def test_acoustid_problems_are_explained(tmp_path: Path, code: int, message: str) -> None:
    error = {"status": "error", "error": {"code": code, "message": "secret-app"}}
    server = Server(tmp_path, always(error, 400), acoustid_key="secret-app")
    with pytest.raises(MetadataError, match=message) as caught:
        server.lookup.by_sound(200_000, SOUND)
    assert "secret" not in str(caught.value)


def test_by_sound_without_a_key_or_sound_asks_nothing(tmp_path: Path) -> None:
    with pytest.raises(MetadataError, match=r"acoustid\.org"):
        Server(tmp_path, refuse).lookup.by_sound(200_000, SOUND)
    keyed = Server(tmp_path, refuse, acoustid_key="app").lookup
    assert keyed.by_sound(0, SOUND) == []
    assert keyed.by_sound(200_000, SOUND[:0]) == []


def test_acoustid_is_asked_at_most_three_times_a_second(tmp_path: Path) -> None:
    server = Server(tmp_path, always({"status": "ok", "results": []}), acoustid_key="app")
    for n in range(5):
        server.lookup.by_sound(200_000 + n * 1000, SOUND)
    assert np.diff(server.times).min() >= 1 / 3


# Covers


def picture(kind: str = "JPEG") -> bytes:
    data = io.BytesIO()
    Image.new("RGB", (8, 8), "navy").save(data, kind)
    return data.getvalue()


def moved(location: str) -> httpx.Response:
    return httpx.Response(307, headers={"Location": location})


def test_cover_follows_the_archive_and_is_saved(tmp_path: Path) -> None:
    image = picture()

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.scheme == "https"
        if request.url.host == "coverartarchive.org":
            assert request.url.path == f"/release/{RELEASE}/front-1200"
            return moved("http://archive.org/download/x.jpg")
        if request.url.host == "archive.org":
            return moved("https://dn1.ca.archive.org/0/x.jpg")
        return httpx.Response(200, content=image)

    server = Server(tmp_path, handler)
    assert server.lookup.cover(RELEASE) == image
    assert server.restart().cover(RELEASE.upper()) == image
    assert len(server.requests) == 3


def test_missing_cover_is_remembered(tmp_path: Path) -> None:
    server = Server(tmp_path, always({}, 404))
    assert server.lookup.cover(RELEASE) is None
    assert server.lookup.cover(RELEASE) is None
    assert len(server.requests) == 1


def test_cover_without_a_large_copy_uses_the_original(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "coverartarchive.org":
            return moved(f"https://archive.org{request.url.path}")
        if request.url.path.endswith("-1200"):
            return httpx.Response(404)
        return httpx.Response(200, content=picture("PNG"))

    assert Server(tmp_path, handler).lookup.cover(RELEASE) == picture("PNG")


@pytest.mark.parametrize(
    "location",
    [
        "https://archive.org.evil.test/x.jpg",
        "https://evilarchive.org/x.jpg",
        "https://user:pass@archive.org/x.jpg",
        "https://archive.org:8443/x.jpg",
        "http://127.0.0.1/x.jpg",
        "file:///C:/x.jpg",
        "https://[bad",
        "",
    ],
)
def test_cover_never_goes_anywhere_else(tmp_path: Path, location: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "coverartarchive.org"
        return moved(location)

    server = Server(tmp_path, handler)
    with pytest.raises(MetadataError, match="doesn't trust"):
        server.lookup.cover(RELEASE)
    assert len(server.requests) <= 5


@pytest.mark.parametrize("content", [b"<html>", picture("GIF"), b"", picture()[:40]])
def test_unusable_covers_are_not_returned(tmp_path: Path, content: bytes) -> None:
    server = Server(tmp_path, lambda request: httpx.Response(200, content=content))
    assert server.lookup.cover(RELEASE) is None


def test_huge_covers_are_not_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("redock.metadata.online.MAX_IMAGE_BYTES", 1000)
    server = Server(tmp_path, lambda request: httpx.Response(200, content=picture() * 100))
    assert server.lookup.cover(RELEASE) is None


def test_cover_checks_the_id(tmp_path: Path) -> None:
    with pytest.raises(MetadataError, match="ID isn't valid"):
        Server(tmp_path, refuse).lookup.cover("../../secrets")
