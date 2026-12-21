import hashlib
import re
import secrets
from datetime import UTC, datetime
from functools import wraps

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from flask import Blueprint, abort, current_app, g, jsonify, request, session
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash

from . import db
from .identity import decrypt_email, email_index, encrypt_email, identity_key_matches
from .throttle import check_limit

auth = Blueprint("auth", __name__, url_prefix="/auth")
passwords = PasswordHasher(memory_cost=32768, time_cost=3, parallelism=1)

# A missing account should cost roughly as much as a bad password.
DUMMY_HASH = passwords.hash(secrets.token_hex(32))


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(254), unique=True, nullable=False)  # keyed index
    encrypted_email = db.Column(db.Text, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    recovery_hash = db.Column(db.String(64))
    auth_version = db.Column(db.Integer, server_default="1", nullable=False)
    name = db.Column(db.String(80))
    is_admin = db.Column(db.Boolean, nullable=False, default=False)

    def public(self):
        return {
            "id": self.id,
            "email": decrypt_email(self.encrypted_email),
            "name": self.name,
            "is_admin": self.is_admin,
        }

    def session_info(self):
        return {"id": self.id, "has_recovery": self.recovery_hash is not None}


def bearer_identity(header):
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        abort(401, "Bearer token required")
    try:
        claims = jwt.decode(
            token,
            current_app.config["JWT_SECRET_KEY"],
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "ver"]},
        )
        return int(claims["sub"]), claims["ver"]
    except (jwt.InvalidTokenError, TypeError, ValueError):
        abort(401, "Invalid or expired token")


def browser_identity():
    user_id = session.get("uid")
    if not user_id or request.headers.get("X-Playtest") != "web":
        abort(401, "Sign in to continue.")

    # Tabs share cookies. An editor opened before an account switch still
    # belongs to the previous user, even though it now sends the new cookie.
    if request.endpoint != "auth.browser_session" and request.headers.get("X-Playtest-User") != str(
        user_id
    ):
        abort(401, "Account changed. Please sign in again.")
    return user_id, session.get("ver")


def authenticated(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        header = request.headers.get("Authorization")
        if header is not None:
            user_id, version = bearer_identity(header)
        else:
            user_id, version = browser_identity()
        g.user = db.session.get(User, user_id)
        if g.user is None or version != g.user.auth_version:
            abort(401, "Session expired. Please sign in again.")
        return view(*args, **kwargs)

    return wrapped


def valid_text(value):
    return (
        isinstance(value, str)
        and "\x00" not in value
        and not any(0xD800 <= ord(c) <= 0xDFFF for c in value)
    )


def verify_password(user, password):
    stored = user.password_hash if user else DUMMY_HASH
    if not stored.startswith("$argon2"):
        return check_password_hash(stored, password)
    try:
        return passwords.verify(stored, password) and user is not None
    except VerifyMismatchError:
        return False


def recovery_digest(code):
    # Unlike a user-chosen password, a recovery code already has 160 bits of entropy.
    return hashlib.sha256(code.strip().encode()).hexdigest()


def new_recovery_code():
    value = secrets.token_hex(20)
    return "-".join(value[i : i + 8] for i in range(0, len(value), 8))


def credentials(*, new_password=False, recovery=False):
    data = request.get_json(silent=True)
    fields = {"email", "password"}
    if recovery:
        fields.add("recovery_code")
    if not isinstance(data, dict) or set(data) != fields or not all(map(valid_text, data.values())):
        abort(400, "Check your account details.")
    email = data["email"].strip().lower()
    password = data["password"]
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        abort(400, "Enter a valid email address.")
    if not password.strip() or len(password) > 128:
        abort(400, "Invalid password length")
    if new_password and len(password) < 15:
        abort(400, "Use at least 15 characters.")
    return email, password, data.get("recovery_code")


@auth.post("/register")
def register():
    email, password, _ = credentials(new_password=True)
    if limited := check_limit("register", email):
        return limited
    if not identity_key_matches():
        abort(503, "Account storage unavailable")
    code = new_recovery_code()
    user = User(
        email=email_index(email),
        encrypted_email=encrypt_email(email),
        password_hash=passwords.hash(password),
        recovery_hash=recovery_digest(code),
    )
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409, "Could not create that account. Try signing in or using another email.")
    return jsonify(**user.public(), recovery_code=code), 201


@auth.post("/recover")
def recover():
    email, password, code = credentials(new_password=True, recovery=True)
    if limited := check_limit("recover", email):
        return limited
    replacement = new_recovery_code()
    # A single conditional write prevents two simultaneous uses of one code.
    updated = db.session.execute(
        db.update(User)
        .where(User.email == email_index(email), User.recovery_hash == recovery_digest(code))
        .values(
            password_hash=passwords.hash(password),
            recovery_hash=recovery_digest(replacement),
            auth_version=User.auth_version + 1,
        )
    )
    db.session.commit()
    if updated.rowcount != 1:
        abort(401, "Email or recovery code is incorrect.")
    session.clear()
    return jsonify(recovery_code=replacement)


def upgrade_hash(user, password):
    if user.password_hash.startswith("$argon2") and not passwords.check_needs_rehash(
        user.password_hash
    ):
        return
    # A password reset that finished during verification takes precedence.
    updated = db.session.execute(
        db.update(User)
        .where(User.id == user.id, User.auth_version == user.auth_version)
        .values(password_hash=passwords.hash(password))
    )
    db.session.commit()
    if updated.rowcount != 1:
        abort(401, "Please sign in again.")


@auth.post("/login", defaults={"browser": False})
@auth.post("/session", defaults={"browser": True})
def login(browser):
    if browser and request.headers.get("X-Playtest") != "web":
        abort(403, "Browser request required")
    email, password, _ = credentials()
    if limited := check_limit("login", email):
        return limited
    user = db.session.scalar(db.select(User).filter_by(email=email_index(email)))
    if not verify_password(user, password):
        abort(401, "Email or password is incorrect.")

    version = user.auth_version
    upgrade_hash(user, password)
    if browser:
        session.clear()
        session.update(uid=user.id, ver=version)
        return jsonify(user.session_info())
    now = datetime.now(UTC)
    config = current_app.config
    token = jwt.encode(
        {
            "sub": str(user.id),
            "iat": now,
            "ver": version,
            "exp": now + config["JWT_ACCESS_TOKEN_EXPIRES"],
        },
        config["JWT_SECRET_KEY"],
        algorithm="HS256",
    )
    return jsonify(access_token=token)


@auth.get("/session")
@authenticated
def browser_session():
    return jsonify(g.user.session_info())


@auth.post("/logout")
@authenticated
def logout():
    db.session.execute(
        db.update(User).where(User.id == g.user.id).values(auth_version=User.auth_version + 1)
    )
    db.session.commit()
    session.clear()
    return "", 204


@auth.post("/recovery-code")
@authenticated
def rotate_code():
    data = request.get_json(silent=True)
    if (
        not isinstance(data, dict)
        or set(data) != {"password"}
        or not valid_text(data["password"])
        or not 1 <= len(data["password"]) <= 128
    ):
        abort(400, "Enter your current password.")
    if limited := check_limit("rotate", decrypt_email(g.user.encrypted_email)):
        return limited
    if not verify_password(g.user, data["password"]):
        abort(403, "Current password is incorrect.")
    code = new_recovery_code()
    updated = db.session.execute(
        db.update(User)
        .where(
            User.id == g.user.id,
            User.auth_version == g.user.auth_version,
            User.recovery_hash == g.user.recovery_hash,
        )
        .values(recovery_hash=recovery_digest(code))
    )
    db.session.commit()
    if updated.rowcount != 1:
        abort(409, "Account changed. Sign in again.")
    return jsonify(recovery_code=code)


@auth.route("/profile", methods=["GET", "PATCH"])
@authenticated
def profile():
    if request.method == "PATCH":
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or set(data) != {"name"}:
            abort(400, "Provide name only")
        name = data["name"]
        if not valid_text(name) or not 1 <= len(name.strip()) <= 80:
            abort(400, "Name must contain 1 to 80 characters")
        g.user.name = name.strip()
        db.session.commit()
    return jsonify(g.user.public())


@auth.get("/admin/stats")
@authenticated
def stats():
    if not g.user.is_admin:
        abort(403, "Administrator access required")
    return jsonify(users=db.session.scalar(db.select(db.func.count(User.id))))
