-- Read surfaces (final review of adopt-ncr2018-collection-model). 版表示 was
-- added to 体現形 (migration 20261206000350) after the read views were built,
-- so two wanted 体現形 of one 巻, a 通常版 and a 特装版, read as identical
-- rows. This migration recreates the read views and isbn_lookup with 版表示;
-- isbn_lookup also returns the 巻, 表現形 and 著作 ids, and
-- section_purchase_list the section's 小売店, floor, name and walking order.
-- It also corrects two comments. (ISBN input normalization was widened in
-- place in the foundation migration: nothing is deployed.)

--
-- Drop the read surfaces, dependants first.
--

DROP VIEW section_purchase_list;
DROP VIEW purchase_list_terms;
DROP VIEW purchase_list;
DROP VIEW シリーズ_review_queue;
DROP VIEW 紙単行本;
DROP VIEW 電子単行本;
DROP VIEW 体現形_summary;
DROP FUNCTION isbn_lookup(text);

--
-- Recreate them with 版表示. All run with the caller's rights
-- (security_invoker), so they never bypass row-level security.
--

-- One row per 体現形 with its hierarchy, 版表示, 出版社 and シリーズ (none:
-- NULL). Side tables are LEFT JOINed so 体現形 with no シリーズ are kept.
CREATE VIEW 体現形_summary WITH (security_invoker = true) AS
SELECT
    t.id AS 体現形_id,
    t.巻_id,
    k.巻次,
    k.edition_type,
    k.表現形_id,
    h.language,
    h.著作_id,
    w.title AS 著作_title,
    t.キャリア種別,
    t.版表示,
    t.isbn,
    m.シリーズ_id,
    s.name AS シリーズ,
    m.シリーズ内番号,
    t.出版社_id,
    p.native_name AS 出版社,
    t.出版者,
    t.頒布者,
    t.成年コミック
FROM 体現形 AS t
INNER JOIN 巻 AS k ON t.巻_id = k.id
INNER JOIN 表現形 AS h ON k.表現形_id = h.id
INNER JOIN 著作 AS w ON h.著作_id = w.id
INNER JOIN 出版社 AS p ON t.出版社_id = p.id
LEFT JOIN 体現形_シリーズ AS m ON t.id = m.体現形_id
LEFT JOIN シリーズ AS s ON m.シリーズ_id = s.id;

COMMENT ON VIEW 体現形_summary IS
'One row per 体現形 with its 巻, 表現形 and 著作, 版表示, 出版社 and シリーズ (NULL: none)';

CREATE VIEW 紙単行本 WITH (security_invoker = true) AS
SELECT * FROM 体現形_summary
WHERE キャリア種別 = '冊子';

CREATE VIEW 電子単行本 WITH (security_invoker = true) AS
SELECT * FROM 体現形_summary
WHERE キャリア種別 = 'オンライン資料';

COMMENT ON VIEW 紙単行本 IS '体現形 whose キャリア種別 is 冊子';
COMMENT ON VIEW 電子単行本 IS '体現形 whose キャリア種別 is オンライン資料';

CREATE VIEW シリーズ_review_queue WITH (security_invoker = true) AS
SELECT
    s.体現形_id,
    s.isbn,
    s.巻次,
    s.版表示,
    s.edition_type,
    s.著作_id,
    s.著作_title,
    s.出版社_id,
    s.出版社,
    s.出版者,
    q.notes,
    q.created_at AS queued_at
FROM 体現形_シリーズ_review AS q
INNER JOIN 体現形_summary AS s ON q.体現形_id = s.体現形_id;

COMMENT ON VIEW シリーズ_review_queue IS '体現形 whose シリーズ the owner has yet to check';

-- Want-list copies of commercial 体現形. Filter on status for a narrower list.
CREATE VIEW purchase_list WITH (security_invoker = true) AS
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
    s.著作_title,
    s.シリーズ_id,
    s.シリーズ,
    s.シリーズ内番号,
    s.出版社_id,
    s.出版社,
    s.出版者,
    s.キャリア種別,
    s.成年コミック
FROM 個別資料 AS c
INNER JOIN 体現形_summary AS s ON c.体現形_id = s.体現形_id
WHERE c.status IN ('pending', 'research', 'queued', 'want', 'in cart', 'proxy request', 'ordered');

COMMENT ON VIEW purchase_list IS
'個別資料 with a want-list status, with ISBN, 巻次, 版表示, シリーズ (NULL: none printed), 出版社 '
'and 著作 title';

-- Want-list copies with each effective term of their 巻, once per term: filter
-- by term, then 出版社_id, then シリーズ_id.
CREATE VIEW purchase_list_terms WITH (security_invoker = true) AS
SELECT
    p.*,
    x.統制語_id,
    u.vocabulary_id,
    u.role,
    u.label
FROM purchase_list AS p
INNER JOIN 体現形 AS t ON p.体現形_id = t.id
INNER JOIN (  -- noqa: ST05
    SELECT DISTINCT
        e.巻_id,
        e.統制語_id
    FROM 巻_effective_統制語 AS e
) AS x ON t.巻_id = x.巻_id
INNER JOIN 統制語 AS u ON x.統制語_id = u.id;

COMMENT ON VIEW purchase_list_terms IS
'purchase_list × the effective terms of each copy''s 巻, one row per copy and term. Copies '
'with no effective term are absent: use purchase_list for those';

-- Wanted copies per section: a copy matches when an effective term of its 巻
-- (purchase_list_terms, so exclusions apply) is listed for the section, or
-- when any 体現形 of the copy's 巻 with the same 版表示 is in a シリーズ the
-- section lists. The owner wants complete content in a congruent edition;
-- printing, ISBN, label and publisher do not matter, so one integral edition
-- issued by three publishers is one match. 特装版 and 通常版 stay apart by
-- 版表示; 新装版 and 愛蔵版 are other 巻. UNION makes it one row per section
-- and copy, however many ways the copy matches. Each row carries its section's
-- 小売店, floor, name and display order, so one request lists a store floor by
-- floor.
CREATE VIEW section_purchase_list WITH (security_invoker = true) AS
SELECT
    m.section_id,
    sec.小売店_id,
    sec.floor_label,
    sec.name AS section_name,
    sec.display_order,
    p.*
FROM (
    SELECT
        st.section_id,
        pt.個別資料_id
    FROM section_統制語 AS st
    INNER JOIN purchase_list_terms AS pt ON st.統制語_id = pt.統制語_id
    UNION
    SELECT
        ss.section_id,
        pl.個別資料_id
    FROM section_シリーズ AS ss
    INNER JOIN 体現形_シリーズ AS ts ON ss.シリーズ_id = ts.シリーズ_id
    INNER JOIN 体現形 AS a ON ts.体現形_id = a.id
    INNER JOIN 体現形 AS b ON a.巻_id = b.巻_id AND a.版表示 = b.版表示
    INNER JOIN purchase_list AS pl ON b.id = pl.体現形_id
) AS m
INNER JOIN 小売店_section AS sec ON m.section_id = sec.id
INNER JOIN purchase_list AS p ON m.個別資料_id = p.個別資料_id;

COMMENT ON VIEW section_purchase_list IS
'Wanted copies (purchase_list) per 小売店 section, one row per section and copy, with the '
'section''s 小売店, floor, name and display order: matched by an effective classification '
'term of the copy''s 巻, or when any 体現形 of the copy''s 巻 with the same 版表示 is in a '
'シリーズ the section lists: the edition matters, not the printing, ISBN, label or publisher '
'(owner decision 2026-12-05; spec catalog/store-layout)';

--
-- ISBN lookup (PostgREST RPC). Its row type is the app's API.
--

CREATE FUNCTION isbn_lookup(isbn text)
RETURNS TABLE (
    体現形_id integer,
    normalized_isbn text,
    巻_id integer,
    巻次 text,
    版表示 text,
    edition_type edition_type,
    表現形_id integer,
    language language,
    著作_id integer,
    著作_title text,
    シリーズ text,
    シリーズ内番号 text,
    出版社 text,
    出版者 text,
    キャリア種別 キャリア種別,
    成年コミック boolean,
    個別資料_ids integer[],
    個別資料_statuses item_status[]
)
LANGUAGE plpgsql
STABLE
AS $$
#variable_conflict use_column
DECLARE
    code text := isbn_normalize(isbn_lookup.isbn);
BEGIN
    IF code LIKE '192%' THEN
        RAISE EXCEPTION 'price barcode, not an ISBN: %', code
            USING
                ERRCODE = '22023',
                DETAIL = 'price_barcode',
                HINT = '上段のバーコードをスキャンしてください';
    END IF;
    IF NOT isbn13_is_valid(code) THEN
        RAISE EXCEPTION 'not a valid ISBN: %', isbn_lookup.isbn USING ERRCODE = '22023';
    END IF;
    RETURN QUERY
    SELECT
        s.体現形_id,
        s.isbn,
        s.巻_id,
        s.巻次::text,
        s.版表示,
        s.edition_type,
        s.表現形_id,
        s.language,
        s.著作_id,
        s.著作_title,
        s.シリーズ,
        s.シリーズ内番号,
        s.出版社,
        s.出版者,
        s.キャリア種別,
        s.成年コミック,
        coalesce(array_agg(c.id ORDER BY c.id) FILTER (WHERE c.id IS NOT NULL), '{}'),
        coalesce(array_agg(c.status ORDER BY c.id) FILTER (WHERE c.id IS NOT NULL), '{}')
    FROM 体現形_summary AS s
    LEFT JOIN 個別資料 AS c ON s.体現形_id = c.体現形_id
    WHERE s.isbn = code
    GROUP BY
        s.体現形_id, s.isbn, s.巻_id, s.巻次, s.版表示, s.edition_type, s.表現形_id, s.language,
        s.著作_id, s.著作_title, s.シリーズ, s.シリーズ内番号, s.出版社, s.出版者, s.キャリア種別,
        s.成年コミック;
END;
$$;

COMMENT ON FUNCTION isbn_lookup(text) IS
'Normalizes a scanned or typed ISBN and returns the matching 体現形 with its 版表示 and its '
'巻, 表現形 and 著作 ids: one row per 体現形, its 個別資料 as arrays (empty when none). A '
'192… code raises 22023 with DETAIL price_barcode; any other invalid input raises 22023; '
'NULL returns no rows';

--
-- Corrected comments
--

COMMENT ON COLUMN 内容細目.title IS
'Extra: as printed, or descriptive. Extras match across editions by (著作_id, title) within '
'one language. Required unless the contents type is apparatus (fill_内容細目)';

COMMENT ON POLICY owner_full_access ON 個別資料 IS
'Minimal: keeps authenticated sessions as they were before row-level security. The PWA runs '
'as anon without user auth (ADR-003); anon''s policies and grants are the deployment change''s '
'(design: Security)';
