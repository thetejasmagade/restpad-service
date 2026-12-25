## Database changes

Every change to the database schema ships with a migration. No exceptions.

1. Change the `db/create_*.sql` script, so a fresh database gets it.
2. Add the next numbered file in `db/migrations/` (such as `002_what_it_does.sql`) that makes the same change to an existing database, such as production. It must be safe to run twice, run in one transaction, never silently change or delete rows, and end by inserting its name into `schema_migrations`.
3. Add it to the table in `db/migrations/README.md`.
4. Say in the PR description which migrations production needs, in order.

CI fails a branch that changes `db/create_*.sql` without adding a migration.

The Cron Jobs service in `cron/` (Python, FastAPI) has its own schema, `cron`, with the same rules for its own files: `cron/db/create_cron_tables.sql`, `cron/db/migrations/` and `cron.schema_migrations`. It must never write to this service's tables, and this service must never touch `cron.*`. See `docs/adr/0003-cron-jobs-as-a-separate-python-service.md`.

## Agent skills

### Issue tracker

Issues are tracked in GitHub Issues (via the `gh` CLI). See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-label vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` + `docs/adr/` at the repo root. See `docs/agents/domain.md`.
