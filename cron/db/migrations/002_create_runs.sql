-- Adds cron.runs, one row per call a Cron Job made. Safe to run again. Adds a
-- table and changes no rows.
BEGIN;

CREATE TABLE IF NOT EXISTS cron.runs (
    id            bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id        text        NOT NULL REFERENCES cron.jobs (id) ON DELETE CASCADE,
    trigger       text        NOT NULL CHECK (trigger IN ('schedule', 'manual')),
    scheduled_for timestamptz NOT NULL,
    started_at    timestamptz NOT NULL DEFAULT now(),
    finished_at   timestamptz,
    status_code   integer,
    ok            boolean,
    duration_ms   integer,
    error         text,
    response      text
);
CREATE INDEX IF NOT EXISTS runs_job_started ON cron.runs (job_id, started_at DESC);
CREATE INDEX IF NOT EXISTS runs_unfinished ON cron.runs (started_at) WHERE finished_at IS NULL;

INSERT INTO cron.schema_migrations (version)
VALUES ('002_create_runs')
ON CONFLICT (version) DO NOTHING;

COMMIT;
