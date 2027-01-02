"""What the owner should do next about a change that stopped partway.

Worked out from how things are now, not from when it stopped: once the iPod is connected
again, connecting it is no longer a step.
"""

import shutil
from collections.abc import Sequence
from pathlib import Path

from redock.batches.device import SPARE_BYTES as IPOD_SPARE_BYTES
from redock.batches.service import CAN_CONTINUE, SPARE_BYTES, size_on_ipod
from redock.batches.store import Batch, Item
from redock.core import Redock
from redock.platform.words import COMPUTER


def next_steps(
    redock: Redock, batch: Batch, items: Sequence[Item], apps: Sequence[str]
) -> list[str]:
    """In the order to do them. Empty when the change isn't waiting for anything."""
    if batch.status not in CAN_CONTINUE:
        return []
    left = [item for item in items if item.selected and not item.settled(batch.target)]
    steps = [
        *_connections(redock, batch, left, apps),
        *_room(redock, batch, left),
    ]
    if any(item.message for item in left):
        steps.append("Read the reason beside each one below, and fix what you can.")
    steps.append(_choice(batch))
    return steps


def _connections(
    redock: Redock, batch: Batch, left: list[Item], apps: Sequence[str]
) -> list[str]:
    steps = []
    root = redock.library.root()
    if any(_uses_library(item, batch) for item in left) and (root is None or not root.online):
        steps.append("Connect the drive with your music.")
    if batch.target == "changed" and any(
        item.video and not Path(item.video["path"]).is_file() for item in left
    ):
        steps.append("Connect the drive with your videos.")
    if all(item.ipod_settled(batch.target) for item in left):
        return steps
    device = redock.ipod.device
    if device is None:
        steps.append("Connect your iPod with its cable, and wait until Redock shows it.")
    elif batch.device_id and device.device_id != batch.device_id:
        steps.append("This change is for another iPod. Connect that one instead.")
    if apps:
        steps.append(f"Close {' and '.join(apps)}, so nothing else changes the iPod.")
    return steps


def _uses_library(item: Item, batch: Batch) -> bool:
    if item.kind == "playlist" or item.video:
        return False
    return not item.library_settled(batch.target) or (
        item.kind == "ipod_add" and batch.target == "changed"
    )


def _room(redock: Redock, batch: Batch, left: list[Item]) -> list[str]:
    if batch.target != "changed":
        return []
    steps = []
    device = redock.ipod.device
    arriving = [item for item in left if item.kind in ("ipod_add", "add_song")]
    if device and arriving:
        short = sum(map(size_on_ipod, arriving)) + IPOD_SPARE_BYTES - device.free_bytes
        if short > 0:
            steps.append(f"Make {_size(short)} more room on the iPod.")
    if (short := redock.batches.short_for_videos(left)) > 0:
        steps.append(f"Free {_size(short)} on this {COMPUTER}, where videos are prepared.")
    root = redock.library.root()
    if (
        root
        and root.online
        and any(not item.library_settled("changed") for item in left)
        and (short := SPARE_BYTES - shutil.disk_usage(root.path).free) > 0
    ):
        steps.append(f"Free {_size(short)} on your music drive.")
    return steps


def _size(size: int) -> str:
    return f"{size / 1e9:.1f} GB" if size >= 1e9 else f"{max(1, -(-size // 10**6))} MB"


def _choice(batch: Batch) -> str:
    """Names the buttons as the page does."""
    if batch.target == "original":
        return "Choose Continue undoing."
    go_on = "Try again" if batch.status == "partial" else "Continue"
    if not batch.can_undo:
        return f"Choose {go_on}."
    return f"Choose {go_on} to finish, or Undo to take it all back."
