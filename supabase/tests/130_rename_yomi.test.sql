-- rename-yomi: the reading column uses the standard's word, 読み (NCR2018,
-- NDL), not JPRO's field label ヨミ (#26, ADR-008).
BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(9);

SELECT hasnt_column('シリーズ', 'ヨミ', 'シリーズ has no column ヨミ');
SELECT has_column('シリーズ', '読み', 'シリーズ has 読み');
SELECT col_type_is('シリーズ', '読み', 'katakana_text', 'シリーズ.読み is katakana_text');
SELECT hasnt_column('著作', 'ヨミ', '著作 has no column ヨミ');
SELECT has_column('著作', '読み', '著作 has 読み');
SELECT col_type_is('著作', '読み', 'katakana_text', '著作.読み is katakana_text');
SELECT hasnt_column('表現形', 'ヨミ', '表現形 has no column ヨミ');
SELECT has_column('表現形', '読み', '表現形 has 読み');
SELECT col_type_is('表現形', '読み', 'katakana_text', '表現形.読み is katakana_text');

SELECT * FROM finish(true);
ROLLBACK;
