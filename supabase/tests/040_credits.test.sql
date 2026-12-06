BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(35);

-- Credits (spec catalog/credits): 関連 links a 個人 to one 著作, 表現形 or
-- 体現形 under an NCR2018 関連指示子 (付録C.2) of that level.

-- Test helper (temporary, rolled back with the file): the 巻 of a 著作 in a
-- language, edition type and 巻次, made with its 表現形, run and one 体現形 if
-- needed.
CREATE FUNCTION pg_temp.vol(work integer, lang language, ed edition_type, num text)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    e integer;
    v integer;
BEGIN
    SELECT id INTO e FROM 表現形 WHERE 著作_id = work AND language = lang;
    IF e IS NULL THEN
        INSERT INTO 表現形 (著作_id, language, is_original, 典拠形アクセス・ポイント)
        SELECT work, lang, lang = 'ja', w.典拠形アクセス・ポイント || '. ' || lang FROM 著作 AS w WHERE w.id = work
        RETURNING id INTO e;
    END IF;
    INSERT INTO edition_run (表現形_id, edition_type) VALUES (e, ed) ON CONFLICT DO NOTHING;
    SELECT id INTO v FROM 巻 WHERE 表現形_id = e AND edition_type = ed AND 巻次 = num;
    IF v IS NULL THEN
        INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (e, ed, num) RETURNING id INTO v;
        INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示) VALUES (v, '冊子', 400, '通常版');
    END IF;
    RETURN v;
END;
$$;

-- The 表現形 of a 著作 in a language.
CREATE FUNCTION pg_temp.expr(work integer, lang language)
RETURNS integer
LANGUAGE sql
STABLE
AS $$ SELECT id FROM 表現形 WHERE 著作_id = work AND language = lang $$;

-- Shared fixtures
INSERT INTO 出版社 (id, native_name, english_name) VALUES (400, '一迅社', 'Ichijinsha');

INSERT INTO 個人 (id, 優先名称, 優先名称の読み, namae_romaji, 典拠形アクセス・ポイント) VALUES
(401, '作家一', 'サッカイチ', 'Sakka Ichi', '作家一'),
(402, '翻訳者', 'ホンヤクシャ', 'Hon''yakusha', '翻訳者'),
(430, '編集者', 'ヘンシュウシャ', 'Henshuusha', '編集者'),
(440, '寄稿者', 'キコウシャ', 'Kikousha', '寄稿者'),
(450, '本名作家', 'ホンミョウサッカ', 'Honmyou Sakka', '本名作家'),
(460, '不明作家', 'フメイサッカ', 'Fumei Sakka', '不明作家');

INSERT INTO 個人 (id, 優先名称, 優先名称の読み, namae_romaji, 典拠形アクセス・ポイント)
SELECT 410 + n, '絵師' || n, 'エシ', 'Eshi ' || n, '絵師' || n FROM generate_series(1, 12) AS n;

INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES
(4001, '一人作品', '一人作品'),
(4002, '他人作品', '他人作品'),
(4100, '百合アンソロジー', '百合アンソロジー'),
(4200, '別のアンソロジー', '別のアンソロジー'),
(4301, '寄稿作', '寄稿作'),
(4302, '別アンソロジーの寄稿', '別アンソロジーの寄稿'),
(4400, 'ペンネーム寄稿', 'ペンネーム寄稿'),
(4401, '本名作品', '本名作品'),
(4500, '役割不明', '役割不明');

INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント)
SELECT 4100 + n, 'アンソロジー寄稿' || n, 'アンソロジー寄稿' || n FROM generate_series(1, 12) AS n;

SELECT pg_temp.vol(4001, 'ja', 'tankoubon', '1');
SELECT pg_temp.vol(4002, 'ja', 'tankoubon', '1');
SELECT pg_temp.vol(4002, 'en', 'tankoubon', '1');
SELECT pg_temp.vol(4100, 'ja', 'anthology', '1');
SELECT pg_temp.vol(4200, 'ja', 'anthology', '1');

-- The anthology 巻: twelve contributions, then 寄稿作 (4301) as the thirteenth.
INSERT INTO 内容細目 (巻_id, position, 著作_id)
SELECT pg_temp.vol(4100, 'ja', 'anthology', '1'), n, 4100 + n FROM generate_series(1, 12) AS n;
INSERT INTO 内容細目 (巻_id, position, 著作_id) VALUES
(pg_temp.vol(4100, 'ja', 'anthology', '1'), 13, 4301),
(pg_temp.vol(4200, 'ja', 'anthology', '1'), 1, 4301),
(pg_temp.vol(4200, 'ja', 'anthology', '1'), 2, 4302),
(pg_temp.vol(4200, 'ja', 'anthology', '1'), 3, 4400);

--
-- Structure and seed
--

SELECT has_table('関連指示子', '関連指示子 exists');
SELECT has_table('関連', '関連 exists');
SELECT col_is_pk('関連指示子', ARRAY['name', 'level'], '関連指示子 is keyed by name and level');
SELECT set_eq(
    $$ SELECT name, level::text, source FROM 関連指示子 $$,
    $$
        VALUES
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
        ('unknown', '体現形', 'owner')
    $$,
    'The seeded roles are NCR2018 付録C.2 designators at their levels, plus unknown at each level'
);
SELECT has_column('関連指示子', 'jpo_onix_code', 'A role may record its JPO-ONIX 著者区分 equivalent');
SELECT col_not_null('関連指示子', 'source', 'Every role records its source');
SELECT throws_ok(
    $$ INSERT INTO 関連指示子 (name, level) VALUES ('原作者', '著作') $$,
    '23502',
    NULL,
    'A role without a source is rejected'
);
SELECT throws_ok(
    $$ INSERT INTO 関連 (個人_id, 関連指示子) VALUES (401, '著者') $$,
    '23514',
    NULL,
    'A credit with no target is rejected'
);
SELECT throws_ok(
    $$
        INSERT INTO 関連 (個人_id, 関連指示子, 著作_id, 表現形_id)
        VALUES (401, '著者', 4001, pg_temp.expr(4001, 'ja'))
    $$,
    '23514',
    NULL,
    'A credit with two targets is rejected'
);
SELECT throws_ok(
    $$ INSERT INTO 関連 (個人_id, 関連指示子, 著作_id, credited_name) VALUES (401, '著者', 4001, ' ') $$,
    '23514',
    NULL,
    'A blank credited name is rejected'
);

--
-- Requirement: Credits attach to the level the role belongs to
--

SELECT throws_ok(
    $$ INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES (402, '訳者', 4002) $$,
    '23503',
    'insert or update on table "関連" violates foreign key constraint "関連_関連指示子_fkey"',
    'Translator on a work rejected: 訳者 on a 著作'
);
SELECT throws_ok(
    $$ INSERT INTO 関連 (個人_id, 関連指示子, 表現形_id) VALUES (401, '装丁者', pg_temp.expr(4001, 'ja')) $$,
    '23503',
    'insert or update on table "関連" violates foreign key constraint "関連_関連指示子_fkey"',
    'Credits attach to the level the role belongs to: 装丁者 on a 表現形 is rejected'
);
SELECT throws_ok(
    $$
        INSERT INTO 関連 (個人_id, 関連指示子, 体現形_id)
        SELECT 401, '著者', t.id FROM 体現形 AS t WHERE t.巻_id = pg_temp.vol(4001, 'ja', 'tankoubon', '1')
    $$,
    '23503',
    'insert or update on table "関連" violates foreign key constraint "関連_関連指示子_fkey"',
    'Credits attach to the level the role belongs to: 著者 on a 体現形 is rejected'
);
SELECT throws_ok(
    $$ INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES (402, '原作者', 4002) $$,
    '23503',
    'insert or update on table "関連" violates foreign key constraint "関連_関連指示子_fkey"',
    'Credits attach to the level the role belongs to: a role that is not seeded is rejected'
);

SELECT lives_ok(
    $$
        INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES
        (401, '著者', 4001),
        (401, '美術制作者', 4001)
    $$,
    'Solo mangaka: 著者 and 美術制作者 on one 著作'
);
SELECT set_eq(
    $$ SELECT 関連指示子, level::text FROM 関連 WHERE 個人_id = 401 AND 著作_id = 4001 $$,
    $$ VALUES ('著者', '著作'), ('美術制作者', '著作') $$,
    'Solo mangaka: both credits are recorded at the 著作 level'
);

--
-- Requirement: Person and role are separate
--

SELECT lives_ok(
    $$
        INSERT INTO 関連 (個人_id, 関連指示子, 表現形_id) VALUES
        (401, '編者', pg_temp.expr(4100, 'ja')),
        (401, '訳者', pg_temp.expr(4002, 'en'))
    $$,
    'Many roles, one person: 編者 of an anthology''s 表現形 and 訳者 of another 著作''s English 表現形'
);
SELECT set_eq(
    $$ SELECT 関連指示子, level::text, coalesce(著作_id, 表現形_id) FROM 関連 WHERE 個人_id = 401 AND 関連指示子 <> '著者' $$,
    format(
        $$ VALUES ('美術制作者', '著作', 4001), ('編者', '表現形', %s), ('訳者', '表現形', %s) $$,
        pg_temp.expr(4100, 'ja'),
        pg_temp.expr(4002, 'en')
    ),
    'Many roles, one person: all three credits are recorded'
);

SELECT throws_ok(
    $$ INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES (401, '著者', 4001) $$,
    '23505',
    NULL,
    'Duplicate credit rejected: same 個人, 著作 and role'
);
SELECT throws_ok(
    $$ INSERT INTO 関連 (個人_id, 関連指示子, 表現形_id) VALUES (401, '訳者', pg_temp.expr(4002, 'en')) $$,
    '23505',
    NULL,
    'Duplicate credit rejected: same 個人, 表現形 and role'
);
SELECT lives_ok(
    $$
        INSERT INTO 関連 (個人_id, 関連指示子, 体現形_id)
        SELECT 402, '装丁者', t.id FROM 体現形 AS t WHERE t.巻_id = pg_temp.vol(4002, 'en', 'tankoubon', '1')
    $$,
    'Person and role are separate: a 体現形 credit is accepted'
);
SELECT throws_ok(
    $$
        INSERT INTO 関連 (個人_id, 関連指示子, 体現形_id)
        SELECT 402, '装丁者', t.id FROM 体現形 AS t WHERE t.巻_id = pg_temp.vol(4002, 'en', 'tankoubon', '1')
    $$,
    '23505',
    NULL,
    'Duplicate credit rejected: same 個人, 体現形 and role'
);
SELECT throws_ok(
    $$ INSERT INTO 関連 (個人_id, 関連指示子, 著作_id, credited_name) VALUES (401, '著者', 4001, '別名') $$,
    '23505',
    NULL,
    'Duplicate credit rejected: even under another credited name'
);

--
-- Requirement: Roles are sourced and mappable
--

SELECT hasnt_column('関連', '巻_id', 'No direct volume credit: 関連 has no 巻 target column');
SELECT throws_ok(
    format(
        $$ INSERT INTO 関連 (個人_id, 関連指示子, 巻_id) VALUES (401, '著者', %s) $$,
        pg_temp.vol(4001, 'ja', 'tankoubon', '1')
    ),
    '42703',
    NULL,
    'No direct volume credit: an insert targeting a 巻 is rejected'
);

--
-- Requirement: Name as credited
--

INSERT INTO 関連 (個人_id, 関連指示子, 著作_id, credited_name) VALUES
(450, '美術制作者', 4400, '百合ペン子'),
(450, '美術制作者', 4401, NULL);

SELECT set_eq(
    $$
        SELECT a.著作_id, coalesce(a.credited_name, p.優先名称)
        FROM 関連 AS a INNER JOIN 個人 AS p ON a.個人_id = p.id
        WHERE a.個人_id = 450
    $$,
    $$ VALUES (4400, '百合ペン子'), (4401, '本名作家') $$,
    'Pen name in an anthology: the pen name is returned with that credit only'
);
SELECT set_eq(
    $$ SELECT 著作_id, credited_name FROM 巻_関連 WHERE 個人_id = 450 $$,
    $$ VALUES (4400, '百合ペン子') $$,
    'Pen name in an anthology: the 巻''s derived credit carries the pen name'
);

--
-- Requirement: Derived volume credits
--

INSERT INTO 関連 (個人_id, 関連指示子, 表現形_id) VALUES (430, '編者', pg_temp.expr(4100, 'ja'));
INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) SELECT 410 + n, '美術制作者', 4100 + n FROM generate_series(1, 12) AS n;

SELECT bag_eq(
    format(
        $$
            SELECT 個人_id, 関連指示子, came_from, 著作_id FROM 巻_関連
            WHERE 巻_id = %s AND 個人_id IN (430, 411, 412, 413, 414, 415, 416, 417, 418, 419, 420, 421, 422)
        $$,
        pg_temp.vol(4100, 'ja', 'anthology', '1')
    ),
    $$
        SELECT 430 AS 個人_id, '編者' AS 関連指示子, '表現形' AS came_from, 4100 AS 著作_id
        UNION ALL
        SELECT 410 + n, '美術制作者', '内容細目', 4100 + n FROM generate_series(1, 12) AS n
    $$,
    'Anthology volume credits: the 編者 and all twelve artists, each attributed to its contribution 著作'
);
SELECT bag_eq(
    format(
        $$ SELECT 個人_id, 関連指示子, came_from FROM 巻_関連 WHERE 巻_id = %s $$,
        pg_temp.vol(4001, 'ja', 'tankoubon', '1')
    ),
    $$ VALUES (401, '著者', '著作'), (401, '美術制作者', '著作') $$,
    'Derived volume credits: a 巻''s own 著作 credits come from 著作, once each'
);
SELECT set_eq(
    format(
        $$ SELECT 個人_id, 関連指示子, came_from, 著作_id FROM 巻_関連 WHERE 巻_id = %s $$,
        pg_temp.vol(4002, 'en', 'tankoubon', '1')
    ),
    $$ VALUES (401, '訳者', '表現形', 4002), (402, '装丁者', '体現形', 4002) $$,
    'Derived volume credits: 表現形 and 体現形 credits come from their level'
);

--
-- Requirement: Works by a creator
--

INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES (440, '美術制作者', 4301);

SELECT set_eq(
    $$ SELECT 著作_id, 巻_id, via FROM 個人_works WHERE 個人_id = 440 $$,
    format(
        $$ VALUES (4301, %s, '内容細目'), (4301, %s, '内容細目') $$,
        pg_temp.vol(4100, 'ja', 'anthology', '1'),
        pg_temp.vol(4200, 'ja', 'anthology', '1')
    ),
    'Contributor''s anthology appearances: that contribution and both 巻, and no other contributions'
);
SELECT set_eq(
    $$ SELECT 著作_id, 巻_id, via FROM 個人_works WHERE 個人_id = 401 $$,
    format(
        $$ VALUES (4001, %s, 'direct'), (4100, %s, 'direct'), (4002, %s, 'direct') $$,
        pg_temp.vol(4001, 'ja', 'tankoubon', '1'),
        pg_temp.vol(4100, 'ja', 'anthology', '1'),
        pg_temp.vol(4002, 'en', 'tankoubon', '1')
    ),
    'Works by a creator: 表現形 credits list that 表現形''s 巻 only'
);

--
-- Requirement: Unknown roles are reviewable
--

INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES (460, 'unknown', 4500);

SELECT set_eq(
    $$ SELECT 個人_id, 優先名称, 著作_id, title FROM unknown_関連 $$,
    $$ VALUES (460, '不明作家', 4500, '役割不明') $$,
    'Review queue: unknown credits are listed with their 著作 and 個人'
);
SELECT lives_ok(
    $$ UPDATE 関連 SET 関連指示子 = '著者' WHERE 個人_id = 460 AND 著作_id = 4500 $$,
    'Review queue: an unknown credit can be given its role'
);
SELECT is_empty(
    $$ SELECT 1 FROM unknown_関連 $$,
    'Review queue: a credit leaves the queue once its role is known'
);

SELECT * FROM finish(true);
ROLLBACK;
