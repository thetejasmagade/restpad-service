-- One row per person who signs up. POST /app/api/v1/user/add-user inserts
-- user_id, email, full_name and plan, so those names must match the request body.
CREATE TABLE public.users (
    id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     uuid        NOT NULL UNIQUE, -- Supabase auth user id
    email       text        NOT NULL,
    full_name   text        NOT NULL,
    plan        text        NOT NULL DEFAULT 'FREE',
    first_login boolean     NOT NULL DEFAULT true,
    created_at  timestamptz NOT NULL DEFAULT now()
);
