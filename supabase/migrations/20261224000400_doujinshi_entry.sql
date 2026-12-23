-- doujinshi-entry (#312): the 同人誌 entry's operation tables (design D4,
-- D5), the doujinshi_entry origin's rule (D9) and item_provenance's op
-- column. Specs catalog/doujinshi, catalog/provenance and
-- platform/api-access. The origin_source value is
-- 20261224000300_doujinshi_entry_origin.sql's.

--
-- doujinshi_entry: one row per record_doujinshi call that wrote (D4)
--

CREATE TABLE doujinshi_entry (
    op_id uuid PRIMARY KEY,
    同人誌_id integer NOT NULL UNIQUE
    REFERENCES 同人誌 (id) ON DELETE RESTRICT DEFERRABLE INITIALLY IMMEDIATE,
    個別資料_id integer NOT NULL UNIQUE
    REFERENCES 個別資料 (id) ON DELETE RESTRICT DEFERRABLE INITIALLY IMMEDIATE,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE doujinshi_entry IS
'The client operation id of each record_doujinshi call that wrote, with the 同人誌 and the copy it
created, so a replayed call returns them with replayed: true and writes nothing. The natural key is
op_id, the client''s id, as in purchase_op and candidate_decision. The row is the copy''s source
record for the origin doujinshi_entry. Both keys are DEFERRABLE, so record_doujinshi can insert
this row first, before the rows it names (a concurrent replay then collides here, as 40001). A
mistaken entry deleted by hand needs this row deleted first. Append-only: authenticated may SELECT
and INSERT; no API role may UPDATE or DELETE (doujinshi-entry D4, D9)
FD: op_id -> 同人誌_id, 個別資料_id';

CREATE TRIGGER set_doujinshi_entry_modified_at BEFORE UPDATE ON doujinshi_entry
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

REVOKE ALL ON doujinshi_entry FROM anon, authenticated, service_role, discovery_worker;
GRANT SELECT, INSERT ON doujinshi_entry TO authenticated;

--
-- doujinshi_entry_circle: a new circle's client key (D5)
--

CREATE TABLE doujinshi_entry_circle (
    client_key uuid PRIMARY KEY,
    サークル_id integer NOT NULL UNIQUE REFERENCES サークル (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE doujinshi_entry_circle IS
'The client key of each サークル that record_doujinshi created from a new circle, so a later entry
naming the same key (queued on the same device before the first was sent) links that circle and
creates none. The natural key is client_key, the device''s uuid for the circle. Append-only:
authenticated may SELECT and INSERT; no API role may UPDATE or DELETE (doujinshi-entry D5)
FD: client_key -> サークル_id';

CREATE TRIGGER set_doujinshi_entry_circle_modified_at BEFORE UPDATE ON doujinshi_entry_circle
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

REVOKE ALL ON doujinshi_entry_circle FROM anon, authenticated, service_role, discovery_worker;
GRANT SELECT, INSERT ON doujinshi_entry_circle TO authenticated;

--
-- check_origin: the doujinshi_entry rule (D9). Re-created whole from
-- 20261222000300_shop_magazines.sql; its triggers are unchanged, and
-- doujinshi_entry gets one, so a deleted or moved op row re-checks its copy.
--

CREATE OR REPLACE FUNCTION check_origin()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_keys integer[];
    v_key integer;
    v_is_item boolean;
    v_created timestamptz;
    v_parent integer;
    v_source origin_source;
    v_airtable integer;
    v_shop_add integer;
    v_lanes integer;
    v_code text;
    v_同人誌_id integer;
    v_entries integer;
    v_entries_named integer;
BEGIN
    -- The rows to check: an inserted 体現形 or 個別資料, an origin's row, or
    -- a side row's parent; for a side row deleted, the parent it had, and
    -- for one moved to another parent, both (issue #302).
    v_is_item := TG_TABLE_NAME IN (
        '個別資料', 'item_origin', 'item_origin_airtable', 'item_origin_shop_add', 'doujinshi_entry'
    );
    IF TG_TABLE_NAME IN ('体現形', '個別資料') THEN
        v_keys := ARRAY[NEW.id];
    ELSIF TG_TABLE_NAME IN ('release_origin', 'item_origin') OR TG_OP = 'INSERT' THEN
        IF v_is_item THEN
            v_keys := ARRAY[NEW.個別資料_id];
        ELSE
            v_keys := ARRAY[NEW.体現形_id];
        END IF;
    ELSIF TG_OP = 'DELETE' THEN
        IF v_is_item THEN
            v_keys := ARRAY[OLD.個別資料_id];
        ELSE
            v_keys := ARRAY[OLD.体現形_id];
        END IF;
    ELSIF v_is_item THEN
        v_keys := ARRAY[NEW.個別資料_id, OLD.個別資料_id];
    ELSE
        v_keys := ARRAY[NEW.体現形_id, OLD.体現形_id];
    END IF;

    FOREACH v_key IN ARRAY v_keys LOOP
        IF NOT v_is_item THEN
            -- A row deleted later in the transaction (a dismissal) needs
            -- nothing.
            SELECT t.created_at, t."書籍JANコード" INTO v_created, v_code FROM 体現形 AS t WHERE t.id = v_key;
            CONTINUE WHEN NOT FOUND;
            SELECT o.source INTO v_source FROM release_origin AS o WHERE o.体現形_id = v_key;
            IF NOT FOUND THEN
                -- No origin written: manual, at the row's created_at, by the
                -- caller's role (SECURITY DEFINER changes current_user, not
                -- the role setting the default reads). Its own trigger checks
                -- it.
                INSERT INTO release_origin (体現形_id, source, originated_at)
                VALUES (v_key, 'manual', v_created);
                CONTINUE;
            END IF;

            SELECT count(*) INTO v_airtable FROM release_origin_airtable AS a WHERE a.体現形_id = v_key;
            SELECT count(*) INTO v_shop_add FROM release_origin_shop_add AS s WHERE s.体現形_id = v_key;
            SELECT
                (SELECT count(*) FROM release_origin_harvest AS h WHERE h.体現形_id = v_key)
                + (SELECT count(*) FROM release_origin_search AS s WHERE s.体現形_id = v_key)
            INTO v_lanes;

            IF v_source = 'airtable_load' AND v_airtable = 0 THEN
                RAISE EXCEPTION '体現形 %: an airtable_load origin needs a release_origin_airtable row', v_key
                    USING ERRCODE = '23514';
            ELSIF v_source = 'shop_add' AND v_shop_add <> 1 THEN
                RAISE EXCEPTION '体現形 %: a shop_add origin needs its release_origin_shop_add row', v_key
                    USING ERRCODE = '23514';
            ELSIF v_source <> 'airtable_load' AND v_airtable > 0
                OR v_source <> 'shop_add' AND v_shop_add > 0
                OR v_source <> 'discovery' AND v_lanes > 0
            THEN
                RAISE EXCEPTION '体現形 %: a side row does not match its origin''s source %', v_key, v_source
                    USING ERRCODE = '23514';
            ELSIF v_lanes > 1 THEN
                RAISE EXCEPTION '体現形 %: a discovery origin has one lane, harvest or search', v_key
                    USING ERRCODE = '23514';
            ELSIF v_source = 'shop_issue' AND coalesce(v_code, '') !~ '^491' THEN
                -- shop-magazines D7: the source record is the 体現形's own 491 code.
                RAISE EXCEPTION '体現形 %: a shop_issue origin needs a 491 書籍JANコード', v_key
                    USING ERRCODE = '23514';
            END IF;
            CONTINUE;
        END IF;

        SELECT c.created_at, c.体現形_id, c.同人誌_id INTO v_created, v_parent, v_同人誌_id
        FROM 個別資料 AS c WHERE c.id = v_key;
        CONTINUE WHEN NOT FOUND;
        SELECT o.source INTO v_source FROM item_origin AS o WHERE o.個別資料_id = v_key;
        IF NOT FOUND THEN
            INSERT INTO item_origin (個別資料_id, source, originated_at)
            VALUES (v_key, 'manual', v_created);
            CONTINUE;
        END IF;

        SELECT count(*) INTO v_airtable FROM item_origin_airtable AS a WHERE a.個別資料_id = v_key;
        SELECT count(*) INTO v_shop_add FROM item_origin_shop_add AS s WHERE s.個別資料_id = v_key;
        -- doujinshi-entry D9: the entry's op row is the copy's source record.
        SELECT
            count(*),
            count(*) FILTER (WHERE e.同人誌_id = v_同人誌_id)
        INTO v_entries, v_entries_named
        FROM doujinshi_entry AS e
        WHERE e.個別資料_id = v_key;

        IF v_source = 'airtable_load' AND v_airtable = 0 THEN
            RAISE EXCEPTION '個別資料 %: an airtable_load origin needs an item_origin_airtable row', v_key
                USING ERRCODE = '23514';
        ELSIF v_source = 'shop_add' AND v_shop_add <> 1 THEN
            RAISE EXCEPTION '個別資料 %: a shop_add origin needs its item_origin_shop_add row', v_key
                USING ERRCODE = '23514';
        ELSIF v_source = 'doujinshi_entry' AND v_entries_named = 0 THEN
            -- doujinshi-entry D9: a 同人誌 copy that an entry's op row names.
            RAISE EXCEPTION '個別資料 %: a doujinshi_entry origin needs the 同人誌 copy''s doujinshi_entry row', v_key
                USING ERRCODE = '23514';
        ELSIF v_source <> 'airtable_load' AND v_airtable > 0
            OR v_source <> 'shop_add' AND v_shop_add > 0
            OR v_source <> 'doujinshi_entry' AND v_entries > 0
        THEN
            RAISE EXCEPTION '個別資料 %: a side row does not match its origin''s source %', v_key, v_source
                USING ERRCODE = '23514';
        ELSIF v_source = 'discovery'
            AND NOT EXISTS (
                SELECT 1 FROM release_origin AS o
                WHERE o.体現形_id = v_parent AND o.source = 'discovery'
            )
        THEN
            RAISE EXCEPTION '個別資料 %: a discovery copy''s 体現形 must have origin discovery', v_key
                USING ERRCODE = '23514';
        ELSIF v_source IN ('checkout', 'reconciliation')
            AND NOT EXISTS (SELECT 1 FROM purchase_item AS p WHERE p.個別資料_id = v_key)
        THEN
            RAISE EXCEPTION '個別資料 %: a % copy needs its purchase_item row', v_key, v_source
                USING ERRCODE = '23514';
        ELSIF v_source = 'shop_issue'
            AND NOT EXISTS (SELECT 1 FROM 体現形 AS t WHERE t.id = v_parent AND t."書籍JANコード" ~ '^491')
        THEN
            -- shop-magazines D7: a want made from a scanned code.
            RAISE EXCEPTION '個別資料 %: a shop_issue copy''s 体現形 needs a 491 書籍JANコード', v_key
                USING ERRCODE = '23514';
        END IF;
    END LOOP;
    RETURN NULL;
END;
$$;

ALTER FUNCTION check_origin() OWNER TO postgres;

COMMENT ON FUNCTION check_origin() IS
'Deferred check, at commit, of the row a trigger names: a 体現形 or 個別資料 inserted with no
origin gets manual at its created_at; an airtable_load origin has an Airtable side row, a shop_add
origin its shop-add side row, and no side row is under another source; a discovery 体現形 has at
most one lane row (harvest or search); a discovery copy''s 体現形 has origin discovery; a checkout
or reconciliation copy has its purchase_item row; a shop_issue 体現形, and a shop_issue copy''s
体現形, holds a 491 書籍JANコード (shop-magazines D7: the code is its source record); a
doujinshi_entry copy is a 同人誌 copy that a doujinshi_entry row names, with its 同人誌, and a copy
that a doujinshi_entry row names has that origin (doujinshi-entry D9). Runs for an inserted 体現形
or 個別資料, an inserted or updated origin, and a side row (doujinshi_entry included) inserted,
updated or deleted: a deleted side row''s parent is checked, and a moved one''s old parent as well
as its new one. Fails with 23514 naming the row. A row deleted before commit is skipped. SECURITY
DEFINER, so the writer''s grants do not matter (spec catalog/provenance; receipt-details design
D22; shop-magazines design D7; doujinshi-entry D9)';

CREATE CONSTRAINT TRIGGER origin_check AFTER INSERT OR UPDATE OR DELETE ON doujinshi_entry
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_origin();

--
-- item_provenance: the entry's op id, last (D9). The view of
-- 20261219000200_receipt_details.sql with one join and one column.
--

CREATE OR REPLACE VIEW item_provenance WITH (security_invoker = true) AS
SELECT
    c.id AS 個別資料_id,
    io.source AS item_source,
    io.originated_at AS item_originated_at,
    io.created_by AS item_created_by,
    l.購入_id,
    p.purchase_line_id,
    ios.shop_add_id AS item_shop_add_id,
    c.体現形_id,
    ro.source AS release_source,
    ro.originated_at AS release_originated_at,
    coalesce(h.ndl_run_id, s.ndl_run_id) AS ndl_run_id,
    coalesce(h.record_identifier, s.record_identifier) AS record_identifier,
    CASE
        WHEN h.体現形_id IS NOT NULL THEN 'harvest'
        WHEN s.体現形_id IS NOT NULL THEN 'search'
    END AS lane,
    s.discovery_source_id,
    ros.shop_add_id AS release_shop_add_id,
    array(
        SELECT a.source_table || ':' || a.airtable_record
        FROM item_origin_airtable AS a
        WHERE a.個別資料_id = c.id
        UNION ALL
        SELECT a.source_table || ':' || a.airtable_record
        FROM release_origin_airtable AS a
        WHERE a.体現形_id = c.体現形_id
    ) AS airtable_records,
    de.op_id AS item_doujinshi_entry_op
FROM 個別資料 AS c
LEFT JOIN item_origin AS io ON c.id = io.個別資料_id
LEFT JOIN purchase_item AS p
    ON c.id = p.個別資料_id AND io.source IN ('checkout', 'reconciliation')
LEFT JOIN purchase_line AS l ON p.purchase_line_id = l.id
LEFT JOIN item_origin_shop_add AS ios ON c.id = ios.個別資料_id
LEFT JOIN release_origin AS ro ON c.体現形_id = ro.体現形_id
LEFT JOIN release_origin_harvest AS h ON c.体現形_id = h.体現形_id
LEFT JOIN release_origin_search AS s ON c.体現形_id = s.体現形_id
LEFT JOIN release_origin_shop_add AS ros ON c.体現形_id = ros.体現形_id
LEFT JOIN doujinshi_entry AS de ON c.id = de.個別資料_id AND io.source = 'doujinshi_entry';

COMMENT ON VIEW item_provenance IS
'Each 個別資料 with its origin and its 体現形''s, and the source records they name: the purchase
line and 購入 of a checkout or reconciliation copy, the add, the discovery run, NDL record and lane
(harvest or search, with the discovery_source searched), the Airtable records of both levels as
source_table:record, and the entry''s op id of a doujinshi_entry copy (item_doujinshi_entry_op,
doujinshi-entry D9). NULL sources: a row created before origins that the backfill could not
attribute. Runs with the caller''s rights (spec catalog/provenance; design D22)';

--
-- record_doujinshi: one 同人誌 entry, idempotent by op id (D2–D8, D10, D11)
--

CREATE FUNCTION record_doujinshi(op_id uuid, entry jsonb)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
DECLARE
    -- ASCII white space and U+3000, which titles and names are trimmed of (D3).
    c_space CONSTANT text := ' ' || chr(9) || chr(10) || chr(11) || chr(12) || chr(13) || chr(12288);
    v_key text;
    v_value jsonb;
    v_title text;
    v_status item_status;
    v_publication date;
    v_purchase date;
    v_circle jsonb;
    v_new jsonb;
    v_ord integer;
    v_path text;
    v_id integer;
    v_client uuid;
    v_name text;
    v_text text;
    v_reading name_reading;
    v_bad boolean;
    v_romaji text;
    v_recorded_name text;
    v_ids integer[] := '{}';
    v_seen text[] := '{}';
    v_creates jsonb := '[]';
    v_event_id integer;
    v_round integer;
    v_iteration integer;
    v_book integer;
    v_copy integer;
    v_base text;
    v_point text;
    v_n integer;
BEGIN
    -- 1. Replay: an op already recorded returns its ids and writes nothing.
    SELECT e.同人誌_id, e.個別資料_id
    INTO v_book, v_copy
    FROM doujinshi_entry AS e
    WHERE e.op_id = record_doujinshi.op_id;

    IF FOUND THEN
        RETURN jsonb_build_object('同人誌_id', v_book, '個別資料_id', v_copy, 'replayed', true);
    END IF;

    -- 2. Validate every key before any write (D10). Each refusal is 22023
    -- with DETAIL the key's path.
    IF record_doujinshi.op_id IS NULL THEN
        RAISE EXCEPTION 'record_doujinshi: an op id is required' USING ERRCODE = '22023', DETAIL = 'op_id';
    END IF;
    IF jsonb_typeof(record_doujinshi.entry) IS DISTINCT FROM 'object' THEN
        RAISE EXCEPTION 'record_doujinshi: the entry is not an object' USING ERRCODE = '22023', DETAIL = 'entry';
    END IF;
    FOR v_key IN SELECT k FROM jsonb_object_keys(record_doujinshi.entry) AS k ORDER BY k LOOP
        IF v_key NOT IN ('title', '成人指定', 'status', 'publication_date', 'purchase_date', 'circles', 'event') THEN
            RAISE EXCEPTION 'record_doujinshi: unknown key %', v_key USING ERRCODE = '22023', DETAIL = v_key;
        END IF;
    END LOOP;

    v_title := btrim(record_doujinshi.entry ->> 'title', c_space);
    IF jsonb_typeof(record_doujinshi.entry -> 'title') IS DISTINCT FROM 'string' OR v_title = '' THEN
        RAISE EXCEPTION 'record_doujinshi: a title is required' USING ERRCODE = '22023', DETAIL = 'title';
    END IF;

    IF jsonb_typeof(record_doujinshi.entry -> '成人指定') IS DISTINCT FROM 'string'
        OR NOT EXISTS (SELECT 1 FROM 成人指定 AS r WHERE r.name = record_doujinshi.entry ->> '成人指定')
    THEN
        RAISE EXCEPTION 'record_doujinshi: a 成人指定 from the vocabulary is required'
            USING ERRCODE = '22023', DETAIL = '成人指定';
    END IF;

    IF jsonb_typeof(record_doujinshi.entry -> 'status') IS DISTINCT FROM 'string'
        OR record_doujinshi.entry ->> 'status' NOT IN ('pending', 'want', 'purchased', 'shelved')
    THEN
        RAISE EXCEPTION 'record_doujinshi: the status must be pending, want, purchased or shelved'
            USING ERRCODE = '22023', DETAIL = 'status';
    END IF;
    v_status := (record_doujinshi.entry ->> 'status')::item_status;

    FOREACH v_key IN ARRAY ARRAY['publication_date', 'purchase_date'] LOOP
        v_value := record_doujinshi.entry -> v_key;
        CONTINUE WHEN v_value IS NULL OR jsonb_typeof(v_value) = 'null';
        IF jsonb_typeof(v_value) <> 'string'
            OR v_value #>> '{}' !~ '^\d{4}-\d{2}-\d{2}$'
            OR NOT pg_input_is_valid(v_value #>> '{}', 'date')
        THEN
            RAISE EXCEPTION 'record_doujinshi: % is not an ISO date', v_key USING ERRCODE = '22023', DETAIL = v_key;
        END IF;
    END LOOP;
    v_publication := (record_doujinshi.entry ->> 'publication_date')::date;
    v_purchase := (record_doujinshi.entry ->> 'purchase_date')::date;
    IF v_status = 'purchased' AND v_purchase IS NULL THEN
        RAISE EXCEPTION 'record_doujinshi: a purchased entry needs a purchase date'
            USING ERRCODE = '22023', DETAIL = 'purchase_date';
    ELSIF v_status <> 'purchased' AND v_purchase IS NOT NULL THEN
        RAISE EXCEPTION 'record_doujinshi: only a purchased entry takes a purchase date'
            USING ERRCODE = '22023', DETAIL = 'purchase_date';
    END IF;

    -- Circles (D5), in order. v_ids holds each circle's id, NULL for one to
    -- create; v_seen catches the same circle twice.
    v_value := record_doujinshi.entry -> 'circles';
    IF v_value IS NOT NULL AND jsonb_typeof(v_value) <> 'null' THEN
        IF jsonb_typeof(v_value) <> 'array' THEN
            RAISE EXCEPTION 'record_doujinshi: circles is not an array' USING ERRCODE = '22023', DETAIL = 'circles';
        END IF;
        FOR v_circle, v_ord IN SELECT c.value, c.ord FROM jsonb_array_elements(v_value) WITH ORDINALITY AS c (value, ord)
        LOOP
            v_path := format('circles[%s]', v_ord - 1);
            IF jsonb_typeof(v_circle) <> 'object'
                OR (SELECT count(*) FROM jsonb_object_keys(v_circle)) <> 1
                OR NOT (v_circle ? 'サークル_id' OR v_circle ? 'new')
            THEN
                RAISE EXCEPTION 'record_doujinshi: a circle is {"サークル_id": n} or {"new": {…}}'
                    USING ERRCODE = '22023', DETAIL = v_path;
            END IF;

            IF v_circle ? 'サークル_id' THEN
                v_text := v_circle ->> 'サークル_id';
                v_id := NULL;
                IF jsonb_typeof(v_circle -> 'サークル_id') = 'number' AND v_text ~ '^\d{1,9}$' THEN
                    SELECT s.id INTO v_id FROM サークル AS s WHERE s.id = v_text::integer;
                END IF;
                IF v_id IS NULL THEN
                    RAISE EXCEPTION 'record_doujinshi: no such サークル %', v_text
                        USING ERRCODE = '22023', DETAIL = v_path || '.サークル_id';
                END IF;
            ELSE
                v_new := v_circle -> 'new';
                IF jsonb_typeof(v_new) <> 'object' THEN
                    RAISE EXCEPTION 'record_doujinshi: a new circle is an object'
                        USING ERRCODE = '22023', DETAIL = v_path || '.new';
                END IF;
                FOR v_key IN SELECT k FROM jsonb_object_keys(v_new) AS k ORDER BY k LOOP
                    IF v_key NOT IN ('key', '優先名称', '優先名称の読み', '優先名称_ローマ字読み形') THEN
                        RAISE EXCEPTION 'record_doujinshi: unknown key % in a new circle', v_key
                            USING ERRCODE = '22023', DETAIL = v_path || '.new.' || v_key;
                    END IF;
                END LOOP;
                IF jsonb_typeof(v_new -> 'key') IS DISTINCT FROM 'string'
                    OR NOT pg_input_is_valid(v_new ->> 'key', 'uuid')
                THEN
                    RAISE EXCEPTION 'record_doujinshi: a new circle needs a uuid key'
                        USING ERRCODE = '22023', DETAIL = v_path || '.new.key';
                END IF;
                v_client := (v_new ->> 'key')::uuid;

                v_name := btrim(v_new ->> '優先名称', c_space);
                IF jsonb_typeof(v_new -> '優先名称') IS DISTINCT FROM 'string' OR v_name = '' THEN
                    RAISE EXCEPTION 'record_doujinshi: a new circle needs a name'
                        USING ERRCODE = '22023', DETAIL = v_path || '.優先名称';
                END IF;

                -- The reading: NFKC (U+3000 and half-width katakana become
                -- what name_reading allows), trimmed, then the domain's checks.
                v_bad := jsonb_typeof(v_new -> '優先名称の読み') IS DISTINCT FROM 'string';
                IF NOT v_bad THEN
                    BEGIN
                        v_reading := btrim(normalize(v_new ->> '優先名称の読み', nfkc), c_space)::name_reading;
                    EXCEPTION
                        WHEN SQLSTATE '23514' THEN
                            v_bad := true;
                    END;
                END IF;
                IF v_bad THEN
                    RAISE EXCEPTION 'record_doujinshi: the reading does not meet name_reading''s rules'
                        USING ERRCODE = '22023', DETAIL = v_path || '.優先名称の読み';
                END IF;

                v_romaji := nullif(btrim(v_new ->> '優先名称_ローマ字読み形', c_space), '');
                IF v_new ? '優先名称_ローマ字読み形'
                    AND jsonb_typeof(v_new -> '優先名称_ローマ字読み形') NOT IN ('string', 'null')
                THEN
                    RAISE EXCEPTION 'record_doujinshi: the romanized name is not a string'
                        USING ERRCODE = '22023', DETAIL = v_path || '.優先名称_ローマ字読み形';
                END IF;

                -- A key an earlier entry recorded links its circle, if the
                -- name is the same (D5).
                SELECT k.サークル_id, s.優先名称
                INTO v_id, v_recorded_name
                FROM doujinshi_entry_circle AS k
                INNER JOIN サークル AS s ON k.サークル_id = s.id
                WHERE k.client_key = v_client;
                IF FOUND AND v_recorded_name <> v_name THEN
                    RAISE EXCEPTION 'record_doujinshi: client key % was recorded for サークル %', v_client, v_recorded_name
                        USING ERRCODE = '22023', DETAIL = v_path || '.new.key';
                ELSIF NOT FOUND THEN
                    v_id := NULL;
                    IF ('key:' || v_client) = ANY(v_seen) THEN
                        RAISE EXCEPTION 'record_doujinshi: the same circle twice'
                            USING ERRCODE = '22023', DETAIL = 'circles';
                    END IF;
                    v_seen := v_seen || ('key:' || v_client);
                    v_creates := v_creates || jsonb_build_object(
                        'ord', v_ord, 'key', v_client, 'name', v_name, 'reading', v_reading, 'romaji', v_romaji
                    );
                END IF;
            END IF;

            IF v_id IS NOT NULL THEN
                IF ('id:' || v_id) = ANY(v_seen) THEN
                    RAISE EXCEPTION 'record_doujinshi: the same circle twice'
                        USING ERRCODE = '22023', DETAIL = 'circles';
                END IF;
                v_seen := v_seen || ('id:' || v_id);
            END IF;
            v_ids := v_ids || v_id;
        END LOOP;

        IF cardinality(v_ids) > 1
            AND EXISTS (SELECT 1 FROM stand_in_circle AS s WHERE s.サークル_id = ANY(v_ids))
        THEN
            RAISE EXCEPTION 'record_doujinshi: a stand-in circle cannot be named with another'
                USING ERRCODE = '22023', DETAIL = 'circles';
        END IF;
    END IF;

    -- The event (D7): an iteration, or a held 即売会 and a 回次.
    v_value := record_doujinshi.entry -> 'event';
    IF v_value IS NOT NULL AND jsonb_typeof(v_value) <> 'null' THEN
        IF jsonb_typeof(v_value) <> 'object' THEN
            RAISE EXCEPTION 'record_doujinshi: the event is not an object' USING ERRCODE = '22023', DETAIL = 'event';
        END IF;
        FOR v_key IN SELECT k FROM jsonb_object_keys(v_value) AS k ORDER BY k LOOP
            IF v_key NOT IN ('即売会_回次_id', '即売会', '回次') THEN
                RAISE EXCEPTION 'record_doujinshi: unknown key % in the event', v_key
                    USING ERRCODE = '22023', DETAIL = 'event.' || v_key;
            END IF;
        END LOOP;
        IF v_value ? '即売会_回次_id' THEN
            v_text := v_value ->> '即売会_回次_id';
            IF v_value ? '即売会' OR v_value ? '回次' THEN
                v_text := NULL;
            ELSIF jsonb_typeof(v_value -> '即売会_回次_id') = 'number' AND v_text ~ '^\d{1,9}$' THEN
                SELECT r.id INTO v_iteration FROM 即売会_回次 AS r WHERE r.id = v_text::integer;
            END IF;
            IF v_iteration IS NULL THEN
                RAISE EXCEPTION 'record_doujinshi: no such iteration' USING ERRCODE = '22023', DETAIL = 'event';
            END IF;
        ELSE
            IF jsonb_typeof(v_value -> '即売会') = 'string' THEN
                SELECT e.id INTO v_event_id FROM 即売会 AS e WHERE e.優先名称 = v_value ->> '即売会';
            END IF;
            IF v_event_id IS NULL THEN
                RAISE EXCEPTION 'record_doujinshi: no 即売会 named %', v_value ->> '即売会'
                    USING ERRCODE = '22023', DETAIL = 'event.即売会';
            END IF;
            v_text := v_value ->> '回次';
            IF jsonb_typeof(v_value -> '回次') IS DISTINCT FROM 'number'
                OR v_text !~ '^\d{1,9}$'
                OR v_text::integer <= 0
            THEN
                RAISE EXCEPTION 'record_doujinshi: the 回次 must be a positive integer'
                    USING ERRCODE = '22023', DETAIL = 'event.回次';
            END IF;
            v_round := v_text::integer;
            SELECT r.id INTO v_iteration FROM 即売会_回次 AS r WHERE r.即売会_id = v_event_id AND r.回次 = v_round;
        END IF;
    END IF;

    -- 3. The op row first, its keys deferred (D4): a concurrent replay
    -- collides on doujinshi_entry_pkey, the key step 1 read, as 40001.
    v_book := nextval(pg_get_serial_sequence('public.同人誌', 'id'));
    v_copy := nextval(pg_get_serial_sequence('public.個別資料', 'id'));
    SET CONSTRAINTS doujinshi_entry_同人誌_id_fkey, doujinshi_entry_個別資料_id_fkey DEFERRED;
    INSERT INTO doujinshi_entry (op_id, 同人誌_id, 個別資料_id)
    VALUES (record_doujinshi.op_id, v_book, v_copy);

    -- 4. New circles (D5, D6): the lowest free qualifier, each candidate
    -- read before it is inserted, so a concurrent insert is a 40001.
    FOR v_new IN SELECT c.value FROM jsonb_array_elements(v_creates) AS c (value) LOOP
        v_base := v_new ->> 'name';
        v_n := 1;
        LOOP
            v_point := CASE WHEN v_n = 1 THEN v_base ELSE format('%s (%s)', v_base, v_n) END;
            EXIT WHEN NOT EXISTS (SELECT 1 FROM サークル AS s WHERE s.典拠形アクセス・ポイント = v_point);
            v_n := v_n + 1;
        END LOOP;
        INSERT INTO サークル (優先名称, 優先名称の読み, 典拠形アクセス・ポイント, 優先名称_ローマ字読み形)
        VALUES (v_base, v_new ->> 'reading', v_point, v_new ->> 'romaji')
        RETURNING id INTO v_id;
        INSERT INTO doujinshi_entry_circle (client_key, サークル_id) VALUES ((v_new ->> 'key')::uuid, v_id);
        v_ids[(v_new ->> 'ord')::integer] := v_id;
    END LOOP;

    IF cardinality(v_ids) = 0 THEN
        SELECT ARRAY[s.サークル_id] INTO v_ids FROM stand_in_circle AS s WHERE s.kind = 'unknown';
    END IF;

    -- The iteration (D7): never a 即売会.
    IF v_event_id IS NOT NULL AND v_iteration IS NULL THEN
        INSERT INTO 即売会_回次 (即売会_id, 回次)
        VALUES (v_event_id, v_round)
        ON CONFLICT ON CONSTRAINT 即売会_回次_natural_key DO NOTHING
        RETURNING id INTO v_iteration;
        IF v_iteration IS NULL THEN
            SELECT r.id INTO v_iteration FROM 即売会_回次 AS r WHERE r.即売会_id = v_event_id AND r.回次 = v_round;
        END IF;
    END IF;

    -- The 同人誌's access point (D6), as the circles'.
    v_base := 同人誌_典拠形アクセス・ポイント(v_title, v_ids[1], v_iteration);
    v_n := 1;
    LOOP
        v_point := CASE WHEN v_n = 1 THEN v_base ELSE format('%s (%s)', v_base, v_n) END;
        EXIT WHEN NOT EXISTS (SELECT 1 FROM 同人誌 AS d WHERE d.典拠形アクセス・ポイント = v_point);
        v_n := v_n + 1;
    END LOOP;

    INSERT INTO 同人誌 (id, title, publication_date, 典拠形アクセス・ポイント, 成人指定)
    VALUES (v_book, v_title, v_publication, v_point, record_doujinshi.entry ->> '成人指定');
    INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order)
    SELECT v_book, c.id, c.ord FROM unnest(v_ids) WITH ORDINALITY AS c (id, ord);
    IF v_iteration IS NOT NULL THEN
        INSERT INTO 同人誌_即売会_回次 (同人誌_id, 即売会_回次_id) VALUES (v_book, v_iteration);
    END IF;

    -- The copy, bought at noon in Japan on its purchase date (D8), and its
    -- origin (D9).
    INSERT INTO 個別資料 (id, 同人誌_id, status, purchase_date)
    VALUES (v_copy, v_book, v_status, (v_purchase + time '12:00') AT TIME ZONE 'Asia/Tokyo');
    INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (v_copy, 'doujinshi_entry', now());

    SET CONSTRAINTS doujinshi_entry_同人誌_id_fkey, doujinshi_entry_個別資料_id_fkey IMMEDIATE;

    RETURN jsonb_build_object('同人誌_id', v_book, '個別資料_id', v_copy, 'replayed', false);
END;
$$;

COMMENT ON FUNCTION record_doujinshi(uuid, jsonb) IS
'Records a 同人誌 entered in the app, with its circles, event iteration and one copy, in one call,
once per client op id; returns {"同人誌_id", "個別資料_id", "replayed"}. entry''s keys (D3): title
(trimmed of ASCII white space and U+3000), 成人指定 (a 成人指定.name), status (pending, want,
purchased or shelved), publication_date, purchase_date (ISO dates; purchase_date for purchased
only, and required for it), circles (in order, each {"サークル_id": n} or {"new": {key, 優先名称,
優先名称の読み, 優先名称_ローマ字読み形?}}; none links the unknown stand-in) and event
({"即売会_回次_id": n} or {"即売会": <優先名称>, "回次": n}). Steps: (1) an op id already in
doujinshi_entry returns its ids with replayed: true and writes nothing; (2) every key is checked
before any write, and a refusal is 22023 with DETAIL the key''s path (title, 成人指定, status,
purchase_date, circles, circles[N].優先名称の読み, circles[N].new.key, event.即売会, event.回次, an
unknown key itself, …); a new circle''s reading is NFKC-normalized and trimmed, then must pass
name_reading; (3) the op row is inserted first, its keys deferred, so a concurrent replay is a
40001; (4) a new circle whose key doujinshi_entry_circle holds links that circle when its 優先名称
is the name sent (else 22023 circles[N].new.key), and is otherwise created with the lowest free
access point (name, name (2), …) and its key recorded; the iteration is found or created, never
the 即売会; the 同人誌''s access point is 同人誌_典拠形アクセス・ポイント''s base or the lowest free
qualifier after it; the copy''s purchase date is noon Asia/Tokyo on the date given, its origin
doujinshi_entry. No 購入 is written, and no 同人誌_成人指定_未確認 row. SECURITY INVOKER: the owner
may do each step; the caller retries 40001 (ADR-007) (doujinshi-entry D2–D8, D10, D11)';

REVOKE EXECUTE ON FUNCTION record_doujinshi(uuid, jsonb)
FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION record_doujinshi(uuid, jsonb)
TO authenticated;
