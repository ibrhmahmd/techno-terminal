-- =============================================================================
-- Migration 087: lock down the public schema
--
-- Live findings: every view ran with its owner's rights (bypassing RLS), and
-- anon had SELECT on every table and view. This sets security_invoker on all
-- views, enables RLS on all tables (no policies: only BYPASSRLS roles such as
-- postgres, which the backend uses, get through), revokes all anon and
-- authenticated privileges in public, pins search_path on three trigger
-- functions (advisor lint 0011) and adds the ensure_rls event trigger that
-- exists live but was not in db/schema/. Grants nothing to anyone.
--
-- Idempotent: safe to re-run. Apply to staging first, then production.
-- Rollback: ALTER VIEW ... RESET (security_invoker); ALTER TABLE ... DISABLE
-- ROW LEVEL SECURITY; re-grant the privileges you want.
-- =============================================================================

BEGIN;

-- Views run with the caller's rights, not the owner's, so RLS applies to them.
DO $$
DECLARE r record;
BEGIN
    FOR r IN SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
             WHERE n.nspname = 'public' AND c.relkind = 'v'
    LOOP
        EXECUTE format('ALTER VIEW public.%I SET (security_invoker = on)', r.relname);
    END LOOP;
END
$$;

-- RLS on every table, with no policies: only BYPASSRLS roles (postgres, the backend) can read or write.
DO $$
DECLARE r record;
BEGIN
    FOR r IN SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
             WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
    LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', r.relname);
    END LOOP;
END
$$;

-- Supabase API roles get nothing in public. They do not exist in the local/CI container, hence the guard.
DO $$
DECLARE role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated']
    LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA public FROM %I', role_name);
            EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM %I', role_name);
            EXECUTE format('REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM %I', role_name);
            EXECUTE format('ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON TABLES FROM %I', role_name);
            EXECUTE format('ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON SEQUENCES FROM %I', role_name);
            EXECUTE format('ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE EXECUTE ON FUNCTIONS FROM %I', role_name);
        END IF;
    END LOOP;
END
$$;

-- The event-trigger function is SECURITY DEFINER; nobody should call it directly.
DO $$
BEGIN
    IF to_regprocedure('public.rls_auto_enable()') IS NOT NULL THEN
        REVOKE EXECUTE ON FUNCTION public.rls_auto_enable() FROM PUBLIC;
    END IF;
END
$$;

ALTER FUNCTION public.normalize_team_fields() SET search_path = public;
ALTER FUNCTION public.update_waiting_since() SET search_path = public;
ALTER FUNCTION public.tf_set_updated_at() SET search_path = public;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_event_trigger WHERE evtname = 'ensure_rls') THEN
        CREATE EVENT TRIGGER ensure_rls ON ddl_command_end
            WHEN TAG IN ('CREATE TABLE', 'CREATE TABLE AS', 'SELECT INTO')
            EXECUTE FUNCTION public.rls_auto_enable();
    END IF;
END
$$;

COMMIT;
