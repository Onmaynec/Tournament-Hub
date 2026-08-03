from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse
from prometheus_client import Counter

from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.database import Base, engine
from tournament_hub.presentation.routes import (
    delivery,
    discord_automation,
    exports,
    identities,
    live_matches,
    match_operations,
    matches,
    notifications,
    oauth,
    organizer_console,
    production,
    providers,
    reliability,
    seasons,
    slo,
    system,
    teams,
    tournaments,
    wizards,
)

settings = get_settings()
requests_total = Counter("tournament_hub_requests_total", "HTTP requests", ["method", "path"])


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.database_url.startswith("sqlite"):
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.11.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        default_response_class=ORJSONResponse,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def collect_metrics(request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        requests_total.labels(request.method, request.url.path).inc()
        return response

    app.include_router(system.router)
    app.include_router(tournaments.router)
    app.include_router(teams.router)
    app.include_router(identities.router)
    app.include_router(notifications.router)
    app.include_router(delivery.router)
    app.include_router(discord_automation.router)
    app.include_router(oauth.router)
    app.include_router(wizards.router)
    app.include_router(matches.router)
    app.include_router(match_operations.router)
    app.include_router(live_matches.router)
    app.include_router(production.router)
    app.include_router(reliability.router)
    app.include_router(providers.router)
    app.include_router(slo.router)
    app.include_router(organizer_console.router)
    app.include_router(seasons.router)
    app.include_router(exports.router)
    return app
