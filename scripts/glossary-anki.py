"""
Build an Anki deck from docs/domain/glossary.md.

Each glossary row becomes one note with two cards: term → meaning (reading,
gloss, definition) and meaning → term. Note GUIDs come from the term and its
reading, so re-importing a regenerated deck updates existing notes and keeps
review history instead of creating duplicates.

Usage:
    uv run python scripts/glossary-anki.py [output.apkg]

Default output: data/anki/漫画女神-glossary.apkg (data/ is gitignored).
"""

import html
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import genanki

ROOT = Path(__file__).resolve().parents[1]
GLOSSARY = ROOT / "docs" / "domain" / "glossary.md"
DEFAULT_OUTPUT = ROOT / "data" / "anki" / "漫画女神-glossary.apkg"

# Fixed IDs: changing them makes Anki treat the deck and note type as new.
DECK_ID = 1_733_400_001
MODEL_ID = 1_733_400_002

COLUMNS = ("用語", "読み", "Gloss", "Definition", "Source", "Kind", "Schema", "Status")

CSS = """
.card { font-family: "Hiragino Sans", "Noto Sans JP", sans-serif;
        font-size: 20px; text-align: center; }
.term { font-size: 40px; }
.reading { font-size: 22px; color: #666; }
.gloss { font-size: 24px; font-weight: bold; }
.definition { font-size: 18px; text-align: left; margin: 1em auto; max-width: 36em; }
.meta { font-size: 13px; color: #888; }
"""

MODEL = genanki.Model(
    MODEL_ID,
    "漫画女神 glossary term",
    fields=[
        {"name": f}
        for f in (
            "Term",
            "Reading",
            "Gloss",
            "Definition",
            "Source",
            "Schema",
            "Section",
            "Status",
        )
    ],
    templates=[
        {
            "name": "Term → meaning",
            "qfmt": '<div class="term">{{Term}}</div>',
            "afmt": (
                '{{FrontSide}}<hr id="answer">'
                '<div class="reading">{{Reading}}</div>'
                '<div class="gloss">{{Gloss}}</div>'
                '<div class="definition">{{Definition}}</div>'
                '<div class="meta">{{Source}}{{#Schema}} · schema: {{Schema}}{{/Schema}}'
                " · {{Section}} · {{Status}}</div>"
            ),
        },
        {
            "name": "Meaning → term",
            "qfmt": (
                '<div class="gloss">{{Gloss}}</div>'
                '<div class="definition">{{Definition}}</div>'
            ),
            "afmt": (
                '{{FrontSide}}<hr id="answer">'
                '<div class="term">{{Term}}</div>'
                '<div class="reading">{{Reading}}</div>'
                '<div class="meta">{{Source}}</div>'
            ),
        },
    ],
    css=CSS,
)


@dataclass(frozen=True)
class Entry:
    term: str
    reading: str
    gloss: str
    definition: str
    source: str
    kind: str
    schema: str
    status: str
    section: str


_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def _clean(cell: str) -> str:
    """Strip Markdown links, code spans and emphasis from a table cell."""
    text = _LINK.sub(r"\1", cell.strip())
    return text.replace("`", "").replace("**", "").strip()


_AUTOLINK = re.compile(r"&lt;(https?://\S+?)&gt;")


def _html(text: str) -> str:
    """Anki fields are HTML: escape the text, then turn Markdown autolinks
    (<https://…>) into links. Unescaped, an autolink reads as an unknown tag
    and Anki hides it."""
    return _AUTOLINK.sub(r'<a href="\1">\1</a>', html.escape(text))


def _section_name(heading: str) -> str:
    """'Identifiers and codes (see `identifiers.md`)' → 'Identifiers and codes'."""
    return re.sub(r"\s*\(see [^)]*\)\s*$", "", heading).strip()


def parse_glossary(text: str) -> list[Entry]:
    """Return one Entry per data row of every glossary table, in file order."""
    entries: list[Entry] = []
    section = ""
    in_table = False
    for line in text.splitlines():
        if line.startswith("## "):
            section = _section_name(line[3:])
            in_table = False
            continue
        if not line.startswith("|"):
            in_table = False
            continue
        cells = [c for c in line.strip().strip("|").split("|")]
        cells = [c.strip() for c in cells]
        if cells and cells[0] == COLUMNS[0]:
            in_table = True
            continue
        if not in_table or set("".join(cells)) <= set("-: "):
            continue
        cells = [_clean(c) for c in cells] + [""] * (len(COLUMNS) - len(cells))
        term, reading, gloss, definition, source, kind, schema, status = cells[
            : len(COLUMNS)
        ]
        entries.append(
            Entry(
                term, reading, gloss, definition, source, kind, schema, status, section
            )
        )
    return entries


def _tag(text: str) -> str:
    return re.sub(r"\s+", "_", text.strip())


def build_deck(entries: list[Entry]) -> genanki.Deck:
    deck = genanki.Deck(DECK_ID, "漫画女神::用語集 (glossary)")
    for e in entries:
        deck.add_note(
            genanki.Note(
                model=MODEL,
                fields=[
                    _html(f)
                    for f in (
                        e.term,
                        e.reading,
                        e.gloss,
                        e.definition,
                        e.source,
                        e.schema,
                        e.section,
                        e.status,
                    )
                ],
                guid=genanki.guid_for(e.term, e.reading),
                tags=[
                    t
                    for t in (
                        _tag(e.section),
                        _tag(e.status),
                        f"kind::{e.kind}" if e.kind else "",
                    )
                    if t
                ],
            )
        )
    return deck


def main(argv: list[str]) -> int:
    output = Path(argv[1]) if len(argv) > 1 else DEFAULT_OUTPUT
    entries = parse_glossary(GLOSSARY.read_text(encoding="utf-8"))
    output.parent.mkdir(parents=True, exist_ok=True)
    genanki.Package(build_deck(entries)).write_to_file(str(output))
    print(f"wrote {len(entries)} notes to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
