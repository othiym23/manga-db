"""Match a receipt's lines to the catalogue's copies (design D15).

Pure functions: the catalogue is passed in as rows, so nothing here reads the
database. A later /receipts/ page could reuse the module."""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_FLOOR, Decimal
from typing import Literal

from transcripts import Line, Receipt

OWNED = ("purchased", "shelved", "boxed", "stored", "superseded")
# is_buyable() less nothing: 'in cart' is buyable, but a past receipt leaves it.
BUYABLE = ("pending", "research", "queued", "want", "in cart", "out of print")
MIN_TITLE = 4  # characters; receipts truncate titles, but not below this

NOTE_DUPLICATE = (
    "owned copy bought on another purchase: a new `duplicate` copy will be made"
)
NOTE_FURTHER = "a further copy of one ISBN: a new `duplicate` copy will be made"
NOTE_CART = "copy in the cart left for the board"

_NUMBER_WORDS = {
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
    9: "nine",
}
# The numerals a child's-book notation spells in hiragana: (だいよんかん).
_HIRAGANA = {
    "いち": 1, "に": 2, "さん": 3, "よん": 4, "し": 4, "ご": 5, "ろく": 6,
    "なな": 7, "しち": 7, "はち": 8, "きゅう": 9, "く": 9, "じゅう": 10,
}  # fmt: skip

_NUM = r"\d+(?:\.\d+)?"
_BRACKETED = re.compile(
    rf"^(?P<title>.*?)\s*[(（]\s*(?:vol(?:ume)?\.?\s*|第|だい)?(?P<n>{_NUM}|{'|'.join(_HIRAGANA)})\s*(?:巻|かん)?\s*[)）]$",
    re.IGNORECASE,
)
_LEADING = re.compile(rf"^(?P<n>{_NUM})\s+(?P<title>\S.*)$")
_TRAILING = re.compile(rf"^(?P<title>.*\S)\s+(?P<n>{_NUM})$")


def normalize_title(s: str) -> str:
    """NFKC (half-width katakana and ASCII punctuation to full width and back to
    one form), no white space, case folded."""
    return "".join(unicodedata.normalize("NFKC", s).split()).casefold()


def _volume(s: str) -> str:
    if s in _HIRAGANA:
        return str(_HIRAGANA[s])
    return str(int(s)) if s.isdigit() else s


def read_volume(title: str, volume: str | None) -> tuple[str, str | None]:
    """The title without its volume notation, and the volume as a plain number.
    The volume column wins; else `(1)`, `(VOLUME1)`, `(だい4かん)`, a leading
    number (`2 凪のお暇`) or a trailing one (`SHY 33`)."""
    title = unicodedata.normalize("NFKC", title).strip()
    if volume and volume.strip():
        return title, _volume(unicodedata.normalize("NFKC", volume).strip())
    for pattern in (_BRACKETED, _LEADING, _TRAILING):
        m = pattern.match(title)
        if m:
            return m["title"].strip(), _volume(m["n"])
    return title, None


@dataclass(frozen=True)
class Copy:
    id: int
    manifestation_id: int
    isbn: str | None
    work_title: str
    work_reading: str | None
    volume: str | None
    status: str
    has_line: bool
    purchase_date: date | None
    doujinshi: bool


@dataclass(frozen=True)
class Catalogue:
    copies: list[Copy]
    manifestation_by_isbn: dict[str, int]
    owned_manifestations: set[int]


@dataclass(frozen=True)
class Proposal:
    receipt: str
    line: int
    part: int
    kind: Literal["isbn", "title", "category", "uncatalogued"]
    copy_id: int | None
    reasons: list[str]  # disagreements: the owner looks at these
    notes: list[str]  # said, but they stop nothing
    candidates: list[Copy]
    price: Decimal | None = None  # this part's share of the line's price
    discount: Decimal | None = None  # and of its discount, split the same way
    # (additions to D15's fields: the record step needs them per part)


def _isbn_ok(code: str | None) -> bool:
    if not code or not re.fullmatch(r"97[89]\d{10}", code):
        return False
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(code[:12]))
    return (10 - total % 10) % 10 == int(code[12])


def _split(
    price: Decimal | None, qty: int, currency: str
) -> tuple[list[Decimal | None], bool]:
    """The price in qty parts, any remainder given a smallest unit at a time to
    the first parts; and whether it split evenly."""
    if price is None:
        return [None] * qty, True
    unit = Decimal(1).scaleb(0 if currency == "jpy" else -2)
    each = (price / qty).quantize(unit, rounding=ROUND_FLOOR)
    extra = int((price - each * qty) / unit)
    return [each + (unit if i < extra else 0) for i in range(qty)], extra == 0


def _expected_price(line: Line, receipt: Receipt) -> Decimal | None:
    """floor(本体価格 × 1.1) from the line's second bar or printed 本体価格."""
    if receipt.currency != "jpy" or not line.addon:
        return None
    a = line.addon
    if re.fullmatch(r"192\d{10}", a):
        base = int(a[7:12])
    elif re.fullmatch(r"\d{5}", a):
        base = int(a[1:])  # a magazine's add-on: its last four digits
    elif m := re.fullmatch(r"[Y¥]\s*(\d+)", a):
        base = int(m[1])
    else:
        return None
    if receipt.prices_exclude_tax:
        return Decimal(base) * line.qty
    return Decimal(base * 11 // 10) * line.qty


def derived_total(receipt: Receipt) -> Decimal | None:
    """D5's derived_total: the lines' net prices, plus the tax when the prices
    exclude it. None with no lines, a line without a price, or prices that
    exclude tax and no tax given."""
    if not receipt.lines or any(ln.price is None for ln in receipt.lines):
        return None
    total = sum((ln.price - (ln.discount or 0) for ln in receipt.lines), Decimal(0))  # pyright: ignore[reportOptionalOperand]
    if receipt.prices_exclude_tax:
        if not receipt.taxes:
            return None
        total += sum((t.tax for t in receipt.taxes), Decimal(0))
    return total


def _title_matches(copy: Copy, title: str) -> bool:
    for name in (copy.work_title, copy.work_reading):
        if name and normalize_title(name).startswith(title):
            return True
    return False


@dataclass
class _State:
    receipt: Receipt
    catalogue: Catalogue
    taken: set[int] = field(default_factory=set)  # copies an earlier part has
    touched: set[int] = field(default_factory=set)  # 体現形 an earlier part has
    line_taken: set[int] = field(default_factory=set)  # copies this line's parts have


def _isbn_part(st: _State, ln: Line, part: int, base: dict) -> Proposal:
    cat = st.catalogue
    m = cat.manifestation_by_isbn.get(ln.code)  # pyright: ignore[reportArgumentType]
    if m is None:
        return Proposal(**base, kind="isbn", copy_id=None, candidates=[],
                        reasons=["ISBN in no 体現形: it will become a bought add"], notes=[])  # fmt: skip
    copies = sorted(
        (c for c in cat.copies if c.manifestation_id == m), key=lambda c: c.id
    )
    free = [c for c in copies if c.id not in st.taken]
    # D12's take order: an owned copy with no line, else a buyable one not in the cart.
    take = next(
        (c for c in free if c.status in OWNED and not c.has_line), None
    ) or next(
        (
            c
            for c in free
            if c.status in BUYABLE and c.status != "in cart" and not c.has_line
        ),
        None,
    )
    reasons: list[str] = []
    notes: list[str] = []
    if take:
        if take.status in BUYABLE:
            reasons.append(
                f"copy {take.id} is `{take.status}`: it will become `purchased`"
            )
        d = st.receipt.purchased_at.date()
        if take.purchase_date and take.purchase_date != d:
            reasons.append(
                f"copy {take.id}'s purchase date {take.purchase_date} differs from the receipt's {d}"
            )
        st.taken.add(take.id)
    else:
        owned_ids = {c.id for c in copies if c.status in OWNED}
        elsewhere = m in cat.owned_manifestations and (
            not owned_ids or bool(owned_ids - st.taken)
        )
        if elsewhere:
            notes.append(NOTE_DUPLICATE)
        elif m in st.touched:
            notes.append(NOTE_FURTHER)
        elif any(c.has_line for c in copies):
            reasons.append("its only candidate copies already have a purchase line")
        if any(
            c.status == "in cart" and not c.has_line and c.id not in st.taken
            for c in copies
        ):
            notes.append(NOTE_CART)
    st.touched.add(m)
    return Proposal(**base, kind="isbn", copy_id=take.id if take else None, candidates=copies, reasons=reasons, notes=notes)  # fmt: skip


def _title_part(st: _State, ln: Line, part: int, base: dict) -> Proposal:
    title, volume = read_volume(ln.title, ln.volume)
    norm = normalize_title(title)
    reasons: list[str] = []
    notes: list[str] = []
    matched: list[Copy] = []
    if len(norm) >= MIN_TITLE:
        matched = sorted(
            (c for c in st.catalogue.copies
             if (c.volume is not None and _volume(c.volume) or None) == volume and _title_matches(c, norm)),
            key=lambda c: c.id,
        )  # fmt: skip
    usable = [
        c
        for c in matched
        if not c.has_line
        and (c.status in OWNED or c.status in BUYABLE)
        and c.id not in st.taken
    ]
    open_ = [c for c in usable if c.status != "in cart"]
    if ln.title and volume is None and not matched and len(norm) >= MIN_TITLE:
        # A title with no volume: the 著作's copies of any volume, to pick from.
        any_volume = sorted(
            (c for c in st.catalogue.copies
             if _title_matches(c, norm) and not c.has_line
             and (c.status in OWNED or c.status in BUYABLE) and c.id not in st.taken),
            key=lambda c: c.id,
        )  # fmt: skip
        if any_volume:
            return Proposal(**base, kind="title", copy_id=None, candidates=any_volume,
                            reasons=["no volume on the receipt: pick the copy"], notes=[])  # fmt: skip
    if not ln.title or (volume is None and not matched):
        # Category-only: no code, and nothing a title could match.
        return Proposal(**base, kind="category", copy_id=None, candidates=[],
                        reasons=["a category only: the owner picks a copy or leaves it unmatched"], notes=[])  # fmt: skip
    chosen = None
    if len(open_) == 1:
        chosen = open_[0]
        if chosen.status in BUYABLE:
            reasons.append(
                f"copy {chosen.id} is `{chosen.status}`: it will become `purchased`"
            )
        d = st.receipt.purchased_at.date()
        if chosen.purchase_date and chosen.purchase_date != d:
            reasons.append(
                f"copy {chosen.id}'s purchase date {chosen.purchase_date} differs from the receipt's {d}"
            )
        st.taken.add(chosen.id)
        st.line_taken.add(chosen.id)
    elif len(open_) > 1:
        reasons.append(f"the title matches {len(open_)} copies")
    elif usable:
        notes.append(NOTE_CART)
    elif part > 1 and any(c.id in st.line_taken for c in matched):
        reasons.append("taken by an earlier part of this line")
    elif matched:
        reasons.append("its only candidate copies already have a purchase line")
    else:
        reasons.append("the title matches no copy")
    return Proposal(**base, kind="title", copy_id=chosen.id if chosen else None, candidates=open_ or usable or matched,
                    reasons=reasons, notes=notes)  # fmt: skip


def match_receipt(receipt: Receipt, catalogue: Catalogue) -> list[Proposal]:
    """One proposal per part of each line (a quantity above 1 is that many
    parts, the price split evenly), in line order."""
    st = _State(receipt, catalogue)
    out: list[Proposal] = []
    for ln in receipt.lines:
        if ln.kind:  # the transcription says it is not a book
            out.append(Proposal(receipt=receipt.id, line=ln.line, part=1, kind="uncatalogued", copy_id=None,
                                reasons=[], notes=[], candidates=[], price=ln.price, discount=ln.discount))  # fmt: skip
            continue
        st.line_taken = set()
        prices, even = _split(ln.price, ln.qty, receipt.currency)
        discounts, _ = _split(ln.discount, ln.qty, receipt.currency)
        expected = _expected_price(ln, receipt)
        for part in range(1, ln.qty + 1):
            base = dict(
                receipt=receipt.id,
                line=ln.line,
                part=part,
                price=prices[part - 1],
                discount=discounts[part - 1],
            )
            if _isbn_ok(ln.code):
                p = _isbn_part(st, ln, part, base)
            else:
                p = _title_part(st, ln, part, base)
            if (
                ln.code
                and re.fullmatch(r"97[89]\d{10}", ln.code)
                and not _isbn_ok(ln.code)
            ):
                p.reasons.insert(0, f"{ln.code} is not a valid ISBN")
            if ln.qty > 1:
                p.notes.insert(
                    0, f"quantity {ln.qty}: {_NUMBER_WORDS.get(ln.qty, ln.qty)} copies"
                )
                if not even:
                    p.reasons.append(
                        f"the price {ln.price} does not split evenly in {ln.qty}"
                    )
            if (
                part == 1
                and expected is not None
                and ln.price is not None
                and ln.price != expected
            ):
                p.notes.append(
                    f"warning: price {ln.price} is not floor(本体価格 × 1.1) = {expected}"
                )
            out.append(p)
    return out
