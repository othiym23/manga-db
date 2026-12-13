-- adopt-creator-authority, migration 2: pen names as linked 個人
-- (specs: catalog/creator-authority; ADR-009 §4).

CREATE TABLE 個人と個人との関連 (
    個人_id integer NOT NULL REFERENCES 個人 (id) ON DELETE RESTRICT,
    関連先_個人_id integer NOT NULL REFERENCES 個人 (id) ON DELETE RESTRICT,
    関連指示子 text NOT NULL,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (個人_id, 関連先_個人_id),
    CONSTRAINT 個人と個人との関連_関連指示子_check CHECK (関連指示子 IN ('別名')),
    CONSTRAINT 個人と個人との関連_distinct_check CHECK (個人_id <> 関連先_個人_id)
);

-- One link per pair, whichever way round it was written.
CREATE UNIQUE INDEX 個人と個人との関連_pair_key
ON 個人と個人との関連 (least(個人_id, 関連先_個人_id), greatest(個人_id, 関連先_個人_id));

CREATE INDEX 個人と個人との関連_関連先_個人_id_idx ON 個人と個人との関連 (関連先_個人_id);

COMMENT ON TABLE 個人と個人との関連 IS
'A relationship between two 個人 (NCR2018 付録C.4 #C.4.1), here the link between
one creator''s pen names, each its own 個人. The pair is unique regardless of
direction and a 個人 cannot link to itself (creator-authority: Pen names are
linked 個人; ADR-009 §4)';

COMMENT ON COLUMN 個人と個人との関連.関連指示子 IS
'Relationship designator. Only 別名 so far; a CHECK rather than a link to the
関連指示子 vocabulary, whose roles are resource-level (creator-authority: Pen
names are linked 個人; ADR-009 §4)';

COMMENT ON INDEX 個人と個人との関連_pair_key IS
'Rejects the reversed pair: (A, B) and (B, A) are the same link (creator-authority:
Pen names are linked 個人; ADR-009 §4)';

CREATE TRIGGER set_個人と個人との関連_modified_at BEFORE UPDATE ON 個人と個人との関連
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

CREATE VIEW 個人_別名 WITH (security_invoker = true) AS
SELECT
    個人_id,
    関連先_個人_id AS 別名_個人_id,
    関連指示子
FROM 個人と個人との関連
UNION ALL
SELECT
    関連先_個人_id,
    個人_id,
    関連指示子
FROM 個人と個人との関連;

COMMENT ON VIEW 個人_別名 IS
'Every 個人 linked to a 個人, in both directions: lists A''s linked names
(creator-authority: Pen names are linked 個人; ADR-009 §4)';
