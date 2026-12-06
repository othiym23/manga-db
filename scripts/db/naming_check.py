"""Check schema identifiers against the ADR-008 naming rule.

Reads `kind<TAB>name` lines on stdin (scripts/db/test.sh lists the catalog:
tables, views, their columns as `table.column`, functions, their input arguments
and result columns as `function.name`, types, domains, and enum values as
`type.value`) and the glossary given by --glossary. Exits 1, printing a
`naming:` line, when stdin lists no identifiers. Otherwise prints one `naming:`
line per problem, and exits 1 if there is any:

- a name whose words are partly English and partly Japanese (rule 5);
- a Japanese word with no sourced glossary row (rule 6).

Constraint, index, trigger and sequence names are not listed: rule 5 exempts
PostgreSQL's naming patterns for them when their parts comply. The affixes
`_id` and `_fk` and the Latin codes ISBN and JAN (in any case) are not words.
"""

import argparse
import importlib.util
import re
import sys
from pathlib import Path

_JAPANESE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]")
_LATIN = re.compile(r"[A-Za-z]")
_SPLIT = re.compile(r"[_\s-]+")
_NOT_WORDS = {"ID", "FK", "ISBN", "JAN"}


def _load_glossary_module():
    path = Path(__file__).resolve().parents[1] / "glossary-anki.py"
    spec = importlib.util.spec_from_file_location("glossary_anki", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def words(name: str) -> list[str]:
    """The words of one identifier, without the exempt affixes and codes."""
    return [w for w in _SPLIT.split(name) if w and w.upper() not in _NOT_WORDS]


def _is_japanese(word: str) -> bool:
    return bool(_JAPANESE.search(word))


def _is_english(word: str) -> bool:
    return bool(_LATIN.search(word)) and not _is_japanese(word)


def problems(identifiers: list[tuple[str, str]], sourced: set[str]) -> list[str]:
    """One line per offending identifier, sorted and without duplicates."""
    found = set()
    for kind, name in identifiers:
        own = name.split(".", 1)[1] if "." in name else name
        ws = words(own)
        japanese = [w for w in ws if _is_japanese(w)]
        if japanese and any(_is_english(w) for w in ws):
            found.add(f"naming: {kind} {name}: mixes English and Japanese")
            continue
        for w in japanese:
            if w not in sourced:
                found.add(f"naming: {kind} {name}: no glossary row for {w}")
    return sorted(found)


def sourced_terms(glossary_text: str) -> set[str]:
    """Terms whose row cites a source (not empty, `none` or `unsourced…`)."""
    entries = _load_glossary_module().parse_glossary(glossary_text)
    return {
        e.term
        for e in entries
        if e.source and e.source != "none" and not e.source.startswith("unsourced")
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--glossary", required=True, type=Path)
    args = parser.parse_args(argv)
    identifiers = []
    for line in sys.stdin.read().splitlines():
        if "\t" in line:
            kind, name = line.split("\t", 1)
            if kind.strip() and name.strip():
                identifiers.append((kind, name))
    if not identifiers:
        print("naming: the catalog listed no identifiers")
        return 1
    lines = problems(identifiers, sourced_terms(args.glossary.read_text()))
    for line in lines:
        print(line)
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
