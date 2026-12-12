-- Records which migrations this database has had. Run this one first, once.
-- Safe to run again.
BEGIN;

CREATE TABLE IF NOT EXISTS public.schema_migrations (
    version    text        PRIMARY KEY, -- the file name without .sql
    applied_at timestamptz NOT NULL DEFAULT now()
);

INSERT INTO public.schema_migrations (version)
VALUES ('000_create_schema_migrations')
ON CONFLICT (version) DO NOTHING;

COMMIT;
