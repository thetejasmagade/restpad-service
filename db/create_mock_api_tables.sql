-- One row per Mock API that a user generated.
CREATE TABLE public.mock_apis (
    id              text        PRIMARY KEY, -- 5 random lowercase letters or digits, the start of the public URL
    owner_id        uuid        NOT NULL, -- Supabase auth user id
    name            text        NOT NULL,
    columns         jsonb       NOT NULL, -- in order: [{ "title", "key", "type" }]
    allowed_domains text[]      NOT NULL,
    api_key         text        NOT NULL, -- readable, because owners can view it at any time
    last_record_id  bigint      NOT NULL, -- only goes up, so record ids are never reused
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX mock_apis_owner_id_idx ON public.mock_apis (owner_id);

-- The records of every Mock API. data is an object with each column's key.
CREATE TABLE public.mock_api_records (
    mock_api_id text   NOT NULL REFERENCES public.mock_apis (id) ON DELETE CASCADE,
    id          bigint NOT NULL,
    data        jsonb  NOT NULL,
    PRIMARY KEY (mock_api_id, id)
);

-- How often each Mock API was called, per day in UTC. Only calls with the right
-- API Key from an Allowed Domain count, so nobody else can inflate the numbers.
CREATE TABLE public.mock_api_daily_calls (
    mock_api_id text   NOT NULL REFERENCES public.mock_apis (id) ON DELETE CASCADE,
    day         date   NOT NULL,
    calls       bigint NOT NULL DEFAULT 0,
    errors      bigint NOT NULL DEFAULT 0, -- the calls answered with a 4xx or 5xx status
    PRIMARY KEY (mock_api_id, day)
);
