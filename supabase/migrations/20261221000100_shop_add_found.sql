-- shop-adds-polish (spec catalog/volume-drafts, "A kept add carries what its
-- record said"; design D1; task 1.2). A kept add stores the one record the
-- worker read for it (shop_add_found), written only by keep_add, which gains a
-- fifth argument, found; shop_add_state shows it as one jsonb column.

--
-- shop_add_found: the record a kept add's lookup read (D1)
--

CREATE TABLE shop_add_found (
    shop_add_id integer PRIMARY KEY REFERENCES shop_add (id) ON DELETE RESTRICT,
    title text NOT NULL,
    creators text[] NOT NULL DEFAULT '{}',
    出版者 text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE shop_add_found IS
'The one record the processor read for an add it kept, so the owner can choose its 出版社 from the
card: written by keep_add, replaced by each keep with a record and deleted by every keep without
one, apply_add''s already_tracked keep included; apply_add''s adding, retry, a 出版社 choice and
withdrawal leave it (ADR-006 §3; spec catalog/volume-drafts; design D1 of shop-adds-polish)
FD: shop_add_id -> title, creators, 出版者';
COMMENT ON COLUMN shop_add_found.title IS
'The record''s title, with its volume appended when the record gives it separately (D1 of
shop-adds-polish)';
COMMENT ON COLUMN shop_add_found.creators IS
'Each of the record''s creators as printed, without their dates (D1 of shop-adds-polish)';
COMMENT ON COLUMN shop_add_found.出版者 IS
'The record''s publisher as printed, every publisher name it gives included (D1 of
shop-adds-polish)';

CREATE TRIGGER set_shop_add_found_modified_at BEFORE UPDATE ON shop_add_found
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- shop_add_state: found appended (CREATE OR REPLACE VIEW can only append)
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
    ) AS found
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
(publishers); and the record its last keep read, as {title, creators, 出版者} (found; D1 of
shop-adds-polish). A withdrawn add keeps the reason it was kept for. Runs with the caller''s rights
(spec catalog/volume-drafts)';

--
-- keep_add: stores the record found, or removes it when kept without one (D1)
--

DROP FUNCTION keep_add(integer, shop_add_kept_reason, text, integer[]);

CREATE FUNCTION keep_add(
    shop_add_id integer,
    reason shop_add_kept_reason,
    detail text DEFAULT NULL,
    publishers integer[] DEFAULT NULL,
    found jsonb DEFAULT NULL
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

ALTER FUNCTION keep_add(integer, shop_add_kept_reason, text, integer[], jsonb) OWNER TO postgres;

COMMENT ON FUNCTION keep_add(integer, shop_add_kept_reason, text, integer[], jsonb) IS
'Keeps an add for the owner, with its reason and detail, the 出版社 its record matched
(publishers, each distinct id one shop_add_kept_publisher row; a repeat replaces them), and the
one record it read (found, {title, creators, 出版者}: upserted into shop_add_found; NULL deletes
it, as the add was kept without a single record). A repeat replaces the reason and detail and
advances modified_at, which dates the weekly retry of a not_found add. A withdrawn add is left
alone: it returns without writing. Errors: P0002 (no such add), 55000 (the add is added), 23503
(a 出版社 that does not exist), 23502 (found without a title or 出版者). SECURITY DEFINER, for
discovery_worker only (spec catalog/volume-drafts; design D4, D9 of settle-kept-adds, D1 of
shop-adds-polish)';

--
-- Grants. supabase/postgres grants EXECUTE on new functions to the API roles,
-- and PostgreSQL to PUBLIC: keep_add stays the worker's alone. The record is
-- read by the owner and the worker, and written only through keep_add.
--

REVOKE EXECUTE ON FUNCTION keep_add(integer, shop_add_kept_reason, text, integer[], jsonb)
FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION keep_add(integer, shop_add_kept_reason, text, integer[], jsonb)
TO discovery_worker;

REVOKE ALL ON shop_add_found FROM anon, authenticated, discovery_worker;
GRANT SELECT ON shop_add_found TO authenticated, discovery_worker;
