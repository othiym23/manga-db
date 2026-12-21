-- kept-add-new-work (#403): a kept add the owner makes a new 著作, given its
-- title and 巻次 (spec catalog/volume-drafts, "A kept add becomes a new 著作
-- the owner names"; design D2, D3). The owner's choice is a side table the
-- processor reads on the add's next pass, as for a separate work; the worker
-- builds the 著作 (design D1). kept_add_offers gains new, shop_add_state
-- shows the choice and filters new by the ISBN, and each work choice deletes
-- the others. The bodies of the replaced objects are 20261221000800's, each
-- changed only where the comment above it says.

CREATE TABLE shop_add_new_work (
    shop_add_id integer PRIMARY KEY REFERENCES shop_add (id) ON DELETE RESTRICT,
    title text NOT NULL,
    巻次 text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT shop_add_new_work_title_check CHECK (title ~ '\S'),
    CONSTRAINT shop_add_new_work_巻次_check CHECK (巻次 ~ '\S')
);

COMMENT ON TABLE shop_add_new_work IS
'The owner chose a new 著作 for an add kept ambiguous, with its title and 巻次: when its record is
next read, the processor creates the 著作 as when no 著作 matches, with this title and this 巻次
(reduced to its number) instead of the record''s. Written only by choose_add_new_work; outlives the
kept row, as shop_add_separate_work does (ADR-006 §3; spec catalog/volume-drafts, "A kept add
becomes a new 著作 the owner names"; D3 of kept-add-new-work)
FD: shop_add_id -> title, 巻次';

CREATE TRIGGER set_shop_add_new_work_modified_at BEFORE UPDATE ON shop_add_new_work
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- kept_add_offers: new, after separate and before run (D2)
--

CREATE OR REPLACE FUNCTION kept_add_offers(reason shop_add_kept_reason, detail text)
RETURNS text[]
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT ARRAY(
        SELECT t.offer
        FROM (
            VALUES
            (1, 'choose', $1 = 'ambiguous' AND $2 ~ '^\d+ publishers$'),
            (2, 'link', $1 = 'unknown_publisher'),
            (
                3, 'make',
                $1 = 'not_found'
                OR $1 = 'ambiguous' AND (
                    $2 IN ('several works', 'no volume', 'work unconfirmed', 'volume unclear')
                    OR $2 ~ '^\d+ records$'
                )
            ),
            (
                4, 'separate',
                $1 = 'ambiguous' AND (
                    $2 IN ('several works', 'no volume', 'work unconfirmed') OR $2 ~ '^spin-off:'
                )
            ),
            (
                5, 'new',
                $1 = 'ambiguous'
                AND $2 IN ('volume unclear', 'several works', 'no volume', 'work unconfirmed')
            ),
            (6, 'run', $1 = 'ambiguous' AND $2 ~ '^edition (新装版|文庫版|完全版|愛蔵版)$')
        ) AS t (n, offer, offered)
        WHERE t.offered
        ORDER BY t.n
    )
$$;

COMMENT ON FUNCTION kept_add_offers(shop_add_kept_reason, text) IS
'The actions an add kept with this reason and detail offers, in this order: choose (a 出版社 among
those named: ambiguous, "N publishers"), link (its variant: unknown_publisher), make (from the book:
not_found, or ambiguous with "several works", "no volume", "work unconfirmed", "volume unclear" or
"N records"; the caller also requires an ISBN beginning 9784), separate (a separate work: ambiguous
with "several works", "no volume", "work unconfirmed" or "spin-off: …"), new (a new 著作 the owner
names: ambiguous with "volume unclear", "several works", "no volume" or "work unconfirmed", each
read from one record the processor can read again; the caller also requires an ISBN beginning 9784)
and run (an edition run: ambiguous with "edition 新装版|文庫版|完全版|愛蔵版"). Retry and withdraw
are always offered and not listed. The details are the worker''s own: raised as _Keep, or by a
direct _keep, in scripts/discover/adds.py (tests/discover/test_offers.py fails when it raises one
this does not know), and apply_add''s already_tracked (no detail; 370 pins it). No errors.
IMMUTABLE and not SECURITY DEFINER, since it reads no table: like add_retry_interval and
publisher_name_key, the exception to "every function SECURITY DEFINER" (preflight F18; spec
catalog/volume-drafts, "The owner settles a kept add", "A kept add becomes a new 著作 the owner
names"; D5 of kept-add-actions, D2 of kept-add-new-work)';

--
-- choose_add_new_work (D3)
--

CREATE FUNCTION choose_add_new_work(add_op_id uuid, title text, 巻次 text)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_title text := regexp_replace(choose_add_new_work.title, '^[\s　]+|[\s　]+$', '', 'g');
    v_volume text := regexp_replace(normalize(choose_add_new_work.巻次, NFKC), '^\s+|\s+$', '', 'g');
    v_id integer;
    v_isbn text;
    v_reason shop_add_kept_reason;
    v_detail text;
BEGIN
    SELECT a.id, a.isbn INTO v_id, v_isbn
    FROM shop_add AS a WHERE a.op_id = choose_add_new_work.add_op_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no add with op_id %', choose_add_new_work.add_op_id USING ERRCODE = 'P0002';
    END IF;
    SELECT k.reason, k.detail INTO v_reason, v_detail FROM shop_add_kept AS k WHERE k.shop_add_id = v_id;
    IF NOT FOUND THEN
        IF EXISTS (
            SELECT 1 FROM shop_add_new_work AS n
            WHERE n.shop_add_id = v_id AND n.title = v_title AND n.巻次 = v_volume
        )
            AND NOT EXISTS (SELECT 1 FROM shop_add_added AS d WHERE d.shop_add_id = v_id)
            AND NOT EXISTS (SELECT 1 FROM shop_add_withdrawn AS w WHERE w.shop_add_id = v_id)
        THEN
            RETURN 'queued';
        END IF;
        RAISE EXCEPTION 'add % is not kept', choose_add_new_work.add_op_id USING ERRCODE = '55000';
    END IF;
    IF NOT 'new' = ANY(kept_add_offers(v_reason, v_detail)) THEN
        RAISE EXCEPTION 'an add kept % (%) offers no new 著作', v_reason, v_detail
            USING ERRCODE = '22023';
    END IF;
    IF v_isbn IS NULL OR v_isbn NOT LIKE '9784%' THEN
        RAISE EXCEPTION 'a new 著作 needs an ISBN beginning 9784' USING ERRCODE = '22023';
    END IF;
    IF normalize(coalesce(v_title, ''), NFKC) ~ '^\s*$' THEN
        RAISE EXCEPTION 'the new 著作''s title cannot be blank' USING ERRCODE = '22023';
    END IF;
    IF coalesce(v_volume, '') = '' THEN
        RAISE EXCEPTION 'the new 著作''s 巻次 cannot be blank' USING ERRCODE = '22023';
    END IF;
    INSERT INTO shop_add_new_work AS n (shop_add_id, title, 巻次) VALUES (v_id, v_title, v_volume)
    ON CONFLICT ON CONSTRAINT shop_add_new_work_pkey DO UPDATE
        SET title = excluded.title, 巻次 = excluded.巻次
        WHERE (n.title, n.巻次) IS DISTINCT FROM (excluded.title, excluded.巻次);
    DELETE FROM shop_add_separate_work AS s WHERE s.shop_add_id = v_id;
    DELETE FROM shop_add_run_volume AS rv WHERE rv.shop_add_id = v_id;
    DELETE FROM shop_add_run_choice AS rc WHERE rc.shop_add_id = v_id;
    PERFORM clear_kept(v_id);
    RETURN 'queued';
END;
$$;

COMMENT ON FUNCTION choose_add_new_work(uuid, text, text) IS
'The owner chooses a new 著作 for a kept add, by its op id, with its title and 巻次 (the
title trimmed, its widths kept as a worker-made 著作''s are; the 巻次 NFKC-normalized and trimmed, and the
processor reduces it to its number): upserts
shop_add_new_work, deletes any separate-work or run choice, queues the add (clear_kept) and returns
queued. A queued add that already has the same choice returns queued without writing. Errors: P0002
(no such add), 55000 (the add is added or withdrawn, or queued without that choice), 22023 (its
reason and detail offer no new 著作: kept_add_offers; an ISBN not beginning 9784; a blank title or
巻次). SECURITY DEFINER, for authenticated only (spec catalog/volume-drafts, "A kept add becomes a
new 著作 the owner names"; D3 of kept-add-new-work)';

--
-- choose_add_separate_work and file_add_under_run: each also deletes the
-- new-work choice (D3). Otherwise 20261221000800's bodies.
--

CREATE OR REPLACE FUNCTION choose_add_separate_work(add_op_id uuid)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_id integer;
    v_reason shop_add_kept_reason;
    v_detail text;
BEGIN
    SELECT a.id INTO v_id FROM shop_add AS a WHERE a.op_id = choose_add_separate_work.add_op_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no add with op_id %', choose_add_separate_work.add_op_id USING ERRCODE = 'P0002';
    END IF;
    SELECT k.reason, k.detail INTO v_reason, v_detail FROM shop_add_kept AS k WHERE k.shop_add_id = v_id;
    IF NOT FOUND THEN
        IF EXISTS (SELECT 1 FROM shop_add_separate_work AS s WHERE s.shop_add_id = v_id)
            AND NOT EXISTS (SELECT 1 FROM shop_add_added AS d WHERE d.shop_add_id = v_id)
            AND NOT EXISTS (SELECT 1 FROM shop_add_withdrawn AS w WHERE w.shop_add_id = v_id)
        THEN
            RETURN 'queued';
        END IF;
        RAISE EXCEPTION 'add % is not kept', choose_add_separate_work.add_op_id USING ERRCODE = '55000';
    END IF;
    IF NOT 'separate' = ANY(kept_add_offers(v_reason, v_detail)) THEN
        RAISE EXCEPTION 'an add kept % (%) offers no separate work', v_reason, v_detail
            USING ERRCODE = '22023';
    END IF;
    INSERT INTO shop_add_separate_work (shop_add_id) VALUES (v_id)
    ON CONFLICT ON CONSTRAINT shop_add_separate_work_pkey DO NOTHING;
    DELETE FROM shop_add_run_volume AS rv WHERE rv.shop_add_id = v_id;
    DELETE FROM shop_add_run_choice AS rc WHERE rc.shop_add_id = v_id;
    DELETE FROM shop_add_new_work AS n WHERE n.shop_add_id = v_id;
    PERFORM clear_kept(v_id);
    RETURN 'queued';
END;
$$;

COMMENT ON FUNCTION choose_add_separate_work(uuid) IS
'The owner chooses a separate work for a kept add, by its op id: records shop_add_separate_work,
deletes any run or new-work choice, queues the add (clear_kept) and returns queued. A queued add
that already has the choice returns queued without writing. Errors: P0002 (no such add), 55000 (the
add is added or withdrawn, or queued without the choice), 22023 (its reason and detail offer no
separate work: kept_add_offers). SECURITY DEFINER, for authenticated only (spec
catalog/volume-drafts, "A separate work"; D5, D15 of kept-add-actions; D3 of kept-add-new-work)';

CREATE OR REPLACE FUNCTION file_add_under_run(
    add_op_id uuid, 著作_id integer, edition_type edition_type, 巻次 text DEFAULT NULL
)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_volume text := regexp_replace(normalize(file_add_under_run.巻次, NFKC), '^\s+|\s+$', '', 'g');
    v_id integer;
    v_reason shop_add_kept_reason;
    v_detail text;
BEGIN
    IF v_volume = '' THEN
        RAISE EXCEPTION 'a typed 巻次 cannot be blank' USING ERRCODE = '22023';
    END IF;
    SELECT a.id INTO v_id FROM shop_add AS a WHERE a.op_id = file_add_under_run.add_op_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no add with op_id %', file_add_under_run.add_op_id USING ERRCODE = 'P0002';
    END IF;
    SELECT k.reason, k.detail INTO v_reason, v_detail FROM shop_add_kept AS k WHERE k.shop_add_id = v_id;
    IF NOT FOUND THEN
        IF EXISTS (
            SELECT 1 FROM shop_add_run_choice AS rc
            WHERE
                rc.shop_add_id = v_id
                AND rc.著作_id = file_add_under_run.著作_id
                AND rc.edition_type = file_add_under_run.edition_type
                AND (SELECT rv.巻次 FROM shop_add_run_volume AS rv WHERE rv.shop_add_id = v_id)
                IS NOT DISTINCT FROM v_volume
        )
            AND NOT EXISTS (SELECT 1 FROM shop_add_added AS d WHERE d.shop_add_id = v_id)
            AND NOT EXISTS (SELECT 1 FROM shop_add_withdrawn AS w WHERE w.shop_add_id = v_id)
        THEN
            RETURN 'queued';
        END IF;
        RAISE EXCEPTION 'add % is not kept', file_add_under_run.add_op_id USING ERRCODE = '55000';
    END IF;
    IF NOT 'run' = ANY(kept_add_offers(v_reason, v_detail)) THEN
        RAISE EXCEPTION 'an add kept % (%) offers no edition run', v_reason, v_detail
            USING ERRCODE = '22023';
    END IF;
    IF v_detail <> 'edition ' || file_add_under_run.edition_type THEN
        RAISE EXCEPTION 'the add''s record is a % run, not %',
            substr(v_detail, 9), file_add_under_run.edition_type USING ERRCODE = '22023';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM 著作 AS w WHERE w.id = file_add_under_run.著作_id) THEN
        RAISE EXCEPTION 'no 著作 %', file_add_under_run.著作_id USING ERRCODE = '23503';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM 表現形 AS e WHERE e.著作_id = file_add_under_run.著作_id AND e.language = 'ja'
    ) THEN
        RAISE EXCEPTION '著作 % has no ja 表現形', file_add_under_run.著作_id USING ERRCODE = '22023';
    END IF;
    INSERT INTO shop_add_run_choice AS rc (shop_add_id, 著作_id, edition_type)
    VALUES (v_id, file_add_under_run.著作_id, file_add_under_run.edition_type)
    ON CONFLICT ON CONSTRAINT shop_add_run_choice_pkey DO UPDATE
        SET 著作_id = excluded.著作_id, edition_type = excluded.edition_type
        WHERE (rc.著作_id, rc.edition_type) IS DISTINCT FROM (excluded.著作_id, excluded.edition_type);
    IF v_volume IS NULL THEN
        DELETE FROM shop_add_run_volume AS rv WHERE rv.shop_add_id = v_id;
    ELSE
        INSERT INTO shop_add_run_volume AS rv (shop_add_id, 巻次) VALUES (v_id, v_volume)
        ON CONFLICT ON CONSTRAINT shop_add_run_volume_pkey DO UPDATE
            SET 巻次 = excluded.巻次
            WHERE rv.巻次 <> excluded.巻次;
    END IF;
    DELETE FROM shop_add_separate_work AS s WHERE s.shop_add_id = v_id;
    DELETE FROM shop_add_new_work AS n WHERE n.shop_add_id = v_id;
    PERFORM clear_kept(v_id);
    RETURN 'queued';
END;
$$;

COMMENT ON FUNCTION file_add_under_run(uuid, integer, edition_type, text) IS
'The owner files a kept add, by its op id, under a 著作 in the run of its record''s edition type,
with an optional 巻次 (NFKC-normalized and trimmed, as make_add_from_book''s): upserts
shop_add_run_choice and shop_add_run_volume (deleted when 巻次 is NULL), deletes any separate-work
or new-work choice, queues the add (clear_kept) and returns queued. A queued add that already has
that choice returns queued without writing. Errors: P0002 (no such add), 55000 (the add is added or
withdrawn, or queued without that choice), 22023 (its reason and detail offer no run, an edition
type other than the detail''s, a 著作 with no ja 表現形, or a blank 巻次), 23503 (no such 著作).
SECURITY DEFINER, for authenticated only (spec catalog/volume-drafts, "Filed under an existing
edition run", "A new edition run", "An edition run with a typed 巻次"; D5, D15 of
kept-add-actions; D3 of kept-add-new-work)';

ALTER FUNCTION choose_add_new_work(uuid, text, text) OWNER TO postgres;
ALTER FUNCTION choose_add_separate_work(uuid) OWNER TO postgres;
ALTER FUNCTION file_add_under_run(uuid, integer, edition_type, text) OWNER TO postgres;

--
-- shop_add_state: work_choice gains {kind: new, title, 巻次}, and offers
-- drops new as it drops make for an ISBN not beginning 9784 (D3). No new
-- column. Otherwise 20261221000800's last definition.
--

CREATE OR REPLACE VIEW shop_add_state WITH (security_invoker = true) AS
SELECT
    a.id AS shop_add_id,
    a.op_id,
    a.isbn,
    a.title,
    a.note,
    a.created_at,
    CASE
        WHEN d.shop_add_id IS NOT NULL THEN 'added'
        WHEN w.shop_add_id IS NOT NULL THEN 'withdrawn'
        WHEN k.shop_add_id IS NOT NULL THEN 'kept'
        ELSE 'queued'
    END AS state,
    coalesce(k.reason, w.kept_reason) AS reason,
    CASE WHEN k.shop_add_id IS NOT NULL THEN k.detail ELSE w.kept_detail END AS detail,
    d.個別資料_id,
    l.購入_id,
    a.copy_status,
    CASE WHEN k.reason = 'not_found' THEN k.modified_at + add_retry_interval() END AS next_retry_at,
    (
        SELECT
            jsonb_agg(
                jsonb_build_object('出版社_id', q.id, 'native_name', q.native_name)
                ORDER BY q.native_name, q.id
            )
        FROM shop_add_kept_publisher AS kp
        INNER JOIN 出版社 AS q ON kp.出版社_id = q.id
        WHERE kp.shop_add_id = a.id
    ) AS publishers,
    (
        SELECT
            jsonb_build_object(
                'title', f.title, 'creators', to_jsonb(f.creators), '出版者', f.出版者
            )
        FROM shop_add_found AS f
        WHERE f.shop_add_id = a.id
    ) AS found,
    (
        SELECT
            jsonb_build_object(
                'id', v.id,
                'name', v.name,
                'suggested', (
                    SELECT jsonb_build_object('出版社_id', q.id, 'native_name', q.native_name)
                    FROM publisher_variant_suggestion AS s
                    INNER JOIN 出版社 AS q ON s.出版社_id = q.id
                    WHERE s.variant_id = v.id
                )
            )
        FROM shop_add_kept_variant AS kv
        INNER JOIN publisher_variant AS v ON kv.variant_id = v.id
        WHERE kv.shop_add_id = a.id
    ) AS variant,
    coalesce(
        (
            SELECT jsonb_build_object('kind', 'new', 'title', nw.title, '巻次', nw.巻次)
            FROM shop_add_new_work AS nw
            WHERE nw.shop_add_id = a.id
        ),
        (
            SELECT jsonb_build_object('kind', 'separate')
            FROM shop_add_separate_work AS sw
            WHERE sw.shop_add_id = a.id
        ),
        (
            SELECT
                jsonb_build_object(
                    'kind', 'run', '著作_id', rc.著作_id, 'edition_type', rc.edition_type,
                    '巻次', rv.巻次
                )
            FROM shop_add_run_choice AS rc
            LEFT JOIN shop_add_run_volume AS rv ON rc.shop_add_id = rv.shop_add_id
            WHERE rc.shop_add_id = a.id
        )
    ) AS work_choice,
    coalesce((
        SELECT array_agg(o.offer ORDER BY o.n)
        FROM unnest(kept_add_offers(k.reason, k.detail)) WITH ORDINALITY AS o (offer, n)
        WHERE o.offer NOT IN ('make', 'new') OR a.isbn LIKE '9784%'
    ), '{}') AS offers,
    d.shop_add_id IS NOT NULL AND EXISTS (
        SELECT 1
        FROM release_awaiting_ndl AS m
        INNER JOIN 体現形 AS t ON m.体現形_id = t.id
        WHERE t.isbn = a.isbn
    ) AS awaiting_ndl,
    coalesce((
        SELECT jsonb_agg(jsonb_build_object('kind', aw.kind, 'detail', aw.detail) ORDER BY aw.kind)
        FROM shop_add_warning AS aw
        WHERE aw.shop_add_id = a.id
    ), '[]') AS warnings
FROM shop_add AS a
LEFT JOIN shop_add_added AS d ON a.id = d.shop_add_id
LEFT JOIN shop_add_kept AS k ON a.id = k.shop_add_id
LEFT JOIN shop_add_withdrawn AS w ON a.id = w.shop_add_id
LEFT JOIN shop_add_purchase AS p ON a.id = p.shop_add_id
LEFT JOIN purchase_line AS l ON p.purchase_line_id = l.id;

COMMENT ON VIEW shop_add_state IS
'Each add with its state: added (a copy), withdrawn (the owner gave up), kept (with a reason), or
queued (none); the status its copy gets; the purchase it was bought in, if any; for a not_found
add, when it is next looked up (next_retry_at); the 出版社 a kept add matched, by name
(publishers); the record its last keep read, as {title, creators, 出版者} (found; D1 of
shop-adds-polish); the variant a kept add names, as {id, name, suggested: {出版社_id, native_name} |
null} (variant); the owner''s work choice, as {kind: new, title, 巻次}, {kind: separate} or {kind:
run, 著作_id, edition_type, 巻次 | null} (work_choice; at most one exists); the actions a kept add
offers besides retry and withdraw, kept_add_offers with make and new only for an ISBN beginning
9784 (offers; empty unless kept); whether an added add''s 体現形 (the one holding its ISBN) awaits
NDL (awaiting_ndl); and its warnings, as [{kind, detail}] by kind (warnings; empty when none). A
withdrawn add keeps the reason it was kept for. Runs with the caller''s rights (spec
catalog/volume-drafts; D3, D5, D6, D17 of kept-add-actions; D3 of kept-add-new-work)';

--
-- Grants (kept-add-actions D14)
--

REVOKE EXECUTE ON FUNCTION choose_add_new_work(uuid, text, text)
FROM PUBLIC, anon, discovery_worker, service_role;
GRANT EXECUTE ON FUNCTION choose_add_new_work(uuid, text, text) TO authenticated;

-- No role writes it: choose_add_new_work is the only path.
REVOKE ALL ON shop_add_new_work FROM anon, authenticated, discovery_worker;
GRANT SELECT ON shop_add_new_work TO authenticated, discovery_worker;
