"""Runs long work in the background, and reports how far it has got.

Jobs of one kind never overlap. Different kinds may, so a slow fingerprint run doesn't
hold up a scan.
"""

import logging
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from typing import Literal, Protocol

log = logging.getLogger(__name__)

JobStatus = Literal["waiting", "running", "done", "failed", "cancelled"]
KEPT_JOBS = 50


class JobCancelledError(Exception):
    pass


class JobFailedError(Exception):
    """A failure whose message is written for the owner."""


@dataclass(frozen=True, slots=True)
class Job:
    id: int
    kind: str
    status: JobStatus = "waiting"
    done: int = 0
    total: int = 0
    message: str = ""
    detail: str = ""
    """What is being worked on right now, such as a song's title."""
    since: float = 0
    """When the current message first appeared, in Unix time. For working out what's left."""


class Report(Protocol):
    def __call__(self, done: int, total: int, message: str, detail: str = ..., /) -> None: ...


@dataclass(slots=True)
class JobContext:
    """What running work uses to report progress and notice a cancel."""

    report: Report
    cancel: threading.Event = field(default_factory=threading.Event)

    def check(self) -> None:
        if self.cancel.is_set():
            raise JobCancelledError


class JobRunner:
    def __init__(self) -> None:
        self._pool = ThreadPoolExecutor(3, thread_name_prefix="job")
        self._lock = threading.Lock()
        self._jobs: dict[int, Job] = {}
        self._contexts: dict[int, JobContext] = {}
        self._next = 1
        self._turns: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)

    def start(
        self, kind: str, work: Callable[[JobContext], str], *, always_new: bool = False
    ) -> Job:
        """Queue work, or return the job of this kind that is already waiting to run."""
        with self._lock:
            for job in self._jobs.values():
                if not always_new and job.kind == kind and job.status == "waiting":
                    return job
            job = Job(self._next, kind)
            self._next += 1
            context = JobContext(
                lambda done, total, message, detail="", id=job.id: self._update(
                    id, done=done, total=total, message=message, detail=detail
                )
            )
            self._jobs[job.id] = job
            self._contexts[job.id] = context
            for old in list(self._jobs)[:-KEPT_JOBS]:
                if self._jobs[old].status not in ("waiting", "running"):
                    del self._jobs[old]
        self._pool.submit(self._run, job, work, context)
        return job

    def get(self, job_id: int) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def active(self) -> list[Job]:
        with self._lock:
            return [job for job in self._jobs.values() if job.status in ("waiting", "running")]

    def last(self, kind: str) -> Job | None:
        with self._lock:
            return next((j for j in reversed(self._jobs.values()) if j.kind == kind), None)

    def cancel(self, job_id: int) -> None:
        with self._lock:
            context = self._contexts.get(job_id)
        if context:
            context.cancel.set()

    def wait_until_idle(self) -> None:
        """For tests: returns once everything queued so far has finished."""
        while self.active():
            time.sleep(0.01)

    def close(self) -> None:
        with self._lock:
            contexts = list(self._contexts.values())
        for context in contexts:
            context.cancel.set()
        self._pool.shutdown(wait=True)

    def _update(self, job_id: int, **changes: object) -> None:
        with self._lock:
            job = self._jobs[job_id]
            if changes.get("message", job.message) != job.message:
                changes["since"] = time.time()
            self._jobs[job_id] = replace(job, **changes)  # type: ignore[arg-type]

    def _run(self, job: Job, work: Callable[[JobContext], str], context: JobContext) -> None:
        with self._lock:
            turn = self._turns[job.kind]
        with turn:
            self._run_now(job.id, work, context)

    def _run_now(
        self, job_id: int, work: Callable[[JobContext], str], context: JobContext
    ) -> None:
        began = time.monotonic()
        kind = self._jobs[job_id].kind
        try:
            context.check()
            self._update(job_id, status="running")
            log.info("%s started", kind)
            message = work(context)
            self._update(job_id, status="done", message=message, detail="")
        except JobCancelledError:
            self._update(job_id, status="cancelled", message="Stopped.")
        except JobFailedError as error:
            self._update(job_id, status="failed", message=str(error))
        except Exception:
            log.exception("A job stopped unexpectedly")
            self._update(
                job_id,
                status="failed",
                message="Redock hit an unexpected problem. Try again, or restart Redock.",
            )
        finally:
            with self._lock:
                self._contexts.pop(job_id, None)
                ended = self._jobs[job_id]
            took = time.monotonic() - began
            log.info("%s %s in %.1f s. %s", kind, ended.status, took, ended.message)
