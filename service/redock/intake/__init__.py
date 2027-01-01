"""Adding music: decides what to do with each new file, and prepares the files.

Decisions match the owner's `add_music.py`. Nothing here changes the inbox or the library.
"""

from redock.intake.decide import examine
from redock.intake.model import (
    Candidate,
    Decision,
    IntakeError,
    KnownSong,
    PreparedFile,
)
from redock.intake.prepare import prepare

__all__ = [
    "Candidate",
    "Decision",
    "IntakeError",
    "KnownSong",
    "PreparedFile",
    "examine",
    "prepare",
]
