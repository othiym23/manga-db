BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(99);

-- Renamed identifiers (migration 20261206001100, change apply-naming-rule):
-- every name is one language, and every Japanese word has a sourced glossary
-- row (ADR-008). The spec scenarios are in 010 (format views, owned counts)
-- and 100 (連載状況, discovery); this file pins the renames themselves.

-- The old names are gone
SELECT hasnt_table('section_シリーズ', 'Table section_シリーズ is renamed or dropped');
SELECT hasnt_table('section_統制語', 'Table section_統制語 is renamed or dropped');
SELECT hasnt_table('体現形_シリーズ_review', 'Table 体現形_シリーズ_review is renamed or dropped');
SELECT hasnt_table('小売店_section', 'Table 小売店_section is renamed or dropped');
SELECT hasnt_table('doujinshi', 'Table doujinshi is renamed or dropped');
SELECT hasnt_table('doujinshi_creator', 'Table doujinshi_creator is renamed or dropped');
SELECT hasnt_table('doujinshi_covers', 'Table doujinshi_covers is renamed or dropped');
SELECT hasnt_table('serialization_status_label', 'Table serialization_status_label is renamed or dropped');
SELECT hasnt_view('run_所持', 'View run_所持 is renamed');
SELECT hasnt_view('unknown_関連', 'View unknown_関連 is renamed');
SELECT hasnt_view('シリーズ_review_queue', 'View シリーズ_review_queue is renamed');
SELECT hasnt_view('付与_applied', 'View 付与_applied is renamed');
SELECT hasnt_view('体現形_effective_結合商標', 'View 体現形_effective_結合商標 is renamed');
SELECT hasnt_view('体現形_summary', 'View 体現形_summary is renamed');
SELECT hasnt_view('個人_works', 'View 個人_works is renamed');
SELECT hasnt_view('巻_effective_統制語', 'View 巻_effective_統制語 is renamed');
SELECT hasnt_view('著作_effective_統制語', 'View 著作_effective_統制語 is renamed');
SELECT hasnt_function('assert_体現形_シリーズ_rules', 'Function assert_体現形_シリーズ_rules is renamed');
SELECT hasnt_function('assign_個別資料_copy_number', 'Function assign_個別資料_copy_number is renamed');
SELECT hasnt_function('check_シリーズ_出版社', 'Function check_シリーズ_出版社 is renamed');
SELECT hasnt_function('check_体現形_シリーズ', 'Function check_体現形_シリーズ is renamed');
SELECT hasnt_function('check_体現形_シリーズ_delete', 'Function check_体現形_シリーズ_delete is renamed');
SELECT hasnt_function('check_体現形_シリーズ_review', 'Function check_体現形_シリーズ_review is renamed');
SELECT hasnt_function('check_体現形_出版社', 'Function check_体現形_出版社 is renamed');
SELECT hasnt_function('check_体現形_結合商標', 'Function check_体現形_結合商標 is renamed');
SELECT hasnt_function('check_結合商標_owner', 'Function check_結合商標_owner is renamed');
SELECT hasnt_function('check_統制語_counts_as_content', 'Function check_統制語_counts_as_content is renamed');
SELECT hasnt_function('fill_内容細目', 'Function fill_内容細目 is renamed');
SELECT hasnt_function('normalize_体現形_isbn', 'Function normalize_体現形_isbn is renamed');
SELECT hasnt_type('serialization_status', 'Type serialization_status is renamed');
SELECT hasnt_type('付与_source', 'Type 付与_source is renamed');
SELECT hasnt_type('関連_level', 'Type 関連_level is renamed');
SELECT hasnt_column('publisher_relationships', 'related_出版社_id', 'publisher_relationships.related_出版社_id is renamed');
SELECT hasnt_column('内容細目', 'contents_type_統制語_id', '内容細目.contents_type_統制語_id is renamed');
SELECT hasnt_column('個別資料', 'doujinshi_id', '個別資料.doujinshi_id is renamed');
SELECT hasnt_column('個人', 'namae_romaji', '個人.namae_romaji is renamed');
SELECT hasnt_column('体現形', '書籍jan', '体現形.書籍jan is renamed');
SELECT hasnt_column('著作', 'serialization_status', '著作.serialization_status is renamed');
SELECT hasnt_column('売場_シリーズ', 'section_id', '売場_シリーズ.section_id is renamed');
SELECT hasnt_column('売場_統制語', 'section_id', '売場_統制語.section_id is renamed');

-- The new names exist
SELECT has_table('売場_シリーズ', 'Table 売場_シリーズ exists');
SELECT has_table('売場_統制語', 'Table 売場_統制語 exists');
SELECT has_table('体現形_シリーズ_未確認', 'Table 体現形_シリーズ_未確認 exists');
SELECT has_table('小売店_売場', 'Table 小売店_売場 exists');
SELECT has_table('同人誌', 'Table 同人誌 exists');
SELECT has_table('同人誌_関連', 'Table 同人誌_関連 exists');
SELECT has_table('同人誌_書影', 'Table 同人誌_書影 exists');
SELECT has_view('edition_run_holdings', 'View edition_run_holdings exists');
SELECT has_view('関連_不明', 'View 関連_不明 exists');
SELECT has_view('体現形_シリーズ_未確認_一覧', 'View 体現形_シリーズ_未確認_一覧 exists');
SELECT has_view('付与_実効', 'View 付与_実効 exists');
SELECT has_view('体現形_実効_結合商標', 'View 体現形_実効_結合商標 exists');
SELECT has_view('体現形_一覧', 'View 体現形_一覧 exists');
SELECT has_view('個人_巻', 'View 個人_巻 exists');
SELECT has_view('巻_実効_統制語', 'View 巻_実効_統制語 exists');
SELECT has_view('著作_実効_統制語', 'View 著作_実効_統制語 exists');
SELECT has_view('紙単行本', 'View 紙単行本 exists');
SELECT has_view('電子単行本', 'View 電子単行本 exists');
SELECT has_view('体現形_冊子', 'View 体現形_冊子 exists');
SELECT has_view('体現形_オンライン資料', 'View 体現形_オンライン資料 exists');
SELECT has_function('体現形_シリーズ_規則_検査', 'Function 体現形_シリーズ_規則_検査 exists');
SELECT has_function('個別資料_番号_付与', 'Function 個別資料_番号_付与 exists');
SELECT has_function('シリーズ_出版社_検査', 'Function シリーズ_出版社_検査 exists');
SELECT has_function('体現形_シリーズ_検査', 'Function 体現形_シリーズ_検査 exists');
SELECT has_function('体現形_シリーズ_削除_検査', 'Function 体現形_シリーズ_削除_検査 exists');
SELECT has_function('体現形_シリーズ_未確認_検査', 'Function 体現形_シリーズ_未確認_検査 exists');
SELECT has_function('体現形_出版社_検査', 'Function 体現形_出版社_検査 exists');
SELECT has_function('体現形_結合商標_検査', 'Function 体現形_結合商標_検査 exists');
SELECT has_function('結合商標_帰属_検査', 'Function 結合商標_帰属_検査 exists');
SELECT has_function('統制語_検査', 'Function 統制語_検査 exists');
SELECT has_function('内容細目_補完', 'Function 内容細目_補完 exists');
SELECT has_function('体現形_isbn_正規化', 'Function 体現形_isbn_正規化 exists');
SELECT has_type('連載状況', 'Type 連載状況 exists');
SELECT has_type('付与_出所', 'Type 付与_出所 exists');
SELECT has_type('関連_実体', 'Type 関連_実体 exists');
SELECT has_column('publisher_relationships', '関連先_出版社_id', 'publisher_relationships has 関連先_出版社_id');
SELECT has_column('内容細目', '種別_統制語_id', '内容細目 has 種別_統制語_id');
SELECT has_column('個別資料', '同人誌_id', '個別資料 has 同人誌_id');
SELECT has_column('個人', '優先名称_ローマ字読み形', '個人 has 優先名称_ローマ字読み形');
SELECT has_column('体現形', '書籍JANコード', '体現形 has 書籍JANコード');
SELECT has_column('著作', '連載状況', '著作 has 連載状況');
SELECT has_column('売場_シリーズ', '売場_id', '売場_シリーズ has 売場_id');
SELECT has_column('売場_統制語', '売場_id', '売場_統制語 has 売場_id');
SELECT has_column('体現形_一覧', '著作の優先タイトル', 'View 体現形_一覧 outputs 著作の優先タイトル');
SELECT has_column('purchase_list', '著作の優先タイトル', 'View purchase_list outputs 著作の優先タイトル');
SELECT has_column('紙単行本', '著作の優先タイトル', 'View 紙単行本 outputs 著作の優先タイトル');
SELECT has_column('体現形_シリーズ_未確認_一覧', '著作の優先タイトル', 'View 体現形_シリーズ_未確認_一覧 outputs 著作の優先タイトル');
SELECT has_column('edition_run_holdings', '所蔵', 'View edition_run_holdings outputs 所蔵');
SELECT has_column('content_gaps', '内容細目_不明_巻', 'View content_gaps outputs 内容細目_不明_巻');
SELECT ok(
    (SELECT proargnames @> ARRAY['著作の優先タイトル', '個別資料_id', 'item_statuses']
     FROM pg_proc WHERE proname = 'isbn_lookup'),
    'isbn_lookup returns 著作の優先タイトル, 個別資料_id and item_statuses'
);
SELECT enum_has_labels(
    'edition_type',
    ARRAY['雑誌', '合本', 'アンソロジー', '完全版', '単行本', '文庫版', '愛蔵版', 'ワイド版', 'コピー本', '新装版', '2-in-1', '小冊子'],
    'edition_type has Japanese values in the original order, with 2-in-1 kept'
);
SELECT enum_has_labels('付与_出所', ARRAY['所有者', '取込'], '付与_出所 has 所有者 and 取込');
SELECT enum_has_labels(
    'vocabulary_role', ARRAY['対象利用者', '著作の形式', '内容細目_種別'], 'vocabulary_role values are Japanese'
);

-- Review Focus: derived names follow their tables, columns and functions
SELECT is_empty(
    $$ SELECT conname FROM pg_constraint WHERE connamespace = 'public'::regnamespace AND conname ~ 'section_|_section|doujinshi(?!_entry)|_review|serialization_status|書籍jan|contents_type_統制語|related_出版社|namae_romaji|^check_|^assert_|^assign_|^fill_|^normalize_' $$,
    'No constraint keeps an old name'
);
SELECT is_empty(
    $$ SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind IN ('i', 'S') AND relname ~ 'section_|_section|doujinshi(?!_entry)|_review|serialization_status|書籍jan|contents_type_統制語|related_出版社|namae_romaji|^check_|^assert_|^assign_|^fill_|^normalize_' $$,
    'No index or sequence keeps an old name'
);
SELECT is_empty(
    $$ SELECT t.tgname FROM pg_trigger AS t JOIN pg_class AS c ON t.tgrelid = c.oid
       WHERE c.relnamespace = 'public'::regnamespace AND NOT t.tgisinternal AND t.tgname ~ 'section_|_section|doujinshi(?!_entry)|_review|serialization_status|書籍jan|contents_type_統制語|related_出版社|namae_romaji|^check_|^assert_|^assign_|^fill_|^normalize_' $$,
    'No trigger keeps an old name'
);

-- Review Focus 1: function bodies name no old identifier or old enum value
-- (record_doujinshi and attach_doujinshi_cover are exempt by exact name, #518)
SELECT is_empty(
    $$
        SELECT proname FROM pg_proc
        WHERE pronamespace = 'public'::regnamespace
          AND prosrc ~ ('section_シリーズ|section_統制語|小売店_section|section_id|(?<!catalog/)(?<!record_)(?<!attach_)doujinshi(?!_purchase_list|_entry|-entry)|\w(record|attach)_doujinshi|record_doujinshi\w|attach_doujinshi(?!_cover\M)|_review|serialization_status|書籍jan|'
                     || 'contents_type_統制語|related_出版社|namae_romaji|著作_title|run_所持|unknown_関連|付与_applied|_effective_|'
                     || '体現形_summary|個人_works|contents_unknown|個別資料_ids|個別資料_statuses|'
                     || '''(tankoubon|bunkoban|kanzenban|aizouban|wideban|copybon|shinsoban|magazine|omnibus|anthology|chapbook|'
                     || 'import|contents_type|ongoing|completed|cancelled|hiatus)'''
                     || '|assert_体現形_シリーズ_rules|check_|fill_内容細目|assign_個別資料|normalize_体現形|'
                     || '付与_source|関連_level|source = ''owner''')
    $$,
    'No function body names an old identifier or enum value'
);

-- Review Focus 2: no table or view column keeps an old English or romanized
-- name (the naming check cannot see romanized Japanese)
SELECT is_empty(
    $$
        SELECT c.relname || '.' || a.attname
        FROM pg_attribute AS a JOIN pg_class AS c ON a.attrelid = c.oid
        WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'v', 'm')
          AND a.attnum > 0 AND NOT a.attisdropped
          AND a.attname ~ '(doujinshi(?!_entry)|serialization_status|namae_romaji|related_出版社|書籍jan|^section_id$)'
          AND NOT (c.relname = 'section_purchase_list' AND a.attname = 'section_id')
    $$,
    'No column keeps an old English or romanized name'
);

-- Comments are API documentation (PostgREST): none names an old identifier.
-- The spec name catalog/doujinshi, the view doujinshi_purchase_list, and
-- doujinshi-entry's names (the change, record_doujinshi, attach_doujinshi_cover,
-- doujinshi_entry…)
-- are not old identifiers (ADR-010 §3: doujinshi as a loanword). The two
-- function names are exempt exactly, on both sides: the lookbehinds alone
-- would pass any *record_doujinshi* or *attach_doujinshi* name (#518).
SELECT is_empty(
    $$
        SELECT description FROM pg_description
        WHERE description ~ ('contents_unknown_巻|edition_type magazine|(?<!catalog/)(?<!record_)(?<!attach_)doujinshi(?!_purchase_list|_entry|-entry)|\w(record|attach)_doujinshi|record_doujinshi\w|attach_doujinshi(?!_cover\M)|contents_type_統制語|'
                             || 'run_所持|付与_applied|体現形_summary|serialization_status')
    $$,
    'No comment names an old identifier'
);

SELECT * FROM finish(true);
ROLLBACK;
