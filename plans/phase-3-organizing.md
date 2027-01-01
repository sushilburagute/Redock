# Phase 3: Organizing

**Goal:** cover four must-have use cases: adding albums, removing duplicates, cleaning up formatting, and playlists including Spotify.

Every feature creates a batch and uses the approval, undo and sync from phase 2.

## Status (January 1, 2027)

Every lane is built and tested on simulated iPods and made-up music, with a power cut at every step of each new kind of change. Nothing in this phase has been used on the real library, the real iPod or a real Spotify playlist yet.

Changed while building:

- Originals of every added song move to `_Originals`, not only FLACs, so adding can be undone.
- "Replace my copy" is two steps: add the song anyway, then choose which to keep under Duplicates.
- AcoustID now needs a user key as well as an application key.
- Claude can look up songs on MusicBrainz, but album artists for soundtracks stay the owner's choice.

Still open: drag and drop, comparing a playlist that changed on both sides, and recording codes (ISRC) for Spotify matching. These, and the exit check on the real library, are now in [phase-6-backlog.md](phase-6-backlog.md).

## Lanes

| Lane | Owns | Builds |
| --- | --- | --- |
| **A Adding music** | `intake/`, `features/intake/` | Inbox to library |
| **B Duplicates** | `matching/`, `features/duplicates/` | Compare and choose |
| **C Metadata** | `metadata/`, `features/cleanup/` | Cleanup rules, online lookup, artwork |
| **D Playlists** | `playlists/`, `features/playlists/` | Create, edit, sync, export |
| **E Spotify matching** | `spotify/`, `mcp/` | Match and report missing songs |
| **F Integration** | Lead | Real library and iPod checks |

B and C can start right away. E needs D's playlist tables, which the lead adds first.

### A. Adding music

Port `add_music.py`, keeping its behavior:

- Skip files changed in the last 2 minutes.
- Check for damaged audio, missing tags, duplicates and name clashes.
- Convert FLAC to 320 kbps MP3, keep tags and artwork, and check the length.
- Use the artist's usual genre. File loose songs under `Artist - Album`. Move covers and lyrics with their songs.
- Move originals to `_Originals`, and held songs to `_Duplicates` or `_Problems`.

New in Redock: drag and drop, "add anyway", "replace my copy", and syncing to the iPod in the same batch.

- **Done when:** Redock and the script give the same decisions on the same test inbox.

### B. Duplicates

- Show each group with quality, length, album, plays and playlists. Play both copies.
- Suggest which to keep: complete tags, higher quality, then album version. Nothing is preselected for removal.
- Replace removed songs in playlists with the kept copy.
- Keep the higher rating, as its own item in the batch. Show play counts, but don't combine them.
- Remember "not duplicates".
- **Done when:** removing a duplicate keeps playlists working, and undo brings back the file, playlists and iPod copy.

### C. Metadata and formatting

Two sources, always labelled:

1. **Rules**, which work offline: spacing, artist separators, "feat." style, consistent album artist, track numbers, and optional removal of "Remastered" and "Original Motion Picture Soundtrack".
2. **Online matches:** AcoustID by audio, then MusicBrainz and Cover Art Archive.

- Soundtracks and compilations need one album artist for the whole album. The rule in `add_music.py` uses each song's first artist, which can split an album. Redock lists split albums and **asks you for each one**:
  - **Composer**, if the songs name one, or **first artist**, showing the actual names for both.
  - You can also type another name or leave the album as it is.
  - Your choice applies to the whole album and is remembered, including for songs added later.
  - Claude can point out split albums, but never picks for you.
- You choose the formatting style once in settings, with a preview on real songs.
- Obey MusicBrainz's limit of one request a second, save results, and identify Redock without personal details. A full-library lookup takes at least 26 minutes.
- AcoustID needs a free application key. Turn on each online service separately.
- Artwork is resized for storage and the iPod. The original is kept for undo.
- **Done when:** a second run of the rules changes nothing, and low-confidence matches are never preselected.

### D. Playlists

- Create, rename, reorder and delete. Add from search or from Claude.
- Import playlists already on the iPod, and export M3U8 with relative paths.
- If a playlist changed on both sides, show both versions and ask.
- **Done when:** order and repeated songs survive a sync, and the M3U8 opens in another player.

The iPod's library currently shows no playlists. Any On-The-Go playlists made on the iPod appear after recent plays are merged.

### E. Spotify to iPod

1. You ask Claude: "Sync my Gym playlist to my iPod."
2. Claude reads the playlist with its Spotify connector.
3. Claude sends the songs to `match_songs`.
4. Redock sorts them into **matched**, **check this** and **missing**.
5. Claude proposes the playlist. You review and approve it.

- Match on title, artists and length, allowing for remaster, live and "From the film" wording. Use the recording code (ISRC) if it's available.
- Remember confirmed matches, so the next sync asks less.
- On repeat syncs, show songs added, removed and moved. Keep songs you added yourself in Redock.
- Save and export the missing songs list.
- **Done when:** three real playlists match with no wrong song placed in "matched".

- Large playlists are read and matched in pages. Report any songs Claude couldn't read, so a partial playlist is never treated as complete.

**Limits:** it runs when you ask Claude, not automatically. It needs both the Spotify connector and Redock available in T3 Code. Some Spotify-made playlists may not be readable.

## Exit check

- [ ] One album added from the inbox to the iPod
- [ ] One duplicate group cleaned and undone
- [ ] One artist's albums cleaned up
- [ ] One Spotify playlist playing on the iPod
- [ ] `add_music.py` is no longer needed
