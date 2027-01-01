# Tech stack and decisions

Exact versions are pinned in lockfiles when the repo is set up in phase 0. Versions named here are requirements.

## Stack

| Part | Choice | Why |
| --- | --- | --- |
| Desktop shell | Tauri 2 | Small app, native folder picker, starts and stops the service |
| Interface | React, TypeScript, Vite | Agreed earlier |
| Styling | Tailwind CSS with shadcn/ui | Accessible components that live in our repo |
| Server data | TanStack Query | Caching and refresh after a batch |
| Long lists | TanStack Table and Virtual | 1,500+ songs must scroll smoothly |
| API types | Generated from the service's OpenAPI file | The interface and service can't drift apart |
| Service | Python 3.12, FastAPI, Uvicorn | iOpenPod requires Python 3.12 exactly |
| Claude connection | Official MCP Python SDK over local HTTP | Runs inside the same service |
| Redock's data | SQLite in WAL mode, plain SQL migrations | One local user; no ORM needed |
| Tags | Mutagen | Used by both iOpenPod and `add_music.py` |
| Media tools | FFmpeg, FFprobe, `fpcalc` | Required by the engine |
| Python tooling | uv, Ruff, mypy, pytest | Same as iOpenPod |
| JS tooling | pnpm, Vitest, Playwright, ESLint | pnpm is already installed |
| Service packaging | PyInstaller folder build, run as a Tauri sidecar | No Python needed on the user's PC |

## Decisions

| # | Decision | Reason | Rejected |
| --- | --- | --- | --- |
| D1 | Pin iOpenPod **v2.1.4** (`e206b80`) as a git submodule in `vendor/iopenpod` | Exact source, easy to compare and upgrade | PyPI package: installs Qt. Copying files: hard to update |
| D2 | Replace Qt with a small stand-in package, without editing iOpenPod | Tested; the engine uses Qt only for types and signals | Shipping PySide6: large and unused |
| D3 | Only `service/redock/engine/` may import iOpenPod | Upgrades touch one folder | Importing it everywhere |
| D4 | One service process, one writer job at a time | Two writers could corrupt the iPod database | Parallel writes |
| D5 | Edits write the **master file first**, then the iPod through the engine's **library edit** path (`prepare_library`, `save_library`). The engine's **sync** path only adds and converts files | Sync ignores tag changes on songs iTunes put there, and would also copy fields you didn't approve. Both paths share the engine's checks and recovery | Pushing tag edits through sync |
| D13 | Redock works out SSD and iPod differences itself, using its own song links | The engine's comparison needs its own sync history, which this iPod doesn't have | Relying on the engine's comparison |
| D6 | Separate tokens for the interface and Claude; Claude's token can't approve | Enforces "only you approve" through Redock | One shared token |
| D7 | FLAC converts when added to the library, not during sync | Matches `add_music.py`; the library stays MP3 and M4A | Converting during sync |
| D8 | Undo is a new, checked change back to the old values | Restoring an old iPod database would lose newer plays and edits | Restoring database copies |
| D9 | No automatic full backups | Owner's decision | Backup before each write |
| D10 | Spotify data arrives through Claude; the service never calls Spotify | No Spotify app registration or login to maintain | Built-in connection (later) |
| D11 | Playlists live in Redock's database, with M3U8 export | Owner's decision | Files as the only source |
| D12 | Windows code sits behind a small platform interface | Mac comes last without a rewrite | Windows calls throughout |

## Setup needed on this PC

**Already installed:** Node 24, pnpm 12, FFmpeg 9.1, GitHub CLI, WebView2 and Python 3.13.

**To install, once the owner approves.** Sizes are estimates, except Python, which was measured.

| Tool | Package | Why | Size | Needed for |
| --- | --- | --- | --- | --- |
| uv | `astral-sh.uv` | Installs the exact Python packages Redock needs, kept separate from other projects | Under 100 MB | Engine tests and service |
| Python 3.12 | Downloaded by uv | iOpenPod only supports 3.12; the existing 3.13 isn't changed | 70 MB | Engine tests and service |
| Chromaprint | `AcoustID.Chromaprint` | Provides `fpcalc`, which recognizes songs by sound | Under 10 MB | Engine tests, adding songs |
| Rust | `Rustlang.Rustup` | Builds the Tauri desktop app | 1 to 2 GB | Desktop app |
| C++ Build Tools 2022 | `Microsoft.VisualStudio.2022.BuildTools`, with the C++ workload only | Rust needs Microsoft's linker and Windows SDK | 4 to 8 GB | Desktop app |

- Only the last two are large, and only the desktop app needs them. The engine tests can start with the first three.
- Project packages and build files will add several more GB over time. C: has 49 GB free.
- C++ Build Tools needs administrator approval. It's free for this use but isn't open source.
- People who install the finished app need none of these, apart from FFmpeg and Chromaprint if phase 5 doesn't bundle them.

## License

Redock is GPL-3.0-or-later because it includes iOpenPod, which uses the same license.

- Keep iOpenPod's `LICENSE`, `COPYING.md`, `ACKNOWLEDGEMENTS.md` and the HASHAB notice in our builds.
- **Exclude** its games, game authorization, firmware and bootloader files. Its own notes say the GPL doesn't cover the games, and we don't need any of them.
- List FFmpeg and Chromaprint licenses if we bundle them in phase 5.
