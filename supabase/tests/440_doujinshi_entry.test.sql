BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(9);

-- doujinshi-entry (#312): the doujinshi_entry origin, the operation tables
-- doujinshi_entry and doujinshi_entry_circle, check_origin's rule for the
-- origin and item_provenance's op column (migrations 20261223000400 and
-- 20261223000500; design D4, D5, D9; specs catalog/doujinshi,
-- catalog/provenance, platform/api-access). One world; fixtures are in the
-- 44000 block.

-- Fixtures: サークル 44001 ぱんだ亭; 同人誌 44100 with copy 44200, entered
-- by op ...0001; a 体現形 44030 with copy 44201.
INSERT INTO サークル (id, 優先名称, 優先名称の読み, 典拠形アクセス・ポイント)
VALUES (44001, 'ぱんだ亭', 'パンダテイ', 'ぱんだ亭');
INSERT INTO 同人誌 (id, title, 典拠形アクセス・ポイント, 成人指定)
VALUES (44100, '起源の本', 'ぱんだ亭. 起源の本', '指定なし');
INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order) VALUES (44100, 44001, 1);
INSERT INTO 個別資料 (id, 同人誌_id, status) VALUES (44200, 44100, 'purchased');
INSERT INTO 出版社 (id, native_name, english_name) VALUES (44000, '登録出版社', 'Entry Test Press');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (44010, '登録試験', '登録試験');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (44020, 44010, 'ja', true, '登録試験. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (44020, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (44025, 44020, '単行本', '1');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示)
VALUES (44030, 44025, '冊子', NULL, 44000, '通常版');
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (44201, 44030, 'want');

-- keys

SELECT ok(
    EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'doujinshi_entry'::regclass AND contype = 'p'
    )
    AND obj_description('doujinshi_entry'::regclass, 'pg_class') ~ 'FD: op_id',
    'doujinshi_entry has its natural key and FD'
);
SELECT ok(
    EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'doujinshi_entry_circle'::regclass AND contype = 'p'
    )
    AND obj_description('doujinshi_entry_circle'::regclass, 'pg_class') ~ 'FD: client_key',
    'doujinshi_entry_circle has its natural key and FD'
);

-- An entered copy records its origin

INSERT INTO doujinshi_entry (op_id, 同人誌_id, 個別資料_id)
VALUES ('44000000-0000-4000-8000-000000000001', 44100, 44200);
INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (44200, 'doujinshi_entry', now());
SELECT lives_ok('SET CONSTRAINTS ALL IMMEDIATE', 'An entered copy records its origin (commit check)');
SET CONSTRAINTS ALL DEFERRED;
SELECT is(
    (
        SELECT item_source::text || ' ' || item_doujinshi_entry_op::text
        FROM item_provenance WHERE 個別資料_id = 44200
    ),
    'doujinshi_entry 44000000-0000-4000-8000-000000000001',
    'An entered copy records its origin (item_provenance names the op)'
);

-- An entry origin without its entry is refused

SAVEPOINT no_entry;
INSERT INTO 同人誌 (id, title, 典拠形アクセス・ポイント, 成人指定)
VALUES (44101, '起源のない本', 'ぱんだ亭. 起源のない本', '指定なし');
INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order) VALUES (44101, 44001, 1);
INSERT INTO 個別資料 (id, 同人誌_id, status) VALUES (44202, 44101, 'purchased');
INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (44202, 'doujinshi_entry', now());
SELECT throws_ok('SET CONSTRAINTS ALL IMMEDIATE', '23514', NULL, 'An entry origin without its entry is refused');
ROLLBACK TO SAVEPOINT no_entry;

SAVEPOINT book_copy;
-- 44201 took manual at the first commit check above.
UPDATE item_origin SET source = 'doujinshi_entry' WHERE 個別資料_id = 44201;
SELECT throws_ok('SET CONSTRAINTS ALL IMMEDIATE', '23514', NULL, 'a book copy cannot have the entry origin');
ROLLBACK TO SAVEPOINT book_copy;

-- grants

SELECT is(
    ARRAY(
        SELECT has_table_privilege('authenticated', t, p)
        FROM
            unnest(ARRAY['doujinshi_entry', 'doujinshi_entry_circle']) WITH ORDINALITY AS tt (t, i),
            unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']) WITH ORDINALITY AS pp (p, j)
        ORDER BY i, j
    ),
    ARRAY[true, true, false, false, true, true, false, false],
    'authenticated may not update or delete doujinshi_entry (or doujinshi_entry_circle)'
);
SELECT is(
    ARRAY(
        SELECT r || ' ' || t || ' ' || p
        FROM
            unnest(ARRAY['anon', 'discovery_worker', 'service_role']) AS r,
            unnest(ARRAY['doujinshi_entry', 'doujinshi_entry_circle']) AS t,
            unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']) AS p
        WHERE has_table_privilege(r, t, p)
    ),
    ARRAY[]::text [],
    'anon and discovery_worker have nothing on the entry tables'
);
SELECT ok(
    obj_description('origin_source'::regtype, 'pg_type') ~ 'doujinshi_entry'
    AND obj_description('origin_source'::regtype, 'pg_type') ~ 'doujinshi-entry D9',
    'origin_source''s comment names doujinshi_entry (D9)'
);

SELECT * FROM finish();
ROLLBACK;
