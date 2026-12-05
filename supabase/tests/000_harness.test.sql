BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(14);

-- natural_sort collation
SELECT is(
    (
        SELECT array_agg(v ORDER BY v COLLATE natural_sort)
        FROM unnest('{26,25.10,3,25.2,25}'::text[]) AS t (v)
    ),
    '{3,25,25.2,25.10,26}'::text[],
    'natural_sort orders volume numbers naturally'
);

-- isbn13_is_valid
SELECT is(isbn13_is_valid('9784088820798'), true, 'isbn13_is_valid accepts a good check digit');
SELECT is(isbn13_is_valid('9784088820790'), false, 'isbn13_is_valid rejects a bad check digit');

-- isbn_normalize
SELECT is(isbn_normalize('4-08-882079-7'), '9784088820798', 'isbn_normalize converts a hyphenated ISBN-10');
SELECT is(isbn_normalize('978-4-08-882079-8'), '9784088820798', 'isbn_normalize strips hyphens from an ISBN-13');
SELECT is(
    isbn_normalize('９７８－４－０８－８８２０７９－８'),
    '9784088820798',
    'isbn_normalize folds full-width digits and hyphens'
);
SELECT is(isbn_normalize('408882072X'), '9784088820729', 'isbn_normalize converts an ISBN-10 ending in X');
SELECT throws_ok(
    $$ SELECT isbn_normalize('4088820790') $$,
    '22023',
    NULL,
    'isbn_normalize rejects an ISBN-10 with a bad check digit'
);

-- katakana_text domain
SELECT lives_ok($$ SELECT 'カタカナ'::katakana_text $$, 'katakana_text accepts katakana');
SELECT throws_ok($$ SELECT 'ひらがな'::katakana_text $$, '23514', NULL, 'katakana_text rejects hiragana');

-- update_modified_at trigger function
CREATE TEMPORARY TABLE harness_audit (
    id integer PRIMARY KEY,
    modified_at timestamptz NOT NULL DEFAULT '2000-01-01'
);
CREATE TRIGGER harness_audit_modified_at
BEFORE UPDATE ON harness_audit
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();
INSERT INTO harness_audit (id) VALUES (1);
UPDATE harness_audit SET id = 1 WHERE id = 1;
SELECT cmp_ok(
    (SELECT modified_at FROM harness_audit WHERE id = 1),
    '>',
    '2000-01-01'::timestamptz,
    'update_modified_at refreshes modified_at on update'
);

-- ADR-001: every FK is ON DELETE RESTRICT. Covers every later migration too.
SELECT is_empty(
    $$
        SELECT conname FROM pg_constraint
        WHERE
            contype = 'f'
            AND connamespace = 'public'::regnamespace
            AND confdeltype <> 'r'
    $$,
    'Foreign key without RESTRICT fails the run'
);

-- Views must not bypass row-level security: they run with the caller's rights.
SELECT is_empty(
    $$
        SELECT c.relname::text FROM pg_class AS c
        WHERE
            c.relnamespace = 'public'::regnamespace
            AND c.relkind = 'v'
            AND NOT coalesce(c.reloptions @> '{security_invoker=true}', false)
    $$,
    'Views run with the caller''s rights'
);

-- Test isolation: this file leaves nothing behind in public
SELECT is_empty(
    $$
        SELECT c.relname FROM pg_class AS c
        WHERE c.relnamespace = 'public'::regnamespace AND c.relname = 'harness_audit'
    $$,
    'harness fixtures are temporary'
);

SELECT * FROM finish(true);
ROLLBACK;
