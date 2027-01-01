"""Who may call the service.

The interface and the assistants hold different tokens for different doors: the interface
token opens `/api`, Claude's token opens `/mcp`, and neither opens the other. Claude's is
also Codex's, or any other assistant's the owner gives it to. That is
what makes "only you can approve" true, since approval only exists under `/api`.
"""

import hashlib
import hmac
import secrets
import time
from collections.abc import Callable

from starlette.datastructures import Headers, QueryParams
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from redock.config import Config

KEY_LIFETIME_SECONDS = 24 * 60 * 60
MEDIA_PREFIX = "/api/v1/media/"


def new_token() -> str:
    return secrets.token_urlsafe(32)


class MediaKey:
    """Lets <img> and <audio>, which can't send a token header, load covers and songs.

    It opens nothing but `MEDIA_PREFIX`, only for reading, and only for a day.
    """

    def __init__(self) -> None:
        self._key = secrets.token_bytes(32)

    def query(self) -> str:
        # Rounded up to the next hour, so a picture keeps its address and the browser
        # can cache it.
        expires = (int(time.time() + KEY_LIFETIME_SECONDS) // 3600 + 1) * 3600
        return f"expires={expires}&signature={self._digest(expires)}"

    def opens(self, path: str, query: QueryParams) -> bool:
        expires = query.get("expires", "")
        if not path.startswith(MEDIA_PREFIX):
            return False
        if not expires.isascii() or not expires.isdigit() or int(expires) < time.time():
            return False
        return hmac.compare_digest(
            query.get("signature", "").encode(), self._digest(int(expires)).encode()
        )

    def _digest(self, expires: int) -> str:
        return hmac.new(self._key, f"media {expires}".encode(), hashlib.sha256).hexdigest()


def _bearer(headers: Headers) -> str:
    scheme, _, value = headers.get("authorization", "").partition(" ")
    return value if scheme.lower() == "bearer" else ""


def _matches(given: str, expected: str) -> bool:
    return bool(expected) and hmac.compare_digest(given.encode(), expected.encode())


class AccessGuard:
    """Rejects anything that isn't the Redock app or Claude, before any route runs."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        config: Config,
        interface_token: str,
        claude_token: Callable[[], str],
        media_key: MediaKey,
    ) -> None:
        self._app = app
        self._config = config
        self._interface_token = interface_token
        self._claude_token = claude_token
        self._media_key = media_key

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            if scope["type"] == "lifespan":
                await self._app(scope, receive, send)
            return
        refusal = self._refusal(scope)
        if refusal is None:
            await self._app(scope, receive, send)
        else:
            status, detail = refusal
            await JSONResponse({"detail": detail}, status)(scope, receive, send)

    def _refusal(self, scope: Scope) -> tuple[int, str] | None:
        headers = Headers(scope=scope)
        path: str = scope["path"]
        # A web page can point its own domain at 127.0.0.1; its Host header gives it away.
        if headers.get("host", "") not in self._config.hosts:
            return 403, "Unexpected host."
        origin = headers.get("origin")
        if origin is not None and origin not in self._config.origins:
            return 403, "Unexpected origin."
        if path == "/mcp" or path.startswith("/mcp/"):
            if _matches(_bearer(headers), self._claude_token()):
                return None
            return 401, "The key is missing or has been replaced. Copy it again from Redock."
        if path.startswith("/api/"):
            # Preflight requests never carry a token and never reach a route.
            if scope["method"] == "OPTIONS":
                return None
            if _matches(_bearer(headers), self._interface_token):
                return None
            if scope["method"] == "GET" and self._media_key.opens(
                path, QueryParams(scope["query_string"])
            ):
                return None
            return 401, "This address only answers the Redock app."
        return 404, "Not found."
