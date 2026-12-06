-- naming-rule-followups: 付与's provenance check is named after its column
-- (#38), and content_coverage no longer aliases a column by its old name (#35).
BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(5);

SELECT is_empty(
    $$ SELECT conname FROM pg_constraint WHERE conname = '付与_import_provenance_check' $$,
    'No constraint keeps the name 付与_import_provenance_check'
);
SELECT results_eq(
    $$ SELECT conname::text COLLATE "default" FROM pg_constraint WHERE conrelid = '付与'::regclass AND contype = 'c' AND conname = '付与_出典_check' $$,
    $$ VALUES ('付与_出典_check') $$,
    '付与 has the check constraint 付与_出典_check'
);

INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (9001, '出典テスト', '出典テスト');
INSERT INTO vocabulary (id, name, maintainer, authority_level, role)
VALUES (9001, 'test audience', 'owner', 'personal', '対象利用者');
INSERT INTO 統制語 (id, vocabulary_id, role, label) VALUES (9001, 9001, '対象利用者', '青年');

SELECT throws_ok(
    $$ INSERT INTO 付与 (著作_id, 統制語_id, source) VALUES (9001, 9001, '取込') $$,
    '23514',
    'new row for relation "付与" violates check constraint "付与_出典_check"',
    'A 取込 付与 without 出典 is rejected by 付与_出典_check'
);

SELECT ok(
    pg_get_viewdef('content_coverage'::regclass) !~ 'contents_type_統制語_id',
    'content_coverage no longer names contents_type_統制語_id'
);
-- Review Focus 4: the view keeps its output columns
SELECT results_eq(
    $$ SELECT attname::text COLLATE "default" FROM pg_attribute WHERE attrelid = 'content_coverage'::regclass AND attnum > 0 ORDER BY attnum $$,
    $$ VALUES ('著作_id'), ('language'), ('owned_chapters'), ('owned_whole_works'), ('owned_extras') $$,
    'content_coverage keeps its output columns'
);

SELECT * FROM finish(true);
ROLLBACK;
