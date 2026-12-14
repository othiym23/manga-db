-- doujinshi: the 同人誌 domain (change doujinshi; specs catalog/doujinshi,
-- platform/api-access; ADR-010). Reshapes the placeholder 同人誌 into a keyed
-- entity with its circles, event holding, adult designation and fanwork links,
-- and adds the read surface the shopping PWA uses.

-- The reshape drops columns and the events table. Both are empty on euterpe
-- (design D1): refuse to run on data.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM 同人誌) OR EXISTS (SELECT 1 FROM events) THEN
        RAISE EXCEPTION 'doujinshi migration needs empty 同人誌 and events';
    END IF;
END
$$;

--
-- 成人指定: the adult-designation vocabulary (design D7).
--

CREATE TABLE 成人指定 (
    name text PRIMARY KEY CONSTRAINT 成人指定_name_check CHECK (btrim(name) <> ''),
    jpro_code text NOT NULL CONSTRAINT 成人指定_jpro_code_check CHECK (jpro_code ~ '^0[0-6]$'),
    informal_name text NOT NULL UNIQUE CONSTRAINT 成人指定_informal_name_check CHECK (btrim(informal_name) <> ''),
    source text NOT NULL CONSTRAINT 成人指定_source_check CHECK (source IN ('JPRO', 'owner')),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE 成人指定 IS
'An adult designation: a JPRO B0610 code with its name, or a local refinement of
one (source owner). Several names may share a code (指定なし and 指定なし（R-15）
are both 00), so the name is the key. New rows come by migration
(catalog/doujinshi: Every 同人誌 has an adult designation).
FD: name -> jpro_code, informal_name, source';

COMMENT ON COLUMN 成人指定.jpro_code IS
'JPRO 【成人指定】 (B0610) code, 00 to 06 (catalog/doujinshi)';

COMMENT ON COLUMN 成人指定.informal_name IS
'The everyday label (All ages, R-15, R-18, R-18G), as Airtable and shops use it;
unique (catalog/doujinshi)';

COMMENT ON COLUMN 成人指定.source IS
'JPRO for a name from the JPRO code list, owner for a local refinement
(catalog/doujinshi)';

CREATE TRIGGER set_成人指定_modified_at BEFORE UPDATE ON 成人指定
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

INSERT INTO 成人指定 (name, jpro_code, informal_name, source) VALUES
    ('指定なし', '00', 'All ages', 'JPRO'),
    ('指定なし（R-15）', '00', 'R-15', 'owner'),
    ('成人向け（性）', '03', 'R-18', 'JPRO'),
    ('成人向け（暴力）', '04', 'R-18G', 'JPRO');

--
-- The reshaped 同人誌 (design D2).
--

DROP INDEX 同人誌_event_name_idx;

ALTER TABLE 同人誌
DROP COLUMN circle_name,
DROP COLUMN event_name,
DROP COLUMN content_rating,
DROP COLUMN 著作_id,
ADD COLUMN 典拠形アクセス・ポイント text NOT NULL
CONSTRAINT 同人誌_典拠形アクセス・ポイント_check CHECK (btrim(典拠形アクセス・ポイント) <> '')
CONSTRAINT 同人誌_典拠形アクセス・ポイント_key UNIQUE,
ADD COLUMN 成人指定 text NOT NULL REFERENCES 成人指定 (name) ON DELETE RESTRICT,
ADD CONSTRAINT 同人誌_title_check CHECK (btrim(title) <> '');

CREATE INDEX 同人誌_成人指定_idx ON 同人誌 (成人指定);

COMMENT ON TABLE 同人誌 IS
'A 同人誌: a work self-published by a circle. Surrogate key id; the natural
key is 典拠形アクセス・ポイント, which its writer stores from the function
同人誌_典拠形アクセス・ポイント (catalog/doujinshi: A 同人誌 is identified by its
access point; ADR-001 §4, ADR-010).
FD: id -> title, 典拠形アクセス・ポイント, 成人指定, publication_date, purchase_url, notes';

COMMENT ON CONSTRAINT 同人誌_典拠形アクセス・ポイント_key ON 同人誌 IS
'Natural key: the first circle''s access point, the title and the event holding,
plus a numeric qualifier when two books share them (ADR-006 §2)';

COMMENT ON COLUMN 同人誌.典拠形アクセス・ポイント IS
'The natural key: <first circle''s access point>. <title>, plus
" (<即売会> <回次>)" when linked to a holding, plus " (2)", " (3)", ... on
collision. Stored by the writer; access_point_drift lists rows whose links no
longer give it (catalog/doujinshi)';

COMMENT ON COLUMN 同人誌.成人指定 IS
'The adult designation. No default: an insert that omits it fails, because the
owner filters covers by it (catalog/doujinshi: Every 同人誌 has an adult
designation)';

DROP TABLE events;

--
-- Fanwork links (design D8).
--

CREATE TABLE 同人誌_著作 (
    同人誌_id integer NOT NULL REFERENCES 同人誌 (id) ON DELETE RESTRICT,
    著作_id integer NOT NULL REFERENCES 著作 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (同人誌_id, 著作_id)
);

CREATE INDEX 同人誌_著作_著作_id_idx ON 同人誌_著作 (著作_id);

COMMENT ON TABLE 同人誌_著作 IS
'A 同人誌 is a fanwork of a 著作, each pair at most once; a crossover links
several. A 同人誌 with no link has no row (catalog/doujinshi: A 同人誌 may be a
fanwork of several works; ADR-006 §3)';

CREATE TRIGGER set_同人誌_著作_modified_at BEFORE UPDATE ON 同人誌_著作
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
