-- Classification: controlled vocabularies and their terms (統制語), assignments
-- (付与) with provenance, シリーズ default terms, and effective-term views
-- (spec catalog/classification). 連載状況 is created with 著作 in the
-- collection-model migration.

--
-- Types
--

CREATE TYPE vocabulary_role AS ENUM (
    '対象利用者',
    '著作の形式',
    'contents_type'
);

CREATE TYPE authority_level AS ENUM (
    'standard',
    'platform',
    'personal'
);

-- Declaration order matters: owner sorts first, and 付与_applied relies on it.
CREATE TYPE 付与_source AS ENUM (
    'owner',
    'import'
);

--
-- Tables
--

CREATE TABLE vocabulary (
    id serial PRIMARY KEY,
    name text NOT NULL,
    maintainer text NOT NULL,
    authority_level authority_level NOT NULL,
    source_url text,
    version text,
    retrieved_on date,
    role vocabulary_role NOT NULL,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (maintainer, name),
    UNIQUE (id, role)
);

COMMENT ON TABLE vocabulary IS
'A controlled vocabulary with its provenance: who maintains it, how authoritative it is, '
'where it came from, and the role its terms play (spec catalog/classification)';
COMMENT ON COLUMN vocabulary.role IS
'Copied onto each 統制語 under a composite FK, so a FK to 統制語 (id, role) can admit only '
'terms of one role';

CREATE TABLE 統制語 (
    id serial PRIMARY KEY,
    vocabulary_id integer NOT NULL,
    role vocabulary_role NOT NULL,
    label text NOT NULL,
    external_id text,
    definition text,
    counts_as_content boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (vocabulary_id, role) REFERENCES vocabulary (id, role) ON DELETE RESTRICT,
    UNIQUE (vocabulary_id, label),
    UNIQUE (id, role),
    CONSTRAINT 統制語_counts_as_content_check CHECK (NOT counts_as_content OR role = 'contents_type')
);

CREATE INDEX 統制語_vocabulary_id_role_idx ON 統制語 (vocabulary_id, role);

COMMENT ON TABLE 統制語 IS
'A term in one vocabulary; its label is unique within that vocabulary (NDL: 統制語)';
COMMENT ON COLUMN 統制語.role IS 'Always its vocabulary''s role, enforced by the composite FK';
COMMENT ON COLUMN 統制語.external_id IS 'Identifier in the source vocabulary, such as an NDL authority URI';
COMMENT ON COLUMN 統制語.counts_as_content IS
'Contents types only: unique content (true) or apparatus (false)';

CREATE TABLE 付与 (
    id serial PRIMARY KEY,
    統制語_id integer NOT NULL REFERENCES 統制語 (id) ON DELETE RESTRICT,
    著作_id integer REFERENCES 著作 (id) ON DELETE RESTRICT,
    巻_id integer REFERENCES 巻 (id) ON DELETE RESTRICT,
    source 付与_source NOT NULL,
    出典 text,
    retrieved_on date,
    excluded boolean NOT NULL DEFAULT false,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT 付与_target_check CHECK (num_nonnulls(著作_id, 巻_id) = 1),
    CONSTRAINT 付与_import_provenance_check CHECK (
        source = 'owner' OR (出典 IS NOT NULL AND retrieved_on IS NOT NULL)
    ),
    UNIQUE NULLS NOT DISTINCT (統制語_id, 著作_id, 巻_id, source)
);

CREATE INDEX 付与_著作_id_idx ON 付与 (著作_id);
CREATE INDEX 付与_巻_id_idx ON 付与 (巻_id);

COMMENT ON TABLE 付与 IS
'One source''s assignment of a 統制語 to one 著作 or one 巻, including or excluding it. '
'At most one row per term, target and source, so a source cannot both include and exclude';
COMMENT ON CONSTRAINT 付与_target_check ON 付与 IS
'Exclusive FK: a 著作 or a 巻, never both or neither (ADR-001 §4; nullable until the ADR-006 rework)';
COMMENT ON COLUMN 付与.出典 IS 'Import source name (NCR2018 §43.5 出典); required for imports';
COMMENT ON COLUMN 付与.retrieved_on IS 'When the import source was read; required for imports';
COMMENT ON COLUMN 付与.excluded IS
'true: the term does not apply here, overriding シリーズ defaults (or, on a 巻, its 著作''s terms)';

CREATE TABLE シリーズ_統制語 (
    シリーズ_id integer NOT NULL REFERENCES シリーズ (id) ON DELETE RESTRICT,
    統制語_id integer NOT NULL REFERENCES 統制語 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (シリーズ_id, 統制語_id)
);

CREATE INDEX シリーズ_統制語_統制語_id_idx ON シリーズ_統制語 (統制語_id);

COMMENT ON TABLE シリーズ_統制語 IS
'A シリーズ''s default terms, of any role. Applied when queried (著作_effective_統制語), '
'never copied into 付与';

CREATE TRIGGER set_vocabulary_modified_at BEFORE UPDATE ON vocabulary
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_統制語_modified_at BEFORE UPDATE ON 統制語
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_付与_modified_at BEFORE UPDATE ON 付与
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_シリーズ_統制語_modified_at BEFORE UPDATE ON シリーズ_統制語
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- Seed: terms that constraints and later tables depend on. The owner's
-- audience and genre terms are loaded from scripts/seed/terms.toml.
--

WITH v AS (
    INSERT INTO vocabulary (name, maintainer, authority_level, role)
    VALUES ('contents_type', 'owner', 'personal', 'contents_type')
    RETURNING id, role
)

INSERT INTO 統制語 (vocabulary_id, role, label, definition, counts_as_content)
SELECT
    v.id,
    v.role,
    'unclassified',
    'Contents whose type has not been recorded; counted as content',
    true
FROM v;

--
-- Views. All run with the caller's rights (security_invoker).
--

-- The 付与 rows in force: one per (統制語, target), the owner's when both the
-- owner and an import assign that term to that target.
CREATE VIEW 付与_applied WITH (security_invoker = true) AS
SELECT DISTINCT ON (a.統制語_id, a.著作_id, a.巻_id)
    a.id AS 付与_id,
    a.統制語_id,
    a.著作_id,
    a.巻_id,
    a.source,
    a.excluded
FROM 付与 AS a
ORDER BY a.統制語_id, a.著作_id, a.巻_id, a.source;

COMMENT ON VIEW 付与_applied IS
'The 付与 in force per term and target: where the owner and an import both assign a term to '
'the same target, only the owner''s row, inclusion or exclusion, counts (spec catalog/classification)';

CREATE VIEW 著作_effective_統制語 WITH (security_invoker = true) AS
SELECT
    e.著作_id,
    e.統制語_id,
    u.role,
    e.origin,
    e.シリーズ_id
FROM (
    -- Defaults of every シリーズ under which the 著作's 体現形 are issued.
    SELECT DISTINCT
        h.著作_id,
        d.統制語_id,
        'inherited'::text AS origin,
        d.シリーズ_id
    FROM 表現形 AS h
    INNER JOIN 巻 AS k ON h.id = k.表現形_id
    INNER JOIN 体現形 AS t ON k.id = t.巻_id
    INNER JOIN 体現形_シリーズ AS m ON t.id = m.体現形_id
    INNER JOIN シリーズ_統制語 AS d ON m.シリーズ_id = d.シリーズ_id
    UNION ALL
    -- Direct inclusions.
    SELECT
        a.著作_id,
        a.統制語_id,
        'direct'::text,
        NULL::integer
    FROM 付与_applied AS a
    WHERE a.著作_id IS NOT NULL AND NOT a.excluded
) AS e
INNER JOIN 統制語 AS u ON e.統制語_id = u.id
-- Minus direct exclusions.
WHERE NOT EXISTS (
    SELECT 1 FROM 付与_applied AS x
    WHERE x.excluded AND x.著作_id = e.著作_id AND x.統制語_id = e.統制語_id
);

COMMENT ON VIEW 著作_effective_統制語 IS
'A 著作''s effective terms: (defaults of every シリーズ of its 体現形 ∪ direct inclusions) − '
'direct exclusions, with the owner''s 付与 deciding over an import''s (付与_applied). One row '
'per term and origin: inherited rows name their シリーズ, so a term inherited from two '
'シリーズ, or both inherited and direct, has several rows (spec catalog/classification)';

CREATE VIEW 巻_effective_統制語 WITH (security_invoker = true) AS
SELECT
    e.巻_id,
    e.統制語_id,
    e.role,
    e.origin,
    e.シリーズ_id
FROM (
    -- The 著作's effective terms, with their origin as on the 著作.
    SELECT
        k.id AS 巻_id,
        w.統制語_id,
        w.role,
        w.origin,
        w.シリーズ_id
    FROM 巻 AS k
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 著作_effective_統制語 AS w ON h.著作_id = w.著作_id
    UNION ALL
    -- The 巻's own inclusions.
    SELECT
        a.巻_id,
        a.統制語_id,
        u.role,
        'direct'::text,
        NULL::integer
    FROM 付与_applied AS a
    INNER JOIN 統制語 AS u ON a.統制語_id = u.id
    WHERE a.巻_id IS NOT NULL AND NOT a.excluded
) AS e
-- Minus the 巻's own exclusions.
WHERE NOT EXISTS (
    SELECT 1 FROM 付与_applied AS x
    WHERE x.excluded AND x.巻_id = e.巻_id AND x.統制語_id = e.統制語_id
);

COMMENT ON VIEW 巻_effective_統制語 IS
'A 巻''s effective terms: its 著作''s effective terms ∪ the 巻''s inclusions − the 巻''s '
'exclusions, owner over import. Terms from the 著作 keep the 著作''s origin; direct means '
'assigned to the 著作 or to the 巻 (spec catalog/classification)';

-- Want-list copies with each effective term of their 巻, once per term: filter
-- by term, then 出版社_id, then シリーズ_id.
CREATE VIEW purchase_list_terms WITH (security_invoker = true) AS
SELECT
    p.*,
    x.統制語_id,
    u.vocabulary_id,
    u.role,
    u.label
FROM purchase_list AS p
INNER JOIN 体現形 AS t ON p.体現形_id = t.id
INNER JOIN (  -- noqa: ST05
    SELECT DISTINCT
        e.巻_id,
        e.統制語_id
    FROM 巻_effective_統制語 AS e
) AS x ON t.巻_id = x.巻_id
INNER JOIN 統制語 AS u ON x.統制語_id = u.id;

COMMENT ON VIEW purchase_list_terms IS
'purchase_list × the effective terms of each copy''s 巻, one row per copy and term. Copies '
'with no effective term are absent: use purchase_list for those';
