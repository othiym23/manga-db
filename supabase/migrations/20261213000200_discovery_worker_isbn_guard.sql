-- discovery-workers: the worker may only fill an ISBN, never change or clear
-- one (spec platform/deployment; design D5; owner decision 2026-12-13).
-- 20261213000100 granted UPDATE (isbn) on 体現形, which has no row-level
-- security, so a column grant alone would let a buggy run overwrite an ISBN
-- the owner typed. A trigger can tell who writes; a CHECK cannot.
--
-- Order: BEFORE triggers fire in name order, and the normalizing trigger
-- 体現形_isbn_正規化 (renamed in 20261206001100) rewrites NEW.isbn to its
-- 13-digit form. An all-English name must sort before it (ASCII before
-- Japanese), so this guard runs first and compares isbn_normalize(NEW.isbn)
-- with the stored value itself: the ISBN-10 form of a stored ISBN is not a
-- change, whichever order the triggers fire in.

CREATE FUNCTION restrict_worker_isbn_to_fill()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = public, pg_temp
AS $$
BEGIN
    IF current_user = 'discovery_worker'
        AND OLD.isbn IS NOT NULL
        AND isbn_normalize(NEW.isbn) IS DISTINCT FROM OLD.isbn THEN
        RAISE EXCEPTION 'discovery_worker may only fill a missing ISBN: 体現形 % already has one', OLD.id
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END;
$$;

-- supabase/postgres grants EXECUTE on new functions to the API roles.
REVOKE EXECUTE ON FUNCTION restrict_worker_isbn_to_fill()
FROM PUBLIC, anon, authenticated, service_role;

CREATE TRIGGER restrict_worker_isbn_to_fill BEFORE UPDATE OF isbn ON 体現形
FOR EACH ROW EXECUTE FUNCTION restrict_worker_isbn_to_fill();

COMMENT ON FUNCTION restrict_worker_isbn_to_fill() IS
'Rejects (42501) a change or clearing of a set ISBN by discovery_worker; other
roles are unaffected. Compares normalized values (spec platform/deployment;
design D5, owner 2026-12-13)';
