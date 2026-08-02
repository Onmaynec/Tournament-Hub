"""Add broadcast reliability, VOD assets, overlay templates and reports."""

import sqlalchemy as sa
from alembic import op

from tournament_hub.domain.enums import (
    BroadcastDestinationStatus,
    ClipExportStatus,
    VodProvider,
    VodSyncStatus,
)
from tournament_hub.infrastructure import reliability_models  # noqa: F401
from tournament_hub.infrastructure.database import Base

revision = "0008_broadcast_reliability"
down_revision = "0007_live_production"
branch_labels = None
depends_on = None


TABLES = (
    "match_production_reports",
    "match_overlay_bindings",
    "tournament_overlay_templates",
    "match_clip_exports",
    "match_vod_assets",
    "match_broadcast_destinations",
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for enum_type in (
            sa.Enum(BroadcastDestinationStatus, name="broadcastdestinationstatus"),
            sa.Enum(VodProvider, name="vodprovider"),
            sa.Enum(VodSyncStatus, name="vodsyncstatus"),
            sa.Enum(ClipExportStatus, name="clipexportstatus"),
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
            "clipexportstatus",
            "vodsyncstatus",
            "vodprovider",
            "broadcastdestinationstatus",
        ):
            sa.Enum(name=enum_name).drop(bind, checkfirst=True)
