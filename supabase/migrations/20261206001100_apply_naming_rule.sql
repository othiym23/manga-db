-- Apply the ADR-008 naming rule (change apply-naming-rule): every identifier is
-- all English or all Japanese, and every Japanese word has a sourced glossary
-- row. Restores 連載状況 with Japanese values and drops its label table;
-- renames mixed and romanized names; keeps 紙単行本 and 電子単行本 to 単行本
-- and adds the carrier views 体現形_冊子 and 体現形_オンライン資料. Views and
-- constraints follow renames by OID; function bodies, view output column names,
-- derived object names and comments do not, so they are handled here.

--
-- 1. 連載状況
--

ALTER TYPE serialization_status RENAME VALUE 'ongoing' TO '連載中';
ALTER TYPE serialization_status RENAME VALUE 'completed' TO '完結';
ALTER TYPE serialization_status RENAME VALUE 'cancelled' TO '打ち切り';
ALTER TYPE serialization_status RENAME VALUE 'hiatus' TO '休載';
ALTER TYPE serialization_status RENAME TO 連載状況;
ALTER TABLE 著作 RENAME COLUMN serialization_status TO 連載状況;
DROP TABLE serialization_status_label;

COMMENT ON TYPE 連載状況 IS
'Whether a 著作 is still being serialized: 連載中, 完結, 打ち切り or 休載, words in '
'established publisher and dictionary usage (ADR-008 §3)';

--
-- 2. Tables, their columns, and the names derived from them
--

ALTER TABLE 小売店_section RENAME TO 小売店_売場;
ALTER TABLE 小売店_売場 RENAME CONSTRAINT 小売店_section_display_order_key TO 小売店_売場_display_order_key;
ALTER TABLE 小売店_売場 RENAME CONSTRAINT 小売店_section_floor_label_check TO 小売店_売場_floor_label_check;
ALTER TABLE 小売店_売場 RENAME CONSTRAINT 小売店_section_name_check TO 小売店_売場_name_check;
ALTER TABLE 小売店_売場 RENAME CONSTRAINT 小売店_section_natural_key TO 小売店_売場_natural_key;
ALTER TABLE 小売店_売場 RENAME CONSTRAINT 小売店_section_pkey TO 小売店_売場_pkey;
ALTER TABLE 小売店_売場 RENAME CONSTRAINT 小売店_section_小売店_id_fkey TO 小売店_売場_小売店_id_fkey;
ALTER SEQUENCE 小売店_section_id_seq RENAME TO 小売店_売場_id_seq;
ALTER TRIGGER set_小売店_section_modified_at ON 小売店_売場 RENAME TO set_小売店_売場_modified_at;

ALTER TABLE section_シリーズ RENAME TO 売場_シリーズ;
ALTER TABLE 売場_シリーズ RENAME COLUMN section_id TO 売場_id;
ALTER TABLE 売場_シリーズ RENAME CONSTRAINT section_シリーズ_pkey TO 売場_シリーズ_pkey;
ALTER TABLE 売場_シリーズ RENAME CONSTRAINT section_シリーズ_section_id_fkey TO 売場_シリーズ_売場_id_fkey;
ALTER TABLE 売場_シリーズ RENAME CONSTRAINT section_シリーズ_シリーズ_id_fkey TO 売場_シリーズ_シリーズ_id_fkey;
ALTER INDEX section_シリーズ_シリーズ_id_idx RENAME TO 売場_シリーズ_シリーズ_id_idx;
ALTER TRIGGER set_section_シリーズ_modified_at ON 売場_シリーズ RENAME TO set_売場_シリーズ_modified_at;

ALTER TABLE section_統制語 RENAME TO 売場_統制語;
ALTER TABLE 売場_統制語 RENAME COLUMN section_id TO 売場_id;
ALTER TABLE 売場_統制語 RENAME CONSTRAINT section_統制語_pkey TO 売場_統制語_pkey;
ALTER TABLE 売場_統制語 RENAME CONSTRAINT section_統制語_role_check TO 売場_統制語_role_check;
ALTER TABLE 売場_統制語 RENAME CONSTRAINT section_統制語_section_id_fkey TO 売場_統制語_売場_id_fkey;
ALTER TABLE 売場_統制語 RENAME CONSTRAINT section_統制語_統制語_id_role_fkey TO 売場_統制語_統制語_id_role_fkey;
ALTER INDEX section_統制語_統制語_id_role_idx RENAME TO 売場_統制語_統制語_id_role_idx;
ALTER TRIGGER set_section_統制語_modified_at ON 売場_統制語 RENAME TO set_売場_統制語_modified_at;

ALTER TABLE 体現形_シリーズ_review RENAME TO 体現形_シリーズ_未確認;
ALTER TABLE 体現形_シリーズ_未確認 RENAME CONSTRAINT 体現形_シリーズ_review_pkey TO 体現形_シリーズ_未確認_pkey;
ALTER TABLE 体現形_シリーズ_未確認 RENAME CONSTRAINT 体現形_シリーズ_review_体現形_id_fkey TO 体現形_シリーズ_未確認_体現形_id_fkey;
ALTER TRIGGER set_体現形_シリーズ_review_modified_at ON 体現形_シリーズ_未確認 RENAME TO set_体現形_シリーズ_未確認_modified_at;

ALTER TABLE doujinshi RENAME TO 同人誌;
ALTER TABLE 同人誌 RENAME CONSTRAINT doujinshi_pkey TO 同人誌_pkey;
ALTER TABLE 同人誌 RENAME CONSTRAINT doujinshi_event_name_fkey TO 同人誌_event_name_fkey;
ALTER TABLE 同人誌 RENAME CONSTRAINT doujinshi_著作_id_fkey TO 同人誌_著作_id_fkey;
ALTER INDEX doujinshi_event_name_idx RENAME TO 同人誌_event_name_idx;
ALTER INDEX doujinshi_著作_id_idx RENAME TO 同人誌_著作_id_idx;
ALTER SEQUENCE doujinshi_id_seq RENAME TO 同人誌_id_seq;
ALTER TRIGGER set_doujinshi_modified_at ON 同人誌 RENAME TO set_同人誌_modified_at;

ALTER TABLE doujinshi_creator RENAME TO 同人誌_関連;
ALTER TABLE 同人誌_関連 RENAME COLUMN doujinshi_id TO 同人誌_id;
ALTER TABLE 同人誌_関連 RENAME CONSTRAINT doujinshi_creator_pkey TO 同人誌_関連_pkey;
ALTER TABLE 同人誌_関連 RENAME CONSTRAINT doujinshi_creator_credited_name_check TO 同人誌_関連_credited_name_check;
ALTER TABLE 同人誌_関連 RENAME CONSTRAINT doujinshi_creator_doujinshi_id_fkey TO 同人誌_関連_同人誌_id_fkey;
ALTER TABLE 同人誌_関連 RENAME CONSTRAINT doujinshi_creator_個人_id_fkey TO 同人誌_関連_個人_id_fkey;
ALTER INDEX doujinshi_creator_個人_id_idx RENAME TO 同人誌_関連_個人_id_idx;
ALTER TRIGGER set_doujinshi_creator_modified_at ON 同人誌_関連 RENAME TO set_同人誌_関連_modified_at;

ALTER TABLE doujinshi_covers RENAME TO 同人誌_書影;
ALTER TABLE 同人誌_書影 RENAME COLUMN doujinshi_id TO 同人誌_id;
ALTER TABLE 同人誌_書影 RENAME CONSTRAINT doujinshi_covers_pkey TO 同人誌_書影_pkey;
ALTER TABLE 同人誌_書影 RENAME CONSTRAINT doujinshi_covers_doujinshi_id_fkey TO 同人誌_書影_同人誌_id_fkey;
ALTER TABLE 同人誌_書影 RENAME CONSTRAINT doujinshi_covers_image_mime_check TO 同人誌_書影_image_mime_check;
ALTER TABLE 同人誌_書影 RENAME CONSTRAINT doujinshi_covers_image_path_key TO 同人誌_書影_image_path_key;
ALTER INDEX doujinshi_covers_doujinshi_id_idx RENAME TO 同人誌_書影_同人誌_id_idx;
ALTER INDEX doujinshi_covers_one_main_idx RENAME TO 同人誌_書影_one_main_idx;
ALTER SEQUENCE doujinshi_covers_id_seq RENAME TO 同人誌_書影_id_seq;
ALTER TRIGGER set_doujinshi_covers_modified_at ON 同人誌_書影 RENAME TO set_同人誌_書影_modified_at;

ALTER TABLE 個別資料 RENAME COLUMN doujinshi_id TO 同人誌_id;
ALTER TABLE 個別資料 RENAME CONSTRAINT 個別資料_doujinshi_id_fkey TO 個別資料_同人誌_id_fkey;
ALTER INDEX 個別資料_doujinshi_id_idx RENAME TO 個別資料_同人誌_id_idx;

ALTER TABLE 個人 RENAME COLUMN namae_romaji TO 優先名称_ローマ字読み形;

ALTER TABLE 体現形 RENAME COLUMN 書籍jan TO "書籍JANコード";
ALTER TABLE 体現形 RENAME CONSTRAINT 体現形_書籍jan_check TO "体現形_書籍JANコード_check";

ALTER TABLE publisher_relationships RENAME COLUMN related_出版社_id TO 関連先_出版社_id;
ALTER TABLE publisher_relationships
RENAME CONSTRAINT publisher_relationships_related_出版社_id_fkey
TO publisher_relationships_関連先_出版社_id_fkey;
ALTER INDEX publisher_relationships_related_出版社_id_idx
RENAME TO publisher_relationships_関連先_出版社_id_idx;

ALTER TABLE 内容細目 RENAME COLUMN contents_type_統制語_id TO 種別_統制語_id;
ALTER TABLE 内容細目
RENAME CONSTRAINT 内容細目_contents_type_統制語_id_contents_type_role_fkey
TO 内容細目_種別_統制語_id_contents_type_role_fkey;
ALTER INDEX 内容細目_contents_type_統制語_id_idx RENAME TO 内容細目_種別_統制語_id_idx;

--
-- 3. Types and enum values
--

ALTER TYPE 付与_source RENAME VALUE 'owner' TO '所有者';
ALTER TYPE 付与_source RENAME VALUE 'import' TO '取込';
ALTER TYPE 付与_source RENAME TO 付与_出所;
ALTER TYPE 関連_level RENAME TO 関連_実体;
ALTER TYPE vocabulary_role RENAME VALUE 'contents_type' TO '内容細目_種別';
ALTER TYPE edition_type RENAME VALUE 'magazine' TO '雑誌';
ALTER TYPE edition_type RENAME VALUE 'omnibus' TO '合本';
ALTER TYPE edition_type RENAME VALUE 'anthology' TO 'アンソロジー';
ALTER TYPE edition_type RENAME VALUE 'kanzenban' TO '完全版';
ALTER TYPE edition_type RENAME VALUE 'tankoubon' TO '単行本';
ALTER TYPE edition_type RENAME VALUE 'bunkoban' TO '文庫版';
ALTER TYPE edition_type RENAME VALUE 'aizouban' TO '愛蔵版';
ALTER TYPE edition_type RENAME VALUE 'wideban' TO 'ワイド版';
ALTER TYPE edition_type RENAME VALUE 'copybon' TO 'コピー本';
ALTER TYPE edition_type RENAME VALUE 'shinsoban' TO '新装版';
ALTER TYPE edition_type RENAME VALUE 'chapbook' TO '小冊子';

--
-- 4. Views: names, then output columns that kept an old name
--

ALTER VIEW run_所持 RENAME TO edition_run_holdings;
ALTER VIEW edition_run_holdings RENAME COLUMN 所持 TO 所蔵;
ALTER VIEW unknown_関連 RENAME TO 関連_不明;
ALTER VIEW シリーズ_review_queue RENAME TO 体現形_シリーズ_未確認_一覧;
ALTER VIEW 付与_applied RENAME TO 付与_実効;
ALTER VIEW 体現形_effective_結合商標 RENAME TO 体現形_実効_結合商標;
ALTER VIEW 体現形_summary RENAME TO 体現形_一覧;
ALTER VIEW 個人_works RENAME TO 個人_巻;
ALTER VIEW 巻_effective_統制語 RENAME TO 巻_実効_統制語;
ALTER VIEW 著作_effective_統制語 RENAME TO 著作_実効_統制語;

ALTER VIEW 体現形_一覧 RENAME COLUMN 著作_title TO 著作の優先タイトル;
ALTER VIEW 体現形_シリーズ_未確認_一覧 RENAME COLUMN 著作_title TO 著作の優先タイトル;
ALTER VIEW purchase_list RENAME COLUMN 著作_title TO 著作の優先タイトル;
ALTER VIEW purchase_list_terms RENAME COLUMN 著作_title TO 著作の優先タイトル;
ALTER VIEW section_purchase_list RENAME COLUMN 著作_title TO 著作の優先タイトル;
ALTER VIEW 紙単行本 RENAME COLUMN 著作_title TO 著作の優先タイトル;
ALTER VIEW 電子単行本 RENAME COLUMN 著作_title TO 著作の優先タイトル;
ALTER VIEW content_gaps RENAME COLUMN contents_unknown_巻 TO 内容細目_不明_巻;

-- 紙単行本 and 電子単行本: the trade terms for a 単行本 in paper and its digital
-- edition, so they keep to 単行本. The carrier views list every release.
CREATE OR REPLACE VIEW 紙単行本 WITH (security_invoker = true) AS
SELECT * FROM 体現形_一覧
WHERE キャリア種別 = '冊子' AND edition_type = '単行本';

CREATE OR REPLACE VIEW 電子単行本 WITH (security_invoker = true) AS
SELECT * FROM 体現形_一覧
WHERE キャリア種別 = 'オンライン資料' AND edition_type = '単行本';

CREATE VIEW 体現形_冊子 WITH (security_invoker = true) AS
SELECT * FROM 体現形_一覧
WHERE キャリア種別 = '冊子';

CREATE VIEW 体現形_オンライン資料 WITH (security_invoker = true) AS
SELECT * FROM 体現形_一覧
WHERE キャリア種別 = 'オンライン資料';

COMMENT ON VIEW 紙単行本 IS
'体現形 of a 単行本 巻 whose キャリア種別 is 冊子: the paper 単行本 (trade usage)';
COMMENT ON VIEW 電子単行本 IS
'体現形 of a 単行本 巻 whose キャリア種別 is オンライン資料: the digital edition of a 単行本, '
'as against 分冊版 and 単話 releases (trade usage)';
COMMENT ON VIEW 体現形_冊子 IS
'Every 体現形 whose キャリア種別 is 冊子, of any edition type';
COMMENT ON VIEW 体現形_オンライン資料 IS
'Every 体現形 whose キャリア種別 is オンライン資料, of any edition type, downloaded or access-only';

--
-- 5. Functions and their triggers. Bodies are stored as text, so every body
-- that names a renamed object or value is recreated after the rename.
--

ALTER FUNCTION assert_体現形_シリーズ_rules(integer) RENAME TO 体現形_シリーズ_規則_検査;
ALTER FUNCTION assign_個別資料_copy_number() RENAME TO 個別資料_番号_付与;
ALTER FUNCTION check_シリーズ_出版社() RENAME TO シリーズ_出版社_検査;
ALTER FUNCTION check_体現形_シリーズ() RENAME TO 体現形_シリーズ_検査;
ALTER FUNCTION check_体現形_シリーズ_delete() RENAME TO 体現形_シリーズ_削除_検査;
ALTER FUNCTION check_体現形_シリーズ_review() RENAME TO 体現形_シリーズ_未確認_検査;
ALTER FUNCTION check_体現形_出版社() RENAME TO 体現形_出版社_検査;
ALTER FUNCTION check_体現形_結合商標() RENAME TO 体現形_結合商標_検査;
ALTER FUNCTION check_結合商標_owner() RENAME TO 結合商標_帰属_検査;
ALTER FUNCTION check_統制語_counts_as_content() RENAME TO 統制語_検査;
ALTER FUNCTION fill_内容細目() RENAME TO 内容細目_補完;
ALTER FUNCTION normalize_体現形_isbn() RENAME TO 体現形_isbn_正規化;

ALTER TRIGGER assign_個別資料_copy_number ON 個別資料 RENAME TO 個別資料_番号_付与;
ALTER TRIGGER check_シリーズ_出版社 ON シリーズ RENAME TO シリーズ_出版社_検査;
ALTER TRIGGER check_体現形_シリーズ ON 体現形_シリーズ RENAME TO 体現形_シリーズ_検査;
ALTER TRIGGER check_体現形_シリーズ_delete ON 体現形_シリーズ RENAME TO 体現形_シリーズ_削除_検査;
ALTER TRIGGER check_体現形_シリーズ_review ON 体現形_シリーズ_未確認
RENAME TO 体現形_シリーズ_未確認_検査;
ALTER TRIGGER check_体現形_出版社 ON 体現形 RENAME TO 体現形_出版社_検査;
ALTER TRIGGER check_体現形_結合商標 ON 体現形_結合商標 RENAME TO 体現形_結合商標_検査;
ALTER TRIGGER check_結合商標_owner ON 結合商標 RENAME TO 結合商標_帰属_検査;
ALTER TRIGGER check_統制語_counts_as_content ON 統制語 RENAME TO 統制語_検査;
ALTER TRIGGER fill_内容細目 ON 内容細目 RENAME TO 内容細目_補完;
ALTER TRIGGER normalize_体現形_isbn ON 体現形 RENAME TO 体現形_isbn_正規化;

-- A constraint trigger also has a pg_constraint row, which ALTER TRIGGER does
-- not rename; SET CONSTRAINTS uses that name.
ALTER TABLE 体現形_シリーズ RENAME CONSTRAINT check_体現形_シリーズ TO 体現形_シリーズ_検査;
ALTER TABLE 体現形_シリーズ_未確認 RENAME CONSTRAINT check_体現形_シリーズ_review TO 体現形_シリーズ_未確認_検査;
ALTER TABLE 体現形_結合商標 RENAME CONSTRAINT check_体現形_結合商標 TO 体現形_結合商標_検査;
ALTER TABLE 体現形 RENAME CONSTRAINT check_体現形_出版社 TO 体現形_出版社_検査;
ALTER TABLE シリーズ RENAME CONSTRAINT check_シリーズ_出版社 TO シリーズ_出版社_検査;
ALTER TABLE 結合商標 RENAME CONSTRAINT check_結合商標_owner TO 結合商標_帰属_検査;
ALTER TABLE 統制語 RENAME CONSTRAINT check_統制語_counts_as_content TO 統制語_検査;


CREATE OR REPLACE FUNCTION 体現形_シリーズ_規則_検査(target integer)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    pub integer;
    member_series integer;
    member_pub integer;
    is_member boolean;
    mark_series integer;
    mark_pub integer;
BEGIN
    -- Row locks make a concurrent writer of any row read here wait, then
    -- re-check against committed state. The 体現形 row is locked FOR NO KEY
    -- UPDATE so two side-table writes for one 体現形 also serialize.
    SELECT t.出版社_id INTO pub FROM 体現形 AS t WHERE t.id = target FOR NO KEY UPDATE;
    IF NOT FOUND THEN
        -- Fail closed: a rule that cannot see its 体現形 must not pass.
        RAISE EXCEPTION 'シリーズ rules: 体現形 % not found', target
            USING ERRCODE = '23514';
    END IF;

    SELECT m.シリーズ_id, s.出版社_id
    INTO member_series, member_pub
    FROM 体現形_シリーズ AS m
    INNER JOIN シリーズ AS s ON m.シリーズ_id = s.id
    WHERE m.体現形_id = target
    FOR SHARE OF s;
    is_member := FOUND;

    IF is_member AND member_pub <> pub THEN
        RAISE EXCEPTION
            'シリーズ membership: シリーズ % belongs to 出版社 %, but 体現形 % links to 出版社 %',
            member_series, member_pub, target, pub
            USING ERRCODE = '23514';
    END IF;

    IF is_member AND EXISTS (SELECT 1 FROM 体現形_シリーズ_未確認 AS r WHERE r.体現形_id = target) THEN
        RAISE EXCEPTION
            'シリーズ review: 体現形 % cannot be both a シリーズ member and awaiting シリーズ review',
            target
            USING ERRCODE = '23514';
    END IF;

    SELECT k.シリーズ_id, k.出版社_id
    INTO mark_series, mark_pub
    FROM 体現形_結合商標 AS r
    INNER JOIN 結合商標 AS k ON r.結合商標_id = k.id
    WHERE r.体現形_id = target
    FOR SHARE OF k;
    IF FOUND THEN
        IF is_member AND mark_series IS DISTINCT FROM member_series THEN
            RAISE EXCEPTION
                'recorded mark: the mark of 体現形 % must belong to its シリーズ %',
                target, member_series
                USING ERRCODE = '23514';
        ELSIF NOT is_member AND mark_pub IS DISTINCT FROM pub THEN
            RAISE EXCEPTION
                'recorded mark: 体現形 % has no シリーズ, so its mark must belong to its 出版社 %',
                target, pub
                USING ERRCODE = '23514';
        END IF;
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION 個別資料_番号_付与()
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
            AND c.同人誌_id IS NOT DISTINCT FROM NEW.同人誌_id;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION 体現形_シリーズ_未確認_検査()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM 体現形 AS t WHERE t.id = NEW.体現形_id) THEN
        PERFORM 体現形_シリーズ_規則_検査(NEW.体現形_id);
    END IF;
    RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION 統制語_検査()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.counts_as_content AND EXISTS (
        SELECT 1 FROM 内容細目 AS e
        WHERE e.種別_統制語_id = NEW.id AND e.title IS NULL
    ) THEN
        RAISE EXCEPTION
            'contents type %: untitled extras use it, so it cannot count as content; title them first',
            NEW.label
            USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION duplicate_content(体現形_id integer)
RETURNS TABLE (
    内容細目_id integer,
    already_owned boolean
)
LANGUAGE sql
STABLE
AS $$
    WITH scanned AS (
        SELECT
            t.巻_id,
            h.language
        FROM 体現形 AS t
        INNER JOIN 巻 AS k ON t.巻_id = k.id
        INNER JOIN 表現形 AS h ON k.表現形_id = h.id
        WHERE t.id = duplicate_content.体現形_id
    ),

    -- Entries of 巻 in the scanned language with an owned copy of some other
    -- 体現形: copies of the scanned 体現形 itself never count.
    owned AS (
        SELECT
            e.著作_id,
            e.chapter_range,
            e.種別_統制語_id,
            e.title,
            u.counts_as_content
        FROM 内容細目 AS e
        INNER JOIN 巻 AS k ON e.巻_id = k.id
        INNER JOIN 表現形 AS h ON k.表現形_id = h.id
        INNER JOIN scanned AS s ON h.language = s.language
        LEFT JOIN 統制語 AS u ON e.種別_統制語_id = u.id
        WHERE EXISTS (
            SELECT 1
            FROM 体現形 AS t
            INNER JOIN 個別資料 AS c ON t.id = c.体現形_id
            WHERE
                t.巻_id = k.id
                AND t.id <> duplicate_content.体現形_id
                AND c.status IN ('purchased', 'shelved', 'boxed', 'stored')
        )
    )

    SELECT
        e.id,
        CASE
            WHEN e.chapter_range IS NOT NULL THEN coalesce(
                (SELECT range_agg(o.chapter_range) FROM owned AS o WHERE o.著作_id = e.著作_id)
                @> e.chapter_range,
                false
            )
            WHEN e.種別_統制語_id IS NOT NULL THEN
                CASE WHEN u.counts_as_content THEN EXISTS (
                    SELECT 1 FROM owned AS o
                    WHERE o.counts_as_content AND o.著作_id = e.著作_id AND o.title = e.title
                ) END
            ELSE EXISTS (
                SELECT 1 FROM owned AS o
                WHERE
                    o.chapter_range IS NULL AND o.種別_統制語_id IS NULL
                    AND o.著作_id = e.著作_id
            )
        END
    FROM scanned AS s
    INNER JOIN 内容細目 AS e ON s.巻_id = e.巻_id
    LEFT JOIN 統制語 AS u ON e.種別_統制語_id = u.id
    ORDER BY e.position
$$;

CREATE OR REPLACE FUNCTION 内容細目_補完()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    -- A chapter range or an extra belongs to the 巻's own 著作 unless given.
    IF NEW.著作_id IS NULL AND (
        NEW.first_chapter IS NOT NULL
        OR NEW.last_chapter IS NOT NULL
        OR NEW.種別_統制語_id IS NOT NULL
    ) THEN
        SELECT h.著作_id INTO NEW.著作_id
        FROM 巻 AS k
        INNER JOIN 表現形 AS h ON k.表現形_id = h.id
        WHERE k.id = NEW.巻_id;
    END IF;

    IF NEW.種別_統制語_id IS NOT NULL AND NEW.title IS NULL AND EXISTS (
        SELECT 1 FROM 統制語 AS u
        WHERE u.id = NEW.種別_統制語_id AND u.counts_as_content
    ) THEN
        RAISE EXCEPTION 'contents entry: an extra whose type counts as content needs a title'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

DROP FUNCTION isbn_lookup(text);

CREATE FUNCTION isbn_lookup(isbn text)
RETURNS TABLE (
    体現形_id integer,
    normalized_isbn text,
    巻_id integer,
    巻次 text,
    版表示 text,
    edition_type edition_type,
    表現形_id integer,
    language language,
    著作_id integer,
    著作の優先タイトル text,
    シリーズ text,
    シリーズ内番号 text,
    出版社 text,
    出版者 text,
    キャリア種別 キャリア種別,
    成年コミック boolean,
    個別資料_id integer[],
    item_statuses item_status[]
)
LANGUAGE plpgsql
STABLE
AS $$
#variable_conflict use_column
DECLARE
    code text := isbn_normalize(isbn_lookup.isbn);
BEGIN
    IF code LIKE '192%' THEN
        RAISE EXCEPTION 'price barcode, not an ISBN: %', code
            USING
                ERRCODE = '22023',
                DETAIL = 'price_barcode',
                HINT = '上段のバーコードをスキャンしてください';
    END IF;
    IF NOT isbn13_is_valid(code) THEN
        RAISE EXCEPTION 'not a valid ISBN: %', isbn_lookup.isbn USING ERRCODE = '22023';
    END IF;
    RETURN QUERY
    SELECT
        s.体現形_id,
        s.isbn,
        s.巻_id,
        s.巻次::text,
        s.版表示,
        s.edition_type,
        s.表現形_id,
        s.language,
        s.著作_id,
        s.著作の優先タイトル,
        s.シリーズ,
        s.シリーズ内番号,
        s.出版社,
        s.出版者,
        s.キャリア種別,
        s.成年コミック,
        coalesce(array_agg(c.id ORDER BY c.id) FILTER (WHERE c.id IS NOT NULL), '{}'),
        coalesce(array_agg(c.status ORDER BY c.id) FILTER (WHERE c.id IS NOT NULL), '{}')
    FROM 体現形_一覧 AS s
    LEFT JOIN 個別資料 AS c ON s.体現形_id = c.体現形_id
    WHERE s.isbn = code
    GROUP BY
        s.体現形_id, s.isbn, s.巻_id, s.巻次, s.版表示, s.edition_type, s.表現形_id, s.language,
        s.著作_id, s.著作の優先タイトル, s.シリーズ, s.シリーズ内番号, s.出版社, s.出版者, s.キャリア種別,
        s.成年コミック;
END;
$$;


CREATE OR REPLACE FUNCTION シリーズ_出版社_検査()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM 体現形_シリーズ_規則_検査(m.体現形_id)
    FROM 体現形_シリーズ AS m
    WHERE m.シリーズ_id = NEW.id;
    RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION 体現形_シリーズ_検査()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM 体現形 AS t WHERE t.id = NEW.体現形_id) THEN
        PERFORM 体現形_シリーズ_規則_検査(NEW.体現形_id);
    END IF;
    IF TG_OP = 'UPDATE' AND OLD.体現形_id <> NEW.体現形_id
        AND EXISTS (SELECT 1 FROM 体現形 AS t WHERE t.id = OLD.体現形_id) THEN
        PERFORM 体現形_シリーズ_規則_検査(OLD.体現形_id);
    END IF;
    RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION 体現形_出版社_検査()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM 体現形 AS t WHERE t.id = NEW.id) THEN
        PERFORM 体現形_シリーズ_規則_検査(NEW.id);
    END IF;
    RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION 体現形_結合商標_検査()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM 体現形 AS t WHERE t.id = NEW.体現形_id) THEN
        PERFORM 体現形_シリーズ_規則_検査(NEW.体現形_id);
    END IF;
    IF TG_OP = 'UPDATE' AND OLD.体現形_id <> NEW.体現形_id
        AND EXISTS (SELECT 1 FROM 体現形 AS t WHERE t.id = OLD.体現形_id) THEN
        PERFORM 体現形_シリーズ_規則_検査(OLD.体現形_id);
    END IF;
    RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION 結合商標_帰属_検査()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM 体現形_シリーズ_規則_検査(r.体現形_id)
    FROM 体現形_結合商標 AS r
    WHERE r.結合商標_id = NEW.id;
    RETURN NULL;
END;
$$;

-- CREATE OR REPLACE resets these; restore them as migration 20261206000600 set them.
ALTER FUNCTION 体現形_シリーズ_規則_検査(integer) SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION 個別資料_番号_付与() SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION シリーズ_出版社_検査() SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION 体現形_シリーズ_検査() SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION 体現形_シリーズ_削除_検査() SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION 体現形_シリーズ_未確認_検査() SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION 体現形_出版社_検査() SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION 体現形_結合商標_検査() SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION 結合商標_帰属_検査() SECURITY DEFINER SET search_path = public, pg_temp;

COMMENT ON FUNCTION isbn_lookup(text) IS
'Normalizes a scanned or typed ISBN and returns the matching 体現形 with its 版表示 and its '
'巻, 表現形 and 著作 ids: one row per 体現形, its 個別資料 as arrays (個別資料_id, '
'item_statuses; empty when none). A 192… code raises 22023 with DETAIL price_barcode; any '
'other invalid input raises 22023; NULL returns no rows';

--
-- 6. Comments that named an old identifier
--

COMMENT ON FUNCTION 個別資料_番号_付与() IS
'Assigns the next copy number within the same 体現形 or 同人誌 when an insert gives none';
COMMENT ON COLUMN 内容細目.著作_id IS
'Whole work: the 著作 contained. Chapter range or extra: defaults to the 巻''s 著作 (内容細目_補完)';
COMMENT ON COLUMN 内容細目.title IS
'Extra: as printed, or descriptive. Extras match across editions by (著作_id, title) within '
'one language. Required unless the contents type is apparatus (内容細目_補完)';
COMMENT ON COLUMN 内容細目.contents_type_role IS
'Always 内容細目_種別: with the composite FK, admits only 統制語 of that role. A constant '
'(generated) discriminator, owner-approved (ADR-006 §7; 2026-12-05: declarative constraints '
'over triggers); not an FD: line, as the harness cannot express an empty determinant';
COMMENT ON COLUMN 体現形.isbn IS
'ISBN-13 only, normalized on write by 体現形_isbn_正規化(); ISBN-10 is converted';
COMMENT ON TABLE 個別資料 IS 'One owned or wanted copy of a 体現形 or a 同人誌';
COMMENT ON COLUMN 個別資料.copy_number IS
'1, 2, … within the 体現形 or 同人誌; assigned on insert when not given';
COMMENT ON VIEW contents_unknown IS
'Owned 巻 with no contents entries: their contents are unknown, not missing; coverage falls '
'back to edition_run_holdings for them (spec catalog/contents)';
COMMENT ON TABLE 同人誌_書影 IS
'A 同人誌''s cover images in Storage, as 書影 for 体現形; at most one is the main cover';
COMMENT ON VIEW due_discovery_source IS
'Routine discovery''s source list: enabled sources of 表現形 whose 著作 is not 完結 or 打ち切り, '
'least recently checked first (spec catalog/discovery-bookkeeping)';
COMMENT ON TABLE シリーズ_統制語 IS
'A シリーズ''s default terms, of any role. Applied when queried (著作_実効_統制語), never copied '
'into 付与';
COMMENT ON VIEW 付与_実効 IS
'The 付与 in force per term and target: where the 所有者 and a 取込 both assign a term to the '
'same target, only the 所有者 row, inclusion or exclusion, counts (spec catalog/classification)';
COMMENT ON VIEW 著作_実効_統制語 IS
'A 著作''s effective terms: (defaults of every シリーズ of its 体現形 ∪ direct inclusions) − '
'direct exclusions, with the 所有者 付与 deciding over a 取込 (付与_実効). One row per term and '
'origin: inherited rows name their シリーズ, so a term inherited from two シリーズ, or both '
'inherited and direct, has several rows (spec catalog/classification)';
COMMENT ON VIEW 巻_実効_統制語 IS
'A 巻''s effective terms: its 著作''s effective terms ∪ the 巻''s inclusions − the 巻''s '
'exclusions, 所有者 over 取込. Terms from the 著作 keep the 著作''s origin; direct means '
'assigned to the 著作 or to the 巻 (spec catalog/classification)';
COMMENT ON VIEW edition_run_holdings IS
'Per run: 既刊 (stored) and 所蔵, derived from 個別資料 in an owned status';
COMMENT ON COLUMN 売場_統制語.role IS
'Always its term''s role: a discriminator column under the composite FK to 統制語 (id, role), '
'which cascades a role change here, where the CHECK rejects 内容細目_種別. Declarative, so '
'race-free under any isolation level (ADR-006 §7; owner decision 2026-12-05)';
COMMENT ON COLUMN story_creator.level IS
'Always 著作: with the composite FK, admits only 著作-level designators. A constant (generated) '
'discriminator, as 内容細目.contents_type_role; owner-approved 2026-12-05 (ADR-006 §7)';
COMMENT ON TABLE 付属・付加 IS
'関連先_体現形_id was issued with 記述対象_体現形_id, with no relationship between their '
'contents: a bonus such as a shop 小冊子 (NCR2018 付録C.1 #C.1.3.4 付属・付加 (体現形)). The '
'bonus is its own 巻 in a 小冊子 run, with its own 個別資料, so it never counts toward the main '
'run''s 所蔵';
COMMENT ON CONSTRAINT 個別資料_target_check ON 個別資料 IS
'Exclusive FK: a copy is of a commercial 体現形 or of a 同人誌, never both or neither (ADR-001 §4)';
COMMENT ON CONSTRAINT 個別資料_natural_key ON 個別資料 IS
'Natural key: the copy number within its 体現形 or 同人誌 (the exclusive pair) (ADR-006 §2)';
COMMENT ON TABLE magazine_details IS
'A row: this 著作 is a magazine, whose issues are 巻 of edition_type 雑誌. No discriminator column '
'on 著作 (ADR-001 §14, §16). Its audience is a 対象利用者 term (付与)';
COMMENT ON VIEW content_gaps IS
'Per (著作, language) with any entry in that language, or an owned 巻 of unknown contents: '
'missing_chapters = range_agg of the 著作''s chapter ranges in every 巻, any language, minus '
'owned_chapters in this language; missing_whole_works = {著作_id} when the 著作 is contained whole '
'in any 巻, any language, but not owned whole in this language; missing_extras = distinct titles of '
'the 著作''s unique-content extras in any 巻 of this language minus those owned in it (matched by '
'(著作_id, title) within one language: extras vary between translations, so a translated '
'edition''s extras are never compared with the original''s; owner decision 2026-12-05). '
'内容細目_不明_巻 lists the owned 巻 of this 著作 and language with no entries (contents_unknown): '
'while it is non-empty, the gaps are unverified, since those 巻 may hold the missing content. '
'Complete in a language = nothing missing and no contents-unknown 巻; 既刊 plays no part '
'(spec catalog/contents)';
