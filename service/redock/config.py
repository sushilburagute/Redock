"""Where Redock keeps its own data, and how the service listens."""

import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_PORT = 47600

# The packaged app's own origins. Windows uses the http form, macOS the tauri form.
APP_ORIGINS = ("http://tauri.localhost", "https://tauri.localhost", "tauri://localhost")
DEV_ORIGINS = ("http://localhost:1420", "http://127.0.0.1:1420", "http://127.0.0.1:1421")


def default_data_dir() -> Path:
    if override := os.environ.get("REDOCK_DATA_DIR"):
        return Path(override)
    if local := os.environ.get("LOCALAPPDATA"):
        return Path(local) / "Redock"
    return Path.home() / "Library" / "Application Support" / "Redock"


@dataclass(frozen=True, slots=True)
class Config:
    data_dir: Path = field(default_factory=default_data_dir)
    port: int = DEFAULT_PORT
    dev: bool = False

    @property
    def origins(self) -> tuple[str, ...]:
        return APP_ORIGINS + DEV_ORIGINS if self.dev else APP_ORIGINS

    @property
    def hosts(self) -> frozenset[str]:
        return frozenset({f"127.0.0.1:{self.port}", f"localhost:{self.port}"})
