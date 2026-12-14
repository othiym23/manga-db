-- shopping-pwa: the app's read views (change shopping-pwa, design D10; spec
-- client/shopping-pwa; task 3). The PWA syncs these two views to the device and
-- filters them offline: presets and the store filter read shop_copy, and a
-- barcode scan reads isbn_holding.

-- One row per copy the shopper can still act on in a shop: research, queued,
-- want, in cart or out of print (proxy request and ordered are filtered out
-- here). It is not built on purchase_list, which stops at ordered and so never
-- holds out of print copies; it takes purchase_list's columns from 体現形_一覧
-- the same way. term_ids and series_ids are section_purchase_list's rule as
-- arrays, so the client can test a section's ids with overlap.
CREATE VIEW shop_copy WITH (security_invoker = true) AS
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
    ) AS series_ids
FROM 個別資料 AS c
INNER JOIN 体現形_一覧 AS s ON c.体現形_id = s.体現形_id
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

COMMENT ON VIEW shop_copy IS
'Copies the shopper can still act on in a shop (status research, queued, want, in cart or out
of print), with purchase_list''s columns, the 著作 and シリーズ readings for sorting, the main
書影 path (bucket cover_image), the effective mark (体現形_実効_結合商標, else the 出版社 mark; bucket
composite_mark), term_ids (the effective terms of the 巻) and series_ids (the シリーズ of
every 体現形 of the same 巻 and 版表示): section_purchase_list''s rule as arrays, so a section
keeps a copy when term_ids or series_ids meets its ids. Runs with the caller''s rights
(change shopping-pwa D10)';
COMMENT ON COLUMN shop_copy.work_reading IS '著作.読み, for sorting; NULL when unrecorded';
COMMENT ON COLUMN shop_copy.series_reading IS 'シリーズ.読み, for sorting; NULL when unrecorded or no シリーズ';
COMMENT ON COLUMN shop_copy.cover_path IS 'image_path of the 体現形''s main 書影 in bucket cover_image; NULL when none';
COMMENT ON COLUMN shop_copy.mark_path IS
'image_path of the effective 結合商標 in bucket composite_mark: the シリーズ mark, else the 出版社 mark
(also when the シリーズ has none); NULL when neither exists';
COMMENT ON COLUMN shop_copy.mark_mime IS 'image_mime of mark_path';
COMMENT ON COLUMN shop_copy.term_ids IS '統制語 ids effective on the copy''s 巻 (巻_実効_統制語); empty when none';
COMMENT ON COLUMN shop_copy.series_ids IS
'シリーズ ids of every 体現形 of the same 巻 and 版表示 (section_purchase_list''s rule); empty when none';

-- One row per 体現形 that has an ISBN or any copy: the offline answer to a
-- scan. item_statuses lists the status of each copy, in enum order.
CREATE VIEW isbn_holding WITH (security_invoker = true) AS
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
    ) AS item_statuses
FROM 体現形_一覧 AS s
WHERE
    s.isbn IS NOT NULL
    OR EXISTS (
        SELECT 1
        FROM 個別資料 AS c
        WHERE c.体現形_id = s.体現形_id
    );

COMMENT ON VIEW isbn_holding IS
'One row per 体現形 that has an ISBN or any copy, with the status of each copy (empty: none
owned or wanted). The offline answer to a scan; a 体現形 with copies but no ISBN is here for
title search, with isbn NULL. Runs with the caller''s rights (change shopping-pwa D10)';
COMMENT ON COLUMN isbn_holding.item_statuses IS 'Status of each 個別資料 of the 体現形, in enum order; empty when none';

-- Default privileges gave anon, authenticated and the worker everything.
REVOKE ALL ON shop_copy, isbn_holding FROM anon, authenticated, discovery_worker;
GRANT SELECT ON shop_copy, isbn_holding TO authenticated;
