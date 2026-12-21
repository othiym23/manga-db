BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(76);

-- kept-add-actions (migration 20261221000800; spec catalog/collection-model
-- and catalog/volume-drafts; design D1 to D9, D11, D13, D14, D17). 出版社 name
-- variants, the name view, link and create, a kept add's variant, and the
-- backfill; then the actions a kept add offers and the owner's work choices;
-- then apply_add's edition types and without-ISBN branch, make from the book,
-- awaiting NDL, the add warnings and the snapshot views. Fixtures are in the
-- 37000 block.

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

-- Runs a statement and returns "SQLSTATE DETAIL | message" of the error it
-- raises, or 'ok'. The failed statement's writes are rolled back.
CREATE FUNCTION pg_temp.err(statement text)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v_detail text;
    v_message text;
    v_state text;
BEGIN
    EXECUTE statement;
    RETURN 'ok';
EXCEPTION
    WHEN OTHERS THEN
        GET STACKED DIAGNOSTICS
            v_detail = PG_EXCEPTION_DETAIL, v_message = MESSAGE_TEXT, v_state = RETURNED_SQLSTATE;
        RETURN v_state || ' ' || coalesce(v_detail, '') || ' | ' || v_message;
END;
$$;

CREATE FUNCTION pg_temp.worker_keep(
    a integer, reason text, detail text DEFAULT NULL, publishers integer[] DEFAULT NULL,
    record_found jsonb DEFAULT NULL, variant integer DEFAULT NULL
)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM pg_temp.as_role(
        'discovery_worker', '{"role":"discovery_worker"}',
        format(
            'SELECT keep_add(%s, %L, %L, %L, %L, %L)',
            a, reason, detail, publishers, record_found, variant
        )
    );
END;
$$;

-- record_publisher_variant as discovery_worker; the jsonb comes back through
-- a setting, since the worker cannot write a table of the test's.
CREATE FUNCTION pg_temp.worker_record(name text, suggested integer DEFAULT NULL)
RETURNS jsonb
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM pg_temp.as_role(
        'discovery_worker', '{"role":"discovery_worker"}',
        format(
            'SELECT set_config(%L, record_publisher_variant(%L, %L)::text, true)',
            'test.variant', name, suggested
        )
    );
    RETURN current_setting('test.variant')::jsonb;
END;
$$;

-- One of the owner's functions, called as authenticated at aal2; its text
-- result comes back through a setting.
CREATE FUNCTION pg_temp.owner_call(call text)
RETURNS text
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM pg_temp.as_role(
        'authenticated', '{"role":"authenticated","aal":"aal2"}',
        format('SELECT set_config(%L, %s, true)', 'test.owner', call)
    );
    RETURN current_setting('test.owner');
END;
$$;

CREATE TEMP TABLE r (k text PRIMARY KEY, v integer);
CREATE TEMP TABLE res (k text PRIMARY KEY, v text);

CREATE FUNCTION pg_temp.v(key text) RETURNS integer LANGUAGE sql AS $$ SELECT v FROM r WHERE k = key $$;

-- Fixtures: 出版社 37000 角川書店 and 37001 三七出版; adds 37100 to 37106, 37198
-- and 37199.
INSERT INTO 出版社 (id, native_name, english_name) VALUES
(37000, '角川書店', 'Kadokawa Shoten'),
(37001, '三七出版', 'Sanshichi Press');
INSERT INTO shop_add (id, op_id, title) VALUES
(37100, '37000000-0000-4000-8000-000000000100', '待機作品 1'),
(37101, '37000000-0000-4000-8000-000000000101', '待機作品 2'),
(37102, '37000000-0000-4000-8000-000000000102', '待機作品 3'),
(37103, '37000000-0000-4000-8000-000000000103', '新星作品 1'),
(37104, '37000000-0000-4000-8000-000000000104', '後始末 1'),
(37105, '37000000-0000-4000-8000-000000000105', '後始末 2'),
(37106, '37000000-0000-4000-8000-000000000106', '後始末 3'),
(37198, '37000000-0000-4000-8000-000000000198', '補填作品 2'),
(37199, '37000000-0000-4000-8000-000000000199', '補填作品 1');

SELECT is(
    publisher_name_key(' ＫＡＤＯ' || chr(12288) || 'ＫＡＷＡ '),
    'KADOKAWA',
    'publisher_name_key: NFKC, white space (U+3000 included) removed'
);

-- backfill (D13). Run first, before any variant exists, inside a probe that
-- raises its result, so the rows it writes roll back with the probe.
CREATE FUNCTION pg_temp.backfill_probe()
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM pg_temp.worker_keep(
        37199, 'unknown_publisher', 'ＫＡＤＯＫＡＷＡ', NULL,
        '{"title": "補填作品 1", "creators": [], "出版者": "ＫＡＤＯＫＡＷＡ"}'
    );
    -- Kept before shop_add_found existed: the printed name is the detail.
    PERFORM pg_temp.worker_keep(37198, 'unknown_publisher', '新星社');
    PERFORM pg_temp.worker_keep(
        37100, 'ambiguous', 'work unconfirmed', NULL,
        '{"title": "待機作品 1", "creators": [], "出版者": "別名社"}'
    );
    PERFORM _backfill_kept_variants();
    PERFORM _backfill_kept_variants();
    RAISE EXCEPTION USING ERRCODE = 'P0001', MESSAGE = format(
        'variants %s, linked %s, kept variants %s, named %s',
        (SELECT count(*) FROM publisher_variant),
        (SELECT count(*) FROM publisher_variant_link),
        (SELECT count(*) FROM shop_add_kept_variant),
        (
            SELECT string_agg(v.name, ' ' ORDER BY kv.shop_add_id DESC) FROM shop_add_kept_variant AS kv
            INNER JOIN publisher_variant AS v ON kv.variant_id = v.id
        )
    );
END;
$$;
SELECT is(
    pg_temp.err($$ SELECT pg_temp.backfill_probe() $$),
    'P0001  | variants 2, linked 0, kept variants 2, named ＫＡＤＯＫＡＷＡ 新星社',
    'backfill: each unknown_publisher add gets an unlinked variant, from its found 出版者 or else its detail, once'
);

-- variant recorded once
INSERT INTO res VALUES ('rec1', pg_temp.worker_record('ＫＡＤＯＫＡＷＡ')::text);
INSERT INTO res VALUES ('rec2', pg_temp.worker_record('KADOKAWA')::text);
INSERT INTO r SELECT 'K', (v::jsonb ->> 'id')::integer FROM res WHERE k = 'rec1';
SELECT is(
    format(
        '%s %s %s %s',
        (SELECT count(*) FROM publisher_variant WHERE publisher_name_key(name) = 'KADOKAWA'),
        (SELECT v::jsonb -> 'id' FROM res WHERE k = 'rec2') = to_jsonb(pg_temp.v('K')),
        (SELECT v::jsonb ->> 'recorded' FROM res WHERE k = 'rec1'),
        (SELECT v::jsonb ->> 'recorded' FROM res WHERE k = 'rec2')
    ),
    '1 t true false',
    'variant recorded once: 「KADOKAWA」 is the variant 「ＫＡＤＯＫＡＷＡ」, recorded = false'
);

-- suggestion only when unlinked and none
INSERT INTO res VALUES ('sug1', pg_temp.worker_record('KADOKAWA', 37000)::text);
INSERT INTO res VALUES ('sug2', pg_temp.worker_record('ＫＡＤＯＫＡＷＡ', 37001)::text);
SELECT is(
    format(
        '%s %s %s',
        (SELECT v::jsonb ->> 'recorded' FROM res WHERE k = 'sug1'),
        (SELECT v::jsonb ->> 'recorded' FROM res WHERE k = 'sug2'),
        (SELECT array_agg(出版社_id) FROM publisher_variant_suggestion WHERE variant_id = pg_temp.v('K'))
    ),
    'true false {37000}',
    'suggestion only when unlinked and none: a second suggestion is ignored'
);

-- name view: unlinked absent
INSERT INTO r SELECT 'U', (pg_temp.worker_record('未知出版', 37000) ->> 'id')::integer;
SELECT is_empty(
    $$ SELECT * FROM publisher_name WHERE name IN ('未知出版', 'ＫＡＤＯＫＡＷＡ') $$,
    'name view: unlinked absent (variants suggesting 角川書店 match nothing)'
);

-- Adds waiting on K: two kept unknown_publisher, one kept ambiguous naming it.
DO $$
BEGIN
    PERFORM pg_temp.worker_keep(37100, 'unknown_publisher', 'ＫＡＤＯＫＡＷＡ', NULL, NULL, pg_temp.v('K'));
    PERFORM pg_temp.worker_keep(37101, 'unknown_publisher', 'ＫＡＤＯＫＡＷＡ', NULL, NULL, pg_temp.v('K'));
    PERFORM pg_temp.worker_keep(37102, 'ambiguous', 'work unconfirmed', NULL, NULL, pg_temp.v('K'));
END
$$;

-- link clears suggestion
INSERT INTO res VALUES ('link1', pg_temp.owner_call(format('link_publisher_variant(%s, 37000)', pg_temp.v('K'))));
SELECT is(
    format(
        '%s %s %s',
        (SELECT v FROM res WHERE k = 'link1'),
        (SELECT 出版社_id FROM publisher_variant_link WHERE variant_id = pg_temp.v('K')),
        (SELECT count(*) FROM publisher_variant_suggestion WHERE variant_id = pg_temp.v('K'))
    ),
    'linked 37000 0',
    'link clears suggestion: linked to 37000, no suggestion, returns linked'
);

-- link queues waiting adds
SELECT results_eq(
    $$ SELECT shop_add_id, state FROM shop_add_state WHERE shop_add_id IN (37100, 37101, 37102) ORDER BY 1 $$,
    $$ VALUES (37100, 'queued'), (37101, 'queued'), (37102, 'kept') $$,
    'link queues waiting adds: both unknown_publisher adds are queued; an ambiguous add stays kept'
);

-- name view: linked variant
SELECT results_eq(
    $$ SELECT name, kind FROM publisher_name WHERE 出版社_id = 37000 ORDER BY kind, name $$,
    $$ VALUES ('角川書店'::text, 'native'::text), ('ＫＡＤＯＫＡＷＡ', 'variant') $$,
    'name view: linked variant (角川書店 native, ＫＡＤＯＫＡＷＡ variant)'
);

SELECT is(
    format(
        '%s %s',
        pg_temp.worker_record('KADOKAWA', 37001) ->> 'recorded',
        (SELECT count(*) FROM publisher_variant_suggestion WHERE variant_id = pg_temp.v('K'))
    ),
    'false 0',
    'suggestion only when unlinked and none: a suggestion for a linked variant is ignored'
);

-- link twice
INSERT INTO res SELECT 'xmin', xmin::text FROM publisher_variant_link WHERE variant_id = pg_temp.v('K');
-- Each call is its own statement: a statement's subqueries see the snapshot
-- taken before the functions it calls write.
INSERT INTO res VALUES ('link2', pg_temp.owner_call(format('link_publisher_variant(%s, 37000)', pg_temp.v('K'))));
SELECT is(
    format(
        '%s %s',
        (SELECT v FROM res WHERE k = 'link2'),
        (SELECT xmin::text FROM publisher_variant_link WHERE variant_id = pg_temp.v('K'))
        = (SELECT v FROM res WHERE k = 'xmin')
    ),
    'linked t',
    'link twice: returns linked and writes nothing'
);

-- relink refused
SELECT is(
    format(
        '%s %s',
        left(pg_temp.err(format(
            $q$ SELECT pg_temp.owner_call('link_publisher_variant(%s, 37001)') $q$, pg_temp.v('K')
        )), 5),
        (SELECT 出版社_id FROM publisher_variant_link WHERE variant_id = pg_temp.v('K'))
    ),
    '55000 37000',
    'relink refused: 55000, still linked to 37000'
);

-- link then keep_add again (F11): the worker's lookup raced the link and kept
-- the add again naming the now linked variant; a repeated link queues it.
DO $$
BEGIN
    PERFORM pg_temp.worker_keep(37100, 'unknown_publisher', 'ＫＡＤＯＫＡＷＡ', NULL, NULL, pg_temp.v('K'));
END
$$;
INSERT INTO res SELECT 'rekept', format(
    '%s %s',
    (SELECT state FROM shop_add_state WHERE shop_add_id = 37100),
    (SELECT variant_id = pg_temp.v('K') FROM shop_add_kept_variant WHERE shop_add_id = 37100)
);
INSERT INTO res VALUES ('link3', pg_temp.owner_call(format('link_publisher_variant(%s, 37000)', pg_temp.v('K'))));
SELECT is(
    format(
        '%s %s %s %s %s',
        (SELECT v FROM res WHERE k = 'rekept'),
        (SELECT v FROM res WHERE k = 'link3'),
        (SELECT state FROM shop_add_state WHERE shop_add_id = 37100),
        (SELECT xmin::text FROM publisher_variant_link WHERE variant_id = pg_temp.v('K'))
        = (SELECT v FROM res WHERE k = 'xmin'),
        (SELECT 出版社_id FROM publisher_variant_link WHERE variant_id = pg_temp.v('K'))
    ),
    'kept t linked queued t 37000',
    'link then keep_add again: kept with its variant; linking again queues it, the link untouched'
);

SELECT is(
    format(
        '%s %s',
        left(pg_temp.err($$ SELECT pg_temp.owner_call('link_publisher_variant(-1, 37000)') $$), 5),
        left(pg_temp.err(format(
            $q$ SELECT pg_temp.owner_call('link_publisher_variant(%s, -1)') $q$, pg_temp.v('U')
        )), 5)
    ),
    'P0002 23503',
    'link errors: P0002 for no such variant, 23503 for no such 出版社'
);

-- create and link
INSERT INTO r SELECT 'S', (pg_temp.worker_record('新星社') ->> 'id')::integer;
DO $$
BEGIN
    PERFORM pg_temp.worker_keep(37103, 'unknown_publisher', '新星社', NULL, NULL, pg_temp.v('S'));
END
$$;
INSERT INTO res SELECT 'var103', variant::text FROM shop_add_state WHERE shop_add_id = 37103;
INSERT INTO res VALUES ('create1', pg_temp.owner_call(
    format($q$create_publisher_for_variant(%s, ' 新星社 ', 'Shinseisha')$q$, pg_temp.v('S'))
));
INSERT INTO res VALUES ('create2', pg_temp.owner_call(
    format($q$create_publisher_for_variant(%s, '新星社', 'Shinseisha')$q$, pg_temp.v('S'))
));
SELECT is(
    format(
        '%s %s %s %s %s %s',
        (SELECT v::jsonb FROM res WHERE k = 'var103')
        = jsonb_build_object('id', pg_temp.v('S'), 'name', '新星社', 'suggested', NULL),
        (SELECT v FROM res WHERE k = 'create1'),
        (SELECT v FROM res WHERE k = 'create2'),
        (SELECT count(*) FROM 出版社 WHERE native_name = '新星社' AND english_name = 'Shinseisha'),
        (
            SELECT q.native_name FROM publisher_variant_link AS l
            INNER JOIN 出版社 AS q ON l.出版社_id = q.id WHERE l.variant_id = pg_temp.v('S')
        ),
        (SELECT state FROM shop_add_state WHERE shop_add_id = 37103)
    ),
    't linked linked 1 新星社 queued',
    'create and link: the kept add shows its variant; one 出版社 新星社, the variant linked to it, the add queued; a replay writes nothing'
);

-- create: existing native name links
INSERT INTO r SELECT 'E', (pg_temp.worker_record('カドカワ書店') ->> 'id')::integer;
INSERT INTO r SELECT 'count', count(*) FROM 出版社;
INSERT INTO res VALUES ('create3', pg_temp.owner_call(
    format($q$create_publisher_for_variant(%s, '角川書店', 'Kadokawa')$q$, pg_temp.v('E'))
));
SELECT is(
    format(
        '%s %s %s',
        (SELECT v FROM res WHERE k = 'create3'),
        (SELECT count(*) FROM 出版社) = pg_temp.v('count'),
        (SELECT 出版社_id FROM publisher_variant_link WHERE variant_id = pg_temp.v('E'))
    ),
    'linked t 37000',
    'create: existing native name links (no 出版社 created, linked to 37000)'
);

SELECT is(
    format(
        '%s %s',
        left(pg_temp.err(format(
            $q$ SELECT pg_temp.owner_call('create_publisher_for_variant(%s, ''某社'', ''  '')') $q$,
            pg_temp.v('U')
        )), 5),
        left(pg_temp.err(format(
            $q$ SELECT pg_temp.owner_call('create_publisher_for_variant(%s, '''', ''Some'')') $q$,
            pg_temp.v('U')
        )), 5)
    ),
    '22023 22023',
    'create: empty english name (or native name) is 22023'
);

SELECT is(
    left(pg_temp.err(format(
        $q$ SELECT pg_temp.owner_call('create_publisher_for_variant(%s, ''別の社'', ''Other'')') $q$,
        pg_temp.v('K')
    )), 5),
    '55000',
    'create: a variant linked elsewhere is refused (55000)'
);

-- worker cannot link or create
SELECT is(
    ARRAY[
        left(pg_temp.err(format(
            $q$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}',
                'SELECT link_publisher_variant(%s, 37000)') $q$, pg_temp.v('U')
        )), 5),
        left(pg_temp.err(format(
            $q$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}',
                'SELECT create_publisher_for_variant(%s, ''未知出版'', ''Unknown'')') $q$, pg_temp.v('U')
        )), 5),
        left(pg_temp.err(
            $q$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}',
                $s$ INSERT INTO 出版社 (native_name, english_name) VALUES ('未知出版', 'Unknown') $s$) $q$
        ), 5)
    ],
    ARRAY['42501', '42501', '42501'],
    'worker cannot link or create: both owner functions and INSERT INTO 出版社 are 42501'
);

-- owner cannot write variant tables
SELECT is(
    ARRAY(
        SELECT left(pg_temp.err(format(
            $q$ SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}', %L) $q$,
            s
        )), 5)
        FROM unnest(ARRAY[
            $s$ INSERT INTO publisher_variant (name) VALUES ('手書き') $s$,
            format('INSERT INTO publisher_variant_link (variant_id, 出版社_id) VALUES (%s, 37000)', pg_temp.v('U')),
            format('INSERT INTO publisher_variant_suggestion (variant_id, 出版社_id) VALUES (%s, 37001)', pg_temp.v('E')),
            format('INSERT INTO shop_add_kept_variant (shop_add_id, variant_id) VALUES (37102, %s)', pg_temp.v('U')),
            $s$ SELECT record_publisher_variant('手書き') $s$
        ]) WITH ORDINALITY AS t (s, n)
        ORDER BY n
    ),
    ARRAY['42501', '42501', '42501', '42501', '42501'],
    'owner cannot write variant tables (each INSERT and record_publisher_variant are 42501)'
);

SELECT is_empty(
    $$
        SELECT f || ' ' || r
        FROM
            unnest(ARRAY[
                'clear_kept(integer)', '_link_variant(integer, integer)', '_backfill_kept_variants()',
                '_warn_add(integer, text, text)'
            ]) AS f,
            unnest(ARRAY['anon', 'authenticated', 'discovery_worker', 'service_role']) AS r
        WHERE has_function_privilege(r, f::regprocedure, 'EXECUTE')
    $$,
    'internal functions: no API role may execute them'
);

-- retry/withdraw/choose clear the kept variant
DO $$
BEGIN
    PERFORM pg_temp.worker_keep(37104, 'unknown_publisher', '未知出版', NULL, NULL, pg_temp.v('U'));
    PERFORM pg_temp.worker_keep(37105, 'unknown_publisher', '未知出版', NULL, NULL, pg_temp.v('U'));
    PERFORM pg_temp.worker_keep(37106, 'ambiguous', '2 publishers', ARRAY[37000, 37001], NULL, pg_temp.v('U'));
END
$$;
INSERT INTO res SELECT 'var104', variant::text FROM shop_add_state WHERE shop_add_id = 37104;
INSERT INTO res VALUES
('retry', pg_temp.owner_call($$retry_add('37000000-0000-4000-8000-000000000104')$$)),
('withdraw', pg_temp.owner_call($$withdraw_add('37000000-0000-4000-8000-000000000105')$$)),
('choose', pg_temp.owner_call($$choose_add_publisher('37000000-0000-4000-8000-000000000106', 37001)$$));
SELECT is(
    format(
        '%s %s %s %s %s',
        (SELECT v::jsonb FROM res WHERE k = 'var104') = jsonb_build_object(
            'id', pg_temp.v('U'), 'name', '未知出版',
            'suggested', jsonb_build_object('出版社_id', 37000, 'native_name', '角川書店')
        ),
        (SELECT v FROM res WHERE k = 'retry'),
        (SELECT v FROM res WHERE k = 'withdraw'),
        (SELECT v FROM res WHERE k = 'choose'),
        (SELECT count(*) FROM shop_add_kept_variant WHERE shop_add_id IN (37104, 37105, 37106))
    ),
    't queued withdrawn queued 0',
    'retry/withdraw/choose clear the kept variant (which shop_add_state showed, with its suggestion)'
);

INSERT INTO res SELECT 'kv102', count(*)::text FROM shop_add_kept_variant WHERE shop_add_id = 37102;
DO $$ BEGIN PERFORM pg_temp.worker_keep(37102, 'ambiguous', 'work unconfirmed'); END $$;
SELECT is(
    format(
        '%s %s',
        (SELECT v FROM res WHERE k = 'kv102'),
        (SELECT count(*) FROM shop_add_kept_variant WHERE shop_add_id = 37102)
    ),
    '1 0',
    'keep_add without a variant deletes the add''s kept variant row'
);

-- Blank is any white space, U+3000 and tabs included (review-1 Minor 4).
SELECT is(
    ARRAY[
        left(pg_temp.err($$ SELECT pg_temp.worker_record('   ') $$), 5),
        left(pg_temp.err(format('SELECT pg_temp.worker_record(%L)', chr(12288) || chr(12288))), 5),
        left(pg_temp.err(format('SELECT pg_temp.worker_record(%L)', chr(9) || ' ' || chr(12288))), 5),
        left(pg_temp.err(format('SELECT pg_temp.owner_call(%L)', format(
            'create_publisher_for_variant(%s, %L, %L)', pg_temp.v('U'), chr(12288), 'Blank'
        ))), 5),
        left(pg_temp.err(format('SELECT pg_temp.owner_call(%L)', format(
            'create_publisher_for_variant(%s, %L, %L)', pg_temp.v('U'), '某社', chr(12288) || chr(9)
        ))), 5),
        left(pg_temp.err(format('INSERT INTO publisher_variant (name) VALUES (%L)', chr(12288))), 5)
    ],
    ARRAY['22023', '22023', '22023', '22023', '22023', '23514'],
    'blank names: spaces, U+3000 and tabs are refused by record and create (22023) and by the CHECK (23514)'
);

-- Work choices and offers (D5; spec catalog/volume-drafts, "The owner settles
-- a kept add"). Fixtures: 著作 37210 (ja 表現形 37220) and 37211 (en only);
-- adds 37201 (9784, several works), 37202 (9784, edition 新装版) and 37203
-- (9798, not_found).
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES
(37210, '版試験', '版試験'),
(37211, '英語版試験', '英語版試験');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント) VALUES
(37220, 37210, 'ja', true, '版試験. ja'),
(37221, 37211, 'en', true, '英語版試験. en');
INSERT INTO shop_add (id, op_id, isbn) VALUES
(37201, '37000000-0000-4000-8000-000000000201', '9784037200015'),
(37202, '37000000-0000-4000-8000-000000000202', '9784037200046'),
(37203, '37000000-0000-4000-8000-000000000203', '9798037200029');
DO $$
BEGIN
    PERFORM pg_temp.worker_keep(37201, 'ambiguous', 'several works');
    PERFORM pg_temp.worker_keep(37202, 'ambiguous', 'edition 新装版');
    PERFORM pg_temp.worker_keep(37203, 'not_found');
END
$$;

-- offers: one per detail the worker keeps with (adds.py; test_offers.py
-- checks the worker raises no other).
SELECT is(kept_add_offers('not_found', NULL), '{make}', 'offers: not_found');
SELECT is(kept_add_offers('not_found', 'unreadable reply'), '{make}', 'offers: not_found, unreadable reply');
-- kept-add-new-work (20261222000100) adds new to the four one-record keeps.
SELECT is(kept_add_offers('ambiguous', 'several works'), '{make,separate,new}', 'offers: several works');
SELECT is(kept_add_offers('ambiguous', 'no volume'), '{make,separate,new}', 'offers: no volume');
SELECT is(kept_add_offers('ambiguous', 'work unconfirmed'), '{make,separate,new}', 'offers: work unconfirmed');
SELECT is(kept_add_offers('ambiguous', 'volume unclear'), '{make,new}', 'offers: volume unclear');
SELECT is(kept_add_offers('ambiguous', '3 records'), '{make}', 'offers: 3 records');
SELECT is(kept_add_offers('ambiguous', 'spin-off: 外伝'), '{separate}', 'offers: spin-off');
SELECT is(
    ARRAY(
        SELECT array_to_string(kept_add_offers('ambiguous', 'edition ' || t), ',')
        FROM unnest(ARRAY['新装版', '文庫版', '完全版', '愛蔵版', '合本']) AS t
    ),
    ARRAY['run', 'run', 'run', 'run', ''],
    'offers: edition 新装版, 文庫版, 完全版 and 愛蔵版 offer a run; 合本 does not'
);
SELECT is(kept_add_offers('unknown_publisher', '新星社'), '{link}', 'offers: unknown_publisher');
SELECT is(kept_add_offers('ambiguous', '2 publishers'), '{choose}', 'offers: 2 publishers');
SELECT is(kept_add_offers('title_only', NULL), '{}', 'offers: title_only offers nothing');
SELECT is(
    kept_add_offers('ambiguous', 'volume exists without ISBN'), '{}',
    'offers: volume exists without ISBN offers nothing'
);

-- offers 9798 drops make
SELECT results_eq(
    $$ SELECT shop_add_id, offers FROM shop_add_state WHERE shop_add_id IN (37201, 37203) ORDER BY 1 $$,
    $$ VALUES (37201, '{make,separate,new}'::text[]), (37203, '{}') $$,
    'offers 9798 drops make: shop_add_state offers make for a 9784 add only'
);

-- separate refused for edition detail
SELECT is(
    left(pg_temp.err(
        $$ SELECT pg_temp.owner_call($c$choose_add_separate_work('37000000-0000-4000-8000-000000000202')$c$) $$
    ), 5),
    '22023',
    'separate refused for edition detail (22023)'
);

-- separate work
INSERT INTO res VALUES ('sep1', pg_temp.owner_call(
    $$choose_add_separate_work('37000000-0000-4000-8000-000000000201')$$
));
SELECT is(
    format(
        '%s %s %s %s',
        (SELECT v FROM res WHERE k = 'sep1'),
        (SELECT count(*) FROM shop_add_separate_work WHERE shop_add_id = 37201),
        (SELECT state FROM shop_add_state WHERE shop_add_id = 37201),
        (SELECT work_choice FROM shop_add_state WHERE shop_add_id = 37201)
    ),
    'queued 1 queued {"kind": "separate"}',
    'separate work: returns queued, the row exists, the add is queued and shows its choice'
);

-- separate twice
INSERT INTO res SELECT 'sepxmin', xmin::text FROM shop_add_separate_work WHERE shop_add_id = 37201;
INSERT INTO res VALUES ('sep2', pg_temp.owner_call(
    $$choose_add_separate_work('37000000-0000-4000-8000-000000000201')$$
));
SELECT is(
    format(
        '%s %s',
        (SELECT v FROM res WHERE k = 'sep2'),
        (SELECT xmin::text FROM shop_add_separate_work WHERE shop_add_id = 37201)
        = (SELECT v FROM res WHERE k = 'sepxmin')
    ),
    'queued t',
    'separate twice: queued, and no write'
);

-- run: wrong type, and the other refusals
SELECT is(
    ARRAY(
        SELECT left(pg_temp.err(format('SELECT pg_temp.owner_call(%L)', c)), 5)
        FROM unnest(ARRAY[
            $c$file_add_under_run('37000000-0000-4000-8000-000000000202', 37210, '文庫版')$c$,
            $c$file_add_under_run('37000000-0000-4000-8000-000000000202', 37211, '新装版')$c$,
            $c$file_add_under_run('37000000-0000-4000-8000-000000000202', -1, '新装版')$c$,
            format(
                $c$file_add_under_run('37000000-0000-4000-8000-000000000202', 37210, '新装版', %L)$c$,
                chr(12288)
            ),
            $c$file_add_under_run('37000000-0000-4000-8000-000000000203', 37210, '新装版')$c$,
            $c$file_add_under_run('37000000-0000-4000-8000-000000000201', 37210, '新装版')$c$,
            $c$file_add_under_run('37000000-0000-4000-8000-000000000999', 37210, '新装版')$c$
        ]) WITH ORDINALITY AS t (c, n)
        ORDER BY n
    ),
    ARRAY['22023', '22023', '23503', '22023', '22023', '55000', 'P0002'],
    'run: wrong type 22023; also no ja 表現形 22023, no 著作 23503, a blank 巻次 22023, a reason with no run 22023, a queued add 55000, no add P0002'
);

-- run: existing
INSERT INTO res VALUES ('run1', pg_temp.owner_call(
    $$file_add_under_run('37000000-0000-4000-8000-000000000202', 37210, '新装版')$$
));
INSERT INTO res SELECT 'runxmin', xmin::text FROM shop_add_run_choice WHERE shop_add_id = 37202;
INSERT INTO res VALUES ('run2', pg_temp.owner_call(
    $$file_add_under_run('37000000-0000-4000-8000-000000000202', 37210, '新装版')$$
));
SELECT is(
    format(
        '%s %s %s %s %s %s %s',
        (SELECT v FROM res WHERE k = 'run1'),
        (SELECT 著作_id || ' ' || edition_type FROM shop_add_run_choice WHERE shop_add_id = 37202),
        (SELECT count(*) FROM shop_add_run_volume WHERE shop_add_id = 37202),
        (SELECT state FROM shop_add_state WHERE shop_add_id = 37202),
        (SELECT work_choice FROM shop_add_state WHERE shop_add_id = 37202)
        = jsonb_build_object('kind', 'run', '著作_id', 37210, 'edition_type', '新装版', '巻次', NULL),
        (SELECT v FROM res WHERE k = 'run2'),
        (SELECT xmin::text FROM shop_add_run_choice WHERE shop_add_id = 37202)
        = (SELECT v FROM res WHERE k = 'runxmin')
    ),
    'queued 37210 新装版 0 queued t queued t',
    'run: existing: the choice, no 巻次, queued and shown; the same choice again is queued with no write'
);

-- run with 巻次
DO $$ BEGIN PERFORM pg_temp.worker_keep(37202, 'ambiguous', 'edition 新装版'); END $$;
INSERT INTO res VALUES ('run3', pg_temp.owner_call(
    format(
        $c$file_add_under_run('37000000-0000-4000-8000-000000000202', 37210, '新装版', %L)$c$,
        chr(12288) || '２ '
    )
));
SELECT is(
    format(
        '%s %s %s',
        (SELECT v FROM res WHERE k = 'run3'),
        (SELECT 巻次 FROM shop_add_run_volume WHERE shop_add_id = 37202),
        (SELECT work_choice ->> '巻次' FROM shop_add_state WHERE shop_add_id = 37202)
    ),
    'queued 2 2',
    'run with 巻次: 「　２ 」 is stored as 2 (NFKC, trimmed: review-2 Minor 2), and shown'
);

-- run then separate
DO $$ BEGIN PERFORM pg_temp.worker_keep(37202, 'ambiguous', 'several works'); END $$;
INSERT INTO res VALUES ('sep3', pg_temp.owner_call(
    $$choose_add_separate_work('37000000-0000-4000-8000-000000000202')$$
));
SELECT is(
    format(
        '%s %s %s %s',
        (SELECT v FROM res WHERE k = 'sep3'),
        (SELECT count(*) FROM shop_add_run_choice WHERE shop_add_id = 37202),
        (SELECT count(*) FROM shop_add_run_volume WHERE shop_add_id = 37202),
        (SELECT count(*) FROM shop_add_separate_work WHERE shop_add_id = 37202)
    ),
    'queued 0 0 1',
    'run then separate: the run rows are gone, the separate row is there'
);

-- owner only
SELECT is(
    ARRAY[
        left(pg_temp.err(
            $q$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}',
                $s$ SELECT choose_add_separate_work('37000000-0000-4000-8000-000000000203') $s$) $q$
        ), 5),
        left(pg_temp.err(
            $q$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}',
                $s$ SELECT file_add_under_run('37000000-0000-4000-8000-000000000203', 37210, '新装版') $s$) $q$
        ), 5)
    ],
    ARRAY['42501', '42501'],
    'owner only: discovery_worker cannot choose a separate work or a run (42501)'
);

SELECT is(kept_add_offers('already_tracked', NULL), '{}', 'offers: already_tracked (apply_add''s own keep) offers nothing');

--
-- Part 3 (D6 to D9, D11, D17; spec catalog/volume-drafts): apply_add's
-- edition types and its without-ISBN branch, make from the book, awaiting NDL,
-- the add warnings, and the snapshot views. Fixtures: 出版社 37002 秋田書店;
-- シリーズ 37305 and 37306 (角川書店), 37307 (三七出版), 37308 (秋田書店);
--   著作 37310 (ja 表現形 37320, followed): 単行本 巻 1 (体現形 37340,
--     角川書店, シリーズ 37306, 2025-01-01, a shelved copy), 巻 4 (37341,
--     角川書店, シリーズ 37305, 2025-06-01), 巻 5 (37345, 三七出版, シリーズ
--     37307, 2025-09-01, the latest); a 新装版 run of 巻 1 (37348, 角川書店,
--     シリーズ 37306, 2025-08-01: 角川書店's latest, but not a 単行本) and 2;
--   著作 37311 (ja 表現形 37321, 単行本 only): 巻 1 (37342), and ISBN-less
--     通常版 体現形 on 巻 2 (37343, 三七出版, シリーズ 37307, a want copy),
--     巻 3 (37344, 角川書店, a want copy) and 巻 5 (37346 and 37347);
--   著作 37312 (ja 表現形 37322): 巻 1 to 5, each with one ISBN-less 体現形
--     (37361 to 37365) and one copy: want, shelved, duplicate, boxed, want.
-- 購入 37395 bought adds 37401 (¥700), 37424 (¥600), 37425 (¥500), 37411
-- (¥650) and 37427 (¥550).
--

-- apply_add as discovery_worker; its result comes back through a setting.
CREATE FUNCTION pg_temp.worker_apply(a integer, v jsonb DEFAULT NULL)
RETURNS integer
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM pg_temp.as_role(
        'discovery_worker', '{"role":"discovery_worker"}',
        format(
            'SELECT set_config(%L, coalesce(apply_add(%s, %L::jsonb)::text, %L), true)',
            'test.result', a, v, ''
        )
    );
    RETURN nullif(current_setting('test.result'), '')::integer;
END;
$$;

CREATE FUNCTION pg_temp.worker(statement text)
RETURNS void
LANGUAGE sql
AS $$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}', statement) $$;

CREATE FUNCTION pg_temp.make(a integer, work integer, volume text, publisher integer)
RETURNS text
LANGUAGE sql
AS $$
    SELECT pg_temp.owner_call(format(
        'make_add_from_book(%L, %s, %L, %s)',
        (SELECT op_id FROM shop_add WHERE id = a), work, volume, publisher
    ))
$$;

-- The 体現形 an add was added with.
CREATE FUNCTION pg_temp.release_of(a integer)
RETURNS integer
LANGUAGE sql
AS $$
    SELECT c.体現形_id FROM shop_add_added AS d INNER JOIN 個別資料 AS c ON d.個別資料_id = c.id
    WHERE d.shop_add_id = a
$$;

INSERT INTO 出版社 (id, native_name, english_name) VALUES (37002, '秋田書店', 'Akita Shoten');
INSERT INTO シリーズ (id, 出版社_id, name) VALUES
(37305, 37000, '角川コミックス'),
(37306, 37000, '角川文庫'),
(37307, 37001, '三七コミックス'),
(37308, 37002, '少年チャンピオン・コミックス');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES
(37310, '作り方', '作り方'),
(37311, '別作品', '別作品'),
(37312, '無番作品', '無番作品');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント) VALUES
(37320, 37310, 'ja', true, '作り方. ja'),
(37321, 37311, 'ja', true, '別作品. ja'),
(37322, 37312, 'ja', true, '無番作品. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES
(37320, '単行本'), (37320, '新装版'), (37321, '単行本'), (37322, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(37330, 37320, '単行本', '1'),
(37331, 37320, '単行本', '4'),
(37332, 37320, '単行本', '5'),
(37333, 37320, '新装版', '1'),
(37334, 37320, '新装版', '2'),
(37335, 37321, '単行本', '1'),
(37336, 37321, '単行本', '2'),
(37337, 37321, '単行本', '3'),
(37338, 37321, '単行本', '5'),
(37371, 37322, '単行本', '1'),
(37372, 37322, '単行本', '2'),
(37373, 37322, '単行本', '3'),
(37374, 37322, '単行本', '4'),
(37375, 37322, '単行本', '5');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示, release_date) VALUES
(37340, 37330, '冊子', '9784037300012', 37000, '通常版', '2025-01-01'),
(37341, 37331, '冊子', '9784037300029', 37000, '通常版', '2025-06-01'),
(37345, 37332, '冊子', '9784037300036', 37001, '通常版', '2025-09-01'),
(37348, 37333, '冊子', '9784037300050', 37000, '通常版', '2025-08-01'),
(37342, 37335, '冊子', '9784037300043', 37000, '通常版', NULL),
(37343, 37336, '冊子', NULL, 37001, '通常版', NULL),
(37344, 37337, '冊子', NULL, 37000, '通常版', NULL),
(37346, 37338, '冊子', NULL, 37000, '通常版', NULL),
(37347, 37338, '冊子', NULL, 37001, '通常版', NULL),
(37361, 37371, '冊子', NULL, 37000, '通常版', NULL),
(37362, 37372, '冊子', NULL, 37000, '通常版', NULL),
(37363, 37373, '冊子', NULL, 37000, '通常版', NULL),
(37364, 37374, '冊子', NULL, 37000, '通常版', NULL),
(37365, 37375, '冊子', NULL, 37000, '通常版', NULL);
INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES
(37340, 37306), (37341, 37305), (37345, 37307), (37348, 37306), (37343, 37307);
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(37350, 37340, 'shelved'),
(37353, 37343, 'want'),
(37354, 37344, 'want'),
(37451, 37361, 'want'),
(37452, 37362, 'shelved'),
(37453, 37363, 'duplicate'),
(37454, 37364, 'boxed'),
(37455, 37365, 'want');
INSERT INTO 小売店 (id, english_name) VALUES (37390, '作り方書店');
INSERT INTO 購入 (id, 小売店_id, purchased_at, currency) VALUES (37395, 37390, '2026-12-20 10:00+09', 'jpy');
INSERT INTO purchase_line (id, 購入_id, currency, line_number, price) VALUES
(37380, 37395, 'jpy', 1, 700),
(37381, 37395, 'jpy', 2, 600),
(37382, 37395, 'jpy', 3, 500),
(37383, 37395, 'jpy', 4, 650),
(37384, 37395, 'jpy', 5, 550);
INSERT INTO shop_add (id, op_id, isbn, copy_status) VALUES
(37401, '37000000-0000-4000-8000-000000000401', '9784037300104', 'want'),
(37402, '37000000-0000-4000-8000-000000000402', '9784037300111', 'research'),
(37403, '37000000-0000-4000-8000-000000000403', '9784037300128', 'want'),
(37404, '37000000-0000-4000-8000-000000000404', '9798037300019', 'want'),
(37405, '37000000-0000-4000-8000-000000000405', '9784037300135', 'want'),
(37406, '37000000-0000-4000-8000-000000000406', '9784037300012', 'want'),
(37411, '37000000-0000-4000-8000-000000000411', '9784037300142', 'want'),
(37412, '37000000-0000-4000-8000-000000000412', '9784037300159', 'want'),
(37413, '37000000-0000-4000-8000-000000000413', '9784037300166', 'want'),
(37421, '37000000-0000-4000-8000-000000000421', '9784037300203', 'want'),
(37422, '37000000-0000-4000-8000-000000000422', '9784037300210', 'want'),
(37423, '37000000-0000-4000-8000-000000000423', '9784037300227', 'want'),
(37424, '37000000-0000-4000-8000-000000000424', '9784037300234', 'want'),
(37425, '37000000-0000-4000-8000-000000000425', '9784037300241', 'want'),
(37426, '37000000-0000-4000-8000-000000000426', '9784037300258', 'want'),
(37427, '37000000-0000-4000-8000-000000000427', '9784037300227', 'want'),
(37431, '37000000-0000-4000-8000-000000000431', '9784037300265', 'want'),
(37432, '37000000-0000-4000-8000-000000000432', '9784037300272', 'want');
INSERT INTO shop_add_purchase (shop_add_id, purchase_line_id) VALUES
(37401, 37380), (37424, 37381), (37425, 37382), (37411, 37383), (37427, 37384);
DO $$
BEGIN
    PERFORM pg_temp.worker_keep(37401, 'not_found');
    PERFORM pg_temp.worker_keep(37402, 'ambiguous', 'several works');
    PERFORM pg_temp.worker_keep(37403, 'not_found');
    PERFORM pg_temp.worker_keep(37404, 'not_found');
    -- A not_found add naming a variant: apply_add's retry clears it (F10).
    PERFORM pg_temp.worker_keep(37405, 'not_found', NULL, NULL, NULL, pg_temp.v('U'));
    PERFORM pg_temp.worker_keep(37406, 'not_found');
    PERFORM pg_temp.worker_keep(37411, 'not_found');
    PERFORM pg_temp.worker_keep(37412, 'not_found');
    PERFORM pg_temp.worker_keep(37413, 'not_found');
END
$$;

-- edition run: existing
INSERT INTO r SELECT 'tankobon', count(*) FROM 巻 WHERE 表現形_id = 37320 AND edition_type = '単行本';
INSERT INTO r SELECT 'run_copy', pg_temp.worker_apply(37431, jsonb_build_object(
    '著作_id', 37310, '巻次', '3', 'edition_type', '新装版', '出版社_id', 37000,
    '出版者', NULL, 'release_date', NULL, 'シリーズ_id', NULL
));
SELECT is(
    format(
        '%s %s',
        (
            SELECT k.edition_type || ' ' || k.巻次 FROM 体現形 AS t INNER JOIN 巻 AS k ON t.巻_id = k.id
            WHERE t.id = pg_temp.release_of(37431)
        ),
        (SELECT count(*) FROM 巻 WHERE 表現形_id = 37320 AND edition_type = '単行本') = pg_temp.v('tankobon')
    ),
    '新装版 3 t',
    'edition run: existing: a 新装版 巻 3 in the 新装版 run of 巻 1 and 2; the 単行本 巻 count is unchanged'
);

-- edition run: new
INSERT INTO r SELECT 'bunko_copy', pg_temp.worker_apply(37432, jsonb_build_object(
    '著作_id', 37311, '巻次', '1', 'edition_type', '文庫版', '出版社_id', 37000,
    '出版者', NULL, 'release_date', NULL, 'シリーズ_id', NULL
));
SELECT is(
    format(
        '%s %s',
        (SELECT count(*) FROM edition_run WHERE 表現形_id = 37321 AND edition_type = '文庫版'),
        (
            SELECT k.edition_type || ' ' || k.巻次 FROM 体現形 AS t INNER JOIN 巻 AS k ON t.巻_id = k.id
            WHERE t.id = pg_temp.release_of(37432)
        )
    ),
    '1 文庫版 1',
    'edition run: new: a 文庫版 run under the 単行本-only 表現形, holding 巻 1 with the add''s 体現形'
);

-- without ISBN: want
INSERT INTO r SELECT 'want_copy', pg_temp.worker_apply(37421, '{"体現形_id": 37361}');
SELECT is(
    format(
        '%s %s %s %s %s',
        (SELECT isbn FROM 体現形 WHERE id = 37361),
        (SELECT count(*) FROM seen_identifier WHERE identifier = '9784037300203'),
        (SELECT count(*) FROM 個別資料 WHERE 体現形_id = 37361),
        (SELECT 個別資料_id FROM shop_add_added WHERE shop_add_id = 37421),
        (SELECT status FROM 個別資料 WHERE id = 37451)
    ),
    '9784037300203 1 1 37451 want',
    'without ISBN: want: the ISBN is set and seen, no copy is made, and the add is added with the want copy'
);

-- without ISBN: shelved, and duplicate only (reading (d))
INSERT INTO r SELECT 'shelved_copy', pg_temp.worker_apply(37422, '{"体現形_id": 37362}');
INSERT INTO r SELECT 'dup_copy', pg_temp.worker_apply(37423, '{"体現形_id": 37363}');
-- A bought add of that ISBN now: the only owned copies are duplicates.
INSERT INTO r SELECT 'dup_bought', pg_temp.worker_apply(37427);
SELECT is(
    format(
        '%s %s %s %s',
        (SELECT isbn FROM 体現形 WHERE id = 37362),
        (SELECT count(*) FROM 個別資料 WHERE 体現形_id = 37362),
        (SELECT status FROM 個別資料 WHERE id = pg_temp.v('shelved_copy')),
        (SELECT 個別資料_id FROM shop_add_added WHERE shop_add_id = 37422) = pg_temp.v('shelved_copy')
    ),
    '9784037300210 2 duplicate t',
    'without ISBN: shelved: a new duplicate copy, which is the add''s'
);
SELECT is(
    format(
        '%s %s %s %s',
        (SELECT count(*) FROM 個別資料 WHERE 体現形_id = 37363),
        (SELECT status FROM 個別資料 WHERE id = pg_temp.v('dup_copy')),
        pg_temp.v('dup_copy') <> 37453,
        (SELECT c.status FROM purchase_item AS i INNER JOIN 個別資料 AS c ON i.個別資料_id = c.id WHERE i.purchase_line_id = 37384)
    ),
    '3 duplicate t duplicate',
    'without ISBN: duplicate only: a 体現形 whose only copy is duplicate gets a new duplicate copy; a bought add of it then is a duplicate on its line (D8)'
);

-- without ISBN: bought, boxed / bought, want
INSERT INTO r SELECT 'boxed_copy', pg_temp.worker_apply(37424, '{"体現形_id": 37364}');
INSERT INTO r SELECT 'bought_want', pg_temp.worker_apply(37425, '{"体現形_id": 37365}');
SELECT is(
    format(
        '%s %s %s %s',
        (SELECT isbn FROM 体現形 WHERE id = 37364),
        (
            SELECT c.status || ' ' || (c.id <> 37454) || ' ' || l.price
            FROM purchase_item AS i
            INNER JOIN 個別資料 AS c ON i.個別資料_id = c.id
            INNER JOIN purchase_line AS l ON i.purchase_line_id = l.id
            WHERE i.purchase_line_id = 37381
        ),
        (SELECT status FROM 個別資料 WHERE id = 37454),
        (SELECT c.体現形_id FROM 個別資料 AS c WHERE c.id = pg_temp.v('boxed_copy'))
    ),
    '9784037300234 duplicate true 600.00 boxed 37364',
    'without ISBN: bought, boxed: the line''s copy is a new duplicate of that 体現形 at ¥600'
);
SELECT is(
    format(
        '%s %s %s',
        pg_temp.v('bought_want'),
        (SELECT status FROM 個別資料 WHERE id = 37455),
        (SELECT 個別資料_id FROM purchase_item WHERE purchase_line_id = 37382)
    ),
    '37455 purchased 37455',
    'without ISBN: bought, want: the want copy becomes purchased on the line'
);

-- without ISBN: ISBN already set
SELECT is(
    left(pg_temp.err($$ SELECT pg_temp.worker_apply(37426, '{"体現形_id": 37340}') $$), 5),
    '22023',
    'without ISBN: ISBN already set: the named 体現形 has an ISBN (22023)'
);

-- make: worker refused
SELECT is(
    left(pg_temp.err($$
        SELECT pg_temp.worker($s$
            SELECT make_add_from_book('37000000-0000-4000-8000-000000000401', 37310, '2', 37000)
        $s$)
    $$), 5),
    '42501',
    'make: worker refused (42501)'
);

-- make: bought
INSERT INTO r SELECT 'volumes', count(*) FROM 巻;
INSERT INTO res VALUES ('make1', pg_temp.make(37401, 37310, '2', 37000));
INSERT INTO r SELECT 'made', pg_temp.release_of(37401);
SELECT is(
    format(
        '%s | %s | %s | %s | %s %s %s',
        (SELECT v FROM res WHERE k = 'make1'),
        (
            SELECT k.edition_type || ' ' || k.巻次 || ' ' || e.id || ' ' || t.isbn || ' ' || t.出版社_id
            || ' ' || t.版表示
            FROM 体現形 AS t
            INNER JOIN 巻 AS k ON t.巻_id = k.id
            INNER JOIN 表現形 AS e ON k.表現形_id = e.id
            WHERE t.id = pg_temp.v('made')
        ),
        (
            SELECT c.status || ' ' || l.price
            FROM purchase_item AS i
            INNER JOIN 個別資料 AS c ON i.個別資料_id = c.id
            INNER JOIN purchase_line AS l ON i.purchase_line_id = l.id
            WHERE i.purchase_line_id = 37380 AND c.体現形_id = pg_temp.v('made')
        ),
        (SELECT state FROM shop_add_state WHERE shop_add_id = 37401),
        (SELECT count(*) FROM 巻) - pg_temp.v('volumes'),
        (SELECT count(*) FROM release_awaiting_ndl WHERE 体現形_id = pg_temp.v('made')),
        (SELECT count(*) FROM seen_identifier WHERE identifier = '9784037300104')
    ),
    'added | 単行本 2 37320 9784037300104 37000 通常版 | purchased 700.00 | added | 1 1 0',
    'make: bought: 巻 2 is made with the ISBN''s 体現形, its copy purchased on the ¥700 line, the add added, awaiting NDL, the ISBN not seen'
);

-- make: research, under another 出版社
INSERT INTO res VALUES ('make2', pg_temp.make(37402, 37310, '3', 37002));
INSERT INTO r SELECT 'research', pg_temp.release_of(37402);
SELECT is(
    format(
        '%s %s %s %s',
        (SELECT v FROM res WHERE k = 'make2'),
        (SELECT k.巻次 FROM 体現形 AS t INNER JOIN 巻 AS k ON t.巻_id = k.id WHERE t.id = pg_temp.v('research')),
        (SELECT c.status FROM shop_add_added AS d INNER JOIN 個別資料 AS c ON d.個別資料_id = c.id WHERE d.shop_add_id = 37402),
        (SELECT isbn FROM 体現形 WHERE id = pg_temp.v('research'))
    ),
    'added 3 research 9784037300111',
    'make: research: a research copy of the add''s ISBN under 巻 3'
);

-- make: series from latest of that 出版社
SELECT is(
    format(
        '%s %s %s',
        (SELECT array_agg(シリーズ_id) FROM 体現形_シリーズ WHERE 体現形_id = pg_temp.v('made')),
        (SELECT count(*) FROM 体現形_シリーズ WHERE 体現形_id = pg_temp.v('research')),
        (SELECT count(*) FROM 体現形_シリーズ_未確認 WHERE 体現形_id = pg_temp.v('research'))
    ),
    '{37305} 0 1',
    'make: series from latest of that 出版社: 角川書店''s latest 単行本 体現形''s シリーズ (37305), not its later 新装版''s (37306); 秋田書店 has none here, so 未確認'
);

-- make: 9798, and make: ISBN taken
SELECT is(
    format(
        '%s %s %s %s',
        left(pg_temp.err($$ SELECT pg_temp.make(37404, 37310, '7', 37000) $$), 5),
        (SELECT state FROM shop_add_state WHERE shop_add_id = 37404),
        left(pg_temp.err($$ SELECT pg_temp.make(37406, 37310, '7', 37000) $$), 5),
        (SELECT state FROM shop_add_state WHERE shop_add_id = 37406)
    ),
    '22023 kept 23505 kept',
    'make: 9798 is 22023 and make: ISBN taken is 23505; both adds are still kept'
);

-- make: replay after the worker added. The add was kept not_found with a
-- variant: apply_add's retry clears the kept rows through clear_kept (F10).
INSERT INTO r SELECT 'worker_added', pg_temp.worker_apply(37405, jsonb_build_object(
    '著作_id', 37310, '巻次', '6', '出版社_id', 37000, '出版者', NULL, 'release_date', NULL,
    'シリーズ_id', NULL
));
INSERT INTO res VALUES ('make_replay', pg_temp.make(37405, 37310, '6', 37000));
SELECT is(
    format(
        '%s %s %s %s',
        pg_temp.v('worker_added') IS NOT NULL,
        (SELECT count(*) FROM shop_add_kept_variant WHERE shop_add_id = 37405),
        (SELECT v FROM res WHERE k = 'make_replay'),
        (SELECT count(*) FROM 体現形 WHERE isbn = '9784037300135')
    ),
    't 0 added 1',
    'make: replay after the worker added: added, still one 体現形 (and the worker''s retry cleared the kept variant)'
);

-- make: full-width 巻次 finds 巻 2 (Review Focus 4)
INSERT INTO r SELECT 'volumes2', count(*) FROM 巻;
INSERT INTO res VALUES ('make_wide', pg_temp.make(37403, 37310, chr(12288) || '２ ', 37000));
SELECT is(
    format(
        '%s %s %s',
        (SELECT v FROM res WHERE k = 'make_wide'),
        (SELECT count(*) FROM 巻) = pg_temp.v('volumes2'),
        (
            SELECT t2.巻_id = t1.巻_id FROM 体現形 AS t1, 体現形 AS t2
            WHERE t1.id = pg_temp.v('made') AND t2.id = pg_temp.release_of(37403)
        )
    ),
    'added t t',
    'make: full-width 巻次 finds 巻 2: 「　２ 」 uses the existing 巻 2'
);

-- make: ISBN-less 体現形 takes the ISBN (Review Focus 6; D17 warning)
INSERT INTO r SELECT 'releases', count(*) FROM 体現形;
INSERT INTO res VALUES ('make_reuse', pg_temp.make(37411, 37311, '2', 37000));
SELECT is(
    format(
        '%s | %s | %s %s %s | %s | %s %s | %s',
        (SELECT v FROM res WHERE k = 'make_reuse'),
        (SELECT count(*) FROM 体現形) = pg_temp.v('releases'),
        (SELECT isbn FROM 体現形 WHERE id = 37343),
        (SELECT 出版社_id FROM 体現形 WHERE id = 37343),
        (SELECT array_agg(シリーズ_id) FROM 体現形_シリーズ WHERE 体現形_id = 37343),
        (
            SELECT c.id || ' ' || c.status FROM purchase_item AS i
            INNER JOIN 個別資料 AS c ON i.個別資料_id = c.id
            WHERE i.purchase_line_id = 37383
        ),
        (SELECT count(*) FROM release_awaiting_ndl WHERE 体現形_id = 37343),
        (SELECT count(*) FROM seen_identifier WHERE identifier = '9784037300142'),
        (SELECT state FROM shop_add_state WHERE shop_add_id = 37411)
    ),
    'added | t | 9784037300142 37001 {37307} | 37353 purchased | 1 0 | added',
    'make: ISBN-less 体現形 takes the ISBN: no 体現形 made; it keeps 三七出版 and its シリーズ; the want copy is purchased on the line; awaiting NDL, not seen'
);
SELECT is(
    format(
        '%s %s %s %s',
        (SELECT count(*) FROM shop_add_warning WHERE shop_add_id = 37411),
        (
            SELECT kind || ' ' || (detail LIKE '%三七出版%' AND detail LIKE '%角川書店%')
            FROM shop_add_warning WHERE shop_add_id = 37411
        ),
        (SELECT jsonb_array_length(warnings) FROM shop_add_state WHERE shop_add_id = 37411),
        (SELECT warnings -> 0 ->> 'detail' FROM shop_add_state WHERE shop_add_id = 37411)
        = (SELECT detail FROM shop_add_warning WHERE shop_add_id = 37411)
    ),
    '1 publisher_differs true 1 t',
    'make: ISBN-less 体現形 takes the ISBN: one publisher_differs warning naming 三七出版 and 角川書店, also in shop_add_state.warnings'
);

-- make: same 出版社 no warning
INSERT INTO res VALUES ('make_same', pg_temp.make(37412, 37311, '3', 37000));
SELECT is(
    format(
        '%s %s %s %s',
        (SELECT v FROM res WHERE k = 'make_same'),
        (SELECT 個別資料_id FROM shop_add_added WHERE shop_add_id = 37412),
        (SELECT count(*) FROM shop_add_warning WHERE shop_add_id = 37412),
        (SELECT warnings FROM shop_add_state WHERE shop_add_id = 37412)
    ),
    'added 37354 0 []',
    'make: same 出版社 no warning: added with the want copy, and no warning'
);

-- make twice: the made add and the reused 体現形's add
INSERT INTO r SELECT 'copies', count(*) FROM 個別資料;
INSERT INTO r SELECT 'releases2', count(*) FROM 体現形;
INSERT INTO res VALUES ('again1', pg_temp.make(37401, 37310, '2', 37000));
INSERT INTO res VALUES ('again2', pg_temp.make(37411, 37311, '2', 37001));
SELECT is(
    format(
        '%s %s %s %s %s %s',
        (SELECT v FROM res WHERE k = 'again1'),
        (SELECT v FROM res WHERE k = 'again2'),
        (SELECT count(*) FROM 体現形 WHERE isbn = '9784037300104'),
        (SELECT count(*) FROM 個別資料) = pg_temp.v('copies'),
        (SELECT count(*) FROM 体現形) = pg_temp.v('releases2'),
        (SELECT count(*) FROM shop_add_warning WHERE shop_add_id = 37411)
    ),
    'added added 1 t t 1',
    'make twice: added, one 体現形 and one copy, and still one warning'
);

-- make: several ISBN-less 体現形
SELECT is(
    format(
        '%s %s',
        left(pg_temp.err($$ SELECT pg_temp.make(37413, 37311, '5', 37000) $$), 5),
        (SELECT state FROM shop_add_state WHERE shop_add_id = 37413)
    ),
    '22023 kept',
    'make: several ISBN-less 体現形 on 巻 5: 22023, the add still kept'
);

-- warning: nobody else writes
SELECT is(
    ARRAY[
        left(pg_temp.err($q$ SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}',
            $s$ INSERT INTO shop_add_warning (shop_add_id, kind, detail) VALUES (37412, 'publisher_differs', 'x') $s$) $q$), 5),
        left(pg_temp.err($q$ SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}',
            $s$ DELETE FROM shop_add_warning $s$) $q$), 5),
        left(pg_temp.err($q$ SELECT pg_temp.worker(
            $s$ SELECT record_add_warning(37412, 'publisher_differs', '角川書店') $s$) $q$), 5),
        left(pg_temp.err($q$ SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}',
            $s$ SELECT record_add_warning(37412, 'publisher_differs', '角川書店') $s$) $q$), 5)
    ],
    ARRAY['42501', '42501', '22023', '42501'],
    'warning: nobody else writes: the owner''s INSERT and DELETE are 42501; the worker''s publisher_differs is 22023; the owner''s record_add_warning is 42501'
);

-- warning: worker writes its kind once
DO $$
BEGIN
    PERFORM pg_temp.worker($s$ SELECT record_add_warning(37401, 'publisher_only_match', '角川書店 (出版者 角川書店)') $s$);
    PERFORM pg_temp.worker($s$ SELECT record_add_warning(37401, 'publisher_only_match', '角川書店 (出版者 角川書店)') $s$);
END
$$;
SELECT is(
    (SELECT count(*) FROM shop_add_warning WHERE shop_add_id = 37401 AND kind = 'publisher_only_match')::integer,
    1,
    'warning: worker writes its kind once: publisher_only_match twice is one row'
);

-- shop_work: followed and latest
SELECT is(
    (
        SELECT format(
            '%s %s %s %s %s %s',
            title, followed, latest_volume_designation, 出版社_id, シリーズ_id,
            edition_types @> '{単行本,新装版}' AND cardinality(edition_types) = 2
        )
        FROM shop_work WHERE 著作_id = 37310
    ),
    '作り方 t 5 37001 37307 t',
    'shop_work: followed and latest: followed, and 巻次, 出版社 and シリーズ are the latest 体現形''s'
);

-- confirm fills only empty, and confirm series
UPDATE 体現形 SET 出版者 = '秋田書店' WHERE id = pg_temp.v('research');
DO $$
BEGIN
    PERFORM pg_temp.worker(format(
        'SELECT confirm_release(%s, %L)', pg_temp.v('research'),
        '{"release_date": "2027-01-09", "出版者": "別社", "シリーズ_id": 37308}'
    ));
END
$$;
SELECT is(
    format(
        '%s %s %s %s',
        (SELECT release_date FROM 体現形 WHERE id = pg_temp.v('research')),
        (SELECT 出版者 FROM 体現形 WHERE id = pg_temp.v('research')),
        (SELECT count(*) FROM seen_identifier WHERE identifier = '9784037300111'),
        (SELECT count(*) FROM release_awaiting_ndl WHERE 体現形_id = pg_temp.v('research'))
    ),
    '2027-01-09 秋田書店 1 0',
    'confirm fills only empty: the date is set, 秋田書店 stays, the ISBN is seen, and the mark is gone'
);
SELECT is(
    format(
        '%s %s',
        (SELECT array_agg(シリーズ_id) FROM 体現形_シリーズ WHERE 体現形_id = pg_temp.v('research')),
        (SELECT count(*) FROM 体現形_シリーズ_未確認 WHERE 体現形_id = pg_temp.v('research'))
    ),
    '{37308} 0',
    'confirm series: 未確認 is replaced by the given シリーズ'
);

-- unconfirmed waits a week
DO $$ BEGIN PERFORM pg_temp.worker(format('SELECT note_release_unconfirmed(%s)', pg_temp.v('made'))); END $$;
SELECT is(
    (SELECT next_lookup_at FROM release_awaiting_ndl WHERE 体現形_id = pg_temp.v('made')),
    now() + add_retry_interval(),
    'unconfirmed waits a week: next_lookup_at is now() + 7 days'
);

-- owner cannot end the wait
SELECT is(
    ARRAY(
        SELECT left(pg_temp.err(format(
            $q$ SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}', %L) $q$, s
        )), 5)
        FROM unnest(ARRAY[
            'DELETE FROM release_awaiting_ndl',
            format('SELECT confirm_release(%s, %L)', pg_temp.v('made'), '{}'),
            format('SELECT note_release_unconfirmed(%s)', pg_temp.v('made'))
        ]) WITH ORDINALITY AS t (s, n)
        ORDER BY n
    ),
    ARRAY['42501', '42501', '42501'],
    'owner cannot end the wait: DELETE, confirm_release and note_release_unconfirmed are 42501'
);

-- awaiting shown
SELECT results_eq(
    $$ SELECT shop_add_id, awaiting_ndl FROM shop_add_state WHERE shop_add_id IN (37401, 37402, 37431) ORDER BY 1 $$,
    $$ VALUES (37401, true), (37402, false), (37431, false) $$,
    'awaiting shown: true for the made add; false once confirmed, and for an add the worker found'
);

-- shop_publisher_variant: unlinked only
SELECT results_eq(
    format(
        $$ SELECT id, name, suggested_publisher_id, suggested_name FROM shop_publisher_variant
           WHERE id IN (%s, %s, %s) ORDER BY id $$,
        pg_temp.v('K'), pg_temp.v('S'), pg_temp.v('U')
    ),
    format($$ VALUES (%s, '未知出版'::text, 37000, '角川書店'::text) $$, pg_temp.v('U')),
    'shop_publisher_variant: unlinked only: ＫＡＤＯＫＡＷＡ and 新星社 are linked and absent; 未知出版 shows its suggestion'
);

SELECT lives_ok(
    $$ SET CONSTRAINTS ALL IMMEDIATE $$,
    'the rows pass the deferred add checks at commit'
);

SELECT * FROM finish();
ROLLBACK;
