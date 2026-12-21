"""Replace email addresses with keyed indexes and encrypted profile values."""

import sqlalchemy as sa
from alembic import op

from app.identity import decrypt_email, email_index, encrypt_email

revision = "6f310eca12bd"
down_revision = "47d3c2f68b11"
branch_labels = None
depends_on = None

users = sa.table(
    "users",
    sa.column("id", sa.Integer),
    sa.column("email", sa.String(254)),
    sa.column("encrypted_email", sa.Text),
)


def _rewrite(connection, *, restoring):
    # Page on the immutable primary key. Never rebuild users or its report FKs.
    page = sa.select(users).order_by(users.c.id).limit(256)
    query = page
    update = users.update().where(users.c.id == sa.bindparam("user_id"))
    while rows := connection.execute(query).all():
        changes = []
        for row in rows:
            if restoring:
                changes.append({"user_id": row.id, "email": decrypt_email(row.encrypted_email)})
            else:
                changes.append(
                    {
                        "user_id": row.id,
                        "email": email_index(row.email.strip().lower()),
                        "encrypted_email": encrypt_email(row.email),
                    }
                )
        connection.execute(update, changes)
        query = page.where(users.c.id > rows[-1].id)


def upgrade():
    connection = op.get_bind()
    # SQLite needs a non-null default when adding a required column in place.
    # Keeping the original table also works with SQLite foreign keys enabled.
    sqlite = connection.dialect.name == "sqlite"
    if sqlite and not connection.connection.driver_connection.in_transaction:
        # sqlite3's legacy mode doesn't start a transaction for ALTER TABLE.
        connection.exec_driver_sql("BEGIN IMMEDIATE")
    op.add_column(
        "users",
        sa.Column(
            "encrypted_email", sa.Text(), nullable=not sqlite, server_default="" if sqlite else None
        ),
    )
    _rewrite(connection, restoring=False)
    if not sqlite:
        op.alter_column("users", "encrypted_email", nullable=False)


def downgrade():
    # Downgrading explicitly restores the original plaintext email schema.
    _rewrite(op.get_bind(), restoring=True)
    op.drop_column("users", "encrypted_email")
