"""The tag writer: every test checks that the original song isn't touched."""

import hashlib
import io
import os
import random
import struct
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from mutagen.apev2 import APEBinaryValue, APEv2
from mutagen.flac import FLAC, Picture
from mutagen.id3 import (
    APIC,
    CHAP,
    COMM,
    ID3,
    POPM,
    SYLT,
    TCON,
    TDAT,
    TDOR,
    TDRC,
    TIT2,
    TPE1,
    TPOS,
    TRCK,
    TXXX,
    TYER,
    USLT,
)
from mutagen.mp4 import MP4, MP4Cover, MP4FreeForm
from PIL import Image

from redock.engine.contract import TagChanges
from redock.library import tags
from redock.library.audio import read_audio
from redock.library.tags import CoverChange, EditedCopy, TagWriteError, write_edited_copy
from redock.sample.music import make_cover, write_mp3

HINDI = "तुम ही हो"
FRONT, OTHER, BACK = make_cover("front", 60), make_cover("other", 60), make_cover("back", 60)
ALL_FIELDS = TagChanges(
    title=HINDI,
    artist="अरिजीत सिंह",
    album="Beyoncé’s “Best”",
    album_artist="Various",
    composer="Mithoon",
    genre="Bollywood",
    year=2013,
    track_number=4,
    disc_number=2,
    compilation=True,
)
CLEAR_ALL = TagChanges(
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
)


def png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 30), "red").save(out, "PNG")
    return out.getvalue()


def big_cover() -> bytes:
    """A JPEG of about 1 MB."""
    out = io.BytesIO()
    noise = random.Random(1).randbytes(950 * 950 * 3)
    Image.frombytes("RGB", (950, 950), noise).save(out, "JPEG", quality=95)
    assert len(out.getvalue()) > 900_000
    return out.getvalue()


# --- Generated songs -----------------------------------------------------------------


def make_mp3(path: Path) -> Path:
    write_mp3(path, audio="mp3")
    ID3(path).delete(path)
    return path


def flac_block(kind: int, data: bytes, last: bool = False) -> bytes:
    return bytes((kind | (0x80 if last else 0),)) + len(data).to_bytes(3, "big") + data


def make_flac(
    path: Path, *, checksum: bool = True, blocks: bytes = b"", tail: bytes = b""
) -> Path:
    samples = 44_100 * 3
    info = struct.pack(">HH", 4096, 4096) + bytes(6)
    info += (44_100 << 44 | 1 << 41 | 15 << 36 | samples).to_bytes(8, "big")
    info += hashlib.md5(b"flac").digest() if checksum else bytes(16)
    audio = b"\xff\xf8" + random.Random("flac").randbytes(3000)
    path.write_bytes(b"fLaC" + flac_block(0, info, last=not blocks) + blocks + audio + tail)
    return path


def box(name: bytes, body: bytes) -> bytes:
    return struct.pack(">I4s", len(body) + 8, name) + body


CHUNKS = [random.Random(n).randbytes(300) for n in range(5)]


def make_m4a(path: Path, *, audio_first: bool = False, wide: bool = False) -> Path:
    """Two tracks, like a song with a chapter track, sharing five chunks."""

    def moov(base: int) -> bytes:
        def trak(kind: bytes, chunks: list[int]) -> bytes:
            offsets = [base + 300 * n for n in chunks]
            name, code = (b"co64", "Q") if wide else (b"stco", "I")
            table = box(name, struct.pack(f">II{len(chunks)}{code}", 0, len(chunks), *offsets))
            mdhd = box(b"mdhd", struct.pack(">IIIIII", 0, 0, 0, 44_100, 44_100 * 3, 0))
            hdlr = box(b"hdlr", bytes(8) + kind + bytes(13))
            return box(b"trak", box(b"mdia", mdhd + hdlr + box(b"minf", box(b"stbl", table))))

        mvhd = box(b"mvhd", struct.pack(">IIIII", 0, 0, 0, 1000, 3000) + bytes(80))
        return box(b"moov", mvhd + trak(b"soun", [0, 1, 3]) + trak(b"text", [2, 4]))

    start = box(b"ftyp", b"M4A \0\0\0\0M4A mp42")
    mdat = box(b"mdat", b"".join(CHUNKS))
    if audio_first:
        path.write_bytes(start + mdat + moov(len(start) + 8))
    else:
        path.write_bytes(start + moov(len(start) + len(moov(0)) + 8) + mdat)
    return path


def m4a_chunks(path: Path) -> list[bytes]:
    """Follow each chunk table to the audio, without using the code under test."""
    data = path.read_bytes()
    found: list[bytes] = []
    for name, code, size in ((b"stco", "I", 4), (b"co64", "Q", 8)):
        at = data.find(name)
        while at >= 0:
            count = int.from_bytes(data[at + 8 : at + 12], "big")
            body = data[at + 12 : at + 12 + count * size]
            found += [data[o : o + 300] for o in struct.unpack(f">{count}{code}", body)]
            at = data.find(name, at + 4)
    return found


MAKERS: dict[str, Callable[[Path], Path]] = {
    "mp3": make_mp3,
    "flac": make_flac,
    "m4a": make_m4a,
}


@pytest.fixture(params=list(MAKERS))
def song(request: pytest.FixtureRequest, tmp_path: Path) -> Path:
    """A song with no tags at all, in each format."""
    return MAKERS[request.param](tmp_path / f"song.{request.param}")


@pytest.fixture
def mp3(tmp_path: Path) -> Path:
    return make_mp3(tmp_path / "song.mp3")


@pytest.fixture
def flac(tmp_path: Path) -> Path:
    return make_flac(tmp_path / "song.flac")


@pytest.fixture
def m4a(tmp_path: Path) -> Path:
    return make_m4a(tmp_path / "song.m4a")


_count = iter(range(10_000))


def edit(source: Path, cover: CoverChange | None = None, **changes: Any) -> Path:
    return apply(source, TagChanges(**changes), cover)


def apply(source: Path, changes: TagChanges, cover: CoverChange | None = None) -> Path:
    """Edit a song and check everything that must hold for every edit."""
    data, state = source.read_bytes(), source.stat().st_mtime_ns
    target = source.with_name(f"copy{next(_count)}{source.suffix}")
    done = write_edited_copy(source, target, changes, cover)
    assert source.read_bytes() == data
    assert source.stat().st_mtime_ns == state
    new = target.read_bytes()
    assert done == EditedCopy(
        audio_hash=read_audio(source).audio_hash,
        sha256=hashlib.sha256(new).hexdigest(),
        size=len(new),
    )
    if source.suffix == ".m4a":
        assert sorted(m4a_chunks(target)) == sorted(CHUNKS)
    return target


def raw(path: Path) -> ID3:
    """The ID3v2 tag without mutagen's conversions or its look at ID3v1."""
    return ID3(path, translate=False, load_v1=False)


def add_v1(path: Path, title: str, artist: str, *, track: int = 3, genre: int = 17) -> None:
    def text(value: str, size: int) -> bytes:
        return value.encode("latin-1")[:size].ljust(size, b"\0")

    path.write_bytes(
        path.read_bytes()
        + b"TAG"
        + text(title, 30)
        + text(artist, 30)
        + text("Old album", 30)
        + b"1999"
        + text("my comment", 28)
        + bytes((0, track, genre))
    )


# --- Every format --------------------------------------------------------------------


def test_sets_and_clears_every_field(song: Path) -> None:
    full = apply(song, ALL_FIELDS, CoverChange(FRONT))
    after = read_audio(full)
    assert after.title == HINDI
    assert after.artist == "अरिजीत सिंह"
    assert (after.year, after.track_number, after.disc_number) == (2013, 4, 2)
    assert after.compilation
    assert after.artwork == FRONT

    empty = read_audio(apply(full, CLEAR_ALL, CoverChange(None)))
    assert (empty.title, empty.genre, empty.year, empty.compilation) == ("", "", 0, False)
    assert empty.artwork is None


def test_audio_never_changes_over_many_edits(song: Path) -> None:
    original = read_audio(song).audio_hash
    rng = random.Random(7)
    covers = [None, CoverChange(None), CoverChange(FRONT), CoverChange(big_cover())]
    current = song
    for _ in range(25):
        words = " ".join(
            rng.choice([HINDI, "Love", "é", "“Live”"]) for _ in range(rng.randrange(90))
        )
        field = rng.choice(["title", "artist", "album", "genre", "composer", "album_artist"])
        current = edit(
            current,
            rng.choice(covers),
            **{field: words},
            year=rng.randrange(3000),
            track_number=rng.randrange(300),
        )
        assert read_audio(current).audio_hash == original


def test_asking_for_nothing_or_the_same_gives_an_identical_file(song: Path) -> None:
    full = apply(song, ALL_FIELDS, CoverChange(FRONT))
    assert edit(full).read_bytes() == full.read_bytes()
    assert apply(full, ALL_FIELDS, CoverChange(FRONT)).read_bytes() == full.read_bytes()
    assert apply(song, CLEAR_ALL, CoverChange(None)).read_bytes() == song.read_bytes()


def test_a_small_edit_reuses_the_padding(song: Path) -> None:
    full = apply(song, ALL_FIELDS)
    assert edit(full, title="Short").stat().st_size == full.stat().st_size


def test_large_and_png_covers(song: Path) -> None:
    large = edit(song, CoverChange(big_cover()), title="A")
    small = edit(large, CoverChange(png()))
    assert read_audio(small).artwork == png()
    assert small.stat().st_size < song.stat().st_size + 20_000


@pytest.mark.parametrize(
    "changes",
    [
        {"year": 10_000},
        {"year": -1},
        {"track_number": 10_000},
        {"disc_number": 1000},
        {"title": "a\0b"},
        {"artist": "\ud800"},
    ],
)
def test_refuses_bad_values_before_writing(song: Path, changes: dict[str, Any]) -> None:
    target = song.with_name(f"new{song.suffix}")
    with pytest.raises(TagWriteError):
        write_edited_copy(song, target, TagChanges(**changes))
    with pytest.raises(TagWriteError, match="JPEG or PNG"):
        write_edited_copy(song, target, TagChanges(), CoverChange(b"not an image"))
    assert list(song.parent.iterdir()) == [song]


def test_never_replaces_a_file_that_exists(song: Path) -> None:
    target = song.with_name(f"new{song.suffix}")
    target.write_bytes(b"precious")
    with pytest.raises(TagWriteError, match="already exists"):
        write_edited_copy(song, target, TagChanges(title="A"))
    assert target.read_bytes() == b"precious"
    with pytest.raises(TagWriteError, match="already exists"):
        write_edited_copy(song, song, TagChanges(title="A"))


def test_refuses_another_file_type(song: Path, tmp_path: Path) -> None:
    with pytest.raises(TagWriteError, match="must end in"):
        write_edited_copy(song, tmp_path / "new.tmp", TagChanges(title="A"))
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"RIFF")
    with pytest.raises(TagWriteError, match="can only edit"):
        write_edited_copy(wav, tmp_path / "b.wav", TagChanges(title="A"))


@pytest.mark.parametrize("step", ["write", "fsync", "verify", "interrupt", "moved"])
def test_a_failure_leaves_no_copy(
    song: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    data, target = song.read_bytes(), song.with_name(f"new{song.suffix}")

    def full(*args: Any) -> Any:
        assert target.exists()
        raise OSError(28, "No space left on device")

    def interrupted(*args: Any) -> Any:
        raise KeyboardInterrupt

    def half_written(original: Any, parts: Any) -> Any:
        yield b"half a song"
        full()

    def quiet_damage(original: Any, parts: Any) -> Any:
        yield from [data[:-1], b"\x55"]

    def edited_meanwhile(descriptor: int) -> None:
        os.utime(song, ns=(1, 1))

    match step:
        case "write":
            monkeypatch.setattr(tags, "_chunks", half_written)
        case "fsync":
            monkeypatch.setattr(tags, "force_to_drive", full)
        case "verify":
            monkeypatch.setattr(tags, "_chunks", quiet_damage)
        case "interrupt":
            monkeypatch.setattr(tags, "force_to_drive", interrupted)
        case "moved":
            monkeypatch.setattr(tags, "force_to_drive", edited_meanwhile)
    expected = KeyboardInterrupt if step == "interrupt" else TagWriteError
    with pytest.raises(expected):
        write_edited_copy(song, target, TagChanges(title="A"))
    assert list(song.parent.iterdir()) == [song]
    assert song.read_bytes() == data


def test_damaged_songs_are_refused(song: Path) -> None:
    target = song.with_name(f"new{song.suffix}")
    for data in (b"", b"nonsense" * 50, song.read_bytes()[:30]):
        song.write_bytes(data)
        with pytest.raises(TagWriteError):
            write_edited_copy(song, target, TagChanges(title="A"))
        assert not target.exists()


# --- MP3 -----------------------------------------------------------------------------


def rich_id3(path: Path, version: int) -> None:
    tag = ID3()
    tag.add(TIT2(encoding=1, text=["Old"]))
    tag.add(TPE1(encoding=1, text=["One", "Two"]))
    tag.add(TCON(encoding=0, text=["(17)"]))
    tag.add(TRCK(encoding=0, text=["3/12"]))
    tag.add(TPOS(encoding=0, text=["1/2"]))
    if version == 4:
        tag.add(TDRC(encoding=0, text=["2001-05-17"]))
        tag.add(TDOR(encoding=0, text=["1970"]))
    else:
        tag.add(TYER(encoding=0, text=["2001"]))
        tag.add(TDAT(encoding=0, text=["1705"]))
    tag.add(USLT(encoding=1, lang="hin", desc="", text=HINDI))
    tag.add(SYLT(encoding=1, lang="hin", format=2, type=1, desc="", text=[(HINDI, 100)]))
    tag.add(POPM(email="me@example.com", rating=196, count=12))
    tag.add(COMM(encoding=0, lang="eng", desc="", text=["Nice"]))
    tag.add(TXXX(encoding=0, desc="REPLAYGAIN_TRACK_GAIN", text=["-6.5 dB"]))
    tag.add(
        CHAP(element_id="c1", start_time=0, end_time=9, start_offset=1, end_offset=2,
             sub_frames=[TIT2(encoding=0, text=["Intro"])])
    )  # fmt: skip
    tag.add(APIC(encoding=0, mime="image/jpeg", type=4, desc="back", data=BACK))
    tag.add(APIC(encoding=1, mime="image/jpeg", type=3, desc="सामने", data=FRONT))
    tag.save(path, v1=0, v2_version=version, v23_sep=None, padding=lambda info: 300)
    # Frames mutagen doesn't know, including one it can't even decode.
    with open(path, "rb") as file:
        data = file.read()
    size = int.from_bytes(data[6:10], "big")
    plain = sum((size >> 8 * n & 0x7F) << 7 * n for n in range(4))
    extra = b"XYZW\0\0\0\x05\0\0\xff\xe0abc" + b"PRIV\0\0\0\x04\0\x40\x01\xff\xfe\x00"
    # mutagen wrote 300 bytes of padding, so these fit in it.
    end = 10 + plain
    at = end - 300
    path.write_bytes(data[:at] + extra + data[at + len(extra) :])


def frames(path: Path, *without: str) -> dict[str, Any]:
    """Each frame's exact bytes."""
    tag = tags.mp3.Id3Tag.parse(path.read_bytes()[: ID3(path).size])
    found: dict[str, Any] = {}
    for frame in tag.frames:
        if frame.name not in without:
            found.setdefault(frame.name, []).append((frame.raw_name, frame.flags, frame.body))
    return found


@pytest.mark.parametrize("version", [3, 4])
def test_id3_keeps_its_version_and_everything_else(mp3: Path, version: int) -> None:
    rich_id3(mp3, version)
    before = frames(mp3, "TIT2", "APIC")
    assert "XYZW" in before and "PRIV" in before
    after = edit(mp3, CoverChange(OTHER), title=HINDI)
    assert raw(after).version == (2, version, 0)
    assert frames(after, "TIT2", "APIC") == before
    assert raw(after)["TIT2"].text == [HINDI]
    assert raw(after)["TIT2"].encoding == (3 if version == 4 else 1)
    pictures = {p.type: (p.desc, p.data) for p in raw(after).getall("APIC")}
    assert pictures == {3: ("सामने", OTHER), 4: ("back", BACK)}


@pytest.mark.parametrize("version", [3, 4])
def test_id3_totals_values_and_dates(mp3: Path, version: int) -> None:
    rich_id3(mp3, version)
    assert read_audio(mp3).artist == "One; Two"
    after = edit(mp3, track_number=4, disc_number=2, artist="One; तीन", year=2002)
    tag = raw(after)
    assert tag["TRCK"].text == ["4/12"]
    assert tag["TPOS"].text == ["2/2"]
    assert tag["TPE1"].text == ["One", "तीन"]
    assert "TDAT" not in tag
    if version == 3:
        assert tag["TYER"].text == ["2002"]
        assert "TDRC" not in tag
    else:
        assert str(tag["TDRC"]) == "2002"
        assert str(tag["TDOR"]) == "1970"
        assert "TYER" not in tag
    # Naming the year it already has doesn't lose the day and month.
    same = raw(edit(mp3, year=2001, title="New"))
    assert ("TDAT" in same) if version == 3 else (str(same["TDRC"]) == "2001-05-17")
    # Without a year, nothing else is shown as the year.
    assert read_audio(edit(mp3, year=0)).year == 0


def test_removing_the_cover_removes_every_picture(mp3: Path) -> None:
    rich_id3(mp3, 3)
    assert raw(edit(mp3, CoverChange(None))).getall("APIC") == []


def test_a_new_front_cover_keeps_a_lone_back_cover(mp3: Path) -> None:
    tag = ID3()
    tag.add(APIC(encoding=0, mime="image/jpeg", type=4, desc="", data=BACK))
    tag.save(mp3)
    after = edit(mp3, CoverChange(FRONT))
    assert [p.type for p in ID3(after).getall("APIC")] == [4, 3]


def test_a_cover_marked_other_is_replaced(mp3: Path) -> None:
    tag = ID3()
    tag.add(APIC(encoding=0, mime="image/jpeg", type=0, desc="", data=FRONT))
    tag.save(mp3)
    (picture,) = ID3(edit(mp3, CoverChange(OTHER))).getall("APIC")
    assert (picture.type, picture.data) == (3, OTHER)


def id3_header(version: int, flags: int, body: bytes) -> bytes:
    size = bytes(len(body) >> shift & 0x7F for shift in (21, 14, 7, 0))
    return bytes((*b"ID3", version, 0, flags)) + size + body


def test_id3v22_stays_id3v22(mp3: Path) -> None:
    def frame(name: bytes, body: bytes) -> bytes:
        return name + len(body).to_bytes(3, "big") + body

    kept = (
        frame(b"COM", b"\0eng\0Nice") + frame(b"ZZZ", b"unknown") + frame(b"ULT", b"\0eng\0La")
    )
    body = frame(b"TT2", b"\0Old\0") + kept + frame(b"TRK", b"\x003/12\0")
    body += frame(b"TYE", b"\x001999") + frame(b"PIC", b"\0JPG\x03\0" + FRONT)
    mp3.write_bytes(id3_header(2, 0, body + bytes(100)) + mp3.read_bytes())
    after = apply(mp3, ALL_FIELDS, CoverChange(png()))
    data = after.read_bytes()
    assert data[:4] == b"ID3\x02"
    assert kept in data
    assert frame(b"TRK", b"\x004/12") in data
    assert frame(b"TCP", b"\x001") in data
    assert b"\0PNG\x03\0" + png() in data


@pytest.mark.parametrize("version", [2, 3, 4])
def test_unsynchronised_tags(mp3: Path, version: int) -> None:
    def frame(name: bytes, body: bytes, short: bytes) -> bytes:
        if version == 2:
            return short + len(body).to_bytes(3, "big") + body
        return name + len(body).to_bytes(4, "big") + b"\0\0" + body

    lyrics = b"\x01eng\xff\xfe\0\0\xff\xfe" + HINDI.encode("utf-16-le")
    safe = lyrics.replace(b"\xff", b"\xff\0")
    inner = lyrics if version < 4 else safe
    body = frame(b"TIT2", b"\0Old", b"TT2") + frame(b"USLT", inner, b"ULT")
    if version < 4:
        body = body.replace(b"\xff", b"\xff\0")
    mp3.write_bytes(id3_header(version, 0x80, body) + mp3.read_bytes())
    assert ID3(mp3).getall("USLT")[0].text == HINDI
    after = edit(mp3, CoverChange(FRONT), artist=HINDI)
    assert ID3(after).getall("USLT")[0].text == HINDI
    assert read_audio(after).title == "Old"


def test_extended_header_and_plain_sizes(mp3: Path) -> None:
    audio = mp3.read_bytes()
    title = b"TIT2\0\0\0\x04\0\0\0Old"
    # A 2.3 extended header with a checksum, which the edit would make wrong.
    extended = b"\0\0\0\x0a\x80\0\0\0\0\0\x12\x34\x56\x78"
    mp3.write_bytes(id3_header(3, 0x40, extended + title) + audio)
    after = edit(mp3, artist="A")
    assert after.read_bytes()[5] == 0
    assert read_audio(after).title == "Old"
    # iTunes wrote plain sizes in 2.4 tags.
    text = b"\0" + b"x" * 299
    comment = b"COMM" + (300 + 5).to_bytes(4, "big") + b"\0\0\0eng\0" + text
    mp3.write_bytes(id3_header(4, 0, comment + title) + audio)
    after = edit(mp3, title="New")
    assert ID3(after).getall("COMM") == ID3(mp3).getall("COMM")


def test_bytes_after_the_last_frame_stay_last(mp3: Path) -> None:
    junk = b"TALB\x7f\0\0\0\0\0cut off"
    mp3.write_bytes(id3_header(3, 0, b"TIT2\0\0\0\x04\0\0\0Old" + junk) + mp3.read_bytes())
    data = edit(mp3, title="A longer title").read_bytes()
    size = 10 + (data[8] << 7 | data[9])
    assert data[:size].endswith(junk)


@pytest.mark.parametrize("genre", ["(4) Friends", "(Live)", "((x", "Rock", "Rock, Pop", HINDI])
def test_genres_read_back_as_typed(song: Path, genre: str) -> None:
    assert read_audio(edit(song, genre=genre)).genre == genre


def test_a_genre_that_would_read_as_another_is_refused(mp3: Path) -> None:
    target = mp3.with_name("new.mp3")
    with pytest.raises(TagWriteError, match="genre didn't save"):
        write_edited_copy(mp3, target, TagChanges(genre="17"))
    assert not target.exists()


def test_several_genres_stay_several(mp3: Path) -> None:
    tag = ID3()
    tag.add(TCON(encoding=3, text=["Rock", "Pop"]))
    tag.save(mp3)
    assert ID3(edit(mp3, genre="Rock, Ghazal"))["TCON"].text == ["Rock", "Ghazal"]


def test_id3v1_is_updated_but_never_added(mp3: Path) -> None:
    assert edit(mp3, title="A").read_bytes()[-128:-125] != b"TAG"
    rich_id3(mp3, 3)
    add_v1(mp3, "Old", "One")
    after = edit(mp3, title="New", track_number=9, genre="Jazz", year=2020).read_bytes()[-128:]
    assert after[:33] == b"TAG" + b"New".ljust(30, b"\0")
    assert after[33:36] == b"One"
    assert after[93:97] == b"2020"
    assert after[97:107] == b"my comment"
    assert after[125:] == bytes((0, 9, 8))
    hindi = edit(mp3, title=HINDI, genre=HINDI, track_number=300).read_bytes()[-128:]
    assert hindi[3:33] == bytes(30)
    assert hindi[125:] == bytes((0, 0, 255))


def test_a_song_with_only_id3v1_keeps_its_other_details(mp3: Path) -> None:
    add_v1(mp3, "Old", "Someone")
    after = edit(mp3, title=HINDI)
    tag = raw(after)
    assert tag["TPE1"].text == ["Someone"]
    assert tag["TYER"].text == ["1999"]
    assert read_audio(edit(after, artist="")).artist == ""


def test_ape_tags_are_updated_and_kept(mp3: Path) -> None:
    rich_id3(mp3, 3)
    ape = APEv2()
    ape["Title"], ape["Artist"], ape["Track"] = "Old", ["One", "Two"], "3/12"
    ape["Year"], ape["MP3GAIN_MINMAX"] = "2001", "100,200"
    ape["Cover Art (Front)"] = APEBinaryValue(b"front.jpg\0" + FRONT)
    ape["Cover Art (Back)"] = APEBinaryValue(b"back.jpg\0" + BACK)
    ape.save(mp3)
    add_v1(mp3, "Old", "One")
    after = edit(mp3, CoverChange(OTHER), title=HINDI, track_number=4, album="New", year=0)
    new = APEv2(after)
    assert str(new["Title"]) == HINDI
    assert list(new["Artist"]) == ["One", "Two"]
    assert str(new["Track"]) == "4/12"
    assert str(new["MP3GAIN_MINMAX"]) == "100,200"
    assert new["Cover Art (Front)"].value == b"front.jpg\0" + OTHER
    assert new["Cover Art (Back)"].value == b"back.jpg\0" + BACK
    assert "Album" not in new and "Year" not in new
    assert after.read_bytes()[-128:-125] == b"TAG"
    bare = APEv2(edit(after, CoverChange(None), artist="One; 3"))
    assert not [key for key in bare if key.startswith("Cover")]
    assert list(bare["Artist"]) == ["One", "3"]


def test_stale_old_tags_are_fixed_even_if_the_main_tag_is_right(mp3: Path) -> None:
    tag = ID3()
    tag.add(TIT2(encoding=3, text=["Right"]))
    tag.save(mp3)
    add_v1(mp3, "Stale", "One")
    after = edit(mp3, title="Right")
    assert after.read_bytes()[-125:-120] == b"Right"
    assert after.read_bytes()[:-128] == mp3.read_bytes()[:-128]


def test_lyrics3_is_kept(mp3: Path) -> None:
    lyrics = b"LYRICSBEGINLYR00003abc"
    lyrics += f"{len(lyrics):06d}LYRICS200".encode()
    mp3.write_bytes(mp3.read_bytes() + lyrics)
    add_v1(mp3, "Old", "One")
    assert edit(mp3, title="New").read_bytes()[-128 - len(lyrics) : -128] == lyrics


# --- FLAC ----------------------------------------------------------------------------


def rich_flac(path: Path) -> None:
    file = FLAC(path)
    file.add_tags()
    assert file.tags is not None
    for key, value in (
        ("Title", "Old"),
        ("ARTIST", "One"),
        ("ARTIST", "Two"),
        ("Album Artist", "Old"),
        ("DATE", "2001-05-17"),
        ("TRACKNUMBER", "3/12"),
        ("DISCNUMBER", "1"),
        ("DISCTOTAL", "2"),
        ("LYRICS", HINDI),
        ("replaygain_track_gain", "-6.5 dB"),
        ("RATING", "80"),
    ):
        file.tags.append((key, value))
    for kind, data in ((4, BACK), (3, FRONT)):
        picture = Picture()
        picture.type, picture.data, picture.mime = kind, data, "image/jpeg"
        picture.desc = f"number {kind}"
        file.add_picture(picture)
    file.save()


def test_flac_keeps_everything_else(tmp_path: Path) -> None:
    blocks = (
        flac_block(2, b"ATCHdata") + flac_block(3, bytes(18)) + flac_block(1, bytes(9), True)
    )
    flac = make_flac(tmp_path / "song.flac", blocks=blocks)
    rich_flac(flac)
    after = FLAC(
        edit(
            flac,
            CoverChange(png()),
            title=HINDI,
            artist="One; तीन",
            album_artist="New",
            track_number=4,
            disc_number=2,
            year=2002,
        )
    )
    assert list(after.tags or ()) == [
        ("Title", HINDI),
        ("ARTIST", "One"),
        ("ARTIST", "तीन"),
        ("Album Artist", "New"),
        ("DATE", "2002"),
        ("TRACKNUMBER", "4/12"),
        ("DISCNUMBER", "2"),
        ("DISCTOTAL", "2"),
        ("LYRICS", HINDI),
        ("replaygain_track_gain", "-6.5 dB"),
        ("RATING", "80"),
        ("ALBUMARTIST", "New"),
    ]
    back, front = after.pictures
    assert (back.data, back.desc) == (BACK, "number 4")
    assert (front.data, front.desc, front.mime) == (png(), "number 3", "image/png")
    assert (front.width, front.height, front.depth) == (40, 30, 24)
    data = flac.with_name(Path(str(after.filename)).name).read_bytes()
    assert b"ATCHdata" in data


def test_flac_without_a_checksum_keeps_its_audio_hash(tmp_path: Path) -> None:
    flac = make_flac(tmp_path / "song.flac", checksum=False)
    original = read_audio(flac).audio_hash
    assert read_audio(edit(flac, CoverChange(FRONT), title="A")).audio_hash == original
    changed = bytearray(flac.read_bytes())
    changed[-1] ^= 1
    flac.write_bytes(changed)
    assert read_audio(flac).audio_hash != original


def test_flac_between_id3_tags(tmp_path: Path) -> None:
    for checksum in (True, False):
        flac = make_flac(tmp_path / "song.flac", checksum=checksum)
        tag = id3_header(4, 0, b"TIT2\0\0\0\x04\0\0\x03Old")
        flac.write_bytes(tag + flac.read_bytes())
        add_v1(flac, "Old", "One")
        after = edit(flac, title="New").read_bytes()
        assert after.startswith(tag)
        assert after[-128:] == flac.read_bytes()[-128:]


def test_flac_cover_over_the_block_limit(flac: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tags, "image_problem", lambda image: None)
    huge = make_cover("huge") + bytes(1 << 24)
    with pytest.raises(TagWriteError, match="too large"):
        write_edited_copy(flac, flac.with_name("new.flac"), TagChanges(), CoverChange(huge))
    assert list(flac.parent.iterdir()) == [flac]


# --- M4A -----------------------------------------------------------------------------


def rich_m4a(path: Path, padding: int) -> None:
    file = MP4(path)
    file.add_tags()
    tag: Any = file.tags
    tag["\xa9nam"], tag["\xa9ART"] = ["Old"], ["One", "Two"]
    tag["trkn"], tag["disk"] = [(3, 12)], [(1, 2)]
    tag["\xa9day"] = ["2001-05-17T07:00:00Z"]
    tag["\xa9lyr"], tag["rtng"], tag["cpil"] = [HINDI], [4], False
    tag["----:com.apple.iTunes:iTunNORM"] = [MP4FreeForm(b" 0000", version=1)]
    tag["covr"] = [MP4Cover(FRONT), MP4Cover(BACK)]
    file.save(padding=lambda info: padding)
    # A box mutagen can't read and one with an unusual number size.
    extra = box(b"odd!", b"\x01\x02\x03") + box(b"plID", box(b"data", bytes(8) + bytes(4)))
    data = path.read_bytes()
    at = data.index(b"ilst") - 4
    size = int.from_bytes(data[at : at + 4], "big")
    free = at + size
    spare = int.from_bytes(data[free : free + 4], "big") - len(extra)
    path.write_bytes(
        data[:at]
        + (size + len(extra)).to_bytes(4, "big")
        + data[at + 4 : free]
        + extra
        + box(b"free", bytes(spare - 8))
        + data[free + 8 + spare - 8 + len(extra) :]
    )


def items(path: Path) -> dict[bytes, bytes]:
    data = path.read_bytes()
    at = data.index(b"ilst") + 4
    end = at - 8 + int.from_bytes(data[at - 8 : at - 4], "big")
    return {b.name: data[b.start : b.end] for b in tags.mp4.boxes(data, at, end)}


@pytest.mark.parametrize("audio_first", [True, False])
@pytest.mark.parametrize("wide", [True, False])
@pytest.mark.parametrize("padding", [100, 5000])
def test_m4a_keeps_everything_else(
    tmp_path: Path, audio_first: bool, wide: bool, padding: int
) -> None:
    m4a = make_m4a(tmp_path / "song.m4a", audio_first=audio_first, wide=wide)
    rich_m4a(m4a, padding)
    after = edit(
        m4a,
        CoverChange(big_cover()),
        title=HINDI * 20,
        artist="One; तीन",
        track_number=4,
        disc_number=2,
        year=2002,
    )
    tag: Any = MP4(after).tags
    assert tag["\xa9ART"] == ["One", "तीन"]
    assert (tag["trkn"], tag["disk"]) == ([(4, 12)], [(2, 2)])
    assert tag["\xa9day"] == ["2002"]
    assert [bytes(c) for c in tag["covr"]] == [big_cover(), BACK]
    edited = {b"\xa9nam", b"\xa9ART", b"trkn", b"disk", b"\xa9day", b"covr"}
    before = items(m4a)
    assert {b"odd!", b"plID", b"rtng", b"----", b"\xa9lyr", b"cpil"} <= before.keys()
    assert {k: v for k, v in items(after).items() if k not in edited} == {
        k: v for k, v in before.items() if k not in edited
    }


def test_m4a_replaces_a_numbered_genre(m4a: Path) -> None:
    edited = edit(m4a, genre="Rock", title="A")
    data = edited.read_bytes()
    numbered = box(b"gnre", box(b"data", bytes(8) + b"\0\x12"))
    old = box(b"\xa9gen", box(b"data", b"\0\0\0\x01\0\0\0\0Rock"))
    data = data.replace(old, numbered)
    # The genre is two bytes shorter, so fix the sizes around it.
    for name in (b"ilst", b"meta", b"udta", b"moov"):
        at = data.index(name) - 4
        data = (
            data[:at]
            + (int.from_bytes(data[at : at + 4], "big") - 2).to_bytes(4, "big")
            + data[at + 4 :]
        )
    edited.write_bytes(_moved(data, -2))
    assert read_audio(edited).genre == "Rock"
    after = edit(edited, genre="Ghazal")
    assert b"gnre" not in after.read_bytes()


def _moved(data: bytes, shift: int) -> bytes:
    out, at = bytearray(data), data.find(b"stco")
    while at >= 0:
        for n in range(int.from_bytes(data[at + 8 : at + 12], "big")):
            place = at + 12 + 4 * n
            value = int.from_bytes(data[place : place + 4], "big") + shift
            out[place : place + 4] = value.to_bytes(4, "big")
        at = data.find(b"stco", at + 4)
    return bytes(out)


def test_m4a_fragments_follow_the_audio(m4a: Path) -> None:
    data = m4a.read_bytes()
    audio = b"later audio"

    def moof(offset: int) -> bytes:
        tfhd = box(b"tfhd", b"\0\0\0\x01" + struct.pack(">IQ", 1, offset))
        return box(b"moof", box(b"mfhd", bytes(8)) + box(b"traf", tfhd))

    start = len(data) + len(moof(0)) + 8
    index = b"".join(
        box(b"tfra", struct.pack(f">IIII{code}{code}3B", wide, 1, 0, 1, 0, len(data), 1, 1, 1))
        for wide, code in ((0, "I"), (1 << 24, "Q"))
    )
    m4a.write_bytes(data + moof(start) + box(b"mdat", audio) + box(b"mfra", index))
    after = edit(m4a, title="A").read_bytes()
    at = after.index(b"tfhd") + 12
    offset = int.from_bytes(after[at : at + 8], "big")
    assert after[offset : offset + len(audio)] == audio
    fragment = after.index(b"moof") - 4
    narrow = after.index(b"tfra") + 4
    assert int.from_bytes(after[narrow + 20 : narrow + 24], "big") == fragment
    wide_at = after.index(b"tfra", narrow) + 4
    assert int.from_bytes(after[wide_at + 24 : wide_at + 32], "big") == fragment
