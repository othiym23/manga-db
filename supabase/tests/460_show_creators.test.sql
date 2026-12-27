BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(11);

-- manifestation_creators, and the creators column of shop_copy,
-- shop_pending_copy, isbn_holding, discovery_candidates and isbn_lookup
-- (migration 20261227000100; change show-creators, design D1 and D2; spec
-- catalog/credits, "A volume's creators for display"). Fixtures are in the
-- 46000 block.

-- A 体現形's creators as 「name/reading」 in order, from a creators array.
CREATE FUNCTION pg_temp.told(creators jsonb)
RETURNS text
LANGUAGE sql
AS $$
    SELECT coalesce(string_agg((c.v ->> 'name') || '/' || (c.v ->> 'reading'), ' ' ORDER BY c.n), '')
    FROM jsonb_array_elements(creators) WITH ORDINALITY AS c (v, n)
$$;

-- isbn_lookup's creators for code, as the signed-in owner.
CREATE FUNCTION pg_temp.looked_up(code text)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v jsonb;
BEGIN
    PERFORM set_config('request.jwt.claims', '{"role": "authenticated", "aal": "aal2"}', true);
    SET LOCAL ROLE authenticated;
    SELECT l.creators INTO v FROM isbn_lookup(code) AS l;
    RESET ROLE;
    RETURN pg_temp.told(v);
END;
$$;

INSERT INTO 出版社 (id, native_name, english_name) VALUES (46000, '作者試験社', 'Creator Test Pub');
INSERT INTO 個人 (id, 優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES
(46001, '原作, 一', 'ゲンサク, ハジメ', 'Gensaku, Hajime', '原作, 一'),
(46002, '作画, 二', 'サクガ, ツグ', 'Sakuga, Tsugu', '作画, 二'),
(46003, '装丁, 三', 'ソウテイ, ミツ', 'Sotei, Mitsu', '装丁, 三'),
(46004, '寄稿甲', 'キコウコウ', 'Kiko Ko', '寄稿甲'),
(46005, '寄稿乙', 'キコウオツ', 'Kiko Otsu', '寄稿乙'),
(46006, '訳者, 六', 'ヤクシャ, ロク', 'Yakusha, Roku', '訳者, 六'),
(46007, '収録, 七', 'シュウロク, ナナ', 'Shuroku, Nana', '収録, 七');

-- 46010: a series by two people. 46011: an anthology. 46012: no credits.
-- 46013: a 著作 in 46011's 巻 1's contents.
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES
(46010, '二人の連載', '二人の連載'),
(46011, '試験アンソロジー', '試験アンソロジー'),
(46012, '作者不明', '作者不明'),
(46013, '収録作', '収録作');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント) VALUES
(46020, 46010, 'ja', true, '二人の連載. ja'),
(46021, 46011, 'ja', true, '試験アンソロジー. ja'),
(46022, 46012, 'ja', true, '作者不明. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES
(46020, '単行本'), (46021, '単行本'), (46022, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(46030, 46020, '単行本', '1'), (46031, 46020, '単行本', '2'), (46032, 46020, '単行本', '3'),
(46033, 46021, '単行本', '1'), (46034, 46021, '単行本', '2'),
(46035, 46022, '単行本', '1');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示, isbn) VALUES
(46040, 46030, '冊子', 46000, '通常版', '9784758013024'),
(46041, 46031, '冊子', 46000, '通常版', '9784758013109'),
(46042, 46032, '冊子', 46000, '通常版', NULL),
(46043, 46033, '冊子', 46000, '通常版', NULL),
(46044, 46034, '冊子', 46000, '通常版', NULL),
(46045, 46035, '冊子', 46000, '通常版', NULL);
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(46050, 46040, 'want'), (46051, 46041, 'pending'), (46052, 46042, 'want'),
(46053, 46043, 'want'), (46054, 46044, 'want'), (46055, 46045, 'want');

-- 46002 was recorded before 46001 and holds two roles; 巻 1 also credits a designer and its 表現形 a 訳者.
INSERT INTO 関連 (id, 個人_id, 関連指示子, 著作_id) VALUES
(46060, 46002, '著者', 46010),
(46061, 46001, '著者', 46010),
(46062, 46002, '美術制作者', 46010),
(46063, 46007, '著者', 46013);
INSERT INTO 関連 (id, 個人_id, 関連指示子, 体現形_id) VALUES
(46064, 46003, '装丁者', 46040),
(46065, 46004, 'unknown', 46043),
(46066, 46005, 'unknown', 46044);
INSERT INTO 関連 (id, 個人_id, 関連指示子, 表現形_id) VALUES (46059, 46006, '訳者', 46021);
INSERT INTO 内容細目 (巻_id, 著作_id, position) VALUES (46033, 46013, 1);
INSERT INTO 体現形_著者名 (体現形_id, 個人_id, 著者名, 読み) VALUES (46041, 46002, '別名義', 'ベツメイギ');

SELECT is(
    (SELECT pg_temp.told(creators) FROM shop_copy WHERE 個別資料_id = 46052),
    '作画, 二/サクガ, ツグ 原作, 一/ゲンサク, ハジメ',
    'Two creators of a series: both, in the order recorded, with readings; two roles list a 個人 once'
);

SELECT is(
    (SELECT pg_temp.told(creators) FROM shop_copy WHERE 個別資料_id = 46050),
    '作画, 二/サクガ, ツグ 原作, 一/ゲンサク, ハジメ',
    'Book design left out: a 装丁者 is not among the creators'
);

SELECT is(
    (SELECT pg_temp.told(creators) FROM shop_pending_copy WHERE 個別資料_id = 46051),
    '別名義/ベツメイギ 原作, 一/ゲンサク, ハジメ',
    'Printed name listed, on its own 体現形 only, in the same place'
);

SELECT is(
    (SELECT pg_temp.told(creators) FROM discovery_candidates WHERE 個別資料_id = 46051),
    '別名義/ベツメイギ 原作, 一/ゲンサク, ハジメ',
    'discovery_candidates carries the same creators'
);

SELECT is(
    (SELECT pg_temp.told(creators) FROM shop_copy WHERE 個別資料_id = 46053),
    '寄稿甲/キコウコウ 訳者, 六/ヤクシャ, ロク 収録, 七/シュウロク, ナナ',
    'One volume''s contributors: its own, then the 表現形''s, then the contents'''
);

SELECT is(
    (SELECT pg_temp.told(creators) FROM shop_copy WHERE 個別資料_id = 46054),
    '寄稿乙/キコウオツ 訳者, 六/ヤクシャ, ロク',
    'One volume''s contributors: not its sibling''s'
);

SELECT is(
    (SELECT creators FROM shop_copy WHERE 個別資料_id = 46055),
    '[]'::jsonb,
    'No credits: the row is there and its list is empty'
);

SELECT is(
    (SELECT creators FROM isbn_holding WHERE 体現形_id = 46045),
    '[]'::jsonb,
    'No credits: isbn_holding''s list is empty too'
);

SELECT is(
    pg_temp.looked_up('9784758013024'),
    (SELECT pg_temp.told(creators) FROM isbn_holding WHERE isbn = '9784758013024'),
    'Same creators from the lookup, as the signed-in owner'
);

SELECT is(
    (SELECT count(*) FROM shop_copy WHERE 個別資料_id BETWEEN 46050 AND 46055),
    5::bigint,
    'The creators add no rows'
);

SELECT ok(
    NOT has_table_privilege('anon', 'manifestation_creators', 'SELECT')
    AND NOT has_table_privilege('discovery_worker', 'manifestation_creators', 'SELECT')
    AND NOT has_table_privilege('authenticated', 'manifestation_creators', 'INSERT, UPDATE, DELETE'),
    'manifestation_creators is read-only, and closed to anon and the worker'
);

SELECT * FROM finish();
ROLLBACK;
