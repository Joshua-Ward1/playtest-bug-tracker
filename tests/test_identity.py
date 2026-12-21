"""Address protection and a round trip from the pre-encryption schema."""

import secrets
from pathlib import Path

import pytest
from cryptography.fernet import InvalidToken
from flask import Flask
from flask_migrate import downgrade, upgrade

from app.extensions import db, migrate
from app.identity import decrypt_email, email_index, encrypt_email, identity_key_matches

MIGRATIONS = str(Path(__file__).resolve().parents[1] / "migrations")


@pytest.fixture
def app():
    app = Flask(__name__)
    app.config.update(IDENTITY_KEY=secrets.token_hex(32), SQLALCHEMY_DATABASE_URI="sqlite://")
    db.init_app(app)
    migrate.init_app(app, db)
    with app.app_context():
        yield app


def test_address_protection(app):
    address = "tést@example.org"
    index = email_index(address)
    assert len(index) == 64 and index == email_index(address)
    encrypted = encrypt_email(address)
    assert encrypted != encrypt_email(address)
    assert address not in encrypted and decrypt_email(encrypted) == address
    app.config["IDENTITY_KEY"] = secrets.token_hex(32)
    assert email_index(address) != index
    with pytest.raises(InvalidToken):
        decrypt_email(encrypted)
    app.config["IDENTITY_KEY"] = ""
    with pytest.raises(RuntimeError):
        encrypt_email(address)


def test_migrate_existing_users_and_reports(app):
    with db.engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
    upgrade(directory=MIGRATIONS, revision="47d3c2f68b11")
    accounts = [{"id": i, "email": f"tester{i}@example.org"} for i in range(1, 260)]
    accounts[-1]["email"] = "tést@example.org"
    with db.engine.begin() as connection:
        connection.execute(
            db.text("""
            INSERT INTO users (id, email, password_hash, is_admin)
            VALUES (:id, :email, 'legacy-hash', 0)
        """),
            accounts,
        )
        connection.execute(
            db.text("""
            INSERT INTO bug (owner_id, title, build, steps, expected, actual)
            VALUES (259, 'Issue', '1.0', 'Steps', 'Expected', 'Actual')
        """)
        )

    upgrade(directory=MIGRATIONS, revision="6f310eca12bd")
    with db.engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT * FROM users ORDER BY id").all()
        assert len(rows) == len(accounts)
        for row, account in zip(rows, accounts):
            assert row.id == account["id"] and row.password_hash == "legacy-hash"
            assert row.email == email_index(account["email"])
            assert decrypt_email(row.encrypted_email) == account["email"]
        assert connection.exec_driver_sql("SELECT owner_id FROM bug").scalar_one() == 259
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    assert identity_key_matches()
    original = app.config["IDENTITY_KEY"]
    app.config["IDENTITY_KEY"] = secrets.token_hex(32)
    assert not identity_key_matches()
    app.config["IDENTITY_KEY"] = original
    db.session.remove()

    downgrade(directory=MIGRATIONS, revision="47d3c2f68b11")
    with db.engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT id, email FROM users ORDER BY id").mappings()
        assert list(rows) == accounts
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []


def test_failed_conversion_can_be_retried(app):
    upgrade(directory=MIGRATIONS, revision="47d3c2f68b11")
    with db.engine.begin() as connection:
        connection.execute(
            db.text("""
            INSERT INTO users (email, password_hash, is_admin)
            VALUES ('legacy@example.org', 'legacy-hash', 0)
        """)
        )
    original = app.config.pop("IDENTITY_KEY")
    with pytest.raises(SystemExit, match="1"):
        upgrade(directory=MIGRATIONS, revision="6f310eca12bd")
    app.config["IDENTITY_KEY"] = original
    upgrade(directory=MIGRATIONS, revision="6f310eca12bd")
    assert identity_key_matches()
    assert db.session.scalar(db.text("SELECT email FROM users")) == email_index(
        "legacy@example.org"
    )
