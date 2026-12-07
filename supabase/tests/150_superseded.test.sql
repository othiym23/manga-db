BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(13);

-- Test helpers (temporary, rolled back with the file). fx keeps 体現形 ids by
-- label; book() makes the 巻 (and its run) if needed plus one 体現形.
CREATE TEMPORARY TABLE fx (
    label text PRIMARY KEY,
    id integer NOT NULL
);

CREATE FUNCTION pg_temp.fx(lbl text)
RETURNS integer
LANGUAGE sql
STABLE
AS $$ SELECT id FROM fx WHERE label = lbl $$;

CREATE FUNCTION pg_temp.book(lbl text, expr integer, ed edition_type, vol text, edition text DEFAULT '通常版')
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    v integer;
    t integer;
BEGIN
    INSERT INTO edition_run (表現形_id, edition_type) VALUES (expr, ed) ON CONFLICT DO NOTHING;
    SELECT id INTO v FROM 巻 WHERE 表現形_id = expr AND edition_type = ed AND 巻次 = vol;
    IF v IS NULL THEN
        INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (expr, ed, vol) RETURNING id INTO v;
    END IF;
    INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示) VALUES (v, '冊子', 100, edition) RETURNING id INTO t;
    INSERT INTO fx (label, id) VALUES (lbl, t);
    RETURN t;
END;
$$;

INSERT INTO 出版社 (id, native_name, english_name) VALUES (100, 'KADOKAWA', 'Kadokawa');

INSERT INTO 著作 (id, title, 読み, 典拠形アクセス・ポイント) VALUES
(6001, '所蔵一', NULL, '所蔵一'),
(6002, '所蔵二', NULL, '所蔵二'),
(6003, '所蔵三', NULL, '所蔵三'),
(6004, '所蔵四', NULL, '所蔵四'),
(6005, '所蔵五', NULL, '所蔵五');

INSERT INTO 表現形 (id, 著作_id, language, is_original, title, 典拠形アクセス・ポイント) VALUES
(6101, 6001, 'ja', true, NULL, '所蔵一. ja'),
(6102, 6002, 'ja', true, NULL, '所蔵二. ja'),
(6103, 6003, 'ja', true, NULL, '所蔵三. ja'),
(6104, 6004, 'ja', true, NULL, '所蔵四. ja'),
(6105, 6005, 'ja', true, NULL, '所蔵五. ja');

-- Scenario: A copy can be marked superseded
SELECT enum_has_labels(
    'item_status',
    ARRAY[
        'digital-only', 'out of print', 'pending', 'research', 'queued', 'want', 'in cart',
        'proxy request', 'ordered', 'purchased', 'shelved', 'boxed', 'stored', 'superseded',
        'duplicate', 'damaged'
    ],
    'item_status includes superseded, after stored'
);
SELECT pg_temp.book('sup1', 6101, '単行本', '1');
SELECT lives_ok(
    $$ INSERT INTO 個別資料 (体現形_id, status) VALUES (pg_temp.fx('sup1'), 'superseded') $$,
    'A copy can be marked superseded: the write succeeds'
);
SELECT is(
    (SELECT status::text FROM 個別資料 WHERE 体現形_id = pg_temp.fx('sup1')),
    'superseded',
    'A copy can be marked superseded: the status reads back'
);

-- The owned set
SELECT is(is_owned('superseded'), true, 'is_owned: superseded is owned');
SELECT is(is_owned('stored'), true, 'is_owned: stored is owned');
SELECT is(
    (SELECT array_agg(s::text ORDER BY s) FROM unnest(enum_range(NULL::item_status)) AS s WHERE is_owned(s))::text[],
    ARRAY['purchased', 'shelved', 'boxed', 'stored', 'superseded'],
    'is_owned: exactly purchased, shelved, boxed, stored and superseded'
);
SELECT is(
    is_owned('want') OR is_owned('duplicate'),
    false,
    'is_owned: want and duplicate are not owned'
);

-- Scenario: Owned count derived from copies
SELECT pg_temp.book('c1', 6102, '単行本', '1');
SELECT pg_temp.book('c2', 6102, '単行本', '2');
SELECT pg_temp.book('c3', 6102, '単行本', '3');
INSERT INTO 個別資料 (体現形_id, status) VALUES
(pg_temp.fx('c1'), 'shelved'),
(pg_temp.fx('c2'), 'shelved'),
(pg_temp.fx('c3'), 'want');
SELECT is(
    (SELECT 所蔵 FROM edition_run_holdings WHERE 表現形_id = 6102 AND edition_type = '単行本'),
    2::bigint,
    'Owned count derived from copies'
);

-- Scenario: Duplicate copies count once
SELECT pg_temp.book('d1', 6103, '単行本', '1');
INSERT INTO 個別資料 (体現形_id, status) VALUES
(pg_temp.fx('d1'), 'shelved'),
(pg_temp.fx('d1'), 'shelved');
SELECT is(
    (SELECT 所蔵 FROM edition_run_holdings WHERE 表現形_id = 6103 AND edition_type = '単行本'),
    1::bigint,
    'Duplicate copies count once'
);

-- Scenario: Runs counted separately
SELECT FROM generate_series(1, 10) AS g (n), pg_temp.book('reg' || n, 6104, '単行本', n::text);
SELECT FROM generate_series(1, 2) AS g (n), pg_temp.book('bunko' || n, 6104, '文庫版', n::text);
INSERT INTO 個別資料 (体現形_id, status)
SELECT id, 'shelved' FROM fx WHERE label LIKE 'reg%' OR label LIKE 'bunko%';
SELECT results_eq(
    $$ SELECT edition_type::text, 所蔵 FROM edition_run_holdings WHERE 表現形_id = 6104 ORDER BY 1 $$,
    $$ VALUES ('単行本', 10::bigint), ('文庫版', 2::bigint) $$,
    'Runs counted separately'
);

-- Scenario: Superseded copies count as owned
SELECT pg_temp.book('s1', 6105, '単行本', '1');
SELECT pg_temp.book('s2', 6105, '単行本', '2');
INSERT INTO 個別資料 (体現形_id, status) VALUES
(pg_temp.fx('s1'), 'superseded'),
(pg_temp.fx('s2'), 'shelved');
SELECT is(
    (SELECT 所蔵 FROM edition_run_holdings WHERE 表現形_id = 6105 AND edition_type = '単行本'),
    2::bigint,
    'Superseded copies count as owned'
);

-- A 巻 whose only copy is superseded is covered: content_coverage,
-- contents_unknown and duplicate_content() all use the owned set.
INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter)
SELECT t.巻_id, 1, 1, 9 FROM 体現形 AS t WHERE t.id = pg_temp.fx('sup1');
SELECT is(
    (SELECT c.owned_chapters::text FROM content_coverage AS c WHERE c.著作_id = 6001 AND c.language = 'ja'),
    '{[1,10)}',
    'A 巻 whose only copy is superseded counts as covered in content_coverage'
);
SELECT pg_temp.book('sup1b', 6101, '単行本', '1', '特装版');
SELECT is(
    (SELECT d.already_owned FROM duplicate_content(pg_temp.fx('sup1b')) AS d),
    true,
    'duplicate_content() treats a superseded copy of another 体現形 as owned'
);

SELECT * FROM finish();
ROLLBACK;
