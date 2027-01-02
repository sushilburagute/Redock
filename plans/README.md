# Redock plans

Start with [Plan.md](Plan.md). The other files hold the detail needed to build it.

| File | What it covers |
| --- | --- |
| [Plan.md](Plan.md) | Goals, scope, safety rules and phase summary |
| [01-tech-stack.md](01-tech-stack.md) | Tools, versions, decisions and why |
| [02-architecture.md](02-architecture.md) | Repo layout, data model, API, MCP tools, approvals and undo |
| [03-iopenpod-reuse.md](03-iopenpod-reuse.md) | What we borrow from iOpenPod, how, and what was tested |
| [04-parallel-work.md](04-parallel-work.md) | Rules for subagents, file ownership and the brief template |
| [05-testing-and-risks.md](05-testing-and-risks.md) | Test layers, real iPod checklist and risk register |
| [review-notes.md](review-notes.md) | Review findings and what changed |
| [phase-0-foundation.md](phase-0-foundation.md) | Finish the engine test, set up the repo, freeze contracts |
| [phase-1-read-only.md](phase-1-read-only.md) | Library view, Claude connection, duplicate report |
| [phase-2-safe-changes.md](phase-2-safe-changes.md) | Approvals, undo, tag edits and music sync |
| [phase-3-organizing.md](phase-3-organizing.md) | Adding music, duplicates, metadata, playlists, Spotify |
| [phase-4-video.md](phase-4-video.md) | Video, eject, recovery, replacing iTunes |
| [phase-5-mac-release.md](phase-5-mac-release.md) | Mac support, installers, public release |
| [phase-6-backlog.md](phase-6-backlog.md) | Everything postponed so far, and when it has to be done |
| [phase-7-states-and-motion.md](phase-7-states-and-motion.md) | Starting, loading, empty and error states, and how things move |
| [phase-8-website.md](phase-8-website.md) | The public website, its guide and downloads |

## Order of work

```mermaid
flowchart LR
    P0[0 Foundation] --> P1[1 Read-only]
    P1 --> P2[2 Safe changes and music sync]
    P2 --> P3[3 Organizing]
    P2 --> P4[4 Video]
    P3 --> B[6 Backlog, parts A and B]
    P4 --> T[4 Two-week trial]
    B --> T
    T --> P5[5 Mac and release]
    C[6 Backlog, part C] --> P5
```

Phases 3 and 4 can run at the same time. Inside each phase, work is split into lanes that different agents can take.
