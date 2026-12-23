-- doujinshi-entry (#312): origin_source gains doujinshi_entry (design D9). An
-- enum value added by ALTER TYPE … ADD VALUE cannot be used in the
-- transaction that adds it, and deploy:migrate runs each file in one
-- transaction, so the value has a file of its own, sorted before
-- 20261223000500_doujinshi_entry.sql, which uses it.

ALTER TYPE origin_source ADD VALUE 'doujinshi_entry';

COMMENT ON TYPE origin_source IS
'What created a 体現形 or 個別資料: the Airtable loaders, the discovery worker, a shop add settled by
apply_add, record_purchase at checkout or for a past receipt (copies only), the shop from a
magazine issue''s 491 code when the owner wanted or bought it (shop_issue; its source record is the
体現形''s own 書籍JANコード), a 同人誌 entered in the app by record_doujinshi (doujinshi_entry,
copies only; its source record is the doujinshi_entry row naming the copy), or anything else
(manual: Studio, SQL by hand) (spec catalog/provenance; receipt-details design D22; shop-magazines
design D7; doujinshi-entry D9)';
