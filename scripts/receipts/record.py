"""The reconciliation's database side (design D16, D21): read the catalogue and
the stores for a review, find the loaded purchases a receipt replaces, build
each receipt's `record_purchase` call from the owner's decisions, and record it.

`record` is the only writer, and `record_purchase` (D12) the only way a receipt
reaches the purchase tables. Everything else here only reads, in read-only
transactions.
"""

import contextlib
import dataclasses
import json
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal
from zoneinfo import ZoneInfo

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

import db
import ledger
import match
from match import Catalogue, Copy, Proposal
from transcripts import KINDS, Line, Receipt, TranscriptError

# uuid5(RECEIPT_NAMESPACE, receipt id) is a receipt's op id: recording it
# again is a replay (D16 step 3). Never change it.
RECEIPT_NAMESPACE = uuid.UUID("11710073-db8b-41ea-9e3c-1f833b7dfe47")
DECISIONS = ("accept", "use copy", "not a book", "leave unmatched")
LOADED_SOURCE = "購入"  # the purchases step's source and target table


class ReviewError(Exception):
    """A receipt the owner's decisions don't let us record; the message names
    its lines."""


@dataclass(frozen=True)
class StoreInfo:
    id: int
    time_zone: str


class StoreMap(dict[tuple[str, str | None], StoreInfo]):
    """(english_name, store_location) -> StoreInfo, and in `zones` each
    country's default time zone (`default_time_zone`), for a new store."""

    zones: dict[str, str]

    def __init__(self, stores, zones: dict[str, str]):
        super().__init__(stores)
        self.zones = zones


@dataclass(frozen=True)
class LoadedPurchase:
    """A purchase the Airtable loader wrote, at a receipt's store on its local
    day (D21): replaced by the receipt when it shares a copy with it."""

    id: int
    label: str
    copies: frozenset[int]
    replaced: bool = False


@dataclass(frozen=True)
class LineReview:
    decision: str | None
    copy_id: int | None
    kind: str | None
    seen: dict  # the proposal as the review saw it (the hidden column)


@dataclass(frozen=True)
class Review:
    """A filled-in workbook: per receipt whether to record it and whether the
    copies it leaves off its replaced purchases may lose their line, per line
    (receipt, line, part) the owner's decision."""

    record: dict[str, bool]
    lines: dict[tuple[str, int, int], LineReview]
    leave: dict[str, bool] = dataclasses.field(default_factory=dict)
    # the copies the review listed as left off, per receipt (a hidden column)
    left_seen: dict[str, list[int]] = dataclasses.field(default_factory=dict)


@dataclass
class Outcome:
    receipt: str
    status: Literal["recorded", "replayed", "skipped", "refused"]
    reason: str = ""
    summary: dict[str, Any] | None = None  # the purchase_summary row
    applied: bool = False
    replaced: list[str] = dataclasses.field(default_factory=list)
    left: list[int] = dataclasses.field(default_factory=list)  # copies left off
    copies: list[int] = dataclasses.field(default_factory=list)  # as recorded


@contextlib.contextmanager
def read_only(conn: psycopg.Connection) -> Iterator[None]:
    """One read-only transaction, rolled back at the end."""
    conn.rollback()
    conn.read_only = True
    try:
        yield
    finally:
        conn.rollback()
        conn.read_only = False


def op_id(receipt: Receipt) -> uuid.UUID:
    return uuid.uuid5(RECEIPT_NAMESPACE, receipt.id)


def catalogue(conn: psycopg.Connection) -> Catalogue:
    """Every copy as match.py reads it. A 同人誌 copy has no 体現形: its
    manifestation_id is minus its 同人誌's id, and its title the 同人誌's. A
    purchase date is read as a UTC date: only a copy with no purchase line
    reaches match.py's date comparison, and such a copy's date is the volumes
    loader's, written at UTC midnight."""
    with read_only(conn):
        copies = [
            Copy(*r)
            for r in conn.execute(
                """
                SELECT c.id, coalesce(c.体現形_id, -c.同人誌_id), t.isbn,
                    coalesce(w.title, d.title, ''), w.読み::text, k.巻次::text,
                    c.status::text,
                    EXISTS (SELECT 1 FROM purchase_item AS i WHERE i.個別資料_id = c.id),
                    (c.purchase_date AT TIME ZONE 'UTC')::date,
                    c.同人誌_id IS NOT NULL
                FROM 個別資料 AS c
                LEFT JOIN 体現形 AS t ON c.体現形_id = t.id
                LEFT JOIN 巻 AS k ON t.巻_id = k.id
                LEFT JOIN 表現形 AS e ON k.表現形_id = e.id
                LEFT JOIN 著作 AS w ON e.著作_id = w.id
                LEFT JOIN 同人誌 AS d ON c.同人誌_id = d.id
                ORDER BY c.id
                """
            )
        ]
        by_isbn = dict(
            conn.execute(
                "SELECT isbn, id FROM 体現形 WHERE isbn IS NOT NULL"
            ).fetchall()
        )
    owned = {c.manifestation_id for c in copies if c.status in match.OWNED}
    return Catalogue(copies, by_isbn, owned)


def stores(conn: psycopg.Connection) -> StoreMap:
    """Every store by (english_name, store_location), and the default zone of
    each country that has one (C5)."""
    with read_only(conn):
        rows = conn.execute(
            "SELECT english_name, store_location, id, time_zone FROM 小売店"
        ).fetchall()
        zones = conn.execute(
            "SELECT c::text, default_time_zone(c)"
            " FROM unnest(enum_range(NULL::territory)) AS c"
            " WHERE default_time_zone(c) IS NOT NULL"
        ).fetchall()
    return StoreMap({(r[0], r[1]): StoreInfo(r[2], r[3]) for r in rows}, dict(zones))


def same_day(
    conn: psycopg.Connection, receipt: Receipt, store_map: StoreMap
) -> list[LoadedPurchase]:
    """The loaded purchases (a ledger row from the purchases step, and no op
    id: not recorded by record_purchase) at the receipt's store whose local
    day is the receipt's, with the copies on their lines."""
    store = store_map.get((receipt.store, receipt.store_location))
    if store is None:
        return []
    with read_only(conn):
        rows = conn.execute(
            """
            SELECT b.id, label(b),
                array_remove(array_agg(i.個別資料_id ORDER BY i.個別資料_id), NULL)
            FROM 購入 AS b
            INNER JOIN 小売店 AS s ON b.小売店_id = s.id
            LEFT JOIN purchase_line AS l ON l.購入_id = b.id
            LEFT JOIN purchase_item AS i ON i.purchase_line_id = l.id
            WHERE b.小売店_id = %s
                AND (b.purchased_at AT TIME ZONE s.time_zone)::date = %s
                AND EXISTS (
                    SELECT 1 FROM ingest.load_source AS o
                    WHERE o.source_table = %s AND o.target_table = '購入'
                        AND o.target_key = jsonb_build_object('id', b.id)
                )
                AND NOT EXISTS (SELECT 1 FROM purchase_op AS p WHERE p.購入_id = b.id)
            GROUP BY b.id
            ORDER BY b.purchased_at, b.id
            """,
            (store.id, receipt.purchased_at.date(), LOADED_SOURCE),
        ).fetchall()
    return [LoadedPurchase(r[0], r[1], frozenset(r[2])) for r in rows]


def _freed(cat: Catalogue, copies: set[int]) -> Catalogue:
    """The catalogue with these copies' purchase lines taken away."""
    if not copies:
        return cat
    return dataclasses.replace(
        cat,
        copies=[
            dataclasses.replace(c, has_line=False) if c.id in copies else c
            for c in cat.copies
        ],
    )


def plan_receipt(
    receipt: Receipt, cat: Catalogue, loaded: list[LoadedPurchase]
) -> tuple[list[Proposal], list[LoadedPurchase]]:
    """The receipt's proposals, and its same-day loaded purchases marked
    replaced or not (D21). A replaced purchase's lines go when the receipt is
    recorded, so its copies count as having none: a first match frees every
    same-day purchase's copies to find the ones sharing a copy with a
    proposal, and the final match frees only theirs."""
    if not loaded:
        return match.match_receipt(receipt, cat), []
    first = match.match_receipt(
        receipt, _freed(cat, {c for p in loaded for c in p.copies})
    )
    proposed = {p.copy_id for p in first if p.copy_id is not None}
    marked = [
        dataclasses.replace(p, replaced=bool(p.copies & proposed)) for p in loaded
    ]
    freed = {c for p in marked if p.replaced for c in p.copies}
    return match.match_receipt(receipt, _freed(cat, freed)), marked


def left_out(
    proposals: list[Proposal],
    loaded: list[LoadedPurchase],
    review: "Review | None" = None,
) -> list[int]:
    """The copies on the receipt's replaced purchases that no line of the
    receipt takes: recording the receipt takes their purchase line away, so
    the owner must agree. With no review (the review run), a proposed copy
    counts as taken. With the owner's review, a proposed copy counts only on a
    line whose decision is accept, and a copy a `use copy` names counts."""
    if review is None:
        taken = {p.copy_id for p in proposals if p.copy_id is not None}
    else:
        taken = set()
        for p in proposals:
            lr = review.lines.get((p.receipt, p.line, p.part))
            decision = _decision(p, lr)
            if decision == "accept" and p.copy_id is not None:
                taken.add(p.copy_id)
            elif decision == "use copy" and lr is not None and lr.copy_id is not None:
                taken.add(lr.copy_id)
    return sorted({c for lp in loaded if lp.replaced for c in lp.copies} - taken)


def proposal_json(p: Proposal) -> dict[str, Any]:
    """A proposal as the review's hidden column holds it."""
    return {
        "receipt": p.receipt,
        "line": p.line,
        "part": p.part,
        "kind": p.kind,
        "copy_id": p.copy_id,
        "reasons": list(p.reasons),
        "notes": list(p.notes),
        "candidates": [c.id for c in p.candidates],
        "price": None if p.price is None else str(p.price),
        "discount": None if p.discount is None else str(p.discount),
    }


def _where(p: Proposal, receipt: Receipt) -> str:
    qty = next(ln.qty for ln in receipt.lines if ln.line == p.line)
    return f"line {p.line}" + (f" part {p.part}" if qty > 1 else "")


def changes(receipt: Receipt, proposals: list[Proposal], review: Review) -> list[str]:
    """The lines whose proposal differs from the one the review saw (D16 step
    1), each named."""
    out = []
    keys = set()
    for p in proposals:
        keys.add((p.receipt, p.line, p.part))
        lr = review.lines.get((p.receipt, p.line, p.part))
        if lr is None:
            out.append(f"{_where(p, receipt)}: not in the review")
        elif lr.seen != proposal_json(p):
            out.append(f"{_where(p, receipt)}: the proposal changed since the review")
    for key in sorted(k for k in review.lines if k[0] == receipt.id and k not in keys):
        out.append(
            f"line {key[1]} part {key[2]}: in the review, not in the transcription"
        )
    return out


def _instant(receipt: Receipt, zone: str) -> datetime:
    """The receipt's store-clock time as an instant; an ambiguous or missing
    local time (a daylight-saving switch) is a transcription error."""
    z = ZoneInfo(zone)
    early = receipt.purchased_at.replace(tzinfo=z, fold=0)
    late = receipt.purchased_at.replace(tzinfo=z, fold=1)
    if early.utcoffset() != late.utcoffset():
        back = early.astimezone(UTC).astimezone(z).replace(tzinfo=None)
        what = "does not exist" if back != receipt.purchased_at else "is ambiguous"
        raise TranscriptError(
            "receipts.csv",
            0,
            f"receipt {receipt.id}: {receipt.purchased_at:%Y-%m-%d %H:%M} {what}"
            f" in {zone} (a daylight-saving switch): give the time on either side",
        )
    return early.astimezone(UTC)


def _amount(x: Decimal | None) -> str | None:
    return None if x is None else str(x)


def _uncatalogued(ln: Line, kind: str, quantity: int) -> dict[str, Any]:
    label = ln.title or ln.category or ln.code or kind
    code = ln.code if ln.code and ln.code.isdigit() else None
    return {"kind": kind, "label": label, "code": code, "quantity": quantity}


def _decision(p: Proposal, lr: LineReview | None) -> str | None:
    """The owner's decision, or the default a blank one takes: a line the
    transcription calls not a book stays one of its kind, and an ISBN line
    with nothing listed is accepted. Any other blank is undecided."""
    if lr is not None and lr.decision:
        return lr.decision
    if p.kind == "uncatalogued" or (p.kind == "isbn" and not p.reasons):
        return "accept"
    return None


def _line(p: Proposal, ln: Line, lr: LineReview | None) -> dict[str, Any] | str:
    """record_purchase's line for one part, or why it can't be built."""
    decision = _decision(p, lr)
    whole = p.kind == "uncatalogued"  # one line for the whole printed quantity
    quantity = ln.qty if whole else 1
    if decision is None:
        return "no decision"
    if decision not in DECISIONS:
        return f"decision {decision!r} is not one of {', '.join(DECISIONS)}"
    if decision == "accept":
        if p.kind == "isbn" and p.copy_id is None:
            out: dict[str, Any] = {"isbn": ln.code}
        elif p.kind == "isbn":
            # The copy the owner saw: by its id, not the database's own order
            # (copy_number), which can differ from the proposal's.
            out = {"個別資料_id": p.copy_id}
        elif whole:
            out = {"uncatalogued": _uncatalogued(ln, ln.kind or "unknown", quantity)}
        elif p.copy_id is not None:
            out = {"個別資料_id": p.copy_id}
        else:
            return "accept, but no copy is proposed: use copy, not a book or leave unmatched"
    elif decision == "use copy":
        if lr is None or lr.copy_id is None:
            return "use copy, but no copy id"
        out = {"個別資料_id": lr.copy_id}
    elif decision == "not a book":
        kind = (lr.kind if lr else None) or ln.kind
        if kind not in KINDS:
            return f"not a book, but kind {kind!r} is not one of {', '.join(KINDS)}"
        out = {"uncatalogued": _uncatalogued(ln, kind, quantity)}
    else:  # leave unmatched
        out = {"uncatalogued": _uncatalogued(ln, "unknown", quantity)}
    out["price"] = _amount(p.price)
    if p.discount:
        # An amount only: what it was given under is the purchase's program
        # (discount-plan D3); the transcript's discount_name is not read.
        out["discounts"] = [{"amount": _amount(p.discount)}]
    return out


def call_for(
    receipt: Receipt, proposals: list[Proposal], review: Review, stores: StoreMap
) -> dict[str, Any]:
    """record_purchase's named arguments for the receipt (D16 step 2). Raises
    ReviewError naming the lines a decision is missing or wrong for, and
    TranscriptError for a store-clock time that doesn't exist or is
    ambiguous."""
    lines = {ln.line: ln for ln in receipt.lines}
    built, problems = [], []
    for p in proposals:
        line = _line(p, lines[p.line], review.lines.get((p.receipt, p.line, p.part)))
        if isinstance(line, str):
            problems.append(f"{_where(p, receipt)}: {line}")
        else:
            built.append(line)
    if problems:
        raise ReviewError("; ".join(problems))
    store = stores.get((receipt.store, receipt.store_location))
    if store is not None:
        where: dict[str, Any] = {"小売店_id": store.id}
        zone = store.time_zone
    else:
        country = receipt.country or "jp"
        if country not in stores.zones:
            raise ReviewError(
                f"new store {receipt.store!r}: country {country!r} has no default"
                " time zone; add the store in Studio with its zone first"
            )
        zone = stores.zones[country]
        where = {
            "小売店_id": None,
            "new_store_english_name": receipt.store,
            "new_store_japanese_name": receipt.japanese_name,
            "new_store_location": receipt.store_location,
            "new_store_country": country,
        }
    taxes = [
        {
            "rate": str(t.rate),
            "tax": str(t.tax),
            "base": _amount(t.base),
            "base_includes_tax": t.base_includes_tax,
        }
        for t in receipt.taxes
    ]
    return {
        "op_id": op_id(receipt),
        "purchased_at": _instant(receipt, zone),
        "currency": receipt.currency,
        "lines": built,
        "total": receipt.total,
        "taxes": taxes,
        "prices_exclude_tax": receipt.prices_exclude_tax,
        "tax_free": receipt.tax_free,
        "past_receipt": True,
        # The receipt's transaction number, cleaned by record_purchase, in
        # the insert itself, so two receipts at one store and minute with
        # different numbers both record (purchase-transaction-number D10).
        "store_transaction_id": receipt.store_transaction_id,
    } | where


def _summary(conn: psycopg.Connection, purchase: int) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        return (
            cur.execute(
                "SELECT * FROM purchase_summary WHERE id = %s", (purchase,)
            ).fetchone()
            or {}
        )


def _recorded_copies(conn: psycopg.Connection, purchase: int) -> list[int]:
    """The copies on the purchase's lines, in line order, as the database
    recorded them."""
    return [
        r[0]
        for r in conn.execute(
            'SELECT i."個別資料_id" FROM purchase_item AS i'
            " JOIN purchase_line AS l ON l.id = i.purchase_line_id"
            " WHERE l.購入_id = %s ORDER BY l.line_number",
            (purchase,),
        ).fetchall()
    ]


def recorded(conn: psycopg.Connection, receipt: Receipt) -> int | None:
    """The 購入 an earlier run recorded for the receipt, if any."""
    with read_only(conn):
        found = conn.execute(
            "SELECT 購入_id FROM purchase_op WHERE op_id = %s", (op_id(receipt),)
        ).fetchone()
    return None if found is None else found[0]


_CHILDREN = (
    # Children first: every FK is RESTRICT. (table, how its rows reach 購入)
    ("purchase_line_discount", "purchase_line_id IN (SELECT id FROM purchase_line WHERE 購入_id = ANY(%s))"),
    ("purchase_line_prior_status", "purchase_line_id IN (SELECT id FROM purchase_line WHERE 購入_id = ANY(%s))"),
    ("purchase_line_prior_kind", "purchase_line_id IN (SELECT id FROM purchase_line WHERE 購入_id = ANY(%s))"),
    ("purchase_line_work", "purchase_line_id IN (SELECT id FROM purchase_line WHERE 購入_id = ANY(%s))"),
    ("purchase_item", "purchase_line_id IN (SELECT id FROM purchase_line WHERE 購入_id = ANY(%s))"),
    ("purchase_line_uncatalogued", "purchase_line_id IN (SELECT id FROM purchase_line WHERE 購入_id = ANY(%s))"),
    ("purchase_line", "購入_id = ANY(%s)"),
    ("purchase_tax_base", "購入_id = ANY(%s)"),
    ("purchase_discount_program", "購入_id = ANY(%s)"),
    ("purchase_tax", "購入_id = ANY(%s)"),
    ("購入", "id = ANY(%s)"),
)  # fmt: skip


def _retire(conn: psycopg.Connection, replaced: list[int]) -> list[dict[str, Any]]:
    """Delete the replaced purchases, children first; returns their
    Airtable-only facts, in time order."""
    with conn.cursor(row_factory=dict_row) as cur:
        facts = cur.execute(
            "SELECT store_transaction_id, order_url, shipping_method, notes,"
            " status::text AS status FROM 購入 WHERE id = ANY(%s)"
            " ORDER BY purchased_at, id",
            (replaced,),
        ).fetchall()
    for table, where in _CHILDREN:
        conn.execute(f'DELETE FROM "{table}" WHERE {where}', (replaced,))
    return facts


def _copy_over(
    conn: psycopg.Connection, purchase: int, receipt: Receipt, facts: list[dict]
) -> None:
    """The receipt's notes, and the replaced purchases' order id (when the
    receipt has no number: record_purchase stored the receipt's, cleaned;
    an order id is cleaned alike, since older rows may hold it raw), order
    URL, shipping method, notes and a later status (D21;
    purchase-transaction-number D10)."""

    def first(column: str) -> Any:
        return next((f[column] for f in facts if f[column]), None)

    notes = [receipt.notes] + [f["notes"] for f in facts]
    joined = "\n".join(dict.fromkeys(n for n in notes if n)) or None
    conn.execute(
        """
        UPDATE 購入 SET
            store_transaction_id = coalesce(store_transaction_id, clean_printed_number(%s)),
            order_url = %s, shipping_method = %s,
            notes = %s,
            status = (SELECT max(s) FROM unnest(%s::text[]::purchase_status[] || status) AS s)
        WHERE id = %s
        """,
        (
            first("store_transaction_id"),
            first("order_url"),
            first("shipping_method"),
            joined,
            [f["status"] for f in facts if f["status"]],
            purchase,
        ),
    )


def _holder(conn: psycopg.Connection, call: dict[str, Any]) -> str:
    """The label of the 購入 already at the call's store, time and number
    (none matching none), the number cleaned by the server's own rule
    (purchase-transaction-number D10)."""
    found = conn.execute(
        """
        SELECT label(b) FROM 購入 AS b INNER JOIN 小売店 AS s ON b.小売店_id = s.id
        WHERE b.purchased_at = %s
            AND b.store_transaction_id IS NOT DISTINCT FROM clean_printed_number(%s)
            AND (s.id = %s OR (s.english_name = %s AND s.store_location IS NOT DISTINCT FROM %s))
        """,
        (
            call["purchased_at"],
            call.get("store_transaction_id"),
            call.get("小売店_id"),
            call.get("new_store_english_name"),
            call.get("new_store_location"),
        ),
    ).fetchone()
    return found[0] if found else "another purchase"


_REFUSALS = (
    psycopg.errors.IntegrityError,
    psycopg.errors.DataError,
    psycopg.errors.ObjectNotInPrerequisiteState,
    psycopg.errors.RaiseException,
)


def record(
    conn: psycopg.Connection,
    receipt: Receipt,
    call: dict[str, Any],
    replaced: list[int],
    *,
    apply: bool,
) -> Outcome:
    """Record one receipt in one SERIALIZABLE transaction, retried on 40001:
    retire the replaced purchases, call record_purchase, copy their facts
    over, and repoint their ledger rows (D21). Without apply the transaction is
    rolled back: the outcome says what it would have recorded. A replay (the
    op id is recorded) writes nothing; a refusal (record_purchase's error,
    such as another 購入 at the same store and minute) writes nothing and says
    why."""
    names = ", ".join(f"{k} => %({k})s" for k in call)

    def work() -> Outcome:
        conn.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
        found = conn.execute(
            "SELECT 購入_id FROM purchase_op WHERE op_id = %s", (call["op_id"],)
        ).fetchone()
        if found:
            out = Outcome(
                receipt.id, "replayed", "recorded before", _summary(conn, found[0])
            )
            conn.rollback()
            return out
        facts = _retire(conn, replaced) if replaced else []
        params = call | {"lines": Jsonb(call["lines"]), "taxes": Jsonb(call["taxes"])}
        (purchase,) = conn.execute(
            f"SELECT record_purchase({names})", params
        ).fetchone()
        _copy_over(conn, purchase, receipt, facts)
        if replaced:
            ledger.repoint(
                conn, LOADED_SOURCE, [{"id": i} for i in replaced], {"id": purchase}
            )
        out = Outcome(receipt.id, "recorded", "" if apply else "dry run: rolled back",
                      _summary(conn, purchase), applied=apply,
                      copies=_recorded_copies(conn, purchase))  # fmt: skip
        if apply:
            conn.commit()
        else:
            conn.rollback()
        return out

    conn.rollback()
    try:
        return db.retry_serializable(work, on_retry=conn.rollback)
    except _REFUSALS as e:
        conn.rollback()
        if (
            isinstance(e, psycopg.errors.UniqueViolation)
            and e.diag.constraint_name == "購入_natural_key"
        ):
            with read_only(conn):
                # The number as the server cleaned it: a blank one is none.
                (numbered,) = conn.execute(
                    "SELECT clean_printed_number(%s) IS NOT NULL",
                    (call.get("store_transaction_id"),),
                ).fetchone()
                same = "store, minute and number" if numbered else "store and minute"
                reason = f"same {same} as {_holder(conn, call)}"
        else:
            reason = f"{e.sqlstate}: {e.diag.message_primary}" + (
                f" ({e.diag.message_detail})" if e.diag.message_detail else ""
            )
        return Outcome(receipt.id, "refused", reason)


@dataclass
class Planned:
    """What a review shows for one receipt."""

    proposals: list[Proposal]
    loaded: list[LoadedPurchase]
    new_store: bool


def review(conn: psycopg.Connection, receipts: list[Receipt]) -> dict[str, Planned]:
    """Each receipt's proposals and same-day loaded purchases (D16's review
    run); reads only."""
    cat, store_map = catalogue(conn), stores(conn)
    return {
        r.id: Planned(
            *plan_receipt(r, cat, same_day(conn, r, store_map)),
            new_store=(r.store, r.store_location) not in store_map,
        )
        for r in receipts
    }


def run(
    conn: psycopg.Connection, receipts: list[Receipt], filled: Review, *, apply: bool
) -> list[Outcome]:
    """D16's record run: every receipt marked to record, in workbook order;
    one receipt's skip or refusal stops only that receipt."""
    by_id = {r.id: r for r in receipts}
    outcomes = []
    for rid, wanted in filled.record.items():
        if not wanted:
            continue
        receipt = by_id.get(rid)
        if receipt is None:
            outcomes.append(Outcome(rid, "skipped", "not in the transcriptions"))
            continue
        if (done := recorded(conn, receipt)) is not None:
            with read_only(conn):
                outcomes.append(
                    Outcome(rid, "replayed", "recorded before", _summary(conn, done))
                )
            continue
        cat, store_map = catalogue(conn), stores(conn)
        proposals, loaded = plan_receipt(
            receipt, cat, same_day(conn, receipt, store_map)
        )
        if changed := changes(receipt, proposals, filled):
            outcomes.append(Outcome(rid, "skipped", "; ".join(changed)))
            continue
        try:
            call = call_for(receipt, proposals, filled, store_map)
        except (ReviewError, TranscriptError) as e:
            outcomes.append(Outcome(rid, "skipped", str(e)))
            continue
        if left_out(proposals, loaded) != filled.left_seen.get(rid, []):
            outcomes.append(
                Outcome(rid, "skipped", "the copies its replaced purchases leave"
                        " off changed since the review: run the review again")
            )  # fmt: skip
            continue
        left = left_out(proposals, loaded, filled)
        if filled.leave.get(rid) and set(left) - set(filled.left_seen.get(rid, [])):
            outcomes.append(
                Outcome(rid, "skipped",
                        "Leave copies was given for a different set"
                        f" ({_copies(left)} is not in the review's list): run"
                        " the review again", left=left)
            )  # fmt: skip
            continue
        if left and not filled.leave.get(rid):
            outcomes.append(
                Outcome(rid, "skipped",
                        f"leaves its purchase: {_copies(left)}; put yes under"
                        " Leave copies to record it without them", left=left)
            )  # fmt: skip
            continue
        replaced = [p for p in loaded if p.replaced]
        out = record(conn, receipt, call, [p.id for p in replaced], apply=apply)
        out.replaced = [p.label for p in replaced]
        out.left = left
        outcomes.append(out)
    return outcomes


def _copies(ids: list[int]) -> str:
    return ", ".join(f"copy {i}" for i in ids)


def outcome_row(o: Outcome) -> dict[str, Any]:
    s = o.summary or {}
    return {
        "receipt": o.receipt,
        "status": o.status,
        "applied": "yes" if o.applied else "no",
        "reason": o.reason,
        "購入_id": s.get("id"),
        "label": s.get("label"),
        "lines": s.get("line_count"),
        "total": s.get("total"),
        "derived_total": s.get("derived_total"),
        "total_differs": s.get("total_differs"),
        "replaced": "; ".join(o.replaced),
        "left copies": _copies(o.left),
        "recorded copies": _copies(o.copies),
        "summary": json.dumps(s, default=str, ensure_ascii=False) if s else "",
    }
