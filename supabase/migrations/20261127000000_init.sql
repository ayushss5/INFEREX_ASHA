-- Bolo ASHA: initial schema for Supabase / PostgreSQL.
--
-- Matches backend/app/orm.py exactly (backend/tests/test_postgres.py compares the two). Safe to run more than once.
-- Apply with the Supabase SQL editor, or:
--   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -1 -f supabase/migrations/20261127000000_init.sql
--
-- Security model: only the FastAPI server reads or writes these tables, over its own server-side connection as the
-- table owner. Row Level Security is enabled with NO policies and all privileges are revoked from Supabase's anon and
-- authenticated roles, so the auto-generated PostgREST/GraphQL APIs expose nothing, even with the public anon key.

CREATE TABLE IF NOT EXISTS workers (
    id           text        NOT NULL,
    display_name text        NOT NULL,
    village      text        NOT NULL,
    language     text        NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS visits (
    id           text        NOT NULL,  -- client-generated UUID: the idempotency key for PUT /api/visits/{id}
    worker_id    text        NOT NULL REFERENCES workers (id),
    language     text        NOT NULL,
    confirmed_at timestamptz NOT NULL,
    is_synthetic boolean     NOT NULL DEFAULT true,
    is_complete  boolean     NOT NULL,
    payload      jsonb       NOT NULL,  -- the full Visit, including transcript and correction history
    payload_hash text        NOT NULL,  -- sha256 of the submitted Visit; a re-PUT with another hash is a 409
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id)
);

CREATE INDEX IF NOT EXISTS ix_visits_worker_id_confirmed_at ON visits (worker_id, confirmed_at DESC);
CREATE INDEX IF NOT EXISTS ix_visits_confirmed_at ON visits (confirmed_at);
CREATE INDEX IF NOT EXISTS ix_visits_is_complete ON visits (is_complete);

-- The extracted health information in queryable form, written in the same transaction as its visit.
CREATE TABLE IF NOT EXISTS visit_entries (
    visit_id        text    NOT NULL REFERENCES visits (id) ON DELETE CASCADE,
    entry_id        text    NOT NULL,
    position        integer NOT NULL,
    type            text    NOT NULL,  -- vaccine_due | vaccine_given | sick_referral | home_visit
    person_name     text,
    relation        text,
    age_years       integer,
    vaccine         text,
    count           integer,
    symptoms        text,
    duration_days   integer,
    referred_to     text,
    needs_attention boolean NOT NULL,  -- a required field of the entry or visit is not confirmed
    PRIMARY KEY (visit_id, entry_id)
);

-- Deny by default through Supabase's APIs: RLS on, no policies, no grants to the API roles.
-- (The same statements run at app startup if the app had to create the tables itself.)
ALTER TABLE workers ENABLE ROW LEVEL SECURITY;
ALTER TABLE visits ENABLE ROW LEVEL SECURITY;
ALTER TABLE visit_entries ENABLE ROW LEVEL SECURITY;

-- The roles exist on Supabase; the checks keep this migration usable on plain PostgreSQL too.
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    REVOKE ALL ON TABLE workers, visits, visit_entries FROM anon;
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    REVOKE ALL ON TABLE workers, visits, visit_entries FROM authenticated;
  END IF;
END
$$;
