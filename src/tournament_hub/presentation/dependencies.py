from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.infrastructure.models import Tournament
from tournament_hub.infrastructure.security import decode_access_token

bearer = HTTPBearer(auto_error=False)


def current_claims(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> dict[str, object]:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    try:
        return decode_access_token(credentials.credentials)
    except ValueError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc


def organizer_claims(
    claims: dict[str, object] = Depends(current_claims),
) -> dict[str, object]:
    if claims.get("role") not in {"owner", "organizer"}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Organizer role required")
    return claims


async def tournament_or_404(session: AsyncSession, tournament_id: UUID) -> Tournament:
    tournament = await session.get(Tournament, tournament_id)
    if tournament is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tournament not found")
    return tournament
