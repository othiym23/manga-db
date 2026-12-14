-- Circle placements at an event iteration (change doujinshi, design D18, cut
-- line A1).

CREATE TABLE サークル_即売会_回次 (
    サークル_id integer NOT NULL REFERENCES サークル (id) ON DELETE RESTRICT,
    即売会_回次_id integer NOT NULL REFERENCES 即売会_回次 (id) ON DELETE RESTRICT,
    参加日 date NOT NULL,
    配置場所 text NOT NULL CONSTRAINT サークル_即売会_回次_配置場所_check CHECK (btrim(配置場所) <> ''),
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (サークル_id, 即売会_回次_id, 参加日)
);

CREATE INDEX サークル_即売会_回次_即売会_回次_id_idx ON サークル_即売会_回次 (即売会_回次_id);

COMMENT ON TABLE サークル_即売会_回次 IS
'Where a circle has its table (配置場所, such as め-01a) on one day (参加日) of
an iteration, entered by hand (catalog/doujinshi: Circle placements at an event;
ADR-006 §3).
FD: サークル_id, 即売会_回次_id, 参加日 -> 配置場所, notes';

CREATE TRIGGER set_サークル_即売会_回次_modified_at BEFORE UPDATE ON サークル_即売会_回次
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

REVOKE ALL ON サークル_即売会_回次 FROM discovery_worker;
