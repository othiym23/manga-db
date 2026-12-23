"""Step 購入: Airtable 購入 -> 購入, with a line per linked copy (change
receipt-details, design D21; fixes #14).

A purchase is at the 小売店 its store link names, at 12:00 on its date in that
store's time zone, one minute later for each earlier purchase at the same store
and day that has no order id. Its currency, total and settled amount follow the
rules in `_money`. Lines are written once, when the purchase is first inserted:
one per linked copy, with no price, no prior fact and the copy's work fact as of
the load. A later run reports a link added or removed in Airtable and changes no
line. A purchase a reconciled receipt replaced is the receipt's: a later run
writes nothing for its records, and reports only their links to copies on no
purchase line. `fees` is not loaded, and links to magazine issues and digital
volumes are only counted.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import psycopg

import ledger
import report as report_mod
from ledger import Desired
from report import Kind, Report

SOURCE = "購入"
TARGET = "購入"
STORES = "stores"
COPY_SOURCES = ("紙単行本", "書籍")
VOLUME_LINKS = ("volumes", "LN volumes")
NOT_LOADED_LINKS = ("issues", "電子の巻")

_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})[\s　]*(.*)", re.DOTALL)


class LedgerMissing(RuntimeError):
    """The stores or the volumes were never loaded, so nothing can be linked."""


@dataclass(frozen=True)
class StoreRow:
    id: int
    country: str
    time_zone: str
    english_name: str
    japanese_name: str | None


@dataclass
class _Purchase:
    record: str
    created: str
    store: StoreRow
    day: date
    order_id: str | None
    copies: list[int]
    values: dict[str, Any]
    purchased_at: datetime | None = None


def _fold(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _amount(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _money(
    fields: dict[str, Any], store: StoreRow
) -> tuple[dict[str, Any], Decimal | None]:
    """The currency columns of a purchase, and the yen shipping that has no
    place on a dollar receipt (None when it has one or there is none).

    Only a dollar total: dollars. Only a yen total or shipping: yen. Both
    totals: the store's country picks the receipt's currency, and the other
    total is the settled amount, in its own currency (what the card was
    charged). Neither: the store's country."""
    yen, usd = _amount(fields.get("total ¥")), _amount(fields.get("total $"))
    shipping = _amount(fields.get("shipping"))
    home = "usd" if store.country == "us" else "jpy"
    if usd is not None and yen is None:
        currency = "usd"
    elif yen is not None and usd is None:
        currency = "jpy"
    elif yen is None and shipping is not None:
        currency = "jpy"
    else:
        currency = home
    total = usd if currency == "usd" else yen
    settled = None, None
    if yen is not None and usd is not None:
        settled = (yen, "jpy") if currency == "usd" else (usd, "usd")
    stray = shipping if currency == "usd" else None
    return {
        "currency": currency,
        "total": total,
        "shipping": None if currency == "usd" else shipping,
        "settled_amount": settled[0],
        "settled_currency": settled[1],
    }, stray


def _check_name(
    record: dict[str, Any], store: StoreRow, day: date, report: Report
) -> None:
    """The owner-typed `name` ("YYYY-MM-DD store") against the date and store;
    a disagreement is reported, and nothing is changed because of it."""
    name = record["fields"].get("name") or ""
    m = _NAME.fullmatch(name)
    named_day, named_store = (m[1], m[2]) if m else (None, name)
    names = {_fold(store.english_name)}
    if store.japanese_name:
        names.add(_fold(store.japanese_name))
    if named_day == day.isoformat() and _fold(named_store) in names:
        return
    report.add(
        Kind.NAME_MISMATCH,
        SOURCE,
        record["id"],
        TARGET,
        f"name {name!r}, but the purchase is dated {day.isoformat()}"
        f" at {store.english_name!r}",
    )


def _parse(
    record: dict[str, Any],
    stores: dict[str, StoreRow],
    copies: dict[str, int],
    shipping_methods: frozenset[str] | None,
    report: Report,
) -> _Purchase | None:
    """One record as a purchase, or None (reported) when it cannot load."""
    fields, rid = record["fields"], record["id"]

    def skip(detail: str) -> None:
        report.add(Kind.SKIPPED, SOURCE, rid, TARGET, detail)

    links = fields.get("販売店") or []
    if not links:
        return skip("no store link")
    if len(links) > 1:
        return skip(f"links {len(links)} stores: {', '.join(sorted(links))}")
    store = stores.get(links[0])
    if store is None:
        return skip(
            f"store record {links[0]} was not loaded by the stores step"
            " (no name, an unmapped country, or a country with no default time"
            " zone; see its line in this report)"
        )
    if not fields.get("date"):
        return skip("no date")
    day = date.fromisoformat(fields["date"])
    _check_name(record, store, day, report)

    linked: set[int] = set()
    for field in VOLUME_LINKS:
        for volume in fields.get(field) or []:
            if volume in copies:
                linked.add(copies[volume])
            else:
                skip(f"{field} record {volume} has no copy: not loaded")
    for field in NOT_LOADED_LINKS:
        if n := len(fields.get(field) or []):
            report.add(
                Kind.SUMMARY, SOURCE, rid, TARGET, f"{n} {field} links not loaded"
            )
    if (fees := fields.get("fees")) is not None:
        report.add(
            Kind.SUMMARY, SOURCE, rid, TARGET, f"fees {fees} is not loaded (owner)"
        )

    # A blank order id is none: two blank ones must not merge as one order.
    order_id = (fields.get("store order ID") or "").strip() or None
    money, stray = _money(fields, store)
    notes = fields.get("notes")
    if stray is not None:
        line = f"shipping ¥{stray} (Airtable, in yen on a dollar receipt)"
        notes = f"{notes}\n{line}" if notes else line
        report.add(Kind.SUMMARY, SOURCE, rid, TARGET, f"{line}: added to the notes")
    method = fields.get("shipping method")
    if method and shipping_methods is not None and method not in shipping_methods:
        report.add(
            Kind.UNRESOLVED,
            SOURCE,
            rid,
            TARGET,
            f"shipping method {method!r} has no row in shipping_methods: left empty",
        )
        method = None
    return _Purchase(
        rid,
        fields.get("Created") or "",
        store,
        day,
        order_id,
        sorted(linked),
        {
            "小売店_id": store.id,
            "store_transaction_id": order_id,
            "order_url": fields.get("order page"),
            "status": fields.get("status"),
            "shipping_method": method,
            "notes": notes,
        }
        | money,
    )


def _noon(p: _Purchase) -> datetime:
    local = datetime.combine(p.day, time(12), ZoneInfo(p.store.time_zone))
    return local.astimezone(UTC)


def plan(
    records: list[dict[str, Any]],
    stores: dict[str, StoreRow],
    copies: dict[str, int],
    taken: set[tuple[int, datetime]],
    report: Report,
    *,
    shipping_methods: frozenset[str] | None = None,
    replaced: frozenset[str] = frozenset(),
    loaded: frozenset[str] = frozenset(),
) -> tuple[list[Desired], dict[str, list[int]]]:
    """The 購入 rows (in record id order), and each purchase's copy ids in
    個別資料 id order.

    stores: store record id -> StoreRow, for the stores that loaded; copies:
    volume record id -> 個別資料 id; taken: (小売店_id, time) of purchases the
    table already holds, which an offset skips; shipping_methods: the names in
    shipping_methods, or None to accept any; replaced: records a receipt
    replaced (D21), which keep their minutes but claim no copy, so a copy
    later linked to its real purchase goes there; loaded: records whose 購入
    the ledger already holds, whose minute is sticky, so an offset is reported
    as MOVED only for a 購入 not yet written (#304)."""
    parsed = [
        p
        for r in sorted(records, key=lambda r: r["id"])
        if (p := _parse(r, stores, copies, shipping_methods, report))
    ]

    # Two records with one order id at one store on one day are one purchase:
    # the one created first keeps its values, and takes the other's copies.
    purchases: list[_Purchase] = []
    first: dict[tuple[int, date, str], _Purchase] = {}
    for p in sorted(parsed, key=lambda p: (p.created, p.record)):
        if p.order_id is None:
            purchases.append(p)
        elif (key := (p.store.id, p.day, p.order_id)) in first:
            owner = first[key]
            owner.copies = sorted({*owner.copies, *p.copies})
            report.add(
                Kind.FOLDED,
                SOURCE,
                p.record,
                TARGET,
                f"same order id {p.order_id!r} at {p.store.english_name!r} on"
                f" {p.day} as {owner.record}; the purchase keeps"
                f" {owner.record}'s values and both records' copies",
                candidates=owner.record,
            )
        else:
            first[key] = p
            purchases.append(p)

    # Noon, and for each purchase with no order id one more minute than the
    # one before it (a minute a stored purchase holds is skipped).
    used: dict[tuple[int, date], int] = {}
    for p in purchases:  # created order
        p.purchased_at = noon = _noon(p)
        if p.order_id is not None:
            continue
        minutes = used.get((p.store.id, p.day), 0)
        while (p.store.id, noon + timedelta(minutes=minutes)) in taken:
            minutes += 1
        used[(p.store.id, p.day)] = minutes + 1
        if minutes:
            p.purchased_at = noon + timedelta(minutes=minutes)
        if minutes and p.record not in loaded:
            report.add(
                Kind.MOVED,
                SOURCE,
                p.record,
                TARGET,
                f"no order id and noon is taken: {minutes} minute(s) after 12:00"
                f" on {p.day} at {p.store.english_name!r}",
            )

    # A copy is on one purchase line, ever: the earlier purchase keeps it.
    keeper: dict[int, str] = {}
    for p in sorted(purchases, key=lambda p: (p.day, p.record)):
        if p.record in replaced:
            continue
        kept = []
        for copy in p.copies:
            if (owner := keeper.setdefault(copy, p.record)) == p.record:
                kept.append(copy)
            else:
                report.add(
                    Kind.SKIPPED,
                    SOURCE,
                    p.record,
                    TARGET,
                    f"copy {copy} is already on the earlier purchase {owner}:"
                    " loaded without its line",
                )
        p.copies = kept

    desired = [
        Desired(
            SOURCE,
            p.record,
            TARGET,
            "",
            natural := {
                "小売店_id": p.store.id,
                "purchased_at": p.purchased_at,
                "store_transaction_id": p.order_id,
            },
            natural | p.values,
            sticky=frozenset({"purchased_at"}),
        )
        for p in sorted(purchases, key=lambda p: p.record)
    ]
    return desired, {p.record: p.copies for p in purchases}


def _stores(conn: psycopg.Connection) -> dict[str, StoreRow]:
    ids = {
        record: key["id"]
        for record, key in ledger.target_keys(conn, STORES, "小売店").items()
    }
    rows = {
        r[0]: StoreRow(*r)
        for r in conn.execute(
            "SELECT id, country::text, time_zone, english_name, japanese_name"
            " FROM 小売店 WHERE id = ANY(%s)",
            (list(ids.values()),),
        )
    }
    return {record: rows[i] for record, i in ids.items() if i in rows}


def _copies(conn: psycopg.Connection) -> dict[str, int]:
    return {
        record: key["id"]
        for table in COPY_SOURCES
        for record, key in ledger.target_keys(conn, table, "個別資料").items()
    }


def _write_lines(
    conn: psycopg.Connection,
    purchase: int,
    currency: str,
    record: str,
    wanted: list[int],
    report: Report,
) -> None:
    """A line for each copy not already on one: no price, no prior fact, and
    the work fact of the copy's 著作 as of now."""
    held = {
        copy: (number, line)
        for copy, number, line in conn.execute(
            'SELECT i."個別資料_id", l."購入_id", l.line_number FROM purchase_item AS i'
            " INNER JOIN purchase_line AS l ON l.id = i.purchase_line_id"
            ' WHERE i."個別資料_id" = ANY(%s)',
            (wanted,),
        )
    }
    mine = {c for c, (p, _) in held.items() if p == purchase}
    held = {c: v for c, v in held.items() if v[0] != purchase}
    works = dict(
        conn.execute(
            "SELECT c.id, CASE WHEN is_followed(w) THEN 'followed_series'"
            " ELSE 'collected_work' END::line_work FROM 個別資料 AS c"
            ' INNER JOIN 体現形 AS t ON c."体現形_id" = t.id'
            ' INNER JOIN 巻 AS k ON t."巻_id" = k.id'
            ' INNER JOIN 表現形 AS e ON k."表現形_id" = e.id'
            ' INNER JOIN 著作 AS w ON e."著作_id" = w.id WHERE c.id = ANY(%s)',
            (wanted,),
        )
    )
    for copy in wanted:
        if copy in mine:
            continue
        if copy in held:
            report.add(
                Kind.SKIPPED,
                SOURCE,
                record,
                TARGET,
                f"copy {copy} is already on line {held[copy][1]} of 購入"
                f" {held[copy][0]}: loaded without its line",
            )
            continue
        (line,) = conn.execute(
            "INSERT INTO purchase_line (購入_id, currency, line_number)"
            " SELECT %s::integer, %s::currency, coalesce(max(line_number), 0) + 1 FROM purchase_line"
            " WHERE 購入_id = %s RETURNING id",
            (purchase, currency, purchase),
        ).fetchone()
        conn.execute(
            'INSERT INTO purchase_item ("個別資料_id", purchase_line_id) VALUES (%s, %s)',
            (copy, line),
        )
        if copy in works:
            conn.execute(
                "INSERT INTO purchase_line_work (purchase_line_id, work)"
                " VALUES (%s, %s)",
                (line, works[copy]),
            )


def _report_link_changes(
    conn: psycopg.Connection,
    purchase: int,
    record: str,
    wanted: list[int],
    report: Report,
) -> None:
    """A purchase loaded before keeps its lines; a link Airtable added or
    removed since is reported."""
    on = conn.execute(
        'SELECT i."個別資料_id", l.購入_id = %s FROM purchase_item AS i'
        " INNER JOIN purchase_line AS l ON l.id = i.purchase_line_id"
        ' WHERE l.購入_id = %s OR i."個別資料_id" = ANY(%s)',
        (purchase, purchase, wanted),
    ).fetchall()
    have = {c for c, here in on if here}
    elsewhere = {c for c, here in on if not here}
    for what, copies in (
        ("added in Airtable", sorted(set(wanted) - have - elsewhere)),
        ("removed in Airtable", sorted(have - set(wanted))),
    ):
        for copy in copies:
            report.add(
                Kind.SUMMARY,
                SOURCE,
                record,
                TARGET,
                f"link to copy {copy} {what} since the purchase was loaded:"
                " its lines are not changed",
            )


def _report_unheld_links(
    conn: psycopg.Connection, record: str, wanted: list[int], report: Report
) -> None:
    """A record a receipt replaced: its links to copies that are on no
    purchase line (the receipt holds the others, or another purchase does).
    Copies the owner chose to leave off a replaced purchase are reported on
    every run until they are unlinked in Airtable: unlike a minute offset,
    which is reported only when its 購入 is first written, the link is
    something the owner should still act on."""
    held = {
        c
        for (c,) in conn.execute(
            'SELECT "個別資料_id" FROM purchase_item WHERE "個別資料_id" = ANY(%s)',
            (wanted,),
        )
    }
    for copy in sorted(set(wanted) - held):
        report.add(
            Kind.SUMMARY,
            SOURCE,
            record,
            TARGET,
            f"link to copy {copy} is on no purchase line: the receipt that"
            " replaced this purchase does not hold it; unlink it in Airtable,"
            " or link it to the purchase it was bought on",
        )


def load(
    conn: psycopg.Connection, records: list[dict[str, Any]], report: Report
) -> dict[str, int]:
    """Write purchases and, for each new one, its lines; returns record id ->
    購入.id."""
    stores, copies = _stores(conn), _copies(conn)
    if records and (not stores or not copies):
        raise LedgerMissing(
            "the stores and the volumes must be loaded first: run the stores,"
            " 紙単行本 and 書籍 steps (a full load, or --only stores 紙単行本 書籍)"
        )
    before = {r: k["id"] for r, k in ledger.target_keys(conn, SOURCE, TARGET).items()}
    # A record whose 購入 a receipt replaced (D21: its ledger rows were
    # repointed to the receipt's 購入, which record_purchase wrote under an
    # op id) is the receipt's now: it is planned with the rest, so it keeps its
    # minute in created order and later purchases keep theirs, but nothing is
    # written for it.
    recorded = {
        i
        for (i,) in conn.execute(
            "SELECT 購入_id FROM purchase_op WHERE 購入_id = ANY(%s)",
            (list(before.values()),),
        )
    }
    replaced = {r for r, i in before.items() if i in recorded}
    taken = {
        (store, at)
        for store, at in conn.execute(
            "SELECT 小売店_id, purchased_at FROM 購入"
            " WHERE purchased_at IS NOT NULL AND id <> ALL(%s)",
            ([i for i in before.values() if i not in recorded],),
        )
    }
    methods = frozenset(
        r[0] for r in conn.execute("SELECT method_name FROM shipping_methods")
    )
    desired, lines = plan(
        records,
        stores,
        copies,
        taken,
        report,
        shipping_methods=methods,
        replaced=frozenset(replaced),
        loaded=frozenset(before),
    )
    desired = [d for d in desired if d.source_record not in replaced]
    # The one hand-marked case (coverage D3): a replaced record writes nothing,
    # and its ledger row, just read, points at the receipt's 購入.
    for record in sorted(replaced):
        report.mark_loaded(SOURCE, record)
    replaced_lines = {r: lines.pop(r) for r in sorted(replaced & lines.keys())}
    natural = [tuple(d.natural.values()) for d in desired]
    if len(set(natural)) != len(natural):  # #137: apply would take the last
        raise RuntimeError("two purchases plan the same natural key")
    ledger.apply(conn, desired, report)
    after = {r: k["id"] for r, k in ledger.target_keys(conn, SOURCE, TARGET).items()}
    currency = {d.source_record: d.values["currency"] for d in desired}
    for record, copies_of in lines.items():
        if record not in after:
            continue
        if record in before:
            _report_link_changes(conn, after[record], record, copies_of, report)
        else:
            _write_lines(
                conn, after[record], currency[record], record, copies_of, report
            )
    # After the new lines, so a copy linked to its real purchase in this run
    # counts as held.
    for record, copies_of in replaced_lines.items():
        _report_unheld_links(conn, record, copies_of, report)
    ledger.report_gone(conn, SOURCE, {r["id"] for r in records}, report)
    return after


def step(
    conn: psycopg.Connection,
    all_records: dict[str, list[dict[str, Any]]],
    report: report_mod.Report,
) -> None:
    load(conn, all_records[SOURCE], report)
