"""Matching a printed 出版者 to 出版社 through their names (#309; design D1 of
kept-add-actions; preflight F1).

The view publisher_name holds every 出版社's native name and each linked
variant's name; an unlinked variant is absent, so it matches nothing. A name
matches when it is contained in the printed 出版者 after _norm (NFKC, no white
space), as ndl._publisher_matches says; several names of one 出版社 count as
that one 出版社. load_names reads the database; matching_publishers is pure.
The add processor uses both; discovery's classify is to use them too.
"""

from collections.abc import Iterable

import psycopg

from ndl import _publisher_matches


def load_names(conn: psycopg.Connection) -> list[tuple[int, str]]:
    """(出版社 id, name) for every name in publisher_name, in a fixed order."""
    return [
        (pid, name)
        for pid, name in conn.execute(
            'SELECT "出版社_id", name FROM publisher_name ORDER BY "出版社_id", name'
        )
    ]


def matching_publishers(
    printed: str, names: Iterable[tuple[int, str]]
) -> frozenset[int]:
    """The 出版社 whose names the printed 出版者 contains."""
    return frozenset(pid for pid, name in names if _publisher_matches(printed, name))
