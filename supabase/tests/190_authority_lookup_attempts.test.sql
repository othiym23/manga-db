BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(20);

-- authority_lookup_attempt (migration 20261213000300; change
-- authority-lookup-attempts, design D1; spec ingestion/airtable-loaders): the
-- last NDL authority lookup for a 個人 and the ISBNs it covered.

-- Fixture: one 個人.
INSERT INTO 個人 (id, 優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント)
VALUES (19000, '試験一郎', 'シケンイチロウ', 'Shiken Ichiro', '試験一郎');

SELECT has_table('authority_lookup_attempt', 'authority_lookup_attempt exists');
SELECT col_is_pk('authority_lookup_attempt', '個人_id', 'authority_lookup_attempt is keyed by 個人_id');
SELECT fk_ok('authority_lookup_attempt', '個人_id', '個人', 'id', 'authority_lookup_attempt references 個人');
SELECT col_type_is('authority_lookup_attempt', '個人_id', 'integer', '個人_id is integer');
SELECT col_type_is('authority_lookup_attempt', 'attempted_at', 'timestamp with time zone', 'attempted_at is timestamptz');
SELECT col_type_is('authority_lookup_attempt', 'outcome', 'text', 'outcome is text');
SELECT col_type_is('authority_lookup_attempt', 'isbns', 'text[]', 'isbns is text[]');
SELECT col_type_is('authority_lookup_attempt', 'created_at', 'timestamp with time zone', 'created_at is timestamptz');
SELECT col_type_is('authority_lookup_attempt', 'modified_at', 'timestamp with time zone', 'modified_at is timestamptz');

SELECT throws_ok(
    $$INSERT INTO authority_lookup_attempt (個人_id, attempted_at, outcome) VALUES (19000, now(), 'maybe')$$,
    '23514',
    NULL,
    'outcome is one of set, review, no-isbn, failed'
);

SELECT throws_ok(
    $$INSERT INTO authority_lookup_attempt (個人_id, attempted_at, outcome, isbns)
      VALUES (19000, now(), 'set', '{""}')$$,
    '23514',
    NULL,
    'isbns has no empty element'
);

SELECT throws_ok(
    $$INSERT INTO authority_lookup_attempt (個人_id, attempted_at, outcome, isbns)
      VALUES (19000, now(), 'set', '{NULL}')$$,
    '23514',
    NULL,
    'isbns has no NULL element'
);

SELECT lives_ok(
    $$INSERT INTO authority_lookup_attempt (個人_id, attempted_at, outcome, isbns)
      VALUES (19000, '2026-01-01', 'no-isbn', '{}')
      ON CONFLICT (個人_id) DO UPDATE
      SET attempted_at = excluded.attempted_at, outcome = excluded.outcome, isbns = excluded.isbns$$,
    'The loader (postgres) upserts an attempt'
);

SELECT lives_ok(
    $$INSERT INTO authority_lookup_attempt (個人_id, attempted_at, outcome, isbns)
      VALUES (19000, '2026-02-01', 'set', '{9784253021432}')
      ON CONFLICT (個人_id) DO UPDATE
      SET attempted_at = excluded.attempted_at, outcome = excluded.outcome, isbns = excluded.isbns$$,
    'A second upsert replaces the row'
);

SELECT is(
    (SELECT isbns FROM authority_lookup_attempt WHERE 個人_id = 19000),
    ARRAY['9784253021432'],
    'The upsert replaced isbns'
);

-- The modified_at trigger fires on every UPDATE, so the first UPDATE below
-- stores now() rather than 2026-01-01. The check shows only that modified_at is
-- later than that date after an update.
UPDATE authority_lookup_attempt SET modified_at = '2026-01-01' WHERE 個人_id = 19000;
UPDATE authority_lookup_attempt SET outcome = 'review' WHERE 個人_id = 19000;
SELECT ok(
    (SELECT modified_at > '2026-01-01' FROM authority_lookup_attempt WHERE 個人_id = 19000),
    'modified_at changes on update'
);

SELECT throws_ok(
    $$DELETE FROM 個人 WHERE id = 19000$$,
    '23503',
    NULL,
    'A 個人 with an attempt cannot be deleted (RESTRICT)'
);

SELECT table_privs_are('authority_lookup_attempt', 'authenticated', ARRAY['SELECT'], 'authenticated may only read');
SELECT table_privs_are('authority_lookup_attempt', 'discovery_worker', ARRAY[]::text[], 'discovery_worker has no privilege');
SELECT table_privs_are('authority_lookup_attempt', 'anon', ARRAY[]::text[], 'anon has no privilege');

SELECT * FROM finish(true);
ROLLBACK;
