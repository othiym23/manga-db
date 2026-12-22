BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(36);

-- natural_sort collation
SELECT is(
    (
        SELECT array_agg(v ORDER BY v COLLATE natural_sort)
        FROM unnest('{26,25.10,3,25.2,25}'::text[]) AS t (v)
    ),
    '{3,25,25.2,25.10,26}'::text[],
    'natural_sort orders volume numbers naturally'
);

-- isbn13_is_valid
SELECT is(isbn13_is_valid('9784088820798'), true, 'isbn13_is_valid accepts a good check digit');
SELECT is(isbn13_is_valid('9784088820790'), false, 'isbn13_is_valid rejects a bad check digit');

-- isbn_normalize
SELECT is(isbn_normalize('4-08-882079-7'), '9784088820798', 'isbn_normalize converts a hyphenated ISBN-10');
SELECT is(isbn_normalize('978-4-08-882079-8'), '9784088820798', 'isbn_normalize strips hyphens from an ISBN-13');
SELECT is(
    isbn_normalize('９７８－４－０８－８８２０７９－８'),
    '9784088820798',
    'isbn_normalize folds full-width digits and hyphens'
);
SELECT is(isbn_normalize('408882072X'), '9784088820729', 'isbn_normalize converts an ISBN-10 ending in X');
SELECT throws_ok(
    $$ SELECT isbn_normalize('4088820790') $$,
    '22023',
    NULL,
    'isbn_normalize rejects an ISBN-10 with a bad check digit'
);
SELECT is(isbn_normalize('408882072x'), '9784088820729', 'isbn_normalize accepts a lowercase x check digit');
-- Dashes are built with chr() so this file holds no look-alike characters:
-- 8208 HYPHEN, 8211 EN DASH, 8213 HORIZONTAL BAR, 8722 MINUS SIGN.
SELECT is(
    isbn_normalize(replace('978-4-08-882079-8', '-', chr(8208))),
    '9784088820798',
    'isbn_normalize removes U+2010 hyphens'
);
SELECT is(
    isbn_normalize(replace('978-4-08-882079-8', '-', chr(8211))),
    '9784088820798',
    'isbn_normalize removes U+2013 en dashes'
);
SELECT is(
    isbn_normalize(replace('978-4-08-882079-8', '-', chr(8213))),
    '9784088820798',
    'isbn_normalize removes U+2015 horizontal bars'
);
SELECT is(
    isbn_normalize(replace('4-08-882079-7', '-', chr(8722))),
    '9784088820798',
    'isbn_normalize removes U+2212 minus signs'
);
SELECT throws_ok($$ SELECT isbn_normalize('978408882079') $$, '22023', NULL, 'isbn_normalize rejects 12 digits');
SELECT throws_ok($$ SELECT isbn_normalize('97840888207980') $$, '22023', NULL, 'isbn_normalize rejects 14 digits');
SELECT throws_ok($$ SELECT isbn_normalize('') $$, '22023', NULL, 'isbn_normalize rejects the empty string');
SELECT throws_ok($$ SELECT isbn_normalize('   ') $$, '22023', NULL, 'isbn_normalize rejects whitespace only');
SELECT is(isbn_normalize(NULL), NULL, 'isbn_normalize(NULL) is NULL (STRICT): a 体現形 may have no ISBN');
SELECT throws_ok($$ SELECT isbn_normalize('4x88820797') $$, '22023', NULL, 'isbn_normalize rejects x before the last place');

-- katakana_text domain
SELECT lives_ok($$ SELECT 'カタカナ'::katakana_text $$, 'katakana_text accepts katakana');
SELECT throws_ok($$ SELECT 'ひらがな'::katakana_text $$, '23514', NULL, 'katakana_text rejects hiragana');

-- name_reading domain
SELECT lives_ok($$ SELECT 'ヤマダ, Jタ 3'::name_reading $$, 'name_reading accepts katakana with Latin letters, digits and 「, 」');
SELECT throws_ok($$ SELECT 'ひらがな'::name_reading $$, '23514', NULL, 'name_reading rejects hiragana');
SELECT throws_ok($$ SELECT 'ー・'::name_reading $$, '23514', NULL, 'name_reading needs a katakana letter, not ー or ・ alone');
SELECT throws_ok($$ SELECT ' ヤマダ'::name_reading $$, '23514', NULL, 'name_reading rejects leading white space');
SELECT throws_ok($$ SELECT 'ﾔﾏﾀﾞ'::name_reading $$, '23514', NULL, 'name_reading rejects half-width katakana');

-- update_modified_at trigger function
CREATE TEMPORARY TABLE harness_audit (
    id integer PRIMARY KEY,
    modified_at timestamptz NOT NULL DEFAULT '2000-01-01'
);
CREATE TRIGGER harness_audit_modified_at
BEFORE UPDATE ON harness_audit
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();
INSERT INTO harness_audit (id) VALUES (1);
UPDATE harness_audit SET id = 1 WHERE id = 1;
SELECT cmp_ok(
    (SELECT modified_at FROM harness_audit WHERE id = 1),
    '>',
    '2000-01-01'::timestamptz,
    'update_modified_at refreshes modified_at on update'
);

-- ADR-001: every FK is ON DELETE RESTRICT. Covers every later migration too.
--
-- Exemptions: a foreign key that is not RESTRICT, each with its reason
-- (owner-approved). An exemption for a key that is gone, or is RESTRICT now,
-- fails the run, so the list stays current.
CREATE TEMPORARY TABLE fk_exemption (
    constraint_name text PRIMARY KEY,
    reason text NOT NULL CHECK (btrim(reason) <> '')
);
INSERT INTO fk_exemption (constraint_name, reason) VALUES
('cover_fetch_体現形_id_fkey', 'cover-attach D4: a fetch request is transient app bookkeeping (rows are deleted after a day) and has no meaning without its 体現形; CASCADE lets a 体現形 be deleted without first clearing its requests');

SELECT is_empty(
    $$
        SELECT conname FROM pg_constraint
        WHERE
            contype = 'f'
            AND connamespace IN (SELECT n.oid FROM pg_namespace AS n WHERE n.nspname IN ('public', 'ingest'))
            AND confdeltype <> 'r'
            AND conname NOT IN (SELECT constraint_name FROM fk_exemption)
    $$,
    'Foreign key without RESTRICT fails the run'
);
SELECT is_empty(
    $$
        SELECT e.constraint_name FROM fk_exemption AS e
        WHERE NOT EXISTS (
            SELECT 1 FROM pg_constraint AS c
            WHERE
                c.contype = 'f'
                AND c.conname = e.constraint_name
                AND c.connamespace IN (SELECT n.oid FROM pg_namespace AS n WHERE n.nspname IN ('public', 'ingest'))
                AND c.confdeltype <> 'r'
        )
    $$,
    'Every foreign-key exemption names a foreign key that is not RESTRICT'
);

-- Views must not bypass row-level security: they run with the caller's rights.
SELECT is_empty(
    $$
        SELECT c.relname::text FROM pg_class AS c
        WHERE
            c.relnamespace IN (SELECT n.oid FROM pg_namespace AS n WHERE n.nspname IN ('public', 'ingest'))
            AND c.relkind = 'v'
            AND NOT coalesce(c.reloptions @> '{security_invoker=true}', false)
    $$,
    'Views run with the caller''s rights'
);

-- ADR-003 (amended): anon, whose key ships in the PWA, holds no privilege on
-- anything in public. Offenders are listed as kind, name and privilege.
SELECT is_empty(
    $$
        SELECT 'table ' || c.oid::regclass || ' ' || p.priv
        FROM pg_class AS c
        CROSS JOIN
            unnest(
                ARRAY[
                    'SELECT', 'INSERT', 'UPDATE', 'DELETE',
                    'TRUNCATE', 'REFERENCES', 'TRIGGER'
                ]
            ) AS p (priv)
        WHERE
            c.relnamespace = 'public'::regnamespace
            AND c.relkind IN ('r', 'v', 'm', 'p', 'f')
            AND (
                has_table_privilege('anon', c.oid, p.priv)
                -- A grant on one column opens that column just as well.
                OR (
                    p.priv IN ('SELECT', 'INSERT', 'UPDATE', 'REFERENCES')
                    AND has_any_column_privilege('anon', c.oid, p.priv)
                )
            )
        UNION ALL
        SELECT 'sequence ' || c.oid::regclass || ' USAGE'
        FROM pg_class AS c
        WHERE
            c.relnamespace = 'public'::regnamespace
            -- CASE keeps the planner from calling this on non-sequences.
            AND CASE
                WHEN c.relkind = 'S'
                    THEN has_sequence_privilege('anon', c.oid, 'USAGE')
                ELSE false
            END
        UNION ALL
        SELECT 'function ' || f.oid::regprocedure || ' EXECUTE'
        FROM pg_proc AS f
        WHERE
            f.pronamespace = 'public'::regnamespace
            AND has_function_privilege('anon', f.oid, 'EXECUTE')
    $$,
    'anon has no privilege in public'
);

-- ADR-006 §2: keys and normal form.
--
-- Surrogate-keyed table: a single-column primary key that is an identity
-- column or has a nextval() default. (uuid keys with a gen_random_uuid()
-- default are out of scope: none exist.) Its natural key is a non-partial
-- unique constraint or index whose key columns (INCLUDE columns don't count)
-- are plain columns, none the primary key, none surrogate-like (identity,
-- nextval default, generated), and either all NOT NULL, or declared NULLS NOT
-- DISTINCT with at least one NOT NULL column (the exactly-one pair plus a
-- NOT NULL column, ADR-001 §4).
--
-- Exemptions: a surrogate-keyed table with no honest natural key, each with
-- its reason (owner-approved). An exemption for a table that is gone or now
-- has a key fails the run, so the list stays current.
CREATE TEMPORARY TABLE key_exemption (
    table_name text PRIMARY KEY,
    reason text NOT NULL CHECK (btrim(reason) <> '')
);
INSERT INTO key_exemption (table_name, reason) VALUES
('stories', 'Owner-approved 2026-12-05: no natural key until the post-trip magazine-contents (掲載) change, which must define one; extras per 巻 are recorded in 内容細目 meanwhile');

-- Functional dependencies are declared in COMMENT ON TABLE, one per line:
--     FD: a, b -> c, d
-- The label is matched case-insensitively, with any whitespace around it and
-- its colon. The determinant (left of ->) and the dependents (right) are
-- comma-separated column names; double quotes and surrounding whitespace are
-- ignored. Every name must be a column of the table, and the determinant must
-- contain the primary key or a unique key under the natural-key nullability
-- rule above (a superkey: BCNF). A table that falls back to 3NF names the
-- cross-table dependency on a 3NF: line (free text containing ->, printed
-- below, not checked). Any other comment line containing -> is malformed and
-- fails the run, so a typo cannot hide a dependency.
--
-- FD exemptions: a declared dependency on a non-key, kept with its reason
-- (owner-approved), written as "a, b -> c". An exemption for a dependency no
-- longer declared fails the run.
CREATE TEMPORARY TABLE fd_exemption (
    table_name text NOT NULL,
    dependency text NOT NULL,
    reason text NOT NULL CHECK (btrim(reason) <> ''),
    PRIMARY KEY (table_name, dependency)
);
INSERT INTO fd_exemption (table_name, dependency, reason) VALUES
('関連', '著作_id, 表現形_id, 体現形_id -> level', 'composite-FK discriminator column, as 統制語.role (ADR-006 §7; owner decision 2026-12-05: declarative constraints over triggers)'),
('売場_統制語', '統制語_id -> role', 'composite-FK discriminator column, as 統制語.role (ADR-006 §7; owner decision 2026-12-05: declarative constraints over triggers)'),
('統制語', 'vocabulary_id -> role', 'ADR-006 exception (owner-approved 2026-12-05): role is copied from vocabulary so a composite FK can admit only terms of one role (内容細目 contents types), and the FK keeps the copy consistent'),
('purchase_line', '購入_id -> currency', 'composite-FK discriminator column: the 購入''s receipt currency, so a CHECK can require whole yen (ADR-006 §7, amended by the owner 2026-12-16; receipt-details D19)'),
('purchase_line_discount', 'purchase_line_id -> currency', 'composite-FK discriminator column: the line''s currency, which is its 購入''s, so a CHECK can require whole yen (ADR-006 §7, amended by the owner 2026-12-16; receipt-details D19)'),
('purchase_tax', '購入_id -> currency', 'composite-FK discriminator column: the 購入''s receipt currency, so a CHECK can require whole yen (ADR-006 §7, amended by the owner 2026-12-16; receipt-details D19)'),
('purchase_tax_base', '購入_id -> currency', 'composite-FK discriminator column: the tax row''s currency, which is its 購入''s, so a CHECK can require whole yen (ADR-006 §7, amended by the owner 2026-12-16; receipt-details D19)');

-- True when unique index idx is a key: non-partial, on plain columns, whose
-- key columns are all NOT NULL or (NULLS NOT DISTINCT) include a NOT NULL one.
-- With surrogate_free, also no key column may be surrogate-like: identity, a nextval
-- default, or generated.
CREATE FUNCTION pg_temp.is_key_index(idx oid, surrogate_free boolean)
RETURNS boolean
LANGUAGE sql
STABLE
AS $$
    SELECT coalesce(
        bool_and(i.indisunique AND i.indpred IS NULL AND i.indexprs IS NULL)
        AND (bool_and(a.attnotnull) OR (bool_and(i.indnullsnotdistinct) AND bool_or(a.attnotnull)))
        AND (
            NOT surrogate_free
            OR NOT bool_or(
                a.attidentity <> ''
                OR a.attgenerated <> ''
                OR coalesce(pg_get_expr(d.adbin, d.adrelid) LIKE 'nextval(%', false)
            )
        ),
        false
    )
    FROM pg_index AS i
    CROSS JOIN LATERAL unnest((i.indkey::int2 [])[0:i.indnkeyatts - 1]) AS k (attnum)
    INNER JOIN pg_attribute AS a ON i.indrelid = a.attrelid AND k.attnum = a.attnum
    LEFT JOIN pg_attrdef AS d ON a.attrelid = d.adrelid AND a.attnum = d.adnum
    WHERE i.indexrelid = idx
$$;

SELECT diag(format('natural-key exemption: %s — %s', table_name, reason))
FROM key_exemption ORDER BY table_name;

-- The owner's check (2026-12-05): no surrogate key without a corresponding
-- natural key slips through. Controller adjustments are marked (1)-(5).
SELECT is_empty(
    $$
        SELECT c.conrelid::regclass::text
        FROM pg_constraint AS c
        INNER JOIN pg_class AS t ON c.conrelid = t.oid
        INNER JOIN pg_namespace AS n ON t.relnamespace = n.oid
        INNER JOIN pg_attribute AS pk ON c.conrelid = pk.attrelid AND c.conkey[1] = pk.attnum
        LEFT JOIN pg_attrdef AS d ON c.conrelid = d.adrelid AND pk.attnum = d.adnum
        WHERE
            c.contype = 'p' AND n.nspname IN ('public', 'ingest') AND cardinality(c.conkey) = 1
            -- (1) Surrogate keys only: the PK column is identity or has a
            -- nextval() default. Single-column natural PKs and 1:1 side tables
            -- keyed by their owner's id are not flagged.
            AND (pk.attidentity <> '' OR pg_get_expr(d.adbin, d.adrelid) LIKE 'nextval(%')
            -- (2) Explicit allowlist, matched by oid: regclass text quotes
            -- non-ASCII names ("著作"), so a text match would never hit.
            AND NOT EXISTS (
                SELECT 1 FROM key_exemption AS e
                WHERE to_regclass(e.table_name) = c.conrelid
            )
            AND NOT EXISTS (
                SELECT 1 FROM pg_index AS i
                WHERE
                    i.indrelid = c.conrelid AND i.indisunique AND i.indpred IS NULL
                    -- (4) Key columns only: INCLUDE columns are not part of a key.
                    AND i.indexrelid <> c.conindid
                    AND NOT (c.conkey[1] = ANY((i.indkey::int2 [])[0:i.indnkeyatts - 1]))
                    -- (3) A key: NOT NULL columns, or NULLS NOT DISTINCT with at
                    -- least one NOT NULL column; no expressions; (5) no
                    -- surrogate-like key column (identity, nextval, generated).
                    AND pg_temp.is_key_index(i.indexrelid, true)
            )
        ORDER BY 1
    $$,
    'every surrogate-keyed table declares an alternate key'
);

-- The allowlist stays current: each entry is an existing surrogate-keyed
-- table that still has no alternate key (the rule above, inverted).
SELECT is_empty(
    $$
        SELECT e.table_name
        FROM key_exemption AS e
        WHERE
            to_regclass(e.table_name) IS NULL
            OR EXISTS (
                SELECT 1 FROM pg_index AS i
                INNER JOIN pg_constraint AS c
                    ON i.indrelid = c.conrelid AND c.contype = 'p' AND cardinality(c.conkey) = 1
                WHERE
                    i.indrelid = to_regclass(e.table_name)
                    AND i.indexrelid <> c.conindid
                    AND NOT (c.conkey[1] = ANY((i.indkey::int2 [])[0:i.indnkeyatts - 1]))
                    AND pg_temp.is_key_index(i.indexrelid, true)
            )
        ORDER BY 1
    $$,
    'Every natural-key exemption names a surrogate-keyed table that still lacks a key'
);

-- One row per comment line of a table in public or ingest that is labelled FD: or 3NF:
-- (any case, any spacing) or contains ->. parts holds an FD line's two sides.
CREATE TEMPORARY VIEW comment_dependency AS
SELECT
    c.oid,
    c.relname::text AS table_name,
    l.line,
    CASE
        WHEN l.line ~* '^FD\s*:' THEN 'FD'
        WHEN l.line ~* '^3NF\s*:' THEN '3NF'
    END AS kind,
    regexp_match(l.line, '^FD\s*:\s*([^>]*?)\s*->\s*(.*?)$', 'i') AS parts
FROM pg_class AS c
CROSS JOIN LATERAL regexp_split_to_table(obj_description(c.oid, 'pg_class'), '\n') AS r (raw)
CROSS JOIN LATERAL (SELECT regexp_replace(r.raw, '^\s+|\s+$', '', 'g') AS line) AS l
WHERE
    c.relnamespace IN (SELECT n.oid FROM pg_namespace AS n WHERE n.nspname IN ('public', 'ingest'))
    AND c.relkind IN ('r', 'p')
    AND (l.line ~* '^(FD|3NF)\s*:' OR l.line LIKE '%->%');

CREATE TEMPORARY VIEW declared_fd AS
SELECT
    d.oid,
    d.table_name,
    d.line,
    s.determinant,
    s.dependents,
    array_to_string(s.determinant, ', ') || ' -> ' || array_to_string(s.dependents, ', ') AS dependency
FROM comment_dependency AS d
CROSS JOIN LATERAL (
    SELECT
        array(
            SELECT regexp_replace(x, '^[\s"]+|[\s"]+$', '', 'g')
            FROM regexp_split_to_table(d.parts[1], ',') AS x
        ) AS determinant,
        array(
            SELECT regexp_replace(x, '^[\s"]+|[\s"]+$', '', 'g')
            FROM regexp_split_to_table(d.parts[2], ',') AS x
        ) AS dependents
) AS s
WHERE d.kind = 'FD' AND d.parts IS NOT NULL;

CREATE TEMPORARY VIEW fd_violation AS
-- Malformed: an FD: line that does not parse, a 3NF: line without ->, or any
-- other line with ->.
SELECT d.table_name, d.line, 'malformed: write FD: a, b -> c or 3NF: …' AS problem
FROM comment_dependency AS d
WHERE
    d.kind IS NULL
    OR (d.kind = 'FD' AND d.parts IS NULL)
    OR (d.kind = '3NF' AND d.line NOT LIKE '%->%')
UNION ALL
SELECT
    f.table_name,
    f.line,
    CASE
        WHEN '' = ANY(f.determinant || f.dependents) THEN 'malformed: an empty column name'
        WHEN EXISTS (
            SELECT 1 FROM unnest(f.determinant || f.dependents) AS u (name)
            WHERE NOT EXISTS (
                SELECT 1 FROM pg_attribute AS a
                WHERE a.attrelid = f.oid AND a.attnum > 0 AND NOT a.attisdropped AND a.attname = u.name
            )
        ) THEN 'names a column the table does not have'
        ELSE 'determinant is not a superkey (contains no primary key or unique key)'
    END
FROM declared_fd AS f
WHERE
    NOT EXISTS (
        SELECT 1 FROM fd_exemption AS e
        WHERE e.table_name = f.table_name AND e.dependency = f.dependency
    )
    AND (
        '' = ANY(f.determinant || f.dependents)
        OR EXISTS (
            SELECT 1 FROM unnest(f.determinant || f.dependents) AS u (name)
            WHERE NOT EXISTS (
                SELECT 1 FROM pg_attribute AS a
                WHERE a.attrelid = f.oid AND a.attnum > 0 AND NOT a.attisdropped AND a.attname = u.name
            )
        )
        -- A superkey contains the primary key, or a unique key under the
        -- natural-key nullability rule.
        OR NOT EXISTS (
            SELECT 1 FROM pg_index AS i
            WHERE
                i.indrelid = f.oid
                AND (i.indisprimary OR pg_temp.is_key_index(i.indexrelid, false))
                AND array(
                    SELECT a.attname::text
                    FROM unnest((i.indkey::int2 [])[0:i.indnkeyatts - 1]) AS k (attnum)
                    INNER JOIN pg_attribute AS a ON a.attrelid = i.indrelid AND a.attnum = k.attnum
                ) <@ f.determinant
        )
    );

SELECT diag(format('FD exemption: %s: %s — %s', table_name, dependency, reason))
FROM fd_exemption ORDER BY table_name, dependency;

SELECT diag(format('%s: %s', table_name, line))
FROM comment_dependency WHERE kind IS NOT NULL ORDER BY table_name, line;

SELECT is_empty(
    $$ SELECT v.table_name, v.line, v.problem FROM fd_violation AS v ORDER BY 1, 2 $$,
    'Declared dependency on a non-key fails the run'
);

SELECT is_empty(
    $$
        SELECT e.table_name, e.dependency FROM fd_exemption AS e
        WHERE NOT EXISTS (
            SELECT 1 FROM declared_fd AS f
            WHERE f.table_name = e.table_name AND f.dependency = e.dependency
        )
        ORDER BY 1, 2
    $$,
    'Every FD exemption names a declared dependency'
);

-- Test isolation: this file leaves nothing behind in public
SELECT is_empty(
    $$
        SELECT c.relname FROM pg_class AS c
        WHERE c.relnamespace = 'public'::regnamespace AND c.relname = 'harness_audit'
    $$,
    'harness fixtures are temporary'
);

SELECT * FROM finish(true);
ROLLBACK;
