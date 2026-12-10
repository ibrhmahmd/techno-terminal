-- #187: six naive `timestamp` columns become timestamptz (the models read/write UTC-aware values).
-- Existing values are reinterpreted as UTC, which is how the app wrote them (session TZ was UTC).
-- active_students / deleted_students are the only views on these columns; they block the type
-- change, so they are dropped and recreated (same definition, security_invoker = on).
-- Idempotent: each ALTER runs only while the column is still `timestamp without time zone`.
BEGIN;

DROP VIEW IF EXISTS active_students;
DROP VIEW IF EXISTS deleted_students;

DO $$
DECLARE
    c record;
BEGIN
    FOR c IN
        SELECT * FROM (VALUES
            ('students', 'waiting_since'),
            ('admin_notification_settings', 'created_at'),
            ('admin_notification_settings', 'updated_at'),
            ('notification_additional_recipients', 'created_at'),
            ('notification_additional_recipients', 'updated_at'),
            ('notification_logs', 'next_retry_at')
        ) AS t(tbl, col)
    LOOP
        IF EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = c.tbl AND column_name = c.col
              AND data_type = 'timestamp without time zone'
        ) THEN
            EXECUTE format(
                'ALTER TABLE public.%I ALTER COLUMN %I TYPE timestamptz USING %I AT TIME ZONE ''UTC''',
                c.tbl, c.col, c.col);
        END IF;
    END LOOP;
END $$;

CREATE OR REPLACE VIEW active_students WITH (security_invoker = on) AS
SELECT id,
    full_name,
    date_of_birth,
    gender,
    phone,
    notes,
    created_by,
    created_at,
    updated_at,
    metadata,
    status,
    waiting_since,
    waiting_priority,
    waiting_notes,
    deleted_at,
    deleted_by
   FROM students
  WHERE (deleted_at IS NULL);

CREATE OR REPLACE VIEW deleted_students WITH (security_invoker = on) AS
SELECT id,
    full_name,
    date_of_birth,
    gender,
    phone,
    notes,
    created_by,
    created_at,
    updated_at,
    metadata,
    status,
    waiting_since,
    waiting_priority,
    waiting_notes,
    deleted_at,
    deleted_by
   FROM students
  WHERE (deleted_at IS NOT NULL);

COMMIT;
