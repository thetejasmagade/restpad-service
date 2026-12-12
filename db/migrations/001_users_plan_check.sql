-- Only allow the three plans in users.plan (see docs/plans.md).
-- Safe to run again. Changes no rows: if any row holds another value, it stops
-- and names them, so you can fix them first.
BEGIN;

DO $$
DECLARE
    unknown text;
BEGIN
    IF EXISTS (SELECT 1 FROM pg_constraint
               WHERE conname = 'users_plan_check'
                 AND conrelid = 'public.users'::regclass) THEN
        RAISE NOTICE 'users_plan_check is already there.';
        RETURN;
    END IF;

    SELECT string_agg(DISTINCT quote_literal(plan), ', ') INTO unknown
    FROM public.users
    WHERE plan NOT IN ('FREE', 'STARTER', 'PREMIUM');
    IF unknown IS NOT NULL THEN
        RAISE EXCEPTION 'Some rows of users have a plan that isn''t FREE, STARTER or PREMIUM: %. Fix those rows, then run this again.', unknown;
    END IF;

    ALTER TABLE public.users
        ADD CONSTRAINT users_plan_check CHECK (plan IN ('FREE', 'STARTER', 'PREMIUM'));
END $$;

INSERT INTO public.schema_migrations (version)
VALUES ('001_users_plan_check')
ON CONFLICT (version) DO NOTHING;

COMMIT;
