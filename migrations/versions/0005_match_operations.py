"""Add series, scheduling, veto and match operations."""

import sqlalchemy as sa
from alembic import op

from tournament_hub.domain.enums import SeriesFormat
from tournament_hub.infrastructure import models  # noqa: F401
from tournament_hub.infrastructure.database import Base

revision = "0005_match_operations"
down_revision = "0004_discord_automation"
branch_labels = None
depends_on = None


def _column_names(bind: sa.Connection, table_name: str) -> set[str]:
    inspector = sa.inspect(bind)
    if table_name not in inspector.get_table_names():
        return set()
    return {column["name"] for column in inspector.get_columns(table_name)}


def _index_names(bind: sa.Connection, table_name: str) -> set[str]:
    inspector = sa.inspect(bind)
    if table_name not in inspector.get_table_names():
        return set()
    return {index["name"] for index in inspector.get_indexes(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    series_enum = sa.Enum(SeriesFormat, name="seriesformat")
    if bind.dialect.name == "postgresql":
        series_enum.create(bind, checkfirst=True)

    tournament_columns = _column_names(bind, "tournaments")
    if "default_series_format" not in tournament_columns:
        op.add_column(
            "tournaments",
            sa.Column(
                "default_series_format",
                series_enum,
                nullable=False,
                server_default="BO1",
            ),
        )

    match_columns = _column_names(bind, "matches")
    additions = (
        (
            "series_format",
            sa.Column("series_format", series_enum, nullable=False, server_default="BO1"),
        ),
        ("scheduled_at", sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True)),
        (
            "check_in_opens_at",
            sa.Column("check_in_opens_at", sa.DateTime(timezone=True), nullable=True),
        ),
        (
            "check_in_deadline",
            sa.Column("check_in_deadline", sa.DateTime(timezone=True), nullable=True),
        ),
        (
            "participant_a_checked_in",
            sa.Column(
                "participant_a_checked_in",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        ),
        (
            "participant_b_checked_in",
            sa.Column(
                "participant_b_checked_in",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        ),
        ("technical_reason", sa.Column("technical_reason", sa.Text(), nullable=True)),
    )
    for name, column in additions:
        if name not in match_columns:
            op.add_column("matches", column)

    if "ix_matches_scheduled_at" not in _index_names(bind, "matches"):
        op.create_index("ix_matches_scheduled_at", "matches", ["scheduled_at"], unique=False)

    Base.metadata.create_all(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    for table_name in (
        "match_substitutions",
        "match_reschedule_requests",
        "match_veto_actions",
        "match_maps",
        "map_pool_entries",
    ):
        if table_name in sa.inspect(bind).get_table_names():
            Base.metadata.tables[table_name].drop(bind=bind, checkfirst=True)

    if "ix_matches_scheduled_at" in _index_names(bind, "matches"):
        op.drop_index("ix_matches_scheduled_at", table_name="matches")

    match_columns = _column_names(bind, "matches")
    for column_name in (
        "technical_reason",
        "participant_b_checked_in",
        "participant_a_checked_in",
        "check_in_deadline",
        "check_in_opens_at",
        "scheduled_at",
        "series_format",
    ):
        if column_name in match_columns:
            op.drop_column("matches", column_name)

    if "default_series_format" in _column_names(bind, "tournaments"):
        op.drop_column("tournaments", "default_series_format")

    if bind.dialect.name == "postgresql":
        for enum_name in (
            "reschedulestatus",
            "mapvetoaction",
            "matchmapstatus",
            "seriesformat",
        ):
            sa.Enum(name=enum_name).drop(bind, checkfirst=True)
