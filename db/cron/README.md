# Scheduled jobs (pg_cron)

The API has no in-process scheduler. Supabase pg_cron + pg_net call
`/api/v1/internal/tasks/spawn` and `/api/v1/notifications/internal/reports/*`, guarded by the
`X-Internal-Trigger-Secret` header (`INTERNAL_TRIGGER_SECRET` on the app).

Apply per environment, in the Supabase SQL editor, in this order:

1. Create the two Vault secrets (`internal_trigger_secret`, `api_base_url`); commands are in the script header.
2. Run `setup_cron_jobs.sql` (idempotent): tasks spawn at 00:05 Cairo with a 06:05 retry, plus history cleanup.
3. Reports: run `setup_report_jobs.sql` only after the owner confirms the report recipients (#291). Staging: allowlist = owner, verify, then unschedule.
4. Run the "Check" queries at the bottom of the script.
