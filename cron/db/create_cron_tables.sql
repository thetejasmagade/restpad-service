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
