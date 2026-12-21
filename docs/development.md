# Developing Playtest

[Back to Playtest](../README.md) · [Self-hosting](hosting.md) · [API reference](api.md)

## Run with SQLite

For local changes, Python 3.12 and SQLite are enough. From a fresh checkout, run the following in a macOS or Linux shell. If local secrets already exist, skip the setup script. Leave `DATABASE_URL` unset and stop Compose first if it’s using port 8061.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python setup_env.py
flask db upgrade
flask run --port 8061
```

Open [the local app](http://127.0.0.1:8061/). The development database lives in `instance/playtest.db`. Switching between SQLite and Compose switches databases, so the accounts and reports will differ.

## Tests

Run `python -m pytest -q` from the activated environment. The tests use isolated SQLite databases and don’t require a running server.

With the app running on port 8061, use `python3 smoke.py` in a second terminal to check the HTTP API. It creates two disposable accounts, saves a report, verifies that only its author can read it, and deletes the report. Both accounts remain in the local database.

The [GitHub Actions workflow](../.github/workflows/check.yml) runs the Python suite and the HTTP check against Compose and PostgreSQL. If a service fails to start, inspect `docker compose ps` and `docker compose logs api`.

## Where changes go

| Area | Files |
| --- | --- |
| App setup and response headers | [Flask factory](../app/__init__.py), [configuration](../app/config.py) |
| Browser and health check | [Public routes](../app/main.py), [template](../app/templates/index.html), [JavaScript](../app/static/app.js), [CSS](../app/static/app.css) |
| Sign-in and recovery | [Accounts](../app/auth.py), [email protection](../app/identity.py), [attempt limits](../app/throttle.py) |
| Report fields and ownership | [Report routes and model](../app/bugs.py) |
| Schema and regression tests | [Migrations](../migrations/versions), [tests](../tests) |

After a model change, run `flask db migrate -m "Describe the schema change"`. Review the generated revision before applying it with `flask db upgrade`. Run `flask db check` and the tests before committing the revision.

The interface serves [Jersey 10](../app/static/fonts/jersey-OFL.txt) and [DM Sans](../app/static/fonts/dm-sans-OFL.txt) locally under the SIL Open Font License 1.1.
