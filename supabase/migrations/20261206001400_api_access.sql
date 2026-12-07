-- API access (change deploy-supabase-euterpe; spec platform/api-access).
--
-- anon's key ships in the PWA, so anon gets nothing in public: the owner works
-- as authenticated after signing in with a second factor (ADR-003, amended).

--
-- anon: no privilege on anything in public, now or later.
--
-- Functions are executable by PUBLIC by default, and anon inherits that, so
-- EXECUTE is revoked from PUBLIC as well. The writing roles get it back,
-- explicitly, below.
--

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM anon;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM public;

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
REVOKE ALL ON TABLES FROM anon;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
REVOKE ALL ON SEQUENCES FROM anon;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
REVOKE ALL ON FUNCTIONS FROM anon;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
REVOKE EXECUTE ON FUNCTIONS FROM public;

-- supabase_admin's default privileges cannot be changed by postgres (the
-- migration role); the harness check 'anon has no privilege in public' catches
-- any object that role creates.

--
-- The writing roles get EXECUTE back. CHECK constraints and API calls run
-- their functions with the caller's EXECUTE privilege (isbn13_is_valid, for
-- one), so authenticated and discovery_worker need it. Trigger functions are
-- invoked regardless of EXECUTE, and migration 20261206000600 kept them (and
-- the rule check now named 体現形_シリーズ_規則_検査) from every caller; that
-- stays so.
--

GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public
TO authenticated, discovery_worker, service_role;

DO $$
DECLARE
    f regprocedure;
BEGIN
    FOR f IN
        SELECT p.oid::regprocedure
        FROM pg_proc AS p
        WHERE
            p.pronamespace = 'public'::regnamespace
            AND (
                p.prorettype = 'trigger'::regtype
                OR p.oid = '体現形_シリーズ_規則_検査(integer)'::regprocedure
            )
    LOOP
        EXECUTE format(
            'REVOKE EXECUTE ON FUNCTION %s FROM authenticated, discovery_worker, service_role',
            f
        );
    END LOOP;
END;
$$;

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
GRANT EXECUTE ON FUNCTIONS TO authenticated, discovery_worker, service_role;

--
-- authenticated: the owner's signed-in session. It reads and writes the
-- collection; TRUNCATE, REFERENCES and TRIGGER are not the app's business.
--

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public
TO authenticated;
REVOKE TRUNCATE, REFERENCES, TRIGGER ON ALL TABLES IN SCHEMA public
FROM authenticated;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO authenticated;

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
REVOKE TRUNCATE, REFERENCES, TRIGGER ON TABLES FROM authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
GRANT USAGE ON SEQUENCES TO authenticated;

--
-- The second factor. PostgREST calls this before every request
-- (PGRST_DB_PRE_REQUEST), as the request's role, so one check covers every
-- table, view and function, including future ones.
--

CREATE FUNCTION require_second_factor()
RETURNS void
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog
AS $$
BEGIN
    IF current_user = 'authenticated'
        AND coalesce(
            coalesce(nullif(current_setting('request.jwt.claims', true), ''), '{}')::jsonb ->> 'aal',
            ''
        ) <> 'aal2'
    THEN
        RAISE EXCEPTION 'second factor required'
            USING ERRCODE = '42501';
    END IF;
END;
$$;

COMMENT ON FUNCTION require_second_factor() IS
'PostgREST pre-request: refuses authenticated requests whose token lacks a '
'verified second factor (aal2). anon cannot execute it, so anon requests stop '
'here too (ADR-003 §2, amended; spec platform/api-access)';

REVOKE EXECUTE ON FUNCTION require_second_factor() FROM public, anon;
GRANT EXECUTE ON FUNCTION require_second_factor() TO authenticated, service_role;
REVOKE EXECUTE ON FUNCTION require_second_factor() FROM discovery_worker;

CREATE FUNCTION transaction_isolation()
RETURNS text
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT current_setting('transaction_isolation');
$$;

COMMENT ON FUNCTION transaction_isolation() IS
'The isolation level of the calling request, for the live smoke test (ADR-007 §1)';

REVOKE EXECUTE ON FUNCTION transaction_isolation()
FROM public, anon, discovery_worker, service_role;
GRANT EXECUTE ON FUNCTION transaction_isolation() TO authenticated;

--
-- discovery_worker logs in directly with psycopg (ADR-003 §4). Its password is
-- set on euterpe, never here.
--

ALTER ROLE discovery_worker LOGIN;
