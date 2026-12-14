-- related-works, migration 2: the anthology flag on 著作 (specs:
-- catalog/collection-model; ADR-011 §2).

ALTER TABLE 著作 ADD COLUMN アンソロジー boolean NOT NULL DEFAULT false;

COMMENT ON COLUMN 著作.アンソロジー IS
'Whether the 著作 is an anthology: a collection of contributions by several
creators. A flag on the 著作, not an edition type, so every 巻 of it follows
(collection-model: A 著作 is marked as an anthology; ADR-011 §2)';

COMMENT ON TYPE edition_type IS
'The kinds of edition a run can be. アンソロジー (anthology) is unused: an anthology
is a 著作 with the アンソロジー flag, not an edition type (ADR-011 §2)';
