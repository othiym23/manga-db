"""The review workbook (design D16): written by a review run, filled in by the
owner, read back by the record run.

Sheets: About (how to fill it in), Receipts (one row per receipt: Record) and
Lines (one row per part of each line: Decision, copy id, kind). The columns the
owner fills in are yellow. A hidden column on Lines holds each proposal as the
review saw it, so the record run can tell when the catalogue has changed.
"""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from match import Proposal, derived_total
from record import DECISIONS, LineReview, LoadedPurchase, Review, proposal_json
from transcripts import KINDS, Receipt

YELLOW = PatternFill("solid", fgColor="FFFF00")
BOLD = Font(bold=True)
CANDIDATES = 5

RECEIPT_COLUMNS = (
    "receipt", "store", "local time", "currency", "printed total",
    "derived total", "difference", "lines that disagree", "lines with notes",
    "replaces (loaded purchases)", "same store and day, no shared copy",
    "Record", "Notes",
)  # fmt: skip
RECEIPT_YELLOW = ("Record", "Notes")
LINE_COLUMNS = (
    "receipt", "line", "part", "code", "printed title", "price", "discount",
    "match", "proposed copy", "title", "巻次", "status", "reason", "match notes",
    *(f"candidate {n}" for n in range(1, CANDIDATES + 1)),
    "Decision", "copy id", "kind", "Notes", "proposal",
)  # fmt: skip
LINE_YELLOW = ("Decision", "copy id", "kind", "Notes")

ABOUT = (
    "Receipt review (漫画女神): fill in the yellow columns, then record.",
    "",
    "Receipts sheet: put yes under Record for each receipt to record. A receipt",
    "whose lines don't add up to its printed total counts that as a line that",
    "disagrees. A loaded purchase it replaces is named; one at the same store and",
    "day that shares no copy is listed and left alone.",
    "",
    "Lines sheet: one row per copy (a quantity of 2 is two rows). Decision is one of:",
    "  accept: the proposal (an ISBN line takes the copy a past receipt takes,",
    "    or makes a new copy or a bought add; a title line takes the proposed copy)",
    "  use copy: the copy whose id is under copy id (a 同人誌 copy too)",
    "  not a book: an uncatalogued line of the kind under kind",
    f"    ({', '.join(KINDS)})",
    "  leave unmatched: an uncatalogued line of kind unknown",
    "ISBN lines with nothing listed come with accept filled in. A blank Decision",
    "on any other book line stops its receipt.",
    "",
    "Example row: line 1, 2580000062683, 同人誌, Decision use copy, copy id 1234.",
    "",
    "Commands (LOAD_DSN set from op, over the tunnel):",
    "  mise run receipts:record -- data/review/<this file>.xlsx",
    "  mise run receipts:record -- data/review/<this file>.xlsx --apply",
    "Without --apply nothing is written.",
)


def _number(x: Decimal | None) -> Any:
    if x is None:
        return None
    return int(x) if x == x.to_integral_value() else float(x)


def _copy_text(c) -> str:
    return f"{c.id}: {c.work_title} {c.volume or ''} {c.status}".replace("  ", " ")


def _sheet(wb: Workbook, title: str, columns: tuple[str, ...], yellow: tuple[str, ...]):
    ws = wb.create_sheet(title)
    ws.append(list(columns))
    for i, name in enumerate(columns, 1):
        cell = ws.cell(row=1, column=i)
        cell.font = BOLD
        if name in yellow:
            cell.fill = YELLOW
    ws.freeze_panes = "A2"
    return ws


def _paint(ws, columns: tuple[str, ...], yellow: tuple[str, ...]) -> None:
    for name in yellow:
        col = columns.index(name) + 1
        for row in range(2, ws.max_row + 1):
            ws.cell(row=row, column=col).fill = YELLOW


def _validate(ws, columns: tuple[str, ...], name: str, choices) -> None:
    letter = get_column_letter(columns.index(name) + 1)
    dv = DataValidation(
        type="list", formula1='"' + ",".join(choices) + '"', allow_blank=True
    )
    ws.add_data_validation(dv)
    dv.add(f"{letter}2:{letter}{max(ws.max_row, 2)}")


def write_review(
    path: Path,
    receipts: list[Receipt],
    proposals: dict[str, list[Proposal]],
    loaded: dict[str, list[LoadedPurchase]],
    *,
    new_stores: frozenset[str] = frozenset(),
) -> None:
    """Write the workbook. proposals and loaded are by receipt id; new_stores
    names the receipts whose store is not in the database yet."""
    wb = Workbook()
    about = wb.active
    about.title = "About"
    for text in ABOUT:
        about.append([text])

    ws = _sheet(wb, "Receipts", RECEIPT_COLUMNS, RECEIPT_YELLOW)
    for r in receipts:
        props = proposals.get(r.id, [])
        derived = derived_total(r)
        difference = (
            r.total - derived if r.total is not None and derived is not None else None
        )
        lp = loaded.get(r.id, [])
        ws.append(
            [
                r.id,
                "new store" if r.id in new_stores else r.store,
                r.purchased_at.strftime("%Y-%m-%d %H:%M"),
                r.currency,
                _number(r.total),
                _number(derived),
                _number(difference),
                sum(1 for p in props if p.reasons) + (1 if difference else 0),
                sum(1 for p in props if p.notes),
                "; ".join(p.label for p in lp if p.replaced),
                "; ".join(p.label for p in lp if not p.replaced),
                None,
                None,
            ]
        )
    _paint(ws, RECEIPT_COLUMNS, RECEIPT_YELLOW)
    _validate(ws, RECEIPT_COLUMNS, "Record", ["yes"])

    ws = _sheet(wb, "Lines", LINE_COLUMNS, LINE_YELLOW)
    for r in receipts:
        lines = {ln.line: ln for ln in r.lines}
        for p in proposals.get(r.id, []):
            ln = lines[p.line]
            chosen = next((c for c in p.candidates if c.id == p.copy_id), None)
            candidates = [_copy_text(c) for c in p.candidates[:CANDIDATES]]
            if p.kind == "uncatalogued":
                decision, kind = "not a book", ln.kind
            else:
                decision = "accept" if p.kind == "isbn" and not p.reasons else None
                kind = None
            ws.append(
                [
                    r.id, p.line, p.part, ln.code, ln.title or ln.category,
                    _number(p.price), _number(p.discount), p.kind, p.copy_id,
                    chosen.work_title if chosen else None,
                    chosen.volume if chosen else None,
                    chosen.status if chosen else None,
                    "; ".join(p.reasons), "; ".join(p.notes),
                    *candidates, *([None] * (CANDIDATES - len(candidates))),
                    decision, None, kind, None,
                    json.dumps(proposal_json(p), ensure_ascii=False, sort_keys=True),
                ]
            )  # fmt: skip
    _paint(ws, LINE_COLUMNS, LINE_YELLOW)
    _validate(ws, LINE_COLUMNS, "Decision", DECISIONS)
    _validate(ws, LINE_COLUMNS, "kind", KINDS)
    ws.column_dimensions[get_column_letter(len(LINE_COLUMNS))].hidden = True
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def _text(v: Any) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _rows(ws) -> list[dict[str, Any]]:
    rows = ws.iter_rows(values_only=True)
    header = [str(h) for h in next(rows)]
    return [dict(zip(header, r)) for r in rows if any(v is not None for v in r)]


def _copy_id(v: Any, where: str) -> int | None:
    s = _text(v)
    if s is None:
        return None
    try:
        return int(float(s))
    except ValueError:
        raise ValueError(f"{where}: copy id {s!r} is not a number") from None


def read_review(path: Path) -> Review:
    """The owner's decisions in a filled-in workbook."""
    wb = load_workbook(path, read_only=True, data_only=True)
    record = {
        str(row["receipt"]): (_text(row["Record"]) or "").casefold() == "yes"
        for row in _rows(wb["Receipts"])
    }
    lines = {}
    for row in _rows(wb["Lines"]):
        key = (str(row["receipt"]), int(row["line"]), int(row["part"]))
        decision = _text(row["Decision"])
        lines[key] = LineReview(
            decision=decision.casefold() if decision else None,
            copy_id=_copy_id(row["copy id"], f"{key[0]} line {key[1]}"),
            kind=_text(row["kind"]),
            seen=json.loads(row["proposal"]),
        )
    wb.close()
    return Review(record, lines)
