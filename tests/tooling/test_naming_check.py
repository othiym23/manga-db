"""Unit tests for the ADR-008 naming check (scripts/db/naming_check.py)."""

import importlib.util
import io
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "naming_check",
    Path(__file__).resolve().parents[2] / "scripts" / "db" / "naming_check.py",
)
naming_check = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(naming_check)

problems = naming_check.problems
words = naming_check.words


# Scenario: Mixed name fails
def test_mixed_name_fails():
    assert problems([("table", "section_シリーズ")], {"シリーズ"}) == [
        "naming: table section_シリーズ: mixes English and Japanese"
    ]


# Scenario: Unsourced Japanese word fails
def test_unsourced_japanese_word_fails():
    assert problems([("column", "体現形.所持")], {"体現形"}) == [
        "naming: column 体現形.所持: no glossary row for 所持"
    ]


# Scenario: Conventional names pass
def test_conventional_names_pass():
    assert words("巻_表現形_id") == ["巻", "表現形"]
    assert words("体現形_fk") == ["体現形"]
    identifiers = [
        ("table", "体現形"),
        ("column", "体現形.isbn"),
        ("column", "巻.表現形_id"),
    ]
    assert problems(identifiers, {"体現形", "巻", "表現形"}) == []


# Scenario: Controlled-vocabulary code inside a Japanese name passes
def test_controlled_vocabulary_code_passes():
    sourced = {"体現形", "書籍JANコード", "正規化"}
    assert problems([("column", "体現形.書籍JANコード")], sourced) == []
    assert problems([("function", "体現形_isbn_正規化")], sourced) == []


def test_enum_value_checked():
    assert problems([("enum value", "edition_type.tankoubon")], set()) == []
    assert problems([("enum value", "連載状況.完結")], {"連載状況"}) == [
        "naming: enum value 連載状況.完結: no glossary row for 完結"
    ]


def test_only_the_last_part_of_a_qualified_name_is_checked():
    # The table is checked as its own identifier; its column only by its name.
    assert problems([("column", "section_シリーズ.notes")], set()) == []


def test_english_only_passes():
    names = [
        ("enum value", "edition_type.2-in-1"),
        ("enum value", "item_status.in cart"),
        ("function column", "isbn_lookup.item_statuses"),
    ]
    assert problems(names, set()) == []


def test_each_problem_reported_once_and_sorted():
    names = [
        ("view", "体現形_summary"),
        ("table", "section_シリーズ"),
        ("table", "section_シリーズ"),
    ]
    assert problems(names, {"体現形", "シリーズ"}) == [
        "naming: table section_シリーズ: mixes English and Japanese",
        "naming: view 体現形_summary: mixes English and Japanese",
    ]


GLOSSARY = """## Terms

| 用語 | 読み | Gloss | Definition | Source | Kind | Schema | Status |
| -- | -- | -- | -- | -- | -- | -- | -- |
| 著作 | チョサク | work | A work. | NCR2018 §0.3.1 | standard | 著作 | verified |
| 名前 | ナマエ | name | Name. | none | | | unverified |
| 完結 | カンケツ | completed | Done. | unsourced — owner to confirm | | | unverified |
| 特装版 | トクソウバン | special | Special. | | | | unverified |
"""


def test_sourced_terms_skips_none_and_unsourced():
    assert naming_check.sourced_terms(GLOSSARY) == {"著作"}


def test_codes_exempt_in_any_case():
    # Postgres folds unquoted names to lower case: 体現形_isbn_正規化.
    assert words("体現形_isbn_正規化") == ["体現形", "正規化"]
    assert problems([("function", "体現形_isbn_正規化")], {"体現形", "正規化"}) == []


# Scenario: Nothing to check fails
def test_empty_input_fails(monkeypatch, capsys, tmp_path):
    glossary = tmp_path / "glossary.md"
    glossary.write_text(GLOSSARY)
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert naming_check.main(["--glossary", str(glossary)]) == 1
    assert "naming: the catalog listed no identifiers" in capsys.readouterr().out


def test_blank_input_fails(monkeypatch, capsys, tmp_path):
    glossary = tmp_path / "glossary.md"
    glossary.write_text(GLOSSARY)
    monkeypatch.setattr("sys.stdin", io.StringIO("\n  \nno-tab-here\n"))
    assert naming_check.main(["--glossary", str(glossary)]) == 1
    assert "naming: the catalog listed no identifiers" in capsys.readouterr().out


# Scenario: Mixed input-argument name fails
def test_input_argument_kind_checked():
    assert problems([("function argument", "f.x_シリーズ")], {"シリーズ"}) == [
        "naming: function argument f.x_シリーズ: mixes English and Japanese"
    ]


def test_tab_only_lines_fail_as_empty(monkeypatch, capsys, tmp_path):
    # A line with a tab but no kind or no name is not an identifier.
    glossary = tmp_path / "glossary.md"
    glossary.write_text(GLOSSARY)
    monkeypatch.setattr("sys.stdin", io.StringIO("\t\nkind\t\n\tname\n"))
    assert naming_check.main(["--glossary", str(glossary)]) == 1
    assert "naming: the catalog listed no identifiers" in capsys.readouterr().out
