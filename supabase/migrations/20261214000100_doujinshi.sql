-- doujinshi: the 同人誌 domain (change doujinshi; specs catalog/doujinshi,
-- platform/api-access; ADR-010). Reshapes the placeholder 同人誌 into a keyed
-- entity with its circles, event iteration, adult designation and fanwork links,
-- and adds the read surface the shopping PWA uses.

-- The reshape drops columns and the events table. Both are empty on euterpe
-- (design D1): refuse to run on data.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM 同人誌) OR EXISTS (SELECT 1 FROM events) THEN
        RAISE EXCEPTION 'doujinshi migration needs empty 同人誌 and events';
    END IF;
END
$$;

--
-- 成人指定: the adult-designation vocabulary (design D7).
--

CREATE TABLE 成人指定 (
    name text PRIMARY KEY CONSTRAINT 成人指定_name_check CHECK (btrim(name) <> ''),
    jpro_code text NOT NULL CONSTRAINT 成人指定_jpro_code_check CHECK (jpro_code ~ '^0[0-6]$'),
    informal_name text NOT NULL UNIQUE CONSTRAINT 成人指定_informal_name_check CHECK (btrim(informal_name) <> ''),
    source text NOT NULL CONSTRAINT 成人指定_source_check CHECK (source IN ('JPRO', 'owner')),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE 成人指定 IS
'An adult designation: a JPRO B0610 code with its name, or a local refinement of
one (source owner). Several names may share a code (指定なし and 指定なし（R-15）
are both 00), so the name is the key. New rows come by migration
(catalog/doujinshi: Every 同人誌 has an adult designation).
FD: name -> jpro_code, informal_name, source';

COMMENT ON COLUMN 成人指定.jpro_code IS
'JPRO 【成人指定】 (B0610) code, 00 to 06 (catalog/doujinshi)';

COMMENT ON COLUMN 成人指定.informal_name IS
'The everyday label (All ages, R-15, R-18, R-18G), as Airtable and shops use it;
unique (catalog/doujinshi)';

COMMENT ON COLUMN 成人指定.source IS
'JPRO for a name from the JPRO code list, owner for a local refinement
(catalog/doujinshi)';

CREATE TRIGGER set_成人指定_modified_at BEFORE UPDATE ON 成人指定
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

INSERT INTO 成人指定 (name, jpro_code, informal_name, source) VALUES
    ('指定なし', '00', 'All ages', 'JPRO'),
    ('指定なし（R-15）', '00', 'R-15', 'owner'),
    ('成人向け（性）', '03', 'R-18', 'JPRO'),
    ('成人向け（暴力）', '04', 'R-18G', 'JPRO');

--
-- The reshaped 同人誌 (design D2).
--

DROP INDEX 同人誌_event_name_idx;

ALTER TABLE 同人誌
DROP COLUMN circle_name,
DROP COLUMN event_name,
DROP COLUMN content_rating,
DROP COLUMN 著作_id,
ADD COLUMN 典拠形アクセス・ポイント text NOT NULL
CONSTRAINT 同人誌_典拠形アクセス・ポイント_check CHECK (btrim(典拠形アクセス・ポイント) <> '')
CONSTRAINT 同人誌_典拠形アクセス・ポイント_key UNIQUE,
ADD COLUMN 成人指定 text NOT NULL REFERENCES 成人指定 (name) ON DELETE RESTRICT,
ADD CONSTRAINT 同人誌_title_check CHECK (btrim(title) <> '');

CREATE INDEX 同人誌_成人指定_idx ON 同人誌 (成人指定);

COMMENT ON TABLE 同人誌 IS
'A 同人誌: a work self-published by a circle. Surrogate key id; the natural
key is 典拠形アクセス・ポイント, which its writer stores from the function
同人誌_典拠形アクセス・ポイント (catalog/doujinshi: A 同人誌 is identified by its
access point; ADR-001 §4, ADR-010).
FD: id -> title, 典拠形アクセス・ポイント, 成人指定, publication_date, purchase_url, notes';

COMMENT ON CONSTRAINT 同人誌_典拠形アクセス・ポイント_key ON 同人誌 IS
'Natural key: the first circle''s access point, the title and the event iteration,
plus a numeric qualifier when two books share them (ADR-006 §2)';

COMMENT ON COLUMN 同人誌.典拠形アクセス・ポイント IS
'The natural key: <first circle''s access point>. <title>, plus
" (<即売会> <回次>)" when linked to an iteration, plus " (2)", " (3)", ... on
collision. Stored by the writer; access_point_drift lists rows whose links no
longer give it (catalog/doujinshi)';

COMMENT ON COLUMN 同人誌.成人指定 IS
'The adult designation. No default: an insert that omits it fails, because the
owner filters covers by it (catalog/doujinshi: Every 同人誌 has an adult
designation)';

DROP TABLE events;

--
-- Fanwork links (design D8).
--

CREATE TABLE 同人誌_著作 (
    同人誌_id integer NOT NULL REFERENCES 同人誌 (id) ON DELETE RESTRICT,
    著作_id integer NOT NULL REFERENCES 著作 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (同人誌_id, 著作_id)
);

CREATE INDEX 同人誌_著作_著作_id_idx ON 同人誌_著作 (著作_id);

COMMENT ON TABLE 同人誌_著作 IS
'A 同人誌 is a fanwork of a 著作, each pair at most once; a crossover links
several. A 同人誌 with no link has no row (catalog/doujinshi: A 同人誌 may be a
fanwork of several works; ADR-006 §3)';

CREATE TRIGGER set_同人誌_著作_modified_at BEFORE UPDATE ON 同人誌_著作
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- Circle links (design D4).
--

CREATE TABLE 同人誌_サークル (
    同人誌_id integer NOT NULL REFERENCES 同人誌 (id) ON DELETE RESTRICT,
    サークル_id integer NOT NULL REFERENCES サークル (id) ON DELETE RESTRICT,
    display_order integer NOT NULL CONSTRAINT 同人誌_サークル_display_order_check CHECK (display_order > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (同人誌_id, サークル_id),
    CONSTRAINT 同人誌_サークル_同人誌_id_display_order_key UNIQUE (同人誌_id, display_order)
    DEFERRABLE INITIALLY IMMEDIATE
);

CREATE INDEX 同人誌_サークル_サークル_id_idx ON 同人誌_サークル (サークル_id);

COMMENT ON TABLE 同人誌_サークル IS
'A circle of a 同人誌, each at most once, at a distinct position; a 合同誌 links
several. The lowest display_order is the first circle, which the access point
names. Every 同人誌 has at least one link, and a stand-in only alone, checked at
commit by circle_link_check (catalog/doujinshi: Every 同人誌 links at least one
サークル).
FD: 同人誌_id, サークル_id -> display_order';

COMMENT ON CONSTRAINT 同人誌_サークル_同人誌_id_display_order_key ON 同人誌_サークル IS
'One circle per position. DEFERRABLE, so a transaction can rewrite the order
(catalog/doujinshi)';

CREATE TRIGGER set_同人誌_サークル_modified_at BEFORE UPDATE ON 同人誌_サークル
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- Stand-in circles (design D5; ADR-010 §2).
--

CREATE TABLE stand_in_circle (
    サークル_id integer PRIMARY KEY REFERENCES サークル (id) ON DELETE RESTRICT,
    kind text NOT NULL UNIQUE CONSTRAINT stand_in_circle_kind_check CHECK (kind IN ('unknown', 'unlisted')),
    english_name text NOT NULL UNIQUE CONSTRAINT stand_in_circle_english_name_check CHECK (btrim(english_name) <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE stand_in_circle IS
'Marks the two seeded サークル that stand for a missing circle: unknown (no copy
yet to check) and unlisted (the work prints no circle). A stand-in is linked
alone, has no members and keeps its names; the RESTRICT key keeps its サークル
row (catalog/doujinshi: Stand-in circles stand for a missing circle; ADR-010 §2).
FD: サークル_id -> kind, english_name';

COMMENT ON COLUMN stand_in_circle.english_name IS
'English display text the app may show instead of the stored Japanese name; the
access point uses the Japanese name (catalog/doujinshi)';

CREATE TRIGGER set_stand_in_circle_modified_at BEFORE UPDATE ON stand_in_circle
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

INSERT INTO サークル (優先名称, 優先名称の読み, 典拠形アクセス・ポイント) VALUES
    ('[サークル不明]', 'サークルフメイ', '[サークル不明]'),
    ('[サークル名なし]', 'サークルメイナシ', '[サークル名なし]');

INSERT INTO stand_in_circle (サークル_id, kind, english_name)
SELECT
    s.id,
    v.kind,
    v.english_name
FROM (
    VALUES
        ('[サークル不明]', 'unknown', '[unknown]'),
        ('[サークル名なし]', 'unlisted', '[unlisted]')
) AS v (access_point, kind, english_name)
INNER JOIN サークル AS s ON v.access_point = s.典拠形アクセス・ポイント;

--
-- check_circle_links: at least one circle, and a stand-in only alone, at commit
-- (design D4, D5).
--

CREATE FUNCTION check_circle_links()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_ids integer[];
    v_id integer;
    v_links integer;
    v_stand_ins integer;
BEGIN
    IF TG_TABLE_NAME = '同人誌' THEN
        v_ids := ARRAY[NEW.id];
    ELSIF TG_OP = 'INSERT' THEN
        v_ids := ARRAY[NEW.同人誌_id];
    ELSIF TG_OP = 'DELETE' THEN
        v_ids := ARRAY[OLD.同人誌_id];
    ELSE
        v_ids := ARRAY[NEW.同人誌_id, OLD.同人誌_id];
    END IF;

    FOREACH v_id IN ARRAY v_ids LOOP
        CONTINUE WHEN NOT EXISTS (SELECT 1 FROM 同人誌 WHERE id = v_id);
        SELECT
            count(*),
            count(*) FILTER (WHERE s.サークル_id IS NOT NULL)
        INTO v_links, v_stand_ins
        FROM 同人誌_サークル AS l
        LEFT JOIN stand_in_circle AS s ON s.サークル_id = l.サークル_id
        WHERE l.同人誌_id = v_id;
        IF v_links = 0 THEN
            RAISE EXCEPTION '同人誌 % has no サークル link', v_id
                USING ERRCODE = '23514';
        ELSIF v_stand_ins > 0 AND v_links > 1 THEN
            RAISE EXCEPTION '同人誌 % links a stand-in サークル together with another', v_id
                USING ERRCODE = '23514';
        END IF;
    END LOOP;
    RETURN NULL;
END;
$$;

COMMENT ON FUNCTION check_circle_links() IS
'Constraint trigger, deferred to commit: each 同人誌 touched that still exists has
at least one サークル link, and a stand-in link only alone (catalog/doujinshi:
Every 同人誌 links at least one サークル; ADR-010 §2)';

CREATE CONSTRAINT TRIGGER circle_link_check
AFTER INSERT ON 同人誌
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_circle_links();

CREATE CONSTRAINT TRIGGER circle_link_check
AFTER INSERT OR UPDATE OR DELETE ON 同人誌_サークル
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_circle_links();

--
-- check_stand_in_circle: a stand-in has no members and keeps its names (design
-- D5).
--

CREATE FUNCTION check_stand_in_circle()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_TABLE_NAME = '個人_サークル' THEN
        IF EXISTS (SELECT 1 FROM stand_in_circle WHERE サークル_id = NEW.サークル_id) THEN
            RAISE EXCEPTION 'サークル % is a stand-in and has no members', NEW.サークル_id
                USING ERRCODE = '23514';
        END IF;
    ELSIF EXISTS (SELECT 1 FROM stand_in_circle WHERE サークル_id = OLD.id)
        AND (
            NEW.優先名称 IS DISTINCT FROM OLD.優先名称
            OR NEW.優先名称の読み IS DISTINCT FROM OLD.優先名称の読み
            OR NEW.典拠形アクセス・ポイント IS DISTINCT FROM OLD.典拠形アクセス・ポイント
        ) THEN
        RAISE EXCEPTION 'サークル % is a stand-in: its names cannot change', OLD.id
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

COMMENT ON FUNCTION check_stand_in_circle() IS
'Refuses a member for a stand-in サークル, and a change to a stand-in''s
優先名称, reading or access point (catalog/doujinshi: Stand-in circles stand for
a missing circle; ADR-010 §2)';

CREATE TRIGGER stand_in_member_check
BEFORE INSERT OR UPDATE ON 個人_サークル
FOR EACH ROW EXECUTE FUNCTION check_stand_in_circle();

CREATE TRIGGER stand_in_name_check
BEFORE UPDATE ON サークル
FOR EACH ROW EXECUTE FUNCTION check_stand_in_circle();

-- Trigger functions are not for the API roles (migration 20261206001400).
REVOKE EXECUTE ON FUNCTION check_circle_links(), check_stand_in_circle()
FROM PUBLIC, anon, authenticated, discovery_worker, service_role;

--
-- Events: 即売会, their numbered iterations, and the 同人誌 event link (design
-- D6).
--

CREATE TABLE 即売会 (
    id integer GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    優先名称 text NOT NULL UNIQUE CONSTRAINT 即売会_優先名称_check CHECK (btrim(優先名称) <> ''),
    優先名称の読み name_reading NOT NULL,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE 即売会 IS
'A 同人誌 sale event (即売会), named without its number (NCR2018 §8.1.4.1D), such as
コミックマーケット. Surrogate key id; the natural key is 優先名称
(catalog/doujinshi: A 同人誌 links at most one event iteration; ADR-010 §1).
FD: id -> 優先名称, 優先名称の読み, notes';

CREATE TRIGGER set_即売会_modified_at BEFORE UPDATE ON 即売会
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

INSERT INTO 即売会 (優先名称, 優先名称の読み) VALUES
    ('コミックマーケット', 'コミックマーケット'),
    ('コミティア', 'コミティア'),
    ('関西コミティア', 'カンサイコミティア'),
    ('こみっくトレジャー', 'コミックトレジャー'),
    ('秋葉原超同人祭＋', 'アキハバラチョウドウジンサイプラス');

CREATE TABLE 即売会_回次 (
    id integer GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    即売会_id integer NOT NULL REFERENCES 即売会 (id) ON DELETE RESTRICT,
    回次 integer NOT NULL CONSTRAINT 即売会_回次_回次_check CHECK (回次 > 0),
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT 即売会_回次_natural_key UNIQUE (即売会_id, 回次)
);

COMMENT ON TABLE 即売会_回次 IS
'One numbered iteration of a 即売会, such as コミックマーケット 107: the 回次 as the
number alone (NCR2018 records 「第107回」). Surrogate key id
(catalog/doujinshi: A 同人誌 links at most one event iteration).
FD: id -> 即売会_id, 回次, notes';

COMMENT ON CONSTRAINT 即売会_回次_natural_key ON 即売会_回次 IS
'Natural key: each iteration of a 即売会 once (ADR-006 §2)';

CREATE TRIGGER set_即売会_回次_modified_at BEFORE UPDATE ON 即売会_回次
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

CREATE TABLE 同人誌_即売会_回次 (
    同人誌_id integer PRIMARY KEY REFERENCES 同人誌 (id) ON DELETE RESTRICT,
    即売会_回次_id integer NOT NULL REFERENCES 即売会_回次 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX 同人誌_即売会_回次_即売会_回次_id_idx ON 同人誌_即売会_回次 (即売会_回次_id);

COMMENT ON TABLE 同人誌_即売会_回次 IS
'The iteration a 同人誌 was sold at, at most one. A 同人誌 sold only online or in
shops has no row (catalog/doujinshi: A 同人誌 links at most one event iteration;
ADR-006 §3).
FD: 同人誌_id -> 即売会_回次_id';

CREATE TRIGGER set_同人誌_即売会_回次_modified_at BEFORE UPDATE ON 同人誌_即売会_回次
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- The base access point (design D3). The loader and the PWA both call it; the
-- writer stores its result, plus a numeric qualifier on collision.
--

CREATE FUNCTION 同人誌_典拠形アクセス・ポイント(title text, サークル_id integer, 即売会_回次_id integer)
RETURNS text
LANGUAGE sql
STABLE
AS $$
    -- Arguments are qualified by the function name: column names win in SQL
    -- functions.
    SELECT
        s.典拠形アクセス・ポイント || '. ' || 同人誌_典拠形アクセス・ポイント.title
        || coalesce(' (' || e.優先名称 || ' ' || r.回次 || ')', '')
    FROM サークル AS s
    LEFT JOIN 即売会_回次 AS r ON r.id = 同人誌_典拠形アクセス・ポイント.即売会_回次_id
    LEFT JOIN 即売会 AS e ON r.即売会_id = e.id
    WHERE s.id = 同人誌_典拠形アクセス・ポイント.サークル_id;
$$;

COMMENT ON FUNCTION 同人誌_典拠形アクセス・ポイント(text, integer, integer) IS
'The base access point of a 同人誌: the circle''s 典拠形アクセス・ポイント, ". ",
the title, and " (<即売会> <回次>)" when an iteration is given (NULL for none). Pass
the first circle by display_order. NULL when the circle does not exist. A stored
access point may add " (2)", " (3)", ... to it (catalog/doujinshi: A 同人誌 is
identified by its access point)';

-- PostgreSQL grants EXECUTE on a new function to PUBLIC, and Supabase's default
-- privileges to the API roles: only the owner's role may run it.
REVOKE EXECUTE ON FUNCTION 同人誌_典拠形アクセス・ポイント(text, integer, integer)
FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION 同人誌_典拠形アクセス・ポイント(text, integer, integer) TO authenticated;

--
-- The unchecked-designation mark (design D13).
--

CREATE TABLE 同人誌_成人指定_未確認 (
    同人誌_id integer PRIMARY KEY REFERENCES 同人誌 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE 同人誌_成人指定_未確認 IS
'A row asserts that the 同人誌''s 成人指定 was defaulted at load and nobody has
checked it yet: "not yet known" as its own fact, the review-table pattern. An
update that sets the 成人指定 clears it (clear_unchecked_rating), and so does
deleting the row (catalog/doujinshi: Every 同人誌 has an adult designation;
ADR-006 §3)';

CREATE TRIGGER set_同人誌_成人指定_未確認_modified_at BEFORE UPDATE ON 同人誌_成人指定_未確認
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

CREATE FUNCTION clear_unchecked_rating()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    DELETE FROM 同人誌_成人指定_未確認 WHERE 同人誌_id = NEW.id;
    RETURN NULL;
END;
$$;

COMMENT ON FUNCTION clear_unchecked_rating() IS
'Clears a 同人誌''s unchecked mark when an UPDATE sets its 成人指定, to a new
value or the same one: that is how the owner confirms a designation
(catalog/doujinshi: Every 同人誌 has an adult designation)';

CREATE TRIGGER clear_unchecked_rating
AFTER UPDATE OF 成人指定 ON 同人誌
FOR EACH ROW EXECUTE FUNCTION clear_unchecked_rating();

-- Trigger functions are kept from every caller (migration 20261206001400).
REVOKE EXECUTE ON FUNCTION clear_unchecked_rating()
FROM PUBLIC, anon, authenticated, discovery_worker, service_role;

--
-- The read surface: the list, the lookup and the wanted list (design D9).
--

CREATE VIEW 同人誌_一覧 WITH (security_invoker = true) AS
WITH circles AS (
    SELECT
        l.同人誌_id,
        array_agg(l.サークル_id ORDER BY l.display_order) AS サークル_id,
        array_agg(s.優先名称 ORDER BY l.display_order) AS サークル
    FROM 同人誌_サークル AS l
    INNER JOIN サークル AS s ON l.サークル_id = s.id
    GROUP BY l.同人誌_id
),

works AS (
    SELECT
        w.同人誌_id,
        array_agg(w.著作_id ORDER BY w.著作_id) AS 著作_id
    FROM 同人誌_著作 AS w
    GROUP BY w.同人誌_id
),

copies AS (
    SELECT
        c.同人誌_id,
        bool_or(is_owned(c.status)) AS 所蔵,
        array_agg(c.id ORDER BY c.copy_number) AS 個別資料_id,
        array_agg(c.status ORDER BY c.copy_number) AS item_statuses
    FROM 個別資料 AS c
    WHERE c.同人誌_id IS NOT NULL
    GROUP BY c.同人誌_id
)

SELECT
    d.id AS 同人誌_id,
    d.title,
    d.典拠形アクセス・ポイント,
    coalesce(circles.サークル_id, '{}') AS サークル_id,
    coalesce(circles.サークル, '{}') AS サークル,
    h.即売会_回次_id,
    e.優先名称 AS 即売会,
    o.回次,
    d.成人指定,
    r.informal_name,
    m.同人誌_id IS NOT NULL AS 成人指定_未確認,
    d.publication_date,
    d.purchase_url,
    coalesce(works.著作_id, '{}') AS 著作_id,
    coalesce(copies.所蔵, false) AS 所蔵,
    coalesce(copies.個別資料_id, '{}') AS 個別資料_id,
    coalesce(copies.item_statuses, '{}') AS item_statuses
FROM 同人誌 AS d
INNER JOIN 成人指定 AS r ON d.成人指定 = r.name
LEFT JOIN 同人誌_即売会_回次 AS h ON d.id = h.同人誌_id
LEFT JOIN 即売会_回次 AS o ON h.即売会_回次_id = o.id
LEFT JOIN 即売会 AS e ON o.即売会_id = e.id
LEFT JOIN 同人誌_成人指定_未確認 AS m ON d.id = m.同人誌_id
LEFT JOIN circles ON d.id = circles.同人誌_id
LEFT JOIN works ON d.id = works.同人誌_id
LEFT JOIN copies ON d.id = copies.同人誌_id;

COMMENT ON VIEW 同人誌_一覧 IS
'One row per 同人誌: its circles (ids and 優先名称, in link order), its event
iteration, its 成人指定 with the informal name and whether it is unchecked, its
fanwork 著作, whether it is owned (所蔵: any copy in an owned status), and its
copies'' ids and statuses. Arrays are empty, never NULL (catalog/doujinshi,
the lookup requirement)';

CREATE FUNCTION circle_or_title_lookup(query text)
RETURNS SETOF 同人誌_一覧
LANGUAGE sql
STABLE
SECURITY INVOKER
AS $$
    -- strpos, not LIKE: % and _ in a query match literally.
    WITH q AS (
        SELECT lower(normalize(btrim(circle_or_title_lookup.query), NFKC)) AS q
    )
    SELECT v.*
    FROM 同人誌_一覧 AS v, q
    WHERE
        q.q <> ''
        AND (
            strpos(lower(normalize(v.title, NFKC)), q.q) > 0
            OR EXISTS (
                SELECT 1
                FROM 同人誌_サークル AS l
                INNER JOIN サークル AS s ON l.サークル_id = s.id
                WHERE
                    l.同人誌_id = v.同人誌_id
                    AND NOT EXISTS (SELECT 1 FROM stand_in_circle AS x WHERE x.サークル_id = s.id)
                    AND (
                        strpos(lower(normalize(s.優先名称, NFKC)), q.q) > 0
                        OR strpos(lower(normalize(s.優先名称の読み, NFKC)), q.q) > 0
                        OR strpos(lower(normalize(coalesce(s.優先名称_ローマ字読み形, ''), NFKC)), q.q) > 0
                    )
            )
        )
    ORDER BY v.title, v.同人誌_id;
$$;

COMMENT ON FUNCTION circle_or_title_lookup(text) IS
'The shop-floor lookup: each 同人誌 whose title, or a linked circle''s 優先名称,
reading or romanized name, contains the query, both sides compared after NFKC
normalization and lower-casing, as 同人誌_一覧 rows in title order. Stand-in
circles'' names never match. A blank query returns no rows. Runs as the caller
(catalog/doujinshi, the lookup
requirement)';

REVOKE EXECUTE ON FUNCTION circle_or_title_lookup(text)
FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION circle_or_title_lookup(text) TO authenticated;

CREATE VIEW doujinshi_purchase_list WITH (security_invoker = true) AS
SELECT
    c.id AS 個別資料_id,
    c.status,
    c.notes,
    v.同人誌_id,
    v.title,
    v.典拠形アクセス・ポイント,
    v.サークル_id,
    v.サークル,
    v.即売会_回次_id,
    v.即売会,
    v.回次,
    v.成人指定,
    v.informal_name
FROM 個別資料 AS c
INNER JOIN 同人誌_一覧 AS v ON c.同人誌_id = v.同人誌_id
WHERE
    c.status = ANY(
        ARRAY[
            'pending'::item_status,
            'research'::item_status,
            'queued'::item_status,
            'want'::item_status,
            'in cart'::item_status,
            'proxy request'::item_status,
            'ordered'::item_status
        ]
    );

COMMENT ON VIEW doujinshi_purchase_list IS
'同人誌 個別資料 with a want-list status (the statuses purchase_list uses, which
lists books only), with the copy''s id, status and notes and the 同人誌''s title,
circles, event and 成人指定 (catalog/doujinshi, the wanted-list
requirement; ADR-010 §3)';

--
-- API exposure (design D10). The owner's role keeps its default grants on the
-- new tables, except the fixed vocabularies. The discovery worker gets nothing.
--

REVOKE INSERT, UPDATE, DELETE ON 成人指定, stand_in_circle FROM authenticated;

REVOKE ALL ON
同人誌, 成人指定, 同人誌_サークル, stand_in_circle, 同人誌_成人指定_未確認,
即売会, 即売会_回次, 同人誌_即売会_回次, 同人誌_著作, 同人誌_一覧,
doujinshi_purchase_list
FROM discovery_worker;

--
-- An optional schedule for an iteration (design D6).
--

CREATE TABLE 即売会_回次_開催 (
    即売会_回次_id integer PRIMARY KEY REFERENCES 即売会_回次 (id) ON DELETE RESTRICT,
    開催地 text NOT NULL CONSTRAINT 即売会_回次_開催_開催地_check CHECK (btrim(開催地) <> ''),
    first_day date NOT NULL,
    last_day date NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT 即売会_回次_開催_days_check CHECK (last_day >= first_day)
);

COMMENT ON TABLE 即売会_回次_開催 IS
'Where and on which days an iteration is held, entered by hand; an iteration with no
schedule has no row. The last day is no earlier than the first. 開催年 is derived
by the function 開催年 (catalog/doujinshi: A 同人誌 links at most one event
iteration; ADR-006 §3, §6).
FD: 即売会_回次_id -> 開催地, first_day, last_day';

CREATE TRIGGER set_即売会_回次_開催_modified_at BEFORE UPDATE ON 即売会_回次_開催
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

CREATE FUNCTION 開催年(即売会_回次_開催)
RETURNS integer
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT extract(YEAR FROM $1.first_day)::integer;
$$;

COMMENT ON FUNCTION 開催年(即売会_回次_開催) IS
'The year an iteration is held: the year of its first day. Computed, not stored
(catalog/doujinshi; ADR-006 §6)';

REVOKE EXECUTE ON FUNCTION 開催年(即売会_回次_開催) FROM PUBLIC, anon, discovery_worker;
REVOKE ALL ON 即売会_回次_開催 FROM discovery_worker;

--
-- Drift: stored access points the links no longer give (design D3).
--

CREATE VIEW access_point_drift WITH (security_invoker = true) AS
WITH first_circle AS (
    SELECT DISTINCT ON (l.同人誌_id)
        l.同人誌_id,
        l.サークル_id
    FROM 同人誌_サークル AS l
    ORDER BY l.同人誌_id ASC, l.display_order ASC
),

expected AS (
    SELECT
        d.id AS 同人誌_id,
        d.典拠形アクセス・ポイント,
        同人誌_典拠形アクセス・ポイント(d.title, f.サークル_id, h.即売会_回次_id) AS expected_access_point
    FROM 同人誌 AS d
    INNER JOIN first_circle AS f ON d.id = f.同人誌_id
    LEFT JOIN 同人誌_即売会_回次 AS h ON d.id = h.同人誌_id
)

SELECT
    同人誌_id,
    典拠形アクセス・ポイント,
    expected_access_point
FROM expected
WHERE
    -- Compared as strings: the base may hold ( [ . and is never a pattern.
    NOT (
        典拠形アクセス・ポイント = expected_access_point
        OR (
            left(典拠形アクセス・ポイント, length(expected_access_point) + 2) = expected_access_point || ' ('
            AND substr(典拠形アクセス・ポイント, length(expected_access_point) + 3) ~ '^[0-9]+\)$'
        )
    );

COMMENT ON VIEW access_point_drift IS
'Each 同人誌 whose stored 典拠形アクセス・ポイント is neither the base its links
give now (同人誌_典拠形アクセス・ポイント over the first circle and the iteration)
nor that base plus a numeric qualifier: a circle renamed or swapped without a
rebuild (catalog/doujinshi: A 同人誌 is identified by its access point)';

REVOKE ALL ON access_point_drift FROM discovery_worker;
