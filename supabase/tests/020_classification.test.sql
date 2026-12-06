BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(37);

-- Test helpers (temporary, rolled back with the file). book() makes the
-- original ja 表現形, run and 巻 of a 著作 if needed, plus one 体現形, and
-- records its シリーズ membership when one is given.
CREATE FUNCTION pg_temp.book(work integer, vol text, pub integer, series integer DEFAULT NULL)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    e integer;
    v integer;
    t integer;
BEGIN
    SELECT id INTO e FROM 表現形 WHERE 著作_id = work AND is_original;
    IF e IS NULL THEN
        INSERT INTO 表現形 (著作_id, language, is_original, 典拠形アクセス・ポイント)
        SELECT work, 'ja', true, w.典拠形アクセス・ポイント || '. ja' FROM 著作 AS w WHERE w.id = work
        RETURNING id INTO e;
        INSERT INTO edition_run (表現形_id, edition_type) VALUES (e, 'tankoubon');
    END IF;
    SELECT id INTO v FROM 巻 WHERE 表現形_id = e AND edition_type = 'tankoubon' AND 巻次 = vol;
    IF v IS NULL THEN
        INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (e, 'tankoubon', vol) RETURNING id INTO v;
    END IF;
    INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示) VALUES (v, '冊子', pub, '通常版') RETURNING id INTO t;
    IF series IS NOT NULL THEN
        INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (t, series);
    END IF;
    RETURN t;
END;
$$;

-- The 巻 of a 著作's original 表現形 with 巻次 vol.
CREATE FUNCTION pg_temp.vol(work integer, vol text)
RETURNS integer
LANGUAGE sql
STABLE
AS $$
    SELECT k.id FROM 巻 AS k
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    WHERE h.著作_id = work AND h.is_original AND k.巻次 = vol
$$;

-- Effective terms of a 著作 as 'label|role|origin|シリーズ_id', sorted.
CREATE FUNCTION pg_temp.work_terms(work integer)
RETURNS text []
LANGUAGE sql
STABLE
AS $$
    SELECT coalesce(
        array_agg(
            u.label || '|' || e.role::text || '|' || e.origin || '|' || coalesce(e.シリーズ_id::text, '-')
            ORDER BY u.label, e.origin, e.シリーズ_id
        ),
        '{}'
    )
    FROM 著作_effective_統制語 AS e
    INNER JOIN 統制語 AS u ON e.統制語_id = u.id
    WHERE e.著作_id = work
$$;

-- Effective term labels of a 巻, distinct and sorted.
CREATE FUNCTION pg_temp.vol_labels(vol integer)
RETURNS text []
LANGUAGE sql
STABLE
AS $$
    SELECT coalesce(array_agg(DISTINCT u.label ORDER BY u.label), '{}')
    FROM 巻_effective_統制語 AS e
    INNER JOIN 統制語 AS u ON e.統制語_id = u.id
    WHERE e.巻_id = vol
$$;

-- Shared fixtures
INSERT INTO 出版社 (id, native_name, english_name) VALUES
(100, 'KADOKAWA', 'Kadokawa'),
(101, '一迅社', 'Ichijinsha'),
(102, '芳文社', 'Houbunsha'),
(103, '祥伝社', 'Shodensha');

INSERT INTO シリーズ (id, 出版社_id, name) VALUES
(200, 102, 'まんがタイムKRコミックス'),
(201, 101, '百合姫コミックス'),
(202, 100, '電撃コミックス'),
(203, 100, '電撃コミックスNEXT'),
(204, 103, 'FEEL COMICS');

-- Vocabularies carry provenance

SELECT throws_ok(
    $$
        INSERT INTO vocabulary (name, maintainer, role)
        VALUES ('No authority', 'owner', '著作の形式')
    $$,
    '23502',
    NULL,
    'Missing authority level rejected'
);

INSERT INTO vocabulary (id, name, maintainer, authority_level, role) VALUES
(600, 'Audience', 'owner', 'personal', '対象利用者');

SELECT lives_ok(
    $$
        INSERT INTO vocabulary (id, name, maintainer, authority_level, source_url, retrieved_on, role) VALUES
        (601, 'Genre and form', 'owner', 'personal', NULL, NULL, '著作の形式'),
        (602, 'NDL genre/form terms', '国立国会図書館', 'standard',
         'https://id.ndl.go.jp/auth/ndlgft', '2026-12-05', '著作の形式')
    $$,
    'Owner''s vocabulary alongside a standard one: both accepted'
);

INSERT INTO vocabulary (id, name, maintainer, authority_level, source_url, version, role) VALUES
(603, 'Google Books manga subjects', 'Google', 'platform',
 'https://support.google.com/books/partner/answer/6358351', '2026-12', '著作の形式');

INSERT INTO 統制語 (id, vocabulary_id, role, label, external_id, definition) VALUES
(700, 600, '対象利用者', '青年', NULL, NULL),
(701, 600, '対象利用者', '女性', NULL, NULL),
(702, 601, '著作の形式', '4コマ', NULL, NULL),
(703, 601, '著作の形式', '百合', NULL, NULL),
(704, 602, '著作の形式', '漫画', 'https://id.ndl.go.jp/auth/ndlgft/001347325', NULL);

SELECT results_eq(
    $$
        SELECT u.label, v.authority_level::text
        FROM 統制語 AS u
        INNER JOIN vocabulary AS v ON u.vocabulary_id = v.id
        WHERE v.role = '著作の形式' AND v.id IN (601, 602)
        ORDER BY u.id
    $$,
    $$ VALUES ('4コマ', 'personal'), ('百合', 'personal'), ('漫画', 'standard') $$,
    'Owner''s vocabulary alongside a standard one: terms are distinguishable by vocabulary'
);

-- Terms belong to one vocabulary

SELECT lives_ok(
    $$
        INSERT INTO 統制語 (id, vocabulary_id, role, label, external_id)
        VALUES (705, 603, '著作の形式', '百合', 'MG009')
    $$,
    'Same label in two vocabularies: the platform''s 百合 is accepted'
);
SELECT is(
    (SELECT count(DISTINCT id)::integer FROM 統制語 WHERE label = '百合'),
    2,
    'Same label in two vocabularies: two distinct 百合 terms exist'
);

SELECT throws_ok(
    $$ INSERT INTO 統制語 (vocabulary_id, role, label) VALUES (601, '著作の形式', '百合') $$,
    '23505',
    NULL,
    'Duplicate label in one vocabulary rejected'
);

SELECT throws_ok(
    $$ INSERT INTO 統制語 (vocabulary_id, role, label) VALUES (600, '著作の形式', '百合') $$,
    '23503',
    NULL,
    'A term whose role differs from its vocabulary''s role is rejected'
);

SELECT throws_ok(
    $$ INSERT INTO 統制語 (vocabulary_id, role, label, counts_as_content) VALUES (601, '著作の形式', 'BL', true) $$,
    '23514',
    NULL,
    'counts_as_content is rejected outside a contents_type vocabulary'
);

SELECT results_eq(
    $$
        SELECT v.authority_level::text, v.maintainer, u.counts_as_content
        FROM 統制語 AS u
        INNER JOIN vocabulary AS v ON u.vocabulary_id = v.id
        WHERE v.role = 'contents_type' AND u.label = 'unclassified'
    $$,
    $$ VALUES ('personal', 'owner', true) $$,
    'The migration seeds contents type unclassified, counting as content'
);

-- シリーズ defaults
INSERT INTO シリーズ_統制語 (シリーズ_id, 統制語_id) VALUES
(200, 702),
(200, 700),
(201, 703),
(202, 700),
(203, 702),
(204, 701);

INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES
(800, 'KR 既定のみ', 'KR 既定のみ'),
(801, 'KR 百合', 'KR 百合'),
(802, 'KR ストーリー漫画', 'KR ストーリー漫画'),
(803, 'FEEL 青年扱い', 'FEEL 青年扱い'),
(804, '電撃 二つのシリーズ', '電撃 二つのシリーズ'),
(805, '取込と所有者', '取込と所有者'),
(806, '一迅社 シリーズなし 百合', '一迅社 シリーズなし 百合'),
(807, '百合姫 百合', '百合姫 百合'),
(808, 'KADOKAWA 百合', 'KADOKAWA 百合'),
(809, '一迅社 百合でない', '一迅社 百合でない'),
(810, 'KR 巻ごと', 'KR 巻ごと'),
(811, '取込の包含と所有者の除外', '取込の包含と所有者の除外');

SELECT pg_temp.book(800, '1', 102, 200);
SELECT pg_temp.book(801, '1', 102, 200);
SELECT pg_temp.book(802, '1', 102, 200);
SELECT pg_temp.book(803, '1', 103, 204);
SELECT pg_temp.book(804, '1', 100, 202);
SELECT pg_temp.book(804, '4', 100, 203);
SELECT pg_temp.book(805, '1', 101);
SELECT pg_temp.book(810, '1', 102, 200);
SELECT pg_temp.book(810, '2', 102, 200);
SELECT pg_temp.book(811, '1', 101);

-- Assignments carry provenance

SELECT throws_ok(
    format(
        $$ INSERT INTO 付与 (統制語_id, 著作_id, 巻_id, source) VALUES (703, 805, %s, 'owner') $$,
        pg_temp.vol(805, '1')
    ),
    '23514',
    NULL,
    'Assignment to both a work and a volume rejected'
);
SELECT throws_ok(
    $$ INSERT INTO 付与 (統制語_id, source) VALUES (703, 'owner') $$,
    '23514',
    NULL,
    'An assignment with neither a work nor a volume is rejected'
);

SELECT throws_ok(
    $$ INSERT INTO 付与 (統制語_id, 著作_id, source, 出典) VALUES (703, 805, 'import', 'MangaUpdates') $$,
    '23514',
    NULL,
    'Import without retrieval date rejected'
);
SELECT throws_ok(
    $$ INSERT INTO 付与 (統制語_id, 著作_id, source, retrieved_on) VALUES (703, 805, 'import', '2026-12-05') $$,
    '23514',
    NULL,
    'An import without a source name is rejected'
);

SELECT lives_ok(
    $$
        INSERT INTO 付与 (統制語_id, 著作_id, source, 出典, retrieved_on, excluded) VALUES
        (703, 805, 'owner', NULL, NULL, false),
        (703, 805, 'import', 'MangaUpdates', '2026-12-05', true)
    $$,
    'Owner and import assign the same term: both accepted'
);
SELECT results_eq(
    $$
        SELECT source::text, 出典, excluded FROM 付与
        WHERE 統制語_id = 703 AND 著作_id = 805
        ORDER BY source
    $$,
    $$ VALUES ('import', 'MangaUpdates', true), ('owner', NULL::text, false) $$,
    'Owner and import assign the same term: each reports its own source'
);
SELECT throws_ok(
    $$ INSERT INTO 付与 (統制語_id, 著作_id, source, excluded) VALUES (703, 805, 'owner', true) $$,
    '23505',
    NULL,
    'One source cannot assign the same term to the same target twice'
);

-- シリーズ defaults, any role

SELECT is(
    pg_temp.work_terms(800),
    '{4コマ|著作の形式|inherited|200,青年|対象利用者|inherited|200}'::text [],
    'Label defaults in two roles: 4コマ and 青年, both inherited from まんがタイムKRコミックス'
);

INSERT INTO 付与 (統制語_id, 著作_id, source) VALUES (703, 801, 'owner');
SELECT is(
    pg_temp.work_terms(801),
    '{4コマ|著作の形式|inherited|200,百合|著作の形式|direct|-,青年|対象利用者|inherited|200}'::text [],
    'Direct terms add to inherited ones: 百合 is reported as direct'
);

INSERT INTO 付与 (統制語_id, 著作_id, source, excluded) VALUES (702, 802, 'owner', true);
SELECT is(
    pg_temp.work_terms(802),
    '{青年|対象利用者|inherited|200}'::text [],
    'Excluding an inherited term: only 青年 remains'
);

INSERT INTO 付与 (統制語_id, 巻_id, source, excluded) VALUES (702, pg_temp.vol(810, '2'), 'owner', true);
SELECT is(
    pg_temp.vol_labels(pg_temp.vol(810, '2')),
    '{青年}'::text [],
    'Volume-level exclusion: the excluding 巻 omits 4コマ'
);
SELECT is(
    pg_temp.vol_labels(pg_temp.vol(810, '1')),
    '{4コマ,青年}'::text [],
    'Volume-level exclusion: the 著作''s other 巻 keeps 4コマ'
);
SELECT is(
    pg_temp.work_terms(810),
    '{4コマ|著作の形式|inherited|200,青年|対象利用者|inherited|200}'::text [],
    'Volume-level exclusion: the 著作 itself keeps 4コマ'
);
INSERT INTO 付与 (統制語_id, 巻_id, source) VALUES (703, pg_temp.vol(810, '1'), 'owner');
SELECT is(
    pg_temp.vol_labels(pg_temp.vol(810, '1')),
    '{4コマ,百合,青年}'::text [],
    'A 巻''s direct inclusion adds to its 著作''s effective terms'
);

-- 805: import excludes 百合, owner includes it (inserted above).
SELECT is(
    pg_temp.work_terms(805),
    '{百合|著作の形式|direct|-}'::text [],
    'Owner overrides an import: 百合 is among the 著作''s effective terms'
);
INSERT INTO 付与 (統制語_id, 著作_id, source, 出典, retrieved_on, excluded) VALUES
(703, 811, 'import', 'MangaUpdates', '2026-12-05', false),
(703, 811, 'owner', NULL, NULL, true);
SELECT is(
    pg_temp.work_terms(811),
    '{}'::text [],
    'Owner overrides an import: an owner exclusion beats an imported inclusion'
);
INSERT INTO 付与 (統制語_id, 著作_id, source, 出典, retrieved_on) VALUES
(700, 811, 'import', 'MangaUpdates', '2026-12-05');
SELECT is(
    pg_temp.work_terms(811),
    '{青年|対象利用者|direct|-}'::text [],
    'An import with no owner row for its term still applies'
);

INSERT INTO 付与 (統制語_id, 著作_id, source, excluded) VALUES
(700, 803, 'owner', false),
(701, 803, 'owner', true);
SELECT results_eq(
    $$
        SELECT u.label FROM 著作_effective_統制語 AS e
        INNER JOIN 統制語 AS u ON e.統制語_id = u.id
        WHERE e.著作_id = 803 AND e.role = '対象利用者'
    $$,
    $$ VALUES ('青年') $$,
    'Overriding a label''s audience: effective 対象利用者 is 青年 only'
);

-- Review Focus 2: 体現形 under two シリーズ get both labels' defaults.
SELECT is(
    pg_temp.work_terms(804),
    '{4コマ|著作の形式|inherited|203,青年|対象利用者|inherited|202}'::text [],
    'A 著作 whose 体現形 span 電撃コミックス and 電撃コミックスNEXT has both defaults'
);
INSERT INTO 付与 (統制語_id, 著作_id, source, excluded) VALUES (702, 804, 'owner', true);
SELECT is(
    pg_temp.work_terms(804),
    '{青年|対象利用者|inherited|202}'::text [],
    'A 著作 across two シリーズ excluding 4コマ keeps 青年'
);

-- Filter purchase list by classification, publisher and label
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(900, pg_temp.book(806, '1', 101), 'want'),
(901, pg_temp.book(807, '1', 101, 201), 'queued'),
(902, pg_temp.book(807, '2', 101, 201), 'shelved'),
(903, pg_temp.book(808, '1', 100, 202), 'want'),
(904, pg_temp.book(809, '1', 101), 'want');
INSERT INTO 付与 (統制語_id, 著作_id, source) VALUES
(703, 806, 'owner'),
(703, 807, 'owner'),
(703, 808, 'owner');

SELECT results_eq(
    $$
        SELECT 個別資料_id FROM purchase_list_terms
        WHERE 統制語_id = 703 AND 出版社_id = 101
        ORDER BY 個別資料_id
    $$,
    $$ VALUES (900), (901) $$,
    'Yuri, one publisher: only wanted 一迅社 百合 copies, with and without a シリーズ, once each'
);
SELECT results_eq(
    $$
        SELECT 個別資料_id FROM purchase_list_terms
        WHERE 統制語_id = 703 AND 出版社_id = 101 AND シリーズ_id = 201
    $$,
    $$ VALUES (901) $$,
    'The filter chain narrows by シリーズ last'
);

-- Serialization status

SELECT throws_ok(
    $$ INSERT INTO 著作 (title, serialization_status) VALUES ('不正', '連載終了') $$,
    '22P02',
    NULL,
    'Invalid status rejected'
);
SELECT is(
    (SELECT serialization_status::text FROM 著作 WHERE id = 800),
    'ongoing',
    'A 著作''s serialization_status defaults to ongoing'
);

-- Review Focus 5: deletes are refused while referenced.
SELECT throws_ok(
    $$ DELETE FROM 統制語 WHERE id = 703 $$,
    '23503',
    NULL,
    'Deleting a 統制語 that has a 付与 is rejected'
);
SELECT throws_ok(
    $$ DELETE FROM 統制語 WHERE id = 701 $$,
    '23503',
    NULL,
    'Deleting a 統制語 that is a シリーズ default is rejected'
);

-- Audit columns
SELECT is_empty(
    $$
        SELECT t.relname::text FROM pg_class AS t
        WHERE
            t.relname IN ('vocabulary', '統制語', '付与', 'シリーズ_統制語')
            AND t.relnamespace = 'public'::regnamespace
            AND NOT EXISTS (
                SELECT 1 FROM pg_trigger AS g
                INNER JOIN pg_proc AS p ON g.tgfoid = p.oid
                WHERE g.tgrelid = t.oid AND p.proname = 'update_modified_at'
            )
    $$,
    'Every classification table has an update_modified_at trigger'
);
SELECT is_empty(
    $$
        SELECT t.relname::text || '.' || c.conname FROM pg_constraint AS c
        INNER JOIN pg_class AS t ON c.conrelid = t.oid
        WHERE
            c.contype = 'f'
            AND t.relnamespace = 'public'::regnamespace
            AND t.relname IN ('vocabulary', '統制語', '付与', 'シリーズ_統制語')
            AND NOT EXISTS (
                SELECT 1 FROM pg_index AS i
                WHERE
                    i.indrelid = c.conrelid
                    AND (i.indkey::int2 [])[0:cardinality(c.conkey) - 1] = c.conkey
            )
    $$,
    'Every classification foreign key is indexed'
);

SELECT * FROM finish(true);
ROLLBACK;
