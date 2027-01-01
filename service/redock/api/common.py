"""What every route can ask for."""

from typing import Annotated, cast

from fastapi import Depends, Request

from redock.core import Redock
from redock.security import MediaKey


def _redock(request: Request) -> Redock:
    return cast(Redock, request.app.state.redock)


def _media_key(request: Request) -> MediaKey:
    return cast(MediaKey, request.app.state.media_key)


App = Annotated[Redock, Depends(_redock)]
Key = Annotated[MediaKey, Depends(_media_key)]
