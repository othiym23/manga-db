"""The 出版社 step. Fixtures are shaped like records of airtable_schema.json
(table 出版社, refreshed 2026-12-04)."""

import psycopg
import pytest

import ledger
import publishers
from tests.load.conftest import rec
from report import Kind, Report

TERRITORIES = {"jp", "us", "ca", "cn", "tw", "kr", "uk", "de", "es", "mx", "fr"}


def plan_one(**fields):
    report = Report()
    return publishers.plan([rec("1", **fields)], report), report


def test_publisher_row_uses_出版社_columns():
    desired, report = plan_one(
        **{
            "会社名": "白泉社",
            "English name": "Hakusensha",
            "Country": "日本",
            "web home": "https://www.hakusensha.co.jp",
            "Notes": "n",
        }
    )
    (d,) = desired
    assert (d.source_table, d.target_table, d.part) == ("出版社", "出版社", "")
    assert d.natural == {"native_name": "白泉社"}
    assert d.values == {
        "native_name": "白泉社",
        "english_name": "Hakusensha",
        "country": "jp",
        "homepage_url": "https://www.hakusensha.co.jp",
        "notes": "n",
    }
    assert report.items == []


def test_english_name_falls_back_to_native():
    (d,), _ = plan_one(**{"会社名": "白泉社"})
    assert d.values["english_name"] == "白泉社"
    assert d.values["country"] == "jp"


@pytest.mark.parametrize("fields", [{"English name": "X"}, {"会社名": "   "}])
def test_blank_native_name_is_skipped(fields):
    desired, report = plan_one(**fields)
    assert desired == []
    (item,) = report.items
    assert item.kind is Kind.SKIPPED
    assert item.source_record == "rec" + "1".rjust(14, "0")


@pytest.mark.parametrize(
    ("airtable", "expected"),
    [("日本", "jp"), ("USA", "us"), ("France", "fr"), ("Canada", "ca"), ("UK", "uk")],
)
def test_country_values_are_valid_territories(airtable, expected):
    (d,), _ = plan_one(**{"会社名": "x", "Country": airtable})
    assert d.values["country"] == expected
    assert expected in TERRITORIES


def test_unknown_country_is_skipped_with_reason():
    desired, report = plan_one(**{"会社名": "x", "Country": "Atlantis"})
    assert desired == []
    (item,) = report.items
    assert item.kind is Kind.SKIPPED
    assert "Atlantis" in item.detail


def test_same_name_is_merged_and_reported():
    records = [
        rec("A", **{"会社名": "白泉社", "English name": "First"}),
        rec("B", **{"会社名": "白泉社", "English name": "Second"}),
        rec("C", **{"会社名": "秋田書店"}),
    ]
    report = Report()
    desired = publishers.plan(records, report)
    (item,) = report.items
    assert item.kind is Kind.FOLDED
    assert item.candidates == records[0]["id"]
    assert item.source_record == records[1]["id"]
    assert records[0]["id"] in item.detail
    assert "白泉社" in item.detail
    # twins pass identical values (the ledger contract): the first wins
    assert desired[0].values == desired[1].values
    assert desired[1].values["english_name"] == "First"
    assert len(desired) == 3


def test_merge_or_skip_fails_the_run_unless_allowed():
    report = Report()
    publishers.plan([rec("1", **{"English name": "X"})], report)
    assert report.exit_status(allow_skips=False) == 1
    assert report.exit_status(allow_skips=True) == 0


def test_relationship_plan_resolves_parents():
    child, parent = rec("1", **{"parent company": [rec("2")["id"]]}), rec("2")
    report = Report()
    desired = publishers.plan_relationships(
        [child, parent], {child["id"]: 10, parent["id"]: 20}, report
    )
    (d,) = desired
    assert d.target_table == "publisher_relationships"
    assert d.part == parent["id"]
    assert d.natural == {"出版社_id": 10, "関連先_出版社_id": 20}
    assert d.values == {
        "出版社_id": 10,
        "関連先_出版社_id": 20,
        "relationship": "is owned by",
    }
    assert report.items == []


def test_relationship_with_unloaded_parent_is_unresolved():
    child = rec("1", **{"会社名": "x", "parent company": [rec("9")["id"]]})
    report = Report()
    desired = publishers.plan_relationships([child], {child["id"]: 10}, report)
    assert desired == []
    (item,) = report.items
    assert item.kind is Kind.UNRESOLVED
    assert rec("9")["id"] in item.detail
    assert report.exit_status(allow_skips=False) == 1  # an unresolved parent fails


def test_relationship_to_itself_is_dropped():
    a, b = rec("1"), rec("2")
    a["fields"]["parent company"] = [b["id"]]
    report = Report()
    assert publishers.plan_relationships([a, b], {a["id"]: 5, b["id"]: 5}, report) == []
    assert report.items == []


pytestmark_docker = pytest.mark.docker


def run(dsn, records):
    report = Report()
    with psycopg.connect(dsn) as conn:
        ids = publishers.load(conn, records, report)
        conn.commit()
    return ids, report


@pytest.mark.docker
def test_load_writes_publishers_and_relationships(migrated_db):
    child = rec("1", **{"会社名": "花とゆめ社", "parent company": [rec("2")["id"]]})
    parent = rec("2", **{"会社名": "白泉社", "English name": "Hakusensha"})
    ids, report = run(migrated_db, [child, parent])
    assert report.items == []
    with psycopg.connect(migrated_db) as conn:
        rows = conn.execute(
            "SELECT 出版社_id, 関連先_出版社_id, relationship "
            "FROM publisher_relationships"
        ).fetchall()
        assert rows == [(ids[child["id"]], ids[parent["id"]], "is owned by")]
        assert conn.execute(
            "SELECT english_name FROM 出版社 WHERE id = %s", (ids[parent["id"]],)
        ).fetchone() == ("Hakusensha",)


@pytest.mark.docker
def test_unresolved_parent_fails_run(
    migrated_db,
):  # An unresolved parent company fails the run
    child = rec("1", **{"会社名": "x", "parent company": [rec("9")["id"]]})
    ids, report = run(migrated_db, [child])
    assert [i.kind for i in report.items] == [Kind.UNRESOLVED]
    assert report.exit_status(False) == 1
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute(
            "SELECT count(*) FROM publisher_relationships"
        ).fetchone() == (0,)


@pytest.mark.docker
def test_publisher_edit_survives_rerun(
    migrated_db,
):  # The publisher and store loaders follow the same rule
    records = [rec("1", **{"会社名": "白泉社", "English name": "Hakusensha"})]
    ids, _ = run(migrated_db, records)
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            "UPDATE 出版社 SET english_name = 'Edited' WHERE id = %s",
            (ids[records[0]["id"]],),
        )
        conn.commit()
    records[0]["fields"]["English name"] = "Changed in Airtable"
    _, report = run(migrated_db, records)
    assert [i.kind for i in report.items] == [Kind.KEPT_EDITED]
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute("SELECT english_name FROM 出版社").fetchone() == ("Edited",)


@pytest.mark.docker
def test_rerun_is_idempotent_and_reports_gone(migrated_db):
    a, b = rec("1", **{"会社名": "白泉社"}), rec("2", **{"会社名": "秋田書店"})
    ids, _ = run(migrated_db, [a, b])
    ids2, report = run(migrated_db, [a])
    assert ids2[a["id"]] == ids[a["id"]]
    assert [(i.kind, i.source_record) for i in report.items] == [(Kind.GONE, b["id"])]
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute("SELECT count(*) FROM 出版社").fetchone() == (2,)


@pytest.mark.docker
def test_merged_twins_share_one_row(migrated_db):
    a = rec("A", **{"会社名": "白泉社"})
    b = rec("B", **{"会社名": "白泉社"})
    ids, report = run(migrated_db, [a, b])
    assert ids[a["id"]] == ids[b["id"]]
    assert [(i.kind, i.candidates) for i in report.items] == [(Kind.FOLDED, a["id"])]


def test_step_is_registered():
    import importlib.util

    from tests.load.conftest import REPO

    spec = importlib.util.spec_from_file_location(
        "load_cli_reg", REPO / "scripts" / "load" / "__main__.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.STEPS["出版社"] is publishers.step
    assert ledger  # imported for the sibling tests


@pytest.mark.docker
def test_skipped_parent_is_unresolved_even_if_loaded_before(migrated_db):
    child = rec("1", **{"会社名": "花とゆめ社", "parent company": [rec("2")["id"]]})
    parent = rec("2", **{"会社名": "白泉社"})
    run(migrated_db, [child, parent])
    parent["fields"]["会社名"] = ""  # now skipped; still in the ledger
    _, report = run(migrated_db, [child, parent])
    kinds = sorted(i.kind for i in report.items)
    assert Kind.UNRESOLVED in kinds
    assert Kind.SKIPPED in kinds
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute(
            "SELECT count(*) FROM publisher_relationships"
        ).fetchone() == (1,)


@pytest.mark.docker
def test_gone_parent_is_unresolved_even_if_loaded_before(migrated_db):
    child = rec("1", **{"会社名": "花とゆめ社", "parent company": [rec("2")["id"]]})
    parent = rec("2", **{"会社名": "白泉社"})
    run(migrated_db, [child, parent])
    _, report = run(migrated_db, [child])
    kinds = [i.kind for i in report.items]
    assert Kind.UNRESOLVED in kinds
    assert Kind.GONE in kinds  # the parent record itself


@pytest.mark.docker
def test_removed_parent_link_is_removed_and_reported(migrated_db):
    child = rec("1", **{"会社名": "花とゆめ社", "parent company": [rec("2")["id"]]})
    parent = rec("2", **{"会社名": "白泉社"})
    run(migrated_db, [child, parent])
    child["fields"]["parent company"] = []
    _, report = run(migrated_db, [child, parent])
    (item,) = report.items
    assert item.kind is Kind.LINK_REMOVED
    assert item.source_record == child["id"]
    assert item.target.startswith("publisher_relationships ")
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute(
            "SELECT count(*) FROM publisher_relationships"
        ).fetchone() == (0,)


@pytest.mark.docker
def test_relationship_rerun_is_stable_and_edit_is_kept(migrated_db):
    child = rec("1", **{"会社名": "花とゆめ社", "parent company": [rec("2")["id"]]})
    parent = rec("2", **{"会社名": "白泉社"})
    run(migrated_db, [child, parent])
    _, report = run(migrated_db, [child, parent])
    assert report.items == []
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute(
            "SELECT count(*) FROM publisher_relationships"
        ).fetchone() == (1,)
        before = conn.execute(
            "SELECT modified_at FROM publisher_relationships"
        ).fetchone()
        conn.execute(
            "UPDATE publisher_relationships SET relationship = 'joint venture'"
        )
        conn.commit()
    _, report = run(migrated_db, [child, parent])
    assert [i.kind for i in report.items] == [Kind.KEPT_EDITED]
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute(
            "SELECT relationship FROM publisher_relationships"
        ).fetchone() == ("joint venture",)
        assert before is not None
    # removed in Airtable after the edit: kept, and reported as edited (D8)
    child["fields"]["parent company"] = []
    _, report = run(migrated_db, [child, parent])
    (item,) = report.items
    assert item.kind is Kind.KEPT_EDITED
    assert item.detail.startswith("withdrawn by Airtable; edited in Postgres")
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute(
            "SELECT relationship FROM publisher_relationships"
        ).fetchone() == ("joint venture",)
    # An edit to notes, a column no loader writes, keeps the row too: its
    # modified_at is later than the ledger's written_at (final review I1).
    other = rec("3", **{"会社名": "講談社"})
    child["fields"]["parent company"] = [other["id"]]
    run(migrated_db, [child, parent, other])
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            "UPDATE publisher_relationships SET notes = 'joint until 2001' "
            "WHERE relationship = 'is owned by'"
        )
    child["fields"]["parent company"] = []
    _, report = run(migrated_db, [child, parent, other])
    # The first edge, still withdrawn and still edited, is reported again.
    assert sorted((i.kind, i.detail) for i in report.items) == [
        (Kind.KEPT_EDITED, "withdrawn by Airtable; edited in Postgres: modified_at"),
        (Kind.KEPT_EDITED, "withdrawn by Airtable; edited in Postgres: relationship"),
    ]
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute(
            "SELECT notes FROM publisher_relationships WHERE notes IS NOT NULL"
        ).fetchone() == ("joint until 2001",)
