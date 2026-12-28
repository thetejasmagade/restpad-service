-- The Cron Jobs service's tables, for a fresh database. Only the cron service
-- writes to the cron schema, and it only reads public.users (for each plan).
-- db/migrations/ makes the same changes to a database that already exists.
CREATE SCHEMA IF NOT EXISTS cron;

-- One row per Cron Job: a request the service sends on a schedule.
CREATE TABLE cron.jobs (
    id          text        PRIMARY KEY, -- 10 of 0-9 and a-z, made by the service
    user_id     uuid        NOT NULL,    -- Supabase auth user id of the owner
    name        text        NOT NULL CHECK (char_length(name) BETWEEN 1 AND 100),
    url         text        NOT NULL CHECK (char_length(url) <= 2048),
    method      text        NOT NULL DEFAULT 'GET'
                CHECK (method IN ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD')),
    headers     jsonb       NOT NULL DEFAULT '{}', -- header name to value, sent with each call
    body        text,                    -- sent as is; none for GET and HEAD
    schedule    text        NOT NULL,    -- a 5-field cron expression, such as */15 * * * *
    timezone    text        NOT NULL DEFAULT 'UTC', -- an IANA name the schedule is read in
    enabled     boolean     NOT NULL DEFAULT true,
    next_run_at timestamptz,             -- when it runs next; none while paused
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX jobs_user_id ON cron.jobs (user_id);
-- The scheduler looks for the enabled jobs that are due.
CREATE INDEX jobs_due ON cron.jobs (next_run_at) WHERE enabled;

-- One row per call a Cron Job made, on its schedule or from "Run now". The
-- service keeps the newest 100 per job and deletes older ones.
CREATE TABLE cron.runs (
    id            bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id        text        NOT NULL REFERENCES cron.jobs (id) ON DELETE CASCADE,
    trigger       text        NOT NULL CHECK (trigger IN ('schedule', 'manual')),
    scheduled_for timestamptz NOT NULL, -- when it should have started
    started_at    timestamptz NOT NULL DEFAULT now(),
    finished_at   timestamptz,          -- none while the call is going on
    status_code   integer,              -- the answer's HTTP status, if one came
    ok            boolean,              -- a 2xx answer came back
    duration_ms   integer,
    error         text,                 -- why no answer came, in plain words
    response      text                  -- the start of the answer's body
);
CREATE INDEX runs_job_started ON cron.runs (job_id, started_at DESC);
CREATE INDEX runs_unfinished ON cron.runs (started_at) WHERE finished_at IS NULL;
