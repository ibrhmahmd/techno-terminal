-- 088: views use the Cairo business day (#173).
-- The database runs in UTC, so CURRENT_DATE / date(paid_at) / timestamptz::date were UTC days.
-- Redefines the views that depend on "today" or bucket a timestamptz by day, using
-- (now() AT TIME ZONE 'Africa/Cairo')::date. Same columns, same order. Idempotent
-- (CREATE OR REPLACE), security_invoker kept. Apply to staging first, then production.

BEGIN;
CREATE OR REPLACE VIEW v_daily_collections WITH (security_invoker = on) AS
SELECT (r.paid_at AT TIME ZONE 'Africa/Cairo')::date AS collection_date,
    r.payment_method,
    count(*) AS transaction_count,
    COALESCE(sum(p.amount) FILTER (WHERE (p.transaction_type = ANY (ARRAY['payment'::text, 'charge'::text]))), (0)::numeric) AS collected_amount,
    COALESCE(sum(p.amount) FILTER (WHERE (p.transaction_type = 'refund'::text)), (0)::numeric) AS refunded_amount,
    COALESCE(sum(p.discount_amount), (0)::numeric) AS total_discounts,
    (COALESCE(sum(p.amount) FILTER (WHERE (p.transaction_type = ANY (ARRAY['payment'::text, 'charge'::text]))), (0)::numeric) - COALESCE(sum(p.amount) FILTER (WHERE (p.transaction_type = 'refund'::text)), (0)::numeric)) AS net_collection
   FROM (receipts r
     JOIN payments p ON (((p.receipt_id = r.id) AND (p.deleted_at IS NULL))))
  WHERE (r.paid_at >= ((((now() AT TIME ZONE 'Africa/Cairo')::date) - 30)::timestamp AT TIME ZONE 'Africa/Cairo'))
  GROUP BY ((r.paid_at AT TIME ZONE 'Africa/Cairo')::date), r.payment_method
  ORDER BY ((r.paid_at AT TIME ZONE 'Africa/Cairo')::date) DESC, COALESCE(sum(p.amount) FILTER (WHERE (p.transaction_type = ANY (ARRAY['payment'::text, 'charge'::text]))), (0)::numeric) DESC;

CREATE OR REPLACE VIEW v_finance_outstanding_balances WITH (security_invoker = on) AS
SELECT
    s.id                                                                       AS student_id,
    s.full_name                                                                AS student_name,
    s.phone,
    e.id                                                                       AS enrollment_id,
    g.name                                                                     AS group_name,
    c.name                                                                     AS course_name,
    e.level_number,
    e.status                                                                   AS enrollment_status,
    e.amount_due,
    COALESCE(e.discount_applied, 0)                                            AS discount_applied,
    e.amount_due - COALESCE(e.discount_applied, 0)                            AS net_due,
    COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')), 0)
      - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0)
                                                                               AS total_paid,
    (e.amount_due - COALESCE(e.discount_applied, 0))
      - (COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')), 0)
         - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0))
                                                                               AS balance_owed,
    e.enrolled_at,
    (now() AT TIME ZONE 'Africa/Cairo')::date - e.enrolled_at::date                                         AS days_since_enrollment
FROM enrollments e
JOIN students s ON s.id = e.student_id
JOIN groups   g ON g.id = e.group_id
JOIN courses  c ON c.id = g.course_id
LEFT JOIN payments p ON p.enrollment_id = e.id AND p.deleted_at IS NULL
WHERE s.deleted_at IS NULL
  AND e.status = 'active'
GROUP BY s.id, s.full_name, s.phone,
         e.id, g.name, c.name, e.level_number, e.status,
         e.amount_due, e.discount_applied, e.enrolled_at
HAVING (
    (e.amount_due - COALESCE(e.discount_applied, 0))
    - (COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')), 0)
       - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0))
) > 0
ORDER BY balance_owed DESC;

CREATE OR REPLACE VIEW v_finance_high_risk_balances WITH (security_invoker = on) AS
SELECT
    s.id                                                                       AS student_id,
    s.full_name                                                                AS student_name,
    s.phone,
    e.id                                                                       AS enrollment_id,
    g.name                                                                     AS group_name,
    c.name                                                                     AS course_name,
    e.level_number,
    e.enrolled_at,
    (now() AT TIME ZONE 'Africa/Cairo')::date - e.enrolled_at::date                                         AS days_overdue,
    e.amount_due,
    COALESCE(e.discount_applied, 0)                                            AS discount_applied,
    e.amount_due - COALESCE(e.discount_applied, 0)                            AS net_due,
    COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')), 0)
      - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0)
                                                                               AS total_paid,
    (e.amount_due - COALESCE(e.discount_applied, 0))
      - (COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')), 0)
         - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0))
                                                                               AS balance_owed,
    CASE
        WHEN ((now() AT TIME ZONE 'Africa/Cairo')::date - e.enrolled_at::date) BETWEEN 30 AND 59  THEN '30-60 days'
        WHEN ((now() AT TIME ZONE 'Africa/Cairo')::date - e.enrolled_at::date) BETWEEN 60 AND 89  THEN '60-90 days'
        WHEN ((now() AT TIME ZONE 'Africa/Cairo')::date - e.enrolled_at::date) >= 90              THEN '90+ days'
        ELSE 'unknown'
    END                                                                        AS aging_bucket
FROM enrollments e
JOIN students s ON s.id = e.student_id
JOIN groups   g ON g.id = e.group_id
JOIN courses  c ON c.id = g.course_id
LEFT JOIN payments p ON p.enrollment_id = e.id AND p.deleted_at IS NULL
WHERE s.deleted_at IS NULL
  AND e.status = 'active'
GROUP BY s.id, s.full_name, s.phone,
         e.id, g.name, c.name, e.level_number,
         e.enrolled_at, e.amount_due, e.discount_applied
HAVING
    -- has an outstanding balance
    (e.amount_due - COALESCE(e.discount_applied, 0))
    - (COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')), 0)
       - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0)) > 0
    -- enrolled more than 30 days ago
    AND ((now() AT TIME ZONE 'Africa/Cairo')::date - e.enrolled_at::date) > 30
ORDER BY balance_owed DESC;

CREATE OR REPLACE VIEW v_finance_summary WITH (security_invoker = on) AS
SELECT
    -- Revenue KPIs (current month)
    (
        SELECT COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'payment'), 0)
                 - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0)
        FROM payments p JOIN receipts r ON r.id = p.receipt_id
        WHERE p.deleted_at IS NULL
          AND date_trunc('month', r.paid_at AT TIME ZONE 'Africa/Cairo') = date_trunc('month', (now() AT TIME ZONE 'Africa/Cairo'))
    )                                                                          AS revenue_this_month,

    -- Revenue KPIs (all time)
    (
        SELECT COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'payment'), 0)
                 - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0)
        FROM payments p
        WHERE p.deleted_at IS NULL
    )                                                                          AS total_net_revenue,

    -- Accounts Receivable
    (
        SELECT COUNT(*) FROM v_finance_outstanding_balances
    )                                                                          AS ar_enrollment_count,

    (
        SELECT COALESCE(SUM(balance_owed), 0) FROM v_finance_outstanding_balances
    )                                                                          AS ar_total_owed,

    -- High risk (30+ days unpaid)
    (
        SELECT COUNT(*) FROM v_finance_high_risk_balances
    )                                                                          AS high_risk_count,

    (
        SELECT COALESCE(SUM(balance_owed), 0) FROM v_finance_high_risk_balances
    )                                                                          AS high_risk_total_owed,

    -- Discounts (current month)
    (
        SELECT COALESCE(SUM(discount_applied), 0)
        FROM enrollments e
        JOIN students s ON s.id = e.student_id
        WHERE s.deleted_at IS NULL
          AND date_trunc('month', e.enrolled_at) = date_trunc('month', (now() AT TIME ZONE 'Africa/Cairo')::date)
    )                                                                          AS discounts_this_month,

    -- Contract payroll (all active rounds)
    (
        SELECT COALESCE(SUM(instructor_cost), 0)
        FROM v_finance_contract_instructor_costs
        WHERE level_status = 'active'
    )                                                                          AS active_contract_payroll,

    -- Waiting list potential
    (
        SELECT COALESCE(SUM(potential_revenue_egp), 0)
        FROM v_finance_waiting_list_revenue_potential
    )                                                                          AS waiting_list_potential;

CREATE OR REPLACE VIEW v_bi_current_wait_duration WITH (security_invoker = on) AS
SELECT
    round(avg((now() AT TIME ZONE 'Africa/Cairo')::date - (created_at AT TIME ZONE 'Africa/Cairo')::date)::numeric, 1)  AS avg_days_waiting,
    max((now() AT TIME ZONE 'Africa/Cairo')::date - (created_at AT TIME ZONE 'Africa/Cairo')::date)                      AS longest_wait_days,
    min((now() AT TIME ZONE 'Africa/Cairo')::date - (created_at AT TIME ZONE 'Africa/Cairo')::date)                      AS shortest_wait_days,
    percentile_cont(0.5) WITHIN GROUP (ORDER BY (now() AT TIME ZONE 'Africa/Cairo')::date - (created_at AT TIME ZONE 'Africa/Cairo')::date)
                                                              AS median_wait_days,
    count(*)                                                  AS waiting_students
FROM students
WHERE status = 'waiting'
  AND deleted_at IS NULL;

CREATE OR REPLACE VIEW v_bi_kpi_header WITH (security_invoker = on) AS
SELECT
    -- Active students
    (SELECT count(*) FROM students WHERE status = 'active' AND deleted_at IS NULL)
                                                AS active_students,

    -- Waiting list
    (SELECT count(*) FROM students WHERE status = 'waiting' AND deleted_at IS NULL)
                                                AS waiting_students,

    -- New this month
    (SELECT count(*) FROM students
     WHERE deleted_at IS NULL
       AND date_trunc('month', created_at AT TIME ZONE 'Africa/Cairo') = date_trunc('month', (now() AT TIME ZONE 'Africa/Cairo')))
                                                AS new_students_this_month,

    -- Revenue this month
    (SELECT coalesce(sum(amount), 0) FROM payments
     WHERE transaction_type = 'payment'
       AND deleted_at IS NULL
       AND date_trunc('month', created_at AT TIME ZONE 'Africa/Cairo') = date_trunc('month', (now() AT TIME ZONE 'Africa/Cairo')))
                                                AS revenue_this_month,

    -- Revenue all time
    (SELECT coalesce(sum(amount), 0) FROM payments
     WHERE transaction_type = 'payment' AND deleted_at IS NULL)
                                                AS revenue_all_time,

    -- Collection rate
    (SELECT collection_rate_pct FROM v_bi_billed_vs_collected)
                                                AS collection_rate_pct,

    -- Avg revenue per paying student
    (SELECT avg_revenue_per_student FROM v_bi_avg_revenue_per_student)
                                                AS avg_revenue_per_student,

    -- Active groups
    (SELECT count(*) FROM groups WHERE status = 'active')
                                                AS active_groups,

    -- Courses
    (SELECT count(*) FROM courses)              AS total_courses,

    -- Groups over capacity
    (SELECT count(*) FROM v_bi_groups_over_capacity)
                                                AS groups_over_capacity,

    -- Idle contract instructors
    (SELECT count(*) FROM v_bi_contract_instructors_idle)
                                                AS idle_contract_instructors,

    -- Demographics completeness
    (SELECT completeness_pct FROM v_bi_demographics_completeness)
                                                AS demographics_completeness_pct;

COMMIT;
