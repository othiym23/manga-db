-- doujinshi-entry (#312) part two: attach_doujinshi_cover (design D18, D21).
-- Specs catalog/doujinshi and platform/api-access.

CREATE FUNCTION attach_doujinshi_cover(
    image_path text, image_mime text, 同人誌_id integer DEFAULT NULL, entry_op_id uuid DEFAULT NULL
)
RETURNS integer
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_book integer;
    v_ext text;
    v_id integer;
BEGIN
    IF (attach_doujinshi_cover.同人誌_id IS NULL) = (attach_doujinshi_cover.entry_op_id IS NULL) THEN
        RAISE EXCEPTION 'attach_doujinshi_cover: give exactly one of 同人誌_id and entry_op_id'
            USING ERRCODE = '22023', DETAIL = 'target';
    END IF;

    v_ext := CASE attach_doujinshi_cover.image_mime
        WHEN 'image/jpeg' THEN 'jpg'
        WHEN 'image/png' THEN 'png'
        WHEN 'image/webp' THEN 'webp'
    END;
    IF v_ext IS NULL THEN
        RAISE EXCEPTION 'attach_doujinshi_cover: the type must be image/png, image/jpeg or image/webp'
            USING ERRCODE = '22023', DETAIL = 'image_mime';
    END IF;

    IF attach_doujinshi_cover.entry_op_id IS NOT NULL THEN
        SELECT e.同人誌_id INTO v_book
        FROM doujinshi_entry AS e
        WHERE e.op_id = attach_doujinshi_cover.entry_op_id;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'attach_doujinshi_cover: no entry has operation id %', attach_doujinshi_cover.entry_op_id
                USING ERRCODE = 'P0002', DETAIL = 'entry_op_id';
        END IF;
    ELSE
        v_book := attach_doujinshi_cover.同人誌_id;
    END IF;

    -- The 同人誌 row, locked until commit: two first covers can't both be main.
    PERFORM 1 FROM 同人誌 AS d WHERE d.id = v_book FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'attach_doujinshi_cover: no 同人誌 %', v_book
            USING ERRCODE = 'P0002', DETAIL = '同人誌_id';
    END IF;

    IF attach_doujinshi_cover.image_path IS NULL
        OR attach_doujinshi_cover.image_path !~ ('^' || v_book || '/[0-9a-f]{64}\.' || v_ext || '$')
    THEN
        RAISE EXCEPTION 'attach_doujinshi_cover: the path must be <同人誌_id>/<64 hex>.<ext> for this 同人誌 and type'
            USING ERRCODE = '22023', DETAIL = 'image_path';
    END IF;

    SELECT c.id INTO v_id
    FROM 同人誌_書影 AS c
    WHERE c.同人誌_id = v_book AND c.image_path = attach_doujinshi_cover.image_path;
    IF FOUND THEN
        RETURN v_id;
    END IF;

    INSERT INTO 同人誌_書影 (同人誌_id, image_path, image_mime, is_main)
    VALUES (
        v_book, attach_doujinshi_cover.image_path, attach_doujinshi_cover.image_mime,
        NOT EXISTS (SELECT 1 FROM 同人誌_書影 AS c WHERE c.同人誌_id = v_book AND c.is_main)
    )
    RETURNING id INTO v_id;
    RETURN v_id;
END;
$$;

COMMENT ON FUNCTION attach_doujinshi_cover(text, text, integer, uuid) IS
'Attaches a cover image already in the 同人誌 cover bucket to a 同人誌, named by 同人誌_id or by the
operation id of the record_doujinshi call that entered it; returns the 同人誌_書影 row''s id. Exactly
one target (22023 otherwise); an unknown operation id or 同人誌 is P0002; the type is image/png,
image/jpeg or image/webp (22023); the path must be <同人誌_id>/<64 lower-case hex>.<jpg|png|webp>,
the extension matching the type (22023). The same path on the same 同人誌 returns the existing row;
the 同人誌 is locked, and its first cover is main, later ones not. SECURITY INVOKER: the owner may do
each step (doujinshi-entry D18, D21)';

REVOKE EXECUTE ON FUNCTION attach_doujinshi_cover(text, text, integer, uuid)
FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION attach_doujinshi_cover(text, text, integer, uuid)
TO authenticated;

COMMENT ON TABLE 同人誌_書影 IS
'A 同人誌''s cover images in Storage, as 書影 for 体現形; at most one is the main cover. The object
path is <同人誌_id>/<64 hex sha256 of the stored bytes>.<jpg|png|webp>, the extension from image_mime
(the loader''s storage.object_path rule; attach_doujinshi_cover refuses any other) (doujinshi-entry D18)';
