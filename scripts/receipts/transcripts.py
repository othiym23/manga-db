"""Read the receipt transcriptions (design D14): receipts.csv, taxes.csv and one
<receipt>.csv of lines per receipt, UTF-8 with a header row."""

import csv
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

CURRENCIES = ("jpy", "usd")
KINDS = ("magazine", "doujinshi", "goods", "bag", "unknown")

RECEIPT_COLUMNS = (
    "receipt", "store", "store_location", "japanese_name", "country",
    "purchased_at", "currency", "total", "prices_exclude_tax", "tax_free",
    "store_transaction_id", "notes",
)  # fmt: skip
TAX_COLUMNS = ("receipt", "rate", "tax", "base", "base_includes_tax")
LINE_COLUMNS = (
    "line", "code", "addon", "category", "title", "volume", "qty", "price",
    "discount", "discount_name", "kind",
)  # fmt: skip


class TranscriptError(Exception):
    """A malformed transcription: the file, its row (the file's line number, so
    the header is row 1; 0 for the file as a whole) and why."""

    def __init__(self, file: str, row: int, reason: str):
        super().__init__(f"{file}, row {row}: {reason}")
        self.file = file
        self.row = row
        self.reason = reason


@dataclass(frozen=True)
class Tax:
    rate: Decimal
    tax: Decimal
    base: Decimal | None
    base_includes_tax: bool


@dataclass(frozen=True)
class Line:
    line: int
    code: str | None
    addon: str | None
    category: str | None
    title: str
    volume: str | None
    qty: int
    price: Decimal | None
    discount: Decimal | None  # a positive amount, taken off the price
    discount_name: str | None
    kind: str | None  # None for a book; else an uncatalogued_kind


@dataclass(frozen=True)
class Receipt:
    id: str
    store: str
    store_location: str | None
    japanese_name: str | None
    country: str | None
    purchased_at: datetime  # naive, on the store's clock
    currency: str
    total: Decimal | None
    prices_exclude_tax: bool
    tax_free: bool
    store_transaction_id: str | None
    notes: str | None
    taxes: list[Tax] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)


def _rows(path: Path, columns: tuple[str, ...]) -> list[tuple[int, dict[str, str]]]:
    if not path.is_file():
        raise TranscriptError(path.name, 0, "file is missing")
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = [c for c in columns if c not in (reader.fieldnames or [])]
        if missing:
            raise TranscriptError(path.name, 1, "missing column " + ", ".join(missing))
        # Row 1 is the header, so the first record is row 2.
        return [
            (n, {c: (r.get(c) or "").strip() for c in columns})
            for n, r in enumerate(reader, 2)
        ]


def _text(s: str) -> str | None:
    return s or None


def _decimal(file: str, row: int, column: str, s: str) -> Decimal | None:
    if not s:
        return None
    try:
        value = Decimal(s.replace(",", ""))
    except InvalidOperation:
        raise TranscriptError(file, row, f"{column} {s!r} is not a number") from None
    if not value.is_finite():
        raise TranscriptError(file, row, f"{column} {s!r} is not a number")
    return value


def _yes_no(file: str, row: int, column: str, s: str) -> bool:
    if s not in ("yes", "no"):
        raise TranscriptError(file, row, f"{column} {s!r} is not yes or no")
    return s == "yes"


def _taxes(directory: Path, ids: set[str]) -> dict[str, list[Tax]]:
    file = "taxes.csv"
    out: dict[str, list[Tax]] = {}
    for n, r in _rows(directory / file, TAX_COLUMNS):
        if r["receipt"] not in ids:
            raise TranscriptError(
                file, n, f"receipt {r['receipt']!r} is not in receipts.csv"
            )
        rate = _decimal(file, n, "rate", r["rate"])
        tax = _decimal(file, n, "tax", r["tax"])
        base = _decimal(file, n, "base", r["base"])
        if rate is None or tax is None:
            raise TranscriptError(file, n, "rate and tax are required")
        includes = (
            _yes_no(file, n, "base_includes_tax", r["base_includes_tax"])
            if base is not None
            else False
        )
        out.setdefault(r["receipt"], []).append(Tax(rate, tax, base, includes))
    return out


def _lines(directory: Path, receipt_id: str) -> list[Line]:
    file = f"{receipt_id}.csv"
    lines: list[Line] = []
    seen: dict[int, int] = {}
    for n, r in _rows(directory / file, LINE_COLUMNS):
        if not r["line"].isdigit():
            raise TranscriptError(file, n, f"line {r['line']!r} is not a number")
        if int(r["line"]) in seen:
            raise TranscriptError(
                file, n, f"line {r['line']} repeats row {seen[int(r['line'])]}"
            )
        seen[int(r["line"])] = n
        if r["qty"] and not (r["qty"].isdigit() and int(r["qty"]) >= 1):
            raise TranscriptError(
                file, n, f"qty {r['qty']!r} is not a whole number from 1"
            )
        if r["kind"] and r["kind"] not in KINDS:
            raise TranscriptError(
                file, n, f"kind {r['kind']!r} is not one of {', '.join(KINDS)}"
            )
        lines.append(
            Line(
                line=int(r["line"]),
                code=_text(r["code"]),
                addon=_text(r["addon"]),
                category=_text(r["category"]),
                title=r["title"],
                volume=_text(r["volume"]),
                qty=int(r["qty"] or 1),
                price=_decimal(file, n, "price", r["price"]),
                discount=_decimal(file, n, "discount", r["discount"]),
                discount_name=_text(r["discount_name"]),
                kind=_text(r["kind"]),
            )
        )
    return lines


def read(directory: Path) -> list[Receipt]:
    """Every receipt in receipts.csv, in file order, with its taxes and lines."""
    file = "receipts.csv"
    rows = _rows(directory / file, RECEIPT_COLUMNS)
    first: dict[str, int] = {}
    for n, r in rows:
        if r["receipt"] in first:
            raise TranscriptError(
                file, n, f"receipt {r['receipt']!r} repeats row {first[r['receipt']]}"
            )
        first[r["receipt"]] = n
    ids = set(first)
    taxes = _taxes(directory, ids)
    receipts: list[Receipt] = []
    for n, r in rows:
        if not r["receipt"] or not r["store"]:
            raise TranscriptError(file, n, "receipt and store are required")
        try:
            purchased_at = datetime.strptime(r["purchased_at"], "%Y-%m-%d %H:%M")
        except ValueError:
            raise TranscriptError(
                file, n, f"purchased_at {r['purchased_at']!r} is not YYYY-MM-DD HH:MM"
            ) from None
        if r["currency"] not in CURRENCIES:
            raise TranscriptError(
                file,
                n,
                f"currency {r['currency']!r} is not one of {', '.join(CURRENCIES)}",
            )
        receipts.append(
            Receipt(
                id=r["receipt"],
                store=r["store"],
                store_location=_text(r["store_location"]),
                japanese_name=_text(r["japanese_name"]),
                country=_text(r["country"]),
                purchased_at=purchased_at,
                currency=r["currency"],
                total=_decimal(file, n, "total", r["total"]),
                prices_exclude_tax=_yes_no(
                    file, n, "prices_exclude_tax", r["prices_exclude_tax"]
                ),
                tax_free=_yes_no(file, n, "tax_free", r["tax_free"]),
                store_transaction_id=_text(r["store_transaction_id"]),
                notes=_text(r["notes"]),
                taxes=taxes.get(r["receipt"], []),
                lines=_lines(directory, r["receipt"]),
            )
        )
    return receipts
