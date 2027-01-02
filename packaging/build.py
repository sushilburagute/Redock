"""Builds the installer: `uv run --project service --group package python packaging/build.py`.

The result is in apps/desktop/src-tauri/target/release/bundle. `--service-only` stops after
the service, which is enough for packaging/check.py. `--app-only` uses the service already made.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import engine
import licenses
import release

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
TAURI = ROOT / "apps" / "desktop" / "src-tauri"


def main() -> None:
    print(f"Redock {release.current()}")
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


def app(*changes: str) -> None:
    """`changes` are settings as JSON, for try_update.py."""
    pnpm = shutil.which("pnpm") or "pnpm"
    bundle = TAURI / "tauri.bundle.conf.json"
    # Rust keeps the paths of its source files for crash messages, and they name whoever
    # built it.
    cargo = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))
    rustup = Path(os.environ.get("RUSTUP_HOME", Path.home() / ".rustup"))
    places = ((cargo, "cargo"), (rustup, "rustup"), (ROOT, "redock"))
    flags = "\x1f".join(f"--remap-path-prefix={path}={name}" for path, name in places)
    subprocess.run(
        [pnpm, "--filter", "@redock/desktop", "tauri", "build", "--config", str(bundle)]
        + [part for change in changes for part in ("--config", change)],
        cwd=ROOT,
        # CI=true skips arranging the disk image's window, which needs leave to control Finder.
        env={**os.environ, "CARGO_ENCODED_RUSTFLAGS": flags}
        | ({"CI": "true"} if sys.platform == "darwin" else {}),
        check=True,
    )


if __name__ == "__main__":
    main()
