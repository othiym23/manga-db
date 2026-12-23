BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(43);

-- doujinshi-entry (#312): the doujinshi_entry origin, the operation tables
-- doujinshi_entry and doujinshi_entry_circle, check_origin's rule for the
-- origin, item_provenance's op column, and record_doujinshi (migrations
-- 20261223000400 and 20261223000500; design D2–D11; specs catalog/doujinshi,
-- catalog/provenance, platform/api-access). The two-session races are in
-- tests/tooling/test_concurrency.py. One world; fixtures are in the 44000
-- block.

-- record_doujinshi as the signed-in owner (aal2), returning its result.
CREATE FUNCTION pg_temp.rec(op uuid, entry jsonb)
RETURNS jsonb
LANGUAGE plpgsql
AS $$
DECLARE
    v jsonb;
BEGIN
    PERFORM set_config('request.jwt.claims', '{"role":"authenticated","aal":"aal2"}', true);
    SET LOCAL ROLE authenticated;
    SELECT record_doujinshi(op, entry) INTO v;
    RESET ROLE;
    RETURN v;
END;
$$;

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

-- Runs a statement and returns 'ok', or "SQLSTATE DETAIL" of the error it
-- raises (the refusal's key path). The failed statement's writes are rolled
-- back.
CREATE FUNCTION pg_temp.refusal_detail(statement text)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v_state text;
    v_detail text;
BEGIN
    EXECUTE statement;
    RETURN 'ok';
EXCEPTION
    WHEN OTHERS THEN
        GET STACKED DIAGNOSTICS v_state = RETURNED_SQLSTATE, v_detail = PG_EXCEPTION_DETAIL;
        RESET ROLE;
        RETURN rtrim(v_state || ' ' || coalesce(v_detail, ''));
END;
$$;

-- An owner's call of record_doujinshi for refusal_detail.
CREATE FUNCTION pg_temp.refused(entry jsonb)
RETURNS text
LANGUAGE sql
AS $$
    SELECT pg_temp.refusal_detail(
        format('SELECT pg_temp.rec(gen_random_uuid(), %L::jsonb)', entry)
    );
$$;

-- Fixtures: サークル 44001 ぱんだ亭; 同人誌 44100 with copy 44200, entered
-- by op ...0001; a 体現形 44030 with copy 44201.
INSERT INTO サークル (id, 優先名称, 優先名称の読み, 典拠形アクセス・ポイント)
VALUES (44001, 'ぱんだ亭', 'パンダテイ', 'ぱんだ亭');
INSERT INTO 同人誌 (id, title, 典拠形アクセス・ポイント, 成人指定)
VALUES (44100, '起源の本', 'ぱんだ亭. 起源の本', '指定なし');
INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order) VALUES (44100, 44001, 1);
INSERT INTO 個別資料 (id, 同人誌_id, status) VALUES (44200, 44100, 'purchased');
INSERT INTO 出版社 (id, native_name, english_name) VALUES (44000, '登録出版社', 'Entry Test Press');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (44010, '登録試験', '登録試験');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (44020, 44010, 'ja', true, '登録試験. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (44020, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (44025, 44020, '単行本', '1');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示)
VALUES (44030, 44025, '冊子', NULL, 44000, '通常版');
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (44201, 44030, 'want');

-- keys

SELECT ok(
    EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'doujinshi_entry'::regclass AND contype = 'p'
    )
    AND obj_description('doujinshi_entry'::regclass, 'pg_class') ~ 'FD: op_id',
    'doujinshi_entry has its natural key and FD'
);
SELECT ok(
    EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'doujinshi_entry_circle'::regclass AND contype = 'p'
    )
    AND obj_description('doujinshi_entry_circle'::regclass, 'pg_class') ~ 'FD: client_key',
    'doujinshi_entry_circle has its natural key and FD'
);

-- An entered copy records its origin

INSERT INTO doujinshi_entry (op_id, 同人誌_id, 個別資料_id)
VALUES ('44000000-0000-4000-8000-000000000001', 44100, 44200);
INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (44200, 'doujinshi_entry', now());
SELECT lives_ok('SET CONSTRAINTS ALL IMMEDIATE', 'An entered copy records its origin (commit check)');
SET CONSTRAINTS ALL DEFERRED;
SELECT is(
    (
        SELECT item_source::text || ' ' || item_doujinshi_entry_op::text
        FROM item_provenance WHERE 個別資料_id = 44200
    ),
    'doujinshi_entry 44000000-0000-4000-8000-000000000001',
    'An entered copy records its origin (item_provenance names the op)'
);

-- An entry origin without its entry is refused

SAVEPOINT no_entry;
INSERT INTO 同人誌 (id, title, 典拠形アクセス・ポイント, 成人指定)
VALUES (44101, '起源のない本', 'ぱんだ亭. 起源のない本', '指定なし');
INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order) VALUES (44101, 44001, 1);
INSERT INTO 個別資料 (id, 同人誌_id, status) VALUES (44202, 44101, 'purchased');
INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (44202, 'doujinshi_entry', now());
SELECT throws_ok('SET CONSTRAINTS ALL IMMEDIATE', '23514', NULL, 'An entry origin without its entry is refused');
ROLLBACK TO SAVEPOINT no_entry;

SAVEPOINT book_copy;
-- 44201 took manual at the first commit check above.
UPDATE item_origin SET source = 'doujinshi_entry' WHERE 個別資料_id = 44201;
SELECT throws_ok('SET CONSTRAINTS ALL IMMEDIATE', '23514', NULL, 'a book copy cannot have the entry origin');
ROLLBACK TO SAVEPOINT book_copy;

-- grants

SELECT is(
    ARRAY(
        SELECT has_table_privilege('authenticated', t, p)
        FROM
            unnest(ARRAY['doujinshi_entry', 'doujinshi_entry_circle']) WITH ORDINALITY AS tt (t, i),
            unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']) WITH ORDINALITY AS pp (p, j)
        ORDER BY i, j
    ),
    ARRAY[true, true, false, false, true, true, false, false],
    'authenticated may not update or delete doujinshi_entry (or doujinshi_entry_circle)'
);
SELECT is(
    ARRAY(
        SELECT r || ' ' || t || ' ' || p
        FROM
            unnest(ARRAY['anon', 'discovery_worker', 'service_role']) AS r,
            unnest(ARRAY['doujinshi_entry', 'doujinshi_entry_circle']) AS t,
            unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']) AS p
        WHERE has_table_privilege(r, t, p)
    ),
    ARRAY[]::text [],
    'anon and discovery_worker have nothing on the entry tables'
);
SELECT ok(
    obj_description('origin_source'::regtype, 'pg_type') ~ 'doujinshi_entry'
    AND obj_description('origin_source'::regtype, 'pg_type') ~ 'doujinshi-entry D9',
    'origin_source''s comment names doujinshi_entry (D9)'
);

--
-- record_doujinshi (Task 2; design D2–D8, D10, D11)
--

-- The scenario's 回次 109 has no iteration yet.
SELECT is(
    (
        SELECT count(*)::integer FROM 即売会_回次 AS r JOIN 即売会 AS e ON r.即売会_id = e.id
        WHERE e.優先名称 = 'コミックマーケット' AND r.回次 IN (109, 110)
    ),
    0,
    'fixture: コミックマーケット 109 and 110 have no iteration'
);

CREATE TEMP TABLE result (name text PRIMARY KEY, r jsonb);

INSERT INTO result VALUES ('winter', pg_temp.rec('44000000-0000-4000-8000-000000000101', $${
    "title": "冬の本", "成人指定": "指定なし", "status": "purchased",
    "publication_date": "2026-12-30", "purchase_date": "2026-12-30",
    "circles": [{"サークル_id": 44001}],
    "event": {"即売会": "コミックマーケット", "回次": 109}
}$$));
SELECT is(
    (
        SELECT
            d.典拠形アクセス・ポイント || ' | ' || d.成人指定 || ' | ' || d.publication_date
            || ' | ' || l.サークル_id || '@' || l.display_order
            || ' | ' || e.優先名称 || ' ' || i.回次
            || ' | ' || c.status || ' ' || (c.purchase_date = '2026-12-30 12:00+09')
            || ' | ' || c.同人誌_id || ' | purchase lines '
            || (SELECT count(*) FROM purchase_item AS p WHERE p.個別資料_id = c.id)
            || ' | replayed ' || (x.r ->> 'replayed')
            || ' | ' || pv.item_source || ' ' || (pv.item_doujinshi_entry_op = '44000000-0000-4000-8000-000000000101')
        FROM result AS x
        JOIN 同人誌 AS d ON d.id = (x.r ->> '同人誌_id')::integer
        JOIN 個別資料 AS c ON c.id = (x.r ->> '個別資料_id')::integer
        JOIN 同人誌_サークル AS l ON l.同人誌_id = d.id
        JOIN 同人誌_即売会_回次 AS di ON di.同人誌_id = d.id
        JOIN 即売会_回次 AS i ON i.id = di.即売会_回次_id
        JOIN 即売会 AS e ON e.id = i.即売会_id
        JOIN item_provenance AS pv ON pv.個別資料_id = c.id
        WHERE x.name = 'winter'
    ),
    'ぱんだ亭. 冬の本 (コミックマーケット 109) | 指定なし | 2026-12-30 | 44001@1 | コミックマーケット 109 | '
    || 'purchased true | ' || ((SELECT r ->> '同人誌_id' FROM result WHERE name = 'winter'))
    || ' | purchase lines 0 | replayed false | doujinshi_entry true',
    'An entry with an existing circle and a new iteration'
);

INSERT INTO result VALUES ('pending', pg_temp.rec('44000000-0000-4000-8000-000000000102', $${
    "title": "告知の本", "成人指定": "指定なし", "status": "pending",
    "circles": [{"サークル_id": 44001}]
}$$));
SELECT is(
    (
        SELECT coalesce(d.publication_date::text, '-') || ' ' || c.status || ' ' || coalesce(c.purchase_date::text, '-')
        FROM result AS x
        JOIN 同人誌 AS d ON d.id = (x.r ->> '同人誌_id')::integer
        JOIN 個別資料 AS c ON c.id = (x.r ->> '個別資料_id')::integer
        WHERE x.name = 'pending'
    ),
    '- pending -',
    'An announced book is pending'
);

SELECT is(
    pg_temp.refused($${"title": "拒否の本", "成人指定": "指定なし", "status": "purchased", "circles": []}$$),
    '22023 purchase_date',
    'A purchased entry needs a purchase date'
);
SELECT is(
    pg_temp.refused(
        $${"title": "拒否の本", "成人指定": "指定なし", "status": "want", "purchase_date": "2026-12-30"}$$
    ),
    '22023 purchase_date',
    'A purchase date for want is refused'
);

INSERT INTO result VALUES ('back issue', pg_temp.rec('44000000-0000-4000-8000-000000000103', $${
    "title": "既刊の本", "成人指定": "指定なし", "status": "purchased", "purchase_date": "2026-12-30",
    "circles": [{"サークル_id": 44001}]
}$$));
SELECT is(
    (
        SELECT coalesce(d.publication_date::text, '-') || ' ' || c.status || ' '
            || (c.purchase_date = '2026-12-30 12:00+09')
        FROM result AS x
        JOIN 同人誌 AS d ON d.id = (x.r ->> '同人誌_id')::integer
        JOIN 個別資料 AS c ON c.id = (x.r ->> '個別資料_id')::integer
        WHERE x.name = 'back issue'
    ),
    '- purchased true',
    'A 既刊 bought at the event'
);

SELECT is(
    pg_temp.refused($${"title": "拒否の本", "成人指定": "指定なし", "status": "in cart"}$$),
    '22023 status',
    'A status outside the four is refused'
);
SELECT is(
    pg_temp.refused(
        $${"title": "拒否の本", "成人指定": "指定なし", "status": "want",
           "event": {"即売会": "存在しない即売会", "回次": 1}}$$
    ),
    '22023 event.即売会',
    'An unheld 即売会 is refused'
);
SELECT is(
    pg_temp.refused(
        $${"title": "拒否の本", "成人指定": "指定なし", "status": "want",
           "event": {"即売会": "コミックマーケット", "回次": 0}}$$
    ),
    '22023 event.回次',
    '回次 0 is refused'
);

INSERT INTO result VALUES ('new circle', pg_temp.rec('44000000-0000-4000-8000-000000000104', $${
    "title": "猫の本", "成人指定": "指定なし", "status": "want",
    "circles": [{"new": {"key": "44100000-0000-4000-8000-000000000001", "優先名称": "ねこ工房",
                 "優先名称の読み": "ネココウボウ", "優先名称_ローマ字読み形": "Neko Koubou"}}]
}$$));
SELECT is(
    (
        SELECT
            s.優先名称 || ' ' || s.優先名称の読み || ' ' || s.優先名称_ローマ字読み形 || ' ' || s.典拠形アクセス・ポイント
            || ' | members ' || (SELECT count(*) FROM 個人_サークル AS m WHERE m.サークル_id = s.id)
            || ' | key ' || (SELECT k.サークル_id = s.id FROM doujinshi_entry_circle AS k
                             WHERE k.client_key = '44100000-0000-4000-8000-000000000001')
        FROM result AS x
        JOIN 同人誌_サークル AS l ON l.同人誌_id = (x.r ->> '同人誌_id')::integer
        JOIN サークル AS s ON s.id = l.サークル_id
        WHERE x.name = 'new circle'
    ),
    'ねこ工房 ネココウボウ Neko Koubou ねこ工房 | members 0 | key true',
    'A new circle is created with the entry'
);

INSERT INTO result VALUES ('taken', pg_temp.rec('44000000-0000-4000-8000-000000000105', $${
    "title": "猫の本二", "成人指定": "指定なし", "status": "want",
    "circles": [{"new": {"key": "44100000-0000-4000-8000-000000000002", "優先名称": "ねこ工房",
                 "優先名称の読み": "ネココウボウ"}}]
}$$));
SELECT is(
    (
        SELECT s.典拠形アクセス・ポイント
        FROM result AS x
        JOIN 同人誌_サークル AS l ON l.同人誌_id = (x.r ->> '同人誌_id')::integer
        JOIN サークル AS s ON s.id = l.サークル_id
        WHERE x.name = 'taken'
    ),
    'ねこ工房 (2)',
    'A new circle whose name is taken gets a qualifier'
);

INSERT INTO result VALUES ('again', pg_temp.rec('44000000-0000-4000-8000-000000000106', $${
    "title": "猫の本三", "成人指定": "指定なし", "status": "want",
    "circles": [{"new": {"key": "44100000-0000-4000-8000-000000000001", "優先名称": "ねこ工房",
                 "優先名称の読み": "ネココウボウ"}}]
}$$));
SELECT is(
    (
        SELECT
            (SELECT count(*) FROM サークル WHERE 優先名称 = 'ねこ工房') || ' '
            || (
                SELECT count(DISTINCT l.サークル_id)
                FROM result AS x
                JOIN 同人誌_サークル AS l ON l.同人誌_id = (x.r ->> '同人誌_id')::integer
                WHERE x.name IN ('new circle', 'again')
            )
    ),
    '2 1',
    'A new circle named again by its key'
);
SELECT is(
    pg_temp.refused($${
        "title": "拒否の本", "成人指定": "指定なし", "status": "want",
        "circles": [{"new": {"key": "44100000-0000-4000-8000-000000000001", "優先名称": "いぬ工房",
                     "優先名称の読み": "イヌコウボウ"}}]
    }$$),
    '22023 circles[0].new.key',
    'a client key under another name is refused'
);

INSERT INTO result
SELECT 'joint', pg_temp.rec('44000000-0000-4000-8000-000000000107', jsonb_build_object(
    'title', '合同の本', '成人指定', '指定なし', 'status', 'want',
    'circles', jsonb_build_array(
        jsonb_build_object('サークル_id', 44001),
        jsonb_build_object('サークル_id', (
            SELECT サークル_id FROM doujinshi_entry_circle
            WHERE client_key = '44100000-0000-4000-8000-000000000001'
        ))
    )
));
SELECT is(
    (
        SELECT
            string_agg(s.優先名称 || '@' || l.display_order, ', ' ORDER BY l.display_order)
            || ' | ' || min(d.典拠形アクセス・ポイント)
        FROM result AS x
        JOIN 同人誌 AS d ON d.id = (x.r ->> '同人誌_id')::integer
        JOIN 同人誌_サークル AS l ON l.同人誌_id = d.id
        JOIN サークル AS s ON s.id = l.サークル_id
        WHERE x.name = 'joint'
    ),
    'ぱんだ亭@1, ねこ工房@2 | ぱんだ亭. 合同の本',
    'A 合同誌 keeps the circles'' order'
);

INSERT INTO result VALUES ('nobody', pg_temp.rec('44000000-0000-4000-8000-000000000108', $${
    "title": "誰の本", "成人指定": "指定なし", "status": "want", "circles": []
}$$));
SELECT is(
    (
        SELECT string_agg(si.kind, ', ') || ' | ' || min(d.典拠形アクセス・ポイント)
        FROM result AS x
        JOIN 同人誌 AS d ON d.id = (x.r ->> '同人誌_id')::integer
        JOIN 同人誌_サークル AS l ON l.同人誌_id = d.id
        LEFT JOIN stand_in_circle AS si ON si.サークル_id = l.サークル_id
        WHERE x.name = 'nobody'
    ),
    'unknown | [サークル不明]. 誰の本',
    'No circle links the unknown stand-in'
);

INSERT INTO result VALUES ('twice', pg_temp.rec('44000000-0000-4000-8000-000000000109', $${
    "title": "冬の本", "成人指定": "指定なし", "status": "want",
    "circles": [{"サークル_id": 44001}],
    "event": {"即売会": "コミックマーケット", "回次": 109}
}$$));
SELECT is(
    (
        SELECT d.典拠形アクセス・ポイント
        FROM result AS x JOIN 同人誌 AS d ON d.id = (x.r ->> '同人誌_id')::integer
        WHERE x.name = 'twice'
    ),
    'ぱんだ亭. 冬の本 (コミックマーケット 109) (2)',
    'The same base twice gets a qualifier'
);

CREATE TEMP TABLE counts AS
SELECT
    (SELECT count(*) FROM 同人誌) AS books,
    (SELECT count(*) FROM サークル) AS circles,
    (SELECT count(*) FROM 即売会_回次) AS iterations,
    (SELECT count(*) FROM 個別資料) AS copies;
SELECT is(
    pg_temp.refused($${
        "title": "拒否の本", "status": "want",
        "circles": [{"new": {"key": "44100000-0000-4000-8000-000000000009", "優先名称": "拒否工房",
                     "優先名称の読み": "キョヒコウボウ"}}],
        "event": {"即売会": "コミックマーケット", "回次": 110}
    }$$)
    || ' | ' || (
        SELECT (SELECT count(*) FROM 同人誌) = c.books AND (SELECT count(*) FROM サークル) = c.circles
            AND (SELECT count(*) FROM 即売会_回次) = c.iterations AND (SELECT count(*) FROM 個別資料) = c.copies
        FROM counts AS c
    ),
    '22023 成人指定 | true',
    'A missing 成人指定 is refused'
);
SELECT is(
    pg_temp.refused($${"title": "拒否の本", "成人指定": "R-18", "status": "want"}$$),
    '22023 成人指定',
    'A 成人指定 outside the vocabulary is refused'
);

SELECT is(
    pg_temp.refused($${
        "title": "拒否の本", "成人指定": "指定なし", "status": "want",
        "circles": [{"new": {"key": "44100000-0000-4000-8000-000000000009", "優先名称": "拒否工房",
                     "優先名称の読み": "neko"}}]
    }$$),
    '22023 circles[0].優先名称の読み',
    'A reading with no katakana is refused'
);
SELECT is(
    pg_temp.refused($${
        "title": "拒否の本", "成人指定": "指定なし", "status": "want",
        "circles": [{"new": {"key": "44100000-0000-4000-8000-000000000009", "優先名称": "拒否工房",
                     "優先名称の読み": "ねこ"}}]
    }$$),
    '22023 circles[0].優先名称の読み',
    'a hiragana reading is refused by the server'
);
INSERT INTO result VALUES ('half-width', pg_temp.rec('44000000-0000-4000-8000-000000000110', $${
    "title": "半角の本", "成人指定": "指定なし", "status": "want",
    "circles": [{"new": {"key": "44100000-0000-4000-8000-000000000003", "優先名称": "半角工房",
                 "優先名称の読み": "ﾈｺ"}}]
}$$));
SELECT is(
    (
        SELECT s.優先名称の読み::text
        FROM result AS x
        JOIN 同人誌_サークル AS l ON l.同人誌_id = (x.r ->> '同人誌_id')::integer
        JOIN サークル AS s ON s.id = l.サークル_id
        WHERE x.name = 'half-width'
    ),
    'ネコ',
    'a half-width katakana reading is accepted as full-width'
);

SELECT is(
    pg_temp.refused(jsonb_build_object(
        'title', '拒否の本', '成人指定', '指定なし', 'status', 'want',
        'circles', jsonb_build_array(
            jsonb_build_object('サークル_id', (SELECT サークル_id FROM stand_in_circle WHERE kind = 'unlisted')),
            jsonb_build_object('サークル_id', 44001)
        )
    )),
    '22023 circles',
    'A stand-in with a real circle is refused'
);
SELECT is(
    pg_temp.refused($${
        "title": "拒否の本", "成人指定": "指定なし", "status": "want",
        "circles": [{"サークル_id": 44001}, {"サークル_id": 44001}]
    }$$),
    '22023 circles',
    'the same circle twice is refused'
);
SELECT is(
    pg_temp.refused($${"titel": "拒否の本", "title": "拒否の本", "成人指定": "指定なし", "status": "want"}$$),
    '22023 titel',
    'an unknown key is refused'
);
SELECT is(
    pg_temp.refused($${
        "title": "拒否の本", "成人指定": "指定なし", "status": "want",
        "circles": [{"new": {"key": "44100000-0000-4000-8000-000000000009", "優先名称": "拒否工房",
                     "優先名称の読み": "キョヒコウボウ", "読み": "キョヒ"}}]
    }$$),
    '22023 circles[0].new.読み',
    'an unknown key in a new circle is refused'
);
SELECT is(
    pg_temp.refused($${
        "title": "拒否の本", "成人指定": "指定なし", "status": "want",
        "circles": [
            {"new": {"key": "44100000-0000-4000-8000-000000000009", "優先名称": "拒否工房",
                     "優先名称の読み": "キョヒコウボウ"}},
            {"new": {"key": "44100000-0000-4000-8000-000000000009", "優先名称": "拒否工房",
                     "優先名称の読み": "キョヒコウボウ"}}
        ]
    }$$),
    '22023 circles',
    'the same new client key twice in one call is the same circle twice'
);

INSERT INTO result VALUES ('trimmed', pg_temp.rec('44000000-0000-4000-8000-000000000111', $${
    "title": "　冬の本　 ", "成人指定": "指定なし", "status": "want", "circles": [{"サークル_id": 44001}]
}$$));
SELECT is(
    (
        SELECT d.title
        FROM result AS x JOIN 同人誌 AS d ON d.id = (x.r ->> '同人誌_id')::integer
        WHERE x.name = 'trimmed'
    ),
    '冬の本',
    'title is trimmed'
);
SELECT is(
    pg_temp.refused($${"title": "　 ", "成人指定": "指定なし", "status": "want"}$$),
    '22023 title',
    'a blank title is refused'
);

INSERT INTO result VALUES ('adult', pg_temp.rec('44000000-0000-4000-8000-000000000112', $${
    "title": "大人の本", "成人指定": "成人向け（性）", "status": "want", "circles": [{"サークル_id": 44001}]
}$$));
SELECT is(
    (
        SELECT count(*)::integer
        FROM result AS x JOIN 同人誌_成人指定_未確認 AS u ON u.同人誌_id = (x.r ->> '同人誌_id')::integer
        WHERE x.name = 'adult'
    ),
    0,
    'An entered 同人誌 is not unchecked'
);

-- Replayed after a lost response
INSERT INTO result VALUES ('first', pg_temp.rec('44000000-0000-4000-8000-000000000113', $${
    "title": "再送の本", "成人指定": "指定なし", "status": "purchased", "purchase_date": "2026-12-30",
    "circles": [{"new": {"key": "44100000-0000-4000-8000-000000000004", "優先名称": "再送亭",
                 "優先名称の読み": "サイソウテイ"}}]
}$$));
INSERT INTO result VALUES ('replay', pg_temp.rec('44000000-0000-4000-8000-000000000113', $${
    "title": "再送の本", "成人指定": "指定なし", "status": "purchased", "purchase_date": "2026-12-30",
    "circles": [{"new": {"key": "44100000-0000-4000-8000-000000000004", "優先名称": "再送亭",
                 "優先名称の読み": "サイソウテイ"}}]
}$$));
SELECT is(
    (
        SELECT
            (SELECT count(*) FROM 同人誌 WHERE title = '再送の本') || ' '
            || (SELECT count(*) FROM 個別資料 AS c JOIN 同人誌 AS d ON c.同人誌_id = d.id WHERE d.title = '再送の本')
            || ' ' || (SELECT count(*) FROM サークル WHERE 優先名称 = '再送亭')
            || ' ' || (a.r - 'replayed' = b.r - 'replayed')
            || ' ' || (a.r ->> 'replayed') || ' ' || (b.r ->> 'replayed')
        FROM result AS a, result AS b
        WHERE a.name = 'first' AND b.name = 'replay'
    ),
    '1 1 1 true false true',
    'Replayed after a lost response'
);

-- Every copy the function made passes the deferred checks: check_origin's
-- doujinshi_entry rule and the circle links (catalog/provenance).
SELECT lives_ok('SET CONSTRAINTS ALL IMMEDIATE', 'An entered copy records its origin (record_doujinshi''s copies)');

-- platform/api-access
SELECT is(
    (
        SELECT count(*)::integer
        FROM circle_or_title_lookup('冬の本') AS l, result AS x
        WHERE x.name = 'winter' AND l.同人誌_id = (x.r ->> '同人誌_id')::integer
    ),
    1,
    'The owner enters a 同人誌 (the lookup finds it)'
);
SELECT is(
    ARRAY[
        pg_temp.refusal_detail($q$SELECT pg_temp.as_role('anon', '{"role":"anon"}',
            $s$SELECT record_doujinshi(gen_random_uuid(), '{"title": "他人の本", "成人指定": "指定なし", "status": "want"}')$s$)$q$),
        pg_temp.refusal_detail($q$SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}',
            $s$SELECT record_doujinshi(gen_random_uuid(), '{"title": "他人の本", "成人指定": "指定なし", "status": "want"}')$s$)$q$),
        pg_temp.refusal_detail($q$SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal1"}',
            $s$SELECT public.require_second_factor(); SELECT record_doujinshi(gen_random_uuid(), '{"title": "他人の本", "成人指定": "指定なし", "status": "want"}')$s$)$q$)
    ]
    || ARRAY[(SELECT count(*)::text FROM 同人誌 WHERE title = '他人の本')],
    ARRAY['42501', '42501', '42501', '0'],
    'Other roles cannot enter a 同人誌'
);
SELECT is(
    ARRAY(
        SELECT has_function_privilege(r, 'record_doujinshi(uuid, jsonb)', 'EXECUTE')
        FROM unnest(ARRAY['anon', 'service_role', 'discovery_worker', 'authenticated']) AS r
    ),
    ARRAY[false, false, false, true],
    'grants: record_doujinshi'
);

SELECT * FROM finish();
ROLLBACK;
