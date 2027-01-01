# Phase 0: Foundation

**Goal:** prove the remaining engine risks, set up the repo and freeze the contracts everyone builds against.

**Already done:** the engine loads without Qt, its tests pass, and the real iPod is recognized and loads read-only. See [03-iopenpod-reuse.md](03-iopenpod-reuse.md).

## Results so far (January 1, 2027)

**Decision: go.** Checked with throwaway scripts, on the real iPod read-only and on a simulated iPod made from a copy of its database with placeholder song files:

| Task | Result |
| --- | --- |
| A2b Edit | Passed: one title changed. All other songs, plays and ratings stayed the same |
| A2b Remove | Passed: one song and its file were removed, and nothing else changed |
| A2c Recent plays | Passed: 3 plays and a 4-star rating reached the right songs and survived an edit |
| A3 Signing | Passed: the real database's signature is valid, and so were the signatures after edits |
| A4 Linking | Passed: 1,533 of 1,534 link by title, artist and length |

Still open: changing artwork (A2b), real media files and video (A2), the packaged Qt stand-in (A1) and `FakeGateway` (A5). These checks must become permanent tests in the repo.

## Lane A: Engine proof

Owns `service/redock/engine/`, `service/qt_shim/` and `service/tests/engine/`.

| # | Task | Done when |
| --- | --- | --- |
| A1 | Turn the temporary Qt stand-in into a tested package | Every gateway module loads with no Qt installed |
| A2 | Simulated iPod test with real media tools | An MP3, an M4A and a short video are added, read back, edited and removed |
| A2b | Simulated iPod filled **without** sync history, as iTunes leaves it | One song's title and artwork change; every other song, play count and rating stays the same. One song is removed and nothing else is |
| A2c | Recent plays test | Plays and ratings in a `Play Counts` file survive an edit |
| A3 | Check signing on the real iPod, read-only | Recalculating the signature of the **current** database gives the signature already stored in it |
| A4 | Link real iPod songs to the SSD, read-only | At least 99% link by title, artist and length; the rest are listed |
| A5 | Write `FakeGateway` and save sample results | Other lanes can run without an iPod |

**Go or no-go after A2b, A3 and A4:**

- **Signing doesn't match:** no iPod writes until it's solved.
- **A2b fails:** try seeding the engine's sync history instead, which needs the owner's approval because it writes to the iPod.
- **Linking below 99%:** compare the remaining songs by audio.

## Lane B: Repo setup

Owns repo root files, `apps/desktop/` and CI.

| # | Task | Done when |
| --- | --- | --- |
| B1 | Install the tools listed in [01-tech-stack.md](01-tech-stack.md), after the owner approves. uv and Chromaprint come first, because lane A needs them | A setup script reports every tool as ready |
| B2 | Create the folder layout, lockfiles and submodule | `uv sync` and `pnpm install` work from a clean clone |
| B3 | Tauri window that starts and stops the Python service | The window shows service status; closing it leaves no process behind |
| B4 | Checks on GitHub for Python and TypeScript | A pull request runs lint, types and tests on Windows |
| B5 | `CLAUDE.md` with the rules from [04-parallel-work.md](04-parallel-work.md) | Agents know which folders are off limits |

## Lane C: Contracts

Done by the lead, once A1 and B2 are in.

| # | Task | Done when |
| --- | --- | --- |
| C1 | `openapi.json` for the API in [02-architecture.md](02-architecture.md) | TypeScript types generate; a mock server runs |
| C2 | First database migration | Tables are created and a test database is filled |
| C3 | Gateway types and batch item formats, covering tags, artwork, ratings, playlists, removals and video details | Both fakes and real code pass the same tests |
| C4 | Generated test music | Songs with missing tags, duplicates, Hindi text and artwork |
| C5 | Simple wireframes for library, review and status screens | Owner has approved them |

## Exit check

- [ ] A2b, A3 and A4 have a go decision
- [ ] Contracts are merged
- [ ] The app opens and talks to the service
- [ ] Nothing was written to the iPod or music library
