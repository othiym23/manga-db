-- Credits: 関連 (NCR2018 第44章) between a 個人 and one 著作, 表現形 or 体現形,
-- under a 関連指示子 (NCR2018 付録C.2) of that level; derived volume credits,
-- works by a creator, and the review queue for role-less credits (spec
-- catalog/credits).

--
-- Types
--

CREATE TYPE 関連_level AS ENUM (
    '著作',
    '表現形',
    '体現形'
);

COMMENT ON TYPE 関連_level IS
'The collection-model level a credit attaches to; 付録C.2 groups its designators the same way '
'(#C.2.1 著作, #C.2.2 表現形, #C.2.3 体現形)';

--
-- Tables
--

CREATE TABLE 関連指示子 (
    name text NOT NULL CHECK (btrim(name) <> ''),
    level 関連_level NOT NULL,
    source text NOT NULL CHECK (btrim(source) <> ''),
    jpo_onix_code text CHECK (btrim(jpo_onix_code) <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (name, level)
);

COMMENT ON TABLE 関連指示子 IS
'A relationship designator (NCR2018 §44.0.5, 付録C.2) and the level it applies to. unknown '
'exists at every level, so the same name may appear once per level';
COMMENT ON COLUMN 関連指示子.source IS
'Where the designator comes from: NCR2018 付録C.2 for the seeded ones, owner for unknown';
COMMENT ON COLUMN 関連指示子.jpo_onix_code IS
'The JPO-ONIX 著者区分 equivalent, when one is mapped (optional attribute, ADR-006 §4)';

CREATE TABLE 関連 (
    id serial PRIMARY KEY,
    個人_id integer NOT NULL REFERENCES 個人 (id) ON DELETE RESTRICT,
    関連指示子 text NOT NULL,
    著作_id integer REFERENCES 著作 (id) ON DELETE RESTRICT,
    表現形_id integer REFERENCES 表現形 (id) ON DELETE RESTRICT,
    体現形_id integer REFERENCES 体現形 (id) ON DELETE RESTRICT,
    level 関連_level GENERATED ALWAYS AS (
        CASE
            WHEN 著作_id IS NOT NULL THEN '著作'::関連_level
            WHEN 表現形_id IS NOT NULL THEN '表現形'::関連_level
            ELSE '体現形'::関連_level
        END
    ) STORED,
    credited_name text CHECK (btrim(credited_name) <> ''),
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT 関連_関連指示子_fkey FOREIGN KEY (関連指示子, level)
    REFERENCES 関連指示子 (name, level) ON DELETE RESTRICT,
    CONSTRAINT 関連_target_check CHECK (num_nonnulls(著作_id, 表現形_id, 体現形_id) = 1),
    CONSTRAINT 関連_natural_key UNIQUE NULLS NOT DISTINCT (個人_id, 関連指示子, 著作_id, 表現形_id, 体現形_id)
);

CREATE INDEX 関連_関連指示子_level_idx ON 関連 (関連指示子, level);
CREATE INDEX 関連_著作_id_idx ON 関連 (著作_id);
CREATE INDEX 関連_表現形_id_idx ON 関連 (表現形_id);
CREATE INDEX 関連_体現形_id_idx ON 関連 (体現形_id);

COMMENT ON TABLE 関連 IS
'A credit: one 個人 related to one 著作, 表現形 or 体現形 under a 関連指示子 of that level '
'(NCR2018 第44章). There is no 巻 target: volume credits are derived (巻_関連)
FD: 著作_id, 表現形_id, 体現形_id -> level';
COMMENT ON COLUMN 関連.level IS
'Which target is set. Stored so the composite FK to 関連指示子 (name, level) rejects a role '
'used at the wrong level; the FK and the generation keep it consistent (the 統制語.role '
'pattern; owner-approved 2026-12-05, declarative constraints over triggers: ADR-006 §7)';
COMMENT ON CONSTRAINT 関連_target_check ON 関連 IS
'Exclusive FK: exactly one of 著作, 表現形, 体現形 (ADR-001 §4; nullable until the ADR-006 rework)';
COMMENT ON CONSTRAINT 関連_natural_key ON 関連 IS
'Natural key: one credit per 個人, role and target (the exclusive triple), so a duplicate credit '
'is rejected whatever its credited name (ADR-006 §2)';
COMMENT ON COLUMN 関連.credited_name IS
'The name as printed on this credit, such as a pen name used in one anthology. Absent: the '
'個人''s own name applies (optional attribute, ADR-006 §4)';

CREATE TRIGGER set_関連指示子_modified_at BEFORE UPDATE ON 関連指示子
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_関連_modified_at BEFORE UPDATE ON 関連
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- Seed: NCR2018 付録C.2 designators the collection uses, and unknown at each
-- level for credits loaded without a role.
--

INSERT INTO 関連指示子 (name, level, source) VALUES
    ('著者', '著作', 'NCR2018 付録C.2'),
    ('美術制作者', '著作', 'NCR2018 付録C.2'),
    ('編纂者', '著作', 'NCR2018 付録C.2'),
    ('訳者', '表現形', 'NCR2018 付録C.2'),
    ('編者', '表現形', 'NCR2018 付録C.2'),
    ('挿絵者', '表現形', 'NCR2018 付録C.2'),
    ('レタラー', '表現形', 'NCR2018 付録C.2'),
    ('装丁者', '体現形', 'NCR2018 付録C.2'),
    ('unknown', '著作', 'owner'),
    ('unknown', '表現形', 'owner'),
    ('unknown', '体現形', 'owner');

--
-- Views. All run with the caller's rights (security_invoker).
--

CREATE VIEW 巻_関連 WITH (security_invoker = true) AS
SELECT DISTINCT
    d.巻_id,
    d.個人_id,
    d.関連指示子,
    d.credited_name,
    d.came_from,
    d.著作_id
FROM (
    -- 1. The 巻's own 著作.
    SELECT
        k.id AS 巻_id,
        a.個人_id,
        a.関連指示子,
        a.credited_name,
        '著作'::text AS came_from,
        h.著作_id
    FROM 巻 AS k
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 関連 AS a ON h.著作_id = a.著作_id
    UNION ALL
    -- 2. Other 著作 in its contents (its own 著作's entries are covered above).
    SELECT
        k.id,
        a.個人_id,
        a.関連指示子,
        a.credited_name,
        '内容細目',
        e.著作_id
    FROM 巻 AS k
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 内容細目 AS e ON k.id = e.巻_id
    INNER JOIN 関連 AS a ON e.著作_id = a.著作_id  -- noqa: ST09
    WHERE e.著作_id <> h.著作_id
    UNION ALL
    -- 3. Its 表現形.
    SELECT
        k.id,
        a.個人_id,
        a.関連指示子,
        a.credited_name,
        '表現形',
        h.著作_id
    FROM 巻 AS k
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 関連 AS a ON h.id = a.表現形_id
    UNION ALL
    -- 4. Its 体現形.
    SELECT
        k.id,
        a.個人_id,
        a.関連指示子,
        a.credited_name,
        '体現形',
        h.著作_id
    FROM 巻 AS k
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 体現形 AS t ON k.id = t.巻_id
    INNER JOIN 関連 AS a ON t.id = a.体現形_id
) AS d;

COMMENT ON VIEW 巻_関連 IS
'Each 巻''s credits, derived from its own 著作, the other 著作 of its contents entries, its '
'表現形 and its 体現形; came_from names the source, and 著作_id is the 著作 credited (the '
'contribution, for a contents entry) or, for 表現形 and 体現形 credits, the 巻''s own 著作 '
'(spec catalog/credits)';

CREATE VIEW 個人_works WITH (security_invoker = true) AS
WITH credit AS (
    SELECT
        a.個人_id,
        a.著作_id AS credited_著作_id,
        a.表現形_id,
        t.巻_id AS 体現形_巻_id,
        coalesce(a.著作_id, h.著作_id, th.著作_id) AS 著作_id
    FROM 関連 AS a
    LEFT JOIN 表現形 AS h ON a.表現形_id = h.id
    LEFT JOIN 体現形 AS t ON a.体現形_id = t.id
    LEFT JOIN 巻 AS tk ON t.巻_id = tk.id
    LEFT JOIN 表現形 AS th ON tk.表現形_id = th.id
),

contained AS (
    -- 著作 credits: the 巻 of the 著作 itself.
    SELECT
        c.個人_id,
        c.著作_id,
        k.id AS 巻_id,
        'direct'::text AS via
    FROM credit AS c
    INNER JOIN 表現形 AS h ON c.credited_著作_id = h.著作_id
    INNER JOIN 巻 AS k ON h.id = k.表現形_id
    UNION
    -- 著作 credits: other 巻 whose contents include the 著作.
    SELECT
        c.個人_id,
        c.著作_id,
        e.巻_id,
        '内容細目'
    FROM credit AS c
    INNER JOIN 内容細目 AS e ON c.credited_著作_id = e.著作_id
    INNER JOIN 巻 AS k ON e.巻_id = k.id
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    WHERE h.著作_id <> c.credited_著作_id
    UNION
    -- 表現形 credits: the 巻 of that 表現形.
    SELECT
        c.個人_id,
        c.著作_id,
        k.id,
        'direct'
    FROM credit AS c
    INNER JOIN 巻 AS k ON c.表現形_id = k.表現形_id
    UNION
    -- 体現形 credits: the 巻 of that 体現形.
    SELECT
        c.個人_id,
        c.著作_id,
        c.体現形_巻_id,
        'direct'
    FROM credit AS c
    WHERE c.体現形_巻_id IS NOT NULL
)

SELECT
    x.個人_id,
    x.著作_id,
    x.巻_id,
    x.via
FROM contained AS x;

COMMENT ON VIEW 個人_works IS
'Per 個人, each 巻 containing a 著作 they are credited on (directly, or through a credit on '
'one of its 表現形 or 体現形): via direct (the 巻 of the credited 著作, 表現形 or 体現形) or '
'via 内容細目 (another 巻 whose contents include the credited 著作). A credited 著作 in no 巻 '
'has no row; 関連 lists every credit (spec catalog/credits)';

CREATE VIEW unknown_関連 WITH (security_invoker = true) AS
SELECT
    a.id AS 関連_id,
    a.個人_id,
    p.名前,
    a.level,
    a.著作_id,
    w.title,
    a.表現形_id,
    a.体現形_id,
    a.credited_name,
    a.notes
FROM 関連 AS a
INNER JOIN 個人 AS p ON a.個人_id = p.id
LEFT JOIN 著作 AS w ON a.著作_id = w.id
WHERE a.関連指示子 = 'unknown';

COMMENT ON VIEW unknown_関連 IS
'Review queue: credits with role unknown (Airtable''s role-less 著者 links load on the 著作), '
'with the 個人 and 著作; give each its role by updating 関連指示子 (spec catalog/credits)';
