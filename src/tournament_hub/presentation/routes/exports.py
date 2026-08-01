from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.exports import export_csv, export_json, export_xlsx
from tournament_hub.infrastructure.database import get_session
from tournament_hub.infrastructure.models import Match, Registration, Tournament
from tournament_hub.presentation.dependencies import organizer_claims

router = APIRouter(prefix="/api/v1")


@router.get("/tournaments/{tournament_id}/export")
async def export_tournament(
    tournament_id: UUID,
    file_format: str = Query(default="csv", alias="format", pattern="^(csv|json|xlsx)$"),
    session: AsyncSession = Depends(get_session),
    _: dict[str, object] = Depends(organizer_claims),
) -> Response:
    tournament = await session.get(Tournament, tournament_id)
    if tournament is None:
        raise HTTPException(404, "Tournament not found")
    matches = list(
        await session.scalars(
            select(Match).where(Match.tournament_id == tournament_id).order_by(Match.number)
        )
    )
    registrations = list(
        await session.scalars(
            select(Registration).where(Registration.tournament_id == tournament_id)
        )
    )
    match_rows = [
        {
            "match_number": match.number,
            "stage": match.bracket_stage,
            "round": match.round_number,
            "participant_a_id": match.participant_a_id,
            "participant_b_id": match.participant_b_id,
            "score_a": match.score_a,
            "score_b": match.score_b,
            "winner_id": match.winner_id,
            "status": match.status,
        }
        for match in matches
    ]
    filename = f"{tournament.slug}-results.{file_format}"
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}

    if file_format == "csv":
        return Response(
            export_csv(match_rows),
            media_type="text/csv; charset=utf-8",
            headers=headers,
        )
    if file_format == "xlsx":
        return Response(
            export_xlsx(match_rows, title=tournament.name),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers=headers,
        )

    payload = {
        "tournament": {
            "id": tournament.id,
            "name": tournament.name,
            "slug": tournament.slug,
            "game": tournament.game,
            "format": tournament.format,
            "status": tournament.status,
        },
        "registrations": [
            {
                "team_id": registration.team_id,
                "status": registration.status,
                "checked_in": registration.checked_in,
                "seed": registration.seed,
            }
            for registration in registrations
        ],
        "matches": match_rows,
    }
    return Response(
        export_json(payload),
        media_type="application/json; charset=utf-8",
        headers=headers,
    )
