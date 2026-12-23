-- doujinshi-credit-order: 同人誌_関連 keeps its credits in order, so the 同人誌
-- step can load each record's 作家 in Airtable's link order (change
-- doujinshi-loads, design D1, D2 and D9; spec catalog/doujinshi, "A 同人誌
-- credits the people who made it").
--
-- Nothing has written the table yet, so the backfill most likely fills no
-- row; it orders any row there is by when it was made.

ALTER TABLE 同人誌_関連 ADD COLUMN display_order integer;

UPDATE 同人誌_関連 AS c
SET display_order = n.display_order
FROM (
    SELECT
        同人誌_id,
        個人_id,
        row_number() OVER (PARTITION BY 同人誌_id ORDER BY created_at, 個人_id) AS display_order
    FROM 同人誌_関連
) AS n
WHERE c.同人誌_id = n.同人誌_id AND c.個人_id = n.個人_id;

ALTER TABLE 同人誌_関連
ALTER COLUMN display_order SET NOT NULL,
ADD CONSTRAINT 同人誌_関連_display_order_check CHECK (display_order > 0),
ADD CONSTRAINT 同人誌_関連_同人誌_id_display_order_key UNIQUE (同人誌_id, display_order)
DEFERRABLE INITIALLY IMMEDIATE;

COMMENT ON TABLE 同人誌_関連 IS
'A 個人 who made a 同人誌, each at most once, at a distinct position: the
participation ADR-001 §7 records, with the name as credited when it differs. A
credited 個人 need not be a member of the 同人誌''s circles
(catalog/doujinshi; ADR-001 §7; ADR-009 §1).
FD: 同人誌_id, 個人_id -> display_order, credited_name';

COMMENT ON COLUMN 同人誌_関連.display_order IS
'The credit''s position, from 1: the order the 同人誌 credits its makers in
(catalog/doujinshi)';

COMMENT ON CONSTRAINT 同人誌_関連_同人誌_id_display_order_key ON 同人誌_関連 IS
'One 個人 per position. DEFERRABLE, so a transaction can rewrite the order
(catalog/doujinshi)';
