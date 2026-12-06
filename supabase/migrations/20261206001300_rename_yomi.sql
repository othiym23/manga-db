-- rename-yomi (#26): the reading column takes the cataloguing standards' word,
-- 読み (NCR2018 §6.1.5; NDL 読みの基準), over JPRO's field label ヨミ
-- (ADR-008: a standard outranks a trade standard). No view, function or comment
-- names these columns.

ALTER TABLE シリーズ RENAME COLUMN ヨミ TO 読み;
ALTER TABLE 著作 RENAME COLUMN ヨミ TO 読み;
ALTER TABLE 表現形 RENAME COLUMN ヨミ TO 読み;
