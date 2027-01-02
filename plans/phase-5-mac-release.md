# Phase 5: Mac and public release

**Goal:** run on a Mac, install easily, and be ready for other people.

## Status (January 2, 2027)

**The Windows installer builds**, at about 45 MB. The packaged service passes its own check on made-up music. Nobody has installed it yet, on this PC or a clean one.

- The installer stays out of the owner's data folder, and waits while Redock may be writing to an iPod.
- The app, the service and the licenses name nobody. Rust kept the builder's folder in the app until this was fixed.
- The setup guide, and how to make a release, are in [docs](../docs/setup.md).

**Not started:** lane A (Mac), signing, and updates from inside the app.

**Needs the owner:** whether there is a Mac to test on, whether to pay for signing, and how playlists and undo history move between computers.

## Lanes

### A. Mac

Owns the Mac code in `service/redock/platform/` and the Tauri Mac settings.

- Mac versions of drive detection, app checks, paths and eject.
- Builds for Apple Silicon and Intel, macOS 12.3 or later.
- Ask for removable drive access clearly.
- Handle Music and Finder opening or syncing the iPod.
- The same FAT32 iPod and exFAT SSD must work on both computers without duplicates. Each computer has its own Redock database, so pairing and playlists need an export and import, or a file kept with the library.
- **Done when:** the real iPod checklist passes on a Mac, then again on Windows.

**Decide first:** how playlists, confirmed matches and undo history move between computers.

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
