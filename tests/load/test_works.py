"""The 作品 step: 著作, 表現形, edition_run and discovery_source."""

import psycopg
import pytest

import works
from tests.load.conftest import rec
from report import Kind, Report
from works import Label, novel_title, split_edition

AP = "典拠形アクセス・ポイント"
YAMADA = "rec" + "P1".rjust(14, "0")
SATO = "rec" + "P2".rjust(14, "0")
CREATORS = {YAMADA: "山田太郎", SATO: "佐藤花子"}
JP_LABEL = "rec" + "LJ".rjust(14, "0")
US_LABEL = "rec" + "LU".rjust(14, "0")
BUNKO_LABEL = "rec" + "LB".rjust(14, "0")
LABELS = {
    JP_LABEL: Label("ja", "マーガレットコミックス"),
    US_LABEL: Label("en", "Viz Signature"),
    BUNKO_LABEL: Label("ja", "Sneaker Bunko"),
}


def work(suffix, title, **fields):
    return rec(suffix, **({"原題": title} | fields))


def manga(suffix, work_id, number, creators=(YAMADA,), label=JP_LABEL, **fields):
    return rec(
        suffix,
        **{
            "作品": [work_id],
            "巻次": number,
            "著者": list(creators),
            "レーベル": [label],
        }
        | fields,
    )


def book(suffix, work_id, title, number, creators=(SATO,), label=BUNKO_LABEL):
    return rec(
        suffix,
        **{
            "単行本のタイトル": title,
            "作品": [work_id],
            "巻数": number,
            "作家": list(creators),
            "インプリント": [label],
        },
    )


def plan(work_records, manga_records=(), book_records=(), **kwargs):
    report = Report()
    by_work = works.volumes_by_work(list(manga_records), list(book_records))
    result = works.plan(work_records, by_work, CREATORS, LABELS, report, **kwargs)
    return result, report


def by_key(p):
    return {d.source_record + "|" + d.part: d for d in p.著作}


# --- pure helpers ------------------------------------------------------------


def test_split_edition():
    assert split_edition("花とみつばち（小学館完全版）") == ("花とみつばち", "完全版")
    assert split_edition("レッド：1969~1972（新装版）") == (
        "レッド：1969~1972",
        "新装版",
    )
    assert split_edition("ゆるキャン△") == ("ゆるキャン△", None)


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("めぞん一刻 (ワイド版)", ("めぞん一刻", "ワイド版")),
        ("X（愛蔵版）", ("X", "愛蔵版")),
        ("X (文庫版) ", ("X", "文庫版")),
        ("X（特別編）", ("X（特別編）", None)),  # unknown parenthesized text stays
        ("X（新装版）続", ("X（新装版）続", None)),  # not trailing
    ],
)
def test_split_edition_variants(title, expected):
    assert split_edition(title) == expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("小説 X １", "小説 X"),
        ("小説 X ２", "小説 X"),
        ("小説X12", "小説X"),
        ("小説 X 2.5", "小説 X"),
        ("小説 X", "小説 X"),
        ("１", "1"),  # nothing would be left: kept
    ],
)
def test_novel_title(title, expected):
    assert novel_title(title) == expected


def test_label_info_maps_country_to_language():
    pub_jp = rec("J", Country="日本")
    pub_us = rec("U", Country="USA")
    pub_fr = rec("F", Country="France")
    labels = [
        rec("1", **{"imprint name": "A", "出版社": [pub_jp["id"]]}),
        rec("2", **{"spine text": "B", "出版社": [pub_us["id"]]}),
        rec("3", **{"imprint name": "C", "出版社": [pub_fr["id"]]}),
        rec("4", **{"imprint name": "D"}),
    ]
    info = works.label_info(labels, [pub_jp, pub_us, pub_fr])
    assert info == {
        labels[0]["id"]: Label("ja", "A"),
        labels[1]["id"]: Label("en", "B"),
        labels[2]["id"]: Label(None, "C"),
        labels[3]["id"]: Label(None, "D"),
    }


# --- planning ----------------------------------------------------------------


def test_work_row_maps_fields():
    w = work(
        "1",
        "花と虫",
        完結=True,
        **{"Baka Updates": "https://www.mangaupdates.com/s", "Notes": "**注**\n"},
    )
    p, report = plan([w], [manga("V1", w["id"], 1)])
    (d,) = p.著作
    assert (d.source_table, d.source_record, d.target_table, d.part) == (
        "作品",
        w["id"],
        "著作",
        "",
    )
    assert d.values == {
        "title": "花と虫",
        "連載状況": "完結",
        "mangaupdates_url": "https://www.mangaupdates.com/s",
        "notes": "**注**\n",
        "アンソロジー": False,
        AP: "山田太郎. 花と虫",
    }
    assert d.natural == {AP: "山田太郎. 花と虫"}
    assert d.sticky == {AP}
    assert report.items == []
    assert p.work_key == {w["id"]: w["id"]}


def test_kanketsu_maps_to_renzai_jokyo():
    done = work("1", "A", 完結=True)
    ongoing = work("2", "B")
    p, _ = plan([done, ongoing])
    got = {d.source_record: d.values["連載状況"] for d in p.著作}
    assert got == {done["id"]: "完結", ongoing["id"]: "連載中"}


def test_no_creator_access_point_is_title():
    w = work("1", "A")
    p, report = plan([w])
    assert p.著作[0].values[AP] == "A"
    assert report.items == []


def test_first_creator_is_lowest_volume_then_record_id():
    w = work("1", "A")
    vols = [
        manga("V3", w["id"], 2, creators=(YAMADA,)),
        manga("V2", w["id"], 1, creators=(SATO, YAMADA)),
        manga("V1", w["id"], 10, creators=(YAMADA,)),
    ]
    p, _ = plan([w], vols)
    assert p.著作[0].values[AP] == "佐藤花子. A"
    # a tie on 巻次 goes to the lower record id
    tie = [
        manga("V9", w["id"], 1, creators=(YAMADA,)),
        manga("V8", w["id"], 1, creators=(SATO,)),
    ]
    p, _ = plan([w], tie)
    assert p.著作[0].values[AP] == "佐藤花子. A"


def test_first_creator_skips_volumes_without_creators():
    w = work("1", "A")
    vols = [
        manga("V1", w["id"], 1, creators=()),
        manga("V3", w["id"], 3, creators=(YAMADA,)),
        manga("V2", w["id"], 2, creators=(SATO,)),
    ]
    p, _ = plan([w], vols)
    assert p.著作[0].values[AP] == "佐藤花子. A"


def test_unloaded_first_creator_is_unresolved():
    w = work("1", "A")
    p, report = plan([w], [manga("V1", w["id"], 1, creators=("recUNKNOWN0000000",))])
    assert p.著作 == []
    (item,) = report.items
    assert item.kind is Kind.UNRESOLVED
    assert "recUNKNOWN0000000" in item.detail


def test_loaded_work_keeps_access_point_even_if_creator_unresolved():
    w = work("1", "A")
    p, report = plan(
        [w],
        [manga("V1", w["id"], 1, creators=("recUNKNOWN0000000",))],
        existing={(w["id"], ""): "旧. A"},
    )
    assert p.著作[0].values[AP] == "旧. A"
    assert report.items == []


ANTHOLOGY = "やがて君になる 公式コミックアンソロジー"
ZERO_DETAIL = "only volumes whose 巻次 is not a whole number from 1 credit a creator"


def test_anthology_access_point_is_title():
    # An anthology's access point is its title
    w = work("1", ANTHOLOGY, アンソロジー=True)
    vols = [
        manga("V1", w["id"], 1, creators=(YAMADA, SATO)),
        manga("V2", w["id"], 2, creators=(SATO,)),
    ]
    p, report = plan([w], vols)
    (d,) = p.著作
    assert d.values[AP] == ANTHOLOGY
    assert d.values["アンソロジー"] is True
    assert report.items == []
    rows = works.expression_rows(p, {w["id"]: 1}, {w["id"]: ANTHOLOGY}, set(), {})
    assert [r.values[AP] for r in rows] == [f"{ANTHOLOGY}. 日本語"]


def test_anthology_title_collision_gets_qualifier():
    # Two anthologies with the same title get qualifiers
    a = work("A", ANTHOLOGY, アンソロジー=True)
    b = work("B", ANTHOLOGY, アンソロジー=True)
    p, _ = plan([b, a], [manga("V1", a["id"], 1), manga("V2", b["id"], 1)])
    got = {d.source_record: d.values[AP] for d in p.著作}
    assert got == {a["id"]: ANTHOLOGY, b["id"]: f"{ANTHOLOGY} (2)"}


def test_anthology_needs_no_loaded_creator():
    w = work("1", ANTHOLOGY, アンソロジー=True)
    p, report = plan([w], [manga("V1", w["id"], 1, creators=("recUNKNOWN0000000",))])
    assert [d.values[AP] for d in p.著作] == [ANTHOLOGY]
    assert report.items == []


def test_first_creator_comes_from_lowest_volume():
    # The first creator comes from the lowest-numbered volume; a decimal
    # volume (skipped by the volume step) is passed over
    w = work("1", "A")
    vols = [
        manga("V1", w["id"], 0.5, creators=(YAMADA,)),
        manga("V2", w["id"], 3, creators=(YAMADA,)),
        manga("V3", w["id"], 2, creators=(SATO,)),
    ]
    p, _ = plan([w], vols)
    assert p.著作[0].values[AP] == "佐藤花子. A"


def test_decimal_creator_is_unresolved():
    # A decimal volume's creator never names a new work (no decimal 巻次)
    w = work("1", "A")
    vols = [
        manga("V1", w["id"], 3, creators=()),
        manga("V2", w["id"], 4.1, creators=(YAMADA,)),
    ]
    p, report = plan([w], vols)
    assert p.著作 == []
    assert [(i.kind, i.source_record, i.detail) for i in report.items] == [
        (Kind.UNRESOLVED, w["id"], ZERO_DETAIL)
    ]


def test_volume_zero_creator_is_unresolved():
    # A volume-0 creator never names a new work
    w = work("1", "A")
    vols = [
        manga("V1", w["id"], 0, creators=(YAMADA,)),
        manga("V2", w["id"], 1, creators=()),
    ]
    p, report = plan([w], vols)
    assert p.著作 == []
    assert p.work_key == {}
    assert [(i.kind, i.source_record, i.detail) for i in report.items] == [
        (Kind.UNRESOLVED, w["id"], ZERO_DETAIL)
    ]
    # a loaded 作品 keeps its access point
    p, report = plan([w], vols, existing={(w["id"], ""): "旧. A"})
    assert [d.values[AP] for d in p.著作] == ["旧. A"]
    assert report.items == []


def test_anthology_with_only_volume_zero():
    # F3: the rule has no anthology exemption
    w = work("1", ANTHOLOGY, アンソロジー=True)
    p, report = plan([w], [manga("V1", w["id"], 0, creators=(YAMADA,))])
    assert p.著作 == []
    assert p.anthologies == set()
    assert [(i.kind, i.source_record, i.detail) for i in report.items] == [
        (Kind.UNRESOLVED, w["id"], ZERO_DETAIL)
    ]


def test_novel_with_only_volume_zero_is_unresolved():
    # F11: the 巻次 0 check covers novel parts
    w = work("1", "X")
    books = [book("B1", w["id"], "小説 X 0", 0)]
    p, report = plan([w], [manga("V1", w["id"], 1)], books)
    assert set(p.work_key) == {w["id"]}
    assert p.novels == []
    assert [(i.kind, i.source_record, i.detail) for i in report.items] == [
        (Kind.UNRESOLVED, w["id"], ZERO_DETAIL)
    ]


def test_plan_records_anthologies_and_novels():
    anthology = work("1", ANTHOLOGY, アンソロジー=True)
    series = work("2", "X")
    vols = [manga("V1", anthology["id"], 1), manga("V2", series["id"], 1)]
    books = [book("B1", series["id"], "小説 X １", 1)]
    p, _ = plan([anthology, series], vols, books)
    assert p.anthologies == {anthology["id"]}
    assert p.novels == [(series["id"], "novel:小説 X")]
    flags = {(d.source_record, d.part): d.values.get("アンソロジー") for d in p.著作}
    assert flags[(anthology["id"], "")] is True
    assert flags[(series["id"], "")] is False


def test_work_without_title_is_skipped():
    p, report = plan([rec("1", 完結=True)])
    assert p.著作 == []
    assert [i.kind for i in report.items] == [Kind.SKIPPED]


def test_colliding_work_access_points():
    # Colliding access points get qualifiers
    a, b = work("A", "同じ"), work("B", "同じ")
    p, _ = plan([b, a], [manga("V1", a["id"], 1), manga("V2", b["id"], 1)])
    got = {d.source_record: d.values[AP] for d in p.著作}
    assert got == {a["id"]: "山田太郎. 同じ", b["id"]: "山田太郎. 同じ (2)"}


def test_existing_work_access_point_is_reserved():
    a, b = work("A", "同じ"), work("B", "同じ")
    p, _ = plan([a, b], existing={(b["id"], ""): "同じ"})
    got = {d.source_record: d.values[AP] for d in p.著作}
    assert got == {b["id"]: "同じ", a["id"]: "同じ (2)"}


def test_taken_access_point_gets_qualifier():
    p, _ = plan([work("A", "同じ")], taken={"同じ"})
    assert p.著作[0].values[AP] == "同じ (2)"


def test_japanese_expression_and_run_always():
    w = work("1", "A", 日本版既刊=7)
    p, _ = plan([w])
    assert [(e.work, e.language, e.part, e.title) for e in p.expressions] == [
        (w["id"], "ja", "ja", "A")
    ]
    assert [
        (r.work, r.language, r.edition_type, r.既刊, r.source_record, r.part)
        for r in p.runs
    ] == [(w["id"], "ja", "単行本", 7, w["id"], "ja:単行本")]


def test_english_expression_when_licensed_or_english_volumes():
    licensed = work(
        "1", "A", **{"licensed?": True, "licensed title": "A!", "英語版既刊": 3}
    )
    english_vols = work("2", "B")
    plain = work("3", "C")
    p, _ = plan(
        [licensed, english_vols, plain],
        [
            manga("V1", english_vols["id"], 1, label=US_LABEL),
            manga("V2", plain["id"], 1),
        ],
    )
    langs = {(e.work, e.language): e.title for e in p.expressions}
    assert langs == {
        (licensed["id"], "ja"): "A",
        (licensed["id"], "en"): "A!",
        (english_vols["id"], "ja"): "B",
        (english_vols["id"], "en"): None,
        (plain["id"], "ja"): "C",
    }
    runs = {(r.work, r.language): (r.edition_type, r.既刊) for r in p.runs}
    assert runs[(licensed["id"], "en")] == ("単行本", 3)
    assert runs[(english_vols["id"], "en")] == ("単行本", None)


def test_kanzenban_without_original_becomes_own_work():
    # A 完全版 作品 without an original becomes its own 著作
    w = work("1", "花とみつばち（小学館完全版）", 日本版既刊=4)
    p, report = plan([w])
    (d,) = p.著作
    assert d.values["title"] == "花とみつばち"
    assert d.values[AP] == "花とみつばち"
    assert [(r.work, r.edition_type, r.既刊) for r in p.runs] == [
        (w["id"], "完全版", 4)
    ]
    assert p.work_key == {w["id"]: w["id"]}
    (item,) = report.items
    assert (item.kind, item.source_record) == (Kind.EDITION_FROM_TITLE, w["id"])


def test_shinsoban_joins_its_original():
    # A 新装版 作品 joins its original
    original = work("1", "X", 日本版既刊=10)
    edition = work(
        "2",
        "Ｘ（新装版）",  # full-width X: NFKC equal to the original's 原題
        日本版既刊=5,
        **{"JP series page": "https://example-publisher.jp/x-new"},
    )
    p, report = plan([original, edition])
    assert [d.source_record for d in p.著作] == [original["id"]]
    assert [e.source_record for e in p.expressions] == [original["id"]]
    assert p.work_key == {original["id"]: original["id"], edition["id"]: original["id"]}
    runs = {(r.source_record, r.part): (r.work, r.edition_type, r.既刊) for r in p.runs}
    assert runs == {
        (original["id"], "ja:単行本"): (original["id"], "単行本", 10),
        # the part names the 表現形 the run hangs on: the original's
        (edition["id"], f"{original['id']}:ja:新装版"): (original["id"], "新装版", 5),
    }
    (source,) = p.sources
    assert (source.work, source.source_record) == (original["id"], edition["id"])
    assert [(i.kind, i.source_record) for i in report.items] == [
        (Kind.EDITION_FROM_TITLE, edition["id"])
    ]


def test_joining_edition_with_english_volumes_adds_english_to_original():
    original = work("1", "X", **{"licensed title": "X!"})
    edition = work("2", "X（完全版）", 英語版既刊=2)
    p, _ = plan([original, edition], [manga("V1", edition["id"], 1, label=US_LABEL)])
    assert {(e.work, e.language, e.title) for e in p.expressions} == {
        (original["id"], "ja", "X"),
        (original["id"], "en", "X!"),
    }
    runs = {(r.source_record, r.language): (r.edition_type, r.既刊) for r in p.runs}
    assert runs[(edition["id"], "en")] == ("完全版", 2)
    assert (original["id"], "en") not in runs  # the original has no English run


def test_series_page_becomes_source():
    # A series page becomes a source
    w = work(
        "1", "A", **{"JP series page": "https://www.example-publisher.jp/series/1"}
    )
    p, _ = plan([w])
    (s,) = p.sources
    assert (s.work, s.locator, s.needs_jp_egress, s.source_record) == (
        w["id"],
        "https://www.example-publisher.jp/series/1",
        False,
        w["id"],
    )


@pytest.mark.parametrize(
    ("url", "flagged"),
    [
        ("https://www.s-manga.net/items/x.html", True),
        ("https://s-manga.net/", True),
        ("https://www.melonbooks.co.jp/a", True),
        ("https://not-s-manga.net/", False),
        ("https://s-manga.net.example.com/", False),
    ],
)
def test_geoblocked_host_is_flagged(url, flagged):
    # A geoblocked host is flagged
    p, _ = plan([work("1", "A", **{"JP series page": url})])
    assert p.sources[0].needs_jp_egress is flagged


def test_novelization_is_own_work():
    # A novelization is its own 著作 (R7)
    w = work("1", "X")
    vols = [manga("V1", w["id"], 1), manga("V2", w["id"], 2)]
    books = [book("B2", w["id"], "小説 X ２", 2), book("B1", w["id"], "小説 X １", 1)]
    p, report = plan([w], vols, books)
    key = f"novel:{w['id']}:小説 X"
    got = by_key(p)
    novel = got[w["id"] + "|novel:小説 X"]
    assert novel.values == {
        "title": "小説 X",
        "アンソロジー": False,
        AP: "佐藤花子. 小説 X",
    }
    assert got[w["id"] + "|"].values[AP] == "山田太郎. X"
    assert p.work_key == {w["id"]: w["id"], key: key}
    assert [(e.work, e.language, e.part) for e in p.expressions if e.work == key] == [
        (key, "ja", "novel:小説 X")
    ]
    assert [(r.edition_type, r.既刊, r.part) for r in p.runs if r.work == key] == [
        ("文庫版", None, "novel:小説 X:文庫版")
    ]
    assert report.items == []


def test_english_novelization_is_skipped():
    w = work("1", "X")
    english = book("B2", w["id"], "Novel X 1", 1, label=US_LABEL)
    books = [book("B1", w["id"], "小説 X １", 1), english]
    p, report = plan([w], [manga("V1", w["id"], 1)], books)
    assert set(p.work_key) == {w["id"], f"novel:{w['id']}:小説 X"}
    assert {e.language for e in p.expressions} == {"ja"}
    assert [
        (i.kind, i.source_table, i.source_record, i.detail) for i in report.items
    ] == [
        (Kind.SKIPPED, "書籍", english["id"], "English novelization not supported yet")
    ]


def test_light_novel_only_work_uses_books():
    w = work("1", "L", 日本版既刊=3)
    p, _ = plan([w], [], [book("B1", w["id"], "L １", 1)])
    (d,) = p.著作
    assert d.part == ""
    assert d.values[AP] == "佐藤花子. L"
    assert [(r.edition_type, r.既刊) for r in p.runs] == [("文庫版", 3)]


def test_plan_ignores_record_order():
    a, b = work("A", "同じ"), work("B", "同じ")
    p1, _ = plan([a, b])
    p2, _ = plan([b, a])
    assert p1 == p2


def test_expression_rows_use_work_access_point():
    w = work("1", "A", **{"licensed?": True, "licensed title": "A!"})
    p, _ = plan([w])
    rows = works.expression_rows(p, {w["id"]: 42}, {w["id"]: "山田. A"}, set(), {})
    got = {d.part: (d.natural, d.values) for d in rows}
    assert got["ja"] == (
        {"著作_id": 42, "language": "ja"},
        {
            "著作_id": 42,
            "language": "ja",
            "is_original": True,
            "title": "A",
            AP: "山田. A. 日本語",
        },
    )
    assert got["en"][1]["is_original"] is False
    assert got["en"][1][AP] == "山田. A. 英語"
    assert all(d.sticky == {AP} for d in rows)


# --- loading -----------------------------------------------------------------


def person(suffix, name):
    return rec(suffix, **{"名前": name, "ヨミ": "ヤマダ", "romaji name": "Yamada"})


def all_records(work_records, manga_records=(), book_records=(), people_records=()):
    jp = rec("PJ", 会社名="集英社", Country="日本")
    us = rec("PU", 会社名="Viz", Country="USA")
    labels = [
        rec("LJ", **{"imprint name": "マーガレットコミックス", "出版社": [jp["id"]]}),
        rec("LU", **{"imprint name": "Viz Signature", "出版社": [us["id"]]}),
        rec("LB", **{"imprint name": "Sneaker Bunko", "出版社": [jp["id"]]}),
    ]
    assert [lab["id"] for lab in labels] == [JP_LABEL, US_LABEL, BUNKO_LABEL]
    return {
        "出版社": [jp, us],
        "stores": [],
        "レーベル": labels,
        "著者": list(people_records),
        "作品": list(work_records),
        "紙単行本": list(manga_records),
        "書籍": list(book_records),
    }


def run(dsn, records):
    import people

    report = Report()
    with psycopg.connect(dsn) as conn:
        people.step(conn, records, Report())
        works.step(conn, records, report)
        conn.commit()
    return report


def rows(dsn, query):
    with psycopg.connect(dsn) as conn:
        return conn.execute(query).fetchall()


SAMPLE_PEOPLE = [person("P1", "山田太郎")]


def sample():
    """An original with English, a novelization, a joining edition with English
    volumes, and an edition without an original."""
    original = work(
        "1",
        "X",
        日本版既刊=10,
        **{
            "licensed?": True,
            "licensed title": "X!",
            "英語版既刊": 4,
            "JP series page": "https://www.s-manga.net/x",
        },
    )
    edition = work("2", "X（新装版）", 日本版既刊=5, 英語版既刊=2)
    other = work("3", "Y（小学館完全版）")
    vols = [
        manga("V1", original["id"], 1),
        manga("V2", edition["id"], 1, label=US_LABEL),
    ]
    books = [book("B1", original["id"], "小説 X １", 1)]
    people_records = [*SAMPLE_PEOPLE, person("P2", "佐藤花子")]
    return [original, edition, other], vols, books, people_records


@pytest.mark.docker
def test_load_writes_works(migrated_db):
    work_records, vols, books, people_records = sample()
    report = run(migrated_db, all_records(work_records, vols, books, people_records))
    assert sorted(i.kind for i in report.items) == [Kind.EDITION_FROM_TITLE] * 2
    assert sorted(
        rows(migrated_db, f'SELECT title, "連載状況"::text, "{AP}" FROM "著作"')
    ) == [
        ("X", "連載中", "山田太郎. X"),
        ("Y", "連載中", "Y"),
        ("小説 X", "連載中", "佐藤花子. 小説 X"),
    ]
    assert sorted(
        rows(
            migrated_db,
            f'SELECT w.title, e.language::text, e.is_original, e.title, e."{AP}" '
            'FROM "表現形" e JOIN "著作" w ON w.id = e."著作_id"',
        )
    ) == [
        ("X", "en", False, "X!", "山田太郎. X. 英語"),
        ("X", "ja", True, "X", "山田太郎. X. 日本語"),
        ("Y", "ja", True, "Y", "Y. 日本語"),
        ("小説 X", "ja", True, "小説 X", "佐藤花子. 小説 X. 日本語"),
    ]
    assert rows(
        migrated_db,
        'SELECT w.title, e.language::text, r.edition_type::text, r."既刊" '
        'FROM edition_run r JOIN "表現形" e ON e.id = r."表現形_id" '
        'JOIN "著作" w ON w.id = e."著作_id" ORDER BY 1, 2, 3',
    ) == [
        ("X", "en", "単行本", 4),
        ("X", "en", "新装版", 2),
        ("X", "ja", "単行本", 10),
        ("X", "ja", "新装版", 5),
        ("Y", "ja", "完全版", None),
        ("小説 X", "ja", "文庫版", None),
    ]
    assert rows(
        migrated_db,
        "SELECT e.language::text, s.kind::text, s.locator, s.enabled, "
        's.needs_jp_egress FROM discovery_source s JOIN "表現形" e '
        'ON e.id = s."表現形_id"',
    ) == [("ja", "publisher_series_page", "https://www.s-manga.net/x", True, True)]


@pytest.mark.docker
def test_rerun_unchanged_is_noop(migrated_db):
    work_records, vols, books, people_records = sample()
    records = all_records(work_records, vols, books, people_records)
    run(migrated_db, records)
    before = rows(migrated_db, "SELECT * FROM ingest.load_target ORDER BY 1, 2")
    report = run(migrated_db, records)
    assert [i.kind for i in report.items] == [Kind.EDITION_FROM_TITLE] * 2
    assert rows(migrated_db, "SELECT * FROM ingest.load_target ORDER BY 1, 2") == before
    assert rows(migrated_db, "SELECT count(*) FROM discovery_source") == [(1,)]


AP_QUERY = f'SELECT "{AP}" FROM "著作" UNION ALL SELECT "{AP}" FROM "表現形" ORDER BY 1'


@pytest.mark.docker
def test_access_points_stable_across_reruns(migrated_db):
    # Access points are stable across re-runs (著作 and 表現形)
    a, b = work("A", "同じ"), work("B", "同じ")
    records = all_records([a, b])
    run(migrated_db, records)
    first = rows(migrated_db, AP_QUERY)
    assert first == [
        ("同じ",),
        ("同じ (2)",),
        ("同じ (2). 日本語",),
        ("同じ. 日本語",),
    ]
    # a volume with a creator appears later: the loaded access points stay
    records = all_records(
        [b, a],
        [manga("V1", a["id"], 1), manga("V2", b["id"], 1)],
        people_records=SAMPLE_PEOPLE,
    )
    report = run(migrated_db, records)
    assert report.items == []
    assert rows(migrated_db, AP_QUERY) == first


@pytest.mark.docker
def test_sample_access_points_stable_across_reruns(migrated_db):
    work_records, vols, books, people_records = sample()
    run(migrated_db, all_records(work_records, vols, books, people_records))
    first = rows(migrated_db, AP_QUERY)
    assert len(first) == 7  # 3 著作, 4 表現形
    reversed_records = all_records(
        work_records[::-1], vols[::-1], books, people_records[::-1]
    )
    run(migrated_db, reversed_records)
    assert rows(migrated_db, AP_QUERY) == first


@pytest.mark.docker
def test_unloaded_creator_is_unresolved(migrated_db):
    w = work("1", "A")
    report = run(migrated_db, all_records([w], [manga("V1", w["id"], 1)]))
    assert [i.kind for i in report.items] == [Kind.UNRESOLVED]
    assert rows(migrated_db, 'SELECT count(*) FROM "著作"') == [(0,)]


@pytest.mark.docker
def test_anthology_flag_follows_airtable(migrated_db):
    # The anthology flag loads from the 作品
    flag = 'SELECT "アンソロジー" FROM "著作"'
    run(migrated_db, all_records([work("1", ANTHOLOGY, アンソロジー=True)]))
    assert rows(migrated_db, flag) == [(True,)]
    run(migrated_db, all_records([work("1", ANTHOLOGY)]))
    assert rows(migrated_db, flag) == [(False,)]


@pytest.mark.docker
def test_gone_work_is_reported(migrated_db):
    a, b = work("A", "A"), work("B", "B")
    run(migrated_db, all_records([a, b]))
    report = run(migrated_db, all_records([a]))
    assert [(i.kind, i.source_record) for i in report.items] == [(Kind.GONE, b["id"])]


@pytest.mark.docker
def test_expression_keys(migrated_db):
    work_records, vols, books, people_records = sample()
    original, edition, _ = work_records
    records = all_records(work_records, vols, books, people_records)
    run(migrated_db, records)
    with psycopg.connect(migrated_db) as conn:
        keys = works.expression_keys(conn, works.current_plan(conn, records))
    ids = dict(rows(migrated_db, f'SELECT "{AP}", id FROM "表現形"'))
    novel = f"novel:{original['id']}:小説 X"
    y = work_records[2]["id"]
    assert keys == {
        (original["id"], "ja"): {"id": ids["山田太郎. X. 日本語"]},
        (original["id"], "en"): {"id": ids["山田太郎. X. 英語"]},
        (edition["id"], "ja"): {"id": ids["山田太郎. X. 日本語"]},
        (edition["id"], "en"): {"id": ids["山田太郎. X. 英語"]},
        (novel, "ja"): {"id": ids["佐藤花子. 小説 X. 日本語"]},
        (y, "ja"): {"id": ids["Y. 日本語"]},
    }


@pytest.mark.docker
def test_edition_joins_an_original_added_later(migrated_db):
    edition = work("2", "X（完全版）", 日本版既刊=5)
    run(migrated_db, all_records([edition]))
    original = work("1", "X", 日本版既刊=10)
    records = all_records([original, edition])
    report = run(migrated_db, records)
    assert sorted((i.kind, i.source_record, i.detail) for i in report.items) == sorted(
        [
            (
                Kind.EDITION_FROM_TITLE,
                edition["id"],
                f"edition 完全版; joins 作品 {original['id']}",
            ),
            (Kind.GONE, edition["id"], "no longer produced: 著作; kept in Postgres"),
            (
                Kind.GONE,
                edition["id"],
                "no longer produced: 表現形 part ja; kept in Postgres",
            ),
            (
                Kind.GONE,
                edition["id"],
                "no longer produced: edition_run part ja:完全版; kept in Postgres",
            ),
        ]
    )
    with psycopg.connect(migrated_db) as conn:
        keys = works.expression_keys(conn, works.current_plan(conn, records))
    ids = dict(rows(migrated_db, f'SELECT "{AP}", id FROM "表現形"'))
    assert keys[(edition["id"], "ja")] == {"id": ids["X (2). 日本語"]}
    assert keys[(original["id"], "ja")] == {"id": ids["X (2). 日本語"]}
    # a new run on the original's 表現形; the old one stays where it was
    assert sorted(
        rows(
            migrated_db,
            'SELECT e."典拠形アクセス・ポイント", r.edition_type::text, r."既刊" '
            'FROM edition_run r JOIN "表現形" e ON e.id = r."表現形_id"',
        )
    ) == [
        ("X (2). 日本語", "単行本", 10),
        ("X (2). 日本語", "完全版", 5),
        ("X. 日本語", "完全版", 5),
    ]
    # a third run changes nothing and still lists the stale rows
    before = rows(migrated_db, "SELECT * FROM ingest.load_target ORDER BY 1, 2")
    report = run(migrated_db, records)
    assert sorted(i.kind for i in report.items) == [
        Kind.EDITION_FROM_TITLE,
        Kind.GONE,
        Kind.GONE,
        Kind.GONE,
    ]
    assert rows(migrated_db, "SELECT * FROM ingest.load_target ORDER BY 1, 2") == before


def test_step_is_registered():
    import importlib.util

    from tests.load.conftest import REPO

    spec = importlib.util.spec_from_file_location(
        "load_cli_reg_works", REPO / "scripts" / "load" / "__main__.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.STEPS["作品"] is works.step
