"""Plans an edited MP3: its ID3v2 tag, and any ID3v1 and APE tags at the end.

ID3v1 and APE tags are updated where they already have the field, so a player that
prefers them doesn't show old values. They are never added. A Lyrics3 tag is kept.
"""

import re
from typing import IO

from mutagen.id3 import TCON

from redock.library.tags.id3 import Id3Tag, from_syncsafe
from redock.library.tags.model import (
    Copied,
    Edits,
    Part,
    Value,
    as_values,
    damaged,
    with_total,
)

# Where each field sits in the 128 bytes of an ID3v1 tag.
V1_TEXT = {"title": (3, 33), "artist": (33, 63), "album": (63, 93)}
APE_HEADER = 32
APE_KEYS = {
    "title": "title",
    "artist": "artist",
    "album": "album",
    "album artist": "album_artist",
    "albumartist": "album_artist",
    "album_artist": "album_artist",
    "composer": "composer",
    "genre": "genre",
    "year": "year",
    "date": "year",
    "track": "track_number",
    "tracknumber": "track_number",
    "disc": "disc_number",
    "discnumber": "disc_number",
    "disk": "disc_number",
    "compilation": "compilation",
}


def plan_mp3(file: IO[bytes], size: int, edits: Edits) -> list[Part]:
    header = read_at(file, 0, 10)
    tag: Id3Tag | None = None
    audio = 0
    if header[:3] == b"ID3" and len(header) == 10:
        audio = 10 + from_syncsafe(header[6:10]) + (10 if header[5] & 0x10 else 0)
        if audio > size:
            raise damaged()

    head: Part = Copied(0, audio)
    if edits.new or edits.new_cover:
        if audio:
            tag = Id3Tag.parse(read_at(file, 0, audio))
        else:
            tag = Id3Tag()
            tag.fill_from(edits)
        tag.apply(edits)
        if audio or tag.frames:
            head = tag.render()

    end, tail = _edit_tail(file, audio, size, edits)
    return [head, Copied(audio, end), *tail]


def read_at(file: IO[bytes], start: int, length: int) -> bytes:
    file.seek(start)
    return file.read(length)


def _edit_tail(file: IO[bytes], start: int, end: int, edits: Edits) -> tuple[int, list[Part]]:
    """Find the tags after the audio, in whatever order programs added them."""
    tail: list[Part] = []
    while True:
        if end - 128 >= start and (v1 := read_at(file, end - 128, 128))[:3] == b"TAG":
            tail.insert(0, _edit_v1(v1, edits))
            end -= 128
            continue
        lyrics = read_at(file, end - 15, 15) if end - 15 >= start else b""
        if lyrics[6:] == b"LYRICS200" and lyrics[:6].isdigit():
            begin = end - 15 - int(lyrics[:6])
            if begin >= start:
                tail.insert(0, Copied(begin, end))
                end = begin
                continue
        footer = read_at(file, end - APE_HEADER, APE_HEADER) if end - 32 >= start else b""
        if footer[:8] == b"APETAGEX":
            begin = end - le32(footer, 12)
            if le32(footer, 20) & 0x80000000:
                begin -= APE_HEADER
            if start <= begin <= end - APE_HEADER:
                tail.insert(0, _edit_ape(read_at(file, begin, end - begin), edits))
                end = begin
                continue
        return end, tail


def _edit_v1(tag: bytes, edits: Edits) -> bytes:
    new = bytearray(tag)
    for field, (start, end) in V1_TEXT.items():
        if field in edits.asked:
            _put_v1(new, start, end, str(edits.asked[field]))
    if "year" in edits.asked:
        year = edits.asked["year"]
        _put_v1(new, 93, 97, f"{year:04d}" if year else "")
    # An older tag with a long comment has no room for a track number.
    if "track_number" in edits.asked and new[125] == 0:
        track = int(edits.asked["track_number"])
        new[126] = track if track < 256 else 0
    if "genre" in edits.asked:
        names = [name.lower() for name in TCON.GENRES]
        genre = str(edits.asked["genre"]).lower()
        new[127] = names.index(genre) if genre in names else 255
    return bytes(new)


def _put_v1(tag: bytearray, start: int, end: int, text: str) -> None:
    """ID3v1 only holds Western European letters. Anything else is left blank,
    because players then fall back to the ID3v2 tag instead of showing "????".
    """
    try:
        value = text.encode("latin-1")[: end - start]
    except UnicodeEncodeError:
        value = b""
    if bytes(tag[start:end]).split(b"\0")[0].strip() != value.strip():
        tag[start:end] = value.ljust(end - start, b"\0")


def le32(data: bytes, at: int) -> int:
    return int.from_bytes(data[at : at + 4], "little")


def _edit_ape(tag: bytes, edits: Edits) -> bytes:
    footer = tag[-APE_HEADER:]
    has_header = bool(le32(footer, 20) & 0x80000000)
    header = tag[:APE_HEADER] if has_header else b""
    if has_header and header[:8] != b"APETAGEX":
        raise damaged()

    at, stop = len(header), len(tag) - APE_HEADER
    items: list[bytes] = []
    changed = False
    while at < stop:
        key_end = tag.find(b"\0", at + 8, stop)
        end = key_end + 1 + le32(tag, at)
        if key_end < 0 or end > stop:
            raise damaged()
        key, value = tag[at + 8 : key_end], tag[key_end + 1 : end]
        new = _edit_ape_item(key.decode("latin-1").lower(), value, edits)
        if new == value:
            items.append(tag[at:end])
        else:
            changed = True
            if new is not None:
                size = len(new).to_bytes(4, "little")
                items.append(size + tag[at + 4 : key_end + 1] + new)
        at = end
    if not changed:
        return tag
    body = b"".join(items)
    counts = (len(body) + APE_HEADER).to_bytes(4, "little") + len(items).to_bytes(4, "little")
    header, footer = (part and part[:12] + counts + part[20:] for part in (header, footer))
    return header + body + footer


def _edit_ape_item(key: str, old: bytes, edits: Edits) -> bytes | None:
    """Return the item's new value, or None to remove it."""
    if key.startswith("cover art (") and edits.cover:
        if edits.cover.image is None:
            return None
        if key != "cover art (front)":
            return old
        name, _, image = old.partition(b"\0")
        return old if image == edits.cover.image else name + b"\0" + edits.cover.image
    field = APE_KEYS.get(key)
    if field is None or field not in edits.asked:
        return old
    value: Value = edits.asked[field]
    if not value:
        return None
    text = old.decode("utf-8", "replace")
    if field in ("year", "track_number", "disc_number", "compilation"):
        found = re.match(r"\s*(\d+)", text)
        if found and int(found[1]) == int(value):
            return old
        if field == "year":
            return f"{value:04d}".encode()
        return with_total(int(value), text).encode()
    separator = ", " if field == "genre" else "; "
    values = [item for item in text.split("\0") if item]
    if separator.join(values) == value:
        return old
    return "\0".join(as_values(str(value), len(values), separator)).encode("utf-8")
