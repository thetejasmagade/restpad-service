# RestPad Cron Jobs service

Calls a URL on a schedule each person sets. A separate service from
restpad-service (Go), written in Python with FastAPI. It shares the Postgres
server but owns the `cron` schema, and only reads `public.users` to find each
person's plan. See `../docs/adr/0003-cron-jobs-as-a-separate-python-service.md`.

## How jobs run

A loop in the same process wakes every 15 seconds and claims the enabled jobs
whose `next_run_at` has passed, moving each `next_run_at` on and recording a
run, in one transaction. `FOR UPDATE SKIP LOCKED` means two copies of the
service never claim the same job. Up to 8 calls run at once.

- **Missed runs**, such as while the free instance slept, aren't made up one by
  one: the job runs once, the run is marked `late`, and the next run is the
  next one from now.
- **Success** is a 2xx answer. Anything else, no answer within 10 seconds, or a
  redirect counts as a failed run, with the reason in `error`.
- **History:** each run keeps its status, time taken, error and the first 2,048
  characters of the answer. The newest 100 runs per job are kept.
- **Restarts:** a run cut off by one is closed with an error when the service
  starts again.

### Calling only the public internet

A job's URL comes from its owner, so the service must never call its own
network. Saving a job refuses `localhost`, private and link-local addresses.
Before each call the host is resolved again, and if any address it resolves
to is private, the call isn't made. The connection then goes to the address
that was checked, with the original `Host` header and TLS name, so DNS can't
answer differently a moment later. Redirects aren't followed, and proxies from
the environment aren't used.

## Running it locally

Needs Python 3.13 and a Postgres with restpad-service's tables.

```sh
cd cron
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env   # then fill in DATABASE_URL and SUPABASE_JWT_SECRET
.venv/bin/uvicorn app.main:app --reload --port 8090
```

Then open http://localhost:8090/docs for every endpoint. Create the tables
first with `db/create_cron_tables.sql`, or run `db/migrations/` in order.

## Settings

| Variable | What it is |
|---|---|
| `DATABASE_URL` | A Postgres connection string. Or set the same `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` and `DB_SSLMODE` as restpad-service. |
| `SUPABASE_JWT_SECRET` | The same secret restpad-service uses to check login tokens. |
| `CRON_SCHEDULER` | `off` to only answer requests and not run jobs. On by default. |

## Checks

```sh
.venv/bin/ruff format --check . && .venv/bin/ruff check .
TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5432/postgres .venv/bin/python -m pytest
```

The tests drop and remake the `cron` schema and `public.users`, so point
`TEST_DATABASE_URL` at a database you don't need. CI runs them against a fresh
Postgres.

## API

Every route except `/health` needs `Authorization: Bearer <Supabase token>`,
and only sees the signed-in person's Cron Jobs. Answers are
`{"status": "success", "data": …}` or `{"status": "error", "message": …}`, as
in restpad-service.

| Request | Does |
|---|---|
| `GET /health` | Answers without touching the database, for health checks and the keep-awake ping. |
| `GET /api/v1/limits` | What the person's plan allows, and how many Cron Jobs they have. |
| `GET /api/v1/schedule?expression=…&timezone=…` | The next 3 runs of a schedule. |
| `GET /api/v1/jobs` | The person's Cron Jobs, oldest first. |
| `POST /api/v1/jobs` | Creates one. |
| `GET /api/v1/jobs/{id}` | One Cron Job. |
| `PATCH /api/v1/jobs/{id}` | Changes the fields sent. `{"enabled": false}` pauses it. |
| `DELETE /api/v1/jobs/{id}` | Deletes it, and its run history. |
| `POST /api/v1/jobs/{id}/run` | Runs it now, paused or not, and answers with the run. Once a minute per job. |
| `GET /api/v1/jobs/{id}/runs?limit=50` | Its runs, newest first (at most 100). |

Each job in an answer also has `last_run`: its newest run, or `null`.

A Cron Job:

```json
{
  "name": "Ping my site",
  "url": "https://example.com/health",
  "method": "GET",
  "headers": {"Authorization": "Bearer …"},
  "body": null,
  "schedule": "*/15 * * * *",
  "timezone": "UTC",
  "enabled": true
}
```

- `schedule` is a 5-field cron expression, or `@hourly`, `@daily`, `@weekly`,
  `@monthly` or `@yearly`, read in `timezone` (an IANA name).
- `url` must be `http` or `https` and public: no `localhost`, private network
  or cloud metadata addresses.
- `body` is only for `POST`, `PUT`, `PATCH` and `DELETE`, up to 10,000 characters.

## Plans

| Plan | Cron Jobs | Runs at most every |
|---|---|---|
| Free | 3 | 15 minutes |
| Starter | 25 | 5 minutes |
| Premium | 100 | 1 minute |

They're in `app/plans.py`. The plan itself is `public.users.plan`, the same one
the Mock API limits use.

## Its own database user (optional)

So a bug in one service can't change the other's data, the service can sign in
as a user that can only use the `cron` schema and read the plan. Run once, as
the database owner, after the migrations, with a password of your own:

```sql
CREATE ROLE restpad_cron LOGIN PASSWORD 'choose-a-long-password';
GRANT USAGE ON SCHEMA cron TO restpad_cron;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA cron TO restpad_cron;
ALTER DEFAULT PRIVILEGES IN SCHEMA cron GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO restpad_cron;
GRANT USAGE ON SCHEMA public TO restpad_cron;
GRANT SELECT (user_id, plan) ON public.users TO restpad_cron;
```

The migrations still run as the owner. Tables they add later get the same
rights, because of the `ALTER DEFAULT PRIVILEGES` line.
