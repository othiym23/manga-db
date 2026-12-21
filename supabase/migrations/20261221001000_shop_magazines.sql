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
