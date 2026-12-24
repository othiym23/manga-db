"""NDL name rules: reading normalization, the name_reading check, comma form."""

import importlib
import sys

import pytest

import names
from names import Names

CASES = [
    (("山本直樹", "ヤマモトナオキ", "YAMAMOTO Naoki"),
     ("山本, 直樹", "ヤマモト, ナオキ", "Yamamoto, Naoki")),
    (("伊藤ハチ", "イトウハチ", "ITOU Hachi"), ("伊藤, ハチ", "イトウ, ハチ", "Itou, Hachi")),
    (("大友克洋", "オオトモカツヒロ", "OTOMO Katsuhiro"),
     ("大友, 克洋", "オオトモ, カツヒロ", "Otomo, Katsuhiro")),
    (("大沢やよい", "オオサワヤヨイ", "OHSAWA Yayoi"),
     ("大沢, やよい", "オオサワ, ヤヨイ", "Ohsawa, Yayoi")),
    (("あらゐけいいち", "アラヰケイイチ", "ARAWI Keiichi"),
     ("あらゐ, けいいち", "アライ, ケイイチ", "Arawi, Keiichi")),
    (("さいとー栄", "サイトサカエ", "SAITO Sakae"), ("さいとー, 栄", "サイト, サカエ", "Saito, Sakae")),
    (("オリタ・リオ", "オリタ・リオ", "ORITA Rio"), ("オリタ, リオ", "オリタ, リオ", "Orita, Rio")),
    (("水瀬はづき", "ミズセハズキ", "MIZUSE Hazuki"),
     ("水瀬, はづき", "ミズセ, ハズキ", "Mizuse, Hazuki")),
    (("森永みるく", "モリナガミルク", "MORINAGA Milk"),
     ("森永, みるく", "モリナガ, ミルク", "Morinaga, Milk")),
    (("山田, J太", "ヤマダ, Jタ", "Yamada, J-ta"), ("山田, J太", "ヤマダ, Jタ", "Yamada, J-ta")),
    (("くずしろ", "クズシロ", "Kuzushiro"), ("くずしろ", "クズシロ", "Kuzushiro")),
    (("マポロ3号", "マポロ３ゴウ", "Maporo 3gou"), ("マポロ3号", "マポロ3ゴウ", "Maporo 3gou")),
]  # fmt: skip


@pytest.mark.parametrize(("given", "expected"), CASES, ids=[c[0][0] for c in CASES])
def test_settle_real_cases(given, expected):
    outcome = names.settle(*given)
    assert outcome.skip is None
    assert outcome.names == Names(*expected)


@pytest.mark.parametrize(
    "given",
    [
        ("大友克洋", "オオトモカツヒロ", "OTOMO Katsuhiro"),
        ("大沢やよい", "オオサワヤヨイ", "OHSAWA Yayoi"),
        ("あらゐけいいち", "アラヰケイイチ", "ARAWI Keiichi"),
        # The artist's own spelling: ヅ as "du" (the ヨミ is normalized to ズ).
        ("いづみやおとは", "イヅミヤオトハ", "IDUMIYA Otoha"),
        # A macron in the surname (the owner's ŌTSUKI): still SURNAME Given.
        ("大槻弘子", "オオツキヒロコ", "ŌTSUKI Hiroko"),
    ],
)
def test_folded_surname_splits(given):
    outcome = names.settle(*given)
    assert outcome.skip is None
    assert outcome.derived is True


def test_long_vowel_mark_folds_doubled_vowel():
    # Hepburn writes ヤー as "yaa"; the owner's romaji has "Aya".
    outcome = names.settle("アヤーネロ隊長", "アヤーネロタイチョウ", "AYANERO Taichou")
    assert outcome.names == Names(
        "アヤーネロ, 隊長", "アヤーネロ, タイチョウ", "Ayanero, Taichou"
    )


SHORT_VOWEL_CASES = [
    (("佐藤太郎", "サトウタロウ", "SATO Taro"), ("佐藤, 太郎", "サトウ, タロウ", "Sato, Taro")),
    (("加藤ゆう", "カトウユウ", "KATO Yuu"), ("加藤, ゆう", "カトウ, ユウ", "Kato, Yuu")),
    (("遠藤達哉", "エンドウタツヤ", "ENDO Tatsuya"),
     ("遠藤, 達哉", "エンドウ, タツヤ", "Endo, Tatsuya")),
    (("工藤える", "クドウエル", "KUDO Eru"), ("工藤, える", "クドウ, エル", "Kudo, Eru")),
]  # fmt: skip


@pytest.mark.parametrize(
    ("given", "expected"), SHORT_VOWEL_CASES, ids=[c[0][0] for c in SHORT_VOWEL_CASES]
)
def test_short_vowel_romaji_does_not_cut_long_vowel(given, expected):
    # SATO matches サト exactly, but only サトウ is backed by the name's kana.
    outcome = names.settle(*given)
    assert outcome.skip is None
    assert outcome.names == Names(*expected)


VOWEL_START_CASES = [
    (("矢沢あい", "ヤザワアイ", "YAZAWA Ai"), ("矢沢, あい", "ヤザワ, アイ", "Yazawa, Ai")),
    (("蛭田亜紗子", "ヒルタアサコ", "HIRUTA Asako"),
     ("蛭田, 亜紗子", "ヒルタ, アサコ", "Hiruta, Asako")),
    (("ヒノサカアキ", "ヒノサカアキ", "HINOSAKA Aki"),
     ("ヒノサカ, アキ", "ヒノサカ, アキ", "Hinosaka, Aki")),
    (("優しい内臓", "ヤサシイナイゾウ", "YASASHII Naizou"),
     ("優しい, 内臓", "ヤサシイ, ナイゾウ", "Yasashii, Naizou")),
    (("サトウナンキ", "サトウナンキ", "SATOU Nanki"),
     ("サトウ, ナンキ", "サトウ, ナンキ", "Satou, Nanki")),
]  # fmt: skip


@pytest.mark.parametrize(
    ("given", "expected"), VOWEL_START_CASES, ids=[c[0][0] for c in VOWEL_START_CASES]
)
def test_given_name_starting_with_a_vowel_stays_whole(given, expected):
    # Live records (2026-12-08 prototype). A separate ア or イ is not a long
    # vowel (only ー folds aa/ii), and a long vowel the romaji writes (SATOU)
    # is not folded away.
    outcome = names.settle(*given)
    assert outcome.skip is None
    assert outcome.names == Names(*expected)


def test_short_vowel_kana_name_is_skipped():
    # Both サト|ウミカ and サトウ|ミカ are backed by the literal kana.
    outcome = names.settle("さとうみか", "サトウミカ", "SATO Mika")
    assert outcome.names is None
    assert "no single split" in outcome.skip


def test_exact_split_is_marked_derived():
    assert names.settle("山本直樹", "ヤマモトナオキ", "YAMAMOTO Naoki").derived is True


@pytest.mark.parametrize(
    "given",
    [
        ("山田, J太", "ヤマダ, Jタ", "Yamada, J-ta"),
        ("くずしろ", "クズシロ", "Kuzushiro"),
    ],
)
def test_typed_and_one_unit_are_not_derived(given):
    assert names.settle(*given).derived is False


def test_full_width_name_keeps_its_characters():
    outcome = names.settle("山田Ｊ太", "ヤマダJタ", "YAMADA J-ta")
    assert outcome.names == Names("山田, Ｊ太", "ヤマダ, Jタ", "Yamada, J-ta")


def test_undecidable_split_is_skipped():
    outcome = names.settle("イノウエ", "イノウエ", "INOUE Koharu")
    assert outcome.names is None
    assert "no single split" in outcome.skip


@pytest.mark.parametrize("slash", ["／", "/"])
def test_several_names_are_skipped(slash):
    outcome = names.settle("くずしろ", f"クズシロ{slash}カツラギハジメ", "Kuzushiro")
    assert outcome.names is None
    assert "several names" in outcome.skip


def test_comma_form_must_agree():
    outcome = names.settle("龍, 幸伸", "タツユキノブ", "Tatsu, Yukinobu")
    assert outcome.names is None
    assert "comma" in outcome.skip


def test_reading_problem_skips():
    outcome = names.settle("FLOWERCHILD", "FLOWERCHILD", "FLOWERCHILD")
    assert outcome.names is None
    assert outcome.skip == names.reading_problem("FLOWERCHILD")
    assert outcome.skip is not None


def test_full_width_comma_in_reading_is_malformed():
    outcome = names.settle("山田J太", "ヤマダ，Jタ", "Yamada J-ta")
    assert outcome.names is None
    assert "comma" in outcome.skip


def test_historical_kana_note():
    outcome = names.settle("あらゐけいいち", "アラヰケイイチ", "ARAWI Keiichi")
    assert outcome.notes == ("ヰ→イ",)


def test_no_notes_without_historical_kana():
    assert names.settle("くずしろ", "クズシロ", "Kuzushiro").notes == ()


# normalize_reading


@pytest.mark.parametrize(
    ("text", "expected", "notes"),
    [
        ("やまだ", "ヤマダ", []),
        ("ﾔﾏﾀﾞ", "ヤマダ", []),
        ("マポロ３ゴウ", "マポロ3ゴウ", []),
        ("アラヰ", "アライ", ["ヰ→イ"]),
        ("ヱヲ", "エオ", ["ヱ→エ", "ヲ→オ"]),
        ("ハヅキ", "ハズキ", ["ヅ→ズ"]),
        ("チヂミ", "チジミ", ["ヂ→ジ"]),
        ("ヷヸヹヺ", "ヴァヴィヴェヴォ", ["ヷ→ヴァ", "ヸ→ヴィ", "ヹ→ヴェ", "ヺ→ヴォ"]),
        ("はづき", "ハズキ", ["ヅ→ズ"]),
    ],
)
def test_normalize_reading(text, expected, notes):
    assert names.normalize_reading(text) == (expected, notes)


def test_normalize_reading_voiced_mark_spellings():
    # ワ + combining voiced mark (U+3099): NFKC composes it to ヷ.
    assert names.normalize_reading("ワ" + chr(0x3099)) == ("ヴァ", ["ヷ→ヴァ"])
    # ヰ + spacing voiced mark (U+309B): NFKC leaves a decomposed pair.
    reading, notes = names.normalize_reading("ヰ" + chr(0x309B))
    assert reading == "ヴィ"
    assert len(notes) == 1


# reading_problem: the four CHECKs of domain name_reading


@pytest.mark.parametrize(
    "text",
    ["ヤマダ", "ヤマダ, タロウ", "マポロ3ゴウ", "J・タ", "ヤマダ タロウ", "ヴ", "ヺ"],
)
def test_reading_problem_accepts(text):
    assert names.reading_problem(text) is None


@pytest.mark.parametrize(
    ("text", "keyword"),
    [
        ("FLOWERCHILD", "katakana"),
        ("", "katakana"),
        ("ー・", "katakana"),
        ("ヤまだ", "hiragana"),
        ("ヤマ田", "kanji"),
        ("ヤマ" + chr(0x3400), "kanji"),
        ("ヤマ" + chr(0xF900), "kanji"),
        ("ヤマダ３", "full-width"),
        ("ヤマﾀﾞ", "full-width"),
        ("ヤマダ,タロウ", "comma"),
        ("ヤマダ,", "comma"),
        ("ヤマダ,  タロウ", "comma"),
        ("ア, イ, ウ", "comma"),
        (" ヤマダ", "space"),
        ("ヤマダ ", "space"),
        ("ヤマ\tダ", "control"),
    ],
)
def test_reading_problem_rejects(text, keyword):
    problem = names.reading_problem(text)
    assert problem is not None
    assert keyword in problem


def test_import_does_no_kakasi_work(monkeypatch):
    monkeypatch.delitem(sys.modules, "names")
    module = importlib.import_module("names")
    assert module._kakasi is None
