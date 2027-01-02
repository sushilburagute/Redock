"""Tries a built service the way the app uses it, on made-up music and a made-up iPod.

Give it the folder the service is in, to check an installed copy.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "packaging-check-token-only"
PORT = 47633
NEVER = ("assets/games", "GUI/", "ipod_images")


def ask(path: str, token: str, body: object = None, **headers: str) -> object:
    request = urllib.request.Request(
        f"http://127.0.0.1:{PORT}{path}",
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            **headers,
        },
    )
    with urllib.request.urlopen(request, timeout=20) as answer:
        return json.load(answer)


def check_engine(program: Path, home: Path) -> None:
    done = subprocess.run(
        [program, "--check"], capture_output=True, text=True, cwd=home, timeout=100
    )
    said = json.loads(done.stdout.splitlines()[-1])
    assert done.returncode == 0 and not said["problems"], said["problems"]
    assert said["modules"] > 400, said["modules"]
    print(f"Every part loads: {said['modules']} modules")


def check_running(program: Path, home: Path) -> None:
    began = time.monotonic()
    # Without Python or its settings, as on a PC that never had them.
    clean = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("PYTHON", "VIRTUAL_ENV", "REDOCK"))
    }
    running = subprocess.Popen(
        [program, "--sample", "200", "--port", str(PORT)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        cwd=home,
        env={**clean, "REDOCK_DATA_DIR": str(home / "data")},
    )
    assert running.stdin and running.stdout
    try:
        running.stdin.write(TOKEN + "\n")
        running.stdin.flush()
        assert json.loads(running.stdout.readline()) == {"event": "listening", "port": PORT}
        print(f"Listening after {time.monotonic() - began:.1f} s")
        for _ in range(60):
            status = ask("/api/v1/status", TOKEN)
            if status["library"]["last_scan"] and not status["jobs"]:
                break
            time.sleep(0.5)
        assert status["library"]["songs"] > 150 and status["ipod"]["connected"], status
        key = ask("/api/v1/claude", TOKEN)["token"]
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
        accept = {
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-06-18",
        }
        assert len(ask("/mcp", key, call, **accept)["result"]["tools"]) >= 19
        for path, token in (("/api/v1/status", key), ("/mcp", TOKEN), ("/api/v1/status", "")):
            try:
                ask(path, token)
            except urllib.error.HTTPError as error:
                assert error.code == 401, (path, error.code)
            else:
                raise AssertionError(f"{path} opened with the wrong key")
        print("Answers the app and an assistant, and refuses the wrong key")
        running.stdin.close()
        assert running.wait(timeout=20) == 0
        print("Stops when the app does")
    finally:
        if running.poll() is None:
            running.kill()


def check_contents(folder: Path) -> None:
    names = [p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()]
    wrong = [n for n in names if any(part in n for part in NEVER)]
    assert not wrong, wrong[:5]
    home = str(Path.home()).encode()
    # Parts lists ("sboms") come from a package's own authors, who build on GitHub's machines too.
    private = [
        p.name for p in folder.rglob("*")
        if p.is_file() and "sboms" not in p.parts and p.suffix in ("", ".py", ".pyc", ".txt", ".json", ".exe") and home.lower() in p.read_bytes().lower()
    ]  # fmt: skip
    assert not private, f"These name a folder on this PC: {private[:5]}"
    print(f"{len(names)} files, none that must stay out")


def check_app(app: Path) -> None:
    content = app.read_bytes().lower()
    # A whole path, because a short name can turn up inside ordinary words.
    for path in (str(Path.home()), Path.home().as_posix(), str(ROOT)):
        for text in (path.lower().encode(), path.lower().encode("utf-16-le")):
            assert text not in content, f"The app names {path}"
    print("The app names nobody")



if __name__ == "__main__":
    place = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build/service/redock-service"
    service = place.resolve() / (
        "redock-service.exe" if sys.platform == "win32" else "redock-service"
    )
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as made:
        check_contents(service.parent)
        built = ROOT / "apps/desktop/src-tauri/target/release"
        for app in (
            service.parents[1] / "redock.exe",
            service.parents[2] / "MacOS/redock",
            built / "redock.exe",
            built / "redock",
        ):
            if app.is_file():
                check_app(app)
        check_engine(service, Path(made))
        check_running(service, Path(made))
