"""The 著者 step (Airtable 著者 -> 個人) and access-point stability."""

import psycopg
import pytest

import people
from conftest import rec
from report import Kind, Report

FULL = {
    "名前": "山田太郎",
    "ヨミ": "ヤマダタロウ",
    "romaji name": "Yamada Taro",
}


def plan_one(taken=None, **fields):
    report = Report()
    return people.plan([rec("1", **fields)], taken or set(), report), report


def test_person_row_maps_fields():
    (d,), report = plan_one(
        **FULL
        | {
            "doujinshi pseudonym": "やまだ",
            "サークル": "山田堂",
            "Baka Updates": "https://www.mangaupdates.com/a",
            "Bsky": "https://bsky.app/profile/a",
            "X": "https://x.com/a",
            "Pixiv": "https://www.pixiv.net/users/1",
            "BOOTH": "https://a.booth.pm",
        }
    )
    assert (d.source_table, d.target_table, d.part) == ("著者", "個人", "")
    assert d.values == {
        "優先名称": "山田太郎",
        "優先名称の読み": "ヤマダタロウ",
        "優先名称_ローマ字読み形": "Yamada Taro",
        "circle_names": ["山田堂"],
        "pseudonyms": ["やまだ"],
        "mangaupdates_url": "https://www.mangaupdates.com/a",
        "bluesky_url": "https://bsky.app/profile/a",
        "x_url": "https://x.com/a",
        "pixiv_url": "https://www.pixiv.net/users/1",
        "booth_url": "https://a.booth.pm",
        "典拠形アクセス・ポイント": "山田太郎",
    }
    assert d.natural == {"典拠形アクセス・ポイント": "山田太郎"}
    assert d.sticky == {"典拠形アクセス・ポイント"}
    assert report.items == []


def test_unset_optional_fields_are_null():
    (d,), _ = plan_one(**FULL)
    assert d.values["circle_names"] is None
    assert d.values["pseudonyms"] is None
    assert d.values["x_url"] is None


@pytest.mark.parametrize(
    "fields",
    [
        {"ヨミ": "ヤマダ", "romaji name": "x"},  # no name
        {"名前": "x", "romaji name": "x"},  # no ヨミ
        {"名前": "x", "ヨミ": "ヤマダ"},  # no romaji
        {"名前": "x", "ヨミ": "yamada", "romaji name": "x"},  # not kana
    ],
)
def test_person_missing_required_value_is_skipped(fields):
    desired, report = plan_one(**fields)
    assert desired == []
    (item,) = report.items
    assert item.kind is Kind.SKIPPED


def test_hiragana_reading_loads_as_katakana():
    (d,), report = plan_one(**FULL | {"ヨミ": "やまだ たろう"})
    assert d.values["優先名称の読み"] == "ヤマダ タロウ"
    assert report.items == []


def test_collision_with_database_gets_qualifier():
    (d,), _ = plan_one(taken={"山田太郎"}, **FULL)
    assert d.values["典拠形アクセス・ポイント"] == "山田太郎 (2)"


def test_colliding_people_in_batch():
    a, b = rec("A", **FULL), rec("B", **FULL)
    desired = people.plan([b, a], set(), Report())
    assert [
        (d.source_record, d.values["典拠形アクセス・ポイント"]) for d in desired
    ] == [
        (a["id"], "山田太郎"),
        (b["id"], "山田太郎 (2)"),
    ]


def test_existing_access_point_is_kept_and_reserved():
    a, b = rec("A", **FULL), rec("B", **FULL)
    # b was loaded first earlier: it keeps "山田太郎"; a is new and must not take it
    desired = people.plan([a, b], set(), Report(), existing={b["id"]: "山田太郎"})
    got = {d.source_record: d.values["典拠形アクセス・ポイント"] for d in desired}
    assert got == {b["id"]: "山田太郎", a["id"]: "山田太郎 (2)"}


def run(dsn, records):
    report = Report()
    with psycopg.connect(dsn) as conn:
        ids = people.load(conn, records, report)
        conn.commit()
    return ids, report


def access_points(dsn):
    with psycopg.connect(dsn) as conn:
        return dict(
            conn.execute('SELECT id, "典拠形アクセス・ポイント" FROM "個人"').fetchall()
        )


@pytest.mark.docker
def test_load_writes_people(migrated_db):
    a = rec("A", **FULL | {"サークル": "山田堂", "X": "https://x.com/a"})
    ids, report = run(migrated_db, [a])
    assert report.items == []
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute(
            'SELECT "優先名称", circle_names, x_url FROM "個人"'
        ).fetchone() == ("山田太郎", ["山田堂"], "https://x.com/a")
    assert ids == {a["id"]: ids[a["id"]]}


@pytest.mark.docker
def test_access_points_stable_across_reruns(migrated_db):
    # Access points are stable across re-runs
    a, b = rec("A", **FULL), rec("B", **FULL)
    ids, _ = run(migrated_db, [a, b])
    first = access_points(migrated_db)
    assert first == {ids[a["id"]]: "山田太郎", ids[b["id"]]: "山田太郎 (2)"}
    # swap the Airtable order and the ids: B now sorts first
    a2 = {"id": b["id"], "fields": a["fields"]}
    b2 = {"id": a["id"], "fields": b["fields"]}
    run(migrated_db, [b2, a2])
    assert access_points(migrated_db) == first


@pytest.mark.docker
def test_rerun_unchanged_reports_nothing(migrated_db):
    a, b = rec("A", **FULL), rec("B", **FULL)
    run(migrated_db, [a, b])
    _, report = run(migrated_db, [a, b])
    assert report.items == []


@pytest.mark.docker
def test_new_record_does_not_take_a_loaded_access_point(migrated_db):
    b = rec("B", **FULL)
    run(migrated_db, [b])
    a = rec("A", **FULL)  # sorts before b but arrives later
    run(migrated_db, [a, b])
    aps = sorted(access_points(migrated_db).values())
    assert aps == ["山田太郎", "山田太郎 (2)"]
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute(
            'SELECT "典拠形アクセス・ポイント" FROM "個人" p JOIN ingest.load_source s '
            "ON (s.target_key ->> 'id')::int = p.id WHERE s.source_record = %s",
            (b["id"],),
        ).fetchone() == ("山田太郎",)


@pytest.mark.docker
def test_access_point_taken_by_hand_made_row(migrated_db):
    with psycopg.connect(migrated_db) as conn:
        conn.execute(
            'INSERT INTO "個人" ("優先名称", "優先名称の読み", '
            '"優先名称_ローマ字読み形", "典拠形アクセス・ポイント") '
            "VALUES ('山田太郎', 'ヤマダタロウ', 'Yamada Taro', '山田太郎')"
        )
        conn.commit()
    ids, report = run(migrated_db, [rec("A", **FULL)])
    assert report.items == []
    assert "山田太郎 (2)" in access_points(migrated_db).values()


def test_step_is_registered():
    import importlib.util

    from conftest import REPO

    spec = importlib.util.spec_from_file_location(
        "load_cli_reg_people", REPO / "scripts" / "load" / "__main__.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.STEPS["著者"] is people.step
