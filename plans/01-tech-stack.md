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
| D7 | FLAC converts when added to the library. A song already there that the iPod can't play is sent as an MP3 copy, and the library keeps its own file | Matches `add_music.py`. The owner asked for the second part, because sync used to skip those songs without saying so | Skipping them, or replacing the library's files |
| D8 | Undo is a new, checked change back to the old values | Restoring an old iPod database would lose newer plays and edits | Restoring database copies |
| D9 | No automatic full backups | Owner's decision | Backup before each write |
| D10 | Spotify data arrives through Claude; the service never calls Spotify | No Spotify app registration or login to maintain | Built-in connection (later) |
| D11 | Playlists live in Redock's database, with M3U8 export | Owner's decision | Files as the only source |
| D12 | Windows code sits behind a small platform interface | Mac comes last without a rewrite | Windows calls throughout |
| D14 | FFmpeg and Chromaprint aren't in the installer. Settings gives the command that installs each one | They would more than double the download, and FFmpeg's license would need its complete source with every release | Bundling them |
| D15 | The Windows app installs to `%LOCALAPPDATA%\Programs\Redock` | Tauri's usual folder is `%LOCALAPPDATA%\Redock`, where the owner's database is | The usual folder |
| D16 | Only the engine files Redock can reach are packaged, 498 of 806 | Leaves out the engine's interface, its games data and its pictures. Some of its game code stays, because the engine imports it, and that code is under the GPL | The whole engine |

## Setup on this PC

Everything is installed and checked as of January 1, 2027.

| Tool | Version | Why |
| --- | --- | --- |
| uv | 0.14.0 | Installs the exact Python packages Redock needs |
| Python | 3.12.16 through uv | iOpenPod only supports 3.12 |
| Chromaprint (`fpcalc`) | 1.6.2 | Recognizes songs by sound |
| Rust | 1.101.0, MSVC | Builds the Tauri desktop app |
| Visual Studio Community 2026 | C++ tools, Windows SDK 10.0.28000 | Linker for Rust; a test program compiled |
| FFmpeg | 9.1 | Media conversion |
| Node, pnpm | 24.6.0, 12.4.1 | Interface |

- C: had 44 GB free before Rust was installed. Watch it as build files grow.
- People who install the finished app need none of these, apart from FFmpeg and Chromaprint if phase 5 doesn't bundle them.

## License

Redock is GPL-3.0-or-later because it includes iOpenPod, which uses the same license.

- Keep iOpenPod's `LICENSE`, `COPYING.md`, `ACKNOWLEDGEMENTS.md` and the HASHAB notice in our builds.
- **Exclude** its games, game authorization, firmware and bootloader files. Its own notes say the GPL doesn't cover the games, and we don't need any of them.
- List FFmpeg and Chromaprint licenses if we bundle them in phase 5.
