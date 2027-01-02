"""The service as the Tauri app runs it: a child process with a pipe."""

import json
import os
import socket
import sqlite3
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

TOKEN = "a-token-only-this-test-knows"


@pytest.fixture
def port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        number: int = probe.getsockname()[1]
        return number


def start(port: int, data_dir: Path) -> subprocess.Popen[str]:
    process = subprocess.Popen(
        [sys.executable, "-m", "redock", "--port", str(port), "--sample", "5"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env={**os.environ, "REDOCK_DATA_DIR": str(data_dir)},
    )
    assert process.stdin
    process.stdin.write(TOKEN + "\n")
    process.stdin.flush()
    return process


def first_message(process: subprocess.Popen[str]) -> dict[str, object]:
    assert process.stdout
    message: dict[str, object] = json.loads(process.stdout.readline())
    return message


def test_starts_answers_and_stops_with_its_parent(port: int, tmp_path: Path) -> None:
    process = start(port, tmp_path)
    try:
        assert first_message(process) == {"event": "listening", "port": port}
        response = httpx.get(
            f"http://127.0.0.1:{port}/api/v1/status",
            headers={"Authorization": f"Bearer {TOKEN}"},
            timeout=10,
        )
        assert response.status_code == 200
        assert process.stdin
        process.stdin.close()  # what happens when the app quits or crashes
        assert process.wait(timeout=10) == 0
    finally:
        process.kill()


def test_only_one_copy_runs(port: int, tmp_path: Path) -> None:
    first = start(port, tmp_path)
    try:
        assert first_message(first)["event"] == "listening"
        second = start(port, tmp_path)
        assert first_message(second) == {"event": "failed", "reason": "already_running"}
        assert second.wait(timeout=10) == 3
    finally:
        first.kill()


def test_says_when_the_port_is_taken(tmp_path: Path) -> None:
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        taken = other.getsockname()[1]
        process = start(taken, tmp_path)
        assert first_message(process) == {
            "event": "failed",
            "reason": "port_in_use",
            "port": taken,
        }
        assert process.wait(timeout=10) == 4


def test_data_from_a_newer_redock_is_left_alone(port: int, tmp_path: Path) -> None:
    database = tmp_path / "redock.db"
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA user_version = 999")
    db.close()
    process = start(port, tmp_path)
    try:
        assert first_message(process) == {"event": "failed", "reason": "newer_data"}
        assert process.wait(timeout=10) == 5
    finally:
        process.kill()
    with sqlite3.connect(database) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 999
        assert db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0
    db.close()
