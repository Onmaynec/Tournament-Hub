from uuid import UUID

from fastapi import Cookie, Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.models import Tournament
from tournament_hub.infrastructure.security import decode_access_token

bearer = HTTPBearer(auto_error=False)
settings = get_settings()


def current_claims(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    th_access: str | None = Cookie(default=None),
) -> dict[str, object]:
    token = credentials.credentials if credentials is not None else th_access
    if token is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    try:
        return decode_access_token(token)
    except ValueError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc


def current_user_id(claims: dict[str, object] = Depends(current_claims)) -> UUID:
    subject = claims.get("sub")
    if not isinstance(subject, str):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token subject is missing")
    try:
        return UUID(subject)
    except ValueError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token subject is invalid") from exc


def organizer_claims(
    claims: dict[str, object] = Depends(current_claims),
) -> dict[str, object]:
    if claims.get("role") not in {"owner", "organizer"}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Organizer role required")
    return claims


def bot_service_auth(x_bot_service_token: str | None = Header(default=None)) -> None:
    if not settings.bot_service_token or x_bot_service_token != settings.bot_service_token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid bot service token")


async def tournament_or_404(session: AsyncSession, tournament_id: UUID) -> Tournament:
    tournament = await session.get(Tournament, tournament_id)
    if tournament is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tournament not found")
    return tournament
