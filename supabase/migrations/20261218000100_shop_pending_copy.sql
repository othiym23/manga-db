-- shopping-pwa: the pending copies, for an offline scan result (change
-- shopping-pwa, design D17, #278). shop_copy leaves `pending` out, so the
-- lists, the counts and the image cache never see these copies; the PWA syncs
-- this view as a separate snapshot source and reads it only to give a scanned
-- or typed ISBN's pending copies their cards, so one can go in the cart
-- offline as it can online (from isbn_lookup).

-- shop_copy's body with its status filter changed to pending, and only copies
-- with an ISBN (a scan needs one). Its columns are shop_copy's, in order
-- (checked by supabase/tests/320_shop_views.test.sql), so a row put in the cart
-- joins the device's shop_copy as it is.
CREATE VIEW shop_pending_copy WITH (security_invoker = true) AS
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
WHERE c.status = 'pending' AND s.isbn IS NOT NULL;

COMMENT ON VIEW shop_pending_copy IS
'The pending copies that have an ISBN, with shop_copy''s columns in shop_copy''s order. shop_copy
leaves pending out, so they are on no list; the PWA reads this view only to show a scanned
ISBN''s pending copies as cards offline, so one can go in the cart (change shopping-pwa D17).
Keep its body in step with shop_copy. Runs with the caller''s rights (change shopping-pwa D10)';

-- Default privileges gave anon, authenticated and the worker everything; the
-- owner's aal2 RLS on the tables underneath applies (security_invoker).
REVOKE ALL ON shop_pending_copy FROM anon, authenticated, discovery_worker;
GRANT SELECT ON shop_pending_copy TO authenticated;
