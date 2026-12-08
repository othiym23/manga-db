-- Every identifier the ADR-008 naming check covers, as kind<TAB>name
-- (scripts/db/test.sh). Objects that belong to an extension are left out.
-- Constraints, indexes, triggers and sequences are not listed (rule 5).
WITH
ours AS (
    SELECT n.oid AS ns FROM pg_namespace AS n WHERE n.nspname IN ('public', 'ingest')
),

not_extension AS (
    SELECT d.objid
    FROM pg_depend AS d
    WHERE d.deptype = 'e'
)

SELECT
    CASE WHEN c.relkind IN ('v', 'm') THEN 'view' ELSE 'table' END AS kind,
    c.relname::text AS name
FROM pg_class AS c, ours
WHERE
    c.relnamespace = ours.ns
    AND c.relkind IN ('r', 'p', 'v', 'm')
    AND c.oid NOT IN (SELECT objid FROM not_extension)
UNION ALL
SELECT
    'column',
    c.relname || '.' || a.attname
FROM pg_attribute AS a
INNER JOIN pg_class AS c ON a.attrelid = c.oid
CROSS JOIN ours
WHERE
    c.relnamespace = ours.ns
    AND c.relkind IN ('r', 'p', 'v', 'm')
    AND a.attnum > 0
    AND NOT a.attisdropped
    AND c.oid NOT IN (SELECT objid FROM not_extension)
UNION ALL
SELECT
    'function',
    p.proname::text
FROM pg_proc AS p, ours
WHERE
    p.pronamespace = ours.ns
    AND p.oid NOT IN (SELECT objid FROM not_extension)
UNION ALL
SELECT
    -- proargmodes is NULL when every argument is IN. IN (i) and VARIADIC (v)
    -- are inputs; OUT, TABLE and INOUT (o, t, b) are result columns.
    CASE
        WHEN coalesce(u.argmode, 'i') IN ('i', 'v') THEN 'function argument'
        ELSE 'function column'
    END,
    p.proname || '.' || u.argname
FROM pg_proc AS p
CROSS JOIN ours
CROSS JOIN LATERAL unnest(p.proargnames, p.proargmodes) AS u (argname, argmode)
WHERE
    p.pronamespace = ours.ns
    AND u.argname <> ''
    AND p.oid NOT IN (SELECT objid FROM not_extension)
UNION ALL
SELECT
    CASE WHEN t.typtype = 'd' THEN 'domain' ELSE 'type' END,
    t.typname::text
FROM pg_type AS t
CROSS JOIN ours
LEFT JOIN pg_class AS c ON t.typrelid = c.oid
WHERE
    t.typnamespace = ours.ns
    AND (t.typtype IN ('e', 'd') OR (t.typtype = 'c' AND c.relkind = 'c'))
    AND t.oid NOT IN (SELECT objid FROM not_extension)
UNION ALL
SELECT
    'enum value',
    t.typname || '.' || e.enumlabel
FROM pg_enum AS e
INNER JOIN pg_type AS t ON e.enumtypid = t.oid
CROSS JOIN ours
WHERE
    t.typnamespace = ours.ns
    AND t.oid NOT IN (SELECT objid FROM not_extension);
