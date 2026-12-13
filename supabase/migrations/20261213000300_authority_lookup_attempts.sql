-- authority-lookup-attempts: the last NDL authority lookup for each 個人, so a
-- scheduled run skips people tried recently (spec ingestion/airtable-loaders;
-- design D1).

CREATE TABLE authority_lookup_attempt (
    個人_id integer PRIMARY KEY REFERENCES 個人 (id) ON DELETE RESTRICT,
    attempted_at timestamptz NOT NULL,
    outcome text NOT NULL,
    isbns text[] NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT authority_lookup_attempt_outcome_check
    CHECK (outcome IN ('set', 'review', 'no-isbn', 'failed')),
    CONSTRAINT authority_lookup_attempt_isbns_check
    CHECK (array_position(isbns, NULL) IS NULL AND array_position(isbns, '') IS NULL)
);

COMMENT ON TABLE authority_lookup_attempt IS
'The last NDL authority lookup for a 個人 with no 典拠ID. A run skips a 個人
tried under 30 days ago unless that attempt failed or the 個人 has an ISBN the
attempt did not cover; --all tries everyone. RESTRICT: delete the attempt before
its 個人 (spec ingestion/airtable-loaders; design D1)
FD: 個人_id -> attempted_at, outcome, isbns';
COMMENT ON COLUMN authority_lookup_attempt.outcome IS
'set: a 典拠ID was written; review: candidates for the owner; no-isbn: the 個人
had no ISBN to look up; failed: the request failed, so the next run retries
(spec ingestion/airtable-loaders; design D1)';
COMMENT ON COLUMN authority_lookup_attempt.isbns IS
'The ISBNs the lookup covered, as stored on 体現形 (13 digits). A current ISBN
missing from this set brings the 個人 back before the wait is over (spec
ingestion/airtable-loaders; design D1)';

CREATE TRIGGER set_authority_lookup_attempt_modified_at BEFORE UPDATE ON authority_lookup_attempt
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

-- Default privileges gave authenticated SELECT, INSERT, UPDATE and DELETE (and
-- service_role everything, as on every other table; anon none): the owner
-- reads the loader's bookkeeping but leaves it to the loader, which runs as
-- postgres. discovery_worker gets nothing, and has no default grant.
REVOKE ALL ON authority_lookup_attempt FROM anon, authenticated;
GRANT SELECT ON authority_lookup_attempt TO authenticated;
