-- shopping-pwa: purchases and the add queue (change shopping-pwa; specs
-- catalog/purchases and catalog/volume-drafts; task 1). The receipt's tax and
-- non-negative amounts on 購入, the owner's queue of volumes to add (shop_add),
-- and record_purchase, which records one shopping stop in one transaction and
-- is safe to repeat.

--
-- 購入: the receipt's tax, and no negative amounts
--

ALTER TABLE 購入
ADD COLUMN tax_jpy numeric(10, 0),
ADD CONSTRAINT 購入_tax_jpy_check CHECK (tax_jpy >= 0),
ADD CONSTRAINT 購入_total_jpy_check CHECK (total_jpy >= 0);

COMMENT ON COLUMN 購入.tax_jpy IS
'The consumption tax paid, in yen, as printed on the receipt; NULL when unknown (spec catalog/purchases)';
COMMENT ON CONSTRAINT 購入_tax_jpy_check ON 購入 IS
'The tax is never negative (spec catalog/purchases: Negative tax rejected)';
COMMENT ON CONSTRAINT 購入_total_jpy_check ON 購入 IS
'The total is never negative (spec catalog/purchases)';

--
-- The add queue
--

CREATE TYPE shop_add_kept_reason AS ENUM (
    'not_found',
    'ambiguous',
    'unknown_publisher',
    'title_only',
    'already_tracked'
);

COMMENT ON TYPE shop_add_kept_reason IS
'Why a queued add stayed in the owner''s hands instead of becoming a copy (spec catalog/volume-drafts)';

CREATE TABLE shop_add (
    id serial PRIMARY KEY,
    op_id uuid NOT NULL,
    isbn text,
    title text,
    note text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT shop_add_op_id_key UNIQUE (op_id),
    CONSTRAINT shop_add_isbn_check CHECK (isbn13_is_valid(isbn) AND isbn ~ '^97[89]'),
    CONSTRAINT shop_add_target_check CHECK (num_nonnulls(isbn, title) >= 1),
    CONSTRAINT shop_add_title_check CHECK (btrim(title) <> '')
);

COMMENT ON TABLE shop_add IS
'A volume the owner asked to add while shopping, by ISBN, title or both. It waits here until
the discovery worker or the owner settles it: shop_add_added, shop_add_kept, or neither
(queued). op_id is the client''s operation id, so a replayed insert (PostgREST
resolution=ignore-duplicates) writes once (spec catalog/volume-drafts)
FD: op_id -> isbn, title, note';
COMMENT ON COLUMN shop_add.op_id IS 'Client operation id; the natural key (ADR-006 §2)';
COMMENT ON COLUMN shop_add.isbn IS
'The 13-digit ISBN, normalized on write by shop_add_isbn_normalize; NULL for a title-only add';
COMMENT ON CONSTRAINT shop_add_isbn_check ON shop_add IS
'A valid ISBN-13 with a 978 or 979 prefix: a price barcode (192…) is refused by the trigger first';
COMMENT ON CONSTRAINT shop_add_target_check ON shop_add IS
'An add names an ISBN or a title';

CREATE FUNCTION shop_add_isbn_normalize()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    code text;
BEGIN
    IF NEW.isbn IS NOT NULL THEN
        code := isbn_normalize(NEW.isbn);
        IF code LIKE '192%' THEN
            RAISE EXCEPTION 'price barcode, not an ISBN: %', code
                USING
                    ERRCODE = '22023',
                    DETAIL = 'price_barcode',
                    HINT = '上段のバーコードをスキャンしてください';
        END IF;
        NEW.isbn := code;
    END IF;
    RETURN NEW;
END;
$$;

COMMENT ON FUNCTION shop_add_isbn_normalize() IS
'Writes shop_add.isbn as its 13 digits (isbn_normalize) and refuses a price barcode (192…)
with 22023, DETAIL price_barcode, as isbn_lookup does (ADR-006; spec catalog/volume-drafts)';

-- Trigger functions are kept from every caller (migration 20261211000400).
REVOKE EXECUTE ON FUNCTION shop_add_isbn_normalize()
FROM public, anon, authenticated, discovery_worker, service_role;

CREATE TRIGGER shop_add_isbn_normalize BEFORE INSERT OR UPDATE ON shop_add
FOR EACH ROW EXECUTE FUNCTION shop_add_isbn_normalize();
CREATE TRIGGER set_shop_add_modified_at BEFORE UPDATE ON shop_add
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

-- How an add ended: a side table per outcome (ADR-006: a missing relationship
-- is a row elsewhere, never a NULL). No row in either: still queued.

CREATE TABLE shop_add_added (
    shop_add_id integer PRIMARY KEY REFERENCES shop_add (id) ON DELETE RESTRICT,
    個別資料_id integer NOT NULL REFERENCES 個別資料 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT shop_add_added_個別資料_id_key UNIQUE (個別資料_id)
);

COMMENT ON TABLE shop_add_added IS
'An add that became a copy: the 個別資料 it created or matched (spec catalog/volume-drafts)
FD: shop_add_id -> 個別資料_id';

CREATE TABLE shop_add_kept (
    shop_add_id integer PRIMARY KEY REFERENCES shop_add (id) ON DELETE RESTRICT,
    reason shop_add_kept_reason NOT NULL,
    detail text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE shop_add_kept IS
'An add left for the owner to settle, and why (spec catalog/volume-drafts)
FD: shop_add_id -> reason, detail';

CREATE TABLE shop_add_purchase (
    shop_add_id integer PRIMARY KEY REFERENCES shop_add (id) ON DELETE RESTRICT,
    購入_id integer NOT NULL REFERENCES 購入 (id) ON DELETE RESTRICT,
    price_jpy numeric(10, 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT shop_add_purchase_price_jpy_check CHECK (price_jpy >= 0)
);

CREATE INDEX shop_add_purchase_購入_id_idx ON shop_add_purchase (購入_id);

COMMENT ON TABLE shop_add_purchase IS
'The purchase an add was bought in, at its receipt price: an ISBN line of record_purchase that no
体現形 has queues an add and links it here (spec catalog/purchases: Unknown ISBN)
FD: shop_add_id -> 購入_id, price_jpy';

CREATE TRIGGER set_shop_add_added_modified_at BEFORE UPDATE ON shop_add_added
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_shop_add_kept_modified_at BEFORE UPDATE ON shop_add_kept
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_shop_add_purchase_modified_at BEFORE UPDATE ON shop_add_purchase
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

-- An add ends one way: a deferred check, so one transaction may move it from
-- one outcome to the other. SECURITY DEFINER: it must see both tables whatever
-- the writer's grants (the worker writes one, the owner the other).
CREATE FUNCTION shop_add_outcome_exclusive()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM shop_add_added AS a WHERE a.shop_add_id = NEW.shop_add_id)
        AND EXISTS (SELECT 1 FROM shop_add_kept AS k WHERE k.shop_add_id = NEW.shop_add_id)
    THEN
        RAISE EXCEPTION 'shop_add %: added and kept are exclusive', NEW.shop_add_id
            USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END;
$$;

COMMENT ON FUNCTION shop_add_outcome_exclusive() IS
'Deferred check that an add is not in both shop_add_added and shop_add_kept; fails with 23514
(spec catalog/volume-drafts)';

REVOKE EXECUTE ON FUNCTION shop_add_outcome_exclusive()
FROM public, anon, authenticated, discovery_worker, service_role;

CREATE CONSTRAINT TRIGGER shop_add_outcome_exclusive
AFTER INSERT OR UPDATE ON shop_add_added
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION shop_add_outcome_exclusive();
CREATE CONSTRAINT TRIGGER shop_add_outcome_exclusive
AFTER INSERT OR UPDATE ON shop_add_kept
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION shop_add_outcome_exclusive();

CREATE VIEW shop_add_state WITH (security_invoker = true) AS
SELECT
    a.id AS shop_add_id,
    a.op_id,
    a.isbn,
    a.title,
    a.note,
    a.created_at,
    CASE
        WHEN d.shop_add_id IS NOT NULL THEN 'added'
        WHEN k.shop_add_id IS NOT NULL THEN 'kept'
        ELSE 'queued'
    END AS state,
    k.reason,
    k.detail,
    d.個別資料_id,
    p.購入_id
FROM shop_add AS a
LEFT JOIN shop_add_added AS d ON a.id = d.shop_add_id
LEFT JOIN shop_add_kept AS k ON a.id = k.shop_add_id
LEFT JOIN shop_add_purchase AS p ON a.id = p.shop_add_id;

COMMENT ON VIEW shop_add_state IS
'Each add with its state: added (a copy), kept (with a reason), or queued (neither); and the
purchase it was bought in, if any. Runs with the caller''s rights (spec catalog/volume-drafts)';

-- Default privileges gave authenticated SELECT, INSERT, UPDATE and DELETE. The
-- worker gets what it needs in a later migration (the shopping-pwa worker task).
REVOKE ALL ON shop_add, shop_add_added, shop_add_kept, shop_add_purchase, shop_add_state
FROM discovery_worker;

--
-- record_purchase
--

CREATE TABLE purchase_op (
    op_id uuid PRIMARY KEY,
    購入_id integer NOT NULL REFERENCES 購入 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT purchase_op_購入_id_key UNIQUE (購入_id)
);

COMMENT ON TABLE purchase_op IS
'The client operation id of the call that made a 購入, so a replayed record_purchase returns
that 購入 and writes nothing (spec catalog/purchases: Repeating a purchase is harmless)
FD: op_id -> 購入_id';

CREATE TRIGGER set_purchase_op_modified_at BEFORE UPDATE ON purchase_op
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

REVOKE ALL ON purchase_op FROM discovery_worker;

CREATE FUNCTION is_buyable(status item_status)
RETURNS boolean
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT status::text IN ('pending', 'research', 'queued', 'want', 'in cart', 'out of print')
$$;

COMMENT ON FUNCTION is_buyable(item_status) IS
'The statuses a copy can be bought from: pending, research, queued, want, in cart, out of print.
proxy request and ordered are already on their way. One set for record_purchase and for a bought
add''s apply_add (spec catalog/purchases, catalog/volume-drafts)';

REVOKE EXECUTE ON FUNCTION is_buyable(item_status) FROM public, anon;
GRANT EXECUTE ON FUNCTION is_buyable(item_status) TO authenticated, discovery_worker, service_role;

CREATE FUNCTION record_purchase(
    op_id uuid,
    小売店_id integer,
    purchased_at timestamptz,
    lines jsonb,
    total_jpy numeric DEFAULT NULL,
    tax_jpy numeric DEFAULT NULL,
    new_store_title text DEFAULT NULL,
    new_store_location text DEFAULT NULL
)
RETURNS integer
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_purchase_id integer;
    v_line jsonb;
    v_copy_id integer;
    v_status item_status;
    v_code text;
    v_manifestation_id integer;
    v_price numeric;
    v_add_id integer;
    v_store_id integer := record_purchase.小売店_id;
    v_store_title text := btrim(record_purchase.new_store_title);
    v_store_location text := nullif(btrim(record_purchase.new_store_location), '');
BEGIN
    -- 1. A replay returns the 購入 the first call made.
    SELECT o.購入_id INTO v_purchase_id
    FROM purchase_op AS o
    WHERE o.op_id = record_purchase.op_id;
    IF FOUND THEN
        RETURN v_purchase_id;
    END IF;

    IF record_purchase.purchased_at IS NULL THEN
        RAISE EXCEPTION 'a purchase needs the time it was made' USING ERRCODE = '22023';
    END IF;

    IF jsonb_typeof(record_purchase.lines) IS DISTINCT FROM 'array'
        OR jsonb_array_length(record_purchase.lines) = 0
    THEN
        RAISE EXCEPTION 'a purchase needs at least one line' USING ERRCODE = '22023';
    END IF;

    -- The store: an existing 小売店_id, or a new store's title (and location),
    -- found by its natural key or created here (design D16). Several offline
    -- purchases at one new store need no ordering: the first creates it, later
    -- ones find it.
    IF v_store_id IS NULL AND record_purchase.new_store_title IS NULL THEN
        IF v_store_location IS NOT NULL THEN
            RAISE EXCEPTION 'a new store''s location needs its title, and a 小売店_id takes neither'
                USING ERRCODE = '22023';
        END IF;
        RAISE EXCEPTION 'a purchase names its store: a 小売店_id or a new store''s title, not neither'
            USING ERRCODE = '22023';
    END IF;
    IF v_store_id IS NOT NULL AND record_purchase.new_store_title IS NOT NULL THEN
        RAISE EXCEPTION 'a purchase names its store: a 小売店_id or a new store''s title, not both'
            USING ERRCODE = '22023';
    END IF;
    IF v_store_id IS NOT NULL AND record_purchase.new_store_location IS NOT NULL THEN
        RAISE EXCEPTION 'a new store''s location needs its title, and a 小売店_id takes neither'
            USING ERRCODE = '22023';
    END IF;
    IF v_store_id IS NULL THEN
        IF v_store_title = '' THEN
            RAISE EXCEPTION 'a new store needs a name' USING ERRCODE = '22023';
        END IF;
        SELECT s.id INTO v_store_id
        FROM 小売店 AS s
        WHERE s.title = v_store_title AND s.store_location IS NOT DISTINCT FROM v_store_location;
        IF NOT FOUND THEN
            INSERT INTO 小売店 (title, store_location)
            VALUES (v_store_title, v_store_location)
            RETURNING id INTO v_store_id;
        END IF;
    END IF;

    -- 2. The 購入 and its operation id. An unknown 小売店 is 23503, a negative
    -- amount 23514, and the same store and time under another op_id 23505 on
    -- 購入_natural_key.
    INSERT INTO 購入 (小売店_id, purchased_at, status, total_jpy, tax_jpy)
    VALUES (
        v_store_id,
        record_purchase.purchased_at,
        'in luggage',
        record_purchase.total_jpy,
        record_purchase.tax_jpy
    )
    RETURNING id INTO v_purchase_id;

    INSERT INTO purchase_op (op_id, 購入_id) VALUES (record_purchase.op_id, v_purchase_id);

    -- 3. Each line in array order. A copy is marked purchased as its line is
    -- recorded, so a later line cannot take it again.
    FOR v_line IN SELECT e.value FROM jsonb_array_elements(record_purchase.lines) AS e LOOP
        IF jsonb_typeof(v_line) IS DISTINCT FROM 'object'
            OR (v_line ? '個別資料_id') = (v_line ? 'isbn')
        THEN
            RAISE EXCEPTION 'a line names a 個別資料_id or an isbn: %', v_line
                USING ERRCODE = '22023';
        END IF;
        v_price := (v_line ->> 'price_jpy')::numeric;
        IF v_price < 0 OR v_price <> trunc(v_price) THEN
            RAISE EXCEPTION 'a line price is a whole number of yen, not negative: %', v_line
                USING ERRCODE = '22023';
        END IF;
        v_copy_id := NULL;

        IF v_line ? '個別資料_id' THEN
            v_copy_id := (v_line ->> '個別資料_id')::integer;
            IF v_copy_id IS NULL THEN
                RAISE EXCEPTION 'a line needs its 個別資料_id: %', v_line USING ERRCODE = '22023';
            END IF;
            SELECT c.status INTO v_status
            FROM 個別資料 AS c
            WHERE c.id = v_copy_id
            FOR UPDATE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'copy % not found', v_copy_id
                    USING ERRCODE = '23503', DETAIL = format('個別資料_id=%s', v_copy_id);
            END IF;
            IF NOT is_buyable(v_status) THEN
                RAISE EXCEPTION 'copy % cannot be bought from status %', v_copy_id, v_status
                    USING
                        ERRCODE = '55000',
                        DETAIL = format('個別資料_id=%s status=%s', v_copy_id, v_status);
            END IF;
        ELSE
            v_code := isbn_normalize(v_line ->> 'isbn');
            IF v_code IS NULL THEN
                RAISE EXCEPTION 'a line needs its isbn: %', v_line USING ERRCODE = '22023';
            END IF;
            IF v_code LIKE '192%' THEN
                RAISE EXCEPTION 'price barcode, not an ISBN: %', v_code
                    USING
                        ERRCODE = '22023',
                        DETAIL = 'price_barcode',
                        HINT = '上段のバーコードをスキャンしてください';
            END IF;
            IF NOT isbn13_is_valid(v_code) OR v_code !~ '^97[89]' THEN
                RAISE EXCEPTION 'not a valid ISBN: %', v_line ->> 'isbn' USING ERRCODE = '22023';
            END IF;

            SELECT t.id INTO v_manifestation_id FROM 体現形 AS t WHERE t.isbn = v_code;
            IF NOT FOUND THEN
                -- No 体現形 has it: queue an add, bought in this 購入.
                INSERT INTO shop_add (op_id, isbn)
                VALUES (gen_random_uuid(), v_code)
                RETURNING id INTO v_add_id;
                INSERT INTO shop_add_purchase (shop_add_id, 購入_id, price_jpy)
                VALUES (v_add_id, v_purchase_id, v_price);
                CONTINUE;
            END IF;

            -- The lowest-numbered copy that can still be bought, else a new one.
            SELECT c.id INTO v_copy_id
            FROM 個別資料 AS c
            WHERE
                c.体現形_id = v_manifestation_id
                AND is_buyable(c.status)
            ORDER BY c.copy_number
            LIMIT 1
            FOR UPDATE;
            IF NOT FOUND THEN
                INSERT INTO 個別資料 (体現形_id, status, purchase_date)
                VALUES (v_manifestation_id, 'purchased', record_purchase.purchased_at)
                RETURNING id INTO v_copy_id;
            END IF;
        END IF;

        -- 4. The line, and the copy bought at the purchase's time.
        INSERT INTO purchase_item (購入_id, 個別資料_id, price_jpy)
        VALUES (v_purchase_id, v_copy_id, v_price);
        UPDATE 個別資料
        SET status = 'purchased', purchase_date = record_purchase.purchased_at
        WHERE id = v_copy_id;
    END LOOP;

    RETURN v_purchase_id;
END;
$$;

COMMENT ON FUNCTION record_purchase(uuid, integer, timestamptz, jsonb, numeric, numeric, text, text) IS
'Records one purchase in one transaction, idempotent by op_id (a replay returns the first call''s
購入). lines is a JSON array of {"個別資料_id": n, "price_jpy": n|null} or {"isbn": s, "price_jpy":
n|null}; the 購入 is `in luggage`. A copy line takes a copy that is pending, research, queued, want,
in cart or out of print, else 55000 with DETAIL 個別資料_id=N status=S. An ISBN line takes the
体現形''s lowest-numbered such copy, else makes a purchased copy, else (no 体現形) queues a shop_add
linked to the 購入. Errors: 22023 (bad ISBN, price barcode 192…, empty lines, a malformed line),
23503 (unknown 小売店 or copy), 23514 (negative amount), 23505 (same store and time under another
op_id: 購入_natural_key). Also 22023 for a NULL purchased_at and a negative or fractional line price.
A concurrent replay of one op_id surfaces as 23505 or 40001, which the client retries; the retry
returns the first call''s id. The store is 小売店_id, or, with 小売店_id NULL, a new store:
new_store_title (required, trimmed) and new_store_location (optional; blank is none). A new store is
the 小売店 with that title and location (NULL-safe), else one created in this transaction, so
purchases queued offline at one new store share one row in any order. Exactly one of 小売店_id and
new_store_title, else 22023 naming the problem; also 22023 for a blank title, or a location without
a title. Runs as the caller (spec catalog/purchases; ADR-006, ADR-007; design D16)';

REVOKE EXECUTE ON FUNCTION record_purchase(uuid, integer, timestamptz, jsonb, numeric, numeric, text, text)
FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION record_purchase(uuid, integer, timestamptz, jsonb, numeric, numeric, text, text)
TO authenticated;
