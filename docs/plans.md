# Plans

Everyone is on one of three plans. The limits live in `plans/plans.go`, and the
web app reads them from `GET /app/api/v1/user/plan`, so that is the only place
to change them.

| Plan | Price | Mock APIs | Columns per Mock API | Records per Mock API |
|---|---|---|---|---|
| FREE | $0 | 5 | 20 | 1,000 |
| STARTER | $5 a month | 25 | 50 | 10,000 |
| PREMIUM | $15 a month | 100 | 100 | 100,000 |

No payments are taken yet. The prices are only shown on the Billing page.

## Moving someone to another plan

Only the `plan` column of the `users` table decides someone's plan. The plan in
their Supabase user metadata is not used for anything: people can change their
own metadata from the browser.

```sql
UPDATE public.users SET plan = 'STARTER' WHERE email = 'someone@example.com';
```

It applies from their next request. Someone who has no row yet (they haven't
finished their first sign-in) is on FREE.

## Moving to a smaller plan

Nothing is deleted. Their Mock APIs, columns and records all stay, and every
record can still be read. What they can't do is go further over the new limits:
they can't create Mock APIs or add records until they are under them again.

## Setting up an existing database

`db/create_users_table.sql` only allows the three plan ids. A database created
before that needs this once:

```sql
ALTER TABLE public.users
    ADD CONSTRAINT users_plan_check CHECK (plan IN ('FREE', 'STARTER', 'PREMIUM'));
```
