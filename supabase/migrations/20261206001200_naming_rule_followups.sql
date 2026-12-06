-- naming-rule-followups (#35, #38). 付与's provenance check takes the
-- PostgreSQL pattern <table>_<column>_check: it requires a 出典 (and
-- retrieved_on) on every 取込 assignment. content_coverage is recreated from its
-- 20261206000300 definition with the column's current name, 種別_統制語_id, in
-- place of the stale alias contents_type_統制語_id; its output columns are
-- unchanged.

ALTER TABLE 付与 RENAME CONSTRAINT 付与_import_provenance_check TO 付与_出典_check;

CREATE OR REPLACE VIEW content_coverage WITH (security_invoker = true) AS
WITH owned AS (
    SELECT
        e.著作_id,
        h.language,
        e.chapter_range,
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
        WHERE t.巻_id = k.id AND c.status IN ('purchased', 'shelved', 'boxed', 'stored')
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
    -- A whole work is filed under itself: owning a 短編集 owns its one-shots.
    SELECT
        o.著作_id,
        o.language,
        NULL,
        -- whole_work: a UNION branch, not a second alias.
        o.著作_id,  -- noqa: AL08
        NULL
    FROM owned AS o
    WHERE o.chapter_range IS NULL AND o.種別_統制語_id IS NULL
    UNION ALL
    SELECT
        o.著作_id,
        o.language,
        NULL,
        NULL,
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
        '{}'
    ) AS owned_whole_works,
    coalesce(
        array_agg(DISTINCT p.extra ORDER BY p.extra) FILTER (WHERE p.extra IS NOT NULL),
        '{}'
    ) AS owned_extras
FROM parts AS p
GROUP BY p.著作_id, p.language;

COMMENT ON VIEW content_coverage IS
'Per (著作, language), from 巻 with an owned 個別資料 in any edition: owned_chapters is the '
'range_agg of chapter ranges of that 著作; owned_whole_works is {著作_id} when the 著作 is '
'contained whole in an owned 巻 (a one-shot owned through a 短編集 shows on the one-shot''s '
'own row; the 短編集''s row does not list it); owned_extras the titles of unique-content '
'extras of that 著作. Apparatus never counts (spec catalog/contents)';
