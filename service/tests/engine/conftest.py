from collections.abc import Iterator
from pathlib import Path

import pytest

from redock.engine.fake import FakeGateway, sample_device, sample_library
from tests.engine.rig import Rig
from tests.engine.virtual_ipod import (
    OTHER_MODEL,
    SUPPORTED_MODEL,
    VirtualIPod,
    build_ipod,
)


@pytest.fixture
def ipod(tmp_path: Path) -> Iterator[VirtualIPod]:
    device = build_ipod(tmp_path)
    yield device
    device.gateway.close()


def _fake_rig(*, supported: bool) -> Rig:
    library = sample_library(40, device=sample_device(supported=supported))
    gateway = FakeGateway(library)
    return Rig(
        gateway=gateway,
        device_id=library.device.device_id,
        unplug=gateway.disconnect,
        change_outside=gateway.change_outside,
    )


def _real_rig(folder: Path, model: str) -> Rig:
    device = build_ipod(folder, model=model)
    (found,) = device.gateway.discover()
    return Rig(
        gateway=device.gateway,
        device_id=found.device_id,
        unplug=lambda: device.platform.disconnect(device.root),
        change_outside=device.change_outside,
    )


@pytest.fixture(params=["fake", "real"])
def rig(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Rig]:
    made = (
        _fake_rig(supported=True)
        if request.param == "fake"
        else _real_rig(tmp_path, SUPPORTED_MODEL)
    )
    yield made
    made.gateway.close()


@pytest.fixture(params=["fake", "real"])
def unsupported_rig(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Rig]:
    made = (
        _fake_rig(supported=False)
        if request.param == "fake"
        else _real_rig(tmp_path, OTHER_MODEL)
    )
    yield made
    made.gateway.close()
