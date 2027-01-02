"""Builds the installer: `uv run --project service --group package python packaging/build.py`.

The result is in apps/desktop/src-tauri/target/release/bundle. `--service-only` stops after
the service, which is enough for packaging/check.py. `--app-only` uses the service already made.
"""

import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import engine
import licenses

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
TAURI = ROOT / "apps" / "desktop" / "src-tauri"


def same_version() -> str:
    found = {
        "tauri.conf.json": json.loads((TAURI / "tauri.conf.json").read_text("utf-8"))[
            "version"
        ],
        "Cargo.toml": tomllib.loads((TAURI / "Cargo.toml").read_text("utf-8"))["package"][
            "version"
        ],
        "pyproject.toml": tomllib.loads((ROOT / "service/pyproject.toml").read_text("utf-8"))[
            "project"
        ]["version"],
        "package.json": json.loads((ROOT / "apps/desktop/package.json").read_text("utf-8"))[
            "version"
        ],
    }
    if len(set(found.values())) != 1:
        raise SystemExit(f"These versions should be the same: {found}")
    return found["Cargo.toml"]


def main() -> None:
    print(f"Redock {same_version()}")
    if "--app-only" in sys.argv:
        return app()
    others = engine.copy(BUILD / "engine")
    (BUILD / "engine-imports.txt").write_text("\n".join(sorted(others)), encoding="utf-8")
    subprocess.run(
        [
            *(sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN"),
            # A release starts from nothing. Trying things out may use what was kept.
            *(() if "--service-only" in sys.argv else ("--clean",)),
            *("--distpath", str(BUILD / "service"), "--workpath", str(BUILD / "work")),
            str(ROOT / "packaging" / "redock-service.spec"),
        ],
        check=True,
    )
    licenses.write(BUILD / "licenses")
    if "--service-only" in sys.argv:
        return
    app()


def app() -> None:
    pnpm = shutil.which("pnpm") or "pnpm"
    bundle = TAURI / "tauri.bundle.conf.json"
    # Rust keeps the paths of its source files for crash messages, and they name whoever
    # built it.
    cargo = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))
    rustup = Path(os.environ.get("RUSTUP_HOME", Path.home() / ".rustup"))
    places = ((cargo, "cargo"), (rustup, "rustup"), (ROOT, "redock"))
    flags = "\x1f".join(f"--remap-path-prefix={path}={name}" for path, name in places)
    subprocess.run(
        [pnpm, "--filter", "@redock/desktop", "tauri", "build", "--config", str(bundle)],
        cwd=ROOT,
        # CI=true skips arranging the disk image's window, which needs leave to control Finder.
        env={**os.environ, "CARGO_ENCODED_RUSTFLAGS": flags}
        | ({"CI": "true"} if sys.platform == "darwin" else {}),
        check=True,
    )


if __name__ == "__main__":
    main()
