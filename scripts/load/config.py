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
