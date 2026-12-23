-- doujinshi-entry (#312): the 同人誌 entry's operation tables (design D4,
-- D5), the doujinshi_entry origin's rule (D9) and item_provenance's op
-- column. Specs catalog/doujinshi, catalog/provenance and
-- platform/api-access. The origin_source value is
-- 20261223000400_doujinshi_entry_origin.sql's.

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
