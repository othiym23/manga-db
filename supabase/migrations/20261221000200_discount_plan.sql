-- discount-plan: one discount program per purchase, a program's rate, a
-- discount as an amount only, and programs saved in the app (change
-- discount-plan, #341, design D1 to D3, D5, D6; spec catalog/purchases,
-- "A purchase records its receipt amounts when known", "Recording a purchase
-- in one step" and "Discount programs and their fees"). The per-discount
-- program link is carried over to the purchase and dropped; so is the
-- discount's printed name. Supersedes receipt-details design D4 and D13 where
-- they name each discount, link programs per discount, and keep programs in
-- Studio.

--
-- The purchase's program (D1) and a program's rate (D2)
--

CREATE TABLE purchase_discount_program (
    購入_id integer PRIMARY KEY REFERENCES 購入 (id) ON DELETE RESTRICT,
    discount_program_id integer NOT NULL REFERENCES discount_program (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX purchase_discount_program_discount_program_id_idx
ON purchase_discount_program (discount_program_id);

COMMENT ON TABLE purchase_discount_program IS
'The discount program a 購入 was made under: every discount on its lines counts as given under it. A
購入 under no program has no row, and its discounts are outside any program; one program per 購入,
by the key (ADR-006 §3; spec catalog/purchases; design D1, D4 of discount-plan)
FD: 購入_id -> discount_program_id';

CREATE TABLE discount_program_rate (
    discount_program_id integer PRIMARY KEY REFERENCES discount_program (id) ON DELETE RESTRICT,
    rate numeric(6, 3) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT discount_program_rate_rate_check CHECK (rate > 0 AND rate <= 100)
);

COMMENT ON TABLE discount_program_rate IS
'A discount program''s rate, as a percentage above 0 and up to 100 (10 is 10%), which the 会計 board
prefills into 「割引を全明細に」; a program with no single rate has no row (ADR-006 §3, §5; spec
catalog/purchases; design D2 of discount-plan)
FD: discount_program_id -> rate';

CREATE TRIGGER set_purchase_discount_program_modified_at BEFORE UPDATE ON purchase_discount_program
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_discount_program_rate_modified_at BEFORE UPDATE ON discount_program_rate
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- Carry-over (D1): each 購入 is made under the program its discounts were
-- given under. A 購入 whose discounts were given under two programs refuses
-- the migration, naming it; a discount with no link on such a 購入 joins its
-- program, and a 購入 with no linked discount is under none.
--

DO $$
DECLARE
    v_two text;
BEGIN
    SELECT string_agg(format('購入 %s (programs %s)', t.購入_id, t.programs), '; ' ORDER BY t.購入_id)
    INTO v_two
    FROM (
        SELECT
            l.購入_id,
            string_agg(DISTINCT dp.discount_program_id::text, ', ') AS programs
        FROM purchase_line_discount_program AS dp
        INNER JOIN purchase_line_discount AS d ON dp.purchase_line_discount_id = d.id
        INNER JOIN purchase_line AS l ON d.purchase_line_id = l.id
        GROUP BY l.購入_id
        HAVING count(DISTINCT dp.discount_program_id) > 1
    ) AS t;
    IF v_two IS NOT NULL THEN
        RAISE EXCEPTION 'a 購入 is made under one discount program; these have discounts under two: %', v_two
            USING ERRCODE = '23514';
    END IF;
END;
$$;

INSERT INTO purchase_discount_program (購入_id, discount_program_id)
SELECT DISTINCT
    l.購入_id,
    dp.discount_program_id
FROM purchase_line_discount_program AS dp
INNER JOIN purchase_line_discount AS d ON dp.purchase_line_discount_id = d.id
INNER JOIN purchase_line AS l ON d.purchase_line_id = l.id;

-- discount_program_savings reads the purchase's program; its columns are as
-- before (migration 20261219000300).
CREATE OR REPLACE VIEW discount_program_savings WITH (security_invoker = true) AS
WITH given AS (
    SELECT
        pp.discount_program_id,
        extract(YEAR FROM local_purchased_at(b))::integer AS year,  -- noqa: RF04
        d.currency,
        sum(d.amount) AS discounts
    FROM purchase_discount_program AS pp
    INNER JOIN 購入 AS b ON pp.購入_id = b.id
    INNER JOIN purchase_line AS l ON b.id = l.購入_id
    INNER JOIN purchase_line_discount AS d ON l.id = d.purchase_line_id
    WHERE b.purchased_at IS NOT NULL
    GROUP BY pp.discount_program_id, extract(YEAR FROM local_purchased_at(b)), d.currency
),

paid AS (
    SELECT
        f.discount_program_id,
        extract(YEAR FROM f.period_start)::integer AS year,  -- noqa: RF04
        f.currency,
        sum(f.amount) AS fees
    FROM discount_program_fee AS f
    GROUP BY f.discount_program_id, extract(YEAR FROM f.period_start), f.currency
)

SELECT
    coalesce(g.discount_program_id, p.discount_program_id) AS discount_program_id,
    coalesce(g.year, p.year) AS year,  -- noqa: RF04
    coalesce(g.currency, p.currency) AS currency,
    coalesce(g.discounts, 0) AS discounts,
    coalesce(p.fees, 0) AS fees
FROM given AS g
FULL JOIN paid AS p
    ON g.discount_program_id = p.discount_program_id AND g.year = p.year AND g.currency = p.currency;

COMMENT ON VIEW discount_program_savings IS
'Per discount program, calendar year and currency: the sum of the discounts on lines of purchases
made under it that year (the year of local_purchased_at) and the sum of its fees whose period starts
that year; 0 where there are none, so a year with fees and no discounts shows. A discount on a
purchase under no program is in no row (spec catalog/purchases; receipt-details design D4;
discount-plan design D1)';

DROP TABLE purchase_line_discount_program;

--
-- A discount is an amount (D3). The NOTICE gives the deploy log the number
-- of printed names dropped.
--

DO $$
BEGIN
    RAISE NOTICE 'discount-plan: dropping the printed names of % discounts',
        (SELECT count(*) FROM purchase_line_discount);
END;
$$;

ALTER TABLE purchase_line_discount
DROP CONSTRAINT purchase_line_discount_name_check,
DROP COLUMN name;

COMMENT ON TABLE purchase_line_discount IS
'A discount printed against a receipt line, as an amount in the line''s currency; what it was given
under is its 購入''s program (purchase_discount_program). A line with a discount has a price, and
its discounts do not exceed it (check_purchase_line) (spec catalog/purchases; receipt-details design
D4; discount-plan design D3)
FD: id -> purchase_line_id, position, currency, amount
FD: purchase_line_id, position -> id
FD: purchase_line_id -> currency';

COMMENT ON TABLE discount_program IS
'A member card or other program discounts are given under, which a 購入 is made under; the owner
saves its name, rate and stores in the app (save_discount_program), its fees and notes in Studio
(spec catalog/purchases; receipt-details design D4; discount-plan design D5)
FD: id -> name, notes
FD: name -> id';

--
-- record_purchase gains the purchase's program, and reads calls queued by
-- the earlier app (D6)
--

DROP FUNCTION record_purchase(
    uuid, integer, timestamptz, currency, jsonb, numeric, jsonb, boolean, boolean, boolean, text, text, text,
    territory
);

CREATE FUNCTION record_purchase(
    op_id uuid,
    小売店_id integer,
    purchased_at timestamptz,
    currency currency,
    lines jsonb,
    total numeric DEFAULT NULL,
    taxes jsonb DEFAULT '[]',
    prices_exclude_tax boolean DEFAULT false,
    tax_free boolean DEFAULT false,
    past_receipt boolean DEFAULT false,
    new_store_english_name text DEFAULT NULL,
    new_store_japanese_name text DEFAULT NULL,
    new_store_location text DEFAULT NULL,
    new_store_country territory DEFAULT NULL,
    discount_program_id integer DEFAULT NULL
)
RETURNS integer
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_space constant text := E' \t\r\n' || chr(12288);
    v_purchase_id integer;
    v_currency currency := record_purchase.currency;
    v_line jsonb;
    v_n integer;
    v_line_id integer;
    v_copy_id integer;
    v_status item_status;
    v_kind prior_kind;
    v_code text;
    v_manifestation_id integer;
    v_price numeric;
    v_add_id integer;
    v_keys text;
    v_discount jsonb;
    v_d integer;
    v_amount numeric;
    -- The purchase's program (D6): the argument, else the one its discounts
    -- name on a call queued by the earlier app; and the line that named it.
    v_program integer := record_purchase.discount_program_id;
    v_program_line integer;
    v_discount_program integer;
    v_tax jsonb;
    v_uncatalogued jsonb;
    v_store_id integer := record_purchase.小売店_id;
    v_store_english text := btrim(record_purchase.new_store_english_name, E' \t\r\n' || chr(12288));
    v_store_japanese text := nullif(btrim(record_purchase.new_store_japanese_name, E' \t\r\n' || chr(12288)), '');
    v_store_location text := nullif(btrim(record_purchase.new_store_location, E' \t\r\n' || chr(12288)), '');
    v_past boolean := coalesce(record_purchase.past_receipt, false);
    -- Per line, by line number: the copy it names, its ISBN and the 体現形
    -- that has it.
    v_copies integer[] := '{}';
    v_codes text[] := '{}';
    v_releases integer[] := '{}';
    v_named integer[] := '{}';
    v_isbn_releases integer[] := '{}';
    v_owned integer[];
    v_settled integer[];
    v_taken integer[];
    v_sets boolean;
    v_new_copy boolean;
    v_new_status item_status;
    v_work line_work;
BEGIN
    -- 1. A replay returns the 購入 the first call made.
    SELECT o.購入_id INTO v_purchase_id
    FROM purchase_op AS o
    WHERE o.op_id = record_purchase.op_id;
    IF FOUND THEN
        RETURN v_purchase_id;
    END IF;

    IF v_currency IS NULL THEN
        RAISE EXCEPTION 'a purchase needs its currency, jpy or usd' USING ERRCODE = '22023';
    END IF;
    IF record_purchase.purchased_at IS NULL THEN
        RAISE EXCEPTION 'a purchase needs the time it was made' USING ERRCODE = '22023';
    END IF;
    IF jsonb_typeof(record_purchase.lines) IS DISTINCT FROM 'array'
        OR jsonb_array_length(record_purchase.lines) = 0
    THEN
        RAISE EXCEPTION 'a purchase needs at least one line' USING ERRCODE = '22023';
    END IF;
    IF record_purchase.taxes IS NOT NULL AND jsonb_typeof(record_purchase.taxes) <> 'array' THEN
        RAISE EXCEPTION 'taxes is an array of {"rate", "tax", "base", "base_includes_tax"}'
            USING ERRCODE = '22023';
    END IF;

    -- 2. The store: an existing 小売店_id, or a new store's names, location and
    -- country, found by its natural key or created here with its country's
    -- zone. Several offline purchases at one new store need no ordering: the
    -- first creates it, later ones find it.
    IF v_store_id IS NOT NULL
        AND num_nonnulls(
            record_purchase.new_store_japanese_name, record_purchase.new_store_location,
            record_purchase.new_store_country
        ) > 0
        AND record_purchase.new_store_english_name IS NULL
    THEN
        RAISE EXCEPTION 'a new store''s Japanese name, location and country need its English name, and a 小売店_id takes none'
            USING ERRCODE = '22023';
    END IF;
    IF v_store_id IS NULL AND record_purchase.new_store_english_name IS NULL THEN
        RAISE EXCEPTION 'a purchase names its store: a 小売店_id or a new store''s English name, not neither'
            USING ERRCODE = '22023';
    END IF;
    IF v_store_id IS NOT NULL AND record_purchase.new_store_english_name IS NOT NULL THEN
        RAISE EXCEPTION 'a purchase names its store: a 小売店_id or a new store''s English name, not both'
            USING ERRCODE = '22023';
    END IF;
    IF v_store_id IS NULL THEN
        IF v_store_english = '' THEN
            RAISE EXCEPTION 'a new store needs an English name: the one given is blank'
                USING ERRCODE = '22023';
        END IF;
        SELECT s.id INTO v_store_id
        FROM 小売店 AS s
        WHERE s.english_name = v_store_english AND s.store_location IS NOT DISTINCT FROM v_store_location;
        IF NOT FOUND THEN
            INSERT INTO 小売店 (english_name, japanese_name, store_location, country)
            VALUES (
                v_store_english, v_store_japanese, v_store_location,
                coalesce(record_purchase.new_store_country, 'jp')
            )
            RETURNING id INTO v_store_id;
        END IF;
    END IF;

    -- 3. The operation id first, then the 購入: brought home for a past
    -- receipt, whose books are home already, else in luggage. A concurrent
    -- replay so collides on purchase_op_pkey, the key step 1 read, which
    -- SERIALIZABLE reports as 40001 (retried), not on 購入_natural_key, which
    -- neither call read (#245). The op's FK to 購入 waits for the 購入 row.
    -- An unknown 小売店 is 23503, a negative or fractional-yen total 23514,
    -- and the same store and time under another op_id 23505 on
    -- 購入_natural_key.
    v_purchase_id := nextval(pg_get_serial_sequence('public.購入', 'id'));
    SET CONSTRAINTS "purchase_op_購入_id_fkey" DEFERRED;
    INSERT INTO purchase_op (op_id, 購入_id) VALUES (record_purchase.op_id, v_purchase_id);
    INSERT INTO 購入 (
        id, 小売店_id, purchased_at, status, currency, total, prices_exclude_tax, tax_free
    )
    VALUES (
        v_purchase_id,
        v_store_id,
        record_purchase.purchased_at,
        CASE WHEN v_past THEN 'brought home' ELSE 'in luggage' END::purchase_status,
        v_currency,
        record_purchase.total,
        coalesce(record_purchase.prices_exclude_tax, false),
        coalesce(record_purchase.tax_free, false)
    );
    SET CONSTRAINTS "purchase_op_購入_id_fkey" IMMEDIATE;

    -- 4. The tax per rate, with its base when given. A negative or
    -- fractional-yen tax is the CHECK's 23514.
    FOR v_tax IN SELECT e.value FROM jsonb_array_elements(coalesce(record_purchase.taxes, '[]')) AS e LOOP
        IF jsonb_typeof(v_tax) IS DISTINCT FROM 'object' OR v_tax ->> 'rate' IS NULL OR v_tax ->> 'tax' IS NULL THEN
            RAISE EXCEPTION 'a tax needs its rate and tax: %', v_tax USING ERRCODE = '22023';
        END IF;
        INSERT INTO purchase_tax (購入_id, rate, currency, tax)
        VALUES (v_purchase_id, (v_tax ->> 'rate')::numeric, v_currency, (v_tax ->> 'tax')::numeric);
        IF v_tax ->> 'base' IS NOT NULL THEN
            INSERT INTO purchase_tax_base (購入_id, rate, currency, base, base_includes_tax)
            VALUES (
                v_purchase_id, (v_tax ->> 'rate')::numeric, v_currency, (v_tax ->> 'base')::numeric,
                coalesce((v_tax ->> 'base_includes_tax')::boolean, false)
            );
        END IF;
    END LOOP;

    -- 5. Each line's shape, numbered from 1: the copy it names, or its ISBN
    -- and the 体現形 that has it, or what is not catalogued.
    FOR v_line, v_n IN
        SELECT e.value, e.n::integer
        FROM jsonb_array_elements(record_purchase.lines) WITH ORDINALITY AS e (value, n)
    LOOP
        IF jsonb_typeof(v_line) IS DISTINCT FROM 'object'
            OR (v_line ? '個別資料_id')::integer + (v_line ? 'isbn')::integer
            + (v_line ? 'uncatalogued')::integer <> 1
        THEN
            RAISE EXCEPTION 'line % names one of a 個別資料_id, an isbn or uncatalogued: %', v_n, v_line
                USING ERRCODE = '22023';
        END IF;
        SELECT string_agg(k, ', ' ORDER BY k) INTO v_keys
        FROM jsonb_object_keys(v_line) AS k
        WHERE k NOT IN ('個別資料_id', 'isbn', 'uncatalogued', 'price', 'discounts');
        IF v_keys IS NOT NULL THEN
            RAISE EXCEPTION 'line % has a key record_purchase does not take: %', v_n, v_keys
                USING ERRCODE = '22023';
        END IF;
        v_price := (v_line ->> 'price')::numeric;
        IF v_price < 0 OR v_price <> round(v_price, 2) OR (v_currency = 'jpy' AND v_price <> trunc(v_price)) THEN
            RAISE EXCEPTION 'line %: a price is not negative, has at most 2 decimals, and is whole yen on a yen receipt: %',
                v_n, v_line
                USING ERRCODE = '22023';
        END IF;
        IF v_line ? 'discounts' AND jsonb_typeof(v_line -> 'discounts') NOT IN ('array', 'null') THEN
            RAISE EXCEPTION 'line %: discounts is an array of {"amount"}: %', v_n, v_line
                USING ERRCODE = '22023';
        END IF;
        -- A call queued by the earlier app gives each discount a name, which
        -- is ignored, and may give its program, which is the purchase's: one
        -- program per purchase (D6).
        FOR v_discount IN
            SELECT e.value FROM jsonb_array_elements(coalesce(nullif(v_line -> 'discounts', 'null'), '[]')) AS e
            WHERE jsonb_typeof(e.value) = 'object' AND e.value ->> 'program_id' IS NOT NULL
        LOOP
            v_discount_program := (v_discount ->> 'program_id')::integer;
            IF record_purchase.discount_program_id IS NOT NULL
                AND v_discount_program <> record_purchase.discount_program_id
            THEN
                RAISE EXCEPTION 'line %: its discount is under program %, the purchase under program %',
                    v_n, v_discount_program, record_purchase.discount_program_id
                    USING ERRCODE = '22023';
            ELSIF v_program IS NULL THEN
                v_program := v_discount_program;
                v_program_line := v_n;
            ELSIF v_discount_program <> v_program THEN
                RAISE EXCEPTION 'line %: its discount is under program %, line %''s under program %: a purchase is made under one',
                    v_n, v_discount_program, v_program_line, v_program
                    USING ERRCODE = '22023';
            END IF;
        END LOOP;

        IF v_line ? '個別資料_id' THEN
            v_copy_id := (v_line ->> '個別資料_id')::integer;
            IF v_copy_id IS NULL THEN
                RAISE EXCEPTION 'line % needs its 個別資料_id: %', v_n, v_line USING ERRCODE = '22023';
            END IF;
            IF v_copy_id = ANY (v_named) THEN
                RAISE EXCEPTION 'line %: copy % is on an earlier line of this purchase', v_n, v_copy_id
                    USING ERRCODE = '22023', DETAIL = format('個別資料_id=%s', v_copy_id);
            END IF;
            v_named := v_named || v_copy_id;
            v_copies[v_n] := v_copy_id;
        ELSIF v_line ? 'isbn' THEN
            v_code := isbn_normalize(v_line ->> 'isbn');
            IF v_code IS NULL THEN
                RAISE EXCEPTION 'line % needs its isbn: %', v_n, v_line USING ERRCODE = '22023';
            END IF;
            IF v_code LIKE '192%' THEN
                RAISE EXCEPTION 'price barcode, not an ISBN: %', v_code
                    USING
                        ERRCODE = '22023',
                        DETAIL = 'price_barcode',
                        HINT = '上段のバーコードをスキャンしてください';
            END IF;
            IF NOT isbn13_is_valid(v_code) OR v_code !~ '^97[89]' THEN
                RAISE EXCEPTION 'line %: not a valid ISBN: %', v_n, v_line ->> 'isbn' USING ERRCODE = '22023';
            END IF;
            v_codes[v_n] := v_code;
            SELECT t.id INTO v_manifestation_id FROM 体現形 AS t WHERE t.isbn = v_code;
            IF FOUND THEN
                v_releases[v_n] := v_manifestation_id;
                v_isbn_releases := v_isbn_releases || v_manifestation_id;
            END IF;
        ELSE
            v_uncatalogued := v_line -> 'uncatalogued';
            IF jsonb_typeof(v_uncatalogued) IS DISTINCT FROM 'object'
                OR v_uncatalogued ->> 'kind' IS NULL
                OR btrim(coalesce(v_uncatalogued ->> 'label', ''), v_space) = ''
            THEN
                RAISE EXCEPTION 'line %: an uncatalogued line needs its kind and label: %', v_n, v_line
                    USING ERRCODE = '22023';
            END IF;
            IF (v_uncatalogued ->> 'code') !~ '^[0-9]+$' THEN
                RAISE EXCEPTION 'line %: a code is digits as printed: %', v_n, v_line
                    USING ERRCODE = '22023';
            END IF;
        END IF;
    END LOOP;

    -- The program the purchase was made under, if any; an unknown one is
    -- 23503 on the FK.
    IF v_program IS NOT NULL THEN
        INSERT INTO purchase_discount_program (購入_id, discount_program_id)
        VALUES (v_purchase_id, v_program);
    END IF;

    -- 6. Lock every copy a line names and every copy of every ISBN line's
    -- 体現形, by id, and read under those locks which 体現形 had an owned copy
    -- before this call changes anything (D6, D12). A concurrent call that
    -- read the same "not owned" and wrote a status is a write skew, which
    -- SERIALIZABLE refuses with 40001.
    PERFORM 1
    FROM 個別資料 AS c
    WHERE c.id = ANY (v_named) OR c.体現形_id = ANY (v_isbn_releases)
    ORDER BY c.id
    FOR UPDATE;

    v_owned := ARRAY(
        SELECT DISTINCT c.体現形_id
        FROM 個別資料 AS c
        WHERE
            is_owned(c.status)
            AND (
                c.体現形_id = ANY (v_isbn_releases)
                OR c.体現形_id IN (SELECT n.体現形_id FROM 個別資料 AS n WHERE n.id = ANY (v_named))
            )
    );
    -- A 体現形 holds a purchased copy once one is owned or this call has made
    -- one; every further line of it that sets a status makes a duplicate.
    v_settled := v_owned;
    -- Named copies are reserved first, so an ISBN line never takes one.
    v_taken := v_named;

    -- 7. Each line in order: its copy and the status it gets, the line, its
    -- side, its prior fact, its work fact and its discounts.
    FOR v_line, v_n IN
        SELECT e.value, e.n::integer
        FROM jsonb_array_elements(record_purchase.lines) WITH ORDINALITY AS e (value, n)
    LOOP
        v_price := (v_line ->> 'price')::numeric;
        v_copy_id := NULL;
        v_add_id := NULL;
        v_status := NULL;
        v_kind := NULL;
        v_uncatalogued := NULL;
        v_manifestation_id := NULL;
        v_sets := false;
        v_new_copy := false;
        v_new_status := NULL;
        v_work := NULL;

        IF v_line ? '個別資料_id' THEN
            -- A named copy: buyable, or on a past receipt owned; never one
            -- that already has a purchase line (one line per copy, D3).
            v_copy_id := v_copies[v_n];
            SELECT c.status, c.体現形_id INTO v_status, v_manifestation_id
            FROM 個別資料 AS c
            WHERE c.id = v_copy_id;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'copy % not found', v_copy_id
                    USING ERRCODE = '23503', DETAIL = format('個別資料_id=%s', v_copy_id);
            END IF;
            IF EXISTS (SELECT 1 FROM purchase_item AS p WHERE p.個別資料_id = v_copy_id) THEN
                RAISE EXCEPTION 'copy % is already on a purchase line', v_copy_id
                    USING ERRCODE = '55000', DETAIL = format('個別資料_id=%s has a purchase line', v_copy_id);
            END IF;
            IF is_buyable(v_status) THEN
                v_sets := true;
            ELSIF NOT (v_past AND is_owned(v_status)) THEN
                RAISE EXCEPTION 'copy % cannot be bought from status %', v_copy_id, v_status
                    USING
                        ERRCODE = '55000',
                        DETAIL = format('個別資料_id=%s status=%s', v_copy_id, v_status);
            END IF;
        ELSIF v_line ? 'isbn' THEN
            v_code := v_codes[v_n];
            v_manifestation_id := v_releases[v_n];
            IF v_manifestation_id IS NULL THEN
                -- No 体現形 has it: queue an add, bought on this line.
                INSERT INTO shop_add (op_id, isbn)
                VALUES (gen_random_uuid(), v_code)
                RETURNING id INTO v_add_id;
                v_kind := 'isbn_not_in_database';
            ELSE
                -- The lowest-numbered copy no line has taken and none has a
                -- purchase line for: on a past receipt an owned copy first;
                -- then a buyable one, but on a past receipt not one in cart,
                -- which waits for the board's next purchase. Else a new copy.
                SELECT c.id, c.status INTO v_copy_id, v_status
                FROM 個別資料 AS c
                WHERE
                    c.体現形_id = v_manifestation_id
                    AND c.id <> ALL (v_taken)
                    AND NOT EXISTS (SELECT 1 FROM purchase_item AS p WHERE p.個別資料_id = c.id)
                    AND (
                        (v_past AND is_owned(c.status))
                        OR (is_buyable(c.status) AND NOT (v_past AND c.status = 'in cart'))
                    )
                ORDER BY (v_past AND is_owned(c.status)) DESC, c.copy_number
                LIMIT 1;
                IF FOUND THEN
                    v_taken := v_taken || v_copy_id;
                    v_sets := is_buyable(v_status);
                ELSE
                    v_copy_id := NULL;
                    v_status := NULL;
                    v_new_copy := true;
                    v_sets := true;
                    v_kind := 'no_copy_to_attach';
                END IF;
            END IF;
        ELSE
            v_uncatalogued := v_line -> 'uncatalogued';
        END IF;

        -- The status a line that sets one gives its copy (D12): duplicate when
        -- its 体現形 had an owned copy before the call or an earlier line of
        -- the call made one purchased, else purchased.
        IF v_sets THEN
            IF v_manifestation_id = ANY (v_settled) THEN
                v_new_status := 'duplicate';
            ELSE
                v_new_status := 'purchased';
                IF v_manifestation_id IS NOT NULL THEN
                    v_settled := v_settled || v_manifestation_id;
                END IF;
            END IF;
        END IF;

        IF v_new_copy THEN
            INSERT INTO 個別資料 (体現形_id, status, purchase_date)
            VALUES (v_manifestation_id, v_new_status, record_purchase.purchased_at)
            RETURNING id INTO v_copy_id;
        END IF;

        INSERT INTO purchase_line (購入_id, currency, line_number, price)
        VALUES (v_purchase_id, v_currency, v_n, v_price)
        RETURNING id INTO v_line_id;

        IF v_uncatalogued IS NOT NULL THEN
            INSERT INTO purchase_line_uncatalogued (purchase_line_id, kind, label, code, quantity)
            VALUES (
                v_line_id,
                (v_uncatalogued ->> 'kind')::uncatalogued_kind,
                btrim(v_uncatalogued ->> 'label', v_space),
                v_uncatalogued ->> 'code',
                coalesce((v_uncatalogued ->> 'quantity')::integer, 1)
            );
        ELSIF v_add_id IS NOT NULL THEN
            INSERT INTO shop_add_purchase (shop_add_id, purchase_line_id) VALUES (v_add_id, v_line_id);
        ELSE
            INSERT INTO purchase_item (purchase_line_id, 個別資料_id) VALUES (v_line_id, v_copy_id);
            IF v_new_copy THEN
                -- Its origin (D22); its purchase line is its purchase_item.
                INSERT INTO item_origin (個別資料_id, source, originated_at)
                VALUES (
                    v_copy_id,
                    CASE WHEN v_past THEN 'reconciliation' ELSE 'checkout' END::origin_source,
                    now()
                );
            ELSIF v_sets THEN
                UPDATE 個別資料 AS c
                SET status = v_new_status, purchase_date = record_purchase.purchased_at
                WHERE c.id = v_copy_id;
            ELSE
                -- An owned copy on a past receipt keeps its status, and its
                -- purchase date when it has one.
                UPDATE 個別資料 AS c
                SET purchase_date = record_purchase.purchased_at
                WHERE c.id = v_copy_id AND c.purchase_date IS NULL;
            END IF;

            -- The work fact, as is_followed reads now (D8); a 同人誌 copy
            -- has no 著作 and gets none.
            SELECT CASE WHEN is_followed(w) THEN 'followed_series' ELSE 'collected_work' END::line_work
            INTO v_work
            FROM 個別資料 AS c
            INNER JOIN 体現形 AS t ON c.体現形_id = t.id
            INNER JOIN 巻 AS k ON t.巻_id = k.id
            INNER JOIN 表現形 AS e ON k.表現形_id = e.id
            INNER JOIN 著作 AS w ON e.著作_id = w.id
            WHERE c.id = v_copy_id;
            IF v_work IS NOT NULL THEN
                INSERT INTO purchase_line_work (purchase_line_id, work) VALUES (v_line_id, v_work);
            END IF;
        END IF;

        IF v_status IS NOT NULL THEN
            INSERT INTO purchase_line_prior_status (purchase_line_id, status) VALUES (v_line_id, v_status);
        ELSIF v_kind IS NOT NULL THEN
            INSERT INTO purchase_line_prior_kind (purchase_line_id, kind) VALUES (v_line_id, v_kind);
        END IF;

        v_d := 0;
        FOR v_discount IN
            SELECT e.value FROM jsonb_array_elements(coalesce(nullif(v_line -> 'discounts', 'null'), '[]')) AS e
        LOOP
            v_d := v_d + 1;
            v_amount := (v_discount ->> 'amount')::numeric;
            IF jsonb_typeof(v_discount) IS DISTINCT FROM 'object'
                OR v_amount IS NULL OR v_amount <= 0 OR v_amount <> round(v_amount, 2)
                OR (v_currency = 'jpy' AND v_amount <> trunc(v_amount))
            THEN
                RAISE EXCEPTION 'line %, discount %: an amount above 0 (whole yen on a yen receipt): %',
                    v_n, v_d, v_discount
                    USING ERRCODE = '22023';
            END IF;
            INSERT INTO purchase_line_discount (purchase_line_id, position, currency, amount)
            VALUES (v_line_id, v_d, v_currency, v_amount);
        END LOOP;
    END LOOP;

    RETURN v_purchase_id;
END;
$$;

COMMENT ON FUNCTION record_purchase(
    uuid, integer, timestamptz, currency, jsonb, numeric, jsonb, boolean, boolean, boolean, text, text, text,
    territory, integer
) IS
'Records one purchase in one transaction, idempotent by op_id (a replay returns the first call''s
購入), in currency (jpy or usd; NULL is 22023), which every amount is in. lines is a JSON array,
numbered from 1, of {"個別資料_id": n}, {"isbn": s} or {"uncatalogued": {"kind", "label", "code"?,
"quantity"? (1)}}, each with "price": n|null and "discounts": [{"amount"}]; any other line key is
22023. discount_program_id is the program the purchase was made under (purchase_discount_program;
unknown is 23503), or none. A call queued by the earlier app gives discounts as {"amount", "name",
"program_id"?}: the name is ignored, and with no discount_program_id the purchase is under the
program its discounts give; two programs, or one other than discount_program_id, is 22023 naming
the line (discount-plan D6). taxes is [{"rate", "tax", "base"?, "base_includes_tax"? (false)}]; a
base writes a purchase_tax_base row. The 購入 is in luggage, or brought home when past_receipt.
Every copy a line names, and every copy of an ISBN line''s 体現形, is locked first (FOR UPDATE, by
id), and under those locks the call reads which 体現形 had an owned copy. A copy line takes a copy
that is pending, research, queued, want, in cart or out of print, or on a past receipt an owned one
(purchased, shelved, boxed, stored, superseded), which keeps its status and its purchase date when
it has one; else 55000 with DETAIL 個別資料_id=N status=S. A copy with a purchase line is 55000
with DETAIL 個別資料_id=N has a purchase line (one line per copy). Named copies are reserved first;
then each ISBN line, in line order, takes the 体現形''s lowest-numbered copy no earlier line took
and none has a line for: on a past receipt an owned copy first, then a buyable one that is not in
cart (a past receipt leaves the board''s cart alone); else it makes a copy (prior kind
no_copy_to_attach), with an item_origin checkout, or reconciliation on a past receipt; else (no
体現形) it queues a shop_add bought on its line (prior kind isbn_not_in_database). A line that
sets a status gives its copy purchased, or duplicate when its 体現形 had an owned copy before the
call or an earlier line of the call made one purchased. Each copy or ISBN line records the status
its copy had (purchase_line_prior_status) or its prior kind; each copy line records its work,
followed_series when is_followed holds for its 著作 now, else collected_work (none for a 同人誌
copy). An uncatalogued line makes no copy. Errors: 22023 (bad ISBN, price barcode 192…, empty
lines, a malformed line, a copy named twice, a negative price or discount, fractional yen, a NULL
time), 23503 (unknown 小売店, copy or program), 23514 (a negative or fractional-yen total or tax),
23505 (same store and time under another op_id: 購入_natural_key). A concurrent replay of one op_id
is 40001 (SERIALIZABLE), which the client retries; the retry returns the first call''s id (#245).
The store is 小売店_id, or, with 小売店_id NULL, a new store: new_store_english_name (required),
new_store_japanese_name, new_store_location (each trimmed of white space, U+3000 included; blank is
none) and new_store_country (jp when NULL). A new store is the 小売店 with that English name and
location (NULL-safe), else one created in this transaction with its country''s zone, so purchases
queued offline at one new store share one row in any order. Exactly one of 小売店_id and
new_store_english_name, else 22023 naming the problem; also 22023 for a blank English name (#246),
or a new store''s other fields with a 小売店_id. Runs as the caller (spec catalog/purchases,
catalog/provenance; ADR-006, ADR-007; receipt-details design D6, D8, D12, D22; discount-plan design
D6)';

--
-- save_discount_program: a program's name, rate and stores, saved in one
-- call from the app (D5)
--

CREATE FUNCTION save_discount_program(program_id integer, name text, rate numeric, store_ids integer[])
RETURNS integer
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_id integer := save_discount_program.program_id;
    v_name text := btrim(save_discount_program.name, E' \t\r\n' || chr(12288));
    v_stores integer[] := ARRAY(
        SELECT DISTINCT s.id FROM unnest(coalesce(save_discount_program.store_ids, '{}')) AS s (id)
        WHERE s.id IS NOT NULL
    );
BEGIN
    IF v_name IS NULL OR v_name = '' THEN
        RAISE EXCEPTION 'a discount program needs a name: the one given is blank' USING ERRCODE = '22023';
    END IF;

    -- The program: created, or renamed only when its name changes, so saving
    -- the same values again writes nothing. A name another program has is
    -- 23505 on discount_program_name_key.
    IF v_id IS NULL THEN
        INSERT INTO discount_program (name) VALUES (v_name) RETURNING id INTO v_id;
    ELSE
        PERFORM 1 FROM discount_program AS p WHERE p.id = v_id FOR UPDATE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'no discount program %', v_id USING ERRCODE = '22023';
        END IF;
        UPDATE discount_program AS p
        SET name = v_name
        WHERE p.id = v_id AND p.name IS DISTINCT FROM v_name;
    END IF;

    -- Its rate, set or removed; out of range is the CHECK's 23514.
    IF save_discount_program.rate IS NULL THEN
        DELETE FROM discount_program_rate AS x WHERE x.discount_program_id = v_id;
    ELSE
        INSERT INTO discount_program_rate AS x (discount_program_id, rate)
        VALUES (v_id, save_discount_program.rate)
        ON CONFLICT ON CONSTRAINT discount_program_rate_pkey DO UPDATE
            SET rate = excluded.rate
            WHERE x.rate IS DISTINCT FROM excluded.rate;
    END IF;

    -- Its stores, replaced: the missing inserted, the rest deleted. An
    -- unknown store is 23503 on the FK.
    DELETE FROM discount_program_store AS s
    WHERE s.discount_program_id = v_id AND s.小売店_id <> ALL (v_stores);
    INSERT INTO discount_program_store (discount_program_id, 小売店_id)
    SELECT v_id, s.id FROM unnest(v_stores) AS s (id)
    ON CONFLICT DO NOTHING;

    RETURN v_id;
END;
$$;

COMMENT ON FUNCTION save_discount_program(integer, text, numeric, integer[]) IS
'Creates a discount program (program_id NULL) or changes program_id, in one transaction, and
returns its id: name trimmed of white space, U+3000 included (blank is 22023; another program''s is
23505); rate a percentage above 0 and up to 100 (else 23514), or NULL for none, which removes it;
store_ids the full set of 小売店 it covers (NULL is none), the missing inserted and the rest deleted
(unknown is 23503). An unknown program_id is 22023. Saving the same values again writes no row.
Fees and notes are not changed here. Runs as the caller, SERIALIZABLE as every writer (ADR-007);
the app retries 40001 (spec catalog/purchases; design D5 of discount-plan)';

--
-- Grants. Default privileges gave authenticated SELECT, INSERT, UPDATE and
-- DELETE on the new tables, and the function to every role: authenticated
-- reads the purchase's program and inserts it (record_purchase runs as the
-- caller), and saves programs through save_discount_program, which runs as
-- the caller too.
--

REVOKE ALL ON purchase_discount_program, discount_program_rate FROM anon, authenticated, discovery_worker;
GRANT SELECT, INSERT ON purchase_discount_program TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON discount_program_rate TO authenticated;
GRANT INSERT, UPDATE ON discount_program TO authenticated;
GRANT INSERT, DELETE ON discount_program_store TO authenticated;

REVOKE EXECUTE ON FUNCTION record_purchase(
    uuid, integer, timestamptz, currency, jsonb, numeric, jsonb, boolean, boolean, boolean, text, text, text,
    territory, integer
)
FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION record_purchase(
    uuid, integer, timestamptz, currency, jsonb, numeric, jsonb, boolean, boolean, boolean, text, text, text,
    territory, integer
)
TO authenticated;

REVOKE EXECUTE ON FUNCTION save_discount_program(integer, text, numeric, integer[])
FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION save_discount_program(integer, text, numeric, integer[]) TO authenticated;
