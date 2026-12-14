BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(5);

-- サークル_即売会_回次: where a circle has its table at an iteration (migration
-- 20261214000200; change doujinshi, design D18; spec catalog/doujinshi, Circle
-- placements at an event).

-- postgres holds ADMIN on discovery_worker but not SET (see 060); granted
-- here, rolled back with the file.
GRANT discovery_worker TO postgres WITH INHERIT FALSE, SET TRUE;

-- Runs a statement as role r with the given JWT claims, as PostgREST would.
CREATE FUNCTION pg_temp.as_role(r text, claims text, statement text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM set_config('request.jwt.claims', claims, true);
    EXECUTE format('SET LOCAL ROLE %I', r);
    EXECUTE statement;
    RESET ROLE;
END;
$$;

INSERT INTO サークル (id, 優先名称, 優先名称の読み, 典拠形アクセス・ポイント) VALUES
(92901, 'ぱんだ亭', 'パンダテイ', 'ぱんだ亭'),
(92902, 'うさぎ堂', 'ウサギドウ', 'うさぎ堂');
INSERT INTO 即売会_回次 (id, 即売会_id, 回次)
SELECT 92901, id, 109 FROM 即売会 WHERE 優先名称 = 'コミックマーケット';

-- Scenario: A placement is recorded.
INSERT INTO サークル_即売会_回次 (サークル_id, 即売会_回次_id, 参加日, 配置場所) VALUES
(92902, 92901, '2026-12-31', 'あ-01b'),
(92901, 92901, '2026-12-30', 'め-01a');
SELECT results_eq(
    $$SELECT s.優先名称, p.参加日, p.配置場所
      FROM サークル_即売会_回次 AS p JOIN サークル AS s ON s.id = p.サークル_id
      WHERE p.即売会_回次_id = 92901
      ORDER BY p.参加日, p.配置場所$$,
    $$VALUES ('ぱんだ亭'::text, '2026-12-30'::date, 'め-01a'::text),
             ('うさぎ堂', '2026-12-31', 'あ-01b')$$,
    'the iteration''s placements, ordered by 参加日 and 配置場所'
);

-- Scenario: A blank 配置場所 is refused.
SELECT throws_ok(
    $$INSERT INTO サークル_即売会_回次 (サークル_id, 即売会_回次_id, 参加日, 配置場所)
      VALUES (92901, 92901, '2026-12-31', '')$$,
    '23514',
    NULL,
    'a blank 配置場所 is refused'
);

-- Scenario: A duplicate placement is refused.
SELECT throws_ok(
    $$INSERT INTO サークル_即売会_回次 (サークル_id, 即売会_回次_id, 参加日, 配置場所)
      VALUES (92901, 92901, '2026-12-30', 'め-02a')$$,
    '23505',
    NULL,
    'the same circle, iteration and 参加日 twice is refused'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}',
        'INSERT INTO サークル_即売会_回次 (サークル_id, 即売会_回次_id, 参加日, 配置場所)
         VALUES (92902, 92901, ''2026-12-30'', ''西-あ01a'')')$$,
    'aal2: the owner can record a placement'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}',
        'SELECT 1 FROM サークル_即売会_回次')$$,
    '42501',
    NULL,
    'discovery_worker cannot read placements'
);

SELECT * FROM finish(true);
ROLLBACK;
