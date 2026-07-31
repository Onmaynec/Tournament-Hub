from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.state import ensure_transition
from tournament_hub.domain.brackets import SingleEliminationGenerator
from tournament_hub.domain.enums import MatchStatus, RegistrationStatus, TournamentStatus
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import Match, Registration, Team, Tournament
from tournament_hub.presentation.dependencies import (
    current_claims,
    organizer_claims,
    tournament_or_404,
)
from tournament_hub.presentation.realtime import hub
from tournament_hub.presentation.schemas import (
    MatchRead,
    RegistrationCreate,
    RegistrationRead,
    TeamCreate,
    TeamRead,
    TournamentCreate,
    TournamentRead,
)

router = APIRouter(prefix="/api/v1")


@router.get("/teams", response_model=list[TeamRead])
async def list_teams(session: AsyncSession = Depends(get_session)) -> list[Team]:
    return list(await session.scalars(select(Team).order_by(Team.rating.desc())))


@router.post("/teams", response_model=TeamRead, status_code=201)
async def create_team(
    payload: TeamCreate,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(current_claims),
) -> Team:
    team = Team(**payload.model_dump())
    session.add(team)
    await session.commit()
    await session.refresh(team)
    return team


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
                Match.status.not_in({MatchStatus.COMPLETED, MatchStatus.TECHNICAL_WIN}),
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
    generator = SingleEliminationGenerator()
    seeded = generator.seed(
        [(item.team_id, teams[item.team_id].name) for item in registrations],
        random_seed=random_seed,
    )
    matches: dict[int, Match] = {}
    for node in generator.generate(seeded):
        match = Match(
            tournament_id=tournament_id,
            number=node.number,
            round_number=node.round_number,
            participant_a_id=node.slot_a,
            participant_b_id=node.slot_b,
            next_match_number=node.next_match_number,
            next_slot=node.next_slot,
            status=MatchStatus.READY if node.slot_a and node.slot_b else MatchStatus.PENDING,
        )
        session.add(match)
        matches[node.number] = match
    await session.flush()
    for match in matches.values():
        if match.round_number == 1 and bool(match.participant_a_id) ^ bool(match.participant_b_id):
            match.winner_id = match.participant_a_id or match.participant_b_id
            match.status = MatchStatus.TECHNICAL_WIN
            if match.next_match_number and match.winner_id:
                target = matches[match.next_match_number]
                setattr(target, f"participant_{match.next_slot}_id", match.winner_id)
    for match in matches.values():
        if match.participant_a_id and match.participant_b_id and match.status == MatchStatus.PENDING:
            match.status = MatchStatus.READY
    tournament.status = TournamentStatus.BRACKET_READY
    await session.commit()
    result = sorted(matches.values(), key=lambda item: item.number)
    await hub.publish(tournament_id, "bracket.generated", {"matches": len(result)})
    return result


@router.get("/tournaments/{tournament_id}/bracket", response_model=list[MatchRead])
async def get_bracket(
    tournament_id: UUID, session: AsyncSession = Depends(get_session)
) -> list[Match]:
    query = select(Match).where(Match.tournament_id == tournament_id).order_by(Match.number)
    return list(await session.scalars(query))
