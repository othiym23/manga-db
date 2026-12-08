"""Access-point assignment shared by the 個人 and (later) 著作 and 表現形 loaders.

A base that is already taken, in the database or earlier in the batch, gets a
numeric qualifier: " (2)", " (3)", … (design.md, "Access points"). Stability
across re-runs is not computed here: the column is `sticky`, so the ledger
writes it once and never updates it.
"""


def assign(base: dict[str, str], taken: set[str]) -> dict[str, str]:
    """Airtable record id -> access point, in sorted record-id order.

    taken holds the values the database already has (never mutated); each value
    handed out is reserved, so a qualified result is not reused either.
    """
    used = set(taken)
    result: dict[str, str] = {}
    for record in sorted(base):
        candidate = base[record]
        n = 1
        while candidate in used:
            n += 1
            candidate = f"{base[record]} ({n})"
        used.add(candidate)
        result[record] = candidate
    return result
