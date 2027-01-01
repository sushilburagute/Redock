# Phase 5: Mac and public release

**Goal:** run on a Mac, install easily, and be ready for other people.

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

- [ ] No personal paths, tokens or serial numbers in the repo or logs
- [ ] License review finished
- [ ] Database upgrades tested from the owner's version
- [ ] Security check of the local service and tokens
- [ ] At least one other person's 6th gen Classic tested
- [ ] GitHub release published with source
