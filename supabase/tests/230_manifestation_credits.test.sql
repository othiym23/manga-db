BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(11);

-- 体現形-level credits and the review queue (spec catalog/credits;
-- ADR-011 §3).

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

-- Fixtures
INSERT INTO 出版社 (id, native_name, english_name) VALUES (400, '一迅社', 'Ichijinsha');

INSERT INTO 個人 (id, 優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES
(401, '挿絵画家', 'サシエガカ', 'Sashie Gaka', '挿絵画家'),
(402, '寄稿者', 'キコウシャ', 'Kikousha', '寄稿者'),
(403, '不明作家', 'フメイサッカ', 'Fumei Sakka', '不明作家');

INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント, アンソロジー) VALUES
(2301, '挿絵つきシリーズ', '挿絵つきシリーズ', false),
(2302, '百合アンソロジー', '百合アンソロジー', true),
(2303, '役割不明の作品', '役割不明の作品', false);

SELECT pg_temp.vol(2301, 'ja', '単行本', '9');
SELECT pg_temp.vol(2301, 'ja', '単行本', '10');
SELECT pg_temp.vol(2302, 'ja', '単行本', '2');

--
-- 挿絵者 on a 体現形
--

SELECT lives_ok(
    format(
        $$ INSERT INTO 関連 (個人_id, 関連指示子, 体現形_id) VALUES (401, '挿絵者', %s) $$,
        pg_temp.mf(pg_temp.vol(2301, 'ja', '単行本', '9'))
    ),
    'An illustrator credited on one volume is accepted'
);
SELECT results_eq(
    format(
        $$ SELECT 体現形_id FROM 体現形_関連 WHERE 個人_id = 401 AND 関連指示子 = '挿絵者' AND came_from = '体現形' AND 巻_id IN (%s, %s) $$,
        pg_temp.vol(2301, 'ja', '単行本', '9'),
        pg_temp.vol(2301, 'ja', '単行本', '10')
    ),
    format($$ VALUES (%s) $$, pg_temp.mf(pg_temp.vol(2301, 'ja', '単行本', '9'))),
    '体現形_関連 lists the illustrator for 巻 9''s 体現形 and not for 巻 10''s'
);
SELECT throws_ok(
    $$ INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES (401, '挿絵者', 2301) $$,
    '23503',
    NULL,
    'An illustrator on a work is rejected'
);

-- 著者 on a 体現形: a 書籍 anthology's writer (owner decision, ADR-011 §3)
SELECT lives_ok(
    format(
        $$ INSERT INTO 関連 (個人_id, 関連指示子, 体現形_id) VALUES (402, '著者', %s) $$,
        pg_temp.mf(pg_temp.vol(2302, 'ja', '単行本', '2'))
    ),
    'A writer credited as 著者 on one anthology volume is accepted'
);

--
-- The review queue
--

INSERT INTO 関連 (個人_id, 関連指示子, 体現形_id)
VALUES (402, 'unknown', pg_temp.mf(pg_temp.vol(2302, 'ja', '単行本', '2')));
INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES (403, 'unknown', 2303);

SELECT results_eq(
    $$ SELECT 著作_id, title, 巻次 COLLATE "default" FROM 関連_不明 WHERE 個人_id = 402 $$,
    $$ VALUES (2302, '百合アンソロジー', '2') $$,
    'An anthology contributor on a 体現形 is listed with its 著作 and 巻次'
);
SELECT results_eq(
    $$ SELECT 著作_id, title, 巻次 COLLATE "default" FROM 関連_不明 WHERE 個人_id = 403 $$,
    $$ VALUES (2303, '役割不明の作品', NULL::text) $$,
    'A 著作-level unknown credit is listed with a null 巻次'
);
SELECT has_column('関連_不明', '巻次', '関連_不明 exposes 巻次');

--
-- Comments (F18)
--

SELECT matches(
    obj_description('関連指示子'::regclass, 'pg_class'),
    '体現形 挿絵者',
    '関連指示子''s comment names the 体現形 挿絵者'
);
SELECT matches(
    col_description('関連指示子'::regclass, (SELECT attnum FROM pg_attribute WHERE attrelid = '関連指示子'::regclass AND attname = 'source')),
    '体現形 挿絵者',
    '関連指示子.source''s comment names the 体現形 挿絵者'
);

SELECT matches(
    obj_description('関連指示子'::regclass, 'pg_class'),
    '体現形 著者',
    '関連指示子''s comment names the 体現形 著者'
);
SELECT matches(
    col_description('関連指示子'::regclass, (SELECT attnum FROM pg_attribute WHERE attrelid = '関連指示子'::regclass AND attname = 'source')),
    '体現形 著者',
    '関連指示子.source''s comment names the 体現形 著者'
);

SELECT * FROM finish();
ROLLBACK;
