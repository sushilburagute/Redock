"""One way to drive either gateway, so both take the same contract tests."""

from collections.abc import Callable
from dataclasses import dataclass

from redock.engine.contract import EngineGateway


@dataclass(frozen=True)
class Rig:
    gateway: EngineGateway
    device_id: str
    unplug: Callable[[], None]
    change_outside: Callable[[], None]
