# <img src="app/static/beetle.svg" width="32" alt=""> Playtest Bug Tracker

Playtest is a self-hosted bug tracker for game developers and playtesters. Keep a private log across games and builds, then copy a report into your team’s issue tracker when you’re ready to share it.

<img src="app/static/dusk.png" width="100%" alt="A tiny explorer overlooking a mountain lake at sunset">

[Run locally](#run-locally) · [Self-hosting](docs/hosting.md) · [API reference](docs/api.md) · [Development](docs/development.md)

## During a playtest

Open **New report** while the input sequence is still fresh. Record the game and build, your steps, what you expected, and what happened. On the next run, reopen the report and trim the steps until you can reproduce the bug reliably.

**Copy report** puts the formatted text on your clipboard. Paste it into a GitHub issue, a Jira ticket, or a message to a teammate. Playtest never posts on your behalf.

**Each tester has a separate list.** Anyone who can reach your server can sign up, but two people testing the same build won’t see each other’s reports. Each installation has its own accounts and data.

## Run locally

For a fresh install, you’ll need Git, Python 3.12, and Docker with Compose v2. If you already have a database, read the [upgrade notes](docs/hosting.md#upgrades) first.

```sh
git clone https://github.com/Joshua-Ward1/playtest-bug-tracker.git
cd playtest-bug-tracker
python3 setup_env.py
docker compose up --build --wait
```

Open **[Playtest on localhost](http://127.0.0.1:8061/)** and choose **Create account**. Save the single-use recovery code in your password manager. You’ll need it to reset your password.

The setup script generates local secrets once. Compose starts Flask and PostgreSQL. A healthy installation returns `{"status":"ok"}` at [/health](http://127.0.0.1:8061/health).

Stop the app with `docker compose down`. The database stays in a Docker volume. Run `docker compose up --wait` to pick up where you left off.

## Working on Playtest

The [development guide](docs/development.md) covers SQLite, tests, and the project layout. For a script or another client, the [JSON API](docs/api.md) supports the same report workflow as the browser.

[![Backend checks](https://github.com/Joshua-Ward1/playtest-bug-tracker/actions/workflows/check.yml/badge.svg)](https://github.com/Joshua-Ward1/playtest-bug-tracker/actions/workflows/check.yml)
