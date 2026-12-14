-- related-works, migration 1: relations between 著作 and their vocabulary
-- (specs: catalog/work-relations; ADR-011 §1).

CREATE TABLE 著作間の関連_関連指示子 (
    name text PRIMARY KEY CHECK (btrim(name) <> ''),
    inverse text NOT NULL CHECK (btrim(inverse) <> ''),
    english_label text NOT NULL CHECK (btrim(english_label) <> ''),
    english_inverse_label text NOT NULL CHECK (btrim(english_inverse_label) <> ''),
    source text NOT NULL CHECK (btrim(source) <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE 著作間の関連_関連指示子 IS
'The designators of 著作間の関連 (NCR2018 付録C.1), each with its inverse, English
labels for the app, and its source. A designator names what the 関連先 is to the
記述対象; the inverse reads from the 関連先''s side. 外伝 is used when the original
writer is involved, even with another artist; スピンオフ when neither the original
writer nor the original artist is (work-relations: Work-relation designators are
sourced and labelled; ADR-011 §1)';
COMMENT ON COLUMN 著作間の関連_関連指示子.source IS
'Where the term comes from. A local term (NCR2018 #C.1.0) names the 付録C.1 term it
falls under (ADR-011 §1)';

CREATE TRIGGER set_著作間の関連_関連指示子_modified_at BEFORE UPDATE ON 著作間の関連_関連指示子
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

INSERT INTO 著作間の関連_関連指示子 (name, inverse, english_label, english_inverse_label, source) VALUES
    ('アンソロジー', '原作', 'anthology', 'anthology of', 'local (NCR2018 #C.1.0), under 派生 (#C.1.1.1)'),
    ('スピンオフ', '原作', 'spin-off', 'spun off from', 'local (NCR2018 #C.1.0), under 派生 (#C.1.1.1)'),
    ('外伝', '本編', 'side story', 'main story', 'local (NCR2018 #C.1.0), under 派生 (#C.1.1.1)'),
    ('小説化', '小説化の原作', 'novelization', 'novelized from', 'NCR2018 付録C.1 #C.1.1.1'),
    ('漫画化', '漫画化の原作', 'manga adaptation', 'adapted from', 'NCR2018 付録C.1 #C.1.1.1'),
    ('増補', '増補の対象', 'expanded version', 'expanded from', 'NCR2018 付録C.1 #C.1.1.1'),
    ('ガイド', 'ガイドの対象', 'guide', 'guide to', 'NCR2018 付録C.1 #C.1.1.4'),
    ('図版', '図版の対象', 'art book', 'art from', 'NCR2018 付録C.1 #C.1.1.4'),
    ('付属', '本体', 'companion', 'companion to', 'NCR2018 付録C.1 #C.1.1.4'),
    ('続編', '前編', 'sequel', 'sequel to', 'NCR2018 付録C.1 #C.1.1.5'),
    ('過去編', '正編', 'prequel', 'prequel to', 'NCR2018 付録C.1 #C.1.1.5');

CREATE TABLE 著作間の関連 (
    id serial PRIMARY KEY,
    記述対象_著作_id integer NOT NULL REFERENCES 著作 (id) ON DELETE RESTRICT,
    関連先_著作_id integer NOT NULL REFERENCES 著作 (id) ON DELETE RESTRICT,
    関連指示子 text NOT NULL REFERENCES 著作間の関連_関連指示子 (name) ON DELETE RESTRICT,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (記述対象_著作_id, 関連先_著作_id),
    CONSTRAINT 著作間の関連_distinct_check CHECK (記述対象_著作_id <> 関連先_著作_id)
);

-- One relation per pair, whichever way round it was written.
CREATE UNIQUE INDEX 著作間の関連_pair_key
ON 著作間の関連 (least(記述対象_著作_id, 関連先_著作_id), greatest(記述対象_著作_id, 関連先_著作_id));

CREATE INDEX 著作間の関連_関連先_著作_id_idx ON 著作間の関連 (関連先_著作_id);
CREATE INDEX 著作間の関連_関連指示子_idx ON 著作間の関連 (関連指示子);

COMMENT ON TABLE 著作間の関連 IS
'A relationship between two 著作 (NCR2018 §43.1, 付録C.1). The 関連指示子 names what
the 関連先 is to the 記述対象, so the parent is the 記述対象 and a derived work the
関連先. One row per pair, whichever 著作 is the 記述対象, and a 著作 cannot relate
to itself (work-relations: Works relate to works under a designator; ADR-011 §1).
FD: 記述対象_著作_id, 関連先_著作_id -> 関連指示子, notes';
COMMENT ON INDEX 著作間の関連_pair_key IS
'Rejects the reversed pair: (A, B) and (B, A) are the same relation (work-relations:
Works relate to works under a designator; ADR-011 §1)';

CREATE TRIGGER set_著作間の関連_modified_at BEFORE UPDATE ON 著作間の関連
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

CREATE VIEW 著作_関連先 WITH (security_invoker = true) AS
SELECT
    r.記述対象_著作_id AS 著作_id,
    r.関連先_著作_id,
    r.id AS 著作間の関連_id,
    r.関連指示子,
    d.english_label,
    w.title,
    w.典拠形アクセス・ポイント
FROM 著作間の関連 AS r
INNER JOIN 著作間の関連_関連指示子 AS d ON r.関連指示子 = d.name
INNER JOIN 著作 AS w ON r.関連先_著作_id = w.id
UNION ALL
SELECT
    r.関連先_著作_id,
    r.記述対象_著作_id,
    r.id,
    d.inverse,
    d.english_inverse_label,
    w.title,
    w.典拠形アクセス・ポイント
FROM 著作間の関連 AS r
INNER JOIN 著作間の関連_関連指示子 AS d ON r.関連指示子 = d.name
INNER JOIN 著作 AS w ON r.記述対象_著作_id = w.id;

COMMENT ON VIEW 著作_関連先 IS
'Every 著作 related to a 著作, read from either side: the designator and English
label as seen from 著作_id (the term when it is the 記述対象, else the inverse),
with the title and access point of the 関連先 (work-relations: Related works read in
both directions; ADR-011 §1)';
