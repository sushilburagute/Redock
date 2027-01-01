import pytest

from redock.spotify.matching import OwnedSong, SpotifySong, match_songs


def own(track_id: int, title: str, artist: str, seconds: int, album: str = "") -> OwnedSong:
    return OwnedSong(
        track_id=track_id, title=title, artist=artist, album=album, duration_ms=seconds * 1000
    )


OWNED = [
    own(1, "Tum Hi Ho", "Mithoon, Arijit Singh", 262, "Aashiqui 2"),
    own(2, "Chaiyya Chaiyya", "Sukhwinder Singh, Sapna Awasthi", 413, "Dil Se"),
    own(3, "When I Come Around", "Green Day", 178, "Dookie"),
    own(4, "When I Come Around (Live)", "Green Day", 190, "Bullet in a Bible"),
    own(5, "Killer Queen - Remastered 2011", "Queen", 180, "Sheer Heart Attack"),
    own(6, "Hello", "Adele", 295, "25"),
    own(7, "Kesariya (Lo-Fi Mix)", "Pritam, Arijit Singh", 200),
    own(8, "दिल से", "A.R. Rahman", 300),
    own(9, "Shine On (Pt. 1)", "Pink Floyd", 810),
    own(10, "Twice", "Band", 200, "First"),
    own(11, "Twice", "Band", 201, "Second"),
]


@pytest.mark.parametrize(
    ("title", "artist", "seconds", "album", "verdict", "track_id"),
    [
        ('Tum Hi Ho - From "Aashiqui 2"', "Arijit Singh", 262, "", "matched", 1),
        ("Chaiyya Chaiyya", "A.R. Rahman", 412, "Dil Se", "check", 2),
        ("When I Come Around", "Green Day", 178, "", "matched", 3),
        ("When I Come Around - Live", "Green Day", 191, "", "matched", 4),
        ("When I Come Around - Live at Reading", "Green Day", 240, "", "check", 4),
        ("Killer Queen", "Queen", 181, "", "matched", 5),
        ("Hello", "Lionel Richie", 250, "", "missing", None),
        ("Hello (feat. Someone)", "Adele, Someone", 296, "", "matched", 6),
        ("Kesariya", "Pritam, Arijit Singh", 268, "", "check", 7),
        ("दिल से", "A.R. Rahman", 300, "", "matched", 8),
        ("दल से", "A.R. Rahman", 300, "", "missing", None),
        ("Shine On (Pt. 2)", "Pink Floyd", 810, "", "missing", None),
        ("Twice", "Band", 200, "Second", "matched", 11),
        ("Hello", "Adele", 0, "", "check", 6),
        ("", "", 0, "", "missing", None),
    ],
)
def test_each_song_gets_an_honest_answer(
    title: str, artist: str, seconds: int, album: str, verdict: str, track_id: int | None
) -> None:
    song = SpotifySong(
        uri="spotify:track:x",
        title=title,
        artist=artist,
        album=album,
        duration_ms=seconds * 1000,
    )
    (found,) = match_songs([song], OWNED, {})
    assert (found.verdict, found.track_id) == (verdict, track_id)
    assert bool(found.why) == (verdict == "check")


def test_the_owners_answer_always_wins() -> None:
    song = SpotifySong(uri="u", title="Hello", artist="Adele", duration_ms=295_000)
    assert match_songs([song], OWNED, {"u": None})[0].verdict == "missing"
    assert match_songs([song], OWNED, {"u": 3})[0].track_id == 3
    gone = match_songs([song], OWNED, {"u": 999})[0]
    assert (gone.verdict, gone.track_id) == ("matched", 6)
