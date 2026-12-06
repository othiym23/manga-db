-- Collection model: 著作 → 表現形 → 巻 → 体現形 → 個別資料, with 出版社,
-- シリーズ and 結合商標 (spec catalog/collection-model; ADR-004, ADR-006).

--
-- Types
--

CREATE TYPE language AS ENUM (
    'rj',
    'en',
    'ja',
    'zh-tw',
    'zh-cn',
    'ko'
);

-- Publisher country, kept apart from language (ADR-001 §9).
CREATE TYPE territory AS ENUM (
    'jp',
    'us',
    'ca',
    'cn',
    'tw',
    'kr',
    'uk',
    'de',
    'es',
    'mx',
    'fr'
);

CREATE TYPE edition_type AS ENUM (
    'magazine',
    'omnibus',
    'anthology',
    'kanzenban',
    'tankoubon',
    'bunkoban',
    'aizouban',
    'wideban',
    'copybon',
    'shinsoban',
    '2-in-1',
    'chapbook'
);

CREATE TYPE item_status AS ENUM (
    'digital-only',
    'out of print',
    'pending',
    'research',
    'queued',
    'want',
    'in cart',
    'proxy request',
    'ordered',
    'purchased',
    'shelved',
    'boxed',
    'stored',
    'duplicate',
    'damaged'
);

CREATE TYPE read_status AS ENUM (
    'unread',
    'read in scanlation',
    'read licensed',
    'read in Japanese'
);

CREATE TYPE キャリア種別 AS ENUM (
    '冊子',
    'オンライン資料'
);

CREATE TYPE 連載状況 AS ENUM (
    '連載中',
    '完結',
    '打ち切り',
    '休載'
);

--
-- People and publishers
--

CREATE TABLE 個人 (
    id serial PRIMARY KEY,
    名前 text NOT NULL,
    名前カナ katakana_text NOT NULL,
    -- Romaji is validated in the application: pen names are too varied for a regex.
    namae_romaji text NOT NULL,
    circle_names text[],
    pseudonyms text[],
    mangadex_url text,
    mangaupdates_url text,
    x_url text,
    bluesky_url text,
    pixiv_url text,
    booth_url text,
    skeb_url text,
    linktree_url text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON COLUMN 個人.circle_names IS
'Opaque, searchable circle names; most circles have one or two members (ADR-001 §7)';
COMMENT ON COLUMN 個人.pseudonyms IS 'Other pen names, searchable (ADR-001 §7)';

CREATE TABLE 出版社 (
    id serial PRIMARY KEY,
    native_name text NOT NULL,
    english_name text NOT NULL,
    country territory NOT NULL DEFAULT 'jp',
    homepage_url text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE シリーズ (
    id serial PRIMARY KEY,
    出版社_id integer NOT NULL REFERENCES 出版社 (id) ON DELETE RESTRICT,
    name text NOT NULL,
    ヨミ katakana_text,
    homepage_url text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (出版社_id, name)
);

COMMENT ON TABLE シリーズ IS
'The publisher''s series printed on the volume (NCR2018 §2.10 シリーズ表示); '
'the trade''s レーベル, and labelled レーベル in the UI (ADR-004)';
COMMENT ON COLUMN シリーズ.name IS 'Name as printed on the spine';

CREATE TABLE 結合商標 (
    id serial PRIMARY KEY,
    シリーズ_id integer REFERENCES シリーズ (id) ON DELETE RESTRICT,
    出版社_id integer REFERENCES 出版社 (id) ON DELETE RESTRICT,
    image_path text NOT NULL,
    image_mime text NOT NULL CHECK (image_mime IN ('image/png', 'image/jpeg', 'image/svg+xml', 'image/webp')),
    description text,
    display_order integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT 結合商標_owner_check CHECK (num_nonnulls(シリーズ_id, 出版社_id) = 1)
);

CREATE INDEX 結合商標_シリーズ_id_idx ON 結合商標 (シリーズ_id);
CREATE INDEX 結合商標_出版社_id_idx ON 結合商標 (出版社_id);

COMMENT ON TABLE 結合商標 IS
'A mark: logo combined with the name, as printed (商標法 §2). Belongs to exactly one '
'シリーズ or one 出版社 (ADR-001 §4 exclusive FK). The image is a Storage path, not bytea';
COMMENT ON COLUMN 結合商標.display_order IS
'Lowest first: a 体現形 with no recorded mark shows its owner''s first mark';

--
-- Works, expressions, runs and volumes
--

CREATE TABLE 著作 (
    id serial PRIMARY KEY,
    title text NOT NULL,
    ヨミ katakana_text,
    連載状況 連載状況 NOT NULL DEFAULT '連載中',
    mangaupdates_url text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE 表現形 (
    id serial PRIMARY KEY,
    著作_id integer NOT NULL REFERENCES 著作 (id) ON DELETE RESTRICT,
    language language NOT NULL,
    is_original boolean NOT NULL DEFAULT false,
    title text,
    ヨミ katakana_text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX 表現形_著作_id_idx ON 表現形 (著作_id);
CREATE UNIQUE INDEX 表現形_one_original_idx ON 表現形 (著作_id) WHERE is_original;

COMMENT ON TABLE 表現形 IS
'One language realization of a 著作 (NCR2018 §0.3.1 表現形; ADR-004)';
COMMENT ON COLUMN 表現形.title IS 'Title in this language: the licensed title for a translation';

CREATE TABLE edition_run (
    表現形_id integer NOT NULL REFERENCES 表現形 (id) ON DELETE RESTRICT,
    edition_type edition_type NOT NULL,
    既刊 integer CHECK (既刊 >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (表現形_id, edition_type)
);

COMMENT ON TABLE edition_run IS
'A run: the 巻 of one 表現形 in one edition type (the tankōbon, the 文庫版, …)';
COMMENT ON COLUMN edition_run.既刊 IS 'Volumes published, maintained by hand or by discovery';

CREATE TABLE 巻 (
    id serial PRIMARY KEY,
    表現形_id integer NOT NULL,
    edition_type edition_type NOT NULL,
    巻次 text COLLATE natural_sort NOT NULL,
    title text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (表現形_id, edition_type) REFERENCES edition_run (表現形_id, edition_type) ON DELETE RESTRICT,
    UNIQUE (表現形_id, edition_type, 巻次)
);

COMMENT ON COLUMN 巻.巻次 IS 'Text, natural order: 25.2 sorts before 25.10 (ADR-001 §14)';

--
-- Products and copies
--

CREATE TABLE 体現形 (
    id serial PRIMARY KEY,
    巻_id integer NOT NULL REFERENCES 巻 (id) ON DELETE RESTRICT,
    キャリア種別 キャリア種別 NOT NULL,
    isbn text UNIQUE CHECK (isbn13_is_valid(isbn) AND isbn ~ '^97[89]'),
    書籍jan text CHECK (書籍jan ~ '^(192|491)[0-9]{10}$'),
    出版者 text,
    頒布者 text,
    出版社_id integer NOT NULL REFERENCES 出版社 (id) ON DELETE RESTRICT,
    成年コミック boolean NOT NULL DEFAULT false,
    publication_date date,
    release_date date,
    publisher_url text,
    amazon_url text,
    cdjapan_url text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX 体現形_巻_id_idx ON 体現形 (巻_id);
CREATE INDEX 体現形_出版社_id_idx ON 体現形 (出版社_id);

COMMENT ON COLUMN 体現形.isbn IS
'ISBN-13 only, normalized on write by normalize_体現形_isbn(); ISBN-10 is converted';
COMMENT ON COLUMN 体現形.書籍jan IS 'The second (price and classification) barcode (ADR-001 §12)';
COMMENT ON COLUMN 体現形.出版者 IS
'Publisher statement transcribed as printed (NCR2018 §2.5.3); independent of 出版社_id';
COMMENT ON COLUMN 体現形.頒布者 IS
'Distributor statement transcribed as printed (NCR2018 §2.6.3); independent of 出版社_id';
COMMENT ON COLUMN 体現形.出版社_id IS
'The house its シリーズ belongs to now, or, with no シリーズ, the house that publishes it now; '
'absorbed houses map to the absorbing one. Used for filtering; 出版者 keeps the printed name '
'(design: What 体現形.出版社_id means; ADR-001 §8)';
COMMENT ON COLUMN 体現形.成年コミック IS
'The 成年コミック mark is printed on the cover or obi; independent of any 対象利用者 term';

-- Variant covers; at most one is the main cover.
CREATE TABLE 書影 (
    id serial PRIMARY KEY,
    体現形_id integer NOT NULL REFERENCES 体現形 (id) ON DELETE RESTRICT,
    image_path text NOT NULL,
    image_mime text NOT NULL CHECK (image_mime IN ('image/png', 'image/jpeg', 'image/webp')),
    is_main boolean NOT NULL DEFAULT false,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX 書影_体現形_id_idx ON 書影 (体現形_id);
CREATE UNIQUE INDEX 書影_one_main_idx ON 書影 (体現形_id) WHERE is_main;

COMMENT ON COLUMN 書影.is_main IS
'The main cover. A flag here rather than a nullable reference on 体現形 (ADR-006)';

CREATE TABLE events (
    event_name text PRIMARY KEY,
    nicknames text[],
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

-- Separate from the 巻 → 体現形 chain (ADR-001 §4, §5). Carried over; the
-- deferred doujinshi domain (covers, creators) completes it.
CREATE TABLE doujinshi (
    id serial PRIMARY KEY,
    title text NOT NULL,
    著作_id integer REFERENCES 著作 (id) ON DELETE RESTRICT,
    event_name text REFERENCES events (event_name) ON DELETE RESTRICT,
    -- Free text: no unified rating system (ADR-001 §11).
    content_rating text,
    circle_name text,
    publication_date date,
    purchase_url text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX doujinshi_著作_id_idx ON doujinshi (著作_id);
CREATE INDEX doujinshi_event_name_idx ON doujinshi (event_name);

COMMENT ON COLUMN doujinshi.著作_id IS 'The 著作 this is a fanwork of, if any';

CREATE TABLE 個別資料 (
    id serial PRIMARY KEY,
    体現形_id integer REFERENCES 体現形 (id) ON DELETE RESTRICT,
    doujinshi_id integer REFERENCES doujinshi (id) ON DELETE RESTRICT,
    status item_status NOT NULL,
    read_status read_status NOT NULL DEFAULT 'unread',
    purchase_date timestamptz,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT 個別資料_target_check CHECK (num_nonnulls(体現形_id, doujinshi_id) = 1)
);

CREATE INDEX 個別資料_体現形_id_idx ON 個別資料 (体現形_id);
CREATE INDEX 個別資料_doujinshi_id_idx ON 個別資料 (doujinshi_id);

COMMENT ON TABLE 個別資料 IS 'One owned or wanted copy of a 体現形 or a doujinshi';
COMMENT ON CONSTRAINT 個別資料_target_check ON 個別資料 IS
'Exclusive FK: a copy is of a commercial 体現形 or of a doujinshi, never both or neither (ADR-001 §4)';

--
-- Side tables: relationships that may be absent (ADR-006)
--

CREATE TABLE 体現形_シリーズ (
    体現形_id integer PRIMARY KEY REFERENCES 体現形 (id) ON DELETE RESTRICT,
    シリーズ_id integer NOT NULL REFERENCES シリーズ (id) ON DELETE RESTRICT,
    シリーズ内番号 text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX 体現形_シリーズ_シリーズ_id_idx ON 体現形_シリーズ (シリーズ_id);

COMMENT ON TABLE 体現形_シリーズ IS
'A row: this シリーズ is printed on the 体現形. No row: none is. Change a シリーズ by UPDATE, '
'not delete and insert (ADR-006)';
COMMENT ON COLUMN 体現形_シリーズ.シリーズ内番号 IS 'Number within the シリーズ, as printed (e.g. N295-01)';

CREATE TABLE 体現形_シリーズ_review (
    体現形_id integer PRIMARY KEY REFERENCES 体現形 (id) ON DELETE RESTRICT,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE 体現形_シリーズ_review IS
'The owner does not yet know whether a シリーズ is printed on this 体現形 (ADR-006)';

CREATE TABLE 体現形_結合商標 (
    体現形_id integer PRIMARY KEY REFERENCES 体現形 (id) ON DELETE RESTRICT,
    結合商標_id integer NOT NULL REFERENCES 結合商標 (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX 体現形_結合商標_結合商標_id_idx ON 体現形_結合商標 (結合商標_id);

COMMENT ON TABLE 体現形_結合商標 IS
'The mark this 体現形 bears, when recorded: one of its シリーズ''s, or with no シリーズ one of '
'its 出版社''s (ADR-006)';

--
-- modified_at triggers
--

CREATE TRIGGER set_個人_modified_at BEFORE UPDATE ON 個人
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_出版社_modified_at BEFORE UPDATE ON 出版社
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_シリーズ_modified_at BEFORE UPDATE ON シリーズ
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_結合商標_modified_at BEFORE UPDATE ON 結合商標
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_著作_modified_at BEFORE UPDATE ON 著作
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_表現形_modified_at BEFORE UPDATE ON 表現形
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_edition_run_modified_at BEFORE UPDATE ON edition_run
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_巻_modified_at BEFORE UPDATE ON 巻
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_体現形_modified_at BEFORE UPDATE ON 体現形
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_書影_modified_at BEFORE UPDATE ON 書影
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_events_modified_at BEFORE UPDATE ON events
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_doujinshi_modified_at BEFORE UPDATE ON doujinshi
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_個別資料_modified_at BEFORE UPDATE ON 個別資料
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_体現形_シリーズ_modified_at BEFORE UPDATE ON 体現形_シリーズ
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_体現形_シリーズ_review_modified_at BEFORE UPDATE ON 体現形_シリーズ_review
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_体現形_結合商標_modified_at BEFORE UPDATE ON 体現形_結合商標
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- ISBN normalization
--

CREATE FUNCTION normalize_体現形_isbn()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.isbn IS NOT NULL THEN
        NEW.isbn := isbn_normalize(NEW.isbn);
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER normalize_体現形_isbn BEFORE INSERT OR UPDATE OF isbn ON 体現形
FOR EACH ROW EXECUTE FUNCTION normalize_体現形_isbn();

--
-- Cross-table rules (ADR-006). One function checks every rule for one 体現形
-- against the current state of the tables; the triggers below call it for each
-- 体現形 a write can affect. They are constraint triggers, DEFERRABLE INITIALLY
-- IMMEDIATE, so a client moving a 体現形 between 出版社 can defer them to the
-- end of its transaction.
--

CREATE FUNCTION assert_体現形_シリーズ_rules(target integer)
RETURNS void
LANGUAGE plpgsql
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
        RETURN;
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

    IF is_member AND EXISTS (SELECT 1 FROM 体現形_シリーズ_review AS r WHERE r.体現形_id = target) THEN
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

COMMENT ON FUNCTION assert_体現形_シリーズ_rules(integer) IS
'Raises 23514 unless 体現形 target meets the side-table rules: its シリーズ belongs to its '
'出版社; it is not both a member and under review; its recorded mark belongs to its シリーズ '
'or, with no シリーズ, to its 出版社 (ADR-006)';

-- 体現形_シリーズ insert or update: publisher match, not under review, mark still valid.
CREATE FUNCTION check_体現形_シリーズ()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM assert_体現形_シリーズ_rules(NEW.体現形_id);
    IF TG_OP = 'UPDATE' AND OLD.体現形_id <> NEW.体現形_id THEN
        PERFORM assert_体現形_シリーズ_rules(OLD.体現形_id);
    END IF;
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER check_体現形_シリーズ AFTER INSERT OR UPDATE ON 体現形_シリーズ
DEFERRABLE INITIALLY IMMEDIATE
FOR EACH ROW EXECUTE FUNCTION check_体現形_シリーズ();

-- 体現形_シリーズ_review insert or update: the 体現形 is not a シリーズ member.
CREATE FUNCTION check_体現形_シリーズ_review()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM assert_体現形_シリーズ_rules(NEW.体現形_id);
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER check_体現形_シリーズ_review AFTER INSERT OR UPDATE ON 体現形_シリーズ_review
DEFERRABLE INITIALLY IMMEDIATE
FOR EACH ROW EXECUTE FUNCTION check_体現形_シリーズ_review();

-- 体現形_結合商標 insert or update: the mark belongs to the 体現形's シリーズ, or its 出版社.
CREATE FUNCTION check_体現形_結合商標()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM assert_体現形_シリーズ_rules(NEW.体現形_id);
    IF TG_OP = 'UPDATE' AND OLD.体現形_id <> NEW.体現形_id THEN
        PERFORM assert_体現形_シリーズ_rules(OLD.体現形_id);
    END IF;
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER check_体現形_結合商標 AFTER INSERT OR UPDATE ON 体現形_結合商標
DEFERRABLE INITIALLY IMMEDIATE
FOR EACH ROW EXECUTE FUNCTION check_体現形_結合商標();

-- Deleting a membership states "no シリーズ is printed": refused while the
-- 体現形 records a mark of that シリーズ.
CREATE FUNCTION check_体現形_シリーズ_delete()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    -- Serialize with concurrent rule checks for this 体現形 (see the assert).
    PERFORM 1 FROM 体現形 AS t WHERE t.id = OLD.体現形_id FOR NO KEY UPDATE;
    IF EXISTS (
        SELECT 1
        FROM 体現形_結合商標 AS r
        INNER JOIN 結合商標 AS k ON r.結合商標_id = k.id
        WHERE r.体現形_id = OLD.体現形_id AND k.シリーズ_id = OLD.シリーズ_id
    ) THEN
        RAISE EXCEPTION
            'シリーズ membership removal: 体現形 % records a mark of シリーズ %; remove the mark first',
            OLD.体現形_id, OLD.シリーズ_id
            USING ERRCODE = '23514';
    END IF;
    RETURN OLD;
END;
$$;

CREATE TRIGGER check_体現形_シリーズ_delete BEFORE DELETE ON 体現形_シリーズ
FOR EACH ROW EXECUTE FUNCTION check_体現形_シリーズ_delete();

-- Re-checks when the 出版社 at either end of a membership changes.
CREATE FUNCTION check_体現形_出版社()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM assert_体現形_シリーズ_rules(NEW.id);
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER check_体現形_出版社 AFTER UPDATE OF 出版社_id ON 体現形
DEFERRABLE INITIALLY IMMEDIATE
FOR EACH ROW EXECUTE FUNCTION check_体現形_出版社();

CREATE FUNCTION check_シリーズ_出版社()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM assert_体現形_シリーズ_rules(m.体現形_id)
    FROM 体現形_シリーズ AS m
    WHERE m.シリーズ_id = NEW.id;
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER check_シリーズ_出版社 AFTER UPDATE OF 出版社_id ON シリーズ
DEFERRABLE INITIALLY IMMEDIATE
FOR EACH ROW EXECUTE FUNCTION check_シリーズ_出版社();

-- Re-check when a mark changes owner.
CREATE FUNCTION check_結合商標_owner()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM assert_体現形_シリーズ_rules(r.体現形_id)
    FROM 体現形_結合商標 AS r
    WHERE r.結合商標_id = NEW.id;
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER check_結合商標_owner AFTER UPDATE OF シリーズ_id, 出版社_id ON 結合商標
DEFERRABLE INITIALLY IMMEDIATE
FOR EACH ROW EXECUTE FUNCTION check_結合商標_owner();

--
-- Views. All run with the caller's rights (security_invoker), so they never
-- bypass row-level security on the tables beneath.
--

-- One row per 体現形 with its hierarchy, 出版社 and シリーズ (none: NULL).
-- Side tables are LEFT JOINed so 体現形 with no シリーズ are kept.
CREATE VIEW 体現形_summary WITH (security_invoker = true) AS
SELECT
    t.id AS 体現形_id,
    t.巻_id,
    k.巻次,
    k.edition_type,
    k.表現形_id,
    h.language,
    h.著作_id,
    w.title AS 著作_title,
    t.キャリア種別,
    t.isbn,
    m.シリーズ_id,
    s.name AS シリーズ,
    m.シリーズ内番号,
    t.出版社_id,
    p.native_name AS 出版社,
    t.出版者,
    t.頒布者,
    t.成年コミック
FROM 体現形 AS t
INNER JOIN 巻 AS k ON t.巻_id = k.id
INNER JOIN 表現形 AS h ON k.表現形_id = h.id
INNER JOIN 著作 AS w ON h.著作_id = w.id
INNER JOIN 出版社 AS p ON t.出版社_id = p.id
LEFT JOIN 体現形_シリーズ AS m ON t.id = m.体現形_id
LEFT JOIN シリーズ AS s ON m.シリーズ_id = s.id;

CREATE VIEW 紙単行本 WITH (security_invoker = true) AS
SELECT * FROM 体現形_summary
WHERE キャリア種別 = '冊子';

CREATE VIEW 電子単行本 WITH (security_invoker = true) AS
SELECT * FROM 体現形_summary
WHERE キャリア種別 = 'オンライン資料';

COMMENT ON VIEW 紙単行本 IS '体現形 whose キャリア種別 is 冊子';
COMMENT ON VIEW 電子単行本 IS '体現形 whose キャリア種別 is オンライン資料';

-- 所持: distinct 巻 of the run with at least one copy in an owned status.
CREATE VIEW run_所持 WITH (security_invoker = true) AS
SELECT
    r.表現形_id,
    r.edition_type,
    r.既刊,
    count(DISTINCT k.id) FILTER (
        WHERE c.status IN ('purchased', 'shelved', 'boxed', 'stored')
    ) AS 所持
FROM edition_run AS r
LEFT JOIN 巻 AS k ON r.表現形_id = k.表現形_id AND r.edition_type = k.edition_type
LEFT JOIN 体現形 AS t ON k.id = t.巻_id
LEFT JOIN 個別資料 AS c ON t.id = c.体現形_id
GROUP BY r.表現形_id, r.edition_type, r.既刊;

COMMENT ON VIEW run_所持 IS
'Per run: 既刊 (stored) and 所持, derived from 個別資料 in an owned status';

-- The mark each 体現形 shows: recorded; else its シリーズ's first; else, with
-- no シリーズ, its 出版社's first. 体現形 with no mark have no row.
CREATE VIEW 体現形_effective_結合商標 WITH (security_invoker = true) AS
SELECT
    e.体現形_id,
    e.結合商標_id
FROM (
    SELECT
        t.id AS 体現形_id,
        coalesce(
            r.結合商標_id,
            CASE
                WHEN m.体現形_id IS NOT NULL
                    THEN (
                        SELECT k.id FROM 結合商標 AS k
                        WHERE k.シリーズ_id = m.シリーズ_id
                        ORDER BY k.display_order, k.id
                        LIMIT 1
                    )
                ELSE (
                    SELECT k.id FROM 結合商標 AS k
                    WHERE k.出版社_id = t.出版社_id
                    ORDER BY k.display_order, k.id
                    LIMIT 1
                )
            END
        ) AS 結合商標_id
    FROM 体現形 AS t
    LEFT JOIN 体現形_結合商標 AS r ON t.id = r.体現形_id
    LEFT JOIN 体現形_シリーズ AS m ON t.id = m.体現形_id
) AS e
WHERE e.結合商標_id IS NOT NULL;

CREATE VIEW シリーズ_review_queue WITH (security_invoker = true) AS
SELECT
    s.体現形_id,
    s.isbn,
    s.巻次,
    s.edition_type,
    s.著作_id,
    s.著作_title,
    s.出版社_id,
    s.出版社,
    s.出版者,
    q.notes,
    q.created_at AS queued_at
FROM 体現形_シリーズ_review AS q
INNER JOIN 体現形_summary AS s ON q.体現形_id = s.体現形_id;

COMMENT ON VIEW シリーズ_review_queue IS '体現形 whose シリーズ the owner has yet to check';

-- Want-list copies of commercial 体現形. Filter on status for a narrower list.
CREATE VIEW purchase_list WITH (security_invoker = true) AS
SELECT
    c.id AS 個別資料_id,
    c.status,
    c.notes,
    s.体現形_id,
    s.isbn,
    s.巻次,
    s.edition_type,
    s.language,
    s.著作_id,
    s.著作_title,
    s.シリーズ_id,
    s.シリーズ,
    s.シリーズ内番号,
    s.出版社_id,
    s.出版社,
    s.出版者,
    s.キャリア種別,
    s.成年コミック
FROM 個別資料 AS c
INNER JOIN 体現形_summary AS s ON c.体現形_id = s.体現形_id
WHERE c.status IN ('pending', 'research', 'queued', 'want', 'in cart', 'proxy request', 'ordered');

COMMENT ON VIEW purchase_list IS
'個別資料 with a want-list status, with ISBN, 巻次, シリーズ (NULL: none printed), 出版社 and 著作 title';

--
-- ISBN lookup (PostgREST RPC)
--

CREATE FUNCTION isbn_lookup(isbn text)
RETURNS TABLE (
    体現形_id integer,
    normalized_isbn text,
    巻次 text,
    edition_type edition_type,
    language language,
    著作_title text,
    シリーズ text,
    シリーズ内番号 text,
    出版社 text,
    出版者 text,
    キャリア種別 キャリア種別,
    成年コミック boolean,
    個別資料_ids integer[],
    個別資料_statuses item_status[]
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
        s.巻次::text,
        s.edition_type,
        s.language,
        s.著作_title,
        s.シリーズ,
        s.シリーズ内番号,
        s.出版社,
        s.出版者,
        s.キャリア種別,
        s.成年コミック,
        coalesce(array_agg(c.id ORDER BY c.id) FILTER (WHERE c.id IS NOT NULL), '{}'),
        coalesce(array_agg(c.status ORDER BY c.id) FILTER (WHERE c.id IS NOT NULL), '{}')
    FROM 体現形_summary AS s
    LEFT JOIN 個別資料 AS c ON s.体現形_id = c.体現形_id
    WHERE s.isbn = code
    GROUP BY
        s.体現形_id, s.isbn, s.巻次, s.edition_type, s.language, s.著作_title, s.シリーズ,
        s.シリーズ内番号, s.出版社, s.出版者, s.キャリア種別, s.成年コミック;
END;
$$;

COMMENT ON FUNCTION isbn_lookup(text) IS
'Normalizes a scanned or typed ISBN and returns the matching 体現形: one row per 体現形, '
'its 個別資料 as arrays (empty when none). A 192… code raises 22023 with DETAIL price_barcode';
