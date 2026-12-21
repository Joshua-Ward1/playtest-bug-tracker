from datetime import timedelta
from typing import ClassVar


class Config:
    MAX_CONTENT_LENGTH = 64 * 1024
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=30)
    SQLALCHEMY_ENGINE_OPTIONS: ClassVar = {"pool_pre_ping": True, "hide_parameters": True}
    PERMANENT_SESSION_LIFETIME = JWT_ACCESS_TOKEN_EXPIRES
    SESSION_COOKIE_NAME = "playtest"
    SESSION_COOKIE_SAMESITE = "Strict"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_REFRESH_EACH_REQUEST = False


class DevelopmentConfig(Config):
    SQLALCHEMY_DATABASE_URI = "sqlite:///playtest.db"


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"


class ProductionConfig(Config):
    DEBUG = False


configs = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
