-- kept-add-actions (#309; specs catalog/collection-model and
-- catalog/volume-drafts; design D1, D2, D3, D5, D13, D14). Part 1: 出版社 name
-- variants (publisher_variant, with its link and suggestion side tables), the
-- name view publisher_name, a kept add's variant (shop_add_kept_variant),
-- the owner's link and create functions, keep_add's sixth argument, one helper
-- that deletes a kept add's rows (clear_kept), and the backfill of the adds
-- kept unknown_publisher. Part 2: the actions a kept add offers
-- (kept_add_offers), the owner's work choices (a separate work, or a run of an
-- edition type), and shop_add_state's variant, work_choice and offers.
--
-- Blank names: btrim strips only U+0020, so names are trimmed of all white
-- space (\s, which takes in U+3000 and tabs) and a name whose
-- publisher_name_key is empty is blank.

--
-- publisher_name_key: the key a printed name is unique under (D1)
--

CREATE FUNCTION publisher_name_key(name text)
RETURNS text
LANGUAGE sql
IMMUTABLE
AS $$ SELECT regexp_replace(normalize($1, NFKC), '\s+', '', 'g') $$;

COMMENT ON FUNCTION publisher_name_key(text) IS
'A printed 出版社 name as matching compares it: NFKC (which maps U+3000 to a space), with all white
space removed, as the worker''s ndl._norm does. publisher_variant is unique on it (spec
catalog/collection-model, "A variant is recorded once"; D1 of kept-add-actions). IMMUTABLE and not
SECURITY DEFINER, since it reads no table and is an index expression: like add_retry_interval, the
one exception to "every function SECURITY DEFINER" (preflight F18)';

--
-- Variants, their link and their suggestion (D1, D2)
--

CREATE TABLE publisher_variant (
    id serial PRIMARY KEY,
    name text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT publisher_variant_name_key UNIQUE (name),
    CONSTRAINT publisher_variant_name_check CHECK (publisher_name_key(name) <> '')
);

CREATE UNIQUE INDEX publisher_variant_name_key_idx ON publisher_variant (publisher_name_key(name));

COMMENT ON TABLE publisher_variant IS
'A 出版者 name as first printed on a record that matched no 出版社, recorded by the worker: unlinked
until the owner links it to a 出版社 (publisher_variant_link), and matching nothing until then.
Unique after publisher_name_key, so 「ＫＡＤＯＫＡＷＡ」 and 「KADOKAWA」 are one variant (spec
catalog/collection-model; D1 of kept-add-actions)
FD: id -> name';
COMMENT ON INDEX publisher_variant_name_key_idx IS
'One variant per name under publisher_name_key: record_publisher_variant''s ON CONFLICT target (D1
of kept-add-actions)';

CREATE TABLE publisher_variant_link (
    variant_id integer PRIMARY KEY REFERENCES publisher_variant (id) ON DELETE RESTRICT,
    出版社_id integer NOT NULL REFERENCES 出版社 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX publisher_variant_link_出版社_id_idx ON publisher_variant_link (出版社_id);

COMMENT ON TABLE publisher_variant_link IS
'The 出版社 a variant names, set once by the owner (link_publisher_variant or
create_publisher_for_variant) and never changed: a linked variant matches its 出版社 through
publisher_name (ADR-006 §3; spec catalog/collection-model; D2 of kept-add-actions)
FD: variant_id -> 出版社_id';

CREATE TABLE publisher_variant_suggestion (
    variant_id integer PRIMARY KEY REFERENCES publisher_variant (id) ON DELETE RESTRICT,
    出版社_id integer NOT NULL REFERENCES 出版社 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX publisher_variant_suggestion_出版社_id_idx ON publisher_variant_suggestion (出版社_id);

COMMENT ON TABLE publisher_variant_suggestion IS
'The 出版社 the worker suggests for an unlinked variant (the first suggestion stands); linking the
variant deletes it. Only record_publisher_variant writes it, and only while the variant is unlinked
(ADR-006 §3; spec catalog/collection-model; D2 of kept-add-actions)
FD: variant_id -> 出版社_id';

--
-- A kept add's variant (D3)
--

CREATE TABLE shop_add_kept_variant (
    shop_add_id integer PRIMARY KEY REFERENCES shop_add_kept (shop_add_id) ON DELETE RESTRICT,
    variant_id integer NOT NULL REFERENCES publisher_variant (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX shop_add_kept_variant_variant_id_idx ON shop_add_kept_variant (variant_id);

COMMENT ON TABLE shop_add_kept_variant IS
'The variant a kept add''s printed 出版者 was recorded as: replaced by every keep_add, deleted with
the kept row (clear_kept). Linking the variant queues the adds kept unknown_publisher that name it
(ADR-006 §3; spec catalog/volume-drafts; D3 of kept-add-actions)
FD: shop_add_id -> variant_id';

CREATE TRIGGER set_publisher_variant_modified_at BEFORE UPDATE ON publisher_variant
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_publisher_variant_link_modified_at BEFORE UPDATE ON publisher_variant_link
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_publisher_variant_suggestion_modified_at BEFORE UPDATE ON publisher_variant_suggestion
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_shop_add_kept_variant_modified_at BEFORE UPDATE ON shop_add_kept_variant
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- publisher_name: the names a printed 出版者 is matched against (D1)
--

CREATE VIEW publisher_name WITH (security_invoker = true) AS
SELECT
    q.id AS 出版社_id,
    q.native_name AS name,
    'native'::text AS kind
FROM 出版社 AS q
UNION ALL
SELECT
    l.出版社_id,
    v.name,
    'variant'::text AS kind
FROM publisher_variant_link AS l
INNER JOIN publisher_variant AS v ON l.variant_id = v.id;

COMMENT ON VIEW publisher_name IS
'Every name of each 出版社: its native name (kind native) and each linked variant''s name (kind
variant). An unlinked variant is absent, so it matches nothing. The worker and discovery match a
printed 出版者 against these names; several names of one 出版社 count as that one 出版社. Runs with
the caller''s rights (spec catalog/collection-model; D1 of kept-add-actions)';

--
-- clear_kept: the one place a kept add's rows are deleted (D3)
--

CREATE FUNCTION clear_kept(shop_add_id integer)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    DELETE FROM shop_add_kept_publisher AS kp WHERE kp.shop_add_id = clear_kept.shop_add_id;
    DELETE FROM shop_add_kept_variant AS kv WHERE kv.shop_add_id = clear_kept.shop_add_id;
    DELETE FROM shop_add_kept AS k WHERE k.shop_add_id = clear_kept.shop_add_id;
END;
$$;

COMMENT ON FUNCTION clear_kept(integer) IS
'Deletes a kept add''s kept 出版社 rows, its kept variant row, then its kept row, so the add is
queued. The caller holds the add''s lock. No errors of its own. Internal: SECURITY DEFINER,
executable by no API role (D3 of kept-add-actions)';

--
-- record_publisher_variant: the worker records a printed name (D2)
--

CREATE FUNCTION record_publisher_variant(name text, suggested integer DEFAULT NULL)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
#variable_conflict use_column
DECLARE
    v_name text := regexp_replace(record_publisher_variant.name, '^\s+|\s+$', '', 'g');
    v_id integer;
    v_recorded boolean := false;
BEGIN
    IF coalesce(publisher_name_key(v_name), '') = '' THEN
        RAISE EXCEPTION 'a variant needs a name' USING ERRCODE = '22023';
    END IF;
    INSERT INTO publisher_variant AS pv (name) VALUES (v_name)
    ON CONFLICT ((publisher_name_key(name))) DO NOTHING
    RETURNING pv.id INTO v_id;
    IF v_id IS NOT NULL THEN
        v_recorded := true;
    ELSE
        SELECT pv.id INTO v_id FROM publisher_variant AS pv
        WHERE publisher_name_key(pv.name) = publisher_name_key(v_name);
    END IF;
    IF record_publisher_variant.suggested IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM publisher_variant_link AS l WHERE l.variant_id = v_id)
        AND NOT EXISTS (SELECT 1 FROM publisher_variant_suggestion AS s WHERE s.variant_id = v_id)
    THEN
        INSERT INTO publisher_variant_suggestion (variant_id, 出版社_id)
        VALUES (v_id, record_publisher_variant.suggested);
        v_recorded := true;
    END IF;
    RETURN jsonb_build_object('id', v_id, 'recorded', v_recorded);
END;
$$;

COMMENT ON FUNCTION record_publisher_variant(text, integer) IS
'Records a printed 出版者 name as a variant, once under publisher_name_key, and, when suggested is
given and the variant is unlinked with no suggestion, suggests that 出版社. Returns {id, recorded}:
recorded is true when it wrote a new variant or a new suggestion. Errors: 22023 (a blank name),
23503 (a suggested 出版社 that does not exist). SECURITY DEFINER, for discovery_worker only (spec
catalog/collection-model, "A variant is recorded once"; D2 of kept-add-actions)';

--
-- Linking (D2). _link_variant holds the steps link and create share.
--

CREATE FUNCTION _link_variant(variant_id integer, 出版社_id integer)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_linked integer;
    v_add integer;
BEGIN
    PERFORM 1 FROM publisher_variant AS v WHERE v.id = _link_variant.variant_id FOR NO KEY UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no variant %', _link_variant.variant_id USING ERRCODE = 'P0002';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM 出版社 AS q WHERE q.id = _link_variant.出版社_id) THEN
        RAISE EXCEPTION 'no 出版社 %', _link_variant.出版社_id USING ERRCODE = '23503';
    END IF;
    SELECT l.出版社_id INTO v_linked
    FROM publisher_variant_link AS l WHERE l.variant_id = _link_variant.variant_id;
    IF FOUND THEN
        IF v_linked <> _link_variant.出版社_id THEN
            RAISE EXCEPTION 'variant % is linked to 出版社 %', _link_variant.variant_id, v_linked
                USING ERRCODE = '55000';
        END IF;
    ELSE
        INSERT INTO publisher_variant_link (variant_id, 出版社_id)
        VALUES (_link_variant.variant_id, _link_variant.出版社_id);
        DELETE FROM publisher_variant_suggestion AS s WHERE s.variant_id = _link_variant.variant_id;
    END IF;
    -- Queue the adds waiting on this name, also on a repeat: the worker may
    -- have kept one again after the first link (preflight F11).
    FOR v_add IN
        SELECT a.id
        FROM shop_add AS a
        INNER JOIN shop_add_kept AS k ON a.id = k.shop_add_id
        INNER JOIN shop_add_kept_variant AS kv ON a.id = kv.shop_add_id
        WHERE kv.variant_id = _link_variant.variant_id AND k.reason = 'unknown_publisher'
        ORDER BY a.id
        FOR UPDATE OF a
    LOOP
        PERFORM clear_kept(v_add);
    END LOOP;
    RETURN 'linked';
END;
$$;

COMMENT ON FUNCTION _link_variant(integer, integer) IS
'Links a variant to a 出版社 and deletes its suggestion; already linked to that 出版社, writes no
link. Either way, queues (clear_kept) every add kept unknown_publisher that names the variant, so a
repeat after the worker kept one again still queues it. Returns linked. Errors: P0002 (no such
variant), 23503 (no such 出版社), 55000 (linked to another 出版社). Internal: SECURITY DEFINER,
executable by no API role (D2 of kept-add-actions; preflight F11)';

CREATE FUNCTION link_publisher_variant(variant_id integer, 出版社_id integer)
RETURNS text
LANGUAGE sql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$ SELECT _link_variant($1, $2) $$;

COMMENT ON FUNCTION link_publisher_variant(integer, integer) IS
'The owner links a variant to a 出版社: inserts the link, deletes the suggestion, queues the adds
kept unknown_publisher that name it, and returns linked. A repeat writes no link, but queues any add
kept again since. Errors: P0002 (no such variant), 23503 (no such 出版社), 55000 (linked to another
出版社: a linked variant stays linked). SECURITY DEFINER, for authenticated only (spec
catalog/collection-model and catalog/volume-drafts, "Linking twice"; D2, D15 of kept-add-actions)';

CREATE FUNCTION create_publisher_for_variant(variant_id integer, native_name text, english_name text)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_native text := regexp_replace(create_publisher_for_variant.native_name, '^\s+|\s+$', '', 'g');
    v_english text := regexp_replace(create_publisher_for_variant.english_name, '^\s+|\s+$', '', 'g');
    v_id integer;
BEGIN
    IF coalesce(publisher_name_key(v_native), '') = '' OR coalesce(publisher_name_key(v_english), '') = '' THEN
        RAISE EXCEPTION 'a 出版社 needs a native and an English name' USING ERRCODE = '22023';
    END IF;
    PERFORM 1 FROM publisher_variant AS v
    WHERE v.id = create_publisher_for_variant.variant_id FOR NO KEY UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no variant %', create_publisher_for_variant.variant_id USING ERRCODE = 'P0002';
    END IF;
    SELECT q.id INTO v_id FROM 出版社 AS q WHERE q.native_name = v_native;
    IF NOT FOUND THEN
        IF EXISTS (
            SELECT 1 FROM publisher_variant_link AS l
            WHERE l.variant_id = create_publisher_for_variant.variant_id
        ) THEN
            RAISE EXCEPTION 'variant % is linked to another 出版社', create_publisher_for_variant.variant_id
                USING ERRCODE = '55000';
        END IF;
        INSERT INTO 出版社 (native_name, english_name) VALUES (v_native, v_english)
        RETURNING id INTO v_id;
    END IF;
    RETURN _link_variant(create_publisher_for_variant.variant_id, v_id);
END;
$$;

COMMENT ON FUNCTION create_publisher_for_variant(integer, text, text) IS
'The owner creates a 出版社 for a variant and links it in one write: both names are trimmed; a
出版社 with that native name is linked to and none is created; otherwise a 出版社 (country jp) is
inserted and linked. Linking is _link_variant''s, so the adds kept unknown_publisher that name the
variant are queued, and a repeat returns linked without writing. Errors: 22023 (an empty native or
English name), P0002 (no such variant), 55000 (linked to another 出版社). SECURITY DEFINER, for
authenticated only (spec catalog/collection-model; D2, D15 of kept-add-actions)';

--
-- keep_add: a sixth argument, the variant the printed 出版者 was recorded as (D3)
--

DROP FUNCTION keep_add(integer, shop_add_kept_reason, text, integer[], jsonb);

CREATE FUNCTION keep_add(
    shop_add_id integer,
    reason shop_add_kept_reason,
    detail text DEFAULT NULL,
    publishers integer[] DEFAULT NULL,
    found jsonb DEFAULT NULL,
    variant integer DEFAULT NULL
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    -- The parameter is read by position: inside PL/pgSQL, found names the
    -- FOUND status variable, which shadows it.
    v_found jsonb := $5;
BEGIN
    PERFORM 1 FROM shop_add AS a WHERE a.id = keep_add.shop_add_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'shop_add % not found', keep_add.shop_add_id USING ERRCODE = 'P0002';
    END IF;
    IF EXISTS (SELECT 1 FROM shop_add_added AS d WHERE d.shop_add_id = keep_add.shop_add_id) THEN
        RAISE EXCEPTION 'shop_add % is already added', keep_add.shop_add_id
            USING ERRCODE = '55000';
    END IF;
    IF EXISTS (SELECT 1 FROM shop_add_withdrawn AS w WHERE w.shop_add_id = keep_add.shop_add_id) THEN
        RETURN;
    END IF;

    INSERT INTO shop_add_kept (shop_add_id, reason, detail)
    VALUES (keep_add.shop_add_id, keep_add.reason, keep_add.detail)
    ON CONFLICT ON CONSTRAINT shop_add_kept_pkey DO UPDATE
        SET reason = excluded.reason, detail = excluded.detail;

    DELETE FROM shop_add_kept_publisher AS kp WHERE kp.shop_add_id = keep_add.shop_add_id;
    INSERT INTO shop_add_kept_publisher (shop_add_id, 出版社_id)
    SELECT DISTINCT keep_add.shop_add_id, u.id
    FROM unnest(keep_add.publishers) AS u (id);

    IF keep_add.variant IS NULL THEN
        DELETE FROM shop_add_kept_variant AS kv WHERE kv.shop_add_id = keep_add.shop_add_id;
    ELSE
        INSERT INTO shop_add_kept_variant AS kv (shop_add_id, variant_id)
        VALUES (keep_add.shop_add_id, keep_add.variant)
        ON CONFLICT ON CONSTRAINT shop_add_kept_variant_pkey DO UPDATE
            SET variant_id = excluded.variant_id
            WHERE kv.variant_id <> excluded.variant_id;
    END IF;

    IF v_found IS NULL THEN
        DELETE FROM shop_add_found AS f WHERE f.shop_add_id = keep_add.shop_add_id;
    ELSE
        INSERT INTO shop_add_found (shop_add_id, title, creators, 出版者)
        VALUES (
            keep_add.shop_add_id,
            v_found ->> 'title',
            coalesce(
                ARRAY(SELECT jsonb_array_elements_text(v_found -> 'creators')), '{}'
            ),
            v_found ->> '出版者'
        )
        ON CONFLICT ON CONSTRAINT shop_add_found_pkey DO UPDATE
            SET title = excluded.title, creators = excluded.creators, 出版者 = excluded.出版者;
    END IF;
END;
$$;

ALTER FUNCTION keep_add(integer, shop_add_kept_reason, text, integer[], jsonb, integer) OWNER TO postgres;

COMMENT ON FUNCTION keep_add(integer, shop_add_kept_reason, text, integer[], jsonb, integer) IS
'Keeps an add for the owner, with its reason and detail, the 出版社 its record matched
(publishers, each distinct id one shop_add_kept_publisher row; a repeat replaces them), the
one record it read (found, {title, creators, 出版者}: upserted into shop_add_found; NULL deletes
it, as the add was kept without a single record), and the variant its printed 出版者 was recorded
as (variant: the shop_add_kept_variant row, replaced; NULL deletes it). A repeat replaces the reason
and detail and advances modified_at, which dates the weekly retry of a not_found add. A withdrawn
add is left alone: it returns without writing. Errors: P0002 (no such add), 55000 (the add is
added), 23503 (a 出版社 or variant that does not exist), 23502 (found without a title or 出版者).
SECURITY DEFINER, for discovery_worker only (spec catalog/volume-drafts; design D4, D9 of
settle-kept-adds, D1 of shop-adds-polish, D3 of kept-add-actions)';

--
-- retry_add, choose_add_publisher and withdraw_add delete the kept rows
-- through clear_kept (D3): same signatures, so their grants stand.
--

CREATE OR REPLACE FUNCTION retry_add(add_op_id uuid)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_id integer;
BEGIN
    SELECT a.id INTO v_id FROM shop_add AS a WHERE a.op_id = retry_add.add_op_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no add with op_id %', retry_add.add_op_id USING ERRCODE = 'P0002';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM shop_add_kept AS k WHERE k.shop_add_id = v_id)
        AND NOT EXISTS (SELECT 1 FROM shop_add_added AS d WHERE d.shop_add_id = v_id)
        AND NOT EXISTS (SELECT 1 FROM shop_add_withdrawn AS w WHERE w.shop_add_id = v_id)
    THEN
        RETURN 'queued';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM shop_add_kept AS k WHERE k.shop_add_id = v_id) THEN
        RAISE EXCEPTION 'add % is not kept', retry_add.add_op_id USING ERRCODE = '55000';
    END IF;
    PERFORM clear_kept(v_id);
    RETURN 'queued';
END;
$$;

CREATE OR REPLACE FUNCTION choose_add_publisher(add_op_id uuid, 出版社_id integer)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_id integer;
    v_kept boolean;
BEGIN
    SELECT a.id INTO v_id FROM shop_add AS a WHERE a.op_id = choose_add_publisher.add_op_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no add with op_id %', choose_add_publisher.add_op_id USING ERRCODE = 'P0002';
    END IF;
    IF EXISTS (SELECT 1 FROM shop_add_added AS d WHERE d.shop_add_id = v_id)
        OR EXISTS (SELECT 1 FROM shop_add_withdrawn AS w WHERE w.shop_add_id = v_id)
    THEN
        RAISE EXCEPTION 'add % is not kept', choose_add_publisher.add_op_id USING ERRCODE = '55000';
    END IF;
    v_kept := EXISTS (SELECT 1 FROM shop_add_kept AS k WHERE k.shop_add_id = v_id);
    IF NOT v_kept THEN
        IF EXISTS (
            SELECT 1 FROM shop_add_publisher_choice AS c
            WHERE c.shop_add_id = v_id AND c.出版社_id = choose_add_publisher.出版社_id
        ) THEN
            RETURN 'queued';
        END IF;
        RAISE EXCEPTION 'add % is not kept', choose_add_publisher.add_op_id USING ERRCODE = '55000';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM shop_add_kept_publisher AS kp
        WHERE kp.shop_add_id = v_id AND kp.出版社_id = choose_add_publisher.出版社_id
    ) THEN
        RAISE EXCEPTION '出版社 % is not one add % names',
            choose_add_publisher.出版社_id, choose_add_publisher.add_op_id
            USING ERRCODE = '22023';
    END IF;
    INSERT INTO shop_add_publisher_choice (shop_add_id, 出版社_id)
    VALUES (v_id, choose_add_publisher.出版社_id)
    ON CONFLICT ON CONSTRAINT shop_add_publisher_choice_pkey DO UPDATE
        SET 出版社_id = excluded.出版社_id;
    PERFORM clear_kept(v_id);
    RETURN 'queued';
END;
$$;

CREATE OR REPLACE FUNCTION withdraw_add(add_op_id uuid)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_id integer;
BEGIN
    SELECT a.id INTO v_id FROM shop_add AS a WHERE a.op_id = withdraw_add.add_op_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no add with op_id %', withdraw_add.add_op_id USING ERRCODE = 'P0002';
    END IF;
    IF EXISTS (SELECT 1 FROM shop_add_withdrawn AS w WHERE w.shop_add_id = v_id) THEN
        RETURN 'withdrawn';
    END IF;
    IF EXISTS (SELECT 1 FROM shop_add_purchase AS p WHERE p.shop_add_id = v_id)
        OR EXISTS (SELECT 1 FROM shop_add_added AS d WHERE d.shop_add_id = v_id)
        OR NOT EXISTS (SELECT 1 FROM shop_add_kept AS k WHERE k.shop_add_id = v_id)
    THEN
        RAISE EXCEPTION 'add % cannot be withdrawn', withdraw_add.add_op_id USING ERRCODE = '55000';
    END IF;
    INSERT INTO shop_add_withdrawn (shop_add_id, kept_reason, kept_detail)
    SELECT k.shop_add_id, k.reason, k.detail FROM shop_add_kept AS k WHERE k.shop_add_id = v_id;
    PERFORM clear_kept(v_id);
    RETURN 'withdrawn';
END;
$$;

COMMENT ON FUNCTION retry_add(uuid) IS
'Sends a kept add back to the queue, by its op id, so the processor looks it up again: deletes its
kept rows (clear_kept: kept 出版社, kept variant, kept) and returns queued. A queued add returns
queued without writing. Errors: P0002 (no such add), 55000 (the add is added or withdrawn).
SECURITY DEFINER, for authenticated only (spec catalog/volume-drafts; ADR-007; D6 of
settle-kept-adds, D3 of kept-add-actions)';
COMMENT ON FUNCTION choose_add_publisher(uuid, integer) IS
'Records the owner''s choice among the 出版社 a kept add named, by the add''s op id, and queues the
add: upserts shop_add_publisher_choice, deletes the kept rows (clear_kept), and returns queued. A
queued add that already has that choice returns queued without writing. Errors: P0002 (no such
add), 55000 (the add is added or withdrawn, or queued without that choice), 22023 (a 出版社 the
kept add does not name). SECURITY DEFINER, for authenticated only (spec catalog/volume-drafts;
ADR-007; D6 of settle-kept-adds, D3 of kept-add-actions)';
COMMENT ON FUNCTION withdraw_add(uuid) IS
'Withdraws a kept add, by its op id: moves its reason and detail to shop_add_withdrawn, deletes its
kept rows (clear_kept), and returns withdrawn. A withdrawn add returns withdrawn without writing.
Errors: P0002 (no such add), 55000 (the add is bought, added or queued). SECURITY DEFINER, for
authenticated only (spec catalog/volume-drafts; ADR-007; D6 of settle-kept-adds, D3 of
kept-add-actions)';

--
-- Backfill (D13): each add kept unknown_publisher gets the variant of its
-- printed 出版者, unlinked, with no suggestion. On euterpe, add 11 gets
-- ＫＡＤＯＫＡＷＡ.
--

CREATE FUNCTION _backfill_kept_variants()
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_add record;
    v_count integer := 0;
BEGIN
    FOR v_add IN
        SELECT k.shop_add_id, coalesce(f.出版者, k.detail) AS printed
        FROM shop_add_kept AS k
        LEFT JOIN shop_add_found AS f ON k.shop_add_id = f.shop_add_id
        WHERE
            k.reason = 'unknown_publisher'
            AND publisher_name_key(coalesce(f.出版者, k.detail)) <> ''
            AND NOT EXISTS (
                SELECT 1 FROM shop_add_kept_variant AS kv WHERE kv.shop_add_id = k.shop_add_id
            )
        ORDER BY k.shop_add_id
    LOOP
        INSERT INTO shop_add_kept_variant (shop_add_id, variant_id)
        VALUES (v_add.shop_add_id, (record_publisher_variant(v_add.printed) ->> 'id')::integer);
        v_count := v_count + 1;
    END LOOP;
    RETURN v_count;
END;
$$;

COMMENT ON FUNCTION _backfill_kept_variants() IS
'Gives each add kept unknown_publisher with no kept variant the variant of its printed 出版者
(coalesce(shop_add_found.出版者, shop_add_kept.detail)), recorded unlinked with no suggestion, and
returns how many it gave. A repeat writes nothing. Called once by the kept-add-actions migration.
No errors of its own. Internal: SECURITY DEFINER, executable by no API role (D13 of
kept-add-actions; preflight F3)';

ALTER FUNCTION clear_kept(integer) OWNER TO postgres;
ALTER FUNCTION record_publisher_variant(text, integer) OWNER TO postgres;
ALTER FUNCTION _link_variant(integer, integer) OWNER TO postgres;
ALTER FUNCTION link_publisher_variant(integer, integer) OWNER TO postgres;
ALTER FUNCTION create_publisher_for_variant(integer, text, text) OWNER TO postgres;
ALTER FUNCTION _backfill_kept_variants() OWNER TO postgres;

SELECT _backfill_kept_variants();

--
-- Grants (D14). supabase/postgres grants EXECUTE on new functions to the API
-- roles, and PostgreSQL to PUBLIC.
--

REVOKE EXECUTE ON FUNCTION publisher_name_key(text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION publisher_name_key(text) TO authenticated, discovery_worker, service_role;

REVOKE ALL ON FUNCTION
clear_kept(integer),
_link_variant(integer, integer),
_backfill_kept_variants()
FROM PUBLIC, anon, authenticated, service_role, discovery_worker;

REVOKE EXECUTE ON FUNCTION
record_publisher_variant(text, integer),
keep_add(integer, shop_add_kept_reason, text, integer[], jsonb, integer)
FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION
record_publisher_variant(text, integer),
keep_add(integer, shop_add_kept_reason, text, integer[], jsonb, integer)
TO discovery_worker;

REVOKE EXECUTE ON FUNCTION
link_publisher_variant(integer, integer),
create_publisher_for_variant(integer, text, text)
FROM PUBLIC, anon, discovery_worker, service_role;
GRANT EXECUTE ON FUNCTION
link_publisher_variant(integer, integer),
create_publisher_for_variant(integer, text, text)
TO authenticated;

-- No role writes these: the functions above are the only path.
REVOKE ALL ON publisher_variant, publisher_variant_link, publisher_variant_suggestion,
shop_add_kept_variant, publisher_name
FROM anon, authenticated, discovery_worker;
GRANT SELECT ON publisher_variant, publisher_variant_link, publisher_variant_suggestion,
shop_add_kept_variant, publisher_name
TO authenticated, discovery_worker;

--
-- Part 2. kept_add_offers: the actions a kept add offers (D5)
--

CREATE FUNCTION kept_add_offers(reason shop_add_kept_reason, detail text)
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
            (5, 'run', $1 = 'ambiguous' AND $2 ~ '^edition (新装版|文庫版|完全版|愛蔵版)$')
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
with "several works", "no volume", "work unconfirmed" or "spin-off: …") and run (an edition run:
ambiguous with "edition 新装版|文庫版|完全版|愛蔵版"). Retry and withdraw are always offered and not
listed. The details are the worker''s own: raised as _Keep, or by a direct _keep, in
scripts/discover/adds.py (tests/discover/test_offers.py fails when it raises one this does not
know), and apply_add''s already_tracked (no detail; 370 pins it). No errors. IMMUTABLE and
not SECURITY DEFINER, since it reads no table: like add_retry_interval and publisher_name_key, the
exception to "every function SECURITY DEFINER" (preflight F18; spec catalog/volume-drafts, "The
owner settles a kept add"; D5 of kept-add-actions)';

--
-- The owner's work choices (D5): they outlive the kept row, and the processor
-- reads them on the add's next pass.
--

CREATE TABLE shop_add_separate_work (
    shop_add_id integer PRIMARY KEY REFERENCES shop_add (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE shop_add_separate_work IS
'The owner chose a separate work for an add kept ambiguous: when its record is next read, the
processor creates a new 著作 and 表現形 for it, as when no 著作 matches (for a spin-off subtitle,
titled with it). Written only by choose_add_separate_work; outlives the kept row (ADR-006 §3; spec
catalog/volume-drafts, "The owner settles a kept add"; D5 of kept-add-actions)';

CREATE TABLE shop_add_run_choice (
    shop_add_id integer PRIMARY KEY REFERENCES shop_add (id) ON DELETE RESTRICT,
    著作_id integer NOT NULL REFERENCES 著作 (id) ON DELETE RESTRICT,
    edition_type edition_type NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT shop_add_run_choice_edition_type_check CHECK (
        edition_type IN ('新装版', '文庫版', '完全版', '愛蔵版')
    )
);

CREATE INDEX shop_add_run_choice_著作_id_idx ON shop_add_run_choice (著作_id);

COMMENT ON TABLE shop_add_run_choice IS
'The owner filed an add kept for an edition marker under a 著作: when its record is next read, the
processor files it in the run of that edition type under the 著作''s ja 表現形 (the run is made when
the 表現形 has none). Written only by file_add_under_run; outlives the kept row (ADR-006 §3; spec
catalog/volume-drafts, "The owner settles a kept add"; D5 of kept-add-actions)
FD: shop_add_id -> 著作_id, edition_type';

CREATE TABLE shop_add_run_volume (
    shop_add_id integer PRIMARY KEY REFERENCES shop_add_run_choice (shop_add_id) ON DELETE RESTRICT,
    巻次 text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT shop_add_run_volume_巻次_check CHECK (巻次 ~ '\S')
);

COMMENT ON TABLE shop_add_run_volume IS
'The 巻次 the owner typed with a run choice, used instead of the record''s; absent when none was
typed (no NULL: ADR-006). Written only by file_add_under_run (spec catalog/volume-drafts, "An
edition run with a typed 巻次"; D5 of kept-add-actions)
FD: shop_add_id -> 巻次';

CREATE TRIGGER set_shop_add_separate_work_modified_at BEFORE UPDATE ON shop_add_separate_work
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_shop_add_run_choice_modified_at BEFORE UPDATE ON shop_add_run_choice
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_shop_add_run_volume_modified_at BEFORE UPDATE ON shop_add_run_volume
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

CREATE FUNCTION choose_add_separate_work(add_op_id uuid)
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
    PERFORM clear_kept(v_id);
    RETURN 'queued';
END;
$$;

COMMENT ON FUNCTION choose_add_separate_work(uuid) IS
'The owner chooses a separate work for a kept add, by its op id: records shop_add_separate_work,
deletes any run choice, queues the add (clear_kept) and returns queued. A queued add that already
has the choice returns queued without writing. Errors: P0002 (no such add), 55000 (the add is
added or withdrawn, or queued without the choice), 22023 (its reason and detail offer no separate
work: kept_add_offers). SECURITY DEFINER, for authenticated only (spec catalog/volume-drafts, "A
separate work"; D5, D15 of kept-add-actions)';

CREATE FUNCTION file_add_under_run(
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
    PERFORM clear_kept(v_id);
    RETURN 'queued';
END;
$$;

COMMENT ON FUNCTION file_add_under_run(uuid, integer, edition_type, text) IS
'The owner files a kept add, by its op id, under a 著作 in the run of its record''s edition type,
with an optional 巻次 (NFKC-normalized and trimmed, as make_add_from_book''s): upserts shop_add_run_choice and shop_add_run_volume (deleted when
巻次 is NULL), deletes any separate-work choice, queues the add (clear_kept) and returns queued. A
queued add that already has that choice returns queued without writing. Errors: P0002 (no such
add), 55000 (the add is added or withdrawn, or queued without that choice), 22023 (its reason and
detail offer no run, an edition type other than the detail''s, a 著作 with no ja 表現形, or a blank
巻次), 23503 (no such 著作). SECURITY DEFINER, for authenticated only (spec catalog/volume-drafts,
"Filed under an existing edition run", "A new edition run", "An edition run with a typed 巻次"; D5,
D15 of kept-add-actions)';

ALTER FUNCTION choose_add_separate_work(uuid) OWNER TO postgres;
ALTER FUNCTION file_add_under_run(uuid, integer, edition_type, text) OWNER TO postgres;

--
-- shop_add_state gains variant, work_choice and offers, appended (D3, D5)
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
        WHERE o.offer <> 'make' OR a.isbn LIKE '9784%'
    ), '{}') AS offers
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
null} (variant); the owner''s work choice, as {kind: separate} or {kind: run, 著作_id,
edition_type, 巻次 | null} (work_choice); and the actions a kept add offers besides retry and
withdraw, kept_add_offers with make only for an ISBN beginning 9784 (offers; empty unless kept). A
withdrawn add keeps the reason it was kept for. Runs with the caller''s rights (spec
catalog/volume-drafts; D3, D5 of kept-add-actions)';

--
-- Part 2 grants (D14)
--

REVOKE EXECUTE ON FUNCTION kept_add_offers(shop_add_kept_reason, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION kept_add_offers(shop_add_kept_reason, text)
TO authenticated, discovery_worker, service_role;

REVOKE EXECUTE ON FUNCTION
choose_add_separate_work(uuid),
file_add_under_run(uuid, integer, edition_type, text)
FROM PUBLIC, anon, discovery_worker, service_role;
GRANT EXECUTE ON FUNCTION
choose_add_separate_work(uuid),
file_add_under_run(uuid, integer, edition_type, text)
TO authenticated;

-- No role writes these: the functions above are the only path.
REVOKE ALL ON shop_add_separate_work, shop_add_run_choice, shop_add_run_volume
FROM anon, authenticated, discovery_worker;
GRANT SELECT ON shop_add_separate_work, shop_add_run_choice, shop_add_run_volume
TO authenticated, discovery_worker;

--
-- Part 3. Awaiting NDL (D6), the add warnings (D17), apply_add's edition
-- types and without-ISBN branch (D8, D9), make from the book (D7), and the
-- snapshot views (D11).
--

CREATE TABLE release_awaiting_ndl (
    体現形_id integer PRIMARY KEY REFERENCES 体現形 (id) ON DELETE RESTRICT,
    next_lookup_at timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE release_awaiting_ndl IS
'A 体現形 made from the book (make_add_from_book) that awaits NDL: the processor looks its ISBN up
when next_lookup_at is past, then weekly (note_release_unconfirmed), until one record confirms it
(confirm_release, which deletes the row). Only apply_add inserts a row and only the worker''s
functions change or delete one; the owner reads it (ADR-006 §3; spec catalog/volume-drafts, "A
volume made from the book awaits NDL"; D6 of kept-add-actions)
FD: 体現形_id -> next_lookup_at';

CREATE TABLE shop_add_warning (
    shop_add_id integer NOT NULL REFERENCES shop_add (id) ON DELETE RESTRICT,
    kind text NOT NULL,
    detail text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (shop_add_id, kind),
    CONSTRAINT shop_add_warning_kind_check CHECK (kind IN ('publisher_differs', 'publisher_only_match')),
    CONSTRAINT shop_add_warning_detail_check CHECK (detail ~ '\S')
);

COMMENT ON TABLE shop_add_warning IS
'Something worth a look on a settled add, once per kind: publisher_differs (make_add_from_book
reused a 体現形 of another 出版社 than the form''s; written by _warn_add) or publisher_only_match
(the worker''s title match was confirmed by the 出版社 alone; record_add_warning). It neither keeps
nor queues the add; shop_add_state.warnings shows it on the card. Never deleted; nobody has DML
(ADR-006 §3; spec catalog/volume-drafts, "A warning on a settled add is kept for the owner"; D17
of kept-add-actions; preflight F8)
FD: shop_add_id, kind -> detail';

CREATE TRIGGER set_release_awaiting_ndl_modified_at BEFORE UPDATE ON release_awaiting_ndl
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_shop_add_warning_modified_at BEFORE UPDATE ON shop_add_warning
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

CREATE FUNCTION _warn_add(shop_add_id integer, kind text, detail text)
RETURNS void
LANGUAGE sql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    INSERT INTO shop_add_warning (shop_add_id, kind, detail) VALUES ($1, $2, $3)
    ON CONFLICT ON CONSTRAINT shop_add_warning_pkey DO NOTHING
$$;

COMMENT ON FUNCTION _warn_add(integer, text, text) IS
'Records a warning on an add, once per kind: a repeat writes nothing. Errors: 23503 (no such
add), 23514 (an unknown kind or a blank detail). Internal: SECURITY DEFINER, executable by no API
role (D17 of kept-add-actions; preflight F18)';

CREATE FUNCTION record_add_warning(shop_add_id integer, kind text, detail text)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF record_add_warning.kind IS DISTINCT FROM 'publisher_only_match' THEN
        RAISE EXCEPTION 'the worker records only publisher_only_match warnings, not %', record_add_warning.kind
            USING ERRCODE = '22023';
    END IF;
    IF coalesce(record_add_warning.detail, '') !~ '\S' THEN
        RAISE EXCEPTION 'a warning needs a detail' USING ERRCODE = '22023';
    END IF;
    PERFORM 1 FROM shop_add AS a WHERE a.id = record_add_warning.shop_add_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'shop_add % not found', record_add_warning.shop_add_id USING ERRCODE = 'P0002';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM shop_add_added AS d WHERE d.shop_add_id = record_add_warning.shop_add_id) THEN
        RAISE EXCEPTION 'shop_add % is not added', record_add_warning.shop_add_id USING ERRCODE = '55000';
    END IF;
    PERFORM _warn_add(record_add_warning.shop_add_id, record_add_warning.kind, record_add_warning.detail);
END;
$$;

COMMENT ON FUNCTION record_add_warning(integer, text, text) IS
'The worker records a publisher_only_match warning on an add it has just added (call it after
apply_add, in the same transaction), with the 出版社 and the record''s 出版者 in detail. Once per
add: a repeat writes nothing. Errors: 22023 (another kind, or a blank detail), P0002 (no such
add), 55000 (the add is not added). SECURITY DEFINER, for discovery_worker only (spec
catalog/volume-drafts, "Nobody else writes a warning"; D17 of kept-add-actions)';

CREATE FUNCTION note_release_unconfirmed(体現形_id integer)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    UPDATE release_awaiting_ndl AS m
    SET next_lookup_at = now() + add_retry_interval()
    WHERE m.体現形_id = note_release_unconfirmed.体現形_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION '体現形 % does not await NDL', note_release_unconfirmed.体現形_id
            USING ERRCODE = 'P0002';
    END IF;
END;
$$;

COMMENT ON FUNCTION note_release_unconfirmed(integer) IS
'The worker found no record, or several, for a 体現形 awaiting NDL: its next lookup is a week away
(now() + add_retry_interval()). Errors: P0002 (the 体現形 does not await NDL). SECURITY DEFINER,
for discovery_worker only (spec catalog/volume-drafts, "Still not catalogued"; D6 of
kept-add-actions)';

CREATE FUNCTION confirm_release(体現形_id integer, found jsonb)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    -- Read by position: inside PL/pgSQL, found names the FOUND variable.
    v_found jsonb := coalesce($2, '{}');
    v_date date := (v_found ->> 'release_date')::date;
    v_publisher text := nullif(regexp_replace(v_found ->> '出版者', '^\s+|\s+$', '', 'g'), '');
    v_series integer := (v_found ->> 'シリーズ_id')::integer;
    v_isbn text;
BEGIN
    PERFORM 1 FROM release_awaiting_ndl AS m WHERE m.体現形_id = confirm_release.体現形_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION '体現形 % does not await NDL', confirm_release.体現形_id USING ERRCODE = 'P0002';
    END IF;
    UPDATE 体現形 AS t
    SET
        release_date = coalesce(t.release_date, v_date),
        出版者 = coalesce(t.出版者, v_publisher)
    WHERE
        t.id = confirm_release.体現形_id
        AND (t.release_date IS NULL AND v_date IS NOT NULL OR t.出版者 IS NULL AND v_publisher IS NOT NULL);
    IF v_series IS NOT NULL THEN
        DELETE FROM 体現形_シリーズ_未確認 AS u WHERE u.体現形_id = confirm_release.体現形_id;
        IF FOUND THEN
            INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (confirm_release.体現形_id, v_series);
        END IF;
    END IF;
    SELECT t.isbn INTO v_isbn FROM 体現形 AS t WHERE t.id = confirm_release.体現形_id;
    INSERT INTO seen_identifier (source_kind, identifier)
    VALUES ('ndl_search', v_isbn)
    ON CONFLICT ON CONSTRAINT seen_identifier_pkey DO NOTHING;
    DELETE FROM release_awaiting_ndl AS m WHERE m.体現形_id = confirm_release.体現形_id;
END;
$$;

COMMENT ON FUNCTION confirm_release(integer, jsonb) IS
'The worker confirms a 体現形 awaiting NDL from the one record holding its ISBN, in one
transaction: found is {release_date (YYYY-MM-DD)|null, 出版者|null, シリーズ_id|null}. Fills the
release date and 出版者 only where they are NULL; when the 体現形 is 未確認 and シリーズ_id is given,
files it in that シリーズ (which must be its 出版社''s); records the ISBN as seen; and ends the
wait. Never touches 巻, 巻次, 出版社 or the 著作. Errors: P0002 (the 体現形 does not await NDL);
22P02, 22007 or 22008 (a malformed value); 23503 (no such シリーズ); 23514 (another 出版社''s
シリーズ). SECURITY DEFINER, for discovery_worker only (spec catalog/volume-drafts, "Confirmed by
a later lookup", "The owner''s values stand", "Only the processor confirms"; D6 of
kept-add-actions)';

--
-- apply_add: edition types (D9), the scanned ISBN onto a 体現形 known without
-- one (D8), the awaiting mark (D6, D7), and clear_kept on a retry (D3,
-- preflight F10). Same signature, so its grants stand.
--

CREATE OR REPLACE FUNCTION apply_add(shop_add_id integer, volume jsonb DEFAULT NULL)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_isbn text;
    v_kept shop_add_kept_reason;
    v_line_id integer;
    v_purchase_id integer;
    v_line_number integer;
    v_purchased_at timestamptz;
    v_manifestation_id integer;
    v_expression_id integer;
    v_work_id integer;
    v_volume_id integer;
    v_copy_id integer;
    v_series_id integer;
    v_new_release boolean := false;
    v_new_copy boolean := false;
    v_existing_copy boolean := false;
    v_work line_work;
    v_status item_status;
    v_copy_status item_status;
    v_edition edition_type := coalesce(apply_add.volume ->> 'edition_type', '単行本')::edition_type;
    v_awaiting boolean := coalesce((apply_add.volume ->> 'awaiting_ndl')::boolean, false);
    v_known_id integer := (apply_add.volume ->> '体現形_id')::integer;
    v_known_isbn text;
BEGIN
    -- 1. Lock the add. A settled or withdrawn add is left alone, so a repeat
    -- is a no-op; a not_found add is being retried, so its kept rows go.
    SELECT a.isbn, a.copy_status INTO v_isbn, v_copy_status
    FROM shop_add AS a WHERE a.id = apply_add.shop_add_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'shop_add % not found', apply_add.shop_add_id USING ERRCODE = 'P0002';
    END IF;
    IF EXISTS (SELECT 1 FROM shop_add_added AS d WHERE d.shop_add_id = apply_add.shop_add_id) THEN
        RETURN NULL;
    END IF;
    IF EXISTS (SELECT 1 FROM shop_add_withdrawn AS w WHERE w.shop_add_id = apply_add.shop_add_id) THEN
        RETURN NULL;
    END IF;
    SELECT k.reason INTO v_kept FROM shop_add_kept AS k WHERE k.shop_add_id = apply_add.shop_add_id;
    IF FOUND THEN
        IF v_kept <> 'not_found' THEN
            RETURN NULL;
        END IF;
        PERFORM clear_kept(apply_add.shop_add_id);
    END IF;
    IF v_isbn IS NULL THEN
        RAISE EXCEPTION 'shop_add % has no ISBN to apply', apply_add.shop_add_id
            USING ERRCODE = '22023';
    END IF;

    SELECT p.purchase_line_id, l.購入_id, l.line_number, b.purchased_at
    INTO v_line_id, v_purchase_id, v_line_number, v_purchased_at
    FROM shop_add_purchase AS p
    INNER JOIN purchase_line AS l ON p.purchase_line_id = l.id
    INNER JOIN 購入 AS b ON l.購入_id = b.id
    WHERE p.shop_add_id = apply_add.shop_add_id;

    SELECT t.id INTO v_manifestation_id FROM 体現形 AS t WHERE t.isbn = v_isbn;

    IF v_manifestation_id IS NOT NULL THEN
        -- 2. The ISBN is on a 体現形 already. The awaiting mark is not
        -- honoured here: the ISBN was known.
        v_awaiting := false;
        IF v_line_id IS NOT NULL THEN
            -- A bought add is never kept: its line goes to the lowest-numbered
            -- buyable copy that is not in cart (the board's, for its next
            -- purchase) and has no purchase line, else to a new copy (below).
            -- Its work is that 体現形's 著作's, as it stands now (D8).
            SELECT c.id INTO v_copy_id
            FROM 個別資料 AS c
            WHERE
                c.体現形_id = v_manifestation_id
                AND is_buyable(c.status)
                AND c.status <> 'in cart'
                AND NOT EXISTS (SELECT 1 FROM purchase_item AS p WHERE p.個別資料_id = c.id)
            ORDER BY c.copy_number
            LIMIT 1
            FOR UPDATE;
            SELECT CASE WHEN is_followed(w) THEN 'followed_series' ELSE 'collected_work' END::line_work
            INTO v_work
            FROM 体現形 AS t
            INNER JOIN 巻 AS k ON t.巻_id = k.id
            INNER JOIN 表現形 AS e ON k.表現形_id = e.id
            INNER JOIN 著作 AS w ON e.著作_id = w.id
            WHERE t.id = v_manifestation_id;
        ELSIF EXISTS (
            SELECT 1
            FROM 個別資料 AS c
            WHERE
                c.体現形_id = v_manifestation_id
                AND (
                    is_owned(c.status)
                    OR c.status IN (
                        'pending', 'research', 'queued', 'want', 'in cart', 'proxy request', 'ordered',
                        'out of print'
                    )
                )
        ) THEN
            PERFORM keep_add(apply_add.shop_add_id, 'already_tracked');
            RETURN NULL;
        END IF;
    ELSIF v_known_id IS NOT NULL THEN
        -- 2b. The scanned ISBN onto a 体現形 known without one (D8). The
        -- 体現形 keeps every other field and its own origin.
        SELECT t.id, t.isbn INTO v_manifestation_id, v_known_isbn
        FROM 体現形 AS t WHERE t.id = v_known_id FOR UPDATE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'no 体現形 %', v_known_id USING ERRCODE = '22023';
        END IF;
        IF v_known_isbn IS NOT NULL THEN
            RAISE EXCEPTION '体現形 % already has ISBN %', v_known_id, v_known_isbn
                USING ERRCODE = '22023';
        END IF;
        UPDATE 体現形 SET isbn = v_isbn WHERE id = v_manifestation_id;
        IF v_line_id IS NOT NULL THEN
            -- A bought add's line takes a copy as step 2's does.
            SELECT c.id INTO v_copy_id
            FROM 個別資料 AS c
            WHERE
                c.体現形_id = v_manifestation_id
                AND is_buyable(c.status)
                AND c.status <> 'in cart'
                AND NOT EXISTS (SELECT 1 FROM purchase_item AS p WHERE p.個別資料_id = c.id)
            ORDER BY c.copy_number
            LIMIT 1
            FOR UPDATE;
            SELECT CASE WHEN is_followed(w) THEN 'followed_series' ELSE 'collected_work' END::line_work
            INTO v_work
            FROM 体現形 AS t
            INNER JOIN 巻 AS k ON t.巻_id = k.id
            INNER JOIN 表現形 AS e ON k.表現形_id = e.id
            INNER JOIN 著作 AS w ON e.著作_id = w.id
            WHERE t.id = v_manifestation_id;
        ELSIF EXISTS (
            SELECT 1 FROM 個別資料 AS c
            WHERE c.体現形_id = v_manifestation_id AND (is_owned(c.status) OR c.status = 'duplicate')
        ) THEN
            -- Owned in the wider sense (reading (d)): a new duplicate copy.
            v_copy_status := 'duplicate';
        ELSE
            -- None owned: the lowest-numbered copy, unchanged, else a new copy.
            SELECT c.id INTO v_copy_id
            FROM 個別資料 AS c
            WHERE c.体現形_id = v_manifestation_id
            ORDER BY c.copy_number
            LIMIT 1;
            v_existing_copy := v_copy_id IS NOT NULL;
        END IF;
    ELSE
        -- 3. A new 体現形, from what the processor found or the owner gave. A
        -- bought add's work is new_work when the 著作 is made here, else the
        -- 著作's as it stands before its new 体現形 exists (D8).
        IF apply_add.volume IS NULL THEN
            RAISE EXCEPTION 'no 体現形 has ISBN %, and no volume was given', v_isbn
                USING ERRCODE = '22023';
        END IF;

        IF apply_add.volume ->> '著作_id' IS NOT NULL THEN
            SELECT h.id INTO v_expression_id
            FROM 表現形 AS h
            WHERE h.著作_id = (apply_add.volume ->> '著作_id')::integer AND h.language = 'ja'
            ORDER BY h.is_original DESC, h.id
            LIMIT 1;
            IF NOT FOUND THEN
                RAISE EXCEPTION '著作 % has no ja 表現形', apply_add.volume ->> '著作_id'
                    USING ERRCODE = '22023';
            END IF;
            SELECT CASE WHEN is_followed(w) THEN 'followed_series' ELSE 'collected_work' END::line_work
            INTO v_work
            FROM 著作 AS w
            WHERE w.id = (apply_add.volume ->> '著作_id')::integer;
        ELSE
            INSERT INTO 著作 (title, 読み, 典拠形アクセス・ポイント)
            VALUES (
                apply_add.volume ->> 'title',
                apply_add.volume ->> '読み',
                apply_add.volume ->> '著作_ap'
            )
            RETURNING id INTO v_work_id;
            INSERT INTO 表現形 (著作_id, language, is_original, 典拠形アクセス・ポイント)
            VALUES (v_work_id, 'ja', true, apply_add.volume ->> '表現形_ap')
            RETURNING id INTO v_expression_id;
            v_work := 'new_work';
        END IF;

        INSERT INTO edition_run (表現形_id, edition_type)
        VALUES (v_expression_id, v_edition)
        ON CONFLICT ON CONSTRAINT edition_run_pkey DO NOTHING;

        SELECT k.id INTO v_volume_id
        FROM 巻 AS k
        WHERE
            k.表現形_id = v_expression_id
            AND k.edition_type = v_edition
            AND k.巻次 = apply_add.volume ->> '巻次';
        IF NOT FOUND THEN
            INSERT INTO 巻 (表現形_id, edition_type, 巻次)
            VALUES (v_expression_id, v_edition, apply_add.volume ->> '巻次')
            RETURNING id INTO v_volume_id;
        END IF;

        INSERT INTO 体現形 (
            巻_id, キャリア種別, isbn, 版表示, 出版社_id, 出版者, release_date
        )
        VALUES (
            v_volume_id,
            '冊子',
            v_isbn,
            coalesce(apply_add.volume ->> '版表示', '通常版'),
            (apply_add.volume ->> '出版社_id')::integer,
            apply_add.volume ->> '出版者',
            (apply_add.volume ->> 'release_date')::date
        )
        RETURNING id INTO v_manifestation_id;
        v_new_release := true;

        v_series_id := (apply_add.volume ->> 'シリーズ_id')::integer;
        IF v_series_id IS NOT NULL THEN
            INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id)
            VALUES (v_manifestation_id, v_series_id);
        ELSE
            INSERT INTO 体現形_シリーズ_未確認 (体現形_id) VALUES (v_manifestation_id);
        END IF;
    END IF;

    -- 4. The copy: with the add's status, or on the add's own line when the add was bought
    -- (its price, discounts and prior fact stay on that line). A bought add's
    -- copy is a duplicate when an earlier line of its purchase is a copy of
    -- this 体現形 or an add of this ISBN, or when the 体現形 has a copy owned in
    -- the wider sense, duplicate included unless it is a later line's of this
    -- purchase (the one it takes is buyable, so not owned); else purchased
    -- (D12 of receipt-details, D8 of kept-add-actions).
    IF v_line_id IS NULL THEN
        IF NOT v_existing_copy THEN
            INSERT INTO 個別資料 (体現形_id, status)
            VALUES (v_manifestation_id, v_copy_status)
            RETURNING id INTO v_copy_id;
            v_new_copy := true;
        END IF;
    ELSE
        IF EXISTS (
            SELECT 1
            FROM purchase_line AS l
            INNER JOIN purchase_item AS i ON l.id = i.purchase_line_id
            INNER JOIN 個別資料 AS c ON i.個別資料_id = c.id
            WHERE l.購入_id = v_purchase_id AND l.line_number < v_line_number AND c.体現形_id = v_manifestation_id
        )
        OR EXISTS (
            SELECT 1
            FROM purchase_line AS l
            INNER JOIN shop_add_purchase AS p ON l.id = p.purchase_line_id
            INNER JOIN shop_add AS a ON p.shop_add_id = a.id
            WHERE l.購入_id = v_purchase_id AND l.line_number < v_line_number AND a.isbn = v_isbn
        )
        OR EXISTS (
            -- A duplicate copy on a later line of this purchase does not
            -- count: that line is the duplicate of this one (310, "Two bought
            -- adds of one ISBN").
            SELECT 1 FROM 個別資料 AS c
            WHERE
                c.体現形_id = v_manifestation_id
                AND (
                    is_owned(c.status)
                    OR c.status = 'duplicate' AND NOT EXISTS (
                        SELECT 1
                        FROM purchase_item AS i
                        INNER JOIN purchase_line AS l ON i.purchase_line_id = l.id
                        WHERE i.個別資料_id = c.id AND l.購入_id = v_purchase_id AND l.line_number > v_line_number
                    )
                )
        ) THEN
            v_status := 'duplicate';
        ELSE
            v_status := 'purchased';
        END IF;

        IF v_copy_id IS NULL THEN
            INSERT INTO 個別資料 (体現形_id, status, purchase_date)
            VALUES (v_manifestation_id, v_status, v_purchased_at)
            RETURNING id INTO v_copy_id;
            v_new_copy := true;
        ELSE
            UPDATE 個別資料
            SET status = v_status, purchase_date = v_purchased_at
            WHERE id = v_copy_id;
        END IF;
        INSERT INTO purchase_item (purchase_line_id, 個別資料_id)
        VALUES (v_line_id, v_copy_id);
        INSERT INTO purchase_line_work (purchase_line_id, work)
        VALUES (v_line_id, v_work);
    END IF;

    -- 5. The ISBN is seen, or, for a volume made from the book, awaits NDL
    -- (seen once confirm_release confirms it); the add is added.
    IF v_awaiting THEN
        INSERT INTO release_awaiting_ndl (体現形_id) VALUES (v_manifestation_id)
        ON CONFLICT ON CONSTRAINT release_awaiting_ndl_pkey DO NOTHING;
    ELSE
        INSERT INTO seen_identifier (source_kind, identifier)
        VALUES ('ndl_search', v_isbn)
        ON CONFLICT ON CONSTRAINT seen_identifier_pkey DO NOTHING;
    END IF;
    INSERT INTO shop_add_added (shop_add_id, 個別資料_id)
    VALUES (apply_add.shop_add_id, v_copy_id);

    -- 6. The origin of each row made here (D22), after shop_add_added, which
    -- the side rows' keys name. A row it only matched keeps its own.
    IF v_new_release THEN
        INSERT INTO release_origin (体現形_id, source, originated_at)
        VALUES (v_manifestation_id, 'shop_add', now());
        INSERT INTO release_origin_shop_add (体現形_id, shop_add_id)
        VALUES (v_manifestation_id, apply_add.shop_add_id);
    END IF;
    IF v_new_copy THEN
        INSERT INTO item_origin (個別資料_id, source, originated_at)
        VALUES (v_copy_id, 'shop_add', now());
        INSERT INTO item_origin_shop_add (個別資料_id, shop_add_id)
        VALUES (v_copy_id, apply_add.shop_add_id);
    END IF;

    RETURN v_copy_id;
END;
$$;

COMMENT ON FUNCTION apply_add(integer, jsonb) IS
'Settles a queued add with an ISBN as a copy, in one transaction, and returns the copy''s id, or
NULL when the add is kept, withdrawn or already settled (a repeat is a no-op; a not_found add is
retried, its kept rows cleared by clear_kept).
When a 体現形 has the ISBN: a bought add (shop_add_purchase) takes its lowest-numbered buyable copy
(is_buyable) that is not in cart and has no purchase line, or a new copy, linked to the add''s own
purchase line (purchase_item), whose price, discounts and prior fact stay as they are; any other
add gets a copy with the add''s status (want, queued or research) only if no copy has a want-list
status, out of print or an owned status, else it is kept as already_tracked.
Else, with volume {"体現形_id", "awaiting_ndl"?}: that 体現形 must have no ISBN, and takes the
add''s, keeping every other field and its origin; a bought add''s line takes a copy as above;
otherwise, when a copy is owned (is_owned or duplicate) the add gets a new duplicate copy, else the
lowest-numbered copy, unchanged, or a new copy with the add''s status when there is none.
Otherwise volume describes the new rows: {"著作_id"?, "title", "読み"|null, "著作_ap",
"表現形_ap", "巻次", "edition_type"? (単行本), "版表示"? (通常版), "出版社_id", "出版者"|null,
"release_date" (YYYY-MM-DD)|null, "シリーズ_id"|null, "awaiting_ndl"? (false)}. Without 著作_id
(absent or null) it makes the 著作 and its original ja 表現形; it makes the edition_run of that
edition type and its 巻 unless they exist, the 冊子 体現形, and its 体現形_シリーズ or, with no
シリーズ, a 体現形_シリーズ_未確認 row.
A bought add''s copy is purchased, or duplicate when an earlier line of its purchase is a copy of
the 体現形 or an add of the ISBN, or the 体現形 has a copy owned or duplicate (a duplicate on a later
line of its purchase excepted). A bought add''s line
gets its work fact: new_work when the 著作 is made here, else followed_series when is_followed
holds for the 著作 (read before a new 体現形 is inserted), else collected_work. Each 体現形 and copy
made here gets origin shop_add with its side row naming the add; one only matched keeps its own.
Records seen_identifier (ndl_search), except that with awaiting_ndl true, on a new 体現形 or one
known without an ISBN, it inserts the 体現形''s release_awaiting_ndl row instead. Errors: P0002 (no
such add), 22023 (no ISBN on the add; no 体現形 has the ISBN and volume is NULL; 著作_id has no ja
表現形; 体現形_id names no 体現形, or one with an ISBN); a malformed volume fails as its write does
(22P02, 22007/22008, 23502, 23503, 23505, 23514). SECURITY DEFINER, for discovery_worker only
(spec catalog/volume-drafts, catalog/purchases, catalog/provenance; design D6 of shopping-pwa, D3,
D8, D12, D22 of receipt-details; D7 of settle-kept-adds; D3, D6 to D9 of kept-add-actions)';

--
-- make_add_from_book: the owner makes a kept add's volume from the book (D7)
--

CREATE FUNCTION make_add_from_book(add_op_id uuid, 著作_id integer, 巻次 text, 出版社_id integer)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_volume text := regexp_replace(normalize(make_add_from_book.巻次, NFKC), '^\s+|\s+$', '', 'g');
    v_id integer;
    v_isbn text;
    v_reason shop_add_kept_reason;
    v_detail text;
    v_taken integer;
    v_expression_id integer;
    v_known integer[];
    v_known_publisher integer;
    v_latest integer;
    v_series integer;
BEGIN
    -- 1. The add, by op id.
    SELECT a.id, a.isbn INTO v_id, v_isbn
    FROM shop_add AS a WHERE a.op_id = make_add_from_book.add_op_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no add with op_id %', make_add_from_book.add_op_id USING ERRCODE = 'P0002';
    END IF;
    IF EXISTS (SELECT 1 FROM shop_add_added AS d WHERE d.shop_add_id = v_id) THEN
        RETURN 'added';
    END IF;
    SELECT k.reason, k.detail INTO v_reason, v_detail FROM shop_add_kept AS k WHERE k.shop_add_id = v_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'add % is not kept', make_add_from_book.add_op_id USING ERRCODE = '55000';
    END IF;
    IF NOT 'make' = ANY(kept_add_offers(v_reason, v_detail)) THEN
        RAISE EXCEPTION 'an add kept % (%) is not made from the book', v_reason, v_detail
            USING ERRCODE = '22023';
    END IF;

    -- 2. The checks.
    IF coalesce(v_isbn, '') !~ '^9784' THEN
        RAISE EXCEPTION 'only an ISBN beginning 9784 is made from the book, not %', v_isbn
            USING ERRCODE = '22023';
    END IF;
    SELECT t.id INTO v_taken FROM 体現形 AS t WHERE t.isbn = v_isbn;
    IF FOUND THEN
        RAISE EXCEPTION 'ISBN % is on 体現形 % already', v_isbn, v_taken USING ERRCODE = '23505';
    END IF;
    IF coalesce(v_volume, '') = '' THEN
        RAISE EXCEPTION 'a volume made from the book needs a 巻次' USING ERRCODE = '22023';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM 著作 AS w WHERE w.id = make_add_from_book.著作_id) THEN
        RAISE EXCEPTION 'no 著作 %', make_add_from_book.著作_id USING ERRCODE = '23503';
    END IF;
    SELECT h.id INTO v_expression_id
    FROM 表現形 AS h
    WHERE h.著作_id = make_add_from_book.著作_id AND h.language = 'ja'
    ORDER BY h.is_original DESC, h.id
    LIMIT 1;
    IF NOT FOUND THEN
        RAISE EXCEPTION '著作 % has no ja 表現形', make_add_from_book.著作_id USING ERRCODE = '22023';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM 出版社 AS q WHERE q.id = make_add_from_book.出版社_id) THEN
        RAISE EXCEPTION 'no 出版社 %', make_add_from_book.出版社_id USING ERRCODE = '23503';
    END IF;

    -- 3. A 通常版 体現形 of that 単行本 巻次 without an ISBN is the book in hand
    -- (Gate 2-3 answer a): it takes the ISBN and keeps its 出版社.
    SELECT array_agg(t.id ORDER BY t.id) INTO v_known
    FROM 体現形 AS t
    INNER JOIN 巻 AS k ON t.巻_id = k.id
    WHERE
        k.表現形_id = v_expression_id
        AND k.edition_type = '単行本'
        AND k.巻次 = v_volume
        AND t.版表示 = '通常版'
        AND t.isbn IS NULL;
    IF cardinality(v_known) > 1 THEN
        RAISE EXCEPTION '巻次 % has several 通常版 体現形 without an ISBN: %', v_volume, v_known
            USING ERRCODE = '22023';
    END IF;
    IF cardinality(v_known) = 1 THEN
        SELECT t.出版社_id INTO v_known_publisher FROM 体現形 AS t WHERE t.id = v_known[1];
        IF v_known_publisher <> make_add_from_book.出版社_id THEN
            PERFORM _warn_add(
                v_id,
                'publisher_differs',
                format(
                    'the volume''s 出版社 %s kept; the form gave %s',
                    (SELECT q.native_name FROM 出版社 AS q WHERE q.id = v_known_publisher),
                    (SELECT q.native_name FROM 出版社 AS q WHERE q.id = make_add_from_book.出版社_id)
                )
            );
        END IF;
        PERFORM clear_kept(v_id);
        PERFORM apply_add(v_id, jsonb_build_object('体現形_id', v_known[1], 'awaiting_ndl', true));
        RETURN 'added';
    END IF;

    -- 4. The シリーズ of the latest 単行本 体現形 of that 出版社 under the
    -- 表現形, in _LATEST's order (scripts/discover/series.py), if it has
    -- exactly one; else NULL (未確認).
    SELECT t.id INTO v_latest
    FROM 体現形 AS t
    INNER JOIN 巻 AS k ON t.巻_id = k.id
    WHERE
        k.表現形_id = v_expression_id
        AND k.edition_type = '単行本'
        AND t.出版社_id = make_add_from_book.出版社_id
    ORDER BY t.release_date DESC NULLS LAST, k.巻次 DESC, t.id DESC
    LIMIT 1;
    IF v_latest IS NOT NULL THEN
        SELECT min(s.シリーズ_id) INTO v_series
        FROM 体現形_シリーズ AS s
        WHERE s.体現形_id = v_latest
        HAVING count(*) = 1;
    END IF;

    -- 5. The volume, through apply_add.
    PERFORM clear_kept(v_id);
    PERFORM apply_add(
        v_id,
        jsonb_build_object(
            '著作_id', make_add_from_book.著作_id,
            '巻次', v_volume,
            '出版社_id', make_add_from_book.出版社_id,
            '出版者', NULL,
            'release_date', NULL,
            'シリーズ_id', v_series,
            '版表示', '通常版',
            'edition_type', '単行本',
            'awaiting_ndl', true
        )
    );
    RETURN 'added';
END;
$$;

COMMENT ON FUNCTION make_add_from_book(uuid, integer, text, integer) IS
'The owner makes a kept add''s volume from the book in hand, by the add''s op id, with no NDL
request: the 巻次 is NFKC-normalized and trimmed. When the 著作''s ja 表現形 has a 単行本 巻 of that
巻次 with exactly one 通常版 体現形 without an ISBN, that 体現形 takes the add''s ISBN and keeps its
other fields (apply_add''s without-ISBN branch); if its 出版社 is not the one given, a
publisher_differs warning names both. Otherwise apply_add makes the 単行本 巻 (unless it exists)
and a 通常版 冊子 体現形 of that 出版社, in the シリーズ of the latest 単行本 体現形 of that 出版社
under the 表現形 when it has exactly one, else 未確認, and settles the copy as for any add. Either
way the 体現形 awaits NDL (release_awaiting_ndl; the ISBN is not recorded as seen), the kept rows
are cleared (clear_kept), and it returns added. An added add returns added without writing.
Errors: P0002 (no such add), 55000 (the add is queued or withdrawn), 22023 (its reason and detail
do not offer make: kept_add_offers; an ISBN not beginning 9784; a blank 巻次; a 著作 with no ja
表現形; several such 体現形 without an ISBN), 23505 (a 体現形 has the ISBN), 23503 (no such 著作 or
出版社). SECURITY DEFINER, for authenticated only (spec catalog/volume-drafts, "The owner settles a
kept add"; D7, D15, D17 of kept-add-actions)';

--
-- Snapshot views for the app's forms (D11)
--

CREATE VIEW shop_work WITH (security_invoker = true) AS
SELECT
    w.id AS 著作_id,
    w.title,
    w.読み,
    is_followed(w) AS followed,
    latest.巻次 AS latest_volume_designation,
    latest.出版社_id,
    latest.シリーズ_id,
    array(
        SELECT r.edition_type::text FROM edition_run AS r
        WHERE r.表現形_id = e.id
        ORDER BY r.edition_type
    ) AS edition_types
FROM 著作 AS w
INNER JOIN LATERAL (
    SELECT h.id
    FROM 表現形 AS h
    WHERE h.著作_id = w.id AND h.language = 'ja'
    ORDER BY h.is_original DESC, h.id ASC
    LIMIT 1
) AS e ON true
LEFT JOIN LATERAL (
    SELECT
        k.巻次,
        t.出版社_id,
        (
            SELECT min(s.シリーズ_id) FROM 体現形_シリーズ AS s
            WHERE s.体現形_id = t.id
            HAVING count(*) = 1
        ) AS シリーズ_id
    FROM 体現形 AS t
    INNER JOIN 巻 AS k ON t.巻_id = k.id
    INNER JOIN 表現形 AS h ON k.表現形_id = h.id
    WHERE h.著作_id = w.id AND h.language = 'ja'
    ORDER BY t.release_date DESC NULLS LAST, k.巻次 DESC, t.id DESC
    LIMIT 1
) AS latest ON true;

COMMENT ON VIEW shop_work IS
'One row per 著作 with a ja 表現形, for the make-from-the-book form: whether discovery follows it
(is_followed), and the 巻次, 出版社 and シリーズ (when it has exactly one) of its latest ja 体現形 in
_LATEST''s order (release date, then 巻次, then id, latest first; NULL when it has none), and the
edition types of the runs under its ja 表現形 (the one apply_add files under). Synced into the
app''s snapshot. Runs with the caller''s rights (spec client/shopping-pwa, "Followed series first,
出版社 prefilled"; D11 of kept-add-actions)';

CREATE VIEW shop_publisher_variant WITH (security_invoker = true) AS
SELECT
    v.id,
    v.name,
    s.出版社_id AS suggested_publisher_id,
    q.native_name AS suggested_name
FROM publisher_variant AS v
LEFT JOIN publisher_variant_suggestion AS s ON v.id = s.variant_id
LEFT JOIN 出版社 AS q ON s.出版社_id = q.id
WHERE NOT EXISTS (
    SELECT 1 FROM publisher_variant_link AS l
    WHERE l.variant_id = v.id
);

COMMENT ON VIEW shop_publisher_variant IS
'Each unlinked 出版社 name variant, with the 出版社 the worker suggests for it, if any: the app''s
list of names to link. A linked variant is absent. Synced into the app''s snapshot. Runs with the
caller''s rights (spec client/shopping-pwa, "Unlinked 出版社 names ask for the owner"; D11 of
kept-add-actions)';

--
-- shop_add_state gains awaiting_ndl and warnings, appended (D6, D17; F5)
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
        WHERE o.offer <> 'make' OR a.isbn LIKE '9784%'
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
null} (variant); the owner''s work choice, as {kind: separate} or {kind: run, 著作_id,
edition_type, 巻次 | null} (work_choice); the actions a kept add offers besides retry and
withdraw, kept_add_offers with make only for an ISBN beginning 9784 (offers; empty unless kept);
whether an added add''s 体現形 (the one holding its ISBN) awaits NDL (awaiting_ndl); and its
warnings, as [{kind, detail}] by kind (warnings; empty when none). A withdrawn add keeps the reason
it was kept for. Runs with the caller''s rights (spec catalog/volume-drafts; D3, D5, D6, D17 of
kept-add-actions)';

ALTER FUNCTION _warn_add(integer, text, text) OWNER TO postgres;
ALTER FUNCTION record_add_warning(integer, text, text) OWNER TO postgres;
ALTER FUNCTION note_release_unconfirmed(integer) OWNER TO postgres;
ALTER FUNCTION confirm_release(integer, jsonb) OWNER TO postgres;
ALTER FUNCTION make_add_from_book(uuid, integer, text, integer) OWNER TO postgres;

--
-- Part 3 grants (D14, D17)
--

REVOKE ALL ON FUNCTION _warn_add(integer, text, text)
FROM PUBLIC, anon, authenticated, service_role, discovery_worker;

REVOKE EXECUTE ON FUNCTION
record_add_warning(integer, text, text),
note_release_unconfirmed(integer),
confirm_release(integer, jsonb)
FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION
record_add_warning(integer, text, text),
note_release_unconfirmed(integer),
confirm_release(integer, jsonb)
TO discovery_worker;

REVOKE EXECUTE ON FUNCTION make_add_from_book(uuid, integer, text, integer)
FROM PUBLIC, anon, discovery_worker, service_role;
GRANT EXECUTE ON FUNCTION make_add_from_book(uuid, integer, text, integer) TO authenticated;

-- No role writes these: the functions above are the only path. The worker
-- reads them through shop_add_state.
REVOKE ALL ON release_awaiting_ndl, shop_add_warning FROM anon, authenticated, discovery_worker, service_role;
GRANT SELECT ON release_awaiting_ndl, shop_add_warning TO authenticated, discovery_worker, service_role;

REVOKE ALL ON shop_work, shop_publisher_variant FROM anon, authenticated, discovery_worker;
GRANT SELECT ON shop_work, shop_publisher_variant TO authenticated;
