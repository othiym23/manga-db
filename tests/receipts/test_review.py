"""The review run and its workbook (design D16): it reads the database and
writes nothing to it; the workbook round-trips the owner's decisions."""

import dataclasses
import shutil
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from openpyxl import load_workbook

import transcripts
import workbook
from match import Catalogue, Copy, match_receipt
from record import Review, StoreInfo, StoreMap, call_for, proposal_json
from transcripts import TranscriptError
from tests.receipts.world import FIXTURES, build, cli, counts, review, sheet_rows

ANIMATE = "2026-01-08-animate-umeda"


@pytest.mark.docker
def test_review_writes_nothing(migrated_db, tmp_path, monkeypatch):
    # "A review writes nothing to the database": row counts only (D5)
    receipts = {r.id: r for r in transcripts.read(FIXTURES)}
    build(migrated_db, [ln.code for ln in receipts[ANIMATE].lines])
    d = tmp_path / "receipts"
    shutil.copytree(FIXTURES, d)
    index = d / "receipts.csv"
    index.write_text(
        index.read_text(encoding="utf-8").replace(",1826,", ",1900,"), encoding="utf-8"
    )
    before = counts(migrated_db)
    path = review(migrated_db, monkeypatch, d, tmp_path / "out")
    assert counts(migrated_db) == before

    wb = load_workbook(path)
    assert wb.sheetnames == ["About", "Receipts", "Lines"]
    rows = {r["receipt"]: r for r in sheet_rows(wb["Receipts"])}
    assert set(rows) == set(receipts)
    parts = sum(1 if ln.kind else ln.qty for r in receipts.values() for ln in r.lines)
    assert len(sheet_rows(wb["Lines"])) == parts
    # the sum check: printed 1900 against the lines' 1826, counted as a line
    # that disagrees (the three ISBN lines agree)
    a = rows[ANIMATE]
    assert (a["store"], a["printed total"], a["derived total"], a["difference"]) == (
        "animate Umeda",
        1900,
        1826,
        74,
    )
    assert a["lines that disagree"] == 1
    k = rows["2025-12-27-kinokuniya-shinjuku"]
    assert k["store"] == "new store"
    assert (k["difference"], k["lines that disagree"]) == (0, 7)  # no 体現形 has them


def test_round_trip(tmp_path, monkeypatch, capsys):
    r = next(x for x in transcripts.read(FIXTURES) if x.id == ANIMATE)
    copies = [
        Copy(n, n, ln.code, "作品", None, "1", "shelved", False, None, False)
        for n, ln in enumerate(r.lines, 1)
    ]
    cat = Catalogue(copies, {c.isbn: c.manifestation_id for c in copies}, {1, 2, 3})
    proposals = match_receipt(r, cat)
    path = tmp_path / "review.xlsx"
    workbook.write_review(path, [r], {r.id: proposals}, {})

    wb = load_workbook(path)
    ws = wb["Lines"]
    header = [c.value for c in ws[1]]
    col = header.index("Decision") + 1
    assert ws.cell(1, col).fill.fgColor.rgb.endswith("FFFF00")
    assert ws.column_dimensions[ws.cell(1, len(header)).column_letter].hidden
    (dv,) = [
        v
        for v in ws.data_validations.dataValidation
        if v.formula1.startswith('"accept')
    ]
    assert dv.formula1 == '"accept,use copy,not a book,leave unmatched"'
    # ISBN lines with nothing listed come with accept filled in
    assert [ws.cell(n, col).value for n in (2, 3, 4)] == ["accept"] * 3
    ws.cell(3, col).value = "use copy"
    ws.cell(3, header.index("copy id") + 1).value = 42
    wb["Receipts"].cell(
        2, [c.value for c in wb["Receipts"][1]].index("Record") + 1
    ).value = "yes"
    wb.save(path)

    back = workbook.read_review(path)
    assert back.record == {ANIMATE: True}
    line2 = back.lines[(ANIMATE, 2, 1)]
    assert (line2.decision, line2.copy_id, line2.kind) == ("use copy", 42, None)
    assert back.lines[(ANIMATE, 1, 1)].decision == "accept"
    assert [back.lines[(ANIMATE, p.line, p.part)].seen for p in proposals] == [
        proposal_json(p) for p in proposals
    ]
    assert proposal_json(proposals[0])["price"] == str(Decimal(638))
    assert back.leave == {ANIMATE: False}

    # a copy id that is not a number, or a lost proposal cell: one error
    # naming the row, reported by the CLI without a traceback
    for column, value, message in (
        ("copy id", "abc", "Lines row 3: copy id 'abc' is not a number"),
        ("proposal", None, "Lines row 3: the hidden proposal column is missing"),
    ):
        wb = load_workbook(path)
        wb["Lines"].cell(3, header.index("copy id") + 1).value = 42
        wb["Lines"].cell(3, header.index(column) + 1).value = value
        wb.save(path)
        with pytest.raises(workbook.WorkbookError, match=message):
            workbook.read_review(path)
    # a workbook missing a sheet, or from before a column existed: named, not
    # a KeyError
    wb = load_workbook(path)
    del wb["Lines"]
    wb.save(path)
    with pytest.raises(workbook.WorkbookError, match="no Lines sheet"):
        workbook.read_review(path)
    wb = load_workbook(path)
    receipts = wb["Receipts"]
    receipts.delete_cols([c.value for c in receipts[1]].index("Leave copies") + 1)
    wb.save(path)
    with pytest.raises(workbook.WorkbookError, match="no column Leave copies"):
        workbook.read_review(path)
    monkeypatch.setenv("LOAD_DSN", "postgresql://unused")
    argv = ["record", str(path), "--dir", str(FIXTURES), "--out", str(tmp_path)]
    assert cli.main(argv) == 1
    assert "Leave copies" in capsys.readouterr().err
    wb = load_workbook(path)
    wb["Receipts"].delete_rows(1, wb["Receipts"].max_row)
    wb.save(path)
    with pytest.raises(workbook.WorkbookError, match="Receipts sheet is empty"):
        workbook.read_review(path)


def test_store_clock_gap_and_overlap_raise():
    # D16 step 2: a store-clock time a daylight-saving switch skips or repeats
    # is a transcription error, not a guess
    r = next(x for x in transcripts.read(FIXTURES) if x.id == ANIMATE)
    stores = StoreMap({(r.store, None): StoreInfo(1, "America/Los_Angeles")}, {})
    review = Review({}, {})
    for at, what in (
        (datetime(2026, 3, 8, 2, 30), "does not exist"),
        (datetime(2026, 11, 1, 1, 30), "is ambiguous"),
    ):
        with pytest.raises(TranscriptError, match=what):
            call_for(dataclasses.replace(r, purchased_at=at), [], review, stores)
    call = call_for(
        dataclasses.replace(r, purchased_at=datetime(2026, 3, 8, 3, 30)),
        [],
        review,
        stores,
    )
    assert call["purchased_at"] == datetime(2026, 3, 8, 10, 30, tzinfo=UTC)
