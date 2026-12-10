-- #244: a cancelled session remembers its make-up session, so reactivating deletes exactly that one.
-- Idempotent; no backfill (rows cancelled earlier keep NULL).
BEGIN;

ALTER TABLE sessions ADD COLUMN IF NOT EXISTS replacement_session_id INTEGER;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'sessions_replacement_session_id_fkey'
    ) THEN
        ALTER TABLE sessions
            ADD CONSTRAINT sessions_replacement_session_id_fkey
            FOREIGN KEY (replacement_session_id) REFERENCES sessions(id) ON DELETE SET NULL;
    END IF;
END $$;

COMMIT;
