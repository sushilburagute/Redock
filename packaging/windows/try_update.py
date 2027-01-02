"""Updates an installed older Redock to the one just built. Only for GitHub's machines.

The older one is the same app, but calls itself 0.0.1, looks for updates on this machine and
trusts a key made here. So neither the real key nor the Releases page is involved. It needs
the `websockets` package, to press the buttons in the app's own window.
"""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from collections.abc import Callable
from contextlib import closing
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import ImageGrab
from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[2]
sys.path += [str(ROOT / "packaging"), str(ROOT / "service")]

import build  # noqa: E402
import release  # noqa: E402
import try_app  # noqa: E402

from redock.sample.music import write_mp3  # noqa: E402

OLD = "0.0.1"
PORT = 47655
BROWSER = 47656


def tauri(*command: str | Path) -> None:
    pnpm = shutil.which("pnpm") or "pnpm"
    subprocess.run([pnpm, "--filter", "@redock/desktop", "exec", "tauri", *command], check=True)


def page(script: str) -> object:
    """What `script` comes to, inside the app's window."""
    with urllib.request.urlopen(f"http://127.0.0.1:{BROWSER}/json", timeout=5) as answer:
        (window,) = (one for one in json.load(answer) if one["type"] == "page")
    with connect(window["webSocketDebuggerUrl"], open_timeout=5, max_size=None) as socket:
        asked = {"expression": script, "awaitPromise": True, "returnByValue": True}
        socket.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": asked}))
        said = json.loads(socket.recv(timeout=30))["result"]
    if "exceptionDetails" in said:
        raise RuntimeError(said["exceptionDetails"])
    return said["result"].get("value")


def shows(text: str) -> Callable[[], bool]:
    said = ""

    def look() -> bool:
        nonlocal said
        try:
            return bool(page(f"document.body.innerText.includes({json.dumps(text)})"))
        except (OSError, ValueError, KeyError, RuntimeError, WebSocketException) as error:
            # The window isn't there yet, or is loading.
            if repr(error) != said:
                said = repr(error)
                print(f"The window doesn't answer: {said}", flush=True)
            return False

    return look


def press(name: str) -> None:
    wanted = f"b.innerText.trim() === {json.dumps(name)} && !b.disabled"
    found = f"[...document.querySelectorAll('button')].find(b => {wanted})"
    try_app.wait(f"“{name}” can be pressed", lambda: bool(page(f"!!{found}")), 60)
    page(f"{found}.click()")


def choose_music(folder: Path) -> None:
    """Skips the introduction and picks a folder, as its owner would have done long ago."""
    page(f"""(async () => {{
      localStorage.setItem('introduced', 'yes')
      // Or it could look by itself first, and the button would be gone.
      localStorage.setItem('update-checks', 'off')
      const {{ port, token }} = await window.__TAURI_INTERNALS__.invoke('service_address')
      const answer = await fetch(`http://127.0.0.1:${{port}}/api/v1/library`, {{
        method: 'PUT',
        headers: {{ Authorization: `Bearer ${{token}}`, 'Content-Type': 'application/json' }},
        body: JSON.stringify({{ path: {json.dumps(str(folder))} }}),
      }})
      if (!answer.ok) throw new Error(await answer.text())
      location.hash = 'settings/about'
      location.reload()
    }})()""")


def older(updater: dict[str, object]) -> dict[str, object]:
    """Settings for the older one. Its window can be worked from here, which the environment
    can't arrange: on GitHub's machines WebView2 didn't listen to it."""
    config = json.loads((build.TAURI / "tauri.conf.json").read_text("utf-8"))
    (window,) = config["app"]["windows"]
    window["additionalBrowserArgs"] = (
        f"--remote-debugging-port={BROWSER} --remote-allow-origins=*"
    )
    return {"version": OLD, "app": {"windows": [window]}, "plugins": {"updater": updater}}


def installed(program: Path) -> str:
    """The version in the program's own file. It's gone for a moment while it's replaced."""
    script = f"(Get-Item -ErrorAction SilentlyContinue '{program}').VersionInfo.ProductVersion"
    done = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True
    )
    return done.stdout.strip()


def main() -> None:
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise SystemExit(
            "This is only for GitHub's machines. It would replace your own Redock."
        )
    if try_app.answers():
        raise SystemExit("Redock is already running.")
    made = Path(tempfile.mkdtemp()).resolve()
    served, music = made / "served", made / "music"
    served.mkdir()
    music.mkdir()
    write_mp3(music / "song.mp3", audio="one", title="Song", artist="Artist")

    version = release.current()
    (new,) = try_app.BUNDLE.glob(f"nsis/*_{version}_*-setup.exe")
    new = Path(shutil.copy(new, served))
    key = made / "test.key"
    tauri("signer", "generate", "--ci", "-w", key, "-p", "")
    tauri("signer", "sign", "-f", key, "-p", "", "--app-version", version, new)
    public = key.with_name("test.key.pub").read_text("utf-8").strip()
    here = f"http://127.0.0.1:{PORT}"
    (served / "latest.json").write_text(
        json.dumps(release.latest(version, served, here, public)), "utf-8"
    )
    updater = {
        "pubkey": public,
        "endpoints": [f"{here}/latest.json"],
        "dangerousInsecureTransportProtocol": True,
    }
    build.app(json.dumps(older(updater)))
    (old,) = try_app.BUNDLE.glob(f"nsis/*_{OLD}_*-setup.exe")

    server = ThreadingHTTPServer(
        ("127.0.0.1", PORT), partial(SimpleHTTPRequestHandler, directory=served)
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try_app.run(old, "/S")
    place = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Redock"
    program = place / "redock.exe"
    assert installed(program).startswith(OLD), installed(program)
    subprocess.Popen([program])
    try:
        try_app.wait("The older version opened", shows("Redock"), 120)
        try_app.wait("Its service answers", try_app.answers, 60)
        choose_music(music)
        try_app.wait("It can look for updates", shows("Check for updates"), 60)
        press("Check for updates")

        # First a download that someone changed on the way.
        genuine = new.read_bytes()
        new.write_bytes(genuine[:-1] + bytes([genuine[-1] ^ 1]))
        press("Update and restart")
        try_app.wait("A changed download is refused", shows("genuine Redock update"), 120)
        assert installed(program).startswith(OLD) and try_app.answers()

        new.write_bytes(genuine)
        press("Update and restart")
        try_app.wait("It was replaced", lambda: installed(program).startswith(version), 180)
        try_app.wait("It opened again by itself", try_app.answers, 120)
        time.sleep(8)  # for the window to draw
    finally:
        ImageGrab.grab().save(sys.argv[1])
    try_app.run("taskkill", "/IM", "redock.exe")
    try_app.wait("It closed", lambda: not try_app.answers(), 30)
    data = Path(os.environ["LOCALAPPDATA"]) / "Redock" / "redock.db"
    with closing(sqlite3.connect(data)) as db:
        (kept,) = db.execute("SELECT path FROM library_root").fetchone()
    assert Path(kept) == music, f"The chosen folder became {kept}"
    print("An older Redock updates itself, and keeps what it knows")


if __name__ == "__main__":
    main()
