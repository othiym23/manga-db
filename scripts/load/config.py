"""Constants for the Airtable loaders: table ids, vocabularies, JP hosts.

Pure data. Importing this module reads neither the environment nor `.env`.
"""

# Source tables by the name `--only` takes. Ids come from airtable_schema.json
# (refreshed 2026-12-04) and are stable across renames. "stores" is the
# Airtable table 販売店 (the target is 小売店; controller ruling R2).
AIRTABLE_TABLES = {
    "出版社": "tblcutLTtqrybBlGz",
    "stores": "tblQ6uorLlkH1VlaT",
    "レーベル": "tbloZMxwcAxVuvBvN",
    "著者": "tbloW8fK9NsigigJ2",
    "サークル": "tblNZ6o2JYzDKhSiN",
    "作品": "tblXcd6NK8KeiblbU",
    "紙単行本": "tblQ9IrSgJvGaxBdW",
    "書籍": "tblRFkA38JTMTPbrs",
    # One step for both (shop-magazines D12), after the volume tables and
    # before 購入. Ids re-checked against the 2026-12-21 re-export.
    "雑誌": "tblLmf6jJQaXMOw8i",
    "号": "tbln0j9HE34uKopkl",
    # After stores and both volume tables: its step reads their ledger rows.
    "購入": "tblUYSZt2peIFw2Xa",
    # After 作品 and サークル: its step reads both through the ledger.
    "同人誌": "tbl4DSHrNW2op1SfF",
}

# Each source table's primary field (airtable_schema.json): the record's title
# in the review CSV.
PRIMARY_FIELD = {
    "出版社": "会社名",
    "stores": "name",
    "レーベル": "spine text",
    "著者": "名前",
    "サークル": "Name",
    "作品": "原題",
    "紙単行本": "単行本のタイトル",
    "書籍": "単行本のタイトル",
    "雑誌": "雑誌名",
    "号": "title",
    "購入": "name",
    "同人誌": "同人誌名",
    "電子単行本": "単行本のタイトル",
    "掲載": "Name",
}

# Source tables no loader reads yet, by table name: (table id, reason). A full
# run fetches their records' primary field and reports each as excluded
# (airtable-coverage-check D2).
EXCLUDED_TABLES: dict[str, tuple[str, str]] = {
    "電子単行本": ("tbl7eBgGJU99Zbsge", "digital volumes: loader is #451"),
    "掲載": ("tblq56fSC7TeefEdv", "serializations: #19"),
}

# Airtable Country select values -> territory enum values.
COUNTRY_MAP = {
    "日本": "jp",
    "USA": "us",
    "France": "fr",
    "Canada": "ca",
    "UK": "uk",
}

# Territory -> language of its editions; other territories are absent.
LANGUAGE_FOR_COUNTRY = {"jp": "ja", "us": "en", "ca": "en", "uk": "en"}

# Imprints whose volumes are a different 版型 than the default.
DEFAULT_EDITION = "単行本"
IMPRINT_EDITION = {
    "Hero Bunko": "文庫版",
    "Sneaker Bunko": "文庫版",
    "講談社青い鳥文庫 / Aoitori Bunko": "文庫版",
    "ASCII Media Works": "文庫版",
}

# English titles whose edition is not the default, as (title, edition note).
# Both the straight (') and the curly (’) apostrophe are matched.
ENGLISH_EDITIONS = {
    ("めぞん一刻", "Collector’s Edition"): "ワイド版",
    ("めぞん一刻", "Collector's Edition"): "ワイド版",
    # Dark Horse's original oversized trade paperback (Airtable
    # recga7rSL0BafEP9p): the owner's provisional call, 2026-12-07.
    ("攻殻機動隊", "Studio Proteus"): "ワイド版",
}

# Hosts that refuse non-JP addresses; requests to them go out through a JP
# egress (docs/domain/source-access.md).
JP_EGRESS_HOSTS = ("s-manga.net", "melonbooks.co.jp", "animate-onlineshop.jp")

# The item_status enum (manga.sql). Every Airtable 紙単行本 and 書籍 status is
# one of these (airtable_schema.json, 2026-12-04); `stored` and `superseded`
# have no Airtable counterpart.
ITEM_STATUSES = frozenset(
    {
        "digital-only",
        "out of print",
        "pending",
        "research",
        "queued",
        "want",
        "in cart",
        "proxy request",
        "ordered",
        "purchased",
        "shelved",
        "boxed",
        "stored",
        "superseded",
        "duplicate",
        "damaged",
    }
)

# Airtable 紙単行本 `read?` choices -> read_status enum values. A value not
# listed here skips its record; an empty `read?` is unread.
READ_STATUS = {
    "unread": "unread",
    "EN scanlation": "read in scanlation",
    "EN licensed": "read licensed",
    "日本語": "read in Japanese",
}

# 同人誌 Event text -> 即売会 優先名称 (change doujinshi, design D12). Each
# pattern is matched with re.fullmatch, ignoring case, against the text after
# NFKC normalization and trimming; its one group is the 回次 (1-999). The
# 即売会 named must exist in the database.
EVENT_ALIASES: dict[str, str] = {
    r"(?:C|Comiket|コミケット|コミケ|コミックマーケット)\s*([0-9]{1,3})": "コミックマーケット",
    r"(?:COMITIA|コミティア|ティア)\s*([0-9]{1,3})": "コミティア",
    # fullmatch, so the コミティア alias above can't read 関西コミティア63 and
    # the order of these entries doesn't matter.
    r"関西コミティア\s*([0-9]{1,3})": "関西コミティア",
    r"こみっくトレジャー\s*([0-9]{1,3})": "こみっくトレジャー",
    # Official name 秋葉原超同人祭＋ (full-width ＋); NFKC turns it into "+".
    r"秋葉原「?超」?同人祭\+\s*([0-9]{1,3})": "秋葉原超同人祭＋",
    # Added for the owner's 2025 同人誌 (migration 20261224000600).
    r"ふたけっと\s*([0-9]{1,3})": "ふたけっと",
    r"Girls\s*Love\s*Festival\s*([0-9]{1,3})": "GirlsLoveFestival",
    r"COMIC1☆\s*([0-9]{1,3})": "COMIC1☆",
}

# 同人誌 Content rating -> 成人指定 (design D13). An empty rating loads as
# DEFAULT_RATING, marked unchecked, so the cover stays hidden until checked.
RATINGS = {
    "All ages": "指定なし",
    "R-15": "指定なし（R-15）",
    "R-18": "成人向け（性）",
}
DEFAULT_RATING = "成人向け（性）"

# 雑誌 records that are 同人誌 (owner, 2026-12-19, Q11): neither they nor their
# 号 load; the report lists each as waiting for issue #305. Matched against
# 雑誌名 after NFKC and trimming, case ignored. In Airtable (2026-12-21) they
# are recGFRJUMsJgsdOpX, recEHOR2vN3lEVkbj and recsXVDDiJEuxXhBC.
DOUJINSHI_MAGAZINES = frozenset({"ガレット", "ガレットmeets", "プチガレット"})

# 雑誌 demographic -> the owner's term, as (vocabulary role, label), assigned
# to the magazine's 著作 (shop-magazines D12, Design call 6). "none / all"
# assigns nothing; a value not listed here is reported unresolved.
MAGAZINE_DEMOGRAPHICS: dict[str, tuple[str, str] | None] = {
    "shounen": ("対象利用者", "少年"),
    "seinen": ("対象利用者", "青年"),
    "shoujo": ("対象利用者", "少女"),
    "josei": ("対象利用者", "女性"),
    "yuri": ("著作の形式", "百合"),
    "BL": ("著作の形式", "BL"),
    "none / all": None,
}
