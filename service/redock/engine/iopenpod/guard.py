"""Keeps the engine read-only except during a write that was approved and checked.

iOpenPod writes at moments Redock doesn't want, such as while opening an iPod.
These two classes close every path: storage refuses to open an iPod for writing,
and the coordinator refuses to save a library, unless a write is under way. Each
save is first compared with what was asked.
"""

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from typing import Any

from iOpenPod.app.library_write import LibraryPreparationRequest, LibraryReview
from iOpenPod.app.models.device import ActiveIPod, DeviceReadiness
from iOpenPod.app.services.device_coordinator import (
    DeviceCoordinator,
    _read_device_metadata,
)
from iOpenPod.app.services.library_resources import load_sidecars
from storage import AccessMode, Storage

from redock.engine.contract import EngineError

SaveCheck = Callable[[ActiveIPod, LibraryReview], None]
RequestFilter = Callable[[LibraryPreparationRequest], LibraryPreparationRequest]


class UnapprovedWriteError(EngineError):
    """The engine tried to change the iPod in a way nobody asked for."""


def _refuse(_expected: ActiveIPod, _review: LibraryReview) -> None:
    raise UnapprovedWriteError(
        "The iPod engine tried to save a change that wasn't approved. Nothing was changed."
    )


class GuardedStorage(Storage):  # type: ignore[misc]
    writes_allowed = False

    def open_session(
        self, mounted_volume: Any, *, access: AccessMode = AccessMode.READ_ONLY
    ) -> Any:
        if access is not AccessMode.READ_ONLY and not self.writes_allowed:
            raise UnapprovedWriteError(
                "The iPod engine tried to write while reading. Nothing was changed."
            )
        return super().open_session(mounted_volume, access=access)


class GuardedCoordinator(DeviceCoordinator):  # type: ignore[misc]
    """iOpenPod's coordinator with Redock's settings and limits always applied."""

    def __init__(self, storage: GuardedStorage) -> None:
        # Presentation would rename the drive and put an icon on it.
        super().__init__(storage, volume_presentation_enabled=False)
        self._guarded_storage = storage
        self._check: SaveCheck = _refuse
        self._filter: RequestFilter | None = None
        self.refusal: UnapprovedWriteError | None = None
        """Why the last save was refused, even if the engine swallowed the error."""

    @contextmanager
    def writing(
        self, check: SaveCheck | None = None, request_filter: RequestFilter | None = None
    ) -> Iterator[None]:
        """Allow writes inside the block. Without `check`, library saves stay blocked."""
        self.refusal = None
        self._check = check or _refuse
        self._filter = request_filter
        self._guarded_storage.writes_allowed = True
        try:
            yield
        finally:
            self._guarded_storage.writes_allowed = False
            self._check = _refuse
            self._filter = None

    def select_device(
        self,
        candidate_id: Any,
        *,
        reconcile_metadata: bool = False,
        reconcile_sidecars: bool = False,
        initialize_missing: bool = False,
        cancelled: threading.Event | None = None,
    ) -> ActiveIPod:
        """Open an iPod. Only a write may merge plays, whatever the engine asks for."""
        return super().select_device(
            candidate_id,
            reconcile_metadata=False,
            reconcile_sidecars=reconcile_sidecars and self._guarded_storage.writes_allowed,
            initialize_missing=False,
            cancelled=cancelled,
        )

    def prepare_library(
        self, request: LibraryPreparationRequest, *args: Any, **options: Any
    ) -> LibraryReview:
        if self._filter is not None:
            request = self._filter(request)
        return super().prepare_library(request, *args, **options)

    def save_library(
        self, review: LibraryReview, expected: ActiveIPod, *args: Any, **options: Any
    ) -> Any:
        try:
            self._check(expected, review)
        except UnapprovedWriteError as error:
            self.refusal = error
            raise
        return super().save_library(review, expected, *args, **options)

    def discover_devices(self, **options: Any) -> Any:
        """Find iPods, and identify interrupted ones too.

        The engine stops at the interruption and never reads which model it is.
        """
        found = super().discover_devices(**options)
        for key, record in tuple(self._records.items()):
            candidate = record.candidate
            if (
                candidate.profile is None
                and candidate.readiness is DeviceReadiness.SYNC_RECOVERY_REQUIRED
            ):
                with self._storage.open_session(record.mounted_volume) as session:
                    metadata, _ = _read_device_metadata(session)
                evidence = record.hardware_evidence.merged_with(metadata)
                profile = self._registry.identify(evidence).profile
                self._records[key] = replace(
                    record,
                    candidate=replace(candidate, profile=profile),
                    device_evidence=evidence,
                )
        return found

    def records(self) -> tuple[Any, ...]:
        """Return what discovery learned about each iPod."""
        return tuple(self._records.values())

    def library_with_pending_plays(self) -> tuple[Any, tuple[Any, ...]]:
        """Add waiting plays and ratings to the open library, in memory only."""
        active = self._active
        sidecars, _ = load_sidecars(active.session)
        return active.library_source.with_sidecars(sidecars).snapshot, sidecars
