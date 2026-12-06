BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(31);

-- Store layout (spec catalog/store-layout): a 小売店's floor sections, the
-- terms and シリーズ found in each, and the wanted copies each section holds.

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

-- The 個別資料 ids a section's query returns, sorted.
CREATE FUNCTION pg_temp.shelf(section integer)
RETURNS integer []
LANGUAGE sql
STABLE
AS $$
    SELECT coalesce(array_agg(p.個別資料_id ORDER BY p.個別資料_id), '{}')
    FROM section_purchase_list AS p
    WHERE p.section_id = section
$$;

-- Shared fixtures
INSERT INTO 出版社 (id, native_name, english_name) VALUES
(900, '一迅社', 'Ichijinsha'),
(901, '集英社', 'Shueisha');

INSERT INTO シリーズ (id, 出版社_id, name) VALUES
(910, 900, '百合姫コミックス'),
(911, 901, 'ジャンプコミックス');

INSERT INTO vocabulary (id, name, maintainer, authority_level, role) VALUES
(920, 'Audience', 'owner', 'personal', '対象利用者'),
(921, 'Genre and form', 'owner', 'personal', '著作の形式');

INSERT INTO 統制語 (id, vocabulary_id, role, label) VALUES
(930, 921, '著作の形式', '百合'),
(931, 920, '対象利用者', '少年'),
(932, 920, '対象利用者', '青年');

-- 百合姫コミックス defaults to 百合.
INSERT INTO シリーズ_統制語 (シリーズ_id, 統制語_id) VALUES (910, 930);

INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES
(940, '百合 直接', '百合 直接'),
(941, '少年 百合なし', '少年 百合なし'),
(942, 'シリーズなし 百合', 'シリーズなし 百合'),
(943, '百合姫 既定と直接', '百合姫 既定と直接'),
(944, '百合 巻で除外', '百合 巻で除外'),
(945, 'ジャンプ 百合', 'ジャンプ 百合');

-- 940: 百合 by direct assignment, no シリーズ needed below.
-- 941: 少年 only. 942: no シリーズ, 百合 by direct assignment (Review Focus 1).
-- 943: 百合 both inherited from 百合姫コミックス and assigned directly.
-- 944: 百合 on the 著作, excluded on 巻 2.
-- 945: in ジャンプコミックス and 百合: matches by term and by シリーズ.
INSERT INTO 付与 (統制語_id, 著作_id, source) VALUES
(930, 940, 'owner'),
(931, 941, 'owner'),
(930, 942, 'owner'),
(930, 943, 'owner'),
(930, 944, 'owner'),
(930, 945, 'owner');

INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(3000, pg_temp.book(940, '1', 900, 910), 'want'),
(3001, pg_temp.book(940, '2', 900, 910), 'shelved'),
(3002, pg_temp.book(941, '1', 901, 911), 'want'),
(3003, pg_temp.book(942, '1', 900), 'want'),
(3004, pg_temp.book(943, '1', 900, 910), 'want'),
(3005, pg_temp.book(944, '1', 900), 'want'),
(3006, pg_temp.book(944, '2', 900), 'want'),
(3007, pg_temp.book(945, '1', 901, 911), 'want');

INSERT INTO 付与 (統制語_id, 巻_id, source, excluded)
SELECT 930, k.id, 'owner', true
FROM 巻 AS k
INNER JOIN 表現形 AS h ON k.表現形_id = h.id
WHERE h.著作_id = 944 AND k.巻次 = '2';

-- 小売店

INSERT INTO 小売店 (id, title, store_location) VALUES
(950, 'まんだらけ', '中野'),
(951, 'とらのあな', NULL);

SELECT lives_ok(
    $$ INSERT INTO 小売店 (title, store_location) VALUES ('まんだらけ', 'コンプレックス') $$,
    'A chain''s second branch, at another location, is accepted'
);

SELECT throws_ok(
    $$ INSERT INTO 小売店 (title, store_location) VALUES ('まんだらけ', '中野') $$,
    '23505',
    NULL,
    'The same store at the same location twice is rejected'
);

SELECT throws_ok(
    $$ INSERT INTO 小売店 (title) VALUES ('とらのあな') $$,
    '23505',
    NULL,
    'The same store with no location twice is rejected'
);

SELECT is(
    (SELECT country::text FROM 小売店 WHERE id = 950),
    'jp',
    'A 小売店 is in Japan unless stated'
);

-- Store sections

INSERT INTO 小売店_section (id, 小売店_id, floor_label, name, display_order) VALUES
(960, 950, '8F', '百合', 1),
(961, 950, '7F', '少年コミック', 2),
(962, 950, '7F', '百合・GL', 3),
(963, 950, '6F', 'ジャンプ', 4);

SELECT throws_ok(
    $$ INSERT INTO 小売店_section (小売店_id, floor_label, name, display_order) VALUES (950, '8F', '百合', 9) $$,
    '23505',
    NULL,
    'Duplicate section rejected: same floor label and name in the same 小売店'
);

SELECT lives_ok(
    $$ INSERT INTO 小売店_section (小売店_id, floor_label, name, display_order) VALUES (951, '8F', '百合', 1) $$,
    'The same floor label and name in another 小売店 is accepted'
);

SELECT lives_ok(
    $$ INSERT INTO 小売店_section (小売店_id, floor_label, name, display_order) VALUES (950, '7F', '百合', 5) $$,
    'The same name on another floor of the same 小売店 is accepted'
);

SELECT throws_ok(
    $$ INSERT INTO 小売店_section (小売店_id, floor_label, name, display_order) VALUES (950, '5F', '画集', 1) $$,
    '23505',
    NULL,
    'Two sections of one 小売店 cannot share a display order'
);

SET CONSTRAINTS 小売店_section_display_order_key DEFERRED;
UPDATE 小売店_section SET display_order = 4 WHERE id = 961;
UPDATE 小売店_section SET display_order = 2 WHERE id = 963;
SELECT lives_ok(
    $$ SET CONSTRAINTS 小売店_section_display_order_key IMMEDIATE $$,
    'Two sections swap display order in one transaction'
);

SELECT throws_ok(
    $$ INSERT INTO 小売店_section (小売店_id, floor_label, name, display_order) VALUES (950, ' ', '空', 10) $$,
    '23514',
    NULL,
    'A blank floor label is rejected'
);

SELECT throws_ok(
    $$ DELETE FROM 小売店 WHERE id = 950 $$,
    '23503',
    NULL,
    'A 小売店 with sections cannot be deleted'
);

-- Where series and terms are found

INSERT INTO section_統制語 (section_id, 統制語_id, role) VALUES
(960, 930, '著作の形式'),
(961, 931, '対象利用者');
INSERT INTO section_シリーズ (section_id, シリーズ_id) VALUES (963, 911);

SELECT throws_ok(
    $$
        INSERT INTO section_統制語 (section_id, 統制語_id, role)
        SELECT 962, id, role FROM 統制語 WHERE role = 'contents_type' AND label = 'unclassified'
    $$,
    '23514',
    'new row for relation "section_統制語" violates check constraint "section_統制語_role_check"',
    'A contents type term cannot be found in a section'
);

SELECT throws_ok(
    $$
        INSERT INTO section_統制語 (section_id, 統制語_id, role)
        SELECT 962, id, '著作の形式' FROM 統制語 WHERE role = 'contents_type' AND label = 'unclassified'
    $$,
    '23503',
    'insert or update on table "section_統制語" violates foreign key constraint "section_統制語_統制語_id_role_fkey"',
    'A contents type term given another role is rejected by the composite FK'
);

SELECT is(
    pg_temp.shelf(960) @> '{3000,3004,3005,3007}'::integer [] AND NOT pg_temp.shelf(960) && '{3001,3002}'::integer [],
    true,
    'Wanted volumes on a floor: the 8F 百合 section returns the 百合 著作''s wanted copies and not the 少年 著作''s'
);

SELECT is(
    pg_temp.shelf(960),
    '{3000,3003,3004,3005,3007}'::integer [],
    'Wanted volumes on a floor: exactly the wanted copies with an effective 百合 term'
);

SELECT ok(
    3003 = ANY(pg_temp.shelf(960)),
    'Review Focus 1: a wanted 体現形 with no シリーズ but an effective 百合 term matches the 百合 section'
);

SELECT ok(
    NOT 3006 = ANY(pg_temp.shelf(960)),
    'A wanted 巻 whose 百合 term is excluded does not match the 百合 section'
);

SELECT is(
    pg_temp.shelf(963),
    '{3002,3007}'::integer [],
    'A section that lists a シリーズ returns the wanted copies of 体現形 in that シリーズ'
);

SELECT is(
    (
        SELECT count(*) FROM section_purchase_list AS p
        WHERE p.section_id IN (960, 963) AND p.個別資料_id IN (3004, 3007)
    ),
    3::bigint,
    'One row per section and wanted copy, however many ways the copy matches'
);

-- 少年 is also found in the 6F section, so 3002 (少年, in ジャンプコミックス) matches
-- it by term and by シリーズ.
INSERT INTO section_統制語 (section_id, 統制語_id, role) VALUES (963, 931, '対象利用者');
SELECT is(
    (SELECT count(*) FROM section_purchase_list WHERE section_id = 963 AND 個別資料_id = 3002),
    1::bigint,
    'A copy matched by both a term and a シリーズ of one section appears once in that section'
);

-- Edition-level シリーズ matching (owner decision 2026-12-05). Each 著作 has
-- 体現形 A in ジャンプコミックス and a wanted 体現形 B, from another 出版社, in
-- no シリーズ.
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES
(946, '同じ巻と版表示', '同じ巻と版表示'),
(947, '特装版と通常版', '特装版と通常版'),
(948, '別の巻', '別の巻');

-- 946: A and B are the same 巻 and 版表示 (通常版).
SELECT pg_temp.book(946, '1', 901, 911);
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (3008, pg_temp.book(946, '1', 900), 'want');
SELECT ok(
    3008 = ANY(pg_temp.shelf(963)),
    'Where a series is found: a wanted copy matches when another 体現形 of its 巻 with the same 版表示 is in the シリーズ'
);

-- 947: A is the 特装版 of the same 巻; B is the 通常版.
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (3009, pg_temp.book(947, '1', 900), 'want');
INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示)
SELECT t.巻_id, '冊子', 901, '特装版' FROM 体現形 AS t
INNER JOIN 個別資料 AS c ON t.id = c.体現形_id
WHERE c.id = 3009;
INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id)
SELECT a.id, 911 FROM 体現形 AS a
INNER JOIN 体現形 AS t ON a.巻_id = t.巻_id
INNER JOIN 個別資料 AS c ON t.id = c.体現形_id
WHERE c.id = 3009 AND a.版表示 = '特装版';
SELECT ok(
    NOT 3009 = ANY(pg_temp.shelf(963)),
    'Where a series is found: a 特装版 in the シリーズ does not make a wanted 通常版 of the same 巻 match'
);

-- 948: A is 巻 1; B is 巻 2.
SELECT pg_temp.book(948, '1', 901, 911);
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (3010, pg_temp.book(948, '2', 900), 'want');
SELECT ok(
    NOT 3010 = ANY(pg_temp.shelf(963)),
    'Where a series is found: a 体現形 of another 巻 of the same 著作 in the シリーズ does not make the wanted copy match'
);

SELECT throws_ok(
    $$
        UPDATE section_統制語 SET 統制語_id = (
            SELECT id FROM 統制語 WHERE role = 'contents_type' AND label = 'unclassified'
        )
        WHERE section_id = 961 AND 統制語_id = 931
    $$,
    '23503',
    'insert or update on table "section_統制語" violates foreign key constraint "section_統制語_統制語_id_role_fkey"',
    'A section''s term cannot be repointed to a contents type term'
);

-- Layout is editable data

DELETE FROM section_統制語 WHERE section_id = 960 AND 統制語_id = 930;
INSERT INTO section_統制語 (section_id, 統制語_id, role) VALUES (962, 930, '著作の形式');

SELECT is(
    pg_temp.shelf(962),
    '{3000,3003,3004,3005,3007}'::integer [],
    'Move a genre between floors: the 7F section now returns the 百合 wanted copies'
);

SELECT is(
    pg_temp.shelf(960),
    '{}'::integer [],
    'Move a genre between floors: the 8F section no longer does'
);

-- A term found in a section cannot later become a contents type: the role
-- change cascades into section_統制語, where the CHECK rejects it.
INSERT INTO vocabulary (id, name, maintainer, authority_level, role) VALUES
(922, 'Contents (test)', 'owner', 'personal', 'contents_type');

SELECT throws_ok(
    $$ UPDATE 統制語 SET vocabulary_id = 922, role = 'contents_type' WHERE id = 930 $$,
    '23514',
    'new row for relation "section_統制語" violates check constraint "section_統制語_role_check"',
    'A term found in a section cannot be moved into a contents type vocabulary'
);

SELECT lives_ok(
    $$ UPDATE 統制語 SET vocabulary_id = 922, role = 'contents_type' WHERE id = 932 $$,
    'A term found in no section can be moved into a contents type vocabulary'
);

-- A vocabulary's role change cascades through 統制語 into section_統制語.
SELECT throws_ok(
    $$ UPDATE vocabulary SET role = 'contents_type' WHERE id = 921 $$,
    '23514',
    'new row for relation "section_統制語" violates check constraint "section_統制語_role_check"',
    'A vocabulary cannot become contents types while one of its terms is found in a section'
);

SELECT lives_ok(
    $$ UPDATE vocabulary SET role = '著作の形式' WHERE id = 920 $$,
    'A vocabulary whose terms are found in sections can change to another classification role'
);

SELECT is(
    (SELECT array_agg(DISTINCT role::text) FROM section_統制語 WHERE 統制語_id = 931),
    '{著作の形式}'::text [],
    'A vocabulary''s role change reaches the section terms through the cascading FKs'
);

SELECT * FROM finish(true);
ROLLBACK;
