-- receipt-details: origin records for every 体現形 and 個別資料 (change
-- receipt-details, design D22; spec catalog/provenance; task 1). Who or what
-- created each row, when, and the source record it came from: a table per
-- level, keyed by the row, with a side table per source record, and a deferred
-- check that each row inserted from now on has exactly one origin whose side
-- rows match its source. Existing rows are given the origin the database can
-- show, last.

CREATE TYPE origin_source AS ENUM (
    'airtable_load', 'discovery', 'shop_add', 'checkout', 'reconciliation', 'manual'
);

COMMENT ON TYPE origin_source IS
'What created a 体現形 or 個別資料: the Airtable loaders, the discovery worker, a shop add settled by
apply_add, record_purchase at checkout or for a past receipt (copies only), or anything else
(manual: Studio, SQL by hand) (spec catalog/provenance; design D22)';

--
-- shop_add_added: two adds can be added onto one copy (pre-flight C10): a
-- non-bought add's want copy, and a later bought add that takes it (D12).
-- (shop_add_id, 個別資料_id) is a superkey, for item_origin_shop_add's FK.
--

ALTER TABLE shop_add_added
DROP CONSTRAINT shop_add_added_個別資料_id_key,
ADD CONSTRAINT shop_add_added_shop_add_id_個別資料_id_key UNIQUE (shop_add_id, 個別資料_id);

CREATE INDEX shop_add_added_個別資料_id_idx ON shop_add_added (個別資料_id);

--
-- The origin tables
--

CREATE TABLE release_origin (
    体現形_id integer PRIMARY KEY REFERENCES 体現形 (id) ON DELETE RESTRICT,
    source origin_source NOT NULL,
    originated_at timestamptz NOT NULL,
    created_by text NOT NULL DEFAULT coalesce(nullif(current_setting('role'), 'none'), session_user),
    created_via text NOT NULL DEFAULT current_setting('application_name'),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT release_origin_source_check CHECK (source NOT IN ('checkout', 'reconciliation'))
);

COMMENT ON TABLE release_origin IS
'What created a 体現形, and when: one row per 体現形 created since origins began, with its source
record in a side table (release_origin_airtable, _harvest, _search, _shop_add). record_purchase
never creates a 体現形, so checkout and reconciliation are refused. Written once by the creating
transaction; check_origin fills manual for a 体現形 inserted with none (spec catalog/provenance;
design D22)
FD: 体現形_id -> source, originated_at, created_by, created_via';

COMMENT ON COLUMN release_origin.originated_at IS
'When the source created the row: the creating transaction''s now(), its created_at; a backfilled
row copies the 体現形''s created_at (design D22)';
COMMENT ON COLUMN release_origin.created_by IS
'The role the writing statement ran as: the role setting (authenticated under PostgREST,
discovery_worker for the worker), else the session user (postgres for Studio and scripts);
migration for a backfilled row. Captured, never typed, so it has no not-blank CHECK, on purpose,
like created_via (design D22)';
COMMENT ON COLUMN release_origin.created_via IS
'The connection''s application_name, a client-set label that tells Studio from a script running
as the same role; migration for a backfilled row. It may be empty: clients default
application_name to the empty string, so it has no not-blank CHECK, on purpose (design D22)';

CREATE TABLE item_origin (
    個別資料_id integer PRIMARY KEY REFERENCES 個別資料 (id) ON DELETE RESTRICT,
    source origin_source NOT NULL,
    originated_at timestamptz NOT NULL,
    created_by text NOT NULL DEFAULT coalesce(nullif(current_setting('role'), 'none'), session_user),
    created_via text NOT NULL DEFAULT current_setting('application_name'),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE item_origin IS
'What created a 個別資料, and when: one row per copy created since origins began. Its source
record: item_origin_airtable or item_origin_shop_add; a discovery copy shares its 体現形''s run
and record; a checkout or reconciliation copy''s is its purchase_item row. Written once by the
creating transaction; check_origin fills manual for a copy inserted with none (spec
catalog/provenance; design D22)
FD: 個別資料_id -> source, originated_at, created_by, created_via';

COMMENT ON COLUMN item_origin.originated_at IS
'When the source created the row: the creating transaction''s now(), its created_at; a backfilled
row copies the 個別資料''s created_at (design D22)';
COMMENT ON COLUMN item_origin.created_by IS
'The role the writing statement ran as: the role setting (authenticated under PostgREST,
discovery_worker for the worker), else the session user (postgres for Studio and scripts);
migration for a backfilled row. Captured, never typed, so it has no not-blank CHECK, on purpose,
like created_via (design D22)';
COMMENT ON COLUMN item_origin.created_via IS
'The connection''s application_name, a client-set label that tells Studio from a script running
as the same role; migration for a backfilled row. It may be empty: clients default
application_name to the empty string, so it has no not-blank CHECK, on purpose (design D22)';

CREATE TABLE release_origin_airtable (
    体現形_id integer NOT NULL REFERENCES release_origin (体現形_id) ON DELETE RESTRICT,
    source_table text NOT NULL,
    airtable_record text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (体現形_id, source_table, airtable_record),
    CONSTRAINT release_origin_airtable_source_table_check CHECK (btrim(source_table) <> ''),
    CONSTRAINT release_origin_airtable_airtable_record_check
    CHECK (airtable_record ~ '^rec[A-Za-z0-9]{14}$')
);

COMMENT ON TABLE release_origin_airtable IS
'The Airtable record an airtable_load 体現形 was loaded from: its table (紙単行本, 書籍, 同人誌,
…) and record id. Several only for twin records loaded into one 体現形 before origins began
(spec catalog/provenance; design D22)';

CREATE TABLE item_origin_airtable (
    個別資料_id integer NOT NULL REFERENCES item_origin (個別資料_id) ON DELETE RESTRICT,
    source_table text NOT NULL,
    airtable_record text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (個別資料_id, source_table, airtable_record),
    CONSTRAINT item_origin_airtable_source_table_check CHECK (btrim(source_table) <> ''),
    CONSTRAINT item_origin_airtable_airtable_record_check
    CHECK (airtable_record ~ '^rec[A-Za-z0-9]{14}$')
);

COMMENT ON TABLE item_origin_airtable IS
'The Airtable record an airtable_load 個別資料 was loaded from: its table and record id. Several
only for twin records loaded into one copy before origins began (spec catalog/provenance;
design D22)';

CREATE TABLE release_origin_harvest (
    体現形_id integer PRIMARY KEY REFERENCES release_origin (体現形_id) ON DELETE RESTRICT,
    ndl_run_id integer NOT NULL REFERENCES ndl_run (id) ON DELETE RESTRICT,
    record_identifier text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT release_origin_harvest_record_identifier_check CHECK (btrim(record_identifier) <> '')
);

CREATE INDEX release_origin_harvest_ndl_run_id_idx ON release_origin_harvest (ndl_run_id);

COMMENT ON TABLE release_origin_harvest IS
'The JPRO harvest lane of a discovery 体現形: the run, and the OAI header identifier of the record
when the reply gave one (such as oai:ndlsearch.ndl.go.jp:R100000137-I9784049525755). A
backfilled discovery 体現形 has no lane row: it was never kept (spec catalog/provenance; design
D22, pre-flight G2)
FD: 体現形_id -> ndl_run_id, record_identifier';

CREATE TABLE release_origin_search (
    体現形_id integer PRIMARY KEY REFERENCES release_origin (体現形_id) ON DELETE RESTRICT,
    ndl_run_id integer NOT NULL REFERENCES ndl_run (id) ON DELETE RESTRICT,
    discovery_source_id integer NOT NULL REFERENCES discovery_source (id) ON DELETE RESTRICT,
    record_identifier text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT release_origin_search_record_identifier_check CHECK (btrim(record_identifier) <> '')
);

CREATE INDEX release_origin_search_ndl_run_id_idx ON release_origin_search (ndl_run_id);
CREATE INDEX release_origin_search_discovery_source_id_idx ON release_origin_search (discovery_source_id);

COMMENT ON TABLE release_origin_search IS
'The monthly NDL search lane of a discovery 体現形: the run, the ndl_search source searched, and
the OpenSearch item''s guid when the reply gave one (such as
https://ndlsearch.ndl.go.jp/books/R100000002-I034383003) (spec catalog/provenance; design D22,
pre-flight G2)
FD: 体現形_id -> ndl_run_id, discovery_source_id, record_identifier';

CREATE TABLE release_origin_shop_add (
    体現形_id integer PRIMARY KEY REFERENCES release_origin (体現形_id) ON DELETE RESTRICT,
    shop_add_id integer NOT NULL REFERENCES shop_add_added (shop_add_id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT release_origin_shop_add_shop_add_id_key UNIQUE (shop_add_id)
);

COMMENT ON TABLE release_origin_shop_add IS
'The add whose settlement created a shop_add 体現形; an add creates at most one, and only an added
add creates one (spec catalog/provenance; design D22)
FD: 体現形_id -> shop_add_id';

CREATE TABLE item_origin_shop_add (
    個別資料_id integer PRIMARY KEY REFERENCES item_origin (個別資料_id) ON DELETE RESTRICT,
    shop_add_id integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT item_origin_shop_add_shop_add_id_key UNIQUE (shop_add_id),
    CONSTRAINT item_origin_shop_add_shop_add_added_fkey FOREIGN KEY (shop_add_id, 個別資料_id)
    REFERENCES shop_add_added (shop_add_id, 個別資料_id) ON DELETE RESTRICT
);

CREATE INDEX item_origin_shop_add_shop_add_id_個別資料_id_idx
ON item_origin_shop_add (shop_add_id, 個別資料_id);

COMMENT ON TABLE item_origin_shop_add IS
'The add whose settlement created a shop_add 個別資料. Stored, not read off shop_add_added, which
also holds adds that matched an existing copy; the FK says the add was added onto this copy
(spec catalog/provenance; design D22, pre-flight C10)
FD: 個別資料_id -> shop_add_id';

CREATE TRIGGER set_release_origin_modified_at BEFORE UPDATE ON release_origin
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_item_origin_modified_at BEFORE UPDATE ON item_origin
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_release_origin_airtable_modified_at BEFORE UPDATE ON release_origin_airtable
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_item_origin_airtable_modified_at BEFORE UPDATE ON item_origin_airtable
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_release_origin_harvest_modified_at BEFORE UPDATE ON release_origin_harvest
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_release_origin_search_modified_at BEFORE UPDATE ON release_origin_search
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_release_origin_shop_add_modified_at BEFORE UPDATE ON release_origin_shop_add
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_item_origin_shop_add_modified_at BEFORE UPDATE ON item_origin_shop_add
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- check_origin: one origin per row, enforced at commit
--

CREATE FUNCTION check_origin()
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
BEGIN
    -- The rows to check: an inserted 体現形 or 個別資料, an origin's row, or
    -- a side row's parent; for a side row deleted, the parent it had, and
    -- for one moved to another parent, both (issue #302).
    v_is_item := TG_TABLE_NAME IN ('個別資料', 'item_origin', 'item_origin_airtable', 'item_origin_shop_add');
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
            SELECT t.created_at INTO v_created FROM 体現形 AS t WHERE t.id = v_key;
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
            END IF;
            CONTINUE;
        END IF;

        SELECT c.created_at, c.体現形_id INTO v_created, v_parent FROM 個別資料 AS c WHERE c.id = v_key;
        CONTINUE WHEN NOT FOUND;
        SELECT o.source INTO v_source FROM item_origin AS o WHERE o.個別資料_id = v_key;
        IF NOT FOUND THEN
            INSERT INTO item_origin (個別資料_id, source, originated_at)
            VALUES (v_key, 'manual', v_created);
            CONTINUE;
        END IF;

        SELECT count(*) INTO v_airtable FROM item_origin_airtable AS a WHERE a.個別資料_id = v_key;
        SELECT count(*) INTO v_shop_add FROM item_origin_shop_add AS s WHERE s.個別資料_id = v_key;

        IF v_source = 'airtable_load' AND v_airtable = 0 THEN
            RAISE EXCEPTION '個別資料 %: an airtable_load origin needs an item_origin_airtable row', v_key
                USING ERRCODE = '23514';
        ELSIF v_source = 'shop_add' AND v_shop_add <> 1 THEN
            RAISE EXCEPTION '個別資料 %: a shop_add origin needs its item_origin_shop_add row', v_key
                USING ERRCODE = '23514';
        ELSIF v_source <> 'airtable_load' AND v_airtable > 0
            OR v_source <> 'shop_add' AND v_shop_add > 0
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
or reconciliation copy has its purchase_item row. Runs for an inserted 体現形 or 個別資料, an
inserted or updated origin, and a side row inserted, updated or deleted: a deleted side row''s
parent is checked, and a moved one''s old parent as well as its new one. Fails with 23514 naming
the row. A row deleted before commit is skipped. SECURITY DEFINER, so the writer''s grants do not
matter (spec catalog/provenance; design D22)';

REVOKE EXECUTE ON FUNCTION check_origin()
FROM public, anon, authenticated, discovery_worker, service_role;

CREATE CONSTRAINT TRIGGER origin_check AFTER INSERT ON 体現形
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_origin();
CREATE CONSTRAINT TRIGGER origin_check AFTER INSERT ON 個別資料
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_origin();
CREATE CONSTRAINT TRIGGER origin_check AFTER INSERT OR UPDATE ON release_origin
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_origin();
CREATE CONSTRAINT TRIGGER origin_check AFTER INSERT OR UPDATE ON item_origin
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_origin();
CREATE CONSTRAINT TRIGGER origin_check AFTER INSERT OR UPDATE OR DELETE ON release_origin_airtable
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_origin();
CREATE CONSTRAINT TRIGGER origin_check AFTER INSERT OR UPDATE OR DELETE ON item_origin_airtable
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_origin();
CREATE CONSTRAINT TRIGGER origin_check AFTER INSERT OR UPDATE OR DELETE ON release_origin_harvest
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_origin();
CREATE CONSTRAINT TRIGGER origin_check AFTER INSERT OR UPDATE OR DELETE ON release_origin_search
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_origin();
CREATE CONSTRAINT TRIGGER origin_check AFTER INSERT OR UPDATE OR DELETE ON release_origin_shop_add
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_origin();
CREATE CONSTRAINT TRIGGER origin_check AFTER INSERT OR UPDATE OR DELETE ON item_origin_shop_add
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_origin();

--
-- item_provenance: a copy's origin beside its 体現形's
--

CREATE VIEW item_provenance WITH (security_invoker = true) AS
SELECT
    c.id AS 個別資料_id,
    io.source AS item_source,
    io.originated_at AS item_originated_at,
    io.created_by AS item_created_by,
    p.購入_id,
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
    ) AS airtable_records
FROM 個別資料 AS c
LEFT JOIN item_origin AS io ON c.id = io.個別資料_id
LEFT JOIN purchase_item AS p
    ON c.id = p.個別資料_id AND io.source IN ('checkout', 'reconciliation')
LEFT JOIN item_origin_shop_add AS ios ON c.id = ios.個別資料_id
LEFT JOIN release_origin AS ro ON c.体現形_id = ro.体現形_id
LEFT JOIN release_origin_harvest AS h ON c.体現形_id = h.体現形_id
LEFT JOIN release_origin_search AS s ON c.体現形_id = s.体現形_id
LEFT JOIN release_origin_shop_add AS ros ON c.体現形_id = ros.体現形_id;

COMMENT ON VIEW item_provenance IS
'Each 個別資料 with its origin and its 体現形''s, and the source records they name: the 購入 of a
checkout or reconciliation copy''s purchase line, the add, the discovery run, NDL record and lane
(harvest or search, with the discovery_source searched), and the Airtable records of both levels
as source_table:record. NULL sources: a row created before origins that the backfill could not
attribute. Runs with the caller''s rights (spec catalog/provenance; design D22)';

--
-- Grants. Default privileges gave authenticated SELECT, INSERT, UPDATE and
-- DELETE: it keeps SELECT, INSERT on item_origin (record_purchase runs as the
-- caller), and DELETE where dismiss_discovered, which runs as the caller,
-- deletes. The worker inserts the origins create_volume writes, nothing else.
--

REVOKE ALL ON
release_origin, item_origin, release_origin_airtable, item_origin_airtable,
release_origin_harvest, release_origin_search, release_origin_shop_add, item_origin_shop_add,
item_provenance
FROM authenticated, discovery_worker;

GRANT SELECT ON
release_origin, item_origin, release_origin_airtable, item_origin_airtable,
release_origin_harvest, release_origin_search, release_origin_shop_add, item_origin_shop_add,
item_provenance
TO authenticated;
GRANT INSERT ON item_origin TO authenticated;
GRANT DELETE ON item_origin, release_origin, release_origin_harvest, release_origin_search
TO authenticated;
GRANT INSERT ON release_origin, item_origin, release_origin_harvest, release_origin_search
TO discovery_worker;

--
-- dismiss_discovered deletes the dismissed rows' origins first (every FK is
-- RESTRICT): the copy's item_origin with the copy, and the 体現形's lane row
-- and release_origin with the 体現形, inside the blocks that undo them.
--

CREATE OR REPLACE FUNCTION dismiss_discovered(p_copy_id integer)
RETURNS jsonb
LANGUAGE plpgsql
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

    -- 2. The copy, and its origin. Its own rows (physical_item_details,
    -- digital_item_details, purchase_item, an origin side row) are RESTRICT
    -- keys: a copy that has any was acted on after discovery, so it is refused
    -- with 55000, not left as a raw foreign_key_violation (23503). The HINT
    -- has_records tells the page this case from a copy that is simply no
    -- longer pending.
    BEGIN
        DELETE FROM item_origin WHERE 個別資料_id = p_copy_id;
        DELETE FROM 個別資料 WHERE id = p_copy_id;
    EXCEPTION
        WHEN foreign_key_violation THEN
            RAISE EXCEPTION 'copy has purchase or details records'
                USING ERRCODE = '55000', HINT = 'has_records';
    END;

    -- 3. The 体現形 and its origin, when no other copy holds it. Anything else
    -- that refers to it (a cover, a credit, a lookup attempt, an origin side
    -- row other than a lane) raises foreign_key_violation, and a 結合商標 mark
    -- of its シリーズ makes the series-link delete trigger raise SQLSTATE
    -- 23514: either undoes this block, series links and origin included.
    IF NOT EXISTS (SELECT 1 FROM 個別資料 AS c WHERE c.体現形_id = v_manifestation_id) THEN
        BEGIN
            DELETE FROM release_origin_harvest WHERE 体現形_id = v_manifestation_id;
            DELETE FROM release_origin_search WHERE 体現形_id = v_manifestation_id;
            DELETE FROM release_origin WHERE 体現形_id = v_manifestation_id;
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
'Dismisses a discovered copy: deletes the pending 個別資料 and its item_origin, then its 体現形,
with the 体現形''s lane row and release_origin, and the 体現形''s 巻 when nothing else refers to
them (RESTRICT keys decide) and the ledger has no source for them. Refuses a missing copy (P0002),
and with 55000 a copy that is not pending or is loaded, or that has purchase, details or origin
side rows (that refusal carries HINT has_records). Leaves seen_identifier alone, so the ISBN stays
seen. Runs as the caller; returns {"体現形": deleted, "巻": deleted} (spec platform/api-access,
catalog/provenance; design D5, D22)';

--
-- The backfill (design D22, in its order). Each step takes only rows no
-- earlier step took, and relies on writers that insert related rows in one
-- transaction, whose created_at and first_seen_at all equal that
-- transaction's now(). A source and its side rows go in one statement, so
-- check_origin passes whether this file runs in one transaction (migrate.py)
-- or statement by statement (db:test). Rows no step matches get no origin.
--

-- 1. shop_add: a 体現形 holding the copy of a shop_add_added row with the
-- 体現形's created_at, and a copy whose shop_add_added row has its created_at.
WITH m AS (
    SELECT DISTINCT ON (t.id)
        t.id,
        t.created_at,
        d.shop_add_id
    FROM 体現形 AS t
    INNER JOIN 個別資料 AS c ON t.id = c.体現形_id
    INNER JOIN shop_add_added AS d ON c.id = d.個別資料_id AND t.created_at = d.created_at
    ORDER BY t.id, d.shop_add_id
),

o AS (
    INSERT INTO release_origin (体現形_id, source, originated_at, created_by, created_via)
    SELECT
        m.id,
        'shop_add',
        m.created_at,
        'migration',
        'migration'
    FROM m
    RETURNING 体現形_id
)

INSERT INTO release_origin_shop_add (体現形_id, shop_add_id)
SELECT
    o.体現形_id,
    m.shop_add_id
FROM o INNER JOIN m ON o.体現形_id = m.id;

WITH m AS (
    SELECT DISTINCT ON (c.id)
        c.id,
        c.created_at,
        d.shop_add_id
    FROM 個別資料 AS c
    INNER JOIN shop_add_added AS d ON c.id = d.個別資料_id AND c.created_at = d.created_at
    ORDER BY c.id, d.shop_add_id
),

o AS (
    INSERT INTO item_origin (個別資料_id, source, originated_at, created_by, created_via)
    SELECT
        m.id,
        'shop_add',
        m.created_at,
        'migration',
        'migration'
    FROM m
    RETURNING 個別資料_id
)

INSERT INTO item_origin_shop_add (個別資料_id, shop_add_id)
SELECT
    o.個別資料_id,
    m.shop_add_id
FROM o INNER JOIN m ON o.個別資料_id = m.id;

-- 2. checkout (copies only): a copy whose purchase_item has its created_at.
INSERT INTO item_origin (個別資料_id, source, originated_at, created_by, created_via)
SELECT
    c.id,
    'checkout',
    c.created_at,
    'migration',
    'migration'
FROM 個別資料 AS c
INNER JOIN purchase_item AS p ON c.id = p.個別資料_id AND c.created_at = p.created_at
WHERE NOT EXISTS (
    SELECT 1 FROM item_origin AS o
    WHERE o.個別資料_id = c.id
);

-- 3. discovery: a 体現形 whose ISBN ndl_search first saw at its created_at,
-- and a copy of such a 体現形 with the same created_at. No lane row.
INSERT INTO release_origin (体現形_id, source, originated_at, created_by, created_via)
SELECT
    t.id,
    'discovery',
    t.created_at,
    'migration',
    'migration'
FROM 体現形 AS t
INNER JOIN seen_identifier AS s
    ON
        t.isbn = s.identifier
        AND s.source_kind = 'ndl_search'
        AND t.created_at = s.first_seen_at
WHERE NOT EXISTS (
    SELECT 1 FROM release_origin AS o
    WHERE o.体現形_id = t.id
);

INSERT INTO item_origin (個別資料_id, source, originated_at, created_by, created_via)
SELECT
    c.id,
    'discovery',
    c.created_at,
    'migration',
    'migration'
FROM 個別資料 AS c
INNER JOIN 体現形 AS t ON c.体現形_id = t.id AND c.created_at = t.created_at
INNER JOIN release_origin AS ro ON t.id = ro.体現形_id AND ro.source = 'discovery'
WHERE NOT EXISTS (
    SELECT 1 FROM item_origin AS o
    WHERE o.個別資料_id = c.id
);

-- 4. airtable_load: a row the loaders' ledger names, with a side row for each
-- record that names it.
WITH m AS (
    SELECT DISTINCT
        t.id,
        t.created_at,
        l.source_table,
        l.source_record
    FROM 体現形 AS t
    INNER JOIN ingest.load_source AS l
        ON l.target_table = '体現形' AND l.target_key = jsonb_build_object('id', t.id)
    WHERE NOT EXISTS (
        SELECT 1 FROM release_origin AS o
        WHERE o.体現形_id = t.id
    )
),

o AS (
    INSERT INTO release_origin (体現形_id, source, originated_at, created_by, created_via)
    SELECT DISTINCT
        m.id,
        'airtable_load'::origin_source,
        m.created_at,
        'migration',
        'migration'
    FROM m
    RETURNING 体現形_id
)

INSERT INTO release_origin_airtable (体現形_id, source_table, airtable_record)
SELECT
    o.体現形_id,
    m.source_table,
    m.source_record
FROM o INNER JOIN m ON o.体現形_id = m.id;

WITH m AS (
    SELECT DISTINCT
        c.id,
        c.created_at,
        l.source_table,
        l.source_record
    FROM 個別資料 AS c
    INNER JOIN ingest.load_source AS l
        ON l.target_table = '個別資料' AND l.target_key = jsonb_build_object('id', c.id)
    WHERE NOT EXISTS (
        SELECT 1 FROM item_origin AS o
        WHERE o.個別資料_id = c.id
    )
),

o AS (
    INSERT INTO item_origin (個別資料_id, source, originated_at, created_by, created_via)
    SELECT DISTINCT
        m.id,
        'airtable_load'::origin_source,
        m.created_at,
        'migration',
        'migration'
    FROM m
    RETURNING 個別資料_id
)

INSERT INTO item_origin_airtable (個別資料_id, source_table, airtable_record)
SELECT
    o.個別資料_id,
    m.source_table,
    m.source_record
FROM o INNER JOIN m ON o.個別資料_id = m.id;
