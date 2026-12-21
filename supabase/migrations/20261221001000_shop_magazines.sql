-- shop-magazines (#297): magazines in the shop. Each magazine's 雑誌コード
-- (D2), the check digit on every 書籍JANコード (D3), the reading of a 491 code
-- (D4), lookup by 491 code (D5), issues created when the owner acts (D6), the
-- shop_issue origin's rule (D7), record_purchase's jan lines (D8) and the
-- snapshot views (D9). Specs catalog/magazines, catalog/purchases and
-- catalog/provenance. The origin_source value is
-- 20261221000900_shop_issue_origin.sql's.

--
-- 著作_雑誌コード: a magazine's 雑誌コード (D2)
--

CREATE TABLE 著作_雑誌コード (
    著作_id integer PRIMARY KEY REFERENCES magazine_details (著作_id) ON DELETE RESTRICT,
    雑誌コード text NOT NULL UNIQUE CHECK (雑誌コード ~ '^[0-9]{5}$'),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE 著作_雑誌コード IS
'A magazine''s 雑誌コード: the 本誌''s 5-digit code, as its issues print it in their 491 code
(雑誌コード 手引き 2025 pp. 1, 2). A magazine without one has no row (ADR-006 §3); the key goes
to magazine_details, so only a magazine has one (ADR-001 §14). A code belongs to one magazine. A
増刊 prints the code plus 1 and has no row of its own (spec catalog/magazines; shop-magazines
design D2)';

CREATE TRIGGER set_著作_雑誌コード_modified_at BEFORE UPDATE ON 著作_雑誌コード
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

-- Default privileges gave the API roles every privilege on the new table:
-- the owner reads and writes it; the loaders run as postgres.
REVOKE ALL ON 著作_雑誌コード FROM anon, authenticated, discovery_worker;
GRANT SELECT, INSERT, UPDATE, DELETE ON 著作_雑誌コード TO authenticated;

--
-- The check on 書籍JANコード (D3): a valid EAN-13 check digit, after a guard
--

CREATE FUNCTION check_jan_codes()
RETURNS void
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_ids text;
BEGIN
    SELECT string_agg(t.id::text, ', ' ORDER BY t.id) INTO v_ids
    FROM 体現形 AS t
    WHERE t."書籍JANコード" IS NOT NULL AND NOT isbn13_is_valid(t."書籍JANコード");
    IF v_ids IS NOT NULL THEN
        RAISE EXCEPTION '書籍JANコード with a bad check digit: fix these 体現形 (Studio), then migrate again'
            USING ERRCODE = '55000', DETAIL = '体現形_id: ' || v_ids;
    END IF;
END;
$$;

COMMENT ON FUNCTION check_jan_codes() IS
'The guard before 体現形_書籍JANコード_check gains the check digit: raises 55000, DETAIL
体現形_id: <ids>, when any 書籍JANコード fails isbn13_is_valid (the EAN-13 check, モジュラス10
ウエイト3, 雑誌コード 手引き 2025 p. 10), so the migration stops naming the rows to fix rather
than failing on the first. The prefix needs no guard: the old CHECK held it. Kept for a re-check
by hand; no API role runs it (shop-magazines design D3)';

REVOKE EXECUTE ON FUNCTION check_jan_codes() FROM PUBLIC, anon, authenticated, service_role, discovery_worker;

SELECT check_jan_codes();

ALTER TABLE 体現形
DROP CONSTRAINT "体現形_書籍JANコード_check",
ADD CONSTRAINT "体現形_書籍JANコード_check" CHECK (
    isbn13_is_valid("書籍JANコード") AND "書籍JANコード" ~ '^(192|491)[0-9]{10}$'
);

COMMENT ON COLUMN 体現形."書籍JANコード" IS
'The second barcode: a book''s 192 price and classification code (ADR-001 §12), or a magazine
issue''s 491 code (定期刊行物JANコード, ADR-001 §14), 13 digits with a valid EAN-13 check digit.
Not unique: a pre-2026 491 code repeats every ten years (spec catalog/magazines; shop-magazines
design D3)';

-- The lookup every magazine scan runs (magazine_code_lookup).
CREATE INDEX "体現形_書籍JANコード_idx" ON 体現形 ("書籍JANコード");

--
-- Reading a 491 code (D4)
--

CREATE TYPE magazine_code_reading AS (
    雑誌コード text,
    増刊 boolean,
    月号 integer,
    year integer,
    year_inferred boolean
);

COMMENT ON TYPE magazine_code_reading IS
'A 491 code read as its fields (雑誌コード 手引き 2025 pp. 1, 2, 4–5, 10): the printed 雑誌コード;
増刊 when its last digit is even (a 増刊 of the 本誌 one less); 月号 1–12, or NULL outside the
月刊誌 range (first digit 0 or 1), outside 01–12, or with no year; year, or NULL when unreadable;
year_inferred when the code is pre-2026 (digit 4 is 0), so only the year''s ones digit is printed
(spec catalog/magazines; shop-magazines design D4)';

CREATE FUNCTION read_magazine_code(code text, near date DEFAULT NULL)
RETURNS magazine_code_reading
LANGUAGE plpgsql
IMMUTABLE
SET search_path = public, pg_temp
AS $$
DECLARE
    v_y1 integer;
    v_y2 integer;
    v_year integer;
    v_month integer;
    v_latest integer;
    v_near integer;
    v_below integer;
BEGIN
    -- 491 Y1 Z1–Z5 V1V2 Y2 C: a valid EAN-13 starting 491, else no reading.
    IF code IS NULL OR code !~ '^491[0-9]{10}$' OR NOT isbn13_is_valid(code) THEN
        RETURN NULL;
    END IF;
    v_y1 := substr(code, 4, 1)::integer;
    v_y2 := substr(code, 12, 1)::integer;
    IF v_y1 >= 2 THEN
        -- From 2026: the year's tens and ones digits.
        v_year := 2000 + 10 * v_y1 + v_y2;
        IF v_year < 2026 THEN
            v_year := NULL;
        END IF;
    ELSIF v_y1 = 0 THEN
        -- Before 2026: the ones digit only. The latest such year no later
        -- than 2025, or, given a date, the one nearest its year (ties: the
        -- later).
        v_latest := 2020 + v_y2 - CASE WHEN v_y2 > 5 THEN 10 ELSE 0 END;
        v_near := extract(YEAR FROM near)::integer;
        IF v_near IS NULL OR v_near >= v_latest THEN
            v_year := v_latest;
        ELSE
            v_below := v_near - (v_near - v_y2) % 10;
            v_year := CASE WHEN v_near - v_below < v_below + 10 - v_near THEN v_below ELSE v_below + 10 END;
        END IF;
    END IF;
    IF v_year IS NOT NULL AND substr(code, 5, 1) IN ('0', '1') AND substr(code, 10, 2)::integer BETWEEN 1 AND 12 THEN
        v_month := substr(code, 10, 2)::integer;
    END IF;
    RETURN row(
        substr(code, 5, 5),
        substr(code, 9, 1)::integer % 2 = 0,
        v_month,
        v_year,
        v_y1 = 0
    )::magazine_code_reading;
END;
$$;

COMMENT ON FUNCTION read_magazine_code(text, date) IS
'Reads a 491 code as magazine_code_reading, or NULL when it is not 13 digits starting 491 with a
valid check digit. From 2026 the year is 20 and digits 4 and 12, and must be 2026 or later (else
year and 月号 are NULL; digit 4 = 1 likewise). Before 2026 (digit 4 is 0) it is the year ending in
digit 12, no later than 2025, nearest near''s year (ties: the later), or with no near the latest
such year, and year_inferred is true. The 月号 is the year of the 月号, not of the sale. The same
rule as isbn.js readMagazineCode and scripts/load/magazine_codes.py read, over
tests/magazine_code_cases.json (spec catalog/magazines; shop-magazines design D4)';

CREATE FUNCTION magazine_issue(体現形)
RETURNS magazine_code_reading
LANGUAGE sql
IMMUTABLE
SET search_path = public, pg_temp
AS $$ SELECT read_magazine_code($1."書籍JANコード", coalesce($1.publication_date, $1.release_date)) $$;

COMMENT ON FUNCTION magazine_issue(体現形) IS
'The reading of a 体現形''s stored 491 code, its decade taken from the issue''s own publication or
sale date; NULL for no code or a 192 one. A computed field under PostgREST, and what ad-hoc
queries for missing issues use (ADR-006 §6; spec catalog/magazines; shop-magazines design D4)';

REVOKE EXECUTE ON FUNCTION read_magazine_code(text, date) FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION read_magazine_code(text, date) TO authenticated;
REVOKE EXECUTE ON FUNCTION magazine_issue(体現形) FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION magazine_issue(体現形) TO authenticated;

--
-- numbered_by_date (D6)
--

CREATE FUNCTION numbered_by_date(magazine_details)
RETURNS boolean
LANGUAGE sql
STABLE
SET search_path = public, pg_temp
AS $$
    SELECT
        EXISTS (
            SELECT 1
            FROM 巻 AS k
            INNER JOIN 表現形 AS e ON k.表現形_id = e.id
            WHERE
                e.著作_id = $1.著作_id
                AND e.language = 'ja'
                AND k.edition_type = '雑誌'
                AND k.巻次 ~ '^[0-9]{4}年([1-9]|1[0-2])月号$'
        )
        AND NOT EXISTS (
            SELECT 1
            FROM 巻 AS k
            INNER JOIN 表現形 AS e ON k.表現形_id = e.id
            WHERE
                e.著作_id = $1.著作_id
                AND e.language = 'ja'
                AND k.edition_type = '雑誌'
                AND k.巻次 ~ '^第?[0-9]+号$'
        )
$$;

COMMENT ON FUNCTION numbered_by_date(magazine_details) IS
'True when the magazine''s issues are numbered by 年月次: its Japanese 表現形 has at least one 巻 of
edition_type 雑誌 whose 巻次 is in the fixed form (2027年1月号) and none whose 巻次 is a number
alone (613号, 第613号). False with no catalogued issue. Derived from the 巻次, so it cannot
disagree with them (ADR-006 §6; spec catalog/magazines; shop-magazines design D6)';

REVOKE EXECUTE ON FUNCTION numbered_by_date(magazine_details) FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION numbered_by_date(magazine_details) TO authenticated;

--
-- magazine_code_lookup: lookup by 491 code, a sibling of isbn_lookup (D5)
--

CREATE FUNCTION magazine_code_lookup(code text)
RETURNS TABLE (
    体現形_id integer,
    "書籍JANコード" text,
    巻_id integer,
    巻次 text,
    版表示 text,
    edition_type edition_type,
    表現形_id integer,
    language language,
    著作_id integer,
    著作の優先タイトル text,
    シリーズ text,
    シリーズ内番号 text,
    出版社 text,
    出版者 text,
    キャリア種別 キャリア種別,
    成年コミック boolean,
    個別資料_id integer[],
    item_statuses item_status[],
    catalogued boolean,
    雑誌コード text,
    月号 integer,
    year integer,
    year_inferred boolean,
    creatable boolean
)
LANGUAGE plpgsql
STABLE
SET search_path = public, pg_temp
AS $$
#variable_conflict use_column
DECLARE
    v_reading magazine_code_reading;
    v_work integer;
    v_designation text;
    v_this_year boolean;
BEGIN
    IF magazine_code_lookup.code IS NULL THEN
        RETURN;
    END IF;
    IF magazine_code_lookup.code LIKE '192%' THEN
        RAISE EXCEPTION 'price barcode, not a magazine code: %', magazine_code_lookup.code
            USING
                ERRCODE = '22023',
                DETAIL = 'price_barcode',
                HINT = '上段のバーコードをスキャンしてください';
    END IF;
    v_reading := read_magazine_code(magazine_code_lookup.code);
    IF v_reading.雑誌コード IS NULL THEN
        RAISE EXCEPTION 'not a valid magazine code: %', magazine_code_lookup.code
            USING ERRCODE = '22023', DETAIL = 'invalid_code';
    END IF;
    SELECT m.著作_id INTO v_work FROM 著作_雑誌コード AS m WHERE m.雑誌コード = v_reading.雑誌コード;

    -- 1. Every 体現形 that holds the code, read in its own decade.
    RETURN QUERY
    SELECT
        s.体現形_id,
        t."書籍JANコード",
        s.巻_id,
        s.巻次::text,
        s.版表示,
        s.edition_type,
        s.表現形_id,
        s.language,
        s.著作_id,
        s.著作の優先タイトル,
        s.シリーズ,
        s.シリーズ内番号,
        s.出版社,
        s.出版者,
        s.キャリア種別,
        s.成年コミック,
        coalesce(array_agg(c.id ORDER BY c.id) FILTER (WHERE c.id IS NOT NULL), '{}'),
        coalesce(array_agg(c.status ORDER BY c.id) FILTER (WHERE c.id IS NOT NULL), '{}'),
        true,
        v_reading.雑誌コード,
        (magazine_issue(t)).月号,
        (magazine_issue(t)).year,
        (magazine_issue(t)).year_inferred,
        false
    FROM 体現形 AS t
    INNER JOIN 体現形_一覧 AS s ON t.id = s.体現形_id
    LEFT JOIN 個別資料 AS c ON t.id = c.体現形_id
    WHERE t."書籍JANコード" = magazine_code_lookup.code
    GROUP BY
        t.id, s.体現形_id, s.巻_id, s.巻次, s.版表示, s.edition_type, s.表現形_id, s.language,
        s.著作_id, s.著作の優先タイトル, s.シリーズ, s.シリーズ内番号, s.出版社, s.出版者, s.キャリア種別,
        s.成年コミック
    ORDER BY s.体現形_id;

    IF v_work IS NULL OR v_reading.月号 IS NULL OR v_reading.year IS NULL THEN
        RETURN;
    END IF;
    SELECT exists(
        SELECT 1 FROM 体現形 AS t
        WHERE t."書籍JANコード" = magazine_code_lookup.code AND (magazine_issue(t)).year = v_reading.year
    ) INTO v_this_year;

    -- 2. The issue catalogued without its code, found by its 巻次.
    v_designation := format('%s年%s月号', v_reading.year, v_reading.月号);
    RETURN QUERY
    SELECT
        s.体現形_id,
        NULL::text,
        s.巻_id,
        s.巻次::text,
        s.版表示,
        s.edition_type,
        s.表現形_id,
        s.language,
        s.著作_id,
        s.著作の優先タイトル,
        s.シリーズ,
        s.シリーズ内番号,
        s.出版社,
        s.出版者,
        s.キャリア種別,
        s.成年コミック,
        coalesce(array_agg(c.id ORDER BY c.id) FILTER (WHERE c.id IS NOT NULL), '{}'),
        coalesce(array_agg(c.status ORDER BY c.id) FILTER (WHERE c.id IS NOT NULL), '{}'),
        true,
        v_reading.雑誌コード,
        v_reading.月号,
        v_reading.year,
        v_reading.year_inferred,
        false
    FROM 体現形 AS t
    INNER JOIN 体現形_一覧 AS s ON t.id = s.体現形_id
    LEFT JOIN 個別資料 AS c ON t.id = c.体現形_id
    WHERE
        s.著作_id = v_work
        AND s.language = 'ja'
        AND s.edition_type = '雑誌'
        AND s.巻次 = v_designation
        AND s.キャリア種別 = '冊子'
        AND t."書籍JANコード" IS NULL
    GROUP BY
        t.id, s.体現形_id, s.巻_id, s.巻次, s.版表示, s.edition_type, s.表現形_id, s.language,
        s.著作_id, s.著作の優先タイトル, s.シリーズ, s.シリーズ内番号, s.出版社, s.出版者, s.キャリア種別,
        s.成年コミック
    ORDER BY s.体現形_id;
    IF FOUND OR v_this_year THEN
        RETURN;
    END IF;

    -- 3. The uncatalogued reading: the magazine, the 月号 and the year.
    RETURN QUERY
    SELECT
        NULL::integer,
        NULL::text,
        NULL::integer,
        NULL::text,
        NULL::text,
        NULL::edition_type,
        NULL::integer,
        NULL::language,
        w.id,
        w.title,
        NULL::text,
        NULL::text,
        NULL::text,
        NULL::text,
        NULL::キャリア種別,
        NULL::boolean,
        '{}'::integer[],
        '{}'::item_status[],
        false,
        v_reading.雑誌コード,
        v_reading.月号,
        v_reading.year,
        v_reading.year_inferred,
        numbered_by_date(m)
    FROM magazine_details AS m
    INNER JOIN 著作 AS w ON m.著作_id = w.id
    WHERE m.著作_id = v_work;
END;
$$;

COMMENT ON FUNCTION magazine_code_lookup(text) IS
'Looks up a magazine issue by its 491 code: isbn_lookup''s columns (書籍JANコード for
normalized_isbn) plus catalogued, the reading (雑誌コード, 月号, year, year_inferred) and creatable.
Rows, in order: (1) each 体現形 holding the code, read in its own decade (magazine_issue), so two
issues ten years apart both appear; (2) when the code reads a 月号 and a year of a magazine whose
本誌 code it is (著作_雑誌コード), that magazine''s Japanese 雑誌 巻 whose 巻次 is the fixed form
(2027年1月号) and its 冊子 体現形 holding no code, catalogued; (3) otherwise, when no row above is
of the year read, one uncatalogued row: the magazine''s 著作_id and title, the reading, and
creatable = numbered_by_date. Else nothing (an unknown 雑誌コード, a 増刊, no 月号). A 192 code is
22023 DETAIL price_barcode; any other code that is not a valid 491 code is 22023 DETAIL
invalid_code; NULL returns no rows. A sibling of isbn_lookup, whose return type cannot grow
without breaking a cached shop (spec catalog/magazines; shop-magazines design D5)';

REVOKE EXECUTE ON FUNCTION magazine_code_lookup(text) FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION magazine_code_lookup(text) TO authenticated;

--
-- ensure_magazine_issue: an issue's 巻 and 体現形, found or created (D6)
--

-- SECURITY DEFINER, as apply_add is: it writes the 体現形's release_origin,
-- which authenticated may not insert (20261219000100_origins.sql), so an
-- origin is only ever written by a function that checks its source.
CREATE FUNCTION ensure_magazine_issue(code text)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_reading magazine_code_reading;
    v_magazine magazine_details;
    v_expression integer;
    v_designation text;
    v_volume integer;
    v_release integer;
    v_stored text;
    v_publisher integer;
    v_statement text;
BEGIN
    IF ensure_magazine_issue.code LIKE '192%' THEN
        RAISE EXCEPTION 'price barcode, not a magazine code: %', ensure_magazine_issue.code
            USING ERRCODE = '22023', DETAIL = 'price_barcode';
    END IF;
    v_reading := read_magazine_code(ensure_magazine_issue.code);
    IF v_reading.雑誌コード IS NULL THEN
        RAISE EXCEPTION 'not a valid magazine code: %', ensure_magazine_issue.code
            USING ERRCODE = '22023', DETAIL = 'invalid_code';
    END IF;

    -- 1. A magazine's 本誌 code, a 月号 and a year; 2. numbered by 年月次.
    SELECT m.* INTO v_magazine
    FROM 著作_雑誌コード AS j
    INNER JOIN magazine_details AS m ON j.著作_id = m.著作_id
    WHERE j.雑誌コード = v_reading.雑誌コード;
    IF NOT FOUND THEN
        IF v_reading.増刊 AND EXISTS (
            SELECT 1 FROM 著作_雑誌コード AS j
            WHERE j.雑誌コード = lpad((v_reading.雑誌コード::integer - 1)::text, 5, '0')
        ) THEN
            RAISE EXCEPTION 'a 増刊 code: an uncatalogued 増刊 is not created: %', ensure_magazine_issue.code
                USING ERRCODE = '22023', DETAIL = '増刊';
        END IF;
        RAISE EXCEPTION 'no magazine has the 雑誌コード %', v_reading.雑誌コード
            USING ERRCODE = '22023', DETAIL = 'unknown_magazine';
    END IF;
    IF v_reading.月号 IS NULL OR v_reading.year IS NULL THEN
        RAISE EXCEPTION 'the code reads no 月号 or no year: %', ensure_magazine_issue.code
            USING ERRCODE = '22023', DETAIL = 'not_an_issue';
    END IF;
    IF NOT numbered_by_date(v_magazine) THEN
        RAISE EXCEPTION 'the magazine''s issues are not numbered by 年月次: %', ensure_magazine_issue.code
            USING ERRCODE = '22023', DETAIL = 'not_numbered_by_date';
    END IF;

    -- 3. The 巻次 and the magazine's Japanese 表現形 (as apply_add picks).
    v_designation := format('%s年%s月号', v_reading.year, v_reading.月号);
    SELECT e.id INTO v_expression
    FROM 表現形 AS e
    WHERE e.著作_id = v_magazine.著作_id AND e.language = 'ja'
    ORDER BY e.is_original DESC, e.id
    LIMIT 1;

    -- 4, 5. The 巻, found or created: two calls racing for one issue meet on
    -- the natural key without a 23505 (SERIALIZABLE turns the collision into
    -- 40001, which the app retries).
    INSERT INTO edition_run (表現形_id, edition_type) VALUES (v_expression, '雑誌')
    ON CONFLICT DO NOTHING;
    INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (v_expression, '雑誌', v_designation)
    ON CONFLICT DO NOTHING;
    SELECT k.id INTO v_volume
    FROM 巻 AS k
    WHERE k.表現形_id = v_expression AND k.edition_type = '雑誌' AND k.巻次 = v_designation;

    SELECT t.id, t."書籍JANコード" INTO v_release, v_stored
    FROM 体現形 AS t
    WHERE t.巻_id = v_volume AND t.キャリア種別 = '冊子'
    ORDER BY t.id
    LIMIT 1;
    IF FOUND THEN
        IF v_stored IS NULL THEN
            UPDATE 体現形 AS t SET "書籍JANコード" = ensure_magazine_issue.code WHERE t.id = v_release;
        ELSIF v_stored <> ensure_magazine_issue.code THEN
            RAISE EXCEPTION '体現形 % of % holds another code, %', v_release, v_designation, v_stored
                USING ERRCODE = '22023', DETAIL = 'code_mismatch';
        END IF;
        RETURN v_release;
    END IF;

    -- The 出版社 and 出版者 of the magazine's latest issue.
    SELECT t.出版社_id, t.出版者 INTO v_publisher, v_statement
    FROM 体現形 AS t
    INNER JOIN 巻 AS k ON t.巻_id = k.id
    INNER JOIN 表現形 AS e ON k.表現形_id = e.id
    WHERE e.著作_id = v_magazine.著作_id AND k.edition_type = '雑誌'
    ORDER BY coalesce(t.publication_date, t.release_date) DESC NULLS LAST, t.id DESC
    LIMIT 1;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'the magazine has no catalogued issue to take a 出版社 from: %', ensure_magazine_issue.code
            USING ERRCODE = '22023', DETAIL = 'not_numbered_by_date';
    END IF;

    INSERT INTO 体現形 (巻_id, キャリア種別, 版表示, "書籍JANコード", 出版社_id, 出版者)
    VALUES (v_volume, '冊子', '通常版', ensure_magazine_issue.code, v_publisher, v_statement)
    RETURNING id INTO v_release;
    INSERT INTO release_origin (体現形_id, source, originated_at) VALUES (v_release, 'shop_issue', now());
    RETURN v_release;
END;
$$;

ALTER FUNCTION ensure_magazine_issue(text) OWNER TO postgres;

COMMENT ON FUNCTION ensure_magazine_issue(text) IS
'The 体現形 id of the issue a 491 code names, found or created in the caller''s transaction:
used by want_magazine_issue and record_purchase''s jan lines. The code must read as an issue (a
月号 and a year) of a magazine whose 本誌 code it is, numbered by 年月次 (numbered_by_date); else
22023 with DETAIL invalid_code, price_barcode, unknown_magazine, 増刊, not_an_issue or
not_numbered_by_date. Its 巻 (edition_type 雑誌, 巻次 the fixed form 2027年1月号, under the
magazine''s Japanese 表現形, is_original first) is found or inserted with ON CONFLICT DO NOTHING.
The 巻''s lowest-id 冊子 体現形 is returned, given the code if it has none (22023 DETAIL
code_mismatch if it has another); with none, a 冊子 体現形 通常版 is created with the code and
the 出版社_id and 出版者 of the magazine''s latest issue, and origin shop_issue (ADR-001 §14; spec
catalog/magazines, "Acting on an uncatalogued issue creates it"; shop-magazines design D6, D7).
SECURITY DEFINER, as apply_add, since authenticated may not insert release_origin; the origin''s
created_by is still the caller''s role';

REVOKE EXECUTE ON FUNCTION ensure_magazine_issue(text) FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION ensure_magazine_issue(text) TO authenticated;

--
-- check_origin: the shop_issue rule (D7). Re-created whole from
-- 20261219000100_origins.sql; its triggers, which also fire on a side row's
-- DELETE (#302), are unchanged.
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
体現形, holds a 491 書籍JANコード (shop-magazines D7: the code is its source record). Runs for an
inserted 体現形 or 個別資料, an inserted or updated origin, and a side row inserted, updated or
deleted: a deleted side row''s parent is checked, and a moved one''s old parent as well as its new
one. Fails with 23514 naming the row. A row deleted before commit is skipped. SECURITY DEFINER, so
the writer''s grants do not matter (spec catalog/provenance; receipt-details design D22;
shop-magazines design D7)';
