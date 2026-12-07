import importlib.util
from pathlib import Path

import genanki

_SPEC = importlib.util.spec_from_file_location(
    "glossary_anki", Path(__file__).parents[1] / "scripts" / "glossary-anki.py"
)
glossary_anki = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(glossary_anki)

SAMPLE = """# 用語集 — Glossary

Intro text with a | pipe outside any table.

## Identifiers and codes (see `identifiers.md`)

| 用語     | 読み           | Gloss       | Definition                                   | Source          | Kind     | Schema | Status     |
| -------- | -------------- | ----------- | -------------------------------------------- | --------------- | -------- | ------ | ---------- |
| 販売対象 | ハンバイタイショウ | sales target | 1st digit of the `Cコード` ([手引き](https://x)). | 手引き2025 p.24 | standard |        | unverified |

## Collection model and catalogue terms

| 用語 | 読み     | Gloss | Definition       | Source           | Kind  | Schema | Status   |
| ---- | -------- | ----- | ---------------- | ---------------- | ----- | ------ | -------- |
| 著作 | チョサク | work  | A distinct work. | NCR2018 §0.3.1 a | usage | 著作   | verified |
"""


def test_parse_reads_rows_with_their_section():
    entries = glossary_anki.parse_glossary(SAMPLE)
    assert [e.term for e in entries] == ["販売対象", "著作"]
    assert entries[0].section == "Identifiers and codes"
    assert entries[1].section == "Collection model and catalogue terms"
    assert entries[1].schema == "著作"
    assert entries[1].status == "verified"


def test_parse_reads_kind():
    entries = glossary_anki.parse_glossary(SAMPLE)
    assert entries[0].kind == "standard"
    assert entries[1].kind == "usage"


def test_note_tagged_with_kind():
    deck = glossary_anki.build_deck(glossary_anki.parse_glossary(SAMPLE))
    assert "kind::standard" in deck.notes[0].tags
    assert "kind::usage" in deck.notes[1].tags


def test_parse_strips_markdown_from_cells():
    entry = glossary_anki.parse_glossary(SAMPLE)[0]
    assert entry.definition == "1st digit of the Cコード (手引き)."


def test_note_guid_is_stable_across_runs():
    first = glossary_anki.build_deck(glossary_anki.parse_glossary(SAMPLE))
    second = glossary_anki.build_deck(glossary_anki.parse_glossary(SAMPLE))
    assert [n.guid for n in first.notes] == [n.guid for n in second.notes]


def test_deck_has_one_note_per_term_with_status_and_section_tags():
    deck = glossary_anki.build_deck(glossary_anki.parse_glossary(SAMPLE))
    assert isinstance(deck, genanki.Deck)
    assert len(deck.notes) == 2
    assert "unverified" in deck.notes[0].tags
    assert "Identifiers_and_codes" in deck.notes[0].tags


def test_real_glossary_parses_every_table_row():
    text = (Path(__file__).parents[1] / "docs" / "domain" / "glossary.md").read_text()
    table_rows = [
        line
        for line in text.splitlines()
        if line.startswith("| ")
        and not line.startswith("| 用語")
        and not line.startswith("| --")
    ]
    assert len(glossary_anki.parse_glossary(text)) == len(table_rows)


AUTOLINK = SAMPLE.replace(
    "| 手引き2025 p.24 |",
    "| 手引き2025 p.24; <https://example.jp/a?b=1&c=2> |",
).replace("A distinct work.", "Works & expressions, 1 < 2.")


def _fields(text):
    return glossary_anki.build_deck(glossary_anki.parse_glossary(text)).notes


def test_autolink_becomes_a_clickable_link():
    # A bare <https://…> autolink reached Anki as an unknown HTML tag, which
    # hid the URL (genanki UserWarning, 2026-12-06).
    source = _fields(AUTOLINK)[0].fields[4]
    assert source == (
        '手引き2025 p.24; <a href="https://example.jp/a?b=1&amp;c=2">'
        "https://example.jp/a?b=1&amp;c=2</a>"
    )


def test_plain_text_is_html_escaped():
    assert _fields(AUTOLINK)[1].fields[3] == "Works &amp; expressions, 1 &lt; 2."


def test_real_glossary_builds_without_html_warnings():
    import warnings

    text = (Path(__file__).parents[1] / "docs" / "domain" / "glossary.md").read_text()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        deck = glossary_anki.build_deck(glossary_anki.parse_glossary(text))
        for note in deck.notes:
            note._check_invalid_html_tags_in_fields()
    assert any('<a href="https://' in f for n in deck.notes for f in n.fields)
