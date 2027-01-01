# Testing and risks

## Test layers

| Layer | Covers | Runs |
| --- | --- | --- |
| Unit | Matching, tags, batch rules | Every change |
| Engine | Load test and iOpenPod's relevant tests, no Qt | Submodule or stand-in changes |
| Simulated iPod | Add, edit, remove, full disk, unplugging, recovery | Every change to `engine/` or `batches/` |
| API contract | Service matches `openapi.json`; Claude's token can't approve | Every change |
| Interface | Key flows in Playwright against the mock API | Every interface change |
| Copied library | Apply and undo on a copy of about 30 real songs | Before each real iPod test |
| Real iPod | Checklist below | End of phases 0, 1, 2, 3 and 4 |

**Must-have test:** apply a batch, undo it, and confirm that every master file's tags, artwork and audio hash match the originals.

## Real iPod checklist

1. iTunes is closed and doesn't open when the iPod is connected.
2. Redock recognizes MB147 and loads the expected number of songs.
3. Compare first: no unexpected additions, updates or removals.
4. Make the change, one song before many.
5. Eject in Redock, unplug, and check **on the iPod itself**: song count, playback, artwork, playlists.
6. Reconnect and confirm a new comparison shows nothing to do.

## Risks

| # | Risk | Chance | Impact | Response |
| --- | --- | --- | --- | --- |
| R1 | Songs iTunes put on the iPod aren't linked to the SSD, and get added again or can't be edited | Medium | High | Link by title, artist and length (1,533 of 1,534 already match), then audio. Prove editing an iTunes song in phase 0 |
| R2 | The iPod rejects the database Redock writes and shows no music | Low | High | Check the signature against the current database first, then write one test song. Emergency database copy is kept |
| R3 | iTunes opens and syncs over Redock's changes | High | High | Stop iTunes syncing after phase 2. Turn off automatic sync. Block writes while it runs. Detect a changed database |
| R4 | No full backup exists when something goes wrong | Accepted | High | Owner's decision. 1,533 of the iPod's 1,534 audio files match the SSD, but **play counts, ratings and videos may not be there** |
| R5 | The SSD fails, losing the master library and trash together | Low | Very high | Outside Redock's control; the iPod holds most songs, but a second copy of the SSD is advised |
| R6 | A crash or unplug on exFAT damages a file being edited | Low | Medium | Temporary copy, check, then swap. Undo record first |
| R7 | The engine re-converts compatible songs (#351) | Medium | Medium | Comparison must show zero conversions for the MP3 library |
| R8 | A mistake in a partial batch removes unselected songs | Low | Very high | Never use `select_sync_plan`. Check removals exactly match the approved list before every write |
| R9 | MusicBrainz has poor data for Hindi film soundtracks | High | Medium | Show confidence; let Claude suggest from file and album names, clearly labelled |
| R10 | Spotify versions don't match owned ones (remaster, live, film version) | High | Medium | Show uncertain matches and remember your choices |
| R11 | Claude edits files directly and bypasses Redock | Low | High | Project instructions and T3 Code permissions; changed files are detected on the next scan |
| R12 | iOpenPod changes direction or stops | Low | Medium | Pinned copy, one gateway, GPL source |
| R14 | Hidden instructions in downloaded song tags influence Claude | Low | High | Separate T3 Code project without shell or file writes; you review every batch |
| R15 | Recent plays or ratings are lost when Redock writes | Medium | Medium | Merge `Play Counts` first; compare totals before and after |
| R16 | One soundtrack splits into several albums because its songs have different album artists | High | Medium | A "split albums" report that asks you to choose composer or first artist, and remembers it. 11 album titles already have more than one album artist |
| R13 | The modded SD card corrupts data | Low | High | Engine checks each copied file; warn on read errors |
