# Working in parallel

## Roles

| Role | Does |
| --- | --- |
| **Lead** (main session) | Freezes contracts, assigns lanes, merges, runs real iPod tests with the owner |
| **Lane agent** | Builds one lane in its own worktree, with tests |
| **Reviewer** | Checks each lane against its "done when" list |

## Rules

1. **Contracts first.** The lead merges API, database and gateway changes before lanes start. Lanes build against fakes until real parts land.
2. **One owner per folder.** An agent edits only the folders in its brief. Anything else is a request to the lead.
3. **Shared files belong to the lead:** `contracts/`, `db/migrations/`, lockfiles, app routes and `plans/`. A lane writes its feature code and the lead connects it to the API.
4. **Nobody edits `vendor/iopenpod`.**
5. **Lane agents never write to the real iPod or `E:\Data\[Media] - Music`.** They use simulated iPods and generated music.
6. **Real iPod work is done one at a time**, by the lead, with the owner's approval for each write.
7. A lane is finished when its tests, type checks and lint pass and the lead has merged it.

## Lane map

| Phase | Can run together | Must wait |
| --- | --- | --- |
| 0 | A Engine proof, B Repo setup | C Contracts needs A's findings and B's repo |
| 1 | A Library, B iPod gateway, C Interface, D MCP, E Matching | F Integration |
| 2 | A Batches and undo, B Tag writer, C iPod changes, D Review screens, E Backup, G MCP proposals | F Real iPod test |
| 3 | A Adding music, B Duplicates, C Metadata, D Playlists, E Spotify matching | F Integration |
| 4 | A Video, B Recovery and status | C Replacement trial |
| 5 | A Mac, B Installers, C Docs | D Release check |

Three or four lanes at once is the practical limit: each needs review, and builds share one PC.

## Fakes

| Real part | Fake | Made in |
| --- | --- | --- |
| iPod | `VirtualStoragePlatform` with a generated library | Phase 0 |
| Engine gateway | `FakeGateway` returning saved data | Phase 0 |
| Service | Mock API from `openapi.json` | Phase 0 |
| Music files | Short generated MP3, M4A and FLAC files | Phase 0 |
| Online metadata | Saved responses | Phase 3 |

## Brief template

```text
Goal:            one sentence
Read first:      plans/Plan.md, plans/02-architecture.md, this phase file
You own:         folders you may edit
Don't touch:     vendor/, contracts/, db/migrations/, other lanes' folders
Build against:   which contract and which fakes
Done when:       copied from the phase file
Never:           write to D: (iPod) or E: (music library)
Report back:     what changed, test results, contract changes needed
```
