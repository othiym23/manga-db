BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(7);

-- 同人誌_典拠形アクセス・ポイント: the base access point (migration
-- 20261214000100; change doujinshi, design D3; spec catalog/doujinshi, A 同人誌
-- is identified by its access point).

CREATE FUNCTION pg_temp.stand_in(k text)
RETURNS integer
LANGUAGE sql
AS $$ SELECT サークル_id FROM stand_in_circle WHERE kind = k $$;

INSERT INTO サークル (id, 優先名称, 優先名称の読み, 典拠形アクセス・ポイント) VALUES
(92301, 'ぱんだ亭', 'パンダテイ', 'ぱんだ亭'),
(92302, 'うさぎ堂', 'ウサギドウ', 'うさぎ堂');
INSERT INTO 即売会_回次 (id, 即売会_id, 回次)
SELECT 92301, id, 107 FROM 即売会 WHERE 優先名称 = 'コミックマーケット';

-- Scenario: The base names the first circle, the title and the event.
SELECT is(
    同人誌_典拠形アクセス・ポイント('夏の本', 92301, 92301),
    'ぱんだ亭. 夏の本 (コミックマーケット 107)',
    'the base names the circle, the title and the iteration'
);

-- Scenario: A 同人誌 with no event has no qualifier.
SELECT is(
    同人誌_典拠形アクセス・ポイント('夏の本', 92301, NULL),
    'ぱんだ亭. 夏の本',
    'with no iteration, the base has no event qualifier'
);

SELECT is(
    同人誌_典拠形アクセス・ポイント('夏の本', pg_temp.stand_in('unknown'), NULL),
    '[サークル不明]. 夏の本',
    'the unknown stand-in gives its bracketed name'
);

SELECT is(
    同人誌_典拠形アクセス・ポイント('夏の本', -1, NULL),
    NULL,
    'a circle that does not exist gives NULL'
);

-- Scenario: A 合同誌 names two circles (the base half): the first circle by
-- display_order names the base, as the loader and the PWA build it.
INSERT INTO 同人誌 (id, title, 典拠形アクセス・ポイント, 成人指定)
VALUES (92301, '合同本', 'ぱんだ亭. 合同本', '指定なし');
INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order) VALUES
(92301, 92302, 2),
(92301, 92301, 1);
SET CONSTRAINTS circle_link_check IMMEDIATE;
SET CONSTRAINTS circle_link_check DEFERRED;
SELECT ok(
    (
        SELECT 同人誌_典拠形アクセス・ポイント(d.title, l.サークル_id, NULL)
        FROM 同人誌 AS d
        JOIN 同人誌_サークル AS l ON l.同人誌_id = d.id
        WHERE
            d.id = 92301
            AND l.display_order = (
                SELECT min(display_order) FROM 同人誌_サークル WHERE 同人誌_id = 92301
            )
    ) LIKE 'ぱんだ亭. %',
    'a 合同誌''s base begins with the first circle''s access point'
);

-- Scenario: Swapping unknown for the real circle succeeds (the access-point
-- half; 215 checks drift).
INSERT INTO 同人誌 (id, title, 典拠形アクセス・ポイント, 成人指定)
VALUES (92302, '不明本', '[サークル不明]. 不明本 (コミックマーケット 107)', '指定なし');
INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order)
VALUES (92302, pg_temp.stand_in('unknown'), 1);
INSERT INTO 同人誌_即売会_回次 (同人誌_id, 即売会_回次_id) VALUES (92302, 92301);
SET CONSTRAINTS circle_link_check IMMEDIATE;
SET CONSTRAINTS circle_link_check DEFERRED;
SELECT lives_ok(
    $$
    DELETE FROM 同人誌_サークル WHERE 同人誌_id = 92302;
    INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order) VALUES (92302, 92302, 1);
    UPDATE 同人誌 SET 典拠形アクセス・ポイント = 同人誌_典拠形アクセス・ポイント(title, 92302, 92301)
    WHERE id = 92302;
    SET CONSTRAINTS ALL IMMEDIATE;
    SET CONSTRAINTS ALL DEFERRED;
    $$,
    'swapping the unknown link for a real circle and rebuilding the access point commits'
);
SELECT is(
    (SELECT 典拠形アクセス・ポイント FROM 同人誌 WHERE id = 92302),
    'うさぎ堂. 不明本 (コミックマーケット 107)',
    'the stored access point equals the function''s'
);

SELECT * FROM finish(true);
ROLLBACK;
