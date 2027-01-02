"""Prepares a release: `uv run --project service python packaging/release.py`, then one of these.

`version 0.2.0` sets the version everywhere it's written. `notes` prints the current version's
part of CHANGELOG.md, and fails if there is none. `latest FOLDER` prints the file that tells
installed copies about this version, from the signed installers in that folder.
"""

import base64
import json
import re
import sys
from datetime import UTC, datetime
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
RELEASES = "https://github.com/sushilburagute/Redock/releases"
# Who is offered updates, and the file each one installs. The Mac follows once docs/mac-test.md
# passes. It needs a signed .app.tar.gz, because the updater can't open a disk image.
OFFERED = {"windows-x86_64": "*-setup.exe"}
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


def _key(made: str) -> bytes:
    """Which key a public key or a signature belongs to. Both are text inside text."""
    return base64.b64decode(base64.b64decode(made).decode().splitlines()[1])[2:10]


def latest(version: str, folder: Path, base: str, public_key: str) -> dict[str, object]:
    platforms = {}
    for computer, pattern in OFFERED.items():
        (file,) = folder.glob(pattern)
        signature = file.with_name(f"{file.name}.sig").read_text("utf-8").strip()
        if _key(signature) != _key(public_key):
            raise SystemExit(
                "The signing key isn't the one in tauri.conf.json. Nobody could install this."
            )
        if f"version:{version}" not in base64.b64decode(signature).decode().split():
            raise SystemExit(f"{file.name} wasn't signed as version {version}.")
        platforms[computer] = {"url": f"{base}/{file.name}", "signature": signature}
    now = datetime.now(UTC).isoformat(timespec="seconds")
    return {"version": version, "pub_date": now, "platforms": platforms}


def public_key() -> str:
    config = json.loads((DESKTOP / "src-tauri/tauri.conf.json").read_text("utf-8"))
    return str(config["plugins"]["updater"]["pubkey"])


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
        case ["latest", folder]:
            base = f"{RELEASES}/download/v{current()}"
            print(json.dumps(latest(current(), Path(folder), base, public_key()), indent=2))
        case _:
            raise SystemExit(__doc__)
