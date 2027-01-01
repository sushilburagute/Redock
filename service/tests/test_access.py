import pytest
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from redock.config import Config
from redock.security import AccessGuard, MediaKey

INTERFACE = "interface-token-for-tests"
CLAUDE = "claude-token-for-tests"
CONFIG = Config(port=47600)
media_key = MediaKey()


@pytest.fixture
def client() -> TestClient:
    async def ok(_request: object) -> PlainTextResponse:
        return PlainTextResponse("ok")

    inner = Starlette(
        routes=[
            Route("/api/v1/thing", ok, methods=["GET", "POST"]),
            Route("/api/v1/media/1/audio", ok, methods=["GET", "POST"]),
            Route("/mcp", ok, methods=["GET", "POST"]),
        ]
    )
    guard = AccessGuard(
        inner,
        config=CONFIG,
        interface_token=INTERFACE,
        claude_token=lambda: CLAUDE,
        media_key=media_key,
    )
    return TestClient(guard, base_url="http://127.0.0.1:47600")


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_each_token_opens_only_its_own_door(client: TestClient) -> None:
    assert client.get("/api/v1/thing", headers=bearer(INTERFACE)).status_code == 200
    assert client.get("/api/v1/thing", headers=bearer(CLAUDE)).status_code == 401
    assert client.get("/mcp", headers=bearer(CLAUDE)).status_code == 200
    assert client.get("/mcp", headers=bearer(INTERFACE)).status_code == 401
    assert client.get("/api/v1/thing").status_code == 401
    assert client.get("/mcp").status_code == 401


def test_an_unset_claude_token_matches_nothing() -> None:
    guard = AccessGuard(
        Starlette(),
        config=CONFIG,
        interface_token=INTERFACE,
        claude_token=lambda: "",
        media_key=media_key,
    )
    client = TestClient(guard, base_url="http://127.0.0.1:47600")
    assert client.get("/mcp", headers={"Authorization": "Bearer "}).status_code == 401


@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1:9999", "evil.example:47600"])
def test_other_hosts_are_refused(client: TestClient, host: str) -> None:
    response = client.get("/api/v1/thing", headers={**bearer(INTERFACE), "Host": host})
    assert response.status_code == 403


def test_other_origins_are_refused(client: TestClient) -> None:
    for origin, expected in [
        ("http://tauri.localhost", 200),
        ("https://evil.example", 403),
        ("null", 403),
        ("http://localhost:1420", 403),  # only allowed with --dev
    ]:
        response = client.get("/api/v1/thing", headers={**bearer(INTERFACE), "Origin": origin})
        assert response.status_code == expected, origin


def test_the_media_key_only_reads_covers_and_songs(client: TestClient) -> None:
    query = media_key.query()
    assert client.get(f"/api/v1/media/1/audio?{query}").status_code == 200
    assert client.post(f"/api/v1/media/1/audio?{query}").status_code == 401
    assert client.get(f"/api/v1/thing?{query}").status_code == 401
    assert client.get(f"/mcp?{query}").status_code == 401
    other = MediaKey().query()
    assert client.get(f"/api/v1/media/1/audio?{other}").status_code == 401
    for bad in ("expires=1&signature=x", "expires=²&signature=x", ""):
        assert client.get(f"/api/v1/media/1/audio?{bad}").status_code == 401
