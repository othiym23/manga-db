"""Reconcile past receipts with the catalogue (design D14-D16).

    uv run --locked python scripts/receipts review [--dir data/receipts] [--out data/review]
    uv run --locked python scripts/receipts record <review.xlsx> [--dir data/receipts] [--out data/review] [--apply]

`review` reads the transcriptions and the catalogue, writes nothing to the
database, and writes <out>/receipts-<UTC timestamp>.xlsx for the owner to fill
in. `record` records each receipt marked yes in that workbook, only with
--apply (else it rolls each one back), and reports every receipt to
<out>/receipts-record-<UTC timestamp>.csv.

Environment: LOAD_DSN (the database, set from op at call time; never printed).
No NDL request is sent: a bought add is looked up later by the worker.
"""

import argparse
import csv
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
# Run as a script, only this folder is on sys.path: db and ledger live in
# scripts/load.
for _dir in (HERE, REPO / "scripts" / "load"):
    if str(_dir) not in sys.path:
        sys.path.insert(0, str(_dir))

import db  # noqa: E402
import record  # noqa: E402
import transcripts  # noqa: E402
import workbook  # noqa: E402
from report import STAMP_FORMAT  # noqa: E402


def _stamp() -> str:
    return datetime.now(UTC).strftime(STAMP_FORMAT)


def review(dsn: str, directory: Path, out: Path) -> Path:
    receipts = transcripts.read(directory)
    with db.connect(dsn) as conn:
        planned = record.review(conn, receipts)
    path = out / f"receipts-{_stamp()}.xlsx"
    workbook.write_review(
        path,
        receipts,
        {rid: p.proposals for rid, p in planned.items()},
        {rid: p.loaded for rid, p in planned.items()},
        new_stores=frozenset(rid for rid, p in planned.items() if p.new_store),
    )
    return path


def record_run(
    dsn: str, filled: Path, directory: Path, out: Path, *, apply: bool
) -> tuple[list[record.Outcome], Path]:
    receipts = transcripts.read(directory)
    decisions = workbook.read_review(filled)
    with db.connect(dsn) as conn:
        outcomes = record.run(conn, receipts, decisions, apply=apply)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"receipts-record-{_stamp()}.csv"
    rows = [record.outcome_row(o) for o in outcomes]
    with path.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=list(record.outcome_row(record.Outcome("", "skipped")))
        )
        writer.writeheader()
        writer.writerows(rows)
    return outcomes, path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="receipts", description=__doc__.split("\n")[0]
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("review", "record"):
        p = sub.add_parser(name)
        if name == "record":
            p.add_argument("workbook", type=Path)
            p.add_argument(
                "--apply", action="store_true", help="write (else roll back)"
            )
        p.add_argument("--dir", type=Path, default=REPO / "data" / "receipts")
        p.add_argument("--out", type=Path, default=REPO / "data" / "review")
    args = parser.parse_args(argv)
    dsn = os.environ.get("LOAD_DSN")
    if not dsn:
        print("LOAD_DSN is not set", file=sys.stderr)
        return 2
    try:
        if args.command == "review":
            print(f"review: {review(dsn, args.dir, args.out)}")
            return 0
        outcomes, path = record_run(
            dsn, args.workbook, args.dir, args.out, apply=args.apply
        )
    except transcripts.TranscriptError as e:
        print(f"transcription: {e}", file=sys.stderr)
        return 1
    except workbook.WorkbookError as e:
        print(f"workbook {args.workbook}: {e}", file=sys.stderr)
        return 1
    for o in outcomes:
        print(f"{o.receipt}: {o.status}{' (dry run)' if o.status == 'recorded' and not o.applied else ''}"
              f"{': ' + o.reason if o.reason and o.status != 'recorded' else ''}")  # fmt: skip
        if o.left and o.status == "recorded":
            print(f"  left its purchase: {', '.join(f'copy {c}' for c in o.left)}")
    print(f"report: {path}")
    if not args.apply:
        print("dry run: nothing written (add --apply to record)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
