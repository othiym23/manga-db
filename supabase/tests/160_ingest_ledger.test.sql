BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(17);

-- The loader ledger lives in schema ingest, which PostgREST does not expose
-- (spec ingestion/airtable-loaders; design decision 1).

SELECT has_table('ingest', 'load_target', 'ingest.load_target exists');
SELECT has_table('ingest', 'load_source', 'ingest.load_source exists');
SELECT col_is_pk('ingest', 'load_target', ARRAY['target_table', 'target_key'], 'load_target key');
SELECT col_is_pk(
    'ingest', 'load_source',
    ARRAY['source_table', 'source_record', 'target_table', 'part'],
    'load_source key'
);
SELECT fk_ok(
    'ingest', 'load_source', ARRAY['target_table', 'target_key'],
    'ingest', 'load_target', ARRAY['target_table', 'target_key'],
    'load_source references load_target'
);

SELECT col_not_null('ingest', 'load_target', 'from_source', 'from_source is required');
SELECT col_not_null('ingest', 'load_target', 'written', 'written is required');
SELECT col_default_is('ingest', 'load_source', 'part', '', 'part defaults to the empty string');

INSERT INTO ingest.load_target (target_table, target_key, from_source, written)
VALUES ('出版社', '{"id": 1}', '{"name": "x"}', '{"name": "x"}');

SELECT lives_ok(
    $$
        INSERT INTO ingest.load_source (source_table, source_record, target_table, target_key)
        VALUES ('出版社', 'recAAAAAAAAAAAAAA', '出版社', '{"id": 1}')
    $$,
    'a source row with a ledger target is accepted'
);

SELECT throws_ok(
    $$
        INSERT INTO ingest.load_source (source_table, source_record, target_table, target_key)
        VALUES ('出版社', 'recBBBBBBBBBBBBBB', '出版社', '{"id": 2}')
    $$,
    '23503',
    NULL,
    'a source row with no load_target fails the foreign key'
);

SELECT throws_ok(
    $$
        INSERT INTO ingest.load_source (source_table, source_record, target_table, target_key)
        VALUES ('出版社', 'not-a-record-id', '出版社', '{"id": 1}')
    $$,
    '23514',
    NULL,
    'source_record must look like an Airtable record ID'
);

SELECT throws_ok(
    $$
        INSERT INTO ingest.load_target (target_table, target_key, from_source, written)
        VALUES ('', '{"id": 3}', '{}', '{}')
    $$,
    '23514',
    NULL,
    'target_table must not be empty'
);

SELECT throws_ok(
    $$ DELETE FROM ingest.load_target WHERE target_table = '出版社' $$,
    '23503',
    NULL,
    'a target with sources cannot be deleted (RESTRICT)'
);

SELECT ok(NOT has_schema_privilege('anon', 'ingest', 'USAGE'), 'anon has no USAGE on ingest');
SELECT ok(NOT has_schema_privilege('authenticated', 'ingest', 'USAGE'), 'authenticated has no USAGE on ingest');
-- discovery_worker has USAGE since migration 20261213000100, for two
-- functions (180 tests them); it still reads no ledger table.
SELECT ok(
    NOT has_table_privilege('discovery_worker', 'ingest.load_source', 'SELECT')
    AND NOT has_table_privilege('discovery_worker', 'ingest.load_target', 'SELECT'),
    'discovery_worker cannot read the ledger tables'
);
SELECT ok(NOT has_schema_privilege('service_role', 'ingest', 'USAGE'), 'service_role has no USAGE on ingest');

SELECT * FROM finish(true);
ROLLBACK;
