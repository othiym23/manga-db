"""The 著者 step (Airtable 著者 -> 個人) and access-point stability."""

import psycopg
import pytest

import people
from tests.load.conftest import rec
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
            "notes": "**メモ**",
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
        "mangaupdates_url": "https://www.mangaupdates.com/a",
        "bluesky_url": "https://bsky.app/profile/a",
        "x_url": "https://x.com/a",
        "pixiv_url": "https://www.pixiv.net/users/1",
        "booth_url": "https://a.booth.pm",
        "notes": "**メモ**",
        "典拠形アクセス・ポイント": "山田太郎",
    }
    assert d.natural == {"典拠形アクセス・ポイント": "山田太郎"}
    assert d.sticky == {"典拠形アクセス・ポイント"}
    assert report.items == []


def test_unset_optional_fields_are_null():
    (d,), _ = plan_one(**FULL)
    assert d.values["x_url"] is None


@pytest.mark.parametrize(
    "fields",
    [
        {"ヨミ": "ヤマダ", "romaji name": "x"},  # no name
        {"名前": "x", "romaji name": "x"},  # no ヨミ
        {"名前": "x", "ヨミ": "ヤマダ"},  # no romaji
        {"名前": "x", "ヨミ": "yamada", "romaji name": "x"},  # not kana
        {"名前": 2001, "ヨミ": "ヤマダ", "romaji name": "x"},  # not text (#143)
        {"名前": "x", "ヨミ": ["ヤマダ"], "romaji name": "x"},  # not text (#143)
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


def one(name, reading, romaji, **more):
    return plan_one(**{"名前": name, "ヨミ": reading, "romaji name": romaji} | more)


def triple(d):
    return tuple(
        d.values[c] for c in ("優先名称", "優先名称の読み", "優先名称_ローマ字読み形")
    )


def test_ndl_form_reading_loads():
    (d,), report = one("山田, J太", "ヤマダ, Jタ", "Yamada, J-ta")
    assert triple(d) == ("山田, J太", "ヤマダ, Jタ", "Yamada, J-ta")
    assert report.items == []


def test_historical_kana_converted():
    (d,), report = one("荒井啓一", "アラヰケイイチ", "Arai Keiichi")
    assert d.values["優先名称の読み"].startswith("アライ")
    (item,) = report.items
    assert item.kind is Kind.KANA_CONVERTED
    assert item.detail == "ヰ→イ"
    assert item.source_record == d.source_record


def test_comma_form_derived():
    (d,), report = one("山本直樹", "ヤマモトナオキ", "YAMAMOTO Naoki")
    assert triple(d) == ("山本, 直樹", "ヤマモト, ナオキ", "Yamamoto, Naoki")
    (item,) = report.items
    assert item.kind is Kind.NAME_DERIVED
    assert "山本, 直樹" in item.detail


def test_one_word_romaji_one_unit():
    (d,), report = one("くずしろ", "クズシロ", "Kuzushiro")
    assert triple(d) == ("くずしろ", "クズシロ", "Kuzushiro")
    assert report.items == []


def test_undecidable_split_skipped():
    desired, report = one("イノウエ", "イノウエ", "INOUE Koharu")
    assert desired == []
    (item,) = report.items
    assert item.kind is Kind.SKIPPED
    assert item.detail


def test_combined_record_skipped():
    desired, report = one("くずしろ", "クズシロ／カツラギハジメ", "Kuzushiro")
    assert desired == []
    (item,) = report.items
    assert item.kind is Kind.SKIPPED
    assert "several names" in item.detail


def test_inconsistent_comma_skipped():
    desired, report = one("龍, 幸伸", "タツユキノブ", "Tatsu Yukinobu")
    assert desired == []
    (item,) = report.items
    assert item.kind is Kind.SKIPPED
    assert item.detail


def test_names_are_trimmed_before_the_rules():
    (d,), report = one("双龍 ", " ソウリュウ", "Souryuu")
    assert triple(d) == ("双龍", "ソウリュウ", "Souryuu")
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
    a = rec("A", **FULL | {"X": "https://x.com/a"})
    ids, report = run(migrated_db, [a])
    assert report.items == []
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute('SELECT "優先名称", x_url FROM "個人"').fetchone() == (
            "山田太郎",
            "https://x.com/a",
        )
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

    from tests.load.conftest import REPO

    spec = importlib.util.spec_from_file_location(
        "load_cli_reg_people", REPO / "scripts" / "load" / "__main__.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.STEPS["著者"] is people.step


# Pen names (別名 -> 個人と個人との関連)


def alias_plan(records, ids, existing=frozenset()):
    report = Report()
    return people.plan_aliases(records, ids, set(existing), report), report


IDS = {rec("A")["id"]: 1, rec("B")["id"]: 2}
A, B = rec("A")["id"], rec("B")["id"]


def test_one_sided_link_is_one_desired():
    desired, report = alias_plan([rec("A", 別名=[B]), rec("B")], IDS)
    assert report.items == []
    [d] = desired
    assert (d.source_table, d.source_record, d.target_table, d.part) == (
        "著者",
        A,
        "個人と個人との関連",
        B,
    )
    assert d.natural == {"個人_id": 1, "関連先_個人_id": 2}
    assert d.values == d.natural | {"関連指示子": "別名"}


def test_link_from_both_records_is_one_desired():
    desired, report = alias_plan([rec("B", 別名=[A]), rec("A", 別名=[B])], IDS)
    assert report.items == []
    assert len(desired) == 1 and desired[0].source_record == A


def test_self_link_is_reported():
    desired, report = alias_plan([rec("A", 別名=[A])], IDS)
    assert desired == []
    assert [i.kind for i in report.items] == [Kind.SKIPPED]


def test_link_to_skipped_record_is_unresolved():
    desired, report = alias_plan([rec("A", 別名=[B]), rec("B")], {A: 1})
    assert desired == []
    assert [i.kind for i in report.items] == [Kind.UNRESOLVED]
    assert report.items[0].source_record == A


def test_pair_stored_reversed_keeps_stored_orientation():
    [d], _ = alias_plan([rec("A", 別名=[B])], IDS, existing={(2, 1)})
    assert d.natural == {"個人_id": 2, "関連先_個人_id": 1}


def test_new_pair_is_written_smaller_person_id_first():
    ids = {A: 7, B: 3}
    [d], _ = alias_plan([rec("A", 別名=[B])], ids)
    assert d.natural == {"個人_id": 3, "関連先_個人_id": 7}


def run_step(dsn, records):
    report = Report()
    with psycopg.connect(dsn) as conn:
        people.step(conn, {"著者": records}, report)
        conn.commit()
    return report


def links(dsn):
    with psycopg.connect(dsn) as conn:
        return conn.execute(
            'SELECT "個人_id", "関連先_個人_id", "関連指示子" FROM "個人と個人との関連"'
        ).fetchall()


@pytest.mark.docker
def test_one_sided_link_loads_once_and_rerun_adds_nothing(migrated_db):
    a = rec("A", **FULL | {"別名": [B]})
    b = rec(
        "B",
        **FULL
        | {"名前": "山田花子", "ヨミ": "ヤマダハナコ", "romaji name": "Yamada Hanako"},
    )
    assert run_step(migrated_db, [a, b]).items == []
    first = links(migrated_db)
    assert len(first) == 1 and first[0][2] == "別名"
    assert run_step(migrated_db, [a, b]).items == []
    assert links(migrated_db) == first
    # the link made from the other side too changes nothing
    b2 = rec("B", **b["fields"] | {"別名": [A]})
    assert run_step(migrated_db, [a, b2]).items == []
    assert links(migrated_db) == first
    # removed on both sides while B is skipped: B is out of scope, so the
    # row stays (D8)
    a2 = rec("A", **FULL | {"別名": []})
    skipped = rec("B", **{k: v for k, v in b2["fields"].items() if k != "ヨミ"})
    skipped["fields"]["別名"] = []
    report = run_step(migrated_db, [a2, skipped])
    assert links(migrated_db) == first
    assert [i.kind for i in report.items] == [Kind.SKIPPED]
    # removed on both sides: the row goes, and is reported (#61, D8)
    a2 = rec("A", **FULL | {"別名": []})
    b3 = rec("B", **b2["fields"] | {"別名": []})
    report = run_step(migrated_db, [a2, b3])
    assert links(migrated_db) == []
    (item,) = report.items
    assert item.kind is Kind.LINK_REMOVED and item.source_record == A
    assert item.target.startswith("個人と個人との関連 ")
    assert report.exit_status(False) == 0
