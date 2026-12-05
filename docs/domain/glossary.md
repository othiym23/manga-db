# 用語集 — Glossary

Status: draft

This glossary is the authority for Japanese terms in the schema, specs, and UI.
Before a Japanese identifier appears in `manga.sql`, its row here must have
`verified` status and a source.

**Columns:**

- **用語:** the term exactly as written in the cited source. JPRO field labels
  keep their 【】 form in the Source column.
- **読み:** reading in katakana. Particles and long vowels follow NDL rules (see
  `bibliographic-data.md`).
- **Gloss:** short English equivalent.
- **Definition:** one sentence. See the topic file for more.
- **Source:** the primary source where the term is used in this sense.
- **Schema:** the identifier currently using this term, if any.
- **Status:** `unverified` (Claude-drafted, sourced) or `verified` (owner
  reviewed).

**Source keys:**

- **手引き2025:** 日本図書コード管理センター,
  [ISBN・日本図書コード・書籍JANコード利用の手引き 2025年版](https://isbn.jpo.or.jp/doc/ISBN_jp2025.pdf).
- **雑誌コード2025:**
  雑誌コード管理センター, 雑誌コード／定期刊行物JANコードguide, 2025 edition
  (see `identifiers.md`).
- **JPROマニュアル:**
  [JPRO 登録マニュアル 2024-03-11](https://jpro2.jpo.or.jp/documents/jpro_manual_20240311.pdf).
- **JPO-ONIX:**
  [JPO ONIX データ仕様](https://jpo.or.jp/topics/data/20160113a_jpoinfo.pdf)
  (2016).
- **NDL読み:**
  [国立国会図書館 読みの付与](https://www.ndl.go.jp/file/data/catstandards/characters/yomi_202101.pdf)
  (2021, updated 2025-08).
- **DC-NDL:**
  [DC-NDL (RDF) ver.3.0](https://ndlsearch.ndl.go.jp/file/renkei/dcndl/version3/dcndl_rdf_format_ver.3.0_20260401.pdf)
  (2026-04-01).
- **国税庁:**
  [軽減税率制度](https://www.nta.go.jp/taxes/shiraberu/zeimokubetsu/shohi/keigenzeiritsu/index.htm).
- **NCR2018:** 日本図書館協会,
  [日本目録規則2018年版](https://www.jla.or.jp/committees/mokuroku/ncr2018/)
  (chapter PDFs, updated 2026-07-01). Prefer it over NCR2018解説 and NDL図解.
- **NCR2018解説:**
  国立情報学研究所, 『日本目録規則2018年版』準拠後のNACSIS-CAT 解説編
  (2024-09),
  [PDF](https://contents.nii.ac.jp/sites/default/files/hrd/2024-09/ncr2018_02.pdf).
- **NDL図解:**
  国立国会図書館, 図解 よくわかるNCR2018 (2024年度版),
  [PDF](https://www.ndl.go.jp/file/data/ncr/zukai_ncr2018.pdf).
- **東京マガジンバンク:**
  都立多摩図書館, 東京マガジンバンク「知っていると便利」1 テーマ別雑誌リスト (2025.3),
  [PDF](https://www.library.metro.tokyo.lg.jp/search/uploads/tama_benri_1_2025.pdf)
  (library guide; secondary for classification).

## Identifiers and codes (see `identifiers.md`)

| 用語                | 読み                           | Gloss                       | Definition                                                                                               | Source              | Schema             | Status     |
| ------------------- | ------------------------------ | --------------------------- | -------------------------------------------------------------------------------------------------------- | ------------------- | ------------------ | ---------- |
| 日本図書コード      | ニホントショコード             | Japanese book code          | ISBN plus 分類記号 (Cコード) plus 価格記号, printed together on the book.                                | 手引き2025 p.22     |                    | unverified |
| 分類記号（Cコード） | ブンルイキゴウ（シーコード）   | C-code                      | 4 digits: 販売対象, 発行形態, and two digits of 内容 (大分類・中分類).                                   | 手引き2025 pp.23–24 |                    | unverified |
| 販売対象            | ハンバイタイショウ             | sales target                | 1st digit of the Cコード (0 一般 … 9 雑誌扱いコミックスおよびムック).                                    | 手引き2025 p.24     |                    | unverified |
| 発行形態            | ハッコウケイタイ               | publication format          | 2nd digit of the Cコード (0 単行本, 1 文庫, … 9 コミックス).                                             | 手引き2025 p.24     |                    | unverified |
| 価格記号            | カカクキゴウ                   | price symbol                | `¥` + up to 5 digits of 本体価格 + `E` ("End"), closing the 日本図書コード.                              | 手引き2025 p.24     |                    | unverified |
| 本体価格            | ホンタイカカク                 | pre-tax retail price        | Retail price excluding consumption tax; the basis of trade between publishers, 取次 and bookstores.      | 手引き2025 p.24     |                    | unverified |
| 書籍JANコード       | ショセキジャンコード           | book JAN code               | Two-tier barcode: ISBN as EAN-13, then `192` + Cコード + 5-digit 本体価格 + check digit.                 | 手引き2025          | `releases.書籍jan` | unverified |
| 雑誌コード          | ザッシコード                   | magazine code               | 5-digit number identifying a magazine title (and 雑誌扱いコミックス/ムック).                             | 雑誌コード2025      |                    | unverified |
| 定期刊行物JANコード | テイキカンコウブツジャンコード | periodical JAN code         | 18-digit barcode: 491 + year + 雑誌コード + issue + check digit, plus a 5-digit price add-on.            | 雑誌コード2025      |                    | unverified |
| 雑誌扱いコミックス  | ザッシアツカイコミックス       | magazine-channel comics     | Comics volumes distributed as magazines; they carry both a 雑誌コード and an ISBN (Cコード 99xx).        | 手引き2025 §3-2     |                    | unverified |
| 総額表示            | ソウガクヒョウジ               | tax-inclusive price display | Requirement (since 2021-04-01) that prices shown to consumers include consumption tax.                   | 手引き2025; 国税庁  |                    | unverified |
| 軽減税率            | ケイゲンゼイリツ               | reduced tax rate            | The 8% rate. It covers subscription newspapers issued at least twice weekly, but not books or magazines. | 国税庁              |                    | unverified |

## Bibliographic fields (see `bibliographic-data.md`)

| 用語               | 読み                              | Gloss                           | Definition                                                                                                  | Source                                | Schema                    | Status     |
| ------------------ | --------------------------------- | ------------------------------- | ----------------------------------------------------------------------------------------------------------- | ------------------------------------- | ------------------------- | ---------- |
| 書名               | ショメイ                          | title                           | The title of the book.                                                                                      | JPROマニュアル 【書名】               |                           | unverified |
| 書名ヨミ           | ショメイヨミ                      | title reading                   | Full-width katakana reading of the title, including the 巻次. Some sections label it 【書名カナ】.          | JPROマニュアル 【書名ヨミ】           |                           | unverified |
| 書名巻次・誌名巻次 | ショメイカンジ・シメイカンジ      | volume designation              | The 巻次 exactly as given in the 奥付 (上・中・下巻, 第1巻, …).                                             | JPROマニュアル 【書名巻次・誌名巻次】 |                           | unverified |
| 巻次               | カンジ                            | volume designation              | The volume designation of a multi-volume work, recorded as printed.                                         | JPROマニュアル                        |                           | unverified |
| シリーズ名         | シリーズメイ                      | series name                     | Grouping of works with different titles that share a setting, characters, or theme.                         | JPROマニュアル 【シリーズ名】         |                           | unverified |
| レーベル           | レーベル                          | label, imprint                  | Broadly what is called a 叢書: the brand name a bookstore uses to give a line its own shelf space.          | JPROマニュアル 【レーベル】           |                           | unverified |
| 叢書               | ソウショ                          | series (publisher's line)       | The broader term that JPRO's レーベル falls under.                                                          | JPROマニュアル 【レーベル】           |                           | unverified |
| 発行元出版社       | ハッコウモトシュッパンシャ        | publisher of record             | The publishing company that issues the book. The default publisher field in JPRO.                           | JPROマニュアル                        |                           | unverified |
| 著者名             | チョシャメイ                      | contributor name                | Name of a contributor as credited. JPRO numbers repeated contributors (1), (2), ….                          | JPROマニュアル 【著者名(1)】          | (cf. `creators.名前`)     | unverified |
| 著者名ヨミ         | チョシャメイヨミ                  | contributor name reading        | Full-width katakana reading of the name, with a half-width space between family and given name.             | JPROマニュアル 【著者名ヨミ(1)】      | (cf. `creators.名前カナ`) | unverified |
| 著者区分           | チョシャクブン                    | contributor role                | Closed list of 10 roles (著・文・その他, 編集, 監修, 翻訳, イラスト, 原著, 企画・原案, 写真, 解説, 朗読).   | JPO-ONIX item 25                      |                           | unverified |
| 原著               | ゲンチョ                          | original work / original author | 著者区分 mapped to ONIX ContributorRole A38 (Original author).                                              | JPO-ONIX                              |                           | unverified |
| 企画・原案         | キカク・ゲンアン                  | concept / from an idea by       | 著者区分 mapped to ONIX ContributorRole A10 (From an idea by).                                              | JPO-ONIX                              |                           | unverified |
| 判型               | (ハンケイ／ハンガタ — unverified) | trim size / format              | Closed pick-list (A5, B5, B6, 文庫（A6）, 新書（B40）, 46, AB, B7, 菊, B4, 変形 variants …) plus actual mm. | JPROマニュアル 【判型】               |                           | unverified |
| ページ数           | ページスウ                        | page count                      | Number of pages, as an integer.                                                                             | JPROマニュアル 【ページ数】           |                           | unverified |
| 本体               | ホンタイ                          | pre-tax price (JPRO field)      | JPRO's price field for books, in yen, excluding tax. Required for registration.                             | JPROマニュアル 【本体】               |                           | unverified |
| 発売予定日         | ハツバイヨテイビ                  | scheduled on-sale date          | For consignment titles: 取次搬入予定日 + 2 business days. ONIX PublishingDateRole 01.                       | JPROマニュアル; JPO-ONIX              |                           | unverified |
| 発売協定日         | ハツバイキョウテイビ              | agreed release date             | Industry-agreed release date, when one exists. ONIX PublishingDateRole 02.                                  | JPROマニュアル; JPO-ONIX              |                           | unverified |
| 発行年月日         | ハッコウネンガッピ                | colophon date                   | The publication date printed in the 奥付 (for magazines, the date printed on the magazine).                 | JPROマニュアル 【発行年月日】         |                           | unverified |
| 取次搬入予定日     | トリツギハンニュウヨテイビ        | scheduled delivery to 取次      | Date stock is due at the distributor. Required, and cannot be later than the 発売予定日.                    | JPROマニュアル 【取次搬入予定日】     |                           | unverified |
| 奥付               | オクヅケ                          | colophon                        | The page carrying publication details, the source of 発行年月日 and 巻次.                                   | JPROマニュアル                        |                           | unverified |
| 取次               | トリツギ                          | book distributor (wholesaler)   | Intermediary between publishers and bookstores.                                                             | JPROマニュアル                        |                           | unverified |

## Readings and authority data

| 用語 | 読み       | Gloss      | Definition                                                                                                         | Source     | Schema | Status     |
| ---- | ---------- | ---------- | ------------------------------------------------------------------------------------------------------------------ | ---------- | ------ | ---------- |
| 読み | ヨミ       | reading    | Katakana transcription of a title or name, used for sorting and search.                                            | NDL読み    |        | unverified |
| 長音 | チョウオン | long vowel | Recorded with vowel kana (オ-row → ウ unless spelled お). ー is kept where the source or established usage has it. | NDL読み §4 |        | unverified |

## Existing schema terms under review

| 用語     | 読み       | Gloss          | Definition                                  | Source | Schema              | Status     |
| -------- | ---------- | -------------- | ------------------------------------------- | ------ | ------------------- | ---------- |
| 名前     | ナマエ     | name           | Creator's name as credited.                 | none   | `creators.名前`     | unverified |
| 名前カナ | ナマエカナ | name (reading) | Katakana reading of the name (ADR-001 §10). | none   | `creators.名前カナ` | unverified |

> **Open question (goal 1):** JPRO labels these fields 著者名 / 著者名ヨミ, and
> NDL uses 読み. No primary source found uses 名前 / 名前カナ. Decide in the
> Japanese-identifiers change whether to adopt the JPRO labels.

## Collection model and catalogue terms

Rows for the four-level model (著作/表現形/体現形/個別資料, 商品, 配本回数) and
for Airtable terms. Drafted 2026-12-04. Non-standard Airtable names are not rows
here; see the research notes. Terms with `none` in Source had no primary source
in the documents checked.

| 用語           | 読み                       | Gloss                           | Definition                                                                                                                                                                         | Source                                          | Schema | Status     |
| -------------- | -------------------------- | ------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------- | ------ | ---------- |
| 著作           | チョサク                   | work                            | NCR2018 entity for an abstract creation, realised by 表現形. A series spanning volumes is a 著作 in this sense (inferred, not stated in the source).                               | NCR2018解説; NDL図解                            |        | unverified |
| 表現形         | ヒョウゲンケイ             | expression                      | NCR2018 entity: a 著作 as realised in one language or form, shared by several 体現形.                                                                                              | NCR2018解説                                     |        | unverified |
| 体現形         | タイゲンケイ               | manifestation                   | NCR2018 entity: one published form, grouping the same 個別資料 as a single publication. Corresponds to one ISBN release (inferred).                                                | NCR2018解説                                     |        | unverified |
| 個別資料       | コベツシリョウ             | item (physical copy)            | NCR2018 entity: a physical individual copy, the unit held in 所蔵. DC-NDL calls this level 個体情報 (`dcndl:Item`). Digital copies are not addressed in the source.                | NCR2018解説; DC-NDL 3-1                         |        | unverified |
| 商品           | ショウヒン                 | product (release)               | JPO-ONIX registration unit with its own ProductForm, price and dates. One ISBN per 商品. E-books are registered with JPRO as well.                                                 | JPO-ONIX (Product, 1. ISBN); 手引き2025         |        | unverified |
| 配本回数       | ハイホンカイスウ           | publication order               | Sequence number of a volume's release within a publisher collection (for example 上巻 as the 2nd 配本). ONIX CollectionSequenceType 03.                                            | JPO-ONIX P.5 Collection, 21                     |        | unverified |
| 版             | ハン                       | edition                         | A revised issue with substantive content changes. It needs a new 書名記号 and 版 marking on the title (増補版, 第2版, 改訂版, 特別版 …). DC-NDL uses 版 for the edition statement. | 手引き2025 第3章 ④-1 ア; DC-NDL (edition)       |        | unverified |
| 刷             | サツ                       | impression (printing)           | A reprint of the same 版. It does not change the ISBN.                                                                                                                             | 手引き2025 第3章 ④-2 イ                         |        | unverified |
| 通常版         | ツウジョウバン             | regular edition                 | The standard edition, as distinct from 点字版 or audiobook versions. The 手引き treats a change of 発行形態 or medium as a new ISBN.                                               | 手引き2025 第3章 ④-1 オ                         |        | unverified |
| 特別版         | トクベツバン               | special edition                 | A 版 marking example in the 手引き. The 手引き does not define it.                                                                                                                 | 手引き2025 第3章 ④-1 ア                         |        | unverified |
| 特装版         | トクソウバン               | deluxe edition                  | No primary source found. Definition withheld.                                                                                                                                      | none                                            |        | unverified |
| 限定版         | ゲンテイバン               | limited edition                 | No primary source found. Definition withheld.                                                                                                                                      | none                                            |        | unverified |
| 新装版         | シンソウバン               | new-design edition              | No primary source found. Definition withheld.                                                                                                                                      | none                                            |        | unverified |
| 単行本         | タンコウボン               | trade book (single-volume)      | 発行形態 code 0 ("none of the other 発行形態 codes"). ONIX ProductFormDetail B109 is "B5 Tankobon".                                                                                | 手引き2025 p.24; JPO-ONIX P.3.3                 |        | unverified |
| 単行出版物     | タンコウシュッパンブツ     | single publication              | A publication issued as one self-contained unit (単体の出版物). Used by the 手引き to define the ISBN scope.                                                                       | 手引き2025 第1章 (定義)                         |        | unverified |
| 書籍           | ショセキ                   | book                            | Paper publication distributed through the book channel. The 手引き's definition.                                                                                                   | 手引き2025 第1章 (定義)                         |        | unverified |
| 紙書籍         | カミショセキ               | paper book                      | A 書籍 in paper form. The 手引き uses 日本図書コードを付与した紙書籍 when it contrasts with 電子書籍.                                                                              | 手引き2025 (ISBN table)                         |        | unverified |
| 電子書籍       | デンシショセキ             | e-book                          | A publication viewed as data rather than paper. The 手引き assigns ISBN for e-books under JPRO's rules, not the paper book-code rules.                                             | 手引き2025 第1章 (定義; ISBN table)             |        | unverified |
| 雑誌           | ザッシ                     | magazine (periodical)           | A periodical distributed through the magazine channel (雑誌・新聞・定期刊行物). Carries a 雑誌コード.                                                                              | 手引き2025 第1章 (定義)                         |        | unverified |
| 掲載誌         | ケイサイシ                 | periodical carrying a work      | The magazine or journal in which a work (記事 or 作品) first appears. DC-NDL field 掲載誌名.                                                                                       | DC-NDL 2-48                                     |        | unverified |
| 号             | ゴウ                       | issue (of a periodical)         | One numbered issue of a periodical. DC-NDL records 刊行巻次 (2-43) and 掲載号 (2-48).                                                                                              | DC-NDL 2-43, 2-48                               |        | unverified |
| 著者           | チョシャ                   | author (general)                | Shorthand for a contributor. JPRO labels the field 著者名; ONIX uses 著者区分 with role codes.                                                                                     | JPRO / JPO-ONIX P.7                             |        | unverified |
| 発売元出版社   | ハツバイモトシュッパンシャ | sales publisher                 | The publisher handling sales when different from 発行元出版社. Encoded as `PublishingDetail/Publisher` in the JPO profile.                                                         | JPO-ONIX (19. 4. 発売元出版社)                  |        | unverified |
| 書影           | ショエイ                   | cover image                     | Front-cover image as a supplementary resource (ONIX ResourceContentType 01, 【書影】).                                                                                             | JPO-ONIX (補助リソース)                         |        | unverified |
| 刊行状態       | カンコウジョウタイ         | publication status              | Whether a serial is still issued (例: 刊行終了). DC-NDL field for serials; not a book-level status.                                                                                | DC-NDL 2-45                                     |        | unverified |
| ジャンルコード | ジャンルコード             | genre code                      | JPO's genre code (ONIX Subject scheme 79), chosen from a standard table. Used alongside the C-code.                                                                                | JPO-ONIX P.12 Subject                           |        | unverified |
| 女性           | ジョセイ                   | women's readership (販売対象 5) | 販売対象 code 5: "主として女性の読者を対象とするもの". The only gender-based 販売対象 code; no 少年/青年/少女 code exists.                                                         | 手引き2025 p.24 (販売対象)                      |        | unverified |
| 対象読者       | タイショウドクシャ         | target readers                  | Audience field in JPRO. For children's books it takes the 児童書読者コード (0–2歳 … 高校, 中学以上); 成人指定 is a separate field.                                                 | JPRO (cf. bibliographic-data.md); JPO-ONIX P.13 |        | unverified |
