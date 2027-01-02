# Phase 6: Backlog

**Goal:** finish everything we postponed while building phases 0 to 3, so nothing is forgotten.

It's numbered 6 because it was added last, not because it all comes last. Parts A and B come **before the two-week trial in phase 4**, and part C before the release in phase 5. Part D can happen at any time, or never.

When an item is done, tick it and add the PR. New postponed work goes here, not in the older phase files.

## A. On the real iPod

Done with the owner, one write at a time. Before each one, check that iTunes is closed and stays closed.

Already proven on January 1, 2027: an added album plays, a changed title and cover show up, and undo puts both back.

- [ ] **A1 Back up first.** Make a real backup before the iPod is refilled, then another after. Restoring one is a separate step that the owner approves.
- [ ] **A2 Remove a song,** check the iPod, then undo it.
- [ ] **A3 Edit five songs at once,** check them, then undo.
- [x] **A4 Refill the iPod.** iTunes had emptied it. The owner synced it with Redock on January 1, 2027, and says all the songs are there, play, and have the right tags. ([#20](https://github.com/sushilburagute/Redock/pull/20))
- [ ] **A5 Plays.** Let one song play to the end and check that Redock counts it. No real play has been counted yet.
- [ ] **A6 Old plays.** Bring back the 63 plays from the database copy Redock saved before iTunes emptied the iPod. Redock can't do this yet. That copy is set aside in the `kept` folder of Redock's own data, because Redock only keeps the last 10.
- [ ] **A7 Tidy up.** Remove the `Redock test` song and folder from the library. Redock can do it now: “Remove from library” in the song's menu, then Approve. An emptied folder goes too.
- [ ] **A8 Send videos.** Start with one short clip, then a film and a TV episode. Check that the sound stays in time and that each is in the right menu. The four videos that were lost can come back this way. Their files are on the SSD.
- [ ] **A9 Interrupt a sync on purpose,** with test songs: pull the cable halfway, follow the steps Redock shows, and check the iPod. Then eject, and check that "Safe to unplug" appears only then.

**Done when:** the iPod holds the songs it had before, a new comparison shows nothing unexpected, and the owner has checked it by hand.

## B. On the real library

These features have only been used on made-up music.

- [ ] **B1 Add one album** with the Add music screen, from the downloads folder to the iPod. Undo it once.
- [ ] **B2 Settle duplicates,** starting with the 377 new songs. Many are deluxe editions of albums already there.
- [ ] **B3 Settle the 11 split albums.**
- [ ] **B4 Tidy one artist** by rules, and look up a few songs online.
- [ ] **B5 Copy one Spotify playlist** and play it on the iPod. Then try two more, checking that no wrong song was matched.
- [ ] **B6 Use Claude in T3 Code** with the real library, in a separate project without shell or file access. Ask the five questions from phase 1.
- [ ] **B7 The owner's verdict** on every screen.
- [ ] **B8 Label 40 real pairs** of songs by hand as same, similar or different. None may be wrongly called the same recording.

**Done when:** each works as an approved change, and `add_music.py` is no longer needed.

## C. Missing or unfinished

| # | What | Why it matters | From |
| --- | --- | --- | --- |
| C1 | Recover lost artists in songs `add_music.py` already added | The script kept only the first of several artists in an MP3. Redock now keeps them all, but older songs may have lost some | Phase 3 |
| C2 | Drag and drop onto Add music | Planned, not built | Phase 3 |
| C3 | "Replace my copy" in one step | It takes two now: add the song anyway, then settle it under Duplicates | Phase 3 |
| C4 | Covers and lyrics beside loose songs | They stay in the downloads folder, as they do with the script | Phase 3 |
| C5 | Compare a playlist that changed on both sides | Redock says so and overwrites nothing, but can't show both versions | Phase 3 |
| C6 | Match Spotify songs by recording code (ISRC) | Fewer songs to check by hand | Phase 3 |
| C7 | Look up more than 300 songs at once | A whole library has to be done in parts | Phase 3 |
| C8 | Try AcoustID with real keys | Only tested with saved answers. It needs two free keys | Phase 3 |
| C9 | A contact page for MusicBrainz | They ask apps for one and can block those without. Needs a project page, not personal details | Phase 3 |
| C10 | Import fingerprints from `.music_index.json` | Saves one 90-second listen. Skip it if nobody misses it | Phase 1 |
| C11 | Fewer false "similar" songs | A 53-second Queen clip was called similar to a full song | Phase 1 |
| C12 | One iPod write for several waiting changes | Each is sent separately, and one write can take 10 to 20 seconds on a full iPod | Phase 2 |
| C13 | Choose how much space undo may use | It's fixed at 50 changes or 20 GB | Phase 2 |
| C14 | See and empty Redock's trash and `_Originals` | The owner has to find the folders in Explorer | Phase 2 |
| C15 | Convert WAV files when adding them | The library has one untagged WAV, which can't be matched | Phase 1 |
| C16 | Restore the iPod's hidden sort names on undo | Undo leaves them empty, so the iPod sorts by the visible name | Phase 2 |
| C17 | Test a nearly full iPod, and a very large backup | Neither has been tried. Redock can't read the iPod while a backup runs | Phase 2 |
| C20 | One command for every check | There are no automatic checks, by the owner's choice. The release build runs most of them, but only when someone starts it | Phase 0 |
| C21 | See and reorder the player's queue | Songs can be added to it, but not seen or moved | Redesign |
| C22 | Cover Flow at full speed | Very fast scrolling can drop a few frames | Redesign |
| C23 | Easier to read small text | The faintest text has about 3:1 contrast. 4.5:1 is the usual advice | Redesign |
| C24 | Stop a conversion halfway | Stop, or closing Redock, waits for the songs being converted to finish. Closing it during very long songs can leave the change marked as interrupted | Redesign |
| C26 | Covers for videos | Videos arrive without a picture in the iPod's menus | Phase 4 |
| C27 | Say which assistant suggested a change | Claude and Codex share one key, so Redock can only say "an assistant". Separate keys would also allow removing one | Assistants |
| C28 | Check the support file for anything private | It was only tested with made-up names. Read a real one before sending it to anyone | Phase 4 |
| C30 | Say so when FFmpeg is missing, before a sync is reviewed | Redock can't add anything without it, and only Settings says so up front | Phase 5 |
| C31 | Start each run of the browser tests from fresh data | A run that is cut off leaves the made-up library half changed, and the next run then fails. Until then, delete `redock-e2e` in the temp folder | Phase 5 |
| C32 | Build for Intel Macs | The `cryptography` package no longer comes ready-made for them, so it has to be compiled first | Phase 5 |
| C33 | iPods formatted on a Mac | They use HFS+ instead of FAT32. The engine knows it, but Redock has never been tested with one | Phase 5 |

**Suggested first:** C1, C14 and C12.

**Done:**

| # | What | PR |
| --- | --- | --- |
| C25 | Keep finished video copies when a change stops, so nothing is converted twice | [#24](https://github.com/sushilburagute/Redock/pull/24) |
| C29 | Update Redock from inside the app, on Windows. Macs follow once their test passes | [#34](https://github.com/sushilburagute/Redock/pull/34), [#35](https://github.com/sushilburagute/Redock/pull/35) |
| C18 | Test the packaged service | [#25](https://github.com/sushilburagute/Redock/pull/25) |
| C19 | Take personal paths out of `plans/`. Older commits still have them | [#25](https://github.com/sushilburagute/Redock/pull/25) |

## D. Ideas for later

From [Plan.md](Plan.md) section 5. None is promised.

- iPod to Spotify playlists, and a built-in Spotify connection
- Podcasts, photos and Last.fm
- Syncing by itself when the iPod is connected
- Offline AI

Suggested during the redesign:

- Ctrl+K to jump to any song, album, artist or page
- Smart playlists, such as "not heard in six months"
- Undo from the message that says what just happened
- Dragging songs onto playlists
- A yearly recap, once a few months of plays have been kept

## Exit check

- [ ] Parts A and B are finished with the owner
- [ ] Each item in part C is done, or dropped with a reason
- [ ] The warnings about iTunes have been seen working on the real iPod
