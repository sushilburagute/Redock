"""Careful requests to the music databases: slow, bounded, HTTPS only, and saved on disk."""

import gzip
import hashlib
import threading
import time
import zlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from uuid import uuid4

import httpx

from redock import __version__

ATTEMPTS = 5
LONGEST_WAIT = 60.0
"""A server that asks for longer than this gets left alone, and the owner is told."""
LONGEST_ANSWER = 90.0
MAX_REDIRECTS = 4
DAY = 24 * 60 * 60
KEEP_FOUND = 90 * DAY
KEEP_NOTHING = 14 * DAY


class MetadataError(Exception):
    """An online lookup that didn't work, in words the owner can act on."""


class TooLargeError(Exception):
    pass


class Limiter:
    """Spaces out requests to one service, however many threads ask."""

    def __init__(
        self, interval: float, clock: Callable[[], float], sleep: Callable[[float], None]
    ) -> None:
        self._interval = interval
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._next = clock()

    def wait(self) -> None:
        while True:
            with self._lock:
                now = self._clock()
                left = self._next - now
                if left <= 1e-6:
                    self._next = now + self._interval
                    return
            self._sleep(left)

    def pause(self, seconds: float) -> None:
        with self._lock:
            self._next = max(self._next, self._clock() + seconds)


@dataclass(frozen=True, slots=True)
class Service:
    name: str
    """As the owner knows it, for messages."""
    host: str
    limiter: Limiter
    redirects_to: str = ""
    """A host that it may send Redock to, with its subdomains. Empty allows none."""

    def allows(self, url: httpx.URL) -> bool:
        target = self.redirects_to
        return (
            url.scheme == "https"
            and url.port in (None, 443)
            and not url.userinfo
            and (
                url.host == self.host
                or bool(target and (url.host == target or url.host.endswith(f".{target}")))
            )
        )


@dataclass(frozen=True, slots=True)
class Answer:
    status: int
    body: bytes
    host: str


class Web:
    def __init__(
        self,
        transport: httpx.BaseTransport | None,
        clock: Callable[[], float],
    ) -> None:
        self._clock = clock
        self._client = httpx.Client(
            transport=transport,
            timeout=httpx.Timeout(20, connect=10),
            follow_redirects=False,
            headers={"User-Agent": f"Redock/{__version__}"},
        )

    def close(self) -> None:
        self._client.close()

    def send(
        self,
        service: Service,
        url: str,
        *,
        max_bytes: int,
        params: Mapping[str, str] | None = None,
        form: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> Answer:
        """Send one request, trying again while the service is busy or can't be reached."""
        problem = ""
        for attempt in range(ATTEMPTS):
            service.limiter.wait()
            backoff = 2.0 * 2**attempt
            try:
                answer, asked = self._once(service, url, max_bytes, params, form, headers)
            except (httpx.TransportError, httpx.DecodingError):
                # Not chained: httpx's text can hold the address, which holds song names.
                problem = (
                    f"Redock couldn't reach {service.name}. "
                    "Check your internet connection and try again."
                )
            else:
                if answer.status not in (429, 500, 502, 503, 504):
                    return answer
                problem = f"{service.name} is busy right now. Try again in a few minutes."
                if asked > LONGEST_WAIT:
                    service.limiter.pause(LONGEST_WAIT)
                    break
                # MusicBrainz asks for 1 second even when it stays busy for longer.
                backoff = max(backoff, asked)
            service.limiter.pause(backoff)
        raise MetadataError(problem)

    def _once(
        self,
        service: Service,
        url: str,
        max_bytes: int,
        params: Mapping[str, str] | None,
        form: Mapping[str, str] | None,
        headers: Mapping[str, str] | None,
    ) -> tuple[Answer, float]:
        target = httpx.URL(url, params=params) if params else httpx.URL(url)
        for _ in range(MAX_REDIRECTS + 1):
            if not service.allows(target):
                break
            started = self._clock()
            with self._client.stream(
                "GET" if form is None else "POST", target, data=form, headers=headers
            ) as response:
                if response.is_redirect and service.redirects_to:
                    target = _next_address(target, response.headers.get("Location", ""))
                    continue
                if response.is_redirect:
                    break
                body = bytearray()
                for chunk in response.iter_bytes(64 * 1024):
                    body += chunk
                    if len(body) > max_bytes:
                        raise TooLargeError
                    if self._clock() - started > LONGEST_ANSWER:
                        raise httpx.ReadTimeout("The answer took too long")
                asked = _seconds(response.headers.get("Retry-After", ""))
                return Answer(response.status_code, bytes(body), target.host), asked
        raise MetadataError(
            f"{service.name} sent Redock to an address it doesn't trust, so it stopped. "
            "Try again later."
        )


def _next_address(current: httpx.URL, location: str) -> httpx.URL:
    try:
        url = current.join(location)
    except (httpx.InvalidURL, ValueError):
        return httpx.URL("")
    # Cover Art Archive's own examples redirect to http, and the same address works as https.
    return url.copy_with(scheme="https") if url.scheme == "http" and not url.port else url


def _seconds(retry_after: str) -> float:
    """Retry-After is a number of seconds or a date."""
    text = retry_after.strip()
    if text.isascii() and text.isdigit():
        return float(text[:9])
    try:
        when = parsedate_to_datetime(text)
    except (ValueError, IndexError, TypeError):
        return 0.0
    when = when if when.tzinfo else when.replace(tzinfo=UTC)
    return max(0.0, (when - datetime.now(UTC)).total_seconds())


class Cache:
    """Answers saved by question. An empty file means the service had nothing.

    A cache that can't be read or written only costs another request.
    """

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def read(self, question: str) -> bytes | None:
        path = self._path(question)
        try:
            data = path.read_bytes()
            age = time.time() - path.stat().st_mtime
            # A time in the future means the clock was changed.
            if age > -60 and age < (KEEP_FOUND if data else KEEP_NOTHING):
                return gzip.decompress(data) if data else b""
        except (OSError, EOFError, zlib.error):
            pass
        return None

    def write(self, question: str, answer: bytes) -> None:
        path = self._path(question)
        partial = path.with_name(f"{path.name}.{uuid4().hex}.tmp")
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            partial.write_bytes(gzip.compress(answer, 6) if answer else b"")
            partial.replace(path)
        except OSError:
            try:
                partial.unlink(missing_ok=True)
            except OSError:
                return

    def _path(self, question: str) -> Path:
        return self._folder / hashlib.sha256(question.encode("utf-8", "replace")).hexdigest()
