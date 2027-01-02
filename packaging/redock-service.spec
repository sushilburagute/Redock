"""The service as a folder that runs without Python. Use packaging/build.py, not this."""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

root = Path(SPECPATH).parent
sys.path.insert(0, SPECPATH)
from engine import UNUSED  # noqa: E402

engine = root / "build" / "engine"
others = (root / "build" / "engine-imports.txt").read_text(encoding="utf-8").split()

a = Analysis(
    [str(root / "packaging" / "service.py")],
    pathex=[str(root / "service")],
    binaries=collect_dynamic_libs("wasmtime", search_patterns=["*.dll", "*.dylib", "*.so"]),
    datas=[
        (str(engine / "iopenpod"), "iopenpod"),
        (str(engine / "qt_shim"), "qt_shim"),
        (str(root / "service/redock/db/migrations"), "redock/db/migrations"),
        *collect_data_files("tzdata"),
    ],
    hiddenimports=[
        *others,
        *collect_submodules("redock"),
        *collect_submodules("keyring.backends"),
        *collect_submodules("tzdata"),
        *collect_submodules("uvicorn"),
    ],
    excludes=[*UNUSED, "pytest", "mypy", "tkinter", "_tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="redock-service",
    # The app hides the window. Without a console, its messages wouldn't reach the app.
    console=True,
    upx=False,
    icon=str(root / "apps/desktop/src-tauri/icons/icon.ico") if sys.platform == "win32" else None,
)
COLLECT(exe, a.binaries, a.datas, name="redock-service", upx=False)
