-- Natural keys behind every surrogate key, and declared functional
-- dependencies (ADR-006 §1, §2; spec tooling/schema-tests, Keys and normal
-- form). The tables are empty when this runs (nothing is deployed yet), so the
-- new NOT NULL columns take no default.

--
-- 典拠形アクセス・ポイント: the NCR2018 authorized access point, made unique
-- with qualifiers. Free text: loaders build it (for a 著作, its title and first
-- creator, with a numeric qualifier on collision); the database only requires
-- it to be present and unique.
--

ALTER TABLE 個人
ADD COLUMN 典拠形アクセス・ポイント text NOT NULL,
ADD CONSTRAINT 個人_典拠形アクセス・ポイント_key UNIQUE (典拠形アクセス・ポイント),
ADD CONSTRAINT 個人_典拠形アクセス・ポイント_check CHECK (btrim(典拠形アクセス・ポイント) <> '');

ALTER TABLE 著作
ADD COLUMN 典拠形アクセス・ポイント text NOT NULL,
ADD CONSTRAINT 著作_典拠形アクセス・ポイント_key UNIQUE (典拠形アクセス・ポイント),
ADD CONSTRAINT 著作_典拠形アクセス・ポイント_check CHECK (btrim(典拠形アクセス・ポイント) <> '');

ALTER TABLE 表現形
ADD COLUMN 典拠形アクセス・ポイント text NOT NULL,
ADD CONSTRAINT 表現形_典拠形アクセス・ポイント_key UNIQUE (典拠形アクセス・ポイント),
ADD CONSTRAINT 表現形_典拠形アクセス・ポイント_check CHECK (btrim(典拠形アクセス・ポイント) <> '');

COMMENT ON COLUMN 個人.典拠形アクセス・ポイント IS
'NCR2018 authorized access point: the preferred name, with qualifiers (dates, field) when '
'needed to tell two persons apart. Free text, built by loaders (ADR-006 §2)';
COMMENT ON COLUMN 著作.典拠形アクセス・ポイント IS
'NCR2018 authorized access point: the title and first creator, with a qualifier on collision. '
'Free text, built by loaders (ADR-006 §2)';
COMMENT ON COLUMN 表現形.典拠形アクセス・ポイント IS
'NCR2018 authorized access point: the 著作''s access point plus the language and, when needed, '
'a qualifier. Free text, built by loaders (ADR-006 §2)';
COMMENT ON CONSTRAINT 個人_典拠形アクセス・ポイント_key ON 個人 IS
'Natural key: the authorized access point (ADR-006 §2)';
COMMENT ON CONSTRAINT 著作_典拠形アクセス・ポイント_key ON 著作 IS
'Natural key: the authorized access point (ADR-006 §2)';
COMMENT ON CONSTRAINT 表現形_典拠形アクセス・ポイント_key ON 表現形 IS
'Natural key: the authorized access point (ADR-006 §2)';

--
-- Keys from existing columns
--

ALTER TABLE 出版社
ADD CONSTRAINT 出版社_native_name_key UNIQUE (native_name);

COMMENT ON CONSTRAINT 出版社_native_name_key ON 出版社 IS
'Natural key: the name the house uses for itself (ADR-006 §2)';

-- 版表示: the edition statement (NCR2018 #2.3), e.g. 通常版, 特装版. Loaders
-- supply 通常版 when nothing else is known; there is no default.
ALTER TABLE 体現形
ADD COLUMN 版表示 text NOT NULL,
ADD CONSTRAINT 体現形_版表示_check CHECK (btrim(版表示) <> ''),
ADD CONSTRAINT 体現形_natural_key UNIQUE NULLS NOT DISTINCT (巻_id, キャリア種別, 出版社_id, 版表示, isbn);

COMMENT ON COLUMN 体現形.版表示 IS
'Edition statement as printed or assigned (NCR2018 #2.3 版表示): 通常版, 特装版, 限定版, …; '
'通常版 when nothing else is known';
COMMENT ON CONSTRAINT 体現形_natural_key ON 体現形 IS
'Natural key: at most one 体現形 per 巻, carrier, 出版社, 版表示 and ISBN, so at most one '
'ISBN-less one per 巻, carrier, 出版社 and 版表示 (ADR-006 §2)';

ALTER TABLE 結合商標
ADD CONSTRAINT 結合商標_natural_key UNIQUE NULLS NOT DISTINCT (シリーズ_id, 出版社_id, display_order)
DEFERRABLE INITIALLY IMMEDIATE,
ADD CONSTRAINT 結合商標_image_path_key UNIQUE (image_path);

COMMENT ON CONSTRAINT 結合商標_natural_key ON 結合商標 IS
'Natural key: one mark per owner (シリーズ or 出版社, the exclusive pair) and display order. '
'Deferrable, so marks can be reordered in one transaction (ADR-006 §2)';
COMMENT ON CONSTRAINT 結合商標_image_path_key ON 結合商標 IS
'Second candidate key: the Storage object, so image_path -> image_mime is a key dependency '
'(ADR-006 §2)';

ALTER TABLE 書影
ADD CONSTRAINT 書影_image_path_key UNIQUE (image_path);

COMMENT ON CONSTRAINT 書影_image_path_key ON 書影 IS
'Natural key: the Storage object. A cover file belongs to one 体現形; a cover shared by two '
'体現形 is stored twice (ADR-006 §2)';

--
-- 個別資料: copy number within its 体現形 or doujinshi
--

ALTER TABLE 個別資料
ADD COLUMN copy_number integer NOT NULL CHECK (copy_number > 0),
ADD CONSTRAINT 個別資料_natural_key UNIQUE NULLS NOT DISTINCT (体現形_id, doujinshi_id, copy_number);

COMMENT ON COLUMN 個別資料.copy_number IS
'1, 2, … within the 体現形 or doujinshi; assigned on insert when not given';
COMMENT ON CONSTRAINT 個別資料_natural_key ON 個別資料 IS
'Natural key: the copy number within its 体現形 or doujinshi (the exclusive pair) (ADR-006 §2)';

CREATE FUNCTION assign_個別資料_copy_number()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = public, pg_temp
AS $$
BEGIN
    -- Sees rows inserted earlier by the same statement, so a multi-row insert
    -- numbers its copies in turn. Concurrent inserts can pick the same number;
    -- the unique constraint rejects the second (under SERIALIZABLE, a retry).
    IF NEW.copy_number IS NULL THEN
        SELECT coalesce(max(c.copy_number), 0) + 1 INTO NEW.copy_number
        FROM 個別資料 AS c
        WHERE
            c.体現形_id IS NOT DISTINCT FROM NEW.体現形_id
            AND c.doujinshi_id IS NOT DISTINCT FROM NEW.doujinshi_id;
    END IF;
    RETURN NEW;
END;
$$;

COMMENT ON FUNCTION assign_個別資料_copy_number() IS
'Assigns the next copy number within the same 体現形 or doujinshi when an insert gives none';

CREATE TRIGGER assign_個別資料_copy_number BEFORE INSERT ON 個別資料
FOR EACH ROW EXECUTE FUNCTION assign_個別資料_copy_number();

-- Trigger functions resolve names in public only, never in a caller's schema.
ALTER FUNCTION update_modified_at() SET search_path = public, pg_temp;

--
-- Declared dependencies (ADR-006 §1). A table comment lists each non-key
-- functional dependency as an FD: line and each cross-table rule kept by a
-- trigger (the 3NF fallback) as a 3NF: line; the schema tests check them.
-- COMMENT replaces, so each restates the earlier text.
--

COMMENT ON TABLE 統制語 IS
'A term in one vocabulary; its label is unique within that vocabulary (NDL: 統制語)
FD: vocabulary_id -> role';

COMMENT ON TABLE 体現形_シリーズ IS
'A row: this シリーズ is printed on the 体現形. No row: none is. Change a シリーズ by UPDATE, '
'not delete and insert (ADR-006)
3NF: 体現形_シリーズ.シリーズ_id -> シリーズ.出版社_id = 体現形.出版社_id';

COMMENT ON TABLE 体現形_結合商標 IS
'The mark this 体現形 bears, when recorded: one of its シリーズ''s, or with no シリーズ one of '
'its 出版社''s (ADR-006)
3NF: 体現形_結合商標.結合商標_id -> 結合商標.シリーズ_id = 体現形_シリーズ.シリーズ_id
3NF: 体現形_結合商標.結合商標_id -> 結合商標.出版社_id = 体現形.出版社_id (体現形 with no シリーズ)';
