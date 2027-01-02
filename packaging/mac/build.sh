#!/bin/bash
# Tests Redock on this Mac and builds its disk image. Everything it uses is made up: it never
# looks at an iPod or a music library. See docs/mac-test.md.
set -euo pipefail
cd "$(dirname "$0")/../.."

if [ "$(uname -s)" != Darwin ]; then echo "This only works on a Mac."; exit 1; fi
# One of the Python packages has no ready-made version for Intel Macs any more.
if [ "$(uname -m)" != arm64 ]; then echo "Redock can't be built on an Intel Mac yet."; exit 1; fi
missing=""
for tool in git uv node pnpm cargo ffmpeg fpcalc; do
  command -v "$tool" >/dev/null || missing="$missing $tool"
done
if [ -n "$missing" ]; then echo "Install these first, as docs/mac-test.md shows:$missing"; exit 1; fi

# The oldest macOS the result should open on. Without this, uv picks packages for this Mac's own.
export MACOSX_DEPLOYMENT_TARGET=13.3
export UV_PYTHON_PREFERENCE=only-managed
git submodule update --init
uv sync --project service --group package --python-platform aarch64-apple-darwin
pnpm install --frozen-lockfile

python="$PWD/service/.venv/bin/python"
(cd service && "$python" -m pytest -q)
"$python" packaging/build.py
"$python" packaging/check.py
echo
echo "Done. Open the disk image in: $PWD/apps/desktop/src-tauri/target/release/bundle/dmg"
