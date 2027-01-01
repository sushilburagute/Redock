"""Starts the service.

The Tauri app runs this as a child process. It writes the interface token as the first
line of standard input and then keeps the pipe open. When the pipe closes, whether the
app quit or crashed, the service stops. No token ever reaches the disk or a command line.
"""

import argparse
import contextlib
import json
import os
import socket
import sys
import tempfile
import threading
from pathlib import Path

import uvicorn

from redock.app import build_app
from redock.batches.service import find_ffmpeg
from redock.config import DEFAULT_PORT, Config, default_data_dir
from redock.core import Redock
from redock.logs import start_logging
from redock.matching.fingerprint import find_fpcalc
from redock.platform.instance import AlreadyRunningError, InstanceLock

EXIT_ALREADY_RUNNING = 3
EXIT_PORT_IN_USE = 4


def _say(**message: object) -> None:
    """One JSON line for the Tauri app, which reads standard output."""
    print(json.dumps(message), flush=True)


def _stop_when_parent_goes(server: uvicorn.Server) -> None:
    # Reads the raw descriptor: a daemon thread inside sys.stdin's lock would abort the
    # interpreter when it shuts down for any other reason.
    with contextlib.suppress(OSError):
        while os.read(0, 1024):
            pass
    server.should_exit = True


def _first_line() -> str:
    line = bytearray()
    while (byte := os.read(0, 1)) and byte != b"\n":
        line += byte
    return line.decode("ascii").strip()


def _real(config: Config) -> Redock:
    from redock.engine.gateway import IOpenPodGateway

    gateway = IOpenPodGateway.create(data_dir=config.data_dir / "engine")
    return Redock(config, gateway, fpcalc=find_fpcalc())


def _sample(config: Config, songs: int) -> Redock:
    """A made-up iPod and music folder. Never looks at a real one."""
    from redock.engine.fake import FakeGateway, sample_library
    from redock.sample.library import write_library
    from redock.sample.videos import write_videos

    device = sample_library(songs)
    folder = config.data_dir / f"music-{songs}"
    if not folder.exists():
        write_library(folder, device)
    redock = Redock(config, FakeGateway(device))
    redock.library.choose(folder)
    if ffmpeg := find_ffmpeg():
        videos = config.data_dir / "videos"
        if not videos.exists():
            write_videos(videos, ffmpeg)
        redock.videos.add_folder(videos)
    return redock


def main() -> int:
    parser = argparse.ArgumentParser(prog="redock-service")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument(
        "--dev",
        action="store_true",
        help="allow the Vite dev server, and take the token from REDOCK_DEV_TOKEN",
    )
    parser.add_argument(
        "--sample",
        type=int,
        metavar="SONGS",
        help="use a made-up iPod and music folder instead of the real ones",
    )
    options = parser.parse_args()
    data_dir = default_data_dir()
    if options.sample and "REDOCK_DATA_DIR" not in os.environ:
        data_dir = Path(tempfile.gettempdir()) / "redock-sample"
    config = Config(data_dir=data_dir, port=options.port, dev=options.dev)

    dev_token = os.environ.get("REDOCK_DEV_TOKEN", "") if options.dev else ""
    token = dev_token or _first_line()
    if len(token) < 20:
        _say(event="failed", reason="no_token")
        return 2

    try:
        lock = InstanceLock(config.data_dir)
    except AlreadyRunningError:
        _say(event="failed", reason="already_running")
        return EXIT_ALREADY_RUNNING

    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform == "win32":
        # Without this, Windows lets another program listen on the same port.
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        listener.bind(("127.0.0.1", config.port))
    except OSError:
        _say(event="failed", reason="port_in_use", port=config.port)
        return EXIT_PORT_IN_USE

    start_logging(config.data_dir)
    redock = _sample(config, options.sample) if options.sample else _real(config)
    server = uvicorn.Server(
        uvicorn.Config(
            build_app(redock, token), log_level="warning", log_config=None, access_log=False
        )
    )
    if not dev_token:
        threading.Thread(target=_stop_when_parent_goes, args=(server,), daemon=True).start()
    _say(event="listening", port=config.port)
    try:
        server.run(sockets=[listener])
    finally:
        lock.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
