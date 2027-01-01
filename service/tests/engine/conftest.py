from collections.abc import Iterator

import pytest

from redock.engine.fake import FakeGateway, sample_device, sample_library
from tests.engine.rig import Rig


def _fake_rig(*, supported: bool) -> Rig:
    library = sample_library(40, device=sample_device(supported=supported))
    gateway = FakeGateway(library)
    return Rig(
        gateway=gateway,
        device_id=library.device.device_id,
        unplug=gateway.disconnect,
        change_outside=gateway.change_outside,
    )


@pytest.fixture(params=["fake"])
def rig(request: pytest.FixtureRequest) -> Iterator[Rig]:
    yield _fake_rig(supported=True)


@pytest.fixture(params=["fake"])
def unsupported_rig(request: pytest.FixtureRequest) -> Iterator[Rig]:
    yield _fake_rig(supported=False)
