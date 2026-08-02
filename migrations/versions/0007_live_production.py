"""Add referee crews, replay markers, SLA alerts and broadcast overlays."""

import sqlalchemy as sa
from alembic import op

from tournament_hub.domain.enums import (
    CrewMemberStatus,
    MatchCrewRole,
    ReplayMarkerType,
    SlaAlertKind,
    SlaAlertStatus,
)
from tournament_hub.infrastructure import production_models  # noqa: F401
from tournament_hub.infrastructure.database import Base

revision = "0007_live_production"
down_revision = "0006_referee_broadcast"
branch_labels = None
depends_on = None


TABLES = (
    "match_broadcast_overlays",
    "match_sla_alerts",
    "match_replay_markers",
    "match_crew_handoffs",
    "match_crew_members",
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for enum_type in (
            sa.Enum(MatchCrewRole, name="matchcrewrole"),
            sa.Enum(CrewMemberStatus, name="crewmemberstatus"),
            sa.Enum(ReplayMarkerType, name="replaymarkertype"),
            sa.Enum(SlaAlertKind, name="slaalertkind"),
            sa.Enum(SlaAlertStatus, name="slaalertstatus"),
        ):
            enum_type.create(bind, checkfirst=True)
        for value in ("HANDOFF", "REPLAY_MARKER", "SLA_ALERT"):
            op.execute(
                sa.text(
                    f"ALTER TYPE matchtimelineeventtype ADD VALUE IF NOT EXISTS '{value}'"
                )
            )
    Base.metadata.create_all(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    table_names = set(sa.inspect(bind).get_table_names())
    for table_name in TABLES:
        if table_name in table_names:
            Base.metadata.tables[table_name].drop(bind=bind, checkfirst=True)
    if bind.dialect.name == "postgresql":
        for enum_name in (
            "slaalertstatus",
            "slaalertkind",
            "replaymarkertype",
            "crewmemberstatus",
            "matchcrewrole",
        ):
            sa.Enum(name=enum_name).drop(bind, checkfirst=True)
