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

-- may just want to dump the whole set in, rather than worrying tableCount
-- ALTERs later
--
-- 'rj' is romaji, since that shows up so much
CREATE TYPE language AS ENUM ('en', 'ja', 'rj', 'zh-tw', 'zh-cn', 'ko');

CREATE TYPE story_type AS ENUM (
    'chapter', 'oneshot', 'afterword', 'preface', 'introduction', 'masthead', 'toc', 'index', 'notes'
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
    'copyban',
    'shinsoban',
    '2-in-1',
    'chapbook',
    'doujinshi'
);

CREATE TYPE item_status AS ENUM (
    'research', 'pending', 'ordered', 'in cart', 'shipped', 'purchased', 'shelved', 'damaged', 'duplicate'
);

CREATE TABLE creators (
    id serial PRIMARY KEY,
    名前 text NOT NULL,
    名前カナ text NOT NULL,
    namae_romaji text NOT NULL,
    -- I could make circles their own table, but the vast majority
    -- of circles have one or two members, and they're best treated
    -- searchable but opaque identifiers
    circle_names text [],
    -- same goes for pseudonyms -- most mangaka have zero, some have many
    pseudonyms text [],
    x_url text,
    bluesky_url text,
    pixiv_url text,
    booth_url text,
    skeb_url text,
    linktree_url text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    -- only accept katakana for name readings
    CHECK (名前カナ ~ '^[\u30A0-\u30FF\u30FC\u30FB\s]+$'),
    CHECK (namae_romaji ~ '^[A-Za-z0-9 ]+$')
);

CREATE TRIGGER set_creators_modified_at
BEFORE UPDATE ON creators
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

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

CREATE TABLE publishers (
    id serial PRIMARY KEY,
    native_name text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER set_publishers_modified_at
BEFORE UPDATE ON publishers
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

CREATE TABLE imprints (
    id serial PRIMARY KEY,
    publisher_id integer NOT NULL,
    spine_text text,
    affiliated_magazine_name text,
    logotype bytea,
    logotype_mime text CHECK (logotype_mime IN ('image/png', 'image/svg+xml', 'image/jpeg')),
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
    completed boolean,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER set_series_modified_at
BEFORE UPDATE ON series
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

--
-- titles can have multiple localizations, so no 
-- uniqueness check on (series_id, title_language)
-- 
CREATE TABLE series_titles (
    series_id integer,
    title_language language,
    title text,
    -- a publisher title (vs scanlator title)
    official boolean,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE stories (
    id serial PRIMARY KEY,
    -- TODO: make a 1:* table to avoid the denormalization here
    series_id integer,
    story_type story_type NOT NULL,
    chapter_number numeric,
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

-- make titles localizable
CREATE TABLE story_titles (
    story_id integer,
    title_language language,
    title text,
    FOREIGN KEY (story_id) REFERENCES stories (id) ON DELETE RESTRICT
);

CREATE TABLE story_creator (
    story_id integer NOT NULL,
    creator_id integer NOT NULL,
    role_name text NOT NULL,
    FOREIGN KEY (story_id) REFERENCES stories (id),
    FOREIGN KEY (creator_id) REFERENCES creators (id),
    FOREIGN KEY (role_name) REFERENCES roles (role_name)
);

CREATE TABLE volumes (
    id serial PRIMARY KEY,
    series_id integer,
    edition_type edition_type NOT NULL,
    volume_number numeric,
    title text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (series_id) REFERENCES series (id) ON DELETE RESTRICT,
    UNIQUE (series_id, edition_type, volume_number)
);

CREATE TRIGGER set_volumes_modified_at
BEFORE UPDATE ON volumes
FOR EACH ROW
EXECUTE FUNCTION update_modified_at();

CREATE TABLE volume_titles (
    volume_id integer,
    title_language language NOT NULL,
    title text,
    FOREIGN KEY (volume_id) REFERENCES volumes (id) ON DELETE RESTRICT
);

CREATE TABLE volume_story (
    volume_id integer,
    story_id integer,
    ordinal integer,
    first_page integer,
    last_page integer,
    FOREIGN KEY (volume_id) REFERENCES volumes (id) ON DELETE RESTRICT,
    FOREIGN KEY (story_id) REFERENCES stories (id) ON DELETE RESTRICT
);

CREATE TABLE physical_volume_details (
    volume_id integer,
    FOREIGN KEY (volume_id) REFERENCES volumes (id) ON DELETE RESTRICT
);

CREATE TABLE digital_volume_details (
    volume_id integer,
    FOREIGN KEY (volume_id) REFERENCES volumes (id) ON DELETE RESTRICT
);

CREATE TABLE volume_creator (
    volume_id integer,
    creator_id integer,
    role_name text NOT NULL DEFAULT 'artist',
    FOREIGN KEY (volume_id) REFERENCES volumes (id),
    FOREIGN KEY (creator_id) REFERENCES creators (id),
    FOREIGN KEY (role_name) REFERENCES roles (role_name)
);

CREATE TABLE releases (
    id serial PRIMARY KEY,
    volume_id integer,
    imprint_id integer,
    publication_date date,
    release_date date,
    ean char(13) CHECK (ean ~ '^\d{13}$'),
    書籍jan char(13) CHECK (書籍jan ~ '^(192|491)\d{10}$'),
    FOREIGN KEY (volume_id) REFERENCES volumes (id) ON DELETE RESTRICT
);

CREATE TABLE items (
    id serial PRIMARY KEY,
    release_id integer,
    status item_status NOT NULL,
    purchase_date timestamptz,
    storage_location text,
    storage_location_ordinal integer,
    FOREIGN KEY (release_id) REFERENCES releases (id) ON DELETE RESTRICT
);

COMMIT;
