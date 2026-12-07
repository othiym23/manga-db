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
