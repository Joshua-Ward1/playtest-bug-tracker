"""Add shared, expiring authentication attempt counters."""

import sqlalchemy as sa
from alembic import op

revision = "47d3c2f68b11"
down_revision = "876d3c13e4cc"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "auth_throttle",
        sa.Column("bucket", sa.LargeBinary(32), primary_key=True),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
    )
    op.create_index("ix_auth_throttle_expires_at", "auth_throttle", ["expires_at"])


def downgrade():
    op.drop_table("auth_throttle")
