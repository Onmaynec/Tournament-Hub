from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.audit import add_audit_log
from tournament_hub.domain.enums import IdentityPlatform, TeamMemberRole, UserRole
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import Team, TeamMember, Tournament, User, UserIdentity
from tournament_hub.presentation.dependencies import bot_service_auth
from tournament_hub.presentation.schemas import (
    IntegrationTeamCreate,
    IntegrationTournamentCreate,
    TeamRead,
    TournamentRead,
)

router = APIRouter(prefix="/api/v1", dependencies=[Depends(bot_service_auth)])


async def _integration_user(
    session: AsyncSession,
    *,
    platform: IdentityPlatform,
    external_id: str,
    username: str | None,
    display_name: str,
) -> User:
    identity = await session.scalar(
        select(UserIdentity).where(
            UserIdentity.platform == platform,
            UserIdentity.external_id == external_id,
        )
    )
    if identity is not None:
        user = await session.get(User, identity.user_id)
        if user is None:
            raise HTTPException(409, "Linked user is missing")
        identity.username = username
        return user
    user = User(display_name=display_name, role=UserRole.PLAYER)
    session.add(user)
    await session.flush()
    session.add(
        UserIdentity(
            user_id=user.id,
            platform=platform,
            external_id=external_id,
            username=username,
        )
    )
    return user


@router.post("/integrations/wizards/teams", response_model=TeamRead, status_code=201)
async def create_team_from_wizard(
    payload: IntegrationTeamCreate,
    session: AsyncSession = Depends(get_session),
) -> Team:
    user = await _integration_user(
        session,
        platform=payload.platform,
        external_id=payload.external_id,
        username=payload.username,
        display_name=payload.display_name,
    )
    if await session.scalar(select(Team.id).where(Team.name == payload.name)):
        raise HTTPException(409, "Team name is already used")
    if await session.scalar(select(Team.id).where(Team.tag == payload.tag)):
        raise HTTPException(409, "Team tag is already used")
    team = Team(
        name=payload.name,
        tag=payload.tag,
        captain_id=user.id,
        max_members=payload.max_members,
        max_substitutes=payload.max_substitutes,
    )
    session.add(team)
    await session.flush()
    session.add(
        TeamMember(
            team_id=team.id,
            user_id=user.id,
            role=TeamMemberRole.CAPTAIN,
            is_substitute=False,
        )
    )
    add_audit_log(
        session,
        action="wizard.team.created",
        actor_id=user.id,
        details={"team_id": team.id, "platform": payload.platform},
    )
    await session.commit()
    await session.refresh(team)
    return team


@router.post(
    "/integrations/wizards/tournaments",
    response_model=TournamentRead,
    status_code=201,
)
async def create_tournament_from_wizard(
    payload: IntegrationTournamentCreate,
    session: AsyncSession = Depends(get_session),
) -> Tournament:
    user = await _integration_user(
        session,
        platform=payload.platform,
        external_id=payload.external_id,
        username=payload.username,
        display_name=payload.display_name,
    )
    if user.role not in {UserRole.OWNER, UserRole.ORGANIZER}:
        raise HTTPException(403, "Organizer role is required")
    if await session.scalar(select(Tournament.id).where(Tournament.slug == payload.slug)):
        raise HTTPException(409, "Tournament slug is already used")
    tournament = Tournament(
        name=payload.name,
        slug=payload.slug,
        game=payload.game,
        format=payload.format,
        max_participants=payload.max_participants,
        description=payload.description,
        organizer_id=user.id,
    )
    session.add(tournament)
    add_audit_log(
        session,
        action="wizard.tournament.created",
        actor_id=user.id,
        tournament_id=tournament.id,
        details={"platform": payload.platform},
    )
    await session.commit()
    await session.refresh(tournament)
    return tournament
