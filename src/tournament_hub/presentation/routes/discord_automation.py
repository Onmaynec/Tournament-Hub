from __future__ import annotations

import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.audit import add_audit_log
from tournament_hub.application.discord_automation import channel_name
from tournament_hub.domain.enums import (
    BracketStage,
    DiscordRoomStatus,
    IdentityPlatform,
    MatchStatus,
    RegistrationStatus,
    UserRole,
)
from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import (
    DiscordGuildConfig,
    DiscordMatchRoom,
    Match,
    Registration,
    Team,
    TeamMember,
    Tournament,
    User,
    UserIdentity,
)
from tournament_hub.presentation.dependencies import (
    bot_service_auth,
    current_user_id,
    organizer_claims,
    tournament_or_404,
)
from tournament_hub.presentation.schemas import (
    DiscordGuildConfigRead,
    DiscordGuildConfigUpsert,
    DiscordRolePlanRead,
    DiscordRoomPlan,
    DiscordRoomRegistration,
)

router = APIRouter(prefix="/api/v1")
settings = get_settings()


async def _config_or_404(session: AsyncSession, tournament_id: UUID) -> DiscordGuildConfig:
    config = await session.scalar(
        select(DiscordGuildConfig).where(DiscordGuildConfig.tournament_id == tournament_id)
    )
    if config is None:
        raise HTTPException(404, "Discord automation is not configured")
    return config


async def _discord_ids_for_teams(session: AsyncSession, team_ids: set[UUID]) -> list[str]:
    if not team_ids:
        return []
    user_ids = set(
        await session.scalars(select(TeamMember.user_id).where(TeamMember.team_id.in_(team_ids)))
    )
    if not user_ids:
        return []
    return list(
        await session.scalars(
            select(UserIdentity.external_id).where(
                UserIdentity.user_id.in_(user_ids),
                UserIdentity.platform == IdentityPlatform.DISCORD,
            )
        )
    )


async def _judge_discord_ids(session: AsyncSession) -> list[str]:
    judge_ids = set(
        await session.scalars(
            select(User.id).where(
                User.role.in_({UserRole.OWNER, UserRole.ORGANIZER, UserRole.JUDGE})
            )
        )
    )
    if not judge_ids:
        return []
    return list(
        await session.scalars(
            select(UserIdentity.external_id).where(
                UserIdentity.user_id.in_(judge_ids),
                UserIdentity.platform == IdentityPlatform.DISCORD,
            )
        )
    )


@router.get(
    "/tournaments/{tournament_id}/discord",
    response_model=DiscordGuildConfigRead,
)
async def get_discord_config(
    tournament_id: UUID,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(organizer_claims),
) -> DiscordGuildConfig:
    await tournament_or_404(session, tournament_id)
    return await _config_or_404(session, tournament_id)


@router.put(
    "/tournaments/{tournament_id}/discord",
    response_model=DiscordGuildConfigRead,
)
async def upsert_discord_config(
    tournament_id: UUID,
    payload: DiscordGuildConfigUpsert,
    user_id: UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(organizer_claims),
) -> DiscordGuildConfig:
    await tournament_or_404(session, tournament_id)
    config = await session.scalar(
        select(DiscordGuildConfig).where(DiscordGuildConfig.tournament_id == tournament_id)
    )
    if config is None:
        config = DiscordGuildConfig(tournament_id=tournament_id, **payload.model_dump())
        session.add(config)
        action = "discord.config.created"
    else:
        for key, value in payload.model_dump().items():
            setattr(config, key, value)
        action = "discord.config.updated"
    add_audit_log(
        session,
        action=action,
        actor_id=user_id,
        tournament_id=tournament_id,
        details={"guild_id": payload.guild_id},
    )
    await session.commit()
    await session.refresh(config)
    return config




@router.get(
    "/integrations/discord/tournaments/{tournament_id}/config",
    response_model=DiscordGuildConfigRead,
    dependencies=[Depends(bot_service_auth)],
)
async def integration_get_discord_config(
    tournament_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> DiscordGuildConfig:
    await tournament_or_404(session, tournament_id)
    return await _config_or_404(session, tournament_id)


@router.put(
    "/integrations/discord/tournaments/{tournament_id}/config",
    response_model=DiscordGuildConfigRead,
    dependencies=[Depends(bot_service_auth)],
)
async def integration_upsert_discord_config(
    tournament_id: UUID,
    payload: DiscordGuildConfigUpsert,
    session: AsyncSession = Depends(get_session),
) -> DiscordGuildConfig:
    await tournament_or_404(session, tournament_id)
    config = await session.scalar(
        select(DiscordGuildConfig).where(DiscordGuildConfig.tournament_id == tournament_id)
    )
    if config is None:
        config = DiscordGuildConfig(tournament_id=tournament_id, **payload.model_dump())
        session.add(config)
    else:
        for key, value in payload.model_dump().items():
            setattr(config, key, value)
    add_audit_log(
        session,
        action="discord.config.bot_synced",
        actor_id=None,
        tournament_id=tournament_id,
        details={"guild_id": payload.guild_id},
    )
    await session.commit()
    await session.refresh(config)
    return config


@router.post("/tournaments/{tournament_id}/discord/sync", status_code=202)
async def queue_discord_sync(
    tournament_id: UUID,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(organizer_claims),
) -> dict[str, int]:
    await tournament_or_404(session, tournament_id)
    await _config_or_404(session, tournament_id)
    matches = list(
        await session.scalars(
            select(Match).where(
                Match.tournament_id == tournament_id,
                Match.participant_a_id.is_not(None),
                Match.participant_b_id.is_not(None),
                Match.status.not_in({MatchStatus.CANCELLED}),
            )
        )
    )
    tasks = [{"action": "sync_roles", "tournament_id": str(tournament_id)}]
    tasks.extend({"action": "create_room", "match_id": str(match.id)} for match in matches)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        for task in tasks:
            await redis.rpush(settings.discord_automation_queue_name, json.dumps(task))
    finally:
        await redis.aclose()
    return {"queued": len(tasks)}




@router.post(
    "/integrations/discord/tournaments/{tournament_id}/sync",
    dependencies=[Depends(bot_service_auth)],
    status_code=202,
)
async def integration_queue_discord_sync(
    tournament_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> dict[str, int]:
    await tournament_or_404(session, tournament_id)
    await _config_or_404(session, tournament_id)
    matches = list(
        await session.scalars(
            select(Match).where(
                Match.tournament_id == tournament_id,
                Match.participant_a_id.is_not(None),
                Match.participant_b_id.is_not(None),
                Match.status.not_in({MatchStatus.CANCELLED}),
            )
        )
    )
    tasks = [{"action": "sync_roles", "tournament_id": str(tournament_id)}]
    tasks.extend({"action": "create_room", "match_id": str(match.id)} for match in matches)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        for task in tasks:
            await redis.rpush(settings.discord_automation_queue_name, json.dumps(task))
    finally:
        await redis.aclose()
    return {"queued": len(tasks)}


@router.post(
    "/integrations/discord/tasks/requeue",
    dependencies=[Depends(bot_service_auth)],
    status_code=202,
)
async def requeue_discord_task(task: dict[str, object]) -> dict[str, int]:
    attempt_value = task.get("attempts", 0)
    attempts = int(attempt_value) + 1 if isinstance(attempt_value, (str, int)) else 1
    if attempts > settings.delivery_max_attempts:
        return {"queued": 0}
    task["attempts"] = attempts
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        await redis.rpush(settings.discord_automation_queue_name, json.dumps(task))
    finally:
        await redis.aclose()
    return {"queued": 1}


@router.get(
    "/integrations/discord/tasks/next",
    dependencies=[Depends(bot_service_auth)],
)
async def next_discord_task() -> dict[str, object]:
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        raw = await redis.lpop(settings.discord_automation_queue_name)
    finally:
        await redis.aclose()
    return json.loads(raw) if raw else {}


@router.get(
    "/integrations/discord/matches/{match_id}/room-plan",
    response_model=DiscordRoomPlan,
    dependencies=[Depends(bot_service_auth)],
)
async def discord_room_plan(
    match_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> DiscordRoomPlan:
    match = await session.get(Match, match_id)
    if match is None:
        raise HTTPException(404, "Match not found")
    tournament = await session.get(Tournament, match.tournament_id)
    if tournament is None:
        raise HTTPException(404, "Tournament not found")
    config = await _config_or_404(session, tournament.id)
    teams = {
        team.id: team
        for team in await session.scalars(
            select(Team).where(
                Team.id.in_(
                    [
                        team_id
                        for team_id in (match.participant_a_id, match.participant_b_id)
                        if team_id is not None
                    ]
                )
            )
        )
    }
    team_ids = {item for item in (match.participant_a_id, match.participant_b_id) if item}
    room = await session.scalar(
        select(DiscordMatchRoom).where(DiscordMatchRoom.match_id == match.id)
    )
    team_a = teams.get(match.participant_a_id) if match.participant_a_id else None
    team_b = teams.get(match.participant_b_id) if match.participant_b_id else None
    return DiscordRoomPlan(
        match_id=match.id,
        tournament_id=tournament.id,
        tournament_name=tournament.name,
        match_number=match.number,
        channel_name=channel_name(
            match.number,
            team_a.tag if team_a else None,
            team_b.tag if team_b else None,
        ),
        guild_id=config.guild_id,
        category_id=config.category_id,
        archive_mode=config.archive_mode,
        participant_a_name=team_a.name if team_a else None,
        participant_b_name=team_b.name if team_b else None,
        participant_discord_ids=await _discord_ids_for_teams(session, team_ids),
        referee_discord_ids=await _judge_discord_ids(session),
        existing_channel_id=room.channel_id if room else None,
    )


@router.put(
    "/integrations/discord/matches/{match_id}/room",
    dependencies=[Depends(bot_service_auth)],
)
async def register_discord_room(
    match_id: UUID,
    payload: DiscordRoomRegistration,
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    match = await session.get(Match, match_id)
    if match is None:
        raise HTTPException(404, "Match not found")
    room = await session.scalar(
        select(DiscordMatchRoom).where(DiscordMatchRoom.match_id == match_id)
    )
    values = payload.model_dump()
    values["status"] = DiscordRoomStatus(payload.status)
    if room is None:
        room = DiscordMatchRoom(match_id=match_id, **values)
        session.add(room)
    else:
        for key, value in values.items():
            setattr(room, key, value)
    add_audit_log(
        session,
        action=f"discord.room.{payload.status}",
        actor_id=None,
        tournament_id=match.tournament_id,
        details={"match_id": match_id, "channel_id": payload.channel_id},
    )
    await session.commit()
    return {"id": str(room.id), "status": room.status.value}


@router.get(
    "/integrations/discord/tournaments/{tournament_id}/role-plan",
    response_model=DiscordRolePlanRead,
    dependencies=[Depends(bot_service_auth)],
)
async def discord_role_plan(
    tournament_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> DiscordRolePlanRead:
    await tournament_or_404(session, tournament_id)
    config = await _config_or_404(session, tournament_id)
    team_ids = set(
        await session.scalars(
            select(Registration.team_id).where(
                Registration.tournament_id == tournament_id,
                Registration.status == RegistrationStatus.APPROVED,
            )
        )
    )
    participants = await _discord_ids_for_teams(session, team_ids)
    judges = await _judge_discord_ids(session)
    final_matches = list(
        await session.scalars(
            select(Match)
            .where(
                Match.tournament_id == tournament_id,
                Match.bracket_stage.in_({BracketStage.GRAND_FINAL, BracketStage.RESET_FINAL}),
            )
            .order_by(Match.number.desc())
        )
    )
    decisive = next(
        (
            match
            for match in final_matches
            if match.status in {MatchStatus.COMPLETED, MatchStatus.TECHNICAL_WIN}
            and match.winner_id is not None
        ),
        None,
    )
    finalist_teams: set[UUID] = set()
    champion_teams: set[UUID] = set()
    if decisive is not None:
        finalist_teams = {
            team_id
            for team_id in (decisive.participant_a_id, decisive.participant_b_id)
            if team_id is not None
        }
        if decisive.winner_id is not None:
            champion_teams = {decisive.winner_id}
    return DiscordRolePlanRead(
        tournament_id=tournament_id,
        guild_id=config.guild_id,
        participant_role_id=config.participant_role_id,
        referee_role_id=config.referee_role_id,
        finalist_role_id=config.finalist_role_id,
        champion_role_id=config.champion_role_id,
        participants=participants,
        judges=judges,
        finalists=await _discord_ids_for_teams(session, finalist_teams),
        champions=await _discord_ids_for_teams(session, champion_teams),
    )
