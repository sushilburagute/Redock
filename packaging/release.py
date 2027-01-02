"""Prepares a release: `uv run --project service python packaging/release.py`, then one of these.

`version 0.2.0` sets the version everywhere it's written. `notes` prints the current version's
part of CHANGELOG.md, and fails if there is none.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "apps" / "desktop"
# In each, the first version after this text is Redock's own.
PLACES = {
    DESKTOP / "package.json": '"name": "@redock/desktop"',
    DESKTOP / "src-tauri/tauri.conf.json": '"identifier"',
    DESKTOP / "src-tauri/Cargo.toml": 'name = "redock"',
    DESKTOP / "src-tauri/Cargo.lock": 'name = "redock"\n',
    ROOT / "service/pyproject.toml": 'name = "redock-service"',
    ROOT / "service/uv.lock": 'name = "redock-service"\n',
    ROOT / "service/redock/__init__.py": "",
    ROOT / "contracts/openapi.json": '"info"',
}
VERSION = re.compile(r'(version"?_*\s*[:=]\s*")(\d+\.\d+\.\d+)(")')


def current() -> str:
    found = {}
    for path, after in PLACES.items():
        text = path.read_text("utf-8")
        match = VERSION.search(text, text.index(after))
        if not match:
            raise SystemExit(f"No version found in {path.relative_to(ROOT)}.")
        found[path.relative_to(ROOT).as_posix()] = match[2]
    if len(set(found.values())) != 1:
        raise SystemExit(f"These versions should be the same: {found}")
    return next(iter(found.values()))


def change(version: str) -> None:
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit("Write the version as three numbers, such as 0.2.0.")
    for path, after in PLACES.items():
        text = path.read_text("utf-8")
        start = text.index(after)
        text = text[:start] + VERSION.sub(rf"\g<1>{version}\g<3>", text[start:], count=1)
        path.write_text(text, encoding="utf-8", newline="\n")


def notes(version: str) -> str:
    text = (ROOT / "CHANGELOG.md").read_text("utf-8")
    parts = re.split(r"^## (\S+).*\n", text, flags=re.M)
    found = dict(zip(parts[1::2], parts[2::2], strict=True)).get(version, "").strip()
    if not found:
        raise SystemExit(f"Say what's new in {version} in CHANGELOG.md first.")
    return found


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["version"]:
            print(current())
        case ["version", new]:
            change(new)
            print(f"Redock is now {current()}")
        case ["notes"]:
            sys.stdout.reconfigure(encoding="utf-8")
            print(notes(current()))
        case _:
            raise SystemExit(__doc__)
