-- show-creators: each volume's creators, with their readings, on every surface
-- the app lists volumes from (change show-creators, design D1 and D2; specs
-- catalog/credits, "A volume's creators for display", client/shopping-pwa,
-- "Volume listings name their creators", and client/triage-page, "Candidates
-- name their creators").
--
-- Every view keeps its columns in their places, with the new one appended
-- (CREATE OR REPLACE VIEW). isbn_lookup's return type grows, so it is dropped
-- and created again in this transaction, and its grants are re-stated. A shop
-- still cached on a phone ignores the new key.

--
-- 体現形_関連: the credit's id, so its rows can be put in the order recorded.
--

CREATE OR REPLACE VIEW 体現形_関連 WITH (security_invoker = true) AS
SELECT DISTINCT
    d.体現形_id,
    d.巻_id,
    d.個人_id,
    d.関連指示子,
    d.came_from,
    d.著作_id,
    coalesce(n.著者名, p.優先名称) AS 著者名,
    coalesce(n.読み::text, p.優先名称の読み::text) AS 読み,
    d.関連_id
FROM (
    SELECT
        t.id AS 体現形_id,
        k.id AS 巻_id,
        a.id AS 関連_id,
        a.個人_id,
        a.関連指示子,
        '著作' AS came_from,
        h.著作_id
    FROM 体現形 AS t
    INNER JOIN 巻 AS k ON t.巻_id = k.id
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 関連 AS a ON h.著作_id = a.著作_id
    UNION ALL
    SELECT
        t.id AS 体現形_id,
        k.id AS 巻_id,
        a.id AS 関連_id,
        a.個人_id,
        a.関連指示子,
        '内容細目',
        e.著作_id
    FROM 体現形 AS t
    INNER JOIN 巻 AS k ON t.巻_id = k.id
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 内容細目 AS e ON k.id = e.巻_id
    INNER JOIN 関連 AS a ON e.著作_id = a.著作_id  -- noqa: ST09
    WHERE e.著作_id <> h.著作_id
    UNION ALL
    SELECT
        t.id AS 体現形_id,
        k.id AS 巻_id,
        a.id AS 関連_id,
        a.個人_id,
        a.関連指示子,
        '表現形',
        h.著作_id
    FROM 体現形 AS t
    INNER JOIN 巻 AS k ON t.巻_id = k.id
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 関連 AS a ON h.id = a.表現形_id
    UNION ALL
    SELECT
        t.id AS 体現形_id,
        k.id AS 巻_id,
        a.id AS 関連_id,
        a.個人_id,
        a.関連指示子,
        '体現形',
        h.著作_id
    FROM 体現形 AS t
    INNER JOIN 巻 AS k ON t.巻_id = k.id
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 関連 AS a ON t.id = a.体現形_id
) AS d
INNER JOIN 個人 AS p ON d.個人_id = p.id
LEFT JOIN 体現形_著者名 AS n ON d.体現形_id = n.体現形_id AND d.個人_id = n.個人_id;

COMMENT ON COLUMN 体現形_関連.関連_id IS
'The 関連 row the credit comes from, so credits can be put in the order they were recorded
(show-creators D2)';

--
-- manifestation_creators: who a volume's creators are, and in what order (D2).
--

CREATE VIEW manifestation_creators WITH (security_invoker = true) AS
SELECT
    p.体現形_id,
    jsonb_agg(jsonb_build_object('name', p.著者名, 'reading', p.読み) ORDER BY p.place) AS creators
FROM (
    -- One row per 個人, at the place of the first of their credits.
    SELECT
        r.体現形_id,
        r.個人_id,
        r.著者名,
        r.読み,
        min(ARRAY[
            CASE r.came_from WHEN '著作' THEN 1 WHEN '体現形' THEN 2 WHEN '表現形' THEN 3 ELSE 4 END,
            r.関連_id
        ]) AS place
    FROM 体現形_関連 AS r
    WHERE r.関連指示子 NOT IN ('装丁者', 'レタラー')
    GROUP BY r.体現形_id, r.個人_id, r.著者名, r.読み
) AS p
GROUP BY p.体現形_id;

COMMENT ON VIEW manifestation_creators IS
'Each 体現形''s creators as one JSON array of {name, reading}, for display: a 個人 once whatever
roles they hold, under the printed name or else the 優先名称 (体現形_関連), and never one credited
only as 装丁者 or レタラー. Credits on the 著作 come first, then on the 体現形, on the 表現形 and on
the 著作 in the contents, each in the order recorded. A 体現形 with none has no row. Runs with the
caller''s rights (catalog/credits: A volume''s creators for display; show-creators D2)';
COMMENT ON COLUMN manifestation_creators.creators IS
'[{name, reading}] in display order. A 優先名称 and its reading keep the 「姓, 名」 comma of the
authority form (ADR-009 §3); the app removes it';

-- Default privileges gave more. The worker reads no credits.
REVOKE ALL ON manifestation_creators FROM anon, authenticated, discovery_worker;
GRANT SELECT ON manifestation_creators TO authenticated;

--
-- The listings (D1). shop_pending_copy keeps shop_copy's columns, in order.
--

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
    t."書籍JANコード",
    coalesce(cr.creators, '[]') AS creators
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
LEFT JOIN manifestation_creators AS cr ON s.体現形_id = cr.体現形_id
WHERE c.status IN ('research', 'queued', 'want', 'in cart', 'out of print');

COMMENT ON COLUMN shop_copy.creators IS
'The 体現形''s creators, [{name, reading}] as manifestation_creators has them; empty when none (show-creators D1)';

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
    t."書籍JANコード",
    coalesce(cr.creators, '[]') AS creators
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
LEFT JOIN manifestation_creators AS cr ON s.体現形_id = cr.体現形_id
WHERE c.status = 'pending' AND s.isbn IS NOT NULL;

COMMENT ON COLUMN shop_pending_copy.creators IS
'The 体現形''s creators, [{name, reading}] as manifestation_creators has them; empty when none (show-creators D1)';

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
    s.著作_id,
    cv.image_path AS cover_path,
    coalesce(mk.image_path, pm.image_path) AS mark_path,
    coalesce(mk.image_mime, pm.image_mime) AS mark_mime,
    coalesce(cr.creators, '[]') AS creators
FROM 体現形_一覧 AS s
INNER JOIN 体現形 AS t ON s.体現形_id = t.id
LEFT JOIN 書影 AS cv ON s.体現形_id = cv.体現形_id AND cv.is_main
LEFT JOIN 体現形_実効_結合商標 AS em ON t.id = em.体現形_id
LEFT JOIN 結合商標 AS mk ON em.結合商標_id = mk.id
LEFT JOIN LATERAL (
    SELECT
        q.image_path,
        q.image_mime
    FROM 結合商標 AS q
    WHERE q.出版社_id = t.出版社_id
    ORDER BY q.display_order, q.id
    LIMIT 1
) AS pm ON true
LEFT JOIN manifestation_creators AS cr ON s.体現形_id = cr.体現形_id
WHERE
    s.isbn IS NOT NULL
    OR t."書籍JANコード" LIKE '491%'
    OR EXISTS (
        SELECT 1
        FROM 個別資料 AS c
        WHERE c.体現形_id = s.体現形_id
    );

COMMENT ON COLUMN isbn_holding.creators IS
'The 体現形''s creators, [{name, reading}] as manifestation_creators has them; empty when none (show-creators D1)';

CREATE OR REPLACE VIEW discovery_candidates WITH (security_invoker = true) AS
SELECT
    c.id AS 個別資料_id,
    t.id AS 体現形_id,
    w.title AS 著作の優先タイトル,
    k.edition_type,
    k.巻次,
    t.release_date,
    p.native_name AS 出版社,
    t.isbn,
    c.created_at,
    h.著作_id,
    m.シリーズ_id,
    sr.name AS シリーズ,
    cv.image_path AS cover_path,
    coalesce(mk.image_path, pm.image_path) AS mark_path,
    coalesce(mk.image_mime, pm.image_mime) AS mark_mime,
    coalesce(tm.term_ids, '{}') AS term_ids,
    coalesce(cr.creators, '[]') AS creators
FROM 個別資料 AS c
INNER JOIN 体現形 AS t ON c.体現形_id = t.id
INNER JOIN 巻 AS k ON t.巻_id = k.id
INNER JOIN 表現形 AS h ON k.表現形_id = h.id
INNER JOIN 著作 AS w ON h.著作_id = w.id
INNER JOIN 出版社 AS p ON t.出版社_id = p.id
LEFT JOIN 体現形_シリーズ AS m ON t.id = m.体現形_id
LEFT JOIN シリーズ AS sr ON m.シリーズ_id = sr.id
LEFT JOIN 書影 AS cv ON t.id = cv.体現形_id AND cv.is_main
LEFT JOIN (  -- noqa: ST05
    -- Once per 巻, as shop_copy does: 巻_実効_統制語 is costly to evaluate.
    SELECT
        e.巻_id,
        array_agg(DISTINCT e.統制語_id ORDER BY e.統制語_id) AS term_ids
    FROM 巻_実効_統制語 AS e
    GROUP BY e.巻_id
) AS tm ON k.id = tm.巻_id
LEFT JOIN 体現形_実効_結合商標 AS em ON t.id = em.体現形_id
LEFT JOIN 結合商標 AS mk ON em.結合商標_id = mk.id
LEFT JOIN LATERAL (
    SELECT
        q.image_path,
        q.image_mime
    FROM 結合商標 AS q
    WHERE q.出版社_id = t.出版社_id
    ORDER BY q.display_order, q.id
    LIMIT 1
) AS pm ON true
LEFT JOIN manifestation_creators AS cr ON t.id = cr.体現形_id
WHERE c.status = 'pending' AND NOT is_loaded_manifestation(t.id)
ORDER BY c.created_at DESC, c.id DESC;

COMMENT ON COLUMN discovery_candidates.creators IS
'The 体現形''s creators, [{name, reading}] as manifestation_creators has them; empty when none (show-creators D1)';

--
-- isbn_lookup: the creators of a scanned volume, online.
--

DROP FUNCTION isbn_lookup(text);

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
    著作の優先タイトル text,
    シリーズ text,
    シリーズ内番号 text,
    出版社 text,
    出版者 text,
    キャリア種別 キャリア種別,
    成年コミック boolean,
    個別資料_id integer[],
    item_statuses item_status[],
    cover_path text,
    mark_path text,
    mark_mime text,
    creators jsonb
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
        s.著作の優先タイトル,
        s.シリーズ,
        s.シリーズ内番号,
        s.出版社,
        s.出版者,
        s.キャリア種別,
        s.成年コミック,
        coalesce(array_agg(c.id ORDER BY c.id) FILTER (WHERE c.id IS NOT NULL), '{}'),
        coalesce(array_agg(c.status ORDER BY c.id) FILTER (WHERE c.id IS NOT NULL), '{}'),
        cv.image_path,
        coalesce(mk.image_path, pm.image_path),
        coalesce(mk.image_mime, pm.image_mime),
        coalesce(
            (SELECT cr.creators FROM manifestation_creators AS cr WHERE cr.体現形_id = s.体現形_id), '[]'
        )
    FROM 体現形_一覧 AS s
    LEFT JOIN 個別資料 AS c ON s.体現形_id = c.体現形_id
    LEFT JOIN 書影 AS cv ON s.体現形_id = cv.体現形_id AND cv.is_main
    LEFT JOIN 体現形_実効_結合商標 AS em ON s.体現形_id = em.体現形_id
    LEFT JOIN 結合商標 AS mk ON em.結合商標_id = mk.id
    LEFT JOIN LATERAL (
        SELECT
            q.image_path,
            q.image_mime
        FROM 結合商標 AS q
        WHERE q.出版社_id = s.出版社_id
        ORDER BY q.display_order, q.id
        LIMIT 1
    ) AS pm ON true
    WHERE s.isbn = code
    GROUP BY
        s.体現形_id, s.isbn, s.巻_id, s.巻次, s.版表示, s.edition_type, s.表現形_id, s.language,
        s.著作_id, s.著作の優先タイトル, s.シリーズ, s.シリーズ内番号, s.出版社, s.出版者, s.キャリア種別,
        s.成年コミック, cv.image_path, mk.image_path, pm.image_path, mk.image_mime, pm.image_mime;
END;
$$;

COMMENT ON FUNCTION isbn_lookup(text) IS
'Normalizes a scanned or typed ISBN and returns the matching 体現形 with its 版表示 and its '
'巻, 表現形 and 著作 ids: one row per 体現形, its 個別資料 as arrays (個別資料_id, '
'item_statuses; empty when none), and its main 書影 and effective 結合商標 as shop_copy has them '
'(cover_path, mark_path, mark_mime; triage-layout D8), and its creators as manifestation_creators '
'has them (creators; show-creators D1). A 192… code raises 22023 with DETAIL '
'price_barcode; any other invalid input raises 22023; NULL returns no rows';

REVOKE ALL ON FUNCTION isbn_lookup(text) FROM public, anon;
GRANT EXECUTE ON FUNCTION isbn_lookup(text) TO authenticated, discovery_worker, service_role;
