"""Gateway errors that carry something the rest of Redock can act on."""

from redock.engine.contract import EngineError


class RecoveryNeededError(EngineError):
    """An earlier write was cut off. Pass `journal` to `recover`."""

    def __init__(self, message: str, journal: str) -> None:
        super().__init__(message)
        self.journal = journal
