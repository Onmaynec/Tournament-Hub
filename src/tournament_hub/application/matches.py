from collections import defaultdict
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.domain.enums import BracketStage, MatchStatus
from tournament_hub.infrastructure.models import Match

TERMINAL_MATCH_STATUSES = {
    MatchStatus.COMPLETED,
    MatchStatus.TECHNICAL_WIN,
    MatchStatus.CANCELLED,
}


async def progress_completed_match(session: AsyncSession, match: Match) -> None:
    """Move winner and loser to their next nodes, including the reset-final rule."""
    if match.winner_id is None:
        return
    loser_id = _loser_id(match)

    if match.bracket_stage == BracketStage.GRAND_FINAL:
        await _progress_grand_final(session, match)
        return

    if match.next_match_number is not None and match.next_slot is not None:
        await _place_participant(
            session,
            match.tournament_id,
            match.next_match_number,
            match.next_slot,
            match.winner_id,
        )
    if (
        loser_id is not None
        and match.loser_next_match_number is not None
        and match.loser_next_slot is not None
    ):
        await _place_participant(
            session,
            match.tournament_id,
            match.loser_next_match_number,
            match.loser_next_slot,
            loser_id,
        )


async def settle_automatic_progression(session: AsyncSession, tournament_id: UUID) -> None:
    """Resolve BYEs and impossible lower-bracket nodes after their feeders finish.

    The routine is idempotent and repeatedly settles downstream nodes until no more
    automatic technical wins or cancellations can be produced.
    """
    matches = list(
        await session.scalars(
            select(Match).where(Match.tournament_id == tournament_id).order_by(Match.number)
        )
    )
    by_number = {match.number: match for match in matches}
    sources: dict[int, list[Match]] = defaultdict(list)
    for source in matches:
        if source.next_match_number is not None:
            sources[source.next_match_number].append(source)
        if source.loser_next_match_number is not None:
            sources[source.loser_next_match_number].append(source)

    changed = True
    while changed:
        changed = False
        for target in matches:
            if target.status in TERMINAL_MATCH_STATUSES or target.status == MatchStatus.DISPUTED:
                continue
            participants = [
                participant
                for participant in (target.participant_a_id, target.participant_b_id)
                if participant is not None
            ]
            if len(participants) == 2:
                if target.status == MatchStatus.PENDING:
                    target.status = MatchStatus.READY
                    changed = True
                continue

            feeders = sources.get(target.number, [])
            all_feeders_terminal = all(
                source.status in TERMINAL_MATCH_STATUSES for source in feeders
            )
            if not feeders or not all_feeders_terminal:
                continue

            if len(participants) == 1:
                target.winner_id = participants[0]
                target.status = MatchStatus.TECHNICAL_WIN
                _progress_in_memory(target, by_number)
            else:
                target.status = MatchStatus.CANCELLED
            changed = True


async def _progress_grand_final(session: AsyncSession, match: Match) -> None:
    if match.next_match_number is None:
        return
    reset = await _find_match(session, match.tournament_id, match.next_match_number)
    if reset is None:
        return
    # Slot A is the undefeated winners-bracket champion. A reset is needed only
    # when slot B wins the first grand final.
    if match.winner_id == match.participant_b_id:
        reset.participant_a_id = match.participant_a_id
        reset.participant_b_id = match.participant_b_id
        reset.status = MatchStatus.READY
    else:
        reset.status = MatchStatus.CANCELLED


async def _place_participant(
    session: AsyncSession,
    tournament_id: UUID,
    match_number: int,
    slot: str,
    participant_id: UUID,
) -> None:
    target = await _find_match(session, tournament_id, match_number)
    if target is None:
        return
    setattr(target, f"participant_{slot}_id", participant_id)
    if target.participant_a_id and target.participant_b_id:
        target.status = MatchStatus.READY


async def _find_match(
    session: AsyncSession, tournament_id: UUID, match_number: int
) -> Match | None:
    return await session.scalar(
        select(Match).where(
            Match.tournament_id == tournament_id,
            Match.number == match_number,
        )
    )


def _progress_in_memory(match: Match, by_number: dict[int, Match]) -> None:
    if match.winner_id is None:
        return
    if match.bracket_stage == BracketStage.GRAND_FINAL:
        if match.next_match_number is None:
            return
        reset = by_number.get(match.next_match_number)
        if reset is not None:
            reset.status = MatchStatus.CANCELLED
        return
    if match.next_match_number is None or match.next_slot is None:
        return
    target = by_number.get(match.next_match_number)
    if target is None:
        return
    setattr(target, f"participant_{match.next_slot}_id", match.winner_id)


def _loser_id(match: Match) -> UUID | None:
    if match.winner_id == match.participant_a_id:
        return match.participant_b_id
    if match.winner_id == match.participant_b_id:
        return match.participant_a_id
    return None
