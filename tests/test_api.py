import secrets

import jwt
import pytest

from app import create_app, db
from app.auth import User

REPORT = {
    "title": "Crash on pause",
    "build": "0.4",
    "steps": "Pause while loading",
    "expected": "Pause menu",
    "actual": "Game closes",
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_hex(32))
    app = create_app("testing")
    with app.app_context():
        db.create_all()
    return app.test_client()


def account(client, name="a"):
    payload = {"email": f"{name}@example.org", "password": secrets.token_hex(16)}
    response = client.post("/auth/register", json=payload)
    assert response.status_code == 201 and "password_hash" not in response.json
    assert client.post("/auth/register", json=payload).status_code == 409
    login = client.post("/auth/login", json=payload)
    assert login.status_code == 200
    return {"Authorization": "Bearer " + login.json["access_token"]}


def test_profile(client):
    assert client.get("/health").json == {"status": "ok"}
    headers = account(client)
    assert client.get("/auth/profile", headers=headers).json["email"] == "a@example.org"
    assert client.patch("/auth/profile", headers=headers, json={"name": "Jo"}).json["name"] == "Jo"
    assert (
        client.patch("/auth/profile", headers=headers, json={"is_admin": True}).status_code == 400
    )
    assert client.get("/auth/admin/stats", headers=headers).status_code == 403
    with client.application.app_context():
        db.session.get(User, 1).is_admin = True
        db.session.commit()
    assert client.get("/auth/admin/stats", headers=headers).json == {"users": 1}


def test_bad_credentials(client):
    account(client)
    data = {"email": "a@example.org", "password": "wrong"}
    assert client.post("/auth/login", json=data).status_code == 401
    assert client.post("/auth/register", json=data).status_code == 400
    key = client.application.config["JWT_SECRET_KEY"]
    expired = jwt.encode({"sub": "1", "exp": 1}, key, algorithm="HS256")
    for token in ["", "Bearer broken", "Bearer " + expired]:
        assert client.get("/bugs", headers={"Authorization": token}).status_code == 401


def test_two_testers(client):
    a, b = account(client), account(client, "b")
    result = client.post("/bugs", headers=a, json=REPORT)
    assert result.status_code == 201
    path = f"/bugs/{result.json['id']}"
    assert client.get(path, headers=a).json["steps"] == REPORT["steps"]
    assert client.get("/bugs", headers=b).json["items"] == []
    for method in ("GET", "PUT", "DELETE"):
        response = client.open(path, method=method, headers=b, json=REPORT)
        assert response.status_code == response.json["error"]["status"] == 403
    updated = dict(REPORT, build="0.5")
    assert client.put(path, headers=a, json=updated).json["build"] == "0.5"
    assert client.delete(path, headers=a).status_code == 204
    assert client.get(path, headers=a).status_code == 404


@pytest.mark.parametrize(
    "data",
    [
        {},
        [],
        dict(REPORT, steps=" "),
        dict(REPORT, owner_id=2),
        dict(REPORT, build=42),
        dict(REPORT, title="x" * 151),
    ],
)
def test_invalid_reports(client, data):
    assert client.post("/bugs", headers=account(client), json=data).status_code == 400


def test_pagination(client):
    a = account(client)
    for i in range(3):
        client.post("/bugs", headers=a, json=dict(REPORT, title=str(i)))
    page = client.get("/bugs?page=2&per_page=2", headers=a).json
    assert page["total"] == 3 and [x["title"] for x in page["items"]] == ["0"]
    for path in ["/bugs/abc", "/bugs?page=0", "/bugs?per_page=101"]:
        assert client.get(path, headers=a).status_code == 400


def test_workspace(client):
    response = client.get("/")
    assert response.status_code == 200 and b"Playtest" in response.data
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert b"EXAMPLE REPORT" not in response.data.upper()
    for phrase in (
        "Anyone can sign up",
        "any game or genre",
        "private to your account",
        "Copy one",
        "Forgot password?",
        "Save",
        "GitHub",
    ):
        assert phrase in " ".join(response.text.split())
    for path in (
        "/static/app.css",
        "/static/app.js",
        "/static/beetle.svg",
        "/static/dusk.png",
        "/static/fonts/jersey.woff2",
        "/static/fonts/dm-sans.woff2",
    ):
        assert client.get(path).status_code == 200


def test_health_outage(client, monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError

    def unavailable(*args, **kwargs):
        raise SQLAlchemyError("private details")

    monkeypatch.setattr(db.session, "execute", unavailable)
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json == {"error": {"message": "Database unavailable", "status": 503}}


def test_demo_notice_is_opt_in(client):
    client.application.config["PLAYTEST_DEMO"] = False
    assert "Temporary demo" not in client.get("/").text
    client.application.config["PLAYTEST_DEMO"] = True
    assert "Temporary demo" in client.get("/").text
