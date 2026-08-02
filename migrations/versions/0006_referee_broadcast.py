"""Add referee assignments, live sessions, broadcasts and timeline events."""

import sqlalchemy as sa
from alembic import op

from tournament_hub.domain.enums import (
    BroadcastPlatform,
    BroadcastStatus,
    MatchLiveState,
    MatchTimelineEventType,
)
from tournament_hub.infrastructure import live_models  # noqa: F401
from tournament_hub.infrastructure.database import Base

revision = "0006_referee_broadcast"
down_revision = "0005_match_operations"
branch_labels = None
depends_on = None


TABLES = (
    "match_timeline_events",
    "match_broadcasts",
    "match_live_sessions",
    "match_referee_assignments",
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for enum_type in (
            sa.Enum(MatchLiveState, name="matchlivestate"),
            sa.Enum(MatchTimelineEventType, name="matchtimelineeventtype"),
            sa.Enum(BroadcastPlatform, name="broadcastplatform"),
            sa.Enum(BroadcastStatus, name="broadcaststatus"),
        ):
            enum_type.create(bind, checkfirst=True)
    Base.metadata.create_all(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    table_names = set(sa.inspect(bind).get_table_names())
    for table_name in TABLES:
        if table_name in table_names:
            Base.metadata.tables[table_name].drop(bind=bind, checkfirst=True)
    if bind.dialect.name == "postgresql":
        for enum_name in (
            "broadcaststatus",
            "broadcastplatform",
            "matchtimelineeventtype",
            "matchlivestate",
        ):
            sa.Enum(name=enum_name).drop(bind, checkfirst=True)
