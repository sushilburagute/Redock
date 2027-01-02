"""Gathers the license of everything inside Redock's builds into one folder."""

import json
import platform
import re
import shutil
import subprocess
import sys
from importlib.metadata import Distribution, distribution
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "vendor" / "iopenpod"
APP = ROOT / "apps" / "desktop"
NOTICE = re.compile(r"^(un)?(licen[cs]e|copying|notice|authors)", re.I)
LINE = "=" * 78


def _texts(folder: Path) -> list[str]:
    if not folder.is_dir():
        return []
    return [
        p.read_text(encoding="utf-8", errors="replace").strip()
        for p in sorted(folder.iterdir())
        if p.is_file() and NOTICE.match(p.name)
    ]


def _python() -> dict[str, tuple[str, list[str]]]:
    """Everything the service needs to run, following each package's own list."""
    shown = subprocess.run(
        ["uv", "export", "--project", "service", "--no-dev", "--no-emit-project", "--no-hashes",
         "--no-annotate", "--no-header", "--frozen", "-q"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    found = {}
    for line in shown.splitlines():
        name = re.split(r"[=;\s]", line, maxsplit=1)[0]
        try:
            package: Distribution = distribution(name)
        except Exception:
            continue  # for another system
        meta = package.metadata
        terms = (
            meta.get("License-Expression")
            or meta.get("License")
            or ", ".join(
                c.rpartition(" :: ")[2]
                for c in meta.get_all("Classifier", [])
                if c.startswith("License")
            )
        )
        texts = [
            Path(str(package.locate_file(f)))
            .read_text(encoding="utf-8", errors="replace")
            .strip()
            for f in package.files or []
            if NOTICE.match(f.name) and f.suffix != ".py"
        ]
        found[f"{name} {package.version} (Python)"] = (
            terms.splitlines()[0] if terms else "",
            texts,
        )
    return found


def _rust() -> dict[str, tuple[str, list[str]]]:
    mac = "aarch64" if platform.machine() == "arm64" else "x86_64"
    target = {"win32": "x86_64-pc-windows-msvc", "darwin": f"{mac}-apple-darwin"}.get(
        sys.platform
    )
    only = ["--filter-platform", target] if target else []
    shown = subprocess.run(
        ["cargo", "metadata", "--format-version", "1", "--locked", *only],
        cwd=APP / "src-tauri", capture_output=True, encoding="utf-8", check=True,
    ).stdout  # fmt: skip
    return {
        f"{p['name']} {p['version']} (Rust)": (
            p["license"] or "",
            _texts(Path(p["manifest_path"]).parent),
        )
        for p in json.loads(shown)["packages"]
        if p["source"]
    }


def _interface() -> dict[str, tuple[str, list[str]]]:
    shown = subprocess.run(
        [shutil.which("pnpm") or "pnpm", "--filter", "@redock/desktop", "licenses", "list", "--prod", "--json"],
        cwd=ROOT, capture_output=True, encoding="utf-8", check=True,
    ).stdout  # fmt: skip
    return {
        f"{p['name']} {version} (interface)": (terms, _texts(Path(path)))
        for terms, packages in json.loads(shown).items()
        for p in packages
        for version, path in zip(p["versions"], p["paths"], strict=True)
    }


def write(target: Path) -> None:
    shutil.rmtree(target, ignore_errors=True)
    engine = target / "iOpenPod"
    engine.mkdir(parents=True)
    shutil.copyfile(ROOT / "LICENSE", target / "LICENSE.txt")
    for name in ("LICENSE", "COPYING.md", "ACKNOWLEDGEMENTS.md"):
        shutil.copyfile(ENGINE / name, engine / f"{Path(name).stem}.txt")
    shutil.copyfile(
        ENGINE / "src/iPodDB/iTunesDB/writer/calcHashAB.NOTICE", engine / "HASHAB.txt"
    )
    python = Path(sys.base_prefix) / "LICENSE.txt"
    python = python if python.is_file() else next(Path(sys.base_prefix).rglob("LICENSE.txt"))
    shutil.copyfile(python, target / "Python.txt")
    parts = {**_python(), **_rust(), **_interface()}
    unnamed = [name for name, (terms, texts) in parts.items() if not terms and not texts]
    if unnamed:
        raise SystemExit(f"No license found for: {', '.join(unnamed)}")
    with (target / "Other parts.txt").open("w", encoding="utf-8") as file:
        file.write("Redock is built with these parts. Each keeps its own license.\n\n")
        file.writelines(
            f"- {name}: {terms or 'see below'}\n" for name, (terms, _) in sorted(parts.items())
        )
        for name, (terms, texts) in sorted(parts.items()):
            file.write(f"\n{LINE}\n{name}\n{terms}\n{LINE}\n\n" + "\n\n".join(texts) + "\n")
    print(f"Licenses of {len(parts)} parts")


if __name__ == "__main__":
    write(Path(sys.argv[1]).resolve())
