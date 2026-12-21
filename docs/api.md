# Playtest JSON API

[Back to Playtest](../README.md) · [Self-hosting](hosting.md) · [Development](development.md)

The default local address is `http://127.0.0.1:8061`. Send request bodies as JSON with `Content-Type: application/json`. For an end-to-end Python client using disposable accounts, see [smoke.py](../smoke.py).

## Authentication

1. Send `email` and `password` to `POST /auth/register`. New passwords must contain 15–128 characters. Save the returned `recovery_code` in a password manager.
2. Send the same credentials to `POST /auth/login`. The response contains an `access_token` valid for 30 minutes.
3. Include `Authorization: Bearer <access_token>` on protected requests. Sign in again when the token expires.

| Request | Access | Success |
| --- | --- | --- |
| `GET /health` | Public | 200 when the database is reachable and the identity key check passes |
| `POST /auth/register` | Public | 201 with profile and single-use recovery code |
| `POST /auth/login` | Public | 200 with bearer token |
| `POST /auth/recover` | Email, recovery code, and new password | 200 with replacement recovery code |
| `POST /auth/recovery-code` | Signed in, current `password` | 200 with new code, invalidating the previous one |
| `POST /auth/logout` | Signed in | 204 after revoking all sessions and tokens for the account |
| `GET /auth/profile` | Signed in | 200 with the current profile |
| `PATCH /auth/profile` | Signed in | 200 with updated profile. Accepts only `name` (1–80 characters) |
| `GET /auth/admin/stats` | Administrator | 200 with the account count |

Password recovery takes `email`, `recovery_code`, and the new password in `password`. It invalidates all existing sessions and tokens. Sign in with the new password afterward.

The browser uses `POST /auth/session` to sign in with a cookie and `GET /auth/session` to resume. It sends `X-Playtest: web` and includes `X-Playtest-User` with the account ID on protected requests. This guards against an older tab saving a report after another tab switches accounts. API clients using bearer tokens don’t need those headers.

## Reports

Every report belongs to the signed-in account. The server assigns the owner and rejects client-supplied IDs in write requests.

| Request | Result |
| --- | --- |
| `POST /bugs` | 201 with the saved report, including `id` and `owner_id` |
| `GET /bugs?page=1&per_page=20` | 200 with `items`, `page`, `per_page`, and `total`. Newest first, up to 100 per page |
| `GET /bugs/{id}` | 200 with one report |
| `PUT /bugs/{id}` | 200 with the updated report |
| `DELETE /bugs/{id}` | 204 with no response body |

Both create and replace require all five fields as nonblank strings.

| Field | Contents | Character limit |
| --- | --- | ---: |
| `title` | Short summary of the bug | 150 |
| `build` | Game and build identifier | 80 |
| `steps` | Steps to reproduce the behavior | 4,000 |
| `expected` | What should have happened | 2,000 |
| `actual` | What happened instead | 2,000 |

## Errors

The JSON body includes `error.status` and `error.message`. A request for another tester’s report returns HTTP 403.

```json
{"error": {"status": 403, "message": "Only the owner can access this report"}}
```

Invalid input returns 400, missing or expired credentials return 401, and a missing report returns 404. A duplicate registration returns 409. A 429 response includes the number of seconds to wait in `Retry-After`. The health check tests the identity key against the first account if one exists. It returns 503 if that check fails or the database is unavailable.
