-- Source the glossary identifiers (change source-glossary-identifiers). The
-- owner's 2026-12-05 glossary review found three identifiers the cited sources
-- do not support, and nothing is deployed yet:
--   付録 -> 付属・付加, NCR2018's 体現形-level designator (付録C.1 #C.1.3.4),
--     with its columns named after NCR2018's 記述対象 and 関連先 (§1.3, §43.0.4);
--   個人.名前 / 名前カナ -> 優先名称 / 優先名称の読み (NCR2018 §6.1, §6.1.5);
--   連載状況 -> serialization_status: no source defines a serialization status,
--     so the identifiers are English (ADR-004) and the Japanese words become
--     display labels in serialization_status_label.
-- Renames keep the stored data. The column default and due_discovery_source
-- refer to enum values by OID, so they follow RENAME VALUE.

--
-- Serialization status
--

ALTER TYPE 連載状況 RENAME VALUE '連載中' TO 'ongoing';
ALTER TYPE 連載状況 RENAME VALUE '完結' TO 'completed';
ALTER TYPE 連載状況 RENAME VALUE '打ち切り' TO 'cancelled';
ALTER TYPE 連載状況 RENAME VALUE '休載' TO 'hiatus';
ALTER TYPE 連載状況 RENAME TO serialization_status;
ALTER TABLE 著作 RENAME COLUMN 連載状況 TO serialization_status;

COMMENT ON TYPE serialization_status IS
'Whether a 著作 is still being serialized. English because no standard defines these values '
'(ADR-004); the Japanese display labels are in serialization_status_label';
COMMENT ON VIEW due_discovery_source IS
'Routine discovery''s source list: enabled sources of 表現形 whose 著作 is not completed or '
'cancelled, least recently checked first (spec catalog/discovery-bookkeeping)';

CREATE TABLE serialization_status_label (
    serialization_status serialization_status PRIMARY KEY,
    label_ja text NOT NULL UNIQUE,
    label_en text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE serialization_status_label IS
'Display labels for serialization_status. The Japanese words have no source, so they are '
'labels, not identifiers (ADR-004).
FD: serialization_status -> label_ja, label_en
FD: label_ja -> serialization_status, label_en
FD: label_en -> serialization_status, label_ja';

CREATE TRIGGER set_serialization_status_label_modified_at BEFORE UPDATE
ON serialization_status_label
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

INSERT INTO serialization_status_label (serialization_status, label_ja, label_en) VALUES
    ('ongoing', '連載中', 'ongoing'),
    ('completed', '完結', 'completed'),
    ('cancelled', '打ち切り', 'cancelled'),
    ('hiatus', '休載', 'on hiatus');

--
-- 付属・付加
--

ALTER TABLE 付録 RENAME TO 付属・付加;
ALTER TABLE 付属・付加 RENAME COLUMN 体現形_id TO 関連先_体現形_id;
ALTER TABLE 付属・付加 RENAME COLUMN accompanies_体現形_id TO 記述対象_体現形_id;
ALTER TABLE 付属・付加 RENAME CONSTRAINT 付録_pkey TO "付属・付加_pkey";
ALTER TABLE 付属・付加 RENAME CONSTRAINT 付録_not_self_check TO "付属・付加_not_self_check";
ALTER TABLE 付属・付加 RENAME CONSTRAINT 付録_体現形_id_fkey TO "付属・付加_関連先_体現形_id_fkey";
ALTER TABLE 付属・付加
RENAME CONSTRAINT 付録_accompanies_体現形_id_fkey TO "付属・付加_記述対象_体現形_id_fkey";
ALTER INDEX 付録_accompanies_体現形_id_idx RENAME TO 付属・付加_記述対象_体現形_id_idx;
ALTER TRIGGER set_付録_modified_at ON 付属・付加 RENAME TO set_付属・付加_modified_at;

COMMENT ON TABLE 付属・付加 IS
'関連先_体現形_id was issued with 記述対象_体現形_id, with no relationship between their '
'contents: a bonus such as a shop 小冊子 (NCR2018 付録C.1 #C.1.3.4 付属・付加 (体現形)). The bonus '
'is its own 巻 in a chapbook run, with its own 個別資料, so it never counts toward the main '
'run''s 所持';

--
-- 個人
--

ALTER TABLE 個人 RENAME COLUMN 名前 TO 優先名称;
ALTER TABLE 個人 RENAME COLUMN 名前カナ TO 優先名称の読み;
ALTER VIEW unknown_関連 RENAME COLUMN 名前 TO 優先名称;

COMMENT ON COLUMN 個人.優先名称 IS
'The name chosen to identify the person (NCR2018 §6.1)';
COMMENT ON COLUMN 個人.優先名称の読み IS
'Katakana reading of the 優先名称 (NCR2018 §6.1.5; ADR-001 §10)';
