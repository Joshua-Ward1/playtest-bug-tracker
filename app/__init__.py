import os
from datetime import timedelta

from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from werkzeug.exceptions import HTTPException

db = SQLAlchemy()
migrate = Migrate()


class Config:
    MAX_CONTENT_LENGTH = 64 * 1024
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=30)
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"


def error(status, message):
    return jsonify(error={"status": status, "message": message}), status


def create_app(config=Config):
    load_dotenv()
    app = Flask(__name__)
    uri = os.getenv("DATABASE_URL", "sqlite:///playtest.db")
    if uri.startswith(("postgres://", "postgresql://")):
        uri = "postgresql+psycopg://" + uri.split("://", 1)[1]
    app.config.update(SQLALCHEMY_DATABASE_URI=uri,
                      JWT_SECRET_KEY=os.getenv("JWT_SECRET_KEY"))
    app.config.from_object(config)
    if len(app.config["JWT_SECRET_KEY"] or "") < 32:
        raise RuntimeError("Set JWT_SECRET_KEY to at least 32 random characters")
    db.init_app(app)
    migrate.init_app(app, db)

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return error(exc.code, exc.description)

    @app.get("/health")
    def health():
        db.session.execute(text("SELECT 1"))
        return jsonify(status="ok")

    from .auth import auth
    app.register_blueprint(auth)
    from .bugs import bugs
    app.register_blueprint(bugs)
    return app
