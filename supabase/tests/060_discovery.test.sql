BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(42);

-- Discovery bookkeeping (spec catalog/discovery-bookkeeping), the
-- discovery_worker role, and serializable writes (spec tooling/schema-tests,
-- Serializable writes; ADR-007).

-- postgres is not a superuser in supabase/postgres: creating discovery_worker
-- gave it ADMIN on the role but not SET, so the test grants SET here (rolled
-- back with the file).
GRANT discovery_worker TO postgres WITH INHERIT FALSE, SET TRUE;

-- Runs one statement as role r. pgTAP keeps its state in temporary tables
-- owned by postgres, so the role is switched only around the statement under
-- test. On error the enclosing subtransaction (throws_ok, lives_ok) undoes the
-- SET LOCAL, so the role reverts either way.
CREATE FUNCTION pg_temp.as_role(r text, statement text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    EXECUTE format('SET LOCAL ROLE %I', r);
    EXECUTE statement;
    RESET ROLE;
END;
$$;

-- Fixtures
INSERT INTO 出版社 (id, native_name, english_name) VALUES
(960, 'KADOKAWA', 'Kadokawa'),
(961, '一迅社', 'Ichijinsha');
INSERT INTO シリーズ (id, 出版社_id, name) VALUES (970, 960, 'MFコミックス');

INSERT INTO 著作 (id, title, 連載状況, 典拠形アクセス・ポイント) VALUES
(980, '連載中の作品', '連載中', '連載中の作品'),
(981, '完結した作品', '完結', '完結した作品'),
(982, '打ち切りの作品', '打ち切り', '打ち切りの作品'),
(983, '休載中の作品', '休載', '休載中の作品');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント) VALUES
(980, 980, 'ja', true, '連載中の作品. ja'),
(981, 981, 'ja', true, '完結した作品. ja'),
(982, 982, 'ja', true, '打ち切りの作品. ja'),
(983, 983, 'ja', true, '休載中の作品. ja'),
(984, 980, 'en', false, '連載中の作品. en');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (980, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (980, 980, '単行本', '1');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示) VALUES (980, 980, '冊子', 960, '通常版');
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (980, 980, 'pending');

INSERT INTO discovery_source (id, 表現形_id, kind, locator, enabled, needs_jp_egress) VALUES
(990, 980, 'publisher_series_page', 'https://www.example.jp/series/980', true, true),
(991, 980, 'ndl_search', 'title=連載中の作品', true, false),
(992, 980, 'openbd', 'isbn-prefix=978-4-04', false, false),
(993, 981, 'publisher_series_page', 'https://www.example.jp/series/981', true, true),
(994, 982, 'ndl_search', 'title=打ち切りの作品', true, false),
(995, 983, 'ndl_search', 'title=休載中の作品', true, false);

--
-- Discovery sources per expression
--

SELECT has_table('discovery_source');

SELECT throws_ok(
    $$INSERT INTO discovery_source (表現形_id, kind, locator)
      VALUES (980, 'publisher_series_page', 'https://www.example.jp/series/980')$$,
    '23505',
    NULL,
    'Same locator twice rejected'
);

SELECT lives_ok(
    $$INSERT INTO discovery_source (表現形_id, kind, locator)
      VALUES (984, 'publisher_series_page', 'https://www.example.jp/series/980')$$,
    'One locator may serve two 表現形 (the key is per 表現形)'
);

--
-- Seen identifiers prevent duplicates
--

SELECT has_table('seen_identifier');

INSERT INTO seen_identifier (source_kind, identifier) VALUES ('openbd', '9784040000008');

SELECT throws_ok(
    $$INSERT INTO seen_identifier (source_kind, identifier) VALUES ('openbd', '9784040000008')$$,
    '23505',
    NULL,
    'Re-seeing an identifier: a plain second insert is rejected'
);

INSERT INTO seen_identifier (source_kind, identifier) VALUES ('openbd', '9784040000008')
ON CONFLICT DO NOTHING;

SELECT is(
    (SELECT count(*)::integer FROM seen_identifier WHERE identifier = '9784040000008'),
    1,
    'Re-seeing an identifier: ON CONFLICT DO NOTHING leaves one record'
);

SELECT lives_ok(
    $$INSERT INTO seen_identifier (source_kind, identifier) VALUES ('ndl_search', '9784040000008')$$,
    'Another source kind may record the same identifier'
);

--
-- Discovered volumes enter as pending
--

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'INSERT INTO 個別資料 (体現形_id, status) VALUES (980, ''want'')')$$,
    '42501',
    'new row violates row-level security policy for table "個別資料"',
    'Discovery cannot want on the owner''s behalf'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker', $sql$
        WITH v AS (
            INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (980, '単行本', '2') RETURNING id
        ),
        t AS (
            INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示, isbn)
            SELECT v.id, '冊子', 960, '通常版', '9784040000008' FROM v
            RETURNING id
        ),
        m AS (
            INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) SELECT t.id, 970 FROM t
        )
        INSERT INTO 個別資料 (体現形_id, status) SELECT t.id, 'pending' FROM t
    $sql$)$$,
    'Discovery cannot want on the owner''s behalf: a 巻, 体現形 and pending 個別資料 are accepted'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker', $sql$
        WITH v AS (
            INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (980, '単行本', '3') RETURNING id
        ),
        t AS (
            INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示)
            SELECT v.id, '冊子', 961, '通常版' FROM v
            RETURNING id
        )
        INSERT INTO 体現形_シリーズ_未確認 (体現形_id) SELECT t.id FROM t
    $sql$)$$,
    'discovery_worker may queue a discovered 体現形 for シリーズ review'
);

-- Every status but pending, inserted as discovery_worker; returns how many
-- the row-level-security policy rejected (42501).
CREATE FUNCTION pg_temp.rejected_statuses()
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    s item_status;
    n integer := 0;
BEGIN
    FOREACH s IN ARRAY enum_range(NULL::item_status) LOOP
        CONTINUE WHEN s = 'pending';
        BEGIN
            PERFORM pg_temp.as_role(
                'discovery_worker',
                format('INSERT INTO 個別資料 (体現形_id, status) VALUES (980, %L)', s)
            );
        EXCEPTION WHEN insufficient_privilege THEN
            IF SQLERRM LIKE 'new row violates row-level security policy%' THEN
                n := n + 1;
            END IF;
        END;
    END LOOP;
    RETURN n;
END;
$$;

SELECT is(
    pg_temp.rejected_statuses(),
    (SELECT count(*)::integer - 1 FROM unnest(enum_range(NULL::item_status))),
    'discovery_worker cannot insert a 個別資料 with any status but pending'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'UPDATE 個別資料 SET status = ''want'' WHERE id = 980')$$,
    '42501',
    'permission denied for table 個別資料',
    'discovery_worker cannot change a 個別資料''s status'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'INSERT INTO 個別資料 (体現形_id, status) VALUES (980, ''pending'')')$$,
    'discovery_worker adds a second pending copy of a 体現形 it cannot read copies of'
);

SELECT is(
    (SELECT array_agg(copy_number ORDER BY copy_number) FROM 個別資料 WHERE 体現形_id = 980),
    ARRAY[1, 2],
    'Copy numbering sees the copies discovery_worker cannot, so the new copy is number 2'
);

SELECT is(
    (SELECT status::text FROM 個別資料 WHERE id = 980),
    'pending',
    'The 個別資料 discovery could not update is still pending'
);

--
-- Works excluded from routine discovery
--

SELECT has_view('due_discovery_source');

SELECT set_eq(
    'SELECT id FROM due_discovery_source WHERE id BETWEEN 990 AND 999',
    ARRAY[990, 991, 995],
    'Completed work skipped: only enabled sources of works not completed or cancelled are due'
);

SELECT is_empty(
    $$SELECT 1 FROM due_discovery_source AS d
      INNER JOIN 表現形 AS e ON d.表現形_id = e.id
      WHERE e.著作_id IN (981, 982)$$,
    'Completed work skipped: no source of a completed or cancelled 著作 is returned'
);

--
-- Serializable writes (ADR-007)
--

SELECT set_eq(
    $$SELECT r.rolname::text
      FROM pg_db_role_setting AS s
      INNER JOIN pg_roles AS r ON s.setrole = r.oid
      WHERE s.setdatabase = 0
        AND 'default_transaction_isolation=serializable' = ANY (s.setconfig)$$,
    ARRAY['postgres', 'authenticator', 'authenticated', 'discovery_worker', 'cover_fetcher'],
    'Writing roles default to serializable'
);

SELECT is(
    current_setting('transaction_isolation'),
    'serializable',
    'This postgres session runs at serializable without asking for it'
);

--
-- Task 4's rule functions: SECURITY DEFINER, fixed search_path, fail closed
--

SELECT set_eq(
    $$SELECT p.proname::text
      FROM pg_proc AS p
      WHERE p.pronamespace = 'public'::regnamespace
        AND p.prosecdef
        AND p.proconfig @> ARRAY['search_path=public, pg_temp']
        AND p.proname IN (
            '体現形_シリーズ_規則_検査', '体現形_シリーズ_検査', '体現形_シリーズ_未確認_検査',
            '体現形_結合商標_検査', '体現形_シリーズ_削除_検査', '体現形_出版社_検査',
            'シリーズ_出版社_検査', '結合商標_帰属_検査', '個別資料_番号_付与'
        )$$,
    ARRAY[
        '体現形_シリーズ_規則_検査', '体現形_シリーズ_検査', '体現形_シリーズ_未確認_検査',
        '体現形_結合商標_検査', '体現形_シリーズ_削除_検査', '体現形_出版社_検査',
        'シリーズ_出版社_検査', '結合商標_帰属_検査', '個別資料_番号_付与'
    ],
    'The cross-table rule and copy-numbering functions are SECURITY DEFINER with search_path public, pg_temp'
);

SELECT is_empty(
    $$SELECT r.rolname
      FROM pg_roles AS r
      WHERE r.rolname IN ('anon', 'authenticated', 'service_role', 'discovery_worker')
        AND has_function_privilege(r.oid, '体現形_シリーズ_規則_検査(integer)', 'EXECUTE')$$,
    'The rule assert cannot be called directly by anon, authenticated, service_role or discovery_worker'
);

-- Deferred rule checks queued for a 体現形 the same transaction then deletes:
-- the trigger wrappers skip a row that is gone (deleted, since they run as the
-- owner and nothing is hidden from them); the assert itself still fails closed.
-- SET CONSTRAINTS cannot be undone inside a subtransaction, so each case
-- defers only the triggers it needs and runs its checks with SET CONSTRAINTS
-- ... IMMEDIATE, which fires the queued events at once.
CREATE FUNCTION pg_temp.case_o()
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    SET CONSTRAINTS 体現形_シリーズ_検査 DEFERRED;
    INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (985, 980, '単行本', '5');
    INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示) VALUES (985, 985, '冊子', 960, '通常版');
    INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (985, 970);
    DELETE FROM 体現形_シリーズ WHERE 体現形_id = 985;
    DELETE FROM 体現形 WHERE id = 985;
    SET CONSTRAINTS 体現形_シリーズ_検査 IMMEDIATE;
END;
$$;

CREATE FUNCTION pg_temp.case_p()
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    SET CONSTRAINTS 体現形_出版社_検査 DEFERRED;
    INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (986, 980, '単行本', '6');
    INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示) VALUES (986, 986, '冊子', 960, '通常版');
    UPDATE 体現形 SET 出版社_id = 961 WHERE id = 986;
    DELETE FROM 体現形 WHERE id = 986;
    SET CONSTRAINTS 体現形_出版社_検査 IMMEDIATE;
END;
$$;

CREATE FUNCTION pg_temp.case_review_and_mark()
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    SET CONSTRAINTS 体現形_シリーズ_未確認_検査, 体現形_結合商標_検査 DEFERRED;
    INSERT INTO 結合商標 (id, シリーズ_id, image_path, image_mime, display_order)
    VALUES (987, 970, 'marks/987.png', 'image/png', 1);
    INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (987, 980, '単行本', '7');
    INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示) VALUES (987, 987, '冊子', 960, '通常版');
    INSERT INTO 体現形_シリーズ_未確認 (体現形_id) VALUES (987);
    INSERT INTO 体現形_結合商標 (体現形_id, 結合商標_id) VALUES (987, 987);
    DELETE FROM 体現形_結合商標 WHERE 体現形_id = 987;
    DELETE FROM 体現形_シリーズ_未確認 WHERE 体現形_id = 987;
    DELETE FROM 体現形 WHERE id = 987;
    SET CONSTRAINTS 体現形_シリーズ_未確認_検査, 体現形_結合商標_検査 IMMEDIATE;
END;
$$;

SELECT lives_ok(
    'SELECT pg_temp.case_o()',
    'A deferred membership check skips a 体現形 the transaction then deleted'
);

SELECT lives_ok(
    'SELECT pg_temp.case_p()',
    'A deferred 出版社 check skips a 体現形 the transaction then deleted'
);

SELECT lives_ok(
    'SELECT pg_temp.case_review_and_mark()',
    'Deferred review and mark checks skip a 体現形 the transaction then deleted'
);

SELECT throws_ok(
    'SELECT 体現形_シリーズ_規則_検査(-1)',
    '23514',
    NULL,
    'The rule assert fails closed when its 体現形 is not found'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', $sql$
        WITH v AS (
            INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (980, '単行本', '4') RETURNING id
        ),
        t AS (
            INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示)
            SELECT v.id, '冊子', 961, '通常版' FROM v
            RETURNING id
        )
        INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) SELECT t.id, 970 FROM t
    $sql$)$$,
    '23514',
    NULL,
    'discovery_worker cannot put a 体現形 under another 出版社''s シリーズ'
);

--
-- discovery_worker's grants; no other role gains access. Migration
-- 20261213000100 (discovery-workers) adds the bookkeeping tables, ndl_search
-- sources, 体現形.isbn and reading 個別資料 status; 180 tests those.
--

SELECT set_eq(
    $$SELECT c.relname::text || ':' || a.privilege_type
      FROM pg_class AS c, aclexplode(c.relacl) AS a
      WHERE c.relnamespace = 'public'::regnamespace
        AND a.grantee = 'discovery_worker'::regrole$$,
    ARRAY[
        '著作:SELECT', '表現形:SELECT', 'edition_run:SELECT', '巻:SELECT', '体現形:SELECT',
        '出版社:SELECT', 'シリーズ:SELECT', '結合商標:SELECT', '体現形_シリーズ:SELECT',
        '体現形_シリーズ_未確認:SELECT', '体現形_結合商標:SELECT',
        'discovery_source:SELECT', 'seen_identifier:SELECT', 'due_discovery_source:SELECT',
        '巻:INSERT', '体現形:INSERT', '体現形_シリーズ:INSERT', '体現形_シリーズ_未確認:INSERT',
        '個別資料:INSERT', 'seen_identifier:INSERT',
        '巻_id_seq:USAGE', '体現形_id_seq:USAGE', '個別資料_id_seq:USAGE',
        'discovery_source:INSERT', 'discovery_source_id_seq:USAGE',
        'discovery_harvest:SELECT', 'discovery_harvest:INSERT', 'discovery_harvest:UPDATE',
        'isbn_lookup_attempt:SELECT', 'isbn_lookup_attempt:INSERT', 'isbn_lookup_attempt:UPDATE',
        -- shopping-pwa (20261215000200) lets it read the add queue; 310 tests it.
        'shop_add:SELECT', 'shop_add_added:SELECT', 'shop_add_kept:SELECT',
        'shop_add_purchase:SELECT', 'shop_add_state:SELECT',
        -- settle-kept-adds (20261220000100): the outcomes and 出版社 an add names.
        'shop_add_withdrawn:SELECT', 'shop_add_kept_publisher:SELECT',
        'shop_add_publisher_choice:SELECT',
        -- shop-adds-polish (20261221000100): the record a kept add's lookup read.
        'shop_add_found:SELECT',
        -- kept-add-actions (20261221000800): 出版社 name variants, their link and
        -- suggestion, a kept add's variant, and the name view.
        'publisher_variant:SELECT', 'publisher_variant_link:SELECT',
        'publisher_variant_suggestion:SELECT', 'shop_add_kept_variant:SELECT',
        'publisher_name:SELECT',
        -- kept-add-actions part 2: the owner's work choices.
        'shop_add_separate_work:SELECT', 'shop_add_run_choice:SELECT',
        'shop_add_run_volume:SELECT',
        -- kept-add-new-work (20261222000100): the owner's new-著作 choice.
        'shop_add_new_work:SELECT',
        -- shop-magazines (20261222000300): the title search skips magazines.
        'magazine_details:SELECT',
        -- kept-add-actions part 3: read through shop_add_state.
        'release_awaiting_ndl:SELECT', 'shop_add_warning:SELECT',
        -- receipt-details (20261219000200): shop_add_state reads the add's line.
        'purchase_line:SELECT',
        -- take-ndl-turns-and-resume-lookups (20261216000100) lets it record its
        -- NDL runs and turns and the shared wait; 330 tests it.
        'ndl_pause:SELECT', 'ndl_pause:UPDATE',
        'ndl_holder:SELECT', 'ndl_holder:INSERT', 'ndl_holder:UPDATE',
        'ndl_run:SELECT', 'ndl_run:INSERT', 'ndl_run_id_seq:USAGE',
        'ndl_turn:INSERT', 'ndl_run_end:INSERT',
        -- receipt-details (20261219000100) lets it write the origins
        -- create_volume writes; 340 tests it.
        'release_origin:INSERT', 'item_origin:INSERT',
        'release_origin_harvest:INSERT', 'release_origin_search:INSERT'
    ],
    'discovery_worker holds exactly its table, view and sequence grants'
);

SELECT set_eq(
    $$SELECT c.relname::text || '.' || t.attname || ':' || a.privilege_type
      FROM pg_attribute AS t
      INNER JOIN pg_class AS c ON t.attrelid = c.oid,
      aclexplode(t.attacl) AS a
      WHERE c.relnamespace = 'public'::regnamespace
        AND a.grantee = 'discovery_worker'::regrole$$,
    ARRAY[
        'discovery_source.last_checked_at:UPDATE', '体現形.isbn:UPDATE',
        '個別資料.体現形_id:SELECT', '個別資料.status:SELECT'
    ],
    'discovery_worker may update only discovery_source.last_checked_at and 体現形.isbn'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'UPDATE discovery_source SET last_checked_at = now() WHERE id = 990')$$,
    'discovery_worker records when it checked a source'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'UPDATE discovery_source SET enabled = false WHERE id = 990')$$,
    '42501',
    NULL,
    'discovery_worker cannot disable a source'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        $sql$INSERT INTO seen_identifier (source_kind, identifier) VALUES ('openbd', '9784040000008')
             ON CONFLICT DO NOTHING$sql$)$$,
    'discovery_worker records a seen identifier, ignoring one already seen'
);

SELECT is_empty(
    $$SELECT c.relname
      FROM pg_class AS c, aclexplode(c.relacl) AS a
      WHERE c.relnamespace = 'public'::regnamespace
        AND c.relname IN ('discovery_source', 'seen_identifier', 'due_discovery_source',
                          'discovery_source_id_seq')
        AND a.grantee = 'anon'::regrole$$,
    'anon holds no privilege on the discovery tables, view or sequence'
);

SELECT set_eq(
    $$SELECT a.privilege_type
      FROM pg_class AS c, aclexplode(c.relacl) AS a
      WHERE c.oid = 'discovery_source'::regclass AND a.grantee = 'authenticated'::regrole$$,
    $$SELECT a.privilege_type
      FROM pg_class AS c, aclexplode(c.relacl) AS a
      WHERE c.oid = '著作'::regclass AND a.grantee = 'authenticated'::regrole$$,
    'authenticated holds the same privileges on discovery_source as on the other tables'
);

--
-- Row-level security on 個別資料
--

SELECT ok(
    (SELECT relrowsecurity FROM pg_class WHERE oid = '個別資料'::regclass),
    '個別資料 has row-level security enabled'
);

SELECT policies_are(
    'public',
    '個別資料',
    ARRAY['discovery_inserts_pending', 'discovery_reads_status', 'owner_full_access'],
    '個別資料 has the discovery insert and read policies and the owner policy only'
);

SELECT policy_cmd_is('public', '個別資料', 'discovery_inserts_pending', 'INSERT',
    'discovery_inserts_pending applies to INSERT');

SELECT policy_roles_are('public', '個別資料', 'discovery_inserts_pending', ARRAY['discovery_worker'],
    'discovery_inserts_pending applies to discovery_worker only');

SELECT lives_ok(
    $$SELECT pg_temp.as_role('authenticated', $sql$
        WITH c AS (INSERT INTO 個別資料 (体現形_id, status) VALUES (980, 'want') RETURNING id)
        UPDATE 個別資料 SET status = 'ordered' WHERE id = 980
    $sql$)$$,
    'authenticated (the owner''s app) still inserts and updates 個別資料 with any status'
);

SELECT is(
    (SELECT status::text FROM 個別資料 WHERE id = 980),
    'ordered',
    'authenticated''s UPDATE reached the row: 個別資料 980 is now ordered'
);

SELECT is(
    (SELECT count(*)::integer FROM 個別資料 WHERE 体現形_id = 980 AND status = 'want'),
    1,
    'authenticated''s want insert is stored'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('anon',
        'INSERT INTO 個別資料 (体現形_id, status) VALUES (980, ''pending'')')$$,
    '42501',
    NULL,
    'anon has no access to 個別資料 until the deployment change adds its policies'
);

SELECT * FROM finish(true);
ROLLBACK;
