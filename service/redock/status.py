"""One description of the current state, for the status bar and for Claude."""

import shutil

from pydantic import BaseModel

from redock import __version__
from redock.batches.service import LAST_SYNCED
from redock.core import Redock
from redock.jobs.runner import Job, JobStatus
from redock.platform.processes import conflicting_apps, itunes_opens_by_itself


class LibraryStatus(BaseModel):
    path: str
    online: bool
    songs: int
    unreadable: int
    last_scan: int | None
    waiting_to_be_heard: int
    """Songs Redock hasn't listened to yet, so duplicates may be incomplete."""


class IPodStatus(BaseModel):
    connected: bool
    reading: bool
    supported: bool
    name: str
    model: str
    firmware: str
    songs: int
    capacity_bytes: int
    free_bytes: int
    last_read: int | None
    last_synced: int | None
    """When Redock last changed something on the iPod."""
    problem: str | None
    lost_songs: int
    """Songs another program removed from the iPod since Redock last looked."""
    interrupted: bool
    """A write was cut off. The owner has to choose which library to keep."""
    safe_to_unplug: bool
    """Only after Redock ejected it, and until an iPod is seen again."""


class MatchStatus(BaseModel):
    both: int
    only_in_library: int
    only_on_ipod: int


class JobInfo(BaseModel):
    id: int
    kind: str
    status: JobStatus
    done: int
    total: int
    message: str
    detail: str
    """What is being worked on right now, such as a song's title."""
    since: float
    """When the current message first appeared, in Unix time."""


class ToolStatus(BaseModel):
    fpcalc: bool
    ffmpeg: bool


class Status(BaseModel):
    version: str
    library: LibraryStatus | None
    ipod: IPodStatus | None
    match: MatchStatus
    jobs: list[JobInfo]
    last_scan_problem: str | None
    to_review: int
    """Changes that are waiting for the owner to decide."""
    waiting_for_ipod: int
    changes_revision: str
    """Differs whenever a change was added or moved on."""
    conflicting_apps: list[str]
    """Running programs that could also change the iPod."""
    itunes_opens_by_itself: bool
    """iTunes is set to start when an iPod is connected, and could then sync over it."""
    tools: ToolStatus


def job_info(job: Job) -> JobInfo:
    return JobInfo(
        id=job.id,
        kind=job.kind,
        status=job.status,
        done=job.done,
        total=job.total,
        message=job.message,
        detail=job.detail,
        since=job.since,
    )


def read_status(redock: Redock) -> Status:
    db = redock.db.read()
    counts = db.execute(
        "SELECT count(*) AS songs, count(problem) AS unreadable, "
        "coalesce(sum(fingerprint IS NULL AND supported AND problem IS NULL), 0) AS unheard "
        "FROM track WHERE missing_since IS NULL"
    ).fetchone()
    device_id = redock.songs.device_id()
    linked = db.execute(
        "SELECT count(*) AS n FROM track_link l JOIN track t ON t.id = l.track_id "
        "WHERE l.device_id = ? AND t.missing_since IS NULL",
        (device_id,),
    ).fetchone()["n"]
    on_ipod = db.execute(
        "SELECT count(*) AS n FROM device_track WHERE device_id = ?", (device_id,)
    ).fetchone()["n"]

    changes = db.execute(
        "SELECT count(*) AS n, coalesce(max(id), 0) AS newest, "
        "coalesce(sum(status = 'proposed'), 0) AS to_review, "
        "coalesce(sum(status = 'waiting_for_ipod'), 0) AS waiting, "
        "coalesce(group_concat(substr(status, 1, 3) || coalesce(finished, ''), ''), '') "
        "AS states FROM (SELECT * FROM batch ORDER BY id DESC LIMIT 20)"
    ).fetchone()
    root = redock.library.root()
    scan = redock.jobs.last("scan")
    return Status(
        version=__version__,
        library=LibraryStatus(
            path=str(root.path),
            online=root.online,
            songs=counts["songs"],
            unreadable=counts["unreadable"],
            last_scan=root.last_scan,
            waiting_to_be_heard=counts["unheard"],
        )
        if root
        else None,
        ipod=_ipod(redock, device_id, on_ipod),
        match=MatchStatus(
            both=linked,
            only_in_library=counts["songs"] - linked,
            only_on_ipod=on_ipod - linked,
        ),
        jobs=[job_info(job) for job in redock.jobs.active()],
        last_scan_problem=scan.message if scan and scan.status == "failed" else None,
        to_review=changes["to_review"],
        waiting_for_ipod=changes["waiting"],
        changes_revision=f"{changes['n']}-{changes['newest']}-{changes['states']}",
        conflicting_apps=conflicting_apps(),
        itunes_opens_by_itself=itunes_opens_by_itself(),
        tools=ToolStatus(
            fpcalc=redock.recognizer.fpcalc is not None,
            ffmpeg=shutil.which("ffmpeg") is not None,
        ),
    )


def _ipod(redock: Redock, device_id: str, songs: int) -> IPodStatus | None:
    device = redock.ipod.device
    remembered = (
        redock.db.read().execute("SELECT * FROM device WHERE id = ?", (device_id,)).fetchone()
    )
    if device is None and remembered is None:
        if not redock.ipod.problem:
            return None
        return IPodStatus(
            connected=False,
            reading=redock.ipod.reading,
            supported=False,
            name="iPod",
            model="",
            firmware="",
            songs=0,
            capacity_bytes=0,
            free_bytes=0,
            last_read=None,
            last_synced=None,
            problem=redock.ipod.problem,
            interrupted=redock.ipod.interrupted,
            lost_songs=redock.ipod.lost_songs(),
            safe_to_unplug=redock.ipod.ejected,
        )
    synced = (
        redock.db.read()
        .execute(
            "SELECT max(finished) AS at FROM batch WHERE device_id = ? AND EXISTS ("
            "SELECT 1 FROM batch_item WHERE batch_id = batch.id AND ipod_state = 'changed')",
            (device_id,),
        )
        .fetchone()["at"]
    )
    return IPodStatus(
        connected=device is not None,
        reading=redock.ipod.reading,
        supported=device.supported if device else True,
        name=device.name if device else remembered["name"],
        model=device.generation if device else remembered["generation"],
        firmware=device.firmware if device else remembered["firmware"],
        songs=songs,
        capacity_bytes=device.capacity_bytes if device else 0,
        free_bytes=device.free_bytes if device else 0,
        last_read=remembered["last_read"] if remembered else None,
        # Kept on its own as well, since a change can be deleted from the history.
        last_synced=max(synced or 0, int(redock.db.setting(LAST_SYNCED) or 0)) or None,
        problem=redock.ipod.problem,
        interrupted=redock.ipod.interrupted,
        lost_songs=redock.ipod.lost_songs(),
        safe_to_unplug=redock.ipod.ejected,
    )
