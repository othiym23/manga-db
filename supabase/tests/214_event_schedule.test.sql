BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(4);

-- 即売会_回次_開催 and 開催年: an optional schedule for an event iteration
-- (migration 20261214000100; change doujinshi, design D6; spec
-- catalog/doujinshi, A 同人誌 links at most one event iteration).

INSERT INTO 即売会_回次 (id, 即売会_id, 回次)
SELECT 92501, id, 109 FROM 即売会 WHERE 優先名称 = 'コミックマーケット';
INSERT INTO 即売会_回次 (id, 即売会_id, 回次)
SELECT 92502, id, 110 FROM 即売会 WHERE 優先名称 = 'コミックマーケット';

-- Scenario: 開催年 comes from the first day.
INSERT INTO 即売会_回次_開催 (即売会_回次_id, 開催地, first_day, last_day)
VALUES (92501, '東京ビッグサイト', '2026-12-30', '2026-12-31');
SELECT is(
    (SELECT 開催年(s) FROM 即売会_回次_開催 AS s WHERE 即売会_回次_id = 92501),
    2026,
    '開催年 is the year of the first day'
);

-- Scenario: A schedule ending before it starts is refused.
SELECT throws_ok(
    $$INSERT INTO 即売会_回次_開催 (即売会_回次_id, 開催地, first_day, last_day)
      VALUES (92502, '東京ビッグサイト', '2026-12-31', '2026-12-30')$$,
    '23514',
    NULL,
    'a schedule whose last day is before its first is refused'
);

SELECT throws_ok(
    $$INSERT INTO 即売会_回次_開催 (即売会_回次_id, 開催地, first_day, last_day)
      VALUES (92502, '  ', '2027-08-14', '2027-08-15')$$,
    '23514',
    NULL,
    'a blank 開催地 is refused'
);

SELECT throws_ok(
    $$INSERT INTO 即売会_回次_開催 (即売会_回次_id, 開催地, first_day, last_day)
      VALUES (92501, '幕張メッセ', '2026-12-30', '2026-12-31')$$,
    '23505',
    NULL,
    'an iteration has at most one schedule'
);

SELECT * FROM finish(true);
ROLLBACK;
