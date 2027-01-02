# <picture><source media="(prefers-color-scheme: dark)" srcset="brand/logo-dark.svg"><img src="brand/logo-light.svg" alt="Redock" height="72"></picture>

An open-source desktop app for organizing and syncing an iPod Classic (6th gen), with Claude
or Codex as a helper. They can explore the library and propose changes. Only you can approve
them, in Redock.

![Cover Flow in Redock](screenshots/cover-flow.png)

**Status:** early development. It can edit tags and sync music once you approve a change, and undo
it. Most of it is proven on simulated iPods, and it has refilled one real iPod, so back yours up
before you rely on it.

| | |
| --- | --- |
| ![Songs with waveforms](screenshots/library-songs.png) | ![Albums](screenshots/library-albums.png) |
| ![What a sync would do, and whether it fits](screenshots/sync-preview.png) | ![A sync in progress](screenshots/syncing.png) |
| ![Duplicates, each marked to keep or remove](screenshots/duplicates.png) | ![The history of changes](screenshots/changes.png) |
| ![The iPod at a glance](screenshots/ipod.png) | ![Analytics](screenshots/analytics.png) |
| ![Artists, in the light theme](screenshots/library-artists-light.png) | ![The log](screenshots/logs.png) |
| ![The equalizer](screenshots/equalizer.png) | ![Videos, ready to convert for the iPod](screenshots/videos.png) |

The music in these pictures is made up.

- **[redock.sush.dev](https://redock.sush.dev),** with downloads and a guide
- [Install and set up Redock](docs/setup.md)
- [Try Redock on a Mac](docs/mac-test.md), for testers
- [Use Redock with Claude or Codex](docs/mcp.md), in T3 Code, Claude Code or Codex
- [Plans](plans/README.md)
- [Rules for contributors and agents](CLAUDE.md)

## Set up for development

Windows 11, with uv, Node 24, pnpm, Rust (MSVC), FFmpeg and Chromaprint's `fpcalc`.

```powershell
git clone --recurse-submodules https://github.com/sushilburagute/Redock
cd Redock
powershell -File scripts/check-setup.ps1
uv sync --project service
pnpm install
$env:REDOCK_SAMPLE = 1500   # made-up music and a made-up iPod; leave it out for your own
pnpm --filter @redock/desktop tauri dev
```

To build the installer, see [docs/releasing.md](docs/releasing.md).

## License

GPL-3.0-or-later. Redock includes the iPod engine from
[iOpenPod](https://github.com/TheRealSavi/iOpenPod) by John Gibbons, under the same license.
Redock isn't affiliated with Apple, Spotify or iOpenPod.
