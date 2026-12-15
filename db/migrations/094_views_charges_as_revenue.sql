-- 094: charges count as revenue in every revenue view (#115).
-- Owner decision 2026-12-15: a `charge` transaction (receipt line "Additional Charge") is money
-- collected, so net revenue = payment + charge - refund, as v_enrollment_balance, v_daily_collections
-- and v_finance_daily_revenue (093) already do. Redefines the revenue and collected-amount views that
-- still counted only `payment`. Counts (num_payments, paying_students) and the "has the student paid
-- anything" state in v_bi_payment_completeness stay payment-only. The instructor-pay views
-- (v_finance_contract_instructor_costs, v_finance_part_time_group_allocation and the
-- monthly_contract_cost CTE of v_finance_total_payroll_vs_revenue) are unchanged. Same columns, order
-- and types, security_invoker kept, idempotent (CREATE OR REPLACE).
-- Apply to staging first, then production (after 093).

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
      + COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'charge'), 0)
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
    COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')), 0)   AS amount_collected
FROM payments p
JOIN receipts r ON r.id = p.receipt_id
WHERE p.deleted_at IS NULL
GROUP BY date_trunc('month', r.paid_at AT TIME ZONE 'Africa/Cairo'), r.payment_method
ORDER BY month DESC, amount_collected DESC;

CREATE OR REPLACE VIEW v_finance_revenue_by_course WITH (security_invoker = on) AS
SELECT
    c.id                                                                       AS course_id,
    c.name                                                                     AS course_name,
    COUNT(DISTINCT e.id)                                                       AS enrollment_count,
    SUM(e.amount_due)                                                          AS total_billed,
    COALESCE(SUM(e.discount_applied), 0)                                       AS total_discounts,
    SUM(e.amount_due) - COALESCE(SUM(e.discount_applied), 0)                  AS net_billed,
    COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')),  0)
      - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0)
                                                                               AS net_collected,
    (SUM(e.amount_due) - COALESCE(SUM(e.discount_applied), 0))
      - (COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')),  0)
         - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0))
                                                                               AS outstanding,
    ROUND(
        (COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')),  0)
         - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0))
        / NULLIF(SUM(e.amount_due) - COALESCE(SUM(e.discount_applied), 0), 0) * 100, 1
    )                                                                          AS collection_rate_pct
FROM enrollments e
JOIN groups   g  ON g.id = e.group_id
JOIN courses  c  ON c.id = g.course_id
JOIN students s  ON s.id = e.student_id
LEFT JOIN payments p ON p.enrollment_id = e.id AND p.deleted_at IS NULL
WHERE s.deleted_at IS NULL
GROUP BY c.id, c.name
ORDER BY net_collected DESC;

CREATE OR REPLACE VIEW v_finance_group_revenue_summary WITH (security_invoker = on) AS
SELECT
    g.id                                                                       AS group_id,
    g.name                                                                     AS group_name,
    c.name                                                                     AS course_name,
    g.status                                                                   AS group_status,
    COUNT(DISTINCT e.id)                                                       AS total_enrollments,
    COUNT(DISTINCT e.id) FILTER (WHERE e.status = 'active')                   AS active_enrollments,
    COUNT(DISTINCT e.id) FILTER (WHERE e.status = 'dropped')                  AS dropped_enrollments,
    COUNT(DISTINCT e.id) FILTER (WHERE e.status = 'transferred')              AS transferred_enrollments,
    SUM(e.amount_due)                                                          AS gross_billed,
    COALESCE(SUM(e.discount_applied), 0)                                       AS discounts_given,
    SUM(e.amount_due) - COALESCE(SUM(e.discount_applied), 0)                  AS net_billed,
    COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')),  0)
      - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0)
                                                                               AS net_collected,
    (SUM(e.amount_due) - COALESCE(SUM(e.discount_applied), 0))
      - (COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')),  0)
         - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0))
                                                                               AS outstanding
FROM groups g
JOIN courses  c  ON c.id = g.course_id
JOIN enrollments e ON e.group_id = g.id
JOIN students  s   ON s.id = e.student_id AND s.deleted_at IS NULL
LEFT JOIN payments p ON p.enrollment_id = e.id AND p.deleted_at IS NULL
GROUP BY g.id, g.name, c.name, g.status
ORDER BY net_collected DESC;

CREATE OR REPLACE VIEW v_finance_summary WITH (security_invoker = on) AS
SELECT
    -- Revenue KPIs (current month)
    (
        SELECT COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')), 0)
                 - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0)
        FROM payments p JOIN receipts r ON r.id = p.receipt_id
        WHERE p.deleted_at IS NULL
          AND date_trunc('month', r.paid_at AT TIME ZONE 'Africa/Cairo') = date_trunc('month', (now() AT TIME ZONE 'Africa/Cairo'))
    )                                                                          AS revenue_this_month,

    -- Revenue KPIs (all time)
    (
        SELECT COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')), 0)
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
        COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')),  0)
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

CREATE OR REPLACE VIEW v_bi_monthly_revenue WITH (security_invoker = on) AS
SELECT
    to_char(date_trunc('month', created_at AT TIME ZONE 'Africa/Cairo'), 'YYYY-MM')                AS month,
    date_trunc('month', created_at AT TIME ZONE 'Africa/Cairo')::date                              AS month_date,
    count(*) FILTER (WHERE transaction_type = 'payment')               AS num_payments,
    coalesce(sum(amount) FILTER (WHERE transaction_type IN ('payment','charge')), 0) AS revenue
FROM payments
WHERE deleted_at IS NULL
GROUP BY 1, 2
ORDER BY 2;

CREATE OR REPLACE VIEW v_bi_billed_vs_collected WITH (security_invoker = on) AS
SELECT
    coalesce(sum(e.amount_due), 0)                       AS total_billed_gross,
    coalesce(sum(e.discount_applied), 0)                 AS total_discounts,
    coalesce(sum(e.amount_due - e.discount_applied), 0)  AS total_billed_net,
    count(*)                                             AS enrollment_count,
    count(DISTINCT e.student_id)                         AS unique_students,
    coalesce(
        (SELECT sum(p.amount) FROM payments p
         WHERE p.transaction_type IN ('payment','charge') AND p.deleted_at IS NULL), 0
    )                                                    AS total_collected,
    round(
        coalesce(
            (SELECT sum(p.amount) FROM payments p
             WHERE p.transaction_type IN ('payment','charge') AND p.deleted_at IS NULL), 0
        )
        / NULLIF(coalesce(sum(e.amount_due - e.discount_applied), 0), 0) * 100, 1
    )                                                    AS collection_rate_pct
FROM enrollments e;

CREATE OR REPLACE VIEW v_bi_payment_completeness WITH (security_invoker = on) AS
WITH enr AS (
    SELECT
        e.id,
        e.amount_due,
        coalesce(e.discount_applied, 0)   AS discount_applied,
        coalesce((
            SELECT sum(p.amount)
            FROM payments p
            WHERE p.enrollment_id = e.id
              AND p.deleted_at IS NULL
              AND p.transaction_type = 'payment'
        ), 0)                             AS paid,
        coalesce((
            SELECT sum(p.amount)
            FROM payments p
            WHERE p.enrollment_id = e.id
              AND p.deleted_at IS NULL
              AND p.transaction_type IN ('payment','charge')
        ), 0)                             AS collected
    FROM enrollments e
)
SELECT
    CASE
        WHEN amount_due - discount_applied <= 0 THEN 'no_charge'
        WHEN paid = 0                            THEN 'unpaid'
        WHEN paid >= (amount_due - discount_applied) THEN 'fully_paid'
        ELSE 'partially_paid'
    END                               AS payment_state,
    count(*)                          AS enrollments,
    coalesce(sum(amount_due - discount_applied), 0) AS billed,
    coalesce(sum(collected), 0)       AS collected,
    round(
        100.0 * count(*) / NULLIF(sum(count(*)) OVER (), 0), 1
    )                                 AS pct_of_enrollments
FROM enr
GROUP BY 1
ORDER BY enrollments DESC;

CREATE OR REPLACE VIEW v_bi_payment_method_mix WITH (security_invoker = on) AS
SELECT
    r.payment_method,
    count(DISTINCT r.id)                           AS receipt_count,
    coalesce(sum(p.amount), 0)                     AS total_collected,
    round(
        100.0 * coalesce(sum(p.amount), 0)
        / NULLIF(sum(sum(p.amount)) OVER (), 0), 1
    )                                              AS pct_of_total
FROM receipts r
JOIN payments p ON p.receipt_id = r.id AND p.deleted_at IS NULL
WHERE p.transaction_type IN ('payment','charge')
GROUP BY r.payment_method
ORDER BY total_collected DESC;

CREATE OR REPLACE VIEW v_bi_avg_revenue_per_student WITH (security_invoker = on) AS
SELECT
    count(DISTINCT student_id)       AS paying_students,
    coalesce(sum(amount), 0)                                                   AS total_revenue,
    round(coalesce(sum(amount), 0)::numeric / NULLIF(count(DISTINCT student_id), 0), 0)
                                                                               AS avg_revenue_per_student
FROM payments
WHERE transaction_type IN ('payment','charge')
  AND deleted_at IS NULL;

CREATE OR REPLACE VIEW v_bi_course_performance WITH (security_invoker = on) AS
SELECT
    c.id                                                                        AS course_id,
    c.name                                                                      AS course,
    c.category,
    c.price_per_level,
    count(DISTINCT g.id)                                                        AS groups,
    count(DISTINCT e.student_id)                                                AS students,
    coalesce(sum(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')
                                     AND p.deleted_at IS NULL), 0)             AS revenue,
    coalesce(sum(e.amount_due), 0)                                              AS total_billed,
    round(
        coalesce(sum(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')
                                        AND p.deleted_at IS NULL), 0)
        / NULLIF(coalesce(sum(e.amount_due - coalesce(e.discount_applied,0)), 0), 0) * 100, 1
    )                                                                           AS collection_rate_pct
FROM courses c
LEFT JOIN groups      g  ON g.course_id = c.id
LEFT JOIN enrollments e  ON e.group_id  = g.id
LEFT JOIN payments    p  ON p.enrollment_id = e.id
GROUP BY c.id, c.name, c.category, c.price_per_level
ORDER BY revenue DESC;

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
     WHERE transaction_type IN ('payment','charge')
       AND deleted_at IS NULL
       AND date_trunc('month', created_at AT TIME ZONE 'Africa/Cairo') = date_trunc('month', (now() AT TIME ZONE 'Africa/Cairo')))
                                                AS revenue_this_month,

    -- Revenue all time
    (SELECT coalesce(sum(amount), 0) FROM payments
     WHERE transaction_type IN ('payment','charge') AND deleted_at IS NULL)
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
