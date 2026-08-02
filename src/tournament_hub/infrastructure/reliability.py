from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tournament_hub.application.production import (
    SlaPolicy,
    SlaSnapshot,
    evaluate_sla,
)
from tournament_hub.application.reliability import SchedulerResult
from tournament_hub.domain.enums import (
    MatchLiveState,
    MatchStatus,
    SlaAlertStatus,
)
from tournament_hub.infrastructure.live_models import (
    MatchBroadcast,
    MatchLiveSession,
)
from tournament_hub.infrastructure.models import Match
from tournament_hub.infrastructure.production_models import MatchSlaAlert


TERMINAL_MATCH_STATUSES = {
    MatchStatus.COMPLETED,
    MatchStatus.TECHNICAL_WIN,
    MatchStatus.CANCELLED,
}


async def scan_sla_matches(
    session: AsyncSession,
    *,
    now: datetime | None = None,
    policy: SlaPolicy | None = None,
) -> SchedulerResult:
    """Persist current SLA violations for all non-terminal matches."""
    moment = now or datetime.now(UTC)
    rules = policy or SlaPolicy()
    result = SchedulerResult()
    matches = list(await session.scalars(select(Match)))

    for match in matches:
        if match.status in TERMINAL_MATCH_STATUSES:
            continue
        live = await session.scalar(
            select(MatchLiveSession).where(MatchLiveSession.match_id == match.id)
        )
        broadcast = await session.scalar(
            select(MatchBroadcast).where(MatchBroadcast.match_id == match.id)
        )
        snapshot = SlaSnapshot(
            now=moment,
            scheduled_at=match.scheduled_at,
            check_in_deadline=match.check_in_deadline,
            participant_a_checked_in=match.participant_a_checked_in,
            participant_b_checked_in=match.participant_b_checked_in,
            live_state=live.state if live is not None else MatchLiveState.NOT_STARTED,
            live_started_at=live.started_at if live is not None else None,
            paused_at=live.paused_at if live is not None else None,
            broadcast_status=broadcast.status if broadcast is not None else None,
        )
        violations = {item.kind: item for item in evaluate_sla(snapshot, rules)}
        active_alerts = list(
            await session.scalars(
                select(MatchSlaAlert).where(
                    MatchSlaAlert.match_id == match.id,
                    MatchSlaAlert.status != SlaAlertStatus.RESOLVED,
                )
            )
        )
        active_by_kind = {item.kind: item for item in active_alerts}
        opened = updated = resolved = 0

        for kind, violation in violations.items():
            alert = active_by_kind.get(kind)
            if alert is None:
                session.add(
                    MatchSlaAlert(
                        match_id=match.id,
                        kind=kind,
                        severity=violation.severity,
                        threshold_seconds=violation.threshold_seconds,
                        observed_seconds=violation.observed_seconds,
                        message=violation.message,
                        opened_at=moment,
                    )
                )
                opened += 1
            else:
                alert.severity = violation.severity
                alert.threshold_seconds = violation.threshold_seconds
                alert.observed_seconds = violation.observed_seconds
                alert.message = violation.message
                updated += 1

        for kind, alert in active_by_kind.items():
            if kind in violations:
                continue
            alert.status = SlaAlertStatus.RESOLVED
            alert.resolved_at = moment
            alert.resolved_by_id = None
            alert.resolution_note = "SLA recovered automatically"
            resolved += 1

        result = result.add(
            SchedulerResult(
                scanned_matches=1,
                opened_alerts=opened,
                updated_alerts=updated,
                resolved_alerts=resolved,
            )
        )

    return result
