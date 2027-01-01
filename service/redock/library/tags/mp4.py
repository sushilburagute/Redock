"""Plans an edited M4A: its iTunes-style tags, and where its audio now sits.

Only the boxes for edited fields are rebuilt. If the tags outgrow their space, the
audio moves, so every table that points into it is corrected.
"""

import hashlib
import struct
from collections.abc import Iterator
from dataclasses import dataclass
from typing import IO

from redock.library.tags.model import (
    MAX_KEPT_PADDING,
    NEW_PADDING,
    Copied,
    CoverChange,
    Edits,
    Part,
    TagWriteError,
    Value,
    as_values,
    damaged,
)
from redock.library.tags.mp3 import read_at

TEXT = {
    "title": b"\xa9nam",
    "artist": b"\xa9ART",
    "album": b"\xa9alb",
    "album_artist": b"aART",
    "composer": b"\xa9wrt",
    "genre": b"\xa9gen",
    "year": b"\xa9day",
}
NUMBERS = {"track_number": (b"trkn", 8), "disc_number": (b"disk", 6)}
TEXT_TYPE, JPEG_TYPE, PNG_TYPE, INTEGER_TYPE = 1, 13, 14, 21


@dataclass(frozen=True, slots=True)
class Box:
    name: bytes
    start: int
    body: int
    end: int


def boxes(data: bytes | bytearray, start: int, end: int) -> Iterator[Box]:
    """List the boxes in a stretch of `data`. Up to 7 stray bytes at the end are ignored."""
    while start + 8 <= end:
        length, body = int.from_bytes(data[start : start + 4], "big"), start + 8
        if length == 1:
            length, body = int.from_bytes(data[start + 8 : start + 16], "big"), start + 16
        elif length == 0:
            # Apple ends some lists with four zero bytes.
            if not any(data[start:end]):
                return
            length = end - start
        if start + length < body or start + length > end:
            raise damaged()
        yield Box(bytes(data[start + 4 : start + 8]), start, body, start + length)
        start += length


def file_boxes(file: IO[bytes], size: int) -> Iterator[Box]:
    start = 0
    while start + 8 <= size:
        header = read_at(file, start, 16)
        length, body = int.from_bytes(header[:4], "big"), start + 8
        if length == 1:
            length, body = int.from_bytes(header[8:16], "big"), start + 16
        elif length == 0:
            length = size - start
        if start + length < body or start + length > size:
            raise damaged()
        yield Box(header[4:8], start, body, start + length)
        start += length


def render(name: bytes, body: bytes) -> bytes:
    return struct.pack(">I4s", len(body) + 8, name) + body


def plan_mp4(file: IO[bytes], size: int, edits: Edits) -> list[Part]:
    if not edits.new and not edits.new_cover:
        return [Copied(0, size)]
    top = list(file_boxes(file, size))
    moov = next((box for box in top if box.name == b"moov"), None)
    if moov is None:
        raise damaged()
    data = read_at(file, moov.body, moov.end - moov.body)
    new = bytearray(render(b"moov", _edit_moov(data, edits)))
    shift = len(new) - (moov.end - moov.start)
    if not shift:
        return [Copied(0, moov.start), bytes(new), Copied(moov.end, size)]

    _shift_chunks(new, 8, len(new), moov.end, shift)
    parts: list[Part] = [Copied(0, moov.start), bytes(new)]
    done = moov.end
    for box in top:
        if fix := {b"moof": _shift_fragment, b"mfra": _shift_index}.get(box.name):
            fragment = bytearray(read_at(file, box.start, box.end - box.start))
            if fix(fragment, moov.end, shift):
                parts += [Copied(done, box.start), bytes(fragment)]
                done = box.end
    return [*parts, Copied(done, size)]


def _edit_moov(moov: bytes, edits: Edits) -> bytes:
    udta = next((b for b in boxes(moov, 0, len(moov)) if b.name == b"udta"), None)
    if udta is None:
        return moov + render(b"udta", _new_meta(edits))
    inner = moov[udta.body : udta.end]
    meta = next((b for b in boxes(inner, 0, len(inner)) if b.name == b"meta"), None)
    content = inner[meta.body : meta.end] if meta else b""
    children = list(boxes(content, 4, len(content)))
    at = next((i for i, b in enumerate(children) if b.name == b"ilst"), None)
    if meta is None or at is None:
        # First, because readers only look at the first one.
        inner = _new_meta(edits) + inner
    else:
        content = _edit_meta(content, children, at, edits)
        inner = inner[: meta.start] + render(b"meta", content) + inner[meta.end :]
    return moov[: udta.start] + render(b"udta", inner) + moov[udta.end :]


def _new_meta(edits: Edits) -> bytes:
    handler = render(b"hdlr", bytes(8) + b"mdirappl" + bytes(9))
    return render(
        b"meta",
        bytes(4) + handler + _edit_list(b"", edits) + render(b"free", bytes(NEW_PADDING)),
    )


def _edit_meta(content: bytes, children: list[Box], at: int, edits: Edits) -> bytes:
    """Replace the tag list, growing or shrinking the free space next to it."""
    old = children[at]
    new = _edit_list(content[old.body : old.end], edits)
    start, end = old.start, old.end
    if at + 1 < len(children) and children[at + 1].name == b"free":
        end = children[at + 1].end
    elif at and children[at - 1].name == b"free":
        start = children[at - 1].start
    spare = end - start - len(new)
    if spare and not 8 <= spare <= max(MAX_KEPT_PADDING, end - old.end):
        spare = NEW_PADDING
    free = render(b"free", bytes(spare - 8)) if spare else b""
    return content[:start] + new + free + content[end:]


# --- The tag list ------------------------------------------------------------------


Item = tuple[bytes, bytes]


def _edit_list(data: bytes, edits: Edits) -> bytes:
    found = list(boxes(data, 0, len(data)))
    items: list[Item] = [(box.name, data[box.body : box.end]) for box in found]
    for field, value in edits.new.items():
        _edit_field(items, field, value)
    if edits.new_cover:
        _edit_cover(items, edits.new_cover)
    return render(b"ilst", b"".join(render(name, body) for name, body in items))


def _values(items: list[Item], name: bytes) -> list[bytes]:
    return [
        body[box.start : box.end]
        for key, body in items
        if key == name
        for box in boxes(body, 0, len(body))
        if box.name == b"data"
    ]


def _replace(items: list[Item], names: tuple[bytes, ...], body: bytes | None) -> None:
    at = next((i for i, (name, _) in enumerate(items) if name in names), len(items))
    items[:] = [item for item in items if item[0] not in names]
    if body is not None:
        items.insert(at, (names[0], body))


def _data(kind: int, value: bytes) -> bytes:
    return render(b"data", struct.pack(">II", kind, 0) + value)


def _edit_field(items: list[Item], field: str, value: Value) -> None:
    if field == "compilation":
        _replace(items, (b"cpil",), _data(INTEGER_TYPE, b"\x01") if value else None)
    elif field in NUMBERS:
        name, size = NUMBERS[field]
        if not value:
            _replace(items, (name,), None)
            return
        old = _values(items, name)
        pair = bytearray(old[0][16:] if old else bytes(size))
        if len(pair) < 6:
            pair = bytearray(size)
        # The total sits in the next two bytes and stays.
        pair[2:4] = int(value).to_bytes(2, "big")
        _replace(items, (name,), _data(0, bytes(pair)))
    else:
        name = TEXT[field]
        # "gnre" is an older way to store the genre, as a number.
        names = (name, b"gnre") if field == "genre" else (name,)
        if field == "year":
            values = [f"{value:04d}"]
        else:
            filled = [old for old in _values(items, name) if old[16:]]
            values = as_values(str(value), len(filled), "; ")
        body = b"".join(_data(TEXT_TYPE, text.encode("utf-8")) for text in values)
        _replace(items, names, body if value else None)


def _edit_cover(items: list[Item], cover: CoverChange) -> None:
    if cover.image is None:
        _replace(items, (b"covr",), None)
        return
    kind = PNG_TYPE if cover.image.startswith(b"\x89PNG") else JPEG_TYPE
    # The first picture is the cover. Any others stay.
    others = _values(items, b"covr")[1:]
    _replace(items, (b"covr",), b"".join((_data(kind, cover.image), *others)))


# --- Where the audio is ------------------------------------------------------------


TABLE_PARENTS = (b"trak", b"mdia", b"minf", b"stbl")


def _tables(data: bytes | bytearray, start: int, end: int) -> Iterator[tuple[int, str]]:
    """Find each chunk table: where its entries start, and how to unpack them."""
    for box in boxes(data, start, end):
        if box.name in TABLE_PARENTS:
            yield from _tables(data, box.body, box.end)
        elif box.name in (b"stco", b"co64"):
            count = int.from_bytes(data[box.body + 4 : box.body + 8], "big")
            layout = f">{count}{'I' if box.name == b'stco' else 'Q'}"
            if box.body + 8 + struct.calcsize(layout) > box.end:
                raise damaged()
            yield box.body + 8, layout


def _shift_chunks(moov: bytearray, start: int, end: int, after: int, shift: int) -> None:
    for at, layout in _tables(moov, start, end):
        offsets = struct.unpack_from(layout, moov, at)
        moved = [offset + shift if offset >= after else offset for offset in offsets]
        try:
            struct.pack_into(layout, moov, at, *moved)
        except struct.error as error:
            raise TagWriteError(
                "This song is too large for Redock to edit. Nothing was changed."
            ) from error


def _shift_fragment(moof: bytearray, after: int, shift: int) -> bool:
    changed = False
    for outer in boxes(moof, 8, len(moof)):
        if outer.name != b"traf":
            continue
        for box in boxes(moof, outer.body, outer.end):
            if box.name == b"tfhd" and moof[box.body + 3] & 1:
                (offset,) = struct.unpack_from(">Q", moof, box.body + 8)
                if offset >= after:
                    struct.pack_into(">Q", moof, box.body + 8, offset + shift)
                    changed = True
    return changed


def _shift_index(mfra: bytearray, after: int, shift: int) -> bool:
    """Correct the list of where each fragment starts, which players use to skip ahead."""
    changed = False
    for box in boxes(mfra, 8, len(mfra)):
        if box.name != b"tfra":
            continue
        width = 8 if mfra[box.body] else 4
        sizes = mfra[box.body + 11]
        entry = 2 * width + sum((sizes >> bits & 3) + 1 for bits in (0, 2, 4))
        count = int.from_bytes(mfra[box.body + 12 : box.body + 16], "big")
        if box.body + 16 + count * entry > box.end:
            raise damaged()
        for index in range(count):
            at = box.body + 16 + index * entry + width
            offset = int.from_bytes(mfra[at : at + width], "big")
            if offset >= after:
                mfra[at : at + width] = (offset + shift).to_bytes(width, "big")
                changed = True
    return changed


def chunk_digest(file: IO[bytes], size: int) -> str:
    """Hash the first bytes of every chunk, found the way a player finds them.

    If this matches the original, the tables still point at the right audio.
    """
    digest = hashlib.sha256()
    for moov in file_boxes(file, size):
        if moov.name == b"moov":
            data = read_at(file, moov.body, moov.end - moov.body)
            for at, layout in _tables(data, 0, len(data)):
                for offset in struct.unpack_from(layout, data, at):
                    digest.update(read_at(file, offset, 16))
    return digest.hexdigest()
