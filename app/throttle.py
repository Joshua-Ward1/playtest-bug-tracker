"""Shared, short-lived attempt counters for credential checks."""

import hmac
from ipaddress import IPv6Address, IPv6Network, ip_address
from time import time

from flask import current_app, request

from . import db, error

WINDOW = 300
# Each action has an independent budget per source and per normalized email.
LIMITS = {"login": (50, 8), "register": (20, 4), "recover": (30, 5), "rotate": (30, 5)}

buckets = db.Table(
    "auth_throttle",
    db.Column("bucket", db.LargeBinary(32), primary_key=True),
    db.Column("expires_at", db.BigInteger, nullable=False, index=True),
    db.Column("attempts", db.Integer, nullable=False),
)

# SQLite and PostgreSQL both serialize this update on the bucket. A full bucket
# returns no row and further retries neither increment it nor extend its life.
_consume = db.text("""
    INSERT INTO auth_throttle (bucket, expires_at, attempts)
    VALUES (:bucket, :expires, 1)
    ON CONFLICT (bucket) DO UPDATE SET attempts = auth_throttle.attempts + 1
    WHERE auth_throttle.attempts < :cap
    RETURNING attempts
""")


def _source():
    # Only the server or explicitly trusted proxy middleware sets remote_addr.
    try:
        address = ip_address(request.remote_addr)
    except ValueError:
        return "unknown"
    if isinstance(address, IPv6Address):
        return str(address.ipv4_mapped or IPv6Network((address, 64), strict=False))
    return str(address)


def check_limit(action, email):
    """Return a 429 response when either budget is exhausted, else None."""
    now = int(time())
    expires = now - now % WINDOW + WINDOW
    key = current_app.config["JWT_SECRET_KEY"].encode()
    source_cap, email_cap = LIMITS[action]
    expired = (
        db.select(buckets.c.bucket)
        .where(buckets.c.expires_at <= now)
        .order_by(buckets.c.expires_at)
        .limit(64)
        .with_for_update(skip_locked=True)
    )

    # Count attempts independently of any later auth or registration rollback.
    # Checking the source first bounds new rows even when emails keep changing.
    with db.engine.begin() as connection:
        connection.execute(db.delete(buckets).where(buckets.c.bucket.in_(expired)))
        for scope, value, cap in (("source", _source(), source_cap), ("email", email, email_cap)):
            message = f"throttle:v1:{expires}:{action}:{scope}:{value}".encode()
            bucket = hmac.digest(key, message, "sha256")
            result = connection.execute(
                _consume, {"bucket": bucket, "expires": expires, "cap": cap}
            )
            if result.scalar() is None:
                body, status = error(429, "Too many attempts. Please try again in a few minutes.")
                return body, status, {"Retry-After": str(expires - now)}
