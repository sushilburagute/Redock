"""The engine loads without Qt, and only when asked."""

import subprocess
import sys
from pathlib import Path

import pytest

from redock.engine.bootstrap import (
    ENGINE_HOME_VARIABLE,
    EngineMissingError,
    locate_engine,
)

SERVICE = Path(__file__).resolve().parents[2]


def run(code: str, *, first_on_path: Path | None = None) -> str:
    path = f"import sys; sys.path.insert(0, {str(first_on_path or SERVICE)!r})\n"
    done = subprocess.run(
        [sys.executable, "-c", path + code],
        cwd=SERVICE,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def test_every_engine_module_loads_without_qt() -> None:
    modules = sorted((SERVICE / "redock" / "engine").rglob("*.py"))
    names = [
        ".".join(path.relative_to(SERVICE).with_suffix("").parts).removesuffix(".__init__")
        for path in modules
    ]
    assert "redock.engine.iopenpod.adding" in names
    loaded = run(
        f"import importlib\nfor name in {names!r}: importlib.import_module(name)\n"
        "import PySide6; print(PySide6.__file__)"
    )
    assert Path(loaded).is_relative_to(SERVICE / "qt_shim")


def test_the_contract_and_the_fake_do_not_load_the_engine() -> None:
    assert (
        run(
            "import redock.engine.contract, redock.engine.fake\n"
            "print([n for n in ('PySide6', 'iOpenPod', 'iPodDB', 'storage')"
            " if n in sys.modules])"
        )
        == "[]"
    )


def test_the_stand_in_wins_over_installed_qt(tmp_path: Path) -> None:
    installed = tmp_path / "PySide6"
    installed.mkdir()
    (installed / "__init__.py").write_text("real = True\n")
    code = "import redock.engine.gateway, PySide6; print(hasattr(PySide6, 'real'))"
    assert run(code, first_on_path=tmp_path) == "False"


def test_qt_loaded_too_early_is_reported(tmp_path: Path) -> None:
    installed = tmp_path / "PySide6"
    installed.mkdir()
    (installed / "__init__.py").write_text("")
    code = (
        "import PySide6\nfrom redock.engine.bootstrap import *\n"
        "try: prepare_engine()\nexcept EngineMissingError as error: print(error)"
    )
    assert "Real Qt" in run(code, first_on_path=tmp_path)


def test_unknown_qt_names_fail() -> None:
    from PySide6.QtCore import QUrl

    with pytest.raises(ImportError):
        from PySide6.QtCore import QTimer  # noqa: F401
    with pytest.raises(ImportError):
        import PySide6.QtWidgets  # noqa: F401
    with pytest.raises(NotImplementedError):
        QUrl("file:///song.mp3")


def test_stand_in_signals_reach_their_receivers() -> None:
    from PySide6.QtCore import QObject, Signal

    class Player(QObject):
        finished = Signal(int)

    first, second = Player(), Player()
    heard: list[int] = []
    first.finished.connect(heard.append)
    first.finished.emit(1)
    second.finished.emit(2)
    first.finished.disconnect(heard.append)
    first.finished.emit(3)
    assert heard == [1]


def test_the_engine_can_live_elsewhere(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENGINE_HOME_VARIABLE, str(tmp_path))
    with pytest.raises(EngineMissingError, match="missing"):
        locate_engine()
    (tmp_path / "iopenpod" / "iOpenPod").mkdir(parents=True)
    (tmp_path / "qt_shim" / "PySide6").mkdir(parents=True)
    assert locate_engine().source == tmp_path / "iopenpod"
