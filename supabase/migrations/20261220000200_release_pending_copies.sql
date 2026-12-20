-- release_pending_copies(): the discovery worker's daily step that moves released,
-- discovered pending copies to want or queued (change release-pending-copies,
-- design D1 to D4; specs ingestion/discovery, "Released pending copies move on", and
-- platform/deployment; ADR-003 §8 as amended by that change; ADR-007). The worker's
-- role still cannot set a copy's status itself: this one function, owned by postgres,
-- does it by the owner's rule.

CREATE FUNCTION release_pending_copies()
RETURNS TABLE (
    個別資料_id integer,
    著作の優先タイトル text,
    巻次 text,
    release_date date,
    status item_status
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, ingest, pg_temp
AS $$
DECLARE
    v_copy record;
    v_bought boolean;
BEGIN
    -- The copies are taken in 巻次 order of each edition run, and each is updated
    -- before the next is judged, so a chain of released volumes after an owned one
    -- all become want (design D2). 巻次 sorts under its own natural_sort collation.
    FOR v_copy IN
        SELECT
            c.id AS copy_id,
            k.id AS volume_id,
            w.title AS title,
            k.巻次 AS volume_number,
            t.release_date AS released_on
        FROM 個別資料 AS c
        INNER JOIN item_origin AS o ON c.id = o.個別資料_id
        INNER JOIN 体現形 AS t ON c.体現形_id = t.id
        INNER JOIN 巻 AS k ON t.巻_id = k.id
        INNER JOIN 表現形 AS h ON k.表現形_id = h.id
        INNER JOIN 著作 AS w ON h.著作_id = w.id
        WHERE
            c.status = 'pending'
            AND o.source = 'discovery'
            AND t.release_date <= (now() AT TIME ZONE 'Asia/Tokyo')::date
            AND NOT EXISTS (
                SELECT 1
                FROM ingest.load_source AS l
                WHERE
                    (l.target_table = '個別資料' AND l.target_key = jsonb_build_object('id', c.id))
                    OR (l.target_table = '体現形' AND l.target_key = jsonb_build_object('id', t.id))
            )
        ORDER BY k.表現形_id, k.edition_type, k.巻次, c.id
        FOR UPDATE OF c
    LOOP
        SELECT EXISTS (
            SELECT 1
            FROM 個別資料 AS c2
            INNER JOIN 体現形 AS t2 ON c2.体現形_id = t2.id
            WHERE
                t2.巻_id = (
                    SELECT k2.id
                    FROM 巻 AS k
                    INNER JOIN 巻 AS k2
                        ON k2.表現形_id = k.表現形_id AND k2.edition_type = k.edition_type
                    WHERE k.id = v_copy.volume_id AND k2.巻次 < k.巻次
                    ORDER BY k2.巻次 DESC
                    LIMIT 1
                )
                AND (is_owned(c2.status) OR c2.status IN ('want', 'in cart', 'proxy request', 'ordered'))
        ) INTO v_bought;

        UPDATE 個別資料 AS c
        SET status = CASE WHEN v_bought THEN 'want'::item_status ELSE 'queued'::item_status END
        WHERE c.id = v_copy.copy_id;

        個別資料_id := v_copy.copy_id;
        著作の優先タイトル := v_copy.title;
        巻次 := v_copy.volume_number;
        release_date := v_copy.released_on;
        status := CASE WHEN v_bought THEN 'want'::item_status ELSE 'queued'::item_status END;
        RETURN NEXT;
    END LOOP;
END;
$$;

ALTER FUNCTION release_pending_copies() OWNER TO postgres;

COMMENT ON FUNCTION release_pending_copies() IS
'Moves each released, discovered pending copy to want or queued, and returns the copies it moved,
with their new status, in the order they were judged. Discovered: item_origin discovery, and
neither the copy nor its 体現形 has a source in the load ledger. Released: the 体現形''s release_date
is on or before today in Japan (Asia/Tokyo, from the database clock). The status is want when the
nearest earlier 巻 of the same 表現形 and edition run (by 巻次, natural_sort) has a copy owned or on
its way (want, in cart, proxy request, ordered), else queued; copies are judged in 巻次 order, each
after the one before is updated. The worker''s only status change; its role has no UPDATE on 個別資料
(ADR-003 §8). SECURITY DEFINER, for discovery_worker only; the caller retries 40001 (ADR-007)';

-- supabase/postgres grants EXECUTE on new functions to the API roles, and
-- PostgreSQL to PUBLIC: only the worker keeps it.
REVOKE EXECUTE ON FUNCTION release_pending_copies()
FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION release_pending_copies()
TO discovery_worker;
