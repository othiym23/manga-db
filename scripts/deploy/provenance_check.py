"""Read-only report on provenance and the receipt-details deploy.

Lists what the owner checks after the receipt-details migration, and any time
after (design D22, Risks 1, 7, 9; Migration plan step 3): stores whose English
name has kana or kanji, purchase lines with no prior fact, lines awaiting an
add's resolution, origin counts per source at each level, 体現形 and 個別資料
with no origin, the start of discovery, `manual` origins written by a role
other than postgres or migration, origin rows edited after creation, and rows
with no origin created after the migration. A report, not a gate: it exits 0
whatever it finds, and 2 when it cannot connect.

The DSN comes from LOAD_DSN in the environment, never an argument.

Usage: provenance_check.py
"""

import os
import sys

import psycopg

JAPANESE = "[ぁ-ゟ゠-ヿ㐀-䶿一-鿿々〆ｦ-ﾟ]"
SHOWN = 50  # ids listed per section; the count is always whole


def _section(title: str, rows: list[tuple], line=lambda r: " ".join(map(str, r))):
    print(f"{title}: {len(rows)}")
    for r in rows[:SHOWN]:
        print(f"  {line(r)}")
    if len(rows) > SHOWN:
        print(f"  … and {len(rows) - SHOWN} more")


def report(conn: psycopg.Connection) -> None:
    conn.execute("SET TRANSACTION READ ONLY")

    def q(query: str) -> list[tuple]:
        return conn.execute(query).fetchall()

    _section(
        "stores whose english_name has kana or kanji",
        q(
            f"SELECT id, english_name FROM 小売店 WHERE english_name ~ '{JAPANESE}'"
            " ORDER BY id"
        ),
    )
    _section(
        "purchase lines with no prior fact",
        q(
            "SELECT l.id FROM purchase_line AS l"
            " WHERE (EXISTS (SELECT 1 FROM purchase_item AS i WHERE i.purchase_line_id = l.id)"
            "   OR EXISTS (SELECT 1 FROM shop_add_purchase AS a WHERE a.purchase_line_id = l.id))"
            " AND NOT EXISTS (SELECT 1 FROM purchase_line_prior_status AS s"
            "   WHERE s.purchase_line_id = l.id)"
            " AND NOT EXISTS (SELECT 1 FROM purchase_line_prior_kind AS k"
            "   WHERE k.purchase_line_id = l.id)"
            # An Airtable-loaded purchase has a ledger row and no prior fact by
            # design; only board and receipt purchases are listed.
            " AND NOT EXISTS (SELECT 1 FROM ingest.load_target AS t"
            "   WHERE t.target_table = '購入'"
            "   AND t.target_key = jsonb_build_object('id', l.購入_id))"
            " ORDER BY l.id"
        ),
        lambda r: f"purchase_line {r[0]}",
    )
    _section(
        "purchase_line_unresolved rows",
        q(
            "SELECT purchase_line_id, add_status FROM purchase_line_unresolved"
            " ORDER BY purchase_line_id"
        ),
        lambda r: f"purchase_line {r[0]} ({r[1]})",
    )
    for level, table in (("体現形", "release_origin"), ("個別資料", "item_origin")):
        counts = q(f"SELECT source, count(*) FROM {table} GROUP BY source ORDER BY 1")
        print(
            f"{table} per source: "
            + (", ".join(f"{s} {n}" for s, n in counts) or "none")
        )
    for level, origin, key in (
        ("体現形", "release_origin", "体現形_id"),
        ("個別資料", "item_origin", "個別資料_id"),
    ):
        _section(
            f"{level} with no origin",
            q(
                f"SELECT t.id FROM {level} AS t WHERE NOT EXISTS"
                f" (SELECT 1 FROM {origin} AS o WHERE o.{key} = t.id) ORDER BY t.id"
            ),
            lambda r, level=level: f"{level} {r[0]}",
        )
    (began,) = q("SELECT discovery_began_at()")[0]
    print(f"discovery_began_at: {began if began is not None else 'none'}")
    for level, origin, key in (
        ("体現形", "release_origin", "体現形_id"),
        ("個別資料", "item_origin", "個別資料_id"),
    ):
        _section(
            f"manual {origin} rows written by a role other than postgres or migration",
            q(
                f"SELECT {key}, created_by, created_via FROM {origin}"
                " WHERE source = 'manual' AND created_by NOT IN ('postgres', 'migration')"
                f" ORDER BY {key}"
            ),
            lambda r, level=level: f"{level} {r[0]} by {r[1]} via {r[2]!r}",
        )
        _section(
            f"{origin} rows edited after creation",
            q(
                f"SELECT {key}, source FROM {origin} WHERE modified_at > created_at"
                f" ORDER BY {key}"
            ),
            lambda r, level=level: f"{level} {r[0]} ({r[1]})",
        )
    # The migration's own backfill marks "the migration": rows made after its
    # latest origin row, with none, were written with triggers off (Risks 9).
    (cutoff,) = q(
        "SELECT max(created_at) FROM (SELECT created_at, created_by FROM release_origin"
        " UNION ALL SELECT created_at, created_by FROM item_origin) AS o"
        " WHERE created_by = 'migration'"
    )[0]
    print(
        f"migration backfill ended: {cutoff if cutoff is not None else 'no backfill row'}"
    )
    for level, origin, key in (
        ("体現形", "release_origin", "体現形_id"),
        ("個別資料", "item_origin", "個別資料_id"),
    ):
        _section(
            f"{level} with no origin created after the migration",
            conn.execute(
                f"SELECT t.id FROM {level} AS t WHERE NOT EXISTS"
                f" (SELECT 1 FROM {origin} AS o WHERE o.{key} = t.id)"
                " AND (%(cutoff)s::timestamptz IS NULL OR t.created_at > %(cutoff)s)"
                " ORDER BY t.id",
                {"cutoff": cutoff},
            ).fetchall(),
            lambda r, level=level: f"{level} {r[0]}",
        )


def main(argv: list[str] | None = None) -> int:
    if argv:
        print(__doc__.splitlines()[0], file=sys.stderr)
        print(
            "takes no arguments; the DSN is LOAD_DSN in the environment",
            file=sys.stderr,
        )
        return 2
    dsn = os.environ.get("LOAD_DSN")
    if not dsn:
        print("LOAD_DSN is required", file=sys.stderr)
        return 2
    try:
        conn = psycopg.connect(dsn)
    except psycopg.OperationalError:
        print("cannot connect to the database", file=sys.stderr)
        return 2
    with conn:
        report(conn)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
