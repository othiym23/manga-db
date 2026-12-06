BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(64);

-- Test helpers (temporary, rolled back with the file). fx keeps 体現形 ids by
-- label; book() makes the 表現形, run and 巻 if needed, plus one 体現形.
CREATE TEMPORARY TABLE fx (
    label text PRIMARY KEY,
    id integer NOT NULL
);

CREATE FUNCTION pg_temp.fx(lbl text)
RETURNS integer
LANGUAGE sql
STABLE
AS $$ SELECT id FROM fx WHERE label = lbl $$;

CREATE FUNCTION pg_temp.book(
    lbl text, work integer, lang language, ed edition_type, vol text, edition text DEFAULT '通常版'
)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    e integer;
    v integer;
    t integer;
BEGIN
    SELECT id INTO e FROM 表現形 WHERE 著作_id = work AND language = lang;
    IF e IS NULL THEN
        INSERT INTO 表現形 (著作_id, language, is_original, 典拠形アクセス・ポイント)
        SELECT work, lang, lang = 'ja', w.典拠形アクセス・ポイント || '. ' || lang FROM 著作 AS w WHERE w.id = work
        RETURNING id INTO e;
    END IF;
    INSERT INTO edition_run (表現形_id, edition_type) VALUES (e, ed) ON CONFLICT DO NOTHING;
    SELECT id INTO v FROM 巻 WHERE 表現形_id = e AND edition_type = ed AND 巻次 = vol;
    IF v IS NULL THEN
        INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (e, ed, vol) RETURNING id INTO v;
    END IF;
    INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示) VALUES (v, '冊子', 100, edition) RETURNING id INTO t;
    INSERT INTO fx (label, id) VALUES (lbl, t);
    RETURN t;
END;
$$;

-- The 巻 of a labelled 体現形.
CREATE FUNCTION pg_temp.vol(lbl text)
RETURNS integer
LANGUAGE sql
STABLE
AS $$ SELECT t.巻_id FROM 体現形 AS t WHERE t.id = pg_temp.fx(lbl) $$;

-- One copy of a labelled 体現形, owned unless a status is given.
CREATE FUNCTION pg_temp.own(lbl text, st item_status DEFAULT 'purchased')
RETURNS integer
LANGUAGE sql
AS $$
    INSERT INTO 個別資料 (体現形_id, status) VALUES (pg_temp.fx(lbl), st) RETURNING id
$$;

-- A contents_type term by label.
CREATE FUNCTION pg_temp.term(lbl text)
RETURNS integer
LANGUAGE sql
STABLE
AS $$ SELECT id FROM 統制語 WHERE role = 'contents_type' AND label = lbl $$;

-- duplicate_content() for a labelled 体現形 as 'position:already_owned', in
-- order; NULL (apparatus) shows as 'null'.
CREATE FUNCTION pg_temp.dup(lbl text)
RETURNS text []
LANGUAGE plpgsql
STABLE
AS $$
BEGIN
    RETURN (
        SELECT coalesce(array_agg(e.position || ':' || coalesce(d.already_owned::text, 'null') ORDER BY e.position), '{}')
        FROM duplicate_content(pg_temp.fx(lbl)) AS d
        INNER JOIN 内容細目 AS e ON d.内容細目_id = e.id
    );
END;
$$;

-- Shared fixtures
INSERT INTO 出版社 (id, native_name, english_name) VALUES (100, '一迅社', 'Ichijinsha');

INSERT INTO 統制語 (vocabulary_id, role, label, counts_as_content)
SELECT v.id, v.role, x.label, x.counts
FROM vocabulary AS v
CROSS JOIN (VALUES ('描き下ろし', true), ('目次', false), ('あとがき', false)) AS x (label, counts)
WHERE v.role = 'contents_type' AND v.maintainer = 'owner' AND v.name = 'contents_type';

INSERT INTO vocabulary (id, name, maintainer, authority_level, role) VALUES
(3990, 'Audience', 'owner', 'personal', '対象利用者');
INSERT INTO 統制語 (id, vocabulary_id, role, label) VALUES (3991, 3990, '対象利用者', '女性');

INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES
(3001, '連載A', '連載A'),
(3002, '連載B', '連載B'),
(3100, '百合アンソロジー', '百合アンソロジー'),
(3200, '読切', '読切'),
(3201, '短編集', '短編集'),
(3210, '未所持の読切', '未所持の読切'),
(3300, '目次違い', '目次違い'),
(3400, 'Omnibus series', 'Omnibus series'),
(3450, '連番', '連番'),
(3500, '新装版違い', '新装版違い'),
(3600, '完全版違い', '完全版違い'),
(3700, '日英', '日英'),
(3800, '完全版スキャン', '完全版スキャン'),
(3900, '内容不明', '内容不明'),
(3950, '内容不明と完全版', '内容不明と完全版'),
(4000, '特典付き', '特典付き'),
(4100, '翻訳版のおまけ', '翻訳版のおまけ');

INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント)
SELECT 3100 + n, 'アンソロジー寄稿' || n, 'アンソロジー寄稿' || n FROM generate_series(1, 12) AS n;

SELECT pg_temp.book('a1', 3001, 'ja', 'tankoubon', '1');
SELECT pg_temp.book('a2', 3001, 'ja', 'tankoubon', '2');

-- Ordered contents list per volume

SELECT throws_ok(
    $$
        INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter, contents_type_統制語_id, title)
        VALUES (pg_temp.vol('a1'), 1, 1, 9, pg_temp.term('描き下ろし'), 'おまけ')
    $$,
    '23514',
    'new row for relation "内容細目" violates check constraint "内容細目_kind_check"',
    'Entry of more than one kind rejected: a chapter range that is also an extra'
);

SELECT throws_ok(
    $$ INSERT INTO 内容細目 (巻_id, position) VALUES (pg_temp.vol('a1'), 1) $$,
    '23514',
    'new row for relation "内容細目" violates check constraint "内容細目_kind_check"',
    'Entry of more than one kind rejected: an entry of no kind'
);

SELECT throws_ok(
    $$ INSERT INTO 内容細目 (巻_id, position, first_chapter) VALUES (pg_temp.vol('a1'), 1, 1) $$,
    '23514',
    'new row for relation "内容細目" violates check constraint "内容細目_kind_check"',
    'Entry of more than one kind rejected: half a chapter range is no kind'
);

SELECT throws_ok(
    $$
        INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter)
        VALUES (pg_temp.vol('a1'), 1, 1, 9.5)
    $$,
    '23514',
    NULL,
    'Decimal range endpoint rejected: 1–9.5'
);

SELECT throws_ok(
    $$
        INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter)
        VALUES (pg_temp.vol('a1'), 1, 1, 9.5::float8)
    $$,
    '23514',
    NULL,
    'Decimal range endpoint rejected: 9.5 passed as float8 is not rounded'
);

SELECT throws_ok(
    $$
        INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter)
        VALUES (pg_temp.vol('a1'), 1, 9, 1)
    $$,
    '23514',
    'new row for relation "内容細目" violates check constraint "内容細目_kind_check"',
    'Inverted range rejected: 9–1'
);

INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter, contents_type_統制語_id, title) VALUES
(pg_temp.vol('a1'), 1, 1, 9, NULL, NULL),
(pg_temp.vol('a1'), 2, NULL, NULL, pg_temp.term('unclassified'), '9.5');

SELECT results_eq(
    $$
        SELECT e.position, e.著作_id, e.chapter_range::text, u.label, e.title
        FROM 内容細目 AS e
        LEFT JOIN 統制語 AS u ON e.contents_type_統制語_id = u.id
        WHERE e.巻_id = pg_temp.vol('a1')
        ORDER BY e.position
    $$,
    $$ VALUES (1, 3001, '[1,10)', NULL::text, NULL::text), (2, 3001, NULL, 'unclassified', '9.5') $$,
    'Decimal chapter as a named extra: range 1–9 and extra 9.5, both of the 巻''s own 著作'
);

INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter, notes)
VALUES (pg_temp.vol('a2'), 1, 5, 5, 'Web serial parts 5.1, 5.2 and 5.3');

SELECT ok(
    (SELECT e.chapter_range @> 5 FROM 内容細目 AS e WHERE e.巻_id = pg_temp.vol('a2')),
    'Chapter published in parts: the range includes chapter 5'
);
SELECT is(
    (SELECT count(*)::integer FROM 内容細目 AS e WHERE e.巻_id = pg_temp.vol('a2')),
    1,
    'Chapter published in parts: no extra is recorded for the parts'
);

SELECT lives_ok(
    $$
        INSERT INTO 内容細目 (巻_id, position, 著作_id, contents_type_統制語_id, title)
        VALUES (pg_temp.vol('a2'), 2, 3002, pg_temp.term('描き下ろし'), '連載B 番外編')
    $$,
    'An extra may belong to another 著作 (a 番外編 of another series)'
);
SELECT is(
    (SELECT e.著作_id FROM 内容細目 AS e WHERE e.巻_id = pg_temp.vol('a2') AND e.position = 2),
    3002,
    'An extra''s given 著作 is kept, not replaced by the 巻''s'
);

SELECT throws_ok(
    $$
        INSERT INTO 内容細目 (巻_id, position, contents_type_統制語_id)
        VALUES (pg_temp.vol('a2'), 3, pg_temp.term('描き下ろし'))
    $$,
    '23514',
    'contents entry: an extra whose type counts as content needs a title',
    'A unique-content extra without a title is rejected'
);

SELECT throws_ok(
    $$
        UPDATE 内容細目 SET title = NULL
        WHERE 巻_id = pg_temp.vol('a2') AND position = 2
    $$,
    '23514',
    'contents entry: an extra whose type counts as content needs a title',
    'A unique-content extra cannot lose its title by update'
);

SELECT lives_ok(
    $$
        INSERT INTO 内容細目 (巻_id, position, contents_type_統制語_id)
        VALUES (pg_temp.vol('a2'), 3, pg_temp.term('目次'))
    $$,
    'An apparatus extra may omit its title'
);

SELECT throws_ok(
    $$ UPDATE 統制語 SET counts_as_content = true WHERE id = pg_temp.term('目次') $$,
    '23514',
    NULL,
    'A contents type with untitled extras cannot be switched to unique content'
);

SELECT throws_ok(
    $$
        INSERT INTO 内容細目 (巻_id, position, contents_type_統制語_id, title)
        VALUES (pg_temp.vol('a2'), 4, 3991, '女性')
    $$,
    '23503',
    NULL,
    'An extra whose term is not a contents type is rejected'
);

SELECT throws_ok(
    $$
        INSERT INTO 内容細目 (巻_id, position, contents_type_統制語_id, title)
        VALUES (pg_temp.vol('a2'), 4, pg_temp.term('描き下ろし'), ' ')
    $$,
    '23514',
    NULL,
    'A blank title is rejected'
);

SELECT throws_ok(
    $$
        INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter)
        VALUES (pg_temp.vol('a2'), 1, 6, 6)
    $$,
    '23505',
    NULL,
    'Position is unique within a 巻'
);

SELECT lives_ok(
    $$
        SET CONSTRAINTS 内容細目_巻_id_position_key DEFERRED;
        UPDATE 内容細目 SET position = 2 WHERE 巻_id = pg_temp.vol('a2') AND position = 1;
        UPDATE 内容細目 SET position = 1 WHERE 巻_id = pg_temp.vol('a2') AND title = '連載B 番外編';
        SET CONSTRAINTS 内容細目_巻_id_position_key IMMEDIATE;
    $$,
    'Entries can be reordered in one transaction with the position constraint deferred'
);

-- Anthology contents

SELECT pg_temp.book('anth', 3100, 'ja', 'anthology', '1');

SELECT lives_ok(
    $$
        INSERT INTO 内容細目 (巻_id, position, 著作_id)
        SELECT pg_temp.vol('anth'), n, 3100 + n FROM generate_series(1, 12) AS n
    $$,
    'Anthology contents: twelve whole-work entries are accepted'
);

SELECT results_eq(
    $$
        SELECT w.id, e.巻_id
        FROM 著作 AS w
        INNER JOIN 内容細目 AS e ON w.id = e.著作_id
        WHERE w.id BETWEEN 3101 AND 3112
        ORDER BY w.id
    $$,
    $$ SELECT 3100 + n, pg_temp.vol('anth') FROM generate_series(1, 12) AS n $$,
    'Anthology contents: each contribution 著作 finds the anthology 巻 containing it'
);

-- One-shot reprinted as a bonus

SELECT pg_temp.book('tanpen', 3201, 'ja', 'tankoubon', '1');
SELECT pg_temp.book('a3', 3001, 'ja', 'tankoubon', '3');

INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter, 著作_id) VALUES
(pg_temp.vol('tanpen'), 1, NULL, NULL, 3200),
(pg_temp.vol('a3'), 1, 10, 15, NULL),
(pg_temp.vol('a3'), 2, NULL, NULL, 3200);

SELECT results_eq(
    $$
        SELECT e.巻_id, e.著作_id FROM 内容細目 AS e
        WHERE e.巻_id IN (pg_temp.vol('tanpen'), pg_temp.vol('a3')) AND e.first_chapter IS NULL
        ORDER BY e.巻_id
    $$,
    $$ VALUES (pg_temp.vol('tanpen'), 3200), (pg_temp.vol('a3'), 3200) $$,
    'One-shot reprinted as a bonus: the 短編集 and the series 巻 reference the same 著作'
);

-- One-shot owned through a collection

SELECT pg_temp.own('tanpen');

SELECT is(
    pg_temp.dup('a3'),
    ARRAY['1:false', '2:true'],
    'One-shot owned through a collection: the scanned series 巻 reports the one-shot as already owned'
);
SELECT results_eq(
    $$
        SELECT c.owned_whole_works, c.owned_chapters::text, c.owned_extras
        FROM content_coverage AS c WHERE c.著作_id = 3200 AND c.language = 'ja'
    $$,
    $$ VALUES (ARRAY[3200], '{}', '{}'::text []) $$,
    'One-shot owned through a collection: the one-shot''s own coverage row shows it owned'
);
SELECT is(
    (SELECT g.missing_whole_works FROM content_gaps AS g WHERE g.著作_id = 3200 AND g.language = 'ja'),
    '{}'::integer [],
    'A whole work owned through a collection is not a gap'
);

INSERT INTO 内容細目 (巻_id, position, 著作_id) VALUES (pg_temp.vol('a3'), 3, 3210);
SELECT results_eq(
    $$
        SELECT g.missing_whole_works, (SELECT count(*)::integer FROM content_coverage AS c WHERE c.著作_id = 3210)
        FROM content_gaps AS g WHERE g.著作_id = 3210 AND g.language = 'ja'
    $$,
    $$ VALUES (ARRAY[3210], 0) $$,
    'A one-shot contained only in an unowned 巻 is a gap for that one-shot'
);

-- Apparatus does not count toward completeness

SELECT pg_temp.book('mokuji', 3300, 'ja', 'tankoubon', '1');
SELECT pg_temp.book('nomokuji', 3300, 'ja', 'shinsoban', '1');

INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter, contents_type_統制語_id, title) VALUES
(pg_temp.vol('mokuji'), 1, NULL, NULL, pg_temp.term('目次'), '目次'),
(pg_temp.vol('mokuji'), 2, 1, 5, NULL, NULL),
(pg_temp.vol('nomokuji'), 1, 1, 5, NULL, NULL);

CREATE TEMPORARY TABLE coverage_with_mokuji AS
SELECT c.著作_id, c.language, c.owned_chapters, c.owned_whole_works, c.owned_extras
FROM content_coverage AS c
WHERE c.著作_id = 3300;

SELECT is(
    (SELECT count(*)::integer FROM coverage_with_mokuji),
    0,
    'Apparatus does not count toward completeness: nothing is covered before either edition is owned'
);

SELECT pg_temp.own('mokuji');
DELETE FROM coverage_with_mokuji;
INSERT INTO coverage_with_mokuji
SELECT c.著作_id, c.language, c.owned_chapters, c.owned_whole_works, c.owned_extras
FROM content_coverage AS c
WHERE c.著作_id = 3300;

UPDATE 個別資料 SET status = 'want' WHERE 体現形_id = pg_temp.fx('mokuji');
SELECT pg_temp.own('nomokuji');

SELECT results_eq(
    $$
        SELECT c.著作_id, c.language, c.owned_chapters, c.owned_whole_works, c.owned_extras
        FROM content_coverage AS c WHERE c.著作_id = 3300
    $$,
    $$ SELECT * FROM coverage_with_mokuji $$,
    'Apparatus does not count toward completeness: owning either edition gives the same coverage'
);
SELECT results_eq(
    $$ SELECT g.missing_chapters::text, g.missing_extras FROM content_gaps AS g WHERE g.著作_id = 3300 $$,
    $$ VALUES ('{}', '{}'::text []) $$,
    'Apparatus does not count toward completeness: the 目次 is not a gap'
);

-- Omnibus covers singles

SELECT pg_temp.book('omni', 3400, 'en', 'omnibus', '1');
SELECT pg_temp.book('en1', 3400, 'en', 'tankoubon', '1');
SELECT pg_temp.book('en2', 3400, 'en', 'tankoubon', '2');
SELECT pg_temp.book('en3', 3400, 'en', 'tankoubon', '3');

INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter) VALUES
(pg_temp.vol('omni'), 1, 1, 27),
(pg_temp.vol('en1'), 1, 1, 9),
(pg_temp.vol('en2'), 1, 10, 18),
(pg_temp.vol('en3'), 1, 19, 27);

SELECT pg_temp.own('omni');

SELECT is(
    (SELECT c.owned_chapters FROM content_coverage AS c WHERE c.著作_id = 3400 AND c.language = 'en'),
    '{[1,28)}'::int4multirange,
    'Omnibus covers singles: English coverage includes chapters 1–27'
);
SELECT is(
    (SELECT isempty(g.missing_chapters) FROM content_gaps AS g WHERE g.著作_id = 3400 AND g.language = 'en'),
    true,
    'Omnibus covers singles: the singles show no gap'
);
SELECT is(
    pg_temp.dup('en2'),
    ARRAY['1:true'],
    'Omnibus covers singles: scanning single 2 reports its chapters as already owned'
);

-- Ranges 1–9 and 10–18 merge

SELECT pg_temp.book('r1', 3450, 'ja', 'tankoubon', '1');
SELECT pg_temp.book('r2', 3450, 'ja', 'tankoubon', '2');
INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter) VALUES
(pg_temp.vol('r1'), 1, 1, 9),
(pg_temp.vol('r2'), 1, 10, 18);
SELECT pg_temp.own('r1');
SELECT pg_temp.own('r2');

SELECT is(
    (SELECT c.owned_chapters FROM content_coverage AS c WHERE c.著作_id = 3450 AND c.language = 'ja'),
    '{[1,19)}'::int4multirange,
    'Ranges 1–9 and 10–18 merge to 1–18'
);
SELECT is(
    (SELECT g.missing_chapters FROM content_gaps AS g WHERE g.著作_id = 3450 AND g.language = 'ja'),
    '{}'::int4multirange,
    'Ranges 1–9 and 10–18 leave no gap between them'
);

-- Edition-only extra is a gap

SELECT pg_temp.book('reg2', 3500, 'ja', 'tankoubon', '2');
SELECT pg_temp.book('shin2', 3500, 'ja', 'shinsoban', '2');
INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter, contents_type_統制語_id, title) VALUES
(pg_temp.vol('reg2'), 1, 6, 10, NULL, NULL),
(pg_temp.vol('reg2'), 2, NULL, NULL, pg_temp.term('描き下ろし'), 'おまけ漫画'),
(pg_temp.vol('shin2'), 1, 6, 10, NULL, NULL);
SELECT pg_temp.own('shin2');

SELECT results_eq(
    $$ SELECT g.missing_chapters::text, g.missing_extras FROM content_gaps AS g WHERE g.著作_id = 3500 $$,
    $$ VALUES ('{}', ARRAY['おまけ漫画']) $$,
    'Edition-only extra is a gap: the regular edition''s 描き下ろし is missing'
);

-- Edition-only decimal chapter is a gap

SELECT pg_temp.book('s1', 3600, 'ja', 'tankoubon', '1');
SELECT pg_temp.book('k1', 3600, 'ja', 'kanzenban', '1');
SELECT pg_temp.book('ai1', 3600, 'ja', 'aizouban', '1');
INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter, contents_type_統制語_id, title) VALUES
(pg_temp.vol('s1'), 1, 1, 9, NULL, NULL),
(pg_temp.vol('k1'), 1, 1, 9, NULL, NULL),
(pg_temp.vol('k1'), 2, NULL, NULL, pg_temp.term('unclassified'), '9.5'),
(pg_temp.vol('ai1'), 1, 1, 9, NULL, NULL),
(pg_temp.vol('ai1'), 2, NULL, NULL, pg_temp.term('unclassified'), '9.5');
SELECT pg_temp.own('s1');

SELECT results_eq(
    $$ SELECT g.missing_chapters::text, g.missing_extras FROM content_gaps AS g WHERE g.著作_id = 3600 $$,
    $$ VALUES ('{}', ARRAY['9.5']) $$,
    'Edition-only decimal chapter is a gap: extra 9.5 is missing and chapters 1–9 are not'
);

SELECT pg_temp.own('k1');

SELECT results_eq(
    $$
        SELECT c.owned_extras, g.missing_extras
        FROM content_coverage AS c
        INNER JOIN content_gaps AS g ON c.著作_id = g.著作_id AND c.language = g.language
        WHERE c.著作_id = 3600
    $$,
    $$ VALUES (ARRAY['9.5'], '{}'::text []) $$,
    'Two extras with the same 著作 and title in different editions count once'
);

-- Languages are separate

SELECT pg_temp.book('ja1', 3700, 'ja', 'tankoubon', '1');
SELECT pg_temp.book('en51', 3700, 'en', 'tankoubon', '6');
INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter) VALUES
(pg_temp.vol('ja1'), 1, 1, 50),
(pg_temp.vol('en51'), 1, 51, 100);
SELECT pg_temp.own('ja1');
SELECT pg_temp.own('en51');

SELECT results_eq(
    $$
        SELECT g.language::text, g.missing_chapters FROM content_gaps AS g
        WHERE g.著作_id = 3700 ORDER BY g.language::text
    $$,
    $$ VALUES ('en', '{[1,51)}'::int4multirange), ('ja', '{[51,101)}'::int4multirange) $$,
    'Languages are separate: neither the Japanese nor the English coverage is complete'
);
SELECT results_eq(
    $$
        SELECT c.language::text, c.owned_chapters FROM content_coverage AS c
        WHERE c.著作_id = 3700 ORDER BY c.language::text
    $$,
    $$ VALUES ('en', '{[51,101)}'::int4multirange), ('ja', '{[1,51)}'::int4multirange) $$,
    'Languages are separate: coverage is kept per language'
);

-- Extras compared within their language

SELECT pg_temp.book('xja1', 4100, 'ja', 'tankoubon', '1');
SELECT pg_temp.book('xen1', 4100, 'en', 'tankoubon', '1');
INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter, contents_type_統制語_id, title) VALUES
(pg_temp.vol('xja1'), 1, 1, 5, NULL, NULL),
(pg_temp.vol('xja1'), 2, NULL, NULL, pg_temp.term('描き下ろし'), 'おまけ漫画'),
(pg_temp.vol('xen1'), 1, 1, 5, NULL, NULL),
(pg_temp.vol('xen1'), 2, NULL, NULL, pg_temp.term('描き下ろし'), 'Bonus comic');
SELECT pg_temp.own('xen1');

SELECT results_eq(
    $$
        SELECT g.language::text, g.missing_extras FROM content_gaps AS g
        WHERE g.著作_id = 4100 ORDER BY g.language::text
    $$,
    $$ VALUES ('en', '{}'::text []), ('ja', ARRAY['おまけ漫画']) $$,
    'Extras compared within their language: おまけ漫画 is a gap for ja only, and nothing is a gap for en'
);

-- Scanning a 完全版

SELECT pg_temp.book('reg5', 3800, 'ja', 'tankoubon', '5');
SELECT pg_temp.book('kan3', 3800, 'ja', 'kanzenban', '3');
INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter, contents_type_統制語_id) VALUES
(pg_temp.vol('reg5'), 1, 37, 45, NULL),
(pg_temp.vol('kan3'), 1, 37, 45, NULL),
(pg_temp.vol('kan3'), 2, NULL, NULL, pg_temp.term('あとがき'));
SELECT pg_temp.own('reg5');

SELECT is(
    pg_temp.dup('kan3'),
    ARRAY['1:true', '2:null'],
    'Scanning a 完全版: chapters 37–45 are already owned, and there is no new content'
);
SELECT is(
    pg_temp.dup('reg5'),
    ARRAY['1:false'],
    'duplicate_content ignores copies of the scanned 体現形 itself'
);
SELECT is(
    (
        SELECT d.already_owned FROM duplicate_content(pg_temp.fx('kan3')) AS d
        INNER JOIN 内容細目 AS e ON d.内容細目_id = e.id
        WHERE e.position = 2
    ),
    NULL,
    'duplicate_content reports apparatus as NULL: it is never content'
);

UPDATE 個別資料 SET status = 'want' WHERE 体現形_id = pg_temp.fx('reg5');
SELECT is(
    pg_temp.dup('kan3'),
    ARRAY['1:false', '2:null'],
    'duplicate_content ignores want-list copies: chapters 37–45 are new content'
);

-- An owned copy of the scanned 体現形 does not mask its own new content.
SELECT pg_temp.book('kan4', 3800, 'ja', 'kanzenban', '4');
INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter, contents_type_統制語_id, title) VALUES
(pg_temp.vol('kan4'), 1, 46, 54, NULL, NULL),
(pg_temp.vol('kan4'), 2, NULL, NULL, pg_temp.term('描き下ろし'), '完全版4 描き下ろし');
SELECT pg_temp.own('kan4');

SELECT is(
    pg_temp.dup('kan4'),
    ARRAY['1:false', '2:false'],
    'Owning a copy of the scanned 体現形 does not make its own content already owned'
);

-- A second 体現形 of the same 巻 (a 特装版 beside the 通常版) is another owned copy.
SELECT pg_temp.book('kan4b', 3800, 'ja', 'kanzenban', '4', '特装版');
SELECT is(
    pg_temp.dup('kan4b'),
    ARRAY['1:true', '2:true'],
    'Content owned through another 体現形 of the same 巻 is already owned'
);
SELECT is(
    pg_temp.dup('kan4'),
    ARRAY['1:false', '2:false'],
    'An unowned second 体現形 does not cover the scanned one'
);

-- Volume with no contents

SELECT pg_temp.book('unknown1', 3900, 'ja', 'tankoubon', '1');
SELECT pg_temp.book('unknown2', 3900, 'ja', 'tankoubon', '2');
SELECT pg_temp.own('unknown1');
SELECT pg_temp.own('unknown2', 'want');

SELECT results_eq(
    $$
        SELECT u.巻_id, u.著作_id, u.language::text, u.edition_type::text
        FROM contents_unknown AS u WHERE u.著作_id = 3900
    $$,
    $$ VALUES (pg_temp.vol('unknown1'), 3900, 'ja', 'tankoubon') $$,
    'Volume with no contents: the owned 巻 is listed as contents-unknown'
);
SELECT is(
    (
        SELECT r.所持::integer FROM run_所持 AS r
        INNER JOIN 表現形 AS h ON r.表現形_id = h.id
        WHERE h.著作_id = 3900 AND r.edition_type = 'tankoubon'
    ),
    1,
    'Volume with no contents: it contributes to 所持'
);
SELECT results_eq(
    $$
        SELECT g.missing_chapters::text, g.missing_whole_works, g.missing_extras, g.contents_unknown_巻
        FROM content_gaps AS g WHERE g.著作_id = 3900
    $$,
    $$ VALUES ('{}', '{}'::integer [], '{}'::text [], ARRAY[pg_temp.vol('unknown1')]) $$,
    'Volume with no contents: nothing is reported missing, and the 巻 is flagged contents-unknown'
);

SELECT pg_temp.book('cu1', 3950, 'ja', 'tankoubon', '1');
SELECT pg_temp.book('cuk1', 3950, 'ja', 'kanzenban', '1');
INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter) VALUES (pg_temp.vol('cuk1'), 1, 1, 27);
SELECT pg_temp.own('cu1');
SELECT results_eq(
    $$
        SELECT g.missing_chapters::text, g.contents_unknown_巻
        FROM content_gaps AS g WHERE g.著作_id = 3950 AND g.language = 'ja'
    $$,
    $$ VALUES ('{[1,28)}', ARRAY[pg_temp.vol('cu1')]) $$,
    'Volume with no contents: a gap beside an owned no-entry 巻 lists that 巻 as contents-unknown'
);
SELECT is_empty(
    $$ SELECT 1 FROM contents_unknown AS u WHERE u.巻_id = pg_temp.vol('a1') $$,
    'A 巻 with entries is not contents-unknown'
);

-- Shop bonus wanted separately

SELECT pg_temp.book('main', 4000, 'ja', 'tankoubon', '1');
SELECT pg_temp.book('bonus', 4000, 'ja', 'chapbook', 'アニメイト特典 小冊子 1');
INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter, contents_type_統制語_id, title) VALUES
(pg_temp.vol('main'), 1, 1, 6, NULL, NULL),
(pg_temp.vol('bonus'), 1, NULL, NULL, pg_temp.term('描き下ろし'), 'アニメイト特典 描き下ろし');
SELECT pg_temp.own('main');

SELECT lives_ok(
    $$ INSERT INTO 付属・付加 (関連先_体現形_id, 記述対象_体現形_id) VALUES (pg_temp.fx('bonus'), pg_temp.fx('main')) $$,
    'Shop bonus wanted separately: the 小冊子 is recorded as 付属・付加 of the 体現形'
);
SELECT lives_ok(
    $$ SELECT pg_temp.own('bonus', 'want') $$,
    'Shop bonus wanted separately: the 付属・付加 bonus carries its own 個別資料 with status want'
);
SELECT results_eq(
    $$ SELECT p.体現形_id, p.status::text FROM purchase_list AS p WHERE p.著作_id = 4000 $$,
    $$ VALUES (pg_temp.fx('bonus'), 'want') $$,
    'Shop bonus wanted separately: only the bonus is on the want list'
);
SELECT results_eq(
    $$
        SELECT r.edition_type::text, r.所持::integer FROM run_所持 AS r
        INNER JOIN 表現形 AS h ON r.表現形_id = h.id
        WHERE h.著作_id = 4000 ORDER BY r.edition_type::text
    $$,
    $$ VALUES ('chapbook', 0), ('tankoubon', 1) $$,
    'Shop bonus wanted separately: the main 体現形''s ownership is unaffected'
);
SELECT is(
    (SELECT g.missing_extras FROM content_gaps AS g WHERE g.著作_id = 4000 AND g.language = 'ja'),
    ARRAY['アニメイト特典 描き下ろし'],
    'A wanted bonus''s unique content is reported as a gap'
);
SELECT throws_ok(
    $$ INSERT INTO 付属・付加 (関連先_体現形_id, 記述対象_体現形_id) VALUES (pg_temp.fx('bonus'), pg_temp.fx('main')) $$,
    '23505',
    NULL,
    'A 付属・付加 pair is recorded once'
);
SELECT throws_ok(
    $$ INSERT INTO 付属・付加 (関連先_体現形_id, 記述対象_体現形_id) VALUES (pg_temp.fx('main'), pg_temp.fx('main')) $$,
    '23514',
    NULL,
    'A 体現形 cannot accompany itself'
);

-- modified_at is maintained on the new tables
UPDATE 内容細目 SET modified_at = '2000-01-01', notes = 'x' WHERE 巻_id = pg_temp.vol('main');
SELECT cmp_ok(
    (SELECT modified_at FROM 内容細目 WHERE 巻_id = pg_temp.vol('main')),
    '>',
    '2000-01-01'::timestamptz,
    '内容細目.modified_at is refreshed on update'
);
UPDATE 付属・付加 SET modified_at = '2000-01-01', notes = 'x' WHERE 関連先_体現形_id = pg_temp.fx('bonus');
SELECT cmp_ok(
    (SELECT modified_at FROM 付属・付加 WHERE 関連先_体現形_id = pg_temp.fx('bonus')),
    '>',
    '2000-01-01'::timestamptz,
    '付属・付加.modified_at is refreshed on update'
);

-- Every new FK has an index whose leading column is the FK column
SELECT is_empty(
    $$
        SELECT c.conname::text
        FROM pg_constraint AS c
        WHERE
            c.contype = 'f'
            AND c.conrelid IN ('内容細目'::regclass, '付属・付加'::regclass)
            AND NOT EXISTS (
                SELECT 1 FROM pg_index AS i
                WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1]
            )
    $$,
    'Every 内容細目 and 付属・付加 foreign key is indexed'
);

-- chapter_range is computed, not stored (ADR-006 §1).
SELECT hasnt_column('内容細目', 'chapter_range', 'chapter_range is not a stored column');
SELECT is(
    chapter_range(jsonb_populate_record(NULL::内容細目, '{"first_chapter": 1, "last_chapter": 9}')),
    '[1,10)'::int4range,
    'chapter_range of chapters 1-9 is [1,10)'
);

SELECT * FROM finish(true);
ROLLBACK;
