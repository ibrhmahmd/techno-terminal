-- Scheduled jobs for Techno Terminal (#291): Supabase pg_cron + pg_net call the
-- API's internal trigger routes. Replaces the removed in-process schedulers.
--
-- NOT a migration: the test suite never applies it. Apply it by hand, once per
-- environment, in the Supabase SQL editor. Re-running is safe (cron.schedule
-- replaces a job of the same name; the helper is create-or-replace).
-- The report jobs live in setup_report_jobs.sql, applied only after the owner
-- confirms the report recipients.
--
-- Prerequisites
--   * pg_cron and pg_net available (created below).
--   * Vault secrets created by the owner beforehand (never commit real values):
--       -- select vault.create_secret('<secret>', 'internal_trigger_secret');
--       -- select vault.create_secret('https://<app-host>', 'api_base_url');
--     <secret> must equal INTERNAL_TRIGGER_SECRET on the deployed app.
--
-- Time zone: pg_cron runs in UTC with no DST. Cairo is UTC+2 in winter and UTC+3
-- in summer, so the times below (winter) land one hour later in summer.

create extension if not exists pg_cron;
create extension if not exists pg_net;

-- Helper: POST to an app path with the shared secret. Returns the pg_net request id.
create or replace function public.tt_call_internal(path text)
returns bigint
language sql
security definer
set search_path = ''
as $$
  select net.http_post(
    url := (select decrypted_secret from vault.decrypted_secrets where name = 'api_base_url') || path,
    headers := jsonb_build_object(
      'Content-Type', 'application/json',
      'X-Internal-Trigger-Secret',
        (select decrypted_secret from vault.decrypted_secrets where name = 'internal_trigger_secret')
    ),
    body := '{}'::jsonb,
    timeout_milliseconds := 60000
  );
$$;

revoke all on function public.tt_call_internal(text) from public, anon, authenticated;

-- ── Tasks ─────────────────────────────────────────────────────────────────────
-- 00:05 Cairo (winter)
select cron.schedule('tt-tasks-spawn', '5 22 * * *',
  $$select public.tt_call_internal('/api/v1/internal/tasks/spawn')$$);
-- 06:05 Cairo (winter): retry in case the midnight call failed; spawning is idempotent.
select cron.schedule('tt-tasks-spawn-retry', '5 4 * * *',
  $$select public.tt_call_internal('/api/v1/internal/tasks/spawn')$$);

-- ── Housekeeping ──────────────────────────────────────────────────────────────
select cron.schedule('tt-cron-history-cleanup', '30 3 * * 0',
  $$delete from cron.job_run_details where end_time < now() - interval '14 days'$$);

-- ── Check ─────────────────────────────────────────────────────────────────────
-- select jobname, schedule, active from cron.job where jobname like 'tt-%';
--
-- select d.jobid, j.jobname, d.status, d.return_message, d.start_time
--   from cron.job_run_details d join cron.job j using (jobid)
--  order by d.start_time desc limit 20;
--
-- select id, status_code, created from net._http_response order by created desc limit 20;

-- ── Unschedule (staging after verification) ───────────────────────────────────
-- select cron.unschedule(jobname) from cron.job where jobname like 'tt-%';
