# Make a release

For maintainers, on Windows. The result hasn't been signed, so Windows warns people who open it.

1. Set the same version in `apps/desktop/package.json`, `tauri.conf.json`, `Cargo.toml` and `service/pyproject.toml`. The build stops if they differ.
2. Run every check in [CLAUDE.md](../CLAUDE.md).
3. Build:

   ```powershell
   uv sync --project service --group package
   uv run --project service --group package python packaging/build.py
   ```

4. Check what was built. These use made-up music, and install nothing:

   ```powershell
   uv run --project service python packaging/check.py
   uv run --project service python packaging/windows/test_hooks.py
   ```

5. Install it on a PC without Python, Node or Rust. Open it, sync a test iPod, and uninstall it.
6. Tag the commit, and publish a GitHub release with the installer and the source. **Include `vendor/iopenpod`:** GitHub's own source archive leaves submodules out, and the license requires the complete source.

   ```powershell
   git archive --format=zip --prefix=Redock/ -o Redock-source.zip HEAD
   git -C vendor/iopenpod archive --format=zip --prefix=iopenpod/ -o "$PWD/iOpenPod-source.zip" HEAD
   ```

The installer is in `apps/desktop/src-tauri/target/release/bundle/nsis`.
