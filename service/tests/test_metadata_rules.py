import random

import pytest

from redock.metadata.rules import Style, album_choices, split_artists, tidy, track_numbers
from redock.songs import Song

BLANK = Song(
    id="m1",
    in_library=True,
    on_ipod=False,
    title="",
    artist="",
    album="",
    album_artist="",
    composer="",
    genre="",
    year=0,
    track_number=0,
    disc_number=0,
    compilation=False,
    duration_ms=0,
    bitrate_kbps=320,
    size=1,
    format="mp3",
    kind="music",
    plays=0,
    rating=0,
    last_played=0,
    skips=0,
    added=0,
    has_artwork=False,
    cover="",
    path="",
    problem=None,
    missing=[],
)
STYLES = [
    Style(
        artist_separator=separator,
        featuring=featuring,
        drop_remastered=drop,
        drop_soundtrack_suffix=drop,
    )
    for separator in (", ", "; ", " & ")
    for featuring in ("title", "artist", "leave")
    for drop in (False, True)
]


def song(**tags: object) -> Song:
    return BLANK.model_copy(update=tags)


def test_only_changed_fields_are_returned() -> None:
    assert tidy(song(title="Halo", artist="Beyoncé", genre="Pop"), Style()) == {}
    assert tidy(song(title="  Halo ", artist="A  B", genre="Pop\t"), Style()) == {
        "title": "Halo",
        "artist": "A B",
        "genre": "Pop",
    }


def test_a_title_is_never_emptied() -> None:
    assert tidy(song(title="   ", album="  "), Style()) == {"album": ""}
    drop = Style(drop_remastered=True, drop_soundtrack_suffix=True)
    assert tidy(song(title="(Remastered)", album="[OST]"), drop) == {}


@pytest.mark.parametrize(
    "name",
    [
        "Simon & Garfunkel",
        "Earth, Wind & Fire",
        "Florence + The Machine",
        "AC/DC",
        "Tyler, The Creator",
        "Crosby, Stills, Nash & Young",
        "Daryl Hall & John Oates",
        "Nick Cave & The Bad Seeds",
        "Bob Marley & the Wailers",
        "Bruce Springsteen & E Street Band",
        "Harry Connick, Jr.",
        "Rahman, A. R.",
        "10,000 Maniacs",
        "Mumford & Sons",
        "Little Feat",
        "Peter Bjorn and John",
        "Shankar–Ehsaan–Loy",
    ],
)
@pytest.mark.parametrize("separator", [", ", "; ", " & "])
def test_one_act_is_never_split(name: str, separator: str) -> None:
    style = Style(artist_separator=separator)  # type: ignore[arg-type]
    assert tidy(song(artist=name, album_artist=name), style) == {}
    assert split_artists(name) == [name]


@pytest.mark.parametrize(
    ("artist", "comma", "semicolon"),
    [
        ("Arijit Singh;Shreya Ghoshal", "Arijit Singh, Shreya Ghoshal", None),
        ("Arijit Singh & KK", "Arijit Singh, KK", "Arijit Singh; KK"),
        ("A. R. Rahman / Pritam", "A. R. Rahman, Pritam", "A. R. Rahman; Pritam"),
        ("Arijit Singh,Shreya Ghoshal", "Arijit Singh, Shreya Ghoshal", None),
        (
            "Simon & Garfunkel, Arijit Singh",
            "Simon & Garfunkel, Arijit Singh",
            "Simon & Garfunkel; Arijit Singh",
        ),
        ("KK ft. Arijit Singh & Shaan", "KK feat. Arijit Singh, Shaan", None),
        ("KK (Featuring Shaan)", "KK feat. Shaan", "KK feat. Shaan"),
    ],
)
def test_artist_separators(artist: str, comma: str, semicolon: str | None) -> None:
    assert ({"artist": artist} | tidy(song(artist=artist), Style()))["artist"] == comma
    style = Style(artist_separator="; ")
    expected = semicolon or comma.replace(", ", "; ")
    assert ({"artist": artist} | tidy(song(artist=artist), style))["artist"] == expected


def test_stray_semicolons() -> None:
    assert tidy(song(artist="; KK;"), Style()) == {"artist": "KK"}
    assert tidy(song(artist=";"), Style()) == {}


def test_names_with_commas_keep_their_semicolons() -> None:
    assert tidy(song(artist="Tyler, The Creator;KK"), Style()) == {
        "artist": "Tyler, The Creator; KK"
    }


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Stay (ft. Shaan)", "Stay (feat. Shaan)"),
        ("Stay [Featuring Shaan]", "Stay [feat. Shaan]"),
        ("Stay ft Shaan", "Stay feat. Shaan"),
        ("Six Ft. Under", "Six Ft. Under"),
        ("20 ft Deep", "20 ft Deep"),
        ("No Small Feat Of Mine", "No Small Feat Of Mine"),
        ("Left Foot", "Left Foot"),
        ("ft. Shaan", "ft. Shaan"),
    ],
)
def test_featuring_is_spelled_one_way(title: str, expected: str) -> None:
    assert ({"title": title} | tidy(song(title=title), Style()))["title"] == expected


def test_featuring_moves_where_the_owner_wants_it() -> None:
    in_title = song(title="Stay (ft. Shaan & Arijit Singh) [Remix]", artist="KK")
    assert tidy(in_title, Style(featuring="artist")) == {
        "title": "Stay [Remix]",
        "artist": "KK feat. Shaan, Arijit Singh",
    }
    in_artist = song(title="Stay", artist="KK featuring Shaan")
    assert tidy(in_artist, Style(featuring="title")) == {
        "title": "Stay (feat. Shaan)",
        "artist": "KK",
    }
    both = song(title="Stay (feat. Shaan)", artist="KK feat. Shaan")
    assert tidy(both, Style(featuring="title")) == {"artist": "KK"}
    assert tidy(both, Style(featuring="artist")) == {"title": "Stay"}
    listed = song(title="Stay (feat. Shaan)", artist="KK, Shaan")
    assert tidy(listed, Style(featuring="artist")) == {"title": "Stay"}
    conflict = song(title="Stay (feat. Mika)", artist="KK feat. Shaan")
    assert tidy(conflict, Style(featuring="artist")) == {}


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Halo (Remastered)", "Halo"),
        ("Halo - 2011 Remaster", "Halo"),
        ("Halo [Remastered 2009]", "Halo"),
        ("Halo (Digitally Remastered Version)", "Halo"),
        ("Halo (Live) [Remastered]", "Halo (Live)"),
        ("Halo (Live, Remastered)", "Halo (Live, Remastered)"),
        ("Halo (2011)", "Halo (2011)"),
        ("Halo (Mono Remaster)", "Halo (Mono Remaster)"),
        ("Remastered", "Remastered"),
    ],
)
def test_dropping_remastered(title: str, expected: str) -> None:
    untidy = song(title=title, album=title)
    assert tidy(untidy, Style()) == {}
    found = {"title": title, "album": title} | tidy(untidy, Style(drop_remastered=True))
    assert found == {"title": expected, "album": expected}


@pytest.mark.parametrize(
    ("album", "expected"),
    [
        ("Kabir Singh (Original Motion Picture Soundtrack)", "Kabir Singh"),
        ("Kabir Singh [OST]", "Kabir Singh"),
        ("Kabir Singh OST", "Kabir Singh"),
        ("Kabir Singh - Original Soundtrack", "Kabir Singh"),
        ("Kabir Singh: Original Motion Picture Soundtrack", "Kabir Singh"),
        ("Kabir Singh Original Motion Picture Soundtrack", "Kabir Singh"),
        ("Drive (Music From and Inspired by the Motion Picture)", "Drive"),
        ("Drive (Original Score)", "Drive (Original Score)"),
        ("Drive, Vol. 2 (Soundtrack)", "Drive, Vol. 2"),
        ("The Soundtrack", "The Soundtrack"),
        ("Soundtrack to My Life", "Soundtrack to My Life"),
        ("दिल से (Original Motion Picture Soundtrack)", "दिल से"),
    ],
)
def test_dropping_the_soundtrack_suffix(album: str, expected: str) -> None:
    assert tidy(song(album=album), Style()) == {}
    found = {"album": album} | tidy(song(album=album), Style(drop_soundtrack_suffix=True))
    assert found["album"] == expected


@pytest.mark.parametrize("style", STYLES)
def test_hindi_is_untouched(style: Style) -> None:
    # The second title has a zero-width joiner, which changes how its letters are drawn.
    for title in ("दिल से", "क्\u200dया हुआ", "ज़िंदगी", "तुम ही हो"):
        hindi = song(title=title, artist="अरिजीत सिंह", album="आशिक़ी 2", composer="मिथुन")
        assert tidy(hindi, style) == {}


@pytest.mark.parametrize("style", STYLES)
def test_a_second_run_changes_nothing(style: Style) -> None:
    rng = random.Random(7)
    names = (
        "KK|Arijit Singh|Tyler, The Creator|Simon & Garfunkel|AC/DC|The Who|Little Feat|"
        "A. R. Rahman|अरिजीत सिंह|X|Foo|Foo Bar Band||ft|Jr.|Ghoshal, Shreya|M&M"
    ).split("|")
    marks = ", |,| & |&|;|; | / |/| ft. | feat | (feat. |) | x ".split("|")
    asides = (
        "(Remastered)|- 2011 Remaster|[OST]|(Live)|(ft. KK)|feat. Shaan|(|)|: OST|-|OST|"
        "(Original Soundtrack)|- Original Motion Picture Soundtrack|[Featuring A & B]|"
        "(Remix ft. KK)| |Six Ft. Under|दिल से|feat."
    ).split("|")

    def credit() -> str:
        return "".join(rng.choice(names) + rng.choice(marks) for _ in range(rng.randint(0, 4)))

    for _ in range(1000):
        untidy = song(
            title="Song " * rng.randint(0, 1) + "  ".join(rng.choices(asides, k=3)),
            artist=credit() + rng.choice(names),
            album="Film " * rng.randint(0, 1) + " ".join(rng.choices(asides, k=3)),
            album_artist=credit(),
            composer=credit() + rng.choice(names),
        )
        once = untidy.model_copy(update=tidy(untidy, style))
        assert tidy(once, style) == {}, untidy


def test_album_choices_give_real_names_and_counts() -> None:
    songs = [
        song(id="m1", track_number=1, artist="KK & Shaan", composer="Pritam"),
        song(id="m2", track_number=2, artist="Arijit Singh", composer="Pritam; Mithoon"),
        song(id="m3", track_number=3, artist="Arijit Singh feat. KK", composer=""),
    ]
    choices = album_choices(songs)
    assert (choices.composer, choices.composer_songs) == ("Pritam", 2)
    assert (choices.first_artist, choices.first_artist_songs) == ("Arijit Singh", 2)
    assert choices.songs == 3


def test_album_choices_keep_a_team_together_and_allow_no_composer() -> None:
    team = [song(id=f"m{n}", composer="Vishal Dadlani & Shekhar Ravjiani") for n in range(3)]
    assert album_choices(team).composer == "Vishal Dadlani & Shekhar Ravjiani"
    assert album_choices([song(artist="KK")]).composer == ""
    assert album_choices([]).songs == 0


def test_album_choices_learn_one_word_names_from_the_album() -> None:
    songs = [song(id="m1", artist="Nikhita"), song(id="m2", artist="Nikhita, Arijit Singh")]
    choices = album_choices(songs)
    assert (choices.first_artist, choices.first_artist_songs) == ("Nikhita", 2)


def numbered(*paths: str, **tags: object) -> list[Song]:
    return [song(id=f"m{n}", title="T", path=path, **tags) for n, path in enumerate(paths)]


def test_track_numbers_come_from_clear_file_names() -> None:
    assert track_numbers(numbered("A/01 - One.mp3", "A\\02. Two.mp3", "A/03 Three.mp3")) == {
        "m0": 1,
        "m1": 2,
        "m2": 3,
    }
    assert track_numbers(numbered("1-03 Song.mp3", "1-04 Other.mp3")) == {"m0": 3, "m1": 4}
    assert track_numbers(numbered("04 - 99 Problems.mp3")) == {"m0": 4}


@pytest.mark.parametrize(
    "paths",
    [
        ("01 - One.mp3", "Two.mp3"),
        ("01 - One.mp3", "01 - Two.mp3"),
        ("1-01 One.mp3", "2-01 Two.mp3"),
        ("7 Rings.mp3",),
        ("99 Problems.mp3",),
        ("1-800-273-8255.mp3",),
        ("1999 - Party.mp3",),
        ("00 - Hidden.mp3",),
    ],
)
def test_unclear_file_names_give_no_numbers(paths: tuple[str, ...]) -> None:
    assert track_numbers(numbered(*paths)) == {}


def test_track_numbers_respect_existing_tags() -> None:
    first, second = numbered("01 - One.mp3", "02 - Two.mp3")
    right = first.model_copy(update={"track_number": 1})
    assert track_numbers([right, second]) == {"m1": 2}
    wrong = first.model_copy(update={"track_number": 5})
    assert track_numbers([wrong, second]) == {}
    disc_two = second.model_copy(update={"disc_number": 2, "path": "1-02 Two.mp3"})
    assert track_numbers([right, disc_two]) == {}
    named = song(title="03 Bonnie & Clyde", path="03 Bonnie & Clyde.mp3")
    assert track_numbers([named]) == {}
