-- adopt-creator-authority, migration 4: printed names per 体現形, the credit
-- check that guards them, and 体現形_関連 (specs: catalog/credits; ADR-009 §1).

CREATE TABLE 体現形_著者名 (
    体現形_id integer NOT NULL REFERENCES 体現形 (id) ON DELETE RESTRICT,
    個人_id integer NOT NULL REFERENCES 個人 (id) ON DELETE RESTRICT,
    著者名 text NOT NULL CONSTRAINT 体現形_著者名_著者名_check CHECK (btrim(著者名) <> ''),
    読み katakana_text NOT NULL,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (体現形_id, 個人_id)
);

-- Finds a 個人's printed names; the primary key covers the 体現形 side.
CREATE INDEX 体現形_著者名_個人_id_idx ON 体現形_著者名 (個人_id);

COMMENT ON TABLE 体現形_著者名 IS
'The name printed for a 個人 on one 体現形, such as a pen name used in one
anthology: one row per 体現形 and 個人, whatever roles the 個人 holds there. The
個人 must be credited on that 体現形, its 表現形, its 著作 or a 著作 in its 巻''s
contents (checked at COMMIT by printed_name_credit_check). Without a row the
個人''s 優先名称 applies (catalog/credits: Name as credited; ADR-009 §1)';

COMMENT ON COLUMN 体現形_著者名.著者名 IS
'The name as printed (JPRO 著者名); not blank (catalog/credits: Name as credited;
ADR-009 §1)';

COMMENT ON COLUMN 体現形_著者名.読み IS
'Reading of the printed name, katakana only in JPRO''s form, unlike the
name_reading of a 個人 (catalog/credits: Name as credited; ADR-009 §1, §2)';

CREATE TRIGGER set_体現形_著者名_modified_at BEFORE UPDATE ON 体現形_著者名
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

-- The credit test, also usable from the API. Arguments are qualified with the
-- function name because the column names would otherwise win.
CREATE FUNCTION is_credited_on_manifestation(個人_id integer, 体現形_id integer)
RETURNS boolean
LANGUAGE sql
STABLE
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM 体現形 AS t
        INNER JOIN 巻 AS k ON t.巻_id = k.id
        INNER JOIN 表現形 AS h ON k.表現形_id = h.id
        INNER JOIN 関連 AS a ON a.個人_id = is_credited_on_manifestation.個人_id
        WHERE
            t.id = is_credited_on_manifestation.体現形_id
            AND (
                a.体現形_id = t.id
                OR a.表現形_id = h.id
                OR a.著作_id = h.著作_id
                OR a.著作_id IN (SELECT e.著作_id FROM 内容細目 AS e WHERE e.巻_id = k.id)
            )
    )
$$;

COMMENT ON FUNCTION is_credited_on_manifestation(integer, integer) IS
'True when the 個人 has a credit on the 体現形, on its 巻''s 表現形, on that
表現形''s 著作, or on a 著作 in its 巻''s contents. A credit on a sibling 体現形 of
the same 巻 does not count (catalog/credits: Name as credited; ADR-009 §1)';

REVOKE EXECUTE ON FUNCTION is_credited_on_manifestation(integer, integer) FROM public, anon;
GRANT EXECUTE ON FUNCTION is_credited_on_manifestation(integer, integer)
TO authenticated, discovery_worker, service_role;

-- One trigger function for every table a printed name rests on. It works out
-- which 体現形_著者名 rows the changed row could affect, then re-reads them as
-- they stand when the deferred check runs: a row deleted or put right later in
-- the transaction passes, so a credit can be deleted and re-inserted. Under
-- SERIALIZABLE (ADR-007) the cross-row read is safe from write skew.
CREATE FUNCTION check_printed_name_credits()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    manifestations integer[];
    people integer[];
    bad_manifestation integer;
    bad_person integer;
BEGIN
    CASE TG_TABLE_NAME
        WHEN '体現形_著者名' THEN
            manifestations := ARRAY[NEW.体現形_id];
            people := ARRAY[NEW.個人_id];
        WHEN '関連' THEN
            -- Every printed name of the 個人 who lost the credit; a 個人 has few.
            people := ARRAY[OLD.個人_id];
        WHEN '内容細目' THEN
            manifestations := ARRAY(SELECT t.id FROM 体現形 AS t WHERE t.巻_id = OLD.巻_id);
        WHEN '体現形' THEN
            manifestations := ARRAY[OLD.id];
        WHEN '巻' THEN
            manifestations := ARRAY(SELECT t.id FROM 体現形 AS t WHERE t.巻_id = OLD.id);
        WHEN '表現形' THEN
            manifestations := ARRAY(
                SELECT t.id
                FROM 体現形 AS t
                INNER JOIN 巻 AS k ON t.巻_id = k.id
                WHERE k.表現形_id = OLD.id
            );
    END CASE;

    SELECT n.体現形_id, n.個人_id
    INTO bad_manifestation, bad_person
    FROM 体現形_著者名 AS n
    WHERE
        (manifestations IS NULL OR n.体現形_id = ANY (manifestations))
        AND (people IS NULL OR n.個人_id = ANY (people))
        AND NOT is_credited_on_manifestation(n.個人_id, n.体現形_id)
    ORDER BY n.体現形_id, n.個人_id
    LIMIT 1;

    IF FOUND THEN
        RAISE EXCEPTION
            'printed name: 個人 % is not credited on 体現形 %, its 表現形, its 著作 or its contents',
            bad_person, bad_manifestation
            USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END;
$$;

COMMENT ON FUNCTION check_printed_name_credits() IS
'Deferred check that every 体現形_著者名 row the changed row could affect still
belongs to a credited 個人 (is_credited_on_manifestation); fails with 23514
(catalog/credits: Name as credited; ADR-009 §1)';

-- Trigger functions are kept from every caller (migration 20261206001400).
REVOKE EXECUTE ON FUNCTION check_printed_name_credits()
FROM public, anon, authenticated, discovery_worker, service_role;

CREATE CONSTRAINT TRIGGER printed_name_credit_check
AFTER INSERT OR UPDATE ON 体現形_著者名
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_printed_name_credits();

CREATE CONSTRAINT TRIGGER printed_name_credit_check
AFTER DELETE OR UPDATE ON 関連
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_printed_name_credits();

CREATE CONSTRAINT TRIGGER printed_name_credit_check
AFTER DELETE OR UPDATE ON 内容細目
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_printed_name_credits();

-- A 体現形, 巻 or 表現形 with printed names below it cannot be deleted (RESTRICT
-- foreign keys), so only re-parenting needs checking.
CREATE CONSTRAINT TRIGGER printed_name_credit_check
AFTER UPDATE OF 巻_id ON 体現形
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_printed_name_credits();

CREATE CONSTRAINT TRIGGER printed_name_credit_check
AFTER UPDATE OF 表現形_id ON 巻
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_printed_name_credits();

CREATE CONSTRAINT TRIGGER printed_name_credit_check
AFTER UPDATE OF 著作_id ON 表現形
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_printed_name_credits();

-- 関連.credited_name gives way to 体現形_著者名; the two views that select it
-- are recreated without it.
DROP VIEW 巻_関連;
DROP VIEW 関連_不明;

ALTER TABLE 関連 DROP COLUMN credited_name;

CREATE VIEW 巻_関連 WITH (security_invoker = true) AS
SELECT DISTINCT
    d.巻_id,
    d.個人_id,
    d.関連指示子,
    d.came_from,
    d.著作_id
FROM (
    SELECT
        k.id AS 巻_id,
        a.個人_id,
        a.関連指示子,
        '著作' AS came_from,
        h.著作_id
    FROM 巻 AS k
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 関連 AS a ON h.著作_id = a.著作_id
    UNION ALL
    SELECT
        k.id,
        a.個人_id,
        a.関連指示子,
        '内容細目',
        e.著作_id
    FROM 巻 AS k
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 内容細目 AS e ON k.id = e.巻_id
    INNER JOIN 関連 AS a ON e.著作_id = a.著作_id  -- noqa: ST09
    WHERE e.著作_id <> h.著作_id
    UNION ALL
    SELECT
        k.id,
        a.個人_id,
        a.関連指示子,
        '表現形',
        h.著作_id
    FROM 巻 AS k
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 関連 AS a ON h.id = a.表現形_id
    UNION ALL
    SELECT
        k.id,
        a.個人_id,
        a.関連指示子,
        '体現形',
        h.著作_id
    FROM 巻 AS k
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 体現形 AS t ON k.id = t.巻_id
    INNER JOIN 関連 AS a ON t.id = a.体現形_id
) AS d;

COMMENT ON VIEW 巻_関連 IS
'Each 巻''s credits, derived from its own 著作, the other 著作 of its contents
entries, its 表現形 and its 体現形; came_from names the source, and 著作_id is
the 著作 credited (the contribution, for a contents entry) or, for 表現形 and
体現形 credits, the 巻''s own 著作. Printed names are per 体現形: see 体現形_関連
(spec catalog/credits)';

CREATE VIEW 関連_不明 WITH (security_invoker = true) AS
SELECT
    a.id AS 関連_id,
    a.個人_id,
    p.優先名称,
    a.level,
    a.著作_id,
    w.title,
    a.表現形_id,
    a.体現形_id,
    a.notes
FROM 関連 AS a
INNER JOIN 個人 AS p ON a.個人_id = p.id
LEFT JOIN 著作 AS w ON a.著作_id = w.id
WHERE a.関連指示子 = 'unknown';

COMMENT ON VIEW 関連_不明 IS
'Review queue: credits with role unknown (Airtable''s role-less 著者 links load
on the 著作), with the 個人 and 著作; give each its role by updating 関連指示子
(spec catalog/credits)';

-- Built from 体現形 in four branches of its own, not by joining 巻_関連 to
-- 体現形: that join would put a 体現形 credit (the 特装版's 装丁者) on every
-- sibling 体現形 of the 巻.
CREATE VIEW 体現形_関連 WITH (security_invoker = true) AS
SELECT DISTINCT
    d.体現形_id,
    d.巻_id,
    d.個人_id,
    d.関連指示子,
    d.came_from,
    d.著作_id,
    coalesce(n.著者名, p.優先名称) AS 著者名,
    coalesce(n.読み::text, p.優先名称の読み::text) AS 読み
FROM (
    SELECT
        t.id AS 体現形_id,
        k.id AS 巻_id,
        a.個人_id,
        a.関連指示子,
        '著作' AS came_from,
        h.著作_id
    FROM 体現形 AS t
    INNER JOIN 巻 AS k ON t.巻_id = k.id
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 関連 AS a ON h.著作_id = a.著作_id
    UNION ALL
    SELECT
        t.id AS 体現形_id,
        k.id AS 巻_id,
        a.個人_id,
        a.関連指示子,
        '内容細目',
        e.著作_id
    FROM 体現形 AS t
    INNER JOIN 巻 AS k ON t.巻_id = k.id
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 内容細目 AS e ON k.id = e.巻_id
    INNER JOIN 関連 AS a ON e.著作_id = a.著作_id  -- noqa: ST09
    WHERE e.著作_id <> h.著作_id
    UNION ALL
    SELECT
        t.id AS 体現形_id,
        k.id AS 巻_id,
        a.個人_id,
        a.関連指示子,
        '表現形',
        h.著作_id
    FROM 体現形 AS t
    INNER JOIN 巻 AS k ON t.巻_id = k.id
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 関連 AS a ON h.id = a.表現形_id
    UNION ALL
    SELECT
        t.id AS 体現形_id,
        k.id AS 巻_id,
        a.個人_id,
        a.関連指示子,
        '体現形',
        h.著作_id
    FROM 体現形 AS t
    INNER JOIN 巻 AS k ON t.巻_id = k.id
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    INNER JOIN 関連 AS a ON t.id = a.体現形_id
) AS d
INNER JOIN 個人 AS p ON d.個人_id = p.id
LEFT JOIN 体現形_著者名 AS n ON d.体現形_id = n.体現形_id AND d.個人_id = n.個人_id;

COMMENT ON VIEW 体現形_関連 IS
'Each 体現形''s credits: those of its 巻 (its 著作, the other 著作 of its contents,
its 表現形) plus credits on this 体現形, never those on a sibling 体現形 of the
same 巻. came_from and 著作_id are as in 巻_関連. Each carries the printed name
recorded for this 体現形 and 個人, or else the 個人''s 優先名称
(catalog/credits: Name as credited; ADR-009 §1)';

COMMENT ON COLUMN 体現形_関連.著者名 IS
'The printed name from 体現形_著者名, or the 個人''s 優先名称 when none is recorded
(catalog/credits: Name as credited; ADR-009 §1)';

COMMENT ON COLUMN 体現形_関連.読み IS
'The printed name''s reading, or the 個人''s 優先名称の読み when no printed name is
recorded. Katakana only in the first case; the fallback may hold Latin letters,
which name_reading allows (catalog/credits: Name as credited; ADR-009 §1, §2)';

-- Loaders never wrote credited_name, but a ledger row that recorded it would
-- report a phantom change on the next load. No-op when no row has the key.
UPDATE ingest.load_target
SET
    written = written - 'credited_name',
    from_source = from_source - 'credited_name'
WHERE target_table = '関連';
