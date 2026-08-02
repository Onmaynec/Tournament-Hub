from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from tournament_hub.domain.enums import BroadcastDestinationStatus


@dataclass(frozen=True, slots=True)
class DestinationCandidate:
    id: UUID
    priority: int
    status: BroadcastDestinationStatus
    enabled: bool = True
    health_score: int = 100


@dataclass(frozen=True, slots=True)
class SchedulerResult:
    scanned_matches: int = 0
    opened_alerts: int = 0
    updated_alerts: int = 0
    resolved_alerts: int = 0

    def add(self, other: SchedulerResult) -> SchedulerResult:
        return SchedulerResult(
            scanned_matches=self.scanned_matches + other.scanned_matches,
            opened_alerts=self.opened_alerts + other.opened_alerts,
            updated_alerts=self.updated_alerts + other.updated_alerts,
            resolved_alerts=self.resolved_alerts + other.resolved_alerts,
        )


@dataclass(frozen=True, slots=True)
class ProductionReportMetrics:
    active_seconds: int
    total_pause_seconds: int
    incidents: int
    sla_alerts: int
    failed_destinations: int
    ready_clips: int
    failed_clips: int


def scheduler_due(
    last_run_at: datetime | None,
    now: datetime | None = None,
    interval_seconds: int = 30,
) -> bool:
    moment = now or datetime.now(UTC)
    if last_run_at is None:
        return True
    interval = timedelta(seconds=max(1, interval_seconds))
    return moment >= last_run_at + interval


def choose_failover_destination(
    destinations: list[DestinationCandidate],
    *,
    exclude_id: UUID | None = None,
) -> DestinationCandidate | None:
    eligible_statuses = {
        BroadcastDestinationStatus.STANDBY,
        BroadcastDestinationStatus.DEGRADED,
        BroadcastDestinationStatus.LIVE,
    }
    candidates = [
        item
        for item in destinations
        if item.enabled
        and item.id != exclude_id
        and item.status in eligible_statuses
        and item.health_score > 0
    ]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda item: (
            item.status == BroadcastDestinationStatus.DEGRADED,
            item.priority,
            -item.health_score,
            str(item.id),
        ),
    )


def clip_window(
    marker_offset_seconds: int,
    vod_duration_seconds: int,
    *,
    pre_roll_seconds: int = 8,
    post_roll_seconds: int = 12,
) -> tuple[int, int]:
    if marker_offset_seconds < 0:
        raise ValueError("Marker offset cannot be negative")
    if vod_duration_seconds <= 0:
        raise ValueError("VOD duration must be positive")
    if pre_roll_seconds < 0 or post_roll_seconds < 0:
        raise ValueError("Clip roll values cannot be negative")
    if marker_offset_seconds > vod_duration_seconds:
        raise ValueError("Marker offset is outside the VOD")
    start = max(0, marker_offset_seconds - pre_roll_seconds)
    end = min(vod_duration_seconds, marker_offset_seconds + post_roll_seconds)
    if end <= start:
        end = min(vod_duration_seconds, start + 1)
    return start, end


def production_health_grade(metrics: ProductionReportMetrics) -> str:
    penalty = 0
    penalty += min(metrics.incidents, 5) * 6
    penalty += min(metrics.sla_alerts, 5) * 5
    penalty += min(metrics.failed_destinations, 3) * 10
    penalty += min(metrics.failed_clips, 3) * 4
    if metrics.total_pause_seconds >= 900:
        penalty += 12
    elif metrics.total_pause_seconds >= 300:
        penalty += 6
    if metrics.ready_clips > 0:
        penalty = max(0, penalty - min(metrics.ready_clips, 3) * 2)
    score = max(0, 100 - penalty)
    if score >= 90:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    if score >= 40:
        return "D"
    return "F"


def production_summary(metrics: ProductionReportMetrics) -> str:
    grade = production_health_grade(metrics)
    notes: list[str] = []
    if metrics.failed_destinations:
        notes.append(f"{metrics.failed_destinations} broadcast destination failures")
    if metrics.sla_alerts:
        notes.append(f"{metrics.sla_alerts} SLA alerts")
    if metrics.incidents:
        notes.append(f"{metrics.incidents} referee incidents")
    if metrics.total_pause_seconds >= 300:
        notes.append(f"{metrics.total_pause_seconds}s of pauses")
    if metrics.ready_clips:
        notes.append(f"{metrics.ready_clips} clips ready")
    detail = ", ".join(notes) if notes else "no material production issues"
    return f"Production grade {grade}: {detail}."
