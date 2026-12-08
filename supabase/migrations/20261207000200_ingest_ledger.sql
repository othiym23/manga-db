-- The loader ledger (spec ingestion/airtable-loaders; design decision 1).
--
-- Schema ingest holds what the Airtable loaders wrote, so a later run can tell
-- a row the owner edited in the app from one Airtable changed. PostgREST
-- exposes only public (PGRST_DB_SCHEMAS: public), so the ledger is invisible
-- to the API. Nothing here is granted to anon, authenticated,
-- discovery_worker or service_role: the loaders run as postgres.
--
-- Stated explicitly because the role that applies the migrations may not be
-- the one whose default privileges migration 20261206001400 changed.

CREATE SCHEMA ingest;
REVOKE ALL ON SCHEMA ingest FROM public, anon, authenticated, discovery_worker, service_role;

CREATE TABLE ingest.load_target (
    target_table text NOT NULL,
    target_key jsonb NOT NULL,
    from_source jsonb NOT NULL,
    written jsonb NOT NULL,
    written_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (target_table, target_key),
    CONSTRAINT load_target_target_table_not_empty CHECK (target_table <> '')
);

COMMENT ON TABLE ingest.load_target IS
'One row per database row a loader wrote. target_key is that row''s primary key
as jsonb (some targets have composite keys). from_source holds the values
Airtable gave for the managed columns at the last load; written holds the values
the loaders last wrote. Invisible to PostgREST (PGRST_DB_SCHEMAS: public); no
role but postgres has access (airtable-loaders)
FD: target_table, target_key -> from_source, written, written_at';

CREATE TABLE ingest.load_source (
    source_table text NOT NULL,
    source_record text NOT NULL,
    target_table text NOT NULL,
    part text NOT NULL DEFAULT '',
    target_key jsonb NOT NULL,
    PRIMARY KEY (source_table, source_record, target_table, part),
    FOREIGN KEY (target_table, target_key)
    REFERENCES ingest.load_target (target_table, target_key) ON DELETE RESTRICT,
    CONSTRAINT load_source_source_record_airtable_id CHECK (source_record ~ '^rec[A-Za-z0-9]{14}$'),
    CONSTRAINT load_source_target_table_not_empty CHECK (target_table <> '')
);

COMMENT ON TABLE ingest.load_source IS
'Which Airtable record produced which target row. part tells apart several rows
of one table from one record (empty otherwise). Two twin records can point at
the same target, hence a separate table from load_target (ADR-006). Invisible to
PostgREST (PGRST_DB_SCHEMAS: public); no role but postgres has access
(airtable-loaders)
FD: source_table, source_record, target_table, part -> target_key';

REVOKE ALL ON ingest.load_target, ingest.load_source
FROM public, anon, authenticated, discovery_worker, service_role;
