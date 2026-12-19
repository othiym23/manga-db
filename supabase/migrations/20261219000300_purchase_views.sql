-- receipt-details: the derived totals, a purchase's label, and the views that
-- read the receipt back (change receipt-details, design D4, D5, D7, D11; spec
-- catalog/purchases; task 4). Every value here is computed, not stored
-- (ADR-006 §6): the functions are over the row type, so PostgREST serves them
-- as computed fields, and the views store nothing.

--
-- Types
--

CREATE TYPE line_listing AS ENUM ('on_list', 'not_on_list');

COMMENT ON TYPE line_listing IS
'Whether a purchase line was on a list before it was bought (spec catalog/purchases; design D7)';

CREATE TYPE line_discovery AS ENUM ('found_before_purchase', 'not_found_before_purchase');

COMMENT ON TYPE line_discovery IS
'Whether discovery had found a purchase line''s volume before it was bought (spec
catalog/purchases; design D7)';

--
-- Derived amounts (D4, D5)
--

CREATE FUNCTION net_price(purchase_line)
RETURNS numeric
LANGUAGE sql
STABLE
AS $$
    SELECT $1.price - coalesce(
        (SELECT sum(d.amount) FROM purchase_line_discount AS d WHERE d.purchase_line_id = $1.id),
        0
    )
$$;

COMMENT ON FUNCTION net_price(purchase_line) IS
'The line''s price less its discounts, in its currency; NULL when it has no price. Computed, not
stored (ADR-006 §6; spec catalog/purchases; design D4)';

CREATE FUNCTION tax(購入)
RETURNS numeric
LANGUAGE sql
STABLE
AS $$
    SELECT sum(t.tax) FROM purchase_tax AS t WHERE t.購入_id = $1.id
$$;

COMMENT ON FUNCTION tax(購入) IS
'The sum of the receipt''s tax rows, in its currency; NULL when it has none (ADR-006 §6; spec
catalog/purchases; design D5)';

CREATE FUNCTION derived_total(購入)
RETURNS numeric
LANGUAGE sql
STABLE
AS $$
    SELECT CASE
        WHEN count(*) = 0 OR count(l.price) < count(*) THEN NULL
        WHEN $1.prices_exclude_tax AND tax($1) IS NULL THEN NULL
        ELSE sum(net_price(l))
            + CASE WHEN $1.prices_exclude_tax THEN tax($1) ELSE 0 END
            + coalesce($1.shipping, 0)
            + coalesce($1.duties, 0)
    END
    FROM purchase_line AS l
    WHERE l.購入_id = $1.id
$$;

COMMENT ON FUNCTION derived_total(購入) IS
'The receipt''s total from its parts: the lines'' net prices, plus the tax when the prices
exclude it, plus shipping and duties when set. NULL when it has no lines, a line has no price, or
the prices exclude tax and it has none, so it can be compared with the printed total (ADR-006 §6;
spec catalog/purchases; design D5)';

CREATE FUNCTION amount_paid(購入)
RETURNS numeric
LANGUAGE sql
STABLE
AS $$
    SELECT derived_total($1) - CASE WHEN $1.tax_free THEN tax($1) ELSE 0 END
$$;

COMMENT ON FUNCTION amount_paid(購入) IS
'What was paid: derived_total, less the tax when the sale was tax-free (免税: printed, not
charged); NULL when derived_total is, or when a tax-free receipt has no tax rows (ADR-006 §6; spec
catalog/purchases; design D5)';

--
-- The purchase's time on the store's clock, and its label (D11)
--

CREATE FUNCTION local_purchased_at(購入)
RETURNS timestamp
LANGUAGE sql
STABLE
AS $$
    SELECT $1.purchased_at AT TIME ZONE s.time_zone FROM 小売店 AS s WHERE s.id = $1.小売店_id
$$;

COMMENT ON FUNCTION local_purchased_at(購入) IS
'The purchase''s time on its store''s clock (the store''s time_zone); NULL when it has no time.
Editing the store''s zone moves it (ADR-006 §6; spec catalog/purchases; design D11)';

CREATE FUNCTION label(購入)
RETURNS text
LANGUAGE sql
STABLE
AS $$
    SELECT to_char(local_purchased_at($1), 'YYYY-MM-DD HH24:MI') || ' ' || s.english_name
    FROM 小売店 AS s
    WHERE s.id = $1.小売店_id
$$;

COMMENT ON FUNCTION label(購入) IS
'YYYY-MM-DD HH:MM on the store''s clock and the store''s English name, such as 2026-12-11 12:20
Kinokuniya SF; NULL when the purchase has no time (an open cart). It sorts as the purchase list
should: by local date and time, then store. Derived, never stored (ADR-006 §6; spec
catalog/purchases; design D11)';

--
-- When discovery began running (D7)
--

CREATE FUNCTION discovery_began_at()
RETURNS timestamptz
LANGUAGE sql
STABLE
AS $$
    SELECT min(r.started_at) FROM ndl_run AS r WHERE r.client = 'discover'
$$;

COMMENT ON FUNCTION discovery_began_at() IS
'The start of the discovery worker''s earliest run on record (the earliest discover ndl_run), or
NULL when there is none: a purchase after it, of an ISBN no 体現形 had, was not found by discovery
first. A clean-up of ndl_run must keep the earliest discover row, or this moves later and lines
lose their discovery fact (spec catalog/purchases; design D7)';

--
-- Why each line was bought: three facts, each a row only once established
-- (D7). Only catalogued lines have prior facts or a work row, so
-- uncatalogued lines never appear.
--

CREATE VIEW purchase_line_listing WITH (security_invoker = true) AS
SELECT
    s.purchase_line_id,
    l.購入_id,
    CASE WHEN s.status = 'pending' THEN 'not_on_list' ELSE 'on_list' END::line_listing AS listing
FROM purchase_line_prior_status AS s
INNER JOIN purchase_line AS l ON s.purchase_line_id = l.id
WHERE s.status IN ('research', 'queued', 'want', 'in cart', 'out of print', 'pending')
UNION ALL
SELECT
    k.purchase_line_id,
    l.購入_id,
    'not_on_list'::line_listing
FROM purchase_line_prior_kind AS k
INNER JOIN purchase_line AS l ON k.purchase_line_id = l.id;

COMMENT ON VIEW purchase_line_listing IS
'Was the line on a list before it was bought? on_list when the copy''s prior status was research,
queued, want, in cart or out of print; not_on_list when it was pending, or the line''s prior kind
is no_copy_to_attach or isbn_not_in_database (processed or not). No row when the line has no prior
fact (not captured) or its prior status is an owned one (a past receipt on a copy already owned).
Read from what was known before the line, never from the copy''s current status (spec
catalog/purchases; design D7)';

-- The origin rule first; the prior-kind rule only for a line the origin rule
-- gives no row, so a line never has two.
CREATE VIEW purchase_line_discovery WITH (security_invoker = true) AS
WITH by_origin AS (
    SELECT
        l.id AS purchase_line_id,
        l.購入_id,
        CASE
            WHEN o.originated_at < b.purchased_at THEN 'found_before_purchase'
            ELSE 'not_found_before_purchase'
        END::line_discovery AS discovery
    FROM purchase_line AS l
    INNER JOIN 購入 AS b ON l.購入_id = b.id
    INNER JOIN purchase_item AS i ON l.id = i.purchase_line_id
    INNER JOIN 個別資料 AS c ON i.個別資料_id = c.id
    INNER JOIN release_origin AS o ON c.体現形_id = o.体現形_id
    WHERE o.source = 'discovery' AND b.purchased_at IS NOT NULL
)

SELECT
    r.purchase_line_id,
    r.購入_id,
    r.discovery
FROM by_origin AS r
UNION ALL
SELECT
    k.purchase_line_id,
    l.購入_id,
    'not_found_before_purchase'::line_discovery
FROM purchase_line_prior_kind AS k
INNER JOIN purchase_line AS l ON k.purchase_line_id = l.id
INNER JOIN 購入 AS b ON l.購入_id = b.id
WHERE
    k.kind = 'isbn_not_in_database'
    AND b.purchased_at > discovery_began_at()
    AND NOT EXISTS (
        SELECT 1 FROM by_origin AS r
        WHERE r.purchase_line_id = k.purchase_line_id
    );

COMMENT ON VIEW purchase_line_discovery IS
'Had discovery found the line''s volume before it was bought? A row only where provenance
supports it. found_before_purchase when the copy''s 体現形 has origin discovery from before the
purchase''s time; not_found_before_purchase when from at or after it (a receipt entered late), or,
for a line the origin gives no row, when its prior kind is isbn_not_in_database (processed or not)
and the purchase was after discovery_began_at(). No row for any other line: a 体現形 loaded from
Airtable, entered by hand, made by a shop add or with no origin; an unknown ISBN bought before
discovery began; a 同人誌 copy (spec catalog/purchases, catalog/provenance; design D7, D22)';

CREATE VIEW purchase_line_why WITH (security_invoker = true) AS
SELECT
    l.id AS purchase_line_id,
    l.購入_id,
    l.line_number,
    label(b) AS label,
    local_purchased_at(b) AS local_purchased_at,
    b.小売店_id,
    i.個別資料_id,
    a.shop_add_id,
    li.listing,
    w.work,
    w.created_at AS work_recorded_at,
    d.discovery,
    o.source AS release_source
FROM purchase_line AS l
INNER JOIN 購入 AS b ON l.購入_id = b.id
LEFT JOIN purchase_item AS i ON l.id = i.purchase_line_id
LEFT JOIN shop_add_purchase AS a ON l.id = a.purchase_line_id
LEFT JOIN 個別資料 AS c ON i.個別資料_id = c.id
LEFT JOIN release_origin AS o ON c.体現形_id = o.体現形_id
LEFT JOIN purchase_line_listing AS li ON l.id = li.purchase_line_id
LEFT JOIN purchase_line_work AS w ON l.id = w.purchase_line_id
LEFT JOIN purchase_line_discovery AS d ON l.id = d.purchase_line_id
WHERE i.purchase_line_id IS NOT NULL OR a.purchase_line_id IS NOT NULL;

COMMENT ON VIEW purchase_line_why IS
'Each catalogued purchase line (a copy, or a bought add processed or not) with its three facts
left-joined for reading: listing (purchase_line_listing), work and work_recorded_at, the day the
work fact was evaluated (purchase_line_work), and discovery (purchase_line_discovery), and the
origin source of its copy''s 体現形. A NULL means no row for that fact. Not materialized; stores
nothing (spec catalog/purchases; design D7)';

CREATE VIEW purchase_line_unresolved WITH (security_invoker = true) AS
SELECT
    l.id AS purchase_line_id,
    l.購入_id,
    label(b) AS label,
    local_purchased_at(b) AS local_purchased_at,
    b.小売店_id,
    a.shop_add_id,
    CASE WHEN k.shop_add_id IS NOT NULL THEN 'kept' ELSE 'queued' END AS add_status
FROM shop_add_purchase AS a
INNER JOIN purchase_line AS l ON a.purchase_line_id = l.id
INNER JOIN 購入 AS b ON l.購入_id = b.id
LEFT JOIN shop_add_kept AS k ON a.shop_add_id = k.shop_add_id
WHERE NOT EXISTS (
    SELECT 1 FROM shop_add_added AS d
    WHERE d.shop_add_id = a.shop_add_id
);

COMMENT ON VIEW purchase_line_unresolved IS
'The lines awaiting resolution: each bought add still queued or kept, with its 購入, label, time,
store and the add''s status. Its listing and discovery facts are already in the other views; its
work fact waits for the add processor, and the line leaves this view once the add is added (spec
catalog/purchases, catalog/volume-drafts; design D7)';

--
-- The purchase list (D11) and what programs saved (D4)
--

CREATE VIEW purchase_summary WITH (security_invoker = true) AS
SELECT
    b.id,
    label(b) AS label,
    local_purchased_at(b) AS local_purchased_at,
    b.小売店_id,
    b.status,
    b.currency,
    b.total,
    t.derived_total,
    amount_paid(b) AS amount_paid,
    tax(b) AS tax,
    (
        SELECT coalesce(sum(d.amount), 0)
        FROM purchase_line_discount AS d
        INNER JOIN purchase_line AS l ON d.purchase_line_id = l.id
        WHERE l.購入_id = b.id
    ) AS discounts,
    b.settled_amount,
    b.settled_currency,
    effective_rate(b) AS effective_rate,
    (
        SELECT count(*) FROM purchase_line AS l
        WHERE l.購入_id = b.id
    )::integer AS line_count,
    (
        SELECT count(*) FROM purchase_line AS l
        WHERE l.購入_id = b.id AND l.price IS NULL
    )::integer AS unpriced_line_count,
    coalesce(b.total <> t.derived_total, false) AS total_differs
FROM 購入 AS b
-- derived_total once per row, for the column and total_differs.
CROSS JOIN LATERAL (SELECT derived_total(b) AS derived_total) AS t;  -- noqa: ST05

COMMENT ON VIEW purchase_summary IS
'One row per 購入, for Studio, SQL and the reconciliation''s read-back: its label, time on the
store''s clock, store, status and currency; the printed total beside derived_total and
amount_paid; the tax, the sum of its discounts, the settled amount and the effective rate; how many
lines it has and how many have no price; and total_differs, true when total and derived_total are
both set and differ. Read it ORDER BY label (spec catalog/purchases; design D11)';

CREATE VIEW discount_program_savings WITH (security_invoker = true) AS
WITH given AS (
    SELECT
        dp.discount_program_id,
        extract(YEAR FROM local_purchased_at(b))::integer AS year,  -- noqa: RF04
        d.currency,
        sum(d.amount) AS discounts
    FROM purchase_line_discount_program AS dp
    INNER JOIN purchase_line_discount AS d ON dp.purchase_line_discount_id = d.id
    INNER JOIN purchase_line AS l ON d.purchase_line_id = l.id
    INNER JOIN 購入 AS b ON l.購入_id = b.id
    WHERE b.purchased_at IS NOT NULL
    GROUP BY dp.discount_program_id, extract(YEAR FROM local_purchased_at(b)), d.currency
),

paid AS (
    SELECT
        f.discount_program_id,
        extract(YEAR FROM f.period_start)::integer AS year,  -- noqa: RF04
        f.currency,
        sum(f.amount) AS fees
    FROM discount_program_fee AS f
    GROUP BY f.discount_program_id, extract(YEAR FROM f.period_start), f.currency
)

SELECT
    coalesce(g.discount_program_id, p.discount_program_id) AS discount_program_id,
    coalesce(g.year, p.year) AS year,  -- noqa: RF04
    coalesce(g.currency, p.currency) AS currency,
    coalesce(g.discounts, 0) AS discounts,
    coalesce(p.fees, 0) AS fees
FROM given AS g
FULL JOIN paid AS p
    ON g.discount_program_id = p.discount_program_id AND g.year = p.year AND g.currency = p.currency;

COMMENT ON VIEW discount_program_savings IS
'Per discount program, calendar year and currency: the sum of its discounts on lines bought that
year (the year of local_purchased_at) and the sum of its fees whose period starts that year; 0
where there are none, so a year with fees and no discounts shows. A discount outside any program
is in no row (spec catalog/purchases; design D4)';

--
-- Grants. Default privileges gave the new functions to authenticated,
-- discovery_worker and service_role, and the views' default grants include
-- anon's: the functions and views are for authenticated and service_role.
-- authenticated also reads the fees, which discount_program_savings runs over
-- with the caller's rights.
--

REVOKE EXECUTE ON FUNCTION
net_price(purchase_line), tax(購入), derived_total(購入), amount_paid(購入), local_purchased_at(購入),
label(購入), discovery_began_at()
FROM PUBLIC, anon, discovery_worker;
REVOKE EXECUTE ON FUNCTION effective_rate(購入) FROM discovery_worker;
GRANT EXECUTE ON FUNCTION
net_price(purchase_line), tax(購入), derived_total(購入), amount_paid(購入), local_purchased_at(購入),
label(購入), discovery_began_at()
TO authenticated, service_role;

REVOKE ALL ON
purchase_line_listing, purchase_line_discovery, purchase_line_why, purchase_line_unresolved,
purchase_summary, discount_program_savings
FROM anon, authenticated, discovery_worker;
GRANT SELECT ON
purchase_line_listing, purchase_line_discovery, purchase_line_why, purchase_line_unresolved,
purchase_summary, discount_program_savings
TO authenticated, service_role;
GRANT SELECT ON discount_program_fee TO authenticated;
