-- Adds cron.jobs, one row per Cron Job. Safe to run again. Adds a table and
-- changes no rows.
BEGIN;

CREATE TABLE IF NOT EXISTS cron.jobs (
    id          text        PRIMARY KEY,
    user_id     uuid        NOT NULL,
    name        text        NOT NULL CHECK (char_length(name) BETWEEN 1 AND 100),
    url         text        NOT NULL CHECK (char_length(url) <= 2048),
    method      text        NOT NULL DEFAULT 'GET'
                CHECK (method IN ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD')),
    headers     jsonb       NOT NULL DEFAULT '{}',
    body        text,
    schedule    text        NOT NULL,
    timezone    text        NOT NULL DEFAULT 'UTC',
    enabled     boolean     NOT NULL DEFAULT true,
    next_run_at timestamptz,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS jobs_user_id ON cron.jobs (user_id);
CREATE INDEX IF NOT EXISTS jobs_due ON cron.jobs (next_run_at) WHERE enabled;

INSERT INTO cron.schema_migrations (version)
VALUES ('001_create_jobs')
ON CONFLICT (version) DO NOTHING;

COMMIT;
