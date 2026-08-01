from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.brackets import BracketGenerator
from tournament_hub.application.matches import (
    progress_completed_match,
    settle_automatic_progression,
)
from tournament_hub.application.standings import StandingMatch, StandingsService
from tournament_hub.application.state import ensure_transition
from tournament_hub.domain.enums import MatchStatus, RegistrationStatus, TournamentStatus
from tournament_hub.infrastructure.config import get_settings
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import (
    DiscordGuildConfig,
    Match,
    Registration,
    Team,
    Tournament,
)
from tournament_hub.presentation.dependencies import (
    current_claims,
    organizer_claims,
    tournament_or_404,
)
from tournament_hub.presentation.realtime import hub
from tournament_hub.presentation.schemas import (
    MatchRead,
    PublicTournamentRead,
    RegistrationCreate,
    RegistrationRead,
    StandingRead,
    TournamentCreate,
    TournamentRead,
)

router = APIRouter(prefix="/api/v1")
settings = get_settings()


@router.get("/tournaments", response_model=list[TournamentRead])
async def list_tournaments(session: AsyncSession = Depends(get_session)) -> list[Tournament]:
    query = select(Tournament).order_by(Tournament.created_at.desc())
    return list(await session.scalars(query))


@router.post("/tournaments", response_model=TournamentRead, status_code=201)
async def create_tournament(
    payload: TournamentCreate,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(organizer_claims),
) -> Tournament:
    tournament = Tournament(**payload.model_dump())
    session.add(tournament)
    await session.commit()
    await session.refresh(tournament)
    return tournament


@router.post("/tournaments/{tournament_id}/{action}", response_model=TournamentRead)
async def change_state(
    tournament_id: UUID,
    action: str,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(organizer_claims),
) -> Tournament:
    targets = {
        "open-registration": TournamentStatus.REGISTRATION_OPEN,
        "close-registration": TournamentStatus.REGISTRATION_CLOSED,
        "start": TournamentStatus.ACTIVE,
        "complete": TournamentStatus.COMPLETED,
    }
    target = targets.get(action)
    if target is None:
        raise HTTPException(404, "Unknown tournament action")
    tournament = await tournament_or_404(session, tournament_id)
    if target == TournamentStatus.COMPLETED:
        unfinished = await session.scalar(
            select(Match.id)
            .where(
                Match.tournament_id == tournament_id,
                Match.status.not_in(
                    {
                        MatchStatus.COMPLETED,
                        MatchStatus.TECHNICAL_WIN,
                        MatchStatus.CANCELLED,
                    }
                ),
            )
            .limit(1)
        )
        if unfinished is not None:
            raise HTTPException(409, "Tournament has unfinished matches")
    ensure_transition(tournament.status, target)
    tournament.status = target
    await session.commit()
    await hub.publish(tournament_id, "tournament.updated", {"status": target})
    return tournament


@router.post(
    "/tournaments/{tournament_id}/registrations",
    response_model=RegistrationRead,
    status_code=201,
)
async def register_team(
    tournament_id: UUID,
    payload: RegistrationCreate,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(current_claims),
) -> Registration:
    tournament = await tournament_or_404(session, tournament_id)
    if tournament.status != TournamentStatus.REGISTRATION_OPEN:
        raise HTTPException(409, "Registration is closed")
    existing = await session.scalar(
        select(Registration).where(
            Registration.tournament_id == tournament_id,
            Registration.team_id == payload.team_id,
        )
    )
    if existing is not None:
        raise HTTPException(409, "Team is already registered")
    registrations_count = await session.scalar(
        select(func.count(Registration.id)).where(Registration.tournament_id == tournament_id)
    )
    if (registrations_count or 0) >= tournament.max_participants:
        raise HTTPException(409, "Tournament participant limit reached")
    if await session.get(Team, payload.team_id) is None:
        raise HTTPException(404, "Team not found")
    registration = Registration(tournament_id=tournament_id, team_id=payload.team_id)
    session.add(registration)
    await session.commit()
    await session.refresh(registration)
    await hub.publish(tournament_id, "registration.created", {"id": str(registration.id)})
    return registration


@router.post(
    "/tournaments/{tournament_id}/registrations/{registration_id}/{action}",
    response_model=RegistrationRead,
)
async def update_registration(
    tournament_id: UUID,
    registration_id: UUID,
    action: str,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(current_claims),
) -> Registration:
    registration = await session.get(Registration, registration_id)
    if registration is None or registration.tournament_id != tournament_id:
        raise HTTPException(404, "Registration not found")
    if action == "approve":
        registration.status = RegistrationStatus.APPROVED
    elif action == "reject":
        registration.status = RegistrationStatus.REJECTED
    elif action == "check-in" and registration.status == RegistrationStatus.APPROVED:
        registration.checked_in = True
    else:
        raise HTTPException(409, "Action is not available")
    await session.commit()
    return registration


@router.post(
    "/tournaments/{tournament_id}/generate-bracket",
    response_model=list[MatchRead],
)
async def generate_bracket(
    tournament_id: UUID,
    random_seed: int = 2026,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(organizer_claims),
) -> list[Match]:
    tournament = await tournament_or_404(session, tournament_id)
    if await session.scalar(select(Match.id).where(Match.tournament_id == tournament_id).limit(1)):
        raise HTTPException(409, "Bracket already exists")
    if tournament.status == TournamentStatus.REGISTRATION_OPEN:
        tournament.status = TournamentStatus.REGISTRATION_CLOSED
    if tournament.status != TournamentStatus.REGISTRATION_CLOSED:
        raise HTTPException(409, "Close registration first")

    registrations = list(
        await session.scalars(
            select(Registration).where(
                Registration.tournament_id == tournament_id,
                Registration.status == RegistrationStatus.APPROVED,
            )
        )
    )
    if len(registrations) < 2:
        raise HTTPException(409, "At least two approved teams are required")
    teams = {
        team.id: team
        for team in await session.scalars(
            select(Team).where(Team.id.in_([item.team_id for item in registrations]))
        )
    }
    if len(teams) != len(registrations):
        raise HTTPException(409, "One or more registered teams no longer exist")

    generator = BracketGenerator()
    seeded = generator.seed(
        tournament.format,
        [(item.team_id, teams[item.team_id].name) for item in registrations],
        random_seed=random_seed,
    )
    seed_by_team = {item.id: item.seed for item in seeded}
    for registration in registrations:
        registration.seed = seed_by_team[registration.team_id]

    matches: dict[int, Match] = {}
    bye_matches: list[Match] = []
    for node in generator.generate(tournament.format, seeded):
        status = MatchStatus.READY if node.slot_a and node.slot_b else MatchStatus.PENDING
        match = Match(
            tournament_id=tournament_id,
            number=node.number,
            round_number=node.round_number,
            bracket_stage=node.bracket_stage,
            series_format=tournament.default_series_format,
            participant_a_id=node.slot_a,
            participant_b_id=node.slot_b,
            next_match_number=node.next_match_number,
            next_slot=node.next_slot,
            loser_next_match_number=node.loser_next_match_number,
            loser_next_slot=node.loser_next_slot,
            status=status,
        )
        if node.is_bye and node.slot_a:
            match.winner_id = node.slot_a
            match.status = MatchStatus.TECHNICAL_WIN
            bye_matches.append(match)
        session.add(match)
        matches[node.number] = match

    await session.flush()
    for match in bye_matches:
        await progress_completed_match(session, match)
    await settle_automatic_progression(session, tournament_id)

    tournament.status = TournamentStatus.BRACKET_READY
    await session.commit()
    result = sorted(matches.values(), key=lambda item: item.number)
    await hub.publish(
        tournament_id,
        "bracket.generated",
        {"matches": len(result), "format": tournament.format},
    )
    discord_config = await session.scalar(
        select(DiscordGuildConfig.id).where(
            DiscordGuildConfig.tournament_id == tournament_id,
            DiscordGuildConfig.enabled.is_(True),
        )
    )
    if discord_config is not None:
        redis = Redis.from_url(settings.redis_url, decode_responses=True)
        try:
            for match in result:
                if match.participant_a_id is not None and match.participant_b_id is not None:
                    await redis.rpush(
                        settings.discord_automation_queue_name,
                        '{"action":"create_room","match_id":"' + str(match.id) + '"}',
                    )
            await redis.rpush(
                settings.discord_automation_queue_name,
                '{"action":"sync_roles","tournament_id":"' + str(tournament_id) + '"}',
            )
        except Exception:
            pass
        finally:
            await redis.aclose()
    return result


@router.get("/tournaments/{tournament_id}/bracket", response_model=list[MatchRead])
async def get_bracket(
    tournament_id: UUID, session: AsyncSession = Depends(get_session)
) -> list[Match]:
    await tournament_or_404(session, tournament_id)
    query = select(Match).where(Match.tournament_id == tournament_id).order_by(Match.number)
    return list(await session.scalars(query))


@router.get("/tournaments/{tournament_id}/standings", response_model=list[StandingRead])
async def get_standings(
    tournament_id: UUID, session: AsyncSession = Depends(get_session)
) -> list[StandingRead]:
    await tournament_or_404(session, tournament_id)
    registrations = list(
        await session.scalars(
            select(Registration).where(
                Registration.tournament_id == tournament_id,
                Registration.status == RegistrationStatus.APPROVED,
            )
        )
    )
    team_ids = [registration.team_id for registration in registrations]
    teams = {
        team.id: team.name
        for team in await session.scalars(select(Team).where(Team.id.in_(team_ids)))
    }
    completed = list(
        await session.scalars(
            select(Match).where(
                Match.tournament_id == tournament_id,
                Match.status.in_({MatchStatus.COMPLETED, MatchStatus.TECHNICAL_WIN}),
                Match.participant_a_id.is_not(None),
                Match.participant_b_id.is_not(None),
                Match.score_a.is_not(None),
                Match.score_b.is_not(None),
            )
        )
    )
    rows = StandingsService().calculate(
        teams,
        [
            StandingMatch(
                participant_a_id=match.participant_a_id,
                participant_b_id=match.participant_b_id,
                score_a=match.score_a,
                score_b=match.score_b,
            )
            for match in completed
            if match.participant_a_id
            and match.participant_b_id
            and match.score_a is not None
            and match.score_b is not None
        ],
    )
    return [
        StandingRead(
            position=index,
            participant_id=row.participant_id,
            name=row.name,
            played=row.played,
            wins=row.wins,
            draws=row.draws,
            losses=row.losses,
            score_for=row.score_for,
            score_against=row.score_against,
            score_difference=row.score_difference,
            points=row.points,
        )
        for index, row in enumerate(rows, start=1)
    ]


@router.get("/public/tournaments/{slug}", response_model=PublicTournamentRead)
async def public_tournament(
    slug: str, session: AsyncSession = Depends(get_session)
) -> PublicTournamentRead:
    tournament = await session.scalar(select(Tournament).where(Tournament.slug == slug))
    if tournament is None:
        raise HTTPException(404, "Tournament not found")
    matches = list(
        await session.scalars(
            select(Match).where(Match.tournament_id == tournament.id).order_by(Match.number)
        )
    )
    registrations = await session.scalar(
        select(func.count(Registration.id)).where(
            Registration.tournament_id == tournament.id,
            Registration.status == RegistrationStatus.APPROVED,
        )
    )
    standings = await get_standings(tournament.id, session)
    return PublicTournamentRead(
        **TournamentRead.model_validate(tournament).model_dump(),
        registrations=registrations or 0,
        matches=[MatchRead.model_validate(match) for match in matches],
        standings=standings,
    )
