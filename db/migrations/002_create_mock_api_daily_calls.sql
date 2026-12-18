-- Counts each Mock API's calls per day, for the Usage page.
-- Safe to run again. Adds a table and changes no rows.
BEGIN;

CREATE TABLE IF NOT EXISTS public.mock_api_daily_calls (
    mock_api_id text   NOT NULL REFERENCES public.mock_apis (id) ON DELETE CASCADE,
    day         date   NOT NULL,
    calls       bigint NOT NULL DEFAULT 0,
    errors      bigint NOT NULL DEFAULT 0, -- the calls answered with a 4xx or 5xx status
    PRIMARY KEY (mock_api_id, day)
);

INSERT INTO public.schema_migrations (version)
VALUES ('002_create_mock_api_daily_calls')
ON CONFLICT (version) DO NOTHING;

COMMIT;
