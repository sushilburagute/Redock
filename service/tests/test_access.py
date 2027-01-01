import pytest
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from redock.config import Config
from redock.security import AccessGuard, LinkSigner

INTERFACE = "interface-token-for-tests"
CLAUDE = "claude-token-for-tests"
CONFIG = Config(port=47600)
signer = LinkSigner()


@pytest.fixture
def client() -> TestClient:
    async def ok(_request: object) -> PlainTextResponse:
        return PlainTextResponse("ok")

    inner = Starlette(
        routes=[
            Route("/api/v1/thing", ok, methods=["GET", "POST"]),
            Route("/api/v1/other", ok),
            Route("/mcp", ok, methods=["GET", "POST"]),
        ]
    )
    guard = AccessGuard(
        inner,
        config=CONFIG,
        interface_token=INTERFACE,
        claude_token=lambda: CLAUDE,
        signer=signer,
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
        signer=signer,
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


def test_signed_links_open_one_address_for_reading(client: TestClient) -> None:
    link = signer.sign("/api/v1/thing")
    assert client.get(link).status_code == 200
    assert client.post(link).status_code == 401
    assert client.get(link.replace("thing", "other")).status_code == 401
    assert client.get(link[:-1] + ("0" if link[-1] != "0" else "1")).status_code == 401
    assert client.get("/api/v1/thing?expires=1&signature=x").status_code == 401
    assert client.get("/api/v1/thing?expires=²&signature=x").status_code == 401
