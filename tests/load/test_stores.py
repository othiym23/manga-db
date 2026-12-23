"""The stores step: Airtable 販売店 -> 小売店 (ruling R2: source name `stores`)."""

import psycopg
import pytest

import importlib.util
import json

import stores
from tests.load.conftest import REPO, rec
from report import Kind, Report


def plan_one(**fields):
    report = Report()
    return stores.plan([rec("1", **fields)], report), report


def test_store_row_uses_小売店_columns():
    (d,), report = plan_one(
        name="アニメイト", URL="https://animate.co.jp", country="日本", Notes="n"
    )
    assert (d.source_table, d.target_table, d.part) == ("stores", "小売店", "")
    assert d.natural == {"english_name": "アニメイト", "store_location": None}
    assert d.values == {
        "english_name": "アニメイト",
        "japanese_name": "アニメイト",
        "store_location": None,
        "homepage_url": "https://animate.co.jp",
        "country": "jp",
        "notes": "n",
    }
    assert report.items == []


@pytest.mark.parametrize(
    "case",
    json.loads((REPO / "tests" / "store_name_cases.json").read_text()),
    ids=lambda c: c["title"],
)
def test_split_name(case):
    # The cases the migration test reads too (D9; "A combined name loaded")
    assert stores.split_name(case["title"]) == (
        case["english_name"],
        case["japanese_name"],
    )
    (d,), _ = plan_one(name=f"  {case['title']}  ")
    assert d.natural["english_name"] == case["english_name"]
    assert d.values["japanese_name"] == case["japanese_name"]


@pytest.mark.parametrize("fields", [{"URL": "https://x"}, {"name": "  "}])
def test_blank_name_is_skipped(fields):
    desired, report = plan_one(**fields)
    assert desired == []
    assert [i.kind for i in report.items] == [Kind.SKIPPED]
    assert "no name" in report.items[0].detail


def test_blank_country_defaults_to_jp():
    (d,), _ = plan_one(name="x")
    assert d.values["country"] == "jp"


def test_usa_maps_to_us():
    (d,), _ = plan_one(name="x", country="USA")
    assert d.values["country"] == "us"


def test_unknown_country_is_skipped_with_reason():
    desired, report = plan_one(name="x", country="Mars")
    assert desired == []
    assert report.items[0].kind is Kind.SKIPPED
    assert "Mars" in report.items[0].detail


def test_same_name_is_merged_and_reported():
    records = [
        rec("A", name="Animate", Notes="first"),
        rec("B", name="Animate", Notes="second"),
    ]
    report = Report()
    desired = stores.plan(records, report)
    (item,) = report.items
    assert item.kind is Kind.FOLDED
    assert item.candidates == records[0]["id"]
    assert item.source_record == records[1]["id"]
    assert records[0]["id"] in item.detail
    assert desired[0].values == desired[1].values
    assert desired[1].values["notes"] == "first"


def run(dsn, records):
    report = Report()
    with psycopg.connect(dsn) as conn:
        ids = stores.load(conn, records, report)
        conn.commit()
    return ids, report


@pytest.mark.docker
def test_load_writes_stores(migrated_db):
    a = rec("1", name="アニメイト", country="日本")
    ids, report = run(migrated_db, [a])
    assert report.items == []
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute(
            "SELECT english_name, japanese_name, store_location, country, time_zone"
            " FROM 小売店 WHERE id = %s",
            (ids[a["id"]],),
        ).fetchone() == ("アニメイト", "アニメイト", None, "jp", "Asia/Tokyo")
    ids2, _ = run(migrated_db, [a])
    assert ids2 == ids


@pytest.mark.docker
def test_store_without_default_zone_is_skipped(migrated_db):
    # Canada has no default zone: the store is reported, not loaded (the list
    # of such countries is the database's, D7)
    ok = rec("1", name="Kinokuniya SF", country="USA")
    toronto = rec("2", name="Toronto Books", country="Canada")
    ids, report = run(migrated_db, [ok, toronto])
    assert set(ids) == {ok["id"]}
    (item,) = report.items
    assert (item.kind, item.source_record) == (Kind.SKIPPED, toronto["id"])
    assert "'ca'" in item.detail
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute("SELECT count(*) FROM 小売店").fetchone() == (1,)


@pytest.mark.docker
def test_store_edit_survives_rerun(
    migrated_db,
):  # The publisher and store loaders follow the same rule
    records = [rec("1", name="Animate", Notes="from Airtable")]
    ids, _ = run(migrated_db, records)
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            "UPDATE 小売店 SET notes = 'mine' WHERE id = %s", (ids[records[0]["id"]],)
        )
        conn.commit()
    records[0]["fields"]["Notes"] = "changed"
    _, report = run(migrated_db, records)
    assert [i.kind for i in report.items] == [Kind.KEPT_EDITED]
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute("SELECT notes FROM 小売店").fetchone() == ("mine",)


def test_step_is_registered():
    spec = importlib.util.spec_from_file_location(
        "load_cli_reg2", REPO / "scripts" / "load" / "__main__.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.STEPS["stores"] is stores.step
