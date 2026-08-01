from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from fastapi.responses import PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import User
from tournament_hub.infrastructure.security import create_access_token
from tournament_hub.presentation.realtime import hub
from tournament_hub.presentation.schemas import DevTokenRequest, TokenResponse, UserCreate, UserRead

router = APIRouter()
settings = get_settings()


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}


@router.get("/ready")
async def ready(session: AsyncSession = Depends(get_session)) -> dict[str, str]:
    await session.execute(select(1))
    return {"status": "ready"}


@router.get("/metrics", response_class=PlainTextResponse)
async def metrics() -> PlainTextResponse:
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.post("/api/v1/users", response_model=UserRead, status_code=201)
async def create_user(payload: UserCreate, session: AsyncSession = Depends(get_session)) -> User:
    user = User(**payload.model_dump())
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@router.post("/api/v1/auth/dev-token", response_model=TokenResponse)
async def dev_token(payload: DevTokenRequest) -> TokenResponse:
    if settings.app_env == "production":
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return TokenResponse(access_token=create_access_token(payload.user_id, payload.role))


@router.websocket("/api/v1/ws/tournaments/{tournament_id}")
async def tournament_socket(socket: WebSocket, tournament_id: UUID) -> None:
    await hub.connect(tournament_id, socket)
    try:
        while True:
            await socket.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(tournament_id, socket)
