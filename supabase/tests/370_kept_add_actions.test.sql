BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(46);

-- kept-add-actions (migration 20261221000800; spec catalog/collection-model
-- and catalog/volume-drafts; design D1, D2, D3, D5, D13, D14). 出版社 name
-- variants, the name view, link and create, a kept add's variant, and the
-- backfill; then the actions a kept add offers and the owner's work choices.
-- Fixtures are in the 37000 block.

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
                'clear_kept(integer)', '_link_variant(integer, integer)', '_backfill_kept_variants()'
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
SELECT is(kept_add_offers('ambiguous', 'several works'), '{make,separate}', 'offers: several works');
SELECT is(kept_add_offers('ambiguous', 'no volume'), '{make,separate}', 'offers: no volume');
SELECT is(kept_add_offers('ambiguous', 'work unconfirmed'), '{make,separate}', 'offers: work unconfirmed');
SELECT is(kept_add_offers('ambiguous', 'volume unclear'), '{make}', 'offers: volume unclear');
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
    $$ VALUES (37201, '{make,separate}'::text[]), (37203, '{}') $$,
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
    $$file_add_under_run('37000000-0000-4000-8000-000000000202', 37210, '新装版', ' 2 ')$$
));
SELECT is(
    format(
        '%s %s %s',
        (SELECT v FROM res WHERE k = 'run3'),
        (SELECT 巻次 FROM shop_add_run_volume WHERE shop_add_id = 37202),
        (SELECT work_choice ->> '巻次' FROM shop_add_state WHERE shop_add_id = 37202)
    ),
    'queued 2 2',
    'run with 巻次: the volume row is 2, trimmed, and shown'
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

SELECT lives_ok(
    $$ SET CONSTRAINTS ALL IMMEDIATE $$,
    'the rows pass the deferred add checks at commit'
);

SELECT * FROM finish();
ROLLBACK;
