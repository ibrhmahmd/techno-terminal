-- 093: daily revenue view for the analytics revenue endpoints (#115).
-- revenue-by-date, revenue-by-method and revenue-metrics read this view instead of three copies of the
-- same SQL. Net revenue = payment + charge - refund, per Cairo day and payment method. Soft-deleted
-- payments (deleted_at IS NOT NULL) are excluded; the old queries counted them. Idempotent
-- (CREATE OR REPLACE), security_invoker on. Apply to staging first, then production.

BEGIN;
CREATE OR REPLACE VIEW v_finance_daily_revenue WITH (security_invoker = on) AS
SELECT
    (r.paid_at AT TIME ZONE 'Africa/Cairo')::date AS day,
    r.payment_method,
    COUNT(DISTINCT r.id) AS receipt_count,
    COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment','charge')), 0)
      - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0) AS net_revenue
FROM receipts r
JOIN payments p ON p.receipt_id = r.id AND p.deleted_at IS NULL
GROUP BY 1, 2;
COMMIT;
