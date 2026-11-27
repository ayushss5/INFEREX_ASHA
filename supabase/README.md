# Supabase / PostgreSQL storage

Bolo ASHA stores confirmed visits in SQLite by default (`DATABASE_URL=sqlite:////data/bolo.db`): no account, no
secrets. To keep them in Supabase (or any PostgreSQL 13+) instead, set `DATABASE_URL` on the **server** to the
database's connection string. That's the only change needed.

## 1. Get the connection string

In the Supabase dashboard, open **Connect** and copy a URI:

- **Session pooler** (recommended, works over IPv4 and from Docker):
  `postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres`
- Direct connection: `postgresql://postgres:<password>@db.<project-ref>.supabase.co:5432/postgres`.
  This is IPv6-only unless you have the IPv4 add-on, so it often fails from Docker.
- The transaction pooler (port 6543) also works. The app turns off server-side prepared statements for this.

Put it in `.env` next to `docker-compose.yml` (never commit `.env`):

```
DATABASE_URL=postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
```

Percent-encode special characters in the password (`@` becomes `%40`). `postgres://` and `postgresql://` are both
accepted; the app switches them to the psycopg 3 driver. For `*.supabase.co` and `*.supabase.com` hosts it adds
`sslmode=require` when the URL has no `sslmode`, because Supabase only accepts TLS.

## 2. Apply the migration

Either paste `supabase/migrations/20261127000000_init.sql` into the Supabase **SQL editor** and run it, or:

```sh
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -1 -f supabase/migrations/20261127000000_init.sql
```

(`psql` needs the plain `postgresql://` URL, not `postgresql+psycopg://`.) The migration is idempotent: it uses
`CREATE ... IF NOT EXISTS`, so running it again is harmless. It creates:

| table | what it holds |
|---|---|
| `workers` | `id` text PK, `display_name`, `village`, `language`, `created_at` timestamptz |
| `visits` | `id` text PK (the client's UUID: the idempotency key), `worker_id` → `workers.id`, `language`, `confirmed_at` timestamptz, `is_synthetic`, `is_complete`, `payload` jsonb (the full visit including transcript and correction history), `payload_hash`, `created_at`. Indexed on `(worker_id, confirmed_at desc)`, `(confirmed_at)` and `(is_complete)` |
| `visit_entries` | One row per extracted entry: `type`, `person_name`, `relation`, `age_years`, `vaccine`, `count`, `symptoms`, `duration_days`, `referred_to`, `needs_attention`. PK `(visit_id, entry_id)`, `visit_id` → `visits.id` on delete cascade. Written in the same transaction as the visit |

**The app also creates any missing tables on startup**, and enables the same Row Level Security on them, so skipping
this step still works. Applying the migration first is cleaner: you can review the schema, and the app's database
role does not need `CREATE` rights. `backend/tests/test_postgres.py` checks that the migration and the SQLAlchemy
models in `backend/app/orm.py` produce the same columns, constraints and indexes.

## Security model

- **The browser never talks to Supabase.** All reads and writes go through the FastAPI server's own server-side
  connection. No Supabase URL or key is ever sent to the frontend. The app doesn't use the anon or service-role
  keys at all.
- **Row Level Security is enabled on all three tables, with no policies.** On Supabase this denies every row to the
  `anon` and `authenticated` roles used by the auto-generated REST (PostgREST) and GraphQL APIs, even to someone
  holding the project's public anon key.
- **All privileges are revoked from `anon` and `authenticated`** on these tables. This undoes Supabase's default
  grants on new tables in `public`. Those roles get `permission denied`, not just zero rows.
- The app connects as the table owner (the `postgres` user in the connection string), which RLS does not apply to.
  Don't add `FORCE ROW LEVEL SECURITY`: that would lock the app out too. Don't add policies unless you
  deliberately want to expose data through Supabase's APIs.
- Keep `DATABASE_URL` in the server's environment or `.env` only. Never put it in code, the frontend, or git.
- Every record the demo seeds is synthetic and labelled `is_synthetic = true`. Don't load real patient data into a
  demo project.

`scripts/test-postgres.sh` checks all of this against a throwaway `postgres:16-alpine` container. It creates `anon`
and `authenticated` roles with Supabase's default grants, applies the migration twice, runs the Postgres test suite,
then checks that `pg_class.relrowsecurity` is true for all three tables, that there are no policies, and that both
roles get `permission denied` on `SELECT` and `INSERT`.

## When the database is unreachable

The app must start without secrets or network access. If the PostgreSQL database can't be reached (or prepared) at
startup, the app logs why and **falls back to a local SQLite file**: `/data/bolo-fallback.db` in the container, or a
`bolo-asha/` folder in the system temp directory when `/data` doesn't exist. `GET /api/capabilities` reports what
is really in use:

```json
"storage": {"backend": "sqlite", "provider": "sqlite", "fallback": true,
            "detail": "Supabase was unavailable at startup (OperationalError); visits are being saved to a local SQLite file on this server instead"}
```

When connected it reports `{"backend": "postgres", "provider": "supabase", "fallback": false, "detail": null}`.
`provider` is `"postgres"` for non-Supabase hosts. It never says `supabase` while on the fallback.

**Visits saved while on the fallback stay in that SQLite file.** They are not copied to Supabase when it comes back.
Restart the app once Supabase is reachable again, and copy any fallback visits across if you need them.

If the database goes away **after** startup, writes and reads return `503 {"detail": "storage unavailable, try
again"}`. The ASHA app keeps the visit in its offline outbox on any 5xx and retries later. Retries are safe:
`PUT /api/visits/{id}` with the same payload returns `200 created=false`, a different payload under the same id
returns `409`, and concurrent identical saves store exactly one visit.
