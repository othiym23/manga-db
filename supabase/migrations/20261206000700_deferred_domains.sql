-- Deferred domains (design: Existing tables): the old schema's remaining
-- tables, carried onto the new model under their old names (purchases becomes
-- 購入), with their foreign keys re-pointed: series → 著作, volumes → 巻,
-- releases → 体現形, items → 個別資料, creators → 個人, publishers → 出版社,
-- stores → 小売店. Their own redesign comes after the trip (proposal:
-- Non-goals). Not carried over: volume_creator (関連, with 巻 credits derived),
-- volume_story (内容細目), series_publisher (体現形.出版社_id and
-- discovery_source) and roles (関連指示子).

--
-- Types
--

CREATE TYPE story_type AS ENUM (
    'chapter',
    'oneshot',
    'afterword',
    'preface',
    'introduction',
    'masthead',
    'toc',
    'index',
    'notes'
);

CREATE TYPE purchase_status AS ENUM (
    'cart',
    'placed',
    'shipped',
    'arrived',
    'in luggage',
    'brought home',
    'shelved'
);

COMMENT ON TYPE purchase_status IS
'Order fulfilment, kept apart from item_status (collection management): values such as shelved '
'mean different things in each (ADR-001 §20)';

--
-- Lookup tables: natural keys, seeded
--

CREATE TABLE trim_sizes (
    trim_size text PRIMARY KEY CHECK (btrim(trim_size) <> ''),
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE trim_sizes IS
'Trim sizes of physical 体現形: a lookup table rather than an enum, because sizes are added '
'over time (ADR-001 §17)';

INSERT INTO trim_sizes (trim_size) VALUES
    ('A6'),
    ('B6'),
    ('A5'),
    ('B5'),
    ('A4'),
    ('shinsho'),
    ('standard Viz'),
    ('VizBig'),
    ('Yen trim'),
    ('Seven Seas trim'),
    ('oversized'),
    ('weird');

CREATE TABLE devices (
    device_name text PRIMARY KEY CHECK (btrim(device_name) <> ''),
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE devices IS
'Where digital copies are kept: a lookup table, because devices change over time (ADR-001 §18)';

INSERT INTO devices (device_name) VALUES
    ('NAS'),
    ('iPad'),
    ('Kindle'),
    ('online-only');

CREATE TABLE shipping_methods (
    method_name text PRIMARY KEY CHECK (btrim(method_name) <> ''),
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE shipping_methods IS 'How a 購入 reached the owner';

INSERT INTO shipping_methods (method_name) VALUES
    ('DHL'),
    ('Prime Delivery'),
    ('Amazon Overseas'),
    ('EMS'),
    ('FedEx'),
    ('UPS'),
    ('Japan Post / USPS'),
    ('USPS Priority'),
    ('purchased in person');

--
-- Titles and scanlations
--

CREATE TABLE series_titles (
    著作_id integer NOT NULL REFERENCES 著作 (id) ON DELETE RESTRICT,
    title_language language NOT NULL DEFAULT 'ja',
    title text NOT NULL CHECK (btrim(title) <> ''),
    official boolean NOT NULL DEFAULT false,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (著作_id, title_language, title)
);

COMMENT ON TABLE series_titles IS
'Variant titles of a 著作 in any language, publishers'' and scanlators'' alike; one language '
'may have several. 表現形.title holds the title of each language''s 表現形';
COMMENT ON COLUMN series_titles.official IS 'A publisher''s title, as opposed to a scanlator''s';

CREATE TABLE series_scanlations (
    scanlation_url text PRIMARY KEY CHECK (btrim(scanlation_url) <> ''),
    著作_id integer NOT NULL,
    title_language language NOT NULL,
    title text NOT NULL,
    scanlation_language language NOT NULL DEFAULT 'en',
    scanlation_team text[],
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT series_scanlations_title_fkey FOREIGN KEY (著作_id, title_language, title)
    REFERENCES series_titles (著作_id, title_language, title) ON DELETE RESTRICT,
    CONSTRAINT series_scanlations_language_check CHECK (
        title_language = scanlation_language
        OR (title_language = 'rj' AND scanlation_language IN ('en', 'ja'))
    )
);

CREATE INDEX series_scanlations_title_idx ON series_scanlations (著作_id, title_language, title);

COMMENT ON TABLE series_scanlations IS
'A scanlation of a 著作, under one of its series_titles, which must exist first';
COMMENT ON CONSTRAINT series_scanlations_language_check ON series_scanlations IS
'The title''s language matches the scanlation''s, except that a romaji title may name an English '
'or Japanese scanlation (ADR-001 §19)';

CREATE TABLE volume_titles (
    巻_id integer NOT NULL REFERENCES 巻 (id) ON DELETE RESTRICT,
    title_language language NOT NULL,
    title text NOT NULL CHECK (btrim(title) <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (巻_id, title_language)
);

COMMENT ON TABLE volume_titles IS 'A 巻''s title in another language, at most one per language';

--
-- Format-specific details, one row per 体現形 or 個別資料 (ADR-001 §3, §18)
--

CREATE TABLE physical_release_details (
    体現形_id integer PRIMARY KEY REFERENCES 体現形 (id) ON DELETE RESTRICT,
    trim_size text REFERENCES trim_sizes (trim_size) ON DELETE RESTRICT,
    page_count integer CHECK (page_count > 0),
    weight_g integer CHECK (weight_g > 0),
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX physical_release_details_trim_size_idx ON physical_release_details (trim_size);

COMMENT ON TABLE physical_release_details IS
'Physical details of a 冊子 体現形 (ADR-001 §3). That the 体現形''s キャリア種別 is 冊子 is not '
'enforced';

CREATE TABLE digital_release_details (
    体現形_id integer PRIMARY KEY REFERENCES 体現形 (id) ON DELETE RESTRICT,
    bookwalker_url text,
    kindle_url text,
    kobo_url text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE digital_release_details IS
'Store pages of an オンライン資料 体現形 (ADR-001 §3). That the 体現形''s キャリア種別 is '
'オンライン資料 is not enforced';

CREATE TABLE physical_item_details (
    個別資料_id integer PRIMARY KEY REFERENCES 個別資料 (id) ON DELETE RESTRICT,
    storage_location text,
    storage_ordinal integer,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE physical_item_details IS 'Where a physical copy is shelved or boxed (ADR-001 §18)';

CREATE TABLE digital_item_details (
    個別資料_id integer PRIMARY KEY REFERENCES 個別資料 (id) ON DELETE RESTRICT,
    device_name text NOT NULL REFERENCES devices (device_name) ON DELETE RESTRICT,
    file_path text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX digital_item_details_device_name_idx ON digital_item_details (device_name);

COMMENT ON TABLE digital_item_details IS 'Where a digital copy is kept (ADR-001 §18)';

--
-- Stories (deferred with 掲載): chapters and other pieces of a 著作
--

CREATE TABLE stories (
    id serial PRIMARY KEY,
    著作_id integer NOT NULL REFERENCES 著作 (id) ON DELETE RESTRICT,
    story_type story_type NOT NULL,
    chapter_number numeric,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT stories_chapter_number_check CHECK (
        (story_type = 'chapter' AND chapter_number IS NOT NULL)
        OR (story_type <> 'chapter' AND chapter_number IS NULL)
    )
);

CREATE INDEX stories_著作_id_idx ON stories (著作_id);

COMMENT ON TABLE stories IS
'A chapter or other piece of a 著作, for chapter-level detail after the trip. 内容細目 records '
'what each 巻 contains. No natural key until the post-trip 掲載 change defines one (owner-approved '
'exemption, 2026-12-05; ADR-006 §7)';

CREATE TABLE story_titles (
    story_id integer NOT NULL REFERENCES stories (id) ON DELETE RESTRICT,
    title_language language NOT NULL DEFAULT 'ja',
    title text NOT NULL CHECK (btrim(title) <> ''),
    official boolean NOT NULL DEFAULT false,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (story_id, title_language, title)
);

COMMENT ON COLUMN story_titles.official IS 'A publisher''s title, as opposed to a scanlator''s';

CREATE TABLE story_creator (
    story_id integer NOT NULL REFERENCES stories (id) ON DELETE RESTRICT,
    個人_id integer NOT NULL REFERENCES 個人 (id) ON DELETE RESTRICT,
    関連指示子 text NOT NULL,
    level 関連_level NOT NULL GENERATED ALWAYS AS ('著作'::関連_level) STORED,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (story_id, 個人_id, 関連指示子),
    CONSTRAINT story_creator_関連指示子_fkey FOREIGN KEY (関連指示子, level)
    REFERENCES 関連指示子 (name, level) ON DELETE RESTRICT
);

CREATE INDEX story_creator_個人_id_idx ON story_creator (個人_id);
CREATE INDEX story_creator_関連指示子_level_idx ON story_creator (関連指示子, level);

COMMENT ON TABLE story_creator IS
'A 個人 credited on a story, under a 著作-level 関連指示子 (which replaces roles)';
COMMENT ON COLUMN story_creator.level IS
'Always 著作: with the composite FK, admits only 著作-level designators. A constant (generated) '
'discriminator, as 内容細目.contents_type_role; owner-approved 2026-12-05 (ADR-006 §7)';

--
-- Magazines
--

CREATE TABLE magazine_details (
    著作_id integer PRIMARY KEY REFERENCES 著作 (id) ON DELETE RESTRICT,
    schedule text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE magazine_details IS
'A row: this 著作 is a magazine, whose issues are 巻 of edition_type magazine. No '
'discriminator column on 著作 (ADR-001 §14, §16). Its audience is a 対象利用者 term (付与)';
COMMENT ON COLUMN magazine_details.schedule IS 'Publication schedule, free text (weekly, monthly, irregular, …)';

--
-- Doujinshi covers and creators
--

CREATE TABLE doujinshi_covers (
    id serial PRIMARY KEY,
    doujinshi_id integer NOT NULL REFERENCES doujinshi (id) ON DELETE RESTRICT,
    image_path text NOT NULL,
    image_mime text NOT NULL CHECK (image_mime IN ('image/png', 'image/jpeg', 'image/webp')),
    is_main boolean NOT NULL DEFAULT false,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT doujinshi_covers_image_path_key UNIQUE (image_path)
);

CREATE INDEX doujinshi_covers_doujinshi_id_idx ON doujinshi_covers (doujinshi_id);
CREATE UNIQUE INDEX doujinshi_covers_one_main_idx ON doujinshi_covers (doujinshi_id) WHERE is_main;

COMMENT ON TABLE doujinshi_covers IS
'A doujinshi''s cover images in Storage, as 書影 for 体現形; at most one is the main cover';
COMMENT ON CONSTRAINT doujinshi_covers_image_path_key ON doujinshi_covers IS
'Natural key: the Storage object (ADR-006 §2)';

CREATE TABLE doujinshi_creator (
    doujinshi_id integer NOT NULL REFERENCES doujinshi (id) ON DELETE RESTRICT,
    個人_id integer NOT NULL REFERENCES 個人 (id) ON DELETE RESTRICT,
    credited_name text CHECK (btrim(credited_name) <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (doujinshi_id, 個人_id)
);

CREATE INDEX doujinshi_creator_個人_id_idx ON doujinshi_creator (個人_id);

COMMENT ON COLUMN doujinshi_creator.credited_name IS
'The name as credited, such as a circle pen name, when it differs from the 個人''s (ADR-001 §7)';

--
-- Purchases
--

CREATE TABLE 購入 (
    id serial PRIMARY KEY,
    小売店_id integer NOT NULL REFERENCES 小売店 (id) ON DELETE RESTRICT,
    purchased_at timestamptz,
    store_transaction_id text,
    order_url text,
    status purchase_status,
    shipping_method text REFERENCES shipping_methods (method_name) ON DELETE RESTRICT,
    notes text,
    shipping_jpy numeric(10, 0),
    fees_jpy numeric(10, 0),
    total_jpy numeric(10, 0),
    total_usd numeric(10, 2),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT 購入_natural_key UNIQUE NULLS NOT DISTINCT (小売店_id, purchased_at, store_transaction_id)
);

-- 小売店_id is indexed by the leading column of 購入_natural_key.
CREATE INDEX 購入_shipping_method_idx ON 購入 (shipping_method);

COMMENT ON TABLE 購入 IS
'One purchase from a 小売店 (手引き2025 購入); renamed from purchases. Loaders whose source has '
'dates only may offset purchased_at by one minute per collision within one store and day, to be '
'corrected later from receipts (owner decision 2026-12-05)';
COMMENT ON COLUMN 購入.purchased_at IS
'When the purchase was made, to the time on the receipt: one shopping day can visit several '
'stores. NULL while the purchase is an open cart';
COMMENT ON COLUMN 購入.store_transaction_id IS 'The store''s opaque transaction id, copied from the receipt';
COMMENT ON COLUMN 購入.order_url IS 'The order''s page, where the store keeps past orders';
COMMENT ON CONSTRAINT 購入_natural_key ON 購入 IS
'Natural key: the store, the time of purchase and the store''s transaction id; at most one '
'purchase with neither time nor transaction id per store (an open cart) (ADR-006 §2; owner '
'decision 2026-12-05)';

-- Derived values are computed, not stored (ADR-006 §6): p.effective_rate
-- reads like a column, and PostgREST exposes it as a computed field.
CREATE FUNCTION effective_rate(購入)
RETURNS numeric
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT CASE
        WHEN $1.total_jpy > 0 AND $1.total_usd > 0
            THEN ($1.total_usd / $1.total_jpy)::numeric(8, 4)
    END
$$;

COMMENT ON FUNCTION effective_rate(購入) IS
'USD paid per yen, total_usd / total_jpy, to 4 places; NULL unless both totals are positive. '
'Computed, not stored (ADR-006 §6)';

CREATE TABLE purchase_item (
    購入_id integer NOT NULL REFERENCES 購入 (id) ON DELETE RESTRICT,
    個別資料_id integer NOT NULL REFERENCES 個別資料 (id) ON DELETE RESTRICT,
    price_jpy numeric(10, 0),
    price_usd numeric(10, 2),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (購入_id, 個別資料_id)
);

CREATE INDEX purchase_item_個別資料_id_idx ON purchase_item (個別資料_id);

COMMENT ON TABLE purchase_item IS 'A 個別資料 bought in a 購入, at its price';

--
-- Publisher relationships
--

CREATE TABLE publisher_relationships (
    出版社_id integer NOT NULL REFERENCES 出版社 (id) ON DELETE RESTRICT,
    related_出版社_id integer NOT NULL REFERENCES 出版社 (id) ON DELETE RESTRICT,
    relationship text NOT NULL DEFAULT 'is owned by' CHECK (btrim(relationship) <> ''),
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (出版社_id, related_出版社_id),
    CONSTRAINT publisher_relationships_not_self_check CHECK (出版社_id <> related_出版社_id)
);

CREATE INDEX publisher_relationships_related_出版社_id_idx ON publisher_relationships (related_出版社_id);

COMMENT ON TABLE publisher_relationships IS
'An edge of the publisher graph: joint ventures, mergers, ownership. relationship is free text '
'until the taxonomy is understood (ADR-001 §8)';

--
-- modified_at triggers
--

CREATE TRIGGER set_trim_sizes_modified_at BEFORE UPDATE ON trim_sizes
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_devices_modified_at BEFORE UPDATE ON devices
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_shipping_methods_modified_at BEFORE UPDATE ON shipping_methods
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_series_titles_modified_at BEFORE UPDATE ON series_titles
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_series_scanlations_modified_at BEFORE UPDATE ON series_scanlations
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_volume_titles_modified_at BEFORE UPDATE ON volume_titles
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_physical_release_details_modified_at BEFORE UPDATE ON physical_release_details
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_digital_release_details_modified_at BEFORE UPDATE ON digital_release_details
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_physical_item_details_modified_at BEFORE UPDATE ON physical_item_details
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_digital_item_details_modified_at BEFORE UPDATE ON digital_item_details
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_stories_modified_at BEFORE UPDATE ON stories
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_story_titles_modified_at BEFORE UPDATE ON story_titles
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_story_creator_modified_at BEFORE UPDATE ON story_creator
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_magazine_details_modified_at BEFORE UPDATE ON magazine_details
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_doujinshi_covers_modified_at BEFORE UPDATE ON doujinshi_covers
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_doujinshi_creator_modified_at BEFORE UPDATE ON doujinshi_creator
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_購入_modified_at BEFORE UPDATE ON 購入
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_purchase_item_modified_at BEFORE UPDATE ON purchase_item
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_publisher_relationships_modified_at BEFORE UPDATE ON publisher_relationships
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
