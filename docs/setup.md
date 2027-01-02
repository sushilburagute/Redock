# Install and set up Redock

Redock organizes the music on your PC and syncs it to an **iPod Classic 6th gen**. It won't write to any other model.

It's early software. It has been used with one real iPod, so [back yours up](#4-back-up-the-ipod) first.

## What you need

- Windows 11. Or a Mac with Apple silicon and macOS 13.3 or later. The Mac version is new, so follow [its own guide](mac-test.md) to install and test it.
- An iPod Classic 6th gen, formatted for Windows (FAT32).
- Your music in one folder, on any drive.

## 1. Install

1. Download `Redock_…_x64-setup.exe` from [Releases](https://github.com/sushilburagute/Redock/releases), and open it.
2. Windows may say it protected your PC, because the installer isn't signed. Choose **More info**, then **Run anyway**, but only if you downloaded it from the page above.

It installs for you alone, and doesn't ask for an administrator.

Then install two free programs. Paste these into Terminal, and restart Redock:

```powershell
winget install --id Gyan.FFmpeg --exact
winget install --id AcoustID.Chromaprint --exact
```

- **FFmpeg** prepares songs and videos. Redock can't add anything to the iPod without it.
- **Chromaprint** finds copies of the same recording.

**Settings → Helper programs** shows whether Redock found them.

## 2. Turn off iTunes syncing

iTunes can sync over Redock's changes, or empty the iPod, as soon as you connect it. Do this **before** you connect it with Redock:

1. In iTunes, open **Edit → Preferences → Devices**, and tick **Prevent iPods, iPhones, and iPads from syncing automatically**.
2. Connect the iPod, select it in iTunes, and turn off **Open iTunes when this iPod is connected**. Apply it, then close iTunes.
3. In Task Manager, open **Startup apps** and disable **iTunesHelper**. Restart your PC.

If you use the Apple Devices app, turn off automatic syncing there too. Keep both closed while Redock is open.

### On a Mac

Finder syncs iPods, and it can't be closed. Connect the iPod, select it in Finder's sidebar, and turn off **Automatically sync when this iPod is connected** under **General**. Apply it. Keep the Music and TV apps closed while Redock is open.

## 3. Choose your music folder

Redock reads the folder and compares it with the iPod. It changes nothing until you approve it.

## 4. Back up the iPod

Open **iPod → Backups**, choose a folder on a drive with room for everything on the iPod, and choose **Back up now**. Do this before your first sync.

## 5. Sync

1. Open **iPod**, and choose **Review a sync**.
2. Check what it would do. Songs that are only on the iPod aren't ticked, so they stay.
3. Choose **Approve**.
4. When it's done, choose **Eject** at the bottom right. Unplug the iPod once it says **Safe to unplug**.

You can undo it later from **Changes**.

To use Claude or Codex with Redock, see [Use Redock with Claude or Codex](mcp.md).

## If something goes wrong

- **A change stopped partway:** open it. **What to do next** lists the steps.
- **The iPod was unplugged:** connect it again. Redock doesn't go on until you choose **Continue** or **Undo**.
- **You need help:** save a support file from **Settings → Logs**. Read it before you send it, because song names are in it.

## Privacy

- Your library, and everything Redock knows about it, stays on your PC.
- Looking songs up online is off until you turn it on. It then sends song names, lengths or sound fingerprints to MusicBrainz, Cover Art Archive or AcoustID, and never your audio.
- If you connect an assistant, what it reads is sent to the company behind it.
- Once a day, Redock asks GitHub whether there is a newer version. That sends nothing about your music or iPod, and you can turn it off in **Settings → About**.
- Redock collects no statistics and sends no crash reports.

## Limits

- iPod Classic 6th gen only. Redock can show others, but won't write to them.
- Each computer has its own playlists and undo history. The same iPod and music drive should work with both, but a change can only be undone on the computer that made it.
- Version 0.1.0 and every Mac version don't update themselves. Download the new one, and close Redock before you install it.
- Podcasts, photos and smart playlists aren't managed. What's already on the iPod stays.
- Subtitles in videos are left out.

## Remove it

Uninstall Redock in **Windows Settings → Apps**. Your music and iPod stay as they are.

Redock's own data stays too, in `%LOCALAPPDATA%\Redock`, or `~/Library/Application Support/Redock` on a Mac: playlists, history, and the originals kept for undo. Delete that folder only if you no longer want to undo anything. Songs you removed are in `.redock-trash` in your music folder.

## Credits

Redock uses the iPod engine from [iOpenPod](https://github.com/TheRealSavi/iOpenPod) by John Gibbons. Both are free software under GPL-3.0-or-later. The licenses of every part are in the `licenses` folder where Redock is installed.

Redock isn't affiliated with Apple, Spotify or iOpenPod.
