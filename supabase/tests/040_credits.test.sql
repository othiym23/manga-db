BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(62);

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

-- The 体現形 of a 巻 with the given 版表示.
CREATE FUNCTION pg_temp.mf(vol integer, edition text DEFAULT '通常版')
RETURNS integer
LANGUAGE sql
STABLE
AS $$ SELECT id FROM 体現形 WHERE 巻_id = vol AND 版表示 = edition $$;

-- Shared fixtures
INSERT INTO 出版社 (id, native_name, english_name) VALUES (400, '一迅社', 'Ichijinsha');

INSERT INTO 個人 (id, 優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES
(401, '作家一', 'サッカイチ', 'Sakka Ichi', '作家一'),
(402, '翻訳者', 'ホンヤクシャ', 'Hon''yakusha', '翻訳者'),
(430, '編集者', 'ヘンシュウシャ', 'Henshuusha', '編集者'),
(440, '寄稿者', 'キコウシャ', 'Kikousha', '寄稿者'),
(450, '本名作家', 'ホンミョウサッカ', 'Honmyou Sakka', '本名作家'),
(460, '不明作家', 'フメイサッカ', 'Fumei Sakka', '不明作家');

INSERT INTO 個人 (id, 優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント)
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

SELECT pg_temp.vol(4001, 'ja', '単行本', '1');
SELECT pg_temp.vol(4002, 'ja', '単行本', '1');
SELECT pg_temp.vol(4002, 'en', '単行本', '1');
SELECT pg_temp.vol(4100, 'ja', 'アンソロジー', '1');
SELECT pg_temp.vol(4200, 'ja', 'アンソロジー', '1');

-- The anthology 巻: twelve contributions, then 寄稿作 (4301) as the thirteenth.
INSERT INTO 内容細目 (巻_id, position, 著作_id)
SELECT pg_temp.vol(4100, 'ja', 'アンソロジー', '1'), n, 4100 + n FROM generate_series(1, 12) AS n;
INSERT INTO 内容細目 (巻_id, position, 著作_id) VALUES
(pg_temp.vol(4100, 'ja', 'アンソロジー', '1'), 13, 4301),
(pg_temp.vol(4200, 'ja', 'アンソロジー', '1'), 1, 4301),
(pg_temp.vol(4200, 'ja', 'アンソロジー', '1'), 2, 4302),
(pg_temp.vol(4200, 'ja', 'アンソロジー', '1'), 3, 4400);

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
        ('挿絵者', '体現形', 'owner (ADR-011 §3); NCR2018 places 挿絵者 at 表現形 (#C.2.2A)'),
        ('著者', '体現形', 'owner (ADR-011 §3); NCR2018 places 著者 at 著作 (付録C.2)'),
        ('unknown', '著作', 'owner'),
        ('unknown', '表現形', 'owner'),
        ('unknown', '体現形', 'owner')
    $$,
    'The seeded roles are NCR2018 付録C.2 designators at their levels, plus unknown at each level and the owner''s 体現形 挿絵者 and 著者'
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
SELECT hasnt_column('関連', 'credited_name', 'Printed names left 関連 for 体現形_著者名');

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
        SELECT 401, '美術制作者', t.id FROM 体現形 AS t WHERE t.巻_id = pg_temp.vol(4001, 'ja', '単行本', '1')
    $$,
    '23503',
    'insert or update on table "関連" violates foreign key constraint "関連_関連指示子_fkey"',
    'Credits attach to the level the role belongs to: 美術制作者 on a 体現形 is rejected (著者 is seeded there since ADR-011 §3)'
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
        SELECT 402, '装丁者', t.id FROM 体現形 AS t WHERE t.巻_id = pg_temp.vol(4002, 'en', '単行本', '1')
    $$,
    'Person and role are separate: a 体現形 credit is accepted'
);
SELECT throws_ok(
    $$
        INSERT INTO 関連 (個人_id, 関連指示子, 体現形_id)
        SELECT 402, '装丁者', t.id FROM 体現形 AS t WHERE t.巻_id = pg_temp.vol(4002, 'en', '単行本', '1')
    $$,
    '23505',
    NULL,
    'Duplicate credit rejected: same 個人, 体現形 and role'
);

--
-- Requirement: Roles are sourced and mappable
--

SELECT hasnt_column('関連', '巻_id', 'No direct volume credit: 関連 has no 巻 target column');
SELECT throws_ok(
    format(
        $$ INSERT INTO 関連 (個人_id, 関連指示子, 巻_id) VALUES (401, '著者', %s) $$,
        pg_temp.vol(4001, 'ja', '単行本', '1')
    ),
    '42703',
    NULL,
    'No direct volume credit: an insert targeting a 巻 is rejected'
);

--
-- Requirement: Name as credited
--

-- Printed names live in 体現形_著者名, one per 体現形 and 個人 whatever the
-- roles, and must belong to a credited 個人. The credit check is a deferred
-- constraint trigger: a write is checked at COMMIT, so the tests fire the
-- pending checks with SET CONSTRAINTS ALL IMMEDIATE.

-- The 体現形 of a 巻 by its 著作, language, edition type and 巻次 (通常版).
CREATE FUNCTION pg_temp.m(work integer, lang language, ed edition_type, num text, edition text DEFAULT '通常版')
RETURNS integer
LANGUAGE sql
AS $$ SELECT pg_temp.mf(pg_temp.vol(work, lang, ed, num), edition) $$;

-- The credit check's message for a 個人 on a 体現形.
CREATE FUNCTION pg_temp.uncredited(person integer, manifestation integer)
RETURNS text
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT format(
        'printed name: 個人 %s is not credited on 体現形 %s, its 表現形, its 著作 or its contents',
        person, manifestation
    )
$$;

INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES
(450, '美術制作者', 4400),
(450, '美術制作者', 4401);
SELECT pg_temp.vol(4401, 'ja', '単行本', '1');

SELECT has_table('体現形_著者名', '体現形_著者名 exists');
SELECT col_is_pk('体現形_著者名', ARRAY['体現形_id', '個人_id'], 'One printed name per 体現形 and 個人');
SELECT col_type_is('体現形_著者名', '読み', 'katakana_text', 'The printed reading is katakana_text');
SELECT col_not_null('体現形_著者名', '読み', 'Every printed name has its reading');
SELECT hasnt_column('巻_関連', 'credited_name', '巻_関連 no longer reports a printed name');
SELECT hasnt_column('関連_不明', 'credited_name', '関連_不明 no longer reports a printed name');
SELECT has_function(
    'is_credited_on_manifestation', ARRAY['integer', 'integer'], 'is_credited_on_manifestation(個人_id, 体現形_id) exists'
);

-- Scenario: Pen name in an anthology
SELECT lives_ok(
    format(
        $$ INSERT INTO 体現形_著者名 (体現形_id, 個人_id, 著者名, 読み) VALUES (%s, 450, '百合ペン子', 'ユリペンコ') $$,
        pg_temp.m(4200, 'ja', 'アンソロジー', '1')
    ),
    'Pen name in an anthology: a printed name is recorded for the contributor'
);
SELECT lives_ok(
    'SET CONSTRAINTS ALL IMMEDIATE',
    'Pen name in an anthology: a credit on the contribution 著作 satisfies the credit check'
);
SELECT set_eq(
    $$ SELECT 体現形_id, 著作_id, came_from, 著者名, 読み FROM 体現形_関連 WHERE 個人_id = 450 $$,
    format(
        $$ VALUES (%s, 4400, '内容細目', '百合ペン子', 'ユリペンコ'), (%s, 4401, '著作', '本名作家', 'ホンミョウサッカ') $$,
        pg_temp.m(4200, 'ja', 'アンソロジー', '1'),
        pg_temp.m(4401, 'ja', '単行本', '1')
    ),
    'Pen name in an anthology: the printed name is returned for that 体現形, and the 個人''s other 体現形 shows the 優先名称'
);

-- Scenario: One printed name for several roles (401 is 著者 and 美術制作者 on 4001)
SELECT lives_ok(
    format(
        $$ INSERT INTO 体現形_著者名 (体現形_id, 個人_id, 著者名, 読み) VALUES (%s, 401, '作家壱', 'サッカイチ') $$,
        pg_temp.m(4001, 'ja', '単行本', '1')
    ),
    'One printed name for several roles: one row is recorded'
);
SELECT throws_ok(
    format(
        $$ INSERT INTO 体現形_著者名 (体現形_id, 個人_id, 著者名, 読み) VALUES (%s, 401, '作家弐', 'サッカニ') $$,
        pg_temp.m(4001, 'ja', '単行本', '1')
    ),
    '23505',
    'duplicate key value violates unique constraint "体現形_著者名_pkey"',
    'One printed name for several roles: a second printed name for the same 体現形 and 個人 is rejected'
);
SELECT set_eq(
    format(
        $$ SELECT 関連指示子, 著者名, 読み FROM 体現形_関連 WHERE 体現形_id = %s AND 個人_id = 401 $$,
        pg_temp.m(4001, 'ja', '単行本', '1')
    ),
    $$ VALUES ('著者', '作家壱', 'サッカイチ'), ('美術制作者', '作家壱', 'サッカイチ') $$,
    'One printed name for several roles: both credits report it'
);

-- Scenario: Printed name needs a credit (402 has no credit on 4001)
SET CONSTRAINTS ALL DEFERRED;
SELECT lives_ok(
    format(
        $$ INSERT INTO 体現形_著者名 (体現形_id, 個人_id, 著者名, 読み) VALUES (%s, 402, '別名', 'ベツメイ') $$,
        pg_temp.m(4001, 'ja', '単行本', '1')
    ),
    'Printed name needs a credit: the check is deferred, so the statement itself succeeds'
);
SELECT throws_ok(
    'SET CONSTRAINTS ALL IMMEDIATE',
    '23514',
    pg_temp.uncredited(402, pg_temp.m(4001, 'ja', '単行本', '1')),
    'Printed name needs a credit: a printed name for an uncredited 個人 fails at COMMIT'
);
DELETE FROM 体現形_著者名 WHERE 個人_id = 402;
SET CONSTRAINTS ALL IMMEDIATE;
SELECT throws_ok(
    format(
        $$ INSERT INTO 体現形_著者名 (体現形_id, 個人_id, 著者名, 読み) VALUES (%s, 402, '別名', 'ベツメイ') $$,
        pg_temp.m(4001, 'ja', '単行本', '1')
    ),
    '23514',
    pg_temp.uncredited(402, pg_temp.m(4001, 'ja', '単行本', '1')),
    'Printed name needs a credit: rejected (checked at once under SET CONSTRAINTS IMMEDIATE)'
);

-- Scenario: Printed reading is katakana only (401 is 訳者 of 4002's English 表現形)
SELECT throws_ok(
    format(
        $$ INSERT INTO 体現形_著者名 (体現形_id, 個人_id, 著者名, 読み) VALUES (%s, 401, 'U35', 'ユー 35') $$,
        pg_temp.m(4002, 'en', '単行本', '1')
    ),
    '23514',
    'value for domain katakana_text violates check constraint "katakana_text_check"',
    'Printed reading is katakana only: ユー 35 is rejected'
);
SELECT lives_ok(
    format(
        $$ INSERT INTO 体現形_著者名 (体現形_id, 個人_id, 著者名, 読み) VALUES (%s, 401, 'U35', 'ウミコ') $$,
        pg_temp.m(4002, 'en', '単行本', '1')
    ),
    'Printed reading is katakana only: ウミコ is accepted (credited on the 表現形)'
);
SELECT throws_ok(
    format(
        $$ INSERT INTO 体現形_著者名 (体現形_id, 個人_id, 著者名, 読み) VALUES (%s, 450, ' ', 'ユリペンコ') $$,
        pg_temp.m(4401, 'ja', '単行本', '1')
    ),
    '23514',
    'new row for relation "体現形_著者名" violates check constraint "体現形_著者名_著者名_check"',
    'A blank printed name is rejected'
);

-- Scenario: A special edition's credit stays on its own 体現形
INSERT INTO 個人 (id, 優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES
(470, '特装作家', 'トクソウサッカ', 'Tokusou Sakka', '特装作家');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (4600, '特装版あり', '特装版あり');
INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示)
VALUES (pg_temp.vol(4600, 'ja', '単行本', '1'), '冊子', 400, '特装版');
INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES (470, '著者', 4600);
INSERT INTO 関連 (個人_id, 関連指示子, 体現形_id) VALUES (402, '装丁者', pg_temp.m(4600, 'ja', '単行本', '1', '特装版'));

SELECT set_eq(
    format(
        $$ SELECT 体現形_id, 個人_id, 関連指示子, came_from FROM 体現形_関連 WHERE 巻_id = %s $$,
        pg_temp.vol(4600, 'ja', '単行本', '1')
    ),
    format(
        $$ VALUES (%1$s, 470, '著者', '著作'), (%2$s, 470, '著者', '著作'), (%2$s, 402, '装丁者', '体現形') $$,
        pg_temp.m(4600, 'ja', '単行本', '1'),
        pg_temp.m(4600, 'ja', '単行本', '1', '特装版')
    ),
    'A special edition''s credit stays on its own 体現形: the 特装版 lists the 装丁者 and the 通常版 does not'
);
SELECT ok(
    is_credited_on_manifestation(402, pg_temp.m(4600, 'ja', '単行本', '1', '特装版')),
    'A special edition''s credit stays on its own 体現形: the 装丁者 is credited on the 特装版'
);
SELECT ok(
    NOT is_credited_on_manifestation(402, pg_temp.m(4600, 'ja', '単行本', '1')),
    'A special edition''s credit stays on its own 体現形: the 装丁者 is not credited on the 通常版'
);
SELECT throws_ok(
    format(
        $$ INSERT INTO 体現形_著者名 (体現形_id, 個人_id, 著者名, 読み) VALUES (%s, 402, '別名', 'ベツメイ') $$,
        pg_temp.m(4600, 'ja', '単行本', '1')
    ),
    '23514',
    pg_temp.uncredited(402, pg_temp.m(4600, 'ja', '単行本', '1')),
    'A special edition''s credit stays on its own 体現形: no printed name for the 装丁者 on the 通常版'
);

-- Credits changing under a printed name (450's printed name on the 4200
-- anthology rests on the 4400 contribution; 401's on 4001 on its 著作).
SET CONSTRAINTS ALL DEFERRED;
DELETE FROM 関連 WHERE 個人_id = 450 AND 著作_id = 4400;
INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES (450, '美術制作者', 4400);
SELECT lives_ok(
    'SET CONSTRAINTS ALL IMMEDIATE',
    'Name as credited: deleting and re-inserting a credit in one transaction keeps its printed name valid'
);

SET CONSTRAINTS ALL DEFERRED;
DELETE FROM 関連 WHERE 個人_id = 450 AND 著作_id = 4400;
SELECT throws_ok(
    'SET CONSTRAINTS ALL IMMEDIATE',
    '23514',
    pg_temp.uncredited(450, pg_temp.m(4200, 'ja', 'アンソロジー', '1')),
    'Name as credited: deleting the last credit orphans the printed name and fails'
);
INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES (450, '美術制作者', 4400);
SET CONSTRAINTS ALL IMMEDIATE;

SELECT throws_ok(
    $$ UPDATE 関連 SET 個人_id = 440 WHERE 個人_id = 450 AND 著作_id = 4400 $$,
    '23514',
    pg_temp.uncredited(450, pg_temp.m(4200, 'ja', 'アンソロジー', '1')),
    'Name as credited: moving the last credit to another 個人 fails'
);
SELECT throws_ok(
    format(
        $$ DELETE FROM 内容細目 WHERE 巻_id = %s AND 著作_id = 4400 $$,
        pg_temp.vol(4200, 'ja', 'アンソロジー', '1')
    ),
    '23514',
    pg_temp.uncredited(450, pg_temp.m(4200, 'ja', 'アンソロジー', '1')),
    'Name as credited: removing the contents entry the credit came through fails'
);
SELECT throws_ok(
    format(
        $$ UPDATE 体現形 SET 巻_id = %s, 版表示 = '移動' WHERE id = %s $$,
        pg_temp.vol(4002, 'ja', '単行本', '1'),
        pg_temp.m(4200, 'ja', 'アンソロジー', '1')
    ),
    '23514',
    pg_temp.uncredited(450, pg_temp.m(4200, 'ja', 'アンソロジー', '1')),
    'Name as credited: moving the 体現形 to a 巻 without the credit fails'
);
SELECT throws_ok(
    format(
        $$ UPDATE 巻 SET 表現形_id = %s, 巻次 = '2' WHERE id = %s $$,
        pg_temp.expr(4002, 'ja'),
        pg_temp.vol(4001, 'ja', '単行本', '1')
    ),
    '23514',
    pg_temp.uncredited(401, pg_temp.m(4001, 'ja', '単行本', '1')),
    'Name as credited: moving the 巻 to a 表現形 without the credit fails'
);
SELECT throws_ok(
    format($$ UPDATE 表現形 SET 著作_id = 4500 WHERE id = %s $$, pg_temp.expr(4001, 'ja')),
    '23514',
    pg_temp.uncredited(401, pg_temp.m(4001, 'ja', '単行本', '1')),
    'Name as credited: moving the 表現形 to a 著作 without the credit fails'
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
        pg_temp.vol(4100, 'ja', 'アンソロジー', '1')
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
        pg_temp.vol(4001, 'ja', '単行本', '1')
    ),
    $$ VALUES (401, '著者', '著作'), (401, '美術制作者', '著作') $$,
    'Derived volume credits: a 巻''s own 著作 credits come from 著作, once each'
);
SELECT set_eq(
    format(
        $$ SELECT 個人_id, 関連指示子, came_from, 著作_id FROM 巻_関連 WHERE 巻_id = %s $$,
        pg_temp.vol(4002, 'en', '単行本', '1')
    ),
    $$ VALUES (401, '訳者', '表現形', 4002), (402, '装丁者', '体現形', 4002) $$,
    'Derived volume credits: 表現形 and 体現形 credits come from their level'
);

--
-- Requirement: Works by a creator
--

INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES (440, '美術制作者', 4301);

SELECT set_eq(
    $$ SELECT 著作_id, 巻_id, via FROM 個人_巻 WHERE 個人_id = 440 $$,
    format(
        $$ VALUES (4301, %s, '内容細目'), (4301, %s, '内容細目') $$,
        pg_temp.vol(4100, 'ja', 'アンソロジー', '1'),
        pg_temp.vol(4200, 'ja', 'アンソロジー', '1')
    ),
    'Contributor''s anthology appearances: that contribution and both 巻, and no other contributions'
);
SELECT set_eq(
    $$ SELECT 著作_id, 巻_id, via FROM 個人_巻 WHERE 個人_id = 401 $$,
    format(
        $$ VALUES (4001, %s, 'direct'), (4100, %s, 'direct'), (4002, %s, 'direct') $$,
        pg_temp.vol(4001, 'ja', '単行本', '1'),
        pg_temp.vol(4100, 'ja', 'アンソロジー', '1'),
        pg_temp.vol(4002, 'en', '単行本', '1')
    ),
    'Works by a creator: 表現形 credits list that 表現形''s 巻 only'
);

--
-- Requirement: Unknown roles are reviewable
--

INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES (460, 'unknown', 4500);

SELECT set_eq(
    $$ SELECT 個人_id, 優先名称, 著作_id, title FROM 関連_不明 $$,
    $$ VALUES (460, '不明作家', 4500, '役割不明') $$,
    'Review queue: unknown credits are listed with their 著作 and 個人'
);
SELECT lives_ok(
    $$ UPDATE 関連 SET 関連指示子 = '著者' WHERE 個人_id = 460 AND 著作_id = 4500 $$,
    'Review queue: an unknown credit can be given its role'
);
SELECT is_empty(
    $$ SELECT 1 FROM 関連_不明 $$,
    'Review queue: a credit leaves the queue once its role is known'
);

SELECT * FROM finish(true);
ROLLBACK;
