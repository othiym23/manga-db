-- shopping-pwa: processing an add (change shopping-pwa; spec
-- catalog/volume-drafts and platform/api-access; design D6; task 2). The add
-- processor runs as discovery_worker and settles each add through apply_add or
-- keep_add, two SECURITY DEFINER functions granted only to it, so the role
-- gains no write grant on the queue or the catalogue.

--
-- The worker reads the queue
--

GRANT SELECT ON shop_add, shop_add_added, shop_add_kept, shop_add_purchase, shop_add_state
TO discovery_worker;

--
-- keep_add
--

CREATE FUNCTION keep_add(
    shop_add_id integer,
    reason shop_add_kept_reason,
    detail text DEFAULT NULL
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    PERFORM 1 FROM shop_add AS a WHERE a.id = keep_add.shop_add_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'shop_add % not found', keep_add.shop_add_id USING ERRCODE = 'P0002';
    END IF;
    IF EXISTS (SELECT 1 FROM shop_add_added AS d WHERE d.shop_add_id = keep_add.shop_add_id) THEN
        RAISE EXCEPTION 'shop_add % is already added', keep_add.shop_add_id
            USING ERRCODE = '55000';
    END IF;

    INSERT INTO shop_add_kept (shop_add_id, reason, detail)
    VALUES (keep_add.shop_add_id, keep_add.reason, keep_add.detail)
    ON CONFLICT ON CONSTRAINT shop_add_kept_pkey DO UPDATE
        SET reason = excluded.reason, detail = excluded.detail;
END;
$$;

ALTER FUNCTION keep_add(integer, shop_add_kept_reason, text) OWNER TO postgres;

COMMENT ON FUNCTION keep_add(integer, shop_add_kept_reason, text) IS
'Keeps an add for the owner, with its reason and detail. A repeat replaces both and advances
modified_at, which dates the weekly retry of a not_found add. Errors: P0002 (no such add), 55000
(the add is added). SECURITY DEFINER, for discovery_worker only (spec catalog/volume-drafts;
design D6)';

--
-- apply_add
--

CREATE FUNCTION apply_add(shop_add_id integer, volume jsonb DEFAULT NULL)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_isbn text;
    v_kept shop_add_kept_reason;
    v_purchase_id integer;
    v_price numeric;
    v_purchased_at timestamptz;
    v_manifestation_id integer;
    v_work_id integer;
    v_expression_id integer;
    v_volume_id integer;
    v_copy_id integer;
    v_series_id integer;
BEGIN
    -- 1. Lock the add. A settled add is left alone, so a repeat is a no-op;
    -- a not_found add is being retried, so its kept row goes.
    SELECT a.isbn INTO v_isbn FROM shop_add AS a WHERE a.id = apply_add.shop_add_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'shop_add % not found', apply_add.shop_add_id USING ERRCODE = 'P0002';
    END IF;
    IF EXISTS (SELECT 1 FROM shop_add_added AS d WHERE d.shop_add_id = apply_add.shop_add_id) THEN
        RETURN NULL;
    END IF;
    SELECT k.reason INTO v_kept FROM shop_add_kept AS k WHERE k.shop_add_id = apply_add.shop_add_id;
    IF FOUND THEN
        IF v_kept <> 'not_found' THEN
            RETURN NULL;
        END IF;
        DELETE FROM shop_add_kept AS k WHERE k.shop_add_id = apply_add.shop_add_id;
    END IF;
    IF v_isbn IS NULL THEN
        RAISE EXCEPTION 'shop_add % has no ISBN to apply', apply_add.shop_add_id
            USING ERRCODE = '22023';
    END IF;

    SELECT p.購入_id, p.price_jpy, b.purchased_at
    INTO v_purchase_id, v_price, v_purchased_at
    FROM shop_add_purchase AS p
    INNER JOIN 購入 AS b ON p.購入_id = b.id
    WHERE p.shop_add_id = apply_add.shop_add_id;

    SELECT t.id INTO v_manifestation_id FROM 体現形 AS t WHERE t.isbn = v_isbn;

    IF v_manifestation_id IS NOT NULL THEN
        -- 2. The ISBN is on a 体現形 already.
        IF v_purchase_id IS NOT NULL THEN
            -- A bought add is never kept: its line goes to the lowest-numbered
            -- copy record_purchase's ISBN line would take (is_buyable), else to
            -- a new copy (below).
            SELECT c.id INTO v_copy_id
            FROM 個別資料 AS c
            WHERE
                c.体現形_id = v_manifestation_id
                AND is_buyable(c.status)
            ORDER BY c.copy_number
            LIMIT 1
            FOR UPDATE;
        ELSIF EXISTS (
            SELECT 1
            FROM 個別資料 AS c
            WHERE
                c.体現形_id = v_manifestation_id
                AND (
                    is_owned(c.status)
                    OR c.status IN (
                        'pending', 'research', 'queued', 'want', 'in cart', 'proxy request', 'ordered',
                        'out of print'
                    )
                )
        ) THEN
            PERFORM keep_add(apply_add.shop_add_id, 'already_tracked');
            RETURN NULL;
        END IF;
    ELSE
        -- 3. A new 体現形, from what the processor found.
        IF apply_add.volume IS NULL THEN
            RAISE EXCEPTION 'no 体現形 has ISBN %, and no volume was given', v_isbn
                USING ERRCODE = '22023';
        END IF;

        IF apply_add.volume ->> '著作_id' IS NOT NULL THEN
            SELECT h.id INTO v_expression_id
            FROM 表現形 AS h
            WHERE h.著作_id = (apply_add.volume ->> '著作_id')::integer AND h.language = 'ja'
            ORDER BY h.is_original DESC, h.id
            LIMIT 1;
            IF NOT FOUND THEN
                RAISE EXCEPTION '著作 % has no ja 表現形', apply_add.volume ->> '著作_id'
                    USING ERRCODE = '22023';
            END IF;
        ELSE
            INSERT INTO 著作 (title, 読み, 典拠形アクセス・ポイント)
            VALUES (
                apply_add.volume ->> 'title',
                apply_add.volume ->> '読み',
                apply_add.volume ->> '著作_ap'
            )
            RETURNING id INTO v_work_id;
            INSERT INTO 表現形 (著作_id, language, is_original, 典拠形アクセス・ポイント)
            VALUES (v_work_id, 'ja', true, apply_add.volume ->> '表現形_ap')
            RETURNING id INTO v_expression_id;
        END IF;

        INSERT INTO edition_run (表現形_id, edition_type)
        VALUES (v_expression_id, '単行本')
        ON CONFLICT ON CONSTRAINT edition_run_pkey DO NOTHING;

        SELECT k.id INTO v_volume_id
        FROM 巻 AS k
        WHERE
            k.表現形_id = v_expression_id
            AND k.edition_type = '単行本'
            AND k.巻次 = apply_add.volume ->> '巻次';
        IF NOT FOUND THEN
            INSERT INTO 巻 (表現形_id, edition_type, 巻次)
            VALUES (v_expression_id, '単行本', apply_add.volume ->> '巻次')
            RETURNING id INTO v_volume_id;
        END IF;

        INSERT INTO 体現形 (
            巻_id, キャリア種別, isbn, 版表示, 出版社_id, 出版者, release_date
        )
        VALUES (
            v_volume_id,
            '冊子',
            v_isbn,
            coalesce(apply_add.volume ->> '版表示', '通常版'),
            (apply_add.volume ->> '出版社_id')::integer,
            apply_add.volume ->> '出版者',
            (apply_add.volume ->> 'release_date')::date
        )
        RETURNING id INTO v_manifestation_id;

        v_series_id := (apply_add.volume ->> 'シリーズ_id')::integer;
        IF v_series_id IS NOT NULL THEN
            INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id)
            VALUES (v_manifestation_id, v_series_id);
        ELSE
            INSERT INTO 体現形_シリーズ_未確認 (体現形_id) VALUES (v_manifestation_id);
        END IF;
    END IF;

    -- 4. The copy: want, or purchased with its line when the add was bought.
    IF v_purchase_id IS NULL THEN
        INSERT INTO 個別資料 (体現形_id, status)
        VALUES (v_manifestation_id, 'want')
        RETURNING id INTO v_copy_id;
    ELSE
        IF v_copy_id IS NULL THEN
            INSERT INTO 個別資料 (体現形_id, status, purchase_date)
            VALUES (v_manifestation_id, 'purchased', v_purchased_at)
            RETURNING id INTO v_copy_id;
        ELSE
            UPDATE 個別資料
            SET status = 'purchased', purchase_date = v_purchased_at
            WHERE id = v_copy_id;
        END IF;
        INSERT INTO purchase_item (購入_id, 個別資料_id, price_jpy)
        VALUES (v_purchase_id, v_copy_id, v_price);
    END IF;

    -- 5. The ISBN is seen, and the add is added.
    INSERT INTO seen_identifier (source_kind, identifier)
    VALUES ('ndl_search', v_isbn)
    ON CONFLICT ON CONSTRAINT seen_identifier_pkey DO NOTHING;
    INSERT INTO shop_add_added (shop_add_id, 個別資料_id)
    VALUES (apply_add.shop_add_id, v_copy_id);

    RETURN v_copy_id;
END;
$$;

ALTER FUNCTION apply_add(integer, jsonb) OWNER TO postgres;

COMMENT ON FUNCTION apply_add(integer, jsonb) IS
'Settles a queued add with an ISBN as a copy, in one transaction, and returns the copy''s id, or
NULL when the add is kept or already settled (a repeat is a no-op; a not_found add is retried).
When a 体現形 has the ISBN: a bought add (shop_add_purchase) takes its lowest-numbered copy that
record_purchase''s ISBN line would take (is_buyable), or a new copy, as purchased with a
purchase_item at the add''s price; any other add gets a want copy only if no copy has a want-list
status, out of print or an owned status, else it is kept as already_tracked. Otherwise volume describes the new rows: {"著作_id"?, "title", "読み"|null,
"著作_ap", "表現形_ap", "巻次", "版表示"? (通常版), "出版社_id", "出版者"|null,
"release_date" (YYYY-MM-DD)|null, "シリーズ_id"|null}. Without 著作_id (absent or null) it makes the 著作 and its
original ja 表現形; it makes the 単行本 edition_run and 巻 unless they exist, the 冊子 体現形, and
its 体現形_シリーズ or, with no シリーズ, a 体現形_シリーズ_未確認 row. The copy is want, or
purchased with its line when bought. Records seen_identifier (ndl_search). Errors: P0002 (no such
add), 22023 (no ISBN on the add; no 体現形 has the ISBN and volume is NULL; 著作_id has no ja
表現形); a malformed volume fails as its write does (22P02, 22007/22008, 23502, 23503, 23505,
23514). SECURITY DEFINER, for discovery_worker only (spec catalog/volume-drafts; design D6)';

-- supabase/postgres grants EXECUTE on new functions to the API roles, and
-- PostgreSQL to PUBLIC: only the worker keeps it.
REVOKE EXECUTE ON FUNCTION
apply_add(integer, jsonb),
keep_add(integer, shop_add_kept_reason, text)
FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION
apply_add(integer, jsonb),
keep_add(integer, shop_add_kept_reason, text)
TO discovery_worker;
