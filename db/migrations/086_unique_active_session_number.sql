-- =============================================================================
-- Migration 086: one live session per (group, level, session_number) (#259)
--
-- Two parallel "generate level sessions" calls both saw 0 sessions and each inserted N, so a level
-- got 2xN. This adds a partial unique index; cancelled sessions are numbered 0 and are excluded.
-- Extra sessions take max(session_number)+1, so they cannot collide with it.
--
-- BEFORE the index, the duplicates already in the data are removed, in this one transaction:
--   * a duplicate set is the live (status <> 'cancelled') rows sharing group_id/level_number/session_number;
--   * in each set, the 'completed' row is kept (lowest id if several), else the lowest id;
--   * only rows that are 'scheduled' AND have no attendance row are deleted. attendance.session_id is
--     the only reference to sessions.id (ON DELETE RESTRICT), so a deleted row has no references;
--   * if any duplicate set remains (e.g. both rows have attendance) the migration RAISES with the
--     offending keys and nothing is applied.
-- The cleanup deletes data: the owner must approve it before it runs anywhere (staging first).
-- Safe to re-run: with no duplicates left, the DELETE matches nothing and the index is IF NOT EXISTS.
-- Rollback: DROP INDEX uq_sessions_active_session_number; (deleted rows are not restorable).
-- =============================================================================

BEGIN;

LOCK TABLE sessions IN SHARE ROW EXCLUSIVE MODE;

WITH ranked AS (
    SELECT s.id, s.status,
           ROW_NUMBER() OVER (
               PARTITION BY s.group_id, s.level_number, s.session_number
               ORDER BY (s.status = 'completed') DESC, s.id
           ) AS rn
    FROM sessions s
    WHERE s.status <> 'cancelled'
)
DELETE FROM sessions
WHERE id IN (
    SELECT r.id FROM ranked r
    WHERE r.rn > 1
      AND r.status = 'scheduled'
      AND NOT EXISTS (SELECT 1 FROM attendance a WHERE a.session_id = r.id)
);

DO $$
DECLARE
    leftover TEXT;
BEGIN
    SELECT string_agg(format('(group %s, level %s, session %s, %s rows)', group_id, level_number, session_number, n), '; ')
    INTO leftover
    FROM (
        SELECT group_id, level_number, session_number, COUNT(*) AS n
        FROM sessions
        WHERE status <> 'cancelled'
        GROUP BY group_id, level_number, session_number
        HAVING COUNT(*) > 1
    ) d;
    IF leftover IS NOT NULL THEN
        RAISE EXCEPTION 'Migration 086: duplicate live sessions remain that cannot be removed safely (attendance or non-scheduled): %', leftover;
    END IF;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS uq_sessions_active_session_number
    ON public.sessions (group_id, level_number, session_number)
    WHERE status <> 'cancelled';

COMMIT;
