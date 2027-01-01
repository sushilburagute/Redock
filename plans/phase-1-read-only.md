# Phase 1: Read-only library and Claude

**Goal:** see the SSD library and iPod in Redock, and ask Claude about them. Nothing can be changed yet.

**You'll be able to:** browse and search everything, see plays, find duplicates, and ask things like "which albums are missing artwork?" in T3 Code.

## Status (January 1, 2027)

Built. On the real library and iPod, read-only: 1,533 of 1,534 songs link, 11 split albums are listed, and no file on either side changed. Listening to every song took 93 seconds.

Still open: the hand-labelled set of 40 pairs, importing `.music_index.json`, and your verdict on the screens and on Claude's answers. These are now in [phase-6-backlog.md](phase-6-backlog.md).

## Lanes

| Lane | Owns | Builds |
| --- | --- | --- |
| **A Library** | `library/`, `jobs/` | Folder setup, scanning, search, offline handling |
| **B iPod** | `engine/`, `platform/` | Discovery, read-only loading, iTunes check |
| **C Interface** | `apps/desktop/src/features/` | Setup, library, iPod and report screens |
| **D MCP** | `mcp/` | Read tools, token, T3 Code setup |
| **E Matching** | `matching/` | Linking SSD and iPod songs, and duplicate groups |
| **F Integration** | Lead | Real data, speed, fixes |

A to E start together using fakes.

### A. Library

- Choose a folder and store relative paths plus the drive's ID.
- Skip `new downloads`, `.redock-trash` and hidden files. Include MP3, M4A and FLAC; list WAV as unsupported.
- Import fingerprints from `.music_index.json` where size and modified time still match. Never write to that file.
- Rescan only new or changed files.
- Detect files edited, moved or replaced outside Redock, such as in Mp3tag.
- **Done when:** 1,534 generated songs scan correctly, an unchanged second scan reads no audio, and a missing drive shows "offline" without removing songs. The lead repeats this on the real library in lane F.

### B. iPod

- Detect connecting and disconnecting. Load with the read-only settings in [03-iopenpod-reuse.md](03-iopenpod-reuse.md).
- Report when iTunes, Apple Devices or iOpenPod is running.
- **Done when:** tests prove that loading never calls a write, and the database is unchanged after repeated loads.

### C. Interface

- Screens: first-time setup, library by song, album and artist, iPod, duplicates, tag problems, status bar.
- Filters for missing tags, missing artwork, iPod-only and SSD-only.
- Show loading, empty, offline and error states.
- **Done when:** 5,000 test songs scroll smoothly and every main action works by keyboard.

### D. MCP

- The phase 1 tools in [02-architecture.md](02-architecture.md), with paging and short results.
- A "Connect Claude" screen with the address, token and setup steps for T3 Code.
- **Done when:** Claude answers five agreed questions correctly, and its token is refused by every interface-only route that exists so far.

### E. Matching

- Port the audio matcher from `add_music.py`, with the same limits: under 1% different is a duplicate, under 12% is similar.
- Group duplicates as **same recording**, **similar audio** or **same title only**.
- Link videos already on the iPod, so they aren't added twice.
- Keep live, remix, acoustic and remastered versions apart.
- **Done when:** a hand-labelled set of 40 pairs has no false "same recording" results.

A rough title and artist check found **93 possible groups** in the current library. Many will be valid alternate versions.

## Exit check

- [ ] Real library and iPod load correctly
- [ ] Repeated use leaves the iPod database and music files unchanged
- [ ] Owner has used it with Claude and is happy with the screens
