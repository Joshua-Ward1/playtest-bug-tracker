from flask import Blueprint, current_app, jsonify
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from . import error
from .extensions import db

main = Blueprint("main", __name__)


@main.get("/")
def workspace():
    return current_app.send_static_file("index.html")


@main.get("/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return error(503, "Database unavailable")
    return jsonify(status="ok")
