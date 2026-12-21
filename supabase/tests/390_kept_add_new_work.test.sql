BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(14);

-- kept-add-new-work (migration 20261222000100; spec catalog/volume-drafts, "A
-- kept add becomes a new 著作 the owner names"; design D2, D3). The new offer,
-- choose_add_new_work's refusals and writes, its replacement of the other
-- work choices and theirs of it, and shop_add_state's work_choice and offers.
-- Fixtures are in the 39000 block.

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

-- Runs a statement and returns the SQLSTATE of the error it raises, or 'ok'.
-- The failed statement's writes are rolled back.
CREATE FUNCTION pg_temp.err(statement text)
RETURNS text
LANGUAGE plpgsql
AS $$
BEGIN
    EXECUTE statement;
    RETURN 'ok';
EXCEPTION
    WHEN OTHERS THEN
        RETURN SQLSTATE;
END;
$$;

CREATE FUNCTION pg_temp.worker_keep(a integer, reason text, detail text DEFAULT NULL)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM pg_temp.as_role(
        'discovery_worker', '{"role":"discovery_worker"}',
        format('SELECT keep_add(%s, %L, %L, NULL, NULL, NULL)', a, reason, detail)
    );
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

-- choose_add_new_work for add 390NN, with title and 巻次 as SQL literals.
CREATE FUNCTION pg_temp.choose_new(a integer, title text, volume text)
RETURNS text
LANGUAGE sql
AS $$
    SELECT pg_temp.owner_call(format(
        'choose_add_new_work(%L, %L, %L)',
        (SELECT s.op_id FROM shop_add AS s WHERE s.id = a), title, volume
    ))
$$;

CREATE TEMP TABLE res (k text PRIMARY KEY, v text);

-- Fixtures: 著作 39010 (ja 表現形 39020); adds 39001 (9784, volume unclear),
-- 39002 (9784, several works), 39003 (9798, several works), 39004 (not
-- found), 39005 (2 records), 39006 (9784, queued, never kept), 39007 (9784,
-- edition 新装版).
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (39010, '新著試験', '新著試験');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント) VALUES
(39020, 39010, 'ja', true, '新著試験. 日本語');
INSERT INTO shop_add (id, op_id, isbn) VALUES
(39001, '39000000-0000-4000-8000-000000000001', '9784039000019'),
(39002, '39000000-0000-4000-8000-000000000002', '9784039000026'),
(39003, '39000000-0000-4000-8000-000000000003', '9798039000030'),
(39004, '39000000-0000-4000-8000-000000000004', '9784039000040'),
(39005, '39000000-0000-4000-8000-000000000005', '9784039000057'),
(39006, '39000000-0000-4000-8000-000000000006', '9784039000064'),
(39007, '39000000-0000-4000-8000-000000000007', '9784039000071');
DO $$
BEGIN
    PERFORM pg_temp.worker_keep(39001, 'ambiguous', 'volume unclear');
    PERFORM pg_temp.worker_keep(39002, 'ambiguous', 'several works');
    PERFORM pg_temp.worker_keep(39003, 'ambiguous', 'several works');
    PERFORM pg_temp.worker_keep(39004, 'not_found');
    PERFORM pg_temp.worker_keep(39005, 'ambiguous', '2 records');
    PERFORM pg_temp.worker_keep(39007, 'ambiguous', 'edition 新装版');
END
$$;

-- offers: new for the four keeps read from one record, after separate.
SELECT is(
    ARRAY(
        SELECT array_to_string(kept_add_offers('ambiguous', d), ',')
        FROM unnest(ARRAY['volume unclear', 'several works', 'no volume', 'work unconfirmed'])
        WITH ORDINALITY AS t (d, n)
        ORDER BY n
    ),
    ARRAY['make,new', 'make,separate,new', 'make,separate,new', 'make,separate,new'],
    'offers: volume unclear, several works, no volume and work unconfirmed offer new'
);

-- not offered without one record, nor for a spin-off or an edition marker.
SELECT is(
    ARRAY[
        array_to_string(kept_add_offers('not_found', NULL), ','),
        array_to_string(kept_add_offers('ambiguous', '2 records'), ','),
        array_to_string(kept_add_offers('ambiguous', 'spin-off: 外伝'), ','),
        array_to_string(kept_add_offers('ambiguous', 'edition 新装版'), ','),
        array_to_string(kept_add_offers('unknown_publisher', '新星社'), ',')
    ],
    ARRAY['make', 'make', 'separate', 'run', 'link'],
    'offers: not_found, N records, a spin-off, an edition marker and unknown_publisher offer no new'
);

-- shop_add_state drops new, as make, for an ISBN not beginning 9784.
SELECT results_eq(
    $$ SELECT shop_add_id, offers FROM shop_add_state WHERE shop_add_id IN (39001, 39003) ORDER BY 1 $$,
    $$ VALUES (39001, '{make,new}'::text[]), (39003, '{separate}') $$,
    'offers 9798 drops new: shop_add_state offers new for a 9784 add only'
);

-- refusals
SELECT is(
    ARRAY[
        pg_temp.err($$ SELECT pg_temp.owner_call(
            $c$choose_add_new_work('39000000-0000-4000-8000-000000000999', '試験', '1')$c$) $$),
        pg_temp.err($$ SELECT pg_temp.choose_new(39006, '試験', '1') $$),
        pg_temp.err($$ SELECT pg_temp.choose_new(39004, '試験', '1') $$),
        pg_temp.err($$ SELECT pg_temp.choose_new(39005, '試験', '1') $$),
        pg_temp.err($$ SELECT pg_temp.choose_new(39007, '試験', '1') $$),
        pg_temp.err($$ SELECT pg_temp.choose_new(39003, '試験', '1') $$),
        pg_temp.err(format($$ SELECT pg_temp.choose_new(39001, %L, '1') $$, ' ' || chr(12288))),
        pg_temp.err(format($$ SELECT pg_temp.choose_new(39001, '試験', %L) $$, chr(12288))),
        pg_temp.err($$ SELECT pg_temp.choose_new(39001, NULL, '1') $$),
        pg_temp.err($$ SELECT pg_temp.choose_new(39001, '試験', NULL) $$)
    ],
    ARRAY['P0002', '55000', '22023', '22023', '22023', '22023', '22023', '22023', '22023', '22023'],
    'refused: no add P0002, never kept 55000; not_found, 2 records, an edition marker, a 9798 ISBN, a blank or NULL title or 巻次 22023'
);

SELECT is(
    (SELECT state FROM shop_add_state WHERE shop_add_id = 39001),
    'kept',
    'refused: the add is still kept'
);

-- owner only
SELECT is(
    pg_temp.err(
        $q$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}',
            $s$ SELECT choose_add_new_work('39000000-0000-4000-8000-000000000001', '試験', '1') $s$) $q$
    ),
    '42501',
    'owner only: discovery_worker cannot choose a new 著作 (42501)'
);

-- chosen: title trimmed with its widths kept, 巻次 NFKC and trimmed, queued, shown
INSERT INTO res VALUES ('new1', pg_temp.choose_new(39001, chr(12288) || '管狐２のモナカ ', ' ２'));
SELECT is(
    format(
        '%s|%s|%s|%s|%s',
        (SELECT v FROM res WHERE k = 'new1'),
        (SELECT title || '/' || 巻次 FROM shop_add_new_work WHERE shop_add_id = 39001),
        (SELECT state FROM shop_add_state WHERE shop_add_id = 39001),
        (SELECT work_choice FROM shop_add_state WHERE shop_add_id = 39001)
        = jsonb_build_object('kind', 'new', 'title', '管狐２のモナカ', '巻次', '2'),
        (SELECT offers FROM shop_add_state WHERE shop_add_id = 39001)
    ),
    'queued|管狐２のモナカ/2|queued|t|{}',
    'chosen: returns queued, stores the title trimmed (full-width kept) and the 巻次 NFKC-normalized and trimmed, the add is queued and shows its choice'
);

-- twice: the same choice writes nothing; a different one is refused
INSERT INTO res SELECT 'newxmin', xmin::text FROM shop_add_new_work WHERE shop_add_id = 39001;
INSERT INTO res VALUES ('new2', pg_temp.choose_new(39001, '管狐２のモナカ', '2'));
SELECT is(
    format(
        '%s %s %s',
        (SELECT v FROM res WHERE k = 'new2'),
        (SELECT xmin::text FROM shop_add_new_work WHERE shop_add_id = 39001)
        = (SELECT v FROM res WHERE k = 'newxmin'),
        pg_temp.err($$ SELECT pg_temp.choose_new(39001, '管狐２のモナカ', '3') $$)
    ),
    'queued t 55000',
    'twice: the same title and 巻次 return queued with no write; another 巻次 is 55000'
);

-- new replaces separate: a separate work chosen, then kept volume unclear
INSERT INTO res VALUES ('sep1', pg_temp.owner_call(
    $$choose_add_separate_work('39000000-0000-4000-8000-000000000002')$$
));
DO $$ BEGIN PERFORM pg_temp.worker_keep(39002, 'ambiguous', 'volume unclear'); END $$;
INSERT INTO res VALUES ('new3', pg_temp.choose_new(39002, '試験', '1'));
SELECT is(
    format(
        '%s %s %s %s',
        (SELECT v FROM res WHERE k = 'sep1'),
        (SELECT v FROM res WHERE k = 'new3'),
        (SELECT count(*) FROM shop_add_separate_work WHERE shop_add_id = 39002),
        (SELECT work_choice ->> 'kind' FROM shop_add_state WHERE shop_add_id = 39002)
    ),
    'queued queued 0 new',
    'new replaces separate: the separate-work row is gone, the new-work choice shown'
);

-- separate replaces new
DO $$ BEGIN PERFORM pg_temp.worker_keep(39002, 'ambiguous', 'several works'); END $$;
INSERT INTO res VALUES ('sep2', pg_temp.owner_call(
    $$choose_add_separate_work('39000000-0000-4000-8000-000000000002')$$
));
SELECT is(
    format(
        '%s %s %s',
        (SELECT v FROM res WHERE k = 'sep2'),
        (SELECT count(*) FROM shop_add_new_work WHERE shop_add_id = 39002),
        (SELECT work_choice FROM shop_add_state WHERE shop_add_id = 39002)
    ),
    'queued 0 {"kind": "separate"}',
    'separate replaces new: the new-work row is gone'
);

-- run replaces new, and new replaces run
DO $$ BEGIN PERFORM pg_temp.worker_keep(39001, 'ambiguous', 'edition 新装版'); END $$;
INSERT INTO res VALUES ('run1', pg_temp.owner_call(
    $$file_add_under_run('39000000-0000-4000-8000-000000000001', 39010, '新装版', '2')$$
));
SELECT is(
    format(
        '%s %s %s',
        (SELECT v FROM res WHERE k = 'run1'),
        (SELECT count(*) FROM shop_add_new_work WHERE shop_add_id = 39001),
        (SELECT work_choice ->> 'kind' FROM shop_add_state WHERE shop_add_id = 39001)
    ),
    'queued 0 run',
    'run replaces new: file_add_under_run deletes the new-work row'
);

DO $$ BEGIN PERFORM pg_temp.worker_keep(39001, 'ambiguous', 'volume unclear'); END $$;
INSERT INTO res VALUES ('new4', pg_temp.choose_new(39001, '試験', '第02巻'));
SELECT is(
    format(
        '%s %s %s %s',
        (SELECT v FROM res WHERE k = 'new4'),
        (SELECT count(*) FROM shop_add_run_choice WHERE shop_add_id = 39001),
        (SELECT count(*) FROM shop_add_run_volume WHERE shop_add_id = 39001),
        (SELECT 巻次 FROM shop_add_new_work WHERE shop_add_id = 39001)
    ),
    'queued 0 0 第02巻',
    'new replaces run: the run rows are gone; the 巻次 is stored as typed (the processor reduces it)'
);

-- the table: SELECT only, for the owner and the worker
SELECT is(
    ARRAY[
        pg_temp.err(
            $q$ SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}',
                $s$ INSERT INTO shop_add_new_work (shop_add_id, title, 巻次) VALUES (39003, 'x', '1') $s$) $q$
        ),
        pg_temp.err(
            $q$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}',
                $s$ SELECT count(*) FROM shop_add_new_work $s$) $q$
        )
    ],
    ARRAY['42501', 'ok'],
    'shop_add_new_work: the owner cannot write it (42501), the worker reads it'
);

SELECT is(
    ARRAY(
        SELECT r
        FROM unnest(ARRAY['anon', 'authenticated', 'discovery_worker', 'service_role']) AS r
        WHERE has_function_privilege(r, 'choose_add_new_work(uuid, text, text)', 'EXECUTE')
    ),
    ARRAY['authenticated'],
    'choose_add_new_work: authenticated alone may execute it'
);

SELECT * FROM finish();
ROLLBACK;
