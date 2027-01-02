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

GitHub tests the service, builds both apps, then installs, opens and closes each one on a clean machine, with made-up music or none. On Windows it also updates an older version to the new one, signed with a key made for that test. Each run keeps a picture of the open app. If anything fails, nothing is published.

GitHub sometimes has no Mac free and gives up after 15 minutes. Choose **Re-run failed jobs** on the run's page to go on from there.

### Who is offered it

Installed copies look for a newer version on the Releases page once a day. GitHub leaves early versions out of that, so:

1. Publish it as an early version, and try it.
2. To offer it to everyone, edit the release on GitHub and untick **Set as a pre-release**.

To stop offering it, tick that again. Copies that already updated stay on it.

Macs aren't offered updates until [the Mac test](mac-test.md) passes. Version 0.1.0 can't update itself, so its owners have to install the next one by hand.

### The signing key

Redock only installs updates signed with your key. GitHub has it as the secrets `TAURI_SIGNING_PRIVATE_KEY` and `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`. Keep your own copy of both, offline. **Without them, no installed copy can ever be updated again**, and everyone has to install by hand. Never commit the key.

It won't publish a version that is already out, or one that isn't in the changelog. The release also holds Redock's source and iOpenPod's, because GitHub's own archive leaves iOpenPod out and the license requires it.

The signing key is only for updates. The apps aren't signed with a paid certificate, so Windows and macOS warn people who open them.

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
