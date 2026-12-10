-- 091: drop employees.user_id; users.employee_id is the only employee<->login link (#186).
-- Backfills users.employee_id from employees.user_id where missing, RAISES on any
-- conflict (resolve by hand, then re-run), then drops the column with its
-- unique constraint, FK and index. Idempotent: a no-op once the column is gone.
-- Deletes a column: owner approval first; staging first, then production.
BEGIN;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'employees' AND column_name = 'user_id'
    ) THEN
        -- A user already linked to a different employee than employees.user_id says.
        IF EXISTS (
            SELECT 1 FROM employees e JOIN users u ON u.id = e.user_id
            WHERE u.employee_id IS NOT NULL AND u.employee_id <> e.id
        ) THEN
            RAISE EXCEPTION '091: employees.user_id disagrees with users.employee_id for at least one user; resolve by hand';
        END IF;
        -- An employee that has employees.user_id set but another user linked via users.employee_id.
        IF EXISTS (
            SELECT 1 FROM employees e JOIN users u ON u.employee_id = e.id
            WHERE e.user_id IS NOT NULL AND u.id <> e.user_id
        ) THEN
            RAISE EXCEPTION '091: an employee has employees.user_id and a different user linked by users.employee_id; resolve by hand';
        END IF;

        UPDATE users u SET employee_id = e.id
        FROM employees e
        WHERE e.user_id = u.id AND u.employee_id IS NULL;

        ALTER TABLE employees DROP CONSTRAINT IF EXISTS fk_employees_user_id;
        ALTER TABLE employees DROP CONSTRAINT IF EXISTS uq_employees_user_id;
        DROP INDEX IF EXISTS public.uq_employees_user_id;
        ALTER TABLE employees DROP COLUMN user_id;
    END IF;
END $$;

COMMIT;
