# Playtest Bug Tracker

[![Backend checks](https://github.com/Joshua-Ward1/playtest-bug-tracker/actions/workflows/check.yml/badge.svg)](https://github.com/Joshua-Ward1/playtest-bug-tracker/actions/workflows/check.yml)

Host a bug tracker for any game, genre or platform. Playtest pairs a browser interface with a Flask API and PostgreSQL.

Anyone who can reach your installation can sign up. Each account has its own list of reports across games. Accounts and reports stay on that installation. Use **Copy report** to share a bug with your team. Nothing posts automatically to GitHub.

> **[Temporary live demo](https://playtest-bug-tracker.onrender.com/)** for evaluation only. Use a disposable email address, a unique throwaway password and fictional reports. The demo may be reset or taken offline. Run your own copy to keep your data.

## Run with Docker Compose

Install Git, Python 3.12 and Docker with Compose v2. For an existing installation, [read the upgrade notes](#upgrade-an-existing-installation) before starting the new image.

```sh
git clone https://github.com/Joshua-Ward1/playtest-bug-tracker.git
cd playtest-bug-tracker
python3 setup_env.py
docker compose up --build --wait
curl -i http://127.0.0.1:8061/health
```

Expect HTTP 200 with `{"status":"ok"}`. Open [Playtest on localhost](http://127.0.0.1:8061/) and choose **Create account**, even if you host the app. There are no default logins. Save the single-use recovery code in a password manager.

Choose **+ New report** to record the game and build, steps to reproduce, expected result and actual result. Open a saved report to edit, copy or delete it.

- Run `python3 smoke.py` to check ownership with two disposable accounts. The script deletes its report and leaves both accounts.
- Use `docker compose logs api` to diagnose startup problems.
- Stop with `docker compose down`. The named volume retains PostgreSQL data. Restart with `docker compose up --wait`.

[setup_env.py](setup_env.py) generates the three secrets in [.env.example](.env.example) and never overwrites an existing `.env`. Back up `.env` securely. [.gitignore](.gitignore) excludes it. `POSTGRES_PASSWORD` only initializes a new database.

## Develop locally with SQLite

From the cloned repository, run `python3 setup_env.py` once if `.env` is missing. Stop Compose first to free port 8061. Leave `DATABASE_URL` unset to use `instance/playtest.db`.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
flask db upgrade
python -m pytest -q
flask run --port 8061
```

Tests use in-memory SQLite. After a model change, review the revision from `flask db migrate` before running `flask db upgrade` and `flask db check`.

## Host your own installation

[Compose](compose.yaml) binds to localhost. To serve the [Docker image](Dockerfile) publicly, use HTTPS and a dedicated PostgreSQL database. On Render, create a Blueprint from [render.yaml](render.yaml) and supply `DATABASE_URL`. The Blueprint generates both keys for a new install and uses manual deployments.

| Setting | Purpose |
| --- | --- |
| `APP_CONFIG` | The Docker image sets `production`. Local development defaults to `development`. |
| `DATABASE_URL` | Required in production. Use a private PostgreSQL connection string with TLS for a remote database. |
| `JWT_SECRET_KEY` | Signs API tokens and provides key material for browser sessions. |
| `IDENTITY_KEY` | Protects login addresses. Back it up separately from the database. |
| `PLAYTEST_DEMO=1` | Shows a temporary demo warning. Off by default. It doesn't expire or delete data. |

Store independent keys of at least 32 random characters in the host's secret settings. Leave `LOCAL_HTTP` unset outside local Compose. Start one replica to run migrations before Gunicorn starts on `PORT` (default 8000). Check `/health` before accepting traffic.

## Upgrade an existing installation

1. Stop writes and back up the database and current keys. Older backups may contain plaintext email addresses.
2. **Set a stable `IDENTITY_KEY` before the first email migration.** If revision `6f310eca12bd` already ran without one, set `IDENTITY_KEY` to the exact `JWT_SECRET_KEY` used at migration time before rotating the signing key. Losing or replacing the identity key without re-encrypting the data breaks account lookup.
3. Run `flask db upgrade` or start the Docker image. The migration preserves account IDs and report ownership. Verify `/health` and sign in again. Older password hashes upgrade on successful login.

Older versions can't read the new email format. Downgrading past `6f310eca12bd` requires the original identity key and restores plaintext addresses.

## Account recovery and privacy

Use **Sign in → Forgot password?** with your email, saved recovery code and a new password. Save the replacement code. Recovery signs you out everywhere. If you still know your password, sign in to set up or replace a code. Email addresses are unverified. There is no email reset if you lose both the password and the code.

[Authentication](app/auth.py) stores salted Argon2id password hashes and recovery code digests. [Email storage](app/identity.py) uses Fernet encryption and a keyed lookup index. Duplicate registration can reveal that an address is registered. The database operator can read report text and profile names. Keep secrets out of reports.

Browser sessions use HttpOnly, SameSite=Strict cookies with Secure enabled in production over HTTPS. Keep credentialed CORS disabled. Avoid logging request bodies, cookies, tokens or recovery codes. [Attempt limits](app/throttle.py) apply per address and network source over five minutes. Clients behind one proxy can share a limit.

## JSON API

Register with `email` and `password` (15–128 characters), save the returned `recovery_code`, then log in. Send `Authorization: Bearer <access_token>` on protected requests. Tokens and browser sessions expire after 30 minutes.

| Route | Action |
| --- | --- |
| `GET /health` | Check database access and the identity key against an existing account. |
| `POST /auth/register`, `POST /auth/login` | Create an account or obtain a bearer token. |
| `POST /auth/recover` | Submit `email`, `recovery_code` and a new `password`. |
| `POST /auth/recovery-code`, `POST /auth/logout` | Replace the code with your current password or revoke all sessions and tokens. |
| `GET /auth/profile`, `PATCH /auth/profile` | Read your profile or change only `name`. |
| `GET /auth/admin/stats` | Return the account count to administrators. |
| `GET /bugs?page=1&per_page=20`, `POST /bugs` | List your reports newest first (up to 100 per page) or create one. |
| `GET`, `PUT`, `DELETE` on `/bugs/{id}` | Read, replace or delete a report you own. |

[Report writes](app/bugs.py) require five nonblank strings. Limit `title` to 150 characters, `build` to 80, `steps` to 4000 and both `expected` and `actual` to 2000 each. The server assigns ownership. Errors include `error.status` and `error.message`. A 429 response includes `Retry-After`.

## Fonts

Playtest serves [Jersey 10](app/static/fonts/jersey-OFL.txt) and [DM Sans](app/static/fonts/dm-sans-OFL.txt) locally under the SIL Open Font License 1.1.
