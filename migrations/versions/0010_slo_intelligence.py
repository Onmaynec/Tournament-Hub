"""Add reliability snapshots and SLO intelligence."""

import sqlalchemy as sa
from alembic import op

from tournament_hub.infrastructure import slo_models  # noqa: F401
from tournament_hub.infrastructure.database import Base

revision = "0010_slo_intelligence"
down_revision = "0009_provider_media_pipeline"
branch_labels = None
depends_on = None

TABLES = ("tournament_reliability_snapshots",)


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    table_names = set(sa.inspect(bind).get_table_names())
    for table_name in TABLES:
        if table_name in table_names:
            Base.metadata.tables[table_name].drop(bind=bind, checkfirst=True)
