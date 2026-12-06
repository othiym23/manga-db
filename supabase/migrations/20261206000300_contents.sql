-- Contents: 内容細目 per 巻 (chapter ranges, whole works, typed extras), 付録,
-- content coverage and gaps per 著作 and language, and the duplicate-content
-- check (spec catalog/contents; ADR-006).

--
-- Tables
--

CREATE TABLE 内容細目 (
    id serial PRIMARY KEY,
    巻_id integer NOT NULL REFERENCES 巻 (id) ON DELETE RESTRICT,
    position integer NOT NULL CHECK (position > 0),
    著作_id integer REFERENCES 著作 (id) ON DELETE RESTRICT,
    first_chapter numeric CHECK (first_chapter = trunc(first_chapter)),
    last_chapter numeric CHECK (last_chapter = trunc(last_chapter)),
    contents_type_統制語_id integer,
    contents_type_role vocabulary_role GENERATED ALWAYS AS ('contents_type'::vocabulary_role) STORED,
    title text CHECK (btrim(title) <> ''),
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (contents_type_統制語_id, contents_type_role)
    REFERENCES 統制語 (id, role) ON DELETE RESTRICT,
    CONSTRAINT 内容細目_巻_id_position_key UNIQUE (巻_id, position) DEFERRABLE INITIALLY IMMEDIATE,
    CONSTRAINT 内容細目_kind_check CHECK (
        (
            first_chapter IS NOT NULL AND last_chapter IS NOT NULL
            AND contents_type_統制語_id IS NULL AND first_chapter <= last_chapter
        )
        OR (
            first_chapter IS NULL AND last_chapter IS NULL
            AND contents_type_統制語_id IS NULL AND 著作_id IS NOT NULL
        )
        OR (
            first_chapter IS NULL AND last_chapter IS NULL
            AND contents_type_統制語_id IS NOT NULL
        )
    )
);

CREATE INDEX 内容細目_著作_id_idx ON 内容細目 (著作_id);
CREATE INDEX 内容細目_contents_type_統制語_id_idx ON 内容細目 (contents_type_統制語_id, contents_type_role);

COMMENT ON TABLE 内容細目 IS
'One contents entry of a 巻 (DC-NDL 2-29 内容細目): a chapter range, a whole work, or a typed '
'extra (spec catalog/contents)';
COMMENT ON CONSTRAINT 内容細目_kind_check ON 内容細目 IS
'Exactly one kind: chapter range (both chapters, first <= last), whole work (著作 only) or extra '
'(contents type). Nullable kind columns are the exactly-one pattern tolerated until the post-trip '
'rework (ADR-001 §4; ADR-006 §3)';
COMMENT ON COLUMN 内容細目.position IS
'Order within the 巻; the unique constraint is deferrable so entries can be reordered in one transaction';
COMMENT ON COLUMN 内容細目.著作_id IS
'Whole work: the 著作 contained. Chapter range or extra: defaults to the 巻''s 著作 (fill_内容細目)';
COMMENT ON COLUMN 内容細目.first_chapter IS
'Whole numbers only (owner decision): numeric with a trunc CHECK, because 9.5 assigned to an '
'integer column would round silently. Decimal chapters are extras titled with their number; '
'serialization parts (5.1-5.3) are recorded as their whole chapter (spec catalog/contents)';

-- Derived values are computed, not stored (ADR-006 §1): chapter_range is a
-- function on the row, so e.chapter_range reads like a column and PostgREST
-- exposes it as a computed field.
CREATE FUNCTION chapter_range(内容細目)
RETURNS int4range
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT CASE
        WHEN $1.first_chapter <= $1.last_chapter
            THEN int4range($1.first_chapter::integer, $1.last_chapter::integer, '[]')
    END
$$;

COMMENT ON FUNCTION chapter_range(内容細目) IS
'[first, last] of a chapter-range entry as an int4range, which Postgres represents as '
'[first, last + 1), so 1-9 and 10-18 merge in range_agg; NULL for other entries. Computed, '
'not stored (ADR-006 §1)';
COMMENT ON COLUMN 内容細目.contents_type_role IS
'Always contents_type: with the composite FK, admits only 統制語 of that role. A constant '
'(generated) discriminator, owner-approved (ADR-006 §7; 2026-12-05: declarative constraints '
'over triggers); not an FD: line, as the harness cannot express an empty determinant';
COMMENT ON COLUMN 内容細目.title IS
'Extra: as printed, or descriptive. Extras match across editions by (著作_id, title). Required '
'unless the contents type is apparatus (fill_内容細目)';

CREATE TABLE 付録 (
    体現形_id integer NOT NULL REFERENCES 体現形 (id) ON DELETE RESTRICT,
    accompanies_体現形_id integer NOT NULL REFERENCES 体現形 (id) ON DELETE RESTRICT,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (体現形_id, accompanies_体現形_id),
    CONSTRAINT 付録_not_self_check CHECK (体現形_id <> accompanies_体現形_id)
);

CREATE INDEX 付録_accompanies_体現形_id_idx ON 付録 (accompanies_体現形_id);

COMMENT ON TABLE 付録 IS
'体現形_id is a 付録 (bonus, such as a shop 小冊子) of accompanies_体現形_id (NCR2018 C.1.1.4, '
'C.1.3.4). The bonus is its own 巻 in a chapbook run, with its own 個別資料, so it never counts '
'toward the main run''s 所持';

CREATE TRIGGER set_内容細目_modified_at BEFORE UPDATE ON 内容細目
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_付録_modified_at BEFORE UPDATE ON 付録
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- Entry rules that need other tables
--

CREATE FUNCTION fill_内容細目()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    -- A chapter range or an extra belongs to the 巻's own 著作 unless given.
    IF NEW.著作_id IS NULL AND (
        NEW.first_chapter IS NOT NULL
        OR NEW.last_chapter IS NOT NULL
        OR NEW.contents_type_統制語_id IS NOT NULL
    ) THEN
        SELECT h.著作_id INTO NEW.著作_id
        FROM 巻 AS k
        INNER JOIN 表現形 AS h ON k.表現形_id = h.id
        WHERE k.id = NEW.巻_id;
    END IF;

    IF NEW.contents_type_統制語_id IS NOT NULL AND NEW.title IS NULL AND EXISTS (
        SELECT 1 FROM 統制語 AS u
        WHERE u.id = NEW.contents_type_統制語_id AND u.counts_as_content
    ) THEN
        RAISE EXCEPTION 'contents entry: an extra whose type counts as content needs a title'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

COMMENT ON FUNCTION fill_内容細目() IS
'Defaults 著作_id of a chapter range or extra to the 巻''s 著作 (a column default cannot read '
'another table), and raises 23514 for an untitled extra whose type counts as content';

CREATE TRIGGER fill_内容細目 BEFORE INSERT OR UPDATE ON 内容細目
FOR EACH ROW EXECUTE FUNCTION fill_内容細目();

-- Making a type count as content would leave its untitled extras unmatchable.
CREATE FUNCTION check_統制語_counts_as_content()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.counts_as_content AND EXISTS (
        SELECT 1 FROM 内容細目 AS e
        WHERE e.contents_type_統制語_id = NEW.id AND e.title IS NULL
    ) THEN
        RAISE EXCEPTION
            'contents type %: untitled extras use it, so it cannot count as content; title them first',
            NEW.label
            USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER check_統制語_counts_as_content AFTER UPDATE OF counts_as_content ON 統制語
DEFERRABLE INITIALLY IMMEDIATE
FOR EACH ROW EXECUTE FUNCTION check_統制語_counts_as_content();

--
-- Views. All run with the caller's rights (security_invoker).
--

-- Owned entries: entries of 巻 with a copy in an owned status, in the 巻's language.
CREATE VIEW content_coverage WITH (security_invoker = true) AS
WITH owned AS (
    SELECT
        e.著作_id,
        h.language,
        e.chapter_range,
        e.contents_type_統制語_id,
        e.title,
        u.counts_as_content
    FROM 内容細目 AS e
    INNER JOIN 巻 AS k ON e.巻_id = k.id
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    LEFT JOIN 統制語 AS u ON e.contents_type_統制語_id = u.id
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
    WHERE o.chapter_range IS NULL AND o.contents_type_統制語_id IS NULL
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
'contained whole in an owned 巻 (a one-shot owned through a 短編集 shows on the one-shot''s own '
'row; the 短編集''s row does not list it); owned_extras the titles of unique-content extras of '
'that 著作. Apparatus never counts (spec catalog/contents)';

CREATE VIEW contents_unknown WITH (security_invoker = true) AS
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
        WHERE t.巻_id = k.id AND c.status IN ('purchased', 'shelved', 'boxed', 'stored')
    )
    AND NOT EXISTS (
        SELECT 1 FROM 内容細目 AS e
        WHERE e.巻_id = k.id
    );

COMMENT ON VIEW contents_unknown IS
'Owned 巻 with no contents entries: their contents are unknown, not missing; coverage falls '
'back to run_所持 for them (spec catalog/contents)';

-- Known content, from every 巻 in any language, minus owned content per language.
CREATE VIEW content_gaps WITH (security_invoker = true) AS
WITH entries AS (
    SELECT
        e.著作_id,
        h.language,
        e.chapter_range,
        e.title,
        u.counts_as_content,
        e.chapter_range IS NULL AND e.contents_type_統制語_id IS NULL AS is_whole_work
    FROM 内容細目 AS e
    INNER JOIN 巻 AS k ON e.巻_id = k.id
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    LEFT JOIN 統制語 AS u ON e.contents_type_統制語_id = u.id
),

-- Every (著作, language) with an entry, or with an owned 巻 whose contents are unknown.
pairs AS (
    SELECT
        n.著作_id,
        n.language
    FROM entries AS n
    UNION
    SELECT
        u.著作_id,
        u.language
    FROM contents_unknown AS u
),

known_chapters AS (
    SELECT
        n.著作_id,
        range_agg(n.chapter_range) AS chapters
    FROM entries AS n
    WHERE n.chapter_range IS NOT NULL
    GROUP BY n.著作_id
),

-- Extras vary between translations, so they are known per language only.
known_extras AS (
    SELECT DISTINCT
        n.著作_id,
        n.language,
        n.title
    FROM entries AS n
    WHERE n.counts_as_content
),

known_whole_works AS (
    SELECT DISTINCT n.著作_id
    FROM entries AS n
    WHERE n.is_whole_work
)

SELECT
    p.著作_id,
    p.language,
    coalesce(kc.chapters, '{}'::int4multirange)
    - coalesce(c.owned_chapters, '{}'::int4multirange) AS missing_chapters,
    CASE
        WHEN
            kw.著作_id IS NOT NULL
            AND NOT p.著作_id = ANY(coalesce(c.owned_whole_works, '{}'))
            THEN ARRAY[p.著作_id]
        ELSE '{}'::integer[]
    END AS missing_whole_works,
    coalesce(
        (
            SELECT array_agg(x.title ORDER BY x.title)
            FROM known_extras AS x
            WHERE
                x.著作_id = p.著作_id
                AND x.language = p.language
                AND NOT x.title = ANY(coalesce(c.owned_extras, '{}'))
        ),
        '{}'
    ) AS missing_extras,
    coalesce(
        (
            SELECT array_agg(u.巻_id ORDER BY u.巻_id)
            FROM contents_unknown AS u
            WHERE u.著作_id = p.著作_id AND u.language = p.language
        ),
        '{}'
    ) AS contents_unknown_巻
FROM pairs AS p
LEFT JOIN known_chapters AS kc ON p.著作_id = kc.著作_id
LEFT JOIN known_whole_works AS kw ON p.著作_id = kw.著作_id
LEFT JOIN content_coverage AS c ON p.著作_id = c.著作_id AND p.language = c.language;

COMMENT ON VIEW content_gaps IS
'Per (著作, language) with any entry in that language, or an owned 巻 of unknown contents: '
'missing_chapters = range_agg of the 著作''s chapter ranges in every 巻, any language, minus '
'owned_chapters in this language; missing_whole_works = {著作_id} when the 著作 is contained '
'whole in any 巻, any language, but not owned whole in this language; missing_extras = distinct '
'titles of the 著作''s unique-content extras in any 巻 of this language minus those owned in it '
'(matched by (著作_id, title) within one language: extras vary between translations, so a '
'translated edition''s extras are never compared with the original''s; owner decision '
'2026-12-05). contents_unknown_巻 lists the owned 巻 of this 著作 and language with no entries '
'(contents_unknown): while it is non-empty, the gaps are unverified, since those 巻 may hold the '
'missing content. Complete in a language = nothing missing and no contents-unknown 巻; '
'既刊 plays no part (spec catalog/contents)';


--
-- Duplicate-content check (PostgREST RPC)
--

CREATE FUNCTION duplicate_content(体現形_id integer)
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
            e.contents_type_統制語_id,
            e.title,
            u.counts_as_content
        FROM 内容細目 AS e
        INNER JOIN 巻 AS k ON e.巻_id = k.id
        INNER JOIN 表現形 AS h ON k.表現形_id = h.id
        INNER JOIN scanned AS s ON h.language = s.language
        LEFT JOIN 統制語 AS u ON e.contents_type_統制語_id = u.id
        WHERE EXISTS (
            SELECT 1
            FROM 体現形 AS t
            INNER JOIN 個別資料 AS c ON t.id = c.体現形_id
            WHERE
                t.巻_id = k.id
                AND t.id <> duplicate_content.体現形_id
                AND c.status IN ('purchased', 'shelved', 'boxed', 'stored')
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
            WHEN e.contents_type_統制語_id IS NOT NULL THEN
                CASE WHEN u.counts_as_content THEN EXISTS (
                    SELECT 1 FROM owned AS o
                    WHERE o.counts_as_content AND o.著作_id = e.著作_id AND o.title = e.title
                ) END
            ELSE EXISTS (
                SELECT 1 FROM owned AS o
                WHERE
                    o.chapter_range IS NULL AND o.contents_type_統制語_id IS NULL
                    AND o.著作_id = e.著作_id
            )
        END
    FROM scanned AS s
    INNER JOIN 内容細目 AS e ON s.巻_id = e.巻_id
    LEFT JOIN 統制語 AS u ON e.contents_type_統制語_id = u.id
    ORDER BY e.position
$$;

COMMENT ON FUNCTION duplicate_content(integer) IS
'For a scanned 体現形: each contents entry of its 巻, in position order, and whether OTHER owned '
'個別資料 in the same language already cover it: copies of this 体現形 itself never count, while '
'copies of another 体現形 of the same 巻 do. A chapter range is owned when wholly inside the '
'owned chapters of its 著作; a whole work when owned whole through any 巻; a unique-content extra '
'when matched by (著作_id, title). Apparatus is never content, so already_owned is NULL for it. '
'A 巻 with no entries returns no rows (spec catalog/contents)';
