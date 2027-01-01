# Phase 4: Video and replacing iTunes

**Goal:** finish the last must-have use case, video, and stop needing iTunes or iOpenPod.

Can run at the same time as phase 3.

## Status (January 2, 2027)

**Lane A is built**, and tested on simulated iPods with made-up videos. No real video has been sent to the real iPod yet, so its "done when" is still open.

Changed while building:

- Every video gets a copy made in Redock's own folder, because that is where the title you chose is written. If the video already fits the iPod, the picture and sound are copied without being converted.
- The engine accepts these copies as they are, and doesn't convert them a second time.
- Frame rates above 30 are halved, so motion stays even.
- Redock guesses the kind, show, season and episode from the file's name and length. You can correct them.
- Assistants can't propose videos. There is no MCP tool for it.

**Lane B is built.** Every failure in its list is tested on simulated iPods, and says what to do next.

- The steps are worked out from how things are now, so each one goes away once it's done.
- An interrupted change is announced on every page, because nothing goes on until the owner decides.
- "Safe to unplug" used to stay true after one eject, even if the iPod was connected again and pulled out. The service now decides, and only says so after an eject that worked.
- Finished video copies are kept when a change stops, so they aren't converted again.
- The support file leaves out serial numbers, keys, and the names of folders and the iPod. Song names stay in the log, and the page says so.

**Next is lane C**, the two-week trial. It needs the owner, and parts A and B of the backlog first.

## Lanes

### A. Video

Owns `service/redock/video/` and `features/video/`.

- Choose one or more video folders. Originals never change. Include the 10 videos in the library's Green Day folder.
- The owner's main video folder is `E:\Data\[Media] - Music Videos`, with 3 videos at the top level. Its `iPod` subfolder holds 14 converted copies, some of which may have no original left there. Show them as ready to sync, and don't convert them again.
- Use `convert-ipod.ps1` in that folder as the starting point. It defaults to 320 pixels wide at 750 kbps, with a 640-pixel option at 1,200 kbps. Offer the same choice: **iPod screen** (320×240, smaller) or **TV quality** (640×480).
- Link the 4 videos already on the iPod instead of adding them again.
- Convert to H.264 Baseline with AAC audio, at most 640×480, 30 fps and 2.5 Mbps. These are the limits the engine reports for this iPod.
- Keep the shape of the picture and never upscale.
- Skip conversion if a file is already compatible.
- Set the type: movie, TV show or music video, with show, season and episode where needed.
- Show the estimated size and progress. Allow cancel.
- Stop early if the result would pass FAT32's 4 GB file limit or the free space.
- Keep converted files only until the sync finishes.
- **Done when:** a movie, a TV episode and a music video play on the iPod with sound in time, and appear in the right menus.

Subtitles and multiple audio tracks: use the default audio track, and warn that subtitles may be dropped. Burned-in subtitles can come later.

### B. Recovery and status

Owns `features/recovery/` and `service/redock/platform/`.

- Clear steps after an unplug, crash, full disk or unreadable song.
- "Safe to unplug" shown only after eject succeeds.
- A support file with logs and versions, without serial numbers or file contents.
- **Done when:** each failure on the simulated iPod gives a clear next step in the interface.

### C. Replacement trial

Done by the lead and owner, after parts A and B of [phase-6-backlog.md](phase-6-backlog.md). Use only Redock for two weeks:

- [ ] Add at least two albums
- [ ] Make a playlist and sync one from Spotify
- [ ] Add and watch a video
- [ ] Remove duplicates and fix tags
- [ ] Interrupt one sync on purpose, using test songs, and recover
- [ ] Never open iTunes or iOpenPod

Problems found here are fixed before phase 5.
