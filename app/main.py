from flask import Blueprint, jsonify, render_template
from sqlalchemy.exc import SQLAlchemyError

from . import error
from .identity import identity_key_matches

main = Blueprint("main", __name__)


@main.get("/")
def workspace():
    return render_template("index.html")


@main.get("/health")
def health():
    try:
        if not identity_key_matches():
            return error(503, "Account storage unavailable")
    except SQLAlchemyError:
        return error(503, "Database unavailable")
    return jsonify(status="ok")
