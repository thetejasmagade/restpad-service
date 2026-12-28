-- Creates the cron schema and the table that records which of these migrations
-- a database has had. Run this one first. Safe to run again.
BEGIN;

CREATE SCHEMA IF NOT EXISTS cron;

CREATE TABLE IF NOT EXISTS cron.schema_migrations (
    version    text        PRIMARY KEY, -- the file name without .sql
    applied_at timestamptz NOT NULL DEFAULT now()
);

INSERT INTO cron.schema_migrations (version)
VALUES ('000_create_cron_schema')
ON CONFLICT (version) DO NOTHING;

COMMIT;
