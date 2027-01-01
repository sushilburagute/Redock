"""Shared by the service tests."""

from pathlib import Path

from redock.jobs.runner import JobContext


class FakeDrives:
    """Every folder in `volumes` is its own drive."""

    def __init__(self, **volumes: Path) -> None:
        self.volumes = {path: name for name, path in volumes.items()}

    def volume_id(self, path: Path) -> str | None:
        return next((v for root, v in self.volumes.items() if path.is_relative_to(root)), None)

    def roots(self) -> list[Path]:
        return list(self.volumes)

    def is_hidden(self, path: Path) -> bool:
        return path.name.startswith(".")


def quiet_job() -> JobContext:
    return JobContext(lambda done, total, message: None)
