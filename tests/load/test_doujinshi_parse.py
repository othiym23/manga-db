"""The 同人誌 Event parser, the Content rating map and their config (change
doujinshi, design D11-D13; spec ingestion/airtable-loaders)."""

import pytest

import config
import doujinshi
from report import Kind, Report

COMIKET = "コミックマーケット"
COMITIA = "コミティア"
KANSAI = "関西コミティア"
TREASURE = "こみっくトレジャー"
AKIBA = "秋葉原超同人祭＋"
FUTAKET = "ふたけっと"
GLF = "GirlsLoveFestival"
COMIC1 = "COMIC1☆"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("C107", (COMIKET, 107)),
        ("c 107", (COMIKET, 107)),
        ("コミケ107", (COMIKET, 107)),
        ("Comiket 107", (COMIKET, 107)),
        ("コミックマーケット107", (COMIKET, 107)),
        ("Ｃ１０７", (COMIKET, 107)),
        ("  C1  ", (COMIKET, 1)),
        ("C999", (COMIKET, 999)),
        ("コミケット１０３", (COMIKET, 103)),
        ("コミケット０９９", (COMIKET, 99)),
        ("コミケット９９", (COMIKET, 99)),
        ("コミティア１４４", (COMITIA, 144)),
        ("コミティア150", (COMITIA, 150)),
        ("COMITIA 150", (COMITIA, 150)),
        ("comitia150", (COMITIA, 150)),
        ("ティア150", (COMITIA, 150)),
        ("関西コミティア63", (KANSAI, 63)),
        ("こみっくトレジャー42", (TREASURE, 42)),
        ("秋葉原超同人祭＋３", (AKIBA, 3)),
        ("秋葉原「超」同人祭+3", (AKIBA, 3)),
        # As Melonbooks and the owner's Airtable write them (owner, 2026-12-24).
        ("ふたけっと３０", (FUTAKET, 30)),
        ("ふたけっと 33", (FUTAKET, 33)),
        ("GirlsLoveFestival43", (GLF, 43)),
        ("Girls Love Festival 43", (GLF, 43)),
        ("COMIC1☆27", (COMIC1, 27)),
        ("COMIC1☆ 27", (COMIC1, 27)),
    ],
)
def test_parse_event_accepts(text, expected):
    assert doujinshi.parse_event(text) == expected


@pytest.mark.parametrize("text", [None, "", "  ", "　"])
def test_parse_event_empty_is_none(text):
    assert doujinshi.parse_event(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "C107 2日目",
        "夏コミ",
        "BOOTH",
        "C0",
        "C1000",
        "ComiketX 1",
        "C 07x",
    ],
)
def test_parse_event_rejects(text):
    with pytest.raises(ValueError):
        doujinshi.parse_event(text)


def test_rating_maps():
    assert doujinshi.rating("All ages") == ("指定なし", False)
    assert doujinshi.rating("R-15") == ("指定なし（R-15）", False)
    assert doujinshi.rating("R-18") == ("成人向け（性）", False)
    assert doujinshi.rating(None) == ("成人向け（性）", True)
    assert doujinshi.rating("") == ("成人向け（性）", True)


def test_rating_unknown_raises():
    with pytest.raises(ValueError):
        doujinshi.rating("R-12")


def test_event_unparsed_fails_the_run():
    report = Report()
    report.add(Kind.EVENT_UNPARSED, "同人誌", "rec1", "同人誌_即売会_回次", "夏コミ")
    assert report.exit_status(False) == 1
    assert report.exit_status(True) == 0


@pytest.mark.parametrize(
    "kind",
    [
        Kind.RATING_DEFAULTED,
        Kind.RATING_DIFFERS,
        Kind.STAND_IN_CIRCLE,
        Kind.ACCESS_POINT_QUALIFIED,
        Kind.GUEST_CREDIT,
        Kind.POSITION_TAKEN,
    ],
)
def test_other_new_kinds_do_not_fail_the_run(kind):
    report = Report()
    report.add(kind, "同人誌", "rec1")
    assert report.exit_status(False) == 0


def test_kind_values():
    assert Kind.EVENT_UNPARSED == "event-unparsed"
    assert Kind.RATING_DEFAULTED == "rating-defaulted"
    assert Kind.RATING_DIFFERS == "rating-differs"
    assert Kind.STAND_IN_CIRCLE == "stand-in-circle"
    assert Kind.ACCESS_POINT_QUALIFIED == "access-point-qualified"
    assert Kind.GUEST_CREDIT == "guest-credit"
    assert Kind.POSITION_TAKEN == "position-taken"


def test_primary_field_and_table_id():
    assert config.AIRTABLE_TABLES["同人誌"] == "tbl4DSHrNW2op1SfF"
    assert config.PRIMARY_FIELD["同人誌"] == "同人誌名"


def test_step_runs_after_works():
    keys = list(config.AIRTABLE_TABLES)
    assert keys.index("同人誌") > keys.index("作品")
    assert keys.index("同人誌") > keys.index("サークル")
