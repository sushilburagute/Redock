"""Makes the iOpenPod engine importable. Call `prepare_engine` before importing it."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

ENGINE_HOME_VARIABLE = "REDOCK_ENGINE_HOME"
"""Names a folder holding `iopenpod` and `qt_shim`, in place of the usual ones."""


class EngineMissingError(Exception):
    """The engine's files aren't where Redock expects them."""


@dataclass(frozen=True, slots=True)
class EnginePaths:
    source: Path
    qt_shim: Path


def locate_engine() -> EnginePaths:
    """Find the engine: the override first, then a packaged app, then this repo."""
    override = os.environ.get(ENGINE_HOME_VARIABLE)
    bundle = getattr(sys, "_MEIPASS", None)
    if override or bundle:
        home = Path(override or str(bundle))
        paths = EnginePaths(home / "iopenpod", home / "qt_shim")
    else:
        service = Path(__file__).resolve().parents[2]
        paths = EnginePaths(service.parent / "vendor" / "iopenpod" / "src", service / "qt_shim")
    if not (paths.source / "iOpenPod").is_dir() or not (paths.qt_shim / "PySide6").is_dir():
        raise EngineMissingError(
            f"The iPod engine is missing from {paths.source}. "
            "Run: git submodule update --init vendor/iopenpod"
        )
    return paths


def prepare_engine() -> EnginePaths:
    """Put the engine and the Qt stand-in first on the import path.

    Going first means the stand-in is used even where real Qt is installed.
    """
    paths = locate_engine()
    entries = [str(paths.qt_shim), str(paths.source)]
    loaded = sys.modules.get("PySide6")
    if loaded is not None and paths.qt_shim not in Path(loaded.__file__ or "").parents:
        raise EngineMissingError(
            "Real Qt was loaded before the iPod engine. Load the engine first."
        )
    if sys.path[:2] != entries:
        sys.path[:] = entries + [entry for entry in sys.path if entry not in entries]
    return paths
