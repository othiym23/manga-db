"""Receipt matching (design D14, D15): pure functions over transcriptions and a
Catalogue built here, no database."""

import shutil
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
import transcripts
from match import (
    Catalogue,
    Copy,
    derived_total,
    match_receipt,
    normalize_title,
    read_volume,
)
from transcripts import Line, Receipt, TranscriptError

FIXTURES = Path(__file__).parent / "fixtures"
RECEIPTS = {r.id: r for r in transcripts.read(FIXTURES)}
IDS = sorted(RECEIPTS)

_next = iter(range(1, 10_000))


def copy(m, status="purchased", isbn=None, title="", volume=None, **kw):
    kw.setdefault("has_line", False)
    kw.setdefault("purchase_date", None)
    return Copy(
        id=next(_next),
        manifestation_id=m,
        isbn=isbn,
        work_title=title,
        work_reading=kw.pop("reading", None),
        volume=volume,
        status=status,
        doujinshi=kw.pop("doujinshi", False),
        **kw,
    )


def catalogue(*copies):
    owned = {c.manifestation_id for c in copies if c.status in ("purchased", "shelved")}
    return Catalogue(
        copies=list(copies),
        manifestation_by_isbn={c.isbn: c.manifestation_id for c in copies if c.isbn},
        owned_manifestations=owned,
    )


def receipt(*lines, day=datetime(2026, 1, 1, 12, 0), **kw):
    base = dict(
        id="r", store="S", store_location=None, japanese_name=None, country=None,
        purchased_at=day, currency="jpy", total=None, prices_exclude_tax=False,
        tax_free=False, store_transaction_id=None, notes=None, lines=list(lines),
    )  # fmt: skip
    return Receipt(**{**base, **kw})


def line(n=1, **kw):
    base = dict(
        line=n, code=None, addon=None, category=None, title="", volume=None,
        qty=1, price=Decimal(660), discount=None, discount_name=None, kind=None,
    )  # fmt: skip
    return Line(**{**base, **kw})


ISBN = "9784253156387"  # a valid ISBN-13


def test_half_width_title_with_volume():
    assert read_volume("ｳｨｷｯﾄﾞｽﾎﾟｯﾄ(VOLUME1)", None) == ("ウィキッドスポット", "1")
    c = copy(1, title="ウィキッドスポット", volume="1")
    other = copy(2, title="ウィキッドスポット", volume="2")
    [p] = match_receipt(receipt(line(title="ｳｨｷｯﾄﾞｽﾎﾟｯﾄ(VOLUME1)")), catalogue(c, other))
    assert (p.kind, p.copy_id) == ("title", c.id)
    # a title proposal always waits for the owner
    assert p.candidates == [c]
    assert normalize_title("オタクに優しいギャルに私はなる!") == normalize_title(
        "オタクに優しいギャルに私はなる！"
    )
    # two of it, one copy: the second part says why it has none
    two = match_receipt(
        receipt(line(title="ｳｨｷｯﾄﾞｽﾎﾟｯﾄ(VOLUME1)", qty=2, price=Decimal(1320))),
        catalogue(c, other),
    )
    assert [p.copy_id for p in two] == [c.id, None]
    assert two[1].reasons == ["taken by an earlier part of this line"]


def test_volume_in_hiragana():
    assert read_volume("あさぎ色のサウダージ(だい4かん)", None) == (
        "あさぎ色のサウダージ",
        "4",
    )
    assert read_volume("かわいいひと", None) == ("かわいいひと", None)


def test_leading_volume_number():
    assert read_volume("2 凪のお暇", None) == ("凪のお暇", "2")
    assert read_volume("SHY 33", None) == ("SHY", "33")
    assert read_volume("雨宮さん", "01") == ("雨宮さん", "1")


def test_category_only_line_has_no_proposal():
    c = copy(1, title="大人の事情", volume="1")
    [p] = match_receipt(
        receipt(line(title="大人コミック", price=Decimal(440))), catalogue(c)
    )
    assert (p.kind, p.copy_id, p.candidates) == ("category", None, [])
    assert p.reasons[0].startswith("a category only: the owner picks a copy")
    # a 著作's title with no volume (SHIBUYA TSUTAYA): its copies to pick from
    v1 = copy(2, title="その着せ替え人形は恋をする", volume="1")
    v2 = copy(3, title="その着せ替え人形は恋をする", volume="2", status="want")
    bought = copy(4, title="その着せ替え人形は恋をする", volume="3", has_line=True)
    [p] = match_receipt(
        receipt(line(title="その着せ替え人形は恋をする")), catalogue(c, v1, v2, bought)
    )
    assert (p.kind, p.copy_id, p.candidates) == ("title", None, [v1, v2])
    assert p.reasons == ["no volume on the receipt: pick the copy"]


def test_isbn_line_needs_no_confirmation():
    c = copy(1, isbn=ISBN)
    [p] = match_receipt(receipt(line(code=ISBN)), catalogue(c))
    assert (p.kind, p.copy_id, p.reasons, p.notes) == ("isbn", c.id, [], [])


def test_quantity_two_is_two_copies():
    a, b = copy(1, isbn=ISBN), copy(1, isbn=ISBN)
    one = match_receipt(
        receipt(line(code=ISBN, qty=2, price=Decimal(1320))), catalogue(a, b)
    )
    assert [(p.part, p.copy_id, p.price) for p in one] == [
        (1, a.id, 660),
        (2, b.id, 660),
    ]
    assert one[0].notes == ["quantity 2: two copies"]
    # one copy only: the second part makes a new copy, which is a duplicate
    two = match_receipt(
        receipt(line(code=ISBN, qty=2, price=Decimal(1320))), catalogue(a)
    )
    assert [p.copy_id for p in two] == [a.id, None]
    assert any("`duplicate`" in n for n in two[1].notes)
    assert two[1].reasons == []


def test_uneven_split_listed():
    parts = match_receipt(
        receipt(line(code=ISBN, qty=3, price=Decimal(1000), discount=Decimal(10))),
        catalogue(),
    )
    assert [p.price for p in parts] == [334, 333, 333]
    assert [p.discount for p in parts] == [4, 3, 3]  # split like the price
    assert all("does not split evenly" in p.reasons[-1] for p in parts)


def test_daikanyama_tsutaya_listed():
    r = RECEIPTS["2025-12-26-daikanyama-tsutaya"]
    isbns = [ln.code for ln in r.lines]
    assert isbns[1] == "9784065101384"  # in no 体現形
    statuses = ["purchased"] * 4 + ["shelved", "queued"]
    copies = [
        copy(i, status=s, isbn=isbn)
        for i, (isbn, s) in enumerate(zip(isbns[:1] + isbns[2:], statuses), 1)
    ]
    props = match_receipt(r, catalogue(*copies))
    assert len(props) == 7
    listed = {p.line: p.reasons for p in props if p.reasons}
    assert set(listed) == {2, 7}
    assert "no 体現形" in listed[2][0]
    assert "queued" in listed[7][0]
    assert props[1].copy_id is None
    assert props[6].copy_id == copies[5].id  # the queued copy is still proposed


def test_maruzen_junkudo_future_adds():
    r = RECEIPTS["2026-01-08-maruzen-junkudo-umeda"]
    c = copy(1, isbn="9784832205697")
    props = match_receipt(r, catalogue(c))
    assert [bool(p.reasons) for p in props] == [True, True, True, False]
    assert all("bought add" in p.reasons[0] for p in props[:3])
    assert props[3].copy_id == c.id


def test_owned_elsewhere_and_cart_notes():
    owned = copy(1, isbn=ISBN, has_line=True)
    carted = copy(2, status="in cart", isbn="9784065101384")
    ln = [line(1, code=ISBN), line(2, code="9784065101384")]
    a, b = match_receipt(receipt(*ln), catalogue(owned, carted))
    assert a.copy_id is None
    assert a.reasons == [] and b.reasons == []
    assert a.notes == [
        "owned copy bought on another purchase: a new `duplicate` copy will be made"
    ]
    assert b.copy_id is None
    assert b.notes == ["copy in the cart left for the board"]


def test_purchase_date_and_price_warning():
    c = copy(1, isbn=ISBN, purchase_date=date(2026, 1, 2))
    [p] = match_receipt(
        receipt(line(code=ISBN, addon="1929979005801", price=Decimal(639))),
        catalogue(c),
    )
    assert "purchase date" in p.reasons[0]
    assert "floor" in p.notes[0]


@pytest.mark.parametrize("rid", IDS)
def test_derived_total_matches_the_receipts(rid):
    r = RECEIPTS[rid]
    assert derived_total(r) == r.total


def test_derived_total_needs_every_price_and_tax():
    ln = line(price=Decimal(100))
    assert derived_total(receipt(ln)) == 100
    assert derived_total(receipt(ln, line(2, price=None))) is None
    assert derived_total(receipt()) is None
    excl = receipt(
        ln, line(2, price=Decimal(50), discount=Decimal(10)), prices_exclude_tax=True
    )
    assert derived_total(excl) is None  # prices exclude tax, no tax given
    taxed = Receipt(
        **{
            **excl.__dict__,
            "taxes": [transcripts.Tax(Decimal(10), Decimal(14), None, False)],
        }
    )
    assert derived_total(taxed) == 154


def test_malformed_transcript_names_the_row(tmp_path):
    shutil.copytree(FIXTURES, tmp_path / "t")
    d = tmp_path / "t"
    f = d / "2026-01-08-animate-umeda.csv"
    rows = f.read_text(encoding="utf-8").splitlines()
    rows[2] = rows[2].replace(",616,", ",6x6,")
    f.write_text("\n".join(rows) + "\n", encoding="utf-8")
    with pytest.raises(TranscriptError) as e:
        transcripts.read(d)
    assert (e.value.file, e.value.row) == ("2026-01-08-animate-umeda.csv", 3)
    assert "price" in e.value.reason
    # a repeated line number, and a repeated receipt id
    rows[2] = rows[1]
    f.write_text("\n".join(rows) + "\n", encoding="utf-8")
    with pytest.raises(TranscriptError, match="row 3: line 1 repeats row 2"):
        transcripts.read(d)
    shutil.copy(FIXTURES / f.name, f)
    index = d / "receipts.csv"
    index.write_text(
        index.read_text(encoding="utf-8")
        + index.read_text(encoding="utf-8").splitlines()[1]
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(TranscriptError, match="receipts.csv, row 9: .* repeats row 2"):
        transcripts.read(d)
