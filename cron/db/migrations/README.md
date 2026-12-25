# Cron Jobs database migrations

The Cron Jobs service keeps its tables in the `cron` schema of the same
Postgres database as restpad-service. Each file here is one change to a
database that already exists, such as production. Run them in order of their
number. Every file records itself in `cron.schema_migrations`, separately from
restpad-service's `public.schema_migrations`.

`../create_cron_tables.sql` describes a fresh database and already includes
every change below. The tests use it.

## What a database has had

```sql
SELECT version, applied_at FROM cron.schema_migrations ORDER BY version;
```

If the table doesn't exist yet, the database has had none of them.

## Running them

In order, starting with the first one not in `cron.schema_migrations`. With `psql`:

```sh
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f cron/db/migrations/000_create_cron_schema.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f cron/db/migrations/001_create_jobs.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f cron/db/migrations/002_create_runs.sql
```

Or paste each file into your database's SQL editor and run it. Running one
twice does no harm. Each file runs in one transaction: if it stops with an
error, nothing in it was applied.

## The migrations

| File | What it does |
|---|---|
| `000_create_cron_schema.sql` | Creates the `cron` schema and `cron.schema_migrations`. |
| `001_create_jobs.sql` | Adds `cron.jobs`, one row per Cron Job. |
| `002_create_runs.sql` | Adds `cron.runs`, one row per call a Cron Job made, for its run history. |

## Adding one

The same rules as restpad-service's `db/migrations/`:

1. Make the change in `../create_cron_tables.sql` too, so fresh databases get it.
2. Add the next number here, such as `003_what_it_does.sql`. Make it safe to run
   twice, run it in one transaction, never silently change or delete rows, and
   end it by inserting its name into `cron.schema_migrations`.
3. Add it to the table above.
4. Say in the PR description which migrations production needs, in order.

CI fails a branch that changes `cron/db/create_*.sql` without adding a
migration here, and checks that these migrations make the same tables as the
create script.
