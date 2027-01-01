# Plan review

Reviewed by a Sonnet 5.6 subagent on January 1, 2027. The lead checked the findings marked **confirmed** in iOpenPod's v2.1.4 source.

| Finding | Status | Change made |
| --- | --- | --- |
| Sync ignores tag changes on songs iTunes added | Confirmed | Edits now use the engine's library edit path (D5), with a new phase 0 test |
| Choosing part of a sync marks unselected songs for removal | Confirmed | Function banned; removals checked before every write |
| Sync copies more tag fields than you approved | Confirmed | Same D5 change |
| Removed songs are deleted permanently | Confirmed | Undo copy and song history saved first |
| Scanning the library folder includes inbox and trash | Reviewer checked | Exact file lists only |
| Recent plays aren't merged by an ordinary write | Partly confirmed | Merge first, with a new test |
| Undo and crash states were incomplete | Judgment | New states, step tracking, no automatic resume |
| Nobody owned Claude's propose tools | Confirmed in plans | Tools assigned by phase; new lane 2G |
| iTunes syncing after phase 2 could undo changes | Judgment | iTunes stops at the end of phase 2 |
| Claude can bypass approval through the shell | Judgment | Separate T3 Code project for music |
| Overlapping folders and missing owners | Confirmed in plans | Folders separated |
| Images and live updates can't send tokens | Judgment | Signed links or `fetch` |
| Soundtracks can split into several albums | 11 album titles have more than one album artist | New rule and report |

**Still unproven:** how the iPod itself handles a changed database and recent plays, exFAT file swaps, video playback, and Spotify connector limits. Phases 0 to 4 test these.
