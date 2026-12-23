"""Relations between 著作: the planner and its precedence rules."""

import psycopg
import pytest

import relations
import works
import tests.load.test_works as tw
from relations import Relation
from report import Kind, Report
from tests.load.conftest import rec

VOCAB = frozenset({"スピンオフ", "小説化", "続編"})
ORIGINAL = rec("A")["id"]
SPIN = rec("B")["id"]
EDITION = rec("D")["id"]
PART = "novel:小説 X"
NOVEL = works.work_key(ORIGINAL, PART)


def work(suffix, *links, kind=None):
    fields = {"原題": suffix}
    if links:
        fields["関連作品"] = [rec(link)["id"] for link in links]
    if kind is not None:
        fields["関連の種類"] = kind
    return rec(suffix, **fields)


def plan_of(records, keys=None, novels=()):
    p = works.WorkPlan()
    p.work_key = keys if keys is not None else {r["id"]: r["id"] for r in records}
    p.novels = list(novels)
    report = Report()
    return relations.plan(records, p, VOCAB, report), report


def kinds(report):
    return [i.kind for i in report.items]


def test_spin_off_links_to_original():
    (r,), report = plan_of([work("A"), work("B", "A", kind="スピンオフ")])
    assert r == Relation(ORIGINAL, SPIN, "スピンオフ", SPIN, "")
    assert report.items == []


def test_two_parents_are_skipped():
    out, report = plan_of([work("A"), work("C"), work("B", "A", "C", kind="続編")])
    assert out == [] and kinds(report) == [Kind.SKIPPED]


def test_unknown_category_is_skipped():
    out, report = plan_of([work("A"), work("B", "A", kind="映画化")])
    assert out == [] and kinds(report) == [Kind.SKIPPED]


def test_category_without_link_is_skipped():
    out, report = plan_of([work("B", kind="続編")])
    assert out == [] and kinds(report) == [Kind.SKIPPED]


def test_link_without_category_is_skipped():
    out, report = plan_of([work("A"), work("B", "A")])
    assert out == [] and kinds(report) == [Kind.SKIPPED]
    assert (
        report.items[0].detail
        == "関連作品 without 関連の種類: every link needs a type (#200)"
    )


def test_self_link_is_skipped():
    # an edition-in-name 作品 resolves to its original's 著作
    records = [work("A"), work("D", "A", kind="続編")]
    out, report = plan_of(records, {ORIGINAL: ORIGINAL, EDITION: ORIGINAL})
    assert out == [] and kinds(report) == [Kind.SKIPPED]


def test_link_to_edition_resolves_to_original():
    records = [work("A"), work("D"), work("B", "D", kind="続編")]
    keys = {ORIGINAL: ORIGINAL, EDITION: ORIGINAL, SPIN: SPIN}
    (r,), _ = plan_of(records, keys)
    assert (r.subject, r.related) == (ORIGINAL, SPIN)


def test_unplanned_link_is_unresolved():
    records = [work("A"), work("B", "A", kind="続編")]
    out, report = plan_of(records, {SPIN: SPIN})
    assert out == [] and kinds(report) == [Kind.UNRESOLVED]
    out, report = plan_of(records, {ORIGINAL: ORIGINAL})
    assert out == [] and kinds(report) == [Kind.UNRESOLVED]


def test_split_novelization_is_related():
    # the subject is the resolved work key, not the raw 作品 id
    keys = {ORIGINAL: EDITION, NOVEL: NOVEL}
    (r,), report = plan_of([work("A")], keys, [(ORIGINAL, PART)])
    assert r == Relation(EDITION, NOVEL, "小説化", ORIGINAL, PART)
    assert report.items == []


def test_owner_link_beats_automatic():
    # B's 著作 is the novel's: the owner's 続編 link and the automatic 小説化
    # relate the same pair
    keys = {ORIGINAL: ORIGINAL, SPIN: NOVEL, NOVEL: NOVEL}
    out, report = plan_of(
        [work("A"), work("B", "A", kind="続編")], keys, [(ORIGINAL, PART)]
    )
    assert [(r.designator, r.part) for r in out] == [("続編", "")]
    assert [(i.kind, i.source_record) for i in report.items] == [
        (Kind.RELATION_KEPT, ORIGINAL)
    ]


def test_reversed_owner_links_keep_lower_record():
    records = [work("A", "B", kind="続編"), work("B", "A", kind="続編")]
    out, report = plan_of(records)
    assert [(r.source_record, r.subject) for r in out] == [(ORIGINAL, SPIN)]
    assert [(i.kind, i.source_record) for i in report.items] == [
        (Kind.RELATION_KEPT, SPIN)
    ]


@pytest.mark.docker
def test_vocabulary_reads_the_designators(migrated_db):
    import psycopg

    with psycopg.connect(migrated_db) as conn:
        assert {"スピンオフ", "小説化", "続編"} <= relations.vocabulary(conn)


# Loading: the guard and the ledger (Task 10)

PAIRS = (
    'SELECT a.title, b.title, r."関連指示子" FROM "著作間の関連" r '
    'JOIN "著作" a ON a.id = r."記述対象_著作_id" '
    'JOIN "著作" b ON b.id = r."関連先_著作_id" ORDER BY 1, 2'
)
LEDGER = "SELECT * FROM ingest.load_target ORDER BY 1, 2"


def parent_and_child(kind="スピンオフ", **child):
    parent = tw.work("A", "親")
    fields = {"関連作品": [parent["id"]], "関連の種類": kind} | child
    return parent, tw.work("B", "子", **fields)


def run_works(dsn, *work_records, books=(), vols=()):
    people_records = [*tw.SAMPLE_PEOPLE, tw.person("P2", "佐藤花子")] if books else []
    return tw.run(dsn, tw.all_records(list(work_records), vols, books, people_records))


def of_kind(report, kind):
    return [i for i in report.items if i.kind == kind]


@pytest.mark.docker
def test_relation_loads_and_reruns_unchanged(migrated_db):
    records = parent_and_child()
    report = run_works(migrated_db, *records)
    assert tw.rows(migrated_db, PAIRS) == [("親", "子", "スピンオフ")]
    assert of_kind(report, Kind.RELATION_KEPT) == []
    before = tw.rows(migrated_db, LEDGER)
    modified = tw.rows(migrated_db, 'SELECT modified_at FROM "著作間の関連"')
    report = run_works(migrated_db, *records)
    assert tw.rows(migrated_db, LEDGER) == before
    assert tw.rows(migrated_db, 'SELECT modified_at FROM "著作間の関連"') == modified
    assert not {Kind.GONE, Kind.KEPT_EDITED} & {i.kind for i in report.items}


@pytest.mark.docker
def test_category_change_reaches_the_relationship(migrated_db):
    parent, child = parent_and_child()
    run_works(migrated_db, parent, child)
    (before,) = tw.rows(migrated_db, 'SELECT id FROM "著作間の関連"')
    parent, child = parent_and_child("外伝")
    run_works(migrated_db, parent, child)
    assert tw.rows(migrated_db, 'SELECT id, "関連指示子" FROM "著作間の関連"') == [
        (before[0], "外伝")
    ]


@pytest.mark.docker
def test_app_entered_relation_is_kept(migrated_db):
    # The owner relates the novel to its manga as 付属 in the app; the run
    # would load 小説化 manga -> novel for the same pair.
    original = tw.work("1", "X")
    books = [tw.book("B1", original["id"], "小説 X １", 1)]
    vols = [tw.manga("V1", original["id"], 1)]
    run_works(migrated_db, original, books=books, vols=vols)
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            "DELETE FROM ingest.load_source WHERE target_table = '著作間の関連'"
        )
        conn.execute(
            "DELETE FROM ingest.load_target WHERE target_table = '著作間の関連'"
        )
        conn.execute('DELETE FROM "著作間の関連"')
        conn.execute(
            'INSERT INTO "著作間の関連" ("記述対象_著作_id", "関連先_著作_id", "関連指示子") '
            'SELECT n.id, x.id, \'付属\' FROM "著作" n, "著作" x '
            "WHERE n.title = '小説 X' AND x.title = 'X'"
        )
        conn.commit()
    owners = tw.rows(migrated_db, PAIRS)
    report = run_works(migrated_db, original, books=books, vols=vols)
    assert tw.rows(migrated_db, PAIRS) == owners == [("小説 X", "X", "付属")]
    (kept,) = of_kind(report, Kind.RELATION_KEPT)
    assert "relation 2 (付属)" in kept.detail
    assert tw.rows(
        migrated_db,
        "SELECT count(*) FROM ingest.load_source WHERE target_table = '著作間の関連'",
    ) == [(0,)]


@pytest.mark.docker
def test_pair_dropped_by_one_work_loads_for_another(migrated_db):
    # X's link loads the pair; X then drops it and edition Y of X's 著作 links
    # the same pair. X's row is withdrawn before Y's is applied, so Y's link
    # loads in the same run instead of being RELATION_KEPT (D8).
    parent = tw.work("A", "親")
    link = {"関連作品": [parent["id"]], "関連の種類": "続編"}
    child_x = tw.work("1", "子", **link)
    edition_y = tw.work("2", "子（新装版）", **link)
    run_works(migrated_db, parent, child_x)
    report = run_works(migrated_db, parent, tw.work("1", "子"), edition_y)
    assert not of_kind(report, Kind.RELATION_KEPT)
    removed = of_kind(report, Kind.LINK_REMOVED)
    assert [i.source_record for i in removed] == [child_x["id"]]
    assert tw.rows(migrated_db, PAIRS) == [("親", "子", "続編")]
    assert tw.rows(
        migrated_db,
        "SELECT source_record FROM ingest.load_source "
        "WHERE target_table = '著作間の関連'",
    ) == [(edition_y["id"],)]


@pytest.mark.docker
def test_edited_relation_is_kept_edited(migrated_db):
    records = parent_and_child()
    run_works(migrated_db, *records)
    with psycopg.connect(migrated_db) as conn:
        conn.execute('UPDATE "著作間の関連" SET "関連指示子" = \'外伝\'')
        conn.commit()
    report = run_works(migrated_db, *records)
    assert [i.kind for i in report.items if i.target.startswith("著作間の関連")] == [
        Kind.KEPT_EDITED
    ]
    assert tw.rows(migrated_db, PAIRS) == [("親", "子", "外伝")]
    # Dropped in Airtable once edited: kept, reported KEPT_EDITED by withdraw
    # only, not also GONE (link tables are left to withdraw, D8).
    report = run_works(migrated_db, records[0], tw.work("B", "子"))
    assert [
        (i.kind, i.detail.split(":")[0])
        for i in report.items
        if i.target.startswith("著作間の関連")
    ] == [(Kind.KEPT_EDITED, "withdrawn by Airtable; edited in Postgres")]
    assert tw.rows(migrated_db, PAIRS) == [("親", "子", "外伝")]


@pytest.mark.docker
def test_dropped_link_is_removed_and_reported(migrated_db):
    parent, child = parent_and_child()
    run_works(migrated_db, parent, child)
    # A link that is skipped (no 関連の種類) or whose 記述対象 did not load is
    # reported by its own item and keeps its row (D8): never withdrawn.
    for kind, records in (
        (Kind.SKIPPED, [parent, tw.work("B", "子", 関連作品=[parent["id"]])]),
        (Kind.UNRESOLVED, [child]),
    ):
        report = run_works(migrated_db, *records)
        assert [i.source_record for i in of_kind(report, kind)] == [child["id"]]
        assert not of_kind(report, Kind.LINK_REMOVED)
        assert tw.rows(migrated_db, PAIRS) == [("親", "子", "スピンオフ")]
    report = run_works(migrated_db, parent, tw.work("B", "子"))
    removed = [
        (i.source_record, i.target.split(" ")[0])
        for i in of_kind(report, Kind.LINK_REMOVED)
    ]
    assert removed == [(child["id"], "著作間の関連")]
    assert not [i for i in of_kind(report, Kind.GONE) if "著作間の関連" in i.target]
    assert tw.rows(migrated_db, PAIRS) == []
