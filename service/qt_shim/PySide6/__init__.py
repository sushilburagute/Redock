"""A small stand-in for Qt, so the iOpenPod engine loads without it.

iOpenPod's playback package imports Qt as a side effect. Redock never plays audio
through it. Only the names the engine imports exist here; any other name fails,
which shows that an engine upgrade needs something new.
"""

__version__ = "0.0.0+redock.standin"


class Unavailable:
    """A type that can be named and subclassed, but not created."""

    def __init__(self, *_args: object, **_kwargs: object) -> None:
        raise NotImplementedError(
            f"{type(self).__name__} needs real Qt, which Redock doesn't use."
        )
