-- adopt-creator-authority, migration 1: NDL-style name readings, 典拠ID and the
-- romaji display form (specs: catalog/collection-model; ADR-009 §2, §3, §6).
-- Regex escapes below are written with a backslash character by a script, see
-- ~/.claude/rules/unicode-escapes.md.

-- Domain name_reading: the reading of a person's name (NDL 読みの基準). Unlike
-- katakana_text it admits Latin letters, digits, spaces and symbols, and it
-- takes the family/given 「, 」 separator. The English name is deliberate:
-- ADR-008 has no sourced Japanese term for a domain.
CREATE DOMAIN name_reading AS text
CONSTRAINT name_reading_has_katakana CHECK (VALUE ~ '[\u30A1-\u30FA]')
CONSTRAINT name_reading_script CHECK (
    VALUE !~ '[\u3040-\u309F\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF\uFF01-\uFF5E\uFF61-\uFF9F]'
)
CONSTRAINT name_reading_comma CHECK (
    VALUE !~ ',($| {2}|[^ ])'
    AND length(VALUE) - length(replace(VALUE, ', ', '')) <= 2
)
CONSTRAINT name_reading_trim CHECK (
    VALUE !~ '^\s|\s$' AND VALUE !~ '[[:cntrl:]]'
);

COMMENT ON DOMAIN name_reading IS
'The reading of a person''s name, following NDL''s rules: at least one katakana
letter (U+30A1-U+30FA), no hiragana, CJK ideographs, full-width forms or
half-width katakana; every comma is followed by exactly one half-width space
and 「, 」 occurs at most once; no leading or trailing white space and no control
character. Latin letters, digits, spaces and symbols are allowed. The CHECKs
reject listed scripts rather than whitelist NDL''s sets, so Hangul, Cyrillic,
CJK Extension B and later, 々 and 〆 pass the database; the loader''s NFKC turns
U+3000 into a plain space. Title readings keep katakana_text. (collection-model:
A person''s preferred name and its reading; ADR-009 §2)';

ALTER TABLE 個人 ALTER COLUMN 優先名称の読み TYPE name_reading;

COMMENT ON COLUMN 個人.優先名称の読み IS
'Reading of the 優先名称 (NCR2018 §6.1.5), written by NDL''s rules: see the domain
name_reading (collection-model: A person''s preferred name and its reading;
ADR-009 §2)';

-- 典拠ID: the NDL Web NDL Authorities identifier. Entity IDs have been seen
-- with 8 digits (00960195) and 9 (001261422); see
-- docs/domain/bibliographic-data.md.
ALTER TABLE 個人
ADD COLUMN "典拠ID" text UNIQUE,
ADD CONSTRAINT "個人_典拠ID_check" CHECK ("典拠ID" ~ '^[0-9]{8,9}$');

COMMENT ON COLUMN 個人."典拠ID" IS
'NDL authority record ID: 8 or 9 digits, no prefix; unique when present
(collection-model: A person''s preferred name and its reading; ADR-009 §6)';

-- The comma form must agree across a name, its reading and its romaji.
ALTER TABLE 個人
ADD CONSTRAINT 個人_comma_form_check CHECK (
    (length(優先名称) - length(replace(優先名称, ', ', '')))
    = (length(優先名称の読み) - length(replace(優先名称の読み, ', ', '')))
    AND (length(優先名称の読み) - length(replace(優先名称の読み, ', ', '')))
    = (length(優先名称_ローマ字読み形) - length(replace(優先名称_ローマ字読み形, ', ', '')))
    AND length(優先名称の読み) - length(replace(優先名称の読み, ', ', '')) <= 2
);

COMMENT ON CONSTRAINT 個人_comma_form_check ON 個人 IS
'A name in family/given form carries one 「, 」 in all of 優先名称, 優先名称の読み
and 優先名称_ローマ字読み形, and a name without it carries none in any. A
structural check, not a spelling check: a deliberate exception to "no CHECK on
romaji" (collection-model: Comma form must be consistent; ADR-009 §3)';

-- Romaji display form: derived from the row, never stored (ADR-006).
CREATE FUNCTION romaji_display(p 個人)
RETURNS text
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT CASE
        WHEN p.優先名称_ローマ字読み形 LIKE '%, %'
            THEN upper(split_part(p.優先名称_ローマ字読み形, ', ', 1))
                || ' ' || split_part(p.優先名称_ローマ字読み形, ', ', 2)
        ELSE p.優先名称_ローマ字読み形
    END
$$;

COMMENT ON FUNCTION romaji_display(個人) IS
'The ローマ字読み形 in display form: 「Surname, Given」 shows as 「SURNAME Given」, and a
name without 「, 」 is unchanged. Computed, not stored (collection-model: Romaji
display form; ADR-009 §3)';

REVOKE EXECUTE ON FUNCTION romaji_display(個人) FROM public, anon;
GRANT EXECUTE ON FUNCTION romaji_display(個人) TO authenticated, discovery_worker, service_role;

-- The pen-name and circle arrays give way to their own tables in later steps.
ALTER TABLE 個人 DROP COLUMN pseudonyms, DROP COLUMN circle_names;

UPDATE ingest.load_target
SET
    written = written - 'pseudonyms' - 'circle_names',
    from_source = from_source - 'pseudonyms' - 'circle_names'
WHERE target_table = '個人';
