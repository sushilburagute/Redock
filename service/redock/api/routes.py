"""HTTP routes for the Redock interface."""

from fastapi import APIRouter
from pydantic import BaseModel

from redock import __version__

router = APIRouter()


class Status(BaseModel):
    version: str


@router.get("/status")
def get_status() -> Status:
    return Status(version=__version__)
