"""Creating a discovered volume: 巻, 体現形, シリーズ, pending 個別資料 and the
seen ISBN in one transaction (design D3, openspec/changes/discovery-workers)."""

import re
from dataclasses import dataclass
from typing import Literal

import psycopg

import db
from series import Run

_FULL_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _release_date(issued: str | None) -> str | None:
    """A W3CDTF full date is the release date; a partial one gives NULL.
    Whether JPRO's dcterms:issued is the on-sale date is unverified (D3)."""
    return issued if issued and _FULL_DATE.fullmatch(issued) else None


@dataclass(frozen=True)
class Origin:
    """Where a discovered volume came from: the NDL run, the lane (the JPRO
    harvest or the monthly search) and, for a search, the source searched. The
    record's own identifier is Candidate.record_id (design D7)."""

    run_id: int
    lane: Literal["harvest", "search"]
    source_id: int | None = None


def record_seen(conn: psycopg.Connection, isbn: str) -> None:
    """Note the ISBN as seen through ndl_search. The caller commits."""
    conn.execute(
        "INSERT INTO seen_identifier (source_kind, identifier) "
        "VALUES ('ndl_search', %s) ON CONFLICT DO NOTHING",
        (isbn,),
    )


def create_volume(
    conn: psycopg.Connection,
    run: Run,
    volume: str,
    isbn: str,
    issued: str | None,
    origin: Origin,
    record_id: str | None = None,
) -> int:
    """Add the volume to the run and return the new 個別資料 id.

    One transaction, committed. If the database refuses (a trigger rule, a
    duplicate ISBN) it is rolled back and the psycopg.Error re-raised, for the
    caller to send the record to review. The 体現形 and 個別資料 get a
    discovery origin with the run and lane; record_id is the source's own
    identifier for the record, NULL when it gave none."""

    def work() -> int:
        kid = conn.execute(
            'INSERT INTO "巻" ("表現形_id", edition_type, "巻次") '
            "VALUES (%s, %s, %s) RETURNING id",
            (run.expression_id, run.edition_type, volume),
        ).fetchone()[0]
        tid = conn.execute(
            'INSERT INTO "体現形" ("巻_id", "キャリア種別", isbn, "版表示", '
            '"出版社_id", "成年コミック", release_date) '
            "VALUES (%s, '冊子', %s, '通常版', %s, %s, %s) RETURNING id",
            (kid, isbn, run.publisher_id, run.adult, _release_date(issued)),
        ).fetchone()[0]
        for sid in run.series_ids:
            conn.execute(
                'INSERT INTO "体現形_シリーズ" ("体現形_id", "シリーズ_id") '
                "VALUES (%s, %s)",
                (tid, sid),
            )
        # discovery_worker has no SELECT on 個別資料 (the pending-only policy
        # is its whole grant), so RETURNING is refused: draw the id first.
        item = conn.execute("SELECT nextval('\"個別資料_id_seq\"')").fetchone()[0]
        conn.execute(
            'INSERT INTO "個別資料" (id, "体現形_id", status) '
            "VALUES (%s, %s, 'pending')",
            (item, tid),
        )
        conn.execute(
            'INSERT INTO release_origin ("体現形_id", source, originated_at) '
            "VALUES (%s, 'discovery', now())",
            (tid,),
        )
        conn.execute(
            'INSERT INTO item_origin ("個別資料_id", source, originated_at) '
            "VALUES (%s, 'discovery', now())",
            (item,),
        )
        if origin.lane == "harvest":
            conn.execute(
                'INSERT INTO release_origin_harvest ("体現形_id", ndl_run_id, '
                "record_identifier) VALUES (%s, %s, %s)",
                (tid, origin.run_id, record_id),
            )
        else:
            conn.execute(
                'INSERT INTO release_origin_search ("体現形_id", ndl_run_id, '
                "discovery_source_id, record_identifier) VALUES (%s, %s, %s, %s)",
                (tid, origin.run_id, origin.source_id, record_id),
            )
        record_seen(conn, isbn)
        conn.commit()
        return item

    try:
        return db.retry_serializable(work, on_retry=conn.rollback)
    except psycopg.Error:
        conn.rollback()
        raise
