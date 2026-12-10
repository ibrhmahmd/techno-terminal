-- 092: monthly views bucket by the Cairo month (#323).
-- The database runs in UTC, so date_trunc('month', timestamptz) put a payment made in the first
-- hours of a Cairo month into the previous month. Redefines the views that group a timestamptz
-- by month with date_trunc('month', col AT TIME ZONE 'Africa/Cairo'). Same columns, same order and
-- types (the month outputs stay date/text). Idempotent (CREATE OR REPLACE), security_invoker kept.
-- Apply to staging first, then production.

BEGIN;
CREATE OR REPLACE VIEW v_finance_monthly_revenue WITH (security_invoker = on) AS
SELECT
    date_trunc('month', r.paid_at AT TIME ZONE 'Africa/Cairo')::date                                      AS month,
    COUNT(DISTINCT r.id)                                                       AS receipt_count,
    COUNT(p.id)                                                                AS payment_line_count,
    COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'payment'),  0) AS gross_collected,
    COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'),   0) AS total_refunded,
    COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'charge'),   0) AS total_charged,
    COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'payment'),  0)
      - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0)
                                                                               AS net_revenue
FROM payments p
JOIN receipts r ON r.id = p.receipt_id
WHERE p.deleted_at IS NULL
GROUP BY date_trunc('month', r.paid_at AT TIME ZONE 'Africa/Cairo')
ORDER BY month;

CREATE OR REPLACE VIEW v_finance_payment_method_breakdown WITH (security_invoker = on) AS
SELECT
    date_trunc('month', r.paid_at AT TIME ZONE 'Africa/Cairo')::date                                       AS month,
    r.payment_method,
    COUNT(DISTINCT r.id)                                                        AS receipt_count,
    COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'payment'), 0)   AS amount_collected
FROM payments p
JOIN receipts r ON r.id = p.receipt_id
WHERE p.deleted_at IS NULL
GROUP BY date_trunc('month', r.paid_at AT TIME ZONE 'Africa/Cairo'), r.payment_method
ORDER BY month DESC, amount_collected DESC;

CREATE OR REPLACE VIEW v_finance_total_payroll_vs_revenue WITH (security_invoker = on) AS
WITH months AS (
    -- generate months covered by actual payment data
    SELECT DISTINCT date_trunc('month', r.paid_at AT TIME ZONE 'Africa/Cairo')::date AS month
    FROM payments p
    JOIN receipts r ON r.id = p.receipt_id
    WHERE p.deleted_at IS NULL
),
monthly_revenue AS (
    SELECT
        date_trunc('month', r.paid_at AT TIME ZONE 'Africa/Cairo')::date                                   AS month,
        COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'payment'),  0)
          - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0)
                                                                               AS net_revenue
    FROM payments p
    JOIN receipts r ON r.id = p.receipt_id
    WHERE p.deleted_at IS NULL
    GROUP BY date_trunc('month', r.paid_at AT TIME ZONE 'Africa/Cairo')
),
monthly_contract_cost AS (
    SELECT
        date_trunc('month', COALESCE(gl.effective_from, NOW()) AT TIME ZONE 'Africa/Cairo')::date          AS month,
        SUM(
            COALESCE(lr.revenue, 0) * emp.contract_percentage / 100
        )                                                                      AS contract_cost
    FROM group_levels gl
    JOIN employees emp ON emp.id = gl.instructor_id AND emp.employment_type = 'contract'
    LEFT JOIN LATERAL (
        SELECT COALESCE(SUM(p.amount), 0) AS revenue
        FROM enrollments e
        LEFT JOIN payments p ON p.enrollment_id = e.id
                             AND p.deleted_at IS NULL
                             AND p.transaction_type = 'payment'
        WHERE e.group_id = gl.group_id AND e.level_number = gl.level_number
    ) lr ON true
    GROUP BY date_trunc('month', COALESCE(gl.effective_from, NOW()) AT TIME ZONE 'Africa/Cairo')
),
fixed_monthly_cost AS (
    -- full-time + part-time monthly salaries (fixed cost, same every month)
    SELECT COALESCE(SUM(monthly_salary), 0) AS fixed_cost
    FROM employees
    WHERE employment_type IN ('full_time', 'part_time')
      AND monthly_salary IS NOT NULL
)
SELECT
    m.month,
    COALESCE(mr.net_revenue,   0)                                              AS net_revenue,
    COALESCE(cc.contract_cost, 0)                                              AS contract_instructor_cost,
    (SELECT fixed_cost FROM fixed_monthly_cost)                                AS fixed_staff_cost,
    COALESCE(cc.contract_cost, 0) + (SELECT fixed_cost FROM fixed_monthly_cost)
                                                                               AS total_known_cost,
    COALESCE(mr.net_revenue, 0)
      - COALESCE(cc.contract_cost, 0)
      - (SELECT fixed_cost FROM fixed_monthly_cost)                            AS estimated_profit
FROM months m
LEFT JOIN monthly_revenue      mr ON mr.month = m.month
LEFT JOIN monthly_contract_cost cc ON cc.month = m.month
ORDER BY m.month;

CREATE OR REPLACE VIEW v_bi_new_students_monthly WITH (security_invoker = on) AS
SELECT
    to_char(date_trunc('month', created_at AT TIME ZONE 'Africa/Cairo'), 'YYYY-MM') AS month,
    date_trunc('month', created_at AT TIME ZONE 'Africa/Cairo')::date               AS month_date,
    count(*)                                            AS new_students
FROM students
WHERE deleted_at IS NULL
GROUP BY 1, 2
ORDER BY 2;

CREATE OR REPLACE VIEW v_bi_waiting_list_by_month WITH (security_invoker = on) AS
SELECT
    to_char(date_trunc('month', created_at AT TIME ZONE 'Africa/Cairo'), 'YYYY-MM') AS joined_month,
    date_trunc('month', created_at AT TIME ZONE 'Africa/Cairo')::date                AS joined_month_date,
    count(*)                                             AS waiting_students
FROM students
WHERE status = 'waiting'
  AND deleted_at IS NULL
GROUP BY 1, 2
ORDER BY 2;

CREATE OR REPLACE VIEW v_bi_monthly_revenue WITH (security_invoker = on) AS
SELECT
    to_char(date_trunc('month', created_at AT TIME ZONE 'Africa/Cairo'), 'YYYY-MM')                AS month,
    date_trunc('month', created_at AT TIME ZONE 'Africa/Cairo')::date                              AS month_date,
    count(*) FILTER (WHERE transaction_type = 'payment')               AS num_payments,
    coalesce(sum(amount) FILTER (WHERE transaction_type = 'payment'), 0) AS revenue
FROM payments
WHERE deleted_at IS NULL
GROUP BY 1, 2
ORDER BY 2;

COMMIT;
