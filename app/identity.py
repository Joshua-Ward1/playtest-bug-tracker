"""Login address storage. Revision 6f310eca12bd also uses this v1 format."""

import base64
import hmac

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from flask import current_app

from .extensions import db


def _key(purpose):
    secret = current_app.config.get("IDENTITY_KEY")
    if not isinstance(secret, str) or len(secret) < 32:
        raise RuntimeError("Set IDENTITY_KEY to at least 32 random characters")
    return HKDF(
        algorithm=hashes.SHA256(), length=32, salt=None, info=b"playtest:email:v1:" + purpose
    ).derive(secret.encode())


def email_index(normalized_email):
    """A stable, keyed lookup value for the existing unique users.email column."""
    return hmac.digest(_key(b"index"), normalized_email.encode(), "sha256").hex()


def _cipher():
    return Fernet(base64.urlsafe_b64encode(_key(b"encryption")))


def encrypt_email(normalized_email):
    return _cipher().encrypt(normalized_email.encode()).decode("ascii")


def decrypt_email(ciphertext):
    return _cipher().decrypt(ciphertext).decode()


def identity_key_matches():
    """Catch accidental key changes before storing accounts under a different key."""
    row = db.session.execute(
        db.text("SELECT email, encrypted_email FROM users ORDER BY id LIMIT 1")
    ).first()
    if row is None:
        return True
    try:
        address = decrypt_email(row.encrypted_email)
    except InvalidToken:
        return False
    return hmac.compare_digest(row.email, email_index(address.strip().lower()))
