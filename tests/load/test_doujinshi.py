"""The 同人誌 step: plan (pure) and step (Docker) (change doujinshi, design
D11-D16; spec ingestion/airtable-loaders)."""

import pytest

import doujinshi
from tests.load.conftest import rec
from report import Kind, Report

A, B, C, D = (rec(s)["id"] for s in "ABCD")
C1, C2 = rec("C1")["id"], rec("C2")["id"]
BOOK = {
    "同人誌名": "夏の本",
    "サークル": [C1],
    "Event": "C107",
    "Content rating": "All ages",
}


def plan(*records):
    report = Report()
    return doujinshi.plan(list(records), report), report


def kinds(report):
    return [(i.kind, i.source_record) for i in report.items]


# Pure: plan.


def test_record_maps_fields():
    (p,), report = plan(
        rec(
            "A",
            **BOOK
            | {
                "Publication date": "2024-08-11",
                "Purchase link": "https://booth.pm/x",
                "Notes": "メモ",
                "作家": ["recX"],
                "Cover": [{"url": "https://x"}],
            },
        )
    )
    assert p.record == A
    assert p.values == {
        "title": "夏の本",
        "publication_date": "2024-08-11",
        "purchase_url": "https://booth.pm/x",
        "notes": "メモ",
    }
    assert (p.rating, p.defaulted) == ("指定なし", False)
    assert p.event == ("コミックマーケット", 107)
    assert p.circles == [C1]
    assert report.items == []


def test_plan_is_in_record_id_order():
    planned, _ = plan(rec("B", **BOOK), rec("A", **BOOK))
    assert [p.record for p in planned] == [A, B]


def test_blank_title_is_skipped():
    planned, report = plan(
        rec("A", **BOOK | {"同人誌名": "  "}), rec("B", **BOOK | {"同人誌名": None})
    )
    assert planned == []
    assert kinds(report) == [(Kind.SKIPPED, A), (Kind.SKIPPED, B)]
    assert {i.detail for i in report.items} == {"no 同人誌名"}


def test_unknown_rating_is_skipped_with_value():
    planned, report = plan(rec("A", **BOOK | {"Content rating": "R-12"}))
    assert planned == []
    (item,) = report.items
    assert item.kind is Kind.SKIPPED
    assert item.detail == "Content rating 'R-12' has no 成人指定"


def test_empty_rating_defaults_and_is_reported_not_failing():
    (p,), report = plan(rec("A", **BOOK | {"Content rating": None}))
    assert (p.rating, p.defaulted) == ("成人向け（性）", True)
    assert kinds(report) == [(Kind.RATING_DEFAULTED, A)]
    assert report.exit_status(False) == 0


def test_unparsed_event_loads_without_event_and_fails_run():
    (p,), report = plan(rec("A", **BOOK | {"Event": "C107 2日目"}))
    assert p.event is None
    (item,) = report.items
    assert (item.kind, item.detail) == (Kind.EVENT_UNPARSED, "C107 2日目")
    assert report.exit_status(False) == 1


def test_empty_event_reports_nothing():
    (p,), report = plan(rec("A", **BOOK | {"Event": ""}))
    assert p.event is None
    assert report.items == []


def test_circle_order_follows_airtable():
    (p,), _ = plan(rec("A", **BOOK | {"サークル": [C2, C1, C2]}))
    assert p.circles == [C2, C1]


# Pure: resolve_circles.


def resolve(circles, circle_ids):
    (p,), _ = plan(rec("A", **BOOK | {"サークル": circles}))
    report = Report()
    return doujinshi.resolve_circles(p, circle_ids, 99, report), report


def test_no_circle_links_unknown_and_reports_stand_in():
    links, report = resolve([], {C1: 1})
    assert links == [("unknown", 99)]
    assert kinds(report) == [(Kind.STAND_IN_CIRCLE, A)]


def test_only_circle_unloaded_links_unknown_and_reports_unresolved():
    links, report = resolve([C1], {})
    assert links == [("unknown", 99)]
    (item,) = report.items
    assert (item.kind, item.target) == (Kind.UNRESOLVED, "同人誌_サークル")
    assert item.detail == f"サークル link with {C1}: not loaded"


def test_one_of_two_circles_unloaded_links_the_loaded_one():
    links, report = resolve([C1, C2], {C2: 2})
    assert links == [(C2, 2)]
    assert kinds(report) == [(Kind.UNRESOLVED, A)]


def test_resolved_circles_keep_airtable_order():
    links, report = resolve([C2, C1], {C1: 1, C2: 2})
    assert links == [(C2, 2), (C1, 1)]
    assert report.items == []


# Pure: place (design D7).


@pytest.mark.parametrize(
    ("wanted", "fixed", "expected"),
    [
        ([10, 11], {}, {10: 1, 11: 2}),  # rank free
        ([10], {20: 1}, {10: 2}),  # rank held
        ([20, 10], {20: 1}, {20: 1, 10: 2}),  # a fixed wanted link
        ([10, 11], {20: 1, 21: 2}, {10: 3, 11: 4}),  # several held
        ([10, 11, 12], {20: 2}, {10: 1, 11: 3, 12: 4}),  # order kept around a hold
    ],
)
def test_place(wanted, fixed, expected):
    assert doujinshi.place(wanted, fixed) == expected


# Pure: access points.


def test_is_base_or_qualified():
    assert doujinshi.is_base_or_qualified("base", "base")
    assert doujinshi.is_base_or_qualified("base (2)", "base")
    assert doujinshi.is_base_or_qualified("base (12)", "base")
    assert not doujinshi.is_base_or_qualified("base (x)", "base")
    assert not doujinshi.is_base_or_qualified("base(2)", "base")
    assert not doujinshi.is_base_or_qualified("base (2) (3)", "base")
    assert not doujinshi.is_base_or_qualified("base ()", "base")
    assert not doujinshi.is_base_or_qualified("other", "base")
    # Review Focus 5: regex characters in the base are compared literally.
    assert doujinshi.is_base_or_qualified("a (b). [c] (2)", "a (b). [c]")
    assert not doujinshi.is_base_or_qualified("a (b). [cc] (2)", "a (b). [c]")
    assert not doujinshi.is_base_or_qualified("axb", "a.b")


def test_same_base_twice_gets_qualifier_in_record_order():
    assigned, qualified = doujinshi.assign_access_points({B: "x", A: "x"}, {}, set())
    assert assigned == {A: "x", B: "x (2)"}
    assert qualified == {B}


def test_existing_qualified_value_is_kept_when_a_lower_record_appears():
    assigned, qualified = doujinshi.assign_access_points(
        {A: "x", B: "x", C: "x"}, {B: "x", C: "x (2)"}, {"x", "x (2)"}
    )
    assert assigned == {A: "x (3)", B: "x", C: "x (2)"}
    assert qualified == {A}


def test_changed_base_is_assigned_afresh():
    assigned, qualified = doujinshi.assign_access_points({A: "y"}, {A: "x"}, {"x", "y"})
    assert assigned == {A: "y (2)"}
    assert qualified == {A}
    assigned, qualified = doujinshi.assign_access_points({A: "y"}, {A: "x"}, {"x"})
    assert assigned == {A: "y"}
    assert qualified == set()


# Pure: rows.


def test_doujinshi_row_has_sticky_rating():
    (p,), _ = plan(rec("A", **BOOK))
    d = doujinshi.doujinshi_row(p, "ぱんだ亭. 夏の本")
    assert (d.source_table, d.source_record, d.target_table, d.part) == (
        "同人誌",
        A,
        "同人誌",
        "",
    )
    assert d.natural == {"典拠形アクセス・ポイント": "ぱんだ亭. 夏の本"}
    assert d.values == p.values | {
        "典拠形アクセス・ポイント": "ぱんだ亭. 夏の本",
        "成人指定": "指定なし",
    }
    assert d.sticky == frozenset({"成人指定"})
    assert d.adoptable == frozenset({"典拠形アクセス・ポイント"})


def test_copy_row_has_sticky_status():
    d = doujinshi.copy_row(A, 7)
    assert (d.source_table, d.source_record, d.target_table, d.part) == (
        "同人誌",
        A,
        "個別資料",
        "",
    )
    assert d.natural == {"体現形_id": None, "同人誌_id": 7, "copy_number": 1}
    assert d.values == d.natural | {"status": "shelved", "read_status": "unread"}
    assert d.sticky == frozenset({"status", "read_status"})


# Pure: fanwork links (cut line A2, design D19).

W1, W2 = rec("W1")["id"], rec("W2")["id"]


def fanwork(series, work_ids):
    record = rec("A", **BOOK | {"Series": series})
    planned, _ = plan(record)
    report = Report()
    desired = doujinshi.fanwork_links(
        planned, [record], {record["id"]: 7}, work_ids, report
    )
    return [(d.part, d.natural, d.values) for d in desired], kinds(report)


def test_series_link_becomes_fanwork_link():
    desired, reported = fanwork([W1], {W1: 70})
    assert desired == [
        (W1, {"同人誌_id": 7, "著作_id": 70}, {"同人誌_id": 7, "著作_id": 70})
    ]
    assert reported == []


def test_two_series_links_load_two_and_report_nothing():
    desired, reported = fanwork([W1, W2], {W1: 70, W2: 71})
    assert [d[1]["著作_id"] for d in desired] == [70, 71]
    assert reported == []


def test_series_link_to_unloaded_work_is_unresolved():
    desired, reported = fanwork([W1, W2], {W1: 70})
    assert [d[1]["著作_id"] for d in desired] == [70]
    assert reported == [(Kind.UNRESOLVED, A)]


# Pure: credits (design D4).

P1, P2, P3, P4, P5 = (rec(f"P{n}")["id"] for n in range(1, 6))


@pytest.mark.parametrize(
    ("authors", "person_ids", "expected", "unresolved"),
    [
        ([P1, P2], {P1: 1, P2: 2}, [(P1, 1), (P2, 2)], []),  # order
        ([P1, P2], {P1: 1, P2: 1}, [(P1, 1)], []),  # two records, one 個人
        ([P1, P5], {P1: 1}, [(P1, 1)], [P5]),  # unresolved
    ],
)
def test_resolve_credits(authors, person_ids, expected, unresolved):
    (p,), _ = plan(rec("A", **BOOK | {"作家": authors}))
    report = Report()
    assert doujinshi.resolve_credits(p, person_ids, report) == expected
    assert [(i.kind, i.target, i.detail) for i in report.items] == [
        (Kind.UNRESOLVED, "同人誌_関連", f"作家 link with {r}: not loaded as 個人")
        for r in unresolved
    ]


# Docker: the step.

import psycopg  # noqa: E402

import circles  # noqa: E402
import people  # noqa: E402
import works  # noqa: E402

PANDA = {"Name": "ぱんだ亭", "ヨミ": "パンダテイ"}
USAGI = {"Name": "うさぎ堂", "ヨミ": "ウサギドウ"}
AP = "ぱんだ亭. 夏の本 (コミックマーケット 107)"


def test_step_is_registered():
    import importlib.util

    from tests.load.conftest import REPO

    spec = importlib.util.spec_from_file_location(
        "load_cli_reg_doujinshi", REPO / "scripts" / "load" / "__main__.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.STEPS["同人誌"] is doujinshi.step
    assert doujinshi.step in module.IMAGE_STEPS


def run_step(
    dsn,
    circle_records,
    doujinshi_records,
    work_records=(),
    author_records=(),
    images=None,
):
    report = Report()
    authors = list(author_records)
    with psycopg.connect(dsn) as conn:
        people.step(conn, {"著者": authors}, report)
        circles.step(conn, {"著者": authors, "サークル": circle_records}, report)
        if work_records:
            works.step(
                conn,
                {"著者": [], "作品": list(work_records)}
                | dict.fromkeys(("紙単行本", "書籍", "レーベル", "出版社"), []),
                report,
            )
        report = Report()  # the 同人誌 step's items only
        records = {
            "著者": authors,
            "サークル": circle_records,
            "同人誌": doujinshi_records,
        }
        doujinshi.step(conn, records, report, images=images)
        conn.commit()
    return report


def person(n, name, reading, romaji):
    return rec(f"P{n}", **{"名前": name, "ヨミ": reading, "romaji name": romaji})


AUTHORS = [
    person(1, "山田太郎", "ヤマダタロウ", "Yamada Taro"),  # A
    person(2, "鈴木花子", "スズキハナコ", "Suzuki Hanako"),  # B
    person(3, "佐藤一郎", "サトウイチロウ", "Sato Ichiro"),  # C
    person(4, "高橋次郎", "タカハシジロウ", "Takahashi Jiro"),  # D
    rec("P5", **{"ヨミ": "ナナシ", "romaji name": "Nanashi"}),  # no 名前: skipped
]
# D is a member too, so that a record giving D (Review Focus 3) is no guest.
PANDA_MEMBERS = PANDA | {"著者": [P1, P2, P4]}


def rows(dsn, query, params=()):
    with psycopg.connect(dsn) as conn:
        return conn.execute(query, params).fetchall()


def sql(dsn, *statements):
    with psycopg.connect(dsn) as conn:
        for s in statements:
            conn.execute(s)


def books(dsn):
    return rows(
        dsn,
        'SELECT title, "典拠形アクセス・ポイント", "成人指定" FROM "同人誌" ORDER BY id',
    )


def links(dsn):
    return rows(
        dsn,
        'SELECT d.title, s."優先名称", l.display_order FROM "同人誌_サークル" AS l '
        'JOIN "同人誌" AS d ON d.id = l."同人誌_id" '
        'JOIN "サークル" AS s ON s.id = l."サークル_id" ORDER BY d.id, l.display_order',
    )


def events(dsn):
    return rows(
        dsn,
        'SELECT d.title, e."優先名称", r."回次" FROM "同人誌_即売会_回次" AS l '
        'JOIN "同人誌" AS d ON d.id = l."同人誌_id" '
        'JOIN "即売会_回次" AS r ON r.id = l."即売会_回次_id" '
        'JOIN "即売会" AS e ON e.id = r."即売会_id" ORDER BY d.id',
    )


def marked(dsn):
    return rows(
        dsn,
        'SELECT d.title FROM "同人誌_成人指定_未確認" AS m '
        'JOIN "同人誌" AS d ON d.id = m."同人誌_id" ORDER BY d.id',
    )


def copies(dsn):
    return rows(
        dsn,
        "SELECT d.title, c.status::text, c.read_status::text, c.copy_number "
        'FROM "個別資料" AS c JOIN "同人誌" AS d ON d.id = c."同人誌_id" ORDER BY c.id',
    )


def credits(dsn):
    """(著者 record, display_order) per credit, by 同人誌 and position."""
    return rows(
        dsn,
        "SELECT s.source_record, c.display_order "
        'FROM "同人誌_関連" AS c '
        "JOIN ingest.load_source AS s ON s.source_table = '著者' "
        "AND s.target_table = '個人' "
        "AND (s.target_key ->> 'id')::integer = c.\"個人_id\" "
        'ORDER BY c."同人誌_id", c.display_order',
    )


def person_id(dsn, record):
    ((key,),) = rows(
        dsn,
        "SELECT (target_key ->> 'id')::integer FROM ingest.load_source "
        "WHERE source_table = '著者' AND target_table = '個人' "
        "AND source_record = %s",
        (record,),
    )
    return key


class _Bucket:
    """A stand-in Storage bucket: objects is path -> MIME."""

    def __init__(self):
        self.objects: dict[str, str] = {}

    def exists(self, bucket, path):
        return path in self.objects

    def upload(self, bucket, path, data, mime):
        self.objects[path] = mime


FILES = {
    "uA": (b"\x89PNG one", "image/png"),
    "uC": (b"\xff\xd8 three", "image/jpeg"),
    "uE": (b"\x89PNG five", "image/png"),
}
PNG_A = {"url": "uA", "type": "image/png", "filename": "a.png"}
PDF_B = {"url": "uB", "type": "application/pdf", "filename": "b.pdf"}
JPEG_C = {"url": "uC", "type": "image/jpeg", "filename": "c.jpg"}
PNG_E = {"url": "uE", "type": "image/png", "filename": "e.png"}


def images_with(bucket, failing=()):
    import requests
    import storage

    def fetch(url):
        if url in failing:
            raise requests.ConnectionError("no route")
        return FILES[url]

    return storage.Images(bucket, fetch=fetch)


def covers(dsn):
    return rows(
        dsn,
        'SELECT d.title, c.image_path, c.image_mime, c.is_main FROM "同人誌_書影" AS c '
        'JOIN "同人誌" AS d ON d.id = c."同人誌_id" ORDER BY c.image_path',
    )


def doujinshi_id(dsn, title):
    ((i,),) = rows(dsn, 'SELECT id FROM "同人誌" WHERE title = %s', (title,))
    return i


def kind_values(report):
    return sorted(i.kind.value for i in report.items)


def removed(report):
    """Target tables of the report's LINK_REMOVED items; asserts the run
    reported nothing else but STAND_IN_CIRCLE (airtable-coverage-check D8)."""
    assert all(
        i.kind in (Kind.LINK_REMOVED, Kind.STAND_IN_CIRCLE) for i in report.items
    )
    return [i.target.split(" ")[0] for i in report.items if i.kind is Kind.LINK_REMOVED]


@pytest.mark.docker
def test_record_loads_as_one_owned_copy(migrated_db):
    # With images off, a Cover loads nothing (No images, no covers).
    book = rec("A", **BOOK | {"Cover": [PNG_A]})
    report = run_step(migrated_db, [rec("C1", **PANDA)], [book])
    assert report.items == []
    assert covers(migrated_db) == []
    assert books(migrated_db) == [("夏の本", AP, "指定なし")]
    assert copies(migrated_db) == [("夏の本", "shelved", "unread", 1)]
    assert links(migrated_db) == [("夏の本", "ぱんだ亭", 1)]
    # The copy's origin names the record it was loaded from (D22)
    assert rows(
        migrated_db,
        "SELECT o.source::text, a.source_table, a.airtable_record "
        "FROM item_origin o JOIN item_origin_airtable a USING (個別資料_id)",
    ) == [("airtable_load", "同人誌", rec("A")["id"])]


@pytest.mark.docker
def test_comiket_event_creates_and_links_iteration(migrated_db):
    run_step(migrated_db, [rec("C1", **PANDA)], [rec("A", **BOOK)])
    assert events(migrated_db) == [("夏の本", "コミックマーケット", 107)]
    assert rows(migrated_db, 'SELECT count(*) FROM "即売会_回次"') == [(1,)]


@pytest.mark.docker
def test_fullwidth_event_links_iteration(migrated_db):
    run_step(
        migrated_db, [rec("C1", **PANDA)], [rec("A", **BOOK | {"Event": "Ｃ１０７"})]
    )
    assert events(migrated_db) == [("夏の本", "コミックマーケット", 107)]


@pytest.mark.docker
def test_comitia_event_links_iteration(migrated_db):
    run_step(
        migrated_db,
        [rec("C1", **PANDA)],
        [rec("A", **BOOK | {"Event": "コミティア150"})],
    )
    assert events(migrated_db) == [("夏の本", "コミティア", 150)]
    assert books(migrated_db)[0][1] == "ぱんだ亭. 夏の本 (コミティア 150)"


@pytest.mark.docker
def test_unparsed_event_loads_and_fails(migrated_db):
    report = run_step(
        migrated_db, [rec("C1", **PANDA)], [rec("A", **BOOK | {"Event": "C107 2日目"})]
    )
    assert books(migrated_db) == [("夏の本", "ぱんだ亭. 夏の本", "指定なし")]
    assert len(copies(migrated_db)) == 1
    assert events(migrated_db) == []
    (item,) = report.items
    assert (item.kind, item.detail) == (Kind.EVENT_UNPARSED, "C107 2日目")
    assert report.exit_status(False) == 1


@pytest.mark.docker
def test_empty_event_no_link_no_report(migrated_db):
    report = run_step(
        migrated_db, [rec("C1", **PANDA)], [rec("A", **BOOK | {"Event": None})]
    )
    assert report.items == []
    assert events(migrated_db) == []
    assert books(migrated_db)[0][1] == "ぱんだ亭. 夏の本"


@pytest.mark.docker
def test_r18_loads_unmarked(migrated_db):
    run_step(
        migrated_db,
        [rec("C1", **PANDA)],
        [rec("A", **BOOK | {"Content rating": "R-18"})],
    )
    assert books(migrated_db)[0][2] == "成人向け（性）"
    assert marked(migrated_db) == []


@pytest.mark.docker
def test_r15_loads_local_value(migrated_db):
    run_step(
        migrated_db,
        [rec("C1", **PANDA)],
        [rec("A", **BOOK | {"Content rating": "R-15"})],
    )
    assert books(migrated_db)[0][2] == "指定なし（R-15）"


@pytest.mark.docker
def test_empty_rating_marked_and_reported(migrated_db):
    report = run_step(
        migrated_db, [rec("C1", **PANDA)], [rec("A", **BOOK | {"Content rating": None})]
    )
    assert books(migrated_db)[0][2] == "成人向け（性）"
    assert marked(migrated_db) == [("夏の本",)]
    assert kind_values(report) == ["rating-defaulted"]
    assert report.exit_status(False) == 0


@pytest.mark.docker
def test_rating_added_later_is_reported_not_applied(migrated_db):
    circle = [rec("C1", **PANDA)]
    run_step(migrated_db, circle, [rec("A", **BOOK | {"Content rating": None})])
    report = run_step(migrated_db, circle, [rec("A", **BOOK)])
    assert books(migrated_db)[0][2] == "成人向け（性）"
    assert marked(migrated_db) == [("夏の本",)]
    assert kind_values(report) == ["rating-differs"]


@pytest.mark.docker
def test_cleared_mark_stays_cleared(migrated_db):
    circle, book = [rec("C1", **PANDA)], [rec("A", **BOOK | {"Content rating": None})]
    run_step(migrated_db, circle, book)
    sql(migrated_db, """UPDATE "同人誌" SET "成人指定" = '指定なし'""")
    report = run_step(migrated_db, circle, book)
    assert books(migrated_db)[0][2] == "指定なし"
    assert marked(migrated_db) == []
    assert "kept-edited" not in kind_values(report)
    assert "rating-differs" not in kind_values(report)


@pytest.mark.docker
def test_unknown_rating_skipped(migrated_db):
    report = run_step(
        migrated_db,
        [rec("C1", **PANDA)],
        [rec("A", **BOOK | {"Content rating": "R-12"})],
    )
    assert books(migrated_db) == []
    (item,) = report.items
    assert item.kind is Kind.SKIPPED and "R-12" in item.detail


@pytest.mark.docker
def test_no_circle_loads_as_unknown(migrated_db):
    report = run_step(
        migrated_db,
        [],
        [rec("A", **BOOK | {"サークル": [], "Event": None, "作家": [P3]})],
        author_records=[AUTHORS[2]],
    )
    assert books(migrated_db) == [("夏の本", "[サークル不明]. 夏の本", "指定なし")]
    assert links(migrated_db) == [("夏の本", "[サークル不明]", 1)]
    # No membership check against the stand-in (D5): C is credited, unreported.
    assert credits(migrated_db) == [(P3, 1)]
    assert kind_values(report) == ["stand-in-circle"]
    assert report.exit_status(False) == 0


@pytest.mark.docker
def test_skipped_only_circle_loads_as_unknown(migrated_db):
    report = run_step(
        migrated_db, [rec("C1", Name="ぱんだ亭")], [rec("A", **BOOK | {"Event": None})]
    )
    assert links(migrated_db) == [("夏の本", "[サークル不明]", 1)]
    (item,) = report.items
    assert (item.kind, item.target) == (Kind.UNRESOLVED, "同人誌_サークル")
    assert C1 in item.detail


@pytest.mark.docker
def test_link_to_skipped_circle_reported(migrated_db):
    report = run_step(
        migrated_db,
        [rec("C1", Name="ぱんだ亭"), rec("C2", **USAGI)],
        [rec("A", **BOOK | {"サークル": [C1, C2]})],
    )
    assert links(migrated_db) == [("夏の本", "うさぎ堂", 1)]
    assert [(i.kind, i.detail) for i in report.items] == [
        (Kind.UNRESOLVED, f"サークル link with {C1}: not loaded")
    ]


@pytest.mark.docker
def test_same_base_two_books(migrated_db):
    report = run_step(
        migrated_db, [rec("C1", **PANDA)], [rec("A", **BOOK), rec("B", **BOOK)]
    )
    assert [b[1] for b in books(migrated_db)] == [AP, AP + " (2)"]
    assert len(copies(migrated_db)) == 2
    assert [(i.kind, i.source_record) for i in report.items] == [
        (Kind.ACCESS_POINT_QUALIFIED, B)
    ]


@pytest.mark.docker
def test_qualifiers_survive_rerun(migrated_db):
    circle = [rec("C1", **PANDA)]
    run_step(migrated_db, circle, [rec("B", **BOOK), rec("C", **BOOK)])
    report = run_step(
        migrated_db, circle, [rec("A", **BOOK), rec("B", **BOOK), rec("C", **BOOK)]
    )
    found = dict(
        rows(
            migrated_db,
            'SELECT s.source_record, d."典拠形アクセス・ポイント" FROM ingest.load_source AS s '
            "JOIN \"同人誌\" AS d ON d.id = (s.target_key ->> 'id')::integer "
            "WHERE s.source_table = '同人誌' AND s.target_table = '同人誌'",
        )
    )
    assert found == {A: AP + " (3)", B: AP, C: AP + " (2)"}
    assert [(i.kind, i.source_record) for i in report.items] == [
        (Kind.ACCESS_POINT_QUALIFIED, A)
    ]


@pytest.mark.docker
def test_circle_added_in_airtable_replaces_unknown(migrated_db):
    circle = [rec("C1", **PANDA)]
    run_step(migrated_db, circle, [rec("A", **BOOK | {"サークル": []})])
    report = run_step(migrated_db, circle, [rec("A", **BOOK)])
    assert links(migrated_db) == [("夏の本", "ぱんだ亭", 1)]
    assert books(migrated_db)[0][1] == AP
    # The stand-in's link is deleted (links above) but not reported: it was
    # never an Airtable link (D8).
    assert report.items == []


@pytest.mark.docker
def test_cleared_event_removes_link(migrated_db):
    circle = [rec("C1", **PANDA)]
    run_step(migrated_db, circle, [rec("A", **BOOK)])
    report = run_step(migrated_db, circle, [rec("A", **BOOK | {"Event": None})])
    assert events(migrated_db) == []
    assert books(migrated_db)[0][1] == "ぱんだ亭. 夏の本"
    assert removed(report) == ["同人誌_即売会_回次"]


@pytest.mark.docker
def test_owner_swap_survives_rerun(migrated_db):
    circle = [rec("C1", **PANDA), rec("C2", **USAGI)]
    book = [rec("A", **BOOK | {"サークル": []})]
    run_step(migrated_db, circle, book)
    with psycopg.connect(migrated_db) as conn:
        (d,) = conn.execute('SELECT id FROM "同人誌"').fetchone()
        (c,) = conn.execute(
            """SELECT id FROM "サークル" WHERE "優先名称" = 'うさぎ堂'"""
        ).fetchone()
        conn.execute('DELETE FROM "同人誌_サークル" WHERE "同人誌_id" = %s', (d,))
        conn.execute(
            'INSERT INTO "同人誌_サークル" ("同人誌_id", "サークル_id", display_order) '
            "VALUES (%s, %s, 1)",
            (d, c),
        )
        conn.execute(
            'UPDATE "同人誌" SET "典拠形アクセス・ポイント" = '
            '"同人誌_典拠形アクセス・ポイント"(title, %s, '
            '(SELECT "即売会_回次_id" FROM "同人誌_即売会_回次" WHERE "同人誌_id" = %s)) '
            "WHERE id = %s",
            (c, d, d),
        )
    report = run_step(migrated_db, circle, book)
    usagi_ap = "うさぎ堂. 夏の本 (コミックマーケット 107)"
    assert links(migrated_db) == [("夏の本", "うさぎ堂", 1)]
    assert books(migrated_db)[0][1] == usagi_ap
    found = kind_values(report)
    assert "kept-deleted" in found
    kept = [i for i in report.items if i.kind is Kind.KEPT_DELETED]
    assert [i.target.split(" ")[0] for i in kept] == ["同人誌_サークル"]
    # Review Focus 1: a link the ledger won't recreate is not "placed".
    assert "position-taken" not in found

    # Run 3 (#223): Airtable gains a circle; the owner's うさぎ堂 holds 1.
    gained = [rec("A", **BOOK | {"サークル": [C1]})]
    report = run_step(migrated_db, circle, gained)
    assert links(migrated_db) == [("夏の本", "うさぎ堂", 1), ("夏の本", "ぱんだ亭", 2)]
    assert books(migrated_db)[0][1] == usagi_ap
    assert [(i.kind, i.source_record, i.target) for i in report.items] == [
        (Kind.POSITION_TAKEN, A, "同人誌_サークル")
    ]

    # Run 4: a second run is quiet.
    before = (links(migrated_db), books(migrated_db))
    report = run_step(migrated_db, circle, gained)
    assert report.items == []
    assert (links(migrated_db), books(migrated_db)) == before

    # Run 5 (Review Focus 2): Airtable drops the circle again; no stand-in is
    # put next to the owner's うさぎ堂.
    report = run_step(migrated_db, circle, book)
    assert links(migrated_db) == [("夏の本", "うさぎ堂", 1)]
    assert books(migrated_db)[0][1] == usagi_ap
    assert kind_values(report) == ["link-removed", "stand-in-circle"]
    assert removed(report) == ["同人誌_サークル"]  # ぱんだ亭's link


@pytest.mark.docker
def test_gone_record_keeps_its_links(migrated_db):
    circle = [rec("C1", **PANDA)]
    run_step(migrated_db, circle, [rec("A", **BOOK)])
    report = run_step(migrated_db, circle, [])
    assert links(migrated_db) == [("夏の本", "ぱんだ亭", 1)]
    assert events(migrated_db) == [("夏の本", "コミックマーケット", 107)]
    assert len(copies(migrated_db)) == 1
    assert [(i.kind, i.source_record) for i in report.items] == [(Kind.GONE, A)]


@pytest.mark.docker
def test_owner_status_change_is_kept_silently(migrated_db):
    circle, book = [rec("C1", **PANDA)], [rec("A", **BOOK)]
    run_step(migrated_db, circle, book)
    sql(migrated_db, """UPDATE "個別資料" SET status = 'boxed'""")
    report = run_step(migrated_db, circle, book)
    assert report.items == []
    assert copies(migrated_db)[0][1] == "boxed"


@pytest.mark.docker
def test_renamed_circle_rebuilds_access_point(migrated_db):
    circle, book = [rec("C1", **PANDA)], [rec("A", **BOOK)]
    run_step(migrated_db, circle, book)
    sql(
        migrated_db,
        """UPDATE "サークル" SET "典拠形アクセス・ポイント" = 'ぱんだ亭本舗' WHERE "優先名称" = 'ぱんだ亭'""",
    )
    report = run_step(migrated_db, circle, book)
    assert books(migrated_db)[0][1] == "ぱんだ亭本舗. 夏の本 (コミックマーケット 107)"
    assert "kept-edited" not in kind_values(report)


@pytest.mark.docker
def test_reordered_circles_follow_airtable(migrated_db):
    circle = [rec("C1", **PANDA), rec("C2", **USAGI)]
    run_step(migrated_db, circle, [rec("A", **BOOK | {"サークル": [C1, C2]})])
    report = run_step(migrated_db, circle, [rec("A", **BOOK | {"サークル": [C2, C1]})])
    assert links(migrated_db) == [("夏の本", "うさぎ堂", 1), ("夏の本", "ぱんだ亭", 2)]
    assert books(migrated_db)[0][1] == "うさぎ堂. 夏の本 (コミックマーケット 107)"
    assert report.items == []
    # The owner deletes うさぎ堂's link: it is not recreated, so the access
    # point names the circle still linked (M1).
    sql(
        migrated_db,
        'DELETE FROM "同人誌_サークル" WHERE "サークル_id" = '
        """(SELECT id FROM "サークル" WHERE "優先名称" = 'うさぎ堂')""",
    )
    run_step(migrated_db, circle, [rec("A", **BOOK | {"サークル": [C2, C1]})])
    assert books(migrated_db)[0][1] == AP


@pytest.mark.docker
def test_rerun_unchanged_reports_nothing(migrated_db):
    circle, book = (
        [rec("C1", **PANDA), rec("C2", **USAGI)],
        [
            rec("A", **BOOK | {"サークル": [C1, C2]}),
            rec("B", **BOOK | {"Event": "コミティア150"}),
        ],
    )
    run_step(migrated_db, circle, book)
    before = (
        books(migrated_db),
        links(migrated_db),
        events(migrated_db),
        copies(migrated_db),
    )
    report = run_step(migrated_db, circle, book)
    assert report.items == []
    after = (
        books(migrated_db),
        links(migrated_db),
        events(migrated_db),
        copies(migrated_db),
    )
    assert after == before


@pytest.mark.docker
def test_removed_series_link_is_withdrawn(migrated_db):
    circle = [rec("C1", **PANDA)]
    work = [rec("W1", **{"原題": "原作"})]
    run_step(migrated_db, circle, [rec("A", **BOOK | {"Series": [W1]})], work)
    fanworks = (
        'SELECT d.title, w.title FROM "同人誌_著作" AS l '
        'JOIN "同人誌" AS d ON d.id = l."同人誌_id" '
        'JOIN "著作" AS w ON w.id = l."著作_id"'
    )
    assert rows(migrated_db, fanworks) == [("夏の本", "原作")]
    report = run_step(migrated_db, circle, [rec("A", **BOOK)], work)
    assert rows(migrated_db, fanworks) == []
    assert removed(report) == ["同人誌_著作"]


@pytest.mark.docker
def test_credits_load(migrated_db):
    # C is a member of うさぎ堂, which the record does not link: still a guest.
    report = run_step(
        migrated_db,
        [rec("C1", **PANDA_MEMBERS), rec("C2", **USAGI | {"著者": [P3]})],
        [rec("A", **BOOK | {"作家": [P1, P2, P3, P5]})],
        author_records=AUTHORS,
    )
    assert credits(migrated_db) == [(P1, 1), (P2, 2), (P3, 3)]
    ((c_ap,),) = rows(
        migrated_db,
        'SELECT "典拠形アクセス・ポイント" FROM "個人" WHERE id = %s',
        (person_id(migrated_db, P3),),
    )
    assert [(i.kind, i.target, i.detail) for i in report.items] == [
        (Kind.UNRESOLVED, "同人誌_関連", f"作家 link with {P5}: not loaded as 個人"),
        (
            Kind.GUEST_CREDIT,
            "同人誌_関連",
            f"作家 {P3} ({c_ap}) is a member of none of the record's circles",
        ),
    ]
    assert all(i.source_record == A for i in report.items)

    # B is skipped in this run (ヨミ blanked): its credit is UNRESOLVED and
    # stays, never withdrawn as removed in Airtable (final review I2).
    blanked = [
        person(2, "鈴木花子", "", "Suzuki Hanako") if a["id"] == P2 else a
        for a in AUTHORS
    ]
    report = run_step(
        migrated_db,
        [rec("C1", **PANDA_MEMBERS), rec("C2", **USAGI | {"著者": [P3]})],
        [rec("A", **BOOK | {"作家": [P1, P2, P3, P5]})],
        author_records=blanked,
    )
    assert credits(migrated_db) == [(P1, 1), (P2, 2), (P3, 3)]
    assert Kind.LINK_REMOVED not in {i.kind for i in report.items}
    assert (Kind.UNRESOLVED, f"作家 link with {P2}: not loaded as 個人") in [
        (i.kind, i.detail) for i in report.items
    ]


@pytest.mark.docker
def test_credits_follow_the_record(migrated_db):
    circle = [rec("C1", **PANDA_MEMBERS)]

    def run(authors):
        return run_step(
            migrated_db,
            circle,
            [rec("A", **BOOK | {"作家": authors})],
            author_records=AUTHORS,
        )

    def taken(report):
        return [(i.kind, i.target, i.detail.split(" ")[3]) for i in report.items]

    run([])
    assert credits(migrated_db) == []

    # The owner credits D at position 1.
    sql(
        migrated_db,
        'INSERT INTO "同人誌_関連" ("同人誌_id", "個人_id", display_order) '
        f'SELECT id, {person_id(migrated_db, P4)}, 1 FROM "同人誌"',
    )

    report = run([P1])
    assert credits(migrated_db) == [(P4, 1), (P1, 2)]
    assert taken(report) == [(Kind.POSITION_TAKEN, "同人誌_関連", P1)]

    report = run([P1, P2])
    assert credits(migrated_db) == [(P4, 1), (P1, 2), (P2, 3)]
    assert taken(report) == [(Kind.POSITION_TAKEN, "同人誌_関連", P2)]

    report = run([P1])  # B is withdrawn; the owner's D stays
    assert credits(migrated_db) == [(P4, 1), (P1, 2)]
    assert removed(report) == ["同人誌_関連"]

    report = run([P4, P1])  # Review Focus 3: D adopted, not duplicated
    assert credits(migrated_db) == [(P4, 1), (P1, 2)]
    assert report.items == []

    # The owner swaps D and A, both now loaded: the order holds on every run,
    # and each edited credit is reported kept-edited (Re-runs keep edits).
    with psycopg.connect(migrated_db) as conn:
        conn.execute("SET CONSTRAINTS ALL DEFERRED")
        conn.execute('UPDATE "同人誌_関連" SET display_order = 3 - display_order')
    for _ in range(2):
        report = run([P4, P1])
        assert credits(migrated_db) == [(P1, 1), (P4, 2)]
        assert (
            sorted((i.kind, i.target.split(" ")[0]) for i in report.items)
            == [(Kind.KEPT_EDITED, "同人誌_関連")] * 2
        )


@pytest.mark.docker
def test_covers_load_once(migrated_db):
    import hashlib

    circle = [rec("C1", **PANDA)]
    a = rec("A", **BOOK | {"同人誌名": "甲の本", "Cover": [PNG_A]})
    b = rec("B", **BOOK | {"同人誌名": "乙の本", "Cover": [PDF_B]})
    c = rec("C", **BOOK | {"同人誌名": "丙の本", "Cover": [JPEG_C]})
    bucket = _Bucket()

    def where(report):
        return [(i.kind, i.source_record, i.target) for i in report.items]

    # Run 1: A's and C's covers are stored and main; B's PDF is skipped.
    report = run_step(migrated_db, circle, [a, b, c], images=images_with(bucket))
    a_path = (
        f"{doujinshi_id(migrated_db, '甲の本')}/"
        f"{hashlib.sha256(FILES['uA'][0]).hexdigest()}.png"
    )
    c_path = (
        f"{doujinshi_id(migrated_db, '丙の本')}/"
        f"{hashlib.sha256(FILES['uC'][0]).hexdigest()}.jpg"
    )
    stored = covers(migrated_db)
    assert sorted(stored) == sorted(
        [
            ("甲の本", a_path, "image/png", True),
            ("丙の本", c_path, "image/jpeg", True),
        ]
    )
    objects = dict(bucket.objects)
    assert objects == {a_path: "image/png", c_path: "image/jpeg"}
    assert where(report) == [(Kind.SKIPPED, B, "同人誌_書影")]
    assert [t for t, *_ in copies(migrated_db)] == ["甲の本", "乙の本", "丙の本"]

    # Run 2: no change, nothing stored again.
    report = run_step(migrated_db, circle, [a, b, c], images=images_with(bucket))
    assert (covers(migrated_db), bucket.objects) == (stored, objects)
    assert where(report) == [(Kind.SKIPPED, B, "同人誌_書影")]

    # Run 3 (Review Focus 4): images off touch no cover and report none gone.
    report = run_step(migrated_db, circle, [a, b, c])
    assert covers(migrated_db) == stored
    assert report.items == []

    # Run 4 (Review Focus 5): A's Cover is removed; C's download fails.
    a_bare = rec("A", **BOOK | {"同人誌名": "甲の本"})
    report = run_step(
        migrated_db,
        circle,
        [a_bare, b, c],
        images=images_with(bucket, failing={"uC"}),
    )
    assert covers(migrated_db) == stored
    assert bucket.objects == objects
    assert sorted(where(report)) == sorted(
        [
            (Kind.GONE, A, f'同人誌_書影 {{"id": {_cover_id(migrated_db, a_path)}}}'),
            (Kind.SKIPPED, B, "同人誌_書影"),
            (Kind.SKIPPED, C, "同人誌_書影"),
        ]
    )
    (gone,) = [i for i in report.items if i.kind is Kind.GONE]
    sha = hashlib.sha256(FILES["uA"][0]).hexdigest()
    assert (
        gone.detail == f"no longer produced: 同人誌_書影 part {sha}; kept in Postgres"
    )


def _cover_id(dsn, path):
    ((i,),) = rows(dsn, 'SELECT id FROM "同人誌_書影" WHERE image_path = %s', (path,))
    return i


@pytest.mark.docker
def test_app_main_cover_is_kept(migrated_db):
    circle = [rec("C1", **PANDA)]
    bucket = _Bucket()
    run_step(migrated_db, circle, [rec("A", **BOOK)], images=images_with(bucket))
    d = doujinshi_id(migrated_db, "夏の本")
    owner = f"{d}/owner.png"
    sql(
        migrated_db,
        'INSERT INTO "同人誌_書影" ("同人誌_id", image_path, image_mime, is_main) '
        f"VALUES ({d}, '{owner}', 'image/png', true)",
    )
    report = run_step(
        migrated_db,
        circle,
        [rec("A", **BOOK | {"Cover": [PNG_E]})],
        images=images_with(bucket),
    )
    assert sorted(
        (path == owner, main) for _, path, _, main in covers(migrated_db)
    ) == [
        (False, False),
        (True, True),
    ]
    assert report.items == []
