"""Create project-local secrets once. Never overwrite existing settings."""
import os
import secrets

with open(".env", "x", opener=lambda path, flags: os.open(path, flags, 0o600)) as env:
    for name in ("JWT_SECRET_KEY", "IDENTITY_KEY", "POSTGRES_PASSWORD"):
        print(f"{name}={secrets.token_hex(32)}", file=env)
