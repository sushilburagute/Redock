"""Builds the service."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp

from redock import __version__
from redock.api.routes import router
from redock.config import Config
from redock.security import AccessGuard, LinkSigner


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


def build_app(config: Config, interface_token: str) -> ASGIApp:
    signer = LinkSigner()
    guarded = AccessGuard(
        build_api(),
        config=config,
        interface_token=interface_token,
        claude_token=lambda: "",
        signer=signer,
    )
    return CORSMiddleware(
        guarded,
        allow_origins=list(config.origins),
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
