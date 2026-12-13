-- discovery-workers: what the scheduled worker may write (spec
-- platform/deployment, Scheduled worker runs on euterpe), its bookkeeping of
-- harvest progress and ISBN lookups (design D1, D5), the two ledger functions
-- it calls in schema ingest (D5), and the owner's triage view (D12).

--
-- Bookkeeping tables
--

CREATE TABLE discovery_harvest (
    set_spec text PRIMARY KEY,
    harvested_through timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT discovery_harvest_set_spec_check CHECK (btrim(set_spec) <> '')
);

COMMENT ON TABLE discovery_harvest IS
'How far discovery has harvested each NDL OAI-PMH set: the next run starts 24 h
before harvested_through (spec ingestion/discovery; design D1)
FD: set_spec -> harvested_through';
COMMENT ON COLUMN discovery_harvest.set_spec IS
'OAI-PMH setSpec, such as jpro-book (spec ingestion/discovery)';
COMMENT ON COLUMN discovery_harvest.harvested_through IS
'End of the last window harvested completely (spec ingestion/discovery)';

CREATE TABLE isbn_lookup_attempt (
    体現形_id integer PRIMARY KEY REFERENCES 体現形 (id) ON DELETE RESTRICT,
    attempted_at timestamptz NOT NULL,
    outcome text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT isbn_lookup_attempt_outcome_check
    CHECK (outcome IN ('set', 'review', 'no-match', 'failed'))
);

COMMENT ON TABLE isbn_lookup_attempt IS
'The last NDL ISBN lookup for a 体現形 with no ISBN. The scheduled lookup skips
a 体現形 tried under 30 days ago unless that attempt failed; a manual load:isbn
tries everything. RESTRICT: delete the attempt before its 体現形 (spec
ingestion/discovery; design D5)
FD: 体現形_id -> attempted_at, outcome';
COMMENT ON COLUMN isbn_lookup_attempt.outcome IS
'set: an ISBN was written; review: candidates for the owner; no-match: NDL had
nothing; failed: the request failed, so the next run retries (spec
ingestion/discovery)';

CREATE TRIGGER set_discovery_harvest_modified_at BEFORE UPDATE ON discovery_harvest
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_isbn_lookup_attempt_modified_at BEFORE UPDATE ON isbn_lookup_attempt
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

-- Default privileges gave authenticated SELECT, INSERT, UPDATE and DELETE:
-- the owner reads the worker's bookkeeping but leaves it to the worker.
REVOKE ALL ON discovery_harvest, isbn_lookup_attempt FROM anon, authenticated;
GRANT SELECT ON discovery_harvest, isbn_lookup_attempt TO authenticated;
GRANT SELECT, INSERT, UPDATE ON discovery_harvest, isbn_lookup_attempt TO discovery_worker;

--
-- discovery_worker on the catalogue (spec platform/deployment): it may fill a
-- 体現形's ISBN, and reads which copies are wanted or queued to order the ISBN
-- lookup (design D5).
--

GRANT UPDATE (isbn) ON 体現形 TO discovery_worker;

GRANT SELECT (体現形_id, status) ON 個別資料 TO discovery_worker;

CREATE POLICY discovery_reads_status ON 個別資料
FOR SELECT TO discovery_worker
USING (true);

COMMENT ON POLICY discovery_reads_status ON 個別資料 IS
'The worker sees every copy, through its column grant on 体現形_id and status
only, to look up ISBNs for wanted and queued copies first (spec
ingestion/discovery; design D5)';

--
-- discovery_source: the worker adds ndl_search sources only (spec
-- platform/deployment). A CHECK cannot tell who inserts a row, so
-- row-level security does, as on 個別資料.
--

ALTER TABLE discovery_source ENABLE ROW LEVEL SECURITY;

CREATE POLICY owner_full_access ON discovery_source
FOR ALL TO authenticated
USING (true)
WITH CHECK (true);

CREATE POLICY discovery_reads_sources ON discovery_source
FOR SELECT TO discovery_worker
USING (true);

CREATE POLICY discovery_inserts_ndl_search ON discovery_source
FOR INSERT TO discovery_worker
WITH CHECK (kind = 'ndl_search');

-- Which columns it may update is the column grant's business
-- (last_checked_at, migration 20261206000600); the policy only lets it see
-- the rows.
CREATE POLICY discovery_updates_checked ON discovery_source
FOR UPDATE TO discovery_worker
USING (true)
WITH CHECK (true);

COMMENT ON POLICY owner_full_access ON discovery_source IS
'The owner''s app (authenticated) keeps full access under row-level security
(spec platform/deployment)';
COMMENT ON POLICY discovery_reads_sources ON discovery_source IS
'The worker reads every source (spec platform/deployment)';
COMMENT ON POLICY discovery_inserts_ndl_search ON discovery_source IS
'The worker adds ndl_search sources only, never a publisher page (spec
platform/deployment)';
COMMENT ON POLICY discovery_updates_checked ON discovery_source IS
'Lets the worker reach every row; its column grant limits it to last_checked_at
(spec platform/deployment)';

GRANT INSERT ON discovery_source TO discovery_worker;
GRANT USAGE ON SEQUENCE discovery_source_id_seq TO discovery_worker;

--
-- Schema ingest: the worker calls two functions there and reads no table
-- (design D5). The tables keep the REVOKE of migration 20261207000200.
--

GRANT USAGE ON SCHEMA ingest TO discovery_worker;

CREATE FUNCTION ingest.note_isbn_set(体現形_id integer, isbn text)
RETURNS void
LANGUAGE sql
SECURITY DEFINER
SET search_path = public, ingest, pg_temp
AS $$
    UPDATE ingest.load_target AS t
    SET
        written = jsonb_set(t.written, '{isbn}', to_jsonb(note_isbn_set.isbn)),
        written_at = now()
    WHERE
        t.target_table = '体現形'
        AND t.target_key = jsonb_build_object('id', note_isbn_set.体現形_id);
$$;

COMMENT ON FUNCTION ingest.note_isbn_set(integer, text) IS
'Records in the ledger that the ISBN lookup wrote isbn to a loaded 体現形, so
the next Airtable load does not take it for an owner''s edit. Does nothing for a
体現形 the loaders did not write (spec ingestion/discovery; design D5)';

CREATE FUNCTION ingest.source_of(target_table text, id integer)
RETURNS TABLE (source_table text, source_record text)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, ingest, pg_temp
AS $$
    SELECT s.source_table, s.source_record
    FROM ingest.load_source AS s
    WHERE
        s.target_table = source_of.target_table
        AND s.target_key = jsonb_build_object('id', source_of.id)
    ORDER BY s.source_table, s.source_record
    LIMIT 1;
$$;

COMMENT ON FUNCTION ingest.source_of(text, integer) IS
'The Airtable table and record a row (by id) was loaded from, for report
labels; no row when the ledger has no source for it (spec ingestion/discovery;
design D5)';

-- PostgreSQL's own default grants EXECUTE on a new function to PUBLIC: the
-- default privileges of migration 20261206001400 apply IN SCHEMA public only,
-- not in ingest. Hence the explicit REVOKE (the API roles named as well).
REVOKE EXECUTE ON FUNCTION
ingest.note_isbn_set(integer, text),
ingest.source_of(text, integer)
FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION
ingest.note_isbn_set(integer, text),
ingest.source_of(text, integer)
TO postgres, discovery_worker;

--
-- The triage view (design D12). It runs as the caller, and the owner
-- (authenticated) cannot read ingest, so the ledger check is a SECURITY
-- DEFINER function.
--

CREATE FUNCTION is_loaded_manifestation(体現形_id integer)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, ingest, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM ingest.load_source AS s
        WHERE
            s.target_table = '体現形'
            AND s.target_key = jsonb_build_object('id', is_loaded_manifestation.体現形_id)
    );
$$;

COMMENT ON FUNCTION is_loaded_manifestation(integer) IS
'True when the 体現形 came from the Airtable load (the ledger has a source for
it), so it is not a discovery candidate. SECURITY DEFINER: reveals one boolean
from schema ingest, which callers cannot read (spec ingestion/discovery; design
D12)';

REVOKE EXECUTE ON FUNCTION is_loaded_manifestation(integer)
FROM PUBLIC, anon, service_role;
GRANT EXECUTE ON FUNCTION is_loaded_manifestation(integer)
TO authenticated, discovery_worker;

CREATE VIEW discovery_candidates WITH (security_invoker = true) AS
SELECT
    c.id AS 個別資料_id,
    t.id AS 体現形_id,
    w.title AS 著作の優先タイトル,
    k.edition_type,
    k.巻次,
    t.release_date,
    p.native_name AS 出版社,
    t.isbn,
    c.created_at
FROM 個別資料 AS c
INNER JOIN 体現形 AS t ON c.体現形_id = t.id
INNER JOIN 巻 AS k ON t.巻_id = k.id
INNER JOIN 表現形 AS h ON k.表現形_id = h.id
INNER JOIN 著作 AS w ON h.著作_id = w.id
INNER JOIN 出版社 AS p ON t.出版社_id = p.id
WHERE c.status = 'pending' AND NOT is_loaded_manifestation(t.id)
ORDER BY c.created_at DESC, c.id DESC;

COMMENT ON VIEW discovery_candidates IS
'Pending 個別資料 whose 体現形 was not loaded from Airtable, newest first: what
discovery added, for the owner to triage by changing the copy''s status or
deleting it (spec ingestion/discovery; design D12)';

-- Default privileges: authenticated may read it like the other views; anon
-- gets nothing. The worker does not triage.
REVOKE ALL ON discovery_candidates FROM anon, discovery_worker;

--
-- edition_run.既刊 is not maintained by discovery (design D5).
--

COMMENT ON COLUMN edition_run.既刊 IS
'Volumes published, maintained by hand (spec ingestion/discovery: discovery does not maintain it)';
