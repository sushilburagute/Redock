# Make a release

For maintainers. GitHub builds Redock for Windows and Mac and adds both to the [Releases page](https://github.com/sushilburagute/Redock/releases). It only does this when you start it.

## 1. Prepare it

1. Set the new version. This changes it everywhere it's written:

   ```powershell
   uv run --project service python packaging/release.py version 0.2.0
   ```

2. Add a part for that version at the top of [CHANGELOG.md](../CHANGELOG.md), in plain language. It becomes the text on the release page.
3. Run the browser tests, `pnpm --filter @redock/desktop e2e`. GitHub runs the other checks, but not these.
4. Merge it all into `main`.

## 2. Start it

On GitHub, open **Actions → Release → Run workflow**. Or run:

```powershell
gh workflow run release.yml
```

| Choice | What it does |
| --- | --- |
| Add it to the Releases page | Untick it to only build. You can then download the apps from the run's page |
| Mark it as an early version | Labels the release as a pre-release. Keep it ticked until [the Mac test](mac-test.md) passes |

GitHub tests the service, builds both apps, then installs, opens and closes each one on a clean machine, with made-up music or none. Each run keeps a picture of the open app. If anything fails, nothing is published.

GitHub sometimes has no Mac free and gives up after 15 minutes. Choose **Re-run failed jobs** on the run's page to go on from there.

It won't publish a version that is already out, or one that isn't in the changelog. The release also holds Redock's source and iOpenPod's, because GitHub's own archive leaves iOpenPod out and the license requires it.

The apps aren't signed with a paid certificate, so Windows and macOS warn people who open them.

## Build it on your own computer

On Windows:

```powershell
uv sync --project service --group package
uv run --project service --group package python packaging/build.py
uv run --project service python packaging/check.py
uv run --project service python packaging/windows/test_hooks.py
```

On a Mac, [Try Redock on a Mac](mac-test.md#build-it-yourself) has the steps. The results are in `apps/desktop/src-tauri/target/release/bundle`.

Don't run `packaging/try_app.py` yourself. It's for GitHub's machines, and refuses to run anywhere else.
