from datetime import timedelta


class Config:
    MAX_CONTENT_LENGTH = 64 * 1024
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=30)
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}


class DevelopmentConfig(Config):
    SQLALCHEMY_DATABASE_URI = "sqlite:///playtest.db"


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"


class ProductionConfig(Config):
    DEBUG = False


configs = {"development": DevelopmentConfig, "testing": TestingConfig,
           "production": ProductionConfig}
