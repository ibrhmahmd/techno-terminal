-- Scheduled report jobs (#291). Apply AFTER setup_cron_jobs.sql (it creates the
-- public.tt_call_internal helper and the extensions).
--
-- PRODUCTION: do not run until the owner has confirmed the report recipients.
-- Staging: run with NOTIFICATION_ALLOWLIST set to the owner only, check the
-- emails, then unschedule (see setup_cron_jobs.sql).

-- ── Reports ───────────────────────────────────────────────────────────────────
-- 08:00 Cairo (winter)
select cron.schedule('tt-report-daily', '0 6 * * *',
  $$select public.tt_call_internal('/api/v1/notifications/internal/reports/daily-report/trigger')$$);
select cron.schedule('tt-report-weekly', '0 6 * * 1',
  $$select public.tt_call_internal('/api/v1/notifications/internal/reports/weekly-report/trigger')$$);
select cron.schedule('tt-report-monthly', '0 6 1 * *',
  $$select public.tt_call_internal('/api/v1/notifications/internal/reports/monthly-report/trigger')$$);

