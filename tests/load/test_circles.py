"""The サークル step (Airtable サークル -> サークル, 著者 membership -> 個人_サークル)."""

import psycopg
import pytest

import circles
import people
from tests.load.conftest import rec
from report import Kind, Report

A, B = rec("A")["id"], rec("B")["id"]
IDS = {A: 1, B: 2}
CIRCLE = {"Name": "アトリエ", "ヨミ": "アトリエ", "著者": [A]}


def plan_circles(records, authors=(), taken=None, existing=None):
    report = Report()
    desired = circles.plan(records, list(authors), taken or set(), report, existing)
    return desired, report


def test_circle_row_maps_fields():
    (d,), report = plan_circles(
        [
            rec(
                "C",
                **CIRCLE
                | {
                    "romaji name": "Atelier",
                    "X": "https://x.com/c",
                    "pixiv": "https://www.pixiv.net/users/9",
                    "BOOTH": "https://c.booth.pm",
                    "メロンブックス": "https://www.melonbooks.co.jp/circle/?id=1",
                    "notes": "メモ",
                },
            )
        ]
    )
    assert (d.source_table, d.target_table, d.part) == ("サークル", "サークル", "")
    assert d.values == {
        "優先名称": "アトリエ",
        "優先名称の読み": "アトリエ",
        "優先名称_ローマ字読み形": "Atelier",
        "x_url": "https://x.com/c",
        "pixiv_url": "https://www.pixiv.net/users/9",
        "booth_url": "https://c.booth.pm",
        "melonbooks_url": "https://www.melonbooks.co.jp/circle/?id=1",
        "notes": "メモ",
        "典拠形アクセス・ポイント": "アトリエ",
    }
    assert d.natural == {"典拠形アクセス・ポイント": "アトリエ"}
    assert d.sticky == {"典拠形アクセス・ポイント"}
    assert report.items == []


def test_circle_without_members_loads():
    (d,), report = plan_circles([rec("C", Name="x", ヨミ="エックス")])
    assert d.values["優先名称"] == "x"
    assert report.items == []


def test_member_circle_without_reading_is_skipped():
    desired, report = plan_circles([rec("C", Name="アトリエ", 著者=[A])])
    assert desired == []
    (item,) = report.items
    assert item.kind is Kind.SKIPPED and item.source_record == rec("C")["id"]
    assert "ヨミ" in item.detail


def test_circle_without_members_or_reading_is_skipped_with_reason_only():
    desired, report = plan_circles([rec("C", Name="アトリエ")])
    assert desired == []
    (item,) = report.items
    assert item.kind is Kind.SKIPPED and item.detail == "no ヨミ"


def test_circle_reading_abc_is_skipped():
    desired, report = plan_circles([rec("C", **CIRCLE | {"ヨミ": "ABC"})])
    assert desired == []
    assert [i.kind for i in report.items] == [Kind.SKIPPED]


def test_circle_reading_is_trimmed():
    (d,), report = plan_circles([rec("C", **CIRCLE | {"ヨミ": " トウフ"})])
    assert d.values["優先名称の読み"] == "トウフ"
    assert report.items == []


def test_historical_kana_in_reading_is_noted():
    (d,), report = plan_circles([rec("C", **CIRCLE | {"ヨミ": "ヰド"})])
    assert d.values["優先名称の読み"] == "イド"
    assert [i.kind for i in report.items] == [Kind.KANA_CONVERTED]


def test_circle_name_is_one_unit_without_comma_derivation():
    (d,), _ = plan_circles(
        [
            rec(
                "C",
                Name="山本直樹",
                ヨミ="ヤマモトナオキ",
                著者=[A],
                **{"romaji name": "YAMAMOTO Naoki"},
            )
        ]
    )
    assert d.values["優先名称"] == "山本直樹"
    assert d.values["優先名称_ローマ字読み形"] == "YAMAMOTO Naoki"


def test_circle_without_romaji_loads_with_null():
    (d,), _ = plan_circles([rec("C", **CIRCLE)])
    assert d.values["優先名称_ローマ字読み形"] is None


def test_colliding_circles_get_a_qualifier():
    c1, c2 = rec("C1", **CIRCLE), rec("C2", **CIRCLE)
    desired, _ = plan_circles([c2, c1], taken={"アトリエ"})
    assert [(d.source_record, d.values[circles.AP]) for d in desired] == [
        (c1["id"], "アトリエ (2)"),
        (c2["id"], "アトリエ (3)"),
    ]


def test_existing_access_point_is_kept():
    c1, c2 = rec("C1", **CIRCLE), rec("C2", **CIRCLE)
    desired, _ = plan_circles([c1, c2], existing={c2["id"]: "アトリエ"})
    got = {d.source_record: d.values[circles.AP] for d in desired}
    assert got == {c2["id"]: "アトリエ", c1["id"]: "アトリエ (2)"}


def test_text_circle_field_on_author_is_one_problem_and_no_circles():
    authors = [rec("A", サークル="アトリエ"), rec("B", サークル="x")]
    desired, report = plan_circles([rec("C", **CIRCLE)], authors)
    assert desired == []
    (item,) = report.items
    assert item.kind is Kind.SKIPPED and "サークル" in item.detail


def test_link_to_unloaded_author_is_unresolved_in_memberships():
    c = rec("C", **CIRCLE | {"著者": [A, B]})
    report = Report()
    members = circles.plan_members([c], {A: 1}, {c["id"]: 7}, report)
    assert [(d.source_record, d.part) for d in members] == [(A, c["id"])]
    assert [i.kind for i in report.items] == [Kind.UNRESOLVED]
    assert B in report.items[0].detail


def test_circle_with_only_unloaded_author_loads_and_link_is_unresolved():
    c = rec("C", **CIRCLE | {"著者": [B]})
    (d,), report = plan_circles([c])
    assert d.source_record == c["id"] and report.items == []
    members = circles.plan_members([c], {A: 1}, {c["id"]: 7}, report)
    assert members == []
    assert [i.kind for i in report.items] == [Kind.UNRESOLVED]
    assert B in report.items[0].detail


def test_two_authors_one_circle_two_memberships():
    c = rec("C", **CIRCLE | {"著者": [B, A, A]})
    desired, _ = plan_circles([c])
    assert len(desired) == 1
    members = circles.plan_members([c], IDS, {c["id"]: 7}, Report())
    assert [
        (d.source_table, d.source_record, d.target_table, d.part) for d in members
    ] == [
        ("著者", A, "個人_サークル", c["id"]),
        ("著者", B, "個人_サークル", c["id"]),
    ]
    assert members[0].natural == {"個人_id": 1, "サークル_id": 7}
    assert members[0].values == members[0].natural


def test_primary_field_and_table_id():
    import config

    assert config.AIRTABLE_TABLES["サークル"] == "tblNZ6o2JYzDKhSiN"
    assert config.PRIMARY_FIELD["サークル"] == "Name"
    keys = list(config.AIRTABLE_TABLES)
    assert keys.index("サークル") == keys.index("著者") + 1


def test_step_is_registered():
    import importlib.util

    from tests.load.conftest import REPO

    spec = importlib.util.spec_from_file_location(
        "load_cli_reg_circles", REPO / "scripts" / "load" / "__main__.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.STEPS["サークル"] is circles.step


# Docker

# サークル rows the loader made: the migrations also seed two stand-ins
# (change doujinshi).
REAL = '"サークル" WHERE id NOT IN (SELECT "サークル_id" FROM stand_in_circle)'

PERSON = {"名前": "山田太郎", "ヨミ": "ヤマダタロウ", "romaji name": "Yamada Taro"}
OTHER = PERSON | {
    "名前": "山田花子",
    "ヨミ": "ヤマダハナコ",
    "romaji name": "Yamada Hanako",
}


def run_step(dsn, authors, circle_records):
    report = Report()
    with psycopg.connect(dsn) as conn:
        people.step(conn, {"著者": authors}, report)
        circles.step(conn, {"著者": authors, "サークル": circle_records}, report)
        conn.commit()
    return report


def rows(dsn, query):
    with psycopg.connect(dsn) as conn:
        return conn.execute(query).fetchall()


@pytest.mark.docker
def test_two_authors_one_circle_load_and_rerun_adds_nothing(migrated_db):
    a, b = rec("A", **PERSON), rec("B", **OTHER)
    c = rec("C", **CIRCLE | {"著者": [A, B], "melonbooks": "ignored"})
    assert run_step(migrated_db, [a, b], [c]).items == []
    q = f'SELECT "優先名称", "典拠形アクセス・ポイント" FROM {REAL}'
    assert rows(migrated_db, q) == [("アトリエ", "アトリエ")]
    m = 'SELECT 個人_id, サークル_id FROM "個人_サークル" ORDER BY 1'
    first = rows(migrated_db, m)
    assert len(first) == 2
    assert run_step(migrated_db, [a, b], [c]).items == []
    assert rows(migrated_db, m) == first
    # B dropped from the circle's 著者: only B's membership goes (#61, D8)
    c2 = rec("C", **c["fields"] | {"著者": [A]})
    report = run_step(migrated_db, [a, b], [c2])
    names = (
        'SELECT p."優先名称" FROM "個人_サークル" AS m '
        'INNER JOIN "個人" AS p ON p.id = m."個人_id"'
    )
    assert rows(migrated_db, names) == [("山田太郎",)]
    (item,) = report.items
    assert item.kind is Kind.LINK_REMOVED and item.source_record == B
    assert item.target.startswith("個人_サークル ")


@pytest.mark.docker
def test_circle_without_members_loads_alone(migrated_db):
    a = rec("A", **PERSON)
    report = run_step(migrated_db, [a], [rec("C", Name="x", ヨミ="エックス")])
    assert report.items == []
    assert rows(
        migrated_db,
        f'SELECT "優先名称" FROM {REAL}',
    ) == [("x",)]
    assert rows(migrated_db, 'SELECT 1 FROM "個人_サークル"') == []


@pytest.mark.docker
def test_circle_linked_only_by_skipped_author_loads(migrated_db):
    skipped = rec("A", 名前="山田太郎", **{"romaji name": "Yamada Taro"})  # no ヨミ
    c = rec("C", **CIRCLE)
    report = run_step(migrated_db, [skipped], [c])
    assert sorted(i.kind.value for i in report.items) == ["skipped", "unresolved"]
    assert rows(
        migrated_db,
        f'SELECT "優先名称" FROM {REAL}',
    ) == [("アトリエ",)]
    assert rows(migrated_db, 'SELECT 1 FROM "個人_サークル"') == []


@pytest.mark.docker
def test_skipped_circle_loads_no_membership(migrated_db):
    a = rec("A", **PERSON)
    report = run_step(migrated_db, [a], [rec("C", Name="アトリエ", 著者=[A])])
    assert [i.kind for i in report.items] == [Kind.SKIPPED]
    assert (
        rows(
            migrated_db,
            f"SELECT 1 FROM {REAL}",
        )
        == []
    )
    assert rows(migrated_db, 'SELECT 1 FROM "個人_サークル"') == []


@pytest.mark.docker
def test_two_circles_with_one_name_both_load(migrated_db):
    a = rec("A", **PERSON)
    c1, c2 = rec("C1", **CIRCLE), rec("C2", **CIRCLE)
    assert run_step(migrated_db, [a], [c1, c2]).items == []
    aps = rows(
        migrated_db,
        f'SELECT "典拠形アクセス・ポイント" FROM {REAL} ORDER BY 1',
    )
    assert aps == [("アトリエ",), ("アトリエ (2)",)]


def test_links_of_circle_deleted_in_postgres_are_unresolved():
    c = rec("C", **CIRCLE | {"著者": [A, B]})
    report = Report()
    desired = circles.plan_members([c], IDS, {}, report, {c["id"]})
    assert desired == []
    assert [(i.kind, i.target) for i in report.items] == [
        (Kind.UNRESOLVED, "個人_サークル"),
        (Kind.UNRESOLVED, "個人_サークル"),
    ]
