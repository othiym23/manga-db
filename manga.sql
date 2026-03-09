-- wrap it all in a transaction
BEGIN;

-- 
-- manga database schema
--
-- Starting from scratch, intended to be the destination for the data 
-- I currently have stored in Airtable.
--

--
-- FUNCTIONS
--

CREATE FUNCTION update_modified_at()
RETURNS trigger AS $$
BEGIN
    NEW.modified_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

--
-- TYPES
--

-- may just want to dump the whole set in, rather than worrying about ALTERs later
CREATE TYPE language AS ENUM (
    -- 'rj' is romaji, since that shows up so much
    'rj',
    'en',
    'ja',
    'zh-tw',
    'zh-cn',
    'ko'
);

-- territory is for publisher country and licensed market, kept separate
-- from language to avoid conflating script with market (ADR-001 §9)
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

-- order fulfillment lifecycle, separate from item_status which tracks
-- collection management — overlapping values like 'shelved' have
-- different semantics in each context (ADR-001 §20)
CREATE TYPE purchase_status AS ENUM (
    'cart',
    'placed',
    'shipped',
    'arrived',
    'in luggage',
    'brought home',
    'shelved'
);

CREATE TYPE read_status AS ENUM (
    'unread',
    'read in scanlation',
    'read licensed',
    'read in Japanese'
);

--
-- LOOKUP TABLES
--

CREATE TABLE trim_sizes (
    trim_size text PRIMARY KEY,
    notes text
);

INSERT INTO trim_sizes
(trim_size)
VALUES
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
-- that's how you know this is a real database, baby
('weird');

CREATE TABLE roles (
    role_name text PRIMARY KEY
);

INSERT INTO roles
(role_name)
VALUES
('artist'),
('writer'),
('illustrator'),
('cover artist');

CREATE TABLE devices (
    device_name text PRIMARY KEY,
    notes text
);

INSERT INTO devices
(device_name)
VALUES
('NAS'),
('iPad'),
('Kindle'),
('online-only');

CREATE TABLE shipping_methods (
    method_name text PRIMARY KEY,
    notes text
);

INSERT INTO shipping_methods
(method_name)
VALUES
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
-- SCHEMA
--

CREATE TABLE creators (
    id serial PRIMARY KEY,
    名前 text NOT NULL,
    -- katakana, not hiragana, per NDL/JPRO/openBD conventions (ADR-001 §10)
    名前カナ text NOT NULL CHECK (名前カナ ~ '^[\u30A0-\u30FF\u30FC\u30FB\s]+$'),
    -- romaji validation happens at the application level, not in the schema —
    -- pen names like Oh!great, macrons like Ōkubo, hyphens, and apostrophes
    -- are all valid and too varied to capture in a regex CHECK
    namae_romaji text NOT NULL,
    -- I could make circles their own table, but the vast majority of circles 
    -- have one or two members, and they're best treated searchable but opaque identifiers
    circle_names text [],
    -- same goes for pseudonyms -- most mangaka have zero, some have many
    pseudonyms text [],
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

CREATE TRIGGER set_creators_modified_at
BEFORE UPDATE ON creators
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

CREATE TABLE publishers (
    id serial PRIMARY KEY,
    native_name text NOT NULL,
    english_name text NOT NULL,
    country territory NOT NULL DEFAULT 'jp',
    homepage_url text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER set_publishers_modified_at
BEFORE UPDATE ON publishers
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

-- graph edge table, not a tree — handles joint ventures, mergers, etc. (ADR-001 §8)
CREATE TABLE publisher_relationships (
    publisher_id integer NOT NULL,
    related_publisher_id integer NOT NULL,
    -- free text until the taxonomy is understood post-migration (ADR-001 §8)
    relationship text NOT NULL DEFAULT 'is owned by',
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (publisher_id) REFERENCES publishers (id) ON DELETE RESTRICT,
    FOREIGN KEY (related_publisher_id) REFERENCES publishers (id) ON DELETE RESTRICT,
    PRIMARY KEY (publisher_id, related_publisher_id)
);

CREATE TRIGGER set_publisher_relationships_modified_at
BEFORE UPDATE ON publisher_relationships
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

CREATE TABLE imprints (
    id serial PRIMARY KEY,
    publisher_id integer NOT NULL,
    imprint_name text NOT NULL,
    spine_text text,
    affiliated_magazine_name text,
    logotype bytea,
    logotype_mime text CHECK (logotype_mime IN ('image/png', 'image/svg+xml', 'image/jpeg')),
    homepage_url text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (publisher_id) REFERENCES publishers (id) ON DELETE RESTRICT
);

CREATE TRIGGER set_imprints_modified_at
BEFORE UPDATE ON imprints
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

CREATE TABLE series (
    id serial PRIMARY KEY,
    completed boolean NOT NULL DEFAULT false,
    last_checked_at timestamptz NOT NULL DEFAULT now(),
    notes text,
    mangaupdates_url text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER set_series_modified_at
BEFORE UPDATE ON series
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

-- replaces per-territory publisher columns on series (ADR-001 §15)
CREATE TABLE series_publisher (
    series_id integer NOT NULL,
    publisher_id integer NOT NULL,
    original_publisher boolean NOT NULL DEFAULT true,
    licensed_territories territory [],
    series_url text,
    notes text,
    FOREIGN KEY (series_id) REFERENCES series (id) ON DELETE RESTRICT,
    FOREIGN KEY (publisher_id) REFERENCES publishers (id) ON DELETE RESTRICT,
    PRIMARY KEY (series_id, publisher_id)
);

-- extension table on series: presence of a row means "this series is a magazine"
-- there is no series_type discriminator column (ADR-001 §14, §16)
CREATE TABLE magazine_details (
    series_id integer PRIMARY KEY,
    demographic text,
    schedule text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (series_id) REFERENCES series (id) ON DELETE RESTRICT
);

CREATE TRIGGER set_magazine_details_modified_at
BEFORE UPDATE ON magazine_details
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

CREATE TABLE series_titles (
    series_id integer NOT NULL,
    title_language language NOT NULL DEFAULT 'ja',
    title text,
    -- a publisher title (vs scanlator title)
    official boolean,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (series_id) REFERENCES series (id) ON DELETE RESTRICT,
    -- titles can have multiple localizations, so no uniqueness check on 
    -- (series_id, title_language)
    UNIQUE (series_id, title_language, title)
);

-- scanlation_language is separate from title_language: scanlation titles
-- are often romaji ('rj') but the scanlation itself is in another language (ADR-001 §19)
--
-- the composite FK to series_titles means the scanlation title must exist as a
-- series_titles row before the scanlation record can be created, and by implication
-- every series with a scanlation must have a title in a language compatible with
-- the scanlation language
CREATE TABLE series_scanlations (
    scanlation_url text PRIMARY KEY,
    series_id integer NOT NULL,
    title_language language NOT NULL,
    title text,
    scanlation_language language NOT NULL DEFAULT 'en',
    scanlation_team text [],
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (series_id) REFERENCES series (id) ON DELETE RESTRICT,
    FOREIGN KEY (series_id, title_language, title)
    REFERENCES series_titles (series_id, title_language, title) ON DELETE RESTRICT,
    -- title_language must match scanlation_language, except romaji titles
    -- can pair with English or Japanese scanlations
    CHECK (
        title_language = scanlation_language
        OR (title_language = 'rj' AND scanlation_language IN ('en', 'ja'))
    )
);

CREATE TRIGGER set_series_scanlations_modified_at
BEFORE UPDATE ON series_scanlations
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

CREATE TABLE stories (
    id serial PRIMARY KEY,
    -- TODO: make a 1:* table to avoid the denormalization here
    series_id integer,
    story_type story_type NOT NULL,
    -- conditional NOT NULL: required for chapters, forbidden otherwise
    chapter_number numeric,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (series_id) REFERENCES series (id) ON DELETE RESTRICT,
    CHECK (
        (story_type = 'chapter' AND chapter_number IS NOT null)
        OR (story_type <> 'chapter' AND chapter_number IS null)
    )
);

CREATE TRIGGER set_stories_modified_at
BEFORE UPDATE ON stories
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

CREATE TABLE story_titles (
    story_id integer NOT NULL,
    title_language language NOT NULL DEFAULT 'ja',
    title text NOT NULL,
    -- a publisher title (vs scanlator title)
    official boolean,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (story_id) REFERENCES stories (id) ON DELETE RESTRICT,
    -- titles can have multiple localizations, so no uniqueness check on
    -- (series_id, title_language)
    UNIQUE (story_id, title_language, title)
);

CREATE TRIGGER set_story_titles_modified_at
BEFORE UPDATE ON story_titles
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

CREATE TABLE story_creator (
    story_id integer NOT NULL,
    creator_id integer NOT NULL,
    role_name text NOT NULL DEFAULT 'artist',
    notes text,
    FOREIGN KEY (story_id) REFERENCES stories (id) ON DELETE RESTRICT,
    FOREIGN KEY (creator_id) REFERENCES creators (id) ON DELETE RESTRICT,
    FOREIGN KEY (role_name) REFERENCES roles (role_name) ON DELETE RESTRICT,
    UNIQUE (story_id, creator_id, role_name)
);

CREATE TABLE volumes (
    id serial PRIMARY KEY,
    series_id integer,
    edition_type edition_type NOT NULL,
    -- text, not numeric: magazine issues use e.g. '25.10' (ADR-001 §14)
    volume_number text,
    title text,
    read_status read_status NOT NULL DEFAULT 'unread',
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (series_id) REFERENCES series (id) ON DELETE RESTRICT,
    UNIQUE (series_id, edition_type, volume_number)
);

CREATE TRIGGER set_volumes_modified_at
BEFORE UPDATE ON volumes
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

-- TODO: figure out if it's too restrictive to have only one title per language
-- for volumes
CREATE TABLE volume_titles (
    volume_id integer NOT NULL,
    title_language language NOT NULL,
    title text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (volume_id) REFERENCES volumes (id) ON DELETE RESTRICT,
    PRIMARY KEY (volume_id, title_language)
);

CREATE TRIGGER set_volume_titles_modified_at
BEFORE UPDATE ON volume_titles
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

CREATE TABLE volume_story (
    volume_id integer NOT NULL,
    story_id integer NOT NULL,
    ordinal integer,
    first_page integer,
    last_page integer,
    FOREIGN KEY (volume_id) REFERENCES volumes (id) ON DELETE RESTRICT,
    FOREIGN KEY (story_id) REFERENCES stories (id) ON DELETE RESTRICT,
    UNIQUE (volume_id, story_id)
);

CREATE TABLE volume_creator (
    volume_id integer NOT NULL,
    creator_id integer NOT NULL,
    role_name text NOT NULL DEFAULT 'artist',
    FOREIGN KEY (volume_id) REFERENCES volumes (id) ON DELETE RESTRICT,
    FOREIGN KEY (creator_id) REFERENCES creators (id) ON DELETE RESTRICT,
    FOREIGN KEY (role_name) REFERENCES roles (role_name) ON DELETE RESTRICT,
    UNIQUE (volume_id, creator_id, role_name)
);

CREATE TABLE events (
    event_name text PRIMARY KEY,
    nicknames text [],
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER set_events_modified_at
BEFORE UPDATE ON events
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

-- separate from the volume→release chain: different metadata, looser
-- constraints, different acquisition model (ADR-001 §4, §5)
CREATE TABLE doujinshi (
    id serial PRIMARY KEY,
    title text NOT NULL,
    series_id integer,  -- optional, for fanwork-of links
    event_name text,    -- not required, but must be canonicalized, so foreign key
    content_rating text,  -- free text, not enum: no unified rating system (ADR-001 §11)
    circle_name text,
    publication_date date,
    -- set via ALTER TABLE after doujinshi_covers is created
    main_cover_id integer,
    purchase_url text,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (series_id) REFERENCES series (id) ON DELETE RESTRICT,
    FOREIGN KEY (event_name) REFERENCES events (event_name) ON DELETE RESTRICT
);

CREATE TRIGGER set_doujinshi_modified_at
BEFORE UPDATE ON doujinshi
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

CREATE TABLE doujinshi_covers (
    id serial PRIMARY KEY,
    doujinshi_id integer NOT NULL,
    image_path text NOT NULL,
    notes text,
    FOREIGN KEY (doujinshi_id) REFERENCES doujinshi (id) ON DELETE RESTRICT
);

ALTER TABLE doujinshi
ADD CONSTRAINT fk_doujinshi_main_cover
FOREIGN KEY (main_cover_id) REFERENCES doujinshi_covers (id) ON DELETE RESTRICT;

CREATE TABLE doujinshi_creator (
    doujinshi_id integer NOT NULL,
    creator_id integer NOT NULL,
    pseudonym text,  -- circle pen name if different from main name (ADR-001 §7)
    FOREIGN KEY (doujinshi_id) REFERENCES doujinshi (id) ON DELETE RESTRICT,
    FOREIGN KEY (creator_id) REFERENCES creators (id) ON DELETE RESTRICT,
    PRIMARY KEY (doujinshi_id, creator_id)
);

CREATE TABLE releases (
    id serial PRIMARY KEY,
    volume_id integer NOT NULL,
    -- nullable because imprint isn't always known, e.g. for digital releases
    imprint_id integer,
    release_language language NOT NULL DEFAULT 'ja',
    -- set via ALTER TABLE after release_covers is created
    main_cover_id integer,
    publisher_url text,
    amazon_url text,
    cdjapan_url text,
    publication_date date,
    release_date date,
    notes text,
    -- two barcodes on Japanese releases: ISBN-13 and shoseki JAN (ADR-001 §12)
    ean text CHECK (ean ~ '^\d{13}$'),
    書籍jan text CHECK (書籍jan ~ '^(192|491)\d{10}$'),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (volume_id) REFERENCES volumes (id) ON DELETE RESTRICT,
    FOREIGN KEY (imprint_id) REFERENCES imprints (id) ON DELETE RESTRICT
);

CREATE TRIGGER set_releases_modified_at
BEFORE UPDATE ON releases
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

-- variant covers: a release can have multiple cover images (e.g. limited
-- edition variants). main_cover_id on releases points back here.
CREATE TABLE release_covers (
    id serial PRIMARY KEY,
    release_id integer NOT NULL,
    image_path text NOT NULL,
    notes text,
    FOREIGN KEY (release_id) REFERENCES releases (id) ON DELETE RESTRICT
);

ALTER TABLE releases
ADD CONSTRAINT fk_releases_main_cover
FOREIGN KEY (main_cover_id) REFERENCES release_covers (id) ON DELETE RESTRICT;

-- format-specific detail tables keyed on release (ADR-001 §3)
-- trim_size is a lookup table, not an enum (ADR-001 §17)
CREATE TABLE physical_release_details (
    release_id integer PRIMARY KEY,
    trim_size text,
    page_count integer,
    weight_g integer,
    notes text,
    FOREIGN KEY (release_id) REFERENCES releases (id) ON DELETE RESTRICT,
    FOREIGN KEY (trim_size) REFERENCES trim_sizes (trim_size) ON DELETE RESTRICT
);

CREATE TABLE digital_release_details (
    release_id integer PRIMARY KEY,
    bookwalker_url text,
    kindle_url text,
    kobo_url text,
    notes text,
    FOREIGN KEY (release_id) REFERENCES releases (id) ON DELETE RESTRICT
);

CREATE TABLE items (
    id serial PRIMARY KEY,
    release_id integer,
    doujinshi_id integer,
    status item_status NOT NULL,
    purchase_date timestamptz,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    -- exclusive FK: an item is either a commercial release or a doujinshi (ADR-001 §4)
    FOREIGN KEY (release_id) REFERENCES releases (id) ON DELETE RESTRICT,
    FOREIGN KEY (doujinshi_id) REFERENCES doujinshi (id) ON DELETE RESTRICT,
    CHECK (num_nonnulls(release_id, doujinshi_id) = 1)
);

CREATE TRIGGER set_items_modified_at
BEFORE UPDATE ON items
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

-- physical and digital items have disjoint storage models (ADR-001 §18)
CREATE TABLE physical_item_details (
    item_id integer PRIMARY KEY,
    storage_location text,
    storage_ordinal integer,
    notes text,
    FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE RESTRICT
);

CREATE TABLE digital_item_details (
    item_id integer PRIMARY KEY,
    device_name text NOT NULL,
    file_path text,
    notes text,
    FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE RESTRICT,
    FOREIGN KEY (device_name) REFERENCES devices (device_name) ON DELETE RESTRICT
);

CREATE TABLE stores (
    id serial PRIMARY KEY,
    title text NOT NULL,
    store_location text,
    homepage_url text,
    notes text,
    country territory NOT NULL DEFAULT 'jp',
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER set_stores_modified_at
BEFORE UPDATE ON stores
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

CREATE TABLE purchases (
    id serial PRIMARY KEY,
    store_id integer NOT NULL,
    purchase_date timestamptz,
    -- this is an opaque ID generally added by POS and copied from a receipt
    store_transaction_id text,
    -- CDJapan and Amazon allow you to browse old purchases
    order_url text,
    status purchase_status,
    shipping_method text,
    notes text,
    shipping_jpy numeric(10, 0),
    fees_jpy numeric(10, 0),
    total_jpy numeric(10, 0),
    total_usd numeric(10, 2),
    effective_rate numeric(8, 4) GENERATED ALWAYS AS (
        CASE
            WHEN total_jpy > 0 AND total_usd > 0
                THEN total_usd / total_jpy
            ELSE null
        END
    ) STORED,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (store_id) REFERENCES stores (id) ON DELETE RESTRICT,
    FOREIGN KEY (shipping_method) REFERENCES shipping_methods (method_name) ON DELETE RESTRICT
);

CREATE TRIGGER set_purchases_modified_at
BEFORE UPDATE ON purchases
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

CREATE TABLE purchase_item (
    purchase_id integer NOT NULL,
    item_id integer NOT NULL,
    price_jpy numeric(10, 0),
    price_usd numeric(10, 2),
    FOREIGN KEY (purchase_id) REFERENCES purchases (id) ON DELETE RESTRICT,
    FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE RESTRICT,
    PRIMARY KEY (purchase_id, item_id)
);

COMMIT;
