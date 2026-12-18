# Database migrations

Each file here is one change to a database that already exists, such as
production. Run them in order of their number. Every file records itself in the
`schema_migrations` table, so you can see what a database has had.

The `db/create_*.sql` scripts describe a fresh database and already include
every change below. The browser tests use those.

## What a database has had

```sql
SELECT version, applied_at FROM public.schema_migrations ORDER BY version;
```

If the table doesn't exist yet, the database has had none of them.

## Running them

In order, starting with the first one not in `schema_migrations`. With `psql`:

```sh
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f db/migrations/000_create_schema_migrations.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f db/migrations/001_users_plan_check.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f db/migrations/002_create_mock_api_daily_calls.sql
```

Or paste each file into your database's SQL editor and run it. Running one
twice does no harm.

Each file runs in one transaction: if it stops with an error, nothing in it was
applied. Read the message, fix what it names, and run it again.

## The migrations

| File | What it does |
|---|---|
| `000_create_schema_migrations.sql` | Creates the `schema_migrations` table. |
| `001_users_plan_check.sql` | Only allows `FREE`, `STARTER` and `PREMIUM` in `users.plan`. Stops without changing anything if a row holds another value. |
| `002_create_mock_api_daily_calls.sql` | Adds `mock_api_daily_calls`, which counts each Mock API's calls and errors per day for the Usage page. |

## Adding one

1. Make the change in the `db/create_*.sql` script too, so fresh databases get it.
2. Add the next number here, such as `003_what_it_does.sql`. Make it safe to run
   twice, and end it by inserting its name into `schema_migrations`.
3. Add it to the table above.
