from collections import defaultdict
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.organizer_console import (
    OperationMatchState,
    attention_reason,
    summarize_operations,
)
from tournament_hub.domain.enums import MatchMapStatus, RescheduleStatus
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import (
    Match,
    MatchMap,
    MatchRescheduleRequest,
    MatchVeto,
    Team,
)
from tournament_hub.presentation.dependencies import organizer_claims, tournament_or_404
from tournament_hub.presentation.organizer_schemas import (
    ConsoleMatchRead,
    ConsoleSummaryRead,
    ConsoleTeamRead,
    TournamentOperationsRead,
)
from tournament_hub.presentation.schemas import MatchRead, RescheduleRead, TournamentRead

router = APIRouter(prefix="/api/v1")


@router.get(
    "/tournaments/{tournament_id}/operations",
    response_model=TournamentOperationsRead,
)
async def tournament_operations(
    tournament_id: UUID,
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(organizer_claims),
) -> TournamentOperationsRead:
    tournament = await tournament_or_404(session, tournament_id)
    matches = list(
        await session.scalars(
            select(Match)
            .where(Match.tournament_id == tournament_id)
            .order_by(Match.scheduled_at.is_(None), Match.scheduled_at, Match.number)
        )
    )
    match_ids = [match.id for match in matches]
    team_ids = {
        team_id
        for match in matches
        for team_id in (match.participant_a_id, match.participant_b_id)
        if team_id is not None
    }
    teams = list(
        await session.scalars(
            select(Team).where(Team.id.in_(team_ids)).order_by(Team.name)
        )
    )
    teams_by_id = {team.id: team for team in teams}

    vetoes = (
        list(
            await session.scalars(
                select(MatchVeto).where(MatchVeto.match_id.in_(match_ids))
            )
        )
        if match_ids
        else []
    )
    maps = (
        list(
            await session.scalars(
                select(MatchMap).where(MatchMap.match_id.in_(match_ids))
            )
        )
        if match_ids
        else []
    )
    pending_requests = (
        list(
            await session.scalars(
                select(MatchRescheduleRequest)
                .where(
                    MatchRescheduleRequest.match_id.in_(match_ids),
                    MatchRescheduleRequest.status == RescheduleStatus.PENDING,
                )
                .order_by(MatchRescheduleRequest.created_at)
            )
        )
        if match_ids
        else []
    )

    veto_count: dict[UUID, int] = defaultdict(int)
    map_count: dict[UUID, int] = defaultdict(int)
    completed_map_count: dict[UUID, int] = defaultdict(int)
    for veto in vetoes:
        veto_count[veto.match_id] += 1
    for match_map in maps:
        map_count[match_map.match_id] += 1
        if match_map.status == MatchMapStatus.COMPLETED:
            completed_map_count[match_map.match_id] += 1
    pending_by_match = {request.match_id: request for request in pending_requests}

    states = [
        OperationMatchState(
            status=match.status,
            series_format=match.series_format,
            scheduled_at=match.scheduled_at,
            check_in_deadline=match.check_in_deadline,
            participant_a_checked_in=match.participant_a_checked_in,
            participant_b_checked_in=match.participant_b_checked_in,
            pending_reschedule=match.id in pending_by_match,
            veto_actions=veto_count[match.id],
            map_count=map_count[match.id],
        )
        for match in matches
    ]
    summary = summarize_operations(states)

    console_matches: list[ConsoleMatchRead] = []
    for match, state in zip(matches, states, strict=True):
        team_a = (
            teams_by_id.get(match.participant_a_id)
            if match.participant_a_id is not None
            else None
        )
        team_b = (
            teams_by_id.get(match.participant_b_id)
            if match.participant_b_id is not None
            else None
        )
        pending = pending_by_match.get(match.id)
        console_matches.append(
            ConsoleMatchRead(
                **MatchRead.model_validate(match).model_dump(),
                participant_a_name=team_a.name if team_a else None,
                participant_a_tag=team_a.tag if team_a else None,
                participant_b_name=team_b.name if team_b else None,
                participant_b_tag=team_b.tag if team_b else None,
                veto_actions=veto_count[match.id],
                map_count=map_count[match.id],
                completed_map_count=completed_map_count[match.id],
                attention=attention_reason(state),
                pending_reschedule=(
                    RescheduleRead.model_validate(pending) if pending is not None else None
                ),
            )
        )

    return TournamentOperationsRead(
        tournament=TournamentRead.model_validate(tournament),
        teams=[
            ConsoleTeamRead(id=team.id, name=team.name, tag=team.tag, rating=team.rating)
            for team in teams
        ],
        matches=console_matches,
        summary=ConsoleSummaryRead(
            total_matches=summary.total_matches,
            completed_matches=summary.completed_matches,
            scheduled_matches=summary.scheduled_matches,
            unscheduled_matches=summary.unscheduled_matches,
            ready_matches=summary.ready_matches,
            needs_attention=summary.needs_attention,
            pending_reschedules=summary.pending_reschedules,
        ),
    )
