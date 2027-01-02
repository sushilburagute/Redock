# Try Redock on a Mac

For whoever tests the Mac version. GitHub has built it and opened it on a clean Mac, but **nobody has used it yet**. Expect problems, and write down what you see.

You need a Mac with Apple silicon (M1 or later) and macOS 13.3 or later. Intel Macs don't work yet.

## 1. Install it

1. Download the `.dmg` from [Releases](https://github.com/sushilburagute/Redock/releases), open it, and drag Redock to **Applications**.
2. Open Redock. macOS will block it, because it isn't signed. Choose **Done**, not **Move to Trash**.
3. Open **System Settings → Privacy & Security**, scroll down, and choose **Open Anyway**.
4. Install [Homebrew](https://brew.sh), then run `brew install ffmpeg chromaprint` in Terminal, and restart Redock.

If macOS says Redock is damaged and offers no way to open it, note that down. Then run `xattr -dr com.apple.quarantine /Applications/Redock.app`, only for a copy from the page above.

## 2. Without an iPod

- [ ] It opens after you allow it.
- [ ] The red, yellow and green buttons don't cover anything, and the window can be dragged by its top edge.
- [ ] You can choose a folder with a few songs. **Use copies, not your real library.**
- [ ] The songs, covers and waveforms appear, and a song plays.
- [ ] **Settings → Helper programs** finds FFmpeg and Chromaprint.
- [ ] You can edit a song's title, approve it, and undo it.
- [ ] ⌘Q closes Redock. Within 20 seconds, `redock-service` is gone from Activity Monitor.
- [ ] It opens again, and remembers the folder.

## 3. With an iPod

Only an **iPod Classic 6th gen, formatted for Windows (FAT32)**, and only if its owner agrees. An iPod that was set up on a Mac uses another format, which Redock hasn't been tested with.

1. Stop Finder from syncing it, as the [setup guide](setup.md#on-a-mac) says. Quit Music and TV.
2. Connect it. Allow access to the removable volume if macOS asks.
   - [ ] Redock names the right model and lists its songs.
3. Make a backup under **iPod → Backups**. Stop here if it fails.
4. Add **one** copied song, then eject the iPod in Redock.
   - [ ] "Safe to unplug" appears, and the iPod leaves Finder.
   - [ ] The song plays on the iPod, and the others are still there.
5. Connect it again and undo the change.
   - [ ] The song is gone, and nothing else changed.
6. Connect it to the Windows PC it came from.
   - [ ] Redock there shows the same songs, and a new sync lists nothing unexpected.

## Send back

What failed, your macOS version, and a support file from **Settings → Logs**. Read it first, because song names are in it.

## Build it yourself

Only needed to change Redock.

Install [Homebrew](https://brew.sh), then paste this into Terminal:

```shell
xcode-select --install
brew install uv node pnpm rust ffmpeg chromaprint
git clone --recurse-submodules https://github.com/sushilburagute/Redock
cd Redock
bash packaging/mac/build.sh
```

If `xcode-select` opens a window, finish installing before you go on.

The script runs Redock's tests and builds the app, on made-up music only. If it stops, send the last 50 lines.
