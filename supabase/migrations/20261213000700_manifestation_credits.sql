-- related-works, migration 3: 挿絵者 and 著者 on a 体現形, and a review queue
-- that reaches credits on a 体現形 (specs: catalog/credits; ADR-011 §3).

-- NCR2018 places 挿絵者 at 表現形 (#C.2.2A); a volume's illustrator (a light
-- novel's 挿絵画家) can differ from one volume to the next, so the owner also
-- records it at 体現形.
INSERT INTO 関連指示子 (name, level, source, jpo_onix_code)
SELECT
    '挿絵者',
    '体現形',
    'owner (ADR-011 §3); NCR2018 places 挿絵者 at 表現形 (#C.2.2A)',
    jpo_onix_code
FROM 関連指示子
WHERE name = '挿絵者' AND level = '表現形';

-- NCR2018 places 著者 at 著作 (付録C.2); a 書籍 anthology's writers are
-- credited on the volume that prints them, so the owner also records 著者 at
-- 体現形 (owner decision, 2026-12-13, after the Task 14 rehearsal).
INSERT INTO 関連指示子 (name, level, source, jpo_onix_code)
SELECT
    '著者',
    '体現形',
    'owner (ADR-011 §3); NCR2018 places 著者 at 著作 (付録C.2)',
    jpo_onix_code
FROM 関連指示子
WHERE name = '著者' AND level = '著作';

COMMENT ON TABLE 関連指示子 IS
'A relationship designator (NCR2018 §44.0.5, 付録C.2) and the level it applies to. unknown
exists at every level, so the same name may appear once per level. 挿絵者 is at 表現形 and
著者 at 著作 in NCR2018; the owner adds a 体現形 挿絵者 row for a volume''s own illustrator
and a 体現形 著者 row for the writer of one anthology volume (ADR-011 §3)';
COMMENT ON COLUMN 関連指示子.source IS
'Where the designator comes from: NCR2018 付録C.2 for the seeded ones, owner for unknown
and for the 体現形 挿絵者 and 体現形 著者 (ADR-011 §3)';

-- 著作_id and title come from the credit's 著作, else through its 表現形,
-- else through its 体現形 → 巻 → 表現形; 巻次 is that 体現形's 巻.
CREATE OR REPLACE VIEW 関連_不明 WITH (security_invoker = true) AS
SELECT
    a.id AS 関連_id,
    a.個人_id,
    p.優先名称,
    a.level,
    coalesce(a.著作_id, e.著作_id, h.著作_id) AS 著作_id,
    w.title,
    a.表現形_id,
    a.体現形_id,
    a.notes,
    k.巻次
FROM 関連 AS a
INNER JOIN 個人 AS p ON a.個人_id = p.id
LEFT JOIN 表現形 AS e ON a.表現形_id = e.id
LEFT JOIN 体現形 AS t ON a.体現形_id = t.id
LEFT JOIN 巻 AS k ON t.巻_id = k.id
LEFT JOIN 表現形 AS h ON k.表現形_id = h.id
LEFT JOIN 著作 AS w ON coalesce(a.著作_id, e.著作_id, h.著作_id) = w.id
WHERE a.関連指示子 = 'unknown';

COMMENT ON VIEW 関連_不明 IS
'Review queue: credits with role unknown, at any level, with the 個人 and the 著作
(through the 表現形 or 体現形 when the credit is not on the 著作) and, for a 体現形,
its 巻次; give each its role by updating 関連指示子 (spec catalog/credits)';
