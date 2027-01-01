# Redock: overall plan

Redock is an open-source desktop app for organizing and syncing an **iPod Classic 6th gen**, with Claude as a built-in helper. Claude connects to it locally, explores the library and proposes changes; you approve them in Redock.

It should fully replace iOpenPod and iTunes **for the owner's use cases**, not match every iOpenPod feature. It is built for one person on Windows first. Mac support and polished installers come last.

Detailed plans are listed in [README.md](README.md).

## 1. Decisions

| Area | Decision |
| --- | --- |
| Platforms | Windows 11 first; macOS 12.3 or later (Apple Silicon and Intel) in the last phase |
| Device | iPod Classic 6th gen, modded with a 128 GB SD card, FAT32; other models aren't a goal |
| Master library | A folder you choose, currently `E:\Data\[Media] - Music` on an external SSD; the iPod is a copy |
| Playlists | Managed in Redock, with M3U export |
| Spotify | Spotify to iPod first; iPod to Spotify later |
| Interface | Tauri, React, TypeScript |
| Engine | iOpenPod's iPod and sync engines, pinned to one version |
| Local service | Python 3.12, with SQLite for Redock's own data |
| Media tools | FFmpeg for conversion, Chromaprint for audio matching |
| Audio | FLAC becomes 320 kbps MP3 when added to the library, as in `add_music.py`; the original is set aside, and MP3 and M4A copy to the iPod as they are |
| License | GPL-3.0-or-later |
| Tag edits | Change the master file, then the matching iPod song |
| Backups | Started by you; no automatic backup before each write |
| Undo | A small record of what each batch changed, kept automatically |
| Claude's access | Can read and propose; only you can approve, in Redock |
| Assistants | Claude and Codex, in T3 Code, Claude Code or Codex ([setup](../docs/mcp.md)). Claude in the browser can't reach a service on this computer, so it's not in version 1 |

**Must-have use cases:**

1. Add albums
2. Make playlists
3. Put videos on the iPod and watch them
4. Remove duplicates
5. Clean up formatting: consistent titles, artists, albums and artwork
6. Sync Spotify playlists to the iPod, using songs you own

## 2. Architecture

`Redock app` and `Claude via MCP` → `local Python service` → `iOpenPod engines` → `iPod`

Only the Python service touches the iPod or edits media files. It accepts connections only from the same computer and requires a private token.

Keep Windows-specific code (drive detection, eject, paths) separate so Mac can be added without a rewrite.

**Privacy:** the connection is local, but library details Claude reads are sent to Anthropic. Metadata lookups contact MusicBrainz, Cover Art Archive and AcoustID.

## 3. Master library

- Any folder can be chosen, on any drive, and changed later in settings.
- Files are stored by their path inside that folder, so a new drive letter doesn't break the library.
- If the drive is unplugged, Redock shows the library as offline. It never treats those songs as deleted.
- Songs found only on the iPod are flagged, with an offer to copy them to the master library.
- The `new downloads` folder is an inbox, not part of the library. Lyrics and cover files stay with their songs.
- File edits are written to a temporary copy, checked, then swapped in.

**Adding music** follows the existing `add_music.py`, with its preview becoming an approval batch:

- Check each new song for damage, missing tags and matching audio already in the library.
- Hold duplicates and problem files for review; never delete or overwrite them.
- Keep tags and covers when converting, and check the length afterwards.
- Clean up artist separators, reuse the artist's usual genre, and file loose songs under `Artist - Album`.

Redock reuses this logic instead of rewriting it. The older `flac2mp3.py` (variable bitrate, no duplicate check) is not used.

## 4. Approval workflow

1. Claude, or you, creates a named batch, such as "Fix 43 album artists".
2. Redock shows the before and after values for each item.
3. You untick anything you don't want, then approve once.
4. Redock saves the undo record, applies the batch and verifies the result.
5. You can undo the whole batch later.

If files changed after the batch was proposed, those items are skipped and need a new review. Deleted master files go to a Redock trash folder that you empty yourself.

## 5. Scope

**Version 1**

| Feature | What it does |
| --- | --- |
| Library and export | Browse the iPod and master library, see play counts, copy music off the iPod |
| Local MCP | Let Claude search, analyze and propose batches |
| Approvals and undo | The workflow in section 4 |
| Organizing | Edit tags, artwork and playlists |
| Duplicate search | Compare tags, length and audio; you choose what to keep |
| Missing metadata | Suggest tags and covers from MusicBrainz, Cover Art Archive and AcoustID |
| Spotify | Through Claude's Spotify connector: turn Spotify playlists into iPod playlists from songs you own, and list the missing songs |
| Adding music | Process the inbox as described in section 3 |
| Music sync | Preview changes, then sync |
| Video sync | Convert to H.264/AAC, up to 640×480 and 30 fps, without upscaling or changing the original |
| Manual backup | Back up the iPod to a folder you choose, and restore it |

**Later:** iPod to Spotify playlists, built-in Spotify connection, podcasts, photos, Last.fm, auto-sync and offline AI.

**Not planned:** other iPods, firmware mods, games, DRM removal and Spotify downloads.

## 6. Safety rules

1. Preview every change, and write nothing without your approval.
2. Save an undo record before writing, including the iPod's databases and original tags, then verify the result.
3. Ask you when a match between the iPod and master library is uncertain.
4. If only one copy updates, report it and offer a retry or undo.
5. Never treat a song missing from the master library as a deletion.
6. Don't write while iTunes or iOpenPod is running, and stop if the iPod's database changed since Redock read it.

## 7. Build phases

Until phase 2 is done, iTunes handles syncing. After that, **iTunes shouldn't sync this iPod again**, because it could undo or erase Redock's changes. Never run two iPod apps at the same time, and keep iTunes' automatic opening and syncing off.

| Phase | Build | Done when |
| --- | --- | --- |
| **[0. Foundation](phase-0-foundation.md)** | Finish the engine test, set up the repo, freeze contracts | Signing and song pairing are proven without writing to the real iPod |
| **[1. Read-only](phase-1-read-only.md)** | Library and iPod view, MCP, duplicate report | Claude can answer questions about the real library, and nothing was written |
| **[2. Safe changes](phase-2-safe-changes.md)** | Approvals, undo, tag edits, music sync, safe eject, manual backup | A test song, five real tag edits and one album work on the iPod, including undo |
| **[3. Organizing](phase-3-organizing.md)** | Adding music, duplicates, formatting, playlists, Spotify to iPod | Each works as an approved batch on the real library |
| **[4. Video](phase-4-video.md)** | Video, recovery, two-week trial | iTunes and iOpenPod are no longer needed |
| **[5. Mac and release](phase-5-mac-release.md)** | Mac support, installers, docs, GitHub release | The real iPod works on a Mac, and clean installs work on both systems |
| **[6. Backlog](phase-6-backlog.md)** | Everything postponed from earlier phases | The real iPod and library tests are done, and each leftover is finished or dropped |

Phase 6 was added last but doesn't come last: its real iPod and library tests come before the two-week trial in phase 4.

Music sync moved from phase 4 to phase 2, so edits and new songs can reach the iPod early.

## 8. Current state (checked January 1, 2027)

**Since this was written:** iTunes emptied the iPod that afternoon. It now holds one album, added by Redock. Everything that was on it is still on the SSD, and the library has grown to 1,911 songs. Refilling the iPod is in [phase-6-backlog.md](phase-6-backlog.md).

Before that:

- **iPod:** FAT32, 116.3 GB with 100.6 GB free. It holds 1,523 MP3, 10 M4A, 4 MP4 and 1 WAV files.
- **SSD:** exFAT. The master library holds 1,524 MP3 and 10 M4A songs, all with a genre. 395 of them sit loose in its `Music` subfolder.
- **iTunes** is installed and was running with the iPod connected; the iPod's database was updated just after it started.
- **Model:** MB147, 6th gen, firmware 1.1.2. iOpenPod's engine recognizes it even though its `SysInfo` file is empty.
- **Match:** 1,533 of the iPod's 1,534 audio files match the library by title, artist and length. The other is an untagged WAV.

## 9. Latest decisions

- **iTunes:** it stops syncing this iPod once phase 2 is done. Until phase 4, no new videos can be added, so add any you want before phase 2 ends.
- **Soundtrack album artist:** Redock asks for each album, offering the composer or the first artist.
- **iPod-only songs:** always copied to the SSD before they're removed. If the copy fails, the song isn't removed.
- **Several artists:** when a new MP3 lists several, Redock keeps them all. `add_music.py` kept only the first.
- **Installs:** complete. Versions are in [01-tech-stack.md](01-tech-stack.md).
- **Engine:** the go/no-go checks passed. Results are in [phase-0-foundation.md](phase-0-foundation.md).
