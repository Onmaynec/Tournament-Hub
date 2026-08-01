"""Add cross-platform identities, team invitations and notification preferences."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

from tournament_hub.infrastructure import models  # noqa: F401
from tournament_hub.infrastructure.database import Base

revision = "0003_identity_and_teams"
down_revision = "0002_competition_formats"
branch_labels = None
depends_on = None

TEAM_MEMBER_ROLE_VALUES = ("CAPTAIN", "DEPUTY", "PLAYER", "SUBSTITUTE")


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)
    inspector = inspect(bind)

    team_columns = {column["name"] for column in inspector.get_columns("teams")}
    with op.batch_alter_table("teams") as batch:
        if "max_members" not in team_columns:
            batch.add_column(
                sa.Column("max_members", sa.Integer(), nullable=False, server_default="5")
            )
        if "max_substitutes" not in team_columns:
            batch.add_column(
                sa.Column("max_substitutes", sa.Integer(), nullable=False, server_default="2")
            )
        if "roster_locked_at" not in team_columns:
            batch.add_column(
                sa.Column("roster_locked_at", sa.DateTime(timezone=True), nullable=True)
            )

    member_columns = {column["name"] for column in inspector.get_columns("team_members")}
    if "role" not in member_columns:
        member_role = sa.Enum(*TEAM_MEMBER_ROLE_VALUES, name="teammemberrole")
        member_role.create(bind, checkfirst=True)
        with op.batch_alter_table("team_members") as batch:
            batch.add_column(
                sa.Column("role", member_role, nullable=False, server_default="PLAYER")
            )
        op.execute(
            sa.text(
                "UPDATE team_members SET role = CASE "
                "WHEN is_substitute THEN 'SUBSTITUTE' ELSE 'PLAYER' END"
            )
        )
        op.execute(
            sa.text(
                "UPDATE team_members SET role = 'CAPTAIN' "
                "WHERE user_id IN (SELECT captain_id FROM teams "
                "WHERE teams.id = team_members.team_id)"
            )
        )

    identity_constraints = {
        constraint.get("name")
        for constraint in inspector.get_unique_constraints("user_identities")
    }
    if "uq_user_identities_user_platform" not in identity_constraints:
        with op.batch_alter_table("user_identities") as batch:
            batch.create_unique_constraint(
                "uq_user_identities_user_platform",
                ["user_id", "platform"],
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)

    Base.metadata.tables["notification_preferences"].drop(bind=bind, checkfirst=True)
    Base.metadata.tables["team_invitations"].drop(bind=bind, checkfirst=True)

    identity_constraints = {
        constraint.get("name")
        for constraint in inspector.get_unique_constraints("user_identities")
    }
    if "uq_user_identities_user_platform" in identity_constraints:
        with op.batch_alter_table("user_identities") as batch:
            batch.drop_constraint("uq_user_identities_user_platform", type_="unique")

    member_columns = {column["name"] for column in inspector.get_columns("team_members")}
    if "role" in member_columns:
        with op.batch_alter_table("team_members") as batch:
            batch.drop_column("role")

    team_columns = {column["name"] for column in inspector.get_columns("teams")}
    with op.batch_alter_table("teams") as batch:
        if "roster_locked_at" in team_columns:
            batch.drop_column("roster_locked_at")
        if "max_substitutes" in team_columns:
            batch.drop_column("max_substitutes")
        if "max_members" in team_columns:
            batch.drop_column("max_members")

    if bind.dialect.name == "postgresql":
        sa.Enum(*TEAM_MEMBER_ROLE_VALUES, name="teammemberrole").drop(bind, checkfirst=True)
