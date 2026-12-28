# Supabase is used only for authentication and authorization

All application data, including users and Mock APIs, lives in our own Postgres database, which only RestPad's own services connect to (this one, and the Cron Jobs service in `cron/`, see ADR 0003). Supabase issues the login tokens the service verifies, and nothing else is stored there, so Supabase features that assume shared tables (row-level security, its data API, foreign keys to its users table) don't apply. A user is identified in our tables by the Supabase user id taken from the verified token.
