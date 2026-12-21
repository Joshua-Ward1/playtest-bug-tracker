# Hosting Playtest

[Back to Playtest](../README.md) · [Development](development.md) · [API reference](api.md)

Each installation has its own accounts and reports. The default [Docker Compose setup](../README.md#run-locally) listens on `127.0.0.1:8061` and keeps PostgreSQL on the internal Docker network.

**Registration is open to everyone who can reach the app.** If your playtest is invite-only, restrict access at the network or proxy before you share the address. The app separates reports by account. The database operator can still read report text and profile names.

## Local configuration

Run [setup_env.py](../setup_env.py) once per fresh installation. It generates three independent secrets in a private `.env` file and refuses to overwrite an existing one. [The template](../.env.example) lists the variable names. Git ignores the real file.

Keep a secure backup of the keys separately from the database. Changing `POSTGRES_PASSWORD` in the file won’t change the password on an existing PostgreSQL volume.

## Deploying the Docker image

Use a Docker host with HTTPS and a persistent PostgreSQL database. The [image](../Dockerfile) applies pending migrations and starts Gunicorn on `PORT` (default `8000`). Start one replica during migrations. Configure the host to check `/health` and wait for HTTP 200 before routing traffic.

| Setting | What it controls |
| --- | --- |
| `APP_CONFIG` | The image uses `production`. Local Flask development defaults to `development`. |
| `DATABASE_URL` | Required in production. Use the private connection string and enable TLS for a remote database. |
| `JWT_SECRET_KEY` | Signs API tokens and supplies key material for browser sessions. |
| `IDENTITY_KEY` | Protects login addresses and allows account lookup. Keep this value stable. |
| `LOCAL_HTTP` | Local Compose sets this to `1` for loopback HTTP. Leave it unset on the public server. |
| `PLAYTEST_DEMO` | Set to `1` to display a temporary demo notice. The notice has no effect on data retention. |

For a new installation, generate independent values of at least 32 random characters for both keys. Keep them in the host’s secret settings. The optional [Render blueprint](../render.yaml) generates the keys for a new service, asks for the database URL, and uses manual deployments.

## Upgrades

1. Pause writes and back up the database and keys. Older backups may contain plaintext login addresses.
2. Before the first email migration, set a permanent `IDENTITY_KEY`. If migration `6f310eca12bd` already ran without one, the signing key in use at that time also protects the addresses. Set `IDENTITY_KEY` to that original value before rotating `JWT_SECRET_KEY`.
3. Start the new image or run `flask db upgrade` in the Python environment. Verify `/health`, then sign in and open a saved report. Older password hashes upgrade on successful sign-in.

Losing the identity key or replacing it without re-encrypting existing addresses breaks account lookup. Older app versions can’t read the new format. Downgrading past `6f310eca12bd` requires the original key and restores plaintext email addresses.

## Account recovery

From **Sign in**, select **Forgot password?** and enter the account email, saved recovery code, and new password. Save the replacement code. The old code, browser sessions, and API tokens stop working.

If you still know the password, sign in to set up or replace a recovery code. Email addresses are unverified. There’s no reset by email if you lose both the password and the code.

## Privacy and access

[Account storage](../app/auth.py) uses salted Argon2id password hashes and stores only a digest of each recovery code. [Login addresses](../app/identity.py) use Fernet encryption and a keyed lookup index. Duplicate registration responses can reveal that an address already has an account.

Production browser cookies use `HttpOnly`, `Secure`, and `SameSite=Strict`. Keep credentialed CORS disabled. Exclude request bodies, cookies, tokens, and recovery codes from logs.

[Attempt limits](../app/throttle.py) apply per login address and network source over five-minute windows. Clients behind the same proxy can share a limit. A throttled request returns HTTP 429 with a `Retry-After` header.
