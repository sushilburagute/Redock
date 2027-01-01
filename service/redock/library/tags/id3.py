"""Edits an ID3v2 tag frame by frame.

mutagen converts the whole tag to one version and loses what it doesn't know, so
this keeps every other frame's bytes as they are. A tag keeps its version: 2.2,
2.3 and 2.4 all stay what they were.
"""

import re
import zlib
from contextlib import suppress
from dataclasses import dataclass

from mutagen.id3 import Frames
from mutagen.id3._tags import determine_bpi
from mutagen.id3._util import unsynch

from redock.library.tags.model import (
    MAX_KEPT_PADDING,
    NEW_PADDING,
    CoverChange,
    Edits,
    Value,
    as_values,
    cover_too_large,
    damaged,
    mime_type,
    pick_front,
    with_total,
)

# The same frames in ID3v2.2. Some programs also use these names in 2.3.
SHORT_NAMES = {
    "TIT2": "TT2",
    "TPE1": "TP1",
    "TALB": "TAL",
    "TPE2": "TP2",
    "TCOM": "TCM",
    "TCON": "TCO",
    "TYER": "TYE",
    "TDAT": "TDA",
    "TIME": "TIM",
    "TORY": "TOR",
    "TRCK": "TRK",
    "TPOS": "TPA",
    "TCMP": "TCP",
    "APIC": "PIC",
}
LONG_NAMES = {short: name for name, short in SHORT_NAMES.items()}
TEXT_FRAMES = {
    "title": "TIT2",
    "artist": "TPE1",
    "album": "TALB",
    "album_artist": "TPE2",
    "composer": "TCOM",
    "genre": "TCON",
}
NUMBER_FRAMES = {"track_number": "TRCK", "disc_number": "TPOS"}
CODECS = {0: "latin-1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}


@dataclass(slots=True)
class Frame:
    raw_name: bytes
    flags: int
    body: bytes

    @property
    def name(self) -> str:
        name = self.raw_name.decode("latin-1").rstrip("\0")
        return LONG_NAMES.get(name, name)


class Id3Tag:
    def __init__(self) -> None:
        # 2.3 is the version that old and new players agree on.
        self.version = 3
        self.unsynchronised = False
        self.frames: list[Frame] = []
        self.rest = b""
        """Unreadable bytes after the last frame. Readers stop there, so they stay last."""
        self.old_size = 0

    @classmethod
    def parse(cls, data: bytes) -> "Id3Tag":
        """Read a whole tag, from its "ID3" header to the end of its padding."""
        tag = cls()
        tag.version, flags = data[3], data[5]
        if tag.version not in (2, 3, 4):
            raise damaged()
        tag.old_size = len(data)
        body = data[10 : len(data) - (10 if tag.version == 4 and flags & 0x10 else 0)]
        if tag.version > 2 and flags & 0x40 and body[:4].decode("latin-1") not in Frames:
            # The extended header only holds a checksum and limits that an edit outdates.
            body = (
                body[from_syncsafe(body[:4]) :] if tag.version == 4 else body[big(body) + 4 :]
            )
        if flags & 0x80:
            if tag.version == 4:
                tag.unsynchronised = True
            else:
                # Some are marked by mistake. mutagen reads those as they are, too.
                with suppress(ValueError):
                    body = unsynch.decode(body)
        tag._parse_frames(body)
        return tag

    def _parse_frames(self, body: bytes) -> None:
        name_size, header_size = (3, 6) if self.version == 2 else (4, 10)
        # iTunes used to write plain sizes in 2.4 tags.
        syncsafe = self.version == 4 and determine_bpi(body, Frames) is not int
        at = 0
        while at + header_size <= len(body) and body[at : at + name_size].strip(b"\0"):
            raw = body[at + name_size : at + 2 * name_size]
            size = from_syncsafe(raw) if syncsafe else int.from_bytes(raw, "big")
            end = at + header_size + size
            if end > len(body):
                break
            flags = int.from_bytes(body[at + 8 : at + 10], "big") if self.version > 2 else 0
            self.frames.append(
                Frame(body[at : at + name_size], flags, body[at + header_size : end])
            )
            at = end
        self.rest = body[at:] if body[at:].strip(b"\0") else b""

    def render(self) -> bytes:
        body = b"".join(self._render_frame(frame) for frame in self.frames) + self.rest
        padding = self.old_size - 10 - len(body)
        if self.rest:
            padding = 0
        elif not 0 <= padding <= MAX_KEPT_PADDING:
            padding = NEW_PADDING
        size = len(body) + padding
        if size >= 1 << 28:
            raise cover_too_large()
        flags = 0x80 if self.unsynchronised else 0
        header = bytes((*b"ID3", self.version, 0, flags)) + to_syncsafe(size)
        return header + body + bytes(padding)

    def _render_frame(self, frame: Frame) -> bytes:
        size = len(frame.body)
        if self.version == 2:
            if size >= 1 << 24:
                raise cover_too_large()
            return frame.raw_name + size.to_bytes(3, "big") + frame.body
        length = to_syncsafe(size) if self.version == 4 else size.to_bytes(4, "big")
        return frame.raw_name + length + frame.flags.to_bytes(2, "big") + frame.body

    # --- Reading and replacing frames ---

    def content(self, frame: Frame) -> bytes:
        """A frame's plain content, or nothing if it is encrypted or damaged."""
        data, flags = frame.body, frame.flags
        try:
            if self.version == 3:
                if flags & 0x40:
                    return b""
                if flags & 0x80:
                    data = data[4:]
                if flags & 0x20:
                    data = data[1:]
                return zlib.decompress(data) if flags & 0x80 else data
            if self.version == 4:
                if flags & 0x04:
                    return b""
                if flags & 0x40:
                    data = data[1:]
                if flags & 0x01:
                    data = data[4:]
                if flags & 0x02 or self.unsynchronised:
                    with suppress(ValueError):
                        data = unsynch.decode(data)
                return zlib.decompress(data) if flags & 0x08 else data
        except zlib.error:
            return b""
        return data

    def values(self, name: str) -> list[str]:
        found: list[str] = []
        for frame in self.frames:
            data = self.content(frame) if frame.name == name else b""
            if data and (codec := CODECS.get(data[0])):
                text = data[1:].decode(codec, "replace")
                found += [part for item in text.split("\0") if (part := item.strip("\ufeff"))]
        return found

    def _new_frame(self, name: str, content: bytes) -> Frame:
        flags = 0
        if self.unsynchronised:
            content, flags = unsynch.encode(content), 0x02
        raw = SHORT_NAMES[name] if self.version == 2 else name
        return Frame(raw.encode("ascii"), flags, content)

    def remove(self, *names: str) -> None:
        self.frames = [frame for frame in self.frames if frame.name not in names]

    def set_text(self, name: str, values: list[str]) -> None:
        new = self._new_frame(name, self._encode(values))
        at = next((i for i, f in enumerate(self.frames) if f.name == name), len(self.frames))
        self.remove(name)
        self.frames.insert(at, new)

    def _encode(self, values: list[str]) -> bytes:
        if self.version == 4:
            return b"\x03" + "\0".join(values).encode("utf-8")
        if all(value.isascii() for value in values):
            return b"\x00" + "\0".join(values).encode("ascii")
        # 2.2 and 2.3 have no UTF-8. Each value starts with its own byte order mark.
        return b"\x01" + b"\0\0".join(
            b"\xff\xfe" + value.encode("utf-16-le") for value in values
        )

    # --- Edits ---

    def apply(self, edits: Edits) -> None:
        for field, value in edits.new.items():
            self._set_field(field, value)
        if edits.new_cover:
            self._set_cover(edits.new_cover)

    def fill_from(self, edits: Edits) -> None:
        """Start a new tag with what the song's ID3v1 tag says.

        Many players ignore ID3v1 once there is an ID3v2 tag.
        """
        for field in ("title", "artist", "album", "genre", "year", "track_number"):
            value = getattr(edits.before, field)
            if value and field not in edits.new:
                self._set_field(field, value)

    def _set_field(self, field: str, value: Value) -> None:
        if field == "year":
            self._set_year(int(value))
        elif field == "compilation":
            self._set_or_remove("TCMP", ["1"] if value else [])
        elif name := NUMBER_FRAMES.get(field):
            old = self.values(name)
            text = with_total(int(value), old[0] if old else "")
            self._set_or_remove(name, [text] if value else [])
        else:
            name = TEXT_FRAMES[field]
            separator = ", " if field == "genre" else "; "
            values = as_values(str(value), len(self.values(name)), separator)
            if field == "genre":
                values = [self._escape_genre(item) for item in values]
            self._set_or_remove(name, values if value else [])

    def _escape_genre(self, genre: str) -> str:
        """Stop "(4) Friends" from being read as genre number 4."""
        if re.match(r"\(\(|\((\d+|RX|CR)\)", genre) or (
            self.version < 4 and genre.startswith("(")
        ):
            return f"({genre}"
        return genre

    def _set_or_remove(self, name: str, values: list[str]) -> None:
        if values:
            self.set_text(name, values)
        else:
            self.remove(name)

    def _set_year(self, year: int) -> None:
        # The day and month belonged to the old year.
        self.remove("TDAT", "TIME")
        if not year:
            # Without a year, the original release date would be shown as the year.
            self.remove("TDRC", "TYER", "TDOR", "TORY")
            return
        main, other = ("TDRC", "TYER") if self.version == 4 else ("TYER", "TDRC")
        self.set_text(main, [f"{year:04d}"])
        if any(frame.name == other for frame in self.frames):
            self.set_text(other, [f"{year:04d}"])

    def _set_cover(self, cover: CoverChange) -> None:
        if cover.image is None:
            # Any picture left behind would be shown as the cover.
            self.remove("APIC")
            return
        pictures = [
            (frame, parts)
            for frame in self.frames
            if frame.name == "APIC" and (parts := self._picture(self.content(frame)))
        ]
        kinds = [kind for _, (kind, _, _) in pictures]
        front = pick_front(kinds)
        encoding, description = (0, b"\0") if front is None else pictures[front][1][1:]
        mime = mime_type(cover.image)
        if self.version == 2:
            label = b"PNG" if mime == "image/png" else b"JPG"
        else:
            label = mime.encode("ascii") + b"\0"
        new = self._new_frame(
            "APIC", bytes((encoding,)) + label + b"\x03" + description + cover.image
        )
        if front is None:
            self.frames.append(new)
            return
        replaced = pictures[front][0]
        # A second front cover would be out of date.
        stale = [frame for frame, (kind, _, _) in pictures if kind == 3]
        self.frames = [
            new if frame is replaced else frame
            for frame in self.frames
            if frame is replaced or not any(frame is old for old in stale)
        ]

    def _picture(self, data: bytes) -> tuple[int, int, bytes] | None:
        """Split a picture into its kind, text encoding and description."""
        label_end = 4 if self.version == 2 else data.find(b"\0", 1) + 1
        if label_end <= 0 or label_end >= len(data):
            return None
        encoding, kind, at = data[0], data[label_end], label_end + 1
        if encoding in (1, 2):
            end = at
            while end + 2 <= len(data) and data[end : end + 2] != b"\0\0":
                end += 2
            return kind, encoding, data[at:end] + b"\0\0"
        end = data.find(b"\0", at)
        return (kind, encoding, data[at : end + 1]) if end >= 0 else None


def big(data: bytes) -> int:
    return int.from_bytes(data[:4], "big")


def from_syncsafe(data: bytes) -> int:
    size = 0
    for byte in data:
        size = size << 7 | byte & 0x7F
    return size


def to_syncsafe(size: int) -> bytes:
    if size >= 1 << 28:
        raise cover_too_large()
    return bytes(size >> shift & 0x7F for shift in (21, 14, 7, 0))
