"""The 雑誌 and 号 step (change shop-magazines, design D12).

The plan is pure and tested over a world built from the 2026-12 Airtable census
(the code problems the owner has yet to fix, the volume-number forms in use);
one database test loads and re-loads it beside the end-to-end sample. No test
calls Airtable or NDL.
"""

from datetime import date

import psycopg
import pytest

import config
import magazines
from report import FAILING, Kind, Report
from tests.load.conftest import rec
from tests.load.test_load_end_to_end import (  # noqa: F401 (cli is a fixture)
    JP_PUB,
    cli,
    report_rows,
    rows,
    sample,
    use,
)

ICHIJINSHA = rec("PI", 会社名="一迅社", Country="日本")
KODANSHA = JP_PUB  # the end-to-end sample's, so the database test shares it
HOUBUNSHA = rec("PH", 会社名="芳文社", Country="日本")
GALETTE_WORKS = rec("PG", 会社名="ガレットワークス", Country="日本")
PUBLISHERS = [ICHIJINSHA, KODANSHA, HOUBUNSHA, GALETTE_WORKS]


def magazine(suffix, name, publisher, **fields):
    values = {"雑誌名": name, "publisher": [publisher["id"]], "type": "magazine"}
    return rec(suffix, **(values | fields))


YURIHIME = magazine(
    "M1",
    "コミック百合姫",
    ICHIJINSHA,
    demographic="yuri",
    schedule="monthly",
    **{"Romanized name": "Comic Yuri Hime"},
)
KISS = magazine("M2", "Kiss", KODANSHA, demographic="josei", schedule="monthly")
CARAT = magazine(
    "M3",
    "まんがタイムきららキャラット",
    HOUBUNSHA,
    demographic="seinen",
    schedule="monthly",
)
GALETTE = magazine(
    "M4", "ガレット", GALETTE_WORKS, demographic="yuri", schedule="quarterly"
)


def issue(suffix, mag, number, code=None, status="purchased", **fields):
    values = {
        "title": f"{mag['fields']['雑誌名']} {number}",
        "periodical": [mag["id"]],
        "volume number": number,
        "status": status,
        "format": "physical",
    }
    if code is not None:
        values["ISBN / ASIN"] = {"text": code}
    return rec(suffix, **(values | fields))


Y_2604 = issue(
    "I01",
    YURIHIME,
    "2026-04",
    "4912137390465",
    **{
        "sale date": "2026-02-18",
        "publication date": "2026-04-01",
        "purchases": ["recP"],
    },
)
Y_2609 = issue(
    "I02", YURIHIME, "2026-09", "4912137390960", **{"sale date": "2026-07-18"}
)
Y_2611 = issue(
    "I03", YURIHIME, "2026-11", "4912137390960", **{"sale date": "2026-09-18"}
)
Y_2512 = issue(
    "I04", YURIHIME, "2025-12", "4919137391253", **{"sale date": "2025-10-18"}
)
Y_ZOUKAN = issue("I05", YURIHIME, "2026-05", "4912137400560")  # a 増刊: 雑誌コード + 1
Y_ISBN = issue("I06", YURIHIME, "2026-06", "978-4-909068-06-4")
Y_458 = issue("I07", YURIHIME, "2026-07", "4580595040187")
Y_DIGITAL = issue("I08", YURIHIME, "2026-08", format="digital")
Y_BOTH = issue("I09", YURIHIME, "2026-10", format="both", stories=["recS1", "recS2"])
Y_SPRING = issue("I10", YURIHIME, "spring special")
K_612 = issue("I11", KISS, "612号", "4910029930348")
K_613 = issue("I12", KISS, "613号", "4910029930447")
K_626 = issue("I13", KISS, "626号", "4910029930447")
C_2506 = issue("I14", CARAT, "2025.6", "4910186330654", **{"sale date": "2025-04-28"})
C_2512 = issue("I15", CARAT, "2025.12", "4910186331255", **{"sale date": "2024-10-28"})
G_10 = issue("I16", GALETTE, "10", "4580595040187", format="both")
NO_LINK = rec("I17")
NO_STATUS = issue("I18", KISS, "640号", status=None)
# Numbers in neither shape (owner, 2026-12-21): リスアニ！'s mook between Vol.50
# and Vol.51, with an ISBN and no 491 code, and YOUNG MAGAZINE USA's annual
# special, with neither. Without a 491 code each keeps its number as typed; with
# one, the number must still read, for the code's month and year are checked.
L_505 = issue("I19", KISS, " 50.5 ", "9784789773515", **{"sale date": "2023-03-23"})
U_0808 = issue("I20", KISS, "2025.08.08", **{"sale date": "2025-08-08"})
C_505 = issue("I21", CARAT, "50.5", "4910186330500", **{"sale date": "2023-03-23"})

ISSUES = [
    Y_2604,
    Y_2609,
    Y_2611,
    Y_2512,
    Y_ZOUKAN,
    Y_ISBN,
    Y_458,
    Y_DIGITAL,
    Y_BOTH,
    Y_SPRING,
    K_612,
    K_613,
    K_626,
    C_2506,
    C_2512,
    G_10,
    NO_LINK,
    NO_STATUS,
    L_505,
    U_0808,
    C_505,
]
MAGAZINES = [YURIHIME, KISS, CARAT, GALETTE]


def census():
    """The magazine tables of the census world, with no 'status' None field."""
    issues = [
        rec(i["id"][3:], **{k: v for k, v in i["fields"].items() if v is not None})
        for i in ISSUES
    ]
    return {"出版社": PUBLISHERS, "雑誌": MAGAZINES, "号": issues}


PUBLISHER_IDS = {p["id"]: n for n, p in enumerate(PUBLISHERS, 1)}


@pytest.fixture(scope="module")
def planned():
    report = Report()
    return magazines.plan(census(), PUBLISHER_IDS, report), report


def lines(report, kind):
    return [
        (i.source_record, i.detail, i.candidates)
        for i in report.items
        if i.kind == kind
    ]


def test_parse_volume_number():
    dated = {
        "2026-04": (2026, 4),
        "2026.4": (2026, 4),
        "2026/04": (2026, 4),
        "2026年4月": (2026, 4),
        "２０２６年４月号": (2026, 4),
        " 2025.6 ": (2025, 6),
    }
    for text, (year, month) in dated.items():
        assert magazines.parse_volume_number(text) == (
            f"{year}年{month}月号",
            year,
            month,
        ), text
    for text in ("613", "613号", "第613号", "No.613", "#613", "０６１３"):
        assert magazines.parse_volume_number(text) == ("613号", None, None), text
    for text in ("spring special", "2026-13", "C107", "2025.08.08", ""):
        assert magazines.parse_volume_number(text) is None, text
    # a two-digit year is a year only within twelve months of the issue's own
    # date (リスアニ！ 50.5), and never without one (review g5-6 M1)
    assert magazines.parse_volume_number("50.5", date(2023, 3, 23)) is None
    assert magazines.parse_volume_number("25.10") is None
    assert magazines.parse_volume_number("26.12", date(2025, 8, 18)) is None
    assert magazines.parse_volume_number("25.10", date(2025, 8, 18)) == (
        "2025年10月号",
        2025,
        10,
    )


def test_magazine_and_its_code(planned):
    p, report = planned
    by = {m.record: m for m in p.magazines}
    assert set(by) == {YURIHIME["id"], KISS["id"], CARAT["id"]}
    y = by[YURIHIME["id"]]
    assert (y.title, y.language, y.publisher, y.schedule) == (
        "コミック百合姫",
        "ja",
        1,
        "monthly",
    )
    assert y.terms == (("著作の形式", "百合"),)
    assert y.code == "13739"  # the bad check digit and the 増刊 don't count
    assert by[KISS["id"]].code == "02993"
    assert by[KISS["id"]].terms == (("対象利用者", "女性"),)
    summary = lines(report, Kind.SUMMARY)
    assert (YURIHIME["id"], "Romanized name not loaded", "") in summary
    assert (Y_2604["id"], "1 purchases links not loaded", "") in summary
    assert (Y_BOTH["id"], "2 stories links not loaded", "") in summary


def test_issues_and_their_codes(planned):
    p, report = planned
    by = {i.record: i for i in p.issues}
    april = by[Y_2604["id"]]
    assert (april.magazine, april.巻次, april.jan, april.status, april.copy_number) == (
        YURIHIME["id"],
        "2026年4月号",
        "4912137390465",
        "purchased",
        1,
    )
    assert (april.release_date, april.publication_date) == ("2026-02-18", "2026-04-01")
    assert by[Y_2609["id"]].jan == "4912137390960"
    assert by[Y_ZOUKAN["id"]].jan == "4912137400560"
    assert by[K_612["id"]].jan == "4910029930348"  # no 月号 to check against
    for withheld in (Y_2611, Y_2512, K_613, K_626):
        assert by[withheld["id"]].jan is None
    assert (by[K_613["id"]].巻次, by[C_2506["id"]].巻次) == ("613号", "2025年6月号")
    assert (by[Y_ISBN["id"]].isbn, by[Y_ISBN["id"]].jan) == ("9784909068064", None)
    assert by[Y_458["id"]].jan is None and by[Y_458["id"]].isbn is None
    assert lines(report, Kind.CODE_WITHHELD) == [
        (Y_2611["id"], "4912137390960: another issue's code", "4912137391165"),
        (Y_2512["id"], "4919137391253: bad check digit", "4910137391253"),
        (K_613["id"], "4910029930447: another issue's code", ""),
        (K_626["id"], "4910029930447: another issue's code", ""),
    ]
    assert lines(report, Kind.JAN_NOT_STORED) == [(Y_458["id"], "4580595040187", "")]
    assert [r for r, *_ in lines(report, Kind.ISSUE_DATE_SUSPECT)] == [C_2512["id"]]
    # no 491 code: the number as typed, trimmed (owner, 2026-12-21)
    assert [(by[r["id"]].巻次, by[r["id"]].jan) for r in (Y_SPRING, L_505, U_0808)] == [
        ("spring special", None),
        ("50.5", None),
        ("2025.08.08", None),
    ]
    assert by[L_505["id"]].isbn == "9784789773515"
    assert lines(report, Kind.ISSUE_NUMBER_AS_TYPED) == [
        (Y_SPRING["id"], f"{magazines.AS_TYPED}; it is 'spring special'", ""),
        (L_505["id"], f"{magazines.AS_TYPED}; it is '50.5'", ""),
        (U_0808["id"], f"{magazines.AS_TYPED}; it is '2025.08.08'", ""),
    ]


def test_what_is_not_loaded(planned):
    p, report = planned
    loaded = {i.record for i in p.issues}
    for record in (Y_DIGITAL, G_10, NO_LINK, NO_STATUS, C_505):
        assert record["id"] not in loaded
    assert Y_BOTH["id"] in loaded  # its 冊子 half
    assert [r for r, *_ in lines(report, Kind.AWAITING_DOUJINSHI)] == [
        GALETTE["id"],
        G_10["id"],
    ]
    assert [r for r, *_ in lines(report, Kind.DIGITAL_NOT_LOADED)] == [
        Y_DIGITAL["id"],
        Y_BOTH["id"],
    ]
    skipped = lines(report, Kind.SKIPPED)
    assert [r for r, *_ in skipped] == [NO_LINK["id"], NO_STATUS["id"], C_505["id"]]
    # with a 491 code the number must read (its month and year are checked)
    assert skipped[2][1] == f"{magazines.UNREAD}; it is '50.5'"
    assert Kind.ISSUE_NUMBER_AS_TYPED not in FAILING
    assert report.exit_status(allow_skips=False) == 1
    only_codes = Report()
    only_codes.items = [i for i in report.items if i.kind != Kind.SKIPPED]
    assert only_codes.exit_status(allow_skips=False) == 1  # code-withheld fails
    assert only_codes.exit_status(allow_skips=True) == 0


def test_codes_that_disagree_record_no_magazine_code():
    world = census()
    world["号"] = [
        issue("I01", YURIHIME, "2026-04", "4912137390465"),
        issue("I02", YURIHIME, "2026-05", "4912137410569"),
    ]
    report = Report()
    p = magazines.plan(world, PUBLISHER_IDS, report)
    assert {m.record: m.code for m in p.magazines}[YURIHIME["id"]] is None
    assert lines(report, Kind.MAGAZINE_CODE_DISAGREES) == [
        (YURIHIME["id"], "13739, 13741", "")
    ]


def test_wiring():
    assert config.AIRTABLE_TABLES["雑誌"] == "tblLmf6jJQaXMOw8i"
    assert config.AIRTABLE_TABLES["号"] == "tbln0j9HE34uKopkl"
    assert (config.PRIMARY_FIELD["雑誌"], config.PRIMARY_FIELD["号"]) == (
        "雑誌名",
        "title",
    )
    keys = list(config.AIRTABLE_TABLES)
    assert (
        keys.index("書籍") < keys.index("雑誌") < keys.index("号") < keys.index("購入")
    )


# --- database ----------------------------------------------------------------

TERMS = """
WITH v AS (
    INSERT INTO vocabulary (name, maintainer, authority_level, role)
    VALUES ('対象利用者', 'owner', 'personal', '対象利用者'),
           ('著作の形式', 'owner', 'personal', '著作の形式')
    RETURNING id, role
)
INSERT INTO "統制語" (vocabulary_id, role, label)
SELECT v.id, v.role, t.label FROM v
INNER JOIN (VALUES ('対象利用者', '女性'), ('対象利用者', '青年'), ('著作の形式', '百合'))
    AS t (role, label) ON t.role::text = v.role::text
"""

LOADED = """
SELECT w.title, d.schedule, c."雑誌コード", k."巻次", t."書籍JANコード", t.isbn,
       t.release_date::text, i.status::text, o.source::text, a.source_table
FROM "著作" AS w
INNER JOIN magazine_details AS d ON d."著作_id" = w.id
LEFT JOIN "著作_雑誌コード" AS c ON c."著作_id" = w.id
INNER JOIN "表現形" AS e ON e."著作_id" = w.id
INNER JOIN "巻" AS k ON k."表現形_id" = e.id AND k.edition_type = '雑誌'
INNER JOIN "体現形" AS t ON t."巻_id" = k.id
INNER JOIN "個別資料" AS i ON i."体現形_id" = t.id
INNER JOIN release_origin AS o ON o."体現形_id" = t.id
INNER JOIN release_origin_airtable AS a ON a."体現形_id" = t.id
ORDER BY w.title, k."巻次"
"""

TABLES = """
SELECT (SELECT count(*) FROM "著作"), (SELECT count(*) FROM "表現形"),
       (SELECT count(*) FROM magazine_details), (SELECT count(*) FROM "付与"),
       (SELECT count(*) FROM edition_run), (SELECT count(*) FROM "巻"),
       (SELECT count(*) FROM "体現形"), (SELECT count(*) FROM "個別資料"),
       (SELECT count(*) FROM item_origin_airtable WHERE source_table = '号')
"""


@pytest.mark.docker
def test_load_and_reload(cli, monkeypatch, tmp_path, migrated_db):  # noqa: F811
    with psycopg.connect(migrated_db) as conn:
        conn.execute(TERMS)
    world = sample()
    world["出版社"] = world["出版社"] + [p for p in PUBLISHERS if p is not JP_PUB]
    world |= {k: v for k, v in census().items() if k != "出版社"}
    # Kiss 613号 is loaded alone first; 626号, which copies its code, comes in
    # the third load (review g5-6 I1).
    later = [i for i in world["号"] if i["id"] == K_626["id"]]
    use(monkeypatch, world | {"号": [i for i in world["号"] if i not in later]})
    assert cli.main(["load", "--no-images"]) == 1  # the withheld codes and skips
    loaded = rows(migrated_db, LOADED)
    assert (
        "コミック百合姫",
        "monthly",
        "13739",
        "2026年4月号",
        "4912137390465",
        None,
        "2026-02-18",
        "purchased",
        "airtable_load",
        "号",
    ) in loaded
    assert (
        "コミック百合姫",
        "monthly",
        "13739",
        "2025年12月号",
        None,
        None,
        "2025-10-18",
        "purchased",
        "airtable_load",
        "号",
    ) in loaded
    assert (
        "Kiss",
        "monthly",
        "02993",
        "613号",
        "4910029930447",
        None,
        None,
        "purchased",
        "airtable_load",
        "号",
    ) in loaded
    assert (
        "Kiss",
        "monthly",
        "02993",
        "50.5",
        None,
        "9784789773515",
        "2023-03-23",
        "purchased",
        "airtable_load",
        "号",
    ) in loaded  # no 491 code: its number as typed
    assert (
        len(loaded) == 15
    )  # 20 号 less digital, ガレット, no link, no status, 50.5 with a code
    assert rows(
        migrated_db, "SELECT count(*) FROM \"著作\" WHERE title = 'ガレット'"
    ) == [(0,)]
    assert set(
        rows(
            migrated_db,
            'SELECT w.title, t.label FROM "付与" AS a JOIN "著作" AS w '
            'ON w.id = a."著作_id" JOIN "統制語" AS t ON t.id = a."統制語_id"',
        )
    ) == {
        ("Kiss", "女性"),
        ("まんがタイムきららキャラット", "青年"),
        ("コミック百合姫", "百合"),
    }
    first = report_rows(tmp_path)
    assert not [r for r in first if r["kind"] == "unresolved"]
    assert not [
        r
        for r in first
        if r["source_table"] in ("雑誌", "号") and r["kind"] == "isbn-conflict"
    ]
    before = (
        rows(migrated_db, TABLES),
        rows(migrated_db, "SELECT * FROM ingest.load_target ORDER BY 1, 2"),
    )

    assert (
        cli.main(["load", "--no-images", "--only", "雑誌", "号", "--allow-skips"]) == 0
    )
    second = report_rows(tmp_path)
    assert not [
        r for r in second if r["kind"] in ("kept-edited", "moved", "twin-disagrees")
    ]
    assert (
        rows(migrated_db, TABLES),
        rows(migrated_db, "SELECT * FROM ingest.load_target ORDER BY 1, 2"),
    ) == before

    # 626号 copies 613号's code: both now fail "shared, no pattern", so the
    # code stored on 613号 by the first load is cleared, not kept.
    use(monkeypatch, world)
    assert (
        cli.main(["load", "--no-images", "--only", "雑誌", "号", "--allow-skips"]) == 0
    )
    assert rows(
        migrated_db,
        'SELECT k."巻次", t."書籍JANコード" FROM "体現形" AS t '
        'JOIN "巻" AS k ON k.id = t."巻_id" '
        "WHERE k.\"巻次\" IN ('613号', '626号') ORDER BY 1",
    ) == [("613号", None), ("626号", None)]

    # コミック百合姫 is skipped in this run (no 雑誌名): its 雑誌コード and
    # 付与 rows stay, never withdrawn as removed in Airtable (final review I2).
    blanked = rec(YURIHIME["id"][3:], **(YURIHIME["fields"] | {"雑誌名": ""}))
    use(
        monkeypatch,
        world | {"雑誌": [blanked if m is YURIHIME else m for m in world["雑誌"]]},
    )
    cli.main(["load", "--no-images", "--only", "雑誌", "号", "--allow-skips"])
    assert not [r for r in report_rows(tmp_path) if r["kind"] == "link-removed"]
    for table in ("著作_雑誌コード", "付与"):
        assert rows(
            migrated_db,
            f'SELECT count(*) FROM "{table}" AS l JOIN "著作" AS w '
            "ON w.id = l.\"著作_id\" WHERE w.title = 'コミック百合姫'",
        ) == [(1,)], table
