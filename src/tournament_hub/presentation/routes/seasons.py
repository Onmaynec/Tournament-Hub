from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.domain.enums import SeasonStatus
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import RatingHistory, Season, Team, Tournament
from tournament_hub.presentation.dependencies import organizer_claims
from tournament_hub.presentation.schemas import SeasonCreate, SeasonRead

router = APIRouter(prefix="/api/v1")


@router.get("/seasons", response_model=list[SeasonRead])
async def list_seasons(session: AsyncSession = Depends(get_session)) -> list[Season]:
    return list(await session.scalars(select(Season).order_by(Season.starts_at.desc())))


@router.post("/seasons", response_model=SeasonRead, status_code=201)
async def create_season(
    payload: SeasonCreate,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(organizer_claims),
) -> Season:
    season = Season(**payload.model_dump())
    session.add(season)
    await session.commit()
    await session.refresh(season)
    return season


@router.post("/seasons/{season_id}/{action}", response_model=SeasonRead)
async def change_season_status(
    season_id: UUID,
    action: str,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(organizer_claims),
) -> Season:
    season = await session.get(Season, season_id)
    if season is None:
        raise HTTPException(404, "Season not found")
    targets = {"start": SeasonStatus.ACTIVE, "complete": SeasonStatus.COMPLETED}
    target = targets.get(action)
    if target is None:
        raise HTTPException(404, "Unknown season action")
    if season.status == SeasonStatus.COMPLETED:
        raise HTTPException(409, "Completed season cannot be changed")
    season.status = target
    await session.commit()
    return season


@router.get("/seasons/{season_id}/leaderboard")
async def season_leaderboard(
    season_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, object]]:
    if await session.get(Season, season_id) is None:
        raise HTTPException(404, "Season not found")
    query = (
        select(
            Team.id,
            Team.name,
            func.sum(RatingHistory.delta).label("rating_delta"),
            func.count(RatingHistory.id).label("matches"),
        )
        .join(RatingHistory, RatingHistory.team_id == Team.id)
        .where(RatingHistory.season_id == season_id)
        .group_by(Team.id, Team.name)
        .order_by(func.sum(RatingHistory.delta).desc(), Team.name)
    )
    rows = (await session.execute(query)).all()
    return [
        {
            "position": index,
            "team_id": str(row.id),
            "name": row.name,
            "rating_delta": int(row.rating_delta or 0),
            "matches": int(row.matches or 0),
        }
        for index, row in enumerate(rows, start=1)
    ]


@router.get("/seasons/{season_id}/tournaments")
async def season_tournaments(
    season_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[dict[str, object]]:
    tournaments = await session.scalars(
        select(Tournament)
        .where(Tournament.season_id == season_id)
        .order_by(Tournament.created_at.desc())
    )
    return [
        {
            "id": str(tournament.id),
            "name": tournament.name,
            "slug": tournament.slug,
            "status": tournament.status,
            "format": tournament.format,
        }
        for tournament in tournaments
    ]
