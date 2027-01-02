# Phase 5: Mac and public release

**Goal:** run on a Mac, install easily, and be ready for other people.

## Status (January 2, 2027)

**GitHub builds both apps** when the owner starts it, and adds them to the Releases page with their part of the [changelog](../CHANGELOG.md). See [Make a release](../docs/releasing.md). Nothing has been published yet, so the publishing step itself is untried.

**The Mac version runs on a Mac,** but nobody has used it, and it has never seen an iPod.

- On GitHub's clean machines, all tests pass on both systems, and both apps install, open and close. On Windows it also uninstalls, and leaves the owner's data.
- The Mac app was not downloaded there, so how macOS warns about it is untested.
- Stopping a video left FFmpeg working if Chocolatey had installed it. Redock now stops whatever a launcher started.
- Linux showed that songs were listed in no fixed order outside Windows. They're sorted now.
- A plain rename replaces an existing file on a Mac, where Windows refuses. Redock relied on the refusal, so adding a song could have overwritten another. It now refuses everywhere.
- Finder syncs iPods and can't be closed, so Redock can only ask for Music and TV to be closed. The setup guide says how to turn off Finder's syncing.
- It needs macOS 13.3, not 12.3, because the interface's styles need Safari 16.4.
- Intel Macs have to wait ([C32](phase-6-backlog.md)).

**Next:** the owner's friend follows [the Mac test](../docs/mac-test.md).

**Decided by the owner:** no paid signing until after a few releases. Playlists and undo history don't move between computers.

**The Windows installer** is about 45 MB, and works on a clean machine.

- The installer stays out of the owner's data folder, and waits while Redock may be writing to an iPod.
- The app, the service and the licenses name nobody. Rust kept the builder's folder in the app until this was fixed.
- The setup guide, and how to make a release, are in [docs](../docs/setup.md).

**Updates from inside the app:** the app can look for an update, download it and install it, and never interrupts a change to do so. It stays off until `pubkey` in `tauri.conf.json` has the owner's key. **Next:** signed update files and `latest.json` in the release build, without the Mac until its test passes, and an update from an older version tried on clean machines.

## Lanes

### A. Mac

Owns the Mac code in `service/redock/platform/` and the Tauri Mac settings.

- Mac versions of drive detection, app checks, paths and eject.
- Builds for Apple Silicon, macOS 13.3 or later. Intel later.
- Ask for removable drive access clearly.
- Handle Music and Finder opening or syncing the iPod.
- The same FAT32 iPod and exFAT SSD must work on both computers without duplicates. Each computer has its own Redock database, and nothing moves between them.
- **Done when:** the real iPod checklist passes on a Mac, then again on Windows.

### B. Installers

- Windows installer and Mac DMG, with the service included.
- Decide whether to bundle FFmpeg and `fpcalc` or guide the user to install them.
- Code signing: without it, Windows and macOS show warnings. Apple's developer program is a paid yearly subscription.
- App updates that never interrupt a sync.
- Exclude iOpenPod's games, firmware and bootloader files. Include all license notices.
- **Done when:** a clean Windows 11 PC and a clean Mac can install, use and remove Redock.

### C. Docs

- Setup guide, "turn off iTunes sync", Claude setup, recovery, privacy and known limits.
- Credit iOpenPod clearly. Say that Redock isn't affiliated with Apple, Spotify or iOpenPod.
- Supported device: iPod Classic 6th gen. Block writes on other models.

### D. Release check

- [x] No personal paths, tokens or serial numbers in the repo or logs. The plans named the owner's folders until now, and older commits still do
- [ ] License review finished. The build gathers the license of every part, but nobody has read them through
- [x] Database upgrades tested from the owner's version, and every version before it
- [ ] Security check of the local service and tokens
- [ ] At least one other person's 6th gen Classic tested
- [ ] GitHub release published with source
