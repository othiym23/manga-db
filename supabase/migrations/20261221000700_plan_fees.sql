-- plan-fees (#344): a discount program's paid periods and notes are saved by
-- save_discount_program, which gains notes and fee_changes, last (D1). Periods
-- never overlap: an exclusion constraint guards every writer, and the
-- function's own check names the entry first (D2). No table or column is
-- added.

-- In extensions, not public: the harness's "anon has no privilege in public"
-- never sees its functions, and manga.sql (public and ingest) does not dump it
-- (D2). Trusted, so the migration role may create it.

-- Test databases built from template1 (the loader tests' fixture) lack the
-- extensions schema the Supabase image makes. On Supabase this is a no-op
-- that prints a NOTICE that the schema already exists.
CREATE SCHEMA IF NOT EXISTS extensions;

CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA extensions;

ALTER TABLE discount_program_fee
ADD CONSTRAINT discount_program_fee_no_overlap EXCLUDE USING gist (
    discount_program_id WITH =, daterange(period_start, period_end, '[]') WITH &&
);

COMMENT ON CONSTRAINT discount_program_fee_no_overlap ON discount_program_fee IS
'Two periods of one program never share a day, whoever writes them (plan-fees design D2)';

COMMENT ON TABLE discount_program_fee IS
'A fee paid for a discount program, for the period it covers, in its own currency (not a
discriminator). Saved through save_discount_program''s fee_changes; a program''s periods never
overlap (discount_program_fee_no_overlap) (spec catalog/purchases; receipt-details design D4;
plan-fees design D1, D2)
FD: discount_program_id, period_start -> period_end, currency, amount, notes';

COMMENT ON TABLE discount_program IS
'A member card or other program discounts are given under, which a 購入 is made under; the owner
saves its name, rate, stores, notes and fees in the app (save_discount_program) (spec
catalog/purchases; receipt-details design D4; discount-plan design D5; plan-fees design D1)
FD: id -> name, notes
FD: name -> id';

--
-- save_discount_program saves the notes and the paid periods with the program
-- (D1). The body is purchase-transaction-number's (20261221000400), with the
-- notes after the member number and the fee changes after the stores.
--

DROP FUNCTION save_discount_program(integer, text, numeric, integer[], text);

CREATE FUNCTION save_discount_program(
    program_id integer,
    name text,
    rate numeric,
    store_ids integer[],
    member_number text DEFAULT NULL,
    notes text DEFAULT NULL,
    fee_changes jsonb DEFAULT NULL
)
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
    v_member text := clean_printed_number(save_discount_program.member_number);
    v_notes text := nullif(btrim(save_discount_program.notes, E' \t\r\n' || chr(12288)), '');
    v_changes jsonb := save_discount_program.fee_changes;
    v_entry jsonb;
    v_index integer;
    v_hint text;
    v_row discount_program_fee%ROWTYPE;
    v_original date;
    v_start date;
    v_end date;
    v_currency currency;
    v_amount numeric;
    v_fee_notes text;
    v_named date[] := '{}';
    v_delete date[] := '{}';
    v_new jsonb := '[]';
    v_a_start date;
    v_a_end date;
    v_b_start date;
    v_b_end date;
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

    -- Its member number, set or removed (none or blank removes it), written
    -- only when it changes.
    IF v_member IS NULL THEN
        DELETE FROM discount_program_member_number AS x WHERE x.discount_program_id = v_id;
    ELSE
        INSERT INTO discount_program_member_number AS x (discount_program_id, member_number)
        VALUES (v_id, v_member)
        ON CONFLICT ON CONSTRAINT discount_program_member_number_pkey DO UPDATE
            SET member_number = excluded.member_number
            WHERE x.member_number IS DISTINCT FROM excluded.member_number;
    END IF;

    -- Its notes: none passed (the earlier app) leaves them; blank or white
    -- space only removes them. Written only when they change.
    IF save_discount_program.notes IS NOT NULL THEN
        UPDATE discount_program AS p
        SET notes = v_notes
        WHERE p.id = v_id AND p.notes IS DISTINCT FROM v_notes;
    END IF;

    -- Its stores, replaced: the missing inserted, the rest deleted. An
    -- unknown store is 23503 on the FK.
    DELETE FROM discount_program_store AS s
    WHERE s.discount_program_id = v_id AND s.小売店_id <> ALL (v_stores);
    INSERT INTO discount_program_store (discount_program_id, 小売店_id)
    SELECT v_id, s.id FROM unnest(v_stores) AS s (id)
    ON CONFLICT DO NOTHING;

    -- Its paid periods: none passed, or [], changes none (the earlier app).
    IF v_changes IS NULL OR jsonb_typeof(v_changes) = 'null' THEN
        RETURN v_id;
    END IF;
    IF jsonb_typeof(v_changes) <> 'array' THEN
        RAISE EXCEPTION 'fee_changes is a JSON array of changes' USING ERRCODE = '22023';
    END IF;

    -- 1. Every entry checked against the periods as they stand, before
    -- anything is written. A refusal names the entry in HINT. The periods are
    -- not read FOR UPDATE, which needs UPDATE on the table, and the caller
    -- has none. The program's row, locked above, orders two saves of one
    -- program, but under SERIALIZABLE the second keeps its earlier snapshot,
    -- so both may pass this check. What stops the second is SSI (40001, which
    -- the app retries; the retry is refused here with its HINT) or
    -- discount_program_fee_no_overlap (23P01 with no HINT). Either way nothing
    -- overlapping is written.

    FOR v_entry, v_index IN
        SELECT e.value, (e.ordinality - 1)::integer
        FROM jsonb_array_elements(v_changes) WITH ORDINALITY AS e (value, ordinality)
    LOOP
        v_hint := format('fee_changes[%s]', v_index);
        IF jsonb_typeof(v_entry) IS DISTINCT FROM 'object' THEN
            RAISE EXCEPTION 'a fee change is a JSON object' USING ERRCODE = '22023', HINT = v_hint;
        END IF;

        -- The period changed or deleted, named by the start the device read.
        v_original := NULL;
        IF v_entry ? 'original_start' THEN
            BEGIN
                IF jsonb_typeof(v_entry -> 'original_start') IS DISTINCT FROM 'string'
                    OR (v_entry ->> 'original_start') !~ '^\d{4}-\d{2}-\d{2}$'
                THEN
                    RAISE EXCEPTION USING ERRCODE = '22007';
                END IF;
                v_original := (v_entry ->> 'original_start')::date;
            EXCEPTION
                WHEN invalid_datetime_format OR datetime_field_overflow THEN
                    RAISE EXCEPTION 'original_start is a date, YYYY-MM-DD' USING ERRCODE = '22023', HINT = v_hint;
            END;
            IF v_original = ANY (v_named) THEN
                RAISE EXCEPTION 'the period starting % is named twice', v_original
                    USING ERRCODE = '22023', HINT = v_hint;
            END IF;
            v_named := v_named || v_original;
            SELECT f.* INTO v_row
            FROM discount_program_fee AS f
            WHERE f.discount_program_id = v_id AND f.period_start = v_original;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'discount program % has no period starting %', v_id, v_original
                    USING ERRCODE = '22023', HINT = v_hint;
            END IF;
        END IF;

        IF v_entry ? 'delete' THEN
            IF v_entry -> 'delete' IS DISTINCT FROM 'true'::jsonb OR v_original IS NULL THEN
                RAISE EXCEPTION 'a delete is {"original_start": "YYYY-MM-DD", "delete": true}'
                    USING ERRCODE = '22023', HINT = v_hint;
            END IF;
            v_delete := v_delete || v_original;
            CONTINUE;
        END IF;

        -- An add, or a change's new values.
        BEGIN
            IF jsonb_typeof(v_entry -> 'period_start') IS DISTINCT FROM 'string'
                OR jsonb_typeof(v_entry -> 'period_end') IS DISTINCT FROM 'string'
                OR jsonb_typeof(v_entry -> 'currency') IS DISTINCT FROM 'string'
                OR (v_entry ->> 'period_start') !~ '^\d{4}-\d{2}-\d{2}$'
                OR (v_entry ->> 'period_end') !~ '^\d{4}-\d{2}-\d{2}$'
                OR jsonb_typeof(v_entry -> 'notes') NOT IN ('string', 'null')
                OR jsonb_typeof(v_entry -> 'amount') NOT IN ('number', 'null')
            THEN
                RAISE EXCEPTION USING ERRCODE = '22007';
            END IF;
            v_start := (v_entry ->> 'period_start')::date;
            v_end := (v_entry ->> 'period_end')::date;
            v_currency := (v_entry ->> 'currency')::currency;
        EXCEPTION
            WHEN invalid_datetime_format OR datetime_field_overflow OR invalid_text_representation THEN
                RAISE EXCEPTION 'a period is {"period_start", "period_end": "YYYY-MM-DD", "currency": "jpy" or "usd", "amount": a number, "notes"?}'
                    USING ERRCODE = '22023', HINT = v_hint;
        END;
        v_amount := (v_entry ->> 'amount')::numeric;
        v_fee_notes := nullif(btrim(v_entry ->> 'notes', E' \t\r\n' || chr(12288)), '');

        IF v_end < v_start THEN
            RAISE EXCEPTION 'the period ends % before it starts %', v_end, v_start
                USING ERRCODE = '23514', HINT = v_hint;
        END IF;
        IF v_amount IS NULL THEN
            RAISE EXCEPTION 'a period needs an amount' USING ERRCODE = '23514', HINT = v_hint;
        END IF;
        IF v_currency = 'jpy' AND v_amount <> trunc(v_amount) THEN
            RAISE EXCEPTION 'a fee in yen is whole yen: % is not', v_amount USING ERRCODE = '23514', HINT = v_hint;
        END IF;
        -- To the cent, as the column stores it: checked and compared as stored.
        v_amount := round(v_amount, 2);
        IF v_amount <= 0 THEN
            RAISE EXCEPTION 'a period needs an amount above 0' USING ERRCODE = '23514', HINT = v_hint;
        END IF;

        IF v_original IS NOT NULL THEN
            -- A change to the values the row has is skipped: nothing written.
            IF (v_row.period_start, v_row.period_end, v_row.currency, v_row.amount, v_row.notes)
                IS NOT DISTINCT FROM (v_start, v_end, v_currency, v_amount, v_fee_notes)
            THEN
                CONTINUE;
            END IF;
            v_delete := v_delete || v_original;
        END IF;
        v_new := v_new || jsonb_build_object(
            'i', v_index, 'period_start', v_start, 'period_end', v_end, 'currency', v_currency,
            'amount', v_amount, 'notes', v_fee_notes
        );
    END LOOP;

    -- 2. The final set has no two periods sharing a day: the first such pair,
    -- by the later one's start, named with the entry that brought it (or the
    -- earlier one, when only that one is new).
    WITH new_period AS (
        SELECT x.i, x.period_start, x.period_end
        FROM jsonb_to_recordset(v_new) AS x (i integer, period_start date, period_end date)
    ),

    final_period AS (
        SELECT
            NULL::integer AS i,
            f.period_start,
            f.period_end
        FROM discount_program_fee AS f
        WHERE f.discount_program_id = v_id AND f.period_start <> ALL (v_delete)
        UNION ALL
        SELECT
            n.i,
            n.period_start,
            n.period_end
        FROM new_period AS n
    )

    SELECT
        a.period_start,
        a.period_end,
        b.period_start,
        b.period_end,
        coalesce(b.i, a.i)
    INTO v_a_start, v_a_end, v_b_start, v_b_end, v_index
    FROM final_period AS a
    INNER JOIN final_period AS b
        ON
            (a.period_start, coalesce(a.i, -1)) < (b.period_start, coalesce(b.i, -1))
            AND a.period_start <= b.period_end
            AND b.period_start <= a.period_end
    WHERE a.i IS NOT NULL OR b.i IS NOT NULL
    ORDER BY b.period_start, a.period_start
    LIMIT 1;

    IF FOUND THEN
        RAISE EXCEPTION 'the period % to % overlaps the period % to %', v_b_start, v_b_end, v_a_start, v_a_end
            USING ERRCODE = '23P01', HINT = format('fee_changes[%s]', v_index);
    END IF;

    -- 3. Applied: the changed and deleted rows deleted first, so the set is
    -- valid at every step and a start can move; then the adds and the
    -- changes' new values inserted.
    DELETE FROM discount_program_fee AS f
    WHERE f.discount_program_id = v_id AND f.period_start = ANY (v_delete);
    INSERT INTO discount_program_fee (discount_program_id, period_start, period_end, currency, amount, notes)
    SELECT v_id, x.period_start, x.period_end, x.currency, x.amount, x.notes
    FROM jsonb_to_recordset(v_new) AS x (
        period_start date, period_end date, currency currency, amount numeric, notes text
    );

    RETURN v_id;
END;
$$;

COMMENT ON FUNCTION save_discount_program(integer, text, numeric, integer[], text, text, jsonb) IS
'Creates a discount program (program_id NULL) or changes program_id, in one transaction, and
returns its id: name trimmed of white space, U+3000 included (blank is 22023; another program''s is
23505); rate a percentage above 0 and up to 100 (else 23514), or NULL for none, which removes it;
store_ids the full set of 小売店 it covers (NULL is none), the missing inserted and the rest deleted
(unknown is 23503); member_number the owner''s member number, cleaned by clean_printed_number, or
NULL or blank for none, which removes it (discount_program_member_number). notes: NULL leaves the
program''s notes unchanged (unlike member_number, so the earlier app keeps them); text is trimmed
of white space, U+3000 included, and blank removes them. fee_changes: NULL or [] changes no paid
period; else a JSON array of adds {period_start, period_end, currency, amount, notes?}, changes (the
same plus original_start, the start the device read) and deletes {original_start, delete: true},
dates YYYY-MM-DD, amount a JSON number, rounded to the cent. Every entry is checked before any write, a refusal naming it
in HINT as fee_changes[N] (0-based): an original_start the program lacks or named twice, or a
malformed entry, 22023; an end before the start, an amount missing, not above 0, or a fraction of a
yen, 23514; a final set with two periods sharing a day, 23P01. Changed and deleted rows are deleted,
then adds and changes inserted; a change to the values a row has is skipped. An unknown program_id
is 22023. Saving the same values again writes no row. Runs as the caller, SERIALIZABLE as every
writer (ADR-007); the app retries 40001 (spec catalog/purchases; discount-plan design D5;
purchase-transaction-number design D6; plan-fees design D1)';

-- PostgreSQL grants EXECUTE on a new function to PUBLIC, and Supabase's default
-- privileges to the API roles: only the owner's role may run it.
REVOKE EXECUTE ON FUNCTION save_discount_program(integer, text, numeric, integer[], text, text, jsonb)
FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION save_discount_program(integer, text, numeric, integer[], text, text, jsonb)
TO authenticated;

-- The function runs as the caller: a change is a delete and an insert, never
-- an update (D1).
GRANT INSERT, DELETE ON discount_program_fee TO authenticated;
