"""The レーベル step (Airtable レーベル -> シリーズ)."""

import psycopg
import pytest

import labels
from conftest import rec
from ledger import Desired
from report import Kind, Report

PUB = rec("P")["id"]


def plan_one(publishers=None, **fields):
    report = Report()
    publishers = {PUB: 7} if publishers is None else publishers
    return labels.plan([rec("1", **fields)], publishers, report), report


def test_label_row_maps_fields():
    (d,), report = plan_one(
        **{
            "imprint name": "花とゆめCOMICS",
            "spine text": "HC",
            "出版社": [PUB],
            "web home": "https://example.jp",
            "Notes": "n",
        }
    )
    assert (d.source_table, d.target_table, d.part) == ("レーベル", "シリーズ", "")
    assert d.natural == {"出版社_id": 7, "name": "花とゆめCOMICS"}
    assert d.values == {
        "出版社_id": 7,
        "name": "花とゆめCOMICS",
        "homepage_url": "https://example.jp",
        "notes": "n",
    }
    assert isinstance(d, Desired)
    assert report.items == []


def test_name_falls_back_to_spine_text():
    (d,), _ = plan_one(**{"spine text": "HC", "出版社": [PUB]})
    assert d.values["name"] == "HC"


def test_label_without_publisher_is_unresolved():
    desired, report = plan_one(**{"imprint name": "x"})
    assert desired == []
    (item,) = report.items
    assert item.kind is Kind.UNRESOLVED
    assert report.exit_status(allow_skips=False) == 1


def test_label_with_unloaded_publisher_is_unresolved():
    desired, report = plan_one(publishers={}, **{"imprint name": "x", "出版社": [PUB]})
    assert desired == []
    assert [i.kind for i in report.items] == [Kind.UNRESOLVED]


def test_label_with_several_publishers_is_unresolved():
    other = rec("Q")["id"]
    desired, report = plan_one(
        publishers={PUB: 7, other: 8},
        **{"imprint name": "x", "出版社": [other, PUB]},
    )
    assert desired == []
    (item,) = report.items
    assert item.kind is Kind.UNRESOLVED
    assert f"links 2 出版社: {PUB}, {other}" in item.detail
    assert report.exit_status(allow_skips=False) == 1


def test_label_without_name_is_skipped():
    desired, report = plan_one(**{"出版社": [PUB]})
    assert desired == []
    assert [i.kind for i in report.items] == [Kind.SKIPPED]


def test_same_publisher_and_name_are_merged():
    records = [
        rec("A", **{"imprint name": "X", "出版社": [PUB], "Notes": "first"}),
        rec("B", **{"imprint name": "X", "出版社": [PUB], "Notes": "second"}),
    ]
    report = Report()
    desired = labels.plan(records, {PUB: 7}, report)
    assert [i.kind for i in report.items] == [Kind.MERGED]
    assert desired[0].values == desired[1].values
    assert desired[1].values["notes"] == "first"


def run(dsn, all_records):
    report = Report()
    with psycopg.connect(dsn) as conn:
        labels.step(conn, all_records, report)
        conn.commit()
    return report


@pytest.mark.docker
def test_load_writes_series_and_resolves_publisher(migrated_db):
    pub = rec("P", **{"会社名": "白泉社"})
    lab = rec("1", **{"imprint name": "花とゆめCOMICS", "出版社": [pub["id"]]})
    import publishers

    with psycopg.connect(migrated_db) as conn:
        rep = Report()
        publishers.step(conn, {"出版社": [pub]}, rep)
        conn.commit()
    report = run(migrated_db, {"出版社": [pub], "レーベル": [lab]})
    assert report.items == []
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute(
            'SELECT s.name, p.native_name FROM "シリーズ" s '
            'JOIN "出版社" p ON p.id = s."出版社_id"'
        ).fetchall() == [("花とゆめCOMICS", "白泉社")]


@pytest.mark.docker
def test_label_of_skipped_publisher_is_unresolved(migrated_db):
    import publishers

    pub = rec("P", **{"会社名": "白泉社"})
    lab = rec("1", **{"imprint name": "X", "出版社": [pub["id"]]})
    with psycopg.connect(migrated_db) as conn:
        publishers.step(conn, {"出版社": [pub]}, Report())
        conn.commit()
    pub["fields"]["会社名"] = ""  # now skipped, still in the ledger
    report = run(migrated_db, {"出版社": [pub], "レーベル": [lab]})
    assert [i.kind for i in report.items] == [Kind.UNRESOLVED]


@pytest.mark.docker
def test_label_of_publisher_deleted_in_postgres_is_unresolved(migrated_db):
    # The 出版社 row was deleted in the app (nothing referenced it yet): a new
    # label linking it is UNRESOLVED, not an FK violation that aborts the run.
    import publishers

    pub = rec("P", **{"会社名": "白泉社"})
    lab = rec("1", **{"imprint name": "X", "出版社": [pub["id"]]})
    with psycopg.connect(migrated_db) as conn:
        publishers.step(conn, {"出版社": [pub]}, Report())
        conn.commit()
        conn.execute('DELETE FROM "出版社"')
        conn.commit()
    report = run(migrated_db, {"出版社": [pub], "レーベル": [lab]})
    assert [(i.kind, i.detail) for i in report.items] == [
        (Kind.UNRESOLVED, f"出版社 {pub['id']} was not loaded")
    ]
    with psycopg.connect(migrated_db) as conn:
        assert labels.publisher_ids(conn, [pub]) == {}


def test_step_is_registered():
    import importlib.util

    from conftest import REPO

    spec = importlib.util.spec_from_file_location(
        "load_cli_reg_labels", REPO / "scripts" / "load" / "__main__.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.STEPS["レーベル"] is labels.step
