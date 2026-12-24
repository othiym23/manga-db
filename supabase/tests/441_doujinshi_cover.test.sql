BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(14);

-- doujinshi-entry (#312) part two: attach_doujinshi_cover (migration
-- 20261224000700; design D18, D21; specs catalog/doujinshi and
-- platform/api-access). One 同人誌, entered by record_doujinshi under op
-- ...0441, takes the covers. Fixtures are in the 44100 block.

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

-- Runs a statement and returns 'ok', or "SQLSTATE" of the error it raises.
CREATE FUNCTION pg_temp.refusal(statement text)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v_state text;
BEGIN
    EXECUTE statement;
    RETURN 'ok';
EXCEPTION
    WHEN OTHERS THEN
        GET STACKED DIAGNOSTICS v_state = RETURNED_SQLSTATE;
        RESET ROLE;
        RETURN v_state;
END;
$$;

-- attach_doujinshi_cover as the signed-in owner (aal2).
CREATE FUNCTION pg_temp.attach(path text, mime text, book integer, op uuid)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    v integer;
BEGIN
    PERFORM set_config('request.jwt.claims', '{"role":"authenticated","aal":"aal2"}', true);
    SET LOCAL ROLE authenticated;
    SELECT attach_doujinshi_cover(path, mime, book, op) INTO v;
    RESET ROLE;
    RETURN v;
END;
$$;

SELECT pg_temp.as_role(
    'authenticated', '{"role":"authenticated","aal":"aal2"}',
    $q$SELECT record_doujinshi('00000000-0000-4000-8000-000000000441',
        '{"title": "表紙の本", "成人指定": "指定なし", "status": "want"}')$q$
);
CREATE TEMP TABLE book AS
SELECT e.同人誌_id AS id FROM doujinshi_entry AS e WHERE e.op_id = '00000000-0000-4000-8000-000000000441';
CREATE TEMP TABLE h AS
SELECT repeat('a', 64) AS a, repeat('b', 64) AS b, repeat('c', 64) AS c;
CREATE TEMP TABLE got (k text PRIMARY KEY, v integer);
GRANT ALL ON book, h, got TO authenticated;

INSERT INTO got
SELECT 'first', pg_temp.attach(b.id || '/' || h.a || '.jpg', 'image/jpeg', NULL, '00000000-0000-4000-8000-000000000441')
FROM book AS b, h;
SELECT is(
    (SELECT (c.image_mime, c.is_main)::text FROM 同人誌_書影 AS c, book AS b WHERE c.同人誌_id = b.id),
    '(image/jpeg,t)',
    'The first cover is main (by op id, image/jpeg)'
);
SELECT is(
    (SELECT c.id FROM 同人誌_書影 AS c, book AS b WHERE c.同人誌_id = b.id), (SELECT v FROM got WHERE k = 'first'),
    'The function returns the cover row''s id'
);

INSERT INTO got
SELECT 'second', pg_temp.attach(b.id || '/' || h.b || '.png', 'image/png', b.id, NULL) FROM book AS b, h;
SELECT is(
    (SELECT array_agg(c.is_main ORDER BY c.id) FROM 同人誌_書影 AS c, book AS b WHERE c.同人誌_id = b.id),
    ARRAY[true, false],
    'A second cover is not main'
);

INSERT INTO got
SELECT 'again', pg_temp.attach(b.id || '/' || h.b || '.png', 'image/png', b.id, NULL) FROM book AS b, h;
SELECT is(
    ARRAY[(SELECT count(*)::integer FROM 同人誌_書影 AS c, book AS b WHERE c.同人誌_id = b.id),
          (SELECT v FROM got WHERE k = 'again') - (SELECT v FROM got WHERE k = 'second')],
    ARRAY[2, 0],
    'Attached twice: one row, the same id back'
);
SELECT is(
    pg_temp.attach((SELECT b.id FROM book AS b) || '/' || (SELECT c FROM h) || '.webp', 'image/webp',
        NULL, '00000000-0000-4000-8000-000000000441'),
    pg_temp.attach((SELECT b.id FROM book AS b) || '/' || (SELECT c FROM h) || '.webp', 'image/webp',
        (SELECT b.id FROM book AS b), NULL),
    'A WebP cover attaches by op id or by id, to the same row'
);

SELECT is(
    pg_temp.refusal(format(
        $q$SELECT pg_temp.attach('%s/%s.jpg', 'image/jpeg', NULL, '00000000-0000-4000-8000-0000000004ff')$q$,
        (SELECT id FROM book), repeat('d', 64))),
    'P0002',
    'An unknown operation id is refused'
);
SELECT is(
    (SELECT count(*)::integer FROM 同人誌_書影 AS c, book AS b WHERE c.同人誌_id = b.id), 3,
    'The refused call wrote nothing'
);
SELECT is(
    ARRAY[
        pg_temp.refusal(format(
            $q$SELECT pg_temp.attach('%s/%s.jpg', 'image/jpeg', %s, '00000000-0000-4000-8000-000000000441')$q$,
            (SELECT id FROM book), repeat('d', 64), (SELECT id FROM book))),
        pg_temp.refusal(format(
            $q$SELECT pg_temp.attach('%s/%s.jpg', 'image/jpeg', NULL, NULL)$q$,
            (SELECT id FROM book), repeat('d', 64)))
    ],
    ARRAY['22023', '22023'],
    'Both targets, or neither, are refused'
);
SELECT is(
    ARRAY[
        pg_temp.refusal(format(
            $q$SELECT pg_temp.attach('%s/%s.jpg', 'image/jpeg', %s, NULL)$q$,
            (SELECT id FROM book) + 1, repeat('d', 64), (SELECT id FROM book))),
        pg_temp.refusal(format(
            $q$SELECT pg_temp.attach('%s/%s.png', 'image/jpeg', %s, NULL)$q$,
            (SELECT id FROM book), repeat('d', 64), (SELECT id FROM book))),
        pg_temp.refusal(format(
            $q$SELECT pg_temp.attach('%s/%s.jpg', 'image/jpeg', %s, NULL)$q$,
            (SELECT id FROM book), repeat('D', 64), (SELECT id FROM book))),
        pg_temp.refusal(format(
            $q$SELECT pg_temp.attach('%s/%s.jpg', 'image/jpeg', %s, NULL)$q$,
            (SELECT id FROM book), repeat('d', 63), (SELECT id FROM book)))
    ],
    ARRAY['22023', '22023', '22023', '22023'],
    'A path for another 同人誌, of another type, or not 64 lower-case hex is refused'
);
SELECT is(
    pg_temp.refusal(format(
        $q$SELECT pg_temp.attach('%s/%s.gif', 'image/gif', %s, NULL)$q$,
        (SELECT id FROM book), repeat('d', 64), (SELECT id FROM book))),
    '22023',
    'A gif is refused'
);
SELECT is(
    pg_temp.refusal(format(
        $q$SELECT pg_temp.attach('%s/%s.jpg', 'image/jpeg', 2147483646, NULL)$q$,
        2147483646, repeat('d', 64))),
    'P0002',
    'A 同人誌 that does not exist is refused'
);
SELECT is(
    ARRAY[
        pg_temp.refusal(format(
            $q$SELECT pg_temp.as_role('anon', '{"role":"anon"}',
                $s$SELECT attach_doujinshi_cover('%s/%s.jpg', 'image/jpeg', %s)$s$)$q$,
            (SELECT id FROM book), repeat('d', 64), (SELECT id FROM book))),
        pg_temp.refusal(format(
            $q$SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}',
                $s$SELECT attach_doujinshi_cover('%s/%s.jpg', 'image/jpeg', %s)$s$)$q$,
            (SELECT id FROM book), repeat('d', 64), (SELECT id FROM book))),
        pg_temp.refusal(format(
            $q$SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal1"}',
                $s$SELECT public.require_second_factor();
                   SELECT attach_doujinshi_cover('%s/%s.jpg', 'image/jpeg', %s)$s$)$q$,
            (SELECT id FROM book), repeat('d', 64), (SELECT id FROM book)))
    ],
    ARRAY['42501', '42501', '42501'],
    'Only the owner attaches covers (anon, discovery_worker, aal1)'
);
SELECT is(
    ARRAY(
        SELECT has_function_privilege(r, 'attach_doujinshi_cover(text, text, integer, uuid)', 'EXECUTE')
        FROM unnest(ARRAY['anon', 'service_role', 'discovery_worker', 'authenticated']) AS r
    ),
    ARRAY[false, false, false, true],
    'grants: attach_doujinshi_cover'
);
SELECT ok(
    obj_description('public."同人誌_書影"'::regclass, 'pg_class') LIKE '%<同人誌_id>/<64 hex sha256%',
    'The table comment states the path rule'
);

SELECT * FROM finish();
ROLLBACK;
