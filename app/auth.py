import re
from datetime import datetime, timezone
from functools import wraps

import jwt
from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from . import db, error

auth = Blueprint("auth", __name__, url_prefix="/auth")


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(254), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    name = db.Column(db.String(80))
    is_admin = db.Column(db.Boolean, nullable=False, default=False)

    def public(self):
        return dict(id=self.id, email=self.email, name=self.name, is_admin=self.is_admin)


def authenticated(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            return error(401, "Bearer token required")
        try:
            claims = jwt.decode(token, current_app.config["JWT_SECRET_KEY"],
                                algorithms=["HS256"], options={"require": ["sub", "exp"]})
            g.user = db.session.get(User, int(claims["sub"]))
        except (jwt.InvalidTokenError, ValueError):
            return error(401, "Invalid or expired token")
        if g.user is None:
            return error(401, "Account unavailable")
        return view(*args, **kwargs)
    return wrapped


@auth.post("/register")
@auth.post("/login")
def credentials():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) != {"email", "password"}:
        return error(400, "Provide email and password only")
    email, password = data["email"], data["password"]
    if not isinstance(email, str) or not isinstance(password, str):
        return error(400, "Credentials must be strings")
    email = email.strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return error(400, "Invalid email")
    if not password.strip() or len(password) > 128:
        return error(400, "Invalid password length")
    if request.path.endswith("/register"):
        if len(password) < 12:
            return error(400, "Use at least 12 characters")
        user = User(email=email, password_hash=generate_password_hash(password))
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return error(409, "Email already registered")
        return jsonify(user.public()), 201

    user = db.session.scalar(db.select(User).filter_by(email=email))
    if not user or not check_password_hash(user.password_hash, password):
        return error(401, "Invalid credentials")
    now = datetime.now(timezone.utc)
    config = current_app.config
    token = jwt.encode({"sub": str(user.id), "iat": now,
                        "exp": now + config["JWT_ACCESS_TOKEN_EXPIRES"]},
                       config["JWT_SECRET_KEY"], algorithm="HS256")
    return jsonify(access_token=token)


@auth.route("/profile", methods=["GET", "PATCH"])
@authenticated
def profile():
    if request.method == "PATCH":
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or set(data) != {"name"}:
            return error(400, "Provide name only")
        name = data["name"]
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            return error(400, "Name must contain 1 to 80 characters")
        g.user.name = name.strip()
        db.session.commit()
    return jsonify(g.user.public())


@auth.get("/admin/stats")
@authenticated
def stats():
    if not g.user.is_admin:
        return error(403, "Administrator access required")
    return jsonify(users=db.session.scalar(db.select(db.func.count(User.id))))
