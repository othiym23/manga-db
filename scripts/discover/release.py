"""The release step: move discovered pending copies whose 体現形 has released on
to want or queued (spec ingestion/discovery, "Released pending copies move on";
design D4 and D5; #282).

The work is one SQL function, release_pending_copies(), owned by postgres and
granted only to discovery_worker (the worker's role still cannot set a copy's
status itself). It judges each copy by the owner's rule and returns one row per
copy it moved. This module calls it and reports those rows.

It sends no NDL request and holds no lock: it reads and writes only the owner's
own tables, so it runs whether or not the run got a turn at the NDL lock, and
ADR-012 is untouched. The report lines and the stdout line are written only
after the transaction commits, so a serialization retry adds none twice.
"""

import psycopg

import db
from report import Kind, Report
from runner import SOURCE


def run(conn: psycopg.Connection, report: Report) -> None:
    def work() -> list[tuple]:
        rows = conn.execute("SELECT * FROM release_pending_copies()").fetchall()
        conn.commit()
        return rows

    rows = db.retry_serializable(work, on_retry=conn.rollback)
    wanted = 0
    for copy_id, title, volume, released, status in rows:
        wanted += status == "want"
        report.add(
            Kind.PENDING_RELEASED,
            SOURCE,
            str(copy_id),
            target=f"{title} {volume}",
            detail=f"released {released.isoformat()}: pending -> {status}",
        )
    print(
        f"release: {len(rows)} moved ({wanted} want, {len(rows) - wanted} queued)",
        flush=True,
    )
