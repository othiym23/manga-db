"""Run sqlfluff with its postgres dialect accepting the schema's Japanese names.

Postgres accepts any non-ASCII character in an unquoted identifier. sqlfluff
4.6's postgres dialect is narrower in four places, and one failure makes it
skip the rest of the file as unparsable:

- its lexer and identifier pattern stop at ・ (U+30FB, the katakana middle dot
  in 典拠形アクセス・ポイント), which is not a letter;
- a user-defined type name must be ASCII (付与_source, 内容細目 as a parameter
  type);
- a function name must be ASCII (normalize_体現形_isbn);
- the old and new names in `RENAME CONSTRAINT … TO` are parameter names, whose
  pattern also stops at ・ (付属・付加_pkey; #32).

This widens those four patterns, then hands over to sqlfluff's own command
line, so `python scripts/sqlfluff_ja.py lint FILES` takes sqlfluff's arguments.
It reaches into sqlfluff's dialect definitions, so it is tied to the version
pinned in pyproject.toml; check it again on any upgrade.
"""

import sys

from sqlfluff.cli.commands import cli
from sqlfluff.core.parser import (
    CodeSegment,
    OneOf,
    Ref,
    RegexLexer,
    RegexParser,
    SegmentGenerator,
    WordSegment,
)
from sqlfluff.dialects.dialect_ansi import IdentifierSegment
from sqlfluff.dialects.dialect_postgres import postgres_dialect

# A letter or underscore, then letters, digits, _, $ or the katakana middle dot.
NAME = r"[\p{L}_][\p{L}\p{N}_$・]*"


def _naked_identifier(dialect):
    return RegexParser(
        NAME,
        IdentifierSegment,
        type="naked_identifier",
        anti_template=r"^("
        + r"|".join(sorted(dialect.sets("reserved_keywords")))
        + r")$",
        casefold=str.lower,
    )


def _datatype_identifier(dialect):
    excluded = ["NOT"] + sorted(dialect.sets("cannot_be_type_keywords"))
    return OneOf(
        RegexParser(
            NAME,
            CodeSegment,
            type="data_type_identifier",
            anti_template=r"^(" + r"|".join(excluded) + r")$",
        ),
        Ref("SingleIdentifierGrammar", exclude=Ref("NakedIdentifierSegment")),
    )


def widen(dialect) -> None:
    """Widen the dialect's name patterns in place, before sqlfluff expands it."""
    dialect.patch_lexer_matchers([RegexLexer("word", NAME, WordSegment)])
    dialect.replace(
        NakedIdentifierSegment=SegmentGenerator(_naked_identifier),
        DatatypeIdentifierSegment=SegmentGenerator(_datatype_identifier),
        # RENAME CONSTRAINT … TO takes parameter names (#32); same pattern as
        # sqlfluff's, with ・ allowed.
        ParameterNameSegment=RegexParser(
            r'U&"([^"]|"")*"(\s*UESCAPE\s*\'[^\']\')?'
            r"|" + NAME + r'|"([^"]|"")*"',
            CodeSegment,
            type="parameter",
        ),
        FunctionNameIdentifierSegment=OneOf(
            RegexParser(
                r"[A-Za-z_][A-Za-z0-9_$]*",
                CodeSegment,
                type="function_name_identifier",
                casefold=str.lower,
                ignore_case=False,
            ),
            RegexParser(NAME, CodeSegment, type="function_name_identifier"),
        ),
    )


if __name__ == "__main__":
    widen(postgres_dialect)
    sys.exit(cli())
