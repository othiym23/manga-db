-- A copy the owner keeps after a later edition replaced it is `superseded`,
-- distinct from `duplicate` (a second copy of the same 体現形). It is owned.
-- The owned set (purchased, shelved, boxed, stored, superseded) is defined once
-- in is_owned(); the three views and duplicate_content() that each carried a
-- literal status list now call it (spec catalog/collection-model,
-- airtable-loaders).
--
-- A value added by ALTER TYPE cannot be used in the transaction that adds it,
-- so is_owned compares status::text and never mentions the new label as an
-- enum literal.

ALTER TYPE item_status ADD VALUE 'superseded' AFTER 'stored';

CREATE FUNCTION is_owned(status item_status)
RETURNS boolean
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT status::text IN ('purchased', 'shelved', 'boxed', 'stored', 'superseded')
$$;

COMMENT ON FUNCTION is_owned IS
'The owned set: purchased, shelved, boxed, stored, superseded (ADR-001 §7; airtable-loaders)';

-- Same privileges as every other function (migration 20261206001400): the
-- views call it with the caller's rights, so the signed-in roles need EXECUTE
-- and anon must not have it. Stated here because the role running the
-- migrations may not be the one whose default privileges 001400 changed.
REVOKE EXECUTE ON FUNCTION is_owned(item_status) FROM public, anon;
GRANT EXECUTE ON FUNCTION is_owned(item_status) TO authenticated, discovery_worker, service_role;

CREATE OR REPLACE VIEW edition_run_holdings WITH (security_invoker = true) AS
SELECT
    r.表現形_id,
    r.edition_type,
    r.既刊,
    count(DISTINCT k.id) FILTER (WHERE is_owned(c.status)) AS 所蔵
FROM edition_run AS r
LEFT JOIN 巻 AS k ON r.表現形_id = k.表現形_id AND r.edition_type = k.edition_type
LEFT JOIN 体現形 AS t ON k.id = t.巻_id
LEFT JOIN 個別資料 AS c ON t.id = c.体現形_id
GROUP BY r.表現形_id, r.edition_type, r.既刊;

CREATE OR REPLACE VIEW contents_unknown WITH (security_invoker = true) AS
SELECT
    k.id AS 巻_id,
    k.表現形_id,
    k.edition_type,
    k.巻次,
    h.著作_id,
    h.language
FROM 巻 AS k
INNER JOIN 表現形 AS h ON k.表現形_id = h.id
WHERE
    EXISTS (
        SELECT 1
        FROM 体現形 AS t
        INNER JOIN 個別資料 AS c ON t.id = c.体現形_id
        WHERE t.巻_id = k.id AND is_owned(c.status)
    )
    AND NOT EXISTS (
        SELECT 1 FROM 内容細目 AS e
        WHERE e.巻_id = k.id
    );

CREATE OR REPLACE VIEW content_coverage WITH (security_invoker = true) AS
WITH owned AS (
    SELECT
        e.著作_id,
        h.language,
        chapter_range(e.*) AS chapter_range,
        e.種別_統制語_id,
        e.title,
        u.counts_as_content
    FROM 内容細目 AS e
    INNER JOIN 巻 AS k ON e.巻_id = k.id
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    LEFT JOIN 統制語 AS u ON e.種別_統制語_id = u.id
    WHERE EXISTS (
        SELECT 1
        FROM 体現形 AS t
        INNER JOIN 個別資料 AS c ON t.id = c.体現形_id
        WHERE t.巻_id = k.id AND is_owned(c.status)
    )
),

parts AS (
    SELECT
        o.著作_id,
        o.language,
        o.chapter_range,
        NULL::integer AS whole_work,
        NULL::text AS extra
    FROM owned AS o
    WHERE o.chapter_range IS NOT NULL
    UNION ALL
    SELECT
        o.著作_id,
        o.language,
        NULL::int4range,
        o.著作_id AS whole_work,
        NULL::text
    FROM owned AS o
    WHERE o.chapter_range IS NULL AND o.種別_統制語_id IS NULL
    UNION ALL
    SELECT
        o.著作_id,
        o.language,
        NULL::int4range,
        NULL::integer,
        o.title
    FROM owned AS o
    WHERE o.counts_as_content
)

SELECT
    p.著作_id,
    p.language,
    coalesce(range_agg(p.chapter_range), '{}'::int4multirange) AS owned_chapters,
    coalesce(
        array_agg(DISTINCT p.whole_work ORDER BY p.whole_work) FILTER (WHERE p.whole_work IS NOT NULL),
        '{}'::integer[]
    ) AS owned_whole_works,
    coalesce(
        array_agg(DISTINCT p.extra ORDER BY p.extra) FILTER (WHERE p.extra IS NOT NULL),
        '{}'::text[]
    ) AS owned_extras
FROM parts AS p
GROUP BY p.著作_id, p.language;

CREATE OR REPLACE FUNCTION duplicate_content(体現形_id integer)
RETURNS TABLE (
    内容細目_id integer,
    already_owned boolean
)
LANGUAGE sql
STABLE
AS $$
    WITH scanned AS (
        SELECT
            t.巻_id,
            h.language
        FROM 体現形 AS t
        INNER JOIN 巻 AS k ON t.巻_id = k.id
        INNER JOIN 表現形 AS h ON k.表現形_id = h.id
        WHERE t.id = duplicate_content.体現形_id
    ),

    -- Entries of 巻 in the scanned language with an owned copy of some other
    -- 体現形: copies of the scanned 体現形 itself never count.
    owned AS (
        SELECT
            e.著作_id,
            e.chapter_range,
            e.種別_統制語_id,
            e.title,
            u.counts_as_content
        FROM 内容細目 AS e
        INNER JOIN 巻 AS k ON e.巻_id = k.id
        INNER JOIN 表現形 AS h ON k.表現形_id = h.id
        INNER JOIN scanned AS s ON h.language = s.language
        LEFT JOIN 統制語 AS u ON e.種別_統制語_id = u.id
        WHERE EXISTS (
            SELECT 1
            FROM 体現形 AS t
            INNER JOIN 個別資料 AS c ON t.id = c.体現形_id
            WHERE
                t.巻_id = k.id
                AND t.id <> duplicate_content.体現形_id
                AND is_owned(c.status)
        )
    )

    SELECT
        e.id,
        CASE
            WHEN e.chapter_range IS NOT NULL THEN coalesce(
                (SELECT range_agg(o.chapter_range) FROM owned AS o WHERE o.著作_id = e.著作_id)
                @> e.chapter_range,
                false
            )
            WHEN e.種別_統制語_id IS NOT NULL THEN
                CASE WHEN u.counts_as_content THEN EXISTS (
                    SELECT 1 FROM owned AS o
                    WHERE o.counts_as_content AND o.著作_id = e.著作_id AND o.title = e.title
                ) END
            ELSE EXISTS (
                SELECT 1 FROM owned AS o
                WHERE
                    o.chapter_range IS NULL AND o.種別_統制語_id IS NULL
                    AND o.著作_id = e.著作_id
            )
        END
    FROM scanned AS s
    INNER JOIN 内容細目 AS e ON s.巻_id = e.巻_id
    LEFT JOIN 統制語 AS u ON e.種別_統制語_id = u.id
    ORDER BY e.position
$$;
