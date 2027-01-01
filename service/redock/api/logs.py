"""The log, for the owner to read and copy from Settings."""

import logging

from fastapi import APIRouter
from pydantic import BaseModel, Field

from redock.api.common import App
from redock.logs import read_log, redact, system_details

router = APIRouter()
log = logging.getLogger("redock.interface")


class Log(BaseModel):
    text: str
    """The latest lines, oldest first, without keys or the owner's folder name."""
    details: str
    """Versions, to go above the log when it's copied."""
    folder: str


class Problem(BaseModel):
    message: str = Field(max_length=4000)


@router.get("/logs")
def get_log(app: App) -> Log:
    ipod = app.ipod.device
    details = system_details()
    if ipod:
        details += f", {ipod.generation} {ipod.firmware}".rstrip()
    return Log(
        text=read_log(app.config.data_dir),
        details=details,
        folder=redact(str(app.config.data_dir / "logs")),
    )


@router.post("/logs", status_code=204)
def note_problem(problem: Problem) -> None:
    """Something that went wrong in the interface itself."""
    log.error("%s", problem.message.replace("\r", ""))
