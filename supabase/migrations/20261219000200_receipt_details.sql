-- receipt-details: receipts in yen or dollars, their lines, discounts and tax
-- as printed, what was known before each line, store names and time zones
-- (change receipt-details, design D1 to D12; spec catalog/purchases; task 2).
-- 購入 takes one receipt currency and amounts in it; every receipt line is a
-- purchase_line, which is a copy (purchase_item), a bought add
-- (shop_add_purchase), or something not catalogued; 小売店's title becomes an
-- English and a Japanese name, and each store gets a time zone. Existing rows
-- are carried over (D1); the old columns and record_purchase's old signature
-- go last.

-- item_provenance reads purchase_item.購入_id, which this file drops; it is
-- made again at the end over the new shape (pre-flight C1).
DROP VIEW item_provenance;

--
-- Guards: refuse, naming the rows, what the new shape has no home for
--

-- fees_jpy has no new home (owner, 2026-12-18; D5): refuse rather than drop a
-- value without a word.
DO $$
DECLARE
    v_rows text;
BEGIN
    SELECT string_agg(format('購入 %s (fees_jpy %s)', p.id, p.fees_jpy), ', ' ORDER BY p.id)
    INTO v_rows
    FROM 購入 AS p
    WHERE p.fees_jpy IS NOT NULL;
    IF v_rows IS NOT NULL THEN
        RAISE EXCEPTION 'fees_jpy has no place in the new 購入 (design D5); clear it first: %', v_rows
            USING ERRCODE = '55000';
    END IF;
END;
$$;

-- A 購入 becomes one currency (below: usd when only total_usd is set, else
-- jpy), and its amounts and lines are carried in that currency only: refuse
-- an amount in the other one, rather than drop it or relabel it (D1).
DO $$
DECLARE
    v_rows text;
BEGIN
    WITH p AS (
        SELECT
            b.id,
            b.tax_jpy,
            b.shipping_jpy,
            b.total_usd IS NOT NULL AND b.total_jpy IS NULL AS usd
        FROM 購入 AS b
    ),

    stray AS (
        SELECT
            p.id,
            0 AS part,
            0 AS tie,
            format('購入 %s (usd, tax_jpy %s)', p.id, p.tax_jpy) AS label
        FROM p WHERE p.usd AND p.tax_jpy IS NOT NULL
        UNION ALL
        SELECT
            p.id,
            1,
            0,
            format('購入 %s (usd, shipping_jpy %s)', p.id, p.shipping_jpy)
        FROM p WHERE p.usd AND p.shipping_jpy IS NOT NULL
        UNION ALL
        SELECT
            p.id,
            2,
            i.個別資料_id,
            format('purchase_item 購入 %s 個別資料 %s (usd, price_jpy %s)', p.id, i.個別資料_id, i.price_jpy)
        FROM p INNER JOIN purchase_item AS i ON p.id = i.購入_id
        WHERE p.usd AND i.price_jpy IS NOT NULL
        UNION ALL
        SELECT
            p.id,
            3,
            i.個別資料_id,
            format('purchase_item 購入 %s 個別資料 %s (jpy, price_usd %s)', p.id, i.個別資料_id, i.price_usd)
        FROM p INNER JOIN purchase_item AS i ON p.id = i.購入_id
        WHERE NOT p.usd AND i.price_usd IS NOT NULL
        UNION ALL
        SELECT
            p.id,
            4,
            a.shop_add_id,
            format('shop_add_purchase 購入 %s shop_add %s (usd, price_jpy %s)', p.id, a.shop_add_id, a.price_jpy)
        FROM p INNER JOIN shop_add_purchase AS a ON p.id = a.購入_id
        WHERE p.usd AND a.price_jpy IS NOT NULL
        UNION ALL
        -- A bought add the old apply_add processed is one line, priced from
        -- the add (below): its copy's own price must say the same.
        SELECT
            p.id,
            5,
            i.個別資料_id,
            format(
                'purchase_item 購入 %s 個別資料 %s (bought by shop_add %s at %s, priced %s)',
                p.id, i.個別資料_id, a.shop_add_id, a.price_jpy,
                CASE WHEN p.usd THEN i.price_usd ELSE i.price_jpy END
            )
        FROM p
        INNER JOIN purchase_item AS i ON p.id = i.購入_id
        INNER JOIN shop_add_added AS d ON i.個別資料_id = d.個別資料_id
        INNER JOIN shop_add_purchase AS a ON d.shop_add_id = a.shop_add_id AND p.id = a.購入_id
        WHERE
            p.usd AND i.price_usd IS NOT NULL
            OR NOT p.usd AND i.price_jpy IS DISTINCT FROM a.price_jpy
    )

    SELECT string_agg(s.label, ', ' ORDER BY s.id, s.part, s.tie)
    INTO v_rows
    FROM stray AS s;
    IF v_rows IS NOT NULL THEN
        RAISE EXCEPTION 'amounts in a currency their 購入 is not in (design D1); move or clear them first: %', v_rows
            USING ERRCODE = '55000';
    END IF;
END;
$$;

CREATE FUNCTION default_time_zone(country territory)
RETURNS text
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT CASE country
        WHEN 'jp' THEN 'Asia/Tokyo'
        WHEN 'us' THEN 'America/Los_Angeles'
        WHEN 'kr' THEN 'Asia/Seoul'
        WHEN 'tw' THEN 'Asia/Taipei'
        WHEN 'cn' THEN 'Asia/Shanghai'
        WHEN 'uk' THEN 'Europe/London'
        WHEN 'de' THEN 'Europe/Berlin'
        WHEN 'fr' THEN 'Europe/Paris'
        WHEN 'es' THEN 'Europe/Madrid'
    END
$$;

COMMENT ON FUNCTION default_time_zone(territory) IS
'A country''s default time zone, by IANA name: jp Asia/Tokyo, us America/Los_Angeles (the owner''s
home), and each other country''s single or capital zone; NULL for ca and mx, which span several, so
a store there names its own (spec catalog/purchases; design D10)';

REVOKE EXECUTE ON FUNCTION default_time_zone(territory) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION default_time_zone(territory) TO authenticated, discovery_worker, service_role;

-- Every store gets its country's zone below; a country with none stops the
-- migration, naming each store. The zone column is created by this migration,
-- so the owner can't set it beforehand: they change the store's country to one
-- with a default zone, or ask for the zone to be added in a follow-up
-- (pre-flight C11).
DO $$
DECLARE
    v_rows text;
BEGIN
    SELECT string_agg(format('小売店 %s %s (%s)', s.id, s.title, s.country), ', ' ORDER BY s.id)
    INTO v_rows
    FROM 小売店 AS s
    WHERE default_time_zone(s.country) IS NULL;
    IF v_rows IS NOT NULL THEN
        RAISE EXCEPTION 'no default time zone for these stores'' countries (design D10); change each store''s country to one with a default zone (ca and mx have none: ask for the zone to be added), then apply again: %', v_rows
            USING ERRCODE = '55000';
    END IF;
END;
$$;

--
-- Types
--

CREATE TYPE currency AS ENUM ('jpy', 'usd');

COMMENT ON TYPE currency IS
'A currency an amount is in: jpy (whole yen) or usd (spec catalog/purchases; design D2)';

CREATE TYPE uncatalogued_kind AS ENUM ('magazine', 'doujinshi', 'goods', 'bag', 'unknown');

COMMENT ON TYPE uncatalogued_kind IS
'What an uncatalogued receipt line is: a magazine (by its 491 code), a 同人誌 or goods (by the
store''s code), a bag, or a line printed with a category only (spec catalog/purchases; design D3)';

CREATE TYPE prior_kind AS ENUM ('no_copy_to_attach', 'isbn_not_in_database');

COMMENT ON TYPE prior_kind IS
'What an ISBN line found at the call when it took no existing copy: a 体現形 with no copy it could
take (so a new copy), or no 体現形 with the ISBN (so an add) (spec catalog/purchases; design D6)';

CREATE TYPE line_work AS ENUM ('followed_series', 'collected_work', 'new_work');

COMMENT ON TYPE line_work IS
'A purchase line''s work in the collection when the fact was recorded: a 著作 discovery follows, an
existing 著作 it does not, or a 著作 the add processor created (spec catalog/purchases; design D7,
D8)';

--
-- 購入: one receipt currency, and the amounts in it (D2, D5)
--

ALTER TABLE 購入
ADD COLUMN currency currency,
ADD COLUMN total numeric(10, 2),
ADD COLUMN shipping numeric(10, 2),
ADD COLUMN duties numeric(10, 2),
ADD COLUMN settled_amount numeric(10, 2),
ADD COLUMN settled_currency currency,
ADD COLUMN prices_exclude_tax boolean NOT NULL DEFAULT false,
ADD COLUMN tax_free boolean NOT NULL DEFAULT false;

-- Carry-over (D1): usd where only total_usd is set, else jpy (the board wrote
-- yen only); a 購入 with both totals is jpy, settled in usd.
UPDATE 購入
SET
    currency = CASE WHEN total_usd IS NOT NULL AND total_jpy IS NULL THEN 'usd' ELSE 'jpy' END::currency,
    total = coalesce(total_jpy, total_usd),
    shipping = shipping_jpy,
    settled_amount = CASE WHEN total_jpy IS NOT NULL THEN total_usd END,
    settled_currency = CASE WHEN total_jpy IS NOT NULL AND total_usd IS NOT NULL THEN 'usd' END::currency;

ALTER TABLE 購入
ALTER COLUMN currency SET NOT NULL,
ADD CONSTRAINT 購入_id_currency_key UNIQUE (id, currency),
ADD CONSTRAINT 購入_total_check CHECK (total >= 0 AND (currency <> 'jpy' OR total = trunc(total))),
ADD CONSTRAINT 購入_shipping_check CHECK (shipping >= 0 AND (currency <> 'jpy' OR shipping = trunc(shipping))),
ADD CONSTRAINT 購入_duties_check CHECK (duties >= 0 AND (currency <> 'jpy' OR duties = trunc(duties))),
ADD CONSTRAINT 購入_settled_check CHECK (num_nonnulls(settled_amount, settled_currency) IN (0, 2)),
ADD CONSTRAINT 購入_settled_amount_check CHECK (
    settled_amount >= 0 AND (settled_currency <> 'jpy' OR settled_amount = trunc(settled_amount))
);

COMMENT ON COLUMN 購入.currency IS
'The receipt''s currency: every amount it prints (total, tax, shipping, duties, line prices and
discounts) is in it. Lines and tax rows carry it as a composite-FK discriminator (ADR-006 §7), so it
cannot change while they exist (spec catalog/purchases; design D2)';
COMMENT ON COLUMN 購入.total IS
'The total the receipt prints, in its currency; NULL when not entered (design D2)';
COMMENT ON COLUMN 購入.shipping IS
'Shipping and handling, in the receipt''s currency; NULL when none or not entered (design D5)';
COMMENT ON COLUMN 購入.duties IS
'Customs duties charged to import the purchase, in the receipt''s currency; one amount per
purchase, as a carrier''s bill gives it (design D5)';
COMMENT ON COLUMN 購入.settled_amount IS
'The amount as settled (on a card statement, or as paid), in settled_currency; set with it or not
at all (design D2)';
COMMENT ON COLUMN 購入.settled_currency IS
'The settled amount''s own currency, a fact of its own and not a discriminator (ADR-006 §7;
design D2)';
COMMENT ON COLUMN 購入.prices_exclude_tax IS
'The receipt''s line prices exclude tax, which is added to them (紀伊國屋書店 新宿本店, US stores)
(design D5)';
COMMENT ON COLUMN 購入.tax_free IS
'免税: the tax is printed, not charged (design D5)';
COMMENT ON CONSTRAINT 購入_settled_check ON 購入 IS
'The settled amount and its currency are set together or not at all (spec catalog/purchases)';

--
-- Lines (D3)
--

CREATE TABLE purchase_line (
    id serial PRIMARY KEY,
    購入_id integer NOT NULL,
    currency currency NOT NULL,
    line_number integer NOT NULL,
    price numeric(10, 2),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT purchase_line_購入_id_currency_fkey FOREIGN KEY (購入_id, currency)
    REFERENCES 購入 (id, currency) ON DELETE RESTRICT,
    CONSTRAINT purchase_line_natural_key UNIQUE (購入_id, line_number),
    CONSTRAINT purchase_line_id_currency_key UNIQUE (id, currency),
    CONSTRAINT purchase_line_line_number_check CHECK (line_number > 0),
    CONSTRAINT purchase_line_price_check CHECK (price >= 0 AND (currency <> 'jpy' OR price = trunc(price)))
);

-- The composite FKs' own indexes (every FK is indexed; 010).
CREATE INDEX purchase_line_購入_id_currency_idx ON purchase_line (購入_id, currency);

COMMENT ON TABLE purchase_line IS
'One line of a receipt, at its price as printed in the 購入''s currency (NULL when not entered). A
line is a copy (purchase_item), a bought add (shop_add_purchase), both once the add is processed, or
not catalogued (purchase_line_uncatalogued); check_purchase_line holds that at commit (spec
catalog/purchases; design D3)
FD: id -> 購入_id, currency, line_number, price
FD: 購入_id, line_number -> id
FD: 購入_id -> currency';
COMMENT ON COLUMN purchase_line.currency IS
'The 購入''s currency, carried by the composite FK so a CHECK can require whole yen (ADR-006 §7)';
COMMENT ON CONSTRAINT purchase_line_natural_key ON purchase_line IS
'Natural key: the line''s place on the receipt, as record_purchase receives the lines (ADR-006 §2)';

-- purchase_item and shop_add_purchase become lines' sides; their old columns
-- go once the rows are carried over (below).
ALTER TABLE purchase_item
ADD COLUMN purchase_line_id integer REFERENCES purchase_line (id) ON DELETE RESTRICT;
ALTER TABLE shop_add_purchase
ADD COLUMN purchase_line_id integer REFERENCES purchase_line (id) ON DELETE RESTRICT;

CREATE TABLE purchase_line_uncatalogued (
    purchase_line_id integer PRIMARY KEY REFERENCES purchase_line (id) ON DELETE RESTRICT,
    kind uncatalogued_kind NOT NULL,
    label text NOT NULL,
    code text,
    quantity integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT purchase_line_uncatalogued_label_check CHECK (btrim(label, E' \t\r\n' || chr(12288)) <> ''),
    CONSTRAINT purchase_line_uncatalogued_code_check CHECK (code ~ '^[0-9]+$'),
    CONSTRAINT purchase_line_uncatalogued_quantity_check CHECK (quantity >= 1)
);

COMMENT ON TABLE purchase_line_uncatalogued IS
'A receipt line the catalogue does not hold: its kind, its label and code as printed, and how many;
the line''s price is the amount printed for all of them. It creates and changes no copy (spec
catalog/purchases; design D3)
FD: purchase_line_id -> kind, label, code, quantity';

--
-- Discounts and programs (D4)
--

CREATE TABLE purchase_line_discount (
    id serial PRIMARY KEY,
    purchase_line_id integer NOT NULL,
    position smallint NOT NULL,
    currency currency NOT NULL,
    amount numeric(10, 2) NOT NULL,
    name text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT purchase_line_discount_purchase_line_id_currency_fkey FOREIGN KEY (purchase_line_id, currency)
    REFERENCES purchase_line (id, currency) ON DELETE RESTRICT,
    CONSTRAINT purchase_line_discount_natural_key UNIQUE (purchase_line_id, position),
    CONSTRAINT purchase_line_discount_position_check CHECK (position > 0),
    CONSTRAINT purchase_line_discount_amount_check CHECK (amount > 0 AND (currency <> 'jpy' OR amount = trunc(amount))),
    CONSTRAINT purchase_line_discount_name_check CHECK (btrim(name, E' \t\r\n' || chr(12288)) <> '')
);

CREATE INDEX purchase_line_discount_purchase_line_id_currency_idx
ON purchase_line_discount (purchase_line_id, currency);

COMMENT ON TABLE purchase_line_discount IS
'A discount printed against a receipt line, in the line''s currency, with its name as printed (such
as PROM DISC. 10%). A line with a discount has a price, and its discounts do not exceed it
(check_purchase_line) (spec catalog/purchases; design D4)
FD: id -> purchase_line_id, position, currency, amount, name
FD: purchase_line_id, position -> id
FD: purchase_line_id -> currency';
COMMENT ON COLUMN purchase_line_discount.currency IS
'The line''s currency, carried by the composite FK so a CHECK can require whole yen (ADR-006 §7)';

CREATE TABLE discount_program (
    id serial PRIMARY KEY,
    name text NOT NULL,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT discount_program_name_key UNIQUE (name),
    CONSTRAINT discount_program_name_check CHECK (btrim(name, E' \t\r\n' || chr(12288)) <> '')
);

COMMENT ON TABLE discount_program IS
'A member card or other program discounts are given under; the owner records it in Studio (spec
catalog/purchases; design D4)
FD: id -> name, notes
FD: name -> id';

CREATE TABLE discount_program_store (
    discount_program_id integer NOT NULL REFERENCES discount_program (id) ON DELETE RESTRICT,
    小売店_id integer NOT NULL REFERENCES 小売店 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (discount_program_id, 小売店_id)
);

CREATE INDEX discount_program_store_小売店_id_idx ON discount_program_store (小売店_id);

COMMENT ON TABLE discount_program_store IS
'A store a discount program covers: a chain''s card covers several (design D4)';

CREATE TABLE discount_program_fee (
    discount_program_id integer NOT NULL REFERENCES discount_program (id) ON DELETE RESTRICT,
    period_start date NOT NULL,
    period_end date NOT NULL,
    currency currency NOT NULL,
    amount numeric(10, 2) NOT NULL,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (discount_program_id, period_start),
    CONSTRAINT discount_program_fee_period_check CHECK (period_end >= period_start),
    CONSTRAINT discount_program_fee_amount_check CHECK (amount > 0 AND (currency <> 'jpy' OR amount = trunc(amount)))
);

COMMENT ON TABLE discount_program_fee IS
'A fee paid for a discount program, for the period it covers, in its own currency (not a
discriminator) (spec catalog/purchases; design D4)
FD: discount_program_id, period_start -> period_end, currency, amount, notes';

CREATE TABLE purchase_line_discount_program (
    purchase_line_discount_id integer PRIMARY KEY REFERENCES purchase_line_discount (id) ON DELETE RESTRICT,
    discount_program_id integer NOT NULL REFERENCES discount_program (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX purchase_line_discount_program_discount_program_id_idx
ON purchase_line_discount_program (discount_program_id);

COMMENT ON TABLE purchase_line_discount_program IS
'The program a discount was given under; a discount outside any program has no row (ADR-006 §3;
design D4)
FD: purchase_line_discount_id -> discount_program_id';

--
-- Tax as the receipt prints it (D5)
--

CREATE TABLE purchase_tax (
    購入_id integer NOT NULL,
    rate numeric(6, 3) NOT NULL,
    currency currency NOT NULL,
    tax numeric(10, 2) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (購入_id, rate),
    CONSTRAINT purchase_tax_購入_id_currency_fkey FOREIGN KEY (購入_id, currency)
    REFERENCES 購入 (id, currency) ON DELETE RESTRICT,
    CONSTRAINT purchase_tax_購入_id_currency_rate_key UNIQUE (購入_id, currency, rate),
    CONSTRAINT purchase_tax_rate_check CHECK (rate >= 0 AND rate < 100),
    CONSTRAINT purchase_tax_tax_check CHECK (tax >= 0 AND (currency <> 'jpy' OR tax = trunc(tax)))
);

COMMENT ON TABLE purchase_tax IS
'The tax a receipt prints at one rate (10, 8, 8.625), in the 購入''s currency (spec
catalog/purchases; design D5)
FD: 購入_id, rate -> currency, tax
FD: 購入_id -> currency';
COMMENT ON COLUMN purchase_tax.currency IS
'The 購入''s currency, carried by the composite FK so a CHECK can require whole yen (ADR-006 §7)';
COMMENT ON CONSTRAINT purchase_tax_tax_check ON purchase_tax IS
'The tax is never negative, and whole yen on a yen receipt (spec catalog/purchases: Negative tax
rejected)';

CREATE TABLE purchase_tax_base (
    購入_id integer NOT NULL,
    rate numeric(6, 3) NOT NULL,
    currency currency NOT NULL,
    base numeric(10, 2) NOT NULL,
    base_includes_tax boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (購入_id, rate),
    CONSTRAINT purchase_tax_base_purchase_tax_fkey FOREIGN KEY (購入_id, currency, rate)
    REFERENCES purchase_tax (購入_id, currency, rate) ON DELETE RESTRICT,
    CONSTRAINT purchase_tax_base_base_check CHECK (base >= 0 AND (currency <> 'jpy' OR base = trunc(base)))
);

CREATE INDEX purchase_tax_base_購入_id_currency_rate_idx ON purchase_tax_base (購入_id, currency, rate);

COMMENT ON TABLE purchase_tax_base IS
'The base a receipt prints for a tax rate, and whether it includes the tax; a side table, since
the board enters a tax with no base (ADR-006 §3; design D5)
FD: 購入_id, rate -> currency, base, base_includes_tax
FD: 購入_id -> currency';
COMMENT ON COLUMN purchase_tax_base.currency IS
'The tax row''s currency, the 購入''s, carried by the composite FK (ADR-006 §7)';

--
-- What was known before the purchase (D6), and the line's work (D8)
--

CREATE TABLE purchase_line_prior_status (
    purchase_line_id integer PRIMARY KEY REFERENCES purchase_line (id) ON DELETE RESTRICT,
    status item_status NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE purchase_line_prior_status IS
'The status of the copy a line took, just before the call that recorded it; no row when not
captured (a line from before this change, or loaded from Airtable). Never changed afterwards (spec
catalog/purchases; design D6)
FD: purchase_line_id -> status';

CREATE TABLE purchase_line_prior_kind (
    purchase_line_id integer PRIMARY KEY REFERENCES purchase_line (id) ON DELETE RESTRICT,
    kind prior_kind NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE purchase_line_prior_kind IS
'What an ISBN line that took no existing copy found at the call: no copy to attach (a new copy), or
the ISBN in no 体現形 (an add). No row when not captured; never changed afterwards, also when the
add is processed (spec catalog/purchases; design D6)
FD: purchase_line_id -> kind';

CREATE TABLE purchase_line_work (
    purchase_line_id integer PRIMARY KEY REFERENCES purchase_line (id) ON DELETE RESTRICT,
    work line_work NOT NULL,  -- noqa: RF04
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE purchase_line_work IS
'A catalogued line''s work in the collection, a snapshot taken once when the line was recorded or
its add processed (連載状況 keeps no history); created_at is when it was evaluated. new_work only
on a bought add''s line (spec catalog/purchases; design D7, D8)
FD: purchase_line_id -> work';
COMMENT ON COLUMN purchase_line_work.created_at IS
'When the fact was evaluated: for a receipt entered late or reconciled, that day, not the
purchase''s (design D8)';

CREATE TRIGGER set_purchase_line_modified_at BEFORE UPDATE ON purchase_line
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_purchase_line_uncatalogued_modified_at BEFORE UPDATE ON purchase_line_uncatalogued
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_purchase_line_discount_modified_at BEFORE UPDATE ON purchase_line_discount
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_discount_program_modified_at BEFORE UPDATE ON discount_program
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_discount_program_store_modified_at BEFORE UPDATE ON discount_program_store
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_discount_program_fee_modified_at BEFORE UPDATE ON discount_program_fee
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_purchase_line_discount_program_modified_at BEFORE UPDATE ON purchase_line_discount_program
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_purchase_tax_modified_at BEFORE UPDATE ON purchase_tax
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_purchase_tax_base_modified_at BEFORE UPDATE ON purchase_tax_base
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_purchase_line_prior_status_modified_at BEFORE UPDATE ON purchase_line_prior_status
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_purchase_line_prior_kind_modified_at BEFORE UPDATE ON purchase_line_prior_kind
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_purchase_line_work_modified_at BEFORE UPDATE ON purchase_line_work
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- check_purchase_line: each line's shape and facts, at commit (D3, D4, D6, D8)
--

CREATE FUNCTION check_purchase_line()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_lines integer[];
    v_line integer;
    v_purchase integer;
    v_number integer;
    v_price numeric;
    v_item boolean;
    v_add boolean;
    v_uncatalogued boolean;
    v_status boolean;
    v_kind boolean;
    v_work line_work;
    v_discounts integer;
    v_discounted numeric;
    v_name text;
BEGIN
    -- The line the row belongs to, and on an update that moved a side row,
    -- the line it left.
    IF TG_TABLE_NAME = 'purchase_line' THEN
        v_lines := ARRAY[NEW.id];
    ELSIF TG_OP = 'DELETE' THEN
        v_lines := ARRAY[OLD.purchase_line_id];
    ELSIF TG_OP = 'UPDATE' THEN
        v_lines := ARRAY[NEW.purchase_line_id, OLD.purchase_line_id];
    ELSE
        v_lines := ARRAY[NEW.purchase_line_id];
    END IF;

    FOREACH v_line IN ARRAY v_lines LOOP
        -- A line deleted later in the transaction needs nothing.
        SELECT l.購入_id, l.line_number, l.price INTO v_purchase, v_number, v_price
        FROM purchase_line AS l
        WHERE l.id = v_line;
        CONTINUE WHEN NOT FOUND;
        v_name := format('purchase_line %s (購入 %s, line %s)', v_line, v_purchase, v_number);

        v_item := EXISTS (SELECT 1 FROM purchase_item AS i WHERE i.purchase_line_id = v_line);
        v_add := EXISTS (SELECT 1 FROM shop_add_purchase AS a WHERE a.purchase_line_id = v_line);
        v_uncatalogued := EXISTS (
            SELECT 1 FROM purchase_line_uncatalogued AS u
            WHERE u.purchase_line_id = v_line
        );
        v_status := EXISTS (
            SELECT 1 FROM purchase_line_prior_status AS s
            WHERE s.purchase_line_id = v_line
        );
        v_kind := EXISTS (SELECT 1 FROM purchase_line_prior_kind AS k WHERE k.purchase_line_id = v_line);
        SELECT w.work INTO v_work FROM purchase_line_work AS w WHERE w.purchase_line_id = v_line;

        -- D3: a copy or an add (or both), or not catalogued; never neither,
        -- and never uncatalogued and another.
        IF v_uncatalogued AND (v_item OR v_add) THEN
            RAISE EXCEPTION '%: an uncatalogued line is not also a copy or an add', v_name
                USING ERRCODE = '23514';
        ELSIF NOT (v_uncatalogued OR v_item OR v_add) THEN
            RAISE EXCEPTION '%: a line is a copy, a bought add or uncatalogued, and this is none', v_name
                USING ERRCODE = '23514';
        END IF;

        -- D6: at most one prior fact, and none on an uncatalogued line.
        IF v_status AND v_kind THEN
            RAISE EXCEPTION '%: a line has a prior status or a prior kind, not both', v_name
                USING ERRCODE = '23514';
        ELSIF v_uncatalogued AND (v_status OR v_kind) THEN
            RAISE EXCEPTION '%: an uncatalogued line has no prior fact', v_name
                USING ERRCODE = '23514';
        END IF;

        -- D8: a work fact only on a catalogued line, new_work only on a
        -- bought add's.
        IF v_work IS NOT NULL AND v_uncatalogued THEN
            RAISE EXCEPTION '%: an uncatalogued line has no work fact', v_name
                USING ERRCODE = '23514';
        ELSIF v_work = 'new_work' AND NOT v_add THEN
            RAISE EXCEPTION '%: new_work is only for a bought add''s line', v_name
                USING ERRCODE = '23514';
        END IF;

        -- D4: a line with a discount has a price, and its discounts do not
        -- exceed it.
        SELECT count(*), sum(d.amount) INTO v_discounts, v_discounted
        FROM purchase_line_discount AS d
        WHERE d.purchase_line_id = v_line;
        IF v_discounts > 0 AND v_price IS NULL THEN
            RAISE EXCEPTION '%: a line with a discount needs a price', v_name
                USING ERRCODE = '23514';
        ELSIF v_discounted > v_price THEN
            RAISE EXCEPTION '%: its discounts (%) exceed its price (%)', v_name, v_discounted, v_price
                USING ERRCODE = '23514';
        END IF;
    END LOOP;
    RETURN NULL;
END;
$$;

ALTER FUNCTION check_purchase_line() OWNER TO postgres;

COMMENT ON FUNCTION check_purchase_line() IS
'Deferred check, at commit, of each purchase line a trigger names: it is a copy (purchase_item), a
bought add (shop_add_purchase) or both, or uncatalogued, never neither and never uncatalogued and
another; it has at most one prior fact (status or kind), none when uncatalogued; a work fact only
when catalogued, and new_work only on a bought add''s line; a line with a discount has a price, and
its discounts do not exceed it. Fails with 23514 naming the line, its 購入 and line number. A line
deleted before commit is skipped. SECURITY DEFINER, so the writer''s grants do not matter (spec
catalog/purchases; design D3, D4, D6, D8)';

REVOKE EXECUTE ON FUNCTION check_purchase_line()
FROM public, anon, authenticated, discovery_worker, service_role;

CREATE CONSTRAINT TRIGGER purchase_line_check AFTER INSERT OR UPDATE ON purchase_line
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_purchase_line();
CREATE CONSTRAINT TRIGGER purchase_line_check AFTER INSERT OR UPDATE OR DELETE ON purchase_item
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_purchase_line();
CREATE CONSTRAINT TRIGGER purchase_line_check AFTER INSERT OR UPDATE OR DELETE ON shop_add_purchase
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_purchase_line();
CREATE CONSTRAINT TRIGGER purchase_line_check AFTER INSERT OR UPDATE OR DELETE ON purchase_line_uncatalogued
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_purchase_line();
CREATE CONSTRAINT TRIGGER purchase_line_check AFTER INSERT OR UPDATE OR DELETE ON purchase_line_prior_status
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_purchase_line();
CREATE CONSTRAINT TRIGGER purchase_line_check AFTER INSERT OR UPDATE OR DELETE ON purchase_line_prior_kind
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_purchase_line();
CREATE CONSTRAINT TRIGGER purchase_line_check AFTER INSERT OR UPDATE OR DELETE ON purchase_line_work
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_purchase_line();
CREATE CONSTRAINT TRIGGER purchase_line_check AFTER INSERT OR UPDATE OR DELETE ON purchase_line_discount
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_purchase_line();

--
-- is_followed: discovery's followed-series test, in SQL (D8)
--

CREATE FUNCTION is_followed(著作)
RETURNS boolean
LANGUAGE sql
STABLE
AS $$
    SELECT $1.連載状況 NOT IN ('完結', '打ち切り')
        AND EXISTS (
            SELECT 1
            FROM 表現形 AS e
            INNER JOIN 巻 AS k ON e.id = k.表現形_id
            INNER JOIN 体現形 AS t ON k.id = t.巻_id
            WHERE e.著作_id = $1.id AND e.language = 'ja'
        )
$$;

COMMENT ON FUNCTION is_followed(著作) IS
'Whether discovery follows the 著作: it has a ja 表現形 with a 体現形, and its 連載状況 is neither
完結 nor 打ち切り. The rule of _LATEST in scripts/discover/series.py, which is not changed to call
it (spec catalog/purchases; design D8)';

REVOKE EXECUTE ON FUNCTION is_followed(著作) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION is_followed(著作) TO authenticated, discovery_worker, service_role;

--
-- Carry-over of the old lines (D1). Each purchase_item row becomes a line,
-- numbered per 購入 by created_at, then 個別資料_id; each shop_add_purchase
-- row likewise, after them. A bought add the old apply_add processed has both
-- rows for one copy, in one 購入: they become one line, the add's. Lines get
-- no prior status (not captured), but a bought add's gets
-- isbn_not_in_database; a copy line that is not a bought add's gets its work
-- fact as is_followed reads now. One statement, so the deferred check sees
-- every side of a line whether this file runs in one transaction
-- (migrate.py) or statement by statement (db:test).
--

WITH bought AS (
    SELECT DISTINCT ON (i.購入_id, i.個別資料_id)
        i.購入_id,
        i.個別資料_id,
        a.shop_add_id
    FROM purchase_item AS i
    INNER JOIN shop_add_added AS d ON i.個別資料_id = d.個別資料_id
    INNER JOIN shop_add_purchase AS a ON d.shop_add_id = a.shop_add_id AND i.購入_id = a.購入_id
    ORDER BY i.購入_id, i.個別資料_id, a.shop_add_id
),

src AS (
    SELECT
        i.購入_id,
        0 AS part,
        i.created_at,
        i.個別資料_id AS tie,
        i.個別資料_id,
        NULL::integer AS shop_add_id,
        i.price_jpy,
        i.price_usd
    FROM purchase_item AS i
    WHERE
        NOT EXISTS (
            SELECT 1 FROM bought AS b
            WHERE b.購入_id = i.購入_id AND b.個別資料_id = i.個別資料_id
        )
    UNION ALL
    SELECT
        a.購入_id,
        1 AS part,
        a.created_at,
        a.shop_add_id AS tie,
        b.個別資料_id,
        a.shop_add_id,
        a.price_jpy,
        NULL::numeric AS price_usd
    FROM shop_add_purchase AS a
    LEFT JOIN bought AS b ON a.shop_add_id = b.shop_add_id
),

numbered AS (
    SELECT
        s.*,
        p.currency,
        row_number() OVER (PARTITION BY s.購入_id ORDER BY s.part, s.created_at, s.tie)::integer AS line_number
    FROM src AS s
    INNER JOIN 購入 AS p ON s.購入_id = p.id
),

new_line AS (
    INSERT INTO purchase_line (購入_id, currency, line_number, price)
    SELECT
        n.購入_id,
        n.currency,
        n.line_number,
        CASE WHEN n.currency = 'usd' THEN n.price_usd ELSE n.price_jpy END
    FROM numbered AS n
    RETURNING id, 購入_id, line_number
),

matched AS (
    SELECT
        l.id,
        n.*
    FROM new_line AS l
    INNER JOIN numbered AS n ON l.購入_id = n.購入_id AND l.line_number = n.line_number
),

item_link AS (
    UPDATE purchase_item AS i
    SET purchase_line_id = m.id
    FROM matched AS m
    WHERE i.購入_id = m.購入_id AND i.個別資料_id = m.個別資料_id
    RETURNING i.purchase_line_id
),

add_link AS (
    UPDATE shop_add_purchase AS a
    SET purchase_line_id = m.id
    FROM matched AS m
    WHERE a.shop_add_id = m.shop_add_id
    RETURNING a.purchase_line_id
),

prior_row AS (
    INSERT INTO purchase_line_prior_kind (purchase_line_id, kind)
    SELECT
        m.id,
        'isbn_not_in_database'::prior_kind
    FROM matched AS m
    WHERE m.part = 1
    RETURNING purchase_line_id
)

INSERT INTO purchase_line_work (purchase_line_id, work)
SELECT
    m.id,
    CASE WHEN is_followed(w) THEN 'followed_series' ELSE 'collected_work' END::line_work
FROM matched AS m
INNER JOIN 個別資料 AS c ON m.個別資料_id = c.id
INNER JOIN 体現形 AS t ON c.体現形_id = t.id
INNER JOIN 巻 AS k ON t.巻_id = k.id
INNER JOIN 表現形 AS e ON k.表現形_id = e.id
INNER JOIN 著作 AS w ON e.著作_id = w.id
WHERE m.part = 0;

-- Fire the check on the carried-over lines now, so the old columns can be
-- dropped below (a table with pending trigger events cannot be altered).
DO $$
BEGIN
    SET CONSTRAINTS purchase_line_check IMMEDIATE;
    SET CONSTRAINTS purchase_line_check DEFERRED;
END;
$$;

INSERT INTO purchase_tax (購入_id, rate, currency, tax)
SELECT
    p.id,
    10,
    p.currency,
    p.tax_jpy
FROM 購入 AS p
WHERE p.tax_jpy IS NOT NULL;

ALTER TABLE purchase_item
ALTER COLUMN purchase_line_id SET NOT NULL,
DROP CONSTRAINT purchase_item_pkey,
ADD PRIMARY KEY (purchase_line_id),
ADD CONSTRAINT purchase_item_個別資料_id_key UNIQUE (個別資料_id);

DROP INDEX purchase_item_個別資料_id_idx;

COMMENT ON TABLE purchase_item IS
'A purchase line that is a 個別資料. One line per copy, ever: a copy is one physical object, bought
once (spec catalog/purchases; design D3)
FD: purchase_line_id -> 個別資料_id
FD: 個別資料_id -> purchase_line_id';

ALTER TABLE shop_add_purchase
ALTER COLUMN purchase_line_id SET NOT NULL,
ADD CONSTRAINT shop_add_purchase_purchase_line_id_key UNIQUE (purchase_line_id);

COMMENT ON TABLE shop_add_purchase IS
'The purchase line an add was bought on: an ISBN line of record_purchase that no 体現形 has queues
an add and links it here. apply_add later links the copy to the same line, so its price, discounts
and prior fact stay where they are (spec catalog/purchases: Unknown ISBN; design D3)
FD: shop_add_id -> purchase_line_id
FD: purchase_line_id -> shop_add_id';

--
-- Stores: an English and a Japanese name (D9), and a time zone (D10)
--

-- The split of a combined name, here only (the schema keeps no copy): a name
-- ending in a bracketed part with kana or kanji is "English (Japanese)"; a
-- name with neither is English alone; any other name is both, for the owner
-- to correct.
CREATE FUNCTION pg_temp.split_store_name(title text, OUT english_name text, OUT japanese_name text)
LANGUAGE plpgsql
IMMUTABLE
AS $$
DECLARE
    v_title text := btrim(title, E' \t\r\n' || chr(12288));
    v_parts text[];
    v_japanese constant text := '[ぁ-ゟ゠-ヿ㐀-䶿一-鿿々〆ｦ-ﾟ]';
BEGIN
    v_parts := regexp_match(v_title, '^(.*\S)\s*[(（](.+)[)）]$');
    IF v_parts IS NOT NULL AND v_parts[2] ~ v_japanese THEN
        english_name := v_parts[1];
        japanese_name := btrim(v_parts[2], E' \t\r\n' || chr(12288));
    ELSIF v_title !~ v_japanese THEN
        english_name := v_title;
    ELSE
        english_name := v_title;
        japanese_name := v_title;
    END IF;
END;
$$;

-- A ledger record of the stores loader with its title split the same way.
CREATE FUNCTION pg_temp.split_store_record(record jsonb)
RETURNS jsonb
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT CASE
        WHEN record ? 'title'
            THEN (record - 'title') || (
                SELECT jsonb_build_object('english_name', s.english_name, 'japanese_name', s.japanese_name)
                FROM pg_temp.split_store_name(record ->> 'title') AS s
            )
        ELSE record
    END
$$;

ALTER TABLE 小売店
ADD COLUMN english_name text,
ADD COLUMN japanese_name text,
ADD COLUMN time_zone text;

UPDATE 小売店 AS s
SET
    english_name = n.english_name,
    japanese_name = n.japanese_name,
    time_zone = default_time_zone(s.country)
FROM 小売店 AS t
CROSS JOIN LATERAL pg_temp.split_store_name(t.title) AS n
WHERE s.id = t.id;

UPDATE ingest.load_target
SET
    from_source = pg_temp.split_store_record(from_source),
    written = pg_temp.split_store_record(written)
WHERE target_table = '小売店';

DROP FUNCTION pg_temp.split_store_record(jsonb);
DROP FUNCTION pg_temp.split_store_name(text);

ALTER TABLE 小売店
DROP CONSTRAINT 小売店_natural_key,
DROP COLUMN title,
ALTER COLUMN english_name SET NOT NULL,
ALTER COLUMN time_zone SET NOT NULL,
ADD CONSTRAINT 小売店_natural_key UNIQUE NULLS NOT DISTINCT (english_name, store_location),
ADD CONSTRAINT 小売店_english_name_check CHECK (btrim(english_name, E' \t\r\n' || chr(12288)) <> ''),
ADD CONSTRAINT 小売店_japanese_name_check CHECK (btrim(japanese_name, E' \t\r\n' || chr(12288)) <> '');

COMMENT ON CONSTRAINT 小売店_natural_key ON 小売店 IS
'Natural key: one chain has many branches, so the English name with the branch location; a store
with no location recorded at most once (ADR-006 §2; design D9)';
COMMENT ON COLUMN 小売店.english_name IS
'The store''s English name, required: it is the key and the purchase label''s (spec
catalog/purchases; design D9)';
COMMENT ON COLUMN 小売店.japanese_name IS
'The store''s Japanese name, when it has one (design D9)';
COMMENT ON COLUMN 小売店.time_zone IS
'The IANA time zone of the store''s clock, which its receipts and order records print; filled from
the country by fill_store_time_zone when not given, and not changed when the country is (spec
catalog/purchases; design D10)';

CREATE FUNCTION fill_store_time_zone()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = public, pg_temp
AS $$
BEGIN
    IF TG_OP = 'INSERT' AND NEW.time_zone IS NULL THEN
        NEW.time_zone := default_time_zone(NEW.country);
        IF NEW.time_zone IS NULL THEN
            RAISE EXCEPTION '小売店 %: no time zone given, and its country % has no default; name one',
                concat_ws(' at ', NEW.english_name, NEW.store_location), NEW.country
                USING ERRCODE = '23502', COLUMN = 'time_zone';
        END IF;
    END IF;
    IF NEW.time_zone IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM pg_timezone_names AS z WHERE z.name = NEW.time_zone)
    THEN
        RAISE EXCEPTION '小売店 %: % is not a time zone name',
            concat_ws(' at ', NEW.english_name, NEW.store_location), NEW.time_zone
            USING ERRCODE = '22023';
    END IF;
    RETURN NEW;
END;
$$;

COMMENT ON FUNCTION fill_store_time_zone() IS
'On insert, a store with no time zone takes its country''s default (default_time_zone), and one whose
country has none is refused with 23502 naming the store; any zone written must be in
pg_timezone_names, else 22023. A trigger, since the zone list is a catalogue view (spec
catalog/purchases; design D10)';

REVOKE EXECUTE ON FUNCTION fill_store_time_zone()
FROM public, anon, authenticated, discovery_worker, service_role;

CREATE TRIGGER 小売店_time_zone_fill BEFORE INSERT OR UPDATE OF time_zone ON 小売店
FOR EACH ROW EXECUTE FUNCTION fill_store_time_zone();

--
-- effective_rate: settled units per receipt unit (D2). Redefined here, since
-- the totals it read are dropped below.
--

CREATE OR REPLACE FUNCTION effective_rate(購入)
RETURNS numeric
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT CASE
        WHEN $1.settled_currency <> $1.currency AND $1.settled_amount > 0 AND $1.total > 0
            THEN ($1.settled_amount / $1.total)::numeric(12, 4)
    END
$$;

COMMENT ON FUNCTION effective_rate(購入) IS
'Settled units per receipt unit, settled_amount / total, to 4 places, when the settled currency
differs from the receipt''s and both amounts are positive; NULL otherwise. Computed, not stored
(ADR-006 §6; spec catalog/purchases; design D2)';

--
-- shop_add_state reads the 購入 through the add's line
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
        WHEN k.shop_add_id IS NOT NULL THEN 'kept'
        ELSE 'queued'
    END AS state,
    k.reason,
    k.detail,
    d.個別資料_id,
    l.購入_id
FROM shop_add AS a
LEFT JOIN shop_add_added AS d ON a.id = d.shop_add_id
LEFT JOIN shop_add_kept AS k ON a.id = k.shop_add_id
LEFT JOIN shop_add_purchase AS p ON a.id = p.shop_add_id
LEFT JOIN purchase_line AS l ON p.purchase_line_id = l.id;

--
-- record_purchase's new signature (D12)
--

-- record_purchase writes the operation id before its 購入 (so a concurrent
-- replay meets the key it read, #245); the FK waits for the 購入 there only,
-- by SET CONSTRAINTS, and stays immediate for every other writer.
ALTER TABLE purchase_op
ALTER CONSTRAINT purchase_op_購入_id_fkey DEFERRABLE INITIALLY IMMEDIATE;

DROP FUNCTION record_purchase(uuid, integer, timestamptz, jsonb, numeric, numeric, text, text);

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
    new_store_country territory DEFAULT NULL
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
    v_discount_id integer;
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
            RAISE EXCEPTION 'line %: discounts is an array of {"amount", "name", "program_id"}: %', v_n, v_line
                USING ERRCODE = '22023';
        END IF;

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
                OR btrim(coalesce(v_discount ->> 'name', ''), v_space) = ''
            THEN
                RAISE EXCEPTION 'line %, discount %: an amount above 0 (whole yen on a yen receipt) and a name: %',
                    v_n, v_d, v_discount
                    USING ERRCODE = '22023';
            END IF;
            INSERT INTO purchase_line_discount (purchase_line_id, position, currency, amount, name)
            VALUES (v_line_id, v_d, v_currency, v_amount, btrim(v_discount ->> 'name', v_space))
            RETURNING id INTO v_discount_id;
            IF v_discount ->> 'program_id' IS NOT NULL THEN
                INSERT INTO purchase_line_discount_program (purchase_line_discount_id, discount_program_id)
                VALUES (v_discount_id, (v_discount ->> 'program_id')::integer);
            END IF;
        END LOOP;
    END LOOP;

    RETURN v_purchase_id;
END;
$$;

COMMENT ON FUNCTION record_purchase(
    uuid, integer, timestamptz, currency, jsonb, numeric, jsonb, boolean, boolean, boolean, text, text, text,
    territory
) IS
'Records one purchase in one transaction, idempotent by op_id (a replay returns the first call''s
購入), in currency (jpy or usd; NULL is 22023), which every amount is in. lines is a JSON array,
numbered from 1, of {"個別資料_id": n}, {"isbn": s} or {"uncatalogued": {"kind", "label", "code"?,
"quantity"? (1)}}, each with "price": n|null and "discounts": [{"amount", "name", "program_id"?}];
any other key is 22023. taxes is [{"rate", "tax", "base"?, "base_includes_tax"? (false)}]; a base
writes a purchase_tax_base row. The 購入 is in luggage, or brought home when past_receipt. Every
copy a line names, and every copy of an ISBN line''s 体現形, is locked first (FOR UPDATE, by id),
and under those locks the call reads which 体現形 had an owned copy. A copy line takes a copy that
is pending, research, queued, want, in cart or out of print, or on a past receipt an owned one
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
catalog/provenance; ADR-006, ADR-007; design D6, D8, D12, D22)';

REVOKE EXECUTE ON FUNCTION record_purchase(
    uuid, integer, timestamptz, currency, jsonb, numeric, jsonb, boolean, boolean, boolean, text, text, text,
    territory
)
FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION record_purchase(
    uuid, integer, timestamptz, currency, jsonb, numeric, jsonb, boolean, boolean, boolean, text, text, text,
    territory
)
TO authenticated;

--
-- apply_add: a bought add's copy goes on the add's own line (D3), as a
-- duplicate when its volume is owned (D12), with its work fact (D8); every
-- row an add makes gets its origin (D22)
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
BEGIN
    -- 1. Lock the add. A settled add is left alone, so a repeat is a no-op;
    -- a not_found add is being retried, so its kept row goes.
    SELECT a.isbn INTO v_isbn FROM shop_add AS a WHERE a.id = apply_add.shop_add_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'shop_add % not found', apply_add.shop_add_id USING ERRCODE = 'P0002';
    END IF;
    IF EXISTS (SELECT 1 FROM shop_add_added AS d WHERE d.shop_add_id = apply_add.shop_add_id) THEN
        RETURN NULL;
    END IF;
    SELECT k.reason INTO v_kept FROM shop_add_kept AS k WHERE k.shop_add_id = apply_add.shop_add_id;
    IF FOUND THEN
        IF v_kept <> 'not_found' THEN
            RETURN NULL;
        END IF;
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

    -- 4. The copy: want, or on the add's own line when the add was bought
    -- (its price, discounts and prior fact stay on that line). A bought add's
    -- copy is a duplicate when an earlier line of its purchase is a copy of
    -- this 体現形 or an add of this ISBN, or when the 体現形 has an owned copy
    -- (the one it takes is buyable, so not owned); else purchased (D12).
    IF v_line_id IS NULL THEN
        INSERT INTO 個別資料 (体現形_id, status)
        VALUES (v_manifestation_id, 'want')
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
NULL when the add is kept or already settled (a repeat is a no-op; a not_found add is retried).
When a 体現形 has the ISBN: a bought add (shop_add_purchase) takes its lowest-numbered buyable copy
(is_buyable) that is not in cart and has no purchase line, or a new copy, linked to the add''s own
purchase line (purchase_item), whose price, discounts and prior fact stay as they are; any other
add gets a want copy only if no copy has a want-list status, out of print or an owned status, else
it is kept as already_tracked. Otherwise volume describes the new rows: {"著作_id"?, "title",
"読み"|null, "著作_ap", "表現形_ap", "巻次", "版表示"? (通常版), "出版社_id", "出版者"|null,
"release_date" (YYYY-MM-DD)|null, "シリーズ_id"|null}. Without 著作_id (absent or null) it makes
the 著作 and its original ja 表現形; it makes the 単行本 edition_run and 巻 unless they exist, the
冊子 体現形, and its 体現形_シリーズ or, with no シリーズ, a 体現形_シリーズ_未確認 row. The copy is
want, or for a bought add purchased, or duplicate when an earlier line of its purchase is a copy of
the 体現形 or an add of the ISBN, or the 体現形 has an owned copy. A bought add''s line gets its
work fact: new_work when the 著作 is made here, else followed_series when is_followed holds for
the 著作 (read before a new 体現形 is inserted), else collected_work. Each 体現形 and copy made here
gets origin shop_add with its side row naming the add; one only matched keeps its own. Records
seen_identifier (ndl_search). Errors: P0002 (no such add), 22023 (no ISBN on the add; no 体現形
has the ISBN and volume is NULL; 著作_id has no ja 表現形); a malformed volume fails as its write
does (22P02, 22007/22008, 23502, 23503, 23505, 23514). SECURITY DEFINER, for discovery_worker only
(spec catalog/volume-drafts, catalog/purchases, catalog/provenance; design D6 of shopping-pwa, D3,
D8, D12, D22 of receipt-details)';

--
-- The old columns, last (D1)
--

ALTER TABLE purchase_item
DROP COLUMN 購入_id,
DROP COLUMN price_jpy,
DROP COLUMN price_usd;

ALTER TABLE shop_add_purchase
DROP COLUMN 購入_id,
DROP COLUMN price_jpy;

ALTER TABLE 購入
DROP COLUMN total_jpy,
DROP COLUMN total_usd,
DROP COLUMN tax_jpy,
DROP COLUMN shipping_jpy,
DROP COLUMN fees_jpy;

--
-- item_provenance, over the new purchase_item (Task 1's view, with the line)
--

CREATE VIEW item_provenance WITH (security_invoker = true) AS
SELECT
    c.id AS 個別資料_id,
    io.source AS item_source,
    io.originated_at AS item_originated_at,
    io.created_by AS item_created_by,
    l.購入_id,
    p.purchase_line_id,
    ios.shop_add_id AS item_shop_add_id,
    c.体現形_id,
    ro.source AS release_source,
    ro.originated_at AS release_originated_at,
    coalesce(h.ndl_run_id, s.ndl_run_id) AS ndl_run_id,
    coalesce(h.record_identifier, s.record_identifier) AS record_identifier,
    CASE
        WHEN h.体現形_id IS NOT NULL THEN 'harvest'
        WHEN s.体現形_id IS NOT NULL THEN 'search'
    END AS lane,
    s.discovery_source_id,
    ros.shop_add_id AS release_shop_add_id,
    array(
        SELECT a.source_table || ':' || a.airtable_record
        FROM item_origin_airtable AS a
        WHERE a.個別資料_id = c.id
        UNION ALL
        SELECT a.source_table || ':' || a.airtable_record
        FROM release_origin_airtable AS a
        WHERE a.体現形_id = c.体現形_id
    ) AS airtable_records
FROM 個別資料 AS c
LEFT JOIN item_origin AS io ON c.id = io.個別資料_id
LEFT JOIN purchase_item AS p
    ON c.id = p.個別資料_id AND io.source IN ('checkout', 'reconciliation')
LEFT JOIN purchase_line AS l ON p.purchase_line_id = l.id
LEFT JOIN item_origin_shop_add AS ios ON c.id = ios.個別資料_id
LEFT JOIN release_origin AS ro ON c.体現形_id = ro.体現形_id
LEFT JOIN release_origin_harvest AS h ON c.体現形_id = h.体現形_id
LEFT JOIN release_origin_search AS s ON c.体現形_id = s.体現形_id
LEFT JOIN release_origin_shop_add AS ros ON c.体現形_id = ros.体現形_id;

COMMENT ON VIEW item_provenance IS
'Each 個別資料 with its origin and its 体現形''s, and the source records they name: the purchase
line and 購入 of a checkout or reconciliation copy, the add, the discovery run, NDL record and lane
(harvest or search, with the discovery_source searched), and the Airtable records of both levels
as source_table:record. NULL sources: a row created before origins that the backfill could not
attribute. Runs with the caller''s rights (spec catalog/provenance; design D22)';

--
-- Grants. Default privileges gave authenticated SELECT, INSERT, UPDATE and
-- DELETE on the new tables: it keeps SELECT and INSERT on the tables
-- record_purchase writes (it runs as the caller), and SELECT on the programs
-- and their stores, which the board reads; the owner edits the rest in
-- Studio. The worker reads lines, through shop_add_state; apply_add, which
-- writes them, is SECURITY DEFINER.
--

REVOKE ALL ON
purchase_line, purchase_line_uncatalogued, purchase_line_discount, discount_program,
discount_program_store, discount_program_fee, purchase_line_discount_program, purchase_tax,
purchase_tax_base, purchase_line_prior_status, purchase_line_prior_kind, purchase_line_work,
item_provenance
FROM anon, authenticated, discovery_worker;

GRANT SELECT, INSERT ON
purchase_line, purchase_line_uncatalogued, purchase_line_discount, purchase_line_discount_program,
purchase_tax, purchase_tax_base, purchase_line_prior_status, purchase_line_prior_kind, purchase_line_work
TO authenticated;
GRANT SELECT ON discount_program, discount_program_store, item_provenance TO authenticated;
GRANT SELECT ON purchase_line TO discovery_worker;
