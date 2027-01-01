# Phase 2: Safe changes and music sync

**Goal:** approve a batch once, have it reach both the SSD and iPod, and be able to undo it.

**You'll be able to:** ask Claude to fix tags, review the changes, approve them, sync music and undo a batch.

Music sync moved here from phase 4, so edits and new songs can reach the iPod early.

## Status (January 1, 2027)

Lanes A to E and G are built, and proven on simulated iPods with a power cut at every step. **Lane F is partly done on the real iPod:** one album was added and plays, one title and cover were changed and undone, and the iPod was refilled. Still to do, now in [phase-6-backlog.md](phase-6-backlog.md): removing a song, tags on five songs with undo, and a real backup.

**iTunes erased the iPod during this test.** It opened by itself when the iPod was connected and synced over Redock's first change, and applying a changed setting in it then emptied the iPod. All the music and videos were still on the SSD. Redock now warns about this.

Changed while building:

- `edit_tags` and `set_artwork` are one item kind, `edit_song`, so each file is rewritten once.
- Waiting iPod updates are continued one at a time.
- A sync starts unticked for songs where the library is missing a tag that the iPod has.
- Undoing can't restore the iPod's hidden sort names, or a removed song's internal ID.

## Lanes

| Lane | Owns | Builds |
| --- | --- | --- |
| **A Batches and undo** | `batches/` | States, checks, apply, undo |
| **B Tag writer** | `library/tags/` | Safe MP3 and M4A edits |
| **C iPod changes** | `engine/` | Edit, add, remove, recover, eject |
| **D Review screens** | `features/batches/`, `features/sync/` | Review, approve, progress, history |
| **E Backup** | `backups/` | Manual backup and restore |
| **G MCP proposals** | `mcp/` | The phase 2 tools in [02-architecture.md](02-architecture.md) |
| **F Real iPod test** | Lead | Checklist with the owner |

### A. Batches and undo

- Follow the batch and undo rules in [02-architecture.md](02-architecture.md).
- Survive a crash at any step: on restart, work out what finished from the files themselves.
- Warn when two open batches touch the same song.
- **Done when:** tests stop the service at every step, and no song ends up half-changed or without an undo record.

### B. Tag writer

- Edit title, artist, album, album artist, genre, year, track, disc, compilation and artwork.
- Keep unknown tags, the ID3 version, lyrics and ratings.
- **Done when:** audio hashes never change, and undo restores every test file byte for byte, including files with older ID3v1 or APE tags.

### C. iPod changes

- Follow the two write paths and the engine traps in [03-iopenpod-reuse.md](03-iopenpod-reuse.md).
- Turn Redock's own comparison into batch items, grouped as **add**, **update**, **remove** and **needs your choice**.
- Offer "review and send to iPod" for songs edited outside Redock.
- Removals start unticked. Songs only on the iPod offer "copy to library" or "leave alone".
- Before removing an iPod-only song, always copy it to the SSD, check the copy, and save its plays, rating and playlist positions. If any of that fails, keep the song on the iPod.
- Combine waiting updates into the next iPod change.
- Support cancel, and recovery after unplugging.
- A batch touches only its own songs. Check this before every write.
- **Done when:** every simulated failure ends with the old or new library, and a second comparison finds nothing to do.

### D. Review screens

- Before and after values side by side, tick boxes, select all, filters and artwork comparison.
- Show who proposed the batch, how many songs change, and how much will be copied.
- One approve button. Extra confirmation only for removals.
- Batch history with undo, and a clear "waiting for iPod" state.
- **Done when:** a 500-item batch can be reviewed comfortably.

### E. Backup

- Back up to a chosen folder and restore, always started by you.
- Check free space first. Refuse a folder on the iPod.
- **Done when:** backup and restore work on a simulated iPod.

## Real iPod test

Each step needs the owner's approval:

1. Add one test song, eject, and play it on the iPod.
2. Edit that song's title and artwork. Check both copies.
3. Undo the edit. Check both copies.
4. Remove the test song.
5. Fix tags on five real songs, then undo.
6. Add one real album.

## Exit check

- [ ] All six steps passed on the iPod itself
- [ ] A new comparison shows nothing to do
- [ ] iTunes stays closed when the iPod is connected, and isn't used to sync this iPod again
- [ ] Existing songs, plays and ratings are intact
- [ ] Owner has added any videos wanted before phase 4, then stopped syncing with iTunes
