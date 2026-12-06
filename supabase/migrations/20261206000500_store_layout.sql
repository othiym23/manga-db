-- Store layout: retail stores (小売店), their floor sections, the terms and
-- シリーズ found in each section, and the wanted copies each section holds (spec
-- catalog/store-layout). Layout is ordinary rows: changing it needs no schema
-- change.

--
-- Tables
--

-- 小売店: renamed from stores (手引き2025 uses 小売店, not 販売店), columns as
-- before.
CREATE TABLE 小売店 (
    id serial PRIMARY KEY,
    title text NOT NULL,
    store_location text,
    homepage_url text,
    notes text,
    country territory NOT NULL DEFAULT 'jp',
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT 小売店_natural_key UNIQUE NULLS NOT DISTINCT (title, store_location)
);

COMMENT ON TABLE 小売店 IS
'A store that sells publications to readers, online or physical (手引き2025: 小売店)';
COMMENT ON COLUMN 小売店.store_location IS
'Branch or neighbourhood, telling apart the branches of one chain (e.g. 中野)';
COMMENT ON CONSTRAINT 小売店_natural_key ON 小売店 IS
'Natural key: one chain has many branches, so the name with the branch location; a store '
'with no location recorded at most once (ADR-006 §2)';

CREATE TABLE 小売店_section (
    id serial PRIMARY KEY,
    小売店_id integer NOT NULL REFERENCES 小売店 (id) ON DELETE RESTRICT,
    floor_label text NOT NULL,
    name text NOT NULL,
    display_order integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT 小売店_section_floor_label_check CHECK (btrim(floor_label) <> ''),
    CONSTRAINT 小売店_section_name_check CHECK (btrim(name) <> ''),
    CONSTRAINT 小売店_section_natural_key UNIQUE (小売店_id, floor_label, name),
    CONSTRAINT 小売店_section_display_order_key UNIQUE (小売店_id, display_order)
    DEFERRABLE INITIALLY IMMEDIATE
);

-- 小売店_id is indexed by the leading column of 小売店_section_natural_key.

COMMENT ON TABLE 小売店_section IS
'A floor section of a 小売店, such as 8F 百合: where the owner stands while shopping';
COMMENT ON COLUMN 小売店_section.floor_label IS 'Floor as signposted in the store, e.g. 8F, B1';
COMMENT ON COLUMN 小売店_section.display_order IS
'Order of the section within its 小売店, for walking the store floor by floor';
COMMENT ON CONSTRAINT 小売店_section_natural_key ON 小売店_section IS
'Natural key: a floor label and name are unique within a 小売店 (spec catalog/store-layout)';
COMMENT ON CONSTRAINT 小売店_section_display_order_key ON 小売店_section IS
'Second candidate key: one section per position in a 小売店''s walking order. Trade-off: '
'inserting or moving a section shifts other positions, so it is deferrable and the shift '
'happens within one transaction';

CREATE TABLE section_統制語 (
    section_id integer NOT NULL REFERENCES 小売店_section (id) ON DELETE RESTRICT,
    統制語_id integer NOT NULL REFERENCES 統制語 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (section_id, 統制語_id)
);

CREATE INDEX section_統制語_統制語_id_idx ON section_統制語 (統制語_id);

COMMENT ON TABLE section_統制語 IS
'A classification term (audience, genre or form; never a contents type) found in a section';

CREATE TABLE section_シリーズ (
    section_id integer NOT NULL REFERENCES 小売店_section (id) ON DELETE RESTRICT,
    シリーズ_id integer NOT NULL REFERENCES シリーズ (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (section_id, シリーズ_id)
);

CREATE INDEX section_シリーズ_シリーズ_id_idx ON section_シリーズ (シリーズ_id);

COMMENT ON TABLE section_シリーズ IS 'A シリーズ (レーベル) found in a section';

CREATE TRIGGER set_小売店_modified_at BEFORE UPDATE ON 小売店
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_小売店_section_modified_at BEFORE UPDATE ON 小売店_section
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_section_統制語_modified_at BEFORE UPDATE ON section_統制語
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_section_シリーズ_modified_at BEFORE UPDATE ON section_シリーズ
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- Only classification terms are found in sections. Kept by triggers, not by a
-- composite FK to 統制語 (id, role), which would store a role copy here
-- (ADR-006 §3). ADR-006 §7 now approves such discriminator columns, so this
-- table could switch to one later.
--

CREATE FUNCTION section_統制語_check_role()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    term_role vocabulary_role;
BEGIN
    -- The row lock makes a concurrent role change wait for this transaction.
    SELECT u.role INTO term_role FROM 統制語 AS u WHERE u.id = NEW.統制語_id FOR SHARE;
    IF term_role = 'contents_type' THEN
        RAISE EXCEPTION 'only classification terms are found in a section, not contents type %', NEW.統制語_id
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

COMMENT ON FUNCTION section_統制語_check_role() IS
'Rejects a contents type term on section_統制語: only classification terms are found in sections. '
'Concurrency: ADR-007''s SERIALIZABLE default is the first line of defence; the FOR SHARE '
'lock on the 統制語 row, which makes a concurrent role change wait, is the second';

CREATE TRIGGER section_統制語_check_role BEFORE INSERT OR UPDATE OF 統制語_id ON section_統制語
FOR EACH ROW EXECUTE FUNCTION section_統制語_check_role();

CREATE FUNCTION 統制語_check_section_role()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.role = 'contents_type' AND EXISTS (
        SELECT 1 FROM section_統制語 AS s WHERE s.統制語_id = NEW.id
    ) THEN
        RAISE EXCEPTION 'term % is found in a section and cannot become a contents type', NEW.id
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

COMMENT ON FUNCTION 統制語_check_section_role() IS
'Rejects moving a term found in a section into a contents type vocabulary. '
'Concurrency: ADR-007''s SERIALIZABLE default is the first line of defence; the second is '
'section_統制語_check_role''s FOR SHARE lock on the 統制語 row, which this update must wait for';

CREATE TRIGGER 統制語_check_section_role BEFORE UPDATE OF role ON 統制語
FOR EACH ROW EXECUTE FUNCTION 統制語_check_section_role();

--
-- Views. All run with the caller's rights (security_invoker).
--

-- Wanted copies per section: a copy matches when an effective term of its 巻
-- (purchase_list_terms, so exclusions apply) is listed for the section, or
-- when any 体現形 of the copy's 巻 with the same 版表示 is in a シリーズ the
-- section lists. The owner wants complete content in a congruent edition;
-- printing, ISBN, label and publisher do not matter, so one integral edition
-- issued by three publishers is one match. 特装版 and 通常版 stay apart by
-- 版表示; 新装版 and 愛蔵版 are other 巻. UNION makes it one row per section
-- and copy, however many ways the copy matches.
CREATE VIEW section_purchase_list WITH (security_invoker = true) AS
SELECT
    m.section_id,
    p.*
FROM (
    SELECT
        st.section_id,
        pt.個別資料_id
    FROM section_統制語 AS st
    INNER JOIN purchase_list_terms AS pt ON st.統制語_id = pt.統制語_id
    UNION
    SELECT
        ss.section_id,
        pl.個別資料_id
    FROM section_シリーズ AS ss
    INNER JOIN 体現形_シリーズ AS ts ON ss.シリーズ_id = ts.シリーズ_id
    INNER JOIN 体現形 AS a ON ts.体現形_id = a.id
    INNER JOIN 体現形 AS b ON a.巻_id = b.巻_id AND a.版表示 = b.版表示
    INNER JOIN purchase_list AS pl ON b.id = pl.体現形_id
) AS m
INNER JOIN purchase_list AS p ON m.個別資料_id = p.個別資料_id;

COMMENT ON VIEW section_purchase_list IS
'Wanted copies (purchase_list) per 小売店 section, one row per section and copy: matched by an '
'effective classification term of the copy''s 巻, or when any 体現形 of the copy''s 巻 with '
'the same 版表示 is in a シリーズ the section lists: the edition matters, not the printing, '
'ISBN, label or publisher (owner decision 2026-12-05; spec catalog/store-layout)';
