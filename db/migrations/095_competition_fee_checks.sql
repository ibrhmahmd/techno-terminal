-- 095: CHECK constraints on competition fees (#377). Fees can no longer be negative and a team
-- member can never have paid more than is due. A guard block runs first and RAISES (with counts)
-- if any existing row would violate a constraint, so the migration fails loudly instead of half-way;
-- fix those rows by hand, then re-run. Idempotent (drop-if-exists, then add). Apply to staging
-- first, then production.

BEGIN;

DO $$
DECLARE
    bad_due      integer;
    bad_paid     integer;
    bad_over     integer;
    bad_fee      integer;
BEGIN
    SELECT COUNT(*) INTO bad_due  FROM team_members WHERE amount_due < 0;
    SELECT COUNT(*) INTO bad_paid FROM team_members WHERE amount_paid < 0;
    SELECT COUNT(*) INTO bad_over FROM team_members WHERE amount_paid > amount_due;
    SELECT COUNT(*) INTO bad_fee  FROM competitions WHERE fee_per_student < 0;
    IF bad_due + bad_paid + bad_over + bad_fee > 0 THEN
        RAISE EXCEPTION '095 aborted: team_members with amount_due < 0: %, amount_paid < 0: %, amount_paid > amount_due: %; competitions with fee_per_student < 0: %. Fix these rows first.',
            bad_due, bad_paid, bad_over, bad_fee;
    END IF;
END $$;

ALTER TABLE team_members DROP CONSTRAINT IF EXISTS team_members_amount_due_nonneg;
ALTER TABLE team_members ADD CONSTRAINT team_members_amount_due_nonneg CHECK (amount_due >= 0);

ALTER TABLE team_members DROP CONSTRAINT IF EXISTS team_members_amount_paid_nonneg;
ALTER TABLE team_members ADD CONSTRAINT team_members_amount_paid_nonneg CHECK (amount_paid >= 0);

ALTER TABLE team_members DROP CONSTRAINT IF EXISTS team_members_paid_le_due;
ALTER TABLE team_members ADD CONSTRAINT team_members_paid_le_due CHECK (amount_paid <= amount_due);

ALTER TABLE competitions DROP CONSTRAINT IF EXISTS competitions_fee_per_student_nonneg;
ALTER TABLE competitions ADD CONSTRAINT competitions_fee_per_student_nonneg CHECK (fee_per_student >= 0);

COMMIT;
