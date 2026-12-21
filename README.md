# Playtest Bug Tracker

[![Backend checks](https://github.com/Joshua-Ward1/playtest-bug-tracker/actions/workflows/check.yml/badge.svg)](https://github.com/Joshua-Ward1/playtest-bug-tracker/actions/workflows/check.yml)

Capture reproducible game bugs in a browser. Record the build, steps, expected behavior and actual result, then copy a formatted report into your team’s issue tracker.

**Browser workspace** · **Flask REST API** · **PostgreSQL or SQLite** · **Docker Compose**

## File your first bug

Open [the local tracker](http://127.0.0.1:8061) after starting the app below. Choose **Create an account** and select **+ New report**. Record what happened while the details are fresh. On your next run, open the report, refine the steps and select **Copy report**.

Reports are private to their author. Copying a report puts its text on your clipboard. You decide where to share it. The browser keeps the token in memory, so refreshing the page requires signing in again.

## Run with Docker Compose

Install Docker with Compose v2, Git and Python 3.12. From a terminal run the following once. If you already have the project folder, start inside it with the third command.

```sh
git clone https://github.com/Joshua-Ward1/playtest-bug-tracker.git
cd playtest-bug-tracker
python3 setup_env.py
docker compose up --build --wait
curl -i http://127.0.0.1:8061/health
python3 smoke.py
```

Expect HTTP 200 and `{"status":"ok"}`. The smoke test creates two synthetic accounts, checks that only the owner can read a report and deletes the report. It leaves the accounts in the local database. Run `docker compose logs api` if startup fails. Stop with `docker compose down`. The named volume retains data. Keep the same .env for subsequent starts. Changing the initial database password in .env alone will not update an existing database.

Only the API binds to localhost. Postgres stays on the Compose network. The setup script creates a private .env with random hex values for both variables in .env.example. It refuses to replace an existing file. Keep that file out of Git.

## Develop with SQLite

From the project root, run setup_env.py once if .env is missing. Use Python 3.12.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
flask db upgrade
flask routes
python -m pytest -q
flask run --port 8061
```

Run smoke.py in a second terminal. Stop the server with Ctrl+C. The development database lives in instance/. Tests use a separate in-memory database. Use only one server on port 8061 at a time.

## Environment variables

Run `python3 setup_env.py` once, or copy `.env.example` to `.env` and fill both blank values with independent random hex strings.

- `JWT_SECRET_KEY` signs access tokens. Use at least 32 random characters.
- `POSTGRES_PASSWORD` initializes the Compose database. Use hex to keep the connection URL valid.
- `APP_CONFIG` defaults to development. The Docker image selects production.
- `DATABASE_URL` overrides local SQLite in development and is required in production. Compose supplies it automatically. Test mode always uses in-memory SQLite.

## Database migrations

Run `flask db upgrade` on a fresh local clone and after pulling new migrations. Docker runs this step on startup. The migrations folder already exists, so skip `flask db init`.

After changing a model locally, run `flask db migrate -m "Describe the schema change"`. Review the generated revision for data loss before applying it. Run `flask db upgrade`, then `flask db check` and the tests. Commit the revision with the model change. Back up persistent data before deploying schema changes.

## API reference

Send JSON. After login pass `Authorization: Bearer <access_token>` on protected requests. Tokens expire after 30 minutes. Log in again to obtain a new one.

|Method and route|Access and input|Success|
|---|---|---|
|GET /health|Public database connectivity check|200|
|POST /auth/register|Public, email and password (12–128 characters)|201|
|POST /auth/login|Public, email and password|200 with access_token|
|GET /auth/profile|Current tester|200|
|PATCH /auth/profile|Current tester, name only|200|
|GET /auth/admin/stats|Administrator, account count only|200|
|POST /bugs|Signed-in tester, all five fields below|201|
|GET /bugs?page=1&per_page=20|Own reports, newest first, maximum 100 per page|200 with items, page, per_page and total|
|GET /bugs/{id}|Owner|200|
|PUT /bugs/{id}|Owner, replace all five fields|200|
|DELETE /bugs/{id}|Owner|204 with no body|

Example request body for POST and PUT

```json
{
  "title": "Crash on pause",
  "build": "0.4",
  "steps": "Start a level and pause during the loading screen.",
  "expected": "The pause menu opens.",
  "actual": "The game closes."
}
```

Title, build, steps, expected and actual are nonblank strings limited to 150, 80, 4000, 2000 and 2000 characters respectively. The server takes owner_id from the authenticated user. Clients cannot set roles or ownership.

Errors use `{"error":{"status":403,"message":"Only the owner can access this report"}}`. Invalid input returns 400, rejected credentials or tokens 401, another owner’s report 403, a missing report 404 and a duplicate email 409.

## Project layout

```text
app/
  __init__.py    Flask factory, error handler and response headers
  main.py        Browser entry point and database health check
  auth.py        Accounts, profiles and token verification
  bugs.py        Reports, validation, pagination and ownership
  config.py      Development, testing and production settings
  extensions.py  Shared SQLAlchemy and migration objects
  static/        Browser interface in HTML, CSS and JavaScript
migrations/      Alembic database revisions
tests/           API and interface checks
compose.yaml     Local app and PostgreSQL services
Dockerfile       Gunicorn web image
setup_env.py     One-time local secret generation
smoke.py         Two-account HTTP walkthrough
```

## Follow a request through the code

1. app/__init__.py builds an app using app/config.py and binds the shared database and migration objects in app/extensions.py. The factory registers the main, auth and bugs blueprints.
2. app/auth.py hashes passwords with Werkzeug. The authenticated decorator checks the JWT signature and expiry, then looks up the account and stores it in Flask’s request context as g.user.
3. app/bugs.py filters the collection by owner before pagination. For individual reports it checks the owner before returning, updating or deleting anything. A token establishes identity. The owner check determines permission.
4. migrations/ versions the schema. tests/test_api.py checks validation, authentication, roles, pagination and isolation. smoke.py exercises a running local server.

## Deploy on Render

Create an isolated PostgreSQL database such as a [Neon Free project](https://neon.com/pricing). Keep its TLS connection string private. Open [Render Blueprints](https://dashboard.render.com/blueprints), select this repository and review `render.yaml`. It specifies one free Docker web service with manual deployments and a generated signing secret. Supply the connection string as `DATABASE_URL` when prompted. Verify the displayed plan before applying.

The database must be external because local files on the free web service are temporary. Allow for a cold start after inactivity. Verify `/health` returns 200 before testing sign-in.

## Other Docker hosts

Use a Docker web service with a separate PostgreSQL database and HTTPS. Set APP_CONFIG=production, DATABASE_URL to the private database connection URL and JWT_SECRET_KEY to a new random secret generated by the host. Keep secrets in the host’s environment settings. The image applies migrations before starting Gunicorn on PORT (default 8000). Run a single service replica during migrations. Set the health check path to /health.

Verify the public health URL and repeat the two-account workflow with disposable data. Use only synthetic data for public demos. Add rate limiting and abuse controls before accepting real users.
