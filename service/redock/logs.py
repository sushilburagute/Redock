"""A log the owner can copy when something goes wrong. It stays on this PC.

Song names appear in it. Keys never do, and the owner's folder is shortened when it's read.
"""

import logging
import logging.handlers
import platform
import re
import sys
import threading
import time
from pathlib import Path

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from redock import __version__

NAME = "redock.log"
MOST_LINES = 2_000
SLOW_SECONDS = 3.0
_KEYS = re.compile(r"(Bearer\s+|token=|key=|sig=)[\w.~+/=-]+", re.I)
# The number in every iPod starts with Apple's own 000A27. Windows puts it in drive names.
_SERIALS = re.compile(r"000A27[0-9A-F]{10}|(?<=serial)([\w ]{0,12}[:=]\s*)['\"]?\w+", re.I)

log = logging.getLogger(__name__)


class _Once(logging.Filter):
    """The engine repeats the same harmless note at every read. Once is enough."""

    def __init__(self) -> None:
        super().__init__()
        self._seen: set[str] = set()

    def filter(self, record: logging.LogRecord) -> bool:
        if not str(record.msg).startswith("Retained Unknown Data"):
            return True
        text = record.getMessage()
        if text in self._seen:
            return False
        self._seen.add(text)
        record.levelno, record.levelname = logging.INFO, "INFO"
        return True


def start_logging(data_dir: Path) -> None:
    folder = data_dir / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    file = logging.handlers.RotatingFileHandler(
        folder / NAME, maxBytes=2_000_000, backupCount=2, encoding="utf-8"
    )
    file.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S"
        )
    )
    shown = logging.StreamHandler()
    shown.setLevel(logging.WARNING)
    once = _Once()
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in (file, shown):
        handler.addFilter(once)
        root.addHandler(handler)
    # These say a lot about ordinary work.
    for noisy in ("httpx", "httpcore", "mcp", "PIL", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    threading.excepthook = lambda failed: log.error(
        "A thread stopped unexpectedly",
        exc_info=failed.exc_value,
    )
    log.info("Redock %s started on %s", __version__, platform.platform())


def read_log(data_dir: Path, lines: int = MOST_LINES) -> str:
    """The latest lines, safe to paste somewhere."""
    folder = data_dir / "logs"
    found: list[str] = []
    for path in (folder / NAME, folder / f"{NAME}.1"):
        if path.is_file() and len(found) < lines:
            found = path.read_text(encoding="utf-8", errors="replace").splitlines() + found
    return redact("\n".join(found[-lines:]))


def redact(text: str) -> str:
    """Take out keys, serial numbers, and the part of a path that names the owner."""
    home = str(Path.home())
    for written in (home.replace("\\", "\\\\"), home, home.replace("\\", "/")):
        text = re.sub(re.escape(written), "~", text, flags=re.I)
    text = _SERIALS.sub(lambda found: f"{found[1] or ''}(serial number)", text)
    return _KEYS.sub(r"\1…", text)


def system_details() -> str:
    return f"Redock {__version__}, {platform.platform()}, Python {sys.version.split()[0]}"


class RequestLog:
    """Notes requests that failed or took long. Never their contents, or keys in the address."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        began, status = time.monotonic(), 0

        async def noting(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self._app(scope, receive, noting)
        finally:
            took = time.monotonic() - began
            # A song without a cover or a waveform is ordinary.
            missing = status == 404 and ("/media/" in scope["path"] or "wave" in scope["path"])
            if (status >= 400 and not missing) or took > SLOW_SECONDS:
                log.info("%s %s: %s in %.1f s", scope["method"], scope["path"], status, took)
