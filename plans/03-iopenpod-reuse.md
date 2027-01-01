# Reusing iOpenPod

Source: [TheRealSavi/iOpenPod](https://github.com/TheRealSavi/iOpenPod), version **v2.1.4**, commit `e206b80`, GPL-3.0-or-later.

## What was tested

Run on this PC on January 1, 2027, in a temporary environment with Python 3.12 and **no Qt installed**:

| Check | Result |
| --- | --- |
| Load the sync, device, library and backup code with a small Qt stand-in | Works |
| Recognize the real iPod | Exact match: MB147, 6th gen, HASH58 database signing |
| Load the real library in a read-only session | 1,538 items, firmware 1.1.2; `iTunesDB` size and modified time unchanged |
| iOpenPod's own storage, sync, library and backup tests | All runnable tests pass |
| Skipped tests | 3 storage and backup tests need a Windows symlink privilege |

Notes for whoever repeats this:

- `librosa` is only needed for Genius analysis, which is on by default in `SyncOptions`. Four AAC sync tests fail without it unless Genius is turned off, as our gateway does.
- `scipy` is required. Sync loads it partway through, so a missing copy fails late.
- Use the versions in iOpenPod's `uv.lock`.
- Keep temporary test folders short. Deep paths hit Windows' 260-character limit and fail one backup test.

**Not tested yet:** writing to the real iPod, signing its database, editing songs iTunes put there, and real video conversion.

## What we borrow

| Need | iOpenPod module | How we use it |
| --- | --- | --- |
| Find and identify the iPod | `storage.Storage`, `device_registry`, `app/services/device_coordinator.py` | Through our gateway |
| Read the library | `iPodDB.library`, `DeviceCoordinator.select_device` | Read-only options, see below |
| Edit tags, artwork, ratings and playlists; remove songs | `DeviceCoordinator.prepare_library`, `save_library` | Main path for changes to songs already on the iPod |
| Read new files | `app/host_media_library.py` (`HostMediaScanner`) | Given an exact file list, never the library folder |
| Plan and add new files | `app/sync_plan.py` (`prepare_sync_plan`), `app/sync_execution.py` (`SyncExecutor`) | Only approved `ADD` items |
| Convert video | `app/media/transcoding.py` (`MediaTranscoder`) | Phase 4 |
| Recover from interruption | `DeviceCoordinator.recover_failed_sync`, `recover_sync_journal` | Phase 2 |
| Manual backup and restore | `app/backups/` | Phase 2 |
| Export | `app/library_export.py` | Songs and M3U8 |
| Safe eject | `DeviceCoordinator.eject_active_ipod` | Phase 2, for real iPod testing |
| Simulated iPod | `storage/testing.py` (`VirtualStoragePlatform`) | Automated tests |
| Test data | `tests/fixtures`, `build_device` in `test_library_resources.py` | Automated tests |

## What we write ourselves

Approvals and undo, two-way tag edits, MCP tools, library-wide duplicates, metadata suggestions, Spotify matching, adding music and the whole interface. iOpenPod's interface is Qt and isn't reused.

## What we leave out

Podcasts, photos, scrobbling, Genius analysis, games, firmware, alarms, visualizer, app updates and translations.

## Gateway rules

`service/redock/engine/` exposes a small set of plain functions and hides iOpenPod's types:

```python
class EngineGateway(Protocol):
    def discover(self) -> list[DeviceInfo]: ...
    def load(self, device_id: str) -> DeviceLibrary: ...            # never writes
    def preview_edits(self, edits: list[DeviceEdit]) -> EditPreview: ...  # never writes
    def apply_edits(self, edits: list[DeviceEdit], progress, cancel) -> Outcome: ...
    def add_files(self, files: list[NewFile], progress, cancel) -> Outcome: ...
    def recover(self, journal: str, keep_current: bool) -> Outcome: ...
    def eject(self) -> None: ...
```

These defaults in iOpenPod are **unsafe or unwanted** for us, so the gateway always overrides them:

| Default | Gateway setting | Reason |
| --- | --- | --- |
| `select_device(reconcile_metadata=True, reconcile_sidecars=True, initialize_missing=True)` | All `False` when reading | These can write to the iPod when it is opened |
| iPod scan `persist` option | `False` when reading | Otherwise it can save scan data to the iPod |
| `SyncOptions.analyze_for_genius=True` | `False` | Slow analysis we don't use |
| `SyncOptions.scrobble=True` | `False` | No scrobbling |
| `LibraryPreparationRequest.delete_omissions` | `False`, except for approved removals | A missing song is never a deletion |
| `SyncExecutionRequest.reconcile_playlists=True` | `False` | Playlists go through library edits |

**Recent plays and ratings** sit in a separate `Play Counts` file. With `reconcile_sidecars` off they aren't included, and an ordinary write doesn't merge them. So:

- When reading, show library totals plus the pending plays, without writing.
- As the first step of every approved iPod write, reload with `reconcile_sidecars=True` so they're saved.
- Test this on the simulated iPod, then on the real one.

## Engine traps

Confirmed in the v2.1.4 source:

- **Never use `select_sync_plan` for a partial batch.** It turns every matched song you didn't select into a removal (`sync_plan.py:450`). Build the plan from approved `ADD` items only.
- **Sync ignores tag changes on songs it has no history for.** That is every song iTunes put on this iPod (`sync_plan.py:931`).
- **Sync tag updates copy many fields**, not just the edited ones (`sync_track_details.py:95`). Library edits change only what we set.
- **Removed songs are deleted permanently** after saving (`device_coordinator.py`, `discarded_track_media`). Redock must save its undo copy first.
- **Folder scans include subfolders**, which would pick up `_Originals`, `_Duplicates` and the trash.

## Qt stand-in

- Provides `QtCore` types as empty classes, plus simple `Signal` and `Slot` versions. No threads or event loop.
- Covers a hidden import: loading the device coordinator also loads the playback package, which imports Qt audio.
- A test loads every module the gateway uses, and fails if a new Qt feature is needed.
- Our progress and cancel handling uses the engine's plain callbacks and `threading.Event`, not Qt.

## Upgrading iOpenPod

Its main branch already has about 11,000 new lines in the engine folders since v2.1.4, so stay on the release.

1. Move the submodule to a new **release**, never main.
2. Run the load test, its own engine tests and our gateway tests.
3. Check the defaults table above again.
4. Repeat the real iPod checklist.

Report engine bugs upstream. If we must patch something, keep a small patch file in `vendor/patches/`.

## Open upstream issues to watch

- [#351](https://github.com/TheRealSavi/iOpenPod/issues/351): sync may convert files that are already compatible.
- [#346](https://github.com/TheRealSavi/iOpenPod/issues/346): a short hardware ID can block database signing on a 7th gen Classic.
- [#331](https://github.com/TheRealSavi/iOpenPod/issues/331): a 7th gen Classic isn't detected on macOS 27.
