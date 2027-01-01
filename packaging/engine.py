"""Copies the parts of the iPod engine that Redock uses, and nothing else.

iOpenPod also holds its own interface, games, firmware tools and pictures. Redock needs none
of them, and the games aren't covered by the engine's license.
"""

import ast
import compileall
import importlib.util
import py_compile
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "vendor" / "iopenpod" / "src"
SHIM = ROOT / "service" / "qt_shim"
PACKAGES = ("iOpenPod", "iPodDB", "device_registry", "storage")
NEVER = ("assets/", "GUI/", "games/")
# Only for listening to a whole library, which Redock never asks the engine to do.
UNUSED = frozenset({"librosa", "scipy", "sklearn", "torch", "_typeshed", "PySide6"})


def _file(name: str) -> Path | None:
    place = SOURCE.joinpath(*name.split("."))
    return next(
        (p for p in (place.with_suffix(".py"), place / "__init__.py") if p.is_file()), None
    )


def _is_module(name: str) -> bool:
    """Whether `from package import name` names a module, in the engine or a library."""
    top, _, rest = name.partition(".")
    if top in PACKAGES:
        return _file(name) is not None
    if top in UNUSED or not rest:
        return False
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, AttributeError, ValueError):
        return False


def _loaded() -> list[str]:
    """What the engine imports when Redock starts it."""
    code = (
        "from redock.engine.bootstrap import prepare_engine; prepare_engine()\n"
        "import redock.engine.gateway, sys\n"
        f"print(*(n for n in sys.modules if n.split('.')[0] in {PACKAGES!r}))"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT / "service",
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.split()


def needed() -> tuple[dict[str, Path], set[str]]:
    """The engine's modules, and every other module they import, even inside a function."""
    found: dict[str, Path] = {}
    others: set[str] = set()
    todo = _loaded()
    while todo:
        name = todo.pop()
        if name in found:
            continue
        path = _file(name)
        if path is None:
            others.add(name)
            continue
        found[name] = path
        if "." in name:
            todo.append(name.rpartition(".")[0])
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                todo += [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    base = importlib.util.resolve_name("." * node.level + base, package)
                todo.append(base)
                todo += [n for a in node.names if _is_module(n := f"{base}.{a.name}")]
    return found, {
        name
        for name in others
        if name.partition(".")[0] not in {*PACKAGES, *UNUSED} and not (SOURCE / name).exists()
    }


def copy(target: Path) -> set[str]:
    """Put the engine in `target`. Returns the modules it needs from elsewhere."""
    shutil.rmtree(target, ignore_errors=True)
    modules, others = needed()
    files = set(modules.values())
    for package in PACKAGES[1:]:
        files |= {
            p
            for p in (SOURCE / package).rglob("*")
            if p.is_file() and p.suffix not in (".py", ".pyc")
        }
    for file in files:
        place = file.relative_to(SOURCE)
        if any(part in f"{place.as_posix()}" for part in NEVER) and file.suffix != ".py":
            raise SystemExit(f"{place} must not be in Redock's builds.")
        made = target / "iopenpod" / place
        made.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, made)
    shutil.copytree(SHIM, target / "qt_shim", ignore=shutil.ignore_patterns("__pycache__"))
    # Made here, because an installed app shouldn't write beside itself.
    made_well = compileall.compile_dir(
        target,
        quiet=1,
        stripdir=target,  # or the folder it was built in would show in every error
        invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH,
    )
    if not made_well:
        raise SystemExit("Part of the engine couldn't be compiled.")
    return others


if __name__ == "__main__":
    print("\n".join(sorted(copy(Path(sys.argv[1]).resolve()))))
