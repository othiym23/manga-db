-- shop-magazines (#297): magazines in the shop. Each magazine's 雑誌コード
-- (D2), the check digit on every 書籍JANコード (D3), the reading of a 491 code
-- (D4), lookup by 491 code (D5), issues created when the owner acts (D6), the
-- shop_issue origin's rule (D7), record_purchase's jan lines (D8) and the
-- snapshot views (D9). Specs catalog/magazines, catalog/purchases and
-- catalog/provenance. The origin_source value is
-- 20261222000200_shop_issue_origin.sql's.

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

-- The discovery worker's monthly title search skips a 著作 with a
-- magazine_details row (D15), so the worker reads that table too.
GRANT SELECT ON magazine_details TO discovery_worker;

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
        -- Creatable exactly when ensure_magazine_issue would create it: no
        -- 冊子 体現形 of the issue's 巻 holds another code (code_mismatch),
        -- and some issue of the magazine has a 出版社 to copy (no_publisher).
        numbered_by_date(m)
        AND NOT EXISTS (
            SELECT 1
            FROM 体現形 AS t
            INNER JOIN 巻 AS k ON t.巻_id = k.id
            INNER JOIN 表現形 AS e ON k.表現形_id = e.id
            WHERE
                e.著作_id = v_work
                AND e.language = 'ja'
                AND k.edition_type = '雑誌'
                AND k.巻次 = v_designation
                AND t.キャリア種別 = '冊子'
                AND t."書籍JANコード" <> magazine_code_lookup.code
        )
        AND EXISTS (
            SELECT 1
            FROM 体現形 AS t
            INNER JOIN 巻 AS k ON t.巻_id = k.id
            INNER JOIN 表現形 AS e ON k.表現形_id = e.id
            WHERE e.著作_id = v_work AND k.edition_type = '雑誌'
        )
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
creatable, true exactly when ensure_magazine_issue would create the issue: numbered_by_date, no
冊子 体現形 of the issue''s 巻 holding another code, and a catalogued issue to take a 出版社 from.
Else nothing (an unknown 雑誌コード, a 増刊, no 月号). A 192 code is
22023 DETAIL price_barcode; any other code that is not a valid 491 code is 22023 DETAIL
invalid_code; NULL returns no rows. A sibling of isbn_lookup, whose return type cannot grow
without breaking a cached shop (spec catalog/magazines; shop-magazines design D5)';

REVOKE EXECUTE ON FUNCTION magazine_code_lookup(text) FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION magazine_code_lookup(text) TO authenticated;

--
-- ensure_magazine_issue: an issue's 巻 and 体現形, found or created (D6)
--

-- SECURITY DEFINER and granted to authenticated, as make_add_from_book
-- (20261221000800_kept_add_actions.sql) and set_add_status
-- (20261220000100_settle_kept_adds.sql) are: it writes the 体現形's
-- release_origin, which authenticated may not insert
-- (20261219000100_origins.sql), so an origin is only ever written by a
-- function that checks its source.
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
            USING ERRCODE = '22023', DETAIL = 'no_publisher';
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
22023 with DETAIL invalid_code, price_barcode, unknown_magazine, 増刊, not_an_issue,
not_numbered_by_date or (no issue of the magazine has a 体現形 to copy a 出版社 from)
no_publisher. Its 巻 (edition_type 雑誌, 巻次 the fixed form 2027年1月号, under the
magazine''s Japanese 表現形, is_original first) is found or inserted with ON CONFLICT DO NOTHING.
The 巻''s lowest-id 冊子 体現形 is returned, given the code if it has none (22023 DETAIL
code_mismatch if it has another); with none, a 冊子 体現形 通常版 is created with the code and
the 出版社_id and 出版者 of the magazine''s latest issue, and origin shop_issue (ADR-001 §14; spec
catalog/magazines, "Acting on an uncatalogued issue creates it"; shop-magazines design D6, D7).
SECURITY DEFINER, as make_add_from_book and set_add_status, since authenticated may not insert
release_origin; the origin''s
created_by is still the caller''s role';

REVOKE EXECUTE ON FUNCTION ensure_magazine_issue(text) FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION ensure_magazine_issue(text) TO authenticated;

--
-- want_magazine_issue: 「欲しい」 on an issue, by its code (D6)
--

-- SECURITY DEFINER as ensure_magazine_issue is: it writes the copy's
-- item_origin, which authenticated may not insert.
CREATE FUNCTION want_magazine_issue(code text)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_release integer;
    v_copy integer;
BEGIN
    v_release := ensure_magazine_issue(want_magazine_issue.code);

    -- A copy already tracked and not owned (apply_add's set): a replay, or
    -- an issue already listed. Idempotent on the issue, not on an op id.
    SELECT c.id INTO v_copy
    FROM 個別資料 AS c
    WHERE
        c.体現形_id = v_release
        AND c.status IN (
            'pending', 'research', 'queued', 'want', 'in cart', 'proxy request', 'ordered', 'out of print'
        )
    ORDER BY c.copy_number
    LIMIT 1;
    IF FOUND THEN
        RETURN v_copy;
    END IF;

    INSERT INTO 個別資料 (体現形_id, status) VALUES (v_release, 'want')
    RETURNING id INTO v_copy;
    INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (v_copy, 'shop_issue', now());
    RETURN v_copy;
END;
$$;

ALTER FUNCTION want_magazine_issue(text) OWNER TO postgres;

COMMENT ON FUNCTION want_magazine_issue(text) IS
'「欲しい」 on a magazine issue by its 491 code: the 個別資料 id of its want. The issue is found
or created by ensure_magazine_issue (whose 22023 refusals it passes on); a copy of its 体現形 in
a tracked, non-owned status (pending, research, queued, want, in cart, proxy request, ordered,
out of print; lowest copy_number) is returned unchanged, so a replay or an issue already listed
writes nothing more; else a want copy is created with item_origin shop_issue (spec
catalog/magazines, "Acting on an uncatalogued issue creates it"; catalog/provenance;
shop-magazines design D6, D7). Idempotent on the issue, not on an op id: the outbox sends one write
at a time. SECURITY DEFINER, as ensure_magazine_issue, since authenticated may not insert
item_origin';

REVOKE EXECUTE ON FUNCTION want_magazine_issue(text) FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION want_magazine_issue(text) TO authenticated;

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

--
-- record_purchase: jan lines (D8). PTN's 17 arguments unchanged, so its
-- grants stay; the body is 20261221000400_purchase_transaction_number.sql's
-- with a jan branch in step 5 and jan taking the isbn branch in step 7.
--

CREATE OR REPLACE FUNCTION record_purchase(
    op_id uuid,
    小売店_id integer,
    purchased_at timestamptz,
    currency currency,
    lines jsonb,
    total numeric DEFAULT NULL,
    taxes jsonb DEFAULT '[]',
    prices_exclude_tax boolean DEFAULT false,
    tax_free boolean DEFAULT false,
    past_receipt boolean DEFAULT false,
    new_store_english_name text DEFAULT NULL,
    new_store_japanese_name text DEFAULT NULL,
    new_store_location text DEFAULT NULL,
    new_store_country territory DEFAULT NULL,
    discount_program_id integer DEFAULT NULL,
    brought_home boolean DEFAULT NULL,
    store_transaction_id text DEFAULT NULL
)
RETURNS integer
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_space constant text := E' \t\r\n' || chr(12288);
    v_purchase_id integer;
    v_currency currency := record_purchase.currency;
    v_line jsonb;
    v_n integer;
    v_line_id integer;
    v_copy_id integer;
    v_status item_status;
    v_kind prior_kind;
    v_code text;
    v_manifestation_id integer;
    v_price numeric;
    v_add_id integer;
    v_keys text;
    v_discount jsonb;
    v_d integer;
    v_amount numeric;
    -- The purchase's program (D6): the argument, else the one its discounts
    -- name on a call queued by the earlier app; and the line that named it.
    v_program integer := record_purchase.discount_program_id;
    v_program_line integer;
    v_discount_program integer;
    v_tax jsonb;
    v_uncatalogued jsonb;
    v_store_id integer := record_purchase.小売店_id;
    v_store_english text := btrim(record_purchase.new_store_english_name, E' \t\r\n' || chr(12288));
    v_store_japanese text := nullif(btrim(record_purchase.new_store_japanese_name, E' \t\r\n' || chr(12288)), '');
    v_store_location text := nullif(btrim(record_purchase.new_store_location, E' \t\r\n' || chr(12288)), '');
    v_past boolean := coalesce(record_purchase.past_receipt, false);
    -- Per line, by line number: the copy it names, its ISBN and the 体現形
    -- that has it.
    v_copies integer[] := '{}';
    v_codes text[] := '{}';
    v_releases integer[] := '{}';
    v_named integer[] := '{}';
    v_isbn_releases integer[] := '{}';
    v_owned integer[];
    v_settled integer[];
    v_taken integer[];
    v_sets boolean;
    v_new_copy boolean;
    v_new_status item_status;
    v_work line_work;
    -- The receipt's transaction number, cleaned as every caller's is
    -- (purchase-transaction-number D1, D2).
    v_number text := clean_printed_number(record_purchase.store_transaction_id);
    -- A jan line's lookup: how many issues its code places, and whether the
    -- one it places is catalogued or can be created (shop-magazines D8).
    v_places integer;
    v_catalogued boolean;
    v_creatable boolean;
    v_refusal text;
BEGIN
    -- 1. A replay returns the 購入 the first call made.
    SELECT o.購入_id INTO v_purchase_id
    FROM purchase_op AS o
    WHERE o.op_id = record_purchase.op_id;
    IF FOUND THEN
        RETURN v_purchase_id;
    END IF;

    IF v_currency IS NULL THEN
        RAISE EXCEPTION 'a purchase needs its currency, jpy or usd' USING ERRCODE = '22023';
    END IF;
    IF record_purchase.purchased_at IS NULL THEN
        RAISE EXCEPTION 'a purchase needs the time it was made' USING ERRCODE = '22023';
    END IF;
    IF jsonb_typeof(record_purchase.lines) IS DISTINCT FROM 'array'
        OR jsonb_array_length(record_purchase.lines) = 0
    THEN
        RAISE EXCEPTION 'a purchase needs at least one line' USING ERRCODE = '22023';
    END IF;
    IF record_purchase.taxes IS NOT NULL AND jsonb_typeof(record_purchase.taxes) <> 'array' THEN
        RAISE EXCEPTION 'taxes is an array of {"rate", "tax", "base", "base_includes_tax"}'
            USING ERRCODE = '22023';
    END IF;

    -- 2. The store: an existing 小売店_id, or a new store's names, location and
    -- country, found by its natural key or created here with its country's
    -- zone. Several offline purchases at one new store need no ordering: the
    -- first creates it, later ones find it.
    IF v_store_id IS NOT NULL
        AND num_nonnulls(
            record_purchase.new_store_japanese_name, record_purchase.new_store_location,
            record_purchase.new_store_country
        ) > 0
        AND record_purchase.new_store_english_name IS NULL
    THEN
        RAISE EXCEPTION 'a new store''s Japanese name, location and country need its English name, and a 小売店_id takes none'
            USING ERRCODE = '22023';
    END IF;
    IF v_store_id IS NULL AND record_purchase.new_store_english_name IS NULL THEN
        RAISE EXCEPTION 'a purchase names its store: a 小売店_id or a new store''s English name, not neither'
            USING ERRCODE = '22023';
    END IF;
    IF v_store_id IS NOT NULL AND record_purchase.new_store_english_name IS NOT NULL THEN
        RAISE EXCEPTION 'a purchase names its store: a 小売店_id or a new store''s English name, not both'
            USING ERRCODE = '22023';
    END IF;
    IF v_store_id IS NULL THEN
        IF v_store_english = '' THEN
            RAISE EXCEPTION 'a new store needs an English name: the one given is blank'
                USING ERRCODE = '22023';
        END IF;
        SELECT s.id INTO v_store_id
        FROM 小売店 AS s
        WHERE s.english_name = v_store_english AND s.store_location IS NOT DISTINCT FROM v_store_location;
        IF NOT FOUND THEN
            INSERT INTO 小売店 (english_name, japanese_name, store_location, country)
            VALUES (
                v_store_english, v_store_japanese, v_store_location,
                coalesce(record_purchase.new_store_country, 'jp')
            )
            RETURNING id INTO v_store_id;
        END IF;
    END IF;

    -- 3. The operation id first, then the 購入: brought home when the call
    -- says so (brought_home, D24: a purchase made at home), or, when it says
    -- nothing, for a past receipt, whose books are home already; else in
    -- luggage. brought_home changes nothing else: a copy made still has
    -- origin checkout, not reconciliation. A concurrent
    -- replay so collides on purchase_op_pkey, the key step 1 read, which
    -- SERIALIZABLE reports as 40001 (retried), not on 購入_natural_key, which
    -- neither call read (#245). The op's FK to 購入 waits for the 購入 row.
    -- An unknown 小売店 is 23503, a negative or fractional-yen total 23514,
    -- and the same store, time and number (no number matching no number)
    -- under another op_id 23505 on 購入_natural_key.
    v_purchase_id := nextval(pg_get_serial_sequence('public.購入', 'id'));
    SET CONSTRAINTS "purchase_op_購入_id_fkey" DEFERRED;
    INSERT INTO purchase_op (op_id, 購入_id) VALUES (record_purchase.op_id, v_purchase_id);
    INSERT INTO 購入 (
        id, 小売店_id, purchased_at, status, currency, total, prices_exclude_tax, tax_free, store_transaction_id
    )
    VALUES (
        v_purchase_id,
        v_store_id,
        record_purchase.purchased_at,
        CASE
            WHEN coalesce(record_purchase.brought_home, v_past) THEN 'brought home' ELSE 'in luggage'
        END::purchase_status,
        v_currency,
        record_purchase.total,
        coalesce(record_purchase.prices_exclude_tax, false),
        coalesce(record_purchase.tax_free, false),
        v_number
    );
    SET CONSTRAINTS "purchase_op_購入_id_fkey" IMMEDIATE;

    -- 4. The tax per rate, with its base when given. A negative or
    -- fractional-yen tax is the CHECK's 23514.
    FOR v_tax IN SELECT e.value FROM jsonb_array_elements(coalesce(record_purchase.taxes, '[]')) AS e LOOP
        IF jsonb_typeof(v_tax) IS DISTINCT FROM 'object' OR v_tax ->> 'rate' IS NULL OR v_tax ->> 'tax' IS NULL THEN
            RAISE EXCEPTION 'a tax needs its rate and tax: %', v_tax USING ERRCODE = '22023';
        END IF;
        -- A rate the board calculated from the tax and the lines, not printed
        -- (D23); a call queued by the earlier app sends no flag: printed.
        INSERT INTO purchase_tax (購入_id, rate, currency, tax, rate_calculated)
        VALUES (
            v_purchase_id, (v_tax ->> 'rate')::numeric, v_currency, (v_tax ->> 'tax')::numeric,
            coalesce((v_tax ->> 'rate_calculated')::boolean, false)
        );
        IF v_tax ->> 'base' IS NOT NULL THEN
            INSERT INTO purchase_tax_base (購入_id, rate, currency, base, base_includes_tax)
            VALUES (
                v_purchase_id, (v_tax ->> 'rate')::numeric, v_currency, (v_tax ->> 'base')::numeric,
                coalesce((v_tax ->> 'base_includes_tax')::boolean, false)
            );
        END IF;
    END LOOP;

    -- 5. Each line's shape, numbered from 1: the copy it names, or its ISBN
    -- and the 体現形 that has it, or its magazine code and the issue it
    -- places (shop-magazines D8), or what is not catalogued.
    FOR v_line, v_n IN
        SELECT e.value, e.n::integer
        FROM jsonb_array_elements(record_purchase.lines) WITH ORDINALITY AS e (value, n)
    LOOP
        IF jsonb_typeof(v_line) IS DISTINCT FROM 'object'
            OR (v_line ? '個別資料_id')::integer + (v_line ? 'isbn')::integer
            + (v_line ? 'jan')::integer + (v_line ? 'uncatalogued')::integer <> 1
        THEN
            RAISE EXCEPTION 'line % names one of a 個別資料_id, an isbn, a jan or uncatalogued: %', v_n, v_line
                USING ERRCODE = '22023';
        END IF;
        SELECT string_agg(k, ', ' ORDER BY k) INTO v_keys
        FROM jsonb_object_keys(v_line) AS k
        WHERE k NOT IN ('個別資料_id', 'isbn', 'jan', 'uncatalogued', 'price', 'discounts');
        IF v_keys IS NOT NULL THEN
            RAISE EXCEPTION 'line % has a key record_purchase does not take: %', v_n, v_keys
                USING ERRCODE = '22023';
        END IF;
        v_price := (v_line ->> 'price')::numeric;
        IF v_price < 0 OR v_price <> round(v_price, 2) OR (v_currency = 'jpy' AND v_price <> trunc(v_price)) THEN
            RAISE EXCEPTION 'line %: a price is not negative, has at most 2 decimals, and is whole yen on a yen receipt: %',
                v_n, v_line
                USING ERRCODE = '22023';
        END IF;
        IF v_line ? 'discounts' AND jsonb_typeof(v_line -> 'discounts') NOT IN ('array', 'null') THEN
            RAISE EXCEPTION 'line %: discounts is an array of {"amount"}: %', v_n, v_line
                USING ERRCODE = '22023';
        END IF;
        -- A call queued by the earlier app gives each discount a name, which
        -- is ignored, and may give its program, which is the purchase's: one
        -- program per purchase (D6).
        FOR v_discount IN
            SELECT e.value FROM jsonb_array_elements(coalesce(nullif(v_line -> 'discounts', 'null'), '[]')) AS e
            WHERE jsonb_typeof(e.value) = 'object' AND e.value ->> 'program_id' IS NOT NULL
        LOOP
            v_discount_program := (v_discount ->> 'program_id')::integer;
            IF record_purchase.discount_program_id IS NOT NULL
                AND v_discount_program <> record_purchase.discount_program_id
            THEN
                RAISE EXCEPTION 'line %: its discount is under program %, the purchase under program %',
                    v_n, v_discount_program, record_purchase.discount_program_id
                    USING ERRCODE = '22023';
            ELSIF v_program IS NULL THEN
                v_program := v_discount_program;
                v_program_line := v_n;
            ELSIF v_discount_program <> v_program THEN
                RAISE EXCEPTION 'line %: its discount is under program %, line %''s under program %: a purchase is made under one',
                    v_n, v_discount_program, v_program_line, v_program
                    USING ERRCODE = '22023';
            END IF;
        END LOOP;

        IF v_line ? '個別資料_id' THEN
            v_copy_id := (v_line ->> '個別資料_id')::integer;
            IF v_copy_id IS NULL THEN
                RAISE EXCEPTION 'line % needs its 個別資料_id: %', v_n, v_line USING ERRCODE = '22023';
            END IF;
            IF v_copy_id = ANY (v_named) THEN
                RAISE EXCEPTION 'line %: copy % is on an earlier line of this purchase', v_n, v_copy_id
                    USING ERRCODE = '22023', DETAIL = format('個別資料_id=%s', v_copy_id);
            END IF;
            v_named := v_named || v_copy_id;
            v_copies[v_n] := v_copy_id;
        ELSIF v_line ? 'isbn' THEN
            v_code := isbn_normalize(v_line ->> 'isbn');
            IF v_code IS NULL THEN
                RAISE EXCEPTION 'line % needs its isbn: %', v_n, v_line USING ERRCODE = '22023';
            END IF;
            IF v_code LIKE '192%' THEN
                RAISE EXCEPTION 'price barcode, not an ISBN: %', v_code
                    USING
                        ERRCODE = '22023',
                        DETAIL = 'price_barcode',
                        HINT = '上段のバーコードをスキャンしてください';
            END IF;
            IF NOT isbn13_is_valid(v_code) OR v_code !~ '^97[89]' THEN
                RAISE EXCEPTION 'line %: not a valid ISBN: %', v_n, v_line ->> 'isbn' USING ERRCODE = '22023';
            END IF;
            v_codes[v_n] := v_code;
            SELECT t.id INTO v_manifestation_id FROM 体現形 AS t WHERE t.isbn = v_code;
            IF FOUND THEN
                v_releases[v_n] := v_manifestation_id;
                v_isbn_releases := v_isbn_releases || v_manifestation_id;
            END IF;
        ELSIF v_line ? 'jan' THEN
            -- A magazine issue by its 491 code (shop-magazines D8): accepted
            -- only when the lookup places exactly one issue, a catalogued
            -- 体現形 (given the code when it has none) or a creatable one,
            -- created here; then it is an ISBN line whose 体現形 was found.
            v_code := v_line ->> 'jan';
            IF v_code IS NULL THEN
                RAISE EXCEPTION 'line % needs its jan: %', v_n, v_line USING ERRCODE = '22023';
            END IF;
            IF v_code LIKE '192%' THEN
                RAISE EXCEPTION 'line %: price barcode, not a magazine code: %', v_n, v_code
                    USING
                        ERRCODE = '22023',
                        DETAIL = 'price_barcode',
                        HINT = '上段のバーコードをスキャンしてください';
            END IF;
            IF (read_magazine_code(v_code)).雑誌コード IS NULL THEN
                RAISE EXCEPTION 'line %: not a valid magazine code: %', v_n, v_code
                    USING ERRCODE = '22023', DETAIL = format('invalid_code line=%s', v_n);
            END IF;
            v_codes[v_n] := v_code;
            SELECT count(*), bool_and(l.catalogued), bool_and(l.creatable), min(l.体現形_id)
            INTO v_places, v_catalogued, v_creatable, v_manifestation_id
            FROM magazine_code_lookup(v_code) AS l;
            IF v_places = 1 AND NOT v_catalogued AND v_creatable THEN
                -- The lookup and ensure agree on what is creatable; should
                -- they ever disagree, the refusal still names the line.
                BEGIN
                    v_manifestation_id := ensure_magazine_issue(v_code);
                EXCEPTION WHEN SQLSTATE '22023' THEN
                    GET STACKED DIAGNOSTICS v_refusal = PG_EXCEPTION_DETAIL;
                    RAISE EXCEPTION 'line %: the issue cannot be created (%): %', v_n, v_refusal, v_code
                        USING ERRCODE = '22023', DETAIL = format('not_placeable line=%s', v_n);
                END;
            ELSIF v_places <> 1 OR NOT v_catalogued THEN
                v_manifestation_id := NULL;
            END IF;
            IF v_manifestation_id IS NULL THEN
                RAISE EXCEPTION 'line %: the code places no issue, or more than one: %', v_n, v_code
                    USING ERRCODE = '22023', DETAIL = format('not_placeable line=%s', v_n);
            END IF;
            UPDATE 体現形 AS t SET "書籍JANコード" = v_code
            WHERE t.id = v_manifestation_id AND t."書籍JANコード" IS NULL;
            v_releases[v_n] := v_manifestation_id;
            v_isbn_releases := v_isbn_releases || v_manifestation_id;
        ELSE
            v_uncatalogued := v_line -> 'uncatalogued';
            IF jsonb_typeof(v_uncatalogued) IS DISTINCT FROM 'object'
                OR v_uncatalogued ->> 'kind' IS NULL
                OR btrim(coalesce(v_uncatalogued ->> 'label', ''), v_space) = ''
            THEN
                RAISE EXCEPTION 'line %: an uncatalogued line needs its kind and label: %', v_n, v_line
                    USING ERRCODE = '22023';
            END IF;
            IF (v_uncatalogued ->> 'code') !~ '^[0-9]+$' THEN
                RAISE EXCEPTION 'line %: a code is digits as printed: %', v_n, v_line
                    USING ERRCODE = '22023';
            END IF;
        END IF;
    END LOOP;

    -- The program the purchase was made under, if any; an unknown one is
    -- 23503 on the FK.
    IF v_program IS NOT NULL THEN
        INSERT INTO purchase_discount_program (購入_id, discount_program_id)
        VALUES (v_purchase_id, v_program);
    END IF;

    -- 6. Lock every copy a line names and every copy of every ISBN or jan
    -- line's 体現形, by id, and read under those locks which 体現形 had an owned copy
    -- before this call changes anything (D6, D12). A concurrent call that
    -- read the same "not owned" and wrote a status is a write skew, which
    -- SERIALIZABLE refuses with 40001.
    PERFORM 1
    FROM 個別資料 AS c
    WHERE c.id = ANY (v_named) OR c.体現形_id = ANY (v_isbn_releases)
    ORDER BY c.id
    FOR UPDATE;

    v_owned := ARRAY(
        SELECT DISTINCT c.体現形_id
        FROM 個別資料 AS c
        WHERE
            is_owned(c.status)
            AND (
                c.体現形_id = ANY (v_isbn_releases)
                OR c.体現形_id IN (SELECT n.体現形_id FROM 個別資料 AS n WHERE n.id = ANY (v_named))
            )
    );
    -- A 体現形 holds a purchased copy once one is owned or this call has made
    -- one; every further line of it that sets a status makes a duplicate.
    v_settled := v_owned;
    -- Named copies are reserved first, so an ISBN line never takes one.
    v_taken := v_named;

    -- 7. Each line in order: its copy and the status it gets, the line, its
    -- side, its prior fact, its work fact and its discounts.
    FOR v_line, v_n IN
        SELECT e.value, e.n::integer
        FROM jsonb_array_elements(record_purchase.lines) WITH ORDINALITY AS e (value, n)
    LOOP
        v_price := (v_line ->> 'price')::numeric;
        v_copy_id := NULL;
        v_add_id := NULL;
        v_status := NULL;
        v_kind := NULL;
        v_uncatalogued := NULL;
        v_manifestation_id := NULL;
        v_sets := false;
        v_new_copy := false;
        v_new_status := NULL;
        v_work := NULL;

        IF v_line ? '個別資料_id' THEN
            -- A named copy: buyable, or on a past receipt owned; never one
            -- that already has a purchase line (one line per copy, D3).
            v_copy_id := v_copies[v_n];
            SELECT c.status, c.体現形_id INTO v_status, v_manifestation_id
            FROM 個別資料 AS c
            WHERE c.id = v_copy_id;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'copy % not found', v_copy_id
                    USING ERRCODE = '23503', DETAIL = format('個別資料_id=%s', v_copy_id);
            END IF;
            IF EXISTS (SELECT 1 FROM purchase_item AS p WHERE p.個別資料_id = v_copy_id) THEN
                RAISE EXCEPTION 'copy % is already on a purchase line', v_copy_id
                    USING ERRCODE = '55000', DETAIL = format('個別資料_id=%s has a purchase line', v_copy_id);
            END IF;
            IF is_buyable(v_status) THEN
                v_sets := true;
            ELSIF NOT (v_past AND is_owned(v_status)) THEN
                RAISE EXCEPTION 'copy % cannot be bought from status %', v_copy_id, v_status
                    USING
                        ERRCODE = '55000',
                        DETAIL = format('個別資料_id=%s status=%s', v_copy_id, v_status);
            END IF;
        ELSIF v_line ? 'isbn' OR v_line ? 'jan' THEN
            -- A jan line's 体現形 is always found (step 5), so it never
            -- queues an add.
            v_code := v_codes[v_n];
            v_manifestation_id := v_releases[v_n];
            IF v_manifestation_id IS NULL THEN
                -- No 体現形 has it: queue an add, bought on this line.
                INSERT INTO shop_add (op_id, isbn)
                VALUES (gen_random_uuid(), v_code)
                RETURNING id INTO v_add_id;
                v_kind := 'isbn_not_in_database';
            ELSE
                -- The lowest-numbered copy no line has taken and none has a
                -- purchase line for: on a past receipt an owned copy first;
                -- then a buyable one, but on a past receipt not one in cart,
                -- which waits for the board's next purchase. Else a new copy.
                SELECT c.id, c.status INTO v_copy_id, v_status
                FROM 個別資料 AS c
                WHERE
                    c.体現形_id = v_manifestation_id
                    AND c.id <> ALL (v_taken)
                    AND NOT EXISTS (SELECT 1 FROM purchase_item AS p WHERE p.個別資料_id = c.id)
                    AND (
                        (v_past AND is_owned(c.status))
                        OR (is_buyable(c.status) AND NOT (v_past AND c.status = 'in cart'))
                    )
                ORDER BY (v_past AND is_owned(c.status)) DESC, c.copy_number
                LIMIT 1;
                IF FOUND THEN
                    v_taken := v_taken || v_copy_id;
                    v_sets := is_buyable(v_status);
                ELSE
                    v_copy_id := NULL;
                    v_status := NULL;
                    v_new_copy := true;
                    v_sets := true;
                    v_kind := 'no_copy_to_attach';
                END IF;
            END IF;
        ELSE
            v_uncatalogued := v_line -> 'uncatalogued';
        END IF;

        -- The status a line that sets one gives its copy (D12): duplicate when
        -- its 体現形 had an owned copy before the call or an earlier line of
        -- the call made one purchased, else purchased.
        IF v_sets THEN
            IF v_manifestation_id = ANY (v_settled) THEN
                v_new_status := 'duplicate';
            ELSE
                v_new_status := 'purchased';
                IF v_manifestation_id IS NOT NULL THEN
                    v_settled := v_settled || v_manifestation_id;
                END IF;
            END IF;
        END IF;

        IF v_new_copy THEN
            INSERT INTO 個別資料 (体現形_id, status, purchase_date)
            VALUES (v_manifestation_id, v_new_status, record_purchase.purchased_at)
            RETURNING id INTO v_copy_id;
        END IF;

        INSERT INTO purchase_line (購入_id, currency, line_number, price)
        VALUES (v_purchase_id, v_currency, v_n, v_price)
        RETURNING id INTO v_line_id;

        IF v_uncatalogued IS NOT NULL THEN
            INSERT INTO purchase_line_uncatalogued (purchase_line_id, kind, label, code, quantity)
            VALUES (
                v_line_id,
                (v_uncatalogued ->> 'kind')::uncatalogued_kind,
                btrim(v_uncatalogued ->> 'label', v_space),
                v_uncatalogued ->> 'code',
                coalesce((v_uncatalogued ->> 'quantity')::integer, 1)
            );
        ELSIF v_add_id IS NOT NULL THEN
            INSERT INTO shop_add_purchase (shop_add_id, purchase_line_id) VALUES (v_add_id, v_line_id);
        ELSE
            INSERT INTO purchase_item (purchase_line_id, 個別資料_id) VALUES (v_line_id, v_copy_id);
            IF v_new_copy THEN
                -- Its origin (D22); its purchase line is its purchase_item.
                INSERT INTO item_origin (個別資料_id, source, originated_at)
                VALUES (
                    v_copy_id,
                    CASE WHEN v_past THEN 'reconciliation' ELSE 'checkout' END::origin_source,
                    now()
                );
            ELSIF v_sets THEN
                UPDATE 個別資料 AS c
                SET status = v_new_status, purchase_date = record_purchase.purchased_at
                WHERE c.id = v_copy_id;
            ELSE
                -- An owned copy on a past receipt keeps its status, and its
                -- purchase date when it has one.
                UPDATE 個別資料 AS c
                SET purchase_date = record_purchase.purchased_at
                WHERE c.id = v_copy_id AND c.purchase_date IS NULL;
            END IF;

            -- The work fact, as is_followed reads now (D8); a 同人誌 copy
            -- has no 著作 and gets none.
            SELECT CASE WHEN is_followed(w) THEN 'followed_series' ELSE 'collected_work' END::line_work
            INTO v_work
            FROM 個別資料 AS c
            INNER JOIN 体現形 AS t ON c.体現形_id = t.id
            INNER JOIN 巻 AS k ON t.巻_id = k.id
            INNER JOIN 表現形 AS e ON k.表現形_id = e.id
            INNER JOIN 著作 AS w ON e.著作_id = w.id
            WHERE c.id = v_copy_id;
            IF v_work IS NOT NULL THEN
                INSERT INTO purchase_line_work (purchase_line_id, work) VALUES (v_line_id, v_work);
            END IF;
        END IF;

        IF v_status IS NOT NULL THEN
            INSERT INTO purchase_line_prior_status (purchase_line_id, status) VALUES (v_line_id, v_status);
        ELSIF v_kind IS NOT NULL THEN
            INSERT INTO purchase_line_prior_kind (purchase_line_id, kind) VALUES (v_line_id, v_kind);
        END IF;

        v_d := 0;
        FOR v_discount IN
            SELECT e.value FROM jsonb_array_elements(coalesce(nullif(v_line -> 'discounts', 'null'), '[]')) AS e
        LOOP
            v_d := v_d + 1;
            v_amount := (v_discount ->> 'amount')::numeric;
            IF jsonb_typeof(v_discount) IS DISTINCT FROM 'object'
                OR v_amount IS NULL OR v_amount <= 0 OR v_amount <> round(v_amount, 2)
                OR (v_currency = 'jpy' AND v_amount <> trunc(v_amount))
            THEN
                RAISE EXCEPTION 'line %, discount %: an amount above 0 (whole yen on a yen receipt): %',
                    v_n, v_d, v_discount
                    USING ERRCODE = '22023';
            END IF;
            INSERT INTO purchase_line_discount (purchase_line_id, position, currency, amount)
            VALUES (v_line_id, v_d, v_currency, v_amount);
        END LOOP;
    END LOOP;

    RETURN v_purchase_id;
END;
$$;

COMMENT ON FUNCTION record_purchase(
    uuid, integer, timestamptz, currency, jsonb, numeric, jsonb, boolean, boolean, boolean, text, text, text,
    territory, integer, boolean, text
) IS
'Records one purchase in one transaction, idempotent by op_id (a replay returns the first call''s
購入), in currency (jpy or usd; NULL is 22023), which every amount is in. lines is a JSON array,
numbered from 1, of {"個別資料_id": n}, {"isbn": s}, {"jan": s} or {"uncatalogued": {"kind", "label",
"code"?, "quantity"? (1)}}, each with "price": n|null and "discounts": [{"amount"}]; any other line key is
22023. discount_program_id is the program the purchase was made under (purchase_discount_program;
unknown is 23503), or none. A call queued by the earlier app gives discounts as {"amount", "name",
"program_id"?}: the name is ignored, and with no discount_program_id the purchase is under the
program its discounts give; two programs, or one other than discount_program_id, is 22023 naming
the line (discount-plan D6). taxes is [{"rate", "tax", "base"?, "base_includes_tax"? (false),
"rate_calculated"? (false)}]; a base writes a purchase_tax_base row, and rate_calculated marks a
rate the app calculated rather than one the receipt prints (receipt-details D23). The 購入 is brought home when brought_home is true, in luggage when it is false, and when it is
NULL (a call queued by the earlier app) brought home for a past_receipt and else in luggage;
brought_home sets only that status (receipt-details D24). store_transaction_id, the receipt''s
transaction number, is cleaned by clean_printed_number (NFKC, trimmed, blank is none) and stored on
the 購入 (purchase-transaction-number D1).
Every copy a line names, and every copy of an ISBN line''s 体現形, is locked first (FOR UPDATE, by
id), and under those locks the call reads which 体現形 had an owned copy. A copy line takes a copy
that is pending, research, queued, want, in cart or out of print, or on a past receipt an owned one
(purchased, shelved, boxed, stored, superseded), which keeps its status and its purchase date when
it has one; else 55000 with DETAIL 個別資料_id=N status=S. A copy with a purchase line is 55000
with DETAIL 個別資料_id=N has a purchase line (one line per copy). Named copies are reserved first;
then each ISBN line, in line order, takes the 体現形''s lowest-numbered copy no earlier line took
and none has a line for: on a past receipt an owned copy first, then a buyable one that is not in
cart (a past receipt leaves the board''s cart alone); else it makes a copy (prior kind
no_copy_to_attach), with an item_origin checkout, or reconciliation on a past receipt; else (no
体現形) it queues a shop_add bought on its line (prior kind isbn_not_in_database). A line that
sets a status gives its copy purchased, or duplicate when its 体現形 had an owned copy before the
call or an earlier line of the call made one purchased. Each copy or ISBN line records the status
its copy had (purchase_line_prior_status) or its prior kind; each copy line records its work,
followed_series when is_followed holds for its 著作 now, else collected_work (none for a 同人誌
copy). A jan line gives a magazine issue''s 491 code: it must place exactly one issue by
magazine_code_lookup, a catalogued 体現形 (given the code when it has none) or one that can be
created (ensure_magazine_issue: its 巻 and 体現形, origin shop_issue); it is then an ISBN line whose
体現形 was found, and never queues an add. A 192 code is 22023 DETAIL price_barcode, an invalid
code 22023 DETAIL invalid_code line=N, and a code placing no issue, several, or one that cannot
be created 22023 DETAIL not_placeable line=N (shop-magazines D8). An uncatalogued line makes no copy. Errors: 22023 (bad ISBN, price barcode 192…, empty
lines, a malformed line, a copy named twice, a negative price or discount, fractional yen, a NULL
time), 23503 (unknown 小売店, copy or program), 23514 (a negative or fractional-yen total or tax),
23505 (same store, time and number under another op_id, no number matching no number:
購入_natural_key; ADR-006 §2, §4). A concurrent replay of one op_id
is 40001 (SERIALIZABLE), which the client retries; the retry returns the first call''s id (#245).
The store is 小売店_id, or, with 小売店_id NULL, a new store: new_store_english_name (required),
new_store_japanese_name, new_store_location (each trimmed of white space, U+3000 included; blank is
none) and new_store_country (jp when NULL). A new store is the 小売店 with that English name and
location (NULL-safe), else one created in this transaction with its country''s zone, so purchases
queued offline at one new store share one row in any order. Exactly one of 小売店_id and
new_store_english_name, else 22023 naming the problem; also 22023 for a blank English name (#246),
or a new store''s other fields with a 小売店_id. Runs as the caller (spec catalog/purchases,
catalog/provenance; ADR-006, ADR-007; receipt-details design D6, D8, D12, D22, D23, D24;
discount-plan design D6; purchase-transaction-number design D1; shop-magazines design D8)';

REVOKE EXECUTE ON FUNCTION record_purchase(
    uuid, integer, timestamptz, currency, jsonb, numeric, jsonb, boolean, boolean, boolean, text, text, text,
    territory, integer, boolean, text
)
FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION record_purchase(
    uuid, integer, timestamptz, currency, jsonb, numeric, jsonb, boolean, boolean, boolean, text, text, text,
    territory, integer, boolean, text
)
TO authenticated;

--
-- The snapshot (D9): isbn_holding and shop_copy gain columns, appended by
-- CREATE OR REPLACE VIEW; shop_pending_copy keeps shop_copy's columns, in
-- order (320_shop_views checks it); shop_magazine is new.
--

CREATE OR REPLACE VIEW isbn_holding WITH (security_invoker = true) AS
SELECT
    s.isbn,
    s.体現形_id,
    s.著作の優先タイトル,
    s.巻次,
    s.版表示,
    s.出版社,
    array(
        SELECT c.status
        FROM 個別資料 AS c
        WHERE c.体現形_id = s.体現形_id
        ORDER BY c.status
    ) AS item_statuses,
    t."書籍JANコード",
    (magazine_issue(t)).year AS issue_year,
    s.著作_id
FROM 体現形_一覧 AS s
INNER JOIN 体現形 AS t ON s.体現形_id = t.id
WHERE
    s.isbn IS NOT NULL
    OR t."書籍JANコード" LIKE '491%'
    OR EXISTS (
        SELECT 1
        FROM 個別資料 AS c
        WHERE c.体現形_id = s.体現形_id
    );

COMMENT ON VIEW isbn_holding IS
'One row per 体現形 that has an ISBN, a magazine issue''s 491 code, or any copy, with the status of
each copy (empty: none owned or wanted). The offline answer to a scan: by isbn, or by
書籍JANコード for a magazine issue, so a catalogued issue with no copy still answers; a 体現形
with copies but neither code is here for title search. Runs with the caller''s rights (change
shopping-pwa D10; shop-magazines design D9)';
COMMENT ON COLUMN isbn_holding."書籍JANコード" IS
'The 体現形''s second barcode: a magazine issue''s 491 code, or a book''s 192 code; NULL when none';
COMMENT ON COLUMN isbn_holding.issue_year IS
'The year magazine_issue reads from a 491 code, in the issue''s own decade; NULL for any other code';
COMMENT ON COLUMN isbn_holding.著作_id IS 'The 体現形''s 著作, so an issue can be matched to its magazine offline';

CREATE OR REPLACE VIEW shop_copy WITH (security_invoker = true) AS
SELECT
    c.id AS 個別資料_id,
    c.status,
    c.notes,
    s.体現形_id,
    s.isbn,
    s.巻次,
    s.版表示,
    s.edition_type,
    s.language,
    s.著作_id,
    s.著作の優先タイトル,
    s.シリーズ_id,
    s.シリーズ,
    s.シリーズ内番号,
    s.出版社_id,
    s.出版社,
    s.出版者,
    s.キャリア種別,
    s.成年コミック,
    w.読み AS work_reading,
    sr.読み AS series_reading,
    cv.image_path AS cover_path,
    coalesce(mk.image_path, pm.image_path) AS mark_path,
    coalesce(mk.image_mime, pm.image_mime) AS mark_mime,
    coalesce(tm.term_ids, '{}') AS term_ids,
    array(
        SELECT DISTINCT ts.シリーズ_id
        FROM 体現形 AS b
        INNER JOIN 体現形_シリーズ AS ts ON b.id = ts.体現形_id
        WHERE b.巻_id = s.巻_id AND b.版表示 = s.版表示
        ORDER BY ts.シリーズ_id
    ) AS series_ids,
    t."書籍JANコード"
FROM 個別資料 AS c
INNER JOIN 体現形_一覧 AS s ON c.体現形_id = s.体現形_id
INNER JOIN 体現形 AS t ON s.体現形_id = t.id
INNER JOIN 著作 AS w ON s.著作_id = w.id
LEFT JOIN シリーズ AS sr ON s.シリーズ_id = sr.id
LEFT JOIN 書影 AS cv ON s.体現形_id = cv.体現形_id AND cv.is_main
LEFT JOIN (  -- noqa: ST05
    -- Once per 巻, not once per copy: 巻_実効_統制語 is costly to evaluate.
    SELECT
        e.巻_id,
        array_agg(DISTINCT e.統制語_id ORDER BY e.統制語_id) AS term_ids
    FROM 巻_実効_統制語 AS e
    GROUP BY e.巻_id
) AS tm ON s.巻_id = tm.巻_id
LEFT JOIN 体現形_実効_結合商標 AS em ON s.体現形_id = em.体現形_id
LEFT JOIN 結合商標 AS mk ON em.結合商標_id = mk.id
LEFT JOIN LATERAL (
    SELECT
        k.image_path,
        k.image_mime
    FROM 結合商標 AS k
    WHERE k.出版社_id = s.出版社_id
    ORDER BY k.display_order, k.id
    LIMIT 1
) AS pm ON true
WHERE c.status IN ('research', 'queued', 'want', 'in cart', 'out of print');

COMMENT ON COLUMN shop_copy."書籍JANコード" IS
'The 体現形''s 書籍JANコード, so a magazine issue''s cards are found by its 491 code (shop-magazines
design D9)';

-- Kept in step with shop_copy: its columns, in order. A pending copy has an
-- ISBN, so its 書籍JANコード is a book's 192 code or NULL.
CREATE OR REPLACE VIEW shop_pending_copy WITH (security_invoker = true) AS
SELECT
    c.id AS 個別資料_id,
    c.status,
    c.notes,
    s.体現形_id,
    s.isbn,
    s.巻次,
    s.版表示,
    s.edition_type,
    s.language,
    s.著作_id,
    s.著作の優先タイトル,
    s.シリーズ_id,
    s.シリーズ,
    s.シリーズ内番号,
    s.出版社_id,
    s.出版社,
    s.出版者,
    s.キャリア種別,
    s.成年コミック,
    w.読み AS work_reading,
    sr.読み AS series_reading,
    cv.image_path AS cover_path,
    coalesce(mk.image_path, pm.image_path) AS mark_path,
    coalesce(mk.image_mime, pm.image_mime) AS mark_mime,
    coalesce(tm.term_ids, '{}') AS term_ids,
    array(
        SELECT DISTINCT ts.シリーズ_id
        FROM 体現形 AS b
        INNER JOIN 体現形_シリーズ AS ts ON b.id = ts.体現形_id
        WHERE b.巻_id = s.巻_id AND b.版表示 = s.版表示
        ORDER BY ts.シリーズ_id
    ) AS series_ids,
    t."書籍JANコード"
FROM 個別資料 AS c
INNER JOIN 体現形_一覧 AS s ON c.体現形_id = s.体現形_id
INNER JOIN 体現形 AS t ON s.体現形_id = t.id
INNER JOIN 著作 AS w ON s.著作_id = w.id
LEFT JOIN シリーズ AS sr ON s.シリーズ_id = sr.id
LEFT JOIN 書影 AS cv ON s.体現形_id = cv.体現形_id AND cv.is_main
LEFT JOIN (  -- noqa: ST05
    -- Once per 巻, not once per copy: 巻_実効_統制語 is costly to evaluate.
    SELECT
        e.巻_id,
        array_agg(DISTINCT e.統制語_id ORDER BY e.統制語_id) AS term_ids
    FROM 巻_実効_統制語 AS e
    GROUP BY e.巻_id
) AS tm ON s.巻_id = tm.巻_id
LEFT JOIN 体現形_実効_結合商標 AS em ON s.体現形_id = em.体現形_id
LEFT JOIN 結合商標 AS mk ON em.結合商標_id = mk.id
LEFT JOIN LATERAL (
    SELECT
        k.image_path,
        k.image_mime
    FROM 結合商標 AS k
    WHERE k.出版社_id = s.出版社_id
    ORDER BY k.display_order, k.id
    LIMIT 1
) AS pm ON true
WHERE c.status = 'pending' AND s.isbn IS NOT NULL;

CREATE VIEW shop_magazine WITH (security_invoker = true) AS
SELECT
    m.著作_id,
    w.title AS 著作の優先タイトル,
    j.雑誌コード,
    numbered_by_date(m) AS numbered_by_date
FROM magazine_details AS m
INNER JOIN 著作_雑誌コード AS j ON m.著作_id = j.著作_id
INNER JOIN 著作 AS w ON m.著作_id = w.id;

COMMENT ON VIEW shop_magazine IS
'One row per magazine with a 雑誌コード: its 著作_id, title, code and numbered_by_date, so the
shop reads a scanned 491 code offline as magazine_code_lookup does online. Runs with the caller''s
rights (spec catalog/magazines; shop-magazines design D9)';

-- Default privileges gave anon, authenticated and the worker everything.
REVOKE ALL ON shop_magazine FROM anon, authenticated, discovery_worker;
GRANT SELECT ON shop_magazine TO authenticated;
