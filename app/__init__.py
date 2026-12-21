import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify
from sqlalchemy import text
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
    db.init_app(app)
    migrate.init_app(app, db)

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return error(exc.code, exc.description)

    @app.get("/")
    def workspace():
        return app.send_static_file("index.html")

    @app.after_request
    def protect(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/health")
    def health():
        db.session.execute(text("SELECT 1"))
        return jsonify(status="ok")

    from .auth import auth
    from .bugs import bugs
    app.register_blueprint(auth)
    app.register_blueprint(bugs)
    return app
