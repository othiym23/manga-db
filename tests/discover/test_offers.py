"""Every reason and detail the add processor keeps an add with is one the
server's kept_add_offers knows (#309; design D5 of kept-add-actions; preflight
F6). The worker's _Keep calls, and its direct _keep calls with a literal
reason, in scripts/discover/adds.py are read with ast, each detail rendered
from a small sample table, and kept_add_offers is asked for its actions: only
NO_OFFER may get none. A new detail the worker raises fails here until the
server knows it. apply_add's own keep (already_tracked, no detail) is in SQL,
so 370 pins it. Needs Docker."""

import ast
from pathlib import Path

import psycopg

import adds

ADDS = Path(adds.__file__)

# The sample each placeholder of a detail is rendered with. An expression
# not listed here fails the test: give it a sample.
SAMPLES = {
    "len(ids)": ["2"],
    "len(records)": ["2"],
    "t.marker": sorted(adds._EDITION_TYPES),
    "t.subtitle": ["外伝"],
    "c.publisher": ["新星社"],
    # The direct _keep after a refused write: f"database refused ({named})".
    "detail": ["database refused (23505 体現形_isbn_key)"],
}

# The (reason, detail) pairs kept with no action but retry and withdraw.
NO_OFFER = {
    ("title_only", None),
    ("ambiguous", "volume exists without ISBN"),
    ("ambiguous", "database refused (23505 体現形_isbn_key)"),
}


def _render(node: ast.expr | None) -> list[str | None]:
    """Every detail an argument can give, from SAMPLES."""
    if node is None or (isinstance(node, ast.Constant) and node.value is None):
        return [None]
    if isinstance(node, ast.Constant):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        out = [""]
        for part in node.values:
            if isinstance(part, ast.Constant):
                pieces = [part.value]
            else:
                pieces = _samples(part.value)
            out = [o + p for o in out for p in pieces]
        return out
    return _samples(node)


def _samples(node: ast.expr) -> list[str]:
    source = ast.unparse(node)
    assert source in SAMPLES, f"no sample for {source!r} in a _Keep detail"
    return SAMPLES[source]


def _kept_details() -> set[tuple[str, str | None]]:
    """(reason, detail) for every _Keep(...) in adds.py, and every direct
    _keep(conn, add, reason, detail, ...) that does not forward a _Keep."""
    pairs = set()
    for node in ast.walk(ast.parse(ADDS.read_text(encoding="utf-8"))):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
            continue
        if node.func.id == "_Keep":
            reason = node.args[0]
            detail = node.args[1] if len(node.args) > 1 else None
        elif node.func.id == "_keep":
            reason = node.args[2]
            if ast.unparse(reason) == "keep.reason":
                continue  # forwards a _Keep, read above
            detail = node.args[3] if len(node.args) > 3 else None
        else:
            continue
        assert isinstance(reason, ast.Constant), ast.unparse(node)
        for kw in node.keywords:
            if kw.arg == "detail":
                detail = kw.value
        pairs.update((reason.value, d) for d in _render(detail))
    return pairs


def test_every_keep_detail_is_known(migrated_db):
    pairs = _kept_details()
    assert NO_OFFER <= pairs, "a NO_OFFER pair the worker no longer raises"
    with psycopg.connect(migrated_db) as conn:
        offers = {
            (reason, detail): conn.execute(
                "SELECT kept_add_offers(%s::shop_add_kept_reason, %s)",
                (reason, detail),
            ).fetchone()[0]
            for reason, detail in sorted(pairs, key=repr)
        }
    assert {p for p, o in offers.items() if not o} == NO_OFFER, offers
