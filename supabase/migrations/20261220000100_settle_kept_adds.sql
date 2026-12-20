-- settle-kept-adds (spec catalog/volume-drafts and client/shopping-pwa; design
-- D1 to D7; task 1). An add carries the status its copy gets (copy_status); a
-- kept add can be withdrawn (shop_add_withdrawn), names the 出版社 that matched
-- (shop_add_kept_publisher) and records the owner's choice among them
-- (shop_add_publisher_choice); the owner settles a kept add through four
-- functions, and loses UPDATE and DELETE on the add tables.

--
-- add_retry_interval: how long a not_found add waits before it is looked up again
--

CREATE FUNCTION add_retry_interval()
RETURNS interval
LANGUAGE sql
IMMUTABLE
AS $$ SELECT interval '7 days' $$;

COMMENT ON FUNCTION add_retry_interval() IS
'How long after it was kept a not_found add is looked up again: 7 days, without end (Gate 1
question 2 of settle-kept-adds; spec catalog/volume-drafts). shop_add_state.next_retry_at and the
add processor both read it';

--
-- The add's status (D1)
--

ALTER TABLE shop_add
ADD COLUMN copy_status item_status NOT NULL DEFAULT 'want',
ADD CONSTRAINT shop_add_copy_status_check CHECK (copy_status IN ('want', 'queued', 'research'));

COMMENT ON COLUMN shop_add.copy_status IS
'The status the add''s copy gets when the add is processed: want, queued or research (D1 of
settle-kept-adds). A bought add''s copy is purchased or duplicate whatever this says';
COMMENT ON CONSTRAINT shop_add_copy_status_check ON shop_add IS
'An add offers three statuses; in cart and the rest are refused';
COMMENT ON TABLE shop_add IS
'A volume the owner asked to add while shopping, by ISBN, title or both. It waits here until
the discovery worker or the owner settles it: shop_add_added, shop_add_kept, shop_add_withdrawn,
or none (queued). op_id is the client''s operation id, so a replayed insert (PostgREST
resolution=ignore-duplicates) writes once (spec catalog/volume-drafts)
FD: op_id -> isbn, title, note, copy_status';

--
-- Withdrawn, the named 出版社 and the owner's choice (D3, D4)
--

CREATE TABLE shop_add_withdrawn (
    shop_add_id integer PRIMARY KEY REFERENCES shop_add (id) ON DELETE RESTRICT,
    kept_reason shop_add_kept_reason NOT NULL,
    kept_detail text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE shop_add_withdrawn IS
'An add the owner gave up on, with the reason it had been kept for: the processor never looks it
up again (ADR-006 §3; spec catalog/volume-drafts)
FD: shop_add_id -> kept_reason, kept_detail';

CREATE TABLE shop_add_kept_publisher (
    shop_add_id integer NOT NULL REFERENCES shop_add_kept (shop_add_id) ON DELETE RESTRICT,
    出版社_id integer NOT NULL REFERENCES 出版社 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (shop_add_id, 出版社_id)
);

CREATE INDEX shop_add_kept_publisher_出版社_id_idx ON shop_add_kept_publisher (出版社_id);

COMMENT ON TABLE shop_add_kept_publisher IS
'The 出版社 a kept add''s record matched, when several did: what the latest lookup found, replaced
by every keep_add and deleted with the kept row (ADR-006 §3; spec catalog/volume-drafts)';

CREATE TABLE shop_add_publisher_choice (
    shop_add_id integer PRIMARY KEY REFERENCES shop_add (id) ON DELETE RESTRICT,
    出版社_id integer NOT NULL REFERENCES 出版社 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX shop_add_publisher_choice_出版社_id_idx ON shop_add_publisher_choice (出版社_id);

COMMENT ON TABLE shop_add_publisher_choice IS
'The 出版社 the owner chose for an add whose record matched several; it outlives the kept row, and
the processor uses it on the next lookup (ADR-006 §3; spec catalog/volume-drafts)
FD: shop_add_id -> 出版社_id';

CREATE TRIGGER set_shop_add_withdrawn_modified_at BEFORE UPDATE ON shop_add_withdrawn
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_shop_add_kept_publisher_modified_at BEFORE UPDATE ON shop_add_kept_publisher
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_shop_add_publisher_choice_modified_at BEFORE UPDATE ON shop_add_publisher_choice
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- One outcome at a time, now across three tables (D3)
--

CREATE OR REPLACE FUNCTION shop_add_outcome_exclusive()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF (SELECT count(*) FROM shop_add_added AS a WHERE a.shop_add_id = NEW.shop_add_id)
        + (SELECT count(*) FROM shop_add_kept AS k WHERE k.shop_add_id = NEW.shop_add_id)
        + (SELECT count(*) FROM shop_add_withdrawn AS w WHERE w.shop_add_id = NEW.shop_add_id) > 1
    THEN
        RAISE EXCEPTION 'shop_add %: added, kept and withdrawn are exclusive', NEW.shop_add_id
            USING ERRCODE = '23514';
    END IF;
    IF EXISTS (SELECT 1 FROM shop_add_withdrawn AS w WHERE w.shop_add_id = NEW.shop_add_id)
        AND EXISTS (SELECT 1 FROM shop_add_purchase AS p WHERE p.shop_add_id = NEW.shop_add_id)
    THEN
        RAISE EXCEPTION 'shop_add %: a bought add cannot be withdrawn', NEW.shop_add_id
            USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END;
$$;

COMMENT ON FUNCTION shop_add_outcome_exclusive() IS
'Deferred check that an add is in at most one of shop_add_added, shop_add_kept and
shop_add_withdrawn, and that a withdrawn add is not bought (a shop_add_purchase row); fails with
23514 (spec catalog/volume-drafts)';

CREATE CONSTRAINT TRIGGER shop_add_outcome_exclusive
AFTER INSERT OR UPDATE ON shop_add_withdrawn
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION shop_add_outcome_exclusive();
CREATE CONSTRAINT TRIGGER shop_add_outcome_exclusive
AFTER INSERT OR UPDATE ON shop_add_purchase
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION shop_add_outcome_exclusive();

--
-- shop_add_state (D3, D5): withdrawn before the queued fallback, so the
-- processor, which takes state = 'queued', never looks a withdrawn add up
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
    ) AS publishers
FROM shop_add AS a
LEFT JOIN shop_add_added AS d ON a.id = d.shop_add_id
LEFT JOIN shop_add_kept AS k ON a.id = k.shop_add_id
LEFT JOIN shop_add_withdrawn AS w ON a.id = w.shop_add_id
LEFT JOIN shop_add_purchase AS p ON a.id = p.shop_add_id
LEFT JOIN purchase_line AS l ON p.purchase_line_id = l.id;

COMMENT ON VIEW shop_add_state IS
'Each add with its state: added (a copy), withdrawn (the owner gave up), kept (with a reason), or
queued (none); the status its copy gets; the purchase it was bought in, if any; for a not_found
add, when it is next looked up (next_retry_at); and the 出版社 a kept add matched, by name
(publishers). A withdrawn add keeps the reason it was kept for. Runs with the caller''s rights
(spec catalog/volume-drafts)';

--
-- keep_add: names the matching 出版社, and leaves a withdrawn add alone (D4, D9)
--

DROP FUNCTION keep_add(integer, shop_add_kept_reason, text);

CREATE FUNCTION keep_add(
    shop_add_id integer,
    reason shop_add_kept_reason,
    detail text DEFAULT NULL,
    publishers integer[] DEFAULT NULL
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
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
END;
$$;

ALTER FUNCTION keep_add(integer, shop_add_kept_reason, text, integer[]) OWNER TO postgres;

COMMENT ON FUNCTION keep_add(integer, shop_add_kept_reason, text, integer[]) IS
'Keeps an add for the owner, with its reason and detail, and the 出版社 its record matched
(publishers, each distinct id one shop_add_kept_publisher row; a repeat replaces them). A repeat
replaces the reason and detail and advances modified_at, which dates the weekly retry of a
not_found add. A withdrawn add is left alone: it returns without writing. Errors: P0002 (no such
add), 55000 (the add is added), 23503 (a 出版社 that does not exist). SECURITY DEFINER, for
discovery_worker only (spec catalog/volume-drafts; design D4, D9 of settle-kept-adds)';

--
-- apply_add: the copy takes the add's status (D7); a withdrawn add is left
-- alone (D9); a not_found retry clears the named 出版社 with the kept row (D4)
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
    v_work_id integer;
    v_expression_id integer;
    v_volume_id integer;
    v_copy_id integer;
    v_series_id integer;
    v_new_release boolean := false;
    v_new_copy boolean := false;
    v_work line_work;
    v_status item_status;
    v_copy_status item_status;
BEGIN
    -- 1. Lock the add. A settled or withdrawn add is left alone, so a repeat
    -- is a no-op; a not_found add is being retried, so its kept row goes.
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
        DELETE FROM shop_add_kept_publisher AS kp WHERE kp.shop_add_id = apply_add.shop_add_id;
        DELETE FROM shop_add_kept AS k WHERE k.shop_add_id = apply_add.shop_add_id;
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
        -- 2. The ISBN is on a 体現形 already.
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
    ELSE
        -- 3. A new 体現形, from what the processor found. A bought add's work
        -- is new_work when the 著作 is made here, else the 著作's as it
        -- stands before its new 体現形 exists (D8).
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
        VALUES (v_expression_id, '単行本')
        ON CONFLICT ON CONSTRAINT edition_run_pkey DO NOTHING;

        SELECT k.id INTO v_volume_id
        FROM 巻 AS k
        WHERE
            k.表現形_id = v_expression_id
            AND k.edition_type = '単行本'
            AND k.巻次 = apply_add.volume ->> '巻次';
        IF NOT FOUND THEN
            INSERT INTO 巻 (表現形_id, edition_type, 巻次)
            VALUES (v_expression_id, '単行本', apply_add.volume ->> '巻次')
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
    -- this 体現形 or an add of this ISBN, or when the 体現形 has an owned copy
    -- (the one it takes is buyable, so not owned); else purchased (D12).
    IF v_line_id IS NULL THEN
        INSERT INTO 個別資料 (体現形_id, status)
        VALUES (v_manifestation_id, v_copy_status)
        RETURNING id INTO v_copy_id;
        v_new_copy := true;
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
            SELECT 1 FROM 個別資料 AS c
            WHERE c.体現形_id = v_manifestation_id AND is_owned(c.status)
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

    -- 5. The ISBN is seen, and the add is added.
    INSERT INTO seen_identifier (source_kind, identifier)
    VALUES ('ndl_search', v_isbn)
    ON CONFLICT ON CONSTRAINT seen_identifier_pkey DO NOTHING;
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
retried, its named 出版社 cleared).
When a 体現形 has the ISBN: a bought add (shop_add_purchase) takes its lowest-numbered buyable copy
(is_buyable) that is not in cart and has no purchase line, or a new copy, linked to the add''s own
purchase line (purchase_item), whose price, discounts and prior fact stay as they are; any other
add gets a copy with the add''s status (want, queued or research) only if no copy has a want-list status, out of print or an owned status, else
it is kept as already_tracked. Otherwise volume describes the new rows: {"著作_id"?, "title",
"読み"|null, "著作_ap", "表現形_ap", "巻次", "版表示"? (通常版), "出版社_id", "出版者"|null,
"release_date" (YYYY-MM-DD)|null, "シリーズ_id"|null}. Without 著作_id (absent or null) it makes
the 著作 and its original ja 表現形; it makes the 単行本 edition_run and 巻 unless they exist, the
冊子 体現形, and its 体現形_シリーズ or, with no シリーズ, a 体現形_シリーズ_未確認 row. The copy has the
add''s status, or for a bought add purchased, or duplicate when an earlier line of its purchase is a copy of
the 体現形 or an add of the ISBN, or the 体現形 has an owned copy. A bought add''s line gets its
work fact: new_work when the 著作 is made here, else followed_series when is_followed holds for
the 著作 (read before a new 体現形 is inserted), else collected_work. Each 体現形 and copy made here
gets origin shop_add with its side row naming the add; one only matched keeps its own. Records
seen_identifier (ndl_search). Errors: P0002 (no such add), 22023 (no ISBN on the add; no 体現形
has the ISBN and volume is NULL; 著作_id has no ja 表現形); a malformed volume fails as its write
does (22P02, 22007/22008, 23502, 23503, 23505, 23514). SECURITY DEFINER, for discovery_worker only
(spec catalog/volume-drafts, catalog/purchases, catalog/provenance; design D6 of shopping-pwa, D3,
D8, D12, D22 of receipt-details; D7 of settle-kept-adds)';

--
-- The owner functions, by the op id of the add (D6). SECURITY DEFINER, so
-- they are the only write path to an add once it is made; each locks the add
-- as keep_add and apply_add do, and a repeat returns the state without
-- writing. Each returns the state as text.
--

CREATE FUNCTION set_add_status(add_op_id uuid, status item_status)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_id integer;
    v_current item_status;
BEGIN
    IF set_add_status.status IS NULL THEN
        RAISE EXCEPTION 'a status is required' USING ERRCODE = '22004';
    END IF;
    SELECT a.id, a.copy_status INTO v_id, v_current
    FROM shop_add AS a WHERE a.op_id = set_add_status.add_op_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no add with op_id %', set_add_status.add_op_id USING ERRCODE = 'P0002';
    END IF;
    IF EXISTS (SELECT 1 FROM shop_add_purchase AS p WHERE p.shop_add_id = v_id)
        OR EXISTS (SELECT 1 FROM shop_add_added AS d WHERE d.shop_add_id = v_id)
        OR EXISTS (SELECT 1 FROM shop_add_withdrawn AS w WHERE w.shop_add_id = v_id)
    THEN
        RAISE EXCEPTION 'the status of add % is fixed', set_add_status.add_op_id
            USING ERRCODE = '55000';
    END IF;
    IF v_current <> set_add_status.status THEN
        UPDATE shop_add SET copy_status = set_add_status.status WHERE id = v_id;
    END IF;
    RETURN (SELECT s.state FROM shop_add_state AS s WHERE s.shop_add_id = v_id);
END;
$$;

CREATE FUNCTION retry_add(add_op_id uuid)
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
    DELETE FROM shop_add_kept_publisher AS kp WHERE kp.shop_add_id = v_id;
    DELETE FROM shop_add_kept AS k WHERE k.shop_add_id = v_id;
    RETURN 'queued';
END;
$$;

CREATE FUNCTION choose_add_publisher(add_op_id uuid, 出版社_id integer)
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
    DELETE FROM shop_add_kept_publisher AS kp WHERE kp.shop_add_id = v_id;
    DELETE FROM shop_add_kept AS k WHERE k.shop_add_id = v_id;
    RETURN 'queued';
END;
$$;

CREATE FUNCTION withdraw_add(add_op_id uuid)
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
    DELETE FROM shop_add_kept_publisher AS kp WHERE kp.shop_add_id = v_id;
    DELETE FROM shop_add_kept AS k WHERE k.shop_add_id = v_id;
    RETURN 'withdrawn';
END;
$$;

ALTER FUNCTION set_add_status(uuid, item_status) OWNER TO postgres;
ALTER FUNCTION retry_add(uuid) OWNER TO postgres;
ALTER FUNCTION choose_add_publisher(uuid, integer) OWNER TO postgres;
ALTER FUNCTION withdraw_add(uuid) OWNER TO postgres;

COMMENT ON FUNCTION set_add_status(uuid, item_status) IS
'Changes the status an add''s copy will get, by the add''s op id, and returns the add''s state. A
repeat of the same status writes nothing. Errors: P0002 (no such add), 55000 (the add is bought,
added or withdrawn: its status is fixed), 22004 (no status), 23514 (a status outside want, queued and research).
SECURITY DEFINER, for authenticated only (spec catalog/volume-drafts; ADR-007; D6 of
settle-kept-adds)';
COMMENT ON FUNCTION retry_add(uuid) IS
'Sends a kept add back to the queue, by its op id, so the processor looks it up again: deletes its
kept 出版社 rows, then its kept row, and returns queued. A queued add returns queued without
writing. Errors: P0002 (no such add), 55000 (the add is added or withdrawn). SECURITY DEFINER, for
authenticated only (spec catalog/volume-drafts; ADR-007; D6 of settle-kept-adds)';
COMMENT ON FUNCTION choose_add_publisher(uuid, integer) IS
'Records the owner''s choice among the 出版社 a kept add named, by the add''s op id, and queues the
add: upserts shop_add_publisher_choice, deletes the kept 出版社 rows, then the kept row, and returns
queued. A queued add that already has that choice returns queued without writing. Errors: P0002 (no
such add), 55000 (the add is added or withdrawn, or queued without that choice), 22023 (a 出版社 the
kept add does not name). SECURITY DEFINER, for authenticated only (spec catalog/volume-drafts;
ADR-007; D6 of settle-kept-adds)';
COMMENT ON FUNCTION withdraw_add(uuid) IS
'Withdraws a kept add, by its op id: moves its reason and detail to shop_add_withdrawn, deletes its
kept 出版社 rows, then its kept row, and returns withdrawn. A withdrawn add returns withdrawn
without writing. Errors: P0002 (no such add), 55000 (the add is bought, added or queued).
SECURITY DEFINER, for authenticated only (spec catalog/volume-drafts; ADR-007; D6 of
settle-kept-adds)';

--
-- Grants. supabase/postgres grants EXECUTE on new functions to the API roles,
-- and PostgreSQL to PUBLIC: keep_add stays the worker's alone, the four
-- owner functions the owner's.
--

REVOKE EXECUTE ON FUNCTION keep_add(integer, shop_add_kept_reason, text, integer[])
FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION keep_add(integer, shop_add_kept_reason, text, integer[])
TO discovery_worker;

REVOKE EXECUTE ON FUNCTION
set_add_status(uuid, item_status),
retry_add(uuid),
choose_add_publisher(uuid, integer),
withdraw_add(uuid)
FROM PUBLIC, anon, discovery_worker, service_role;
GRANT EXECUTE ON FUNCTION
set_add_status(uuid, item_status),
retry_add(uuid),
choose_add_publisher(uuid, integer),
withdraw_add(uuid)
TO authenticated;

-- The default grants would also open add_retry_interval to anon.
REVOKE EXECUTE ON FUNCTION add_retry_interval() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION add_retry_interval() TO authenticated, discovery_worker, service_role;

-- The owner makes an add and a purchase's add, and changes an add after only
-- through the functions above (D6).
REVOKE UPDATE, DELETE ON shop_add, shop_add_added, shop_add_kept, shop_add_purchase
FROM authenticated;
REVOKE INSERT ON shop_add_added, shop_add_kept FROM authenticated;

REVOKE ALL ON shop_add_withdrawn, shop_add_kept_publisher, shop_add_publisher_choice
FROM anon, authenticated, discovery_worker;
GRANT SELECT ON shop_add_withdrawn, shop_add_kept_publisher, shop_add_publisher_choice
TO authenticated, discovery_worker;
