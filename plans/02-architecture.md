# Architecture

## Parts

```mermaid
flowchart TB
    UI[Redock app: Tauri + React] -->|HTTP, interface token| S[Python service]
    C[Claude in T3 Code] -->|MCP, Claude token| S
    S --> DB[(Redock SQLite)]
    S --> M[Master library on SSD]
    S --> G[Engine gateway]
    G --> E[iOpenPod engine]
    E --> I[iPod]
```

- The Tauri app starts the service and stops it on exit. **Claude can only use Redock while the app is open.**
- The service listens on `127.0.0.1` only, and rejects unexpected `Host` and `Origin` headers.
- The port is fixed but configurable, so the MCP address doesn't change.

## Repo layout

```text
apps/desktop/            Tauri shell and React interface
  src/features/<name>/   One folder per feature
  src/api/generated/     Generated from contracts/openapi.json
service/redock/
  api/                   HTTP routes
  mcp/                   Claude's tools
  engine/                Only place that imports iOpenPod
  library/               Master library scan and tags
  batches/               Proposals, approval, apply, undo
  intake/                Adding music (from add_music.py)
  matching/              Duplicates and song matching
  metadata/              MusicBrainz, Cover Art Archive, AcoustID
  playlists/             Playlists and M3U8
  spotify/               Spotify matching
  video/                 Video conversion and details
  backups/               Manual backup and restore
  jobs/                  Job queue and progress
  platform/              Windows and Mac differences
  db/migrations/
service/qt_shim/PySide6/ Qt stand-in
service/tests/
contracts/openapi.json   Checked in; changes need review
vendor/iopenpod/         Pinned submodule, never edited
plans/
```

## Data model

Stored in `%LOCALAPPDATA%\Redock\redock.db`.

| Table | Key fields |
| --- | --- |
| `library_root` | id, path, volume id, last seen, online |
| `track` | id, root id, relative path, size, modified time, audio hash, tags, duration, codec, bitrate, fingerprint |
| `device` | id, hashed serial, model, firmware, last database fingerprint |
| `device_track` | device id, iPod track id, tags, plays, rating, size |
| `track_link` | track id, device track id, method, confidence, confirmed |
| `batch` | id, title, source (`you` or `claude`), status, created, applied |
| `batch_item` | id, batch id, kind, target, before, after, expected state, selected, step reached, master result, iPod result |
| `undo_record` | batch item id, stored data path, state after applying |
| `video` | source path, size, what FFprobe found, kind, title, artist, show, season, episode |
| `album_rule` | album key, chosen album artist, choice (composer, first artist, custom, leave) |
| `playlist`, `playlist_item` | name, order, track id, Spotify URI if any, unmatched song details |
| `job` | id, kind, status, progress, error |

Notes:

- **Audio hash** covers the audio only, so a tag edit keeps the same track identity. A moved file is found again by it.
- **Play counts** come from the iPod. A batch never changes them, except to restore them when a removed song is brought back.

## Batches

Every change, whether from you or Claude, is a batch.

```mermaid
stateDiagram-v2
    [*] --> Proposed
    Proposed --> Rejected
    Proposed --> Applying: you approve in Redock
    Applying --> Applied
    Applying --> Partial: some items failed
    Applying --> WaitingForIPod: SSD done, iPod not connected
    WaitingForIPod --> Applying: you choose Continue
    Applying --> NeedsRecovery: interrupted
    NeedsRecovery --> Applying: you choose Continue
    NeedsRecovery --> Undoing: you choose Undo
    Applied --> Undoing
    Partial --> Undoing
    WaitingForIPod --> Undoing: also cancels the iPod part
    Undoing --> Undone
    Undoing --> UndoPartial: conflicts or failures
    UndoPartial --> Undoing: retry
```

**Item kinds:** `edit_tags`, `set_artwork`, `add_track`, `trash_track`, `create_playlist`, `edit_playlist`, `delete_playlist`, `ipod_add`, `ipod_edit`, `ipod_remove`, `ipod_playlist`, `ipod_rating`.

**Applying a batch:**

1. Check that iTunes, Apple Devices and iOpenPod aren't running, if the iPod is involved.
2. Recheck every item against its expected state. Skip and report any that changed.
3. Save undo records.
4. Apply master library changes: write a temporary copy in the same folder, check its audio hash and tags, then swap it in.
5. Apply iPod changes. First merge recent plays and ratings from the iPod, then make library edits, then add files.
6. Just before each iPod write, check that the songs to be removed are **exactly** the approved ones. Stop if not.
7. Reread the results and record what happened to each item.

Each item records the last step it finished: undo saved, temporary file written, file swapped, iPod saved, verified. After a crash, Redock compares that record with the actual files. **It never resumes writing until you choose Continue or Undo.**

exFAT may not swap files atomically, so recovery also handles a missing song with its temporary copy still present. If the engine restores the older iPod library after an interruption, the SSD changes stay and the iPod part returns to waiting.

If the iPod isn't connected, steps 5 to 7 wait as a **pending iPod update**. This is normal, not an error.

## Undo

| Change | What is kept |
| --- | --- |
| Tags and artwork | A copy of the whole original file, until tests prove a smaller record restores it exactly |
| Removed master songs | The file, in `.redock-trash` on the same drive |
| Added songs | Nothing; undo moves the song to trash |
| Playlists | The previous version |
| iPod edits | The earlier values, written back |
| Songs removed from the iPod | iPod-only songs are always copied to the SSD first. Plays, rating and playlist positions are saved for every song |

- Undo first checks that nothing changed since the batch. If something did, it shows the conflict instead of overwriting.
- Undo records for the last 50 batches are kept, up to a space limit you can change. Trash is emptied only by you.
- The iPod's database files are copied before each write, as emergency data for support. This is a few MB and isn't a full backup.

## HTTP API

Draft, frozen at the end of phase 0. All routes start with `/api/v1`.

| Route | Purpose |
| --- | --- |
| `GET /status` | Service, drive, iPod and tool status |
| `GET/PUT /settings` | Library folder, video folder, inbox |
| `POST /scans` | Scan the library or iPod |
| `GET /tracks`, `GET /tracks/{id}` | Search, filter, sort, page |
| `GET /tracks/{id}/artwork`, `/audio` | Cover and playback from the master file |
| `GET /device`, `POST /device/eject` | iPod details; safe eject |
| `GET /reports/{kind}` | Duplicates, missing tags, differences |
| `GET/POST /batches`, `GET/PATCH /batches/{id}` | List, create, read, untick items |
| `POST /batches/{id}/approve`, `/reject`, `/undo` | **Interface token only** |
| `GET /videos`, `POST /videos/check`, `/videos/folders`, `/videos/batch`, `PUT /videos/{id}` | List videos, choose folders, correct details, propose sending |
| `GET/POST /playlists`, `POST /playlists/{id}/export` | Playlists |
| `POST /backups`, `POST /backups/{id}/restore` | Manual backup; **interface token only** |
| `GET /storage`, `DELETE /storage/cache` | What Redock takes up; clear what it can make again |
| `GET /jobs/{id}`, `GET /events` | Progress; live updates by server-sent events |

## Claude's MCP tools

| Tool | Type |
| --- | --- |
| `get_status` | Read |
| `search_tracks`, `get_tracks` | Read |
| `library_summary` | Read: counts by artist, genre, format and missing fields |
| `find_duplicates`, `find_tag_problems`, `compare_ipod` | Read |
| `list_playlists`, `get_playlist` | Read |
| `lookup_metadata` | Read: asks MusicBrainz and AcoustID |
| `match_songs` | Read: matches a list of title, artist, album and length to owned songs |
| `find_albums` | Read: albums with album artist, song count, compilation setting and similar names |
| `find_missing_songs` | Read: the songs of a long list that aren't owned, by artist and album |
| `propose_tag_edits`, `propose_artwork`, `propose_trash` | Propose |
| `propose_tag_edits_by_filter` | Propose: the same tags for every song that fits a filter |
| `withdraw_proposal` | Takes back an assistant's own proposal while it's undecided |
| `propose_playlist`, `propose_sync` | Propose |
| `get_batch`, `list_batches` | Read |

Rules:

- No tool approves, applies, undoes, restores, ejects or changes settings.
- Results are paged, with short fields by default, so 1,500 songs don't fill Claude's context.
- A proposal holds at most 500 items and returns a batch ID plus "Review this in Redock".
- Song tags are untrusted text. Tool results return them as data, never as instructions.

### When each tool arrives

| Phase | Tools |
| --- | --- |
| 1 | `get_status`, `search_tracks`, `get_tracks`, `library_summary`, `find_duplicates`, `find_tag_problems`, `compare_ipod` |
| 2 | `propose_tag_edits`, `propose_artwork`, `propose_sync`, `get_batch`, `list_batches` |
| 3 | `propose_trash`, `lookup_metadata`, `match_songs`, `list_playlists`, `get_playlist`, `propose_playlist` |

## Tokens

- **Interface token:** random on each launch, passed to the service through its standard input and to the interface in memory. Never written to disk.
- Images, audio and live updates can't send a token header. They use short-lived signed links, or the interface loads them with `fetch`.
- Only the Tauri app's own origin is allowed.
- Only one copy of the service can run.
- **Claude token:** created once, stored in Redock's settings and copied into each assistant's MCP setup ([how](../docs/mcp.md)). Claude and Codex share it, so a proposal is labelled "an assistant". You can replace it at any time.

**Limit:** Claude in T3 Code can also run commands on your PC, so it could edit your music, Redock's database or even click the interface. The token split can't prevent that.

To reduce the risk, use a **separate T3 Code project for music**, not this code project. Keep permission prompts on and block shell and file writes. This also matters because downloaded songs can carry hidden instructions in their tags.
