"""Plans an edited FLAC file: its comments, pictures and padding.

Everything else is copied, including any ID3 tags other programs put around it.
"""

import io
from typing import IO

from PIL import Image

from redock.library.tags.id3 import from_syncsafe
from redock.library.tags.model import (
    MAX_KEPT_PADDING,
    NEW_PADDING,
    Copied,
    CoverChange,
    Edits,
    Part,
    as_values,
    cover_too_large,
    damaged,
    mime_type,
    pick_front,
    with_total,
)
from redock.library.tags.mp3 import le32, read_at

PADDING, COMMENTS, PICTURE = 1, 4, 6
# The first name is the one Redock reads and adds. The others are updated if present.
KEYS = {
    "title": ("title",),
    "artist": ("artist",),
    "album": ("album",),
    "album_artist": ("albumartist", "album artist", "album_artist"),
    "composer": ("composer",),
    "genre": ("genre",),
    "year": ("date", "year"),
    "track_number": ("tracknumber",),
    "disc_number": ("discnumber",),
    "compilation": ("compilation",),
}

Block = tuple[int, bytes]


def plan_flac(file: IO[bytes], size: int, edits: Edits) -> list[Part]:
    if not edits.new and not edits.new_cover:
        return [Copied(0, size)]
    header = read_at(file, 0, 10)
    start = 10 + from_syncsafe(header[6:10]) if header[:3] == b"ID3" else 0
    if read_at(file, start, 4) != b"fLaC":
        raise damaged()
    start += 4

    blocks: list[Block] = []
    audio, last = start, False
    while not last:
        head = read_at(file, audio, 4)
        length = int.from_bytes(head[1:], "big")
        data = file.read(length)
        if len(head) < 4 or len(data) < length:
            raise damaged()
        last = bool(head[0] & 0x80)
        blocks.append((head[0] & 0x7F, data))
        audio += 4 + length
    # Every FLAC frame starts like this. Anything else means a block lied about its size.
    sync = read_at(file, audio, 2)
    if audio < size and (sync[0] != 0xFF or sync[1:] not in (b"\xf8", b"\xf9")):
        raise damaged()

    old_padding = sum(len(data) for kind, data in blocks if kind == PADDING)
    blocks = [block for block in blocks if block[0] != PADDING]
    if edits.new:
        _edit_comments(blocks, edits)
    if edits.new_cover:
        _edit_pictures(blocks, edits.new_cover)
    used = sum(4 + len(data) for _, data in blocks)
    padding = audio - start - used - 4
    if not 0 <= padding <= max(old_padding, MAX_KEPT_PADDING):
        padding = NEW_PADDING
    blocks.append((PADDING, bytes(padding)))
    return [Copied(0, start), _render(blocks), Copied(audio, size)]


def _render(blocks: list[Block]) -> bytes:
    out = bytearray()
    for index, (kind, data) in enumerate(blocks):
        if len(data) >= 1 << 24:
            raise cover_too_large()
        out.append(kind | (0x80 if index == len(blocks) - 1 else 0))
        out += len(data).to_bytes(3, "big") + data
    return bytes(out)


def _edit_comments(blocks: list[Block], edits: Edits) -> None:
    at = next((i for i, (kind, _) in enumerate(blocks) if kind == COMMENTS), None)
    vendor, comments = (b"Redock", []) if at is None else _parse_comments(blocks[at][1])
    for field, value in edits.new.items():
        for index, name in enumerate(KEYS[field]):
            old = [c for c in comments if _key(c) == name]
            if not old and index:
                continue
            if not value:
                values = []
            elif field == "year":
                values = [f"{value:04d}"]
            elif field in ("track_number", "disc_number"):
                text = old[0].partition(b"=")[2].decode("utf-8", "replace") if old else ""
                values = [with_total(int(value), text)]
            elif field == "compilation":
                values = ["1"]
            else:
                filled = sum(1 for c in old if c.partition(b"=")[2])
                values = as_values(str(value), filled, "; ")
            label = old[0].partition(b"=")[0] if old else name.upper().encode()
            where = comments.index(old[0]) if old else len(comments)
            comments = [c for c in comments if _key(c) != name]
            comments[where:where] = [label + b"=" + v.encode("utf-8") for v in values]
    data = len(vendor).to_bytes(4, "little") + vendor + len(comments).to_bytes(4, "little")
    data += b"".join(len(c).to_bytes(4, "little") + c for c in comments)
    if at is None:
        blocks.insert(1, (COMMENTS, data))
    else:
        blocks[at] = (COMMENTS, data)


def _key(comment: bytes) -> str:
    return comment.partition(b"=")[0].decode("latin-1").lower()


def _parse_comments(data: bytes) -> tuple[bytes, list[bytes]]:
    at = 4 + le32(data, 0)
    vendor = data[4:at]
    count = le32(data, at)
    at += 4
    comments: list[bytes] = []
    for _ in range(count):
        end = at + 4 + le32(data, at)
        if at + 4 > len(data) or end > len(data):
            raise damaged()
        comments.append(data[at + 4 : end])
        at = end
    return vendor, comments


def _edit_pictures(blocks: list[Block], cover: CoverChange) -> None:
    if cover.image is None:
        # Any picture left behind would be shown as the cover.
        blocks[:] = [block for block in blocks if block[0] != PICTURE]
        return
    places = [i for i, (kind, _) in enumerate(blocks) if kind == PICTURE]
    kinds = [int.from_bytes(blocks[i][1][:4], "big") for i in places]
    front = pick_front(kinds)
    description = b"" if front is None else _description(blocks[places[front]][1])
    new = (PICTURE, _picture(cover.image, description))
    if front is None:
        blocks.append(new)
        return
    blocks[places[front]] = new
    # A second front cover would be out of date.
    stale = {i for i, kind in zip(places, kinds, strict=True) if kind == 3} - {places[front]}
    blocks[:] = [block for i, block in enumerate(blocks) if i not in stale]


def _description(picture: bytes) -> bytes:
    at = 8 + int.from_bytes(picture[4:8], "big")
    return picture[at + 4 : at + 4 + int.from_bytes(picture[at : at + 4], "big")]


def _picture(image: bytes, description: bytes) -> bytes:
    with Image.open(io.BytesIO(image)) as opened:
        width, height = opened.size
        depth = 8 * len(opened.getbands())
    mime = mime_type(image).encode("ascii")

    def number(value: int) -> bytes:
        return value.to_bytes(4, "big")

    return b"".join(
        (
            number(3),
            number(len(mime)) + mime,
            number(len(description)) + description,
            number(width) + number(height) + number(depth) + number(0),
            number(len(image)) + image,
        )
    )
