import hmac
import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from .config import configs
from .extensions import db, migrate


def error(status, message):
    return jsonify(error={"status": status, "message": message}), status


def create_app(config_name=None):
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    app = Flask(__name__)
    name = config_name or os.getenv("APP_CONFIG", "development")
    app.config.from_object(configs[name])
    uri = os.getenv("DATABASE_URL")
    if name == "production" and not uri:
        raise RuntimeError("Set DATABASE_URL in production")
    if uri and not app.testing:
        if uri.startswith(("postgres://", "postgresql://")):
            uri = "postgresql+psycopg://" + uri.split("://", 1)[1]
        app.config["SQLALCHEMY_DATABASE_URI"] = uri
    app.config["JWT_SECRET_KEY"] = os.getenv("JWT_SECRET_KEY")
    if len(app.config["JWT_SECRET_KEY"] or "") < 32:
        raise RuntimeError("Set JWT_SECRET_KEY to at least 32 random characters")
    app.config["PLAYTEST_DEMO"] = os.getenv("PLAYTEST_DEMO") == "1"
    # Older installs only have a signing key. The value in use during the
    # first email migration must remain stable for this database.
    signing_key = app.config["JWT_SECRET_KEY"]
    app.config["IDENTITY_KEY"] = os.getenv("IDENTITY_KEY") or signing_key
    if len(app.config["IDENTITY_KEY"]) < 32:
        raise RuntimeError("Set IDENTITY_KEY to at least 32 random characters")
    app.config["SECRET_KEY"] = hmac.digest(signing_key.encode(), b"playtest:session:v1", "sha256")
    if name == "production" and os.getenv("LOCAL_HTTP") != "1":
        app.config.update(SESSION_COOKIE_SECURE=True, SESSION_COOKIE_NAME="__Host-playtest")
    db.init_app(app)
    migrate.init_app(app, db)

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return error(exc.code, exc.description)

    @app.after_request
    def protect(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'"
        )
        if app.config["SESSION_COOKIE_SECURE"]:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    from .auth import auth
    from .bugs import bugs
    from .main import main

    app.register_blueprint(main)
    app.register_blueprint(auth)
    app.register_blueprint(bugs)
    return app
