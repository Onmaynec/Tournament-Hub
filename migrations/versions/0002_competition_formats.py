"""Add v0.2 competition formats, seasons and rating history."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

from tournament_hub.infrastructure import models  # noqa: F401
from tournament_hub.infrastructure.database import Base

revision = "0002_competition_formats"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

BRACKET_STAGE_VALUES = (
    "WINNERS",
    "LOSERS",
    "GRAND_FINAL",
    "RESET_FINAL",
    "ROUND_ROBIN",
)


def upgrade() -> None:
    """Upgrade existing v0.1 databases and remain safe for fresh installations."""
    bind = op.get_bind()
    inspector = inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # Migration 0001 creates tables from metadata. On a fresh installation it already
    # sees the v0.2 schema, while an existing v0.1 database still needs the new tables.
    if "seasons" not in existing_tables or "rating_history" not in existing_tables:
        Base.metadata.create_all(bind=bind, checkfirst=True)

    inspector = inspect(bind)
    tournament_columns = {column["name"] for column in inspector.get_columns("tournaments")}
    match_columns = {column["name"] for column in inspector.get_columns("matches")}

    if "season_id" not in tournament_columns:
        with op.batch_alter_table("tournaments") as batch:
            batch.add_column(sa.Column("season_id", sa.Uuid(), nullable=True))
            batch.create_index("ix_tournaments_season_id", ["season_id"])
            batch.create_foreign_key(
                "fk_tournaments_season_id",
                "seasons",
                ["season_id"],
                ["id"],
                ondelete="SET NULL",
            )

    if "bracket_stage" not in match_columns:
        bracket_stage = sa.Enum(*BRACKET_STAGE_VALUES, name="bracketstage")
        bracket_stage.create(bind, checkfirst=True)
        with op.batch_alter_table("matches") as batch:
            batch.add_column(
                sa.Column(
                    "bracket_stage",
                    bracket_stage,
                    nullable=False,
                    server_default="WINNERS",
                )
            )
    if "loser_next_match_number" not in match_columns:
        with op.batch_alter_table("matches") as batch:
            batch.add_column(sa.Column("loser_next_match_number", sa.Integer(), nullable=True))
    if "loser_next_slot" not in match_columns:
        with op.batch_alter_table("matches") as batch:
            batch.add_column(sa.Column("loser_next_slot", sa.String(length=1), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    match_columns = {column["name"] for column in inspector.get_columns("matches")}

    with op.batch_alter_table("matches") as batch:
        if "loser_next_slot" in match_columns:
            batch.drop_column("loser_next_slot")
        if "loser_next_match_number" in match_columns:
            batch.drop_column("loser_next_match_number")
        if "bracket_stage" in match_columns:
            batch.drop_column("bracket_stage")

    tournament_columns = {column["name"] for column in inspector.get_columns("tournaments")}
    if "season_id" in tournament_columns:
        with op.batch_alter_table("tournaments") as batch:
            batch.drop_constraint("fk_tournaments_season_id", type_="foreignkey")
            batch.drop_index("ix_tournaments_season_id")
            batch.drop_column("season_id")

    Base.metadata.tables["rating_history"].drop(bind=bind, checkfirst=True)
    Base.metadata.tables["seasons"].drop(bind=bind, checkfirst=True)
    if bind.dialect.name == "postgresql":
        sa.Enum(*BRACKET_STAGE_VALUES, name="bracketstage").drop(bind, checkfirst=True)
