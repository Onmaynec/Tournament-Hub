"""Add Discord automation, OAuth sessions and delivery outbox."""

import sqlalchemy as sa
from alembic import op

from tournament_hub.infrastructure import models  # noqa: F401
from tournament_hub.infrastructure.database import Base

revision = "0004_discord_automation"
down_revision = "0003_identity_and_teams"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    for table_name in (
        "notification_outbox",
        "discord_match_rooms",
        "discord_guild_configs",
        "refresh_sessions",
    ):
        Base.metadata.tables[table_name].drop(bind=bind, checkfirst=True)
    if bind.dialect.name == "postgresql":
        for enum_name in ("deliverystatus", "discordroomstatus", "notificationeventtype"):
            sa.Enum(name=enum_name).drop(bind, checkfirst=True)
