"""Tests for the pure transforms of the Airtable loader scripts.

Fixtures are shaped like records of airtable_schema.json (tables 出版社 and
販売店, refreshed 2026-12-04). No Airtable or Postgres access happens here.
"""

import builtins
import importlib.util
from pathlib import Path

import dotenv
import pytest

SCRIPTS = Path(__file__).parents[1] / "scripts"
TERRITORIES = {"jp", "us", "ca", "cn", "tw", "kr", "uk", "de", "es", "mx", "fr"}


def load_script(filename: str, monkeypatch: pytest.MonkeyPatch):
    """Import a hyphenated script, recording any .env access made on import."""
    touched: list[str] = []
    real_open = builtins.open

    def spy_open(file, *args, **kwargs):
        touched.append(str(file))
        return real_open(file, *args, **kwargs)

    def spy_dotenv(*args, **kwargs):
        touched.append("load_dotenv")
        return False

    monkeypatch.setattr(builtins, "open", spy_open)
    monkeypatch.setattr(dotenv, "load_dotenv", spy_dotenv)
    monkeypatch.delenv("AIRTABLE_PAT", raising=False)
    monkeypatch.delenv("BASE_ID", raising=False)
    spec = importlib.util.spec_from_file_location(
        filename.removesuffix(".py").replace("-", "_"), SCRIPTS / filename
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.import_touched = touched
    return module


@pytest.fixture
def publishers(monkeypatch):
    return load_script("migrate-publishers.py", monkeypatch)


@pytest.fixture
def stores(monkeypatch):
    return load_script("migrate-stores.py", monkeypatch)


def test_publishers_import_does_not_touch_env(publishers):
    assert not [
        p for p in publishers.import_touched if ".env" in p or p == "load_dotenv"
    ]


def test_stores_import_does_not_touch_env(stores):
    assert not [p for p in stores.import_touched if ".env" in p or p == "load_dotenv"]


def pub(**fields):
    return {"id": "recPUB1", "fields": fields}


def test_publisher_row_uses_出版社_columns(publishers):
    row = publishers.transform_record(
        pub(
            **{
                "会社名": "白泉社",
                "English name": "Hakusensha",
                "Country": "日本",
                "web home": "https://www.hakusensha.co.jp",
                "Notes": "n",
            }
        )
    )
    assert row == {
        "native_name": "白泉社",
        "english_name": "Hakusensha",
        "country": "jp",
        "homepage_url": "https://www.hakusensha.co.jp",
        "notes": "n",
    }


def test_publisher_english_name_falls_back_to_native(publishers):
    row = publishers.transform_record(pub(**{"会社名": "白泉社"}))
    assert row["english_name"] == "白泉社"
    assert row["country"] == "jp"


def test_publisher_blank_native_name_is_skipped(publishers):
    assert publishers.transform_record(pub(**{"English name": "X"})) is None
    assert publishers.transform_record(pub(**{"会社名": "   "})) is None


@pytest.mark.parametrize(
    ("airtable", "expected"),
    [("日本", "jp"), ("USA", "us"), ("France", "fr"), ("Canada", "ca"), ("UK", "uk")],
)
def test_publisher_country_values_are_valid_territories(publishers, airtable, expected):
    row = publishers.transform_record(pub(**{"会社名": "x", "Country": airtable}))
    assert row["country"] == expected
    assert row["country"] in TERRITORIES


def test_publisher_unknown_country_raises(publishers):
    with pytest.raises(ValueError, match="Atlantis"):
        publishers.transform_record(pub(**{"会社名": "x", "Country": "Atlantis"}))


def test_publisher_sql_targets_new_names(publishers):
    sql = publishers.INSERT_PUBLISHER_SQL
    assert "INSERT INTO 出版社" in sql
    assert "ON CONFLICT ON CONSTRAINT 出版社_native_name_key" in sql
    rel = publishers.INSERT_RELATIONSHIP_SQL
    assert "publisher_relationships" in rel
    assert "出版社_id" in rel
    assert "related_出版社_id" in rel
    assert "related_publisher_id" not in rel


def store(**fields):
    return {"id": "recSTO1", "fields": fields}


def test_store_row_uses_小売店_columns(stores):
    row = stores.transform_record(
        store(name="アニメイト", URL="https://animate.co.jp", country="日本", Notes="n")
    )
    assert row == {
        "title": "アニメイト",
        "store_location": None,
        "homepage_url": "https://animate.co.jp",
        "country": "jp",
        "notes": "n",
    }


def test_store_blank_name_is_skipped(stores):
    assert stores.transform_record(store(URL="https://x")) is None
    assert stores.transform_record(store(name="  ")) is None


def test_store_blank_country_defaults_to_jp(stores):
    assert stores.transform_record(store(name="x"))["country"] == "jp"


def test_store_usa_maps_to_us(stores):
    assert stores.transform_record(store(name="x", country="USA"))["country"] == "us"


def test_store_unknown_country_raises(stores):
    with pytest.raises(ValueError, match="Mars"):
        stores.transform_record(store(name="x", country="Mars"))


def test_store_sql_targets_new_names(stores):
    sql = stores.INSERT_STORE_SQL
    assert "INSERT INTO 小売店" in sql
    assert "store_location" in sql
    assert "ON CONFLICT ON CONSTRAINT 小売店_natural_key" in sql


class FakeCursor:
    """Stands in for a psycopg cursor: one row per distinct natural key."""

    def __init__(self, key: str):
        self.key, self.ids, self.last = key, {}, None

    def execute(self, sql, row):
        self.last = self.ids.setdefault(row[self.key], len(self.ids) + 1)

    def fetchone(self):
        return (self.last,)


def test_publisher_same_name_merge_is_reported(publishers, capsys):
    records = [
        {"id": "recA", "fields": {"会社名": "白泉社"}},
        {"id": "recB", "fields": {"会社名": "白泉社"}},
        {"id": "recC", "fields": {"会社名": "秋田書店"}},
    ]
    result = publishers.upsert_records(FakeCursor("native_name"), records)
    assert result.merges == [("recA", "recB", "白泉社")]
    assert result.id_map["recA"] == result.id_map["recB"]
    err = capsys.readouterr().err
    assert "recA" in err
    assert "recB" in err
    assert "白泉社" in err


def test_store_same_name_merge_is_reported(stores, capsys):
    records = [
        {"id": "recA", "fields": {"name": "Animate"}},
        {"id": "recB", "fields": {"name": "Animate"}},
    ]
    result = stores.upsert_records(FakeCursor("title"), records)
    assert result.merges == [("recA", "recB", "Animate")]
    assert "recA" in capsys.readouterr().err


def test_skips_are_collected_with_reasons(stores):
    records = [
        {"id": "recA", "fields": {}},
        {"id": "recB", "fields": {"name": "x", "country": "Mars"}},
    ]
    result = stores.upsert_records(FakeCursor("title"), records)
    assert [s[0] for s in result.skips] == ["recA", "recB"]
    assert "no name" in result.skips[0][1]
    assert "Mars" in result.skips[1][1]


@pytest.mark.parametrize("script", ["publishers", "stores"])
def test_exit_status_nonzero_on_skips_or_merges_unless_allowed(
    script, publishers, stores, capsys
):
    mod = {"publishers": publishers, "stores": stores}[script]
    clean = mod.LoadResult({"recA": 1}, [], [])
    skipped = mod.LoadResult({}, [("recA", "no name")], [])
    merged = mod.LoadResult({"a": 1, "b": 1}, [], [("a", "b", "k")])
    assert mod.finish(clean, allow_skips=False) == 0
    assert mod.finish(skipped, allow_skips=False) == 1
    assert mod.finish(merged, allow_skips=False) == 1
    assert mod.finish(skipped, allow_skips=True) == 0
    assert mod.finish(merged, allow_skips=True) == 0
    err = capsys.readouterr().err
    assert "SKIPPED recA: no name" in err
    assert "MERGED b into a" in err
