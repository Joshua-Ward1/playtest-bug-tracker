import secrets
from concurrent.futures import ThreadPoolExecutor

import pytest
from flask import Flask

from app import db, throttle


@pytest.fixture
def app(tmp_path, monkeypatch):
    # A disposable file lets concurrent requests use different DB connections.
    app = Flask(__name__)
    app.config.update(
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{tmp_path / 'limits.db'}",
        JWT_SECRET_KEY=secrets.token_hex(32),
    )
    db.init_app(app)
    with app.app_context():
        throttle.buckets.create(db.engine)
    monkeypatch.setattr(throttle, "time", lambda: 601)
    yield app
    with app.app_context():
        db.engine.dispose()


def attempt(app, action, email="one@example.org", source="192.0.2.1", forwarded=""):
    with app.test_request_context(
        "/", environ_base={"REMOTE_ADDR": source}, headers={"X-Forwarded-For": forwarded}
    ):
        limited = throttle.check_limit(action, email)
        return app.make_response(limited) if limited else None


def counters(app):
    with app.app_context():
        return db.session.execute(db.select(throttle.buckets)).all()


@pytest.mark.parametrize("action", ["login", "register", "recover", "rotate"])
def test_email_limit_survives_ip_changes(app, action):
    for i in range(throttle.LIMITS[action][1]):
        assert attempt(app, action, source=f"192.0.2.{i + 1}") is None
    denied = attempt(app, action, source="198.51.100.1")
    assert denied.status_code == denied.json["error"]["status"] == 429
    assert "one@example.org" not in denied.get_data(as_text=True)
    assert attempt(app, action, email="two@example.org") is None
    other_action = "recover" if action == "login" else "login"
    assert attempt(app, other_action) is None


def test_source_limit_ignores_untrusted_headers_and_bounds_new_rows(app):
    cap = throttle.LIMITS["register"][0]
    for i in range(cap):
        assert (
            attempt(
                app, "register", f"{i}@example.org", f"2001:db8::{i}", forwarded=f"192.0.2.{i + 1}"
            )
            is None
        )
    for i in range(3):
        assert (
            attempt(
                app,
                "register",
                f"extra{i}@example.org",
                "2001:db8::ffff",
                forwarded=f"198.51.100.{i + 1}",
            ).status_code
            == 429
        )
    rows = counters(app)
    assert len(rows) == cap + 1
    assert all(len(row.bucket) == 32 and b"example.org" not in row.bucket for row in rows)
    assert attempt(app, "register", source="2001:db8:1::1") is None


def test_retry_does_not_extend_window_and_old_counters_are_removed(app, monkeypatch):
    for _ in range(throttle.LIMITS["recover"][1]):
        assert attempt(app, "recover") is None
    before = {row.bucket for row in counters(app)}
    assert attempt(app, "recover").headers["Retry-After"] == "299"
    monkeypatch.setattr(throttle, "time", lambda: 899)
    assert attempt(app, "recover").headers["Retry-After"] == "1"
    monkeypatch.setattr(throttle, "time", lambda: 900)
    assert attempt(app, "recover") is None
    rows = counters(app)
    assert len(rows) == 2
    assert all(row.bucket not in before and row.attempts == 1 for row in rows)


def test_concurrent_requests_consume_one_shared_budget(app):
    def login(i):
        return attempt(app, "login", source=f"192.0.2.{i + 1}")

    cap = throttle.LIMITS["login"][1]
    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(login, range(cap + 6)))
    assert results.count(None) == cap
    assert all(result is None or result.status_code == 429 for result in results)
