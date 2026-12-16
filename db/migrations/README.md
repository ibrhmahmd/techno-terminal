# SQL migrations (manual / DBA)

Ordered, hand-written SQL for production-style upgrades. Applied by hand with `psql`: there is no Alembic or other migration runner.

## Order

| File | Purpose |
|------|---------|
| [supabase_auth_patch.sql](supabase_auth_patch.sql) | **Legacy** — drops `password_hash`, adds `supabase_uid` for DBs that still had local passwords. Skip if you already use `db/schema.sql` v3.3+ for greenfield installs. |
| [002_users_supabase_roles_v33.sql](002_users_supabase_roles_v33.sql) | Expands `users.role` CHECK and finishes `users` shape for v3.3 (requires every user row to have `supabase_uid` set). |
| [003_employees_employment_full_time.sql](003_employees_employment_full_time.sql) | Extends `employees.employment_type` CHECK to include `full_time`. |
| [004_employees_sprint2_identity.sql](004_employees_sprint2_identity.sql) | Sprint 2: `national_id`, education columns, `employment_type` NOT NULL, phone/email/national_id uniqueness, D5 contract-% CHECK. |
| [005_audit_d4_timestamps.sql](005_audit_d4_timestamps.sql) | Sprint 3 (D4): backfill NULL audit timestamps, `DEFAULT CURRENT_TIMESTAMP`, `tf_set_updated_at` triggers on core tables. |
| [006_receipts_paid_at_index.sql](006_receipts_paid_at_index.sql) | Sprint 4 (B9): `idx_receipts_paid_at` for receipt discovery by `paid_at` range. |
| [007_p6_enrollment_balance.sql](007_p6_enrollment_balance.sql) | Sprint 6 (B8 / P6): `v_enrollment_balance.balance` = `total_paid - net_due` (negative = debt). |
| [008_rename_guardians_to_parents.sql](008_rename_guardians_to_parents.sql) | Renames the `guardians` table and all FK references to `parents`. |
| [008_v_course_stats.sql](008_v_course_stats.sql) | Adds the `v_course_stats` analytics view. |
| [009_core_logic_refactor.sql](009_core_logic_refactor.sql) | Core logic refactor — schema cleanups aligned with the service-layer refactor. |
| [010_phase2_competition_fees.sql](010_phase2_competition_fees.sql) | **Phase 2:** Adds `competitions.fee_per_student` and `team_members.member_share` (snapshotted at registration). Backfills `member_share` from the legacy `teams.enrollment_fee_per_student` column. |

### Recent

The table above stops at `010`. Files `011`–`080` are documented in their own headers.

| File | Purpose |
|------|---------|
| [081_notification_logs_report_period.sql](081_notification_logs_report_period.sql) | Adds `notification_logs.report_period_start` and the partial unique index `uq_notification_logs_report_delivery`, which keys each scheduled-report Delivery on (template, period, recipient). It only adds things. **Apply it before deploying** the code that maps the column. The rollback is in the file header. |
| [082_task_notification_templates_by_name.sql](082_task_notification_templates_by_name.sql) | Inserts the `task_assigned`, `task_status_changed` and `task_comment_added` email templates by `name` when missing (#156). It replaces `078`, which targeted a `code` column the table no longer has. Safe to re-run. Apply it to the staging project, then production; task emails (#153) need it. |
| [083_user_invite_template.sql](083_user_invite_template.sql) | Inserts the `user_invite` email template by `name` when missing (#148): the invite endpoint emails the registration link with it. Safe to re-run. Apply to the staging project, then production, together with setting `FRONTEND_BASE_URL`. |

## Process

- **Greenfield:** Load [../schema.sql](../schema.sql); no migrations needed (see [../README.md](../README.md)).
- **Existing DB:** Apply the numbered `.sql` files here in chronological order (duplicate prefixes exist), backfilling data as documented in each file. Apply to the staging project first, run the gate there, then production.

## Applying

```bash
psql "$DATABASE_URL" -f db/migrations/010_phase2_competition_fees.sql
```

Always test on a copy first.

If a statement fails inside a script wrapped in `BEGIN` … `COMMIT` (e.g. `005_audit_d4_timestamps.sql`), PostgreSQL enters an **aborted transaction**; further commands return **SQLSTATE 25P02** until you run **`ROLLBACK;`** (or use a new connection), then re-apply the **whole** script from the start.
| [084_seed_standard_notification_templates.sql](084_seed_standard_notification_templates.sql) | Inserts all 21 standard `notification_templates` rows by `name` when missing, with their final content (#231): staging had none. Never updates or deletes; a no-op where the rows exist. Apply to staging first, then production. |
| [086_unique_active_session_number.sql](086_unique_active_session_number.sql) | Partial unique index on live `sessions (group_id, level_number, session_number)` (#259). First deletes duplicate scheduled rows with no attendance (keeps the completed one, else the lowest id) and RAISES if any duplicate remains. Deletes data: owner approval first; staging first, then production. |
| [087_public_schema_lockdown.sql](087_public_schema_lockdown.sql) | Sets `security_invoker` on every public view, enables RLS on every public table, revokes all `anon`/`authenticated` privileges in `public`, pins `search_path` on three trigger functions and adds the `ensure_rls` event trigger when missing. Idempotent, grants nothing. Apply to staging first, then production. |
| [088_views_cairo_business_day.sql](088_views_cairo_business_day.sql) | Redefines six views (`v_daily_collections`, `v_finance_outstanding_balances`, `v_finance_high_risk_balances`, `v_finance_summary`, `v_bi_current_wait_duration`, `v_bi_kpi_header`) so "today", this-month filters and `v_daily_collections.collection_date` use the Cairo day instead of the UTC day (#173). Same columns, `security_invoker` kept, idempotent. Apply to staging first, then production. |
| [089_sessions_replacement_session_id.sql](089_sessions_replacement_session_id.sql) | Adds nullable `sessions.replacement_session_id` (FK to `sessions(id)`, `ON DELETE SET NULL`) so a cancelled session records its make-up session (#244). Idempotent, no backfill. Apply to staging first, then production. |
| [090_timestamptz_columns.sql](090_timestamptz_columns.sql) | Converts six naive `timestamp` columns to `timestamptz` (`students.waiting_since`, `admin_notification_settings.created_at/updated_at`, `notification_additional_recipients.created_at/updated_at`, `notification_logs.next_retry_at`), reinterpreting stored values as UTC, which matches how the app wrote them (#187). Drops and recreates `active_students` / `deleted_students` (`security_invoker` kept). Idempotent. Apply to staging first, then production. |
| [091_drop_employees_user_id.sql](091_drop_employees_user_id.sql) | Drops `employees.user_id` (#186): `users.employee_id` is the only employee↔login link. Backfills `users.employee_id` from it where missing, RAISES if the two sides disagree (resolve by hand), then drops the column with its unique constraint, FK and index. Idempotent. Deletes a column: owner approval first; staging first, then production. |
| [092_views_cairo_month.sql](092_views_cairo_month.sql) | Redefines six views that group a `timestamptz` by month (`v_finance_monthly_revenue`, `v_finance_payment_method_breakdown`, `v_finance_total_payroll_vs_revenue`, `v_bi_new_students_monthly`, `v_bi_waiting_list_by_month`, `v_bi_monthly_revenue`) so the month is the Cairo month, not the UTC month (#323). Same columns and types, `security_invoker` kept, idempotent. Apply to staging first, then production. |
| [093_finance_daily_revenue_view.sql](093_finance_daily_revenue_view.sql) | Adds `v_finance_daily_revenue` (net revenue = payment + charge - refund and receipt count per Cairo day and payment method, soft-deleted payments excluded). The `revenue-by-date`, `revenue-by-method` and `revenue-metrics` endpoints read it (#115). Idempotent, `security_invoker` on. Apply to staging first, then production. |
| [094_views_charges_as_revenue.sql](094_views_charges_as_revenue.sql) | Makes a `charge` transaction (receipt line "Additional Charge") count as revenue in 13 revenue and collected-amount views: `v_finance_monthly_revenue` (`net_revenue`), `v_finance_payment_method_breakdown`, `v_finance_summary`, `v_finance_revenue_by_course`, `v_finance_group_revenue_summary`, `v_finance_total_payroll_vs_revenue` (revenue part only), `v_bi_kpi_header`, `v_bi_monthly_revenue`, `v_bi_payment_method_mix`, `v_bi_avg_revenue_per_student`, `v_bi_billed_vs_collected`, `v_bi_course_performance`, `v_bi_payment_completeness` (`collected`). Net revenue = payment + charge - refund (#115). Counts and the instructor-pay views are unchanged. Same columns and types, `security_invoker` kept, idempotent. Apply to staging first, then production (after 093). |
| [095_competition_fee_checks.sql](095_competition_fee_checks.sql) | Adds CHECKs `team_members.amount_due >= 0`, `amount_paid >= 0`, `amount_paid <= amount_due` and `competitions.fee_per_student >= 0` (#377). A guard block first RAISES with counts if any existing row violates them, so check staging and production data before applying. Idempotent (drop-if-exists, then add). Apply to staging first, then production. |
