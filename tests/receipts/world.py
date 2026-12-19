"""The receipts' database world: stores and copies loaded as the Airtable
loaders load them (so the purchases step can link them), and helpers to fill
in a review workbook and run the CLI."""

import importlib.util
from pathlib import Path

import psycopg
from openpyxl import load_workbook

import stores as stores_step
from report import Report
from tests.load.conftest import REPO, rec
from tests.load.test_load_volumes import manga, records, run as run_volumes, work

FIXTURES = Path(__file__).parent / "fixtures"
STORES = {
    "Shosen Book Tower": rec("SB", name="Shosen Book Tower (書泉ブックタワー)", country="日本"),
    "animate Umeda": rec("AU", name="animate Umeda (アニメイト梅田店)", country="日本"),
    "Maruzen & Junkudo Umeda": rec(
        "MJ", name="Maruzen & Junkudo Umeda (丸善ジュンク堂書店 梅田店)", country="日本"
    ),
}  # fmt: skip

_spec = importlib.util.spec_from_file_location(
    "receipts_cli", REPO / "scripts" / "receipts" / "__main__.py"
)
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)


def isbn10(isbn13: str) -> str:
    body = isbn13[3:12]
    check = (11 - sum((10 - i) * int(d) for i, d in enumerate(body)) % 11) % 11
    return body + ("X" if check == 10 else str(check))


def build(dsn: str, isbns: list[str], stores=tuple(STORES)) -> dict[str, int]:
    """One 著作 and one shelved copy per ISBN, and the stores, all through the
    loaders; returns ISBN -> copy id."""
    works, volumes = [], []
    for n, isbn in enumerate(isbns, 1):
        w = work(f"W{n}", f"作品{n}")
        works.append(w)
        volumes.append(
            manga(f"M{n}", w, 1, f"作品{n} 1",
                  **{"Amazon page": f"https://www.amazon.co.jp/dp/{isbn10(isbn)}"})
        )  # fmt: skip
    all_records = records(works, volumes)
    all_records["stores"] = [STORES[s] for s in stores]
    run_volumes(dsn, all_records)
    with psycopg.connect(dsn) as conn:
        stores_step.load(conn, all_records["stores"], Report())
        conn.commit()
        return dict(
            conn.execute(
                'SELECT t.isbn, c.id FROM "個別資料" AS c'
                ' JOIN "体現形" AS t ON c."体現形_id" = t.id WHERE t.isbn = ANY(%s)',
                (isbns,),
            ).fetchall()
        )


def sql(dsn: str, query: str, params=()) -> list[tuple]:
    with psycopg.connect(dsn) as conn:
        cur = conn.execute(query, params)
        out = cur.fetchall() if cur.description else []
        conn.commit()
        return out


def counts(dsn: str) -> dict[str, int]:
    """Rows in every table of public and ingest."""
    with psycopg.connect(dsn) as conn:
        tables = conn.execute(
            "SELECT format('%I.%I', schemaname, tablename) FROM pg_tables"
            " WHERE schemaname IN ('public', 'ingest') ORDER BY 1"
        ).fetchall()
        return {
            t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            for (t,) in tables
        }


def review(dsn: str, monkeypatch, directory: Path, out: Path) -> Path:
    monkeypatch.setenv("LOAD_DSN", dsn)
    assert cli.main(["review", "--dir", str(directory), "--out", str(out)]) == 0
    (path,) = sorted(out.glob("receipts-*.xlsx"))[-1:]
    return path


def sheet_rows(ws) -> list[dict]:
    """A sheet's rows by header."""
    header = [c.value for c in ws[1]]
    return [dict(zip(header, r)) for r in ws.iter_rows(min_row=2, values_only=True)]


def fill(path: Path, record: list[str], decisions=None, leave=()) -> None:
    """Mark receipts yes under Record (and under Leave copies for those in
    leave); decisions: (receipt, line, part) -> (Decision, copy id, kind), any
    of them None to leave as written."""
    wb = load_workbook(path)
    ws = wb["Receipts"]
    header = [c.value for c in ws[1]]
    for row in ws.iter_rows(min_row=2):
        if row[0].value in record:
            row[header.index("Record")].value = "yes"
        if row[0].value in leave:
            row[header.index("Leave copies")].value = "yes"
    ws = wb["Lines"]
    header = [c.value for c in ws[1]]
    for row in ws.iter_rows(min_row=2):
        key = (row[0].value, row[1].value, row[2].value)
        if decisions and key in decisions:
            for name, value in zip(("Decision", "copy id", "kind"), decisions[key]):
                if value is not None:
                    row[header.index(name)].value = value
    wb.save(path)


def record(dsn: str, path: Path, directory: Path, out: Path, *, apply: bool):
    """The record run as the CLI runs it; returns its outcomes by receipt."""
    outcomes, report = cli.record_run(dsn, path, directory, out, apply=apply)
    assert report.is_file()
    return {o.receipt: o for o in outcomes}
