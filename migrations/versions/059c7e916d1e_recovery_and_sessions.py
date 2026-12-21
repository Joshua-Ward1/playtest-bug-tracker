"""Store only a digest of the single-use recovery code and a revocation counter."""

import sqlalchemy as sa
from alembic import op

revision = "059c7e916d1e"
down_revision = "6f310eca12bd"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("recovery_hash", sa.String(64)))
    op.add_column(
        "users", sa.Column("auth_version", sa.Integer(), server_default="1", nullable=False)
    )


def downgrade():
    op.drop_column("users", "auth_version")
    op.drop_column("users", "recovery_hash")
