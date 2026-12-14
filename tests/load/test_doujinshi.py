"""The 同人誌 step: plan (pure) and step (Docker) (change doujinshi, design
D11-D16; spec ingestion/airtable-loaders)."""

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
