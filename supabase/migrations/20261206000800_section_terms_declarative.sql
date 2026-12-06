-- Section terms by declarative constraint (owner decision 2026-12-05:
-- declarative constraints over triggers). section_統制語 carries its term's
-- role as a discriminator column under a composite FK to 統制語 (id, role),
-- as 関連.level and 内容細目.contents_type_role do (ADR-006 §7), and a CHECK
-- keeps contents types out. This replaces the two triggers of the
-- store-layout migration.

--
-- 統制語 follows its vocabulary's role. The composite FK to vocabulary
-- (id, role) had no ON UPDATE action, so a vocabulary with terms could not
-- change role at all; with CASCADE the change reaches 統制語, and from there
-- section_統制語, whose CHECK decides.
--

ALTER TABLE 統制語
DROP CONSTRAINT 統制語_vocabulary_id_role_fkey,
ADD CONSTRAINT 統制語_vocabulary_id_role_fkey FOREIGN KEY (vocabulary_id, role)
REFERENCES vocabulary (id, role) ON UPDATE CASCADE ON DELETE RESTRICT;

COMMENT ON COLUMN 統制語.role IS
'Always its vocabulary''s role, enforced by the composite FK, which cascades a vocabulary''s '
'role change';

--
-- section_統制語: role column, composite FK, CHECK
--

DROP TRIGGER section_統制語_check_role ON section_統制語;
DROP FUNCTION section_統制語_check_role();
DROP TRIGGER 統制語_check_section_role ON 統制語;
DROP FUNCTION 統制語_check_section_role();

ALTER TABLE section_統制語 ADD COLUMN role vocabulary_role;

UPDATE section_統制語 AS s SET role = u.role
FROM 統制語 AS u
WHERE s.統制語_id = u.id;

ALTER TABLE section_統制語
ALTER COLUMN role SET NOT NULL,
DROP CONSTRAINT section_統制語_統制語_id_fkey,
ADD CONSTRAINT section_統制語_統制語_id_role_fkey FOREIGN KEY (統制語_id, role)
REFERENCES 統制語 (id, role) ON UPDATE CASCADE ON DELETE RESTRICT,
ADD CONSTRAINT section_統制語_role_check CHECK (role <> 'contents_type');

DROP INDEX section_統制語_統制語_id_idx;
CREATE INDEX section_統制語_統制語_id_role_idx ON section_統制語 (統制語_id, role);

COMMENT ON TABLE section_統制語 IS
'A classification term (audience, genre or form; never a contents type) found in a section
FD: 統制語_id -> role';
COMMENT ON COLUMN section_統制語.role IS
'Always its term''s role: a discriminator column under the composite FK to 統制語 (id, role), '
'which cascades a role change here, where the CHECK rejects contents_type. Declarative, so '
'race-free under any isolation level (ADR-006 §7; owner decision 2026-12-05)';
COMMENT ON CONSTRAINT section_統制語_role_check ON section_統制語 IS
'Only classification terms are found in sections, never contents types';
