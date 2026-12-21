-- candidate_decisions: the owner's decisions on discovery candidates, made
-- idempotent by the client's op id, and the record of the discovery worker's
-- releases that lets the owner's decision override one (change unified-app,
-- design D10 and D18; spec client/triage-page, "A candidate can be kept or
-- dismissed"; ADR-006, ADR-007).

--
-- candidate_decision
--

CREATE TABLE candidate_decision (
    op_id uuid PRIMARY KEY,
    copy_id integer NOT NULL,
    decision text NOT NULL CHECK (decision IN ('want', 'queued', 'research', 'dismiss')),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE candidate_decision IS
'The client operation id of each decide_candidate call that applied, with its copy and decision,
so a replayed call returns replayed: true and writes nothing. The natural key is op_id, the
client''s id, as in purchase_op; copy_id is not unique, because a copy reset to pending by hand can
be decided again. copy_id has no foreign key: a dismissal deletes the 個別資料, and this record must
outlive it, so a RESTRICT key would make every dismissal fail. It is named copy_id, not
個別資料_id, so it does not read as a reference. Append-only: authenticated may SELECT and INSERT;
no API role may UPDATE or DELETE (unified-app D10)
FD: op_id -> copy_id, decision';

CREATE TRIGGER set_candidate_decision_modified_at BEFORE UPDATE ON candidate_decision
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

REVOKE ALL ON candidate_decision FROM anon, authenticated, service_role, discovery_worker;
GRANT SELECT, INSERT ON candidate_decision TO authenticated;

--
-- copy_release
--

CREATE TABLE copy_release (
    個別資料_id integer PRIMARY KEY REFERENCES 個別資料 (id) ON DELETE RESTRICT,
    status item_status NOT NULL CHECK (status IN ('want', 'queued')),
    released_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE copy_release IS
'The latest release of a copy by release_pending_copies: the status it set and when. One row per
copy, because only the latest release matters; a copy released again updates its row. A release
is current while nothing else has touched the copy since: status = the copy''s status and
released_at = the copy''s modified_at (the release''s UPDATE sets modified_at to the same
transaction timestamp, and any later UPDATE of the copy moves it). decide_candidate overrides a
current release, and deletes the copy''s row whenever it applies a decision, so a release counts
for one decision only (unified-app D18)
FD: 個別資料_id -> status, released_at';

CREATE TRIGGER set_copy_release_modified_at BEFORE UPDATE ON copy_release
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

-- Written only by release_pending_copies (SECURITY DEFINER, owned by
-- postgres); the owner deletes rows through decide_candidate (INVOKER).
REVOKE ALL ON copy_release FROM anon, authenticated, service_role, discovery_worker;
GRANT SELECT, DELETE ON copy_release TO authenticated;

--
-- decide_candidate
--

CREATE FUNCTION decide_candidate(op_id uuid, copy_id integer, decision text)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_prior_copy_id integer;
    v_prior_decision text;
    v_status item_status;
    v_manifestation_id integer;
    v_already boolean;
BEGIN
    -- 1. Replay: the op already applied returns, writing nothing; an op id
    -- reused for another decision is a client bug.
    SELECT d.copy_id, d.decision
    INTO v_prior_copy_id, v_prior_decision
    FROM candidate_decision AS d
    WHERE d.op_id = decide_candidate.op_id;

    IF FOUND THEN
        IF v_prior_copy_id = decide_candidate.copy_id AND v_prior_decision = decide_candidate.decision THEN
            RETURN jsonb_build_object('decision', decide_candidate.decision, 'replayed', true);
        END IF;
        RAISE EXCEPTION 'op % was used for another decision', decide_candidate.op_id
            USING ERRCODE = '22023';
    END IF;

    -- 2. Unknown decision.
    IF decide_candidate.decision IS NULL
        OR decide_candidate.decision NOT IN ('want', 'queued', 'research', 'dismiss')
    THEN
        RAISE EXCEPTION 'unknown decision %', decide_candidate.decision
            USING ERRCODE = '22023';
    END IF;

    -- 3. Lock the copy. A missing one was dismissed elsewhere: this device's
    -- own dismissal would have been a replay in step 1.
    SELECT c.status, c.体現形_id
    INTO v_status, v_manifestation_id
    FROM 個別資料 AS c
    WHERE c.id = decide_candidate.copy_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'copy % not found', decide_candidate.copy_id
            USING ERRCODE = 'P0002', HINT = 'handled_elsewhere';
    END IF;

    -- 4. Not a candidate: a loaded copy, or one with no 体現形 (a 同人誌).
    IF v_manifestation_id IS NULL OR is_loaded_manifestation(v_manifestation_id) THEN
        RAISE EXCEPTION 'copy % is not a discovery candidate', decide_candidate.copy_id
            USING ERRCODE = '55000';
    END IF;

    -- 5. Already at the decision (the worker or another device chose the
    -- same): the owner's intent holds, so it is recorded without an UPDATE.
    v_already := decide_candidate.decision <> 'dismiss' AND v_status::text = decide_candidate.decision;

    IF NOT v_already AND v_status <> 'pending' THEN
        -- 6. Released by the worker, and untouched since (D18): the owner's
        -- decision overrides the release.
        IF EXISTS (
            SELECT 1
            FROM copy_release AS r
            WHERE
                r.個別資料_id = decide_candidate.copy_id
                AND r.status = v_status
                AND r.released_at = (
                    SELECT c.modified_at FROM 個別資料 AS c WHERE c.id = decide_candidate.copy_id
                )
        ) THEN
            IF decide_candidate.decision = 'dismiss' THEN
                UPDATE 個別資料 AS c
                SET status = 'pending'
                WHERE c.id = decide_candidate.copy_id;
            END IF;
        ELSE
            -- 7. Moved on, by another device or by hand.
            RAISE EXCEPTION 'copy % is no longer pending', decide_candidate.copy_id
                USING ERRCODE = '55000', HINT = 'handled_elsewhere', DETAIL = v_status::text;
        END IF;
    END IF;

    -- 8. Apply. Every applied decision first deletes the copy's release row:
    -- an overridden release can't be overridden twice; a release the
    -- decision matched (step 5) stops being current, so another device's
    -- later decision is handled elsewhere (D18); and a stale row (a copy
    -- released, then reset to pending by hand) would make the copy's DELETE
    -- hit its foreign key, which dismiss_discovered reports as has_records.
    DELETE FROM copy_release AS r WHERE r.個別資料_id = decide_candidate.copy_id;

    IF decide_candidate.decision = 'dismiss' THEN
        PERFORM dismiss_discovered(decide_candidate.copy_id);
    ELSIF NOT v_already THEN
        UPDATE 個別資料 AS c
        SET status = decide_candidate.decision::item_status
        WHERE c.id = decide_candidate.copy_id;
    END IF;

    -- 9. Record.
    INSERT INTO candidate_decision (op_id, copy_id, decision)
    VALUES (decide_candidate.op_id, decide_candidate.copy_id, decide_candidate.decision);

    RETURN jsonb_build_object('decision', decide_candidate.decision, 'replayed', false);
END;
$$;

COMMENT ON FUNCTION decide_candidate(uuid, integer, text) IS
'Applies the owner''s decision on a discovery candidate (want, queued, research or dismiss),
once per client op id, and returns {"decision": …, "replayed": true|false}. Steps: (1) an op id
already recorded returns replayed: true and writes nothing, or raises 22023 when it was recorded
for another copy or decision; (2) an unknown decision raises 22023; (3) the copy is locked, and a
missing copy raises P0002 with HINT handled_elsewhere; (4) a copy with no 体現形, or a loaded one
(is_loaded_manifestation), raises 55000 with no hint; (5) a copy already at a want, queued or
research decision is recorded without an update; (6) a copy whose copy_release row is current
(status and released_at equal the copy''s status and modified_at) takes the decision (for
dismiss the copy is first set back to pending); (7) any other copy that is not pending raises
55000 with HINT handled_elsewhere and DETAIL its status; (8) the copy''s copy_release row is
deleted, so a release counts for one decision only, then the status is set, or for dismiss
dismiss_discovered runs, whose refusals pass through (55000 HINT has_records among them); (9) the
op is recorded in candidate_decision.
A refusal aborts the transaction, so it records nothing. SECURITY INVOKER: the owner may do
each step itself. Spec client/triage-page, "A candidate can be kept or dismissed" (unified-app
D10, D18); the caller retries 40001 (ADR-007)';

REVOKE EXECUTE ON FUNCTION decide_candidate(uuid, integer, text)
FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION decide_candidate(uuid, integer, text)
TO authenticated;

--
-- release_pending_copies: re-created to record each release (D18). The body
-- is 20261220000200's, plus the copy_release upsert after the UPDATE.
--

CREATE OR REPLACE FUNCTION release_pending_copies()
RETURNS TABLE (
    個別資料_id integer,
    著作の優先タイトル text,
    巻次 text,
    release_date date,
    status item_status
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, ingest, pg_temp
AS $$
DECLARE
    v_copy record;
    v_bought boolean;
BEGIN
    -- The copies are taken in 巻次 order of each edition run, and each is updated
    -- before the next is judged, so a chain of released volumes after an owned one
    -- all become want (design D2). 巻次 sorts under its own natural_sort collation.
    FOR v_copy IN
        SELECT
            c.id AS copy_id,
            k.id AS volume_id,
            w.title AS title,
            k.巻次 AS volume_number,
            t.release_date AS released_on
        FROM 個別資料 AS c
        INNER JOIN item_origin AS o ON c.id = o.個別資料_id
        INNER JOIN 体現形 AS t ON c.体現形_id = t.id
        INNER JOIN 巻 AS k ON t.巻_id = k.id
        INNER JOIN 表現形 AS h ON k.表現形_id = h.id
        INNER JOIN 著作 AS w ON h.著作_id = w.id
        WHERE
            c.status = 'pending'
            AND o.source = 'discovery'
            AND t.release_date <= (now() AT TIME ZONE 'Asia/Tokyo')::date
            AND NOT EXISTS (
                SELECT 1
                FROM ingest.load_source AS l
                WHERE
                    (l.target_table = '個別資料' AND l.target_key = jsonb_build_object('id', c.id))
                    OR (l.target_table = '体現形' AND l.target_key = jsonb_build_object('id', t.id))
            )
        ORDER BY k.表現形_id, k.edition_type, k.巻次, c.id
        FOR UPDATE OF c
    LOOP
        SELECT EXISTS (
            SELECT 1
            FROM 個別資料 AS c2
            INNER JOIN 体現形 AS t2 ON c2.体現形_id = t2.id
            WHERE
                t2.巻_id = (
                    SELECT k2.id
                    FROM 巻 AS k
                    INNER JOIN 巻 AS k2
                        ON k2.表現形_id = k.表現形_id AND k2.edition_type = k.edition_type
                    WHERE k.id = v_copy.volume_id AND k2.巻次 < k.巻次
                    ORDER BY k2.巻次 DESC
                    LIMIT 1
                )
                AND (is_owned(c2.status) OR c2.status IN ('want', 'in cart', 'proxy request', 'ordered'))
        ) INTO v_bought;

        UPDATE 個別資料 AS c
        SET status = CASE WHEN v_bought THEN 'want'::item_status ELSE 'queued'::item_status END
        WHERE c.id = v_copy.copy_id;

        INSERT INTO copy_release (個別資料_id, status, released_at)
        VALUES (
            v_copy.copy_id,
            CASE WHEN v_bought THEN 'want'::item_status ELSE 'queued'::item_status END,
            now()
        )
        ON CONFLICT ON CONSTRAINT copy_release_pkey DO UPDATE
            SET status = excluded.status, released_at = excluded.released_at;

        個別資料_id := v_copy.copy_id;
        著作の優先タイトル := v_copy.title;
        巻次 := v_copy.volume_number;
        release_date := v_copy.released_on;
        status := CASE WHEN v_bought THEN 'want'::item_status ELSE 'queued'::item_status END;
        RETURN NEXT;
    END LOOP;
END;
$$;

ALTER FUNCTION release_pending_copies() OWNER TO postgres;

COMMENT ON FUNCTION release_pending_copies() IS
'Moves each released, discovered pending copy to want or queued, and returns the copies it moved,
with their new status, in the order they were judged. Discovered: item_origin discovery, and
neither the copy nor its 体現形 has a source in the load ledger. Released: the 体現形''s release_date
is on or before today in Japan (Asia/Tokyo, from the database clock). The status is want when the
nearest earlier 巻 of the same 表現形 and edition run (by 巻次, natural_sort) has a copy owned or on
its way (want, in cart, proxy request, ordered), else queued; copies are judged in 巻次 order, each
after the one before is updated. Records each release in copy_release (unified-app D18). The
worker''s only status change; its role has no UPDATE on 個別資料 (ADR-003 §8). SECURITY DEFINER,
for discovery_worker only; the caller retries 40001 (ADR-007)';

-- supabase/postgres grants EXECUTE on new functions to the API roles, and
-- PostgreSQL to PUBLIC: only the worker keeps it.
REVOKE EXECUTE ON FUNCTION release_pending_copies()
FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION release_pending_copies()
TO discovery_worker;
