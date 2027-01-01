"""Builds the service."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mcp.server.transport_security import TransportSecuritySettings
from starlette.types import ASGIApp

from redock import __version__
from redock.api.routes import router
from redock.core import Redock
from redock.logs import RequestLog
from redock.mcp.tools import build_mcp
from redock.security import AccessGuard, MediaKey


def build_api() -> FastAPI:
    api = FastAPI(
        title="Redock",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        # Stable, readable names for the generated TypeScript client.
        generate_unique_id_function=lambda route: route.name,
    )
    api.include_router(router, prefix="/api/v1")
    return api


def build_app(redock: Redock, interface_token: str) -> ASGIApp:
    config = redock.config
    media_key = MediaKey()
    mcp = build_mcp(redock)
    mcp_app = mcp.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=sorted(config.hosts), allowed_origins=[]
        ),
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        redock.start()
        async with mcp.session_manager.run():
            yield
        redock.close()

    api = build_api()
    api.router.lifespan_context = lifespan
    api.state.redock = redock
    api.state.media_key = media_key
    api.router.routes.extend(mcp_app.routes)

    guarded = AccessGuard(
        api,
        config=config,
        interface_token=interface_token,
        claude_token=redock.claude_token,
        media_key=media_key,
    )
    return CORSMiddleware(
        RequestLog(guarded),
        allow_origins=list(config.origins),
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
