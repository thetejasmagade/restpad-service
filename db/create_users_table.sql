-- One row per person who signs up. POST /app/api/v1/user/add-user takes user_id
-- and email from the login token and full_name from the request body. The other
-- columns get their defaults.
CREATE TABLE public.users (
    id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     uuid        NOT NULL UNIQUE, -- Supabase auth user id
    email       text        NOT NULL,
    full_name   text        NOT NULL,
    plan        text        NOT NULL DEFAULT 'FREE' -- changed by hand: see docs/plans.md
                CHECK (plan IN ('FREE', 'STARTER', 'PREMIUM')),
    first_login boolean     NOT NULL DEFAULT true,
    created_at  timestamptz NOT NULL DEFAULT now()
);
