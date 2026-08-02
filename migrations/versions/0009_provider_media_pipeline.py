"""Add signed provider webhooks and clip processing leases."""

import sqlalchemy as sa
from alembic import op

from tournament_hub.domain.enums import ProviderWebhookStatus
from tournament_hub.infrastructure import provider_models  # noqa: F401
from tournament_hub.infrastructure.database import Base

revision = "0009_provider_media_pipeline"
down_revision = "0008_broadcast_reliability"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        sa.Enum(
            ProviderWebhookStatus,
            name="providerwebhookstatus",
        ).create(bind, checkfirst=True)

    Base.metadata.tables["provider_webhook_events"].create(bind=bind, checkfirst=True)
    op.add_column(
        "match_clip_exports",
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "match_clip_exports",
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "match_clip_exports",
        sa.Column("leased_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "match_clip_exports",
        sa.Column("lease_owner", sa.String(length=96), nullable=False, server_default=""),
    )
    op.add_column(
        "match_clip_exports",
        sa.Column("adapter_name", sa.String(length=120), nullable=False, server_default=""),
    )
    op.add_column(
        "match_clip_exports",
        sa.Column("last_error_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_clip_status_due",
        "match_clip_exports",
        ["status", "next_attempt_at"],
        unique=False,
    )


def downgrade() -> None:
    bind = op.get_bind()
    op.drop_index("ix_clip_status_due", table_name="match_clip_exports")
    for column_name in (
        "last_error_at",
        "adapter_name",
        "lease_owner",
        "leased_at",
        "next_attempt_at",
        "attempts",
    ):
        op.drop_column("match_clip_exports", column_name)
    Base.metadata.tables["provider_webhook_events"].drop(bind=bind, checkfirst=True)
    if bind.dialect.name == "postgresql":
        sa.Enum(name="providerwebhookstatus").drop(bind, checkfirst=True)
