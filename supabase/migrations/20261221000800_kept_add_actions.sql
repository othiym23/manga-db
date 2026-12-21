-- kept-add-actions (#309; specs catalog/collection-model and
-- catalog/volume-drafts; design D1, D2, D3, D13, D14). Part 1: 出版社 name
-- variants (publisher_variant, with its link and suggestion side tables), the
-- name view publisher_name, a kept add's variant (shop_add_kept_variant),
-- the owner's link and create functions, keep_add's sixth argument, one helper
-- that deletes a kept add's rows (clear_kept), and the backfill of the adds
-- kept unknown_publisher.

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
    CONSTRAINT publisher_variant_name_check CHECK (btrim(name) <> '')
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
    v_name text := btrim(record_publisher_variant.name);
    v_id integer;
    v_recorded boolean := false;
BEGIN
    IF v_name IS NULL OR v_name = '' THEN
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
    PERFORM 1 FROM publisher_variant AS v WHERE v.id = _link_variant.variant_id FOR UPDATE;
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
    v_native text := btrim(create_publisher_for_variant.native_name);
    v_english text := btrim(create_publisher_for_variant.english_name);
    v_id integer;
BEGIN
    IF coalesce(v_native, '') = '' OR coalesce(v_english, '') = '' THEN
        RAISE EXCEPTION 'a 出版社 needs a native and an English name' USING ERRCODE = '22023';
    END IF;
    PERFORM 1 FROM publisher_variant AS v
    WHERE v.id = create_publisher_for_variant.variant_id FOR UPDATE;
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
        SELECT k.shop_add_id, btrim(coalesce(f.出版者, k.detail)) AS printed
        FROM shop_add_kept AS k
        LEFT JOIN shop_add_found AS f ON k.shop_add_id = f.shop_add_id
        WHERE
            k.reason = 'unknown_publisher'
            AND btrim(coalesce(f.出版者, k.detail)) <> ''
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
