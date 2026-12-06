-- Foundation: shared collation, helpers and domains (ADR-001, ADR-005).

-- ICU natural collation: volume numbers sort 25.2 before 25.10.
CREATE COLLATION natural_sort (provider = icu, locale = 'und-u-kn');

CREATE FUNCTION update_modified_at()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.modified_at = now();
    RETURN NEW;
END;
$$;

-- Katakana readings (ADR-001 §10).
CREATE DOMAIN katakana_text AS text
CONSTRAINT katakana_text_check CHECK (VALUE ~ '^[\u30A0-\u30FF\u30FC\u30FB\s]+$');

-- True when the text is 13 digits with a correct mod-10 check digit.
CREATE FUNCTION isbn13_is_valid(isbn text)
RETURNS boolean
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT
        isbn ~ '^[0-9]{13}$'
        AND (
            SELECT sum(
                substr(isbn, i, 1)::integer * CASE WHEN i % 2 = 1 THEN 1 ELSE 3 END
            ) % 10 = 0
            FROM generate_series(1, 13) AS g (i)
        );
$$;

-- Normalise an ISBN to its 13-digit form. NFKC folds full-width characters and
-- upper() an x check digit; whitespace, the long vowel mark and hyphens and
-- dashes (ASCII, U+2010 to U+2015, U+2212) are removed. An ISBN-10 is checked
-- (mod 11, X allowed last) and converted. Anything else, including the empty
-- string, raises 22023. NULL returns NULL (STRICT): a 体現形 may have no ISBN.
-- 13-digit input passes through unchecked; callers and CHECK constraints must
-- use isbn13_is_valid for the check digit. The removed characters are built
-- with chr() so the source holds only ASCII: 8208-8213 hyphen to horizontal
-- bar, 8722 minus sign, 12540 katakana-hiragana prolonged sound mark.
CREATE FUNCTION isbn_normalize(raw text)
RETURNS text
LANGUAGE plpgsql
IMMUTABLE STRICT
AS $$
DECLARE
    s text := regexp_replace(
        upper(normalize(raw, NFKC)),
        '[-' || chr(8208) || '-' || chr(8213) || chr(8722) || chr(12540) || '\s]',
        '',
        'g'
    );
    total integer;
    body text;
BEGIN
    IF s ~ '^[0-9]{13}$' THEN
        RETURN s;
    END IF;
    IF s ~ '^[0-9]{9}[0-9X]$' THEN
        SELECT sum(
            (CASE WHEN substr(s, i, 1) = 'X' THEN 10 ELSE substr(s, i, 1)::integer END)
            * (11 - i)
        )
        INTO total
        FROM generate_series(1, 10) AS g (i);
        IF total % 11 = 0 THEN
            body := '978' || substr(s, 1, 9);
            SELECT body || ((10 - sum(
                substr(body, i, 1)::integer * CASE WHEN i % 2 = 1 THEN 1 ELSE 3 END
            ) % 10) % 10)::text
            INTO body
            FROM generate_series(1, 12) AS g (i);
            RETURN body;
        END IF;
    END IF;
    RAISE EXCEPTION 'not a valid ISBN: %', raw USING ERRCODE = '22023';
END;
$$;

COMMENT ON FUNCTION isbn_normalize(text) IS
'An ISBN as its 13 digits: NFKC, upper-cased, hyphens, dashes, long vowel marks and whitespace '
'removed, an ISBN-10 checked and converted. Raises 22023 otherwise (empty string included); '
'NULL in, NULL out. Does not check an ISBN-13''s check digit: use isbn13_is_valid';
