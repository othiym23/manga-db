-- triage-layout: 新刊's candidates and an owned scan result carry what the
-- shop's cards show (change triage-layout, design D3 and D8; specs
-- client/triage-page, "The page lists discovered copies after a second
-- factor", "新刊 shows its kinds apart", "Yuri candidates can come first", and
-- client/shopping-pwa, "An owned result shows its cover and mark").
--
-- Every view keeps its columns in their places, with the new ones appended
-- (CREATE OR REPLACE VIEW). isbn_lookup's return type grows, so it is dropped
-- and created again in this transaction, and its grants are re-stated.
-- PostgREST returns its rows as JSON objects, so a shop still cached on a
-- phone reads the old keys and ignores the new ones.

--
-- discovery_candidates: 著作, シリーズ, main 書影, effective mark and terms,
-- joined as shop_copy joins them.
--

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
    coalesce(tm.term_ids, '{}') AS term_ids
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
WHERE c.status = 'pending' AND NOT is_loaded_manifestation(t.id)
ORDER BY c.created_at DESC, c.id DESC;

COMMENT ON VIEW discovery_candidates IS
'Pending 個別資料 whose 体現形 was not loaded from Airtable, newest first: what
discovery added, for the owner to triage by changing the copy''s status or
deleting it, with its 著作, シリーズ, main 書影, effective mark and effective terms
(spec ingestion/discovery; design D12; triage-layout D8)';
COMMENT ON COLUMN discovery_candidates.著作_id IS
'The 体現形''s 著作, so the client can fold a work''s candidates (triage-layout D6)';
COMMENT ON COLUMN discovery_candidates.シリーズ_id IS 'The 体現形''s シリーズ (体現形_シリーズ); NULL when none';
COMMENT ON COLUMN discovery_candidates.シリーズ IS 'The シリーズ''s name; NULL when none';
COMMENT ON COLUMN discovery_candidates.cover_path IS
'image_path of the 体現形''s main 書影 in bucket cover_image, as shop_copy.cover_path; NULL when none (triage-layout D8)';
COMMENT ON COLUMN discovery_candidates.mark_path IS
'image_path of the effective 結合商標 in bucket composite_mark, as shop_copy.mark_path: the シリーズ
mark, else the 出版社 mark (also when the シリーズ has none); NULL when neither exists (triage-layout D8)';
COMMENT ON COLUMN discovery_candidates.mark_mime IS 'image_mime of mark_path (triage-layout D8)';
COMMENT ON COLUMN discovery_candidates.term_ids IS
'統制語 ids effective on the candidate''s 巻 (巻_実効_統制語), as shop_copy.term_ids, so a シリーズ
default counts; empty when none (triage-layout D7)';

-- Default privileges: authenticated may read it like the other views; anon
-- gets nothing. The worker does not triage.
REVOKE ALL ON discovery_candidates FROM anon, discovery_worker;

--
-- isbn_holding: the cover and mark of an owned result, offline (D9).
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
    s.著作_id,
    cv.image_path AS cover_path,
    coalesce(mk.image_path, pm.image_path) AS mark_path,
    coalesce(mk.image_mime, pm.image_mime) AS mark_mime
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
WHERE
    s.isbn IS NOT NULL
    OR t."書籍JANコード" LIKE '491%'
    OR EXISTS (
        SELECT 1
        FROM 個別資料 AS c
        WHERE c.体現形_id = s.体現形_id
    );

COMMENT ON COLUMN isbn_holding.cover_path IS
'image_path of the 体現形''s main 書影 in bucket cover_image, as shop_copy.cover_path; NULL when none (triage-layout D8)';
COMMENT ON COLUMN isbn_holding.mark_path IS
'image_path of the effective 結合商標 in bucket composite_mark, as shop_copy.mark_path: the シリーズ
mark, else the 出版社 mark (also when the シリーズ has none); NULL when neither exists (triage-layout D8)';
COMMENT ON COLUMN isbn_holding.mark_mime IS 'image_mime of mark_path (triage-layout D8)';

COMMENT ON VIEW isbn_holding IS
'One row per 体現形 that has an ISBN, a magazine issue''s 491 code, or any copy, with the status of
each copy (empty: none owned or wanted), and its main 書影 and effective 結合商標 (cover_path,
mark_path, mark_mime; triage-layout D8, D9). The offline answer to a scan: by isbn, or by
書籍JANコード for a magazine issue, so a catalogued issue with no copy still answers; a 体現形
with copies but neither code is here for title search. Runs with the caller''s rights (change
shopping-pwa D10; shop-magazines design D9)';

--
-- shop_add_state: when an add settled (D3; owner, Gate 3: 登録済み settles).
--

CREATE OR REPLACE VIEW shop_add_state WITH (security_invoker = true) AS
SELECT
    a.id AS shop_add_id,
    a.op_id,
    a.isbn,
    a.title,
    a.note,
    a.created_at,
    CASE
        WHEN d.shop_add_id IS NOT NULL THEN 'added'
        WHEN w.shop_add_id IS NOT NULL THEN 'withdrawn'
        WHEN k.shop_add_id IS NOT NULL THEN 'kept'
        ELSE 'queued'
    END AS state,
    coalesce(k.reason, w.kept_reason) AS reason,
    CASE WHEN k.shop_add_id IS NOT NULL THEN k.detail ELSE w.kept_detail END AS detail,
    d.個別資料_id,
    l.購入_id,
    a.copy_status,
    CASE WHEN k.reason = 'not_found' THEN k.modified_at + add_retry_interval() END AS next_retry_at,
    (
        SELECT
            jsonb_agg(
                jsonb_build_object('出版社_id', q.id, 'native_name', q.native_name)
                ORDER BY q.native_name, q.id
            )
        FROM shop_add_kept_publisher AS kp
        INNER JOIN 出版社 AS q ON kp.出版社_id = q.id
        WHERE kp.shop_add_id = a.id
    ) AS publishers,
    (
        SELECT
            jsonb_build_object(
                'title', f.title, 'creators', to_jsonb(f.creators), '出版者', f.出版者
            )
        FROM shop_add_found AS f
        WHERE f.shop_add_id = a.id
    ) AS found,
    (
        SELECT
            jsonb_build_object(
                'id', v.id,
                'name', v.name,
                'suggested', (
                    SELECT jsonb_build_object('出版社_id', q.id, 'native_name', q.native_name)
                    FROM publisher_variant_suggestion AS s
                    INNER JOIN 出版社 AS q ON s.出版社_id = q.id
                    WHERE s.variant_id = v.id
                )
            )
        FROM shop_add_kept_variant AS kv
        INNER JOIN publisher_variant AS v ON kv.variant_id = v.id
        WHERE kv.shop_add_id = a.id
    ) AS variant,
    coalesce(
        (
            SELECT jsonb_build_object('kind', 'new', 'title', nw.title, '巻次', nw.巻次)
            FROM shop_add_new_work AS nw
            WHERE nw.shop_add_id = a.id
        ),
        (
            SELECT jsonb_build_object('kind', 'separate')
            FROM shop_add_separate_work AS sw
            WHERE sw.shop_add_id = a.id
        ),
        (
            SELECT
                jsonb_build_object(
                    'kind', 'run', '著作_id', rc.著作_id, 'edition_type', rc.edition_type,
                    '巻次', rv.巻次
                )
            FROM shop_add_run_choice AS rc
            LEFT JOIN shop_add_run_volume AS rv ON rc.shop_add_id = rv.shop_add_id
            WHERE rc.shop_add_id = a.id
        )
    ) AS work_choice,
    coalesce((
        SELECT array_agg(o.offer ORDER BY o.n)
        FROM unnest(kept_add_offers(k.reason, k.detail)) WITH ORDINALITY AS o (offer, n)
        WHERE o.offer NOT IN ('make', 'new') OR a.isbn LIKE '9784%'
    ), '{}') AS offers,
    d.shop_add_id IS NOT NULL AND EXISTS (
        SELECT 1
        FROM release_awaiting_ndl AS m
        INNER JOIN 体現形 AS t ON m.体現形_id = t.id
        WHERE t.isbn = a.isbn
    ) AS awaiting_ndl,
    coalesce((
        SELECT jsonb_agg(jsonb_build_object('kind', aw.kind, 'detail', aw.detail) ORDER BY aw.kind)
        FROM shop_add_warning AS aw
        WHERE aw.shop_add_id = a.id
    ), '[]') AS warnings,
    coalesce(
        d.created_at, w.created_at, CASE WHEN k.reason = 'already_tracked' THEN k.created_at END
    ) AS settled_at
FROM shop_add AS a
LEFT JOIN shop_add_added AS d ON a.id = d.shop_add_id
LEFT JOIN shop_add_kept AS k ON a.id = k.shop_add_id
LEFT JOIN shop_add_withdrawn AS w ON a.id = w.shop_add_id
LEFT JOIN shop_add_purchase AS p ON a.id = p.shop_add_id
LEFT JOIN purchase_line AS l ON p.purchase_line_id = l.id;

COMMENT ON COLUMN shop_add_state.settled_at IS
'When the add settled: the created_at of its shop_add_added or shop_add_withdrawn row, or of its
shop_add_kept row when kept as already_tracked; not the add''s modified_at, which a later warning
moves. NULL while queued or kept for another reason (triage-layout D3)';

COMMENT ON VIEW shop_add_state IS
'Each add with its state: added (a copy), withdrawn (the owner gave up), kept (with a reason), or
queued (none); the status its copy gets; the purchase it was bought in, if any; for a not_found
add, when it is next looked up (next_retry_at); the 出版社 a kept add matched, by name
(publishers); the record its last keep read, as {title, creators, 出版者} (found; D1 of
shop-adds-polish); the variant a kept add names, as {id, name, suggested: {出版社_id, native_name} |
null} (variant); the owner''s work choice, as {kind: new, title, 巻次}, {kind: separate} or {kind:
run, 著作_id, edition_type, 巻次 | null} (work_choice; at most one exists); the actions a kept add
offers besides retry and withdraw, kept_add_offers with make and new only for an ISBN beginning
9784 (offers; empty unless kept); whether an added add''s 体現形 (the one holding its ISBN) awaits
NDL (awaiting_ndl); its warnings, as [{kind, detail}] by kind (warnings; empty when none); and when
it settled (settled_at; triage-layout D3). A withdrawn add keeps the reason it was kept for. Runs
with the caller''s rights (spec catalog/volume-drafts; D3, D5, D6, D17 of kept-add-actions; D3 of
kept-add-new-work)';

--
-- isbn_lookup: the cover and mark of an owned result, online (D9).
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
    mark_mime text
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
        coalesce(mk.image_mime, pm.image_mime)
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
'(cover_path, mark_path, mark_mime; triage-layout D8). A 192… code raises 22023 with DETAIL '
'price_barcode; any other invalid input raises 22023; NULL returns no rows';

REVOKE ALL ON FUNCTION isbn_lookup(text) FROM public, anon;
GRANT EXECUTE ON FUNCTION isbn_lookup(text) TO authenticated, discovery_worker, service_role;

-- magazine_code_lookup's comment said isbn_lookup's return type "cannot grow
-- without breaking a cached shop"; it grew above (D8): PostgREST answers in
-- JSON, so new keys are ignored by an older shop.
COMMENT ON FUNCTION magazine_code_lookup(text) IS
'Looks up a magazine issue by its 491 code: isbn_lookup''s columns as shop-magazines made it
(書籍JANコード for normalized_isbn) plus catalogued, the reading (雑誌コード, 月号, year,
year_inferred) and creatable. Rows, in order: (1) each 体現形 holding the code, read in its own
decade (magazine_issue), so two issues ten years apart both appear; (2) when the code reads a 月号
and a year of a magazine whose 本誌 code it is (著作_雑誌コード), that magazine''s Japanese 雑誌 巻
whose 巻次 is the fixed form (2027年1月号) and its 冊子 体現形 holding no code, catalogued; (3)
otherwise, when no row above is of the year read, one uncatalogued row: the magazine''s 著作_id and
title, the reading, and creatable, true exactly when ensure_magazine_issue would create the issue:
numbered_by_date, no 冊子 体現形 of the issue''s 巻 holding another code, and a catalogued issue to
take a 出版社 from. Else nothing (an unknown 雑誌コード, a 増刊, no 月号). A 192 code is 22023
DETAIL price_barcode; any other code that is not a valid 491 code is 22023 DETAIL invalid_code;
NULL returns no rows. A sibling of isbn_lookup, kept apart from it; isbn_lookup has since gained
cover_path, mark_path and mark_mime (triage-layout D8), which this function does not return (spec
catalog/magazines; shop-magazines design D5)';
