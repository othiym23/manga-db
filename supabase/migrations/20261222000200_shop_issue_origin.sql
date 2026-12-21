-- shop-magazines (#297): origin_source gains shop_issue (design D7). An enum
-- value added by ALTER TYPE … ADD VALUE cannot be used in the transaction that
-- adds it, and deploy:migrate runs each file in one transaction, so the value
-- has a file of its own, sorted before 20261222000300_shop_magazines.sql,
-- which uses it.

ALTER TYPE origin_source ADD VALUE 'shop_issue';

COMMENT ON TYPE origin_source IS
'What created a 体現形 or 個別資料: the Airtable loaders, the discovery worker, a shop add settled by
apply_add, record_purchase at checkout or for a past receipt (copies only), the shop from a
magazine issue''s 491 code when the owner wanted or bought it (shop_issue; its source record is the
体現形''s own 書籍JANコード), or anything else (manual: Studio, SQL by hand) (spec
catalog/provenance; receipt-details design D22; shop-magazines design D7)';
