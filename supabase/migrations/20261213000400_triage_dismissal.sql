-- triage-page: dismiss a discovered copy (spec platform/api-access, The owner
-- can dismiss a discovered copy; design D5). The owner already has DELETE on
-- these tables, so the function adds no privilege: it puts the steps in order,
-- inside one transaction.

--
-- The ledger check for a 巻. SECURITY DEFINER, like is_loaded_manifestation,
-- because the owner cannot read schema ingest.
--

CREATE FUNCTION is_loaded_volume(巻_id integer)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, ingest, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM ingest.load_source AS s
        WHERE
            s.target_table = '巻'
            AND s.target_key = jsonb_build_object('id', is_loaded_volume.巻_id)
    );
$$;

COMMENT ON FUNCTION is_loaded_volume(integer) IS
'True when the 巻 came from the Airtable load (the ledger has a source for it).
SECURITY DEFINER: reveals one boolean from schema ingest, which callers cannot
read (spec platform/api-access; design D5)';

REVOKE EXECUTE ON FUNCTION is_loaded_volume(integer)
FROM PUBLIC, anon, service_role;
GRANT EXECUTE ON FUNCTION is_loaded_volume(integer)
TO authenticated, discovery_worker;

--
-- dismiss_discovered
--

CREATE FUNCTION dismiss_discovered(p_copy_id integer)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_status item_status;
    v_manifestation_id integer;
    v_volume_id integer;
    v_manifestation_gone boolean := false;
    v_volume_gone boolean := false;
BEGIN
    -- 1. Lock the copy, and refuse anything but a pending, unloaded candidate.
    SELECT c.status, c.体現形_id
    INTO v_status, v_manifestation_id
    FROM 個別資料 AS c
    WHERE c.id = p_copy_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'copy % not found', p_copy_id USING ERRCODE = 'P0002';
    END IF;

    IF v_status <> 'pending'
        OR v_manifestation_id IS NULL
        OR is_loaded_manifestation(v_manifestation_id)
    THEN
        RAISE EXCEPTION 'not a discovered copy awaiting triage'
            USING ERRCODE = '55000';
    END IF;

    SELECT t.巻_id INTO v_volume_id FROM 体現形 AS t WHERE t.id = v_manifestation_id;

    -- 2. The copy. Its own rows (physical_item_details, digital_item_details,
    -- purchase_item) are RESTRICT keys: a copy that has any was acted on after
    -- discovery, so it is refused with 55000, not left as a raw
    -- foreign_key_violation (23503). The HINT has_records tells the page this
    -- case from a copy that is simply no longer pending.
    BEGIN
        DELETE FROM 個別資料 WHERE id = p_copy_id;
    EXCEPTION
        WHEN foreign_key_violation THEN
            RAISE EXCEPTION 'copy has purchase or details records'
                USING ERRCODE = '55000', HINT = 'has_records';
    END;

    -- 3. The 体現形, when no other copy holds it. Anything else that refers to
    -- it (a cover, a credit, a lookup attempt) raises foreign_key_violation,
    -- and a 結合商標 mark of its シリーズ makes the series-link delete trigger
    -- raise SQLSTATE 23514: either undoes this block, series links included.
    IF NOT EXISTS (SELECT 1 FROM 個別資料 AS c WHERE c.体現形_id = v_manifestation_id) THEN
        BEGIN
            DELETE FROM 体現形_シリーズ WHERE 体現形_id = v_manifestation_id;
            DELETE FROM 体現形 WHERE id = v_manifestation_id;
            v_manifestation_gone := true;
        EXCEPTION
            WHEN foreign_key_violation OR SQLSTATE '23514' THEN
                NULL;
        END;
    END IF;

    -- 4. The 巻, when its last 体現形 went and the ledger has no source for it.
    IF v_manifestation_gone
        AND NOT EXISTS (SELECT 1 FROM 体現形 AS t WHERE t.巻_id = v_volume_id)
        AND NOT is_loaded_volume(v_volume_id)
    THEN
        BEGIN
            DELETE FROM 巻 WHERE id = v_volume_id;
            v_volume_gone := true;
        EXCEPTION
            WHEN foreign_key_violation THEN
                NULL;
        END;
    END IF;

    -- seen_identifier, discovery_source and discovery_harvest are untouched.
    RETURN jsonb_build_object('体現形', v_manifestation_gone, '巻', v_volume_gone);
END;
$$;

COMMENT ON FUNCTION dismiss_discovered(integer) IS
'Dismisses a discovered copy: deletes the pending 個別資料, then its 体現形 and
the 体現形''s 巻 when nothing else refers to them (RESTRICT keys decide) and the
ledger has no source for them. Refuses a missing copy (P0002), and with 55000 a
copy that is not pending or is loaded, or that has purchase or details rows
(that refusal carries HINT has_records). Leaves seen_identifier alone, so the ISBN
stays seen. Runs as the caller; returns {"体現形": deleted, "巻": deleted}
(spec platform/api-access; design D5)';

-- PostgreSQL grants EXECUTE on a new function to PUBLIC, and Supabase's default
-- privileges to the API roles: only the owner's role may run it.
REVOKE EXECUTE ON FUNCTION dismiss_discovered(integer)
FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION dismiss_discovered(integer) TO authenticated;
