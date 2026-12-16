-- take-ndl-turns-and-resume-lookups: load:authority keeps what it read from each
-- ISBN's NDL reply, so a failed or interrupted lookup resumes, and records each
-- run's people counts; a view gives each 個人's progress (design D7, D9; spec
-- ingestion/airtable-loaders, An authority lookup resumes from the replies
-- already received, and An authority run is recorded in the database).

--
-- Kept replies
--

CREATE TABLE authority_reply (
    isbn text PRIMARY KEY,
    fetched_at timestamptz NOT NULL,
    record_count integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT authority_reply_isbn_check CHECK (isbn13_is_valid(isbn) AND isbn ~ '^97[89]'),
    CONSTRAINT authority_reply_record_count_check CHECK (record_count >= 0)
);

COMMENT ON TABLE authority_reply IS
'What load:authority read from NDL''s successful reply for an ISBN: when, and
how many records it held (their creators are in authority_reply_creator). Not
the reply document, and never a reply it could not read. A reply under 30 days
old is used in place of a request; an older one is requested again, and the
new reply replaces it and its creators in one transaction. RESTRICT: delete
the creators before their reply (spec ingestion/airtable-loaders; design D9)
FD: isbn -> fetched_at, record_count';
COMMENT ON COLUMN authority_reply.isbn IS
'The ISBN asked about, as stored on 体現形 (13 digits) (design D9)';
COMMENT ON COLUMN authority_reply.record_count IS
'How many bibliographic records the reply held, creators or not; 0 when NDL
has none for the ISBN (design D9)';

CREATE TRIGGER set_authority_reply_modified_at BEFORE UPDATE ON authority_reply
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

CREATE TABLE authority_reply_creator (
    isbn text NOT NULL REFERENCES authority_reply (isbn) ON DELETE RESTRICT,
    record_no integer NOT NULL,
    position integer NOT NULL,
    authority_id text NOT NULL,
    name text NOT NULL,
    reading text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (isbn, record_no, position),
    CONSTRAINT authority_reply_creator_record_no_check CHECK (record_no >= 0),
    CONSTRAINT authority_reply_creator_position_check CHECK (position >= 0),
    CONSTRAINT authority_reply_creator_authority_id_check CHECK (authority_id ~ '^[0-9]+$'),
    CONSTRAINT authority_reply_creator_name_check CHECK (name <> ''),
    CONSTRAINT authority_reply_creator_reading_check CHECK (reading <> '')
);

COMMENT ON TABLE authority_reply_creator IS
'A creator with an authority identifier in a kept reply: record_no is the
record''s place in the reply, position the creator''s place in the record,
both from 0, so the lookup decides from them as from the reply itself
(spec ingestion/airtable-loaders; design D9)
FD: isbn, record_no, position -> authority_id, name, reading';
COMMENT ON COLUMN authority_reply_creator.authority_id IS
'The NDL authority identifier the record gives the creator, digits only, as
read; 個人.典拠ID is set from it only on a sure match (design D9)';
COMMENT ON COLUMN authority_reply_creator.reading IS
'The reading the record gives the name, if any: an optional attribute, so
NULL when absent (ADR-006 §4; design D9)';

CREATE TRIGGER set_authority_reply_creator_modified_at BEFORE UPDATE ON authority_reply_creator
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- The authority run
--

CREATE TABLE authority_run (
    run_id integer PRIMARY KEY REFERENCES ndl_run (id) ON DELETE RESTRICT,
    people_found integer NOT NULL DEFAULT 0,
    people_skipped integer NOT NULL DEFAULT 0,
    people_looked_up integer NOT NULL DEFAULT 0,
    people_set integer NOT NULL DEFAULT 0,
    people_set_with_differences integer NOT NULL DEFAULT 0,
    people_review integer NOT NULL DEFAULT 0,
    people_no_isbn integer NOT NULL DEFAULT 0,
    people_failed integer NOT NULL DEFAULT 0,
    review_lines integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT authority_run_counts_check
    CHECK (
        people_found >= 0
        AND people_skipped >= 0
        AND people_looked_up >= 0
        AND people_set >= 0
        AND people_set_with_differences >= 0
        AND people_review >= 0
        AND people_no_isbn >= 0
        AND people_failed >= 0
        AND review_lines >= 0
    ),
    CONSTRAINT authority_run_set_with_differences_check
    CHECK (people_set_with_differences <= people_set)
);

COMMENT ON TABLE authority_run IS
'The people counts of a load:authority run, kept current after each 個人 in
the same transaction as its decision or attempt row; the run''s summary prints
from them. Its NDL requests, turns and end are in ndl_run_status, and its
options in ndl_run.options. RESTRICT: delete this row before its run (spec
ingestion/airtable-loaders; design D9)
FD: run_id -> people_found, people_skipped, people_looked_up, people_set, people_set_with_differences, people_review, people_no_isbn, people_failed, review_lines';
COMMENT ON COLUMN authority_run.people_found IS
'個人 without a 典拠ID the run found (design D9)';
COMMENT ON COLUMN authority_run.people_skipped IS
'個人 skipped as looked up recently (design D9)';
COMMENT ON COLUMN authority_run.people_set_with_differences IS
'Of people_set, those whose replies also listed differences for review (design
D9)';
COMMENT ON COLUMN authority_run.review_lines IS
'Lines written to the review list, counted apart from the people (design D9)';

CREATE TRIGGER set_authority_run_modified_at BEFORE UPDATE ON authority_run
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- Progress
--

-- The 30 days are ndl.RETRY_AFTER, as load:authority applies it to replies.
CREATE VIEW authority_person_progress WITH (security_invoker = true) AS
WITH person_isbn AS (
    SELECT DISTINCT
        r.個人_id,
        t.isbn
    FROM 体現形_関連 AS r
    INNER JOIN 体現形 AS t ON r.体現形_id = t.id
    WHERE t.isbn IS NOT NULL
)

SELECT
    p.id AS 個人_id,
    count(i.isbn) AS isbns,
    count(a.isbn) AS answered
FROM 個人 AS p
LEFT JOIN person_isbn AS i ON p.id = i.個人_id
LEFT JOIN authority_reply AS a
    ON
        i.isbn = a.isbn
        AND a.fetched_at > now() - interval '30 days'
WHERE p."典拠ID" IS NULL
GROUP BY p.id;

COMMENT ON VIEW authority_person_progress IS
'Each 個人 without a 典拠ID: isbns, the distinct ISBNs of the 体現形 credited to
them (体現形_関連, as load:authority looks them up), and answered, how many of
those have a kept reply under 30 days old, the same 30 days as ndl.RETRY_AFTER
(spec ingestion/airtable-loaders; design D9)';

--
-- Grants. Default privileges gave authenticated SELECT, INSERT, UPDATE and
-- DELETE (service_role everything; anon and discovery_worker nothing). The
-- owner reads; load:authority writes as postgres; the worker gets nothing
-- (design D9).
--

REVOKE ALL ON authority_reply, authority_reply_creator, authority_run, authority_person_progress
FROM anon, authenticated;
GRANT SELECT ON authority_reply, authority_reply_creator, authority_run, authority_person_progress
TO authenticated;
