"""Authentication workflows with disposable keys and in-memory databases."""

import hashlib
import secrets

import pytest
from itsdangerous import TimestampSigner
from werkzeug.security import generate_password_hash

from app import create_app, db, throttle
from app.auth import User, passwords
from app.identity import decrypt_email, email_index, encrypt_email

WEB = {"X-Playtest": "web"}


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr("app.load_dotenv", lambda *args: None)
    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_hex(32))
    monkeypatch.setenv("IDENTITY_KEY", secrets.token_hex(32))
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.delenv("LOCAL_HTTP", raising=False)
    monkeypatch.setattr(throttle, "time", lambda: 301)


@pytest.fixture
def client():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
    return app.test_client()


def credentials(email="tester@example.org"):
    return {"email": email, "password": secrets.token_hex(16)}


def register(client, data):
    response = client.post("/auth/register", json=data)
    assert response.status_code == 201
    assert response.headers["Cache-Control"] == "no-store"
    return response.json["recovery_code"]


def sign_in(client, data):
    response = client.post("/auth/session", json=data, headers=WEB)
    assert response.status_code == 200
    assert set(response.json) == {"id", "has_recovery"}
    return {**WEB, "X-Playtest-User": str(response.json["id"])}


def test_credentials_at_rest_and_public_responses(client):
    data = credentials(" Tester@Example.ORG ")
    code = register(client, data)
    with client.application.app_context():
        account = db.session.scalars(db.select(User)).one()
        assert account.email == email_index("tester@example.org")
        assert decrypt_email(account.encrypted_email) == "tester@example.org"
        assert "tester@example.org" not in account.encrypted_email
        assert account.password_hash.startswith("$argon2id$")
        assert passwords.verify(account.password_hash, data["password"])
        assert account.recovery_hash == hashlib.sha256(code.encode()).hexdigest()
    headers = sign_in(client, dict(data, email="tester@example.org"))
    with client.session_transaction() as state:
        assert set(state) == {"uid", "ver"}
    profile = client.get("/auth/profile", headers=headers)
    assert set(profile.json) == {"email", "id", "name", "is_admin"}
    assert profile.json["email"] == "tester@example.org"
    assert code not in profile.text and data["password"] not in profile.text


def test_https_session_cookie():
    app = create_app("production")
    with app.app_context():
        assert str(db.engine.url) == "sqlite://"
        db.create_all()
    browser = app.test_client()
    data = credentials()
    register(browser, data)
    response = browser.post("/auth/session", headers=WEB, json=data, base_url="https://localhost")
    cookie = response.headers["Set-Cookie"]
    assert cookie.startswith("__Host-playtest=") and "Domain=" not in cookie
    for attribute in ("Secure", "HttpOnly", "Path=/", "SameSite=Strict"):
        assert attribute in cookie
    assert "Strict-Transport-Security" in response.headers


def test_browser_requires_cookie_and_request_headers(client):
    data = credentials()
    register(client, data)
    assert client.post("/auth/session", json=data).status_code == 403
    headers = sign_in(client, data)
    assert client.get("/auth/session", headers=WEB).json == {"id": 1, "has_recovery": True}
    assert client.get("/auth/session").status_code == 401
    for missing in ({}, WEB, {"X-Playtest-User": "1"}, {**headers, "X-Playtest": "other"}):
        assert client.get("/bugs", headers=missing).status_code == 401
        assert client.post("/auth/logout", headers=missing).status_code == 401
    preflight = client.options(
        "/bugs",
        headers={
            "Origin": "https://other.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "X-Playtest, X-Playtest-User",
        },
    )
    assert "Access-Control-Allow-Origin" not in preflight.headers
    assert client.get("/bugs", headers=headers).status_code == 200
    malformed = {**headers, "Authorization": "Bearer invalid"}
    assert client.get("/bugs", headers=malformed).status_code == 401
    client.set_cookie(client.application.config["SESSION_COOKIE_NAME"], "invalid")
    assert client.get("/bugs", headers=headers).status_code == 401


def test_account_switch_rejects_stale_tab(client):
    first, second = credentials(), credentials("second@example.org")
    register(client, first)
    register(client, second)
    stale = sign_in(client, first)
    current = sign_in(client, second)
    assert client.get("/bugs", headers=stale).status_code == 401
    assert client.patch("/auth/profile", headers=stale, json={"name": "Changed"}).status_code == 401
    assert client.post("/auth/logout", headers=stale).status_code == 401
    assert client.get("/auth/profile", headers=current).json["name"] is None


@pytest.mark.parametrize("action", ["logout", "recover"])
def test_revoke_browser_and_api_access(client, action):
    data = credentials()
    code = register(client, data)
    headers = sign_in(client, data)
    second_browser = client.application.test_client()
    sign_in(second_browser, data)
    token = client.post("/auth/login", json=data).json["access_token"]
    bearer = {"Authorization": "Bearer " + token}
    assert client.get("/bugs", headers=bearer).status_code == 200
    if action == "logout":
        assert client.post("/auth/logout", headers=headers).status_code == 204
    else:
        reset = {**credentials(), "recovery_code": code}
        invalid = client.post("/auth/recover", json=dict(reset, recovery_code="invalid"))
        unknown = client.post("/auth/recover", json=dict(reset, email="other@example.org"))
        assert invalid.status_code == unknown.status_code == 401 and invalid.json == unknown.json
        assert client.get("/bugs", headers=headers).status_code == 200
        result = client.post("/auth/recover", json=reset)
        assert result.status_code == 200 and result.json["recovery_code"] != code
        assert client.post("/auth/recover", json=reset).status_code == 401
        with client.application.app_context():
            saved = db.session.get(User, 1).recovery_hash
            assert saved == hashlib.sha256(result.json["recovery_code"].encode()).hexdigest()
        assert client.post("/auth/login", json=data).status_code == 401
        data["password"] = reset["password"]
    assert client.get("/auth/session", headers=WEB).status_code == 401
    assert second_browser.get("/bugs", headers=headers).status_code == 401
    assert client.get("/bugs", headers=bearer).status_code == 401
    assert sign_in(client, data) == headers


def test_legacy_password_upgrades_only_after_sign_in(client):
    data = credentials()
    data["password"] = secrets.token_hex(6)  # Valid before the minimum increased to 15.
    old_hash = generate_password_hash(data["password"])
    with client.application.app_context():
        db.session.add(
            User(
                email=email_index(data["email"]),
                encrypted_email=encrypt_email(data["email"]),
                password_hash=old_hash,
            )
        )
        db.session.commit()
    assert client.post("/auth/login", json=credentials()).status_code == 401
    with client.application.app_context():
        assert db.session.get(User, 1).password_hash == old_hash
    headers = sign_in(client, data)
    with client.application.app_context():
        assert db.session.get(User, 1).password_hash.startswith("$argon2id$")
    assert client.get("/auth/session", headers=WEB).json["has_recovery"] is False
    result = client.post(
        "/auth/recovery-code", headers=headers, json={"password": data["password"]}
    )
    assert result.status_code == 200 and result.json["recovery_code"]
    assert client.get("/auth/session", headers=WEB).json["has_recovery"] is True


def test_rotation_requires_current_password_and_invalidates_old_code(client):
    data = credentials()
    original = register(client, data)
    password = {"password": data["password"]}
    assert client.post("/auth/recovery-code", json=password).status_code == 401
    headers = sign_in(client, data)
    denied = client.post("/auth/recovery-code", json={"password": "wrong"}, headers=headers)
    assert denied.status_code == 403
    replacement = client.post("/auth/recovery-code", json=password, headers=headers).json[
        "recovery_code"
    ]
    reset = credentials()
    for code, expected in ((original, 401), (replacement, 200)):
        assert (
            client.post("/auth/recover", json=dict(reset, recovery_code=code)).status_code
            == expected
        )


def test_browser_and_api_share_normalized_login_limit(client, monkeypatch):
    monkeypatch.setitem(throttle.LIMITS, "login", (20, 1))
    data = credentials()
    register(client, data)
    assert client.post("/auth/login", json=credentials(" TESTER@example.org ")).status_code == 401
    response = client.post("/auth/session", json=data, headers=WEB)
    assert response.status_code == 429 and int(response.headers["Retry-After"]) > 0
    assert client.get("/auth/session", headers=WEB).status_code == 401


def test_wrong_identity_key_blocks_mixed_storage(client):
    register(client, credentials())
    client.application.config["IDENTITY_KEY"] = secrets.token_hex(32)
    assert client.get("/health").status_code == 503
    assert client.post("/auth/register", json=credentials("new@example.org")).status_code == 503
    with client.application.app_context():
        assert db.session.scalar(db.select(db.func.count(User.id))) == 1


def test_new_password_policy_and_malformed_credentials(client):
    for change in (
        {"password": "a" * 14},
        {"password": "a" * 129},
        {"email": "t\x00@example.org"},
        {"email": "t\ud800@example.org"},
        {"is_admin": True},
        {"password": None},
    ):
        assert client.post("/auth/register", json={**credentials(), **change}).status_code == 400
    original = credentials()
    code = register(client, original)
    assert client.post("/auth/recover", json=credentials()).status_code == 400
    weak = dict(original, password="a" * 14, recovery_code=code)
    assert client.post("/auth/recover", json=weak).status_code == 400
    assert client.post("/auth/recover", json=dict(weak, password="a" * 15)).status_code == 200


def test_registration_recovery_and_rotation_limits(client, monkeypatch):
    for action in ("register", "recover", "rotate"):
        monkeypatch.setitem(throttle.LIMITS, action, (20, 1))
    data = credentials()
    code = register(client, data)
    assert client.post("/auth/register", json=data).status_code == 429
    headers = sign_in(client, data)
    wrong = {"password": "wrong"}
    assert client.post("/auth/recovery-code", json=wrong, headers=headers).status_code == 403
    right = {"password": data["password"]}
    assert client.post("/auth/recovery-code", json=right, headers=headers).status_code == 429
    reset = dict(credentials(), recovery_code="wrong")
    assert client.post("/auth/recover", json=reset).status_code == 401
    assert client.post("/auth/recover", json=dict(reset, recovery_code=code)).status_code == 429
    assert client.get("/bugs", headers=headers).status_code == 200


def test_browser_session_expires_after_thirty_minutes(client, monkeypatch):
    data = credentials()
    register(client, data)
    now = 1_800_000_000
    monkeypatch.setattr(TimestampSigner, "get_timestamp", lambda self: now)
    headers = sign_in(client, data)
    now += 29 * 60
    assert client.get("/bugs", headers=headers).status_code == 200
    now += 61
    assert client.get("/bugs", headers=headers).status_code == 401
