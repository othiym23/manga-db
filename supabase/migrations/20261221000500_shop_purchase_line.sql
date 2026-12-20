-- shop-purchase-list: a read view of every purchase line, for the shop app's
-- purchase list (change shop-purchase-list, design D2; spec catalog/purchases;
-- task 2.2). It stores nothing and changes no table.

-- Every join is to a table with at most one row per line, or to a parent by
-- its primary key, plus one grouped subquery for the discounts, so a line is
-- never repeated. 体現形_一覧 is not used: its シリーズ join would repeat one.
CREATE VIEW shop_purchase_line WITH (security_invoker = true) AS
SELECT
    l.id AS purchase_line_id,
    l.購入_id,
    l.line_number,
    l.currency,
    l.price,
    (
        SELECT coalesce(sum(d.amount), 0)
        FROM purchase_line_discount AS d
        WHERE d.purchase_line_id = l.id
    ) AS discount,
    CASE
        WHEN pi.purchase_line_id IS NOT NULL THEN 'copy'
        WHEN sap.purchase_line_id IS NOT NULL THEN 'add'
        ELSE u.kind::text
    END AS kind,
    CASE
        WHEN pi.purchase_line_id IS NOT NULL THEN coalesce(w.title, dj.title)
        WHEN sap.purchase_line_id IS NOT NULL THEN coalesce(sa.title, saf.title)
        ELSE u.label
    END AS title,
    k.巻次,
    pub.native_name AS 出版社,
    u.code,
    u.quantity,
    pi.個別資料_id,
    coalesce(m.isbn, sa.isbn) AS isbn,
    c.status,
    ps.status AS prior_status
FROM purchase_line AS l
LEFT JOIN purchase_item AS pi ON l.id = pi.purchase_line_id
LEFT JOIN 個別資料 AS c ON pi.個別資料_id = c.id
LEFT JOIN 体現形 AS m ON c.体現形_id = m.id
LEFT JOIN 巻 AS k ON m.巻_id = k.id
LEFT JOIN 表現形 AS e ON k.表現形_id = e.id
LEFT JOIN 著作 AS w ON e.著作_id = w.id
LEFT JOIN 出版社 AS pub ON m.出版社_id = pub.id
LEFT JOIN 同人誌 AS dj ON c.同人誌_id = dj.id
LEFT JOIN shop_add_purchase AS sap ON l.id = sap.purchase_line_id
LEFT JOIN shop_add AS sa ON sap.shop_add_id = sa.id
LEFT JOIN shop_add_found AS saf ON sa.id = saf.shop_add_id
LEFT JOIN purchase_line_uncatalogued AS u ON l.id = u.purchase_line_id
LEFT JOIN purchase_line_prior_status AS ps ON l.id = ps.purchase_line_id;

COMMENT ON VIEW shop_purchase_line IS
'One row per purchase_line, for the shop app''s purchase list: its 購入, line number, currency,
price (NULL: not entered) and the sum of its discounts; its kind (copy, add, or the
uncatalogued_kind); its title (the copy''s 著作 or 同人誌, the add''s title, or the line''s label),
巻次 and 出版社; an uncatalogued line''s code and quantity; and a copy''s 個別資料_id, ISBN, status
now and status before the purchase (NULL: not captured). Read it ORDER BY 購入_id, line_number
(spec catalog/purchases; change shop-purchase-list, design D2)';

REVOKE ALL ON shop_purchase_line FROM anon, authenticated, discovery_worker;
GRANT SELECT ON shop_purchase_line TO authenticated, service_role;
