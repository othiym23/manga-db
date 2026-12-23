-- undo-bought (#482): unmark_doujinshi_bought, which puts a 同人誌 copy
-- marked bought back to want (design D4). Specs catalog/doujinshi and
-- platform/api-access.

CREATE FUNCTION unmark_doujinshi_bought(copy_id integer)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
DECLARE
    -- The argument, by position: the function's name anywhere in its body
    -- trips 110_apply_naming_rule's old-identifier check. Messages and
    -- DETAILs are ASCII: a 55000 (HTTP 500) whose DETAIL held Japanese came
    -- back from PostgREST as a bare 500 "Something went wrong", with no code
    -- for the app to read (the stack test, 2026-12-23).
    v_copy CONSTANT integer := $1;
    v_book integer;
    v_status item_status;
    v_purchase timestamptz;
BEGIN
    -- The copy, locked until commit, so a concurrent mark or undo waits
    -- (or, under SERIALIZABLE, fails with 40001 for the caller to retry).
    SELECT c.同人誌_id, c.status, c.purchase_date
    INTO v_book, v_status, v_purchase
    FROM 個別資料 AS c
    WHERE c.id = v_copy
    FOR UPDATE;

    IF NOT FOUND OR v_book IS NULL THEN
        RAISE EXCEPTION 'copy % does not exist or is a book''s', v_copy
            USING ERRCODE = '22023', DETAIL = 'copy_id';
    END IF;

    -- A copy bought at 会計 keeps its status: a 購入 line would otherwise
    -- name a wanted copy.
    IF EXISTS (SELECT 1 FROM purchase_item AS p WHERE p.個別資料_id = v_copy) THEN
        RAISE EXCEPTION 'copy % is on a purchase', v_copy
            USING
                ERRCODE = '55000',
                HINT = 'on_purchase',
                DETAIL = format('copy %s has a purchase line', v_copy);
    END IF;

    IF v_status = 'want' AND v_purchase IS NULL THEN
        RETURN jsonb_build_object('個別資料_id', v_copy, 'replayed', true);
    END IF;

    IF v_status <> 'purchased' THEN
        RAISE EXCEPTION 'copy % is %, not purchased', v_copy, v_status
            USING ERRCODE = '55000', HINT = 'changed_elsewhere', DETAIL = v_status::text;
    END IF;

    UPDATE 個別資料 AS c
    SET status = 'want', purchase_date = NULL
    WHERE c.id = v_copy;

    RETURN jsonb_build_object('個別資料_id', v_copy, 'replayed', false);
END;
$$;

COMMENT ON FUNCTION unmark_doujinshi_bought(integer) IS
'Puts a 同人誌 copy marked bought back to want with no purchase date, in one call (the app''s
「買いたいに戻す」); returns {"個別資料_id", "replayed"}. With the copy locked: no copy, or a copy
that is not a 同人誌''s, is 22023 with DETAIL copy_id; a copy with a purchase_item row (bought at
会計) is 55000 with HINT on_purchase; a copy already want with no purchase date is a repeat,
replayed: true, and writes nothing; any status but purchased is 55000 with HINT changed_elsewhere
and DETAIL the status; else the copy becomes want, purchase_date NULL. SECURITY INVOKER: the owner
may do each step; the caller retries 40001 (ADR-007) (undo-bought D4)';

REVOKE EXECUTE ON FUNCTION unmark_doujinshi_bought(integer)
FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION unmark_doujinshi_bought(integer)
TO authenticated;
